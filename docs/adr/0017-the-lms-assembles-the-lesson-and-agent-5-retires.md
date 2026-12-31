# ADR 0017 — The LMS assembles the lesson, and Agent 5 retires from the builder

- **Status:** Accepted (design only; nothing built on either side)
- **Date:** 2026-10-09
- **Decided in:** #93, on the course-builder map (#83).
- **Builds on:**
  - ADR 0012: the LMS owns every artifact.
  - ADR 0013: re-runs are proposals.
  - ADR 0015: the bot account can only add versions.
  - ADR 0016: Final Review, PM Sign Off and the Eval Gate ALL re-confirm.
- **Changes:**
  - The ticket asked how Agent 5's record reaches the LMS. The answer is that
    in the builder, it doesn't: the LMS builds the lesson as approvals land.
  - The `_not_built_yet` item "moving Agent 5 assembly into the LMS" is
    replaced by "retire Agent 5 when the builder ships".
  - ADR 0016, item 9: the edit lock is a new build. `LessonDraftLock` is not
    an editing lock. The #84 research found it only stops notes, Customize
    and quiz attempts on unpublished lessons.

## Context

Agent 5 makes no judgment call. Every part of its output is set by the
phase, the lesson number and content that people have already approved
(`specs/skills/agent-5/skill-5/SKILL.md`):
- **It pastes in the production video links.**
- **It checks that the Introduction sits inside `# Preparation`.** It only
  checks; it writes nothing there.
- **It copies the approved quiz bank word for word.** It may not rewrite
  any of it.
- **It builds the Lesson Quiz and Lesson Game modules from fixed text.**
  Every field is set: title pattern, Blueprint, status, attempts and
  multiplayer.
- **It adds an empty Activities box (Phase 1) or a Project box.** The
  Project box's links are filled in by an ID.
- **It adds an Assignment on Lessons 4 and 8 only,** with a key built from
  the subject, phase, unit and lesson.
- **It orders the modules from a table.**

It's a model call only because the Notion workflow needed someone to write
the page.

The LMS already has:
- **A `draft` or `published` status on every lesson,** with a publish control.
- **Course import that creates empty draft lessons.**
- **A lesson importer that matches blocks by position** and refuses to
  replace a lesson (#84). A pipeline that writes into the lesson's own blocks
  never has to go through it.

The team is still testing the pipeline through Notion, so Agent 5 can't
be removed yet.

## Decision

### Agent 5 and the emitter

1. **In the builder, Agent 5 is code, not a model call.** It stays for the
   Notion path and is marked for retirement.
   - Agent 5's row and the `emit` step get a registry marker saying they
     run for the Notion emitter only. The builder path skips both.
   - Both rows are deleted when the builder replaces Notion.
   - The `lms_record_page` and `lms_record_modules` rules become tests of
     the LMS's placement code.
   - In the builder, a clean lesson spends 9 model calls, not 10.

### How the lesson is built

2. **The lesson fills in as the pipeline runs, and the LMS does the writing.**
   - **When the draft lesson is created,** the LMS adds the fixed parts for
     its phase: Record, Other, the Quiz and Game modules with their set
     fields, the Activities or Project box, and the Lesson 4/8 Assignment.
   - **Each approval copies the approved part into its place.** Teacher
     Activity Selection places the teacher modules, Student Adaptation
     Review places the student modules, and Assessment Selection places the
     quiz.
   - **The PM pastes the video links** into the Learn It fields at film
     sign-off.
   - **The engine never writes to the lesson.** It only adds versions of its
     own outputs (ADR 0015), and it never uses the lesson importer.
3. **Agents keep writing named markdown blocks.**
   - The eight skill specs are copied word for word from Notion, and every
     gate finds its block by name, so neither changes.
   - Code converts each approved block into LMS blocks of the right type.
     IDs only ever see and edit LMS blocks.
   - Turning an LMS edit back into markdown for WikiSkill is #91's job.
4. **Final Review is done on the draft lesson in the LMS,** after Eval
   Gate 2. The ID reviews exactly what students will see, and editing it
   there edits the real lesson.

### Publishing and after

5. **Publish is its own button.**
   - Once PM Sign Off and Eval Gate ALL pass, the lesson shows **Ready to
     publish**.
   - Any builder user can then press Publish, which sets `lesson.status` to
     `published`.
   - Keeping Publish separate lets someone choose when a lesson goes live.
6. **After publish, lessons change only by hand.**
   - Nothing re-runs, and edits change the live lesson.
   - A block that teachers have customised, or a quiz question that
     learners have attempted, shows a warning and needs a confirm.
7. **The engine run closes at Publish.**
   - Later edits don't touch the ledger or the run.
   - Each edit still goes to WikiSkill as a correction, linked to the agent
     that wrote the block.
   - An ID who changes a tracked item by hand, such as a scripture or a
     prop, checks it for duplicates themselves.

## Consequences

- **The lesson importer drops out of the pipeline.** Its position-matching
  and its refusal to replace lessons no longer constrain delivery. Blocker 3
  still matters for the warnings in point 6.
- **The LMS needs:**
  - the fixed lesson parts for each phase, created with the draft lesson
  - copying approved parts into their places on approval
  - the markdown-to-LMS-block conversion
  - the Ready to publish state and the Publish button
  - the warnings on customised blocks and attempted questions, which need
    Blocker 3's protection-state read
- **The engine needs:**
  - the Notion-only marker on Agent 5 and `emit`, which the builder path
    honours
  - the call budget recounted for the builder path: one fewer model call
    per lesson
- **#89 inherits a job:** whatever creates the draft lessons from the
  course map also creates their fixed parts.
- **The map's open item narrows.** "Editing a lesson after students see
  it" now covers only what the warnings check.
- **There is no guard on scriptures or props changed after publish.** A
  later check of the ledger against the published lessons can find any
  duplicates.
