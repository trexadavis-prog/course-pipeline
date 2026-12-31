"""Teams escalation.

Escalation is where the pipeline stops and asks a person. CLAUDE.md makes it
the terminal rung of the failure ladder, and terminal means terminal: the run
does not continue in a degraded mode, and it does not record a violation and
proceed. It stops, in a state a human can inspect and resume.

    "Escalation load is the metric that tells you whether the gate suite is
     working."

That only holds if every escalation carries enough to act on. So
:class:`EscalationPayload` validates its own completeness before it is sent,
and a payload missing a required field raises rather than going out thin. The
required set is exactly the one the spec lists:

    stage slug, phase, lesson type, lesson identifier, the spec SHA the run was
    stamped with, the exact gate/judgment failures with quoted violations,
    retry history, and -- for correction-path refusals -- the proposed diff.

Who receives an escalation is a separate concern -- see
:mod:`lesson_engine.notifier` for the ``Notifier`` seam and its adapters.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from .errors import EngineError

# --- reasons -------------------------------------------------------------
REASON_PREFLIGHT = "preflight_hard_stop"
REASON_ATTESTATION = "spec_attestation_missing"
REASON_GATES_AFTER_REPAIR = "gates_failed_after_repair_retries"
REASON_CALL_CAP = "per_lesson_call_cap_reached"
REASON_CORRECTION_REFUSED = "correction_refused"

#: Reasons that must carry a proposed diff. The spec names one: correction-path
#: refusals.
REASONS_REQUIRING_DIFF = frozenset({REASON_CORRECTION_REFUSED})

#: Fields that must carry a VALUE. Every one of them identifies the run or the
#: spec it ran against, and an escalation missing any of them cannot be tied
#: back to what produced it.
REQUIRED_FIELDS = (
    "step_id",
    "phase",
    "lesson_type",
    "lesson_id",
    "spec_sha",
)

#: `retry_history` is required to be PRESENT, not non-empty: a pre-flight hard
#: stop legitimately has an empty one, because nothing was retried. "No
#: retries were attempted" is the meaningful value there, and demanding a
#: non-empty list would make the most important escalation -- the one that
#: spent nothing -- impossible to send.
PRESENT_FIELDS = ("failures", "retry_history")

#: Reasons whose failure is the reason itself rather than a gate finding. The
#: call cap is not a violation of any rule; it is the run running out of
#: budget, and there is no finding to quote.
REASONS_WITHOUT_FINDINGS = frozenset({REASON_CALL_CAP})


class EscalationError(EngineError):
    """An escalation could not be built or delivered."""


def _utcnow() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


@dataclass(frozen=True)
class QuotedFailure:
    """One failure, with the violation quoted rather than summarised."""

    source: str  # "gate" or "judgment"
    identifier: str  # gate id, or judgment rule id
    code: str
    message: str
    severity: str = "error"
    rule_id: str | None = None
    source_quote: str | None = None
    sentinel: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "identifier": self.identifier,
            "code": self.code,
            "message": self.message,
            "severity": self.severity,
            "rule_id": self.rule_id,
            "source_quote": self.source_quote,
            "sentinel": self.sentinel,
        }


@dataclass(frozen=True)
class RetryRecord:
    """One rung of the ladder that was actually attempted."""

    stage: str
    kind: str  # "repair_retry"
    attempt: int
    outcome: str
    model_calls: int = 0
    detail: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "kind": self.kind,
            "attempt": self.attempt,
            "outcome": self.outcome,
            "model_calls": self.model_calls,
            "detail": dict(self.detail),
        }


@dataclass
class EscalationPayload:
    """Everything a human needs to act, and nothing they have to go and find."""

    reason: str
    step_id: str
    phase: str
    lesson_type: str
    lesson_id: str
    unit: str
    spec_sha: Mapping[str, Any]
    failures: list[QuotedFailure] = field(default_factory=list)
    retry_history: list[RetryRecord] = field(default_factory=list)
    #: Required for correction-path refusals: the change
    #: that was proposed and refused, so the reviewer can approve or discard it
    #: without reconstructing it.
    proposed_diff: str | None = None
    run_id: str = ""
    run_dir: str = ""
    model_calls_spent: int = 0
    warnings: list[str] = field(default_factory=list)
    at: str = field(default_factory=_utcnow)

    # ---- completeness ---------------------------------------------------
    def missing_fields(self) -> list[str]:
        missing = [name for name in REQUIRED_FIELDS if not getattr(self, name, None)]
        missing.extend(name for name in PRESENT_FIELDS if getattr(self, name, None) is None)
        if self.reason not in REASONS_WITHOUT_FINDINGS and not self.failures:
            missing.append("failures")
        if self.reason in REASONS_WITHOUT_FINDINGS and not self.warnings:
            # No finding to quote, so the reason must at least say what
            # happened -- otherwise the escalation is a bare label.
            missing.append("warnings")
        if self.reason in REASONS_REQUIRING_DIFF and not self.proposed_diff:
            missing.append("proposed_diff")
        return missing

    def validate(self) -> None:
        missing = self.missing_fields()
        if missing:
            raise EscalationError(
                f"escalation payload for {self.reason!r} is missing {missing}. "
                "An escalation that does not say what failed, against which "
                "spec, after what retries, cannot be acted on -- and a thin "
                "escalation is how escalation load stops being a useful metric."
            )
        for failure in self.failures:
            if not failure.message.strip():
                raise EscalationError(
                    f"failure {failure.identifier}/{failure.code} carries no "
                    "message; violations are quoted, never summarised"
                )

    def subject(self) -> str:
        return (
            f"[{self.reason}] {self.lesson_id} ({self.step_id}, phase "
            f"{self.phase}, {self.lesson_type})"
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "reason": self.reason,
            "at": self.at,
            "run_id": self.run_id,
            "run_dir": self.run_dir,
            "step_id": self.step_id,
            "phase": self.phase,
            "lesson_type": self.lesson_type,
            "lesson_id": self.lesson_id,
            "unit": self.unit,
            "spec_sha": dict(self.spec_sha),
            "failures": [f.to_dict() for f in self.failures],
            "retry_history": [r.to_dict() for r in self.retry_history],
            "proposed_diff": self.proposed_diff,
            "model_calls_spent": self.model_calls_spent,
            "warnings": list(self.warnings),
            "resumable": True,
        }

    def to_markdown(self) -> str:
        """What a person reads in Teams."""
        lines = [
            f"**{self.reason}** — `{self.lesson_id}`",
            "",
            f"- stage: `{self.step_id}` · phase `{self.phase}` · type "
            f"`{self.lesson_type}` · unit `{self.unit}`",
            f"- run: `{self.run_id}` — resumable at `{self.run_dir}`",
            f"- spec SHA: `{json.dumps(dict(self.spec_sha), sort_keys=True)[:300]}`",
            f"- model calls spent: {self.model_calls_spent}",
            "",
            f"**Failures ({len(self.failures)})**",
        ]
        for failure in self.failures:
            lines.append(f"- `{failure.identifier}` [{failure.code}] {failure.message}")
            if failure.source_quote:
                lines.append(f'  - source: "{failure.source_quote}"')
        if self.retry_history:
            lines.extend(["", f"**Retry history ({len(self.retry_history)})**"])
            for record in self.retry_history:
                lines.append(
                    f"- {record.kind} attempt {record.attempt}: {record.outcome} "
                    f"({record.model_calls} model call(s))"
                )
        if self.proposed_diff:
            lines.extend(["", "**Proposed diff (refused)**", "```diff", self.proposed_diff, "```"])
        if self.warnings:
            lines.extend(["", "**Warnings**", *[f"- {w}" for w in self.warnings]])
        return "\n".join(lines)


def build_payload(
    *,
    reason: str,
    step_id: str,
    job: Any,
    spec_sha: Mapping[str, Any],
    failures: Sequence[QuotedFailure] = (),
    retry_history: Sequence[RetryRecord] = (),
    proposed_diff: str | None = None,
    run_id: str = "",
    run_dir: str = "",
    model_calls_spent: int = 0,
    warnings: Iterable[str] = (),
) -> EscalationPayload:
    """Assemble a payload from a job file and the run's own record."""
    lesson = getattr(job, "lesson", None)
    return EscalationPayload(
        reason=reason,
        step_id=step_id,
        phase=str(getattr(lesson, "phase", "") or ""),
        lesson_type=str(getattr(lesson, "lesson_type", "") or ""),
        lesson_id=str(getattr(lesson, "lesson_id", "") or ""),
        unit=str(getattr(lesson, "unit", "") or ""),
        spec_sha=dict(spec_sha or {}),
        failures=list(failures),
        retry_history=list(retry_history),
        proposed_diff=proposed_diff,
        run_id=run_id,
        run_dir=run_dir,
        model_calls_spent=model_calls_spent,
        warnings=list(warnings),
    )


def failures_from_verdicts(
    verdicts: Iterable[Any], *, rule_quotes: Mapping[str, str] | None = None
) -> list[QuotedFailure]:
    """Turn gate verdicts into quoted failures.

    Only errors. Warnings are carried separately on the payload -- a warning is
    not a reason a run stopped, and mixing the two would make the escalation
    read as worse than it is.
    """
    quotes = dict(rule_quotes or {})
    failures: list[QuotedFailure] = []
    for verdict in verdicts:
        for finding in verdict.errors:
            rule_id = finding.message.split(" ", 1)[0]
            failures.append(
                QuotedFailure(
                    source="gate",
                    identifier=verdict.gate_id,
                    code=finding.code,
                    message=finding.message,
                    severity=finding.severity,
                    rule_id=rule_id if rule_id in quotes else None,
                    source_quote=quotes.get(rule_id),
                    sentinel=finding.sentinel,
                )
            )
    return failures
