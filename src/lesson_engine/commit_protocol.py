"""ADR 0001 writer commit protocol: emit journaling, crash reconciliation, and reservation leases.

Owns the three lifecycle points that turn staged work into durable delivery
without stranding ledger claims or double-delivering after a crash:

1. :meth:`CommitProtocol.reconcile_and_sweep` — at run start/resume, halts if an
   interrupted live emit cannot be reconciled, retries an interrupted dry-run
   emit, and lazily reclaims reservations held by dead or lease-expired runs.
2. :meth:`CommitProtocol.deliver` — validates structure placement (when a schema
   is configured), writes the ``EMIT_EMITTING`` intent journal before the
   outbound call, delivers through the :class:`~lesson_engine.emitters.Emitter`
   seam, closes the journal (with read-back verification when supported), and
   records the emit trajectory.
3. :meth:`CommitProtocol.settle` — confirms reservations on clean completion,
   releases them on human rejection, or leaves them reserved on resumable halts
   and failures.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .emitters import (
    EMIT_DELIVERED_STATES,
    EMIT_EMITTED,
    EMIT_EMITTING,
    EMIT_FAILED,
    EMIT_UNVERIFIED,
    EMIT_VERIFIED,
    EmitRequest,
    EmitResult,
    Emitter,
    VerifyingEmitter,
)
from .job import JobFile
from .ledger import LedgerRow, LedgerWriterProtocol
from .runstate import RunStatus
from .runstore import (
    STATUS_COMPLETE,
    STATUS_FAILED,
    STATUS_PENDING,
    RunArtifactMirror,
    RunStore,
)
from .runstore import (
    STATUS_HALTED as RUN_HALTED,
)
from .sentinels import SentinelBlock
from .structure import StructureSchema
from .trajectory import Trajectory

RUN_REJECTED = RunStatus.REJECTED

#: Six hours without a write to ``run.json`` before a ``running`` holder's
#: reservations are treated as abandoned (ADR 0001). Generous enough that a
#: slow run never loses its claims mid-flight; short enough that a container
#: killed mid-stage does not lock props out of a unit indefinitely.
RESERVATION_LEASE_SECONDS = 6 * 60 * 60


@dataclass(frozen=True)
class ReconcileHalt:
    """An interrupted live emit could not be reconciled, so the run must halt."""

    halted_at: str
    message: str


@dataclass(frozen=True)
class PlacementRejected:
    """Structure placement validation rejected the lesson before any emit call."""

    message: str


class CommitProtocol:
    """ADR 0001 emit journaling, crash reconciliation, and ledger-reservation lifecycle."""

    def __init__(
        self,
        *,
        runs_root: Path,
        emitter: Emitter,
        structure: StructureSchema | None = None,
        run_mirror: RunArtifactMirror | None = None,
        reservation_lease_seconds: float = RESERVATION_LEASE_SECONDS,
        on_event: Callable[[RunStore, str, str | None, dict[str, Any]], Any] | None = None,
        record_trajectory: Callable[[RunStore, Trajectory], bool] | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self.runs_root = runs_root
        self.emitter = emitter
        self.structure = structure
        self.run_mirror = run_mirror
        self.reservation_lease_seconds = reservation_lease_seconds
        self._on_event = on_event
        self._record_trajectory = record_trajectory
        self._now = now or (lambda: datetime.now(UTC))

    def _emit_event(
        self, store: RunStore, kind: str, step_id: str | None, **payload: Any
    ) -> None:
        if self._on_event is not None:
            self._on_event(store, kind, step_id, payload)

    # ---- 1. Start / resume: reconcile emit & sweep dead reservations -----

    def reconcile_and_sweep(
        self,
        store: RunStore,
        writer: LedgerWriterProtocol,
        *,
        emit_stage: str | None,
    ) -> ReconcileHalt | None:
        """Close any interrupted emit window, then reclaim dead runs' reservations.

        In this order (ADR 0001): an emit whose outcome nobody can establish
        stops the run before it touches anything else, and only a run that is
        going to carry on looks at what earlier runs left reserved.
        """
        halt = self._reconcile_emit(store, emit_stage)
        if halt is not None:
            return halt
        self._sweep_reservations(store, writer)
        return None

    def _reconcile_emit(
        self,
        store: RunStore,
        emit_stage: str | None,
    ) -> ReconcileHalt | None:
        """Refuse to carry on through an emit whose outcome is unknown.

        A run found at EMITTING crashed inside the one window our own files
        cannot describe. The emit step is already marked passed, so without
        this the resume would walk straight past it and report a completion
        for a lesson that may never have been delivered -- or, with the step
        re-run, deliver it twice.

        A dry run is the exception, and it is an exception by evidence rather
        than by convenience: the journal records that nothing was sent, so
        there is nothing at any destination to reconcile and the emit can
        simply be run again.
        """
        entry = store.emit_state()
        if entry is None or str(entry.get("state")) != EMIT_EMITTING:
            return None
        if entry.get("dry_run"):
            if emit_stage is not None:
                store.record.stage(emit_stage).transition(STATUS_PENDING)
                store.save()
            store.note("emit_retried_after_crash", reason="the interrupted emit was a dry run")
            return None
        store.note("emit_unreconcilable", emit_state=entry)
        return ReconcileHalt(
            halted_at="emit",
            message=(
                "this run was interrupted while emitting and no destination can be asked "
                f"what it holds (emitter {entry.get('emitter')!r}, lesson "
                f"{entry.get('lesson_id')!r}). Check the destination by hand: if the lesson "
                "is there, the run is delivered and its commitments should be confirmed; if "
                "it is not, fail the run so the terms it claimed go back to the pool. "
                "Resuming blind would either double-deliver or report a lesson that does "
                "not exist"
            ),
        )

    def _sweep_reservations(self, store: RunStore, writer: LedgerWriterProtocol) -> None:
        """Return the terms of dead runs to the pool before this run claims any.

        Run once at the top of every execution, and only over runs the ledger
        itself names: the reservations carry their holder's run id, so nothing
        has to enumerate a run store that may not support enumeration.
        """
        held = writer.reservations(exclude_run=store.record.run_id)
        if not held:
            return
        by_run: dict[str, list[LedgerRow]] = {}
        for row in held:
            by_run.setdefault(row.run_id, []).append(row)

        abandoned: list[LedgerRow] = []
        left_alone: dict[str, str] = {}
        for run_id, rows in sorted(by_run.items()):
            gone, reason = self._holder_is_gone(run_id)
            if gone:
                abandoned.extend(rows)
            else:
                left_alone[run_id] = reason

        if abandoned:
            reclaimed = writer.reclaim(abandoned)
            store.note(
                "reservations_reclaimed",
                count=len(reclaimed),
                values=self._describe(reclaimed),
                runs=sorted({row.run_id for row in reclaimed}),
            )
            self._emit_event(store, "reservations_reclaimed", None, count=len(reclaimed))
        if left_alone:
            store.note("reservations_left_alone", holders=left_alone)

    def _holder_is_gone(self, run_id: str) -> tuple[bool, str]:
        """Whether the run holding a reservation is dead, and how we know.

        Evidence first, and the caller only ever reclaims on a ``True``. There
        is deliberately no "reclaim everything I cannot prove is alive" path:
        on Agent Runtime the run mirror has no list operation, so absence of
        evidence is the normal case and a sweep built on it would steal a live
        run's terms on the first cold start.
        """
        try:
            holder = RunStore.open(self.runs_root, run_id, mirror=self.run_mirror)
        except Exception as exc:
            return True, f"no run record could be read for {run_id} ({type(exc).__name__})"
        status = str(holder.record.status)
        if status in (STATUS_FAILED, RUN_REJECTED):
            return True, f"the holding run ended {status}"
        if status == RUN_HALTED:
            return False, "the holding run is halted for a person and still owns its claims"
        if status == STATUS_COMPLETE:
            return False, "the holding run completed with its emit unsettled"
        if self._lease_expired(holder.record.updated_at):
            return True, (
                f"the holding run is still {status} but has written nothing since "
                f"{holder.record.updated_at}, past the "
                f"{self.reservation_lease_seconds:.0f}s lease"
            )
        return False, f"the holding run is {status} and within its lease"

    def _lease_expired(self, updated_at: str | None) -> bool:
        """A ``running`` record untouched for longer than the lease.

        An unreadable or missing timestamp is treated as *not* expired. It is
        the one input we cannot reason about, and the safe reading of "I don't
        know when this run last wrote" is "leave it alone".
        """
        if not updated_at:
            return False
        try:
            written = datetime.fromisoformat(updated_at)
        except ValueError:
            return False
        if written.tzinfo is None:
            written = written.replace(tzinfo=UTC)
        return (self._now() - written).total_seconds() > self.reservation_lease_seconds

    # ---- 2. Deliver: placement check + intent journal + emit + verify ----

    def deliver(
        self,
        store: RunStore,
        job: JobFile,
        blocks: Mapping[str, SentinelBlock],
        *,
        stage_id: str,
    ) -> EmitResult | PlacementRejected:
        """Validate placement, journal intent, emit the lesson, and close the journal."""
        if self.structure is None:
            store.note(
                "placement_unvalidated",
                stage=stage_id,
                reason="no structure schema configured",
            )
        else:
            placement = self.structure.validate_placement(
                unit=job.lesson.unit,
                lesson_id=job.lesson.lesson_id,
                phase=job.lesson.phase,
                artifacts=sorted(blocks),
            )
            store.record.spec_stamp.setdefault("structure_schema", self.structure.to_dict())
            if placement:
                store.note(
                    "placement_rejected",
                    stage=stage_id,
                    findings=[f.to_dict() for f in placement],
                )
                self._emit_event(store, "placement_rejected", stage_id)
                return PlacementRejected(message="; ".join(f.message for f in placement))

        emitter_name = getattr(self.emitter, "name", "unknown")
        request = EmitRequest(
            run_id=store.record.run_id,
            lesson=job.lesson.to_dict(),
            blocks=dict(blocks),
            dry_run=job.options.dry_run_emit,
            metadata={
                "spec_stamp": store.record.spec_stamp,
                "emitter": emitter_name,
                # The engine reads its source bundle as the run begins. A
                # destination with short-lived source URLs can enforce its own
                # maximum age without coupling the engine to that destination.
                "source_read_at": store.record.created_at,
            },
        )
        # ADR 0001. The intent is on disk before the outbound call, because an
        # intent written afterwards records nothing about the crash it exists
        # to describe.
        store.write_emit_state(
            EMIT_EMITTING,
            emitter=emitter_name,
            dry_run=job.options.dry_run_emit,
            lesson_id=job.lesson.lesson_id,
        )
        try:
            result = self.emitter.emit_lesson(request)
        except Exception as exc:
            store.write_emit_state(
                EMIT_FAILED,
                emitter=emitter_name,
                error=f"{type(exc).__name__}: {exc}",
            )
            raise
        store.write_emit(result.to_dict())
        self.close_emit_journal(store, job, request, result)
        trajectory = Trajectory.for_emit(
            run_id=store.record.run_id,
            step_id="emit",
            attempt=store.next_trajectory_attempt("emit", "emit"),
            at=store.now(),
            status=str(result.status),
            delivered=blocks,
            result=result.to_dict(),
        )
        if self._record_trajectory is not None:
            self._record_trajectory(store, trajectory)
        else:
            store.write_trajectory(trajectory)
        return result

    def close_emit_journal(
        self,
        store: RunStore,
        job: JobFile,
        request: EmitRequest,
        result: EmitResult,
    ) -> dict[str, Any]:
        """Say what is now known about the artifact, and how it is known.

        A dry run closes at EMITTED: the call returned and nothing was sent,
        so a read could add nothing. A real send closes at VERIFIED only if
        the destination was actually asked and answered; otherwise UNVERIFIED,
        which is the honest state for every destination today.
        """
        emitter_name = getattr(self.emitter, "name", "unknown")
        if job.options.dry_run_emit:
            return store.write_emit_state(
                EMIT_EMITTED,
                emitter=emitter_name,
                dry_run=True,
                detail="dry run: nothing was sent, so there is nothing to re-read",
                target_ref=result.target_ref,
            )
        if not isinstance(self.emitter, VerifyingEmitter):
            store.note(
                "emit_unverified",
                emitter=emitter_name,
                reason="this destination offers no read path (Blocker 3)",
            )
            return store.write_emit_state(
                EMIT_UNVERIFIED,
                emitter=emitter_name,
                dry_run=False,
                detail=f"{emitter_name} cannot be asked what it holds",
                target_ref=result.target_ref,
            )
        try:
            verification = self.emitter.verify_emitted(request, result)
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            store.note("emit_verification_failed", emitter=emitter_name, error=error)
            return store.write_emit_state(
                EMIT_UNVERIFIED,
                emitter=emitter_name,
                dry_run=False,
                detail=f"the read-back raised ({error})",
                target_ref=result.target_ref,
            )
        return store.write_emit_state(
            EMIT_VERIFIED if verification.confirmed else EMIT_UNVERIFIED,
            emitter=emitter_name,
            dry_run=False,
            verification=verification.to_dict(),
            detail=verification.detail,
            target_ref=verification.target_ref or result.target_ref,
        )

    # ---- 3. Finish: confirm, release, or keep reservations ---------------

    def settle(self, store: RunStore, writer: LedgerWriterProtocol, status: str) -> None:
        """Turn this run's claims into commitments, or hand them back.

        * COMPLETE with the emit step over -- the lesson exists, the terms are
          spent, and the rows become permanent.
        * REJECTED -- a person read the lesson and said no, so the terms go
          straight back to the pool.
        * FAILED or HALTED -- undecided and resumable, so the claims stay until
          confirmed, released, or lazily reclaimed by a later run.
        """
        if status == STATUS_COMPLETE and self._emit_delivered(store):
            confirmed = writer.confirm_reservations()
            if confirmed:
                store.note(
                    "commitments_confirmed",
                    count=len(confirmed),
                    values=self._describe(confirmed),
                )
            return
        if status == RUN_REJECTED:
            released = writer.release_reservations()
            if released:
                store.note(
                    "commitments_released",
                    count=len(released),
                    values=self._describe(released),
                    reason="a reviewer rejected the lesson, so its terms are free again",
                )
            return
        mine = [row for row in writer.reservations() if row.run_id == store.record.run_id]
        if mine:
            store.note(
                "commitments_still_reserved",
                count=len(mine),
                values=self._describe(mine),
                reason=f"the run is {status}; its claims are settled when it ends",
            )

    @staticmethod
    def _emit_delivered(store: RunStore) -> bool:
        entry = store.emit_state()
        return entry is None or str(entry.get("state")) in EMIT_DELIVERED_STATES

    @staticmethod
    def _describe(rows: Sequence[LedgerRow]) -> list[str]:
        return [f"{row.commitment_type}:{row.value}" for row in rows]


__all__ = [
    "RESERVATION_LEASE_SECONDS",
    "CommitProtocol",
    "PlacementRejected",
    "ReconcileHalt",
]
