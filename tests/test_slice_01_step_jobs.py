"""Course Builder Slice 1 tests: path=builder, LmsClient, StepJobService, /step-jobs.

Exercises the full engine side of ``docs/build-spec/slice-01-one-lesson-step.md``
locally against :class:`tests.fake_lms.FakeLms` (which validates every request
and response against ``contracts/lms-engine/v1/*.schema.json``). Zero writes to
``host-lms``, zero cloud calls, zero real LLM calls.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
import requests
from fake_lms import FakeLms, load_example, validate_contract
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.runtime_api import (
    BUILDER_DEV_TOKEN_HEADER,
    STEP_JOBS_ROUTE,
    create_step_job_router,
)
from lesson_engine.approvals import FileApprovalProvider
from lesson_engine.config import load_config
from lesson_engine.engine import Engine
from lesson_engine.errors import JobFileError, LmsClientError
from lesson_engine.job import (
    PATH_BUILDER,
    PATH_NOTION,
    JobFile,
    LessonIdentity,
    RunOptions,
    SourceBundle,
)
from lesson_engine.lms_client import (
    CONTRACT_VERSION,
    CallbackSender,
    HttpLmsClient,
    canonical_blocks_sha256,
)
from lesson_engine.step_jobs import StepJobService

REPO_ROOT = Path(__file__).resolve().parents[1]


# =========================================================================
# 1. RunOptions.path + ADR 0022 TeamsNotifier suppression
# =========================================================================
def test_run_options_path_defaults_to_notion_and_accepts_builder() -> None:
    default = RunOptions.from_dict({})
    assert default.path == PATH_NOTION
    assert default.to_dict()["path"] == "notion"

    builder = RunOptions.from_dict({"path": "builder"})
    assert builder.path == PATH_BUILDER
    assert builder.to_dict()["path"] == "builder"

    with pytest.raises(JobFileError, match=r"options\.path"):
        RunOptions.from_dict({"path": "invalid"})


def test_builder_path_suppresses_review_delivery_on_engine_halt(tmp_path: Path) -> None:
    """ADR 0022: path='builder' never calls ReviewDelivery / TeamsNotifier."""
    delivery = MagicMock()
    job = JobFile(
        lesson=LessonIdentity(
            unit="unit-01-earth",
            lesson_id="u01-l01-layers",
            phase="3",
            lesson_type="standard",
            title="Layers of the Earth",
            lesson_number=1,
            subject="SCI",
        ),
        source_bundle=SourceBundle(kind="inline", location="Earth systems notes."),
        options=RunOptions(
            spec_source=f"local:{REPO_ROOT / 'specs'}",
            model="mock",
            dry_run_emit=True,
            path=PATH_BUILDER,
        ),
    )
    engine = Engine.build(
        job,
        config=load_config(),
        registry_path=REPO_ROOT / "registry",
        runs_root=tmp_path / "runs",
        approvals=lambda store: FileApprovalProvider(store.path / "approvals"),
        review_delivery=delivery,
        ledger_path=tmp_path / "ledger.sqlite3",
    )
    result = engine.start(job)
    assert result.halted_at == "gospel_principle_selection"
    delivery.deliver.assert_not_called()


# =========================================================================
# 2. Canonical SHA-256 + HttpLmsClient + CallbackSender
# =========================================================================
def test_canonical_blocks_sha256_matches_contract_examples() -> None:
    for example_name in ("add_version.request.json", "course_map.sample.json"):
        data = load_example(example_name)
        assert canonical_blocks_sha256(data["blocks"]) == data["sha256"]


def _mock_response(
    status_code: int = 200,
    json_body: Any = None,
    text: str | None = None,
) -> MagicMock:
    resp = MagicMock(spec=requests.Response)
    resp.status_code = status_code
    if text is not None:
        resp.text = text
    elif json_body is not None:
        resp.text = json.dumps(json_body)
    else:
        resp.text = ""
    if json_body is not None:
        resp.json.return_value = json_body
    else:
        resp.json.side_effect = ValueError("no json")
    return resp


def test_http_lms_client_calls_all_seven_endpoints_with_auth_header() -> None:
    session = MagicMock(spec=requests.Session)
    session.request.return_value = _mock_response(200, {"ok": True})
    client = HttpLmsClient("https://lms.example.org/", token="secret-bot-token", session=session)

    assert client.get_lesson_identity("les-1") == {"ok": True}
    assert client.get_course_map("crs-1") == {"ok": True}
    assert client.get_step_current("les-1", "stage-1-skill-1") == {"ok": True}
    assert client.get_send_back("sb-1") == {"ok": True}
    assert client.add_version("les-1", "stage-1-skill-1", {"blocks": []}) == {"ok": True}
    client.post_step_job_event({"seq": 1})
    client.post_review_notification({"notification_type": "review_ready"})

    assert session.request.call_count == 7
    first_kwargs = session.request.call_args_list[0].kwargs
    assert first_kwargs["headers"]["Authorization"] == "Bearer secret-bot-token"
    last_args = session.request.call_args_list[-1].args
    assert last_args == ("POST", "https://lms.example.org/builder/engine/review-notifications")


def test_http_lms_client_error_handling() -> None:
    with pytest.raises(LmsClientError, match="non-empty"):
        HttpLmsClient("   ")

    session = MagicMock(spec=requests.Session)
    client = HttpLmsClient("https://lms.example.org", session=session)

    session.request.side_effect = requests.ConnectionError("boom")
    with pytest.raises(LmsClientError, match="ConnectionError"):
        client.get_lesson_identity("les-1")

    session.request.side_effect = None
    session.request.return_value = _mock_response(503, {"error": "down"})
    with pytest.raises(LmsClientError, match="HTTP 503"):
        client.get_lesson_identity("les-1")

    session.request.return_value = _mock_response(200, text="not-json")
    with pytest.raises(LmsClientError, match="non-JSON"):
        client.get_lesson_identity("les-1")

    session.request.return_value = _mock_response(200, json_body=["not", "a", "dict"])
    with pytest.raises(LmsClientError, match="non-object"):
        client.get_lesson_identity("les-1")


def test_callback_sender_retries_and_increments_monotonic_seq() -> None:
    lms = FakeLms.seeded_slice_1()
    attempts = 0
    real_post = lms.post_step_job_event

    def flaky_post(payload: dict[str, Any]) -> None:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise LmsClientError("transient timeout", status_code=504)
        real_post(payload)

    lms.post_step_job_event = flaky_post  # type: ignore[method-assign]
    sleeps: list[float] = []
    sender = CallbackSender(client=lms, max_attempts=3, backoff_seconds=0.01, sleep=sleeps.append)

    sample = load_example("step_job_event.running.json")
    emitted = sender.emit(sample)
    assert emitted["seq"] == 1
    assert sender.last_seq == 1
    assert len(sleeps) == 1
    assert attempts == 2

    # Exhausting all retries raises LmsClientError
    def always_fail(_payload: dict[str, Any]) -> None:
        raise LmsClientError("still down", status_code=503)

    lms.post_step_job_event = always_fail  # type: ignore[method-assign]
    with pytest.raises(LmsClientError, match="still down"):
        sender.emit(sample)


# =========================================================================
# 3. End-to-end Slice 1 StepJobService + FastAPI routes against FakeLms
# =========================================================================
def _build_api(
    tmp_path: Path,
    *,
    phase: str = "3",
    dev_token: str | None = "dev-secret-123",  # noqa: S107
    call_cap: int = 45,
    rerun_budget: int = 20,
) -> tuple[FakeLms, StepJobService, TestClient]:
    lms = FakeLms.seeded_slice_1(phase=phase)
    service = StepJobService(
        lms_client=lms,
        runs_root=tmp_path / "runs",
        registry_path=REPO_ROOT / "registry",
        specs_root=REPO_ROOT / "specs",
        call_cap=call_cap,
        rerun_budget=rerun_budget,
    )
    app = FastAPI()
    app.include_router(create_step_job_router(lambda: service, dev_token=dev_token))
    return lms, service, TestClient(app)


def _start_request(lms: FakeLms, **overrides: Any) -> dict[str, Any]:
    lesson = next(iter(lms.lessons.values()))
    req = load_example("start_step_job.normal.json")
    req["lms_course_id"] = lesson["lms_course_id"]
    req["lms_lesson_id"] = lesson["lms_lesson_id"]
    req["run_id"] = None
    req.update(overrides)
    return req


def test_slice_1_normal_start_fetches_runs_writes_version_and_reaches_needs_review(
    tmp_path: Path,
) -> None:
    lms, service, client = _build_api(tmp_path)
    req = _start_request(lms)
    headers = {BUILDER_DEV_TOKEN_HEADER: "dev-secret-123"}

    resp = client.post(STEP_JOBS_ROUTE, json=req, headers=headers)
    assert resp.status_code == 202
    receipt = resp.json()
    assert receipt["contract_version"] == CONTRACT_VERSION
    assert receipt["state"] == "queued"
    step_job_id = receipt["step_job_id"]
    run_id = receipt["run_id"]

    # Monotonic seq callbacks ending at needs_review / gospel_principle_selection
    seqs = [e["seq"] for e in lms.events]
    assert seqs == list(range(1, len(seqs) + 1))
    states = [e["state"] for e in lms.events]
    assert states[0] == "queued"
    assert "running" in states
    assert states[-1] == "needs_review"

    final_event = lms.events[-1]
    assert final_event["checkpoint_id"] == "gospel_principle_selection"
    assert final_event["workflow_role"] == "ID"
    assert final_event["awaiting_checkpoints"] == ["gospel_principle_selection"]
    assert final_event["version_id"] == "ver-0001"
    assert final_event["counters"]["pipeline_calls"] >= 1
    assert final_event["counters"]["reruns_used"] == 0

    # Role-targeted review_ready notification emitted for ID
    assert len(lms.notifications) == 1
    notif = lms.notifications[0]
    assert notif["notification_type"] == "review_ready"
    assert notif["step_id"] == "gospel_principle_selection"
    assert notif["action_roles"] == ["ID"]
    assert notif["inform_roles"] == []

    # Append-only version stored in FakeLms and initialized working_copy
    lesson_id = req["lms_lesson_id"]
    versions = lms.versions[(lesson_id, "stage-1-skill-1")]
    assert len(versions) == 1
    assert versions[0]["source"]["stage_id"] == 1
    assert versions[0]["source"]["skill_id"] == "1"
    assert versions[0]["source"]["spec_sha"]
    assert lms.steps[(lesson_id, "stage-1-skill-1")]["working_copy"] is not None

    # Fresh fetch digest stamped in trajectories/stage-1-skill-1.jsonl (ADR 0012 §2)
    run_dir = service.run_dir_for(run_id)
    assert run_dir is not None
    traj_file = run_dir / "trajectories" / "stage-1-skill-1.jsonl"
    assert traj_file.exists()
    traj_lines = [json.loads(ln) for ln in traj_file.read_text(encoding="utf-8").splitlines()]
    fetch_entry = next(entry for entry in traj_lines if entry.get("kind") == "lms_fetch")
    assert fetch_entry["course_map_sha256"] == lms.course_maps[req["lms_course_id"]]["sha256"]

    # approval_ref mirrored into run approvals/
    mirrored = run_dir / "approvals" / "course_map_review.json"
    assert mirrored.exists()
    assert json.loads(mirrored.read_text(encoding="utf-8"))["approval_ref"]["snapshot_id"] == (
        req["approval_ref"]["snapshot_id"]
    )

    # GET /step-jobs/{id} returns schema-valid step_job_status
    status_resp = client.get(f"{STEP_JOBS_ROUTE}/{step_job_id}", headers=headers)
    assert status_resp.status_code == 200
    status_body = status_resp.json()
    validate_contract("step_job_status.schema.json", status_body)
    assert status_body["state"] == "needs_review"

    # Duplicate idempotency_key returns 200 already_running without re-running
    dup_resp = client.post(STEP_JOBS_ROUTE, json=req, headers=headers)
    assert dup_resp.status_code == 200
    assert dup_resp.json()["already_running"] is True
    assert len(lms.versions[(lesson_id, "stage-1-skill-1")]) == 1


def test_slice_1_send_back_rerun_charges_rerun_budget_and_preserves_working_copy(
    tmp_path: Path,
) -> None:
    lms, _service, client = _build_api(tmp_path)
    headers = {BUILDER_DEV_TOKEN_HEADER: "dev-secret-123"}

    first_req = _start_request(lms, idempotency_key="idem-first-001")
    first_resp = client.post(STEP_JOBS_ROUTE, json=first_req, headers=headers)
    assert first_resp.status_code == 202
    run_id = first_resp.json()["run_id"]
    pipeline_calls_after_first = lms.events[-1]["counters"]["pipeline_calls"]

    # ID edits working copy in place
    lesson_id = first_req["lms_lesson_id"]
    edited_blocks = [
        {"name": "learn_it_script", "markdown": "ID-edited script opening sentence."}
    ]
    edited_wc = lms.edit_working_copy(lesson_id, "stage-1-skill-1", edited_blocks)

    # ID sends back with keep_my_edits
    sb = load_example("send_back.json")
    sb["lms_course_id"] = first_req["lms_course_id"]
    sb["lms_lesson_id"] = lesson_id
    sb["target_step_id"] = "stage-1-skill-1"
    sb["from_checkpoint_id"] = "gospel_principle_selection"
    lms.seed_send_back(sb)

    rerun_req = _start_request(
        lms,
        idempotency_key="idem-rerun-002",
        run_id=run_id,
        mode="keep_my_edits",
        charge="rerun",
        approval_ref=None,
        send_back_id=sb["send_back_id"],
    )
    rerun_resp = client.post(STEP_JOBS_ROUTE, json=rerun_req, headers=headers)
    assert rerun_resp.status_code == 202
    assert rerun_resp.json()["run_id"] == run_id

    # Version 2 added; ID's working_copy untouched (ADR 0013 §3)
    versions = lms.versions[(lesson_id, "stage-1-skill-1")]
    assert len(versions) == 2
    assert lms.steps[(lesson_id, "stage-1-skill-1")]["working_copy"]["sha256"] == edited_wc["sha256"]

    # Re-run charged rerun_budget, NOT pipeline_calls
    final_counters = lms.events[-1]["counters"]
    assert final_counters["reruns_used"] == 1
    assert final_counters["pipeline_calls"] == pipeline_calls_after_first


def test_slice_1_rerun_budget_and_call_cap_exhaustion_return_409(tmp_path: Path) -> None:
    lms, _service, client = _build_api(tmp_path, rerun_budget=0, call_cap=0)
    headers = {BUILDER_DEV_TOKEN_HEADER: "dev-secret-123"}

    cap_resp = client.post(
        STEP_JOBS_ROUTE,
        json=_start_request(lms, idempotency_key="idem-cap"),
        headers=headers,
    )
    assert cap_resp.status_code == 409
    assert cap_resp.json()["error"]["code"] == "call_cap_reached"
    assert cap_resp.json()["error"]["reference"].startswith("ref-")

    rerun_resp = client.post(
        STEP_JOBS_ROUTE,
        json=_start_request(
            lms,
            idempotency_key="idem-rerun-cap",
            mode="fresh",
            charge="rerun",
            approval_ref=None,
            send_back_id="sb-999",
        ),
        headers=headers,
    )
    assert rerun_resp.status_code == 409
    assert rerun_resp.json()["error"]["code"] == "rerun_budget_used_up"


def test_slice_1_auth_401_unknown_404_and_validation_422(tmp_path: Path) -> None:
    lms, _service, client = _build_api(tmp_path, dev_token="top-secret")
    req = _start_request(lms)

    # Missing / wrong dev token -> 401
    assert client.post(STEP_JOBS_ROUTE, json=req).status_code == 401
    assert (
        client.get(
            f"{STEP_JOBS_ROUTE}/sjob-unknown",
            headers={BUILDER_DEV_TOKEN_HEADER: "wrong"},
        ).status_code
        == 401
    )

    headers = {BUILDER_DEV_TOKEN_HEADER: "top-secret"}
    # Unknown step_job_id -> 404
    not_found = client.get(f"{STEP_JOBS_ROUTE}/sjob-does-not-exist", headers=headers)
    assert not_found.status_code == 404
    assert not_found.json()["error"]["code"] == "step_job_not_found"

    # Inline prose / unknown field -> 422 (IDs-only rule, ADR 0015 §1)
    bad_prose = dict(req, reviewer_notes="inline prose forbidden")
    assert client.post(STEP_JOBS_ROUTE, json=bad_prose, headers=headers).status_code == 422

    # Bad contract_version -> 422
    bad_ver = dict(req, contract_version="v99")
    assert client.post(STEP_JOBS_ROUTE, json=bad_ver, headers=headers).status_code == 422

    # Rerun without send_back_id -> 422
    bad_rerun = dict(req, mode="keep_my_edits", charge="rerun", send_back_id=None)
    assert client.post(STEP_JOBS_ROUTE, json=bad_rerun, headers=headers).status_code == 422


def test_slice_1_halts_cleanly_on_hash_mismatch_and_lms_fetch_error(tmp_path: Path) -> None:
    lms, _service, client = _build_api(tmp_path, dev_token=None)
    req = _start_request(lms, idempotency_key="idem-bad-hash")

    # Tamper with stored course_map sha256 to trigger preflight input_hash_mismatch halt
    lms.course_maps[req["lms_course_id"]]["sha256"] = "0" * 64
    resp = client.post(STEP_JOBS_ROUTE, json=req)
    assert resp.status_code == 202
    assert lms.events[-1]["state"] == "halted"
    assert lms.events[-1]["halt"]["kind"] == "preflight"
    assert lms.events[-1]["halt"]["findings"][0]["rule"] == "input_hash_mismatch"
    assert lms.events[-1]["counters"]["pipeline_calls"] == 0

    # Missing lesson triggers engine_error / lms_fetch_failed halt with 0 model calls
    missing_req = _start_request(lms, idempotency_key="idem-missing", lms_lesson_id="les-missing")
    resp2 = client.post(STEP_JOBS_ROUTE, json=missing_req)
    assert resp2.status_code == 202
    assert lms.events[-1]["state"] == "halted"
    assert lms.events[-1]["halt"]["kind"] == "engine_error"
    assert lms.events[-1]["halt"]["findings"][0]["rule"] == "lms_fetch_failed"


def test_slice_1_mirrors_reopen_script_note_on_approval_ref(tmp_path: Path) -> None:
    lms, service, client = _build_api(tmp_path, dev_token=None)
    reopen_sb = load_example("send_back.reopen_script.json")
    reopen_sb["lms_course_id"] = next(iter(lms.course_maps))
    reopen_sb["lms_lesson_id"] = next(iter(lms.lessons))
    lms.seed_send_back(reopen_sb)

    req = _start_request(lms, idempotency_key="idem-reopen")
    req["approval_ref"]["reopen_script"] = True
    req["approval_ref"]["reopen_note_id"] = reopen_sb["send_back_id"]

    resp = client.post(STEP_JOBS_ROUTE, json=req)
    assert resp.status_code == 202
    run_id = resp.json()["run_id"]
    run_dir = service.run_dir_for(run_id)
    assert run_dir is not None
    mirrored = json.loads(
        (run_dir / "approvals" / "course_map_review.json").read_text(
            encoding="utf-8"
        )
    )
    assert mirrored["reopen_note"]["send_back_id"] == reopen_sb["send_back_id"]
