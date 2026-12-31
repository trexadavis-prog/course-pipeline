from __future__ import annotations

import json
from pathlib import Path

import pytest

from lesson_engine.errors import SentinelError
from lesson_engine.oracles import (
    FixtureCatalog,
    FixturePolicyError,
    FixtureRecord,
    OracleMetadata,
    PromotionEvidence,
    VersionPin,
    sha256_bytes,
)
from lesson_engine.sentinels import parse_sentinel_blocks

REPO = Path(__file__).resolve().parents[1]


def pin(identifier: str, version: str = "v1", char: str = "a") -> VersionPin:
    return VersionPin(identifier, version, char * 64)


def candidate(path: Path) -> FixtureRecord:
    artifact = path / "candidate.md"
    artifact.write_text("# Candidate lesson\n", encoding="utf-8")
    return FixtureRecord(
        fixture_id="geo-p3-u2-l2",
        fixture_class="structure",
        artifact_path="candidate.md",
        artifact_sha256=sha256_bytes(artifact.read_bytes()),
        scope_boundaries=("H1 lesson title through sixth Project toggle",),
        source_pointers=("notion:3ce6ba6c-5a0d-817f-98cf-e749043d93a8",),
        expected_gate_results={"structural_sentinels": True, "package_reread": True},
        oracle=OracleMetadata(
            status="candidate",
            oracle_version="geo-p3-u2-l2-v1",
            lms_schema=pin("lms", char="1"),
            curriculum_specs=(pin("package", char="2"),),
            source_artifacts=(pin("lesson", char="3"),),
            known_limitations=("Importer validation has not been recorded.",),
        ),
        metadata_path=path / "candidate.fixture.json",
    )


def write_record(record: FixtureRecord) -> None:
    assert record.metadata_path
    record.metadata_path.write_text(json.dumps(record.to_dict()), encoding="utf-8")


def approval(**overrides) -> PromotionEvidence:
    values = {
        "gate_results": {"structural_sentinels": True, "package_reread": True},
        "package_reread_passed": True,
        "importer_test_passed": True,
        "validation_run_id": "run-123",
        "validated_at": "2026-09-03T12:00:00Z",
        "validated_by": "instructional-designer@example.test",
        "evidence_artifact": "evidence/run-123.json",
    }
    values.update(overrides)
    return PromotionEvidence(**values)


def test_catalog_verifies_local_artifact_hashes(tmp_path):
    record = candidate(tmp_path)
    write_record(record)

    catalog = FixtureCatalog.load(tmp_path)

    assert catalog.records[record.fixture_id].artifact_sha256 == record.artifact_sha256


def test_catalog_rejects_an_artifact_changed_without_metadata(tmp_path):
    record = candidate(tmp_path)
    write_record(record)
    (tmp_path / "candidate.md").write_text("changed", encoding="utf-8")

    with pytest.raises(FixturePolicyError, match="hash does not match"):
        FixtureCatalog.load(tmp_path)


def test_negative_fixture_names_exactly_one_gate_that_must_fail():
    with pytest.raises(FixturePolicyError, match="exactly one"):
        FixtureRecord(
            fixture_id="bad",
            fixture_class="negative",
            artifact_path="bad.md",
            artifact_sha256="a" * 64,
            scope_boundaries=("sentinel parser",),
            source_pointers=(),
            expected_gate_results={"gate-a": False, "gate-b": False},
        )


def test_candidate_cannot_be_promoted_on_automated_checks_alone(tmp_path):
    record = candidate(tmp_path)
    write_record(record)
    catalog = FixtureCatalog.load(tmp_path)

    with pytest.raises(FixturePolicyError, match="importer test"):
        catalog.promote(record.fixture_id, approval(importer_test_passed=False))


def test_promotion_records_machine_evidence_and_later_human_approval(tmp_path):
    record = candidate(tmp_path)
    write_record(record)
    catalog = FixtureCatalog.load(tmp_path)

    promoted = catalog.promote(record.fixture_id, approval())

    assert promoted.fixture_class == "quality_oracle"
    assert promoted.oracle and promoted.oracle.status == "validated"
    assert promoted.oracle.validation_run_id == "run-123"
    assert promoted.oracle.validated_by == "instructional-designer@example.test"


def test_validated_oracle_becomes_stale_when_a_pinned_spec_changes(tmp_path):
    record = candidate(tmp_path)
    write_record(record)
    catalog = FixtureCatalog.load(tmp_path)
    catalog.promote(record.fixture_id, approval())

    assessment = catalog.assess(
        record.fixture_id,
        lms_schema=pin("lms", char="1"),
        curriculum_specs={"package": pin("package", version="v2", char="9")},
        source_artifacts={"lesson": pin("lesson", char="3")},
    )

    assert assessment.effective_status == "stale"
    assert not assessment.usable_as_oracle
    assert "curriculum spec 'package' changed or is missing" in assessment.findings


def test_matching_pins_keep_a_validated_oracle_usable(tmp_path):
    record = candidate(tmp_path)
    write_record(record)
    catalog = FixtureCatalog.load(tmp_path)
    catalog.promote(record.fixture_id, approval())

    assessment = catalog.assess(
        record.fixture_id,
        lms_schema=pin("lms", char="1"),
        curriculum_specs={"package": pin("package", char="2")},
        source_artifacts={"lesson": pin("lesson", char="3")},
    )

    assert assessment.usable_as_oracle


def test_repository_fixture_catalog_is_hash_verified():
    catalog = FixtureCatalog.load(REPO / "fixtures")

    assert set(catalog.records) == {
        "structure-named-sentinel-v1",
        "content-source-evidence-v1",
        "negative-duplicate-sentinel-v1",
        "geo-p3-u2-l2-candidate",
    }


def test_repository_structure_and_negative_fixtures_exercise_the_parser():
    valid = (REPO / "fixtures/structure/named-sentinel.md").read_text(encoding="utf-8")
    invalid = (REPO / "fixtures/negative/duplicate-sentinel.md").read_text(encoding="utf-8")

    assert set(parse_sentinel_blocks(valid)) == {"lesson_outline"}
    with pytest.raises(SentinelError, match="duplicate sentinel"):
        parse_sentinel_blocks(invalid)


def test_repository_candidate_and_all_exported_assets_are_hash_verified():
    catalog = FixtureCatalog.load(REPO / "fixtures")
    record = catalog.records["geo-p3-u2-l2-candidate"]

    assert record.artifact_path == "candidates/geo-p3-u2-l2/lesson.md"
    assert record.oracle and len(record.oracle.source_artifacts) == 5
    for pin in record.oracle.source_artifacts:
        artifact = REPO / "fixtures" / pin.identifier
        assert artifact.is_file()
        assert sha256_bytes(artifact.read_bytes()) == pin.sha256
