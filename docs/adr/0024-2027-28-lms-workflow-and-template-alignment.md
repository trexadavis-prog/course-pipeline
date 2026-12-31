# ADR 0024 — Align `lesson-engine` with the 2027–28 9-Step / 5-Role DAG, Dec 2026 LMS Template, Dual-Surface Skills, and `host-lms`

- **Status:** Accepted
- **Date:** 2026-12-18
- **Supersedes (in part):**
  - ADR 0008 (`0008-one-gate-over-the-finished-lesson.md`) — replaces the linear two-person `ID -> PM` review tail with the 2027–28 5-role DAG (`ID`, `SME`, `Editor`, `Video Editor`, `LMS`) while keeping `Quality Check ALL` (`whole_scope=True`, `retry_cap: 0`) as the single whole-lesson rubric check.
  - ADR 0016 (`0016-the-review-node-in-the-course-builder.md`) — replaces `PM` with the 5 canonical workflow roles, introduces sequential `signoff_order` co-signing (`ID -> SME`), lane-restricted `editable_blocks`, and Step 6 `allows_reopen_script`.
  - ADR 0017 (`0017-the-lms-assembles-the-lesson-and-agent-5-retires.md`) — refines LMS lesson assembly into the 5 incremental Course Builder builds (**Builds #1–#5**) against the Dec 17, 2026 four-section LMS template (`# Introduction`, `# Research`, `# Reason & Relate`, `# Record`).
  - ADR 0021 (`0021-the-filming-hand-off.md`) — moves filming out of the linear pre-Stage-3 path into parallel **Video Track (Track B)** (`script_review -> technical_script_edit -> video_production -> video_handoff`) running concurrently with **Lesson Track (Track A)** after Build #3 Script Freeze.
- **Builds on:**
  - ADR 0001 (single-writer commit protocol), ADR 0002 (flat package layer contracts), ADR 0012 (LMS artifact ownership), ADR 0013 (upstream edit re-run budget), ADR 0015 (IDs-only Step Jobs & monotonic callbacks), ADR 0022 (no notifications in the builder), ADR 0023 (`Stage` / `Generator` / `Quality Check` naming, `WikiSkill` removal, and AWS co-location).

## Context

Between September and December 2026, three upstream authorities evolved simultaneously:

1. **The 2027–28 Course Development Workflow (Prototype):** Curriculum operations replaced the linear `ID + PM` chain with a **9-step, 5-role DAG** (`ID`, `SME`, `Editor`, `Video Editor`, `LMS`) across **5 incremental LMS builds**:
   - Sequential `ID -> SME` co-sign checkpoints on the Course Map (`course_map_review`) and Lesson Plan (`lesson_plan_review`).
   - A **Build #3 Script Freeze** after `stage-2-skill-2 -> quality_check_1 -> stage-3-skill-3.1` that forks execution into **Track A (Lesson Track: Apply It, Phase 2/3 Assessment, SME Final Lesson Approval)** and **Track B (Video Track: SME Script Review, Editor Technical Script Edit, Video Production, Video Editor Handoff)** before joining at Lesson Assembly / Build #4.
   - **Phase-1 Quiz Skip:** Phase 1 lessons have no `Lesson Quiz` or `Review Quiz`; Stage 4 (`stage-4-skill-4`, `assessment_selection`, `quality_check_2`) is skipped with `0` model calls while Phase 1 `Lesson Game` carries 4 bespoke questions (2 True/False + 2 Multiple Choice).
   - **Step 6 Script Reopen:** At `final_lesson_approval`, an `SME` can approve Track A while setting `reopen_script=True` with notes, resetting Track B (`technical_script_edit`, `video_production`, `video_handoff`) without re-running Track A.
2. **December 17, 2026 Notion Curriculum Corpus:** The governing Notion pages — anchored by **Lesson template (final LMS import)** (`3b56ba6c-5a0d-811e-a0ed-e74e8d3eb408`), **LMS Notion Lesson Structure & Import Standard (v1)** (`d74f0ca4-ebd2-4da4-ad15-31932060055e`), **ID Guide** (`5f53efdb-2250-4252-bbd4-06b455f9b42b`), **11 dedicated Skill pages** (splitting Reason & Relate `1.2` and Apply It Cleanup `3.2` onto their own pages and adding 3 utility skills), and **Step 3 Core/3.1/3.2** — standardized every lesson on four `#` Heading 1 sections (`# Introduction`, `# Research`, `# Reason & Relate`, `# Record`), 3 merged `Learn It` segments, back-to-back Teacher/Student `ACTIVITY` pairs, a 6-field `Project` shell inside `# Record`, and `###` Heading 3 quiz subheaders.
3. **`host-lms` Monorepo Topology & Parser Invariants:** The LMS consolidated into `host-lms` (`api/` .NET 10 + `app/` React 19 + MySQL 8.4). Its `NotionLessonParser`, `QuizAuthoringParser`, `BLOCK_TYPE_CATALOG`, and `parseVideoUrl` enforce concrete structural rules (integer `Unit <N>:` and `Lesson <N>:` `1..32`, `###` quiz type headers, explicit `->` arrow syntax, standalone `Explanation:` lines, no colon-prefixed prose lines inside field bodies, and YouTube/`yout-ube.com`/Vimeo/direct-video URL validation).

## Decision

### 1. Execute `registry/pipeline.json` as a 5-Role Topological DAG

- `VALID_ROLES` is strictly `{"ID", "SME", "Editor", "Video Editor", "LMS"}`; `"PM"` and named-person reviewer lists are retired and refused at registry load.
- `PipelineStep` supports `depends_on` (defaulting to the immediately preceding entry when omitted), `phases` (auto-transitioning non-applicable steps to `STATUS_SKIPPED` with `0` model calls), `signoff_order` (enforcing ordered `co_signoffs` and blocking out-of-order approvals with `missing_prior_signoff`), `editable_blocks` (restricting `Editor` at `technical_script_edit` to `["scripts_page"]`), and `allows_reopen_script` (enabling `CheckpointPolicy.after_script_reopen` on `final_lesson_approval` to reset Track B while keeping Track A intact).
- Deterministic Python (`Engine` + `Pipeline.ready_steps`) remains 100% in control of orchestration; every stage generator and quality check remains a stateless, tool-less (`tools=[]`) Simple Reflex executor.

### 2. Adopt Dec 17, 2026 Notion Snapshot & Dual-Surface Skill Architecture

- Add deterministic Notion MCP Markdown import (`migration/mcp_import.py`) into `sources/spec-snapshot/` so all **45 persisted source pages** round-trip offline through `migration/build_specs.py` and `migration/drift_check.py`.
- Where earlier December skill drafts differ from the Dec 17 **Lesson template (final LMS import)** (`3b56ba6c-5a0d-811e-a0ed-e74e8d3eb408`), the Dec 17 template governs.
- Maintain **dual-surface skills** from the same frozen Notion snapshot:
  1. **Engine surface (`specs/skills/stage-N/skill-X/SKILL.md` + `spec/*.md`):** SHA-pinned static chains attested at runtime by `StepRunner` (8 stages + 3 utility folders + `critic` = 12 governed `specs/skills/**/SKILL.md` folders).
  2. **Interactive Claude Code surface (`.claude/skills/<slug>/SKILL.md` + 12 generated flat `specs/<slug>.md` workflow reference files):** Thin, git-tracked skill wrappers (`course-map`, `research-script`, `reason-and-relate`, `production`, `apply-it-options`, `apply-it-cleanup`, `lesson-quiz`, `lesson-assembly`, `step-audit`, `repetition-audit`, `lms-import-restructure`) for human-assisted authoring and auditing.

### 3. Enforce `host-lms` Parser & Catalog Rules in Deterministic Gates

- Add `ReasonRelateGate` (`reason_relate`, Stage 1.2) enforcing `Bridge → Learn It → Apply It → Learn It (optional)`, banning legacy `Sources`/`Media`/`Prompts` toggles, checking 3–6 diverse curated sources, and verifying Research `FAITH HOOK` `Recommended Block:` references.
- Update `LessonQuizDistributionGate` & `LessonQuizFormatGate` (Stage 4) to refuse Phase 1 (`phase_1_has_no_quiz`), enforce 10 items (Phase 2) / 16 items (Phase 3) across True/False, Multiple Choice, Matching, and Sequencing (banning Fill in the Blank), and require `### <Type>` Heading 3 subheaders, `->` syntax, and standalone `Explanation:` lines.
- Update `ApplyItOptionBankGate` (Stage 3.1), `ApplyItCleanupGate` (Stage 3.2), and `LmsRecordPageGate` / `LmsRecordModuleGate` (Stage 5) to enforce 4→3 `Learn It` segment merging, 19 (P2/P3) / 23 (P1) option counts, back-to-back Teacher/Student `ACTIVITY` pairs, single `# Introduction` `Materials` toggle, colon-prose-trap detection (`colon_prefixed_prose_line`), `host-lms` `BLOCK_TYPE_CATALOG` slugs, `HeaderState` bounds, `parseVideoUrl` checks, 6-field `Project`, L4/L8 `Assignment`, Phase 2/3 verbatim `Review Quiz`, and Phase 1 4-question `Lesson Game`.

### 4. Lock Frontend-Ready `contracts/lms-engine/v1/` Schemas to `StepRegistry`

- Publish Draft 2020-12 JSON Schemas and valid/invalid UI fixtures under `contracts/lms-engine/v1/` carrying explicit frontend ergonomics (`track`, `workflow_role`, `state` including `awaiting_cosign`/`skipped`/`stale`, `awaiting_checkpoints`, `co_signoffs`, `reopen_script`, `stale_reason`, `has_lesson_quiz`, `skipped_step_ids`, and `editable_blocks`).
- Enforce zero schema-to-registry drift via `tests/test_contract_lms_engine.py` against `StepRegistry.load("registry")`.
- Document the `host-lms` (`api/` .NET 10 + `app/` React 19 + MySQL 8.4) Course Builder architecture and 5 LMS Builds in `docs/build-spec/`.

## Consequences

- **Zero import surprises in `host-lms`:** Deterministic post-flight gates catch `NotionLessonParser`, `QuizAuthoringParser`, `BLOCK_TYPE_CATALOG`, and `parseVideoUrl` violations before an artifact can leave its stage.
- **Effortless React 19 Course Builder state management:** Frontend components render lanes, co-sign pills, parallel tracks, Phase-1 quiz skips, and `reopen_script` stale banners directly from validated `v1` payloads without duplicating engine DAG logic.
- **Historical ADRs preserved:** ADRs 0001–0023 remain untouched on disk as the historical decision log, superseded forward where noted above.
