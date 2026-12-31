"""The Gate protocol and the gate run record.

A gate takes a :class:`GateContext` and returns a :class:`GateVerdict`
(pass/fail plus structured findings). A stage only writes to the ledger once
its gates pass; the repair rung that acts on failed findings lives in
:mod:`lesson_engine.ladder`, not here.

The full suite ships against this protocol (see ``SUITE_FACTORIES`` in
:mod:`lesson_engine.gates` for the registered set). The three pre-flight gates
deliberately live outside the registry because they need per-run values the
registry cannot supply; :mod:`lesson_engine.ladder` constructs them.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from ..errors import EngineError
from ..sentinels import SentinelBlock

SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"


@dataclass(frozen=True)
class GateFinding:
    """One structured problem. Warnings never fail a gate."""

    code: str
    message: str
    severity: str = SEVERITY_ERROR
    sentinel: str | None = None
    hint: str | None = None

    @property
    def is_error(self) -> bool:
        return self.severity == SEVERITY_ERROR

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "severity": self.severity,
            "sentinel": self.sentinel,
            "hint": self.hint,
        }


@dataclass(frozen=True)
class GateVerdict:
    """A gate's answer for one evaluation round."""

    gate_id: str
    passed: bool
    findings: tuple[GateFinding, ...] = field(default_factory=tuple)
    attempt: int = 1
    metadata: Mapping[str, Any] = field(default_factory=dict)

    @property
    def errors(self) -> tuple[GateFinding, ...]:
        return tuple(f for f in self.findings if f.is_error)

    @classmethod
    def from_findings(
        cls,
        gate_id: str,
        findings: Iterable[GateFinding],
        *,
        attempt: int = 1,
        metadata: Mapping[str, Any] | None = None,
    ) -> GateVerdict:
        findings = tuple(findings)
        return cls(
            gate_id=gate_id,
            passed=not any(f.is_error for f in findings),
            findings=findings,
            attempt=attempt,
            metadata=dict(metadata or {}),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "gate_id": self.gate_id,
            "passed": self.passed,
            "attempt": self.attempt,
            "findings": [f.to_dict() for f in self.findings],
            "metadata": dict(self.metadata),
        }


@dataclass
class GateContext:
    """Everything a gate may inspect. Mutable, because a repair replaces the output in place."""

    step_id: str
    step: Any  # StepDefinition; typed loosely to keep gates import-light
    job: Any  # JobFile
    raw_output: str
    blocks: dict[str, SentinelBlock]
    prior_stages: Mapping[str, Mapping[str, SentinelBlock]] = field(default_factory=dict)
    ledger: Any | None = None  # read-only LedgerReader
    run_record: Any | None = None  # RunRecord, for aggregate checkpoint gates
    spec_docs: tuple[Any, ...] = field(default_factory=tuple)
    #: The RESOLVED spec chain (relpaths) this stage was required to load --
    #: skill folders resolve here, so preflight can compare declared vs loaded.
    spec_chain: tuple[str, ...] = field(default_factory=tuple)
    attempt: int = 1

    def apply_repair(self, raw_output: str, blocks: Mapping[str, SentinelBlock]) -> None:
        """Replace the stage output in place after a repair."""
        self.raw_output = raw_output
        self.blocks = dict(blocks)

    def set_attempt(self, attempt: int) -> None:
        """Advance the round counter in place, between gate evaluations."""
        self.attempt = attempt


@runtime_checkable
class Gate(Protocol):
    """The gate interface."""

    gate_id: str

    def evaluate(self, ctx: GateContext) -> GateVerdict: ...


@dataclass
class GateRound:
    """One evaluation round."""

    attempt: int
    verdicts: list[GateVerdict]

    @property
    def passed(self) -> bool:
        return all(v.passed for v in self.verdicts)

    def to_dict(self) -> dict[str, Any]:
        return {
            "attempt": self.attempt,
            "passed": self.passed,
            "verdicts": [v.to_dict() for v in self.verdicts],
        }


@dataclass
class GateRunOutcome:
    """The gate history for one stage."""

    step_id: str
    rounds: list[GateRound] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return bool(self.rounds) and self.rounds[-1].passed

    @property
    def failures(self) -> list[GateFinding]:
        if not self.rounds:
            return []
        return [f for v in self.rounds[-1].verdicts for f in v.errors]

    def to_records(self) -> list[dict[str, Any]]:
        return [r.to_dict() for r in self.rounds]


class GateRegistry:
    """Maps gate ids (as named in the step registry) to gate factories."""

    def __init__(self) -> None:
        self._factories: dict[str, Callable[[], Gate]] = {}

    def register(self, gate_id: str, factory: Callable[[], Gate]) -> None:
        if gate_id in self._factories:
            raise EngineError(f"gate id {gate_id!r} is already registered")
        self._factories[gate_id] = factory

    def build(self, gate_id: str) -> Gate:
        if gate_id not in self._factories:
            raise EngineError(
                f"unknown gate id {gate_id!r}; registered gates: {sorted(self._factories)}"
            )
        return self._factories[gate_id]()

    def build_all(self, gate_ids: Iterable[str]) -> list[Gate]:
        return [self.build(gate_id) for gate_id in gate_ids]

    @property
    def gate_ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._factories))


def run_gates(gates: list[Gate], ctx: GateContext) -> GateRunOutcome:
    """Evaluate every gate once against the artifact as it stands."""
    outcome = GateRunOutcome(step_id=ctx.step_id)
    ctx.set_attempt(1)
    outcome.rounds.append(GateRound(attempt=1, verdicts=[g.evaluate(ctx) for g in gates]))
    return outcome


def resolve_phase(ctx: GateContext) -> str:
    """The phase whose spec layer governs this artifact.

    Read from the lesson, not from the registry row: a row may be keyed to
    ``phase: "*"`` while the lesson it is running is Phase 2, and the phase
    overlay that applies is the lesson's.
    """
    lesson = getattr(ctx.job, "lesson", None)
    return str(getattr(lesson, "phase", "") or "")
