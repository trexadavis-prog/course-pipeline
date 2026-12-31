"""Agent 0 end to end: the 2027-28 course pipeline.

One run per course:
  `course_outline` (external `course_scaffolding`)
    -> `course_outline_approval` [SME]
    -> `stage-0-skill-0`
    -> `course_map_review` [ID -> SME co-sign]
    -> `quality_check_0`

Every test drives the real engine with FakeGenerator; nothing calls a model.
"""

from __future__ import annotations

import json

import pytest
from review_helpers import Reviewer

from lesson_engine import cli
from lesson_engine.approvals import APPROVE, REJECT, ApprovalDecision
from lesson_engine.errors import EngineError, JobFileError
from lesson_engine.intake import AutoDeliveryProvider
from lesson_engine.job import COURSE_PIPELINE, DEFAULT_PIPELINE, JobFile
from lesson_engine.registry import RegistryError
from lesson_engine.runner import stage_instructions
from lesson_engine.runstore import STATUS_COMPLETE, STATUS_HALTED, RunStatus, RunStore

STATUS_REJECTED = RunStatus.REJECTED

OUTLINE = "course_outline"
OUTLINE_APPROVAL = "course_outline_approval"
AGENT_0 = "stage-0-skill-0"
REVIEW = "course_map_review"
EVAL_GATE = "quality_check_0"

COSIGN_DECISION = ApprovalDecision(
    decision=APPROVE,
    actor="elder-snow",
    role="SME",
    co_signoffs=(
        {"role": "ID", "actor": "sheryl", "at": "2026-12-17T00:00:00Z"},
        {"role": "SME", "actor": "elder-snow", "at": "2026-12-17T00:01:00Z"},
    ),
)


@pytest.fixture
def course_dict(job_dict) -> dict:
    job_dict["pipeline"] = COURSE_PIPELINE
    job_dict["lesson"] = {
        "unit": "geo-101",
        "lesson_id": "course-map",
        "phase": "core",
        "lesson_type": "concept",
        "title": "World Geography course map",
    }
    job_dict["course"] = {
        "course_id": "geo-101",
        "subject": "Social Studies",
        "title": "World Geography",
        "description": "How landforms, climate and people shape one another.",
        "units": [
            {"title": "Reading the Earth", "lessons": ["Maps and globes", "Landforms"]},
            {"title": "Africa", "lessons": ["The physical continent", "Rivers and settlement"]},
        ],
    }
    return job_dict


@pytest.fixture
def course_job(course_dict) -> JobFile:
    return JobFile.from_dict(course_dict)


def _sentinels(result, step_id: str):
    store = RunStore.open(result.run_dir.parent, result.run_id)
    return store.read_sentinels(step_id)


def test_a_job_runs_the_lesson_pipeline_unless_it_says_otherwise(job):
    assert job.pipeline == DEFAULT_PIPELINE
    assert job.course is None
    assert job.to_dict()["pipeline"] == DEFAULT_PIPELINE


def test_a_course_job_round_trips_its_framework(course_job, course_dict):
    assert course_job.pipeline == COURSE_PIPELINE
    assert course_job.course is not None
    assert course_job.course.lesson_count == 4
    assert [u.title for u in course_job.course.units] == ["Reading the Earth", "Africa"]
    again = JobFile.from_dict(course_job.to_dict())
    assert again.course == course_job.course
    assert again.pipeline == COURSE_PIPELINE
    assert course_job.with_options(model="mock").course == course_job.course


def test_a_course_job_without_a_framework_is_refused(course_dict):
    del course_dict["course"]
    with pytest.raises(JobFileError, match="`course` section"):
        JobFile.from_dict(course_dict)


@pytest.mark.parametrize(
    ("patch", "message"),
    [
        ({"units": []}, "course.units must be a non-empty list"),
        ({"units": [{"title": "U1", "lessons": []}]}, r"course.units\[1\].lessons must be"),
        ({"units": [{"title": "U1", "lessons": ["ok", "  "]}]}, r"lessons\[2\] must be"),
        ({"units": [{"title": "U1", "lessons": ["ok"], "extra": 1}]}, "unknown keys"),
        ({"subject": ""}, "course.subject is required"),
        ({"course_id": 7}, "course.course_id must be"),
    ],
)
def test_a_malformed_framework_is_refused_with_the_field_named(course_dict, patch, message):
    course_dict["course"].update(patch)
    with pytest.raises(JobFileError, match=message):
        JobFile.from_dict(course_dict)


def test_pipeline_must_be_a_name(course_dict):
    course_dict["pipeline"] = ""
    with pytest.raises(JobFileError, match="`pipeline` must be a non-empty string"):
        JobFile.from_dict(course_dict)


def test_the_registry_names_both_lanes(registry):
    course = registry.pipeline_named("course")
    assert [entry.step_id for entry in course.steps] == [
        OUTLINE,
        OUTLINE_APPROVAL,
        AGENT_0,
        REVIEW,
        EVAL_GATE,
    ]
    assert course.step_ids == (AGENT_0,)
    assert course.steps[-1].is_quality_check
    assert registry.quality_checks[EVAL_GATE].judges_step_id == AGENT_0
    assert registry.pipeline_named("lesson") is registry.pipeline
    assert registry.pipeline_named("course").emit_stage is None


def test_a_parked_lane_is_refused_with_its_reason(registry):
    with pytest.raises(RegistryError, match="parked"):
        registry.pipeline_named("unit_track")


def test_an_unknown_lane_lists_what_exists(registry):
    with pytest.raises(RegistryError, match=r"unknown pipeline 'moon'.*course.*lesson"):
        registry.pipeline_named("moon")


def test_the_engine_refuses_a_bad_lane_before_any_run_exists(course_dict, engine_factory, tmp_path):
    course_dict["pipeline"] = "unit_track"
    job = JobFile.from_dict(course_dict)
    with pytest.raises(EngineError, match="parked"):
        engine_factory(job).start(job)
    assert not list((tmp_path / "runs").glob("*-*"))


def test_agent_0_is_asked_for_a_course_not_a_lesson(registry, course_job):
    step = registry.lookup(AGENT_0, "core", "concept")
    text = stage_instructions(step, course_job)
    assert text.startswith(f"Author the `{AGENT_0}` stage for one course.")
    assert "Course framework: World Geography (Social Studies)" in text
    assert "Unit 2 / Lesson 1: The physical continent" in text
    assert "Units: 2 | Lessons: 4" in text


def test_the_run_halts_at_course_map_review_after_outline_approval(course_job, engine_factory):
    reviewer = Reviewer(
        {OUTLINE_APPROVAL: [ApprovalDecision(decision=APPROVE, actor="elder-snow", role="SME")]}
    )
    result = engine_factory(
        course_job, approvals=reviewer, intake=AutoDeliveryProvider()
    ).start(course_job)

    assert result.status == STATUS_HALTED
    assert result.halted_at == REVIEW
    assert [s["step_id"] for s in result.stages] == [AGENT_0]
    payload = json.loads((result.run_dir / "checkpoints" / f"{REVIEW}.json").read_text())["payload"]
    assert payload["label"] == "COURSE MAP REVIEW"
    assert payload["reviewable_blocks"] == ["course_map", "course_scaffolding"]
    assert payload["selects"] == []


def test_approve_completes_the_course_run_with_no_delivery(course_job, engine_factory):
    reviewer = Reviewer(
        {
            OUTLINE_APPROVAL: [ApprovalDecision(decision=APPROVE, actor="elder-snow", role="SME")],
            REVIEW: [COSIGN_DECISION],
        }
    )
    result = engine_factory(
        course_job, approvals=reviewer, intake=AutoDeliveryProvider()
    ).start(course_job)

    assert result.status == STATUS_COMPLETE, result.message
    assert result.emit is None, "the course lane has no delivery step"
    assert [(c["checkpoint"], c["status"]) for c in result.checkpoints] == [
        (OUTLINE_APPROVAL, "approved"),
        (REVIEW, "approved"),
    ]

    course_map = _sentinels(result, AGENT_0)["course_map"]
    assert course_map.is_approved
    assert course_map.approval.approved_by == "elder-snow"
    assert course_map.approval.checkpoint == REVIEW
    assert not (result.run_dir / "stages" / AGENT_0 / "human_edits").exists()


def test_reject_needs_a_reason():
    with pytest.raises(ValueError, match="must say why"):
        ApprovalDecision(decision=REJECT, actor="sheryl")
    with pytest.raises(ValueError, match="must say why"):
        ApprovalDecision(decision=REJECT, actor="sheryl", notes="   ")


def test_reject_with_reason_ends_the_run_and_keeps_the_reason(course_job, engine_factory):
    reason = "Unit 2 is not on the approved standards list"
    reviewer = Reviewer(
        {
            OUTLINE_APPROVAL: [ApprovalDecision(decision=APPROVE, actor="elder-snow", role="SME")],
            REVIEW: [ApprovalDecision(decision=REJECT, actor="sheryl", role="ID", notes=reason)],
        }
    )
    result = engine_factory(
        course_job, approvals=reviewer, intake=AutoDeliveryProvider()
    ).start(course_job)

    assert result.status == STATUS_REJECTED
    record = json.loads((result.run_dir / "checkpoints" / f"{REVIEW}.json").read_text())
    assert record["status"] == "rejected"
    assert record["decision"]["actor"] == "sheryl"
    assert record["decision"]["notes"] == reason
    assert not _sentinels(result, AGENT_0)["course_map"].is_approved


def test_an_edit_in_place_is_kept_as_a_correction_pair(course_job, engine_factory):
    edited = "# World Geography\n\nUnit 1 / Lesson 1: Maps and globes -- read a map by its legend."
    reviewer = Reviewer(
        {
            OUTLINE_APPROVAL: [ApprovalDecision(decision=APPROVE, actor="elder-snow", role="SME")],
            REVIEW: [
                ApprovalDecision(
                    decision=APPROVE,
                    actor="elder-snow",
                    role="SME",
                    edits={"course_map": edited},
                    co_signoffs=(
                        {"role": "ID", "actor": "sheryl", "at": "2026-12-17T00:00:00Z"},
                        {"role": "SME", "actor": "elder-snow", "at": "2026-12-17T00:01:00Z"},
                    ),
                )
            ],
        }
    )
    result = engine_factory(
        course_job, approvals=reviewer, intake=AutoDeliveryProvider()
    ).start(course_job)

    assert result.status == STATUS_COMPLETE, result.message
    block = _sentinels(result, AGENT_0)["course_map"]
    assert block.payload == edited
    assert block.approval.approved_by == "elder-snow"

    pair = json.loads(
        (result.run_dir / "stages" / AGENT_0 / "human_edits" / f"{REVIEW}.json").read_text()
    )
    assert pair["checkpoint"] == REVIEW
    assert pair["edited"]["course_map"]["payload"] == edited
    original = pair["original"]["course_map"]["payload"]
    assert original and original != edited
    assert (
        pair["edited"]["course_map"]["durable_block_id"]
        == pair["original"]["course_map"]["durable_block_id"]
    )


def test_the_example_course_job_runs_through_the_cli(repo_root, tmp_path, capsys):
    code = cli.main(
        [
            "--job",
            str(repo_root / "examples" / "job.course.sample.yaml"),
            "--runs-root",
            str(tmp_path / "runs"),
            "--ledger",
            str(tmp_path / "ledger.sqlite3"),
        ]
    )
    out = capsys.readouterr().out
    assert code == cli.EXIT_OK, out
    assert f"[ok  ] {AGENT_0}" in out
    assert f"[gate] {REVIEW}: approved" in out
    assert "[emit]" not in out
    run_json = json.loads(next((tmp_path / "runs").glob("*-*/run.json")).read_text())
    assert [entry["step_id"] for entry in run_json["pipeline"]] == [
        OUTLINE,
        OUTLINE_APPROVAL,
        AGENT_0,
        REVIEW,
        EVAL_GATE,
    ]
    assert f"[check] {EVAL_GATE}: passed 5/5 criteria (attempt 1)" in out
    assert run_json["job"]["pipeline"] == COURSE_PIPELINE
    assert run_json["job"]["course"]["units"][0]["title"] == "Reading the Earth"
