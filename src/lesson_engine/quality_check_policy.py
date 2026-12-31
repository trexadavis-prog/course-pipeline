"""The rules a quality check applies, separated from running one.

:class:`~lesson_engine.engine.Engine` owns the consultation: it charges the
call budget, calls the checker, writes the attempt to the run record, stamps a
trajectory and notes what happened. What lives here is the policy that decides
what the run *does* about the quality check -- the policy the failure ladder
applies in :mod:`lesson_engine.ladder`.

The policy is asked twice, because a quality check decides at two moments:

* :meth:`QualityCheckPolicy.before_judging`, before a model call is spent. The check
  may already be waiting on a person, or the hand-off may be missing a block
  the check is defined to read;
* :meth:`QualityCheckPolicy.after_verdict`, once the checker has answered. Pass,
  re-run the judged stage with the findings quoted back, or stop for a person.

The ladder is: judge -> on FAIL re-run the judged stage with the findings
quoted back, up to the definition's ``retry_cap`` -> then stop for a person.
Two rules sit on top of that counter, and both exist to protect a decision a
person has already made:

* a judged output someone has edited in place never goes back to the model,
  because re-running the agent would throw the correction away;
* a whole-scope gate takes the short version. It judges the finished lesson
  after the sign-offs, so there is no stage it could re-run without discarding
  them and no single agent the failure is automatically about. Its
  ``retry_cap`` is 0 -- the definition loader refuses a whole-scope gate with
  any other -- every criterion carries an owner, and a FAIL goes straight to a
  person with each finding addressed to the agent that owns it.

A third rule has no counter at all: once the gate is waiting on a person it
stays waiting across a resume. Re-judging would decide behind their back.

**Routing lives here too.** The judge never names a step. It answers criteria;
the criterion names a defect category; ``defect_owners`` turns that category
into a step id. Keeping the addressing beside the rules means one place says
"this criterion failed, that agent owes it", and no judge can invent an
address for its own finding.

Results are discriminated frozen dataclasses and are never raised: a gate
stopping for a person is an outcome, not an error. Nothing here reads a store,
calls a model, or looks at a clock, so every rule above can be asked as a
question without building an :class:`~lesson_engine.engine.Engine`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from .gates.quality_check import QualityVerdict
from .quality_checks import QualityCheckDefinition
from .sentinels import SentinelBlock

#: Why the gate is waiting, when a resumed run finds the record silent on it.
DEFAULT_WAIT_REASON = "the judge's retries are spent"


@dataclass(frozen=True)
class Judge:
    """Nothing stands in the judge's way; spend the call."""


@dataclass(frozen=True)
class CannotJudge:
    """The hand-off does not carry a block the gate is defined to read.

    A hard stop before any model call, in the failure ladder's first row: the
    contract is unmet, so there is nothing to judge and nothing to charge.
    """

    message: str


@dataclass(frozen=True)
class StopForHuman:
    """The gate is a person's decision now, and says why in their words."""

    reason: str
    #: The findings still owed a fix. A person is shown failures, not a report
    #: card, so criteria the judge passed are not in here.
    findings: tuple[Mapping[str, Any], ...] = ()


@dataclass(frozen=True)
class Passed:
    """Every criterion answered PASS."""


@dataclass(frozen=True)
class Retry:
    """Re-run the judged stage with the findings quoted back."""

    step_id: str
    #: The failures in the shape the stage's retry quotes back.
    feedback: tuple[Mapping[str, Any], ...]
    #: Which retry this is, counting from 1, for the note the run records.
    retry: int


def _open(findings: Iterable[Mapping[str, Any]]) -> tuple[Mapping[str, Any], ...]:
    return tuple(finding for finding in findings if not finding.get("passed"))


class QualityCheckPolicy:
    """What the run does about a quality check. No store, no model, no clock."""

    def __init__(self, defect_owners: Mapping[str, str]) -> None:
        #: Defect category -> the step id that owes a fix for it. From the
        #: registry, so routing is reviewed config rather than a checker's guess.
        self._defect_owners = dict(defect_owners)

    # ---- the two decisions ---------------------------------------------

    def before_judging(
        self,
        definition: QualityCheckDefinition,
        accumulated: Mapping[str, SentinelBlock],
        record: Mapping[str, Any],
        *,
        phase: str | None = None,
    ) -> Judge | CannotJudge | StopForHuman:
        """Whether this gate may spend a model call, asked before it does.

        ``record`` is the gate's entry in the run record: what earlier attempts
        found, and whether one of them already handed the gate to a person.
        """
        if record.get("awaiting_human"):
            attempts = list(record.get("attempts") or [])
            last: Mapping[str, Any] = attempts[-1] if attempts else {}
            return StopForHuman(
                reason=str(record.get("why_human") or DEFAULT_WAIT_REASON),
                findings=_open(last.get("findings") or ()),
            )

        required_blocks = definition.required_blocks_for_phase(phase)
        missing = [name for name in required_blocks if name not in accumulated]
        if missing:
            what = (
                f"the finished {definition.scope}"
                if definition.whole_scope
                else repr(definition.judges_step_id)
            )
            return CannotJudge(
                f"{definition.label} cannot judge {what}: blocks {missing} are not in "
                "the hand-off; the stage must emit them before the gate runs"
            )

        return Judge()

    def after_verdict(
        self,
        definition: QualityCheckDefinition,
        verdict: QualityVerdict,
        *,
        attempts: int,
        owner_edited: bool,
    ) -> Passed | Retry | StopForHuman:
        """The ladder, applied to one answer.

        ``attempts`` counts judgements including this one, so the retries
        already spent is one fewer. ``owner_edited`` says whether a person has
        edited the judged stage's output in place.
        """
        if verdict.passed:
            return Passed()

        whole = definition.whole_scope
        owner = definition.judges_step_id
        failed = [finding.criterion_id for finding in verdict.failures]
        findings = _open(
            self.routed_findings(definition, verdict)
            if whole
            else [finding.to_dict() for finding in verdict.findings]
        )

        if whole:
            owners = ", ".join(self.failing_owners(definition, verdict)) or "no agent"
            return StopForHuman(
                f"{definition.label} failed {failed} on the finished {definition.scope}. "
                f"The findings are owned by {owners}. This gate runs after the sign-offs, so "
                "it will not send an approved lesson back to a model on its own; the lesson "
                "does not emit until you decide.",
                findings,
            )

        if owner_edited:
            return StopForHuman(
                f"{definition.label} failed {failed} on a {owner!r} output a person has already "
                "edited; the model does not overwrite a human correction, so the decision is yours",
                findings,
            )

        retries_used = attempts - 1
        if retries_used >= definition.retry_cap:
            return StopForHuman(
                f"{definition.label} failed {failed} after {retries_used} retr"
                f"{'y' if retries_used == 1 else 'ies'} of {owner!r} (cap {definition.retry_cap}); "
                "the decision is yours",
                findings,
            )

        return Retry(
            step_id=owner,
            feedback=tuple(verdict.feedback()),
            retry=retries_used + 1,
        )

    # ---- routing --------------------------------------------------------

    def routed_findings(
        self, definition: QualityCheckDefinition, verdict: QualityVerdict
    ) -> list[dict[str, Any]]:
        """The checker's answers with the owning stage attached to each one."""
        routed: list[dict[str, Any]] = []
        for finding in verdict.findings:
            criterion = definition.criterion(finding.criterion_id)
            category = criterion.owner if criterion is not None else ""
            routed.append(
                {
                    **finding.to_dict(),
                    "owner": category,
                    "owner_step_id": self._defect_owners.get(category, ""),
                }
            )
        return routed

    def owner_steps(self, definition: QualityCheckDefinition) -> tuple[str, ...]:
        """Every step this check could address a finding to, in definition order."""
        return self._steps_for(definition.owners)

    def failing_owners(
        self, definition: QualityCheckDefinition, verdict: QualityVerdict
    ) -> tuple[str, ...]:
        """The steps THIS verdict's failures belong to.

        Not the same list as :meth:`owner_steps`, and the difference matters to
        the person who reads it: the gate can address seven criteria to five
        agents, but a verdict that failed one criterion owes one agent a fix.
        Naming all five would send four of them looking for a defect nobody
        reported.
        """
        return self._steps_for(
            criterion.owner
            for finding in verdict.failures
            if (criterion := definition.criterion(finding.criterion_id)) is not None
        )

    def _steps_for(self, categories: Iterable[str]) -> tuple[str, ...]:
        seen: list[str] = []
        for category in categories:
            step_id = self._defect_owners.get(category, "")
            if step_id and step_id not in seen:
                seen.append(step_id)
        return tuple(seen)


__all__ = [
    "DEFAULT_WAIT_REASON",
    "CannotJudge",
    "Judge",
    "Passed",
    "QualityCheckPolicy",
    "Retry",
    "StopForHuman",
]
