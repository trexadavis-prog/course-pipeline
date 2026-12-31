<!-- GENERATED -- DO NOT HAND-EDIT
source_page:   5f53efdb-2250-4252-bbd4-06b455f9b42b
source_title:  'ID Guide — New Step 0–5 Course Development Workflow'
blocks:        381
fingerprint:   0bfabc89f117b81b88110a44cff636fd6915a57d890598132e0f908037b73a4e
last_edited:   2026-12-17T20:37:35.534Z
snapshot:      sources/spec-snapshot/pages/5f53efdb-2250-4252-bbd4-06b455f9b42b.json
generated_by:  migration/build_specs.py from migration/spec_plan.yaml

To change this file: edit the Notion page, re-run the snapshot,
then re-run the build. Editing it here is lost on the next build
and silently diverges the spec from its source.
-->

> 🧭 **Purpose:** This guide explains the new Example Academy course- and lesson-development workflow for Instructional Designers. It shows what each step owns, what the AI generates, what the ID reviews, and how approved work moves forward without downstream drift.

> 📌 **Single source of truth for IDs.** Workflow rule changes are made here first. The [Course Development — Step-by-Step Quick Guide](https://app.notion.com/p/2536ba6c5a0d839c9e5c813bdeec6cad) and [Example Academy Course Development Workflow Summary](https://app.notion.com/p/3d8741ff8ff043d99043097f25ff80f6) only point back to this guide. Lesson structure follows the [Lesson template (final LMS import)](https://app.notion.com/p/3b56ba6c5a0d811ea0ede74e8d3eb408), and each step's instruction page controls what its Skill generates. If any of these disagree with this guide, flag it to a pass-off authority.

## The workflow at a glance

The new workflow has six numbered steps, with a built-in automated audit (run by each step's Skill) and an ID review gate after every lesson-level step, and a Unit Gate after each unit:

> ➡️ **Step 0** Course Map → **Step 1.1** Research Script & Gospel/Bridge Options (auto-audit) → **ID review** → **Step 1.2** Reason & Relate (auto-audit) → **ID review** → **Step 2** Production (auto-audit) → **ID review** → [**Step 3.1** & **Step 3.2** Check It, Apply It & Materials / **Step 4** Assessment Questions (can run concurrently after Step 2)] → **Step 5** LMS Assembly (auto-audit, runs once both Step 3.2 and Step 4 are approved and videos are available) → **Template check** → **Unit Gate** (after all 8 lessons in the unit) → **LMS import**

The governing principle is simple:

> Each generation step uses only approved upstream content. The AI does not make a downstream decision before the ID has reviewed the decision that controls it.

This prevents common problems such as Apply It assignments being built around a script that later changes, assessment questions testing rejected content, or materials lists including options the ID did not select.

## Final lesson structure (LMS)

> 🧱 Every finished Lesson Plan has a Header Zone followed by these unnumbered Heading 1 sections, in this order, each holding only toggle modules (**four sections in every phase**):

> 1. `# Introduction` — Learning Objectives toggle (`Learning Objectives:` numbered 1, 2, 3, then `Faith Connection:`) → Materials toggle (`Instructions:`, `Apply It Supplies:` as one bullet per item, and `Printables:` with at most one printable)
> 2. `# Research` — Learn It → Check It → Learn It → Apply It → Learn It → Review It
> 3. `# Reason & Relate` — Bridge → Learn It → Apply It → Learn It
> 4. `# Record` — Phase 1: Project → Assignment (Lesson 4/8 only) → Lesson Game, with **no Lesson Quiz**. Phase 2/3: Project → Assignment (Lesson 4/8 only) → Lesson Quiz → Lesson Game. The Lesson Quiz is only in Phase 2 and Phase 3 lessons

> No other sections (no `# Preparation`, `# Project`, or `# Other`; the Project toggle lives inside Record in every phase, and the Lesson Game is the last module in Record). Exact template: [Lesson template (final LMS import)](https://app.notion.com/p/3b56ba6c5a0d811ea0ede74e8d3eb408). Step 5 skeleton: [Step 5 — Lesson Assembly & Record Generation Instructions (All Phases)](https://app.notion.com/p/342079d8d24f4e0cb6a41c06b461f3d5) §3.

## Legend of authority

| Level | Who | Authority |
| --- | --- | --- |
| **Pass-off authority** | Peter, Kylee, Lexi, Trex | Can pass off (final sign-off on) ID work at any step |
| **ID** | Instructional Designers | Reviews, edits, picks, and approves each step's draft before it goes to pass-off |
| **Audit** | Step-audit Skill | Runs automatically at the end of each step Skill. Checks counts, order, and formatting only. A PASS is not an approval |
| **AI** | Step Skills | Writes drafts only. Cannot approve or pass off work |
| **Production team** | Filming crew | Films approved Scripts and Props. Cannot change lesson content |

## What IDs are responsible for

Instructional Designers remain the owners of curriculum quality and approval. The AI accelerates generation, extraction, formatting, and consistency checks; it does not replace ID judgment.

At each review gate, the ID should:

- Confirm academic accuracy and objective alignment
- Edit language or structure where needed
- Approve only the content that should move downstream
- Remove rejected alternatives rather than leaving selections ambiguous
- Resolve any flagged factual, sourcing, quantity, or formatting issue
- Confirm the lesson is ready before initiating the next step

Do not run multiple dependent steps at once. Finish the current review gate first. Working in batches is fine (see Working rhythm below): each lesson still finishes its own gate before its next step runs.

## How each step runs

Every generation step follows the same generator → audit → review loop:

1. **Confirm the input.** The lesson page contains only approved upstream content. Discarded options and unapproved drafts are removed.
2. **Run the step.** Invoke the step's Skill (for example, the Apply It Options Skill for Step 3.1). The Skill loads that step's instruction page and produces the first draft.
3. **Built-in audit (automatic).** For Steps 1.1, 1.2, 2, 3.1, 3.2, 4, and 5, the Skill runs Step Audit Skill on its own draft as its last action — there is no separate audit step. It checks the draft against that step's instruction-page checklist, fixes the failures it owns, re-audits (up to two rounds), and posts the result in chat.
  - **PASS:** proceed to ID review.
  - **Open failures:** the Skill lists what it could not fix. Resolve them, or give the Skill a specific fix, before reviewing.
  - **Manual re-audit:** after you edit a draft, you can still ask for step-audit on that step.
4. **Complete the ID review gate.** Edit, select, strip discarded alternatives, and approve before starting the next step.

> 🤖 The automated audit checks counts, order, schema, and formatting. It does not replace ID judgment on academic accuracy, doctrine, or pedagogy.

### Two habits that save time

- **Check the audit result first.** The Skill posts it in chat at the end of every run. Don't start reviewing until it shows PASS or you've resolved the open failures.
- **Give specific feedback instead of re-running.** If something is wrong, don't re-run the whole step. Tell the agent exactly what failed and what to do — for example, "You generated 2 gospel-principle options instead of 3. Add a third." This fixes the error without regenerating content you've already reviewed.

### Working rhythm — batches of 4 lessons

- **Batch the unit.** Work 4 lessons at a time (Lessons 1–4, then 5–8). Run one step for all 4 lessons, review each, then move the batch to the next step.
- **Gates don't change.** Every lesson still gets its own audit and ID review at every step. Batching changes the order of work, not the gates.
- **Don't wait on filming.** Once Step 2 is approved for the batch, send it to filming and start Step 3.1 right away. Steps 3.1, 3.2, and 4 use the approved Scripts page, not the videos.
- **Only Step 5 waits.** Step 5 needs the final video links, so it runs after filming.
- **Filming changes a script?** If it changes after Step 3 or 4 is done, ask the agent to sync the scripts. It flags any approved content the change affects.
- **Keep the pipeline full.** While batch 1 is filming, start Step 1.1 for batch 2.

### Pre-flight checklist before advancing

1. **Gate sequence:** The current review gate is complete before the next step runs. Never run dependent steps in parallel.
2. **Context isolation:** The lesson page contains only approved content from the previous step.
3. **Selection ambiguity:** Discarded options, such as rejected gospel principles or unselected Apply It items, are removed from the text passed downstream.
4. **Link usability:** All media and resource links are plain-text URLs.
5. **Audit result:** The Skill's built-in audit reported PASS in chat (or every open failure was resolved) before each ID review and before final LMS packaging.
6. **Script sync:** The Apply It Options Skill and the Lesson Quiz Skill sync the Learn It scripts automatically and report the result in chat. Before reviewing, confirm the report shows no unresolved mismatch.
7. **Learn It merge:** Before Step 3.1 options are generated, every four-video lesson has exactly three Learn It toggles.
8. **Template check:** Before LMS import, the assembled Lesson Plan has been checked against the [Lesson template (final LMS import)](https://app.notion.com/p/3b56ba6c5a0d811ea0ede74e8d3eb408), the Step 5 §3 exact skeleton, and the [LMS Notion Lesson Structure & Import Standard (v1)](https://app.notion.com/p/d74f0ca4ebd24da4ad1531932060055e).

---

## Step 0 — Course Map Development

### Purpose

Step 0 turns a rough course framework into a detailed academic course map before individual lesson scripts are developed.

### Peter or Kylee provides

Peter or Kylee creates a high-level course framework in a Microsoft Word document, typically similar to a table of contents, and gives it to the ID:

- Subject
- Course title
- Course description
- Four unit titles
- Eight lesson titles per unit

### AI generates

A complete course map organized through the Know–Do–Become learning framework, including:

- Course overview, anchoring question, and big ideas
- Course-level Know, Do, and Become outcomes
- Four developed unit overviews with essential questions
- Unit-level Know, Do, and Become outcomes
- Detailed academic direction for all 32 lessons
- Lesson-level learning objectives and core content
- Essential vocabulary: only the terms needed for each lesson's core ideas, sequenced so prerequisites come first
- Core assessment targets
- Suggested learning applications and resources where appropriate
- Pacing and assessment structure
- Cross-curricular connections where appropriate

Step 0 does not write lesson scripts; it sets only the governing academic framework.

### ID responsibility

Review the completed course map for academic accuracy, standards and course alignment, developmental appropriateness, scope, sequence, pacing, vocabulary, learning objectives, assessment targets, and coherence across units and lessons. Revise and approve the course map before lesson-level development begins.

### Ready to advance when

The full course map is academically sound, coherent across all four units and 32 lessons, appropriately sequenced, and approved as the governing academic framework for lesson development.

### Instructions

[Step 0 — Course Map Generation Instructions (All Phases)](https://app.notion.com/p/8aa909ed45fa4d50ab474328ae6e312e)

---

## Step 1 — Research Script and Reason & Relate

Step 1 has two substeps because the bridge and Reason & Relate content should be based on an approved Research script—not on an early outline.

## Step 1.1 — Research Script, Gospel Principle & Bridge Options

### Purpose

Step 1.1 turns the approved Step 0 course map and lesson-level academic direction into the complete Research Learn It script. It then identifies natural places where the live teacher can pause the recorded lesson and recommends three gospel principles that correlate naturally with specific academic truths taught in the script through careful likening, metaphor, or analogy. Each recommendation includes a Faith Connection and matching bridge statement.

### AI generates

- Learning Objectives toggle in the `# Introduction` section, with a bold `Learning Objectives:` field of exactly three detailed, standards-aligned learning objectives numbered 1, 2, 3 (models: Minerals for science, P1_U2_L1 for humanities), each taught thoroughly in the script, and a `Faith Connection` that shares a key noun or verb with one objective
- Complete phase-appropriate Research script
- Teleprompter-aware script formatting: one spoken thought per line with a blank line between lines, stage directions kept separate from spoken text, and an italic prop-prep line at the start of each segment
- Prop and production directions embedded where needed
- Exactly two or three proposed natural breaks
- Exactly three unranked gospel-principle recommendations
- One concise Faith Connection and a matching one-sentence bridge statement for each principle
- Break and vocabulary-availability manifest

Two approved breaks produce three recorded Research segments. Three approved breaks produce four.

### Automated audit

The Research Script Skill runs the Step Audit Skill on its draft automatically and fixes what it can before handing off. It checks the Step 1.1 validation checklist. Key checks include:

- Exactly three unranked gospel-principle recommendations
- A Faith Connection and one-sentence bridge statement for each
- Exactly two or three proposed breaks
- Teleprompter spacing, with an italic prop-prep line in every segment
- A `# Introduction` section with exactly three standards-aligned learning objectives and an organic noun/verb link to the Faith Connection

Resolve any open failure the Skill reports before review.

### ID review gate

The ID must:

1. Review and edit the complete Research script.
2. Confirm or move the proposed break locations.
3. Select, combine, or rewrite one gospel principle, Faith Connection, and matching bridge statement.
4. Remove ambiguity about the final script, breaks, gospel principle, and bridge.

### Ready to advance when

The script is final, the break count and locations are approved, and one gospel principle, Faith Connection, and bridge statement are final.

### Instructions

[Step 1.1 — Script, Gospel Principle & Bridge Generation Instructions (All Phases)](https://app.notion.com/p/4f77bc9e06254b6b9b34440b40717ae6)

## Step 1.2 — Reason & Relate

### Purpose

Step 1.2 completes the Reason & Relate section using the approved Research script and the gospel principle, Faith Connection, and bridge statement selected or revised by the ID from the Step 1.1 options.

### AI generates

- Concise Bridge teacher guidance (2 sentences max)
- Curated and verified source set (3–6 sources, default 3, at most two of any one type; direct quotes only, no summaries or paraphrases; no full scripture chapters)
- Audience lines: Bridge and Sources are `Audience: Teacher` (teacher view only); Learn It and Media are `Audience: Student`; Prompts are `Audience: Teacher` in Phase 1 only — Phase 2/3 Prompts have no Audience line, so students see them too and get a second chance to reflect
- Video links as plain-text official download URLs (never hyperlinked text); any link that can't be verified appears as `[URL PLACEHOLDER — ID to supply]`
- One LMS-ready `Reason:` prompt (question first in own paragraph)
- One `Reflect:` prompt (question first in own paragraph)
- One recommended Teacher Reason & Relate script with media splits (Learn It → Media → Learn It)
- Source-verification manifest

Step 1.2 does not alter or regenerate the approved Research script.

The default source set is three sources: one Scripture, one authoritative quotation, and one Video/Image/Other source. The maximum is six sources, with at most two of any one type (for example, two Scriptures, two Quotes, and two Videos). Every source carries a direct official link (Church quotations link to churchofjesuschrist.org, and videos use plain text download links).

### Automated audit

The Reason & Relate Skill runs the Step Audit Skill on its draft automatically and fixes what it can before handing off. It checks the Step 1.2 validation checklist. Key checks include:

- 3–6 sources, at most two of any one type, direct quotes only, no full scripture chapters
- Every link opens the specific item, and video links are plain-text download URLs
- Every `[URL PLACEHOLDER — ID to supply]` is listed so the ID can replace it
- One question-first `Reason:` prompt and one question-first `Reflect:` prompt
- Media cues split into Learn It → Media → Learn It, and the script meets the phase word count

Resolve any open failure the Skill reports before review.

### ID review gate

The ID must verify:

- Faith connection and doctrinal appropriateness
- Source accuracy and usefulness (direct quotes, no summaries)
- Media links as plain text, with every `[URL PLACEHOLDER — ID to supply]` replaced
- Reason and Reflect prompts (question first)
- Recommended Teacher script with media splits

### Ready to advance when

The source set, prompts, and Teacher script are approved and all required links are usable.

### Instructions

[Step 1.2 — Reason & Relate Generation Instructions (All Phases)](https://app.notion.com/p/4a32a0fa8627448ca496051cccab5d40)

### Step 1 workflow hub

[Step 1 Generation Instructions — Research Scripts & Reason & Relate (All Phases)](https://app.notion.com/p/31cf8fda19dc41e1a2c05261826885d4)

---

## Step 2 — Production

### Purpose

Step 2 converts the approved Research and Reason & Relate content into production-ready deliverables. It runs immediately after Step 1 approval and does not create a Lesson Prep page.

### AI generates two lesson-level pages

1. **Production Props**
  - Deduplicated production inventory
  - Props and visual assets by recorded segment
  - Camera-ready specifications
  - Pre-filming Materials List and on-camera Printables descriptions on the Props page, derived only from approved recorded Research and Reason & Relate (not later Check It, Apply It, or Review It supplies, which Step 3.2 owns)
2. **Teleprompter Scripts**
  - Three or four Research segments based on approved breaks
  - Approved Teacher Reason & Relate script
  - Verbatim spoken content, stage directions, prop-prep lines, and media cues

### Automated audit

The Production Skill runs the Step Audit Skill on the Props and Scripts pages automatically and fixes what it can before handing off. It checks the Step 2 validation checklist. Key checks include:

- Three Research segments for two approved breaks, or four for three, plus the Reason & Relate segment
- Scripts match the approved Lesson Plan word for word, with teleprompter spacing and a prop-prep line in every segment
- Every prop traces to a recorded segment and appears on the Materials List
- No Check It, Apply It, Review It, or assessment content, and no empty Printables section

Resolve any open failure the Skill reports before review.

### ID responsibility

Verify that scripts are final and complete, props match recorded actions, segment boundaries are correct, specifications and links are usable, and no production conflict blocks downstream work.

### Ready to advance when

The Props and Scripts pages are accurate, complete, and approved for production.

### Instructions

[Step 2 — Production Generation Instructions (All Phases)](https://app.notion.com/p/580a6152373e4d98b4165c456fb44fa4)

---

## Script sync — Scripts page → Lesson Plan

> 🔁 **Once Step 2 is approved, the lesson's Scripts subitem is the source of truth for every recorded Learn It script.** Script edits made during production (for example, Jake's filming changes) are made on the Scripts subitem, never directly in the Lesson Plan. The Apply It Options Skill and the Lesson Quiz Skill copy the Lesson Plan's Learn It scripts from the current Scripts subitem automatically as their first action — never rewritten — and report the result in chat. IDs no longer run a separate sync step.

### When the sync runs

- Automatically at the start of the Apply It Options Skill (Check It, Apply It & Review It options)
- Automatically at the start of the Lesson Quiz Skill (assessment questions), even if no script changes are expected
- Manually (ask the agent to sync the scripts) only if the Scripts subitem changes after Step 3 or Step 4 work is done

### How the sync works

1. Load the lesson's current `Scripts_[Subj]_[Course]_P[#]_U[#]_L[#]` subitem.
2. Replace each Research Learn It script in the Lesson Plan with its matching Research Segment, verbatim. Three segments: Segment 1 → Learn It 1, Segment 2 → Learn It 2, Segment 3 → Learn It 3. Four segments: Segment 1 + Segment 2 → Learn It 1 (Segment 2 added word for word to the end of Segment 1), Segment 3 → Learn It 2, Segment 4 → Learn It 3.
3. Replace the Learn It portions of the Teacher Reason & Relate script with the matching text from the Scripts subitem's Reason & Relate segment, keeping the Lesson Plan's media splits.
4. Copy spoken lines, short stage directions, and media cues exactly. Do not copy Scripts-only lines such as page headers, segment headings, `(Props to prep for this segment: …)` lines, props-needed notes, prop demo titles, or immersive moment titles. The Learn It transcript holds only what the teacher says, so IDs can copy and paste it.
5. Keep the Lesson Plan's existing structure: section headings, break markers, Check It, Apply It, and Review It blocks, toggles, and teleprompter spacing.
6. Never rewrite, polish, shorten, fact-check, or regenerate the script during sync. Route script defects to the Scripts subitem owner and the ID.

### The Skill stops before generating and flags the ID when

- The Scripts subitem is missing, or its Research segment count does not match the approved breaks
- A script edit moves, removes, or splits a break boundary
- A script edit adds or removes props or printables (the Step 2 Props page may need updating)
- Apply It options or quiz questions already exist and rely on content that changed or was removed

### Ready to advance when

Every Learn It script in the Lesson Plan matches the current Scripts subitem word for word.

---

## Step 3 — Check It, Apply It & Review It

Step 3 builds the three live blocks around the Learn Its. Every item is written once so it works for a teacher with a class and for a student alone; only Activities get a Teacher and a Student version. Step 3 has two substeps so Activity pairs and the Materials toggle are built only from options the ID has selected.

> 🧱 **Lesson outline:** Introduction (Learning Objectives toggle: Learning Objectives → Faith Connection; Materials toggle) → Research (Learn It 1 → **Check It** → Learn It 2 → **Apply It** → Learn It 3 → **Review It**) → Reason & Relate → Record (with the Project toggle). Every lesson has exactly three Learn Its and two breaks.

## Step 3.1 — Check It, Apply It & Review It Options

### Purpose

Step 3.1 prepares the Lesson Plan and generates A/B option banks for all three blocks.

### AI generates

- **Learn It merge:** in lessons with four Learn It videos, Learn It 2's text is added word for word to the end of Learn It 1, leaving three Learn It toggles and two breaks
- **Old-format conversion:** Apply It (Teacher)/(Student) modules, old option banks, Share Prompts, Recommended lines, block-level Audience lines, a separate `# Preparation` section, a Printables toggle, or a toggle titled Materials (replaced by the single Materials toggle in `# Introduction`), a separate `# Project` section (moved into `# Record`), an `Academic Concept:` label, and an old one-sentence Academic Concept are converted to the new format (a `Learning Objectives:` field with three numbered objectives) in the same run — no stop for the ID
- The three numbered `Learning Objectives:` copied word for word, in order, from the Introduction into Review It's LEARNING OBJECTIVES block
- **Check It** (after Learn It 1): Faith Hook, Knowledge Check A/B, Notebook A/B
- **Apply It** (after Learn It 2): Faith Hook, Knowledge Check A/B, Discussion A/B, Activity A/B, Explore (4 ranked ideas), Look For (blank placeholder), Notebook A/B
- **Review It** (after Learn It 3): a VOCABULARY block listing the lesson's key terms from the Learn It scripts, plus — Phase 2/3: Activity A/B (an optional review activity; the Review Quiz is built after Step 4) · Phase 1: Activity A/B for each of the three objectives, each titled with the objective number and a keyword (e.g. 1 – Sediments) and interactive or movement-based where possible. No Quiz Preparation block in any phase
- Option count: Phase 2/3 = 19 (Check It 4 · Apply It 13 · Review It 2); Phase 1 = 23 (Check It 4 · Apply It 13 · Review It 6)

Format rules:

- Options are lettered A and B, ranked strongest first; Activity A and B use different canonical format labels (Competition, Bring Back, Handout, Experiment, Build; Phase 1 uses only Movement and Participation). Labels are working-only and removed in Step 3.2
- Every item passes the both-audience test: it works read aloud to a class or read alone by one student
- Knowledge Checks use `Review Question` and `Possible Answers`
- Explore is grouped in ONE nested **Explore** toggle. Each item uses one of three block types — `VIDEO` (a video), `EXPLORE LINK` (one article or webpage), or `EXPLORE` (two related links, with `Instructions 2:` and `Link 2:`) — and has a short `Block Title:` that shows without being cut off, `Instructions:`, and `Link:` (no `Image:` field)
- Every Activity includes an `Answer Key:` field whenever it has answers, and ends with its own `Online Accommodations:` field holding one actionable online accommodation. Anything written about online classes goes in that field — never in `Instructions` or `Teacher Notes`
- Look For is only `Prompt: [To be added by instructor]`
- Project shell: one Project toggle at the top of `# Record` (all phases) with the template's placeholder fields — `Title:`, `Instructions:` (link), `Instructions richtext:`, `Workbook:`, `Printable:`, and `Project Overview:` — for the ID to fill in
- No `Estimated Time` or `Age Calibration` fields

### Automated audit

The Apply It Options Skill runs the Step Audit Skill on its draft automatically and fixes what it can before handing off. Key checks include exactly three Learn Its, block and category order, the phase option count (19 or 23), Learning Objectives copied verbatim, the VOCABULARY block, Phase 1 Review It Activities aligned one per objective, the Explore format, and the blank Look For.

### ID selection gate

The ID must:

1. Review and edit every option.
2. Select the option(s) to keep in each category and the Explore ideas to keep (Phase 1: one Review It Activity per objective), and check the vocabulary list.
3. Condense each category to the selected content so the A/B option banks no longer remain on the page. When more than one option is kept in a category, give each its own title.

### Ready to advance when

Every category has an unambiguous, approved selection, and Phase 1 Review It has one Activity per objective.

### Instructions

[Step 3.1 — Check It, Apply It & Review It Options (All Phases)](https://app.notion.com/p/c62ab3b94fba43c1b18894061ef9b833) (loads [Step 3 — Check It, Apply It & Review It Core Format & Quality Spec (All Phases)](https://app.notion.com/p/b16b103822764bc8992bc9ba507935f0) for formats)

## Step 3.2 — Cleanup, Activity Pairs & Materials

### Purpose

Step 3.2 finalizes the ID's selections. The Step 3.1 A/B option banks are a Step 3.1 deliverable only and should already be gone — condensed to the selected content at the Step 3.1 gate. Their absence is the expected input for Step 3.2, never a blocker.

### AI generates

- Clean blocks: discarded options, option identifiers, and Activity format labels removed
- Explore left exactly as the ID selected it: any number of items (not necessarily four), each keeping its own block title as written — including titles other than EXPLORE, such as VIDEO — with nothing added, re-ranked, or renamed
- An Activity pair for every selected Activity: an `Audience: Teacher` version followed by an `Audience: Student` version, with the same title and academic goal, each with an `Answer Key:` field (whenever the activity has answers) and its own `Online Accommodations:` field
- Final Review It: the LEARNING OBJECTIVES block, the VOCABULARY block, and the selected Activity pairs (Phase 1: one per objective, titled with the number and a keyword). No Quiz Preparation block — the Phase 2/3 Review Quiz is built from the final Lesson Quiz after Step 4
- The Materials toggle inside `# Introduction`, directly after the Learning Objectives toggle (there is no separate Materials or Printables toggle, and no `# Preparation` section):
  - `Instructions:` the template's standard Apply It Supplies line
  - `Apply It Supplies:` every non-printable item needed for the final Check It, Apply It, and Review It — one bullet per item (split an activity's supplies into separate bullets), deduplicated, with the activity it's for named after an em dash and `(Teacher)`/`(Student)` marks for items only one Activity version needs. Never filming props, Reason & Relate items, discarded options, or blank Look For placeholders
  - `Printables:` only when final content needs one — at most one printable per lesson, with a one-sentence description and the activity that uses it. An activity's answer key stays in that Activity's `Answer Key:` field

### Automated audit

The Apply It Cleanup Skill runs the Step Audit Skill on its output automatically and fixes what it can before handing off. It confirms cleanup, Activity pairs, the Review It structure, matching Learning Objectives, and a Materials toggle that excludes Step 2 filming props and discarded options and has no more than one printable.

### ID review gate

Confirm that:

- Only selected content remains, with all labels stripped
- Every Activity pair keeps the same title and academic goal in both versions, includes its Answer Key when the activity has answers, and keeps online accommodations in its own Online Accommodations field
- Review It has the LEARNING OBJECTIVES and VOCABULARY blocks, and Phase 1 has one Activity per objective (no Quiz Preparation block in any phase)
- Review It's Learning Objectives match the Introduction's numbered `Learning Objectives:` word for word
- The Materials toggle's Apply It Supplies are accurate, complete, one per bullet, and exclude filming props and discarded options
- Printables (if any) sit inside the Materials toggle — no more than one, with a one-sentence description

### Instructions

[Step 3.2 — Cleanup, Activity Pairs & Preparation (All Phases)](https://app.notion.com/p/269e1225f82b465d9afdc37b60f9bc0b) (loads [Step 3 — Check It, Apply It & Review It Core Format & Quality Spec (All Phases)](https://app.notion.com/p/b16b103822764bc8992bc9ba507935f0) for formats)

---

## Step 4 — Assessment Questions

### Purpose

Step 4 generates the lesson-level assessment bank once the Research script is approved (after Step 2). Step 4 runs independently of Step 3 (Check It, Apply It, and Review It) because quizzes assess only Learn It content. Every quiz question must focus on the lesson's three learning objectives and assess only content thoroughly taught in the Learn It videos.

> 🎯 **All quiz questions must be focused on the three learning objectives.** Each question maps to one of the lesson's three learning objectives and tests only content thoroughly taught in the Learn It videos.

### Source boundary

Assessment questions must map to one of the three learning objectives and may use only the current lesson's approved Research Learn It content thoroughly taught in the Learn It videos. They must not assess:

- Reason & Relate (no R&R questions in T/F or MC)
- Check It, Apply It, or Review It-only information
- Previous lessons or units
- Spiral Lesson or Spiral Unit content

### AI generates by phase

Phase 1 no longer has a lesson quiz — Step 4 is skipped for Phase 1. There are no Fill in the Blank questions in any phase.

| Phase | True/False | Multiple Choice | Matching | Sequencing | Quiz bank | Questions per quiz attempt |
| --- | --- | --- | --- | --- | --- | --- |
| Phase 1 | — | — | — | — | None — no quiz | — |
| Phase 2 | 2 | 3 | 3 | 2 | 10 | 5 |
| Phase 3 | 4 | 4 | 4 | 4 | 16 | 8 |

Questions are drawn from True/False, Multiple Choice, Matching, and Sequencing only, and every question must tie back to one of the three learning objectives. At least 1 of the 3 Phase 2 Multiple Choice questions and at least 2 of the 4 Phase 3 Multiple Choice questions are scenario-based.

Format & Quality Rules:

- **Learning-objective focus:** Every question maps to one of the lesson's three learning objectives and tests content thoroughly taught in the Learn It videos.
- **Multiple Choice:** Options must be balanced in length so the correct answer is not significantly longer than distractors.
- **Matching:** Align prompts and choices directly for LMS import compatibility.
- **Sequencing:** Displayed bullet choices must be scrambled for LMS upload.
- **Explanations:** Every question requires an Explanation that reteaches the concept. No wordy restatements of the answer, and no generic validation formulas ("the lesson supports this statement", "the evidence points to this conclusion").

### Automated audit

The Lesson Quiz Skill runs the Step Audit Skill on its bank automatically and fixes what it can before handing off. It checks the Step 4 pre-delivery self-check. Key checks include:

- Quiz-bank count matches the phase quota (Phase 2 = 10, Phase 3 = 16; Phase 1 has no quiz)
- Zero Fill in the Blank questions
- Every question maps to one of the three learning objectives and comes from current-lesson Research Learn It content thoroughly taught in the Learn It videos, with zero Reason & Relate, Apply It, or Spiral questions
- Multiple Choice option lengths are balanced across a–d
- Every Explanation reteaches the concept without tautological formulas

### ID selection gate

The ID must:

- Review accuracy, reading level, distractors, and source fidelity
- Confirm every question focuses on one of the three learning objectives and content thoroughly taught in the Learn It videos
- Confirm Explanations reteach the concept without tautological phrasing
- Confirm Multiple Choice options are balanced in length
- Select and edit the final quiz questions
- Confirm each of the three learning objectives has at least one clearly targeted question

> 🔔 **Reminder:** Step 5 builds the Review Quiz inside Review It (Phase 2/3) by copying three final quiz questions word for word — one per learning objective — with the template's Review Quiz settings. Before closing Step 4, make sure every objective has a question to copy.

### Instructions

[Step 4 — Assessment Generation Instructions — All Phases (Master Review, Sep 2026)](https://app.notion.com/p/4eef2337bed94e91b300b147e65c249f)

---

## Step 5 — Lesson Assembly & Record

### Purpose

Step 5 runs after Step 4 approval. It inserts final production video links, puts the Lesson Plan into the LMS section structure, and builds the phase-specific modules inside `# Record`. It preserves Step 2's filming prep on the Props page and Step 3.2's Materials toggle in `# Introduction` without regenerating, merging, or supplementing them. No step creates a separate Lesson Prep page.

### Structure & Modules

- **Sections only:** Header Zone, then `# Introduction` → `# Research` → `# Reason & Relate` → `# Record`, each an unnumbered Heading 1 holding only toggle modules. Step 5 renames legacy headings and moves approved toggles without editing them.
- **Header Zone:** lesson-title Heading 1 → Course → Course Slug → Unit → Lesson → Lesson Slug → Subtitle → Lesson Description → optional banner image. Step 5 never invents slugs.
- **# Introduction:** Learning Objectives toggle (`Learning Objectives:` numbered 1, 2, 3, then Faith Connection) → Materials toggle (Instructions, Apply It Supplies, and at most one Printable, as approved in Step 3.2). Never relabel `Learning Objectives:` to `Academic Concept:`, and never create a separate Materials or Printables toggle or a `# Preparation` section.
- **# Research:** Learn It → Check It → Learn It → Apply It → Learn It → Review It. Step 5 removes every working-only ⏸️ BREAK callout before LMS import. Learn It transcripts hold only what the teacher says — no props-needed notes, prop demo titles, or immersive moment titles. Review It: Phase 2/3 holds LEARNING OBJECTIVES, VOCABULARY, and the Review Quiz, which Step 5 builds from three approved Lesson Quiz questions, one per objective (plus any optional Activity); **Phase 1 holds LEARNING OBJECTIVES, one Activity per objective, and VOCABULARY, with no Review Quiz or Quiz Preparation block** because Phase 1 has no quiz. A missing quiz prep block in a Phase 1 lesson is expected: never flag it as an error or add one.
- **# Reason & Relate:** Bridge (`Audience: Teacher`) → Sources (`Audience: Teacher`) → Learn It → Media → Learn It (each `Audience: Student`) → Prompts (`Audience: Teacher` in Phase 1 only; no Audience line in Phase 2/3). Sources holds 3–6 sources, at most two of any one type. Split at the script's pause-for-media cue; if there is none, delete Media and use a single Learn It.
- **# Record:**
  - Phase 1: Project → Assignment only in Lesson 4/8 → Lesson Game (no Lesson Quiz — Phase 1 has no quiz)
  - Phase 2/3: Project → Assignment only in Lesson 4/8 → Lesson Quiz → Lesson Game
  - **Project (all phases):** one Project toggle, first in Record, with `Title:`, `Instructions:` (link), `Instructions richtext:`, `Workbook:`, `Printable:`, and `Project Overview:`. Never a separate `# Project` section.
  - **Assignment (Lesson 4/8 only):** Set `Submit: file, text, video, link`; omit File Types. See Step 5 §6 for the remaining fields.
  - **Lesson Quiz (Phase 2/3 only):** Contains the complete approved Step 4 bank, whatever its final count, with each Answer and Explanation formatted as in the template. Settings lines, in order: `Title: [subject abbrev] P# U# L# [lesson name (abbreviated to one or two words if longer)]`, `Blueprint: Lesson Quiz - Phase [#]`, `Status: draft`, `Fresh questions: yes`, `Max Attempts: 3`. Quizzes import as drafts — publish each one after reviewing it in the LMS.
  - **Lesson Game:** exactly one generic game, the last module in Record. Fixed fields: `Title: [subject abbrev] P# U# L# [lesson name (abbreviated to one or two words if longer)] — Game`, `Blueprint: Lesson Game - Phase [#]`, `Status: published`, `Multiplayer: yes`. No coach-specific variants.
- There is no `# Other` section.

### Instructions

[Step 5 — Lesson Assembly & Record Generation Instructions (All Phases)](https://app.notion.com/p/342079d8d24f4e0cb6a41c06b461f3d5)

---

## Template check — Lesson Plan → Step 5 skeleton & LMS Standard

> 📐 **After Step 5 and before LMS import, check the assembled Lesson Plan against the exact skeleton in** [Step 5 — Lesson Assembly & Record Generation Instructions (All Phases)](https://app.notion.com/p/342079d8d24f4e0cb6a41c06b461f3d5) **§3 and the** [LMS Notion Lesson Structure & Import Standard (v1)](https://app.notion.com/p/d74f0ca4ebd24da4ad1531932060055e)**.** The [Lesson template (final LMS import)](https://app.notion.com/p/3b56ba6c5a0d811ea0ede74e8d3eb408) and the Step 5 skeleton are the reference for structure and order, the Standard is the reference for section, module, block, and field names and line syntax, and the [Step 3 — Check It, Apply It & Review It Core Format & Quality Spec (All Phases)](https://app.notion.com/p/b16b103822764bc8992bc9ba507935f0) governs Check It, Apply It, and Review It formats; the [Lesson Import Guide (as of 10/22/26)](https://app.notion.com/p/a066ba6c5a0d82f8b6c4816fc44c370a) explains how the importer reads them. If these sources and this guide disagree, do not guess — flag the difference to a pass-off authority.

### What to check

1. **Header zone:** The lesson-title Heading 1 is followed by Course, Course Slug, Unit #, Lesson #, Lesson Slug, Subtitle, and Lesson Description. Working notes sit above the lesson-title Heading 1, never inside a section. `# Introduction` holds the Learning Objectives toggle (numbered objectives) and the Materials toggle (one supply per bullet, at most one printable) — no separate Materials or Printables toggle.
2. **Sections, modules, blocks, fields:** Every Heading 1, toggle name, ALL-CAPS block line, and `Label:` matches a name (or alias) listed in the LMS Standard. Any field not on that list is flagged, not invented.
3. **One line per block:** Every block name and field is its own text block (Enter, not Shift+Enter).
4. **No stray labels:** No line inside a field starts like a label or ends in a colon. Online accommodations sit only in each Activity's `Online Accommodations:` field, never inside `Instructions`. No option identifiers (`Option A/B`) or Activity format labels (`(Competition)`, etc.) remain — Step 3.2 strips them.
5. **No loose notes in toggles:** Every line inside a toggle is an ALL-CAPS block name, a `Label: value` field, or content under a field.
6. **Research order:** Learn It → Check It → Learn It → Apply It → Learn It → Review It, with Review It opening on a LEARNING OBJECTIVES block that matches the Introduction word for word. It is followed by VOCABULARY and then the Review Quiz (Phase 2/3) or one Activity per objective (Phase 1). Phase 1 Review It has no Review Quiz or Quiz Preparation block — do not flag its absence. Learn It transcripts hold only what the teacher says.
7. **Activities and Explore:** Each ACTIVITY appears as an `Audience: Teacher` version then an `Audience: Student` version with the same Title, each with its Answer Key when the activity has answers; Explore items sit in one nested Explore toggle, each a VIDEO, EXPLORE LINK, or EXPLORE block with its own short `Block Title:`, `Instructions:`, and `Link:`, with no `Image:` field.
8. **Pictures:** Each image sits directly under its `Images:`, `Image Key:`, or `Image:` label with nothing else under that label.
9. **Record, Project, and quiz:** Record modules are in template order and phase-correct (Project first in Record in every phase, no `# Project` section, no Lesson Quiz in Phase 1); the Lesson Quiz has its Title, Blueprint, Status, Fresh questions, and Max Attempts settings first, a `### Research` band heading, one Heading 3 per question type, numbered questions with Answer and Explanation, and no Fill in the Blank.
10. **Placeholders and dividers:** No `[square-bracket]` placeholders remain unless intentionally left blank for the platform, and there are no dividers or extra headings inside the lesson.

### ID responsibility

Run the check (or ask an agent to compare the page against the Step 5 skeleton and LMS Standard and list differences), fix every difference, then read the page in the LMS importer and review the preview before approving the import.

### Ready to advance when

The Lesson Plan matches the Step 5 skeleton and LMS Standard, any source/guide conflicts have been flagged, and the importer preview shows green with no unplaced content. The lesson then waits for its Unit Gate before import.

ID notes: 

---

## Unit Gate — after each unit's 8 lessons

### Purpose

The Unit Gate catches problems that only show up across a whole unit — repeated hooks, activities, props, links, quotes, and phrases, plus broken or age-mismatched links — before any of the unit's lessons are imported.

### When

After all eight lessons in the unit have passed the Template check. Lessons are imported only after their unit passes.

### Steps

1. **Repetition audit.** Run the Repetition Audit Skill on the unit. It fixes minor repeats and flags major ones; the ID decides each major repeat.
2. **Link and reading-level check.** Check every linked resource in the unit, following the unit-by-unit process in [Pre-Edit Course Check](https://app.notion.com/p/b038e0eb79644511b0ab54acba235e09). Every link must be working (not paywalled or login-gated), direct (the specific page, not a homepage), and age appropriate in reading level and content. Log each issue, fix or replace it, then re-run the check.
3. **Pass-off.** A pass-off authority signs off the unit.
4. **LMS import.** Import the unit's eight lessons. Quizzes import as drafts — publish each one after reviewing it in the LMS.

### Ready to advance when

Every major repeat has an ID decision, every link in the unit is verified, and a pass-off authority has signed off.

---

## Definition of a completed lesson

A lesson is complete under this workflow when:

- Identity and academic scope are approved
- The Introduction's `Learning Objectives:` field has three detailed, standards-aligned learning objectives numbered 1, 2, 3, copied word for word into Review It
- Research script and natural breaks are approved
- One gospel principle, Faith Connection, bridge, and complete Reason & Relate section (with plain text video links, question-first prompts, and media splits) are approved
- Check It, Apply It, and Review It selections are approved and cleaned, with Teacher/Student Activity pairs (each with an Answer Key when needed and an Online Accommodations field), nested Explore without images, blank instructor Look For placeholders, a Review It VOCABULARY block (plus one Activity per objective in Phase 1), and a complete Materials toggle with at most one printable
- Phase 2/3: final assessment questions (balanced MC lengths, aligned matching, concept-reteaching Explanations) are selected and edited, and Review It's Review Quiz holds three of them, one per objective (Phase 1 has no quiz)
- Production props and teleprompter scripts are verified in Step 2
- Lesson Plan Learn It scripts match the current Scripts subitem verbatim, with exactly three Learn Its (synced before Steps 3.1 and 4)
- The page has the Header Zone and the sections Introduction (Learning Objectives and Materials toggles), Research, Reason & Relate, and Record, each holding only toggle modules
- Phase-appropriate Record modules are complete (Project toggle in every phase, Lesson Quiz with the template's settings for Phase 2/3 only, and one generic Lesson Game with Multiplayer: yes)
- Built-in audits for Steps 1.1, 1.2, 2, 3.1, 3.2, 4, and 5 reported PASS before each ID review
- The assembled Lesson Plan has passed the Template check against the Step 5 skeleton and LMS Standard
- The lesson's unit has passed the Unit Gate, and the ID has imported the lesson to the LMS

<!-- child_page: Example Academy Course Development Workflow Summary (id 3d8741ff-8ff0-43d9-9043-097f25ff80f6) -->
