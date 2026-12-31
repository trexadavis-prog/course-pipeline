# Gate reconciliation — Notion Gate Registry → Python gate suite

<!-- GENERATED FILE. DO NOT HAND-EDIT. -->
<!-- Source: registry/gate_config/gate_map.yaml. Regenerate with
     `python scripts/render_gate_reconciliation.py`. tests/test_gate_map.py
     fails when this file and the map disagree. -->

**Authority:** the Notion *Gate Registry* page, snapshotted at
`sources/spec-snapshot/pages/c7ee313c-bd8a-4b06-b217-4318205664fb.json`.
Notion wins on *what* a gate requires; this document records *where* each
requirement lives on the Python side, or why it does not yet.

**Rule:** every uppercase gate ID on the Notion page has exactly one row below
with an explicit disposition. `tests/test_gate_map.py` fails the build if the
snapshot gains or loses an ID that the map does not account for, if a mapped
gate or finding code does not exist in the engine, or if a harness reference
does not resolve. No gate disappears silently, and no Notion ID was renamed:
the Python suite keeps its own `snake_case` gate IDs and this map joins the two
vocabularies.

## Dispositions

| Disposition | Meaning | Count |
| --- | --- | --- |

| `implemented_directly` | A dedicated deterministic check exists for this condition. `partial` rows enforce less than the Notion wording; the gap column says what is left. | 16 |
| `implemented_under_broader_gate` | A wider Python gate or harness check covers the condition as a side effect of what it already checks. | 9 |
| `eval_gate_owned` | Needs a model judgment. A judgment criterion of Eval Gate ALL (ADR 0007, merged there by ADR 0008); `no criterion yet` means the migrated rule set does not carry it and the gap is visible rather than implied. | 11 |
| `post_write` | Can only be checked after the emitter writes. Listed so the post-write phase has a checklist; `implemented` says whether the check exists. | 4 |
| `missing` | Deterministic, spec-backed, and not built. Every row carries a priority; `blocked_on` names what has to land first. | 55 |
| `not_applicable` | Cannot occur in this engine. The row records the applicability predicate, as the Notion page requires. | 12 |
| `blocked_lms` | Needs LMS functionality that does not exist yet (CLAUDE.md blockers 1–3). | 1 |
| **Total** | | **108** |

## What this reconciliation added

The map was built against the engine as it stood; the gaps it exposed at
`priority: high` with no `blocked_on` were then closed. Each gate ships with
positive fixtures (a compliant artifact passes) and one negative fixture per
finding code. The stage-shaped gates written against the retired stage set
(completeness, assessment, alignment, adapt, outline, prep, extract and
unit-assessment structure, and the migrated rule gate) were removed with the
Step 0-5 pivot; the 35 Notion IDs they backed were held `missing` and
`blocked_on: step_workflow_snapshot` until the Step 0-5 pages were snapshotted
(21 Sep 2026, #49). All 35 have since been re-read against those pages and
given a final disposition — some already covered by existing gates
(`implemented_directly`/`implemented_under_broader_gate`), some structurally
`not_applicable` under the new pipeline, some `eval_gate_owned` by a real
Eval Gate 2 criterion, some retagged to a narrower `blocked_on`
(`extract_output_contract` or `unit_scope_registry_rows`) matching their
already-tagged siblings, and the rest left `missing` with no `blocked_on`
because they are deterministic, spec-backed, and buildable now (see note 9).

| Python gate / harness | Notion IDs it now backs | Config | Fixtures |
| --- | --- | --- | --- |
| `preflight_spec` + `options.spec_pins` | SPEC_CHAIN_HASH_MATCH, ADAPT_ROUTE_VERIFIED | job file | `tests/test_spec_pins.py` |
| `lesson_engine.fanin.check_roster` | INPUT_VERSION_MATCH, UT_FAN_IN_EXACT, PROJECT_FAN_IN_EXACT, PREP_FAN_IN_EXACT, ALIGN_FAN_IN_EXACT | fan-in coordinator | `tests/test_fanin_roster.py` |
| `expiring_links` | PACKAGE_NO_EXPIRING_LINKS (partial) | `registry/gate_config/links.yaml` | `tests/test_links_gate.py` |

The map itself is `registry/gate_config/gate_map.yaml`; `tests/test_gate_map.py`
is the guard.


## Missing gates by priority

Every `missing` row is deterministic and spec-backed. Unblocked high-priority rows are the next build; blocked rows name what must land first.

| Priority | Gate | Blocked on | Why it is missing |
| --- | --- | --- | --- |
| high | `NO_COMPLETED_PLACEHOLDERS` | — | The completeness gate's bare-placeholder and bracketed-token checks were removed with the retired stage set. stage_isolation.unwrapped_placeholder still covers text outside sentinels and self_check.unchecked_item covers self-check lists; a Step 0-5 completeness gate is needed for a stage's own blocks. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49); this is generic engine work (a bare-`[...]`/bracketed-token scan on a stage's own declared blocks), not blocked on any one page's wording. |
| high | `REQUIRED_FIELDS_COMPLETE` | — | The completeness gate that failed a bold label with no value was written against the retired stage set and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49) and each spec (course_map.md, research_script.md, reason_relate.md, production.md, apply_it_teacher.md, apply_it_student.md, assessment.md, lesson_prep_lms.md) names its own fixed/named fields verbatim (e.g. lms_record.yaml's `named_fields`/`fixed_fields` pattern), so a generic 'every declared field carries a non-empty value' gate is buildable per step against those field lists. Until then an empty field is caught only by Eval Gate ALL. |
| medium | `ADAPT_INDEPENDENT_RR_LENGTH` | — | The `adapt_structure` gate that enforced this was written against the retired stage-name `adapt` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49), but reason_relate.md does not carry a separate word/length budget for an 'independent' Reason & Relate pass distinct from the whole-lesson word budgets DRAFT_PHASE_WORD_BUDGET already enforces. Left `missing` rather than `not_applicable` because the boundary between the two is not yet confirmed with an ID; flag for scoping before building. |
| medium | `ADAPT_INTRO_FIELDS_VALID` | — | The `adapt_structure` gate that enforced this was written against the retired stage-name `adapt` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49): lesson_prep_lms.md Section 3 gives the Introduction module's exact required fields (Academic Concept, Faith Connection) and the organic noun/verb-link rule. Field-presence is deterministic and buildable now; the organic-link judgment stays outside this gate's scope. |
| medium | `ADAPT_PLACEHOLDERS_EXACTLY_ONCE` | — | The `adapt_structure` gate that enforced this was written against the retired stage-name `adapt` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49): apply_it_teacher.md Section 5 gives the Explore/Project-shell placeholder pattern Step 3.1 must emit exactly once. Deterministic and buildable now. |
| medium | `ADAPT_PROTECTED_DRAFT_UNCHANGED` | — | The `adapt_structure` gate that enforced this was written against the retired stage-name `adapt` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49): apply_it_student.md Section 8 states the final Teacher/Student cleanup must leave the approved Teacher selection's protected content unchanged. A diff-based gate comparing Step 3.2's output against Step 3.1's approved artifact is deterministic and buildable now. |
| medium | `ADAPT_TEACHER_SELECTION_FINAL` | — | The `adapt_structure` gate that enforced this was written against the retired stage-name `adapt` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49): apply_it_teacher.md Section 8 states the ID's Teacher Activity Selection is final once made ('ID review gate'). A gate verifying Step 3.2 (Agent 3.2) does not reopen the selection is deterministic and buildable now. |
| medium | `COMBINE_MODEL_FIELDS_EXACTLY_THREE` | — | The combine instructions do not name which three fields the model authors; confirm before implementing. |
| medium | `COMBINE_PROJECT_SIX_TOGGLES` | — | Combine P2 declares exactly six project toggles; countable once the skeleton config models toggle sub-structure. |
| medium | `COMBINE_QUIZ_SELECTION_ORDER` | — | Type order within each band on the LMS page (True/False, Multiple Choice, then the rest) is deterministic; needs the Aug-17 band format parsed. |
| medium | `COMBINE_SOURCE_DESTINATION_BIJECTION` | — | Every input block lands exactly once on the page; combine selects quiz items and one project step, so this needs a selection manifest. |
| medium | `DESTINATION_EXACT` | — | No emitter compares its configured destination with a destination declared on the job. Notion is a temporary emitter; the check belongs on the emitter interface. |
| medium | `DRAFT_EXACT_SKELETON` | — | The `migrated_gate_rules` gate that enforced this was written against the retired stage-name `draft` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49): research_script.md Section 10 gives Step 1's exact copy-exact output skeleton per phase. A gate comparing produced headings/order against that skeleton is deterministic and buildable now. |
| medium | `DRAFT_MODULE_CARDINALITY` | — | The `migrated_gate_rules` gate that enforced this was written against the retired stage-name `draft` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49): apply_it_teacher.md Section 1 gives the exact per-phase Apply It module cardinality table. A gate comparing produced module count against that table is deterministic and buildable now. |
| medium | `DRAFT_SOURCE_LINKS_VERIFIED` | — | The `migrated_gate_rules` gate that enforced this was written against the retired stage-name `draft` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49); no page changes the underlying requirement that every source link resolve. Same non-expiring-link scope as PACKAGE_NO_EXPIRING_LINKS, earlier in the pipeline — deterministic and buildable now. |
| medium | `LOCKED_VALUES_EQUALITY` | — | Nothing compares Course, Unit, Lesson and Slug values in an artifact against the job's lesson identity; the skeleton gate that confirmed the header lines existed was retired with the pre-Step 0-5 stage set. |
| medium | `LQ_COVERAGE_MATRIX_VALID` | — | Requires a per-item coverage manifest (objective, section, source video) that the assess output contract does not carry. |
| medium | `OUTLINE_CAPSTONE_OVERRIDE_VALID` | — | No registry row exists for lesson_type unit_capstone_review, so there is no capstone spec chain to validate. |
| medium | `PACKAGE_DESTINATION_PERMISSIONS` | — | Emitter pre-check that the destination is writable; belongs with DESTINATION_EXACT. |
| medium | `PREP_CONFLICTS_ZERO` | — | Conflicting quantities or names for one prop across sources must halt the stage. |
| medium | `PREP_NO_CROSS_LESSON_DEDUP` | — | The `prep_dedup` gate that enforced this was written against the retired stage-name `prep` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49); production.md's Props rules scope deduplication to within a lesson, not across lessons — a per-lesson-only prop list must not merge with another lesson's. Deterministic and buildable now. |
| medium | `PREP_QUANTITIES_EXACT` | — | The `prep_quantities` gate that enforced this was written against the retired stage-name `prep` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49); production.md gives the recorded per-prop quantities this gate checks against the Materials List. Deterministic and buildable now. |
| medium | `PREP_RECORDED_PROPS_LABELED` | — | Props used only in recorded video must be labeled as such; deterministic from the prop list's video column. |
| medium | `PREP_SOURCE_BIJECTION` | — | The `prep_quantities` gate that enforced this was written against the retired stage-name `prep` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49); production.md (Step 2, owning Props/Materials/Printables) gives the prop-sourcing rules this bijection checks. Deterministic and buildable now, alongside PREP_QUANTITIES_EXACT. |
| medium | `PREP_WITHIN_LESSON_DEDUP` | — | The `prep_dedup` gate that enforced this was written against the retired stage-name `prep` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49): production.md's Props rules state to 'Deduplicate sourceable items across the lesson.' Deterministic and buildable now. |
| medium | `PROJECT_ARC_COMPLETE` | — | Eight steps per unit and 32 per master project are countable, but the project_brief output has no declared step format. |
| medium | `PROJECT_CHECKPOINT_ESCALATION` | — | Unit Checkpoint Rubrics after steps 8, 16, 24 and 32 in master mode are countable once the step format is declared. |
| medium | `PROJECT_STEP_TIME_MAX_20` | — | The projects spec states a $20 material cap; no per-step time cap was found in specs/skills/projects. Confirm the predicate source before implementing. |
| medium | `SOURCE_TRACEABILITY_COMPLETE` | — | Stages record spec SHAs on the run, but artifacts carry no per-block source pointers to verify. |
| medium | `TARGET_SCOPE_PHASE_MATCH` | — | Registry resolution keys on (stage, phase, lesson_type) and fan-in checks unit and phase per lesson, so a stage cannot run under the wrong phase's row. The retired migrated-rule gate also refused a phase it had no rules for; nothing now asserts that a produced artifact's declared scope matches its job. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49); no page defines a per-stage 'scope' field to re-read, so this is generic engine work, not Notion-spec-blocked. Genericscope/phase cross-check against the job envelope (lesson_engine.job.JobFile) rather than any one step's spec. |
| medium | `ALIGN_DETERMINISTIC_CELLS_VERBATIM` | unit_scope_registry_rows | Cells copied from lesson memory cards must match verbatim; needs the unit-scope inputs in the gate context. |
| medium | `ALIGN_EVIDENCE_MAP_COMPLETE` | unit_scope_registry_rows | Every assessment row needs an evidence pointer back to a lesson artifact; needs unit-scope inputs. |
| medium | `ALIGN_GOAL_SPANS_VALID` | unit_scope_registry_rows | Goal-span validity needs the same unit-scope registry rows as its siblings; the Agent 0-5 pipeline has no dedicated 'alignment' step, so this is unit-level Agent 4 scope per `registry/steps/base.json`'s `_not_built_yet` entry for 'unit-scope tests for Agent 4.' |
| medium | `ALIGN_KSA_COMPLETE` | unit_scope_registry_rows | KSA-completeness needs the same unit-scope registry rows as its siblings; the Agent 0-5 pipeline has no dedicated 'alignment' step, so this is unit-level Agent 4 scope per `registry/steps/base.json`'s `_not_built_yet` entry for 'unit-scope tests for Agent 4.' |
| medium | `ALIGN_MODEL_BOUNDARY` | unit_scope_registry_rows | The model authors only Performance Gap, Goals, Task Analysis, KSAs and the capstone; enforcing that needs the verbatim-cell baseline. |
| medium | `ALIGN_REQUIRED_SECTIONS_15` | unit_scope_registry_rows | The 15 required alignment-table sections need the unit-scope registry rows, same as its ALIGN_DETERMINISTIC_CELLS_VERBATIM/ALIGN_MODEL_BOUNDARY/ALIGN_EVIDENCE_MAP_COMPLETE siblings; the Agent 0-5 pipeline has no dedicated 'alignment' step, so this is unit-level Agent 4 scope per `registry/steps/base.json`'s `_not_built_yet` entry for 'unit-scope tests for Agent 4.' |
| medium | `ALIGN_TABLE_ROWS_ORDERED` | unit_scope_registry_rows | Row ordering in the alignment table needs the same unit-scope registry rows as its siblings; the Agent 0-5 pipeline has no dedicated 'alignment' step, so this is unit-level Agent 4 scope per `registry/steps/base.json`'s `_not_built_yet` entry for 'unit-scope tests for Agent 4.' |
| medium | `EXTRACT_MEDIA_RANGES_PRESENT` | extract_output_contract | Same predicate as ADAPT_MEDIA_RANGES_PRESENT applied to the extracted scripts payload. |
| medium | `EXTRACT_MEMORY_CARD_EVIDENCE_COMPLETE` | extract_output_contract | Each memory card field needs a quoted source line; the memory card payload does not exist yet. |
| medium | `EXTRACT_NO_LIVE_CONTENT` | extract_output_contract | stage_isolation blocks extract from authoring live modules, but the recorded-only filter on the scripts payload is not enforced. |
| medium | `EXTRACT_PROP_EVIDENCE_COMPLETE` | extract_output_contract | Each prop row needs a quoted source line; the prop list payload does not exist yet. |
| medium | `EXTRACT_SEGMENT_CARDINALITY` | extract_output_contract | research_script.md Section 4 gives the exact break/segment cardinality per phase, but there is no extracted-scripts payload for this gate to count against yet, same as its EXTRACT_NO_LIVE_CONTENT/EXTRACT_MEDIA_RANGES_PRESENT/EXTRACT_PROP_EVIDENCE_COMPLETE/EXTRACT_MEMORY_CARD_EVIDENCE_COMPLETE siblings. |
| medium | `EXTRACT_SOURCE_OUTPUT_SHA_EQUAL` | extract_output_contract | Verifies the extracted scripts payload's source SHA matches the recorded artifact it was pulled from; the extracted-scripts payload does not exist yet, same as its extract-group siblings. |
| medium | `PROJECT_EVERY_LESSON_COVERED` | unit_scope_registry_rows | Needs the lesson roster and per-step lesson tags. |
| medium | `UT_ALL_LESSONS_OBJECTIVES_COVERED` | unit_scope_registry_rows | Needs the item coverage manifest and the unit roster. |
| medium | `UT_ANSWER_KEY_40` | unit_scope_registry_rows | Answer-key sync across the 40-item unit test needs the same unit-scope registry rows as its siblings; `registry/steps/base.json`'s `_not_built_yet` list names 'unit-scope tests for Agent 4' directly. |
| medium | `UT_LESSON_MAX_EIGHT_PRIMARY` | unit_scope_registry_rows | Needs per-item primary-lesson tags from the coverage manifest. |
| medium | `UT_MATRIX_40_ROWS` | unit_scope_registry_rows | The exact 40-row coverage matrix needs the unit roster and per-item coverage manifest; `registry/steps/base.json`'s `_not_built_yet` list names 'unit-scope tests for Agent 4' directly, matching its UT_ALL_LESSONS_OBJECTIVES_COVERED/UT_LESSON_MAX_EIGHT_PRIMARY/UT_SYNTHESIS_MIN_TEN/UT_PRIOR_ITEM_OVERLAP_NONE siblings. |
| medium | `UT_PRIOR_ITEM_OVERLAP_NONE` | unit_scope_registry_rows | Exact-stem overlap with lesson quizzes is deterministic once both artifacts are available to one gate. |
| medium | `UT_SYNTHESIS_MIN_TEN` | unit_scope_registry_rows | P3 requires at least 10 synthesis items; P1 and P2 state synthesis without a count. Needs per-item synthesis tags. |
| medium | `UT_TYPE_COUNTS` | unit_scope_registry_rows | Per-type item counts for the unit test need the same unit-scope registry rows as its siblings; `registry/steps/base.json`'s `_not_built_yet` list names 'unit-scope tests for Agent 4' directly. |
| low | `COMBINE_SCHEMA_VERSION` | — | The combine stage has no typed intermediate document carrying a schema version. |
| low | `EXTRACT_DESTINATIONS_VERIFIED` | — | Destination verification belongs on the emitter interface; see DESTINATION_EXACT. |
| low | `PROJECT_COST_POLICY` | — | Projects P2 line 123: the full project costs at most $20. Deterministic once the Master Materials List carries a cost field. |
| low | `PROJECT_UPLOAD_POLICY` | — | Upload checkpoints per step are declared in the spec but the output has no declared field to check. |

## Judgment calls recorded in the map

These are decisions, not facts. Each is reversible by editing the map and the
gate config it names; none was made silently.

1. **Quiz blueprint = the QUESTION COUNTS BY SCENARIO tables.** The assess specs
   also carry per-section prose (Phase 2 says "no Matching in Section 2"). Where
   prose and tables disagree, the tables win, because they are the only form
   that yields a countable rule. The phase/scenario tables live in
   `assessment.yaml`.
2. **Both quiz output shapes are accepted.** The older shape (sectioned quiz plus a
   separate ANSWER KEY block) and the 18 Aug LMS-ready shape (inline
   `**Answer:**` per item) both pass; a key that disagrees with an inline
   answer is a conflict. Phase registry rows mark `answer_key` as `allow_empty`
   so the retired block is not a failure.
3. **Matching is counted per set, not per pair.** A "Matching" question is one
   item with 4–5 pairs; the blueprint counts items.
4. **Unit-test counts are phase-aware.** Notion's literal 40 applies to Phase 3;
   the phase specs require 20/28/40. Phase 2 was corrected at the source to
   require 8 Matching questions, so its listed type counts now total 28.
5. **`Recommended: Yes` carries forward.** The adapt spec removes the Option A/B
   headers and keeps the recommendation line, so only the headers are an
   unresolved selection.
6. **Capstone lessons are exempt from the teacher-selection rule** (they keep both
   options in REVIEW TALK). There is still no capstone registry row, so the
   exemption is config-only until one exists.
7. **`alignment_report` is contract type `text`, not `json`,** on the phase rows,
   because the Step 9 source describes a Markdown document with fifteen H2
   sections.
8. **Template-token detection is a warning-only regex over bracketed slots** (`[Lesson Title]`,
   `[#]`, `[...]`). Markdown links, checkboxes, footnote markers and sentinel
   markers are excluded; legitimate prose that uses square brackets for a
   title-cased phrase may be a false positive. These findings stay warnings
   until real outline, prep and package runs establish a safe narrower pattern.
9. **The stage-shaped gates were removed, not carried; the 35 IDs they backed
   have now been re-triaged against the snapshotted Step 0-5 pages.**
   `completeness`, `assessment_structure`, `alignment_structure`,
   `adapt_structure`, `outline_skeleton`, `prep_dedup`, `prep_quantities`,
   `extract_integrity`, `unit_assessment_structure`, `copy_exact_skeleton` and
   `migrated_gate_rules` were written against the retired stage set (outline …
   final_sweep). Keeping them unwired would have preserved code that no row
   could run and no Notion page still describes. The 35 Notion IDs they backed
   held `missing` with `blocked_on: step_workflow_snapshot` until the Step 0-5
   pages were snapshotted (21 Sep 2026, #49); each has now been re-read
   against the page that owns its artifact and given a disposition under that
   page's own wording:
   - `OUTLINE_PHASE_SKELETON`, `OUTLINE_LOCKED_IDENTITY_COMPLETE`,
     `DRAFT_RECOMMENDED_ONE_PER_APPLY_IT`, `ADAPT_MEDIA_RANGES_PRESENT`,
     `LQ_SPIRAL_DISTINCT` → `not_applicable`: no Agent 0-5 step still produces
     the artifact or field the retired gate checked.
   - `LQ_PHASE_COUNTS`, `LQ_AUTOGRADABLE`, `LQ_SECTION_BOUNDARIES`,
     `LQ_ANSWER_KEY_SYNC` → `implemented_directly`, already covered by the
     registered `lesson_quiz_distribution`/`lesson_quiz_format` gates built
     against `lesson_quiz.yaml` (itself sourced from `assessment.md`).
   - `LQ_DISTRACTORS_DISTINCT` → `eval_gate_owned` via `eval_gate_2` criterion
     `EG2-C4`, which judges distractor quality by name.
   - `COMBINE_NO_DROPPED_DUPLICATED_BLOCKS` → `implemented_under_broader_gate`
     (partial), covered at the final Agent 5 LMS-write surface by
     `lms_record_page`.
   - `EXTRACT_SEGMENT_CARDINALITY`, `EXTRACT_SOURCE_OUTPUT_SHA_EQUAL` →
     retagged `blocked_on: extract_output_contract`, matching their
     already-tagged extract-group siblings (no extracted-scripts payload
     exists yet).
   - `UT_MATRIX_40_ROWS`, `UT_TYPE_COUNTS`, `UT_ANSWER_KEY_40`,
     `ALIGN_REQUIRED_SECTIONS_15`, `ALIGN_TABLE_ROWS_ORDERED`,
     `ALIGN_KSA_COMPLETE`, `ALIGN_GOAL_SPANS_VALID` → retagged
     `blocked_on: unit_scope_registry_rows`, matching their already-tagged
     unit-assessment/alignment siblings (`registry/steps/base.json`'s
     `_not_built_yet` names "unit-scope tests for Agent 4" directly).
   - The remaining IDs (`DRAFT_EXACT_SKELETON`, `DRAFT_MODULE_CARDINALITY`,
     `DRAFT_SOURCE_LINKS_VERIFIED`, `ADAPT_PLACEHOLDERS_EXACTLY_ONCE`,
     `ADAPT_TEACHER_SELECTION_FINAL`, `ADAPT_INTRO_FIELDS_VALID`,
     `ADAPT_INDEPENDENT_RR_LENGTH`, `ADAPT_PROTECTED_DRAFT_UNCHANGED`,
     `PREP_SOURCE_BIJECTION`, `PREP_QUANTITIES_EXACT`,
     `PREP_WITHIN_LESSON_DEDUP`, `PREP_NO_CROSS_LESSON_DEDUP`,
     `TARGET_SCOPE_PHASE_MATCH`, `REQUIRED_FIELDS_COMPLETE`,
     `NO_COMPLETED_PLACEHOLDERS`) stay `missing` with no `blocked_on`: each
     is deterministic, spec-backed against a named Step 0-5 page section, and
     buildable now. Genuine gate code for them is follow-up work, not part of
     this triage pass.
10. **`spec_pins` are optional for dry runs and required for live emits.** A dry
    run records SHAs for development. The preflight gate refuses a live run
    unless every loaded spec is pinned to its reviewed SHA.
11. **The Step 1 Check pages keep only their judgment half.** That half is
    now the `EGJ-` criteria of `registry/eval_gates/eval_gate_all.yaml`, sourced
    from `specs/skills/critic/P*.md` (ADR 0007 retired the critic that used to
    run them); the deterministic half (`specs/gates/p*.yaml`) went with the
    migrated rule gate. Rule ids of the form P1-G02 in those files name that
    retired half.
12. **MANIFEST_SCHEMA_VALID is `not_applicable`** with a recorded predicate: the
    run manifest is written from typed dataclasses, so there is no free-form
    document to validate. It becomes `missing` if a JSON manifest contract is
    adopted.
13. **Two Notion gates have no locatable spec source**: PROJECT_STEP_TIME_MAX_20
    (no step-time cap appears in the projects specs) and
    COMBINE_MODEL_FIELDS_EXACTLY_THREE (the three fields are not named). Both
    stay `missing` at medium priority with the gap recorded; they need a Notion
    answer, not code.
14. **The map file is `gate_map.yaml`, not `notion_gate_map.yaml`.** The emitter
    guard test forbids the word "notion" anywhere in `src/` outside the
    emitters, and the config loader lives in `src/`.
15. **The outline skeleton counts lettered H2 headings only** (`## A. …` through
    `## F. …`). The scaffold the outline stage writes below the Lesson Summary
    block carries its own headings and those are ignored, so the gate cannot
    see a scaffold defect. Section E names the phase, so a Phase 3 heading on
    a Phase 2 lesson is both a missing and an extra section.
16. **Prep dedup is within-lesson only, and category subsections do not reset
    it.** "Timer" under *Handouts* and "Timer" under *Props* in the same lesson
    is a duplicate; the same item in Lesson 1 and Lesson 2 is not, and the gate
    reports how many such repeats it saw (`cross_lesson_repeats`). That count is
    why PREP_NO_CROSS_LESSON_DEDUP is `implemented_under_broader_gate` and
    `partial`: the behaviour exists, but no unit-scope prep row runs it yet.
17. **Expiring-link detection is a set of URL heuristics** sourced from
    CLAUDE.md's non-negotiable, because no package spec states the rule. AWS
    pre-signed, expiry-token, Azure SAS and workspace file-proxy shapes are
    caught; a time-limited URL with no marker passes. Separately, the Notion
    emitter hard-stops a live import more than 60 minutes after source read.
18. **PREP_QUANTITIES_EXACT uses typed manifests rather than checklist text.**
    Extract emits `prop_manifest`; prep consumes it and emits `prep_manifest`.
    The gate joins records by stable `source_pointer` and compares the string
    `quantity` byte-for-byte, preserving distinctions such as `1 set` vs `1`.
    That same unique-pointer join implements PREP_SOURCE_BIJECTION in both
    directions without trying to infer identity from normalized display text.
19. **`completeness` on the new outline, prep and package rows reports
    legitimate bracketed prose as a warning, not a failure** (see 8). The first
    real run on each stage should be used to narrow the pattern before promoting
    bracketed-token findings back to errors.


## Full mapping

One row per Notion gate ID, grouped as the Gate Registry page groups them. *Python side* names the registered gate and the finding codes it emits, or the harness reference that enforces the condition.

### Universal (every stage)

| Notion gate | Disposition | Python side | Notes |
| --- | --- | --- | --- |
| `RUN_ENVELOPE_VALID` | `implemented_under_broader_gate` | harness: `lesson_engine.job.JobFile.from_dict` | **partial** Malformed job files raise JobFileError before any registry lookup or model call. The job file is this engine's envelope. It validates schema_version, lesson identity, source bundle and known option keys, but carries no destination, targetScope or inputVersion fields. |
| `SPEC_CHAIN_HASH_MATCH` | `implemented_directly` | `preflight_spec` → `spec_hash_mismatch`, `spec_pin_missing` | Dry runs may omit pins and record SHAs for development. A live emit requires every loaded spec path to be pinned, and any missing or mismatched pin hard-stops before model spend. |
| `INPUT_VERSION_MATCH` | `implemented_under_broader_gate` | harness: `lesson_engine.fanin.check_roster` | **partial** Fan-in rejects a lesson whose declared input version differs from the roster's expected version. Only unit fan-in compares input versions. Within one lesson the inputs are the run's own prior stage files. |
| `TARGET_SCOPE_PHASE_MATCH` | `missing` | — | priority **medium** Registry resolution keys on (stage, phase, lesson_type) and fan-in checks unit and phase per lesson, so a stage cannot run under the wrong phase's row. The retired migrated-rule gate also refused a phase it had no rules for; nothing now asserts that a produced artifact's declared scope matches its job. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49); no page defines a per-stage 'scope' field to re-read, so this is generic engine work, not Notion-spec-blocked. Genericscope/phase cross-check against the job envelope (lesson_engine.job.JobFile) rather than any one step's spec. |
| `DESTINATION_EXACT` | `missing` | — | priority **medium** No emitter compares its configured destination with a destination declared on the job. Notion is a temporary emitter; the check belongs on the emitter interface. |
| `SENTINELS_EXACTLY_ONCE` | `implemented_under_broader_gate` | `structural_sentinels` → `missing_sentinel`, `undeclared_sentinel`, `empty_sentinel` | The sentinel parser raises SentinelError on a duplicated block (hard stop), and the reference gate reports declared blocks that are missing or empty. |
| `OWNERSHIP_BOUNDARY` | `implemented_directly` | `stage_isolation` → `foreign_artifact_authored`, `stage_ownership_undeclared` | Each stage owns named block roles; authoring another stage's role fails the run. |
| `PROTECTED_HASH_EQUALITY` | `not_applicable` | — | A protected-region hash guards a post-gate edit; the pipeline no longer makes one. No model edits an artifact after its gates pass: the language critic that could was retired (ADR 0007), and a repair regenerates its own step's block. Human edits at review nodes are recorded as correction pairs, not hashed. |
| `LOCKED_VALUES_EQUALITY` | `missing` | — | priority **medium** Nothing compares Course, Unit, Lesson and Slug values in an artifact against the job's lesson identity; the skeleton gate that confirmed the header lines existed was retired with the pre-Step 0-5 stage set. |
| `REQUIRED_FIELDS_COMPLETE` | `missing` | — | priority **high** The completeness gate that failed a bold label with no value was written against the retired stage set and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49) and each spec (course_map.md, research_script.md, reason_relate.md, production.md, apply_it_teacher.md, apply_it_student.md, assessment.md, lesson_prep_lms.md) names its own fixed/named fields verbatim (e.g. lms_record.yaml's `named_fields`/`fixed_fields` pattern), so a generic 'every declared field carries a non-empty value' gate is buildable per step against those field lists. Until then an empty field is caught only by Eval Gate ALL. |
| `NO_COMPLETED_PLACEHOLDERS` | `missing` | — | priority **high** The completeness gate's bare-placeholder and bracketed-token checks were removed with the retired stage set. stage_isolation.unwrapped_placeholder still covers text outside sentinels and self_check.unchecked_item covers self-check lists; a Step 0-5 completeness gate is needed for a stage's own blocks. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49); this is generic engine work (a bare-`[...]`/bracketed-token scan on a stage's own declared blocks), not blocked on any one page's wording. |
| `NATIVE_MARKDOWN_PARSE` | `implemented_directly` | `markdown_render` | The render gate parses the artifact as native markdown and fails escaped or unrenderable output. |
| `SOURCE_TRACEABILITY_COMPLETE` | `missing` | — | priority **medium** Stages record spec SHAs on the run, but artifacts carry no per-block source pointers to verify. |
| `MANIFEST_SCHEMA_VALID` | `not_applicable` | — | Structure is guaranteed by construction rather than by a post-hoc schema check. The engine writes its run manifest from typed dataclasses (lesson_engine.runstore); there is no free-form manifest document to validate against a schema. Becomes `missing` if a JSON manifest contract is adopted. |
| `WRITER_PROPOSAL_IDEMPOTENT` | `implemented_directly` | ledger: `lesson_engine.ledger.LedgerWriter.commit` | Search-then-upsert behind UNIQUE(unit, commitment_type, value); WriteResult separates inserted from existing rows, and fan-in dedupes proposals across sub-tasks. |
| `POST_WRITE_REREAD_MATCH` | `post_write` | — | not implemented Emitters have no read-back path yet. Requires reading the written page and comparing it with the artifact. |

### Outline

| Notion gate | Disposition | Python side | Notes |
| --- | --- | --- | --- |
| `OUTLINE_PHASE_SKELETON` | `not_applicable` | — | The `outline_skeleton` gate that enforced this was written against the retired stage-name `outline` stage. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49) and confirm no step reintroduces a separate outline artifact. No Agent 0-5 step owns a standalone per-lesson outline pass: course_map.md (Step 0) draws the course map once per course and explicitly disclaims a per-lesson outline pass, and Step 1 (research_script.md) opens straight onto the copy-exact script skeleton. There is no artifact left for a phase-specific outline skeleton to check. |
| `OUTLINE_MEASURABLE_OBJECTIVE` | `eval_gate_owned` | *no criterion yet* | Whether an objective is measurable is a judgment; no eval-gate criterion covers it yet. |
| `OUTLINE_LOCKED_IDENTITY_COMPLETE` | `not_applicable` | — | The `completeness` gate that enforced this was written against the retired stage-name `outline` stage. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49); locked-identity equality is covered by LOCKED_VALUES_EQUALITY, not a separate outline-only check. There is no standalone outline artifact left to carry a locked-identity header (see OUTLINE_PHASE_SKELETON). Header-identity fields (course, unit, lesson, title) are asserted equal across a lesson's own artifacts by LOCKED_VALUES_EQUALITY, which is already implemented and unblocked. |
| `OUTLINE_COMMITMENTS_UNIQUE` | `implemented_directly` | ledger: `lesson_engine.ledger.LedgerWriter.commit` | Props, hooks, scriptures, links and modalities are unique per unit by database constraint, written only after gates pass. |
| `OUTLINE_NO_DOWNSTREAM_PROSE` | `implemented_under_broader_gate` | `stage_isolation` → `foreign_artifact_authored` | The outline owns no script or module roles, so any Learn It, Apply It or Reason & Relate block in its output is a foreign artifact. |
| `OUTLINE_CAPSTONE_OVERRIDE_VALID` | `missing` | — | priority **medium** No registry row exists for lesson_type unit_capstone_review, so there is no capstone spec chain to validate. |

### Draft

| Notion gate | Disposition | Python side | Notes |
| --- | --- | --- | --- |
| `DRAFT_EXACT_SKELETON` | `missing` | — | priority **medium** The `migrated_gate_rules` gate that enforced this was written against the retired stage-name `draft` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49): research_script.md Section 10 gives Step 1's exact copy-exact output skeleton per phase. A gate comparing produced headings/order against that skeleton is deterministic and buildable now. |
| `DRAFT_MODULE_CARDINALITY` | `missing` | — | priority **medium** The `migrated_gate_rules` gate that enforced this was written against the retired stage-name `draft` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49): apply_it_teacher.md Section 1 gives the exact per-phase Apply It module cardinality table. A gate comparing produced module count against that table is deterministic and buildable now. |
| `DRAFT_RECOMMENDED_ONE_PER_APPLY_IT` | `not_applicable` | — | The `migrated_gate_rules` gate that enforced this was written against the retired stage-name `draft` stage. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49) and confirm the checked pattern no longer exists in the current spec. apply_it_teacher.md Section 9 explicitly retires the 'Recommended: Yes' / prep-list pattern this gate checked; Step 3.1's Apply It options carry no 'Recommended' flag at all under the Agent 0-5 spec. |
| `DRAFT_PHASE_WORD_BUDGET` | `implemented_directly` | `hard_caps` → `word_budget_exceeded`, `word_budget_under` | Per-phase word budgets from hard_caps.yaml, sourced to the phase specs. |
| `DRAFT_SINGULAR_ADDRESS` | `implemented_directly` | `hard_caps` → `plural_address` | Recorded scripts must address one learner; plural address forms fail. |
| `DRAFT_REAL_EVENT_IMMERSIVES` | `eval_gate_owned` | quality check `quality_check_all` → `EGJ-C08`, `EGJ-C18` | Whether an immersive moment depicts a real event is fact-checking; the eval gate fails invented facts rather than repairing them. |
| `DRAFT_LOOK_FOR_IMAGE_COMPARE_INFER` | `eval_gate_owned` | quality check `quality_check_all` → `EGJ-C09` | LOOK FOR modules must be guided observation (image, compare, infer); a judgment about instructional design. |
| `DRAFT_SOURCE_LINKS_VERIFIED` | `missing` | — | priority **medium** The `migrated_gate_rules` gate that enforced this was written against the retired stage-name `draft` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49); no page changes the underlying requirement that every source link resolve. Same non-expiring-link scope as PACKAGE_NO_EXPIRING_LINKS, earlier in the pipeline — deterministic and buildable now. |
| `DRAFT_DOWNSTREAM_FIELDS_PENDING` | `implemented_under_broader_gate` | `stage_isolation` → `foreign_artifact_authored`, `unwrapped_placeholder` | Draft does not own Apply It (Student); authoring it is a foreign artifact, and downstream slots must be wrapped placeholders. |

### Adapt

| Notion gate | Disposition | Python side | Notes |
| --- | --- | --- | --- |
| `ADAPT_ROUTE_VERIFIED` | `implemented_under_broader_gate` | `preflight_spec` → `skill_chain_empty`, `spec_missing`, `spec_not_loaded`, `spec_empty` | **partial** The registry row for (adapt, phase, lesson_type) must resolve and every spec in its chain must load. Verifies the spec chain resolves and loads, not a route document. |
| `ADAPT_PLACEHOLDERS_EXACTLY_ONCE` | `missing` | — | priority **medium** The `adapt_structure` gate that enforced this was written against the retired stage-name `adapt` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49): apply_it_teacher.md Section 5 gives the Explore/Project-shell placeholder pattern Step 3.1 must emit exactly once. Deterministic and buildable now. |
| `ADAPT_TEACHER_SELECTION_FINAL` | `missing` | — | priority **medium** The `adapt_structure` gate that enforced this was written against the retired stage-name `adapt` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49): apply_it_teacher.md Section 8 states the ID's Teacher Activity Selection is final once made ('ID review gate'). A gate verifying Step 3.2 (Agent 3.2) does not reopen the selection is deterministic and buildable now. |
| `ADAPT_STUDENT_EQUIVALENCE` | `eval_gate_owned` | *no criterion yet* | Whether the student module teaches what the teacher module teaches is a judgment; no eval-gate criterion covers it yet. |
| `ADAPT_INTRO_FIELDS_VALID` | `missing` | — | priority **medium** The `adapt_structure` gate that enforced this was written against the retired stage-name `adapt` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49): lesson_prep_lms.md Section 3 gives the Introduction module's exact required fields (Academic Concept, Faith Connection) and the organic noun/verb-link rule. Field-presence is deterministic and buildable now; the organic-link judgment stays outside this gate's scope. |
| `ADAPT_INDEPENDENT_RR_LENGTH` | `missing` | — | priority **medium** The `adapt_structure` gate that enforced this was written against the retired stage-name `adapt` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49), but reason_relate.md does not carry a separate word/length budget for an 'independent' Reason & Relate pass distinct from the whole-lesson word budgets DRAFT_PHASE_WORD_BUDGET already enforces. Left `missing` rather than `not_applicable` because the boundary between the two is not yet confirmed with an ID; flag for scoping before building. |
| `ADAPT_MEDIA_RANGES_PRESENT` | `not_applicable` | — | The `adapt_structure` gate that enforced this was written against the retired stage-name `adapt` stage. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49) and confirm Apply It carries no media-range field. apply_it_teacher.md Section 0 states Apply It has no recorded-video component, and Section 4 confirms no media-range fields belong on Teacher/Student Apply It modules; there is no media-range field for this gate to check. |
| `ADAPT_PROTECTED_DRAFT_UNCHANGED` | `missing` | — | priority **medium** The `adapt_structure` gate that enforced this was written against the retired stage-name `adapt` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49): apply_it_student.md Section 8 states the final Teacher/Student cleanup must leave the approved Teacher selection's protected content unchanged. A diff-based gate comparing Step 3.2's output against Step 3.1's approved artifact is deterministic and buildable now. |

### Extract

| Notion gate | Disposition | Python side | Notes |
| --- | --- | --- | --- |
| `EXTRACT_SEGMENT_CARDINALITY` | `missing` | — | priority **medium** blocked on: extract_output_contract research_script.md Section 4 gives the exact break/segment cardinality per phase, but there is no extracted-scripts payload for this gate to count against yet, same as its EXTRACT_NO_LIVE_CONTENT/EXTRACT_MEDIA_RANGES_PRESENT/EXTRACT_PROP_EVIDENCE_COMPLETE/EXTRACT_MEMORY_CARD_EVIDENCE_COMPLETE siblings. |
| `EXTRACT_SOURCE_OUTPUT_SHA_EQUAL` | `missing` | — | priority **medium** blocked on: extract_output_contract Verifies the extracted scripts payload's source SHA matches the recorded artifact it was pulled from; the extracted-scripts payload does not exist yet, same as its extract-group siblings. |
| `EXTRACT_NO_LIVE_CONTENT` | `missing` | — | priority **medium** blocked on: extract_output_contract stage_isolation blocks extract from authoring live modules, but the recorded-only filter on the scripts payload is not enforced. |
| `EXTRACT_MEDIA_RANGES_PRESENT` | `missing` | — | priority **medium** blocked on: extract_output_contract Same predicate as ADAPT_MEDIA_RANGES_PRESENT applied to the extracted scripts payload. |
| `EXTRACT_PROP_EVIDENCE_COMPLETE` | `missing` | — | priority **medium** blocked on: extract_output_contract Each prop row needs a quoted source line; the prop list payload does not exist yet. |
| `EXTRACT_MEMORY_CARD_EVIDENCE_COMPLETE` | `missing` | — | priority **medium** blocked on: extract_output_contract Each memory card field needs a quoted source line; the memory card payload does not exist yet. |
| `EXTRACT_DESTINATIONS_VERIFIED` | `missing` | — | priority **low** Destination verification belongs on the emitter interface; see DESTINATION_EXACT. |

### Assess — lesson quiz

| Notion gate | Disposition | Python side | Notes |
| --- | --- | --- | --- |
| `LQ_COVERAGE_MATRIX_VALID` | `missing` | — | priority **medium** Requires a per-item coverage manifest (objective, section, source video) that the assess output contract does not carry. |
| `LQ_PHASE_COUNTS` | `implemented_directly` | `lesson_quiz_distribution` → `quiz_type_count`, `quiz_total` | LessonQuizDistributionGate._counts validates item-type counts against the exact Phase1=20/Phase2=30/Phase3=45 breakdown in lesson_quiz.yaml's `distribution` (sourced to assessment.md Section 4), raising quiz_type_count/quiz_total findings on mismatch. |
| `LQ_ONE_DEFENSIBLE_ANSWER` | `eval_gate_owned` | *no criterion yet* | Whether the keyed answer is the only defensible one is a judgment; the deterministic answer-key checks that backed it were retired with the assess stage. |
| `LQ_AUTOGRADABLE` | `implemented_directly` | `lesson_quiz_distribution` → `quiz_type_unknown` | LessonQuizDistributionGate._counts restricts every item to the five known gradable types in lesson_quiz.yaml's `type_order`, raising quiz_type_unknown on anything else — the same restriction that makes an item auto-gradable, sourced to assessment.md Section 7. |
| `LQ_DISTRACTORS_DISTINCT` | `eval_gate_owned` | quality check `quality_check_2` → `EG2-C4` | Distractor quality (each distractor clearly wrong to a learner who understood the script, still plausible to one who did not) is a judgment; lesson_quiz.yaml's `multiple_choice.gap` note says so directly: 'Balanced option length is not checked... Eval Gate 2 reads distractor quality (EG2-C4).' EG2-C4 in eval_gate_2.yaml covers it, sourced to assessment.md's Procedure step 5 quality-gates list. |
| `LQ_SOURCE_SUPPORTED` | `eval_gate_owned` | *no criterion yet* | Whether the script supports the keyed answer is a judgment; no eval-gate criterion covers it yet. |
| `LQ_SECTION_BOUNDARIES` | `implemented_directly` | `lesson_quiz_distribution` → `quiz_band` | LessonQuizDistributionGate._band validates a single 'Research' heading-3 band and never a custom label, raising quiz_band on violation, sourced to assessment.md's Section 0/1/3 section-boundary rules. |
| `LQ_SPIRAL_DISTINCT` | `not_applicable` | — | The `assessment_structure` gate that enforced this was written against the retired stage-name `assess (lesson quiz)` stage. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49) and confirm the current spec carries no spiral band. The Agent 0-5 spec (lesson_quiz.yaml `band`) permits exactly one 'Research' heading-3 band and no other; there is no separate 'Spiral' band left for a spiral-distinctness check to compare against, structurally precluded by the single-band rule LQ_SECTION_BOUNDARIES already enforces. |
| `LQ_ANSWER_KEY_SYNC` | `implemented_directly` | `lesson_quiz_format` → `answer_line_missing`, `explanation_line_missing`, `answer_explanation_order` | LessonQuizFormatGate._answer_block validates the bold `Answer:` line is followed by the required bold `Explanation:` line in order, with no separate answer key — sourced to lesson_quiz.yaml's `answer_and_explanation` section and assessment.md Section 8's answer-key-sync rule. |

### Assess — unit test

| Notion gate | Disposition | Python side | Notes |
| --- | --- | --- | --- |
| `UT_FAN_IN_EXACT` | `implemented_directly` | harness: `lesson_engine.fanin.check_roster` | Fan-in refuses missing, duplicate, extra or cross-unit lessons and sorts the rest into canonical order. |
| `UT_MATRIX_40_ROWS` | `missing` | — | priority **medium** blocked on: unit_scope_registry_rows The exact 40-row coverage matrix needs the unit roster and per-item coverage manifest; `registry/steps/base.json`'s `_not_built_yet` list names 'unit-scope tests for Agent 4' directly, matching its UT_ALL_LESSONS_OBJECTIVES_COVERED/UT_LESSON_MAX_EIGHT_PRIMARY/UT_SYNTHESIS_MIN_TEN/UT_PRIOR_ITEM_OVERLAP_NONE siblings. |
| `UT_TYPE_COUNTS` | `missing` | — | priority **medium** blocked on: unit_scope_registry_rows Per-type item counts for the unit test need the same unit-scope registry rows as its siblings; `registry/steps/base.json`'s `_not_built_yet` list names 'unit-scope tests for Agent 4' directly. |
| `UT_ALL_LESSONS_OBJECTIVES_COVERED` | `missing` | — | priority **medium** blocked on: unit_scope_registry_rows Needs the item coverage manifest and the unit roster. |
| `UT_LESSON_MAX_EIGHT_PRIMARY` | `missing` | — | priority **medium** blocked on: unit_scope_registry_rows Needs per-item primary-lesson tags from the coverage manifest. |
| `UT_SYNTHESIS_MIN_TEN` | `missing` | — | priority **medium** blocked on: unit_scope_registry_rows P3 requires at least 10 synthesis items; P1 and P2 state synthesis without a count. Needs per-item synthesis tags. |
| `UT_PRIOR_ITEM_OVERLAP_NONE` | `missing` | — | priority **medium** blocked on: unit_scope_registry_rows Exact-stem overlap with lesson quizzes is deterministic once both artifacts are available to one gate. |
| `UT_ANSWER_KEY_40` | `missing` | — | priority **medium** blocked on: unit_scope_registry_rows Answer-key sync across the 40-item unit test needs the same unit-scope registry rows as its siblings; `registry/steps/base.json`'s `_not_built_yet` list names 'unit-scope tests for Agent 4' directly. |

### Projects

| Notion gate | Disposition | Python side | Notes |
| --- | --- | --- | --- |
| `PROJECT_FAN_IN_EXACT` | `implemented_directly` | harness: `lesson_engine.fanin.check_roster` | Shared roster check for every unit fan-in. |
| `PROJECT_ARC_COMPLETE` | `missing` | — | priority **medium** Eight steps per unit and 32 per master project are countable, but the project_brief output has no declared step format. |
| `PROJECT_EVERY_LESSON_COVERED` | `missing` | — | priority **medium** blocked on: unit_scope_registry_rows Needs the lesson roster and per-step lesson tags. |
| `PROJECT_STEP_TIME_MAX_20` | `missing` | — | priority **medium** The projects spec states a $20 material cap; no per-step time cap was found in specs/skills/projects. Confirm the predicate source before implementing. |
| `PROJECT_MATERIALS_BUILDABLE` | `eval_gate_owned` | *no criterion yet* | Buildability from household items is a judgment. |
| `PROJECT_COST_POLICY` | `missing` | — | priority **low** Projects P2 line 123: the full project costs at most $20. Deterministic once the Master Materials List carries a cost field. |
| `PROJECT_UPLOAD_POLICY` | `missing` | — | priority **low** Upload checkpoints per step are declared in the spec but the output has no declared field to check. |
| `PROJECT_RUBRIC_OBSERVABLE` | `eval_gate_owned` | *no criterion yet* | Whether a rubric criterion is observable is a judgment. |
| `PROJECT_CHECKPOINT_ESCALATION` | `missing` | — | priority **medium** Unit Checkpoint Rubrics after steps 8, 16, 24 and 32 in master mode are countable once the step format is declared. |

### Prep

| Notion gate | Disposition | Python side | Notes |
| --- | --- | --- | --- |
| `PREP_FAN_IN_EXACT` | `implemented_directly` | harness: `lesson_engine.fanin.check_roster` | Shared roster check for every unit fan-in. |
| `PREP_SOURCE_BIJECTION` | `missing` | — | priority **medium** The `prep_quantities` gate that enforced this was written against the retired stage-name `prep` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49); production.md (Step 2, owning Props/Materials/Printables) gives the prop-sourcing rules this bijection checks. Deterministic and buildable now, alongside PREP_QUANTITIES_EXACT. |
| `PREP_QUANTITIES_EXACT` | `missing` | — | priority **medium** The `prep_quantities` gate that enforced this was written against the retired stage-name `prep` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49); production.md gives the recorded per-prop quantities this gate checks against the Materials List. Deterministic and buildable now. |
| `PREP_RECORDED_PROPS_LABELED` | `missing` | — | priority **medium** Props used only in recorded video must be labeled as such; deterministic from the prop list's video column. |
| `PREP_WITHIN_LESSON_DEDUP` | `missing` | — | priority **medium** The `prep_dedup` gate that enforced this was written against the retired stage-name `prep` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49): production.md's Props rules state to 'Deduplicate sourceable items across the lesson.' Deterministic and buildable now. |
| `PREP_NO_CROSS_LESSON_DEDUP` | `missing` | — | priority **medium** The `prep_dedup` gate that enforced this was written against the retired stage-name `prep` stage and removed with it. The Step 0-5 pages are now snapshotted (21 Sep 2026, #49); production.md's Props rules scope deduplication to within a lesson, not across lessons — a per-lesson-only prop list must not merge with another lesson's. Deterministic and buildable now. |
| `PREP_CONFLICTS_ZERO` | `missing` | — | priority **medium** Conflicting quantities or names for one prop across sources must halt the stage. |

### Combine

| Notion gate | Disposition | Python side | Notes |
| --- | --- | --- | --- |
| `COMBINE_SCHEMA_VERSION` | `missing` | — | priority **low** The combine stage has no typed intermediate document carrying a schema version. |
| `COMBINE_SOURCE_DESTINATION_BIJECTION` | `missing` | — | priority **medium** Every input block lands exactly once on the page; combine selects quiz items and one project step, so this needs a selection manifest. |
| `COMBINE_NO_DROPPED_DUPLICATED_BLOCKS` | `implemented_under_broader_gate` | `lms_record_page` → `lms_section_missing`, `lms_section_duplicate`, `lms_section_extra`, `lms_module_duplicate` | **partial** The `copy_exact_skeleton` gate that enforced this was written against the retired stage-name `combine` stage. The Agent 0-5 pipeline has no dedicated 'combine' step; LmsRecordPageGate's `_sections`/`_items_are_modules` checks (lms_section_duplicate/lms_section_extra/lms_module_duplicate) cover the final assembly point where dropped or duplicated blocks would surface. lms_record_page covers the final Agent 5 LMS-write surface (Record/Other sections and their modules): missing, duplicate, and extra sections or modules are caught there. It does not cover every intermediate hand-off between Agents 1-4 where a block could be silently dropped or duplicated before reaching Step 5. |
| `COMBINE_MODEL_FIELDS_EXACTLY_THREE` | `missing` | — | priority **medium** The combine instructions do not name which three fields the model authors; confirm before implementing. |
| `COMBINE_PROJECT_SIX_TOGGLES` | `missing` | — | priority **medium** Combine P2 declares exactly six project toggles; countable once the skeleton config models toggle sub-structure. |
| `COMBINE_QUIZ_SELECTION_ORDER` | `missing` | — | priority **medium** Type order within each band on the LMS page (True/False, Multiple Choice, then the rest) is deterministic; needs the Aug-17 band format parsed. |
| `COMBINE_NO_UNMAPPED_CONTENT` | `implemented_under_broader_gate` | `block_type_catalog` → `unknown_block_type`, `ambiguous_block_label` | **partial** Content that does not resolve to a catalog block type fails. Unknown block-type labels fail; untyped free text inside toggles is not yet detected. |

### Package

| Notion gate | Disposition | Python side | Notes |
| --- | --- | --- | --- |
| `PACKAGE_MEDIA_ALL_REUPLOADED` | `post_write` | — | not implemented Confirming media was re-hosted requires reading the destination after the write. |
| `PACKAGE_NO_EXPIRING_LINKS` | `implemented_directly` | `expiring_links` → `expiring_link` | **partial** Every URL in the package output is matched against links.yaml before the write. The Notion emitter also hard-stops a live import more than 60 minutes after the engine read the source. Pattern-based: pre-signed (X-Amz-*), expiry-token, SAS and workspace file-proxy URLs are caught; a time-limited URL with no recognisable marker passes. |
| `PACKAGE_DESTINATION_PERMISSIONS` | `missing` | — | priority **medium** Emitter pre-check that the destination is writable; belongs with DESTINATION_EXACT. |
| `PACKAGE_IMPORTER_FIELD_NAMES` | `implemented_under_broader_gate` | `block_type_catalog` → `unknown_block_type`, `retired_block_type`, `ambiguous_block_label` | **partial** Unknown or retired importer names fail before publish. Block-type names are checked against the snapshotted catalog; importer header field names are no longer checked since the skeleton gate was retired with the pre-Step 0-5 stage set. |
| `PACKAGE_RENDER_VERIFIED` | `post_write` | — | not implemented deterministic support: {'gate': 'markdown_render'} markdown_render is the pre-write proxy; the rendered page itself cannot be read back yet. |
| `PACKAGE_DESTINATION_REREAD_MATCH` | `post_write` | — | not implemented Same requirement as POST_WRITE_REREAD_MATCH at the package stage. |
| `PACKAGE_IMPORTER_PASS` | `blocked_lms` | — | The pipeline cannot observe importer success programmatically. Importer result API, durable block IDs and the read path listed as blockers 1-3 in CLAUDE.md. |

### Alignment

| Notion gate | Disposition | Python side | Notes |
| --- | --- | --- | --- |
| `ALIGN_FAN_IN_EXACT` | `implemented_directly` | harness: `lesson_engine.fanin.check_roster` | Shared roster check for every unit fan-in. |
| `ALIGN_REQUIRED_SECTIONS_15` | `missing` | — | priority **medium** blocked on: unit_scope_registry_rows The 15 required alignment-table sections need the unit-scope registry rows, same as its ALIGN_DETERMINISTIC_CELLS_VERBATIM/ALIGN_MODEL_BOUNDARY/ALIGN_EVIDENCE_MAP_COMPLETE siblings; the Agent 0-5 pipeline has no dedicated 'alignment' step, so this is unit-level Agent 4 scope per `registry/steps/base.json`'s `_not_built_yet` entry for 'unit-scope tests for Agent 4.' |
| `ALIGN_TABLE_ROWS_ORDERED` | `missing` | — | priority **medium** blocked on: unit_scope_registry_rows Row ordering in the alignment table needs the same unit-scope registry rows as its siblings; the Agent 0-5 pipeline has no dedicated 'alignment' step, so this is unit-level Agent 4 scope per `registry/steps/base.json`'s `_not_built_yet` entry for 'unit-scope tests for Agent 4.' |
| `ALIGN_DETERMINISTIC_CELLS_VERBATIM` | `missing` | — | priority **medium** blocked on: unit_scope_registry_rows Cells copied from lesson memory cards must match verbatim; needs the unit-scope inputs in the gate context. |
| `ALIGN_MODEL_BOUNDARY` | `missing` | — | priority **medium** blocked on: unit_scope_registry_rows The model authors only Performance Gap, Goals, Task Analysis, KSAs and the capstone; enforcing that needs the verbatim-cell baseline. |
| `ALIGN_KSA_COMPLETE` | `missing` | — | priority **medium** blocked on: unit_scope_registry_rows KSA-completeness needs the same unit-scope registry rows as its siblings; the Agent 0-5 pipeline has no dedicated 'alignment' step, so this is unit-level Agent 4 scope per `registry/steps/base.json`'s `_not_built_yet` entry for 'unit-scope tests for Agent 4.' |
| `ALIGN_GOAL_SPANS_VALID` | `missing` | — | priority **medium** blocked on: unit_scope_registry_rows Goal-span validity needs the same unit-scope registry rows as its siblings; the Agent 0-5 pipeline has no dedicated 'alignment' step, so this is unit-level Agent 4 scope per `registry/steps/base.json`'s `_not_built_yet` entry for 'unit-scope tests for Agent 4.' |
| `ALIGN_EVIDENCE_MAP_COMPLETE` | `missing` | — | priority **medium** blocked on: unit_scope_registry_rows Every assessment row needs an evidence pointer back to a lesson artifact; needs unit-scope inputs. |

### Critic (retired 18 Sep 2026)

| Notion gate | Disposition | Python side | Notes |
| --- | --- | --- | --- |
| `CRITIC_EDITABLE_REGION_ONLY` | `not_applicable` | — | Bounded which fields the critic could rewrite. The language critic was retired on 18 Sep 2026 (ADR 0007); no model edits an artifact after its gates pass, so there is no critic diff to bound or re-validate. |
| `CRITIC_STRUCTURE_EQUALITY` | `not_applicable` | — | Held headings, labels, sentinels and list structure identical across the critic pass. The language critic was retired on 18 Sep 2026 (ADR 0007); no model edits an artifact after its gates pass, so there is no critic diff to bound or re-validate. |
| `CRITIC_URL_EQUALITY` | `not_applicable` | — | Held the URL multiset unchanged across the critic pass. The language critic was retired on 18 Sep 2026 (ADR 0007); no model edits an artifact after its gates pass, so there is no critic diff to bound or re-validate. |
| `CRITIC_NUMBER_ENTITY_VOCAB_EQUALITY` | `not_applicable` | — | Held numbers, proper nouns, bolded vocabulary and scripture references unchanged across the critic pass. The language critic was retired on 18 Sep 2026 (ADR 0007); no model edits an artifact after its gates pass, so there is no critic diff to bound or re-validate. |
| `CRITIC_FACTUAL_EQUIVALENCE` | `eval_gate_owned` | quality check `quality_check_all` → `EGJ-C18` | Whether the finished lesson states only supportable facts is a judgment; with no critic rewrite left to compare, the eval gate judges the artifact itself. |
| `CRITIC_PHASE_VOICE` | `eval_gate_owned` | quality check `quality_check_all` → `EGJ-C03`, `EGJ-C05`, `EGJ-C11` | Age-appropriate language, teaching register and AI-language rules are phase-voice judgments. |
| `CRITIC_DRAFT_REVALIDATION` | `not_applicable` | — | Re-ran the gate set after a critic pass; a repair now re-runs the gates on its own step's block instead (lesson_engine.ladder). The language critic was retired on 18 Sep 2026 (ADR 0007); no model edits an artifact after its gates pass, so there is no critic diff to bound or re-validate. |
