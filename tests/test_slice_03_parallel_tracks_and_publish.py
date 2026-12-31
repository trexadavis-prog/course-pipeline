"""Course Builder Slice 3 tests: Phase-1 quiz skip, reopen_script, Track A/B join, QC ALL.

Exercises Track A (`lesson_track`), Track B (`video_track`), Phase-1 quiz skip,
Step 6 `reopen_script` stale handling, `stage-5-skill-5` Build #4 join, and
`quality_check_all` locally against :class:`tests.fake_lms.FakeLms` (every wire
payload schema-validated against ``contracts/lms-engine/v1/*.schema.json``).
Zero touches to ``host-lms``.
"""

from __future__ import annotations

import json
from pathlib import Path

from fake_lms import FakeLms, load_example
from fake_lms import step_job_request as _req
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.runtime_api import STEP_JOBS_ROUTE, create_step_job_router
from lesson_engine.step_jobs import StepJobService

REPO_ROOT = Path(__file__).resolve().parents[1]


def _build_api(
    tmp_path: Path,
    *,
    lms: FakeLms,
) -> tuple[StepJobService, TestClient]:
    service = StepJobService(
        lms_client=lms,
        runs_root=tmp_path / "runs",
        registry_path=REPO_ROOT / "registry",
        specs_root=REPO_ROOT / "specs",
    )
    app = FastAPI()
    app.include_router(create_step_job_router(lambda: service, dev_token=None))
    return service, TestClient(app)


def test_slice_3_phase_1_skips_stage_4_and_quality_check_2_with_zero_model_calls(
    tmp_path: Path,
) -> None:
    """ADR 0024: Phase-1 lessons skip Stage 4 quiz and QC2 with 0 model calls."""
    lms = FakeLms.seeded_slice_1(phase="1")
    lesson = next(iter(lms.lessons.values()))
    course_id = str(lesson["lms_course_id"])
    lesson_id = str(lesson["lms_lesson_id"])
    for step_id in ("stage-4-skill-4", "quality_check_2"):
        lms.seed_queued_step(
            course_id=course_id,
            lesson_id=lesson_id,
            step_id=step_id,
            stage_id=4,
            track="lesson_track",
        )
    _service, client = _build_api(tmp_path, lms=lms)

    r4 = client.post(
        STEP_JOBS_ROUTE,
        json=_req(
            idem="idem-p1-s4",
            course_id=course_id,
            lesson_id=lesson_id,
            run_id=None,
            step_id="stage-4-skill-4",
            stage_id=4,
            track="lesson_track",
        ),
    )
    assert r4.status_code == 202
    assert lms.events[-1]["state"] == "skipped"
    assert lms.events[-1]["counters"]["pipeline_calls"] == 0
    assert lms.events[-1]["version_id"] is None

    rqc2 = client.post(
        STEP_JOBS_ROUTE,
        json=_req(
            idem="idem-p1-qc2",
            course_id=course_id,
            lesson_id=lesson_id,
            run_id=r4.json()["run_id"],
            step_id="quality_check_2",
            stage_id=4,
            track="lesson_track",
        ),
    )
    assert rqc2.status_code == 202
    assert lms.events[-1]["state"] == "skipped"
    assert lms.events[-1]["counters"]["pipeline_calls"] == 0


def test_slice_3_reopen_script_stale_guard_stage_5_join_and_quality_check_all(
    tmp_path: Path,
) -> None:
    """Full Track A + Track B join: reopen_script blocks Stage 5 until Video Track completes."""
    lms = FakeLms.seeded_slice_1(phase="3")
    lesson = next(iter(lms.lessons.values()))
    course_id = str(lesson["lms_course_id"])
    lesson_id = str(lesson["lms_lesson_id"])

    for step_id, stage_id, track in (
        ("stage-1-skill-1.2", 1, "plan"),
        ("stage-2-skill-2", 2, "build3"),
        ("stage-3-skill-3.1", 3, "build3"),
        ("stage-3-skill-3.2", 3, "lesson_track"),
        ("stage-4-skill-4", 4, "lesson_track"),
        ("quality_check_2", 4, "lesson_track"),
        ("technical_script_edit", 2, "video_track"),
        ("video_production", 2, "video_track"),
        ("video_handoff", 2, "video_track"),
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

    service, client = _build_api(tmp_path, lms=lms)

    # 1. Run stages 1.1 -> 1.2 -> 2 -> 3.1 -> 3.2 -> 4 -> QC2
    start_11 = load_example("start_step_job.normal.json")
    start_11["lms_course_id"] = course_id
    start_11["lms_lesson_id"] = lesson_id
    start_11["run_id"] = None
    r11 = client.post(STEP_JOBS_ROUTE, json=start_11)
    assert r11.status_code == 202
    run_id = r11.json()["run_id"]

    s11_blocks = {
        b["name"]: b["markdown"]
        for b in lms.steps[(lesson_id, "stage-1-skill-1")]["working_copy"]["blocks"]
    }
    bridge_opts = json.loads(s11_blocks["gospel_bridge_options"])["options"]
    break_opts = json.loads(s11_blocks["break_proposals"])["options"]
    lms.approve_step(
        lesson_id,
        "stage-1-skill-1",
        checkpoint_id="gospel_principle_selection",
        extra_blocks=[
            {
                "name": "gospel_bridge_selected",
                "markdown": json.dumps({"version": 1, "selected": [bridge_opts[0]]}),
            },
            {
                "name": "breaks_selected",
                "markdown": json.dumps({"version": 1, "selected": break_opts[:2]}),
            },
        ],
    )

    assert (
        client.post(
            STEP_JOBS_ROUTE,
            json=_req(
                idem="idem-12",
                course_id=course_id,
                lesson_id=lesson_id,
                run_id=run_id,
                step_id="stage-1-skill-1.2",
                stage_id=1,
                track="plan",
            ),
        ).status_code
        == 202
    )
    s12_sha = lms.steps[(lesson_id, "stage-1-skill-1.2")]["working_copy"]["sha256"]
    lms.approve_step(
        lesson_id,
        "stage-1-skill-1.2",
        checkpoint_id="lesson_plan_review",
        workflow_role="SME",
        user_id="usr-sme-peter",
        co_signoffs={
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
        },
    )
    assert (
        client.post(
            STEP_JOBS_ROUTE,
            json=_req(
                idem="idem-2",
                course_id=course_id,
                lesson_id=lesson_id,
                run_id=run_id,
                step_id="stage-2-skill-2",
                stage_id=2,
                track="build3",
            ),
        ).status_code
        == 202
    )
    lms.approve_step(
        lesson_id,
        "stage-2-skill-2",
        checkpoint_id="script_review",
        workflow_role="SME",
        user_id="usr-sme-peter",
    )
    assert (
        client.post(
            STEP_JOBS_ROUTE,
            json=_req(
                idem="idem-31",
                course_id=course_id,
                lesson_id=lesson_id,
                run_id=run_id,
                step_id="stage-3-skill-3.1",
                stage_id=3,
                track="build3",
            ),
        ).status_code
        == 202
    )

    # ID selects Apply It options at apply_it_selection
    s31_blocks = {
        b["name"]: b["markdown"]
        for b in lms.steps[(lesson_id, "stage-3-skill-3.1")]["working_copy"]["blocks"]
    }
    apply_opts = json.loads(s31_blocks["apply_it_option_bank"])["options"]
    lms.approve_step(
        lesson_id,
        "stage-3-skill-3.1",
        checkpoint_id="apply_it_selection",
        extra_blocks=[
            {
                "name": "apply_it_options_selected",
                "markdown": json.dumps({"version": 1, "selected": apply_opts[:6]}),
            }
        ],
    )

    # Track A: stage-3-skill-3.2 -> apply_it_cleanup_review
    assert (
        client.post(
            STEP_JOBS_ROUTE,
            json=_req(
                idem="idem-32",
                course_id=course_id,
                lesson_id=lesson_id,
                run_id=run_id,
                step_id="stage-3-skill-3.2",
                stage_id=3,
                track="lesson_track",
            ),
        ).status_code
        == 202
    )
    assert lms.events[-1]["checkpoint_id"] == "apply_it_cleanup_review"
    lms.approve_step(
        lesson_id,
        "stage-3-skill-3.2",
        checkpoint_id="apply_it_cleanup_review",
    )

    # Track A: stage-4-skill-4 -> assessment_selection -> quality_check_2
    assert (
        client.post(
            STEP_JOBS_ROUTE,
            json=_req(
                idem="idem-4",
                course_id=course_id,
                lesson_id=lesson_id,
                run_id=run_id,
                step_id="stage-4-skill-4",
                stage_id=4,
                track="lesson_track",
            ),
        ).status_code
        == 202
    )
    assert lms.events[-1]["checkpoint_id"] == "assessment_selection"
    s4_blocks = {
        b["name"]: b["markdown"]
        for b in lms.steps[(lesson_id, "stage-4-skill-4")]["working_copy"]["blocks"]
    }
    quiz_opts = json.loads(s4_blocks["lesson_quiz_bank"])["options"]
    lms.approve_step(
        lesson_id,
        "stage-4-skill-4",
        checkpoint_id="assessment_selection",
        extra_blocks=[
            {
                "name": "lesson_quiz_selected",
                "markdown": json.dumps({"version": 1, "options": quiz_opts[:10]}),
            }
        ],
    )
    assert (
        client.post(
            STEP_JOBS_ROUTE,
            json=_req(
                idem="idem-qc2",
                course_id=course_id,
                lesson_id=lesson_id,
                run_id=run_id,
                step_id="quality_check_2",
                stage_id=4,
                track="lesson_track",
            ),
        ).status_code
        == 202
    )
    assert lms.events[-1]["state"] == "approved"

    # 2. SME triggers reopen_script at final_lesson_approval -> Track B goes stale, Track A stays approved
    reopen_sb = load_example("send_back.reopen_script.json")
    reopen_sb["lms_course_id"] = course_id
    reopen_sb["lms_lesson_id"] = lesson_id
    lms.seed_send_back(reopen_sb)

    stale_events = service.reopen_video_track(
        lms_course_id=course_id,
        lms_lesson_id=lesson_id,
        run_id=run_id,
        reopen_note_id=reopen_sb["send_back_id"],
        triggered_by_user_id="usr-sme-peter",
    )
    assert [e["step_id"] for e in stale_events] == [
        "technical_script_edit",
        "video_production",
        "video_handoff",
    ]
    assert all(e["state"] == "stale" and e["reopen_script"] is True for e in stale_events)
    assert lms.steps[(lesson_id, "stage-4-skill-4")]["state"] == "approved"

    # Reopen script emits script_reopened notification: Editor acts, Video Editor informed
    reopen_notifs = [
        n for n in lms.notifications if n["notification_type"] == "script_reopened"
    ]
    assert len(reopen_notifs) == 1
    assert reopen_notifs[0]["step_id"] == "technical_script_edit"
    assert reopen_notifs[0]["action_roles"] == ["Editor"]
    assert reopen_notifs[0]["inform_roles"] == ["Video Editor"]

    # Attempting to run stage-5-skill-5 while video_handoff is stale halts with 0 model calls
    calls_before_stale_block = lms.events[-1]["counters"]["pipeline_calls"]
    r5_blocked = client.post(
        STEP_JOBS_ROUTE,
        json=_req(
            idem="idem-5-blocked",
            course_id=course_id,
            lesson_id=lesson_id,
            run_id=run_id,
            step_id="stage-5-skill-5",
            stage_id=5,
            track="publish",
        ),
    )
    assert r5_blocked.status_code == 202
    assert lms.events[-1]["state"] == "halted"
    assert lms.events[-1]["halt"]["kind"] == "preflight"
    assert lms.events[-1]["halt"]["findings"][0]["rule"] == "stale_upstream_track"
    assert lms.events[-1]["counters"]["pipeline_calls"] == calls_before_stale_block

    # 3. Video Editor completes video_handoff with video_links -> stage-5-skill-5 succeeds!
    lms.approve_step(
        lesson_id,
        "video_handoff",
        checkpoint_id="video_handoff",
        workflow_role="Video Editor",
        user_id="usr-ve-sam",
        extra_blocks=[
            {
                "name": "video_links",
                "markdown": json.dumps(
                    {
                        "version": 1,
                        "links": [
                            {"video": "1", "url": "https://vimeo.com/123456789"},
                            {"video": "2", "url": "https://vimeo.com/987654321"},
                            {"video": "3", "url": "https://youtu.be/dQw4w9WgXcQ"},
                        ],
                    }
                ),
            }
        ],
    )

    r5 = client.post(
        STEP_JOBS_ROUTE,
        json=_req(
            idem="idem-5",
            course_id=course_id,
            lesson_id=lesson_id,
            run_id=run_id,
            step_id="stage-5-skill-5",
            stage_id=5,
            track="publish",
        ),
    )
    assert r5.status_code == 202
    ev5 = lms.events[-1]
    assert ev5["state"] == "needs_review", ev5["halt"]
    assert ev5["checkpoint_id"] == "final_course_review"
    assert ev5["workflow_role"] == "ID"
    assert ev5["version_id"] is not None

    # 4. Quality Check ALL (whole_scope=True) runs across all lesson blocks and approves
    rqca = client.post(
        STEP_JOBS_ROUTE,
        json=_req(
            idem="idem-qca",
            course_id=course_id,
            lesson_id=lesson_id,
            run_id=run_id,
            step_id="quality_check_all",
            stage_id=5,
            track="publish",
        ),
    )
    assert rqca.status_code == 202
    assert lms.events[-1]["state"] == "approved"
