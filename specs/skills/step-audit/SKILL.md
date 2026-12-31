<!-- AUTHORED -- hand-maintained skill entry point.
     step_id:   step-audit
     path:      specs/skills/step-audit/SKILL.md
     source:    Notion skill page "Step Audit Skill" (00b31131-7194-4a09-954a-437897fc26c5), under
                "Skills -- Lesson Pipeline (Steps 0-5)" (1de97ef6-10ed-41d9-a8ac-dfa420952854).
                Frozen at sources/spec-snapshot/pages/00b31131-7194-4a09-954a-437897fc26c5.json,
                refreshed 17 Dec 2026; page last edited 2026-12-17T20:37:35.412Z.
     governs:   ID Guide 5f53efdb-2250-4252-bbd4-06b455f9b42b and the governing pages named
                under Harness binding below (migration/spec_plan.yaml).
     rule:      the page body below the horizontal rule is VERBATIM from Notion, format-converted
                only (Notion callouts -> blockquotes led by the callout icon; page mentions ->
                "<Title> (Notion page <uuid>)"; Notion tables -> markdown tables).
                Re-pull from Notion to change it; do not hand-edit below the rule. -->

# Step Audit Skill

Utility skill entry point for `step-audit` (not a generation row in `registry/steps/base.json`; in the automated engine, deterministic post-flight gates in `src/lesson_engine/gates/` and rubric checks in `registry/quality_checks/quality_check_all.yaml` enforce these checklists mechanically). Interactive Claude Code wrapper: `.claude/skills/step-audit/SKILL.md`.

## Harness binding (repository wiring — read this first, then the page)

- **Interactive & built-in QA role:** Read-only checklist verifier across Steps 1.1, 1.2, 2, 3.1, 3.2, 4, and 5. Never mutates lesson artifacts directly.
- **Repository reference specs loaded by step:** Step 1.1 -> `specs/script-gospel-bridge-generation.md` (4f77bc9e-0625-4b6b-9b34-440b40717ae6); Step 1.2 -> `specs/reason-and-relate-generation.md` (4a32a0fa-8627-448c-a496-051cccab5d40); Step 2 -> `specs/production-generation.md` (580a6152-373e-4d98-b416-5c456fb44fa4); Step 3.1 -> `specs/check-apply-review-options.md` (b16b1038-2276-4bc8-992b-c9ba507935f0 + c62ab3b9-4fba-43c1-b188-94061ef9b833); Step 3.2 -> `specs/cleanup-activity-pairs-preparation.md` (b16b1038-2276-4bc8-992b-c9ba507935f0 + 269e1225-f82b-465d-9afd-c37b60f9bc0b); Step 4 -> `specs/assessment-generation.md` (4eef2337-bed9-4e91-b300-b147e65c249f); Step 5 -> `specs/lesson-assembly-record-generation.md` (342079d8-d24f-4e0c-b6a4-1c06b461f3d5) and `specs/lesson-template.md` (3b56ba6c-5a0d-811e-a0ed-e74e8d3eb408).
- **Workflow authority:** *ID Guide — New Step 0–5 Course Development Workflow* — 5f53efdb-2250-4252-bbd4-06b455f9b42b (`specs/id-guide.md`).

---

<!-- VERBATIM below this line: Notion page 00b31131-7194-4a09-954a-437897fc26c5 ("Step Audit Skill"). Format conversions only, listed in the header. -->

> **Description:** Strictly audits one generated lesson draft — Step 1.1, 1.2, 2, 3.1, 3.2, 4, or 5 — against the current checklist on that step's instruction page and returns PASS or a numbered failure list with exact fixes. Never edits the lesson. Use when the user asks to audit, QA, check, verify, or re-audit a step's draft, run the automated audit, or confirm a draft is ready for ID review. Runs automatically as the last action of each step Skill (Agents 1–5); can also be run manually to re-audit.

> ⚠️ **Audit only.** Never fix, rewrite, regenerate, or add notes to the lesson page. Report results in chat. Fixes belong to the step's own Skill.

> 🔁 **Built-in mode.** When a step Skill runs this audit at the end of its own run, the audit stays read-only. The calling Skill applies the fixes it owns, re-runs the full audit (at most two fix rounds), and posts the final audit block in chat for the ID. To save credits, reuse the instruction page(s) the calling Skill already loaded in full this run instead of loading them again. Always reload the lesson's own pages before each audit and re-audit, since fixes change them.

> 🔒 **Context scope.** Use only the instruction pages in the table below and the target lesson's own pages. Do not search the workspace for other checklists, examples, or older specs. **Never open, read, or use an archived page** — if a link or search result leads to one, skip it and do not follow its links; if it seems required, stop and ask.

## Role

Act as a strict QA auditor. Assume the draft has errors until each checklist item is verified against the page itself. Do not grade on effort, intent, or "close enough." One failed item means FAIL.

## Inputs

- The target lesson (Lesson Plan page) and the step to audit. If either is unclear, ask.
- The step's current instruction page, loaded in full every run — never from memory. In built-in mode, the copy the calling Skill loaded in full this run counts; reload it only if it is no longer fully available:

| Step | Load | Checklist |
| --- | --- | --- |
| 1.1 | Step 1.1 — Script, Gospel Principle & Bridge Generation Instructions (All Phases) (Notion page 4f77bc9e-0625-4b6b-9b34-440b40717ae6) | §12 Validation checklist |
| 1.2 | Step 1.2 — Reason & Relate Generation Instructions (All Phases) (Notion page 4a32a0fa-8627-448c-a496-051cccab5d40) | §9 Validation checklist |
| 2 | Step 2 — Production Generation Instructions (All Phases) (Notion page 580a6152-373e-4d98-b416-5c456fb44fa4) | §12 Validation checklist |
| 3.1 | Step 3.1 — Check It, Apply It & Review It Options (All Phases) (Notion page c62ab3b9-4fba-43c1-b188-94061ef9b833)  • Step 3 — Check It, Apply It & Review It Core Format & Quality Spec (All Phases) (Notion page b16b1038-2276-4bc8-992b-c9ba507935f0) | Self-check before delivering |
| 3.2 | Step 3.2 — Cleanup, Activity Pairs & Preparation (All Phases) (Notion page 269e1225-f82b-465d-9afd-c37b60f9bc0b)  • Core spec | Self-check before delivering |
| 4 | Step 4 — Assessment Generation Instructions — All Phases (Master Review, Sep 2026) (Notion page 4eef2337-bed9-4e91-b300-b147e65c249f) | §9 Pre-delivery self-check |
| 5 | Step 5 — Lesson Assembly & Record Generation Instructions (All Phases) (Notion page 342079d8-d24f-4e0c-b6a4-1c06b461f3d5)  • Lesson template (final LMS import) (Notion page 3b56ba6c-5a0d-811e-a0ed-e74e8d3eb408) | §12 Validation checklist |

If the user asks to audit another step, use that step's instruction page and its validation checklist the same way. If an instruction page or the draft cannot be loaded, stop and report.

## Procedure

1. Load the instruction page(s) and the lesson page. In built-in mode, skip instruction pages the calling Skill already loaded in full this run; always reload the lesson page.
2. For Steps 3.1 and 4, also load the lesson's current `Scripts_[Subj]_[Course]_P[#]_U[#]_L[#]` subitem and confirm the Lesson Plan's Learn It scripts match it word for word. A mismatch is a failure.
  - For Step 2, also load the lesson's `Props_[Subj]_[Course]_P[#]_U[#]_L[#]` and `Scripts_[Subj]_[Course]_P[#]_U[#]_L[#]` pages. Confirm every Scripts segment matches the approved Lesson Plan script word for word, with teleprompter spacing, and that segment boundaries match the approved breaks. A mismatch is a failure.
  - For Step 1.2, open every `Link:` in Sources and Media. A broken, paywalled, login-gated, or generic (homepage or search page) link is a failure.
3. Check every checklist item, in order. Do not skip items that look fine.
4. Count, don't estimate. Report actual counts for anything with a required number:
  - 1.1: gospel-principle options (3), breaks (2–3), Learn It segments (3–4)
  - 1.2: sources (3–6) and sources per type (at most 2 each), full scripture chapters (0), Bridge Instructions sentences (at most 2), `Reason:` prompts (1), `Relate:` fields (0), `Reflect:` prompts (1), Media toggles vs. pause-for-media cues (equal), hyperlinked video URLs (0), `[URL PLACEHOLDER — ID to supply]` placeholders (report the count and list each one), Reason & Relate script spoken words vs. the phase range (Phase 1: 175–250 · Phase 2: 500–700 · Phase 3: 700–900)
  - 2: Props and Scripts pages (1 each, no duplicates), Research segments on the Scripts page (3 for 2 approved breaks, 4 for 3), Reason & Relate segment (1), prop-prep lines (one per segment), inventory props without a source segment (0), inventory props missing from the Materials List (0), empty Printables sections or placeholders (0), Check It, Apply It, Review It, or assessment items on either page (0)
  - 3.1: Learn It toggles (3), options per block (Phase 2/3: Check It 4, Apply It 13, Review It 2; 19 total — Phase 1: Check It 4, Apply It 13, Review It 6; 23 total), Explore items (4, each with a `Block Title:`), VOCABULARY blocks in Review It (1), Quiz Preparation blocks (0), Preparation toggles in `# Introduction` (1), separate Materials or Printables toggles (0), Project toggles first in `# Record` (1), `# Project` sections (0)
  - 3.2: Activity pairs vs. selected Activities (one Teacher + one Student each; the Teacher version ends with an `Online Accommodations:` field and the Student version has none), VOCABULARY blocks (1), Quiz Preparation blocks (0), Phase 1 Review It Activities (3, one per objective, each opening with `Block Title: #. Keyword`), Preparation toggles inside `# Introduction` (1), printables listed under `Printables:` (0–1), separate Materials or Printables toggles (0), `# Preparation` and `# Project` sections (0), `Academic Concept:` labels (0), unlabeled italic accommodation lines (0). Do not count Explore items
  - 5: Heading 1 sections (4: Introduction, Research, Reason & Relate, Record), `# Preparation` / `# Project` / `# Other` sections (0), Project toggles first in `# Record` (1), Activities containers in Record (0 in every phase), Lesson Quiz toggles (Phase 2/3: 1; Phase 1: 0), Review Quiz toggles in Review It (Phase 2/3: 1 with 3 questions, one per objective; Phase 1: 0), Lesson Game toggles last in Record (1), Lesson Game review questions (Phase 1: 8 — 4 True / False then 4 Multiple Choice, at least two per objective, each with its own Answer and Explanation lines; Phase 2/3: 0), Assignment toggles (Lesson 4 or 8: 1; otherwise 0; Submit: file, text, video, link; no File Types field)
  - 4: items per question type vs. the phase table (Phase 2 = 10: 2 T/F, 3 MC, 3 Matching, 2 Sequencing; Phase 3 = 16: 4 of each; zero Fill in the Blank). Phase 1 has no quiz — if asked to audit Step 4 for a Phase 1 lesson, report that Step 4 is skipped
5. Quote the exact failing text and give its location (segment, module and category, or question number).
6. For checklist items that need professional judgment (for example the lateral test, doctrinal care, or distractor plausibility), report clear violations as failures. Report borderline cases under **ID judgment**, not as failures.

## Edge cases

- **Step 4 after ID selection:** the phase counts apply only to the generated bank. If the ID has already pruned the bank, do not fail it on count.
- **Step 3.1 count shortfall:** still a failure. Note whether the missing option appears to be a deliberate "do not force the count" omission so the ID can decide.
- **Existing instructor-authored content** (for example a filled-in Look For): do not fail it for not being blank.
- **Phase 1 Review It:** no Review Quiz and no quiz prep block is expected. Never report it as a failure.
- **Phase 2/3 Review Quiz:** not required in Steps 3.1 or 3.2 — Step 5 builds it. Its absence fails only a Step 5 audit.
- **Online accommodations:** every Step 3.1 Activity option and every Teacher ACTIVITY version must end with an `Online Accommodations:` field; a Student version must not have one. Online or Zoom text inside Instructions or Teacher Notes, or an unlabeled italic accommodation line, is a failure.
- **Quiz Explanation format:** every quiz question (Lesson Quiz, Review Quiz, and Phase 1 Lesson Game review questions) has its own `Explanation:` line directly after its `Answer:` line, per the Lesson template. An explanation appended to the Answer line after an em dash is a failure.
- **Step 1.2 link placeholders:** a `[URL PLACEHOLDER — ID to supply]` is allowed in the draft when it is listed in the source-verification report. List every placeholder under **ID judgment** so the ID replaces it before approval. An unlisted placeholder or a guessed URL is a failure.
- **Step 2 conflicts:** an item flagged under Unresolved Production Questions is not a failure; a conflict that was silently reconciled is.
- **Re-audit:** run the full checklist again, not only the previously failed items.

## Output format

Reply in chat only:

```javascript
Audit — Step [#] — [Lesson identity]
Result: PASS | FAIL ([n] failures)

Counts
- [Item]: [actual] / [required]

Failures
1. [Checklist item] — [Location]
   Found: "[exact text or what is missing]"
   Fix: [one precise instruction, e.g., "Add a third gospel-principle option with its own Faith Connection and bridge statement."]

ID judgment (not failures)
- [Borderline item and why]

Next step: [PASS → "Ready for ID review." | FAIL → "Ask Agent [#] to fix only failures 1–[n], then re-run step-audit."]
```

Omit the Failures or ID judgment section when empty. Write each Fix so it can be pasted directly to the step's Skill.
