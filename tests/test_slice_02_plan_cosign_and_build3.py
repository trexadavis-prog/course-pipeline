"""Course Builder Slice 2 tests: Plan co-sign (ID -> SME), QC1, Build #3 fork, cap raise.

Exercises the full Plan -> Build #3 engine path locally against
:class:`tests.fake_lms.FakeLms` (schema-validating every wire payload against
``contracts/lms-engine/v1/*.schema.json``). Zero touches to ``host-lms``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from fake_lms import FakeLms, load_example
from fake_lms import step_job_request as _req
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.runtime_api import STEP_JOBS_ROUTE, create_step_job_router
from lesson_engine.errors import StepJobError
from lesson_engine.gates.quality_check import QualityFinding, QualityVerdict
from lesson_engine.quality_checks import QualityCheckDefinition
from lesson_engine.sentinels import SentinelBlock
from lesson_engine.step_jobs import StepJobService

REPO_ROOT = Path(__file__).resolve().parents[1]


def _seed_slice_2_lms() -> tuple[FakeLms, str, str]:
    lms = FakeLms.seeded_slice_1(phase="3")
    lesson = next(iter(lms.lessons.values()))
    course_id = str(lesson["lms_course_id"])
    lesson_id = str(lesson["lms_lesson_id"])
    for step_id, stage_id, track in (
        ("stage-1-skill-1.2", 1, "plan"),
        ("stage-2-skill-2", 2, "build3"),
        ("quality_check_1", 2, "build3"),
        ("stage-3-skill-3.1", 3, "build3"),
    ):
        lms.seed_queued_step(
            course_id=course_id,
            lesson_id=lesson_id,
            step_id=step_id,
            stage_id=stage_id,
            track=track,
        )
    return lms, course_id, lesson_id


def _build_api(
    tmp_path: Path,
    *,
    lms: FakeLms,
    quality_checker_factory: Any = None,
    call_cap: int = 45,
) -> tuple[StepJobService, TestClient]:
    service = StepJobService(
        lms_client=lms,
        runs_root=tmp_path / "runs",
        registry_path=REPO_ROOT / "registry",
        specs_root=REPO_ROOT / "specs",
        quality_checker_factory=quality_checker_factory,
        call_cap=call_cap,
    )
    app = FastAPI()
    app.include_router(create_step_job_router(lambda: service, dev_token=None))
    return service, TestClient(app)


def test_slice_2_full_plan_cosign_qc1_and_build3_parallel_fork(tmp_path: Path) -> None:
    """End-to-end: 1.1 -> 1.2 (ID->SME co-sign) -> 2 -> QC1 -> 3.1 (Track A + Track B fork)."""
    lms, course_id, lesson_id = _seed_slice_2_lms()
    service, client = _build_api(tmp_path, lms=lms)

    # Step 1.1: stage-1-skill-1
    start_11 = load_example("start_step_job.normal.json")
    start_11["lms_course_id"] = course_id
    start_11["lms_lesson_id"] = lesson_id
    start_11["run_id"] = None
    r11 = client.post(STEP_JOBS_ROUTE, json=start_11)
    assert r11.status_code == 202
    run_id = r11.json()["run_id"]
    assert lms.events[-1]["checkpoint_id"] == "gospel_principle_selection"

    # ID approves gospel_principle_selection with selections
    s11_blocks = {
        b["name"]: b["markdown"]
        for b in lms.steps[(lesson_id, "stage-1-skill-1")]["working_copy"]["blocks"]
    }
    bridge_options = json.loads(s11_blocks["gospel_bridge_options"])["options"]
    break_options = json.loads(s11_blocks["break_proposals"])["options"]
    approval_11 = lms.approve_step(
        lesson_id,
        "stage-1-skill-1",
        checkpoint_id="gospel_principle_selection",
        extra_blocks=[
            {
                "name": "gospel_bridge_selected",
                "markdown": json.dumps({"version": 1, "selected": [bridge_options[0]]}),
            },
            {
                "name": "breaks_selected",
                "markdown": json.dumps({"version": 1, "selected": break_options[:2]}),
            },
        ],
    )

    # Step 1.2: stage-1-skill-1.2 -> halts at lesson_plan_review with ID->SME co_signoffs
    r12 = client.post(
        STEP_JOBS_ROUTE,
        json=_req(
            idem="idem-12",
            course_id=course_id,
            lesson_id=lesson_id,
            run_id=run_id,
            step_id="stage-1-skill-1.2",
            stage_id=1,
            track="plan",
            approval_ref=approval_11,
        ),
    )
    assert r12.status_code == 202
    ev12 = lms.events[-1]
    assert ev12["state"] == "needs_review"
    assert ev12["checkpoint_id"] == "lesson_plan_review"
    assert ev12["workflow_role"] == "ID"
    assert ev12["co_signoffs"] == {
        "required_order": ["ID", "SME"],
        "awaiting_roles": ["ID", "SME"],
        "signed": [],
    }

    # Verify upstream digest from stage-1-skill-1 was stamped into trajectory
    run_dir = service.run_dir_for(run_id)
    assert run_dir is not None
    traj_12 = [
        json.loads(line)
        for line in (run_dir / "trajectories" / "stage-1-skill-1.2.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    fetch_12 = next(e for e in traj_12 if e.get("kind") == "lms_fetch")
    assert "stage-1-skill-1" in fetch_12["upstream_digests"]

    # Attempt to start stage-2-skill-2 with INCOMPLETE co-sign (ID signed, SME awaiting)
    s12_sha = lms.steps[(lesson_id, "stage-1-skill-1.2")]["working_copy"]["sha256"]
    incomplete_cosign = {
        "required_order": ["ID", "SME"],
        "awaiting_roles": ["SME"],
        "signed": [
            {
                "workflow_role": "ID",
                "lms_user_id": "usr-id-kylee",
                "snapshot_id": "snap-lp-id-1",
                "sha256": s12_sha,
                "signed_at": "2026-12-18T01:30:00Z",
            }
        ],
    }
    incomplete_approval = {
        "checkpoint_id": "lesson_plan_review",
        "snapshot_id": "snap-lp-id-1",
        "sha256": s12_sha,
        "workflow_role": "ID",
        "approved_by": {"lms_user_id": "usr-id-kylee"},
        "approved_at": "2026-12-18T01:30:00Z",
        "reopen_script": False,
        "co_signoffs": incomplete_cosign,
        "reopen_note_id": None,
    }
    calls_before_blocked = lms.events[-1]["counters"]["pipeline_calls"]
    r2_blocked = client.post(
        STEP_JOBS_ROUTE,
        json=_req(
            idem="idem-2-blocked",
            course_id=course_id,
            lesson_id=lesson_id,
            run_id=run_id,
            step_id="stage-2-skill-2",
            stage_id=2,
            track="build3",
            approval_ref=incomplete_approval,
        ),
    )
    assert r2_blocked.status_code == 202
    assert lms.events[-1]["state"] == "halted"
    assert lms.events[-1]["halt"]["kind"] == "missing_prior_signoff"
    assert lms.events[-1]["counters"]["pipeline_calls"] == calls_before_blocked

    # SME co-signs lesson_plan_review (ID -> SME complete)
    complete_cosign = {
        "required_order": ["ID", "SME"],
        "awaiting_roles": [],
        "signed": [
            {
                "workflow_role": "ID",
                "lms_user_id": "usr-id-kylee",
                "snapshot_id": "snap-lp-id-1",
                "sha256": s12_sha,
                "signed_at": "2026-12-18T01:30:00Z",
            },
            {
                "workflow_role": "SME",
                "lms_user_id": "usr-sme-peter",
                "snapshot_id": "snap-lp-sme-2",
                "sha256": s12_sha,
                "signed_at": "2026-12-18T01:40:00Z",
            },
        ],
    }
    complete_approval = lms.approve_step(
        lesson_id,
        "stage-1-skill-1.2",
        checkpoint_id="lesson_plan_review",
        workflow_role="SME",
        user_id="usr-sme-peter",
        co_signoffs=complete_cosign,
    )

    # Step 2: stage-2-skill-2 -> passes and signals approved (ready for quality_check_1)
    r2 = client.post(
        STEP_JOBS_ROUTE,
        json=_req(
            idem="idem-2",
            course_id=course_id,
            lesson_id=lesson_id,
            run_id=run_id,
            step_id="stage-2-skill-2",
            stage_id=2,
            track="build3",
            approval_ref=complete_approval,
        ),
    )
    assert r2.status_code == 202
    ev2 = lms.events[-1]
    assert ev2["state"] == "approved"
    assert ev2["version_id"] is not None

    # Quality Check 1 -> runs judging phase and approves
    calls_before_qc1 = ev2["counters"]["pipeline_calls"]
    rqc1 = client.post(
        STEP_JOBS_ROUTE,
        json=_req(
            idem="idem-qc1",
            course_id=course_id,
            lesson_id=lesson_id,
            run_id=run_id,
            step_id="quality_check_1",
            stage_id=2,
            track="build3",
            approval_ref=None,
        ),
    )
    assert rqc1.status_code == 202
    ev_qc1 = lms.events[-1]
    assert ev_qc1["state"] == "approved"
    assert ev_qc1["counters"]["pipeline_calls"] == calls_before_qc1 + 1

    # Step 3.1: stage-3-skill-3.1 -> Build #3 fork into Track A + Track B!
    r31 = client.post(
        STEP_JOBS_ROUTE,
        json=_req(
            idem="idem-31",
            course_id=course_id,
            lesson_id=lesson_id,
            run_id=run_id,
            step_id="stage-3-skill-3.1",
            stage_id=3,
            track="build3",
            approval_ref=None,
        ),
    )
    assert r31.status_code == 202
    ev31 = lms.events[-1]
    assert ev31["state"] == "needs_review"
    assert ev31["checkpoint_id"] == "apply_it_selection"
    assert ev31["workflow_role"] == "ID"
    assert ev31["awaiting_checkpoints"] == ["apply_it_selection", "script_review"]

    # Build #3 fork emits BOTH Track A (ID) and Track B (SME) review_ready notifications
    fork_notifs = [
        n
        for n in lms.notifications
        if n["step_id"] in ("apply_it_selection", "script_review")
    ]
    assert {(n["step_id"], tuple(n["action_roles"])) for n in fork_notifs} == {
        ("apply_it_selection", ("ID",)),
        ("script_review", ("SME",)),
    }


class _FailingChecker:
    def judge(
        self,
        definition: QualityCheckDefinition,
        blocks: Mapping[str, SentinelBlock],
        job: Any,
        *,
        attempt: int,
    ) -> QualityVerdict:
        return QualityVerdict(
            quality_check=definition.id,
            findings=(
                QualityFinding(
                    criterion_id="QC1-01",
                    title="Props match script",
                    passed=False,
                    reason="Props page omits the granite hand sample.",
                    evidence="Hold up the granite sample.",
                ),
            ),
        )


def test_slice_2_quality_check_1_fail_emits_halted_with_findings(tmp_path: Path) -> None:
    lms, course_id, lesson_id = _seed_slice_2_lms()
    _service, client = _build_api(
        tmp_path,
        lms=lms,
        quality_checker_factory=_FailingChecker,
    )

    resp = client.post(
        STEP_JOBS_ROUTE,
        json=_req(
            idem="idem-qc1-fail",
            course_id=course_id,
            lesson_id=lesson_id,
            run_id=None,
            step_id="quality_check_1",
            stage_id=2,
            track="build3",
            approval_ref=None,
        ),
    )
    assert resp.status_code == 202
    ev = lms.events[-1]
    assert ev["state"] == "halted"
    assert ev["halt"]["kind"] == "quality_check_failed"
    assert ev["halt"]["findings"][0]["rule"] == "QC1-01"
    assert ev["halt"]["findings"][0]["source"] == "quality_check"
    assert ev["halt"]["findings"][0]["quote"] == "Hold up the granite sample."


def test_slice_2_raise_call_cap_unblocks_lesson(tmp_path: Path) -> None:
    """ADR 0020: raising the lesson call cap unblocks subsequent step jobs."""
    lms, course_id, lesson_id = _seed_slice_2_lms()
    service, client = _build_api(tmp_path, lms=lms, call_cap=1)

    req1 = load_example("start_step_job.normal.json")
    req1["lms_course_id"] = course_id
    req1["lms_lesson_id"] = lesson_id
    req1["run_id"] = None
    assert client.post(STEP_JOBS_ROUTE, json=req1).status_code == 202

    # Second pipeline call hits cap (1 of 1) -> 409 call_cap_reached
    blocked = client.post(
        STEP_JOBS_ROUTE,
        json=_req(
            idem="idem-cap-hit",
            course_id=course_id,
            lesson_id=lesson_id,
            run_id=None,
            step_id="quality_check_1",
            stage_id=2,
            track="build3",
            approval_ref=None,
        ),
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "call_cap_reached"

    # Invalid cap raise refused
    with pytest.raises(StepJobError, match="greater than current"):
        service.raise_call_cap(lesson_id, 1)

    # Raising cap to 10 unblocks the lesson
    updated = service.raise_call_cap(lesson_id, 10)
    assert updated["call_cap"] == 10
    unblocked = client.post(
        STEP_JOBS_ROUTE,
        json=_req(
            idem="idem-after-raise",
            course_id=course_id,
            lesson_id=lesson_id,
            run_id=None,
            step_id="quality_check_1",
            stage_id=2,
            track="build3",
            approval_ref=None,
        ),
    )
    assert unblocked.status_code == 202
    assert lms.events[-1]["counters"]["call_cap"] == 10
