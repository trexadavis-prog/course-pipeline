"""Versioned execution envelopes and durable stage manifests.

This module is the single boundary for the pipeline's audit contract.  Callers
construct typed values here; JSON field names and validation do not leak across
the engine.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

RUN_CONTRACT_VERSION = "cp-pipeline-v1"
STAGE_MANIFEST_VERSION = "cp-stage-manifest-v1"
NORMALIZATION_VERSION = "v1"


class ManifestValidationError(ValueError):
    """A run envelope or stage manifest does not satisfy its contract."""


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def stable_hash(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return sha256_text(encoded)


def _required(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ManifestValidationError(f"{field_name} must be a non-empty string")
    return value


def _hash(value: str, field_name: str) -> str:
    _required(value, field_name)
    if len(value) != 64 or any(char not in "0123456789abcdef" for char in value.lower()):
        raise ManifestValidationError(f"{field_name} must be a SHA-256 hex digest")
    return value.lower()


@dataclass(frozen=True)
class SpecReference:
    url: str
    sha256: str

    def __post_init__(self) -> None:
        _required(self.url, "specChain.url")
        _hash(self.sha256, "specChain.sha256")

    def to_dict(self) -> dict[str, str]:
        return {"url": self.url, "sha256": self.sha256}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> SpecReference:
        return cls(url=str(data.get("url", "")), sha256=str(data.get("sha256", "")))


@dataclass(frozen=True)
class RunEnvelope:
    run_id: str
    step_id: str
    deliverable: str
    scope: str
    phase: str
    lesson_type: str
    run_mode: str
    target_id: str
    destination_id: str
    input_version: str
    spec_chain: tuple[SpecReference, ...]
    ledger_handle: str
    writer_authorization: str
    contract_version: str = RUN_CONTRACT_VERSION
    sentinel_registry_version: str = "v1"

    def __post_init__(self) -> None:
        if self.contract_version != RUN_CONTRACT_VERSION:
            raise ManifestValidationError(
                f"unsupported contractVersion {self.contract_version!r}; expected {RUN_CONTRACT_VERSION!r}"
            )
        for name in (
            "run_id",
            "step_id",
            "deliverable",
            "scope",
            "phase",
            "lesson_type",
            "run_mode",
            "target_id",
            "destination_id",
            "input_version",
            "sentinel_registry_version",
            "ledger_handle",
            "writer_authorization",
        ):
            _required(getattr(self, name), name)
        if not self.spec_chain:
            raise ManifestValidationError(
                "specChain must contain at least one pinned specification"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "contractVersion": self.contract_version,
            "runId": self.run_id,
            "stepId": self.step_id,
            "deliverable": self.deliverable,
            "scope": self.scope,
            "phase": self.phase,
            "lessonType": self.lesson_type,
            "runMode": self.run_mode,
            "targetId": self.target_id,
            "destinationId": self.destination_id,
            "inputVersion": self.input_version,
            "specChain": [item.to_dict() for item in self.spec_chain],
            "sentinelRegistryVersion": self.sentinel_registry_version,
            "ledgerHandle": self.ledger_handle,
            "writerAuthorization": self.writer_authorization,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> RunEnvelope:
        return cls(
            contract_version=str(data.get("contractVersion", "")),
            run_id=str(data.get("runId", "")),
            step_id=str(data.get("stepId", "")),
            deliverable=str(data.get("deliverable", "")),
            scope=str(data.get("scope", "")),
            phase=str(data.get("phase", "")),
            lesson_type=str(data.get("lessonType", "")),
            run_mode=str(data.get("runMode", "")),
            target_id=str(data.get("targetId", "")),
            destination_id=str(data.get("destinationId", "")),
            input_version=str(data.get("inputVersion", "")),
            spec_chain=tuple(SpecReference.from_dict(item) for item in data.get("specChain", [])),
            sentinel_registry_version=str(data.get("sentinelRegistryVersion", "")),
            ledger_handle=str(data.get("ledgerHandle", "")),
            writer_authorization=str(data.get("writerAuthorization", "")),
        )


@dataclass(frozen=True)
class WriterPatch:
    region_id: str
    operation: str
    content_hash: str
    content: str

    def __post_init__(self) -> None:
        _required(self.region_id, "patch.regionId")
        if self.operation not in {"replace", "append_once", "create_once"}:
            raise ManifestValidationError(f"unsupported writer operation {self.operation!r}")
        _hash(self.content_hash, "patch.contentHash")
        if self.content_hash != sha256_text(self.content):
            raise ManifestValidationError("patch.contentHash does not match patch.content")

    def to_dict(self) -> dict[str, Any]:
        return {
            "regionId": self.region_id,
            "operation": self.operation,
            "contentHash": self.content_hash,
            "content": self.content,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> WriterPatch:
        return cls(
            str(data.get("regionId", "")),
            str(data.get("operation", "")),
            str(data.get("contentHash", "")),
            str(data.get("content", "")),
        )


@dataclass(frozen=True)
class WriterProposal:
    destination_id: str
    expected_input_version: str
    idempotency_key: str
    patches: tuple[WriterPatch, ...]
    ledger_commits: tuple[Mapping[str, Any], ...] = ()
    required_post_write_gates: tuple[str, ...] = ()
    output_version: str = ""

    def __post_init__(self) -> None:
        for name in (
            "destination_id",
            "expected_input_version",
            "idempotency_key",
            "output_version",
        ):
            _required(getattr(self, name), f"writerProposal.{name}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "destinationId": self.destination_id,
            "expectedInputVersion": self.expected_input_version,
            "idempotencyKey": self.idempotency_key,
            "patches": [patch.to_dict() for patch in self.patches],
            "ledgerCommits": [dict(item) for item in self.ledger_commits],
            "requiredPostWriteGates": list(self.required_post_write_gates),
            "outputVersion": self.output_version,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> WriterProposal:
        return cls(
            destination_id=str(data.get("destinationId", "")),
            expected_input_version=str(data.get("expectedInputVersion", "")),
            idempotency_key=str(data.get("idempotencyKey", "")),
            patches=tuple(WriterPatch.from_dict(item) for item in data.get("patches", [])),
            ledger_commits=tuple(dict(item) for item in data.get("ledgerCommits", [])),
            required_post_write_gates=tuple(
                str(item) for item in data.get("requiredPostWriteGates", [])
            ),
            output_version=str(data.get("outputVersion", "")),
        )


@dataclass(frozen=True)
class StageManifest:
    run_envelope: RunEnvelope
    input_artifacts: tuple[Mapping[str, Any], ...]
    locked_values: Mapping[str, Any]
    owned_outputs: tuple[Mapping[str, Any], ...]
    protected_regions: tuple[Mapping[str, Any], ...]
    commitment_proposals: tuple[Mapping[str, Any], ...]
    source_evidence: tuple[Mapping[str, Any], ...]
    gate_results: tuple[Mapping[str, Any], ...]
    repairs: tuple[Mapping[str, Any], ...]
    writer_proposal: WriterProposal
    telemetry: Mapping[str, Any]
    final_status: str
    post_write_result: Mapping[str, Any]
    manifest_version: str = STAGE_MANIFEST_VERSION

    def __post_init__(self) -> None:
        if self.manifest_version != STAGE_MANIFEST_VERSION:
            raise ManifestValidationError(
                f"unsupported manifestVersion {self.manifest_version!r}; expected {STAGE_MANIFEST_VERSION!r}"
            )
        if self.final_status not in {"passed", "blocked", "escalated"}:
            raise ManifestValidationError(f"unsupported finalStatus {self.final_status!r}")
        for item in self.input_artifacts:
            _hash(str(item.get("hash", "")), "inputArtifacts.hash")
        for item in self.owned_outputs:
            _hash(str(item.get("hash", "")), "ownedOutputs.hash")
        for item in self.protected_regions:
            _hash(str(item.get("rawHash", "")), "protectedRegions.rawHash")

    def to_dict(self) -> dict[str, Any]:
        return {
            "manifestVersion": self.manifest_version,
            "runEnvelope": self.run_envelope.to_dict(),
            "inputArtifacts": [dict(item) for item in self.input_artifacts],
            "lockedValues": dict(self.locked_values),
            "ownedOutputs": [dict(item) for item in self.owned_outputs],
            "protectedRegions": [dict(item) for item in self.protected_regions],
            "commitmentProposals": [dict(item) for item in self.commitment_proposals],
            "sourceEvidence": [dict(item) for item in self.source_evidence],
            "gateResults": [dict(item) for item in self.gate_results],
            "repairs": [dict(item) for item in self.repairs],
            "writerProposal": self.writer_proposal.to_dict(),
            "telemetry": dict(self.telemetry),
            "finalStatus": self.final_status,
            "postWriteResult": dict(self.post_write_result),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> StageManifest:
        return cls(
            manifest_version=str(data.get("manifestVersion", "")),
            run_envelope=RunEnvelope.from_dict(data.get("runEnvelope", {})),
            input_artifacts=tuple(dict(item) for item in data.get("inputArtifacts", [])),
            locked_values=dict(data.get("lockedValues", {})),
            owned_outputs=tuple(dict(item) for item in data.get("ownedOutputs", [])),
            protected_regions=tuple(dict(item) for item in data.get("protectedRegions", [])),
            commitment_proposals=tuple(dict(item) for item in data.get("commitmentProposals", [])),
            source_evidence=tuple(dict(item) for item in data.get("sourceEvidence", [])),
            gate_results=tuple(dict(item) for item in data.get("gateResults", [])),
            repairs=tuple(dict(item) for item in data.get("repairs", [])),
            writer_proposal=WriterProposal.from_dict(data.get("writerProposal", {})),
            telemetry=dict(data.get("telemetry", {})),
            final_status=str(data.get("finalStatus", "")),
            post_write_result=dict(data.get("postWriteResult", {})),
        )
