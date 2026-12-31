"""Firestore Native commitment ledger with deterministic document keys.

Invariants:
- Deterministic Document ID: hash(unit, commitment_type, value).
- Create-only idempotency: repeat writes for identical commitments return
  the existing document.
- Single writer behind a thread lock.
- Read-only reader projection without mutation permissions.
- The same :class:`~lesson_engine.ledger.WriteResult` shape as the SQLite
  writer, so the engine, runner, and fan-in never learn which store they use.
- The same two-phase commit (ADR 0001): a write reserves the document for the
  running run, and the reservation is confirmed on delivery or released if the
  run dies first. A document written before that landed has no ``state``
  field; it reads back as ``committed``, which is what it is.
"""

from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Iterable, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from google.api_core.exceptions import Conflict

from .errors import LedgerError
from .ledger import COMMITTED, RESERVED, Commitment, LedgerRow, WriteResult

DEFAULT_COLLECTION = "lesson_commitments"


def _utcnow() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def commitment_doc_id(unit: str, commitment_type: str, value: str) -> str:
    """Deterministic hash key for a commitment."""
    key = json.dumps(
        [unit.strip(), commitment_type.strip(), " ".join(value.split())],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _row_from_data(data: dict[str, Any]) -> LedgerRow:
    return LedgerRow(
        id=data.get("id", 0),
        unit=data["unit"],
        commitment_type=data["commitment_type"],
        value=data["value"],
        source_stage=data["source_stage"],
        run_id=data["run_id"],
        created_at=data["created_at"],
        lesson_id=data.get("lesson_id"),
        durable_block_id=data.get("durable_block_id"),
        state=data.get("state", COMMITTED),
    )


def open_collection(project: str | None, collection: str) -> Any:
    """Connect to Firestore Native and return the commitments collection.

    Imported lazily so local development never needs the Firestore client or
    credentials; only an explicitly configured Firestore backend reaches here.
    """
    try:
        from google.cloud import firestore
    except ImportError:
        raise LedgerError("Install Firestore support with: uv add google-cloud-firestore") from None
    return firestore.Client(project=project).collection(collection)


class FirestoreLedgerReader:
    """Read-only access to Firestore commitments for a unit.

    Satisfies :class:`~lesson_engine.ledger.LedgerReaderProtocol`: the same
    ``search``/``find_one``/``count``/``snapshot`` surface as the SQLite reader.
    """

    def __init__(self, collection_ref: Any):
        self._collection = collection_ref

    def commitments_for_unit(self, unit: str) -> list[LedgerRow]:
        docs = self._collection.where("unit", "==", unit).stream()
        rows = []
        for doc in docs:
            data = doc.to_dict()
            rows.append(_row_from_data(data))
        return sorted(rows, key=lambda r: (r.created_at, r.commitment_type, r.value))

    def commitments_by_type(self, unit: str, commitment_type: str) -> list[LedgerRow]:
        return self.search(unit, commitment_type=commitment_type)

    def search(
        self,
        unit: str,
        *,
        commitment_type: str | None = None,
        value: str | None = None,
    ) -> list[LedgerRow]:
        rows = self.commitments_for_unit(unit)
        if commitment_type is not None:
            rows = [row for row in rows if row.commitment_type == commitment_type]
        if value is not None:
            rows = [row for row in rows if row.value == value]
        return rows

    def find_one(self, unit: str, commitment_type: str, value: str) -> LedgerRow | None:
        doc_id = commitment_doc_id(unit, commitment_type, value)
        snap = self._collection.document(doc_id).get()
        if not snap.exists:
            return None
        return _row_from_data(snap.to_dict())

    def count(self, unit: str | None = None) -> int:
        if unit is not None:
            return len(self.commitments_for_unit(unit))
        return sum(1 for _ in self._collection.stream())

    def snapshot(self, unit: str) -> dict[str, Any]:
        """Serialisable view of a unit's commitments, shaped like the SQLite one."""
        rows = self.commitments_for_unit(unit)
        by_type: dict[str, list[str]] = {}
        for row in rows:
            by_type.setdefault(row.commitment_type, []).append(row.value)
        return {
            "unit": unit,
            "count": len(rows),
            "by_type": by_type,
            "rows": [row.to_dict() for row in rows],
        }


class FirestoreLedgerWriter:
    """Owns writes to the Firestore commitments collection behind a single lock."""

    def __init__(
        self,
        collection_ref: Any,
        *,
        run_id: str,
        clock: Any = _utcnow,
    ):
        self._collection = collection_ref
        self._run_id = run_id
        self._clock = clock
        self._lock = threading.Lock()
        self._reader = FirestoreLedgerReader(collection_ref)

    @classmethod
    def from_project(
        cls,
        project: str | None,
        *,
        collection: str = DEFAULT_COLLECTION,
        run_id: str,
        clock: Any = _utcnow,
    ) -> FirestoreLedgerWriter:
        """Open the configured collection with the real Firestore client."""
        return cls(open_collection(project, collection), run_id=run_id, clock=clock)

    @property
    def reader(self) -> FirestoreLedgerReader:
        return self._reader

    @property
    def run_id(self) -> str:
        return self._run_id

    def close(self) -> None:
        """Nothing to release: the collection handle owns no local resource."""

    def commit(self, commitments: Iterable[Commitment]) -> WriteResult:
        """Write commitments create-only; a lost race reports the winner as existing."""
        result = WriteResult()
        for row, inserted in self._commit_ordered(commitments):
            (result.inserted if inserted else result.existing).append(row)
        return result

    def write(self, commitments: Sequence[Commitment]) -> list[LedgerRow]:
        """Record commitments and return the stored row for each, in input order."""
        return [row for row, _inserted in self._commit_ordered(commitments)]

    def _commit_ordered(self, commitments: Iterable[Commitment]) -> list[tuple[LedgerRow, bool]]:
        pending = [item.normalised() for item in commitments]
        if not pending:
            return []
        with self._lock:
            out: list[tuple[LedgerRow, bool]] = []
            now = self._clock()

            for norm in pending:
                if not norm.value:
                    raise LedgerError(
                        f"refusing to store an empty {norm.commitment_type!r} commitment"
                    )
                doc_id = commitment_doc_id(norm.unit, norm.commitment_type, norm.value)
                doc_ref = self._collection.document(doc_id)
                data = {
                    "unit": norm.unit,
                    "commitment_type": norm.commitment_type,
                    "value": norm.value,
                    "source_stage": norm.source_stage,
                    "run_id": self._run_id,
                    "created_at": now,
                    "lesson_id": norm.lesson_id,
                    "durable_block_id": norm.durable_block_id,
                    "state": RESERVED,
                }
                inserted = True
                try:
                    doc_ref.create(data)
                except Conflict:
                    doc_snap = doc_ref.get()
                    if not doc_snap.exists:
                        raise
                    data = doc_snap.to_dict()
                    inserted = False
                out.append((_row_from_data(data), inserted))
            return out

    # ---- the second phase (ADR 0001) ------------------------------------
    def confirm_reservations(self, *, run_id: str | None = None) -> list[LedgerRow]:
        """Make this run's reservations permanent, once the lesson is delivered."""
        target = run_id or self._run_id
        with self._lock:
            rows = self._reserved(run_id=target)
            for row in rows:
                doc_id = commitment_doc_id(row.unit, row.commitment_type, row.value)
                self._collection.document(doc_id).update({"state": COMMITTED})
        return [replace(row, state=COMMITTED) for row in rows]

    def release_reservations(self, *, run_id: str | None = None) -> list[LedgerRow]:
        """Hand back what a run claimed and never delivered."""
        target = run_id or self._run_id
        with self._lock:
            rows = self._reserved(run_id=target)
            self._delete(rows)
        return rows

    def reservations(self, *, exclude_run: str | None = None) -> list[LedgerRow]:
        """Live claims held by other runs, for the sweep at the top of a run."""
        with self._lock:
            return self._reserved(exclude_run=exclude_run)

    def reclaim(self, rows: Iterable[LedgerRow]) -> list[LedgerRow]:
        """Delete named reservations whose owner is gone; never a commitment."""
        wanted = list(rows)
        if not wanted:
            return []
        with self._lock:
            fresh: list[LedgerRow] = []
            for row in wanted:
                doc_id = commitment_doc_id(row.unit, row.commitment_type, row.value)
                snap = self._collection.document(doc_id).get()
                if not snap.exists:
                    continue  # already reclaimed, by a concurrent sweep or a release
                current = _row_from_data(snap.to_dict())
                if current.state != RESERVED:
                    raise LedgerError(
                        f"refusing to reclaim {current.commitment_type!r} commitment "
                        f"{current.value!r}: it is {current.state!r}, not a reservation"
                    )
                fresh.append(current)
            self._delete(fresh)
        return fresh

    def _reserved(
        self, *, run_id: str | None = None, exclude_run: str | None = None
    ) -> list[LedgerRow]:
        query = self._collection.where("state", "==", RESERVED)
        if run_id is not None:
            query = query.where("run_id", "==", run_id)
        rows = [_row_from_data(doc.to_dict()) for doc in query.stream()]
        if exclude_run is not None:
            rows = [row for row in rows if row.run_id != exclude_run]
        return sorted(rows, key=lambda r: (r.created_at, r.commitment_type, r.value))

    def _delete(self, rows: Sequence[LedgerRow]) -> None:
        for row in rows:
            doc_id = commitment_doc_id(row.unit, row.commitment_type, row.value)
            self._collection.document(doc_id).delete()
