# ADR 0001 — Retry-safe Writer commit protocol

- **Status:** Accepted (in force)
- **Date:** 2026-08-31. Implemented 2026-09-21 (#61).
- **Enforced by:** `tests/test_writer_commit_protocol.py` — the ledger's two
  phases, the sweep that decides whose claim is still real, the emit journal,
  and what a resume does with an emit it cannot describe.

## Context

A successful stage today performs three durable writes, in order, with no
shared transaction:

1. **Ledger commit** — `StepRunner`/`LadderRunner` call
   `LedgerWriter.commit(commitments)` (`runner.py:456`, `fanin.py:241`), which
   upserts claimed props, hooks, scriptures, links, and modalities into
   SQLite under `UNIQUE(unit, commitment_type, value)`.
2. **Emit** — `engine._emit` hands sentinel blocks to the emitter (Notion
   today, LMS importer in the end state) and records the result via
   `store.write_emit`.
3. **Run-state write** — `engine._finish` transitions the run record and
   saves `run.json`.

Each step is individually idempotent-ish (the ledger upsert is
search-then-insert; `write_emit` overwrites), but the *sequence* is not
atomic. A crash between (1) and (2) leaves commitments claimed for a lesson
that was never delivered; a crash between (2) and (3) leaves a delivered
lesson whose run record still says `running`. Resume then re-enters the stage
and may re-emit — harmless against Notion where a human reconciles, unsafe
against a live LMS.

The state machine in `runstate.py` narrows the blast radius (a resumed run
must re-enter `running` explicitly, and `passed` stages are trusted only
because nothing can silently flip them), but it cannot close the window: the
gap is between *stores*, not between statuses.

## Decision

Adopt an emit-lifecycle protocol so every crash point is distinguishable and
every recovery action is mechanical:

```
validated → reserved → emitting → emitted → verified
```

- **validated** — gates passed; nothing durable claimed yet.
- **reserved** — ledger rows written with a reservation marker. A reservation
  that never reaches delivery is reclaimable, so a crashed run cannot strand
  props/scriptures forever.
- **emitting** — intent recorded *before* the outbound call. On resume, a
  run found in `emitting` must reconcile against the target (read the LMS/
  Notion state) rather than blindly re-send.
- **emitted** — the emitter returned success; the external artifact exists.
- **verified** — a re-read confirmed the artifact matches what was sent
  (the same read-before-write discipline the correction path already
  mandates). Only now do ledger reservations become permanent and the stage
  transition to `passed`.

Recovery rule: anything left in `reserved` or `emitting` at resume time is
reconciled or released — never silently retried, never silently dropped.

## As implemented (#61)

The shape above is what landed. Four things are different from what this ADR
said in 2026-08, and each is recorded because the difference is load-bearing.

### 1. The reservation key is `(run_id)`, not `(run_id, step_id, attempt)`

Confirm, release and reclaim are all whole-run operations: the thing that
proves a term was spent is *the lesson being delivered*, which happens once,
at the end, for every row the run wrote. A per-attempt key would be actively
wrong — a repair retry must keep the earlier attempt's reservation, not open
a second claim on a value the same run already holds.

Rows still carry `source_stage`, so a reservation can still be attributed to
the stage that made it. Nothing needs the attempt number to decide anything.

### 2. Reclaim is evidence-based and lazy, never a scan

The original wording — "reclaimable by a sweep" — invites the implementation
that would break this worst: enumerate the run store, and reclaim anything
not obviously alive. On Agent Runtime the run mirror has **no list
operation**, so a cold replica sees nothing, and "nothing" would read as
"every run is dead". The first sweep after a restart would strip a live
halted run of its vocabulary.

So the sweep reads the holder's run id *off the reservation itself* and opens
that one run (`engine._holder_is_gone`). Verdicts:

| Holder's state | Verdict | Why |
| --- | --- | --- |
| no record readable | gone | nothing could ever confirm or release it |
| `failed`, `rejected` | gone | the lesson ended without delivering |
| `halted` | alive | the pipeline is working as designed, waiting on a person |
| `complete` | alive | completed and still reserved means the emit was never settled; the artifact may exist |
| `running`, within the lease | alive | presumed working |
| `running`, past the lease | gone | `run.json` is re-saved after every stage, checkpoint and trajectory |

`running` is the only ambiguous state, because a killed process leaves
exactly the record a working one has. `Engine.reservation_lease_seconds`
(6 hours) is the line, and it is deliberately far longer than any stage.

The sweep is also **lazy**: a run ending FAILED or HALTED keeps its claims,
because both are resumable and a resume does not re-run stages that already
passed — releasing there would strip a repairable run of commitments it can
never make again. Terms are given up only when another run actually needs
them and can show the holder is gone. Only `rejected` releases eagerly: a
person read the lesson and said no, which is a decision to abandon it.

### 3. Delivery, not verification, is what makes a reservation permanent

The ADR said reservations become permanent at `verified`. No destination
implements verification (see §4), so that rule would mean *no run ever
confirms a commitment* — the ledger would fill with reservations nothing
could settle, which is a worse version of the bug this ADR is closing.

The line is delivery: a run that completes with its emit journal in
`emitted`, `verified` or `unverified` confirms. A dry run closes at `emitted`
and counts, because nothing left the process and a read-back could add
nothing to what the return value already said. What `unverified` costs is
recorded on the run, not paid by the ledger.

### 4. The verification seam exists; nothing implements it

`VerifyingEmitter` and `EmitVerification` are in `emitters/__init__.py`, the
engine asks for a read-back whenever a destination offers one, and no
destination does. Notion's API could fetch a page, but the state that matters
is per-block identity — Blocker 3, which is unresolved and belongs to the LMS
developer.

So a live send closes at `unverified`, and the engine refuses to resume
through an emit left in `emitting`: it halts, names the lesson and the
destination, and says what to check by hand. That refusal is the honest
landing. Resuming blind would either double-deliver or report a lesson that
does not exist, and a destination that cannot be read cannot tell us which.

## Consequences

- The ledger schema gained a `state` column, four methods
  (`confirm_reservations`, `release_reservations`, `reservations`, `reclaim`)
  on `LedgerWriterProtocol`, and a migration. `LedgerWriter` stays the single
  write path (unchanged invariant), and both backends — SQLite and Firestore
  — implement the second phase, so Agent Runtime is not left behind.
- A ledger written before this ADR reads back as `committed` for every row.
  Those rows were permanent the moment they were written, so the migration's
  default is the truthful value: nothing is rewritten and nothing is released.
- `release_reservations` **deletes**. A released reservation is not a fact
  about the unit — the lesson never claimed the term in any way a later run
  should have to read — and a tombstone would make `search` answer "taken"
  for a value that is free.
- `reclaim` is the one method in the ledger that removes a row another run
  wrote. It re-reads every row and refuses anything that is not still
  `reserved`, so a stale row object cannot be used to delete a commitment.
- The run record gained `emit_state`, written before the outbound call and
  updated after. An intent written afterwards would record nothing about the
  crash it exists to describe.
- The run/stage state machine is unchanged; the protocol lives one level
  below it, inside the emit step.
- **Still open, and now visible rather than latent:** with no read path, a
  live run interrupted mid-emit needs a person. Blocker 3 closes that, and
  §4's seam is what it plugs into.
