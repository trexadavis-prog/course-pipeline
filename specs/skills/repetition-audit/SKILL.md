<!-- AUTHORED -- hand-maintained skill entry point.
     step_id:   repetition-audit
     path:      specs/skills/repetition-audit/SKILL.md
     source:    Notion skill page "Repetition Audit Skill" (622bb93c-b1fa-49b5-8214-2b8529910993), under
                "Skills -- Lesson Pipeline (Steps 0-5)" (1de97ef6-10ed-41d9-a8ac-dfa420952854).
                Frozen at sources/spec-snapshot/pages/622bb93c-b1fa-49b5-8214-2b8529910993.json,
                refreshed 17 Dec 2026; page last edited 2026-12-04T01:24:11.261Z.
     governs:   ID Guide 5f53efdb-2250-4252-bbd4-06b455f9b42b and the governing pages named
                under Harness binding below (migration/spec_plan.yaml).
     rule:      the page body below the horizontal rule is VERBATIM from Notion, format-converted
                only (Notion callouts -> blockquotes led by the callout icon; page mentions ->
                "<Title> (Notion page <uuid>)"; Notion tables -> markdown tables).
                Re-pull from Notion to change it; do not hand-edit below the rule. -->

# Repetition Audit Skill

Utility skill entry point for `repetition-audit` (not a per-lesson row in `registry/steps/base.json`; in the automated engine, cross-lesson commitment uniqueness is enforced via the SQLite/RDS commitment ledger in `src/lesson_engine/unit_pass.py` and `registry/quality_checks/quality_check_unit.yaml`). Interactive Claude Code wrapper: `.claude/skills/repetition-audit/SKILL.md`.

## Harness binding (repository wiring — read this first, then the page)

- **Unit-scope audit role:** Scans all lessons in one unit for repeated hooks, activity formats, props, external links, scriptures/quoted leaders, and signature phrases.
- **Repository reference specs:** `specs/pre-edit-course-check.md` (Pre-Edit Course Check, b038e0eb-7964-4511-b0ab-54acba235e09) and `specs/id-guide.md` (ID Guide, 5f53efdb-2250-4252-bbd4-06b455f9b42b).

---

<!-- VERBATIM below this line: Notion page 622bb93c-b1fa-49b5-8214-2b8529910993 ("Repetition Audit Skill"). Format conversions only, listed in the header. -->

> **Description:** Scans every lesson in one unit for reused hooks, activity formats, props, external links, scripture/quoted leaders, and signature phrases, then fixes minor repeats directly while still flagging major errors for the ID. Use when an ID asks for a repetition check, variety audit, or unit consistency pass before finalizing a unit. (User-invoked)

> ⚠️ **Fix the small stuff, flag the big stuff.** This skill may edit lesson pages to fix **minor** repeats — verbatim signature phrases, tag-outs, stage directions, and AI-effect phrases that can be varied without changing a lesson's meaning, structure, or teaching content. **Major errors** (repeated hooks, activity formats, props, external links, scripture/leader overuse, or anything structural) must never be fixed automatically — flag them in chat for the ID to review and revise. Every edit made must be reported in chat.

## What this skill does

Given one unit, read every lesson in that unit and build a per-category inventory of recurring elements. Fix minor, low-risk repeats directly in the lesson pages, and flag major errors in chat — without fixing them — so the ID can review and vary them before the unit is finalized.

## Categories to check

1. **Hooks & openers** — greeting/opening lines, hook devices, and hook types (e.g. "Close your eyes…", recycled next-lesson tease-closers).
2. **Activity formats / modalities** — Check It, Apply It, and Review It activity types repeated across lessons (e.g. the same quiz-show format, the same build-with-blocks activity, the same flyover-style Explore).
3. **Props & visuals** — physical props or visual metaphors reused across lessons, even when framed with a different metaphor.
4. **External links/resources** — Explore links, media, or other external resources cited in more than one lesson in the unit.
5. **Scripture & quoted leaders** — scripture references and named Church leaders quoted more than once or twice across the unit.
6. **Signature phrases/tag-outs** — recycled stage directions, tag-outs, or AI-effect phrases (e.g. "(eyes wide)", "Pretty wild, right?") exceeding roughly 2–3 uses per lesson, or repeating verbatim across lessons.

## How to run an audit

1. Identify the target unit and load every lesson in it (lesson plans, scripts, and their Check It, Apply It, and Review It modules).
2. Walk each category above, one lesson at a time, building a running tally of what has already been used elsewhere in the unit.
3. For every item used in 2 or more lessons, capture: the item, which lesson(s) use it, and whether the repeat looks like an intentional callback or an accidental reuse.
4. Classify each finding:
  - **Minor (fix it):** verbatim signature phrases, tag-outs, stage directions, or AI-effect phrases that can be swapped for fresh variants without changing the lesson's meaning, structure, or teaching content.
  - **Major (flag only):** repeated hooks/openers, activity formats or modalities, props/visual metaphors, external links, scripture or quoted-leader overuse, or any repeat whose fix would change lesson structure, pedagogy, or substance — plus anything that may be an intentional callback.
5. Apply the minor fixes directly to the affected lesson pages, keeping each edit as small and targeted as possible.
6. Return a report in chat grouped by category, listing every fix made and every major error flagged. Omit categories with no findings.

## Output format

Report in chat — never write findings to a lesson or unit page. For each category with findings:

- **[Category]**
  - ✅ Fixed: [Item] — was used in [Lesson(s)] → [what was changed, per lesson]
  - 🚩 Flagged: [Item] — used in [Lesson(s)] → [why it may need varying, or a note if it reads as an intentional callback]

End with a one-line summary: how many minor fixes were made, and how many major errors are awaiting ID review.

> 💡 A repeat that is explicitly framed as a callback to an earlier lesson is not a defect — only flag it if it isn't clearly framed as one.
