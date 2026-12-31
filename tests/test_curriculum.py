"""Curriculum seams: traversal-safe ids, deterministic precedence, visible layers.

Business rules do not live in the engine; these tests prove only that the
job can NAME course, curriculum-map, project-instruction, Apply-format and
override documents, that each name resolves to one fixed spec relpath, that
the layers apply in one fixed order, and that a run records which layers
governed it.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from conftest import SPECS_PATH

from lesson_engine.curriculum import (
    PRECEDENCE,
    SUPPORTED_APPLY_FORMAT_VERSIONS,
    SpecLayer,
    apply_format_relpath,
    course_overlay_relpath,
    curriculum_map_relpath,
    job_override_relpath,
    project_instructions_relpath,
    validate_apply_format_version,
    validate_overlay_id,
    validate_sha256,
)
from lesson_engine.errors import CurriculumError, JobFileError
from lesson_engine.job import CurriculumContext, JobFile
from lesson_engine.registry import StepDefinition
from lesson_engine.skillchain import resolve_spec_chain, resolve_spec_layers
from lesson_engine.specs import LocalSpecSource

DIGEST = "a" * 64


# --- identifiers ----------------------------------------------------------


@pytest.mark.parametrize("value", ["geo-101", "bus.2026", "a", "x_1", "0abc", "a" * 64])
def test_safe_identifiers_pass(value):
    assert validate_overlay_id(value, where="curriculum.course_id") == value


@pytest.mark.parametrize(
    "value",
    ["", None, 7, "GEO", "../etc", "a/b", "a\\b", ".hidden", "..", "a" * 65, "with space", "-lead"],
)
def test_unsafe_identifiers_are_refused(value):
    with pytest.raises(CurriculumError, match=r"curriculum\.course_id"):
        validate_overlay_id(value, where="curriculum.course_id")


def test_only_supported_apply_versions_are_accepted():
    assert validate_apply_format_version(None, where="v") == "1"
    assert validate_apply_format_version(1, where="v") == "1"
    assert set(SUPPORTED_APPLY_FORMAT_VERSIONS) == {"1"}
    with pytest.raises(CurriculumError, match="not a supported Apply-format version"):
        validate_apply_format_version("2", where="v")


def test_sha256_is_normalised_or_refused():
    assert validate_sha256(DIGEST.upper(), where="x") == DIGEST
    with pytest.raises(CurriculumError, match="sha256"):
        validate_sha256("abc", where="x")


def test_every_overlay_lives_at_one_fixed_relpath():
    assert course_overlay_relpath("skills/draft/", "geo-101") == "skills/draft/courses/geo-101.md"
    assert job_override_relpath("skills/draft", "pilot") == "skills/draft/overrides/pilot.md"
    assert curriculum_map_relpath("geo-101", "2026.1") == "curriculum/maps/geo-101/2026.1.md"
    assert project_instructions_relpath("capstone") == "curriculum/projects/capstone.md"
    assert apply_format_relpath("1") == "curriculum/apply/v1.md"


def test_precedence_is_the_documented_order():
    assert PRECEDENCE == (
        "base",
        "lesson_type",
        "course",
        "curriculum_map",
        "project_instructions",
        "apply_format",
        "job_overrides",
    )


def test_a_layer_serialises_completely():
    layer = SpecLayer("course", "skills/draft/courses/x.md", required=False, present=True)
    assert layer.to_dict() == {
        "layer": "course",
        "relpath": "skills/draft/courses/x.md",
        "required": False,
        "present": True,
    }


# --- the job section ------------------------------------------------------


def curriculum_block(**overrides):
    data = {
        "course_id": "geo-101",
        "curriculum_map": {"id": "geo-101", "version": "2026.1", "sha256": DIGEST},
        "project_instructions": {"id": "geo-capstone"},
        "apply_format_version": "1",
        "overrides": ["pilot"],
    }
    data.update(overrides)
    return data


def test_a_job_without_a_curriculum_section_is_unchanged(job_dict):
    job = JobFile.from_dict(job_dict)
    assert job.curriculum is None
    assert job.spec_pins == {}
    assert job.to_dict()["curriculum"] is None


def test_the_curriculum_section_round_trips(job_dict):
    job_dict["curriculum"] = curriculum_block()
    job = JobFile.from_dict(job_dict)
    assert job.curriculum is not None
    assert job.curriculum.course_id == "geo-101"
    assert job.curriculum.curriculum_map.id == "geo-101"
    assert job.curriculum.curriculum_map.version == "2026.1"
    assert job.curriculum.project_instructions.id == "geo-capstone"
    assert job.curriculum.overrides == ("pilot",)
    again = JobFile.from_dict(job.to_dict())
    assert again.curriculum == job.curriculum
    assert again.with_options(model="mock").curriculum == job.curriculum


def test_curriculum_hashes_become_spec_pins_the_preflight_gate_checks(job_dict):
    job_dict["curriculum"] = curriculum_block(
        project_instructions={"id": "geo-capstone", "sha256": "b" * 64}
    )
    job_dict["options"]["spec_pins"] = {"skills/draft/SKILL.md": "c" * 64}
    job = JobFile.from_dict(job_dict)
    assert job.spec_pins == {
        "curriculum/maps/geo-101/2026.1.md": DIGEST,
        "curriculum/projects/geo-capstone.md": "b" * 64,
        "skills/draft/SKILL.md": "c" * 64,
    }


def test_a_bare_string_names_a_project_but_a_map_needs_a_version(job_dict):
    job_dict["curriculum"] = curriculum_block(project_instructions="geo-capstone")
    assert JobFile.from_dict(job_dict).curriculum.project_instructions.id == "geo-capstone"
    job_dict["curriculum"] = curriculum_block(curriculum_map={"id": "geo-101"})
    with pytest.raises(JobFileError, match="version"):
        JobFile.from_dict(job_dict)


@pytest.mark.parametrize(
    "bad, match",
    [
        ({"course_id": "../draft"}, "course_id"),
        ({"curriculum_map": {"id": "geo/101", "version": "1"}}, "curriculum_map"),
        ({"curriculum_map": {"id": "geo-101", "version": "../x"}}, "version"),
        ({"curriculum_map": {"id": "geo-101", "version": "1", "sha256": "nope"}}, "sha256"),
        ({"project_instructions": {"id": "ok", "extra": 1}}, "extra"),
        ({"apply_format_version": "2"}, "Apply-format"),
        ({"overrides": ["pilot", "pilot"]}, "repeat"),
        ({"overrides": "pilot"}, "overrides"),
        ({"overrides": ["Pilot"]}, "overrides"),
        ({"schema_version": 2}, "schema_version"),
        ({"unknown": 1}, "unknown"),
    ],
)
def test_bad_curriculum_sections_are_job_file_errors(job_dict, bad, match):
    job_dict["curriculum"] = curriculum_block(**bad)
    with pytest.raises(JobFileError, match=match):
        JobFile.from_dict(job_dict)


def test_the_curriculum_section_must_be_a_mapping(job_dict):
    job_dict["curriculum"] = ["geo-101"]
    with pytest.raises(JobFileError, match="mapping"):
        JobFile.from_dict(job_dict)


def test_from_dict_none_is_no_curriculum():
    assert CurriculumContext.from_dict(None) is None


# --- layered chain resolution ---------------------------------------------


def skill_step() -> StepDefinition:
    return StepDefinition.from_dict(
        {
            "step_id": "draft",
            "skill": "skills/draft",
            "output_contract": [{"name": "lesson_draft", "type": "lesson"}],
        }
    )


@pytest.fixture
def layered_root(tmp_path):
    root = tmp_path / "specroot"
    draft = root / "skills" / "draft"
    (draft / "spec").mkdir(parents=True)
    (draft / "SKILL.md").write_text("# draft (fixture)", encoding="utf-8")
    (draft / "spec" / "law.md").write_text("law", encoding="utf-8")
    (draft / "P1.md").write_text("phase 1", encoding="utf-8")
    (draft / "standard.md").write_text("standard", encoding="utf-8")
    (draft / "courses").mkdir()
    (draft / "courses" / "geo-101.md").write_text("course overlay", encoding="utf-8")
    (draft / "overrides").mkdir()
    (draft / "overrides" / "pilot.md").write_text("pilot override", encoding="utf-8")
    (root / "curriculum" / "maps" / "geo-101").mkdir(parents=True)
    (root / "curriculum" / "maps" / "geo-101" / "2026.1.md").write_text("map", encoding="utf-8")
    (root / "curriculum" / "projects").mkdir()
    (root / "curriculum" / "projects" / "geo-capstone.md").write_text("proj", encoding="utf-8")
    return root


def full_context(**overrides) -> CurriculumContext:
    return CurriculumContext.from_dict(curriculum_block(**overrides))


def test_curriculum_layers_follow_base_law_in_precedence_order(layered_root):
    layers = resolve_spec_layers(
        skill_step(),
        LocalSpecSource(layered_root),
        phase="1",
        lesson_type="standard",
        curriculum=full_context(),
    )
    assert [(layer.layer, layer.relpath) for layer in layers] == [
        ("base", "skills/draft/SKILL.md"),
        ("base", "skills/draft/spec/law.md"),
        ("base", "skills/draft/P1.md"),
        ("lesson_type", "skills/draft/standard.md"),
        ("course", "skills/draft/courses/geo-101.md"),
        ("curriculum_map", "curriculum/maps/geo-101/2026.1.md"),
        ("project_instructions", "curriculum/projects/geo-capstone.md"),
        ("job_overrides", "skills/draft/overrides/pilot.md"),
    ]
    order = [PRECEDENCE.index(layer.layer) for layer in layers]
    assert order == sorted(order)
    assert all(layer.present for layer in layers)


def test_without_a_curriculum_the_chain_is_the_pre_curriculum_chain(layered_root):
    source = LocalSpecSource(layered_root)
    plain = resolve_spec_chain(skill_step(), source, phase="1", lesson_type="standard")
    assert plain == (
        "skills/draft/SKILL.md",
        "skills/draft/spec/law.md",
        "skills/draft/P1.md",
        "skills/draft/standard.md",
    )
    layered = resolve_spec_chain(
        skill_step(), source, phase="1", lesson_type="standard", curriculum=full_context()
    )
    assert layered[: len(plain)] == plain


def test_optional_layers_drop_out_but_required_ones_stay_visible(layered_root):
    layers = resolve_spec_layers(
        skill_step(),
        LocalSpecSource(layered_root),
        phase="1",
        lesson_type="standard",
        curriculum=full_context(
            course_id="bus-200",
            curriculum_map={"id": "geo-101", "version": "9.9"},
            overrides=[],
        ),
    )
    by_layer = {layer.layer: layer for layer in layers}
    # No course overlay for bus-200 and no Apply-format document: optional, absent, omitted.
    assert "course" not in by_layer
    assert "apply_format" not in by_layer
    # The named map version does not exist: required, absent, and still listed.
    missing = by_layer["curriculum_map"]
    assert missing.relpath == "curriculum/maps/geo-101/9.9.md"
    assert missing.required and not missing.present


def test_a_present_apply_format_document_joins_before_job_overrides(layered_root):
    (layered_root / "curriculum" / "apply").mkdir()
    (layered_root / "curriculum" / "apply" / "v1.md").write_text("apply v1", encoding="utf-8")
    layers = resolve_spec_layers(
        skill_step(),
        LocalSpecSource(layered_root),
        phase="1",
        lesson_type="standard",
        curriculum=full_context(),
    )
    names = [layer.layer for layer in layers]
    assert names.index("apply_format") == names.index("job_overrides") - 1
    assert names.index("apply_format") > names.index("project_instructions")


def test_rows_without_a_skill_folder_are_all_base_layers(tmp_path):
    (tmp_path / "stages").mkdir()
    (tmp_path / "stages" / "x.md").write_text("x", encoding="utf-8")
    step = StepDefinition.from_dict(
        {
            "step_id": "draft",
            "spec_docs": ["stages/x.md", "stages/missing.md"],
            "output_contract": [{"name": "lesson_draft", "type": "lesson"}],
        }
    )
    layers = resolve_spec_layers(
        step,
        LocalSpecSource(tmp_path),
        phase="1",
        lesson_type="standard",
        curriculum=full_context(),
    )
    assert [(layer.layer, layer.present) for layer in layers] == [("base", True), ("base", False)]


# --- what a run records ---------------------------------------------------


@pytest.fixture
def curriculum_specs(tmp_path):
    """The real spec tree plus fixture overlays for one course."""
    root = tmp_path / "specs"
    shutil.copytree(SPECS_PATH, root)
    (root / "skills" / "stage-1" / "skill-1" / "courses").mkdir()
    (root / "skills" / "stage-1" / "skill-1" / "courses" / "geo-101.md").write_text(
        "# Course overlay (fixture)\n", encoding="utf-8"
    )
    (root / "curriculum" / "maps" / "geo-101").mkdir(parents=True)
    (root / "curriculum" / "maps" / "geo-101" / "2026.1.md").write_text(
        "# Curriculum map (fixture)\n", encoding="utf-8"
    )
    (root / "curriculum" / "projects").mkdir()
    (root / "curriculum" / "projects" / "geo-capstone.md").write_text(
        "# Project instructions (fixture)\n", encoding="utf-8"
    )
    return root


def curriculum_job(job_dict, specs_root, **overrides) -> JobFile:
    job_dict["options"]["spec_source"] = f"local:{specs_root.as_posix()}"
    block = curriculum_block(curriculum_map={"id": "geo-101", "version": "2026.1"}, overrides=[])
    block.update(overrides)
    job_dict["curriculum"] = block
    return JobFile.from_dict(job_dict)


def test_every_stage_records_the_layers_that_governed_it(
    job_dict, curriculum_specs, engine_factory
):
    job = curriculum_job(job_dict, curriculum_specs)
    engine = engine_factory(job)
    result = engine.start(job, run_id="run-curriculum")

    stages = Path(result.run_dir) / "stages"
    written = sorted(p.parent.name for p in stages.glob("*/spec_precedence.json"))
    assert written, result.message
    # Checkpoints that select also leave a sentinels file under stages/, but
    # no agent ran for them, so no precedence record is expected there.
    for stage_dir in (stages / name for name in written):
        record = json.loads((stage_dir / "spec_precedence.json").read_text(encoding="utf-8"))
        assert record["precedence"] == list(PRECEDENCE)
        layers = record["layers"]
        assert all(layer["present"] for layer in layers), stage_dir.name
        ranks = [PRECEDENCE.index(layer["layer"]) for layer in layers]
        assert ranks == sorted(ranks)
        relpaths = [layer["relpath"] for layer in layers]
        assert "curriculum/maps/geo-101/2026.1.md" in relpaths
        assert "curriculum/projects/geo-capstone.md" in relpaths
    first = json.loads(
        (stages / "stage-1-skill-1" / "spec_precedence.json").read_text(encoding="utf-8")
    )
    assert {
        "layer": "course",
        "relpath": "skills/stage-1/skill-1/courses/geo-101.md",
        "required": False,
        "present": True,
    } in first["layers"]


def test_a_named_map_that_does_not_exist_is_a_hard_stop_before_any_model_call(
    job_dict, curriculum_specs, engine_factory
):
    job = curriculum_job(
        job_dict, curriculum_specs, curriculum_map={"id": "geo-101", "version": "9.9"}
    )
    engine = engine_factory(job)
    result = engine.start(job, run_id="run-missing-map")

    assert result.status != "complete"
    first_stage = Path(result.run_dir) / "stages" / "stage-1-skill-1"
    # No agent request was ever assembled: the stop spent nothing.
    assert not (first_stage / "generation_request.json").exists()
    record = json.loads((Path(result.run_dir) / "run.json").read_text(encoding="utf-8"))
    assert record["stages"]["stage-1-skill-1"]["stage"] == {"calls": 0, "hard_stop": True}
    precedence = json.loads((first_stage / "spec_precedence.json").read_text(encoding="utf-8"))
    missing = [layer for layer in precedence["layers"] if not layer["present"]]
    assert [layer["relpath"] for layer in missing] == ["curriculum/maps/geo-101/9.9.md"]
    assert missing[0]["required"] is True
