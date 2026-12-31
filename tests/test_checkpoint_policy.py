"""The rules a reviewer's decision sets off, asked without running anything.

`lesson_engine.checkpoint_policy` is pure, so every rule in it is a question
with an answer: whose edit is whose, which steps an approval stamps, when a
send-back is one too many, and what the run says when a checkpoint ends it.
Nothing here builds an Engine, a run directory or a reviewer.

What the engine *does* with these answers -- the stamp reaching disk, the
correction pair filed under the right skill, the run ending -- is pinned by
`tests/test_checkpoints.py`, which runs the lane. The split is deliberate: a
rule is asked here once, and the wiring that carries it out is checked there.
"""

from __future__ import annotations

from collections.abc import Mapping

import pytest

from lesson_engine.approvals import APPROVE, REJECT, SEND_BACK, ApprovalDecision
from lesson_engine.checkpoint_policy import (
    Blocked,
    CheckpointPolicy,
    Rejected,
    Reset,
    TooManySendBacks,
)
from lesson_engine.gates.checkpoint import (
    STATUS_BLOCKED,
    STATUS_REJECTED,
    CheckpointOutcome,
)
from lesson_engine.gates.protocol import (
    SEVERITY_ERROR,
    SEVERITY_WARNING,
    GateFinding,
    GateVerdict,
)
from lesson_engine.registry import Pipeline
from lesson_engine.runstore import STATUS_FAILED, STATUS_PASSED, RunRecord, StageState

AGENT_1 = "stage-1-skill-1"
AGENT_4 = "stage-4-skill-4"
SCRIPT_REVIEW = "script_review"
FILMING = "filming"
FILM_SIGN_OFF = "film_sign_off"
FINAL_REVIEW = "final_review"


@pytest.fixture
def policy() -> CheckpointPolicy:
    return CheckpointPolicy()


def _pipeline() -> Pipeline:
    """A lane in miniature: a stage, a node, a delivery from outside, more."""
    return Pipeline.from_list(
        [
            {"kind": "stage", "stage_id": 1, "skill_id": "1"},
            {"kind": "checkpoint", "step_id": SCRIPT_REVIEW},
            {"kind": "external", "step_id": FILMING, "delivers": ["raw_footage"]},
            {"kind": "checkpoint", "step_id": FILM_SIGN_OFF},
            {"kind": "stage", "stage_id": 4, "skill_id": "4"},
            {"kind": "checkpoint", "step_id": FINAL_REVIEW},
        ]
    )


def _record(
    statuses: Mapping[str, str] | None = None,
    send_backs: Mapping[str, int] | None = None,
) -> RunRecord:
    record = RunRecord(run_id="run-1", created_at="2026-09-21T09:00:00Z")
    for step_id, status in (statuses or {}).items():
        record.stages[step_id] = StageState(step_id=step_id, status=status)
    for step_id, count in (send_backs or {}).items():
        state = record.stages.setdefault(step_id, StageState(step_id=step_id))
        state.send_backs = count
    return record


def _outcome(
    status: str,
    *,
    errors: tuple[str, ...] = (),
    warnings: tuple[str, ...] = (),
    decision: ApprovalDecision | None = None,
) -> CheckpointOutcome:
    findings = tuple(
        GateFinding(code="checkpoint", message=message, severity=SEVERITY_ERROR)
        for message in errors
    ) + tuple(
        GateFinding(code="checkpoint", message=message, severity=SEVERITY_WARNING)
        for message in warnings
    )
    return CheckpointOutcome(
        name=SCRIPT_REVIEW,
        status=status,
        verdict=GateVerdict(gate_id=SCRIPT_REVIEW, passed=not errors, findings=findings),
        decision=decision,
    )


# =========================================================================
# An approval: whose edit is this?
# =========================================================================


def test_an_edit_is_filed_under_the_stage_that_wrote_the_block(policy):
    """#48 / ADR 0004 section 5, and the whole reason this rule exists.

    A reviewer standing at `final_review` rewrites `learn_it_script` -- Agent
    1's block, seven steps upstream. The answer is Agent 1, not the stage that
    happened to run last.
    """
    owners = policy.owners_of_edits(
        ["learn_it_script"],
        {AGENT_1: ["learn_it_script", "vocabulary_terms"], AGENT_4: ["quiz_bank"]},
    )

    assert owners == {"learn_it_script": AGENT_1}


def test_several_edits_are_filed_separately(policy):
    owners = policy.owners_of_edits(
        ["learn_it_script", "quiz_bank"],
        {AGENT_1: ["learn_it_script"], AGENT_4: ["quiz_bank"]},
    )

    assert owners == {"learn_it_script": AGENT_1, "quiz_bank": AGENT_4}


def test_a_block_no_stage_carries_is_left_unowned(policy):
    """An edit nobody can own is the checkpoint gate's to refuse.

    Guessing an owner here would file a correction pair against a skill that
    never wrote the block, and the learning loop reads those.
    """
    owners = policy.owners_of_edits(["a_block_nobody_wrote"], {AGENT_1: ["learn_it_script"]})

    assert owners == {}


def test_the_first_step_holding_a_block_is_the_one_that_wrote_it(policy):
    """The mapping arrives in pipeline order, so earliest wins."""
    owners = policy.owners_of_edits(
        ["learn_it_script"],
        {AGENT_1: ["learn_it_script"], AGENT_4: ["learn_it_script"]},
    )

    assert owners == {"learn_it_script": AGENT_1}


def test_nothing_edited_names_nobody(policy):
    assert policy.owners_of_edits([], {AGENT_1: ["learn_it_script"]}) == {}


def test_blocks_nobody_edited_are_not_named(policy):
    """The answer is about the edits, not an inventory of the run."""
    owners = policy.owners_of_edits(
        ["learn_it_script"], {AGENT_1: ["learn_it_script", "vocabulary_terms"]}
    )

    assert owners == {"learn_it_script": AGENT_1}


# =========================================================================
# An approval: what does it stamp?
# =========================================================================


def test_an_approval_stamps_the_passed_stages_before_it(policy):
    targets = policy.stamp_targets(_pipeline(), SCRIPT_REVIEW, _record({AGENT_1: STATUS_PASSED}))

    assert targets == (AGENT_1,)


def test_work_handed_back_from_outside_is_stamped_too(policy):
    """The film sign-off is where a person accepts the footage.

    An external step is not a stage -- no model call made it -- so it reaches
    the stamp through `deliveries_before` or not at all, and an unstamped
    delivery is one a downstream stage may not read.
    """
    targets = policy.stamp_targets(
        _pipeline(),
        FILM_SIGN_OFF,
        _record({AGENT_1: STATUS_PASSED, FILMING: STATUS_PASSED}),
    )

    assert set(targets) == {AGENT_1, FILMING}


def test_a_step_that_has_not_passed_is_not_stamped(policy):
    """A stamp says a person accepted it; there is nothing settled to accept."""
    targets = policy.stamp_targets(
        _pipeline(),
        FILM_SIGN_OFF,
        _record({AGENT_1: STATUS_PASSED, FILMING: STATUS_FAILED}),
    )

    assert targets == (AGENT_1,)


def test_a_step_the_run_has_no_state_for_is_not_stamped(policy):
    targets = policy.stamp_targets(_pipeline(), FILM_SIGN_OFF, _record({}))

    assert targets == ()


def test_nothing_after_the_checkpoint_is_stamped(policy):
    """A reviewer stamps what they looked at, and Agent 4 has not run yet."""
    targets = policy.stamp_targets(
        _pipeline(),
        SCRIPT_REVIEW,
        _record({AGENT_1: STATUS_PASSED, AGENT_4: STATUS_PASSED}),
    )

    assert AGENT_4 not in targets


def test_the_last_node_stamps_everything_that_passed(policy):
    targets = policy.stamp_targets(
        _pipeline(),
        FINAL_REVIEW,
        _record({AGENT_1: STATUS_PASSED, FILMING: STATUS_PASSED, AGENT_4: STATUS_PASSED}),
    )

    assert set(targets) == {AGENT_1, FILMING, AGENT_4}


# =========================================================================
# A send-back: reset, or one too many
# =========================================================================


def test_a_first_send_back_resets_to_the_target(policy):
    decision = policy.after_send_back(
        _record({AGENT_1: STATUS_PASSED}),
        checkpoint=SCRIPT_REVIEW,
        target=AGENT_1,
        limit=2,
    )

    assert decision == Reset(AGENT_1)


def test_a_target_the_run_has_never_seen_resets(policy):
    decision = policy.after_send_back(
        _record({}), checkpoint=SCRIPT_REVIEW, target=AGENT_1, limit=2
    )

    assert decision == Reset(AGENT_1)


@pytest.mark.parametrize(("spent", "limit"), [(0, 1), (1, 2), (2, 3)])
def test_a_send_back_below_the_limit_still_resets(policy, spent, limit):
    decision = policy.after_send_back(
        _record(send_backs={AGENT_1: spent}),
        checkpoint=SCRIPT_REVIEW,
        target=AGENT_1,
        limit=limit,
    )

    assert decision == Reset(AGENT_1)


@pytest.mark.parametrize(("spent", "limit"), [(1, 1), (2, 2), (3, 2)])
def test_one_send_back_too_many_stops_the_run(policy, spent, limit):
    """A reviewer returning the same work again is not something re-running fixes."""
    decision = policy.after_send_back(
        _record(send_backs={AGENT_1: spent}),
        checkpoint=SCRIPT_REVIEW,
        target=AGENT_1,
        limit=limit,
    )

    assert isinstance(decision, TooManySendBacks)
    assert AGENT_1 in decision.message
    assert SCRIPT_REVIEW in decision.message
    assert f"{spent} times" in decision.message
    assert f"limit {limit}" in decision.message


def test_the_count_belongs_to_the_target_not_the_checkpoint(policy):
    """The limit is on how often one stage can be asked again.

    However many different reviewers did the asking: a stage sent back once by
    the script review and once by the final review has been sent back twice.
    """
    record = _record(send_backs={AGENT_1: 2, AGENT_4: 0})

    assert isinstance(
        policy.after_send_back(record, checkpoint=FINAL_REVIEW, target=AGENT_1, limit=2),
        TooManySendBacks,
    )
    assert policy.after_send_back(
        record, checkpoint=FINAL_REVIEW, target=AGENT_4, limit=2
    ) == Reset(AGENT_4)


# =========================================================================
# A refusal: what the run says, and how it ends
# =========================================================================


def test_a_rejection_ends_the_run_as_rejected(policy):
    outcome = _outcome(
        STATUS_REJECTED,
        decision=ApprovalDecision(decision=REJECT, notes="wrong lesson"),
    )

    refusal = policy.after_refusal(outcome, "STEP 1 SCRIPT REVIEW")

    assert isinstance(refusal, Rejected)
    assert refusal.message == "STEP 1 SCRIPT REVIEW rejected: wrong lesson"


def test_a_blocked_checkpoint_ends_the_run_as_failed(policy):
    """Nobody rejected the lesson; the decision itself would not stand."""
    outcome = _outcome(STATUS_BLOCKED, errors=("selection picks an option nobody offered",))

    refusal = policy.after_refusal(outcome, "STEP 1 SCRIPT REVIEW")

    assert isinstance(refusal, Blocked)
    assert refusal.message == (
        "STEP 1 SCRIPT REVIEW blocked: selection picks an option nobody offered"
    )


def test_both_halves_are_reported_when_both_exist(policy):
    """The regression the comment in `_execute` used to carry.

    Preferring the reviewer's notes alone left someone whose selection broke
    the rule reading "blocked:" and nothing after it. The reviewer's sentence
    comes first because it is the one a person wrote.
    """
    outcome = _outcome(
        STATUS_BLOCKED,
        errors=("selection picks an option nobody offered", "an edit to an unreviewed block"),
        decision=ApprovalDecision(decision=APPROVE, notes="looked fine to me"),
    )

    refusal = policy.after_refusal(outcome, "STEP 1 SCRIPT REVIEW")

    assert refusal.message == (
        "STEP 1 SCRIPT REVIEW blocked: looked fine to me; "
        "selection picks an option nobody offered; an edit to an unreviewed block"
    )


def test_a_warning_is_not_a_reason(policy):
    """Warnings never fail a gate, so they never explain why a run ended."""
    outcome = _outcome(
        STATUS_BLOCKED,
        errors=("an edit to an unreviewed block",),
        warnings=("the hook is close to the word budget",),
    )

    refusal = policy.after_refusal(outcome, "STEP 1 SCRIPT REVIEW")

    assert "word budget" not in refusal.message
    assert refusal.message.endswith("an edit to an unreviewed block")


def test_a_decision_with_no_notes_adds_nothing(policy):
    outcome = _outcome(
        STATUS_BLOCKED,
        errors=("an edit to an unreviewed block",),
        decision=ApprovalDecision(decision=APPROVE),
    )

    refusal = policy.after_refusal(outcome, "STEP 1 SCRIPT REVIEW")

    assert refusal.message == "STEP 1 SCRIPT REVIEW blocked: an edit to an unreviewed block"


def test_a_refusal_with_nothing_to_say_still_names_the_node(policy):
    """No findings, no notes. The reviewer still gets the node and the status."""
    refusal = policy.after_refusal(_outcome(STATUS_BLOCKED), "STEP 1 SCRIPT REVIEW")

    assert refusal.message == "STEP 1 SCRIPT REVIEW blocked: "


def test_a_send_back_that_reaches_the_refusal_rule_is_not_a_rejection(policy):
    """Only `rejected` ends the run as rejected; everything else failed."""
    outcome = _outcome(
        STATUS_BLOCKED,
        errors=("send-back names no stage",),
        decision=ApprovalDecision(decision=SEND_BACK, defect="script"),
    )

    assert isinstance(policy.after_refusal(outcome, "STEP 1 SCRIPT REVIEW"), Blocked)
