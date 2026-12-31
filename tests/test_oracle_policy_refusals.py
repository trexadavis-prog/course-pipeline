"""What the oracle policy refuses.

``oracles.py`` is a promotion gate: it is the one seam allowed to turn a
fixture into a quality oracle, and the module docstring says that requires both
machine evidence and a later human approval. ``test_oracles.py`` covers the
promotions that succeed and the two headline refusals. This file covers the
rest of the refusals, which is where a promotion gate actually lives -- a gate
that only ever says yes has not been tested, it has been demonstrated.

The stakes are concrete. A quality oracle is what other fixtures are judged
against, so a candidate that slips through validation without frozen evidence
becomes the thing later work is measured by. Every ``raise`` below is a
different way that could happen.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lesson_engine.oracles import (
    FixtureCatalog,
    FixturePolicyError,
    FixtureRecord,
    OracleAssessment,
    OracleMetadata,
    PromotionEvidence,
    VersionPin,
    sha256_bytes,
)


def pin(identifier: str, version: str = "v1", char: str = "a") -> VersionPin:
    return VersionPin(identifier, version, char * 64)


def metadata(**overrides: object) -> OracleMetadata:
    values: dict[str, object] = {
        "status": "candidate",
        "oracle_version": "geo-p3-u2-l2-v1",
        "lms_schema": pin("lms", char="1"),
        "curriculum_specs": (pin("package", char="2"),),
        "source_artifacts": (pin("lesson", char="3"),),
    }
    values.update(overrides)
    return OracleMetadata(**values)  # type: ignore[arg-type]


def record(path: Path, **overrides: object) -> FixtureRecord:
    artifact = path / "candidate.md"
    artifact.write_text("# Candidate lesson\n", encoding="utf-8")
    values: dict[str, object] = {
        "fixture_id": "geo-p3-u2-l2",
        "fixture_class": "structure",
        "artifact_path": "candidate.md",
        "artifact_sha256": sha256_bytes(artifact.read_bytes()),
        "scope_boundaries": ("H1 title through the sixth Project toggle",),
        "source_pointers": ("notion:3ce6ba6c-5a0d-817f-98cf-e749043d93a8",),
        "expected_gate_results": {"structural_sentinels": True},
        "oracle": metadata(),
        "metadata_path": path / "candidate.fixture.json",
    }
    values.update(overrides)
    return FixtureRecord(**values)  # type: ignore[arg-type]


def evidence(**overrides: object) -> PromotionEvidence:
    values: dict[str, object] = {
        "gate_results": {"structural_sentinels": True},
        "package_reread_passed": True,
        "importer_test_passed": True,
        "validation_run_id": "run-123",
        "validated_at": "2026-09-03T12:00:00Z",
        "validated_by": "instructional-designer@example.test",
        "evidence_artifact": "evidence/run-123.json",
    }
    values.update(overrides)
    return PromotionEvidence(**values)  # type: ignore[arg-type]


def catalog_with(path: Path, *records: FixtureRecord) -> FixtureCatalog:
    for item in records:
        assert item.metadata_path is not None
        item.metadata_path.write_text(json.dumps(item.to_dict()), encoding="utf-8")
    return FixtureCatalog.load(path)


# ---- version pins ----------------------------------------------------------


@pytest.mark.parametrize("blank", ["", "   "])
def test_a_pin_without_an_identifier_is_refused(blank: str) -> None:
    with pytest.raises(FixturePolicyError, match=r"versionPin\.id"):
        VersionPin(blank, "v1", "a" * 64)


def test_a_pin_without_a_version_is_refused() -> None:
    with pytest.raises(FixturePolicyError, match=r"versionPin\.version"):
        VersionPin("lms", "", "a" * 64)


@pytest.mark.parametrize(
    "digest",
    ["not-a-hash", "a" * 63, "a" * 65, "g" * 64],
    ids=["short-text", "too-short", "too-long", "non-hex"],
)
def test_a_pin_whose_hash_is_not_a_sha256_is_refused(digest: str) -> None:
    """A pin is what makes staleness detectable. An unparseable digest would
    compare unequal forever, so everything looks stale and nothing is trusted."""
    with pytest.raises(FixturePolicyError, match="must be a SHA-256 hex digest"):
        VersionPin("lms", "v1", digest)


def test_a_pin_normalises_case_so_two_spellings_are_one_pin() -> None:
    """Pins are compared for equality to detect staleness. Two spellings of one
    digest would otherwise read as a changed version, forever."""
    assert VersionPin("lms", "v1", "A" * 64) == VersionPin("lms", "v1", "a" * 64)
    assert VersionPin("lms", "v1", "A" * 64).sha256 == "a" * 64


# ---- oracle metadata -------------------------------------------------------


def test_an_unknown_metadata_version_is_refused() -> None:
    with pytest.raises(FixturePolicyError, match="unsupported oracle metadata version"):
        metadata(metadata_version="cp-oracle-metadata-v0")


def test_an_unknown_oracle_status_is_refused() -> None:
    with pytest.raises(FixturePolicyError, match="unsupported oracle status"):
        metadata(status="probably-fine")


def test_a_validated_oracle_must_carry_its_human_approval() -> None:
    """Status is the claim; these four fields are the evidence for it."""
    with pytest.raises(FixturePolicyError, match="validationRunId"):
        metadata(status="validated")


def test_a_validated_oracle_must_pin_specs_and_sources() -> None:
    """Without pins nothing can ever go stale, so the oracle silently outlives
    the specification it was validated against."""
    with pytest.raises(FixturePolicyError, match="curriculumSpecVersions"):
        metadata(
            status="validated",
            curriculum_specs=(),
            source_artifacts=(),
            validation_run_id="run-1",
            validated_at="2026-09-03T12:00:00Z",
            validated_by="id@example.test",
            evidence_artifact="evidence/run-1.json",
        )


def test_oracle_metadata_survives_a_dict_round_trip() -> None:
    original = metadata(known_limitations=("Importer validation not recorded.",))
    assert OracleMetadata.from_dict(original.to_dict()) == original


# ---- fixture records -------------------------------------------------------


def test_an_unknown_fixture_schema_version_is_refused(tmp_path: Path) -> None:
    with pytest.raises(FixturePolicyError, match="unsupported fixture schema version"):
        record(tmp_path, schema_version="cp-fixture-v0")


def test_an_unknown_fixture_class_is_refused(tmp_path: Path) -> None:
    with pytest.raises(FixturePolicyError, match="unsupported fixtureClass"):
        record(tmp_path, fixture_class="vibes")


def test_a_fixture_without_scope_boundaries_is_refused(tmp_path: Path) -> None:
    """Scope is what stops a fixture being cited for something it never covered."""
    with pytest.raises(FixturePolicyError, match="scopeBoundaries must not be empty"):
        record(tmp_path, scope_boundaries=())


def test_a_fixture_must_name_exactly_one_artifact_source(tmp_path: Path) -> None:
    with pytest.raises(FixturePolicyError, match="exactly one of artifactPath"):
        record(tmp_path, external_artifact="notion://page")
    with pytest.raises(FixturePolicyError, match="exactly one of artifactPath"):
        record(tmp_path, artifact_path=None, artifact_sha256=None)


def test_a_local_artifact_must_carry_a_hash(tmp_path: Path) -> None:
    with pytest.raises(FixturePolicyError, match="artifactSha256"):
        record(tmp_path, artifact_sha256=None)


def test_an_external_artifact_needs_no_hash(tmp_path: Path) -> None:
    """The hash exists to detect drift in a file we froze. An external artifact
    was never frozen, so demanding one would be theatre."""
    external = record(
        tmp_path,
        artifact_path=None,
        artifact_sha256=None,
        external_artifact="notion://3ce6ba6c",
    )
    assert external.artifact_sha256 is None


def test_a_quality_oracle_fixture_must_actually_be_validated(tmp_path: Path) -> None:
    """The class is the claim other fixtures are judged against."""
    with pytest.raises(FixturePolicyError, match="must have validated oracle metadata"):
        record(tmp_path, fixture_class="quality_oracle")
    with pytest.raises(FixturePolicyError, match="must have validated oracle metadata"):
        record(tmp_path, fixture_class="quality_oracle", oracle=None)


def test_a_negative_fixture_names_one_failing_gate(tmp_path: Path) -> None:
    with pytest.raises(FixturePolicyError, match="exactly one gate expected to fail"):
        record(
            tmp_path,
            fixture_class="negative",
            expected_gate_results={"a": False, "b": False},
        )


# ---- the catalog -----------------------------------------------------------


def test_two_fixtures_may_not_share_an_id(tmp_path: Path) -> None:
    """The id is the handle everything else uses; two holders make every
    reference ambiguous and the last one loaded wins silently."""
    first = record(tmp_path)
    second = record(tmp_path, metadata_path=tmp_path / "duplicate.fixture.json")
    with pytest.raises(FixturePolicyError, match="duplicate fixtureId"):
        catalog_with(tmp_path, first, second)


def test_an_artifact_outside_the_catalog_root_is_refused(tmp_path: Path) -> None:
    """A fixture pointing outside the catalog is not reproducible from it."""
    root = tmp_path / "catalog"
    root.mkdir()
    outside = tmp_path / "elsewhere.md"
    outside.write_text("# Elsewhere\n", encoding="utf-8")
    escaping = record(
        root,
        artifact_path="../elsewhere.md",
        artifact_sha256=sha256_bytes(outside.read_bytes()),
        metadata_path=root / "escaping.fixture.json",
    )
    with pytest.raises(FixturePolicyError, match="does not exist under catalog root"):
        catalog_with(root, escaping)


def test_a_missing_artifact_is_refused(tmp_path: Path) -> None:
    item = record(tmp_path)
    catalog_with(tmp_path, item)
    (tmp_path / "candidate.md").unlink()
    with pytest.raises(FixturePolicyError, match="does not exist under catalog root"):
        FixtureCatalog.load(tmp_path)


def test_an_external_fixture_loads_without_a_local_artifact(tmp_path: Path) -> None:
    external = record(
        tmp_path,
        artifact_path=None,
        artifact_sha256=None,
        external_artifact="notion://3ce6ba6c",
    )
    catalog = catalog_with(tmp_path, external)
    assert set(catalog.records) == {"geo-p3-u2-l2"}


# ---- assessment ------------------------------------------------------------


def test_a_fixture_with_no_oracle_metadata_has_no_effective_status(
    tmp_path: Path,
) -> None:
    item = record(tmp_path, oracle=None)
    catalog = catalog_with(tmp_path, item)
    result = catalog.assess(
        "geo-p3-u2-l2",
        lms_schema=pin("lms", char="1"),
        curriculum_specs={},
        source_artifacts={},
    )
    assert result.effective_status is None
    assert result.findings == ("fixture has no oracle metadata",)
    assert result.usable_as_oracle is False


@pytest.mark.parametrize("status", ["candidate", "retired"])
def test_candidate_and_retired_are_reported_without_a_staleness_check(
    tmp_path: Path, status: str
) -> None:
    """Neither is usable, so re-deriving staleness for them would only produce
    findings nobody may act on."""
    item = record(tmp_path, oracle=metadata(status=status))
    catalog = catalog_with(tmp_path, item)
    result = catalog.assess(
        "geo-p3-u2-l2",
        lms_schema=pin("lms", char="9"),
        curriculum_specs={},
        source_artifacts={},
    )
    assert result == OracleAssessment("geo-p3-u2-l2", status)
    assert result.usable_as_oracle is False


def test_a_changed_lms_schema_makes_a_validated_oracle_stale(tmp_path: Path) -> None:
    """The schema is what the oracle's expected output was shaped by."""
    validated = record(
        tmp_path,
        fixture_class="quality_oracle",
        oracle=metadata(
            status="validated",
            validation_run_id="run-1",
            validated_at="2026-09-03T12:00:00Z",
            validated_by="id@example.test",
            evidence_artifact="evidence/run-1.json",
        ),
    )
    catalog = catalog_with(tmp_path, validated)
    result = catalog.assess(
        "geo-p3-u2-l2",
        lms_schema=pin("lms", version="v2", char="1"),
        curriculum_specs={"package": pin("package", char="2")},
        source_artifacts={"lesson": pin("lesson", char="3")},
    )
    assert result.effective_status == "stale"
    assert "LMS schema version or hash changed" in result.findings
    assert result.usable_as_oracle is False


# ---- promotion -------------------------------------------------------------


def test_only_a_candidate_can_be_promoted(tmp_path: Path) -> None:
    item = record(tmp_path, oracle=metadata(status="retired"))
    catalog = catalog_with(tmp_path, item)
    with pytest.raises(FixturePolicyError, match="only a candidate"):
        catalog.promote("geo-p3-u2-l2", evidence())


def test_a_fixture_without_oracle_metadata_cannot_be_promoted(tmp_path: Path) -> None:
    item = record(tmp_path, oracle=None)
    catalog = catalog_with(tmp_path, item)
    with pytest.raises(FixturePolicyError, match="only a candidate"):
        catalog.promote("geo-p3-u2-l2", evidence())


def test_an_unfrozen_candidate_cannot_be_promoted(tmp_path: Path) -> None:
    """Promotion makes the artifact the thing others are judged against, so it
    has to be a file we hold and hashed, not a link that can change under us."""
    item = record(
        tmp_path,
        artifact_path=None,
        artifact_sha256=None,
        external_artifact="notion://3ce6ba6c",
    )
    catalog = catalog_with(tmp_path, item)
    with pytest.raises(FixturePolicyError, match="frozen locally and hash-verified"):
        catalog.promote("geo-p3-u2-l2", evidence())


def test_a_failing_gate_blocks_promotion(tmp_path: Path) -> None:
    catalog = catalog_with(tmp_path, record(tmp_path))
    with pytest.raises(FixturePolicyError, match="incomplete or failing"):
        catalog.promote("geo-p3-u2-l2", evidence(gate_results={"structural_sentinels": False}))


def test_an_unreported_gate_blocks_promotion(tmp_path: Path) -> None:
    """Silence is not a pass. A gate the fixture expects but the evidence never
    mentions is the difference between checked and unchecked."""
    catalog = catalog_with(tmp_path, record(tmp_path))
    with pytest.raises(FixturePolicyError, match="incomplete or failing"):
        catalog.promote("geo-p3-u2-l2", evidence(gate_results={}))


def test_promotion_writes_the_approval_onto_the_record(tmp_path: Path) -> None:
    catalog = catalog_with(tmp_path, record(tmp_path))
    promoted = catalog.promote("geo-p3-u2-l2", evidence())
    assert promoted.fixture_class == "quality_oracle"
    assert promoted.oracle is not None
    assert promoted.oracle.status == "validated"
    assert promoted.oracle.validated_by == "instructional-designer@example.test"
    assert catalog.records["geo-p3-u2-l2"] is promoted


# ---- persistence -----------------------------------------------------------


def test_save_round_trips_a_promotion_to_disk(tmp_path: Path) -> None:
    catalog = catalog_with(tmp_path, record(tmp_path))
    catalog.promote("geo-p3-u2-l2", evidence())
    written = catalog.save("geo-p3-u2-l2")

    payload = json.loads(written.read_text(encoding="utf-8"))
    assert payload["fixtureClass"] == "quality_oracle"
    assert payload["oracle"]["oracleStatus"] == "validated"
    assert FixtureCatalog.load(tmp_path).records["geo-p3-u2-l2"].oracle is not None


def test_a_record_with_no_metadata_path_cannot_be_saved(tmp_path: Path) -> None:
    """An in-memory record has nowhere to go; writing it somewhere guessed would
    put a fixture in the catalog that no metadata file accounts for."""
    detached = record(tmp_path, metadata_path=None)
    catalog = FixtureCatalog(tmp_path, {"geo-p3-u2-l2": detached})
    with pytest.raises(FixturePolicyError, match="no metadata path"):
        catalog.save("geo-p3-u2-l2")
