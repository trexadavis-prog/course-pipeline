# ADR 0018 — The course tree is the course map

- **Status:** Accepted (design only; nothing built on either side)
- **Date:** 2026-10-09
- **Decided in:** #89, on the course-builder map (#83).
- **Builds on:**
  - ADR 0003: the commitment ledger.
  - ADR 0012: the LMS owns every artifact.
  - ADR 0013: upstream edits offer re-runs.
  - ADR 0016: archiving and Edit Mode.
  - ADR 0017: the LMS assembles the lesson.

## Context

Agent 0 writes a course map:
- **At course level:** identity, an anchoring question, big ideas,
  Know–Do–Become outcomes, pacing and cross-curricular links.
- **Four units:** each with a title, an essential question, outcomes and an
  end-of-unit assessment direction.
- **32 lessons:** each with a number, title, anchoring question, description,
  outcomes, vocabulary and assessment direction.

Once approved, the map is the academic source of truth Agent 1 reads for
every lesson (`specs/skills/agent-0/skill-0/spec/course_map.md`).

The LMS keeps a course as a tree: `category`, then `unit`, then `lesson`.
Each lesson has a `unit_id`, a `lesson_order` and a `label`, a slug that's
unique within the course (#84).
- **Course import** creates a course, its units and empty draft lessons in
  one step. It refuses a course that already exists, so it can't update one.
- **The hand-built endpoints** create and rename units, reorder, and create
  lessons. None moves a lesson to another unit.

If the map stayed a document beside that tree, titles and order would live in
two places. Edits in the builder and in the LMS course editor would then need
syncing, with a rule for which side wins.

## Decision

### Up to approval

1. **The ID creates the course first.** An ID creates an empty course in the
   builder and enters the rough course framework there. Agent 0 runs from it.
   Until approval, the map is one versioned document, like every other agent
   output.
2. **On approval, the map becomes the course tree.**
   - Approval means Course Map Review is approved and Eval Gate 0 passes.
   - The LMS then creates the units and draft lessons inside the course,
     each lesson with its fixed parts (ADR 0017).
   - It splits the map up: course-level parts go onto the course, unit parts
     onto each unit, and each lesson's entry onto its draft lesson.
   - From then on there is no separate map document. The engine reads the
     map back, assembled from the tree.
   - Course import isn't used.
3. **There's one copy, so nothing needs syncing.** A rename in the LMS course
   editor and a rename in the builder are the same change to the same record,
   so there is never a conflict to resolve.

### After approval

4. **Any builder user in Edit Mode can change the structure at any time.**
   That means adding, moving, renaming or removing a lesson or unit.
   - Every change is an edit to the map. Lessons whose map entry changed get
     the upstream-edit offer (ADR 0013), never an automatic re-run.
   - Removing a lesson that has a run is archiving it (ADR 0016).
5. **The edit doesn't need approving again.** An ID's edit counts as
   approved, and Eval Gate 0 doesn't judge it again. Every structural change
   is recorded with who made it and when.
6. **A lesson's number always comes from its position.**
   - Moving or inserting a lesson renumbers the lessons around it.
   - The LMS adds or removes the Lesson 4/8 Assignment to match the new
     number.
   - Lessons whose number or unit changed get the upstream-edit offer, since
     rules such as "no welcome back in a unit's first lesson" depend on
     position.
   - A lesson moved to another unit takes its ledger claims with it. Any
     clash with the new unit's claims under
     `UNIQUE(unit, commitment_type, value)` is shown to the ID, never
     resolved automatically.
   - The engine run stays tied to the LMS lesson id, which never changes
     (ADR 0015).
7. **Four units of eight lessons is the default, not a rule.** The builder
   warns when a unit has more or fewer than eight lessons, or the course
   more or fewer than four units, and the ID can carry on. The spec itself
   says not to force its pattern when a subject needs a different
   progression.
8. **Re-running Agent 0 produces a proposal beside the current map** (ADR
   0013), shown as a diff for each unit and lesson.
   - An ID accepts changes one at a time.
   - A lesson that has started is flagged if its entry changes.
   - No lesson is ever deleted or moved automatically.

## Consequences

- **The LMS needs:**
  - creating a course with its framework before the map exists
  - creating the units and lessons on approval, and splitting the map onto
    them
  - a read of the whole map, assembled from the tree, for the engine
  - an endpoint that moves a lesson to another unit (none exists today)
  - a record of every structural change
  - the 4 × 8 warnings
  - re-applying the Assignment when a lesson is renumbered
  - a diff view for each unit when Agent 0 proposes a new map
- **The engine needs:**
  - Agent 1 reads the map from the LMS, not from a run artifact. The
    Agent 0 run for the course (ADR 0015) ends at approval.
  - Ledger claims move with a lesson that changes unit, and clashes are
    reported.
- **Agent 0's eval gate judges the map once,** at approval. Later quality
  rests on the people making changes and on the change record.
- **The course map has no versions after approval.** History comes from the
  change record, not from document versions.
