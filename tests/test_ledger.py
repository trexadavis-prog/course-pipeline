"""Ledger: uniqueness, idempotency, append-only, single writer, encapsulation."""

from __future__ import annotations

import ast
import sqlite3
import threading
from pathlib import Path

import pytest

from lesson_engine.errors import LedgerError
from lesson_engine.ledger import (
    LEDGER_FILENAME,
    Commitment,
    LedgerReader,
    LedgerWriter,
)

#: The one module allowed to speak SQLite.
LEDGER_MODULE = "ledger.py"


def _sqlite_users(paths) -> list[str]:
    """Every place in ``paths`` that imports sqlite3 or calls something.connect()."""
    offenders: list[str] = []
    for path in sorted(paths):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split(".")[0] == "sqlite3":
                        offenders.append(f"{path.name}:{node.lineno} import {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                if (node.module or "").split(".")[0] == "sqlite3":
                    offenders.append(f"{path.name}:{node.lineno} from {node.module} import ...")
            elif isinstance(node, ast.Call):
                func = node.func
                name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
                if name == "connect":
                    offenders.append(f"{path.name}:{node.lineno} {name}(...)")
    return offenders


def commitment(
    value: str, *, unit: str = "unit-1", ctype: str = "vocabulary", stage: str = "draft"
):
    return Commitment(
        unit=unit,
        commitment_type=ctype,
        value=value,
        source_stage=stage,
        lesson_id="u01-l01",
    )


@pytest.fixture
def writer(ledger_path) -> LedgerWriter:
    return LedgerWriter(ledger_path, run_id="run-1")


def test_first_write_inserts(writer):
    result = writer.commit([commitment("xylem"), commitment("phloem")])
    assert len(result.inserted) == 2
    assert result.existing == []
    assert writer.reader.count("unit-1") == 2


def test_repeat_write_is_idempotent(writer):
    writer.commit([commitment("xylem")])
    again = writer.commit([commitment("xylem")])

    assert again.inserted == []
    assert len(again.existing) == 1
    assert writer.reader.count("unit-1") == 1


def test_append_only_keeps_the_original_row(writer, ledger_path):
    first = writer.commit([commitment("xylem", stage="draft")]).inserted[0]
    second_writer = LedgerWriter(ledger_path, run_id="run-2")
    second = second_writer.commit([commitment("xylem", stage="extract")]).existing[0]

    assert second.id == first.id
    assert second.source_stage == "draft"  # never overwritten
    assert second.run_id == "run-1"


def test_uniqueness_is_scoped_to_unit_and_type(writer):
    writer.commit(
        [
            commitment("xylem", unit="unit-1", ctype="vocabulary"),
            commitment("xylem", unit="unit-2", ctype="vocabulary"),
            commitment("xylem", unit="unit-1", ctype="name"),
        ]
    )
    assert writer.reader.count() == 3
    assert writer.reader.count("unit-1") == 2


def test_unique_constraint_exists_in_the_schema(writer, ledger_path):
    """The guarantee is the table's, not the writer's: prove it on the file."""
    connection = sqlite3.connect(ledger_path)  # a test may open it; the engine may not
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            """
            INSERT INTO commitments
                (unit, commitment_type, value, source_stage, run_id, created_at)
            VALUES ('u', 't', 'v', 's', 'r', 'now'), ('u', 't', 'v', 's2', 'r2', 'now')
            """
        )


def test_values_are_normalised_before_storage(writer):
    writer.commit([commitment("  xylem   tissue ")])
    row = writer.reader.search("unit-1")[0]
    assert row.value == "xylem tissue"


def test_empty_values_are_refused(writer):
    with pytest.raises(LedgerError, match="empty"):
        writer.commit([commitment("   ")])


def test_search_filters_by_type_and_value(writer):
    writer.commit([commitment("xylem"), commitment("Marie Curie", ctype="name")])
    assert [r.value for r in writer.reader.search("unit-1", commitment_type="name")] == [
        "Marie Curie"
    ]
    assert writer.reader.find_one("unit-1", "vocabulary", "xylem") is not None
    assert writer.reader.find_one("unit-1", "vocabulary", "nope") is None


def test_snapshot_groups_by_type(writer):
    writer.commit([commitment("xylem"), commitment("phloem"), commitment("Curie", ctype="name")])
    snapshot = writer.reader.snapshot("unit-1")
    assert snapshot["count"] == 3
    assert sorted(snapshot["by_type"]["vocabulary"]) == ["phloem", "xylem"]
    assert snapshot["by_type"]["name"] == ["Curie"]


def test_concurrent_commits_serialise_through_one_writer(writer):
    """Threads may call the writer; the writer itself serialises the writes."""
    errors: list[Exception] = []

    def _work(index: int) -> None:
        try:
            writer.commit([commitment(f"term-{index % 5}")])
        except Exception as exc:  # pragma: no cover - failure surfaces via assert
            errors.append(exc)

    threads = [threading.Thread(target=_work, args=(i,)) for i in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert writer.reader.count("unit-1") == 5  # 20 attempts, 5 distinct values


def test_ledger_file_is_created_on_demand(tmp_path):
    writer = LedgerWriter(tmp_path / "nested" / "dir" / "ledger.sqlite3", run_id="run-1")
    assert (tmp_path / "nested" / "dir" / "ledger.sqlite3").is_file()
    assert writer.reader.count() == 0


def test_in_directory_names_the_file_so_callers_need_not(tmp_path):
    writer = LedgerWriter.in_directory(tmp_path, run_id="run-1")
    assert (tmp_path / LEDGER_FILENAME).is_file()
    assert writer.reader.count() == 0


# ---- encapsulation: nothing outside the writer can reach the database -------


def test_no_module_outside_the_writer_opens_the_database(repo_root):
    """A static scan of the shipped package: only ledger.py may speak SQLite.

    This is the guard the review asked for. It fails on a direct ``import
    sqlite3``, on ``from sqlite3 import ...``, and on any ``.connect(...)`` call,
    so a future module cannot quietly open the ledger behind the writer's back.
    """
    src = repo_root / "src" / "lesson_engine"
    others = [p for p in src.rglob("*.py") if p.name != LEDGER_MODULE]
    assert others, "the scan found no modules to check"
    assert _sqlite_users(others) == []


def test_the_scan_would_catch_a_leak(repo_root):
    """The scan is not vacuous: pointed at ledger.py it does report a user."""
    ledger_module = repo_root / "src" / "lesson_engine" / LEDGER_MODULE
    offenders = _sqlite_users([ledger_module])

    assert any("import sqlite3" in o for o in offenders)
    assert any("connect" in o for o in offenders)


def test_the_writer_hands_out_no_connection_and_no_path(writer):
    """Neither the writer nor its reader exposes a handle or a file name."""
    for holder in (writer, writer.reader):
        for attr in ("connection", "conn", "path", "db", "database", "cursor", "execute"):
            assert not hasattr(holder, attr), f"{type(holder).__name__} exposes {attr!r}"
        leaks = {
            name: value
            for name, value in vars(holder).items()
            if not name.startswith("_") and isinstance(value, (sqlite3.Connection, Path))
        }
        assert leaks == {}, f"{type(holder).__name__} leaks {sorted(leaks)}"


def test_the_reader_cannot_write(writer):
    reader = writer.reader
    assert isinstance(reader, LedgerReader)
    assert not hasattr(reader, "commit")
    # it can still answer every read the engine needs
    writer.commit([commitment("xylem")])
    assert reader.count("unit-1") == 1
    assert reader.find_one("unit-1", "vocabulary", "xylem") is not None
    assert reader.snapshot("unit-1")["count"] == 1
    assert [r.value for r in reader.search("unit-1")] == ["xylem"]


def test_a_row_that_cannot_be_read_back_after_insert_is_an_error(writer, monkeypatch):
    """The insert succeeded and the row is gone: report it rather than record it.

    This was an `assert`, which `python -O` strips -- and a stripped assert here
    would append ``None`` to the inserted list and hand a null commitment to
    every caller that reads the result. The invariant has to hold in an
    optimised interpreter too, so it is a raise.
    """
    monkeypatch.setattr(LedgerWriter, "_find_one", lambda *args, **kwargs: None)
    with pytest.raises(LedgerError, match="could not be read back"):
        writer.commit([commitment("xylem")])
