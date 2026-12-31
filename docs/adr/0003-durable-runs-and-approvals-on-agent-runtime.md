# ADR 0003 — Durable run artifacts and approval decisions on Agent Runtime

- **Status:** Accepted (in force)
- **Date:** 2026-09-06
- **Enforced by:** `tests/test_run_storage.py` (mirror contract, resume from a
  replacement container, approval decisions restored), `tests/test_adapter.py`
  (non-mock runs refused without a runs bucket), and
  `tests/test_storage_seams.py` (ledger protocol conformance for both backends).

## Context

The engine writes every run to a run directory: `run.json`, `job.json`, per-stage
raw output, checkpoint records, and `approvals/<checkpoint>.json`, the file that
`FileApprovalProvider` reads when a run halts at a phase or delivery gate and
waits for a human. Locally that directory is the durable record.

On Google Agent Runtime a container's filesystem is not durable. Replicas are
replaced without notice, so a run that halts for a human decision on one
container has no run directory when a later request tries to resume it on
another. Three things had to be decided together:

1. where run artifacts live so a run can be resumed from any container;
2. how the human approval decision reaches the container that resumes the run;
3. what the engine needs from ledger storage, so the commitment ledger can move
   from a container-local SQLite file to Firestore without the engine, runner,
   or fan-in learning which store they use.

## Decision

### Run artifacts are mirrored to Cloud Storage as they are written

`RunStore` accepts a `RunArtifactMirror` (`lesson_engine.run_storage`). Every
JSON or text write goes to local disk and then to the mirror, keyed by
`runs/<run_id>/<run-relative path>`. `RunStore.open` falls back to
`mirror.restore` when the run is not on local disk. The production mirror is
`GCSRunArtifactMirror`; it rejects absolute paths, `..` segments, and empty
segments in both directions, and it raises on upload or download failure rather
than logging and continuing.

The mirror is **opt-in and explicit**. `Engine` builds one only when
`LESSON_ENGINE_RUNS_BUCKET` is set. The engine never borrows the deployment's
logs bucket or any other bucket that happens to be configured: sharing a bucket
with unrelated artifacts would mix inspectable lesson runs with telemetry and
make the retention and access story for each unclear.

### Approval decisions are run artifacts

A human decision is recorded with `RunStore.write_approval(checkpoint, decision)`,
which writes `approvals/<checkpoint>.json` through the same path as every other
artifact, so it is mirrored the moment it is written. On resume the replacement
container restores the run directory from the mirror, `FileApprovalProvider`
finds the decision file, and the run continues. No separate approval store is
needed and the resume path is identical locally and on Agent Runtime.

Alternatives considered:

- **Firestore approval state.** A second durable store with its own schema,
  IAM, and failure modes, duplicating what the mirror already provides.
- **Disable human-resume on Agent Runtime.** Removes the phase and delivery
  gates from the deployed pipeline, which contradicts the failure ladder in
  `CLAUDE.md`. Rejected.

### Non-mock runs refuse to start without durable storage

`LessonEngineAdapter` raises `EngineError` when a job's model is anything other
than `mock` and no runs bucket is configured. A real-model run that halted for
approval would otherwise be unrecoverable after replica replacement, having
already spent model calls. Mock runs stay bucket-free so local development and
CI need no Google libraries or credentials.

### The engine depends on a ledger protocol, not on SQLite

`lesson_engine.ledger` defines `LedgerWriterProtocol` (`run_id`, `reader`,
`commit(commitments) -> WriteResult`, `close()`) and `LedgerReaderProtocol`
(`search`, `find_one`, `count`, `snapshot`). The SQLite `LedgerWriter` and
`FirestoreLedgerWriter` both satisfy them and return the same `WriteResult`
split of inserted versus existing rows; `snapshot` has the same shape from both.
Duplicate commits are idempotent on both backends, and a race between writers
records exactly one row while the losers see it as existing.

Backend selection is explicit: `LESSON_ENGINE_LEDGER_BACKEND` is `sqlite` unless
set to `firestore`. `LESSON_ENGINE_FIRESTORE_PROJECT` defaults to the GCP
project and `LESSON_ENGINE_FIRESTORE_COLLECTION` to `lesson_commitments`. A
configured GCP project never switches the backend on its own. The Firestore
client is imported lazily inside `firestore_ledger.open_collection`, so the
import-linter contract and local development are untouched.

## Consequences

- Deploying to Agent Runtime requires a runs bucket and, for a shared ledger
  across replicas, the Firestore backend. Both are named in `.env.example` and
  the deployment configuration; neither is inferred.
- Run directories remain fully inspectable after a failure, now from the bucket
  as well as from disk.
- Every write to the run directory costs one object upload. That is acceptable
  for the lesson pipeline's write volume and buys crash-consistency: nothing is
  lost between a write and a later batch sync.
- Human-review tooling has one job: write the decision file into the run's
  bucket prefix. The engine picks it up on the next resume.
