# ADR 0020 — The call cap in the builder, and who reaches the builder

- **Status:** Accepted (design only; nothing built on either side)
- **Date:** 2026-10-12
- **Decided in:** #96, on the course-builder map (#83).
- **Builds on:**
  - ADR 0008: the per-lesson call cap of 45.
  - ADR 0013: the re-run budget of 20, which IDs can see.
  - ADR 0016: builder users and the Sign-off permission.
- **Settles:** two items from the map's "Not yet specified" list: cost
  visibility, and which staff roles reach the builder.

## Context

A lesson has two counters:
- **The call cap (45).** It counts the pipeline's own model calls: agents,
  repair retries and eval-gate judges. IDs don't spend it directly.
- **The re-run budget (20).** It counts re-runs that IDs ask for. ADR 0013
  made it visible and said it can be changed, but not by whom.

ADR 0016 let all four LMS staff roles into the builder and left open whether
to narrow that.

## Decision

1. **The call cap is shown in the lesson's details only,** as a read-only
   line: "Pipeline calls: N of 45". It is not shown beside the re-run budget,
   so the two counters are not mixed up.
2. **A lesson that hits the call cap stops.** The stop appears in the review
   list with the count. Nothing runs until someone acts.
   - Any builder user can retry the stopped step. The retry is charged to
     the re-run budget, never to the cap (ADR 0015 §9).
   - A retry only reruns that step. The next step is the pipeline's own
     work, so it counts toward the cap and stops again. The lesson can move
     past the cap only once a Sign-off holder raises it.
3. **Only Sign-off holders can raise a cap for one lesson.** This covers both
   the call cap and the re-run budget. The new number and who set it are
   recorded on the run. Raising a cap spends money, and Sign-off holders are
   the named people already trusted with that call, so no new permission is
   needed.
4. **All four staff roles keep builder access:** `admin`, `editor`, `author`
   and `limited-editor`. ADR 0016 stands unchanged.

## Consequences

- **The LMS needs:**
  - the "Pipeline calls" line in the lesson's details
  - a cap-reached stop in the review list
  - a "raise cap" action for Sign-off holders, covering both counters
- **The run record stores per-lesson overrides** of both caps, with who set
  them and when. The defaults (45 and 20) stay in config.
- **The LMS–engine contract (ADR 0015) carries each cap change.** The raise
  happens in the LMS, but the run record lives in the engine (ADR 0012 §4),
  so the LMS sends the new number and who set it, and the engine records it.
- **Both items come off the map's "Not yet specified" list.**
