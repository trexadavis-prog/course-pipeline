"""Pure zero-I/O unit tests for :mod:`lesson_engine.builder_policy`.

Pins every request-validation refusal, co-sign ordering rule, DAG transition,
and upstream-impact edge case without touching the filesystem or ``FakeLms``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from lesson_engine.builder_policy import (
    CONTRACT_VERSION,
    BuilderDagPolicy,
    parse_start_request,
)
from lesson_engine.errors import StepJobError
from lesson_engine.registry import StepRegistry

REPO_ROOT = Path(__file__).resolve().parents[1]


def _valid_payload(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "contract_version": CONTRACT_VERSION,
        "idempotency_key": "idem-001",
        "lms_course_id": "crs-01",
        "lms_lesson_id": "les-01",
        "run_id": None,
        "step_id": "stage-1-skill-1",
        "stage_id": 1,
        "track": "plan",
        "mode": "normal",
        "charge": "pipeline",
        "approval_ref": None,
        "send_back_id": None,
        "requested_by": {"lms_user_id": "usr-id", "workflow_role": "ID"},
    }
    base.update(overrides)
    return base


# =========================================================================
# parse_start_request refusals
# =========================================================================
def test_parse_start_request_accepts_valid_payload() -> None:
    req = parse_start_request(_valid_payload(run_id="run-123"))
    assert req.step_id == "stage-1-skill-1"
    assert req.run_id == "run-123"
    assert req.requested_by_role == "ID"


@pytest.mark.parametrize(
    ("bad_payload", "expected_code"),
    [
        ("not-a-mapping", "invalid_request"),
        (_valid_payload(extra_prose="forbidden"), "invalid_request"),
        ({k: v for k, v in _valid_payload().items() if k != "step_id"}, "invalid_request"),
        (_valid_payload(contract_version="v2"), "unsupported_contract_version"),
        (_valid_payload(idempotency_key="   "), "invalid_request"),
        (_valid_payload(stage_id=True), "invalid_request"),
        (_valid_payload(stage_id=99), "invalid_request"),
        (_valid_payload(track="unknown_track"), "invalid_request"),
        (_valid_payload(mode="yolo"), "invalid_request"),
        (_valid_payload(charge="free"), "invalid_request"),
        (_valid_payload(run_id="   "), "invalid_request"),
        (_valid_payload(send_back_id=123), "invalid_request"),
        (_valid_payload(charge="rerun", mode="keep_my_edits", send_back_id=None), "missing_send_back_id"),
        (_valid_payload(requested_by="not-a-dict"), "invalid_request"),
        (_valid_payload(requested_by={"lms_user_id": "", "workflow_role": "ID"}), "invalid_request"),
        (_valid_payload(approval_ref="not-a-dict"), "invalid_request"),
    ],
)
def test_parse_start_request_refusals(bad_payload: Any, expected_code: str) -> None:
    with pytest.raises(StepJobError) as exc_info:
        parse_start_request(bad_payload)
    assert exc_info.value.code == expected_code
    assert exc_info.value.status_code == 422


# =========================================================================
# BuilderDagPolicy rules
# =========================================================================
def test_builder_dag_policy_roles_cosign_and_fallbacks() -> None:
    registry = StepRegistry.load(REPO_ROOT / "registry")
    policy = BuilderDagPolicy(registry)

    assert policy.checkpoint_role(None) is None
    assert policy.checkpoint_role("nonexistent_cp") is None
    assert policy.checkpoint_role("lesson_plan_review") == "ID"
    assert policy.checkpoint_role("video_handoff") == "Video Editor"

    assert policy.checkpoint_signoff_order(None) == ()
    assert policy.checkpoint_signoff_order("nonexistent_cp") == ()
    assert policy.checkpoint_signoff_order("lesson_plan_review") == ("ID", "SME")

    # Non-cosign checkpoint needs no co_signoffs
    assert policy.validate_cosign({"checkpoint_id": "gospel_principle_selection"}) is None

    # Missing co_signoffs on lesson_plan_review is refused
    missing_err = policy.validate_cosign({"checkpoint_id": "lesson_plan_review"})
    assert missing_err is not None and "absent" in missing_err

    # Out-of-order [SME, ID] co-sign is refused
    reversed_err = policy.validate_cosign(
        {
            "checkpoint_id": "lesson_plan_review",
            "co_signoffs": {
                "required_order": ["ID", "SME"],
                "awaiting_roles": [],
                "signed": [
                    {"workflow_role": "SME"},
                    {"workflow_role": "ID"},
                ],
            },
        }
    )
    assert reversed_err is not None and "completed co-sign order" in reversed_err


def test_builder_dag_policy_unknown_pipeline_and_stage_track_fallbacks() -> None:
    registry = StepRegistry.load(REPO_ROOT / "registry")
    policy = BuilderDagPolicy(registry)

    assert policy.upstream_step_ids("stage-1-skill-1", pipeline_name="unknown") == ()
    assert policy.all_stage_ids(pipeline_name="unknown") == ()
    assert policy.join_dependencies("stage-5-skill-5", pipeline_name="unknown") == ()
    assert policy.join_dependencies("nonexistent_step") == ()
    assert policy.stage_and_track("stage-0-skill-0") == (0, "course")
    assert policy.stage_and_track("stage-3-skill-3.2") == (3, "lesson_track")
    assert policy.stage_and_track("unknown_step") == (5, "publish")
