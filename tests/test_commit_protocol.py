"""Direct tests for :mod:`lesson_engine.commit_protocol` through its narrow interface.

These exercise ADR 0001's reconciliation, reservation-lease sweep, placement
validation, and verification error paths with only a ``RunStore``, a
``LedgerWriter``, and a fake ``Emitter`` — no ``Engine`` required.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from lesson_engine.commit_protocol import (
    CommitProtocol,
    PlacementRejected,
    ReconcileHalt,
)
from lesson_engine.emitters import (
    EMIT_EMITTED,
    EMIT_EMITTING,
    EMIT_UNVERIFIED,
    EmitRequest,
    EmitResult,
    EmitVerification,
)
from lesson_engine.job import JobFile
from lesson_engine.ledger import Commitment, LedgerWriter
from lesson_engine.runstore import STATUS_COMPLETE, STATUS_PENDING, STATUS_RUNNING, RunStore
from lesson_engine.sentinels import SentinelBlock
from lesson_engine.structure import StructureSchema


class _SimpleEmitter:
    name = "simple"

    def emit_lesson(self, request: EmitRequest) -> EmitResult:
        return EmitResult(
            emitter=self.name,
            status="dry_run" if request.dry_run else "emitted",
            target_ref="ref-1",
            payload={"blocks": sorted(request.blocks)},
        )


class _CrashingVerifyEmitter(_SimpleEmitter):
    name = "crashing-verify"

    def verify_emitted(self, request: EmitRequest, result: EmitResult) -> EmitVerification:
        raise RuntimeError("destination timed out")


def _make_job(*, dry_run: bool = True) -> JobFile:
    return JobFile.from_dict(
        {
            "schema_version": 1,
            "lesson": {
                "unit": "unit-01",
                "lesson_id": "u01-l01",
                "phase": "1",
                "lesson_type": "standard",
                "title": "Test Lesson",
            },
            "source_bundle": {"kind": "inline", "location": "inline://test"},
            "options": {"model": "mock", "dry_run_emit": dry_run},
        }
    )


def test_reconcile_halts_live_emitting_and_retries_dry_run(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    ledger = tmp_path / "ledger.sqlite3"
    store = RunStore.create(runs_root, job=_make_job().to_dict(), run_id="run-live")
    store.record.stage("stage-5-skill-5").transition("passed")
    store.write_emit_state(
        EMIT_EMITTING, emitter="notion", dry_run=False, lesson_id="u01-l01"
    )
    protocol = CommitProtocol(runs_root=runs_root, emitter=_SimpleEmitter())
    writer = LedgerWriter(ledger, run_id="run-live")

    halt = protocol.reconcile_and_sweep(store, writer, emit_stage="stage-5-skill-5")
    assert isinstance(halt, ReconcileHalt)
    assert halt.halted_at == "emit"
    assert "interrupted while emitting" in halt.message

    # Dry-run crash reopens the emit stage and allows continuation.
    dry_store = RunStore.create(
        runs_root, job=_make_job(dry_run=True).to_dict(), run_id="run-dry"
    )
    dry_store.record.stage("stage-5-skill-5").transition("passed")
    dry_store.write_emit_state(
        EMIT_EMITTING, emitter="notion", dry_run=True, lesson_id="u01-l01"
    )
    dry_writer = LedgerWriter(ledger, run_id="run-dry")
    assert protocol.reconcile_and_sweep(dry_store, dry_writer, emit_stage="stage-5-skill-5") is None
    assert dry_store.record.stage("stage-5-skill-5").status == STATUS_PENDING


def test_sweep_respects_injected_clock_lease_and_completed_unsettled(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    ledger = tmp_path / "ledger.sqlite3"
    base_time = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)

    # Holder A: running, untouched for 7 hours -> expired -> reclaimed.
    stale_at = (base_time - timedelta(hours=7)).isoformat()
    holder_a = RunStore.create(
        runs_root, job=_make_job().to_dict(), run_id="run-stale", clock=lambda: stale_at
    )
    holder_a.record.status = STATUS_RUNNING
    holder_a.save()
    writer_a = LedgerWriter(ledger, run_id="run-stale")
    writer_a.commit([Commitment(unit="unit-01", lesson_id="u01-l01", commitment_type="prop", value="lantern", source_stage="stage-1-skill-1")])

    # Holder B: completed with unsettled reservation -> left alone.
    holder_b = RunStore.create(runs_root, job=_make_job().to_dict(), run_id="run-complete")
    holder_b.record.status = STATUS_COMPLETE
    holder_b.save()
    writer_b = LedgerWriter(ledger, run_id="run-complete")
    writer_b.commit([Commitment(unit="unit-01", lesson_id="u01-l02", commitment_type="prop", value="compass", source_stage="stage-1-skill-1")])

    # Holder C: running with unparseable timestamp -> treated as not expired -> left alone.
    holder_c = RunStore.create(
        runs_root, job=_make_job().to_dict(), run_id="run-bad-ts", clock=lambda: "not-a-timestamp"
    )
    holder_c.record.status = STATUS_RUNNING
    holder_c.save()
    writer_c = LedgerWriter(ledger, run_id="run-bad-ts")
    writer_c.commit([Commitment(unit="unit-01", lesson_id="u01-l03", commitment_type="prop", value="rope", source_stage="stage-1-skill-1")])

    # Fresh run sweeps with deterministic clock.
    current = RunStore.create(runs_root, job=_make_job().to_dict(), run_id="run-current")
    events: list[tuple[str, dict[str, Any]]] = []
    protocol = CommitProtocol(
        runs_root=runs_root,
        emitter=_SimpleEmitter(),
        reservation_lease_seconds=6 * 3600,
        now=lambda: base_time,
        on_event=lambda _store, kind, _step, payload: events.append((kind, payload)),
    )
    current_writer = LedgerWriter(ledger, run_id="run-current")

    assert protocol.reconcile_and_sweep(current, current_writer, emit_stage=None) is None
    remaining = {row.value for row in current_writer.reservations()}
    assert "lantern" not in remaining
    assert "compass" in remaining
    assert "rope" in remaining
    assert events == [("reservations_reclaimed", {"count": 1})]


def test_deliver_records_unverified_when_readback_raises_and_rejects_bad_placement(
    tmp_path: Path,
) -> None:
    runs_root = tmp_path / "runs"
    store = RunStore.create(
        runs_root, job=_make_job(dry_run=False).to_dict(), run_id="run-verify-err"
    )
    protocol = CommitProtocol(runs_root=runs_root, emitter=_CrashingVerifyEmitter())
    blocks = {"lms_record": SentinelBlock(name="lms_record", type="markdown", payload="hello")}

    result = protocol.deliver(store, _make_job(dry_run=False), blocks, stage_id="stage-5-skill-5")
    assert isinstance(result, EmitResult)
    state = store.emit_state()
    assert state is not None
    assert state["state"] == EMIT_UNVERIFIED
    assert "destination timed out" in state["detail"]

    # Structure placement failure stops before calling the emitter.
    schema = StructureSchema.load(Path("registry/structure/stub_course.json"))
    bad_store = RunStore.create(
        runs_root, job=_make_job(dry_run=True).to_dict(), run_id="run-bad-place"
    )
    guarded = CommitProtocol(runs_root=runs_root, emitter=_SimpleEmitter(), structure=schema)
    rejected = guarded.deliver(bad_store, _make_job(dry_run=True), blocks, stage_id="stage-5-skill-5")
    assert isinstance(rejected, PlacementRejected)
    assert bad_store.emit_state() is None

    # Dry-run deliver without structure schema closes at EMIT_EMITTED.
    ok_store = RunStore.create(runs_root, job=_make_job(dry_run=True).to_dict(), run_id="run-ok")
    ok_protocol = CommitProtocol(runs_root=runs_root, emitter=_SimpleEmitter())
    delivered = ok_protocol.deliver(ok_store, _make_job(dry_run=True), blocks, stage_id="stage-5-skill-5")
    assert isinstance(delivered, EmitResult)
    ok_state = ok_store.emit_state()
    assert ok_state is not None
    assert ok_state["state"] == EMIT_EMITTED
