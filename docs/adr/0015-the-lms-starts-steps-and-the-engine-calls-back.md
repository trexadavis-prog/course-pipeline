# ADR 0015 — The LMS starts steps and the engine calls back

- **Status:** Accepted (design only; nothing built on either side);
  amended by [ADR 0022](0022-no-notifications-in-the-builder.md), which
  retired the notifier from the builder, and with it the notifier link in
  decision 6.
- **Date:** 2026-10-08
- **Decided in:** #92, on the course-builder map (#83).
- **Builds on:**
  - ADR 0012: the LMS owns every artifact.
  - ADR 0013: re-runs are offered, and there is a re-run budget.
  - ADR 0014: the engine stays on GCP, with Workload Identity Federation and
    a scoped bot account.
- **Changes:**
  - ADR 0003's approval files are no longer the record of a decision. They
    become copies of the LMS's approval.
  - ADR 0005's review pages become audit records, not the place people work.
  - The engine's `/lesson-jobs`, `resume` and `review` routes
    (`app/runtime_api.py`) will be replaced. Nothing is rebuilt by this ADR.

## Context

The course builder moves every review node into the LMS, and the LMS holds
every artifact. The two sides need a contract covering:
- who starts a step
- how a step that takes minutes reports back
- how halts reach a person
- where approvals live
- how the engine's run state maps onto LMS records

The engine's API today is synchronous. `POST /lesson-jobs` stays open until
the run reaches its next halt. Approvals are files the engine writes into its
own run directory. The LMS sits behind an Elastic Beanstalk load balancer that
cuts idle requests at about 60 s by default. Its only background queue is
in-process and drops items when full. It already pushes live updates to
browsers through SignalR (#86).

## Decision

### Starting a step

1. **The LMS starts every step.** When an ID approves a step or chooses a
   re-run, the LMS asks the engine to run the next step. The request carries
   only IDs and a mode (normal, Keep my edits, or Fresh), never artifact text.
   The engine fetches its inputs fresh (ADR 0012).
2. **Each start request names the approval it acts on,** by snapshot ID and
   hash. The LMS is the record of every approval. The engine copies the
   snapshot reference into `approvals/<checkpoint>.json`, for audit and
   resume.
3. **Starting the same step twice is refused in the engine.** Each request
   carries an idempotency key. There is at most one active **Step Job** per
   step per lesson. A repeated or competing request gets the job that is
   already running.

### Running and reporting

4. **Steps run as queued Step Jobs.** The engine answers `202` at once with a
   Step Job ID. It calls an LMS callback endpoint as the bot account
   (ADR 0014) at every state change:
   - queued
   - running
   - needs review
   - halted

   It also calls back at every phase change, such as "writing", "repairing
   (1 of 2)" or "eval gate judging". The LMS pushes each change to the ID's
   screen through SignalR.
5. **Lost callbacks are recovered on both sides.**
   - The engine retries a failed callback with backoff for a bounded period,
     about 30 minutes.
   - Whenever the LMS shows a step still marked running, it reads that Step
     Job's status from the engine.
   - A Step Job is never lost, and never re-run, because a callback failed.
6. **Halts and escalations arrive as structured events on the step's review
   node.** That covers gates still failing after repair retries, the call
   cap, pre-flight stops and eval-gate FAILs. Each violation or finding is
   addressed to the agent that owes the fix. The engine's HTML review pages
   stay as audit records only, and the notifier links to the LMS screen.
   *Amended by ADR 0022 §2:* in the builder the engine posts nothing to
   anyone, so there is no notifier link. Halts reach people only through the
   review list.

### Writing back

7. **The bot account can only add.** It adds new artifact versions marked
   "needs review". It never updates or deletes an existing version. This
   enforces "a human edit is never re-run" in the LMS's permissions, and it
   is how a re-run lands beside the current version (ADR 0013).

### Run state

8. **Each lesson has one engine run for its whole life.** The LMS stores one
   `run_id` per lesson, and one for the course's Agent 0 run. Each step has
   numbered Step Jobs, each with its own trajectory, so the ledger, the call
   budget and the audit trail stay in one place.
9. **A retry after a halt is a re-run.** Any run a person asks for is charged
   to the re-run budget (20 per lesson, ADR 0013), never to the 45-call cap.
   That is why a step halted by the cap can still be retried.

### Failure as the ID sees it

10. **When a start fails, the ID is told which link failed, and nothing is
    queued.** The ID sees a plain message naming one of:
    - the LMS couldn't sign in to GCP
    - the engine couldn't be reached
    - the engine refused the request, with its reason (for example "already
      running", "re-run budget used up" or "spec missing")

    The message carries an error reference that can be looked up in the
    logs. Stack traces and credential details stay in the logs. Editing and
    approving keep working throughout.

### The contract itself

11. **The contract lives in CurrDevAgents** as versioned JSON Schemas under
    `contracts/lms-engine/v1/`. The engine's tests check against it, and the
    LMS side implements against it.

## Consequences

- **The engine's API gets rebuilt.** `/lesson-jobs`, `resume` and `review`
  are replaced by queued Step Jobs, a status read and outbound callbacks.
  `FileApprovalProvider` reads approval copies that the LMS's start requests
  put there, not decisions the engine records itself.
- **The LMS side needs four things:**
  - a callback endpoint authenticated as the bot account
  - add-only artifact versions
  - SignalR fan-out to the review screens
  - a stored `run_id` per lesson and per course
- **"A Step Job" and "a Stage Attempt" are different things.** A Stage
  Attempt is one model invocation inside a step. A Step Job is one queued
  execution of the whole step, with its repairs and eval gate.
- **The schemas wait for the build spec.** This ADR fixes their shape, not
  their fields.
