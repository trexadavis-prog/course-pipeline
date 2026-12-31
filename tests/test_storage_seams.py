"""Tests for Google Cloud Storage and Firestore Native storage seams."""

from __future__ import annotations

import ast
import threading
from pathlib import Path

import pytest
from google.api_core.exceptions import Conflict, NotFound

from lesson_engine.config import load_config
from lesson_engine.engine import build_ledger_writer
from lesson_engine.errors import ConfigError, LedgerError, RunStoreError
from lesson_engine.firestore_ledger import (
    FirestoreLedgerReader,
    FirestoreLedgerWriter,
    commitment_doc_id,
)
from lesson_engine.gcs_store import GCSRunArtifactMirror, GCSStorageClient
from lesson_engine.ledger import (
    COMMITTED,
    Commitment,
    LedgerReaderProtocol,
    LedgerWriter,
    LedgerWriterProtocol,
)
from lesson_engine.runstore import RunStore


class _MockDocSnapshot:
    def __init__(self, exists: bool, data: dict | None = None):
        self.exists = exists
        self._data = data or {}

    def to_dict(self):
        return dict(self._data)


class _MockDocRef:
    def __init__(self, doc_id: str, collection: _MockCollectionRef):
        self.doc_id = doc_id
        self._collection = collection

    def get(self):
        store = self._collection.store
        if self.doc_id in store:
            return _MockDocSnapshot(True, store[self.doc_id])
        return _MockDocSnapshot(False)

    def set(self, data: dict):
        self._collection.set_calls += 1
        self._collection.store[self.doc_id] = dict(data)

    def create(self, data: dict):
        with self._collection.lock:
            self._collection.create_calls += 1
            if self.doc_id in self._collection.store:
                raise Conflict("document already exists")
            self._collection.store[self.doc_id] = dict(data)

    def update(self, fields: dict):
        """Merge, and refuse a missing document -- as Firestore's update does.

        The difference from ``set`` is the point: confirming a reservation
        must fail loudly if the row it names is gone, not quietly recreate it.
        """
        with self._collection.lock:
            if self.doc_id not in self._collection.store:
                raise NotFound(f"no document {self.doc_id}")
            self._collection.store[self.doc_id].update(fields)

    def delete(self):
        with self._collection.lock:
            self._collection.store.pop(self.doc_id, None)


class _MockQuery:
    """A filtered view that can be filtered again, as a real Query can.

    Chaining matters: the reservation sweep asks for one run's rows with
    ``.where("state", ...).where("run_id", ...)``, and a double that only
    answers the first ``where`` would let a two-predicate query through as a
    one-predicate one -- returning every run's reservations and passing.
    """

    def __init__(self, rows: list[dict]):
        self.rows = rows

    def where(self, field: str, op: str, value: str):
        return _MockQuery([row for row in self.rows if op == "==" and row.get(field) == value])

    def stream(self):
        return iter([_MockDocSnapshot(True, data) for data in self.rows])


class _MockCollectionRef:
    def __init__(self):
        self.store: dict[str, dict] = {}
        self.lock = threading.Lock()
        self.create_calls = 0
        self.set_calls = 0

    def document(self, doc_id: str):
        return _MockDocRef(doc_id, self)

    def stream(self):
        return iter([_MockDocSnapshot(True, data) for data in self.store.values()])

    def where(self, field: str, op: str, value: str):
        return _MockQuery(list(self.store.values())).where(field, op, value)


def test_firestore_deterministic_doc_id():
    id1 = commitment_doc_id("unit-1", "vocabulary", "photosynthesis")
    id2 = commitment_doc_id("  unit-1  ", "vocabulary", "photosynthesis  ")
    id3 = commitment_doc_id("unit-1", "scripture", "John 3:16")
    assert id1 == id2
    assert id1 != id3
    assert len(id1) == 64  # sha256 hex string


def test_firestore_doc_id_has_no_tuple_separator_collisions():
    assert commitment_doc_id("a:b", "c", "d") != commitment_doc_id("a", "b:c", "d")


def test_firestore_ledger_writer_and_reader_idempotency():
    coll = _MockCollectionRef()
    writer = FirestoreLedgerWriter(coll, run_id="run-test")

    c1 = Commitment(unit="u01", commitment_type="vocab", value="apple", source_stage="draft")
    c2 = Commitment(unit="u01", commitment_type="vocab", value="banana", source_stage="draft")

    # First write
    rows1 = writer.write([c1, c2])
    assert len(rows1) == 2
    assert len(coll.store) == 2

    # Repeat write of c1 (should be idempotent, no new documents added)
    rows2 = writer.write([c1])
    assert len(rows2) == 1
    assert rows2[0].value == "apple"
    assert len(coll.store) == 2

    # Query with reader
    reader = writer.reader
    unit_rows = reader.commitments_for_unit("u01")
    assert len(unit_rows) == 2
    assert [r.value for r in unit_rows] == ["apple", "banana"]

    vocab_rows = reader.commitments_by_type("u01", "vocab")
    assert len(vocab_rows) == 2

    snapshot = reader.snapshot("u01")
    assert snapshot["unit"] == "u01"
    assert snapshot["count"] == 2
    assert snapshot["by_type"] == {"vocab": ["apple", "banana"]}
    assert [row["value"] for row in snapshot["rows"]] == ["apple", "banana"]


def test_firestore_create_is_atomic_across_independent_writers():
    coll = _MockCollectionRef()
    commitment = Commitment(
        unit="u01", commitment_type="vocab", value="apple", source_stage="draft"
    )
    rows = []
    errors = []

    def write(index: int) -> None:
        try:
            writer = FirestoreLedgerWriter(coll, run_id=f"run-{index}")
            rows.extend(writer.write([commitment]))
        except Exception as exc:  # pragma: no cover - surfaced by assertion
            errors.append(exc)

    workers = [threading.Thread(target=write, args=(index,)) for index in range(12)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()

    assert errors == []
    assert len(coll.store) == 1
    assert coll.create_calls == 12
    assert coll.set_calls == 0
    assert {row.run_id for row in rows} == {next(iter(coll.store.values()))["run_id"]}


def test_firestore_writer_and_reader_satisfy_the_shared_ledger_protocols():
    writer = FirestoreLedgerWriter(_MockCollectionRef(), run_id="run-proto")

    assert isinstance(writer, LedgerWriterProtocol)
    assert isinstance(writer.reader, LedgerReaderProtocol)
    assert isinstance(writer.reader, FirestoreLedgerReader)
    assert writer.run_id == "run-proto"
    writer.close()  # no-op, but part of the contract the engine relies on


def test_firestore_commit_returns_the_sqlite_write_result_shape(tmp_path: Path):
    """Both backends answer the same commit with the same inserted/existing split."""
    apple = Commitment(unit="u01", commitment_type="vocab", value="apple", source_stage="draft")
    pear = Commitment(unit="u01", commitment_type="vocab", value="pear", source_stage="draft")

    firestore = FirestoreLedgerWriter(_MockCollectionRef(), run_id="run-a")
    sqlite = LedgerWriter(tmp_path / "ledger.sqlite3", run_id="run-a")
    try:
        for writer in (firestore, sqlite):
            first = writer.commit([apple, pear])
            second = writer.commit([apple, pear])
            third = writer.commit([])

            assert [row.value for row in first.inserted] == ["apple", "pear"]
            assert first.existing == []
            assert first.inserted[0].run_id == "run-a"
            assert second.inserted == []
            assert [row.value for row in second.existing] == ["apple", "pear"]
            assert (third.inserted, third.existing) == ([], [])
            assert writer.reader.count("u01") == 2
            assert writer.reader.count() == 2
            assert writer.reader.find_one("u01", "vocab", "pear") is not None
            assert writer.reader.find_one("u01", "vocab", "plum") is None
            assert [r.value for r in writer.reader.search("u01", value="apple")] == ["apple"]
    finally:
        sqlite.close()


def test_firestore_commit_refuses_empty_values():
    writer = FirestoreLedgerWriter(_MockCollectionRef(), run_id="run-a")
    with pytest.raises(LedgerError, match="empty"):
        writer.commit(
            [Commitment(unit="u01", commitment_type="vocab", value="  ", source_stage="draft")]
        )


def test_firestore_concurrent_commits_insert_exactly_once():
    coll = _MockCollectionRef()
    commitment = Commitment(
        unit="u01", commitment_type="hook", value="the seed", source_stage="draft"
    )
    results = []
    errors = []

    def commit(index: int) -> None:
        try:
            results.append(FirestoreLedgerWriter(coll, run_id=f"run-{index}").commit([commitment]))
        except Exception as exc:  # pragma: no cover - surfaced by assertion
            errors.append(exc)

    workers = [threading.Thread(target=commit, args=(index,)) for index in range(16)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()

    assert errors == []
    assert sum(len(result.inserted) for result in results) == 1
    assert sum(len(result.existing) for result in results) == 15
    winner = next(iter(coll.store.values()))["run_id"]
    assert {row.run_id for result in results for row in result.existing} == {winner}


def test_engine_runs_end_to_end_on_a_firestore_ledger(job, engine_factory):
    coll = _MockCollectionRef()
    ledgers: list[FirestoreLedgerWriter] = []

    def factory(run_id: str, run_dir: Path) -> FirestoreLedgerWriter:
        writer = FirestoreLedgerWriter(coll, run_id=run_id)
        ledgers.append(writer)
        return writer

    result = engine_factory(job, ledger_factory=factory).start(job, run_id="run-fs")

    assert result.status == "complete", result.message
    assert [writer.run_id for writer in ledgers] == ["run-fs"]
    assert coll.set_calls == 0
    assert coll.create_calls == len(coll.store) > 0
    snapshot = ledgers[0].reader.snapshot(job.lesson.unit)
    assert snapshot["count"] == len(coll.store)
    assert set(snapshot["by_type"]) == {data["commitment_type"] for data in coll.store.values()}


def test_build_ledger_writer_defaults_to_sqlite(tmp_path: Path):
    config = load_config({}, env={})
    assert config.ledger_backend == "sqlite"

    explicit = build_ledger_writer(
        config, run_id="r1", run_dir=tmp_path / "run", ledger_path=tmp_path / "explicit.sqlite3"
    )
    try:
        assert isinstance(explicit, LedgerWriter)
        assert explicit.run_id == "r1"
        assert (tmp_path / "explicit.sqlite3").exists()
    finally:
        explicit.close()

    run_local = build_ledger_writer(
        load_config({"ledger_path": ":run:"}, env={}), run_id="r2", run_dir=tmp_path / "run"
    )
    try:
        assert isinstance(run_local, LedgerWriter)
        assert (tmp_path / "run" / "ledger.sqlite3").exists()
    finally:
        run_local.close()


def test_build_ledger_writer_selects_firestore_only_when_configured(monkeypatch):
    env = {
        "LESSON_ENGINE_LEDGER_BACKEND": "firestore",
        "LESSON_ENGINE_FIRESTORE_PROJECT": "ledger-project",
        "LESSON_ENGINE_FIRESTORE_COLLECTION": "commitments-test",
    }
    config = load_config({}, env=env)
    assert config.ledger_backend == "firestore"
    assert config.firestore_project == "ledger-project"
    assert config.firestore_collection == "commitments-test"

    opened: list[tuple[str | None, str]] = []

    def fake_open(project: str | None, collection: str):
        opened.append((project, collection))
        return _MockCollectionRef()

    monkeypatch.setattr("lesson_engine.firestore_ledger.open_collection", fake_open)
    writer = build_ledger_writer(config, run_id="r3", run_dir=Path("unused"))

    assert isinstance(writer, FirestoreLedgerWriter)
    assert opened == [("ledger-project", "commitments-test")]

    # A configured GCP project alone never switches the backend.
    quiet = load_config({}, env={"GOOGLE_CLOUD_PROJECT": "ledger-project"})
    assert quiet.ledger_backend == "sqlite"
    assert quiet.firestore_project == "ledger-project"
    assert quiet.firestore_collection == "lesson_commitments"


def test_unknown_ledger_backend_is_a_configuration_error():
    config = load_config({}, env={"LESSON_ENGINE_LEDGER_BACKEND": "dynamo"})
    with pytest.raises(ConfigError, match="LESSON_ENGINE_LEDGER_BACKEND"):
        _ = config.ledger_backend


def test_firestore_ledger_module_never_imports_sqlite():
    module_path = Path("src/lesson_engine/firestore_ledger.py")
    tree = ast.parse(module_path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert "sqlite" not in alias.name.lower()
        elif isinstance(node, ast.ImportFrom):
            assert "sqlite" not in (node.module or "").lower()


def _reserve(coll: _MockCollectionRef, *, run_id: str, values: list[str], unit: str = "u01"):
    """Write a batch of reservations under one run and return that writer."""
    writer = FirestoreLedgerWriter(coll, run_id=run_id)
    writer.write(
        [
            Commitment(unit=unit, commitment_type="prop", value=value, source_stage="draft")
            for value in values
        ]
    )
    return writer


def test_firestore_release_hands_back_only_the_releasing_run_s_claims():
    coll = _MockCollectionRef()
    mine = _reserve(coll, run_id="run-mine", values=["lantern", "map"])
    _reserve(coll, run_id="run-theirs", values=["compass"])
    assert len(coll.store) == 3

    released = mine.release_reservations()

    assert {row.value for row in released} == {"lantern", "map"}
    assert len(coll.store) == 1
    assert next(iter(coll.store.values()))["value"] == "compass"


def test_firestore_release_leaves_a_confirmed_commitment_alone():
    coll = _MockCollectionRef()
    writer = _reserve(coll, run_id="run-a", values=["lantern"])
    writer.confirm_reservations()

    released = writer.release_reservations()

    assert released == []
    assert len(coll.store) == 1
    assert next(iter(coll.store.values()))["state"] == COMMITTED


def test_firestore_reservations_exclude_the_run_that_is_asking():
    coll = _MockCollectionRef()
    _reserve(coll, run_id="run-a", values=["lantern"])
    _reserve(coll, run_id="run-b", values=["map"])

    seen = FirestoreLedgerWriter(coll, run_id="run-a").reservations(exclude_run="run-a")

    assert [row.value for row in seen] == ["map"]


def test_firestore_reclaim_deletes_the_dead_run_s_reservations():
    coll = _MockCollectionRef()
    dead = _reserve(coll, run_id="run-dead", values=["lantern", "map"])
    sweeper = FirestoreLedgerWriter(coll, run_id="run-sweeper")

    stale = sweeper.reservations(exclude_run="run-sweeper")
    reclaimed = sweeper.reclaim(stale)

    assert {row.value for row in reclaimed} == {"lantern", "map"}
    assert coll.store == {}
    assert dead.reservations() == []


def test_firestore_reclaim_of_nothing_touches_the_collection_at_all():
    coll = _MockCollectionRef()
    _reserve(coll, run_id="run-a", values=["lantern"])

    reclaimed = FirestoreLedgerWriter(coll, run_id="run-sweeper").reclaim([])

    assert reclaimed == []
    assert len(coll.store) == 1


def test_firestore_reclaim_skips_a_row_a_concurrent_sweep_already_took():
    coll = _MockCollectionRef()
    dead = _reserve(coll, run_id="run-dead", values=["lantern"])
    sweeper = FirestoreLedgerWriter(coll, run_id="run-sweeper")
    stale = sweeper.reservations(exclude_run="run-sweeper")

    # A second sweeper (or a release) beats this one to the same row.
    dead.release_reservations()
    reclaimed = sweeper.reclaim(stale)

    assert reclaimed == []
    assert coll.store == {}


def test_firestore_reclaim_refuses_to_delete_a_committed_row():
    coll = _MockCollectionRef()
    writer = _reserve(coll, run_id="run-a", values=["lantern"])
    stale = writer.reservations(exclude_run="nobody")
    writer.confirm_reservations()

    with pytest.raises(LedgerError, match="not a reservation"):
        writer.reclaim(stale)

    assert len(coll.store) == 1
    assert next(iter(coll.store.values()))["state"] == COMMITTED


def test_firestore_a_create_that_conflicts_with_a_vanished_document_raises():
    """A lost race normally means 'read the winner back' -- unless it's gone."""

    class _FlakyDocRef:
        """create() always loses the race, and the winner it lost to is gone."""

        def create(self, data):
            raise Conflict("document already exists")

        def get(self):
            return _MockDocSnapshot(False)

    coll = _MockCollectionRef()
    doc_id = commitment_doc_id("u01", "prop", "lantern")
    real_document = coll.document
    coll.document = lambda did: _FlakyDocRef() if did == doc_id else real_document(did)  # type: ignore[method-assign]

    writer = FirestoreLedgerWriter(coll, run_id="run-a")
    commitment = Commitment(
        unit="u01", commitment_type="prop", value="lantern", source_stage="draft"
    )

    with pytest.raises(Conflict):
        writer.write([commitment])


def test_open_collection_names_the_package_to_install_when_firestore_is_absent(monkeypatch):
    import sys as _sys

    from lesson_engine.firestore_ledger import open_collection

    monkeypatch.setitem(_sys.modules, "google.cloud.firestore", None)
    with pytest.raises(LedgerError, match="google-cloud-firestore"):
        open_collection("some-project", "some-collection")


class _MockBlob:
    def __init__(self, name: str, files_store: dict[str, str]):
        self.name = name
        self.files_store = files_store

    def upload_from_filename(self, filename: str):
        self.files_store[self.name] = Path(filename).read_text(encoding="utf-8")

    def upload_from_string(self, content: str, content_type: str = ""):
        self.files_store[self.name] = content

    def download_as_text(self) -> str:
        return self.files_store[self.name]

    def download_as_bytes(self) -> bytes:
        return self.files_store[self.name].encode("utf-8")


class _MockBucket:
    def __init__(self, name: str, files_store: dict[str, str]):
        self.name = name
        self.files_store = files_store

    def blob(self, blob_name: str):
        return _MockBlob(blob_name, self.files_store)


class _MockGCSClient:
    def __init__(self):
        self.files_store: dict[str, str] = {}

    def bucket(self, name: str):
        return _MockBucket(name, self.files_store)

    def list_blobs(self, bucket_name: str, prefix: str):
        del bucket_name
        return [
            _MockBlob(name, self.files_store)
            for name in sorted(self.files_store)
            if name.startswith(prefix)
        ]


def test_gcs_storage_client_operations(tmp_path: Path):
    mock_client = _MockGCSClient()
    gcs = GCSStorageClient("gs://test-bucket/runs", client=mock_client)

    # 1. upload_json & download_json
    payload = {"run_id": "r1", "status": "passed"}
    uri = gcs.upload_json(payload, "runs/r1/run.json")
    assert uri == "gs://test-bucket/runs/r1/run.json"

    downloaded = gcs.download_json("runs/r1/run.json")
    assert downloaded == payload

    # 2. sync_run_directory
    run_dir = tmp_path / "runs" / "test_run"
    run_dir.mkdir(parents=True)
    (run_dir / "job.json").write_text('{"job": "test"}', encoding="utf-8")
    stages_dir = run_dir / "stages" / "draft"
    stages_dir.mkdir(parents=True)
    (stages_dir / "output.txt").write_text("draft output", encoding="utf-8")

    synced = gcs.sync_run_directory(run_dir, "runs/test_run")
    assert len(synced) == 2
    assert "gs://test-bucket/runs/test_run/job.json" in synced
    assert "gs://test-bucket/runs/test_run/stages/draft/output.txt" in synced


def test_gcs_run_mirror_writes_and_restores_run_relative_files(tmp_path: Path):
    client = _MockGCSClient()
    mirror = GCSRunArtifactMirror(GCSStorageClient("test-bucket", client=client), prefix="runs")
    source = tmp_path / "source.txt"
    source.write_text("durable", encoding="utf-8")

    mirror.write("run-1", "stages/draft/raw_output.txt", source)
    restored = mirror.restore("run-1", tmp_path / "restored")

    assert client.files_store["runs/run-1/stages/draft/raw_output.txt"] == "durable"
    assert restored == tmp_path / "restored" / "run-1"
    assert (restored / "stages/draft/raw_output.txt").read_text(encoding="utf-8") == "durable"


def test_gcs_run_mirror_returns_none_when_nothing_is_stored(tmp_path: Path):
    mirror = GCSRunArtifactMirror(GCSStorageClient("test-bucket", client=_MockGCSClient()))

    assert mirror.restore("run-missing", tmp_path) is None
    assert not (tmp_path / "run-missing").exists()


@pytest.mark.parametrize(
    "remote_suffix",
    ["../escape.txt", "stages/../../escape.txt", "/etc/passwd", "stages//gap.txt"],
)
def test_gcs_run_mirror_rejects_unsafe_remote_paths(tmp_path: Path, remote_suffix: str):
    client = _MockGCSClient()
    client.files_store[f"runs/run-1/{remote_suffix}"] = "hostile"
    mirror = GCSRunArtifactMirror(GCSStorageClient("test-bucket", client=client))

    with pytest.raises(RunStoreError, match="unsafe run-relative"):
        mirror.restore("run-1", tmp_path / "restored")
    assert not (tmp_path / "escape.txt").exists()


def test_gcs_run_mirror_rejects_unsafe_local_relpaths_and_run_ids(tmp_path: Path):
    client = _MockGCSClient()
    mirror = GCSRunArtifactMirror(GCSStorageClient("test-bucket", client=client))
    source = tmp_path / "source.txt"
    source.write_text("x", encoding="utf-8")

    with pytest.raises(RunStoreError, match="unsafe run-relative"):
        mirror.write("run-1", "../other-run/run.json", source)
    with pytest.raises(RunStoreError, match="unsafe run id"):
        mirror.write("../run-2", "run.json", source)
    assert client.files_store == {}


def test_gcs_run_mirror_surfaces_upload_failures(tmp_path: Path):
    mirror = GCSRunArtifactMirror(GCSStorageClient("test-bucket", client=_MockGCSClient()))

    with pytest.raises(RunStoreError, match="does not exist"):
        mirror.write("run-1", "run.json", tmp_path / "absent.json")


def test_gcs_run_mirror_round_trips_through_run_store(tmp_path: Path):
    client = _MockGCSClient()
    mirror = GCSRunArtifactMirror(GCSStorageClient("test-bucket", client=client))
    store = RunStore.create(
        tmp_path / "first", job={"schema_version": 1}, run_id="run-9", mirror=mirror
    )
    store.write_raw_output("draft", "durable output")

    restored = RunStore.open(tmp_path / "replacement", "run-9", mirror=mirror)

    assert restored.record.run_id == "run-9"
    assert restored.read_raw_output("draft") == "durable output"
    assert restored.path == tmp_path / "replacement" / "run-9"
