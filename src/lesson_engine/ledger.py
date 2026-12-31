"""SQLite ledger of durable commitments, plus the single Writer that owns writes.

Invariants:

* ``UNIQUE(unit, commitment_type, value)`` -- the same commitment can never be
  recorded twice for a unit, so re-running a stage is harmless.
* append-only once committed -- a *committed* value is never mutated or
  deleted; a repeat write returns the original row. A *reservation* is not yet
  a commitment: it is one run's live claim on a value, and it is released if
  that run dies without delivering (ADR 0001).
* gate-gated -- :class:`LedgerWriter` is only called after a stage's gates pass.
* two-phase -- :meth:`LedgerWriter.commit` writes a row ``reserved`` by the
  running run. :meth:`LedgerWriter.confirm_reservations` makes this run's
  reservations permanent once the lesson is delivered;
  :meth:`LedgerWriter.release_reservations` hands them back when it is not.
  Without this, a crash between the ledger write and delivery leaves the
  unique constraint holding terms hostage for a lesson that never shipped --
  the constraint causing the failure it exists to prevent (ADR 0001, #61).
* single writer -- every write in the engine, including writes produced by
  concurrent fan-in sub-tasks, funnels through one :class:`LedgerWriter`
  instance behind one lock. Nothing else touches the database.
* encapsulated -- :class:`LedgerWriter` owns the connection and the file path as
  private state, and every statement in the engine is issued from this module.
  Callers that only need to read are handed a :class:`LedgerReader`, which holds
  no connection, no path, and no way to write. ``tests/test_ledger.py`` scans the
  package and fails if any other module so much as imports ``sqlite3``.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from .errors import LedgerError

#: The ledger file name inside a run directory. Nothing outside this module
#: needs to spell it.
LEDGER_FILENAME = "ledger.sqlite3"

#: One run's live claim on a value. It occupies the unique slot -- a concurrent
#: run must not take the same prop -- but it is not yet permanent.
RESERVED = "reserved"

#: Delivered. From here the row is append-only and nothing releases it.
COMMITTED = "committed"

#: Every state a row can be in. A row is always in exactly one of them.
RESERVATION_STATES: tuple[str, ...] = (RESERVED, COMMITTED)

TABLES = """
CREATE TABLE IF NOT EXISTS commitments (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    unit            TEXT NOT NULL,
    commitment_type TEXT NOT NULL,
    value           TEXT NOT NULL,
    source_stage    TEXT NOT NULL,
    run_id          TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    lesson_id       TEXT,
    durable_block_id TEXT,
    state           TEXT NOT NULL DEFAULT 'committed',
    UNIQUE(unit, commitment_type, value)
);
"""

#: Run *after* the migrations, never with the tables. An index names a column,
#: and against a ledger written before that column existed the index statement
#: is the first thing to fail -- before the migration that would have added it.
INDEXES = """
CREATE INDEX IF NOT EXISTS idx_commitments_unit ON commitments(unit);
CREATE INDEX IF NOT EXISTS idx_commitments_unit_type ON commitments(unit, commitment_type);
CREATE INDEX IF NOT EXISTS idx_commitments_state ON commitments(state, run_id);
"""

#: Ledgers written before ADR 0001 landed have no ``state`` column. Their rows
#: predate reservations and were permanent the moment they were written, so the
#: default the column is added with -- ``committed`` -- is the truthful value
#: for every one of them. Nothing is rewritten and nothing is released.
MIGRATIONS: tuple[tuple[str, str], ...] = (
    ("state", "ALTER TABLE commitments ADD COLUMN state TEXT NOT NULL DEFAULT 'committed'"),
)


def _utcnow() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass(frozen=True)
class Commitment:
    """A proposed commitment, before it reaches the ledger."""

    unit: str
    commitment_type: str
    value: str
    source_stage: str
    lesson_id: str | None = None
    durable_block_id: str | None = None

    def normalised(self) -> Commitment:
        return Commitment(
            unit=self.unit.strip(),
            commitment_type=self.commitment_type.strip(),
            value=" ".join(self.value.split()),
            source_stage=self.source_stage.strip(),
            lesson_id=self.lesson_id,
            durable_block_id=self.durable_block_id,
        )


@dataclass(frozen=True)
class LedgerRow:
    """A stored commitment."""

    id: int
    unit: str
    commitment_type: str
    value: str
    source_stage: str
    run_id: str
    created_at: str
    lesson_id: str | None = None
    durable_block_id: str | None = None
    #: ``reserved`` while the run that claimed it is still in flight,
    #: ``committed`` once the lesson was delivered (ADR 0001).
    state: str = COMMITTED

    @property
    def reserved(self) -> bool:
        return self.state == RESERVED

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "unit": self.unit,
            "commitment_type": self.commitment_type,
            "value": self.value,
            "source_stage": self.source_stage,
            "run_id": self.run_id,
            "created_at": self.created_at,
            "lesson_id": self.lesson_id,
            "durable_block_id": self.durable_block_id,
            "state": self.state,
        }


@dataclass
class WriteResult:
    """What a write attempt actually changed."""

    inserted: list[LedgerRow] = field(default_factory=list)
    existing: list[LedgerRow] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.inserted) + len(self.existing)

    def to_dict(self) -> dict[str, Any]:
        return {
            "inserted": [row.to_dict() for row in self.inserted],
            "existing": [row.to_dict() for row in self.existing],
        }


@runtime_checkable
class LedgerReaderProtocol(Protocol):
    """The read face every ledger backend presents to gates and prompt assembly.

    SQLite (:class:`LedgerReader`) and Firestore
    (:class:`~lesson_engine.firestore_ledger.FirestoreLedgerReader`) both
    satisfy it, so nothing above the ledger knows which store it is reading.
    """

    def search(
        self,
        unit: str,
        *,
        commitment_type: str | None = None,
        value: str | None = None,
    ) -> list[LedgerRow]: ...

    def find_one(self, unit: str, commitment_type: str, value: str) -> LedgerRow | None: ...

    def count(self, unit: str | None = None) -> int: ...

    def snapshot(self, unit: str) -> dict[str, Any]: ...


@runtime_checkable
class LedgerWriterProtocol(Protocol):
    """The single write path, whatever the backing store.

    ``commit`` is search-then-insert, idempotent, append-only, and returns the
    same :class:`WriteResult` from every backend: the first writer's row wins
    and a repeat commit reports the row as ``existing`` rather than inserting.
    """

    @property
    def run_id(self) -> str: ...

    @property
    def reader(self) -> LedgerReaderProtocol: ...

    def commit(self, commitments: Iterable[Commitment]) -> WriteResult: ...

    # ---- the second phase (ADR 0001) ------------------------------------
    # Every backend has to answer these, because the crash window they close
    # is a property of the sequence (ledger write -> emit -> run-state write),
    # not of any one store.

    def confirm_reservations(self, *, run_id: str | None = None) -> list[LedgerRow]: ...

    def release_reservations(self, *, run_id: str | None = None) -> list[LedgerRow]: ...

    def reservations(self, *, exclude_run: str | None = None) -> list[LedgerRow]: ...

    def reclaim(self, rows: Iterable[LedgerRow]) -> list[LedgerRow]: ...

    def close(self) -> None: ...


def _row_to_ledger_row(row: sqlite3.Row) -> LedgerRow:
    return LedgerRow(
        id=row["id"],
        unit=row["unit"],
        commitment_type=row["commitment_type"],
        value=row["value"],
        source_stage=row["source_stage"],
        run_id=row["run_id"],
        created_at=row["created_at"],
        lesson_id=row["lesson_id"],
        durable_block_id=row["durable_block_id"],
        state=row["state"],
    )


class LedgerReader:
    """Read-only view of the ledger.

    This is what gates, prompt assembly, and anything else that needs to know
    what a unit has already committed receive. It holds the writer, not the
    connection, so there is no route from here to a statement of the caller's
    own choosing -- and no ``commit`` to call.
    """

    def __init__(self, writer: LedgerWriter):
        self._writer = writer

    def search(
        self,
        unit: str,
        *,
        commitment_type: str | None = None,
        value: str | None = None,
    ) -> list[LedgerRow]:
        # Same module, one unit of encapsulation: the reader is the writer's
        # public read face, so reaching its private query helpers is deliberate.
        return self._writer._search(unit, commitment_type=commitment_type, value=value)

    def find_one(self, unit: str, commitment_type: str, value: str) -> LedgerRow | None:
        return self._writer._find_one(unit, commitment_type, value)

    def count(self, unit: str | None = None) -> int:
        return self._writer._count(unit)

    def snapshot(self, unit: str) -> dict[str, Any]:
        return self._writer._snapshot(unit)


class LedgerWriter:
    """The ONLY writer, and the only holder of the database.

    Search-then-upsert, idempotent, append-only, thread-safe. The connection and
    the path are private: a caller supplies a path once, at construction, and can
    never get one back out.
    """

    def __init__(
        self,
        path: str | Path,
        *,
        run_id: str,
        clock: Callable[[], str] = _utcnow,
    ):
        self._path = Path(path)
        if str(self._path) != ":memory:":
            self._path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self._path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(TABLES)
        self._migrate()
        self._conn.executescript(INDEXES)
        self._conn.commit()

        self._run_id = run_id
        self._clock = clock
        self._lock = threading.Lock()
        self._reader = LedgerReader(self)
        #: every thread that has performed a write; asserted to be a single
        #: thread by the fan-in tests
        self.writer_threads: set[int] = set()
        self.write_log: list[dict[str, Any]] = []

    @classmethod
    def in_directory(
        cls,
        directory: str | Path,
        *,
        run_id: str,
        clock: Callable[[], str] = _utcnow,
    ) -> LedgerWriter:
        """Open the ledger belonging to one directory, e.g. a run's own directory."""
        return cls(Path(directory) / LEDGER_FILENAME, run_id=run_id, clock=clock)

    @property
    def reader(self) -> LedgerReader:
        """Read-only access for callers that need to check prior commitments."""
        return self._reader

    @property
    def run_id(self) -> str:
        return self._run_id

    def close(self) -> None:
        self._conn.close()

    def _migrate(self) -> None:
        """Bring an older ledger file up to the current column set.

        ``CREATE TABLE IF NOT EXISTS`` is a no-op against an existing table, so
        a ledger written before a column existed would otherwise keep working
        until the first statement that names it. Checked rather than attempted
        blindly: SQLite has no ``ADD COLUMN IF NOT EXISTS``.
        """
        present = {row["name"] for row in self._conn.execute("PRAGMA table_info(commitments)")}
        for column, statement in MIGRATIONS:
            if column not in present:
                self._conn.execute(statement)

    # ---- reads: every SELECT in the engine lives here --------------------
    def _search(
        self,
        unit: str,
        *,
        commitment_type: str | None = None,
        value: str | None = None,
    ) -> list[LedgerRow]:
        sql = "SELECT * FROM commitments WHERE unit = ?"
        params: list[Any] = [unit]
        if commitment_type is not None:
            sql += " AND commitment_type = ?"
            params.append(commitment_type)
        if value is not None:
            sql += " AND value = ?"
            params.append(value)
        sql += " ORDER BY id"
        return [_row_to_ledger_row(row) for row in self._conn.execute(sql, params)]

    def _find_one(self, unit: str, commitment_type: str, value: str) -> LedgerRow | None:
        rows = self._search(unit, commitment_type=commitment_type, value=value)
        return rows[0] if rows else None

    def _count(self, unit: str | None = None) -> int:
        if unit is None:
            cursor = self._conn.execute("SELECT COUNT(*) FROM commitments")
        else:
            cursor = self._conn.execute("SELECT COUNT(*) FROM commitments WHERE unit = ?", (unit,))
        return int(cursor.fetchone()[0])

    def _snapshot(self, unit: str) -> dict[str, Any]:
        """Serialisable view of a unit's commitments, for the run directory."""
        rows = self._search(unit)
        by_type: dict[str, list[str]] = {}
        for row in rows:
            by_type.setdefault(row.commitment_type, []).append(row.value)
        return {
            "unit": unit,
            "count": len(rows),
            "by_type": by_type,
            "rows": [row.to_dict() for row in rows],
        }

    # ---- the one write path ----------------------------------------------
    def commit(self, commitments: Iterable[Commitment]) -> WriteResult:
        """Write commitments. Call this only after a stage's gates have passed."""
        result = WriteResult()
        pending: Sequence[Commitment] = [c.normalised() for c in commitments]
        if not pending:
            return result

        with self._lock:
            self.writer_threads.add(threading.get_ident())
            conn = self._conn
            for commitment in pending:
                if not commitment.value:
                    raise LedgerError(
                        f"refusing to store an empty {commitment.commitment_type!r} commitment"
                    )
                # search ...
                existing = self._find_one(
                    commitment.unit, commitment.commitment_type, commitment.value
                )
                if existing is not None:
                    # ... then no-op: append-only means the first writer wins.
                    result.existing.append(existing)
                    continue
                # ... then upsert.
                # Written RESERVED, not committed: this run has claimed the
                # value, and keeps it only if the lesson is delivered. See
                # confirm_reservations / release_reservations (ADR 0001).
                cursor = conn.execute(
                    """
                    INSERT INTO commitments
                        (unit, commitment_type, value, source_stage, run_id, created_at,
                         lesson_id, durable_block_id, state)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(unit, commitment_type, value) DO NOTHING
                    """,
                    (
                        commitment.unit,
                        commitment.commitment_type,
                        commitment.value,
                        commitment.source_stage,
                        self._run_id,
                        self._clock(),
                        commitment.lesson_id,
                        commitment.durable_block_id,
                        RESERVED,
                    ),
                )
                if cursor.rowcount == 0:  # raced with another writer
                    row = self._find_one(
                        commitment.unit, commitment.commitment_type, commitment.value
                    )
                    if row is not None:
                        result.existing.append(row)
                    continue
                row = self._find_one(commitment.unit, commitment.commitment_type, commitment.value)
                if row is None:
                    raise LedgerError(
                        f"inserted {commitment.commitment_type!r} commitment "
                        f"{commitment.value!r} could not be read back"
                    )
                result.inserted.append(row)
            conn.commit()

        self.write_log.append(
            {
                "run_id": self._run_id,
                "inserted": len(result.inserted),
                "existing": len(result.existing),
                "stages": sorted({c.source_stage for c in pending}),
            }
        )
        return result

    # ---- the second phase: reservations become commitments, or go back ---
    def confirm_reservations(self, *, run_id: str | None = None) -> list[LedgerRow]:
        """Make a run's reservations permanent. Call this only after delivery.

        From here the rows are append-only in the full sense: nothing in this
        module can release or rewrite them, and a later run finding one is
        told the value is taken, full stop.
        """
        return self._set_state(run_id or self._run_id, COMMITTED)

    def release_reservations(self, *, run_id: str | None = None) -> list[LedgerRow]:
        """Hand a run's unconfirmed claims back to the pool.

        Called when a run ends without delivering. The rows are *deleted*
        rather than marked, because a released reservation is not a fact about
        the unit -- the lesson never claimed these terms in any way a later run
        should have to read, and leaving tombstones behind would make
        ``search`` answer "taken" for values that are free.
        """
        target = run_id or self._run_id
        with self._lock:
            rows = self._reserved(run_id=target)
            if rows:
                self._conn.execute(
                    "DELETE FROM commitments WHERE state = ? AND run_id = ?",
                    (RESERVED, target),
                )
                self._conn.commit()
        return rows

    def reservations(self, *, exclude_run: str | None = None) -> list[LedgerRow]:
        """Every live reservation, for the sweep at the top of a run.

        ``exclude_run`` leaves out the caller's own, so what comes back is
        exactly "claims held by somebody else" -- some of whom may no longer
        exist. This module cannot tell which: whether a run is still alive is
        a fact about the run store, so the caller decides and calls
        :meth:`reclaim` with the rows it has evidence for.
        """
        with self._lock:
            return self._reserved(exclude_run=exclude_run)

    def reclaim(self, rows: Iterable[LedgerRow]) -> list[LedgerRow]:
        """Delete named reservations whose owner is gone.

        Refuses to touch a committed row. A caller that has mistaken a
        delivered lesson's commitment for an abandoned claim should get an
        error, not a silent deletion -- this is the one method in the module
        that removes anything.
        """
        wanted = list(rows)
        if not wanted:
            return []
        with self._lock:
            reclaimed: list[LedgerRow] = []
            for row in wanted:
                cursor = self._conn.execute("SELECT * FROM commitments WHERE id = ?", (row.id,))
                stored = cursor.fetchone()
                if stored is None:
                    continue  # already reclaimed, by a concurrent sweep or a release
                current = _row_to_ledger_row(stored)
                if current.state != RESERVED:
                    raise LedgerError(
                        f"refusing to reclaim {current.commitment_type!r} commitment "
                        f"{current.value!r}: it is {current.state!r}, not a reservation"
                    )
                self._conn.execute("DELETE FROM commitments WHERE id = ?", (row.id,))
                reclaimed.append(current)
            self._conn.commit()
        return reclaimed

    def _reserved(
        self, *, run_id: str | None = None, exclude_run: str | None = None
    ) -> list[LedgerRow]:
        sql = "SELECT * FROM commitments WHERE state = ?"
        params: list[Any] = [RESERVED]
        if run_id is not None:
            sql += " AND run_id = ?"
            params.append(run_id)
        if exclude_run is not None:
            sql += " AND run_id != ?"
            params.append(exclude_run)
        sql += " ORDER BY id"
        return [_row_to_ledger_row(row) for row in self._conn.execute(sql, params)]

    def _set_state(self, run_id: str, state: str) -> list[LedgerRow]:
        with self._lock:
            rows = self._reserved(run_id=run_id)
            if rows:
                self._conn.execute(
                    "UPDATE commitments SET state = ? WHERE state = ? AND run_id = ?",
                    (state, RESERVED, run_id),
                )
                self._conn.commit()
        return [replace(row, state=state) for row in rows]
