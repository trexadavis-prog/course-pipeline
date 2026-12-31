# ADR 0016 — The review node in the course builder

- **Status:** Accepted (design only; nothing built on either side)
- **Date:** 2026-10-08
- **Decided in:** #90, on the course-builder map (#83).
- **Builds on:**
  - ADR 0008: final review and sign-off.
  - ADR 0012: the LMS owns every artifact.
  - ADR 0013: re-runs are proposals, and there is a re-run budget.
  - ADR 0015: the LMS starts steps, and halts arrive as events.
- **Changes:**
  - ADR 0005's review desk: its three verdicts become two, and its
    notifier is retired.
  - The registry's named seats at Course Map Review.
  - `max_send_backs` in `job.py`, which the re-run budget replaces.
  - CLAUDE.md's "Escalation" row: halts reach the LMS review list, not
    Teams.

## Context

The course builder moves all nine human review nodes into the LMS. In the
engine today:
- **Seats are roles,** ID or PM, except at Course Map Review. That node
  names two people.
- **Every node offers approve, edit in place and send back.** Final Review
  offers only approve and edit.
- **Send-back resets the run** to an earlier agent and regenerates from
  there. A step can be sent back at most twice.
- **A Teams notifier posts a link** to an HTML review page in the run
  directory.

The LMS has no ID or PM role, and nothing in it is scoped to a course
(#85). It does have:
- **Staff roles:** `admin`, `editor`, `author` and `limited-editor`.
- **An Edit Mode** that only staff can switch on. It's a setting on the
  screen, saved in the browser (`editorModeSlice.ts`), not a security check.
- **A draft-lesson guard** (`LessonDraftLock`). It stops notes, Customize
  and quiz attempts on unpublished lessons, and is not an editing lock.

The user's team works in a small group where IDs peer-review each other's
lessons, so every ID needs access to every lesson plan.

## Decision

### Who can act

1. **Any staff account can open the builder.** That covers all four LMS
   staff roles.
   - Acting on a node (approving, editing, sending back, archiving) needs
     Edit Mode turned on.
   - Edit Mode only changes the screen, so Host LMS-Api checks for staff on every
     builder action.
   - Whether every staff role should get in is still open.
2. **ID nodes have no roles.** Any builder user in Edit Mode may act on any
   ID node in any course. Course Map Review becomes an ID node like the
   others, and the registry stops naming people there.
3. **Both PM nodes and the Eval Gate ALL re-confirm need a "Sign-off"
   permission.** The PM nodes are PM Film and Sign-off and PM Sign Off.
   - Peter, Kylee, Lexi and Trex hold the permission today.
   - It's managed on the LMS user screen. Changing who holds it needs no
     deploy and no registry change.
4. **Final Review needs a second person.** It must be approved by someone
   other than whoever approved Assessment Selection for that lesson.
   - Every other node records who approved it, without restriction.
   - The same person may approve Final Review and PM Sign Off.

### What a node offers

5. **Two actions: Approve and Send back.**
   - Editing is always open (ADR 0012), so it's no longer a verdict.
   - Send back asks for a re-run of an agent, with the reviewer's notes
     addressed to that agent. It lands beside the current version, in Keep
     my edits or Fresh mode, and is charged to the re-run budget
     (ADR 0013).
   - The budget replaces `max_send_backs`, and send-back no longer resets
     the run.
   - Final Review offers Approve only, plus editing (ADR 0008).
6. **Every eval-gate finding must be answered before Approve is enabled.**
   Each finding is shown next to the block it quotes and is answered with
   one of:
   - **Fixed:** the reviewer edited the block. The gate judges it again,
     which is a model call a person asked for, so it's charged to the
     re-run budget.
   - **Sent back:** to the agent that owes the fix.
   - **Overruled,** with a one-line reason. The reason is kept, because
     overrules are the evidence that a gate rule is wrong.
7. **Who settles each gate's FAIL:**

   | Gate | Settled by |
   | --- | --- |
   | Eval Gate 0 | Any ID |
   | Eval Gate 1 | Any ID, before filming. Its findings are curriculum judgments, and they must be fixed before the studio films. |
   | Eval Gate 2 | Any ID |
   | Eval Gate ALL | Any ID first. Then a Sign-off holder re-confirms with one click on a diff of what changed since the PM Sign Off. No lesson ships with text a sign-off holder never saw. |

### Finding work

8. **There are no notifications for now.** The Teams notifier is retired,
   and nothing is pushed or emailed. Every waiting node across all courses
   appears in one review list that every builder user sees, with who has
   each node open. Notifications come back in a later ticket.
9. **One editor at a time per artifact.**
   - Anyone else sees who is editing, and can read but not save.
   - They can take over after confirming, and the takeover is recorded.
   - The lock is new. `LessonDraftLock` doesn't lock editing; it only stops
     notes, Customize and quiz attempts on unpublished lessons (corrected in
     ADR 0017).
10. **Archiving a lesson is a course-screen action, never a review
    verdict.** Any builder user in Edit Mode can do it, and must record a
    reason. It ends the lesson's engine run and releases its ledger claims.

## Consequences

- **The engine's review desk changes:**
  - Its verdict set becomes approve and send back.
  - Send-back becomes a re-run request, not a reset.
  - The `course_map_review` seats in `registry/pipeline.json` drop the named
    people.
  - `TeamsNotifier` and `max_send_backs` are retired.
- **The LMS needs:**
  - the Sign-off permission
  - the review list across all courses
  - an edit lock per artifact, with takeover
  - the archive action
  - the Final Review second-person check
  - a staff check on every builder endpoint
- **Peer review is not enforced,** except at Final Review. The recorded
  approvers show how much of it actually happens.
- **Concurrency is decided here,** so it comes off the map's "Not yet
  specified" list. Which staff roles should reach the builder goes on.
