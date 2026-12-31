"""The run/stage state machine: every transition in the cross-product, pinned.

These tests are the executable form of the two lifecycle invariants:

- a terminal run status can only re-enter ``running`` (resume), never move
  terminal-to-terminal;
- a ``passed`` stage can never become ``failed`` directly -- resume trusts
  ``passed``, so invalidation must go through the send-back reset to
  ``pending``.
"""

import json

import pytest

from lesson_engine.runstate import (
    RUN_TRANSITIONS,
    STAGE_TRANSITIONS,
    IllegalTransition,
    RunStatus,
    StageStatus,
    ensure_run_transition,
    ensure_stage_transition,
)
from lesson_engine.runstore import (
    STATUS_COMPLETE,
    STATUS_FAILED,
    STATUS_HALTED,
    STATUS_PASSED,
    STATUS_PENDING,
    STATUS_RUNNING,
    STATUS_SKIPPED,
    RunRecord,
    StageState,
)

RUN = list(RunStatus)
STAGE = list(StageStatus)

# The full legal sets, written out by hand so a change to the tables in
# runstate.py has to be made twice, deliberately.
LEGAL_RUN = {
    (RunStatus.RUNNING, RunStatus.RUNNING),
    (RunStatus.RUNNING, RunStatus.COMPLETE),
    (RunStatus.RUNNING, RunStatus.FAILED),
    (RunStatus.RUNNING, RunStatus.HALTED),
    (RunStatus.RUNNING, RunStatus.REJECTED),
    (RunStatus.COMPLETE, RunStatus.RUNNING),
    (RunStatus.FAILED, RunStatus.RUNNING),
    (RunStatus.HALTED, RunStatus.RUNNING),
    (RunStatus.REJECTED, RunStatus.RUNNING),
}

LEGAL_STAGE = {
    (StageStatus.PENDING, StageStatus.PENDING),
    (StageStatus.PENDING, StageStatus.PASSED),
    (StageStatus.PENDING, StageStatus.FAILED),
    (StageStatus.PENDING, StageStatus.SKIPPED),
    (StageStatus.FAILED, StageStatus.PENDING),
    (StageStatus.FAILED, StageStatus.PASSED),
    (StageStatus.FAILED, StageStatus.FAILED),
    (StageStatus.PASSED, StageStatus.PENDING),
    (StageStatus.PASSED, StageStatus.PASSED),
    (StageStatus.SKIPPED, StageStatus.PENDING),
    (StageStatus.SKIPPED, StageStatus.SKIPPED),
}


@pytest.mark.parametrize("current", RUN)
@pytest.mark.parametrize("new", RUN)
def test_run_transition_cross_product(current, new):
    if (current, new) in LEGAL_RUN:
        assert ensure_run_transition(current, new) is new
    else:
        with pytest.raises(IllegalTransition):
            ensure_run_transition(current, new)


@pytest.mark.parametrize("current", STAGE)
@pytest.mark.parametrize("new", STAGE)
def test_stage_transition_cross_product(current, new):
    if (current, new) in LEGAL_STAGE:
        assert ensure_stage_transition(current, new) is new
    else:
        with pytest.raises(IllegalTransition):
            ensure_stage_transition(current, new)


def test_tables_cover_every_status():
    assert set(RUN_TRANSITIONS) == set(RunStatus)
    assert set(STAGE_TRANSITIONS) == set(StageStatus)


def test_plain_strings_accepted():
    """Call sites and legacy run.json hand in plain strings."""
    assert ensure_run_transition("running", "halted") is RunStatus.HALTED
    assert ensure_stage_transition("pending", "passed") is StageStatus.PASSED
    assert ensure_stage_transition("pending", "skipped") is STATUS_SKIPPED


def test_unknown_status_is_illegal_with_vocabulary_in_message():
    with pytest.raises(IllegalTransition, match="unknown run status 'emitted'"):
        ensure_run_transition("emitted", "running")
    with pytest.raises(IllegalTransition, match="unknown stage status 'approved'"):
        ensure_stage_transition("pending", "approved")


# ---- the dataclass seams --------------------------------------------------


def test_stage_state_transition_mutates_and_enforces():
    state = StageState(step_id="draft")
    assert state.status == STATUS_PENDING
    state.transition(STATUS_PASSED)
    assert state.status == STATUS_PASSED
    with pytest.raises(IllegalTransition):
        state.transition(STATUS_FAILED)
    # send-back path: passed -> pending -> failed is legal
    state.transition(STATUS_PENDING)
    state.transition(STATUS_FAILED)
    assert state.status == STATUS_FAILED


def test_run_record_transition_mutates_and_enforces():
    record = RunRecord(run_id="r1", created_at="2026-08-31T00:00:00Z")
    assert record.status == STATUS_RUNNING
    record.transition(STATUS_HALTED)
    with pytest.raises(IllegalTransition):
        record.transition(STATUS_COMPLETE)
    record.transition(STATUS_RUNNING)  # resume
    record.transition(STATUS_COMPLETE)
    assert record.status == STATUS_COMPLETE


def test_legacy_run_json_still_loads_leniently():
    """from_dict never validates -- old or odd run.json files must still open."""
    record = RunRecord.from_dict(
        {
            "run_id": "r1",
            "created_at": "2026-08-31T00:00:00Z",
            "status": "some-legacy-status",
            "stages": {"draft": {"step_id": "draft", "status": "weird"}},
        }
    )
    assert record.status == "some-legacy-status"
    # ...but changing it goes through the state machine.
    with pytest.raises(IllegalTransition, match="unknown run status"):
        record.transition(STATUS_RUNNING)


def test_enum_members_serialize_as_plain_strings():
    """run.json and the CLI exit-code table both rely on str behavior."""
    state = StageState(step_id="draft")
    state.transition(STATUS_PASSED)
    dumped = json.loads(json.dumps(state.to_dict()))
    assert dumped["status"] == "passed"
    exit_codes = {STATUS_COMPLETE: 0, STATUS_FAILED: 1, STATUS_HALTED: 3}
    assert exit_codes["complete"] == 0
    assert exit_codes[str(RunStatus.HALTED)] == 3


def test_cross_enum_failed_values_compare_equal():
    """engine._finish passes stage STATUS_FAILED as a run status; both are 'failed'."""
    assert StageStatus.FAILED == RunStatus.FAILED
    assert ensure_run_transition(RunStatus.RUNNING, StageStatus.FAILED) is RunStatus.FAILED
