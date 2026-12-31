"""Fan-in handling for stages that run sub-tasks concurrently.

Sub-tasks may do anything read-only in parallel, but they never write. They
return *proposed* commitments; the coordinator then funnels every proposal
through the single :class:`~lesson_engine.ledger.LedgerWriterProtocol` on one thread.
That keeps the "single writer" invariant true even under concurrency.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from .ledger import Commitment, LedgerWriterProtocol, WriteResult


class RosterError(ValueError):
    """The lessons offered to a unit fan-in are not exactly the unit's lessons."""


@dataclass(frozen=True)
class LessonRef:
    """One lesson as a fan-in sees it: identity plus the version it was read at."""

    lesson_id: str
    unit: str
    phase: str
    input_version: str | None = None
    order: int | None = None


@dataclass(frozen=True)
class RosterCheck:
    """Outcome of :func:`check_roster`. ``ok`` only when every list is empty."""

    ordered: tuple[str, ...]
    missing: tuple[str, ...] = ()
    duplicate: tuple[str, ...] = ()
    extra: tuple[str, ...] = ()
    cross_unit: tuple[str, ...] = ()
    phase_mismatch: tuple[str, ...] = ()
    version_mismatch: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return not (
            self.missing
            or self.duplicate
            or self.extra
            or self.cross_unit
            or self.phase_mismatch
            or self.version_mismatch
        )

    def problems(self) -> list[str]:
        out: list[str] = []
        for label in (
            "missing",
            "duplicate",
            "extra",
            "cross_unit",
            "phase_mismatch",
            "version_mismatch",
        ):
            values = getattr(self, label)
            if values:
                out.append(f"{label}: {', '.join(values)}")
        return out

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "ordered": list(self.ordered),
            "missing": list(self.missing),
            "duplicate": list(self.duplicate),
            "extra": list(self.extra),
            "cross_unit": list(self.cross_unit),
            "phase_mismatch": list(self.phase_mismatch),
            "version_mismatch": list(self.version_mismatch),
        }


def check_roster(
    expected: Sequence[str],
    provided: Iterable[LessonRef],
    *,
    unit: str,
    phase: str,
    input_version: str | None = None,
) -> RosterCheck:
    """Gate Registry *_FAN_IN_EXACT: the provided lessons are exactly the unit's roster.

    Run Envelope wording: "Unit fan-in accepts only direct lesson children
    matching the supplied unit, phase, and input version; sort by canonical
    lesson order and reject missing, duplicate, extra, or cross-unit lesson
    IDs." ``expected`` is that canonical order. A lesson is judged on identity
    first: a cross-unit or wrong-phase lesson is reported as such even when its
    id happens to be on the roster.
    """
    expected_list = [str(e) for e in expected]
    position = {lesson_id: i for i, lesson_id in enumerate(expected_list)}
    seen: dict[str, int] = {}
    duplicate: list[str] = []
    extra: list[str] = []
    cross_unit: list[str] = []
    phase_mismatch: list[str] = []
    version_mismatch: list[str] = []
    accepted: list[LessonRef] = []
    for ref in provided:
        seen[ref.lesson_id] = seen.get(ref.lesson_id, 0) + 1
        if seen[ref.lesson_id] == 2:
            duplicate.append(ref.lesson_id)
        if ref.unit != unit:
            cross_unit.append(ref.lesson_id)
            continue
        if str(ref.phase) != str(phase):
            phase_mismatch.append(ref.lesson_id)
            continue
        if input_version is not None and ref.input_version != input_version:
            version_mismatch.append(ref.lesson_id)
            continue
        if ref.lesson_id not in position:
            extra.append(ref.lesson_id)
            continue
        if seen[ref.lesson_id] == 1:
            accepted.append(ref)
    present = {ref.lesson_id for ref in accepted}
    missing = [lesson_id for lesson_id in expected_list if lesson_id not in present]
    ordered = tuple(ref.lesson_id for ref in sorted(accepted, key=lambda r: position[r.lesson_id]))
    return RosterCheck(
        ordered=ordered,
        missing=tuple(missing),
        duplicate=tuple(dict.fromkeys(duplicate)),
        extra=tuple(dict.fromkeys(extra)),
        cross_unit=tuple(dict.fromkeys(cross_unit)),
        phase_mismatch=tuple(dict.fromkeys(phase_mismatch)),
        version_mismatch=tuple(dict.fromkeys(version_mismatch)),
    )


@dataclass(frozen=True)
class FanInTask:
    """One concurrent sub-task. ``run`` must not touch the database."""

    name: str
    run: Callable[[], SubTaskResult]


@dataclass
class SubTaskResult:
    """What a sub-task produced. Commitments are proposals, not writes."""

    name: str
    commitments: list[Commitment] = field(default_factory=list)
    detail: dict[str, Any] = field(default_factory=dict)
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "ok": self.ok,
            "error": self.error,
            "commitments": len(self.commitments),
            "detail": self.detail,
        }


@dataclass
class FanInReport:
    """Aggregate of a fan-in round plus the single write that followed."""

    results: list[SubTaskResult] = field(default_factory=list)
    write: WriteResult | None = None

    @property
    def ok(self) -> bool:
        return all(r.ok for r in self.results)

    @property
    def errors(self) -> list[str]:
        return [f"{r.name}: {r.error}" for r in self.results if r.error]

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "results": [r.to_dict() for r in self.results],
            "write": self.write.to_dict() if self.write else None,
        }


class FanInCoordinator:
    """Runs sub-tasks concurrently, then performs ONE serialised ledger write."""

    def __init__(self, writer: LedgerWriterProtocol, *, max_workers: int = 4):
        self.writer = writer
        self.max_workers = max_workers

    def run(
        self,
        tasks: Sequence[FanInTask],
        *,
        write: bool = True,
        roster: RosterCheck | None = None,
    ) -> FanInReport:
        """Run the sub-tasks, then write once.

        ``roster`` is the :func:`check_roster` result for a unit fan-in. A
        roster that is not ``ok`` raises :class:`RosterError` before any
        sub-task runs: a unit artifact built from the wrong lesson set is not a
        partial success, it is the wrong artifact.
        """
        if roster is not None and not roster.ok:
            raise RosterError("fan-in roster is not exact: " + "; ".join(roster.problems()))
        report = FanInReport()
        if not tasks:
            return report

        workers = max(1, min(self.max_workers, len(tasks)))
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="fanin") as pool:
            futures = {pool.submit(task.run): task for task in tasks}
            for future, task in futures.items():
                try:
                    report.results.append(future.result())
                except Exception as exc:  # a failing sub-task must not lose the others
                    report.results.append(SubTaskResult(name=task.name, error=repr(exc)))

        report.results.sort(key=lambda r: r.name)

        if write and report.ok:
            proposals: list[Commitment] = []
            for result in report.results:
                proposals.extend(result.commitments)
            report.write = self.writer.commit(proposals)
        return report


def collect_commitments(results: Iterable[SubTaskResult]) -> list[Commitment]:
    """Flatten proposals from sub-task results, preserving name order."""
    ordered = sorted(results, key=lambda r: r.name)
    return [c for result in ordered for c in result.commitments]
