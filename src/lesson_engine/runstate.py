"""Run and stage status vocabulary, and the legal transitions between them.

Four status vocabularies exist in the engine and only these two live here:

- **Run status** (``run.json`` top level): the lifecycle of one run attempt.
- **Stage status** (per-stage state): what resume trusts when it skips work.

Checkpoint decisions (``gates.checkpoint``), correction outcomes
(``corrections``), and emit results (``emitters``) are separate vocabularies
with their own semantics -- they are deliberately NOT folded in here.

Every status write in the engine routes through :func:`ensure_run_transition`
or :func:`ensure_stage_transition` (via ``RunRecord.transition`` /
``StageState.transition``), so an impossible lifecycle is an
:class:`IllegalTransition` at the write site instead of a corrupt ``run.json``
discovered at resume time.

The two invariants the tables encode:

- A terminal run status never moves to another terminal status. The only way
  out of ``complete``/``failed``/``halted``/``rejected`` is back through
  ``running`` -- which is exactly what resume does.
- A ``passed`` stage never becomes ``failed`` directly. Resume skips passed
  stages, so the only honest way to invalidate one is a send-back that resets
  it to ``pending`` first.

Both enums are ``StrEnum``: members compare, hash, and JSON-serialize as their
plain string values, so ``run.json``, the CLI exit-code table, and every
existing ``== "passed"`` comparison keep working unchanged.
"""

from __future__ import annotations

from enum import StrEnum
from typing import TypeVar

from .errors import EngineError


class IllegalTransition(EngineError):
    """A status write that the run/stage lifecycle does not allow."""


class RunStatus(StrEnum):
    """Lifecycle of one run. ``RUNNING`` is the only non-terminal status."""

    RUNNING = "running"
    COMPLETE = "complete"
    FAILED = "failed"
    HALTED = "halted"
    REJECTED = "rejected"

    __repr__ = str.__repr__


class StageStatus(StrEnum):
    """Lifecycle of one stage within a run."""

    PENDING = "pending"
    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"

    __repr__ = str.__repr__


#: RUNNING -> RUNNING covers resuming a run that crashed while marked running.
#: Terminal -> RUNNING is resume; terminal -> terminal is forbidden.
RUN_TRANSITIONS: dict[RunStatus, frozenset[RunStatus]] = {
    RunStatus.RUNNING: frozenset(RunStatus),
    RunStatus.COMPLETE: frozenset({RunStatus.RUNNING}),
    RunStatus.FAILED: frozenset({RunStatus.RUNNING}),
    RunStatus.HALTED: frozenset({RunStatus.RUNNING}),
    RunStatus.REJECTED: frozenset({RunStatus.RUNNING}),
}

#: PASSED -> FAILED is forbidden: resume trusts PASSED, so invalidating a
#: passed stage must go through the send-back reset to PENDING.
#: PENDING -> SKIPPED marks phase-excluded steps (0 model calls); SKIPPED can
#: only reset to PENDING (on send-back) or stay SKIPPED.
STAGE_TRANSITIONS: dict[StageStatus, frozenset[StageStatus]] = {
    StageStatus.PENDING: frozenset(StageStatus),
    StageStatus.FAILED: frozenset({StageStatus.PENDING, StageStatus.PASSED, StageStatus.FAILED}),
    StageStatus.PASSED: frozenset({StageStatus.PENDING, StageStatus.PASSED}),
    StageStatus.SKIPPED: frozenset({StageStatus.PENDING, StageStatus.SKIPPED}),
}


#: Restricted rather than bound to ``StrEnum``: the two status vocabularies are
#: deliberately not interchangeable, and a restricted TypeVar makes
#: ``_coerce(RunStatus, ...)`` return a ``RunStatus`` rather than a common base --
#: which is what lets the two ``ensure_*`` functions keep their exact return
#: types without a cast.
_StatusT = TypeVar("_StatusT", RunStatus, StageStatus)


def _coerce(enum_cls: type[_StatusT], value: str, role: str) -> _StatusT:
    try:
        return enum_cls(value)
    except ValueError:
        known = ", ".join(repr(member.value) for member in enum_cls)
        raise IllegalTransition(f"unknown {role} {value!r}; known statuses: {known}") from None


def ensure_run_transition(current: str, new: str) -> RunStatus:
    """Validate ``current -> new`` for a run; return ``new`` as a RunStatus."""
    current_status = _coerce(RunStatus, current, "run status")
    new_status = _coerce(RunStatus, new, "run status")
    if new_status not in RUN_TRANSITIONS[current_status]:
        raise IllegalTransition(
            f"illegal run transition {current_status.value!r} -> {new_status.value!r}; "
            f"a finished run can only re-enter 'running' via resume"
        )
    return new_status


def ensure_stage_transition(current: str, new: str) -> StageStatus:
    """Validate ``current -> new`` for a stage; return ``new`` as a StageStatus."""
    current_status = _coerce(StageStatus, current, "stage status")
    new_status = _coerce(StageStatus, new, "stage status")
    if new_status not in STAGE_TRANSITIONS[current_status]:
        raise IllegalTransition(
            f"illegal stage transition {current_status.value!r} -> {new_status.value!r}; "
            f"a passed stage must be reset to 'pending' (send-back) before it can fail"
        )
    return new_status
