<!-- AUTHORED -- hand-maintained skill entry point.
     step_id:   lms-import-restructure
     path:      specs/skills/lms-import-restructure/SKILL.md
     source:    Notion skill page "lms-import-restructure" (6235a085-90f1-4e50-b81a-239f7a1a10e7), under
                "Skills -- Lesson Pipeline (Steps 0-5)" (1de97ef6-10ed-41d9-a8ac-dfa420952854).
                Frozen at sources/spec-snapshot/pages/6235a085-90f1-4e50-b81a-239f7a1a10e7.json,
                refreshed 17 Dec 2026; page last edited 2026-12-17T20:37:34.891Z.
     governs:   ID Guide 5f53efdb-2250-4252-bbd4-06b455f9b42b and the governing pages named
                under Harness binding below (migration/spec_plan.yaml).
     rule:      the page body below the horizontal rule is VERBATIM from Notion, format-converted
                only (Notion callouts -> blockquotes led by the callout icon; page mentions ->
                "<Title> (Notion page <uuid>)"; Notion tables -> markdown tables).
                Re-pull from Notion to change it; do not hand-edit below the rule. -->

# lms-import-restructure

Utility skill entry point for `lms-import-restructure` (user-invoked structure-only restructuring of existing lessons outside the automated generation pipeline; not a row in `registry/steps/base.json`). Interactive Claude Code wrapper: `.claude/skills/lms-import-restructure/SKILL.md`.

## Harness binding (repository wiring — read this first, then the page)

- **Structure-first restructure role:** Aligns existing lesson plans in place to the final LMS import template without deleting curriculum or inventing slugs.
- **Repository reference specs:** `specs/lesson-template.md` (3b56ba6c-5a0d-811e-a0ed-e74e8d3eb408, top structural authority), `specs/lms-lesson-structure-import-standard.md` (d74f0ca4-ebd2-4da4-ad15-31932060055e), `specs/id-guide.md` (5f53efdb-2250-4252-bbd4-06b455f9b42b), `specs/cleanup-activity-pairs-preparation.md` (b16b1038-2276-4bc8-992b-c9ba507935f0 + 269e1225-f82b-465d-9afd-c37b60f9bc0b), `specs/assessment-generation.md` (4eef2337-bed9-4e91-b300-b147e65c249f), and `specs/lesson-assembly-record-generation.md` (342079d8-d24f-4e0c-b6a4-1c06b461f3d5).

---

<!-- VERBATIM below this line: Notion page 6235a085-90f1-4e50-b81a-239f7a1a10e7 ("lms-import-restructure"). Format conversions only, listed in the header. -->

> **Description:** Restructure existing Example Academy lesson plans for LMS import so they match the Lesson template (final LMS import) (Notion page 3b56ba6c-5a0d-811e-a0ed-e74e8d3eb408), without deleting curriculum. Handle Phase 1–3 lessons singly or in course/unit batches of at most four. Use when asked to make existing lesson plans LMS-ready, restructure for import, or repair nesting and field placement. (User-invoked)

## Scope and inputs

Require the exact lesson or course/unit scope, phase, existing lesson content, and approved quiz source if embedding a bank. Resolve ambiguity before editing. Edit the original lesson in place; do not create duplicate lesson pages.

Restructure existing approved content first. When the ID authorizes new content for the run, author only what the template requires and the lesson lacks (for example Subtitle, Lesson Description, Check It, Review It, Vocabulary, Teacher/Student activity pairs, Online Accommodations, a Lesson Quiz and Review Quiz), sourced from the lesson's own Learn It scripts. Without that authorization, do not write new teaching content, quiz items, Answers, Explanations, images, links, projects, or prep requirements. Never invent slugs; leave them in [square brackets] and report them. Report missing or conflicting content to the ID and its owning step. Do not claim a lesson is import-ready when blockers remain.

## Load current authority

Load the applicable masters in full before changing their fields:

- Lesson template (final LMS import) (Notion page 3b56ba6c-5a0d-811e-a0ed-e74e8d3eb408) — **the top structural authority; load it every run.** Its rules, Header Zone, section order, module toggles, block names, field labels and quiz syntax win over every other page, including the standard and the masters below. Report any conflict to the ID so the other page gets updated.
- LMS Notion Lesson Structure & Import Standard (v1) (Notion page d74f0ca4-ebd2-4da4-ad15-31932060055e) — the field and alias reference behind the template. Use it where the template is silent. Content ownership and approvals still come from the masters below.
- ID Guide — New Step 0–5 Course Development Workflow (Notion page 5f53efdb-2250-4252-bbd4-06b455f9b42b) — step ownership and approval gates.
- Step 3 — Check It, Apply It & Review It Core Format & Quality Spec (All Phases) (Notion page b16b1038-2276-4bc8-992b-c9ba507935f0) — category order, Audience contract, phase formats, and blank Look For rule.
- Step 3.2 — Cleanup, Activity Pairs & Preparation (All Phases) (Notion page 269e1225-f82b-465d-9afd-c37b60f9bc0b) — selected-item cleanup, Activity pairs, and the Apply It Supplies and Printables content of the Preparation (Materials) toggle.
- Step 4 — Assessment Generation Instructions — All Phases (Master Review, Sep 2026) (Notion page 4eef2337-bed9-4e91-b300-b147e65c249f) — question fields and nested import syntax.
- Step 5 — Lesson Assembly & Record Generation Instructions (All Phases) (Notion page 342079d8-d24f-4e0c-b6a4-1c06b461f3d5) — final Preparation/Introduction placement, Record and Project module order, fixed fields, and preservation of the complete ID-approved quiz.

These masters supersede older Step 8 packaging, older example lessons, and the former Gold Standard formatter. Examples illustrate rendering only; never copy a conflicting example as authority. **Never open, read, or use an archived page** — if a link or search result leads to one, skip it and do not follow its links; if it seems required, stop and ask the ID. If the masters cannot be loaded or a conflict remains unresolved, stop that edit and report it.

## Process

1. Load the whole lesson, its current properties, and any approved source bank. Preserve its page identity, known header values, attachments, child pages, and database blocks. Do not invent slugs or rename the lesson from an assumed abbreviation.
2. Map each existing section, module, field, question, and image to its current destination. Identify unsupported or ambiguous content before moving it. Do not silently discard it to achieve a clean skeleton.
3. Make the smallest targeted edits. Use a full-body replacement only when an intentional complete restructure is necessary and every preserved block has been accounted for.
4. Read the saved lesson back. Verify actual block nesting, module order, field names, assets, and before/after content completeness. A successful write alone is not proof of nesting or successful LMS import.
5. Report completed changes, blockers, untouched content, and verification scope in chat. Do not add audit callouts, guessed-value notes, manifests, or staff-only metadata to the lesson.

## Current structural guardrails

### Working notes, Header Zone and Introduction

Move every working-only item (fact-check records, self-checks, structure notes, production handoffs, break callouts, legacy notes) verbatim into one gray information callout at the very top of the page, above the lesson-title Heading 1. Nothing working-only stays inside a section.

Header Zone, in order: `# [Lesson title]`, Course, Course Slug, Unit #, Lesson #, Lesson Slug, Subtitle (about 60 characters), then `### Lesson Description` (one paragraph, about 100–150 words). Never invent slugs.

`# Introduction` holds two toggles: **Learning Objectives** (`Learning Objectives:` numbered 1, 2, 3, then `Faith Connection:`) → **Materials** (`Instructions:`, `Apply It Supplies:` one supply per bullet with the activity named after an em dash, then `Printables:` — at most one, only if needed). There is no `# Preparation` section, no separate Preparation toggle and no separate Printables toggle; fold legacy ones into the Materials toggle. Never use `Academic Concept:`. Do not include the Optional Supplies sentence about Recorded Teacher demos, and do not list prop-demo supplies. Filming props stay on the Props page. Create no separate Lesson Prep page.

### Research and Reason & Relate

Research runs Learn It → Check It → Learn It → Apply It → Learn It → Review It. Both Check It and Apply It open with a FAITH HOOK block: Check It's has `Prompt:` only (a broad Socratic question linking Learn It 1 to the gospel principle); Apply It's has `Prompt:` (applying the principle to Learn It 2, related to the Check It hook) and `Recommended Block:` naming one Reason & Relate Apply It block as `BLOCK TYPE: Block Title`. If a lesson lacks Faith Hooks and the ID has not authorized new content, report it. Check It then holds KNOWLEDGE CHECK and NOTEBOOK. Apply It is one toggle: FAITH HOOK, KNOWLEDGE CHECK, DISCUSSION, ACTIVITY pairs, a nested `Explore` toggle (every option has a `Block Title:`), LOOK FOR, NOTEBOOK. Legacy Apply It (Teacher)/(Student) modules are merged into these, keeping their content. Review It opens with LEARNING OBJECTIVES (copied word for word from the Introduction) and always has VOCABULARY. Phase 2/3 add the Review Quiz toggle (three questions, one per objective, copied from the Lesson Quiz) and an optional ACTIVITY pair. Phase 1 adds three ACTIVITY pairs (one per objective, each with `Block Title: 1. [keyword]`) and has no Review Quiz.

Only ACTIVITY blocks get Teacher and Student versions, back to back, same heading and Title. Field order: Title → Instructions → Link → Teacher Notes (teacher only) → Answer Key (both, whenever there are answers) → Online Accommodations (teacher only). Online/Zoom guidance lives only in the teacher version's `Online Accommodations:` field; the student version has none. Variant labels go in parentheses (`ACTIVITY (Competition)`). Keep at most one `Recommended: yes` per module.

Transcripts are only what the teacher says: remove props-to-prep lines, Prop Demonstration titles, immersive-moment titles and video headings; short stage directions may stay. No line inside a field may end with a colon or start with a few words and a colon; use a period or a dash.

Move ⏸️ BREAK callouts into the top information callout. For a new Look For with no instructor images, use `Prompt: [To be added by instructor]` with empty `Images:` and `Image Key:` lines. Preserve existing instructor-authored Look For contents and assets.

Preserve existing approved Explore fields and links; do not invent missing links.

Reason & Relate runs Bridge → Learn It → Apply It → Learn It (optional). Bridge has no Audience line; its Bridge Statement stays verbatim and its `Instructions:` are the template's fixed boilerplate (move any old lesson-specific Bridge instructions verbatim into the information callout). Each Learn It carries `Audience: Student`; add the second Learn It only when the script pauses for media or Apply It before concluding (a legacy Media toggle's content goes there or into an Explore VIDEO block). There are no Sources, Media or Prompts toggles. Legacy Sources and Prompts become the R&R **Apply It** toggle: standard Apply It blocks (DISCUSSION, ACTIVITY Teacher + Student pairs, NOTEBOOK, LOOK FOR, nested Explore toggle), each with a `Block Title:` naming the principle or doctrine focus and a direct reference to its source (exact quote or scripture reference; source URL in the block's Link where it has one). Every legacy source inspires at least one block (QUOTE → DISCUSSION, SCRIPTURE → ACTIVITY pair or DISCUSSION, IMAGE → LOOK FOR with empty Images/Image Key, VIDEO → Explore VIDEO, OTHER → ACTIVITY or EXPLORE LINK); the Reason/Relate prompt usually becomes a DISCUSSION and the Reflect prompt a NOTEBOOK. Converting sources into blocks is new authored content: do it only when the ID authorizes it, otherwise report the lesson as needing the Reason & Relate Skill.

Split any block name and its fields that share one text block (stacked with line breaks) into separate text blocks — one per block name or field — keeping the text exactly. Always check the first item in every nested EXPLORE toggle: if `EXPLORE`, `Instructions:`, and `Link:` sit in one block, the importer reads the toggle as a field and the Explore import fails. Split every item, not just the first.

### Record and Project

`# Record` holds, in order: Project (all phases) → Assignment (unit Lessons 4 and 8 only) → Lesson Quiz (Phase 2/3 only) → Lesson Game. There is no `# Project` or `# Other` section; move their modules into Record. Remove a legacy empty Activities toggle; if it contains content, ask whether to preserve it.

Project fields: `Title:`, optional `Instructions:` link, `Instructions richtext:`, `Workbook:`, `Printable:`, `Project Overview:`. Take the step text and links for the lesson's phase and unit lesson from the course's project instructions page (Modern US History: Modern US History Master Project Instructions (Notion page 3ec6ba6c-5a0d-805f-9448-d4fae4d9ab8f)). Assignment fields: Title, Key (`subject_P#_U#_L4` or `L8`), Instructions (the matching Assignment row's text plus the coach-review sentence), Points (Phase 1: 5 · Phase 2: 7 · Phase 3: 10), Submit: file, text, video, link; Grade Levels. Omit the File Types field.

Lesson Quiz settings, in order: `Title: [subject] U# L# quiz [lesson name]`, `Blueprint: Lesson Quiz - Phase #`, `Status: draft`, `Fresh questions: yes`, `Max Attempts: 3`. Lesson Game: `Title: [subject] U# L# game [lesson name]`, `Blueprint: Lesson Game - Phase #`, `Status: published`, `Multiplayer: yes`.

### Quiz preservation and nesting

For Phase 2/3, embed the complete final ID-approved Step 4 bank in the Lesson Quiz module. Keep Research and permitted question types as H3 headings within that module, not per-question toggles or a separate answer key. Preserve every question stem, option, pair, scrambled sequencing display, keyed Answer, accepted spelling variant, and required Explanation. Use the template's child-paragraph syntax so these fields belong to their numbered question; verify the saved nesting rather than accepting flat siblings. Per the template, each Explanation goes on its own `Explanation:` line directly under the Answer line: when an approved bank carries the Explanation after an em dash on the Answer line, move it verbatim onto its own Explanation line. In Matching, list Choices in the same order as the left column. Convert `→` arrows in Matching and Sequencing to `->`. Question types are True / False, Multiple Choice, Matching and Sequencing only. These are format changes only; never reword.

Step 4's generation counts (Phase 2 = 10, Phase 3 = 16; no Phase 1 quiz) govern Agent 4 bank generation, not an already ID-selected final bank. Do not pad, truncate, or rewrite an approved bank to force those counts. If Answers or Explanations are absent, sources are unclear, or legacy Spiral/R&R/Apply It items remain, report the conflict to Agent 4/ID; do not invent feedback, relabel unsupported questions, or silently delete them.

Do not archive or delete a standalone quiz page as part of formatting. After verified embedding, propose any redundant source page separately for explicit archive/delete approval.

### Assets and protected content

Preserve image-to-field association, attachment identity, captions, accessible source links, and instructor-authored content. Refresh expired uploaded-file URLs using a current page load and the returned expiry; do not assume a universal one-hour lifetime. Re-upload or relocate files only when necessary and explicitly supported by the task and available tools. Verify the resulting asset rather than claiming it was copied. If a required asset or field cannot be safely resolved, report it.

Preserve unknown notes, sources, child pages, databases, and unsupported blocks until their disposition is approved. Do not delete everything below a sentinel marker or erase genuine instructional `Instructions` fields as working metadata.

## Batch runs

Build a complete lesson-plan roster using course/database hierarchy and paginated queries, not a bounded search result list alone. Show titles and count before edits. Process at most four lessons at a time, fully verifying each batch before the next. Keep done / blocked / skipped / remaining status. Verify and skip already compliant pages. Do not restructure scripts, Props pages, maps, or other non-lesson records.

## Completion check

- Existing approved curriculum, complete quiz content, and assets are preserved.
- The page matches the Lesson template (final LMS import) (Notion page 3b56ba6c-5a0d-811e-a0ed-e74e8d3eb408): working notes in one information callout above the title; Header Zone complete except bracketed slugs; Introduction holds Learning Objectives → Materials only; production prep stays on Props; no Lesson Prep page was created.
- Research is Learn It → Check It → Learn It → Apply It → Learn It → Review It; Check It and Apply It open with FAITH HOOK blocks and the Apply It hook's Recommended Block names a real R&R Apply It block; no ⏸️ BREAK callouts remain in sections.
- Reason & Relate is Bridge → Learn It → Apply It (→ Learn It); no Sources, Media or Prompts toggles; every R&R Apply It block has a Block Title and a source reference.
- Blank generated Look For placeholders remain blank; instructor-authored contents remain protected.
- Every block name and field is its own text block; no Explore item (especially the first in each toggle) is a single block with line breaks.
- Sections are Introduction → Research → Reason & Relate → Record; no `# Preparation`, `# Project` or `# Other`; no `Academic Concept:` label.
- Saved quiz fields are genuinely nested under the correct numbered items; every Answer has its own Explanation line directly beneath it.
- No new generation metadata, duplicate pages, or unapproved deletions were introduced.
- Blockers are reported in chat; Notion read-back is distinguished from an actual LMS import test.
