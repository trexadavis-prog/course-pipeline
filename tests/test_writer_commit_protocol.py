"""ADR 0001, the writer commit protocol (#61).

Three durable writes happen in a row and none of them is atomic with the
next: the ledger upsert, the outbound emit, and the run-state write. A crash
between the first and the last used to leave claimed props, hooks, scriptures,
links and modalities attached to a lesson the run never finished, and
``UNIQUE(unit, commitment_type, value)`` then made those terms permanently
unavailable to the retry -- the constraint causing the exact failure it exists
to prevent, from the other direction.

The protocol splits the ledger write in two. A row is written *reserved*: one
run's live claim, which becomes a commitment when the lesson is delivered and
goes back to the pool when the run holding it is shown to be gone. The emit
gets a journal so the one unobservable window has a name.

These tests are organised the way the protocol is: the ledger's two phases,
then the sweep that decides whose claim is still real, then the emit journal
and what a resume does with it.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, ClassVar

import pytest

from lesson_engine.emitters import (
    EMIT_EMITTED,
    EMIT_EMITTING,
    EMIT_FAILED,
    EMIT_UNVERIFIED,
    EMIT_VERIFIED,
    VERIFY_ABSENT,
    VERIFY_MATCH,
    EmitRequest,
    EmitResult,
    EmitVerification,
)
from lesson_engine.errors import EmitError, LedgerError
from lesson_engine.ledger import COMMITTED, RESERVED, Commitment, LedgerWriter
from lesson_engine.runstore import RunStore

# ==========================================================================
# 1. The ledger's two phases
# ==========================================================================


def commitment(value: str, *, unit: str = "unit-1", stage: str = "stage-1-skill-1") -> Commitment:
    return Commitment(
        unit=unit,
        commitment_type="vocabulary",
        value=value,
        source_stage=stage,
        lesson_id="u01-l01",
    )


def test_a_write_reserves_the_value_rather_than_committing_it(ledger_path: Path) -> None:
    """The first phase. Nothing is permanent until a lesson is delivered."""
    writer = LedgerWriter(ledger_path, run_id="run-a")

    [row] = writer.commit([commitment("covenant")]).inserted

    assert row.state == RESERVED
    assert row.reserved is True
    # And it is still a claim: a second run asking for the same value is
    # refused exactly as it would be for a committed row.
    other = LedgerWriter(ledger_path, run_id="run-b")
    assert other.commit([commitment("covenant")]).inserted == []


def test_confirming_makes_a_reservation_permanent(ledger_path: Path) -> None:
    writer = LedgerWriter(ledger_path, run_id="run-a")
    writer.commit([commitment("covenant"), commitment("atonement")])

    confirmed = writer.confirm_reservations()

    assert sorted(row.value for row in confirmed) == ["atonement", "covenant"]
    assert all(row.state == COMMITTED for row in confirmed)
    assert [row.state for row in writer.reader.search("unit-1")] == [COMMITTED, COMMITTED]


def test_a_confirmed_row_can_no_longer_be_taken(ledger_path: Path) -> None:
    """Append-only, in the full sense, from the moment delivery is proven.

    This is the boundary the whole protocol turns on. Before it, a row is one
    run's claim and another run may take it on evidence. After it, nothing in
    the module can release or rewrite it.
    """
    writer = LedgerWriter(ledger_path, run_id="run-a")
    [row] = writer.commit([commitment("covenant")]).inserted
    writer.confirm_reservations()

    with pytest.raises(LedgerError, match="covenant"):
        writer.reclaim([row])

    assert writer.release_reservations(run_id="run-a") == []
    assert writer.reader.find_one("unit-1", "vocabulary", "covenant") is not None


def test_releasing_frees_the_value_instead_of_leaving_a_tombstone(ledger_path: Path) -> None:
    """A released reservation is not a fact about the unit.

    The lesson never claimed these terms in any way a later run should have to
    read, so a marker row would be worse than nothing: ``search`` would keep
    answering "taken" for a value that is free.
    """
    writer = LedgerWriter(ledger_path, run_id="run-a")
    writer.commit([commitment("covenant")])

    released = writer.release_reservations()

    assert [row.value for row in released] == ["covenant"]
    assert writer.reader.search("unit-1") == []
    assert writer.reader.find_one("unit-1", "vocabulary", "covenant") is None

    # And the value is genuinely available again, not merely invisible.
    later = LedgerWriter(ledger_path, run_id="run-b")
    assert [row.value for row in later.commit([commitment("covenant")]).inserted] == ["covenant"]


def test_reclaiming_refuses_anything_that_is_not_a_live_reservation(ledger_path: Path) -> None:
    """``reclaim`` is the one method in the module that removes a committed-
    looking row, so it re-reads every row and refuses on anything but RESERVED.

    A caller holding a stale row object -- read before the holding run
    confirmed it -- must not be able to delete a commitment with it.
    """
    writer = LedgerWriter(ledger_path, run_id="run-a")
    [stale] = writer.commit([commitment("covenant")]).inserted
    writer.confirm_reservations()

    assert stale.state == RESERVED  # the caller's copy still says so
    with pytest.raises(LedgerError):
        writer.reclaim([stale])


def test_reservations_can_leave_the_asking_run_out(ledger_path: Path) -> None:
    """The sweep asks "whose claims are not mine?", and must get an answer."""
    LedgerWriter(ledger_path, run_id="ghost").commit([commitment("covenant")])
    mine = LedgerWriter(ledger_path, run_id="run-b")
    mine.commit([commitment("atonement")])

    assert [row.value for row in mine.reservations(exclude_run="run-b")] == ["covenant"]
    assert sorted(row.value for row in mine.reservations()) == ["atonement", "covenant"]


def test_a_ledger_written_before_the_protocol_reads_as_committed(tmp_path: Path) -> None:
    """The migration, and why its default is the truthful one.

    Rows written before ADR 0001 had no second phase: they were permanent the
    moment they were written. ``committed`` is what they always meant, so the
    upgrade releases nothing and rewrites nothing.
    """
    path = tmp_path / "old.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute(
            "CREATE TABLE commitments ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, unit TEXT NOT NULL, "
            "commitment_type TEXT NOT NULL, value TEXT NOT NULL, "
            "source_stage TEXT NOT NULL, run_id TEXT NOT NULL, "
            "created_at TEXT NOT NULL, lesson_id TEXT, durable_block_id TEXT, "
            "UNIQUE(unit, commitment_type, value))"
        )
        db.execute(
            "INSERT INTO commitments "
            "(unit, commitment_type, value, source_stage, run_id, created_at) "
            "VALUES ('unit-1', 'vocabulary', 'covenant', 'stage-1-skill-1', 'old-run', 'then')"
        )

    writer = LedgerWriter(path, run_id="new-run")

    [row] = writer.reader.search("unit-1")
    assert row.state == COMMITTED
    assert writer.reservations() == []
    assert writer.release_reservations(run_id="old-run") == []


# ==========================================================================
# 2. Whose claim is still real
# ==========================================================================


def reserve_for(ledger_path: Path, run_id: str, value: str) -> None:
    """Leave one run's claim in the shared ledger and walk away from it."""
    writer = LedgerWriter(ledger_path, run_id=run_id)
    writer.commit([commitment(value)])
    writer.close()


def holder_run(runs_root: Path, job: Any, status: str) -> str:
    """A run record for the run holding a claim, ended the given way."""
    store = RunStore.create(runs_root, job=job.to_dict(), pipeline=[])
    if status != "running":
        store.record.transition(status)
    store.save()
    return str(store.record.run_id)


def notes(run_dir: Path, event: str) -> list[dict[str, Any]]:
    history = json.loads((run_dir / "run.json").read_text())["history"]
    return [note for note in history if note["event"] == event]


def test_a_dead_run_hands_its_terms_back_to_the_next_one(
    job: Any, engine_factory: Any, ledger_path: Path, tmp_path: Path
) -> None:
    """#61's headline failure, from the side that used to lose.

    The holding run ended FAILED and nobody is repairing it. Its claim must
    not outrank a lesson being written now.
    """
    runs_root = tmp_path / "runs"
    dead = holder_run(runs_root, job, "failed")
    reserve_for(ledger_path, dead, "covenant")

    result = engine_factory(job).start(job)

    [note] = notes(result.run_dir, "reservations_reclaimed")
    assert note["values"] == ["vocabulary:covenant"]
    assert note["runs"] == [dead]
    reader = LedgerWriter(ledger_path, run_id="check").reader
    assert reader.find_one("unit-1", "vocabulary", "covenant") is None


def test_a_run_halted_for_a_person_keeps_its_terms(
    job: Any, engine_factory: Any, ledger_path: Path, tmp_path: Path
) -> None:
    """The failure the reclaim rule exists to avoid causing.

    A halted run is not a dead run -- it is the pipeline working as designed,
    waiting on a reviewer. Stealing its vocabulary would break the lesson it
    is holding open, and break it silently.
    """
    runs_root = tmp_path / "runs"
    waiting = holder_run(runs_root, job, "halted")
    reserve_for(ledger_path, waiting, "covenant")

    result = engine_factory(job).start(job)

    assert notes(result.run_dir, "reservations_reclaimed") == []
    [note] = notes(result.run_dir, "reservations_left_alone")
    assert "halted for a person" in note["holders"][waiting]
    reader = LedgerWriter(ledger_path, run_id="check").reader
    assert reader.find_one("unit-1", "vocabulary", "covenant") is not None


def test_a_run_that_completed_without_settling_keeps_its_terms(
    job: Any, engine_factory: Any, ledger_path: Path, tmp_path: Path
) -> None:
    """Complete and still reserved means the emit was never settled.

    The lesson may well exist at the destination. Those terms are spent even
    though nothing has proved it, and taking them would put the same word in
    two delivered lessons.
    """
    runs_root = tmp_path / "runs"
    finished = holder_run(runs_root, job, "complete")
    reserve_for(ledger_path, finished, "covenant")

    result = engine_factory(job).start(job)

    assert notes(result.run_dir, "reservations_reclaimed") == []
    [note] = notes(result.run_dir, "reservations_left_alone")
    assert "unsettled" in note["holders"][finished]


def test_a_running_holder_is_left_alone_inside_its_lease(
    job: Any, engine_factory: Any, ledger_path: Path, tmp_path: Path
) -> None:
    """``running`` is the ambiguous one: a killed process leaves the same
    record a working one has. Inside the lease it is presumed alive."""
    runs_root = tmp_path / "runs"
    live = holder_run(runs_root, job, "running")
    reserve_for(ledger_path, live, "covenant")

    result = engine_factory(job).start(job)

    assert notes(result.run_dir, "reservations_reclaimed") == []
    [note] = notes(result.run_dir, "reservations_left_alone")
    assert "within its lease" in note["holders"][live]


def test_a_running_holder_past_its_lease_is_presumed_gone(
    job: Any, engine_factory: Any, ledger_path: Path, tmp_path: Path
) -> None:
    """And outside it, presumed dead -- which is what a killed replica is.

    ``run.json`` is re-saved after every stage, checkpoint and trajectory, so
    a run that has written nothing for a whole lease is not slow.
    """
    runs_root = tmp_path / "runs"
    abandoned = holder_run(runs_root, job, "running")
    reserve_for(ledger_path, abandoned, "covenant")

    engine = engine_factory(job)
    engine.reservation_lease_seconds = 0
    result = engine.start(job)

    [note] = notes(result.run_dir, "reservations_reclaimed")
    assert note["values"] == ["vocabulary:covenant"]


def test_a_reservation_whose_run_left_no_record_is_reclaimed(
    job: Any, engine_factory: Any, ledger_path: Path
) -> None:
    """Nothing could ever confirm or release it, so it can only be stranded."""
    reserve_for(ledger_path, "a-run-that-never-existed", "covenant")

    result = engine_factory(job).start(job)

    [note] = notes(result.run_dir, "reservations_reclaimed")
    assert note["runs"] == ["a-run-that-never-existed"]


def test_a_completed_run_confirms_everything_it_claimed(
    job: Any, engine_factory: Any, ledger_path: Path
) -> None:
    """The second phase, end to end, on a real pipeline run."""
    result = engine_factory(job).start(job)

    assert result.status == "complete", result.message
    [note] = notes(result.run_dir, "commitments_confirmed")
    assert note["count"] > 0
    reader = LedgerWriter(ledger_path, run_id="check").reader
    rows = reader.search(job.lesson.unit)
    assert rows and all(row.state == COMMITTED for row in rows)


# ==========================================================================
# 3. The emit journal
# ==========================================================================


class WatchfulEmitter:
    """An emitter that reads the run's journal from inside the outbound call.

    This is the only way to pin the ordering that matters: the intent has to
    be on disk *before* anything leaves the process, because an intent written
    afterwards records nothing about the crash it exists to describe.
    """

    name = "watchful"
    config_keys: ClassVar[dict[str, str]] = {}

    def __init__(self, runs_root: Path, *, fail: bool = False):
        self.runs_root = runs_root
        self.fail = fail
        self.seen: dict[str, Any] | None = None

    def emit_lesson(self, request: EmitRequest) -> EmitResult:
        [run_dir] = [p for p in self.runs_root.iterdir() if p.name.endswith(request.run_id)]
        self.seen = json.loads((run_dir / "run.json").read_text())["emit_state"]
        if self.fail:
            raise EmitError("the destination said no")
        return EmitResult(emitter=self.name, status="dry_run", target_ref=None, payload={})


def test_the_intent_is_on_disk_before_the_call_goes_out(
    job: Any, engine_factory: Any, tmp_path: Path
) -> None:
    emitter = WatchfulEmitter(tmp_path / "runs")

    result = engine_factory(job, emitter=emitter).start(job)

    assert emitter.seen is not None, "the emitter was never called"
    assert emitter.seen["state"] == EMIT_EMITTING
    assert emitter.seen["dry_run"] is True
    assert result.status == "complete", result.message


def test_a_dry_run_closes_the_journal_at_emitted(job: Any, engine_factory: Any) -> None:
    """Nothing left the process, so a read-back could add nothing.

    Calling it VERIFIED would be the more convenient lie; EMITTED is what
    actually happened, and it still counts as delivered.
    """
    result = engine_factory(job).start(job)

    journal = json.loads((result.run_dir / "run.json").read_text())["emit_state"]
    assert journal["state"] == EMIT_EMITTED
    assert journal["dry_run"] is True


class ReadableEmitter(WatchfulEmitter):
    """The destination the pipeline does not have yet.

    Written here rather than in ``emitters/`` on purpose: the seam exists so
    the engine can be honest about which destinations can be re-read, and
    inventing a production emitter that claims the capability would defeat it.
    """

    name = "readable"

    def __init__(self, runs_root: Path, *, holds: bool):
        super().__init__(runs_root)
        self.holds = holds

    def verify_emitted(self, request: EmitRequest, result: EmitResult) -> EmitVerification:
        return EmitVerification(
            state=VERIFY_MATCH if self.holds else VERIFY_ABSENT,
            detail="read back" if self.holds else "the destination has no such page",
            target_ref="page-1",
        )


def live_journal(engine: Any, run_id: str, job_dict: dict[str, Any], emitter: Any) -> Any:
    """Close the journal for a *live* send against an already-finished run.

    A real end-to-end live run cannot be built here: the pre-flight gate
    refuses a live emit whose spec documents are not pinned to reviewed
    digests, which is a separate protection and one worth keeping in the way.
    So the run is real, the store is real, and only the send is posed.
    """
    from lesson_engine.commit_protocol import CommitProtocol
    from lesson_engine.job import JobFile

    live = JobFile.from_dict(
        {**job_dict, "options": {**job_dict["options"], "dry_run_emit": False}}
    )
    store = RunStore.open(engine.runs_root, run_id)
    protocol = CommitProtocol(runs_root=engine.runs_root, emitter=emitter)
    request = EmitRequest(run_id=run_id, lesson=live.lesson.to_dict(), blocks={}, dry_run=False)
    result = EmitResult(emitter=emitter.name, status="emitted", target_ref="page-1", payload={})
    return store, protocol.close_emit_journal(store, live, request, result)


def test_a_live_send_closes_at_unverified_while_no_destination_can_be_read(
    job: Any, job_dict: dict[str, Any], engine_factory: Any, tmp_path: Path
) -> None:
    """Blocker 3, recorded rather than papered over.

    No emitter implements the verification seam today, so a real send is
    delivered and unconfirmed. The run says which, in the journal rather than
    in a comment nobody reads after a crash.
    """
    engine = engine_factory(job)
    started = engine.start(job)

    store, journal = live_journal(engine, started.run_id, job_dict, WatchfulEmitter(tmp_path))

    assert journal["state"] == EMIT_UNVERIFIED
    assert "cannot be asked what it holds" in journal["detail"]
    assert notes(store.path, "emit_unverified")


def test_a_destination_that_can_be_read_closes_at_verified(
    job: Any, job_dict: dict[str, Any], engine_factory: Any, tmp_path: Path
) -> None:
    """And the seam works, so the day a read path exists nothing else moves."""
    engine = engine_factory(job)
    started = engine.start(job)

    _, journal = live_journal(
        engine, started.run_id, job_dict, ReadableEmitter(tmp_path, holds=True)
    )

    assert journal["state"] == EMIT_VERIFIED
    assert journal["verification"]["state"] == VERIFY_MATCH


def test_a_read_back_that_finds_nothing_is_not_a_confirmation(
    job: Any, job_dict: dict[str, Any], engine_factory: Any, tmp_path: Path
) -> None:
    """A destination that answers "no such thing" has told us something real,
    and what it told us is not that the lesson is there."""
    engine = engine_factory(job)
    started = engine.start(job)

    _, journal = live_journal(
        engine, started.run_id, job_dict, ReadableEmitter(tmp_path, holds=False)
    )

    assert journal["state"] == EMIT_UNVERIFIED
    assert journal["verification"]["state"] == VERIFY_ABSENT


def test_an_emitter_that_raises_does_not_leave_the_journal_at_emitting(
    job: Any, engine_factory: Any, tmp_path: Path
) -> None:
    """A known failure must not send a later resume to a person.

    EMITTING means "nobody can say"; a raise says it plainly, and the journal
    has to record the difference or every failed send becomes a manual check.
    """
    emitter = WatchfulEmitter(tmp_path / "runs", fail=True)

    with pytest.raises(EmitError):
        engine_factory(job, emitter=emitter).start(job)

    [run_dir] = [path for path in (tmp_path / "runs").iterdir() if path.is_dir()]
    journal = json.loads((run_dir / "run.json").read_text())["emit_state"]
    assert journal["state"] == EMIT_FAILED
    assert "the destination said no" in journal["error"]


# ==========================================================================
# 4. What a resume does with an unfinished emit
# ==========================================================================


def strand_emit(run_dir: Path, *, dry_run: bool) -> None:
    """Put the run back exactly where a crash inside the emit window left it.

    The emit step is already marked passed -- it is marked before the emit
    runs -- so without reconciliation a resume walks straight past it.
    """
    record = json.loads((run_dir / "run.json").read_text())
    record["status"] = "running"
    record["emit"] = None
    record["emit_state"] = {
        "state": EMIT_EMITTING,
        "at": "then",
        "emitter": "notion",
        "dry_run": dry_run,
        "lesson_id": "u01-l01",
    }
    (run_dir / "run.json").write_text(json.dumps(record), encoding="utf-8")


def test_a_resume_through_an_unreconcilable_emit_calls_a_person(
    job: Any, engine_factory: Any
) -> None:
    """The crash window, closed the only honest way available today.

    With no read path anywhere, the engine cannot tell a delivered lesson from
    an undelivered one. Resuming blind would either double-deliver or report a
    lesson that does not exist, so it stops and says which check to make.
    """
    engine = engine_factory(job)
    result = engine.start(job)
    strand_emit(result.run_dir, dry_run=False)

    resumed = engine.resume(result.run_id)

    assert resumed.status == "halted"
    assert resumed.halted_at == "emit"
    assert "interrupted while emitting" in resumed.message
    assert "double-deliver" in resumed.message
    assert notes(result.run_dir, "emit_unreconcilable")
    # And it gives nothing back on the way out: an emit nobody can describe is
    # not evidence that the terms are free.
    assert notes(result.run_dir, "commitments_released") == []


def test_a_resume_through_an_interrupted_dry_run_simply_emits_again(
    job: Any, engine_factory: Any
) -> None:
    """The exception is by evidence, not convenience.

    The journal records that nothing was sent, so there is nothing at any
    destination to reconcile and the step can just be run again.
    """
    engine = engine_factory(job)
    result = engine.start(job)
    strand_emit(result.run_dir, dry_run=True)

    resumed = engine.resume(result.run_id)

    assert resumed.status == "complete", resumed.message
    assert resumed.emit is not None
    assert notes(result.run_dir, "emit_retried_after_crash")
    journal = json.loads((result.run_dir / "run.json").read_text())["emit_state"]
    assert journal["state"] == EMIT_EMITTED
