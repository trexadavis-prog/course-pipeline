"""Fixture catalog and quality-oracle promotion policy.

An importable example is only a fixture.  This module is the one seam that may
promote a candidate to a quality oracle, and it requires both machine evidence
and a later human approval.  It also makes validated oracles stale whenever a
pinned schema, curriculum specification, or source artifact changes.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

FIXTURE_SCHEMA_VERSION = "cp-fixture-v1"
ORACLE_METADATA_VERSION = "cp-oracle-metadata-v1"

FIXTURE_CLASSES = {"structure", "content", "negative", "quality_oracle"}
ORACLE_STATUSES = {"candidate", "validated", "stale", "retired"}


class FixturePolicyError(ValueError):
    """Fixture metadata or promotion evidence violates the oracle policy."""


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _required(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise FixturePolicyError(f"{name} must be a non-empty string")
    return value


def _sha(value: str, name: str) -> str:
    _required(value, name)
    if len(value) != 64 or any(char not in "0123456789abcdef" for char in value.lower()):
        raise FixturePolicyError(f"{name} must be a SHA-256 hex digest")
    return value.lower()


@dataclass(frozen=True)
class VersionPin:
    """One immutable schema, specification, or source version."""

    identifier: str
    version: str
    sha256: str

    def __post_init__(self) -> None:
        _required(self.identifier, "versionPin.id")
        _required(self.version, "versionPin.version")
        # Normalised, not merely validated: a pin is compared for equality to
        # detect staleness, so two spellings of one digest would read as a
        # changed version forever.
        object.__setattr__(self, "sha256", _sha(self.sha256, "versionPin.sha256"))

    def to_dict(self) -> dict[str, str]:
        return {"id": self.identifier, "version": self.version, "sha256": self.sha256}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> VersionPin:
        return cls(
            str(data.get("id", "")), str(data.get("version", "")), str(data.get("sha256", ""))
        )


@dataclass(frozen=True)
class OracleMetadata:
    status: str
    oracle_version: str
    lms_schema: VersionPin
    curriculum_specs: tuple[VersionPin, ...]
    source_artifacts: tuple[VersionPin, ...]
    validation_run_id: str | None = None
    validated_at: str | None = None
    validated_by: str | None = None
    known_limitations: tuple[str, ...] = ()
    evidence_artifact: str | None = None
    metadata_version: str = ORACLE_METADATA_VERSION

    def __post_init__(self) -> None:
        if self.metadata_version != ORACLE_METADATA_VERSION:
            raise FixturePolicyError(
                f"unsupported oracle metadata version {self.metadata_version!r}"
            )
        if self.status not in ORACLE_STATUSES:
            raise FixturePolicyError(f"unsupported oracle status {self.status!r}")
        _required(self.oracle_version, "oracleVersion")
        if self.status == "validated":
            for value, name in (
                (self.validation_run_id, "validationRunId"),
                (self.validated_at, "validatedAt"),
                (self.validated_by, "validatedBy"),
                (self.evidence_artifact, "evidenceArtifact"),
            ):
                _required(value or "", name)
            if not self.curriculum_specs or not self.source_artifacts:
                raise FixturePolicyError(
                    "validated oracle requires curriculumSpecVersions and sourceArtifactVersions"
                )

    def to_dict(self) -> dict[str, Any]:
        return {
            "metadataVersion": self.metadata_version,
            "oracleStatus": self.status,
            "oracleVersion": self.oracle_version,
            "lmsSchemaVersion": self.lms_schema.to_dict(),
            "curriculumSpecVersions": [item.to_dict() for item in self.curriculum_specs],
            "sourceArtifactVersions": [item.to_dict() for item in self.source_artifacts],
            "validationRunId": self.validation_run_id,
            "validatedAt": self.validated_at,
            "validatedBy": self.validated_by,
            "knownLimitations": list(self.known_limitations),
            "evidenceArtifact": self.evidence_artifact,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> OracleMetadata:
        return cls(
            metadata_version=str(data.get("metadataVersion", "")),
            status=str(data.get("oracleStatus", "")),
            oracle_version=str(data.get("oracleVersion", "")),
            lms_schema=VersionPin.from_dict(data.get("lmsSchemaVersion", {})),
            curriculum_specs=tuple(
                VersionPin.from_dict(item) for item in data.get("curriculumSpecVersions", [])
            ),
            source_artifacts=tuple(
                VersionPin.from_dict(item) for item in data.get("sourceArtifactVersions", [])
            ),
            validation_run_id=data.get("validationRunId"),
            validated_at=data.get("validatedAt"),
            validated_by=data.get("validatedBy"),
            known_limitations=tuple(str(item) for item in data.get("knownLimitations", [])),
            evidence_artifact=data.get("evidenceArtifact"),
        )


@dataclass(frozen=True)
class FixtureRecord:
    fixture_id: str
    fixture_class: str
    artifact_path: str | None
    artifact_sha256: str | None
    scope_boundaries: tuple[str, ...]
    source_pointers: tuple[str, ...]
    expected_gate_results: Mapping[str, bool]
    oracle: OracleMetadata | None = None
    external_artifact: str | None = None
    schema_version: str = FIXTURE_SCHEMA_VERSION
    metadata_path: Path | None = field(default=None, compare=False, repr=False)

    def __post_init__(self) -> None:
        if self.schema_version != FIXTURE_SCHEMA_VERSION:
            raise FixturePolicyError(f"unsupported fixture schema version {self.schema_version!r}")
        _required(self.fixture_id, "fixtureId")
        if self.fixture_class not in FIXTURE_CLASSES:
            raise FixturePolicyError(f"unsupported fixtureClass {self.fixture_class!r}")
        if not self.scope_boundaries:
            raise FixturePolicyError("scopeBoundaries must not be empty")
        if bool(self.artifact_path) == bool(self.external_artifact):
            raise FixturePolicyError(
                "fixture requires exactly one of artifactPath or externalArtifact"
            )
        if self.artifact_path:
            # Same reason as the pin: this is compared against
            # ``sha256_bytes``, which is lower-case, so an upper-case digest in
            # a metadata file would fail verification on an intact artifact.
            object.__setattr__(
                self, "artifact_sha256", _sha(self.artifact_sha256 or "", "artifactSha256")
            )
        if self.fixture_class == "negative":
            failures = [gate for gate, passed in self.expected_gate_results.items() if not passed]
            if len(failures) != 1:
                raise FixturePolicyError(
                    "negative fixture must name exactly one gate expected to fail"
                )
        if self.fixture_class == "quality_oracle" and (
            self.oracle is None or self.oracle.status != "validated"
        ):
            raise FixturePolicyError("quality_oracle fixture must have validated oracle metadata")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schemaVersion": self.schema_version,
            "fixtureId": self.fixture_id,
            "fixtureClass": self.fixture_class,
            "artifactPath": self.artifact_path,
            "artifactSha256": self.artifact_sha256,
            "externalArtifact": self.external_artifact,
            "scopeBoundaries": list(self.scope_boundaries),
            "sourcePointers": list(self.source_pointers),
            "expectedGateResults": dict(self.expected_gate_results),
            "oracle": self.oracle.to_dict() if self.oracle else None,
        }

    @classmethod
    def from_dict(
        cls, data: Mapping[str, Any], *, metadata_path: Path | None = None
    ) -> FixtureRecord:
        oracle = data.get("oracle")
        return cls(
            schema_version=str(data.get("schemaVersion", "")),
            fixture_id=str(data.get("fixtureId", "")),
            fixture_class=str(data.get("fixtureClass", "")),
            artifact_path=data.get("artifactPath"),
            artifact_sha256=data.get("artifactSha256"),
            external_artifact=data.get("externalArtifact"),
            scope_boundaries=tuple(str(item) for item in data.get("scopeBoundaries", [])),
            source_pointers=tuple(str(item) for item in data.get("sourcePointers", [])),
            expected_gate_results={
                str(k): bool(v) for k, v in data.get("expectedGateResults", {}).items()
            },
            oracle=OracleMetadata.from_dict(oracle) if oracle else None,
            metadata_path=metadata_path,
        )


@dataclass(frozen=True)
class PromotionEvidence:
    gate_results: Mapping[str, bool]
    package_reread_passed: bool
    importer_test_passed: bool
    validation_run_id: str
    validated_at: str
    validated_by: str
    evidence_artifact: str


@dataclass(frozen=True)
class OracleAssessment:
    fixture_id: str
    effective_status: str | None
    findings: tuple[str, ...] = ()

    @property
    def usable_as_oracle(self) -> bool:
        return self.effective_status == "validated" and not self.findings


class FixtureCatalog:
    """Loads, audits, promotes, and persists fixtures through one interface."""

    def __init__(self, root: Path, records: Mapping[str, FixtureRecord]):
        self.root = root
        self.records = dict(records)

    @classmethod
    def load(cls, root: str | Path) -> FixtureCatalog:
        root = Path(root)
        records: dict[str, FixtureRecord] = {}
        for path in sorted(root.rglob("*.fixture.json")):
            record = FixtureRecord.from_dict(
                json.loads(path.read_text(encoding="utf-8")), metadata_path=path
            )
            if record.fixture_id in records:
                raise FixturePolicyError(f"duplicate fixtureId {record.fixture_id!r}")
            if record.artifact_path:
                artifact = (root / record.artifact_path).resolve()
                if not artifact.is_relative_to(root.resolve()) or not artifact.is_file():
                    raise FixturePolicyError(
                        f"fixture {record.fixture_id!r} artifact does not exist under catalog root"
                    )
                actual = sha256_bytes(artifact.read_bytes())
                if actual != record.artifact_sha256:
                    raise FixturePolicyError(
                        f"fixture {record.fixture_id!r} artifact hash does not match metadata"
                    )
            records[record.fixture_id] = record
        return cls(root, records)

    def assess(
        self,
        fixture_id: str,
        *,
        lms_schema: VersionPin,
        curriculum_specs: Mapping[str, VersionPin],
        source_artifacts: Mapping[str, VersionPin],
    ) -> OracleAssessment:
        record = self.records[fixture_id]
        if record.oracle is None:
            return OracleAssessment(fixture_id, None, ("fixture has no oracle metadata",))
        oracle = record.oracle
        if oracle.status in {"candidate", "retired"}:
            return OracleAssessment(fixture_id, oracle.status)
        findings: list[str] = []
        if oracle.lms_schema != lms_schema:
            findings.append("LMS schema version or hash changed")
        findings.extend(
            self._pin_changes("curriculum spec", oracle.curriculum_specs, curriculum_specs)
        )
        findings.extend(
            self._pin_changes("source artifact", oracle.source_artifacts, source_artifacts)
        )
        return OracleAssessment(fixture_id, "stale" if findings else oracle.status, tuple(findings))

    @staticmethod
    def _pin_changes(
        label: str, expected: tuple[VersionPin, ...], current: Mapping[str, VersionPin]
    ) -> list[str]:
        findings = []
        expected_map = {item.identifier: item for item in expected}
        for identifier, pin in expected_map.items():
            if current.get(identifier) != pin:
                findings.append(f"{label} {identifier!r} changed or is missing")
        if set(current) - set(expected_map):
            findings.append(f"{label} set has unexpected additions")
        return findings

    def promote(self, fixture_id: str, evidence: PromotionEvidence) -> FixtureRecord:
        record = self.records[fixture_id]
        if record.oracle is None or record.oracle.status != "candidate":
            raise FixturePolicyError("only a candidate with oracle metadata can be promoted")
        if not record.artifact_path:
            raise FixturePolicyError(
                "candidate artifact must be frozen locally and hash-verified before promotion"
            )
        failed = sorted(gate for gate, passed in evidence.gate_results.items() if not passed)
        missing = sorted(set(record.expected_gate_results) - set(evidence.gate_results))
        if failed or missing:
            raise FixturePolicyError(
                f"automated gates are incomplete or failing: {failed + missing}"
            )
        if not evidence.package_reread_passed or not evidence.importer_test_passed:
            raise FixturePolicyError("package re-read and importer test must both pass")
        for value, name in (
            (evidence.validation_run_id, "validationRunId"),
            (evidence.validated_at, "validatedAt"),
            (evidence.validated_by, "validatedBy"),
            (evidence.evidence_artifact, "evidenceArtifact"),
        ):
            _required(value, name)
        promoted = replace(
            record,
            fixture_class="quality_oracle",
            oracle=replace(
                record.oracle,
                status="validated",
                validation_run_id=evidence.validation_run_id,
                validated_at=evidence.validated_at,
                validated_by=evidence.validated_by,
                evidence_artifact=evidence.evidence_artifact,
            ),
        )
        self.records[fixture_id] = promoted
        return promoted

    def save(self, fixture_id: str) -> Path:
        record = self.records[fixture_id]
        if record.metadata_path is None:
            raise FixturePolicyError("fixture has no metadata path")
        record.metadata_path.write_text(
            json.dumps(record.to_dict(), indent=2) + "\n", encoding="utf-8"
        )
        return record.metadata_path
