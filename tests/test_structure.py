"""The structure-schema seam: placement validation that FAILS CLOSED.

The shipped stub is a small, strict fixture tree. These tests assert BOTH
directions -- a correct
placement accepted AND a wrong-place emission rejected -- because a stub that
always passes silently bypasses the seam it exists to prove.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lesson_engine.job import JobFile
from lesson_engine.structure import StructureError, StructureSchema

STUB = Path("registry/structure/stub_course.json")
EARTH_SCIENCE = Path("registry/structure/earth_science.json")


@pytest.fixture(scope="module")
def stub() -> StructureSchema:
    return StructureSchema.load(STUB)


# ---- the shipped stub -------------------------------------------------------


def test_the_stub_loads_and_is_sha_stamped(stub):
    assert stub.course == "stub-course"
    assert len(stub.sha256) == 64
    assert stub.to_dict()["path"].endswith("stub_course.json")


def test_the_committed_earth_science_snapshot_loads():
    schema = StructureSchema.load(EARTH_SCIENCE)

    assert schema.course == "Earth Science"
    assert len(schema.units) == 12
    assert sum(len(lessons) for lessons in schema.units.values()) == 96
    assert schema.validate_placement(unit="P3_U2", lesson_id="P3_U2_L2", phase="3") == []


def test_a_correct_placement_is_accepted(stub):
    findings = stub.validate_placement(
        unit="unit-01", lesson_id="u01-l01", phase="core", artifacts=["anything"]
    )
    assert findings == []


def test_an_unknown_unit_is_rejected(stub):
    findings = stub.validate_placement(unit="unit-nope", lesson_id="u01-l01", phase="core")
    assert [f.code for f in findings] == ["unknown_unit"]
    assert "does not exist" in findings[0].message


def test_an_unknown_lesson_is_rejected(stub):
    findings = stub.validate_placement(unit="unit-01", lesson_id="u99-l99", phase="core")
    assert [f.code for f in findings] == ["unknown_lesson"]


def test_a_phase_mismatch_is_rejected(stub):
    findings = stub.validate_placement(unit="unit-01", lesson_id="u01-l01", phase="3")
    assert [f.code for f in findings] == ["phase_mismatch"]


def test_an_artifact_the_slot_does_not_declare_is_rejected(stub):
    findings = stub.validate_placement(
        unit="unit-01",
        lesson_id="u01-l02",
        phase="core",
        artifacts=["lesson_final", "surprise_artifact"],
    )
    assert [f.code for f in findings] == ["artifact_not_in_slot"]
    assert "surprise_artifact" in findings[0].message


def test_a_slot_with_no_artifact_list_enforces_location_only(stub):
    # Absence of an artifact list is not emptiness: u01-l01 declares none, so
    # only WHERE is checked. u01-l02 declares one, so WHAT is checked too.
    assert (
        stub.validate_placement(
            unit="unit-01", lesson_id="u01-l01", phase="core", artifacts=["anything"]
        )
        == []
    )
    assert (
        stub.validate_placement(
            unit="unit-01", lesson_id="u01-l02", phase="core", artifacts=["anything"]
        )
        != []
    )


# ---- the loader also fails closed --------------------------------------------


def test_a_missing_schema_file_is_an_error(tmp_path):
    with pytest.raises(StructureError, match="not found"):
        StructureSchema.load(tmp_path / "nope.json")


def test_an_empty_tree_is_a_broken_snapshot_not_a_policy(tmp_path):
    target = tmp_path / "schema.json"
    target.write_text(
        json.dumps({"schema_version": 1, "course": "c", "units": {}}), encoding="utf-8"
    )
    with pytest.raises(StructureError, match="declares no units"):
        StructureSchema.load(target)


def test_a_lesson_without_a_phase_is_refused(tmp_path):
    target = tmp_path / "schema.json"
    target.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "course": "c",
                "units": {"u1": {"lessons": {"l1": {}}}},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(StructureError, match="declares no phase"):
        StructureSchema.load(target)


# ---- wired into the orchestrator ---------------------------------------------


def _job(job_dict, **lesson_overrides) -> JobFile:
    data = dict(job_dict)
    data["lesson"] = {**data["lesson"], **lesson_overrides}
    return JobFile.from_dict(data)


def test_a_correct_placement_reaches_the_emitter(engine_factory, job_dict, stub):
    job = _job(job_dict)
    engine = engine_factory(job, structure=stub)
    result = engine.start(job)

    assert result.ok
    assert result.emit is not None
    record = json.loads((result.run_dir / "run.json").read_text(encoding="utf-8"))
    assert record["spec_stamp"]["structure_schema"]["sha256"] == stub.sha256


def test_a_wrong_place_emission_fails_the_run_and_nothing_is_emitted(
    engine_factory, job_dict, stub
):
    """Wrong-place emission is a gate failure, not a warning. There is no emit
    path around the schema."""
    job = _job(job_dict, unit="unit-99")
    engine = engine_factory(job, structure=stub)
    result = engine.start(job)

    assert not result.ok
    assert result.status == "failed"
    assert result.emit is None
    assert "unit-99" in result.message
    assert not (result.run_dir / "emit.json").exists()


def test_no_schema_wired_means_the_seam_is_inactive_not_failing(engine_factory, job_dict):
    # The real snapshot is a separate, tracked task; until a schema is wired,
    # runs proceed. Wiring one is what activates enforcement.
    job = _job(job_dict)
    result = engine_factory(job).start(job)
    assert result.ok
