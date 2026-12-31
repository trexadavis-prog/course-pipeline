"""Course Builder Slice 4 (Course Lane) & Slice 5 (Upstream Edits After Approval) tests.

- Slice 4: `stage-0-skill-0` -> `course_map_review` (`ID -> SME` co-sign) -> `quality_check_0`.
- Slice 5: DAG-computed upstream edit impact (`compute_impacted_steps`) & `mark_downstream_stale`.

All wire payloads validated against ``contracts/lms-engine/v1/*.schema.json`` via
:class:`tests.fake_lms.FakeLms`. Zero touches to ``host-lms``.
"""

from __future__ import annotations

from pathlib import Path

from fake_lms import FakeLms
from fake_lms import step_job_request as _req
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.runtime_api import STEP_JOBS_ROUTE, create_step_job_router
from lesson_engine.step_jobs import StepJobService

REPO_ROOT = Path(__file__).resolve().parents[1]


def _build_api(tmp_path: Path, *, lms: FakeLms) -> tuple[StepJobService, TestClient]:
    service = StepJobService(
        lms_client=lms,
        runs_root=tmp_path / "runs",
        registry_path=REPO_ROOT / "registry",
        specs_root=REPO_ROOT / "specs",
    )
    app = FastAPI()
    app.include_router(create_step_job_router(lambda: service, dev_token=None))
    return service, TestClient(app)


# =========================================================================
# Slice 4: Course Lane (stage-0-skill-0 -> ID -> SME co-sign -> quality_check_0)
# =========================================================================
def test_slice_4_course_lane_stage_0_cosign_and_quality_check_0(tmp_path: Path) -> None:
    lms = FakeLms.seeded_slice_1(phase="3")
    lesson = next(iter(lms.lessons.values()))
    course_id = str(lesson["lms_course_id"])
    lesson_id = str(lesson["lms_lesson_id"])

    for step_id in ("stage-0-skill-0", "quality_check_0"):
        lms.seed_queued_step(
            course_id=course_id,
            lesson_id=lesson_id,
            step_id=step_id,
            stage_id=0,
            track="course",
        )

    _service, client = _build_api(tmp_path, lms=lms)

    # 1. Run stage-0-skill-0 -> halts at course_map_review with ID->SME co_signoffs
    r0 = client.post(
        STEP_JOBS_ROUTE,
        json=_req(
            idem="idem-s0",
            course_id=course_id,
            lesson_id=lesson_id,
            run_id=None,
            step_id="stage-0-skill-0",
            stage_id=0,
            track="course",
        ),
    )
    assert r0.status_code == 202
    run_id = r0.json()["run_id"]
    ev0 = lms.events[-1]
    assert ev0["state"] == "needs_review"
    assert ev0["checkpoint_id"] == "course_map_review"
    assert ev0["workflow_role"] == "ID"
    assert ev0["co_signoffs"] == {
        "required_order": ["ID", "SME"],
        "awaiting_roles": ["ID", "SME"],
        "signed": [],
    }
    assert ev0["version_id"] is not None

    # 2. Attempting quality_check_0 before SME co-signs halts with missing_prior_signoff (0 calls)
    s0_sha = lms.steps[(lesson_id, "stage-0-skill-0")]["working_copy"]["sha256"]
    calls_before = ev0["counters"]["pipeline_calls"]
    incomplete_ref = {
        "checkpoint_id": "course_map_review",
        "snapshot_id": "snap-cm-id-1",
        "sha256": s0_sha,
        "workflow_role": "ID",
        "approved_by": {"lms_user_id": "usr-id-kylee"},
        "approved_at": "2026-12-18T01:00:00Z",
        "reopen_script": False,
        "co_signoffs": {
            "required_order": ["ID", "SME"],
            "awaiting_roles": ["SME"],
            "signed": [
                {
                    "workflow_role": "ID",
                    "lms_user_id": "usr-id-kylee",
                    "snapshot_id": "snap-cm-id-1",
                    "sha256": s0_sha,
                    "signed_at": "2026-12-18T01:00:00Z",
                }
            ],
        },
        "reopen_note_id": None,
    }
    rqc0_blocked = client.post(
        STEP_JOBS_ROUTE,
        json=_req(
            idem="idem-qc0-blocked",
            course_id=course_id,
            lesson_id=lesson_id,
            run_id=run_id,
            step_id="quality_check_0",
            stage_id=0,
            track="course",
            approval_ref=incomplete_ref,
        ),
    )
    assert rqc0_blocked.status_code == 202
    assert lms.events[-1]["state"] == "halted"
    assert lms.events[-1]["halt"]["kind"] == "missing_prior_signoff"
    assert lms.events[-1]["counters"]["pipeline_calls"] == calls_before

    # 3. ID -> SME co-sign completes -> quality_check_0 runs and approves
    complete_ref = lms.approve_step(
        lesson_id,
        "stage-0-skill-0",
        checkpoint_id="course_map_review",
        workflow_role="SME",
        user_id="usr-sme-peter",
        co_signoffs={
            "required_order": ["ID", "SME"],
            "awaiting_roles": [],
            "signed": [
                {
                    "workflow_role": "ID",
                    "lms_user_id": "usr-id-kylee",
                    "snapshot_id": "snap-cm-id-1",
                    "sha256": s0_sha,
                    "signed_at": "2026-12-18T01:00:00Z",
                },
                {
                    "workflow_role": "SME",
                    "lms_user_id": "usr-sme-peter",
                    "snapshot_id": "snap-cm-sme-2",
                    "sha256": s0_sha,
                    "signed_at": "2026-12-18T01:15:00Z",
                },
            ],
        },
    )
    rqc0 = client.post(
        STEP_JOBS_ROUTE,
        json=_req(
            idem="idem-qc0",
            course_id=course_id,
            lesson_id=lesson_id,
            run_id=run_id,
            step_id="quality_check_0",
            stage_id=0,
            track="course",
            approval_ref=complete_ref,
        ),
    )
    assert rqc0.status_code == 202
    assert lms.events[-1]["state"] == "approved"
    assert lms.events[-1]["counters"]["pipeline_calls"] == calls_before + 1


# =========================================================================
# Slice 5: Upstream Edits After Approval (ADR 0013)
# =========================================================================
def test_slice_5_compute_impacted_steps_and_mark_downstream_stale(tmp_path: Path) -> None:
    lms = FakeLms.seeded_slice_1(phase="3")
    lesson = next(iter(lms.lessons.values()))
    course_id = str(lesson["lms_course_id"])
    lesson_id = str(lesson["lms_lesson_id"])

    for step_id, stage_id, track in (
        ("stage-1-skill-1.2", 1, "plan"),
        ("stage-2-skill-2", 2, "build3"),
        ("quality_check_1", 2, "build3"),
        ("stage-3-skill-3.1", 3, "build3"),
        ("stage-3-skill-3.2", 3, "lesson_track"),
        ("stage-4-skill-4", 4, "lesson_track"),
        ("quality_check_2", 4, "lesson_track"),
        ("stage-5-skill-5", 5, "publish"),
        ("quality_check_all", 5, "publish"),
    ):
        lms.seed_queued_step(
            course_id=course_id,
            lesson_id=lesson_id,
            step_id=step_id,
            stage_id=stage_id,
            track=track,
        )

    service, _client = _build_api(tmp_path, lms=lms)

    # Editing learn_it_script in Phase 3 transitively impacts all downstream stages & QCs
    p3_impacted = service.compute_impacted_steps(
        "stage-1-skill-1", ["learn_it_script"], phase="3"
    )
    assert p3_impacted == [
        "stage-1-skill-1.2",
        "stage-2-skill-2",
        "quality_check_1",
        "stage-3-skill-3.1",
        "stage-3-skill-3.2",
        "stage-4-skill-4",
        "quality_check_2",
        "stage-5-skill-5",
        "quality_check_all",
    ]

    # In Phase 1, Stage 4 quiz and QC2 are excluded from impacted steps
    p1_impacted = service.compute_impacted_steps(
        "stage-1-skill-1", ["learn_it_script"], phase="1"
    )
    assert "stage-4-skill-4" not in p1_impacted
    assert "quality_check_2" not in p1_impacted
    assert "stage-5-skill-5" in p1_impacted

    # Editing an unconsumed block impacts nothing
    assert service.compute_impacted_steps("stage-1-skill-1", ["vocabulary_terms"], phase="3") == []

    # mark_downstream_stale emits schema-valid state="stale" events for each impacted step
    stale_events = service.mark_downstream_stale(
        lms_course_id=course_id,
        lms_lesson_id=lesson_id,
        run_id="20261218T020000Z-upstream1",
        edited_step_id="stage-2-skill-2",
        edited_blocks=["scripts_page"],
        triggered_by_user_id="usr-id-kylee",
        notes="Tightened Segment 2 transition wording.",
        phase="3",
    )
    assert [e["step_id"] for e in stale_events] == [
        "quality_check_1",
        "stage-3-skill-3.1",
        "stage-5-skill-5",
        "quality_check_all",
    ]
    assert all(e["state"] == "stale" for e in stale_events)
    assert all(
        e["stale_reason"]["notes"] == "Tightened Segment 2 transition wording."
        for e in stale_events
    )
    assert lms.steps[(lesson_id, "stage-3-skill-3.1")]["state"] == "stale"
    # Stage 4 does not depend on scripts_page, so it was NOT marked stale
    assert lms.steps[(lesson_id, "stage-4-skill-4")]["state"] == "queued"
