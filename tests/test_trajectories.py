"""Trajectories: every step attempt leaves a full record, or the step failed (PR 2a).

One ``Trajectory`` per attempt, under ``trajectories/<step_id>.jsonl``: the
agent and skill, the spec SHAs it read, the full input blocks, the output,
every verdict with its reasons, the human decision and before/after of any
edit. The orchestrator writes it and then reads it back from disk; a step
whose record did not land is a failed step, and a run whose passed steps
lack records cannot complete. These tests drive the real engine with
FakeGenerator; nothing calls a model.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from review_helpers import Reviewer, resume_approving

from lesson_engine import cli
from lesson_engine.approvals import APPROVE, ApprovalDecision, AutoApproveProvider
from lesson_engine.gates.quality_check import QualityFinding, QualityVerdict
from lesson_engine.job import COURSE_PIPELINE, JobFile
from lesson_engine.runstore import STATUS_COMPLETE, STATUS_FAILED, STATUS_HALTED, RunStore
from lesson_engine.sentinels import SentinelBlock
from lesson_engine.trajectory import (
    KIND_CHECKPOINT,
    KIND_EMIT,
    KIND_EXTERNAL,
    KIND_QUALITY_CHECK,
    KIND_STAGE,
    KINDS,
    EditDiff,
    Trajectory,
)

OUTLINE = "course_outline"
OUTLINE_REVIEW = "course_outline_approval"
AGENT_0 = "stage-0-skill-0"
REVIEW = "course_map_review"
GATE = "quality_check_0"


@pytest.fixture
def course_job(job_dict) -> JobFile:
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
    return JobFile.from_dict(job_dict)


def _verdict(definition, failing: tuple[str, ...] = ()) -> QualityVerdict:
    return QualityVerdict(
        quality_check=definition.id,
        findings=[
            QualityFinding(
                criterion_id=c.id,
                title=c.title,
                passed=c.id not in failing,
                reason="" if c.id not in failing else f"{c.title} is missing for Unit 2",
                evidence="fake evidence",
            )
            for c in definition.criteria
        ],
        judge={"kind": "scripted"},
    )


class ScriptedJudge:
    name = "scripted"

    def __init__(self, *verdicts: QualityVerdict):
        self.queue = list(verdicts)

    def judge(self, definition, blocks, job, *, attempt):
        return self.queue.pop(0) if self.queue else _verdict(definition)


def _approve(actor="sheryl", **edits) -> ApprovalDecision:
    return ApprovalDecision(decision=APPROVE, actor=actor, edits=edits)


def _read(run_dir: Path, step_id: str) -> list[dict]:
    path = run_dir / "trajectories" / f"{step_id}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _store(result) -> RunStore:
    return RunStore.open(result.run_dir.parent, result.run_id)


# ---- the record itself ----------------------------------------------------------


def test_the_record_round_trips_and_names_its_kinds():
    block = SentinelBlock(name="course_map", type="text", payload="# Map")
    t = Trajectory.for_stage(
        run_id="r1",
        step_id=AGENT_0,
        attempt=1,
        at="2026-09-17T00:00:00+00:00",
        passed=True,
        stage_id=0,
        skill_id="0",
        skill_dir="skills/stage-0/skill-0",
        spec_docs=[{"path": "skills/stage-0/skill-0/SKILL.md", "sha256": "abc", "bytes": 3}],
        inputs={},
        outputs={"course_map": block},
        gate_rounds=[{"attempt": 1, "passed": True, "verdicts": []}],
        provider={"provider_id": "fake", "mocked": True},
    )
    again = Trajectory.from_dict(json.loads(json.dumps(t.to_dict())))
    assert again == t
    assert again.skill_version is None, "not passed here; the engine stamps it (PR 2b)"
    assert again.outputs["course_map"]["payload"] == "# Map"
    assert again.index_entry()["path"] == f"trajectories/{AGENT_0}.jsonl"
    assert KINDS == (
        KIND_STAGE,
        KIND_CHECKPOINT,
        KIND_QUALITY_CHECK,
        KIND_EMIT,
        KIND_EXTERNAL,
    )


def test_an_unknown_kind_or_zero_attempt_is_refused():
    with pytest.raises(ValueError, match="unknown trajectory kind"):
        Trajectory(run_id="r", step_id="s", kind="dream", attempt=1, at="t", status="x")
    with pytest.raises(ValueError, match="attempt must be >= 1"):
        Trajectory(run_id="r", step_id="s", kind=KIND_STAGE, attempt=0, at="t", status="x")


def test_a_checkpoint_record_keeps_both_sides_of_every_edit():
    before = SentinelBlock(name="course_map", type="text", payload="draft")
    after = SentinelBlock(name="course_map", type="text", payload="fixed by hand")
    t = Trajectory.for_checkpoint(
        run_id="r1",
        step_id=REVIEW,
        attempt=1,
        at="t",
        status="approved",
        reviewed={"course_map": before},
        verdict={"gate_id": REVIEW, "passed": True},
        decision={
            "decision": "approve",
            "actor": "sheryl",
            "edits": {"course_map": "fixed by hand"},
        },
        selected={},
        edited={"course_map": after},
    )
    assert t.edits == (EditDiff(block="course_map", before="draft", after="fixed by hand"),)
    assert t.reviewer == "sheryl"
    assert t.inputs["course_map"]["payload"] == "draft"
    assert t.outputs["course_map"]["payload"] == "fixed by hand"


# ---- the engine writes one per attempt -------------------------------------------


def test_a_course_run_leaves_a_stage_a_checkpoint_and_an_quality_check_record(
    course_job, engine_factory, registry
):
    reviewer = Reviewer({OUTLINE_REVIEW: [_approve()], REVIEW: [_approve()]})
    result = engine_factory(course_job, approvals=reviewer, quality_checker=ScriptedJudge()).start(
        course_job
    )
    assert result.status == STATUS_COMPLETE

    assert [(t["step_id"], t["kind"], t["attempt"], t["status"]) for t in result.trajectories] == [
        (OUTLINE, KIND_EXTERNAL, 1, "delivered"),
        (OUTLINE_REVIEW, KIND_CHECKPOINT, 1, "approved"),
        (AGENT_0, KIND_STAGE, 1, "passed"),
        (REVIEW, KIND_CHECKPOINT, 1, "approved"),
        (GATE, KIND_QUALITY_CHECK, 1, "passed"),
    ]
    run_json = json.loads((result.run_dir / "run.json").read_text())
    assert run_json["trajectories"] == result.trajectories

    [stage] = _read(result.run_dir, AGENT_0)
    assert stage["stage_id"] == 0 and stage["skill_id"] == "0"
    assert stage["skill_dir"] == "skills/stage-0/skill-0"
    # the version is the git seed, a digest of the skill folder's static files
    # as the pinned spec source delivered them
    assert (
        stage["skill_version"].startswith("git:")
        and len(stage["skill_version"]) == len("git:") + 12
    )
    assert run_json["skill_versions"] == {AGENT_0: stage["skill_version"]}
    assert run_json["stages"][AGENT_0]["skill_version"] == stage["skill_version"]
    assert stage["run_id"] == result.run_id
    # the full spec chain it read, pinned by SHA
    stamped = {doc["path"] for doc in stage["spec_docs"]}
    assert any(path.endswith("stage-0/skill-0/SKILL.md") for path in stamped), stamped
    assert all(len(doc["sha256"]) == 64 for doc in stage["spec_docs"])
    # the whole output block, not its name
    assert stage["outputs"]["course_map"]["payload"].strip(), "the record carries the artifact"
    assert set(stage["inputs"]) == {"course_scaffolding"}
    assert stage["verdicts"][0]["passed"] is True and stage["verdicts"][0]["verdicts"]
    assert stage["provider"]["provider_id"] and stage["provider"]["mocked"] is True
    assert stage["notes"]["calls"]["spent"] >= 1, "the ladder's call budget rides along"
    ladder = stage["notes"]["ladder"]
    assert ladder["escalation"] is None
    assert {r["kind"] for r in ladder["retry_history"]} <= {"repair_retry"}
    assert stage["notes"]["quality_feedback"] == []

    [review] = _read(result.run_dir, REVIEW)
    assert review["reviewer"] == "sheryl"
    assert review["human"]["decision"] == "approve"
    assert review["inputs"]["course_map"]["payload"] == stage["outputs"]["course_map"]["payload"]
    assert review["edits"] == []
    assert review["verdicts"][0]["gate_id"] == REVIEW
    # the human node carries the version of the skill whose output it reviewed
    assert review["skill_dir"] == stage["skill_dir"]
    assert review["skill_version"] == stage["skill_version"]
    assert review["notes"]["reviewed_step"] == AGENT_0

    [judged] = _read(result.run_dir, GATE)
    assert judged["inputs"].keys() == {"course_map"}
    assert [f["criterion_id"] for f in judged["verdicts"]] == [
        "EG0-C1",
        "EG0-C2",
        "EG0-C3",
        "EG0-C4",
        "EG0-C5",
    ]
    assert judged["notes"]["definition"]["sha256"] == registry.quality_checks[GATE].sha256
    assert judged["notes"]["judges"] == AGENT_0
    assert judged["provider"] == {"kind": "scripted"}
    assert judged["skill_dir"] == stage["skill_dir"]
    assert judged["skill_version"] == stage["skill_version"]


def test_an_edit_in_place_is_recorded_before_and_after(course_job, engine_factory):
    edited = "# World Geography\n\nUnit 1 / Lesson 1: Maps and globes -- coherence stated."
    reviewer = Reviewer(
        {OUTLINE_REVIEW: [_approve()], REVIEW: [_approve(actor="elder-snow", course_map=edited)]}
    )
    result = engine_factory(course_job, approvals=reviewer, quality_checker=ScriptedJudge()).start(
        course_job
    )
    assert result.status == STATUS_COMPLETE

    [review] = _read(result.run_dir, REVIEW)
    [diff] = review["edits"]
    assert diff["block"] == "course_map"
    assert diff["after"] == edited
    assert diff["before"] != edited and diff["before"].strip(), "the model's version is kept too"
    assert review["reviewer"] == "elder-snow"
    assert review["human"]["edits"] == {"course_map": edited}
    # the judge saw the human's version, and the record says so
    [judged] = _read(result.run_dir, GATE)
    assert judged["inputs"]["course_map"]["payload"] == edited


def test_a_halt_and_the_resume_that_settles_it_are_two_records(course_job, engine_factory):
    reviewer = Reviewer({OUTLINE_REVIEW: [_approve()]})  # REVIEW has nothing queued: halts there
    engine = engine_factory(course_job, approvals=reviewer, quality_checker=ScriptedJudge())
    halted = engine.start(course_job)
    assert halted.status == STATUS_HALTED and halted.halted_at == REVIEW
    [waiting] = _read(halted.run_dir, REVIEW)
    assert (
        waiting["status"] == "halted" and waiting["human"] is None and waiting["reviewer"] is None
    )

    reviewer.queues[REVIEW] = [_approve()]
    done = engine.resume(halted.run_id)
    assert done.status == STATUS_COMPLETE
    records = _read(done.run_dir, REVIEW)
    assert [(r["attempt"], r["status"]) for r in records] == [(1, "halted"), (2, "approved")]
    assert [r["step_id"] for r in _read(done.run_dir, AGENT_0)] == [AGENT_0], (
        "the stage did not re-run"
    )


def test_an_eval_retry_gives_agent_0_two_attempts_with_the_feedback_recorded(
    course_job, engine_factory, registry
):
    definition = registry.quality_checks[GATE]
    judge = ScriptedJudge(_verdict(definition, failing=("EG0-C2",)))
    reviewer = Reviewer({OUTLINE_REVIEW: [_approve()], REVIEW: [_approve(), _approve()]})
    result = engine_factory(course_job, approvals=reviewer, quality_checker=judge).start(course_job)
    assert result.status == STATUS_COMPLETE

    attempts = _read(result.run_dir, AGENT_0)
    assert [t["attempt"] for t in attempts] == [1, 2]
    assert attempts[0]["notes"]["quality_feedback"] == []
    assert [f["criterion_id"] for f in attempts[1]["notes"]["quality_feedback"]] == ["EG0-C2"]
    judgments = _read(result.run_dir, GATE)
    assert [(j["attempt"], j["status"]) for j in judgments] == [(1, "failed"), (2, "passed")]
    failed = [f for f in judgments[0]["verdicts"] if not f["passed"]]
    assert [f["criterion_id"] for f in failed] == ["EG0-C2"]
    assert "missing for Unit 2" in failed[0]["reason"], "the verdict carries its reason"
    assert [r["attempt"] for r in _read(result.run_dir, REVIEW)] == [1, 2]


def test_a_rejection_is_recorded_too(course_job, engine_factory):
    reviewer = Reviewer(
        {
            OUTLINE_REVIEW: [_approve()],
            REVIEW: [
                ApprovalDecision(decision="reject", actor="sheryl", notes="wrong course entirely")
            ],
        }
    )
    result = engine_factory(course_job, approvals=reviewer).start(course_job)
    assert result.status != STATUS_COMPLETE
    [review] = _read(result.run_dir, REVIEW)
    assert review["status"] == "rejected"
    assert review["human"]["notes"] == "wrong course entirely"


# ---- enforcement: no trajectory, no step -----------------------------------------


def test_a_stage_whose_record_never_lands_is_a_failed_step(course_job, engine_factory, monkeypatch):
    monkeypatch.setattr(RunStore, "write_trajectory", lambda self, trajectory: self.path)
    reviewer = Reviewer({OUTLINE_REVIEW: [_approve()], REVIEW: [_approve()]})
    result = engine_factory(course_job, approvals=reviewer).start(course_job)

    assert result.status == STATUS_FAILED
    assert result.halted_at == OUTLINE
    assert "no trajectory was recorded" in result.message
    assert "a step without a trajectory is a failed step" in result.message
    store = _store(result)
    assert store.record.stages[OUTLINE].status == STATUS_FAILED
    assert not (result.run_dir / "trajectories").exists()
    assert [e for e in store.record.history if e["event"] == "trajectory_missing"]
    assert reviewer.requests == [], "the human never saw an output the run has no record of"


def test_a_run_cannot_complete_if_a_passed_step_lost_its_record(course_job, engine_factory):
    reviewer = Reviewer({OUTLINE_REVIEW: [_approve()], REVIEW: [_approve()]})
    engine = engine_factory(course_job, approvals=reviewer, quality_checker=ScriptedJudge())
    original = engine._finish

    def lose_the_file(store, job, status, *args, **kwargs):
        (store.path / "trajectories" / f"{AGENT_0}.jsonl").unlink()
        return original(store, job, status, *args, **kwargs)

    engine._finish = lose_the_file  # type: ignore[method-assign]
    result = engine.start(course_job)

    assert result.status == STATUS_FAILED
    assert f"no trajectory on disk for passed step(s) ['{AGENT_0}']" in result.message
    assert _store(result).record.status == STATUS_FAILED


def test_the_index_is_not_trusted_the_file_is(tmp_path, course_job, engine_factory):
    reviewer = Reviewer({OUTLINE_REVIEW: [_approve()], REVIEW: [_approve()]})
    result = engine_factory(course_job, approvals=reviewer, quality_checker=ScriptedJudge()).start(
        course_job
    )
    store = _store(result)
    assert store.has_trajectory(AGENT_0, 1, KIND_STAGE)
    assert not store.has_trajectory(AGENT_0, 2)
    assert store.read_trajectories("never-ran") == []
    (result.run_dir / "trajectories" / f"{AGENT_0}.jsonl").unlink()
    assert store.record.trajectories, "the index still lists it"
    assert not store.has_trajectory(AGENT_0, 1), "but the file is what counts"


# ---- the lesson lane, end to end through the CLI ----------------------------------


def test_the_lesson_lane_records_every_step_and_the_delivery(tmp_path, job_file, capsys):
    code = cli.main(
        [
            "--job",
            str(job_file),
            "--runs-root",
            str(tmp_path / "runs"),
            "--ledger",
            str(tmp_path / "ledger.sqlite3"),
        ]
    )
    out = capsys.readouterr().out
    assert code == cli.EXIT_OK, out
    run_dir = next((tmp_path / "runs").glob("*-*"))
    run_json = json.loads((run_dir / "run.json").read_text())
    rows = run_json["trajectories"]
    kinds = {row["kind"] for row in rows}
    # The lesson lane carries Eval Gate 1 and the filming hand-off, so the
    # run records a judged step and a step the engine did not run.
    assert kinds == {KIND_STAGE, KIND_CHECKPOINT, KIND_QUALITY_CHECK, KIND_EMIT, KIND_EXTERNAL}
    for step_id, state in run_json["stages"].items():
        if state["status"] == "passed":
            assert (run_dir / "trajectories" / f"{step_id}.jsonl").is_file(), step_id
    # "emit" is both the last stage and the delivery: two kinds, one file.
    assert [t["kind"] for t in _read(run_dir, "emit")] == [KIND_STAGE, KIND_EMIT]
    [emit] = [t for t in _read(run_dir, "emit") if t["kind"] == KIND_EMIT]
    assert emit["attempt"] == 1
    assert emit["notes"]["emit"]["emitter"]
    assert set(emit["inputs"]) >= {"lms_lesson_page", "lms_record_manifest"}
    line = next(line for line in out.splitlines() if "[trajectory]" in line)
    assert f"{len(rows)} records" in line and "emit=1" in line
    # a later stage's inputs are earlier stages' approved outputs, in full
    [agent_5] = _read(run_dir, "stage-5-skill-5")
    assert set(agent_5["inputs"]) >= {"learn_it_script", "lesson_quiz_selected"}
    assert agent_5["inputs"]["learn_it_script"]["approval"], "inputs carry their approval stamp"


def test_resume_approving_helper_still_reaches_complete_with_records(job, engine_factory):
    engine = engine_factory(job, approvals=AutoApproveProvider())
    result = engine.start(job)
    result, _visited = resume_approving(engine, result)
    assert result.status == STATUS_COMPLETE
    assert all(_read(result.run_dir, row["step_id"]) for row in result.trajectories)
