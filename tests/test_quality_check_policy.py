"""The eval gates' rules, asked as questions rather than driven through a run.

`QualityCheckPolicy` is the half of an eval gate that decides; `Engine` is the half
that acts. Every rule in this file is the reason a run did what it did, and the
lane tests (`test_quality_checks.py`, `test_quality_check_all.py`) show each one arriving
on disk. Here they are asked directly: no engine, no store, no job, no judge.

The ladder::

    judge -> on FAIL re-run the judged stage with the findings quoted back,
             up to retry_cap -> then stop for a person.

Two rules sit above that counter, and both protect a decision a person has
already made: an output someone edited in place never goes back to the model,
and a whole-scope gate -- which judges the finished lesson after the sign-offs
-- has no stage it could re-run at all. A third has no counter: once the gate
is waiting on a person it stays waiting across a resume.

Routing is here too, because the judge never names a step. It answers criteria;
the criterion carries a defect category; `defect_owners` turns that category
into an address.
"""

from __future__ import annotations

import pytest

from lesson_engine.gates.quality_check import QualityFinding, QualityVerdict
from lesson_engine.quality_check_policy import (
    DEFAULT_WAIT_REASON,
    CannotJudge,
    Judge,
    Passed,
    QualityCheckPolicy,
    Retry,
    StopForHuman,
)
from lesson_engine.quality_checks import (
    SCOPE_LESSON,
    SCOPE_STEP,
    CriterionSource,
    QualityCheckDefinition,
    QualityCriterion,
)
from lesson_engine.sentinels import SentinelBlock

#: Defect category -> the agent that owes a fix for it. The registry's table,
#: written out here so the policy can be asked without loading one.
DEFECT_OWNERS = {
    "script": "stage-1-skill-1",
    "reason_relate": "stage-1-skill-1.2",
    "assessment": "stage-4-skill-4",
}

STEP = "stage-0-skill-0"


# =========================================================================
# Helpers
# =========================================================================
def _criterion(criterion_id: str, owner: str = "") -> QualityCriterion:
    return QualityCriterion(
        id=criterion_id,
        title=f"{criterion_id} holds",
        rule=f"{criterion_id} must hold",
        source=CriterionSource(file="spec.md", quote="the line this comes from"),
        owner=owner,
    )


def _step_gate(
    *, retry_cap: int = 2, blocks: tuple[str, ...] = ("course_map",)
) -> QualityCheckDefinition:
    """An ordinary gate: one stage's output, on its way to the next agent."""
    return QualityCheckDefinition(
        id="quality_check_0",
        label="EVAL GATE 0",
        judges_step_id=STEP,
        blocks=blocks,
        retry_cap=retry_cap,
        criteria=(_criterion("EG0-C1"), _criterion("EG0-C2")),
        scope=SCOPE_STEP,
    )


def _whole_gate() -> QualityCheckDefinition:
    """The gate over the finished lesson: no judged step, cap 0, owners."""
    return QualityCheckDefinition(
        id="quality_check_all",
        label="EVAL GATE ALL",
        judges_step_id="",
        blocks=("lms_lesson_page",),
        retry_cap=0,
        criteria=(
            _criterion("EGA-C1", owner="script"),
            _criterion("EGA-C2", owner="assessment"),
            _criterion("EGA-C3", owner="reason_relate"),
        ),
        scope=SCOPE_LESSON,
    )


def _verdict(definition: QualityCheckDefinition, *failing: str) -> QualityVerdict:
    return QualityVerdict(
        quality_check=definition.id,
        findings=tuple(
            QualityFinding(
                criterion_id=c.id,
                title=c.title,
                passed=c.id not in failing,
                reason="" if c.id not in failing else f"{c.title}: it does not",
                evidence="quoted from the output",
            )
            for c in definition.criteria
        ),
        judge={"kind": "scripted"},
    )


def _blocks(*names: str) -> dict[str, SentinelBlock]:
    return {name: SentinelBlock(name=name, type="markdown", payload="...") for name in names}


@pytest.fixture
def policy() -> QualityCheckPolicy:
    return QualityCheckPolicy(DEFECT_OWNERS)


# =========================================================================
# Before the call: may this gate spend one?
# =========================================================================
def test_a_gate_holding_every_block_it_judges_may_judge(policy):
    definition = _step_gate()
    assert policy.before_judging(definition, _blocks("course_map"), {}) == Judge()


def test_a_missing_block_stops_the_gate_before_a_call_is_spent(policy):
    """The gate reads blocks by name. A hand-off missing one is the failure
    ladder's first row -- a hard stop, no model call -- because judging what
    arrived and passing it would report a lesson nobody checked."""
    definition = _step_gate(blocks=("course_map", "unit_plan"))

    decision = policy.before_judging(definition, _blocks("course_map"), {})

    assert isinstance(decision, CannotJudge)
    assert "unit_plan" in decision.message
    assert STEP in decision.message
    assert "must emit them before the gate runs" in decision.message


def test_a_whole_scope_gate_says_it_could_not_judge_the_lesson_not_a_step(policy):
    """It names no step, so the message has to name the thing instead."""
    decision = policy.before_judging(_whole_gate(), {}, {})

    assert isinstance(decision, CannotJudge)
    assert "the finished lesson" in decision.message


def test_a_gate_waiting_on_a_person_is_not_judged_again(policy):
    """A resume finds the decision still pending; re-asking the judge would
    settle it behind their back."""
    record = {
        "awaiting_human": True,
        "why_human": "EVAL GATE 0 failed ['EG0-C2'] after 2 retries",
        "attempts": [{"findings": [{"criterion_id": "EG0-C2", "passed": False}]}],
    }

    decision = policy.before_judging(_step_gate(), _blocks("course_map"), record)

    assert isinstance(decision, StopForHuman)
    assert decision.reason == record["why_human"]
    assert [f["criterion_id"] for f in decision.findings] == ["EG0-C2"]


def test_a_waiting_gate_shows_the_person_what_is_still_open(policy):
    """Not a report card. Criteria the judge passed are not the reviewer's problem."""
    record = {
        "awaiting_human": True,
        "why_human": "the decision is yours",
        "attempts": [
            {"findings": [{"criterion_id": "EG0-C1", "passed": False}]},
            {
                "findings": [
                    {"criterion_id": "EG0-C1", "passed": True},
                    {"criterion_id": "EG0-C2", "passed": False},
                ]
            },
        ],
    }

    decision = policy.before_judging(_step_gate(), _blocks("course_map"), record)

    assert isinstance(decision, StopForHuman)
    assert [f["criterion_id"] for f in decision.findings] == ["EG0-C2"], (
        "the LAST attempt, open only"
    )


def test_a_waiting_gate_with_no_reason_recorded_still_gives_one(policy):
    decision = policy.before_judging(_step_gate(), _blocks("course_map"), {"awaiting_human": True})

    assert isinstance(decision, StopForHuman)
    assert decision.reason == DEFAULT_WAIT_REASON
    assert decision.findings == ()


def test_waiting_on_a_person_outranks_a_missing_block(policy):
    """Order matters on a resume: a pending decision is not turned into a
    hard failure by a hand-off the resumed run has not rebuilt yet."""
    decision = policy.before_judging(_step_gate(), {}, {"awaiting_human": True})

    assert isinstance(decision, StopForHuman)


# =========================================================================
# After the verdict: the ladder
# =========================================================================
def test_every_criterion_passing_is_the_end_of_it(policy):
    definition = _step_gate()

    decision = policy.after_verdict(
        definition, _verdict(definition), attempts=1, owner_edited=False
    )

    assert decision == Passed()


def test_the_first_failure_re_runs_the_judged_stage(policy):
    definition = _step_gate()

    decision = policy.after_verdict(
        definition, _verdict(definition, "EG0-C2"), attempts=1, owner_edited=False
    )

    assert isinstance(decision, Retry)
    assert decision.step_id == STEP
    assert decision.retry == 1


def test_a_retry_quotes_back_only_what_failed(policy):
    """A regeneration is not a repair. The stage is told the two criteria it
    missed, not handed its own passing work back as news."""
    definition = _step_gate()

    decision = policy.after_verdict(
        definition, _verdict(definition, "EG0-C1", "EG0-C2"), attempts=1, owner_edited=False
    )

    assert isinstance(decision, Retry)
    assert [f["criterion_id"] for f in decision.feedback] == ["EG0-C1", "EG0-C2"]
    assert all(f["quality_check"] == "quality_check_0" for f in decision.feedback)


@pytest.mark.parametrize(("attempts", "retry"), [(1, 1), (2, 2)])
def test_each_retry_counts_up_to_the_cap(policy, attempts, retry):
    """`attempts` counts judgements including this one, so the retries already
    spent is one fewer. A cap of 2 buys two re-runs, not three."""
    definition = _step_gate(retry_cap=2)

    decision = policy.after_verdict(
        definition, _verdict(definition, "EG0-C2"), attempts=attempts, owner_edited=False
    )

    assert isinstance(decision, Retry)
    assert decision.retry == retry


def test_the_failure_after_the_last_retry_is_a_person(policy):
    definition = _step_gate(retry_cap=2)

    decision = policy.after_verdict(
        definition, _verdict(definition, "EG0-C2"), attempts=3, owner_edited=False
    )

    assert isinstance(decision, StopForHuman)
    assert "2 retries" in decision.reason
    assert "cap 2" in decision.reason
    assert STEP in decision.reason
    assert [f["criterion_id"] for f in decision.findings] == ["EG0-C2"]


def test_one_spent_retry_is_reported_as_one_retry(policy):
    """The reviewer reads this sentence; it should not say '1 retries'."""
    definition = _step_gate(retry_cap=1)

    decision = policy.after_verdict(
        definition, _verdict(definition, "EG0-C1"), attempts=2, owner_edited=False
    )

    assert isinstance(decision, StopForHuman)
    assert "1 retry " in decision.reason


def test_a_cap_of_zero_calls_a_person_on_the_first_failure(policy):
    definition = _step_gate(retry_cap=0)

    decision = policy.after_verdict(
        definition, _verdict(definition, "EG0-C1"), attempts=1, owner_edited=False
    )

    assert isinstance(decision, StopForHuman)
    assert "0 retries" in decision.reason


def test_a_person_is_shown_the_failures_not_the_passes(policy):
    definition = _step_gate(retry_cap=0)

    decision = policy.after_verdict(
        definition, _verdict(definition, "EG0-C2"), attempts=1, owner_edited=False
    )

    assert isinstance(decision, StopForHuman)
    assert [f["criterion_id"] for f in decision.findings] == ["EG0-C2"]


# =========================================================================
# The two rules above the counter
# =========================================================================
def test_an_output_a_person_edited_never_goes_back_to_the_model(policy):
    """Retries are left, and they are not spent: re-running the stage would
    overwrite the correction with a fresh generation and report success."""
    definition = _step_gate(retry_cap=2)

    decision = policy.after_verdict(
        definition, _verdict(definition, "EG0-C1"), attempts=1, owner_edited=True
    )

    assert isinstance(decision, StopForHuman)
    assert "human correction" in decision.reason
    assert STEP in decision.reason


def test_a_whole_scope_failure_stops_delivery_and_names_who_owes_it(policy):
    """It judges the finished lesson after both sign-offs, so there is no
    stage to re-run and no single agent the failure is automatically about."""
    definition = _whole_gate()

    decision = policy.after_verdict(
        definition, _verdict(definition, "EGA-C2"), attempts=1, owner_edited=False
    )

    assert isinstance(decision, StopForHuman)
    assert "stage-4-skill-4" in decision.reason
    assert "does not emit" in decision.reason
    assert "will not send an approved lesson back to a model" in decision.reason


def test_a_whole_scope_escalation_names_only_the_agents_that_failed(policy):
    """Three owners are reachable; a verdict that failed one criterion owes
    one agent. Naming all three would send two of them looking for a defect
    nobody reported."""
    definition = _whole_gate()

    decision = policy.after_verdict(
        definition, _verdict(definition, "EGA-C3"), attempts=1, owner_edited=False
    )

    assert isinstance(decision, StopForHuman)
    assert "stage-1-skill-1.2" in decision.reason
    assert "stage-1-skill-1" not in decision.reason.replace("stage-1-skill-1.2", "")
    assert "stage-4-skill-4" not in decision.reason


def test_a_whole_scope_failure_carries_its_addresses_to_the_person(policy):
    """The reviewer is handed defects in a finished lesson; each one has to
    say which agent has to change."""
    definition = _whole_gate()

    decision = policy.after_verdict(
        definition, _verdict(definition, "EGA-C1"), attempts=1, owner_edited=False
    )

    assert isinstance(decision, StopForHuman)
    assert [(f["criterion_id"], f["owner_step_id"]) for f in decision.findings] == [
        ("EGA-C1", "stage-1-skill-1")
    ]


def test_the_whole_scope_rule_answers_first_when_the_lesson_was_edited(policy):
    """Both rules apply after the sign-offs, and the reviewer should read the
    one that explains this gate: it stops delivery, rather than declining a
    send-back it never had."""
    definition = _whole_gate()

    decision = policy.after_verdict(
        definition, _verdict(definition, "EGA-C1"), attempts=1, owner_edited=True
    )

    assert isinstance(decision, StopForHuman)
    assert "does not emit" in decision.reason


# =========================================================================
# Routing: a criterion names a category, the registry names the step
# =========================================================================
def test_every_finding_carries_the_agent_that_owes_it(policy):
    definition = _whole_gate()

    routed = policy.routed_findings(definition, _verdict(definition, "EGA-C2"))

    assert [(f["criterion_id"], f["owner"], f["owner_step_id"]) for f in routed] == [
        ("EGA-C1", "script", "stage-1-skill-1"),
        ("EGA-C2", "assessment", "stage-4-skill-4"),
        ("EGA-C3", "reason_relate", "stage-1-skill-1.2"),
    ]


def test_a_category_nothing_owns_routes_nowhere_rather_than_guessing(policy):
    """The registry refuses this combination, so it should be unreachable.
    If it ever is reached, an empty address is a visibly missing one; a
    plausible wrong agent is not."""
    definition = QualityCheckDefinition(
        id="quality_check_all",
        label="EVAL GATE ALL",
        judges_step_id="",
        blocks=(),
        retry_cap=0,
        criteria=(_criterion("EGA-C9", owner="celebrations"),),
        scope=SCOPE_LESSON,
    )

    routed = policy.routed_findings(definition, _verdict(definition, "EGA-C9"))

    assert routed[0]["owner"] == "celebrations"
    assert routed[0]["owner_step_id"] == ""
    assert policy.failing_owners(definition, _verdict(definition, "EGA-C9")) == ()


def test_a_criterion_the_gate_never_declared_routes_to_no_one(policy):
    """A judge that answers an id nobody asked about cannot invent an address."""
    definition = _whole_gate()
    verdict = QualityVerdict(
        quality_check=definition.id,
        findings=(QualityFinding(criterion_id="EGA-C99", title="?", passed=False),),
    )

    assert policy.routed_findings(definition, verdict)[0]["owner_step_id"] == ""
    assert policy.failing_owners(definition, verdict) == ()


def test_the_gate_lists_each_agent_it_can_address_once_in_order(policy):
    definition = _whole_gate()

    assert policy.owner_steps(definition) == (
        "stage-1-skill-1",
        "stage-4-skill-4",
        "stage-1-skill-1.2",
    )


def test_two_criteria_owned_by_one_agent_name_it_once(policy):
    definition = QualityCheckDefinition(
        id="quality_check_all",
        label="EVAL GATE ALL",
        judges_step_id="",
        blocks=(),
        retry_cap=0,
        criteria=(_criterion("EGA-C1", owner="script"), _criterion("EGA-C2", owner="script")),
        scope=SCOPE_LESSON,
    )

    assert policy.owner_steps(definition) == ("stage-1-skill-1",)
    assert policy.failing_owners(definition, _verdict(definition, "EGA-C1", "EGA-C2")) == (
        "stage-1-skill-1",
    )


def test_a_step_gate_addresses_nobody_because_it_addresses_the_stage(policy):
    """Routing is a whole-scope answer to a question a step gate never asks:
    it already knows the stage that re-runs."""
    definition = _step_gate()

    assert policy.owner_steps(definition) == ()
    assert policy.failing_owners(definition, _verdict(definition, "EG0-C1")) == ()
