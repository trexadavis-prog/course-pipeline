"""Running a quality check: the checker call, its verdict, and the human fallback.

The definition (:mod:`lesson_engine.quality_checks`) says WHAT is judged. This
module says HOW:

* :class:`QualityChecker` is the seam. The production checker,
  :class:`GeneratorQualityChecker`, is one model call through the same
  :class:`~lesson_engine.generators.GeneratorRunner` the stages use, so it is routed
  by the existing model policy and recorded like every other call. Tests
  substitute a scripted checker; the mock generator answers PASS everywhere.
* The checker answers one line per criterion -- ``<ID>: PASS: "evidence"`` or
  ``<ID>: FAIL: reason`` -- one line per criterion, so a reply in prose is a
  failed verdict, never a silent pass.
  A criterion the checker did not answer counts as FAIL: an unchecked item
  blocks delivery.
* :class:`QualityCheckGate` is the human node the check turns into once its
  retries are spent (or the judged output already carries a human edit). It
  is an ordinary checkpoint -- approve, edit in place, reject, send back --
  whose payload also carries the checker's findings, so the person sees why
  they were called.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from ..generators import GenerationRequest, GeneratorRunner, HarnessTools
from ..job import JobFile
from ..quality_checks import QualityCheckDefinition
from ..sentinels import SentinelBlock
from .checkpoint import CheckpointGate
from .protocol import GateContext, GateVerdict

#: The checker's request purpose. Routed by the existing policy like any call.
QUALITY_CHECK_PURPOSE = "quality_check"

_LINE = re.compile(
    r"^\s*(?P<id>[A-Za-z0-9][A-Za-z0-9._-]*)\s*[:|]\s*(?P<verdict>PASS|FAIL)\s*(?:[:|]\s*(?P<rest>.*))?$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class QualityFinding:
    """One criterion's answer."""

    criterion_id: str
    title: str
    passed: bool
    reason: str = ""
    evidence: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "criterion_id": self.criterion_id,
            "title": self.title,
            "passed": self.passed,
            "reason": self.reason,
            "evidence": self.evidence,
        }


@dataclass(frozen=True)
class QualityVerdict:
    """Every criterion answered, plus what the checker actually said."""

    quality_check: str
    findings: tuple[QualityFinding, ...]
    raw_reply: str = ""
    judge: Mapping[str, Any] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return all(f.passed for f in self.findings)

    @property
    def failures(self) -> tuple[QualityFinding, ...]:
        return tuple(f for f in self.findings if not f.passed)

    def feedback(self) -> list[dict[str, Any]]:
        """The failures in the shape the judged stage's retry quotes back."""
        return [{"quality_check": self.quality_check, **f.to_dict()} for f in self.failures]

    def to_dict(self) -> dict[str, Any]:
        return {
            "quality_check": self.quality_check,
            "passed": self.passed,
            "findings": [f.to_dict() for f in self.findings],
            "judge": dict(self.judge),
            "raw_reply": self.raw_reply,
        }


class QualityChecker(Protocol):
    """Judge ``blocks`` against ``definition``. Every criterion gets an answer."""

    def judge(
        self,
        definition: QualityCheckDefinition,
        blocks: Mapping[str, SentinelBlock],
        job: JobFile,
        *,
        attempt: int,
    ) -> QualityVerdict: ...


def parse_checker_reply(
    text: str, definition: QualityCheckDefinition
) -> tuple[QualityFinding, ...]:
    """One finding per criterion, in definition order.

    Unanswered or unparseable criteria FAIL with a reason that says so, so a
    checker that rambles cannot pass anything by omission.
    """
    answers: dict[str, tuple[bool, str]] = {}
    for line in text.splitlines():
        match = _LINE.match(line)
        if not match:
            continue
        criterion_id = match.group("id")
        if definition.criterion(criterion_id) is None:
            continue
        rest = (match.group("rest") or "").strip()
        answers.setdefault(criterion_id, (match.group("verdict").upper() == "PASS", rest))

    findings: list[QualityFinding] = []
    for criterion in definition.criteria:
        answer = answers.get(criterion.id)
        if answer is None:
            findings.append(
                QualityFinding(
                    criterion_id=criterion.id,
                    title=criterion.title,
                    passed=False,
                    reason="the judge did not answer this criterion; an unchecked item blocks delivery",
                )
            )
            continue
        passed, rest = answer
        findings.append(
            QualityFinding(
                criterion_id=criterion.id,
                title=criterion.title,
                passed=passed,
                reason="" if passed else (rest or "the judge gave no reason"),
                evidence=rest if passed else "",
            )
        )
    return tuple(findings)


def checker_instructions(
    definition: QualityCheckDefinition,
    job: JobFile,
    *,
    attempt: int,
    supplied_names: Sequence[str] | None = None,
) -> str:
    names = tuple(definition.blocks if supplied_names is None else supplied_names)
    supplied = ", ".join(f"`{name}`" for name in names)
    if definition.whole_scope:
        what = (
            f"Judge the finished {definition.scope}. The blocks supplied as inputs are the "
            f"durable blocks every agent contributed: {supplied}. Each criterion below is a "
            "claim about how two or more of them fit together, so read across them rather "
            "than judging any one on its own."
        )
    else:
        what = (
            f"Judge the `{definition.judges_step_id}` output blocks supplied as inputs: {supplied}."
        )
    lines = [
        f"You are the judge at {definition.label} (`{definition.id}`), attempt {attempt}.",
        # The Step 1 Check rules are written per phase, and the blocks carry
        # no phase of their own, so the judge is told which page applies.
        f"The lesson is Phase {job.lesson.phase}.",
        what,
        "For EVERY criterion below output exactly one line and nothing else:",
        '  <CRITERION-ID>: PASS: "<quoted evidence from the block>"',
        "  <CRITERION-ID>: FAIL: <what is missing or wrong, quoting the block where you can>",
        "Do not rewrite the blocks. Do not add criteria. Judge only what the criteria say.",
        "",
        "Criteria:",
    ]
    for criterion in definition.criteria:
        lines.append(f"- {criterion.id} -- {criterion.title}: {criterion.rule}")
        lines.append(f'  (source: {criterion.source.file}: "{criterion.source.quote}")')
    if job.course is not None:
        lines.extend(["", job.course.render_for_agent()])
    return "\n".join(lines)


class GeneratorQualityChecker:
    """The production checker: one model call, routed by the existing policy."""

    name = "generator"

    def __init__(self, agent: GeneratorRunner):
        self.agent = agent
        self.requests: list[GenerationRequest] = []

    def judge(
        self,
        definition: QualityCheckDefinition,
        blocks: Mapping[str, SentinelBlock],
        job: JobFile,
        *,
        attempt: int,
    ) -> QualityVerdict:
        request = GenerationRequest(
            step_id=definition.id,
            purpose=QUALITY_CHECK_PURPOSE,
            inputs=dict(blocks),
            instructions=checker_instructions(
                definition, job, attempt=attempt, supplied_names=tuple(blocks)
            ),
            rules=definition.rules(),
            attempt=attempt,
            context={
                "quality_check": definition.id,
                "judges": definition.judges_step_id or definition.scope,
                "scope": definition.scope,
                "unit": job.lesson.unit,
                "phase": job.lesson.phase,
            },
        )
        self.requests.append(request)
        result = self.agent.run(request, HarnessTools(spec_chain=()))
        return QualityVerdict(
            quality_check=definition.id,
            findings=parse_checker_reply(result.text, definition),
            raw_reply=result.text,
            judge={
                "kind": self.name,
                "provider_id": result.provider_id,
                "mocked": result.mocked,
                "request_fingerprint": result.request_fingerprint,
            },
        )


class QualityCheckGate(CheckpointGate):
    """The human node a quality check becomes when the model may not try again.

    Same decisions as any checkpoint. The payload adds the checker's findings
    and the reason the person was called, so the file the reviewer opens
    explains itself.
    """

    def __init__(
        self,
        definition: QualityCheckDefinition,
        *,
        findings: Sequence[Mapping[str, Any]],
        reason: str,
        **kwargs: Any,
    ):
        kwargs.setdefault("label", f"{definition.label} -- HUMAN CORRECTION")
        kwargs.setdefault("selects", ())
        super().__init__(definition.id, **kwargs)
        self.definition = definition
        self.findings = [dict(f) for f in findings]
        self.reason = reason

    def build_payload(self, ctx: GateContext, verdict: GateVerdict) -> dict[str, Any]:
        payload = super().build_payload(ctx, verdict)
        payload["quality_check"] = {
            **self.definition.stamp(),
            "judges": self.definition.judges_step_id or self.definition.scope,
            "blocks": list(self.definition.blocks),
            "why_you_are_here": self.reason,
            "findings": self.findings,
        }
        if self.definition.whole_scope:
            # A whole-scope check has no single step to send the lesson back to,
            # so the file the reviewer opens has to say, per finding, which
            # stage owns the fix. Without it the person is handed a list of
            # defects and no address for any of them.
            payload["quality_check"]["routing"] = [
                {
                    "criterion_id": str(f.get("criterion_id", "")),
                    "owner": str(f.get("owner", "")),
                    "owner_step_id": str(f.get("owner_step_id", "")),
                }
                for f in self.findings
                if not f.get("passed", False)
            ]
        return payload
