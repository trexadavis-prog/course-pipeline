<!-- GENERATED -- DO NOT HAND-EDIT
source_page:   342079d8-d24f-4e0c-b6a4-1c06b461f3d5
source_title:  'Step 5 — Lesson Assembly & Record Generation Instructions (All Phases)'
blocks:        250
fingerprint:   c9adfd80ff1767d41ab859b1b43839a511b31ee1c17a949636f022c4c016156d
last_edited:   2026-12-17T20:35:10.737Z
snapshot:      sources/spec-snapshot/pages/342079d8-d24f-4e0c-b6a4-1c06b461f3d5.json
generated_by:  migration/build_specs.py from migration/spec_plan.yaml

To change this file: edit the Notion page, re-run the snapshot,
then re-run the build. Editing it here is lost on the next build
and silently diverges the spec from its source.
-->

> 🗂️ This is the single authoritative instruction set for **Step 5 — Lesson Assembly & Record**. In the automated development pipeline, Step 5 executes as part of the initial full-draft generation pass to assemble the complete LMS structure, Header Zone, and Record modules prior to LMS Dev Team and ID review. Phase 1 has no Lesson Quiz. Step 5 inserts final production video links, puts the whole Lesson Plan into the **LMS section structure** (§3) defined by [LMS Notion Lesson Structure & Import Standard (v1)](https://app.notion.com/p/d74f0ca4ebd24da4ad1531932060055e), following [Lesson template (final LMS import)](https://app.notion.com/p/3b56ba6c5a0d811ea0ede74e8d3eb408), builds the phase-appropriate modules inside `# Record`, and, for Phase 2/3, builds the Review Quiz in Review It from the approved Lesson Quiz. It generates no preparation lists or separate Lesson Prep page. [Step 2 — Production Generation Instructions (All Phases)](https://app.notion.com/p/580a6152373e4d98b4165c456fb44fa4) owns filming preparation on the Props page; [Step 3.2 — Cleanup, Activity Pairs & Preparation (All Phases)](https://app.notion.com/p/269e1225f82b465d9afdc37b60f9bc0b) owns the Materials toggle inside `# Introduction`, covering the final Check It, Apply It, and Review It.

## 0. Purpose and ownership

Step 5 is the final assembly step. It owns:

1. Inserting the approved production video links into the lesson's Learn It fields
2. Putting the Lesson Plan into the exact LMS section structure in §3 — Header Zone, `# Introduction` (Learning Objectives and Materials toggles), `# Research`, `# Reason & Relate`, and `# Record` — by renaming headings and moving approved toggles, never by editing their content
3. Removing working-only content (break callouts, working notes, structure checks, and non-spoken lines left in transcripts) before LMS import
4. One Project module, the first module in `# Record` in every phase
5. One Assignment module for Lesson 4 or Lesson 8 only, in `# Record`
6. One Lesson Quiz module in `# Record` for Phase 2/3 only; Phase 1 has no Lesson Quiz
7. One generic Lesson Game module, the last module in `# Record`; in Phase 1 only, it also holds eight simple review questions (4 True / False, 4 Multiple Choice) below its fixed fields (§4)
8. One Review Quiz toggle at the end of Review It, Phase 2/3 only, copied from the approved Lesson Quiz (§4)

Step 2 owns the pre-filming Materials List and on-camera Printables descriptions on the Props page, derived only from approved recorded Research and Reason & Relate. Step 3.2 separately owns the Materials toggle inside `# Introduction` (Instructions, Apply It Supplies, and at most one Printable), covering only final Check It, Apply It, and Review It content. Step 5 preserves these approved outputs without regenerating, duplicating, merging, or supplementing them. No step creates a separate Lesson Prep page.

Step 5 does not:

- Generate or revise Research, Reason & Relate, Check It, Apply It, or Review It content, including Learning Objectives and Vocabulary — the only exception is building the Phase 2/3 Review Quiz from the approved Lesson Quiz (§4)
- Generate, revise, select, or remove assessment questions, beyond copying three approved Lesson Quiz questions into the Phase 2/3 Review Quiz and writing the eight Phase 1 Lesson Game review questions (§4)
- Create an `# Other` section or any section beyond those in §3
- Design the actual Lesson Game, add game content beyond the Phase 1 review questions (§4), or create coach-specific game variants
- Create or update preparation lists, or create a separate Lesson Prep page; validation may reference approved Step 2 and Step 3.2 outputs without changing them
- Invent slugs or other lesson-identity values
- Rewrite any approved module while restructuring the page

If an approved final module has an unresolved supply or printable requirement missing from its owning preparation output, stop and flag it to the ID: Check It, Apply It, and Review It requirements belong to Step 3.2; production requirements belong to Step 2; Assignment or quiz exceptions require an ID decision. A teaching supply's absence from Step 2's filming list is not itself a blocker. Do not generate a new list here.

## 1. Entry gate

In the automated development pipeline, Step 5 runs as part of the full-draft generation pass. It requires only:

- Target lesson identity: course name, phase, unit number, lesson number, title, and subject abbreviation.
- Step 1 Research and Reason & Relate content present.
- Step 2 synced Learn It scripts present.
- Step 3.1 option banks and Step 4 draft quiz bank present (Phase 2/3).
- Video links or standard video URL placeholders (`[Video URL Placeholder]`).

Step 5 does not block for prior human approvals between substeps; human review and finalization of options, activities, and quiz questions happen together during the LMS Dev Team / ID review pass.

## 2. Source-of-truth order

Use only approved final artifacts:

1. Final Research and Reason & Relate content
2. Step 2 production outputs, including Props, Materials List, Printables, and the production handoff
3. Final cleaned Check It, Apply It, and Review It blocks, including Activity pairs, Learning Objectives, and Vocabulary
4. The approved Step 3.2 Materials toggle
5. Final ID-approved Step 4 assessment bank (Phase 2/3 only; not required for Phase 1)
6. Final lesson identity and established subject abbreviation

Rejected options, working option banks, retired alternatives, old-format Teacher/Student modules, superseded Materials or Printables drafts, and unapproved drafts are forbidden sources.

## 3. Final LMS lesson structure

> 🧱 The LMS-ready Lesson Plan follows [Lesson template (final LMS import)](https://app.notion.com/p/3b56ba6c5a0d811ea0ede74e8d3eb408) and [LMS Notion Lesson Structure & Import Standard (v1)](https://app.notion.com/p/d74f0ca4ebd24da4ad1531932060055e): a **Header Zone**, then these unnumbered Heading 1 sections in this order: **Introduction → Research → Reason & Relate → Record**, in every phase. Every item inside a section is a toggle module. **These Example Academy rules must never be reverted:** (1) the first Introduction toggle is titled **Learning Objectives** and its objectives field is labeled `Learning Objectives:` (numbered 1, 2, 3), never `Academic Concept:`; (2) there is no `# Preparation` section and no separate Materials or Printables toggle — the Materials toggle sits inside `# Introduction`, after the Learning Objectives toggle; (3) there is no `# Project` section — the Project toggle is the first module in `# Record` in every phase. For any other disagreement on structure or syntax, follow the standard and flag the conflict to the ID.

| Zone or section | Contents, in order | Owner |
| --- | --- | --- |
| Header Zone (above `# Introduction`) | `# [Lesson Title]` → `Course: [Course name]` → `Course Slug: [course-slug]` → `Unit [N]: [Unit title]` → `Lesson [N]: [Lesson title]` → `Lesson Slug: [lesson-slug]` → `Subtitle:` → `### Lesson Description`  • paragraph → optional banner image | Final lesson identity. Pull Course Slug from previous units if they exist. Lesson numbers are cumulative across the whole course (U1 = L1–8, U2 = L9–16, U3 = L17–24, U4 = L25–32). Step 5 never invents slugs. |
| `# Introduction` | Learning Objectives → Preparation | Learning Objectives: Step 1.1 objectives (numbered, under `Learning Objectives:`) and Faith Connection, as selected by the ID. Preparation: Step 3.1 shell, then the Step 3.2 `Instructions:`, `Apply It Supplies:`, and (at most one) `Printables:` |
| `# Research` | Learn It → Check It → Learn It → Apply It → Learn It → Review It | Learn Its: Step 1.1, synced from Step 2 Scripts and merged to three by Step 3.1. Check It, Apply It, Review It: Step 3. Review Quiz (Phase 2/3): Step 5, from the Step 4 bank. |
| `# Reason & Relate` | Bridge → Learn It → Apply It → Learn It (if media break). With no pause-for-media cue, one Learn It sits before Apply It. Apply It contains 2 application block options per gospel source. | Step 1.2 |
| `# Record` | Project → Assignment (Lesson 4 or 8 only) → Lesson Quiz (Phase 2/3 only) → Lesson Game | Step 5, with the Project shell from Step 3.1 and the Lesson Quiz bank from Step 4 for Phase 2/3 only; Phase 1 has no Lesson Quiz. Project links are inserted by the ID in the platform. |

### Exact skeleton

```markdown
# [Lesson Title]

**Course:** [Course name, e.g. Humanities — Year 1: American Classics]

**Course Slug:** [course-url-slug, e.g. american-classics-2 — pull from previous units if they exist]

**Unit [N]:** [Unit title without "Unit #", e.g. A Wrinkle in Time (label is Unit 2:)]

**Lesson [N]:** [Full lesson title with cumulative course-relative number, e.g. A Time of Big Fears — What Was the Cold War? (label is Lesson 9:)]

**Lesson Slug:** [lesson-url-slug with cumulative lesson number, e.g. hum-p2-u2-l9 (never changes once live; if none exists: subjectabbrev-p#-u#-l[cumulative#])]

**Subtitle:** [one-line subtitle]

### Lesson Description

[Lesson description paragraph]

# Introduction

<toggle>
Learning Objectives

**Learning Objectives:**

1. [Detailed objective 1, aligned to top state standards]
2. [Detailed objective 2, aligned to top state standards]
3. [Detailed objective 3, aligned to top state standards]

**Faith Connection:** [one concise spiritual truth]
</toggle>

<toggle>
Preparation

**Instructions:** *Every lesson requires basic supplies such as paper and pencils. The following are additional materials used in activities for this lesson. Your final customized lesson may reduce the supplies needed.*

**Apply It Supplies:**

- [one supply per bullet (activity it's for)]

**Printables:**

- [the one printable — only when Step 3.2 has approved it]
</toggle>

# Research

<toggle>
Learn It
[Link, Transcript]
</toggle>

<toggle>
Check It
[KNOWLEDGE CHECK → NOTEBOOK]
</toggle>

<toggle>
Learn It
[Link, Transcript]
</toggle>

<toggle>
Apply It
[KNOWLEDGE CHECK → DISCUSSION → ACTIVITY → EXPLORE → LOOK FOR → NOTEBOOK]
</toggle>

<toggle>
Learn It
[Link, Transcript]
</toggle>

<toggle>
Review It
[Phase 2/3: LEARNING OBJECTIVES → ACTIVITY (optional) → VOCABULARY → Review Quiz toggle]
[Phase 1: LEARNING OBJECTIVES → ACTIVITY ×3 (one per objective) → VOCABULARY]
</toggle>

# Reason & Relate

<toggle>
Bridge
</toggle>

<toggle>
Learn It
</toggle>

<toggle>
Apply It
</toggle>

<toggle>
Learn It
</toggle>

# Record

<toggle>
Project
</toggle>

<toggle>
Assignment
</toggle>

<toggle>
Lesson Quiz
</toggle>

<toggle>
Lesson Game
</toggle>
```

Bracketed lines are placeholders for each module's approved content; the full field formats live with each owner (Step 1.1, Step 1.2, the Step 3 Core spec, and §4–§6 below). Project appears in every phase; Assignment only on Lesson 4 or Lesson 8; Lesson Quiz and the Review Quiz only in Phase 2/3. Omit the entire Lesson Quiz toggle from the skeleton for Phase 1; Phase 1 has no quiz. Media and the second Reason & Relate Learn It appear only when the closing script has a pause-for-media cue.

The Materials toggle's fields (`Instructions`, `Apply It Supplies`, `Printables`) are the template's standard Preparation fields, so Step 3.2's approved toggle imports without relabeling. It stays inside `# Introduction`; never create a `# Preparation` section or a separate Materials or Printables toggle.

### Structure rules

- Only the Heading 1 sections in §3, with these exact names and this order. Never `# Preparation`, `# Project`, `# Other`, `# Wrap-Up`, `# Lesson Plan`, or `# Lesson Quiz`.
- The lesson-title Heading 1 at the top of the Header Zone is the only other Heading 1. It must not match a section name.
- No numbered or alternate section headings (for example `00) Introduction`, `1) Lesson Plan`, `### RESEARCH`, `## 2) Lesson Quiz`). Rename or remove them so only the §3 sections remain.
- Every item directly inside a section is a toggle module titled with its exact module name. No loose text, dividers, headings, or callouts between modules. Module directives (`Audience:`, `Estimated Time:`, `Type:`) are the first lines inside a toggle.
- Inside modules, every ALL-CAPS block name and every field is its own text block, and each field label is one the standard lists for that block (or one of its aliases). The question-type headings inside the Lesson Quiz toggle belong to the quiz bank, not the page structure.
- Any value wrapped entirely in square brackets is an unfilled placeholder and is skipped on import.
- There is **no** **`# Other`** **section.** The Lesson Game is the last toggle in `# Record` for every phase. In Phase 2/3, the Lesson Quiz is the toggle directly before the Lesson Game. Phase 1 has no Lesson Quiz; the Lesson Game follows Project or the optional Assignment.
- The Header Zone holds only the standard header items: the lesson-title Heading 1, the metadata lines, `### Lesson Description` with its paragraph(s), and an optional banner image (the first image in the Header Zone). Any other content above `# Introduction` is working-only: remove it, or flag it to the ID if its purpose is unclear.

### Converting an existing page

Restructure by moving and renaming only — never rewrite a module's content.

- **Header Zone:** keep the existing identity lines and put them in the standard order and patterns. Add the `# [Lesson Title]` Heading 1 from the final lesson identity if it is missing. Pull `Course Slug:` from previous units if they exist. Number lessons relative to the whole course (8 lessons per unit: Unit 1 = Lessons 1–8, Unit 2 = Lessons 9–16, Unit 3 = Lessons 17–24, Unit 4 = Lessons 25–32), so a document named P1_U2_L7 becomes `Unit 2: [Unit Title]`, `Lesson 15: [Lesson Title]`, and `Lesson Slug: [subj]-p1-u2-l15` (e.g. U3_L3 becomes Lesson 19). If Course Slug, Unit, or Lesson is missing and unresolvable, flag it to the ID; never invent a slug.
- **Introduction:** rename `00) Introduction` or any older introduction heading to `# Introduction`. Rename a toggle titled `Introduction` to `Learning Objectives`. If its objectives field is labeled `Academic Concept:`, relabel it `Learning Objectives:`; if the objectives are bulleted, number them 1, 2, 3 — never changing their wording, and never relabel in the other direction. Keep `Faith Connection:`. If an old `# Preparation` section holds the objectives toggle, move that toggle up into `# Introduction`.
- **Preparation:** the Materials toggle sits inside `# Introduction`, directly after the Learning Objectives toggle. If it is titled `Preparation` (the previous name), rename it `Materials` without changing its content. If a legacy `# Preparation` section or a separate Printables toggle remains, stop and return the lesson to Step 3.2 — never rebuild, extract, or rewrite materials or printables yourself.
- **Transcripts:** remove any props-needed notes, prop-prep lines, prop demo titles, immersive moment titles, or "Learn It Video 1" headings left in a Transcript field. Keep every spoken word and short stage directions unchanged.
- **Review It:** confirm LEARNING OBJECTIVES is first and VOCABULARY is present. Phase 2/3: build the Review Quiz (§4). Phase 1: no Review Quiz or quiz prep — expected, never an error. If a Quiz Preparation block remains in any phase, return the lesson to Step 3.2.
- **Reason & Relate:** order the toggles Bridge → Learn It → Apply It → Learn It (if media break). Bridge holds the bridge statement and boilerplate instructions; Learn It holds the video transcript (split at media cue if present); Apply It holds the source-based application block options. If the closing script has no pause-for-media cue, delete the second Learn It so one Learn It remains.
- Make `# Research` and `# Reason & Relate` Heading 1 sections holding only their toggles.
- Build `# Record` (§4–§6). For Phase 2/3 only, place the approved Step 4 bank inside the Lesson Quiz toggle and remove any standalone quiz heading or bank left outside it. Phase 1 has no Lesson Quiz; remove any legacy Lesson Quiz toggle, standalone quiz heading, or Lesson Quiz bank from the Phase 1 Lesson Plan.
- Move the Lesson Game toggle out of `# Other` to the end of `# Record` and correct its fixed fields to §4. For Phase 2/3, place it directly after the Lesson Quiz; for Phase 1, place it after Project or the optional Assignment, with no Lesson Quiz. Then remove the empty `# Other` heading.
- All phases: the Project toggle is the first module in `# Record`. If a `# Project` section exists, move its Project toggle there, correct its fields to §5, and remove the empty `# Project` heading.
- Remove any legacy empty Activities toggle from `# Record`. If it contains content, stop and ask whether to preserve it.

## 4. Lesson Quiz module — Phase 2 and Phase 3 only

Every Phase 2 and Phase 3 lesson receives exactly one Lesson Quiz module in `# Record`, directly before the Lesson Game. Phase 1 has no Lesson Quiz: do not create a quiz toggle, settings, question bank, or quiz placeholder. All Lesson Quiz rules in this section apply only to Phase 2/3.

- Lesson Quiz
  **Title:** [subject abbrev] P# U# L[cumulative#] [lesson name (abbreviated to one or two words if longer)]

  **Blueprint:** Lesson Quiz - Phase [#]

  **Status:** draft

  **Fresh questions:** yes

  **Max Attempts:** 3

  [Preserve the complete ID-approved Step 4 assessment question bank here.]

Rules:

- Use exactly these settings lines, in this order: `Title`, `Blueprint`, `Status`, `Fresh questions`, `Max Attempts`, with the values above. Add no other setting (such as `Score of record`) unless the ID specifies one.
- **Cumulative lesson numbers in Title:** Always use cumulative course-relative numbering for the lesson number in the title (8 lessons per unit: Unit 1 = Lessons 1–8, Unit 2 = Lessons 9–16, Unit 3 = Lessons 17–24, Unit 4 = Lessons 25–32). For example, Unit 2 Lesson 2 uses `P2 U2 L10` (never `L2`).
- **Quizzes import as drafts.** `Status: draft` is intentional — the ID publishes the quiz in the LMS after review. Never set it to published.
- Question types are True / False, Multiple Choice, Matching, and Sequencing only. Fill in the Blank is no longer used — flag any Fill in the Blank question to the ID rather than rewriting it. First lessons of a unit have no Spiral Lesson questions.
- **Do not add a** **`Multiplayer`** **field to the Lesson Quiz.** Quizzes are no longer multiplayer; that field belongs only to the Lesson Game. Remove it from any lesson that still carries it.
- Preserve the complete approved Step 4 bank without rewriting it, whatever its final question count. Keep the Step 4 import syntax: `### Research` band and question-type Heading 3s, numbered questions, and every option, `Choices:`, and `Answer:` line nested as a child of its question.
- Every question retains its Answer and Explanation. Per the Lesson template, the Explanation sits on its own bold `Explanation:` line directly after the `Answer:` line, in its own `<p>` block nested under the question. If an approved bank still has the explanation on the Answer line after an em dash, move that text verbatim onto its own `Explanation:` line.

### Review Quiz — Phase 2 and Phase 3 only

After placing the Lesson Quiz, build one Review Quiz as a nested toggle titled **Review Quiz**, the last item inside the Review It toggle in `# Research`. In the automated pipeline, three draft candidate questions (one per objective) are copied from the Lesson Quiz bank for LMS team review and editing. Phase 1 has no Review Quiz or quiz prep block — that is expected, never an error; never create one.

- **Review Quiz**
  **Block Title:** Review Quiz

  **Title:** [subject abbrev] P# U# L[cumulative#] [lesson name (abbreviated to one or two words if longer)] — Mini Quiz

  **Status:** draft

  **Shuffle questions:** no

  **Max attempts:** unlimited

  **Reveal Answers:** after each question

  **Instructions:** This is an optional practice quiz to help you review. It has no effect on your grade.

  [Three questions copied from the Lesson Quiz, under their question-type Heading 3s]

Rules:

- Copy exactly three questions from the approved Lesson Quiz — one per learning objective, in objective order — word for word, with every option, `Choices:`, `Answer:`, and `Explanation:` line, in the same import syntax and question-type Heading 3s as the Lesson Quiz. Never write or reword a question. Never use a Spiral Lesson question.
- Title uses the cumulative course-relative lesson number (e.g. `P2 U2 L10` for Unit 2 Lesson 2).
- If the Lesson Quiz has no question that clearly tests one of the objectives, stop and flag it to the ID rather than writing one.
- The settings lines above are fixed. Do not add `Blueprint`, `Fresh questions`, or `Multiplayer`.
- If a Review Quiz already exists, update it in place; never create a second one.

### Lesson Game module — all phases

Every lesson receives exactly one generic Lesson Game module, the last module in `# Record`.

- Lesson Game
  **Title:** [subject abbrev] P# U# L[cumulative#] [lesson name (abbreviated to one or two words if longer)] — Game

  **Blueprint:** Lesson Game - Phase [#]

  **Status:** published

  **Multiplayer:** yes

Generate exactly one generic phase game. Title uses the cumulative course-relative lesson number (e.g. `P2 U2 L10 — Game`). Never use coach or class names. Do not add directions, descriptions, links, or scoring fields. Phase 2/3 Lesson Games hold no questions; Phase 1 Lesson Games hold the review questions below. The standard defines the Lesson Game container but no game settings lines, so these fixed fields remain current until the LMS team confirms otherwise.

#### Phase 1 Lesson Game review questions

Phase 1 only. Directly below the four fixed fields inside the Lesson Game toggle, write eight simple review questions — 4 True / False, then 4 Multiple Choice — in the exact Lesson Quiz import syntax (§4 and the Lesson template).

- Lesson Game
  **Title:** [subject abbrev] P# U# L# [lesson name (abbreviated to one or two words if longer)] — Game

  **Blueprint:** Lesson Game - Phase 1

  **Status:** published

  **Multiplayer:** yes

  ### Research

  ### True / False

  1. [A short, simple statement that is either true or false.]
    **Answer:** [True/False]

    **Explanation:** [one short sentence that reteaches the idea]

  [Questions 2–4 in the same format]

  ### Multiple Choice

  1. [A short, simple question.]
    a) [option]

    b) [option]

    c) [option]

    d) [option]

    **Answer:** b) [option]

    **Explanation:** [one short sentence that reteaches the idea]

  [Questions 6–8 in the same format]

Rules:

- **Phase 1 only.** Never add questions to a Phase 2/3 Lesson Game. The four fixed fields stay first and unchanged; the questions go directly below them.
- **Exactly eight questions:** 4 True / False (numbered 1–4), then 4 Multiple Choice (numbered 5–8), under a `### Research` band heading and the question-type Heading 3s `### True / False` and `### Multiple Choice`. No other question types and no Spiral questions.
- **Identical formatting to the quizzes:** each question is a numbered list item (no `Question:` prefix); every option, `Answer:`, and `Explanation:` line is its own `<p>` block nested under its question; the Explanation sits on its own line directly after the Answer line. Multiple Choice uses exactly four lowercase `a)`–`d)` options, and the Answer repeats the letter and exact option text.
- **Simple review of the learning objectives.** Every question checks one of the lesson's three Learning Objectives, and each objective gets at least two questions. Use only what the current lesson's Learn It scripts taught; the objectives choose the focus but never add untaught facts. Never source a question from Reason & Relate, Check It, Apply It, or Review It.
- **Taught, not copied.** "Use only what Learn It taught" limits *what* is asked, not *how* it is worded. Never lift or lightly edit a script sentence into a question. Say the idea in new, simple words, or use a short, familiar situation (for example, "Mia sees…") that a K–2 student can picture, as long as the answer depends only on an idea Learn It taught. A new situation never adds new facts, names, or words.
- **True / False, one idea only:** each statement tests one fact or idea. Never join two claims with *so*, *because*, *and*, or an added comma clause, and never include the reason the statement is true — that gives away the answer. Keep each statement to one short clause (usually under 12 words) with no extra background. Weak: "Plants need sunlight, so they grow toward the window." Better: "Plants need sunlight to grow." or "Plants grow best in a dark closet." (False)
- **Phase 1 (K–2) level:** short sentences, one idea per question, words the lesson taught. No trick wording, double negatives, "all of the above," or "none of the above." Include at least one true and one false statement; a false statement changes one key fact. Keep Multiple Choice options short and balanced in length, with one clearly correct answer in a varied position.
- **Explanations reteach** the idea in one short, student-facing sentence; for a false statement, state the correct fact. Never just repeat the answer.
- Every question must be auto-gradable. If a Lesson Game already has review questions, update them in place; never duplicate the bank.

## 5. Project container

### Project — all phases, first module in `# Record`

Every lesson, in every phase, has one Project toggle as the first module in `# Record`. Step 3.1 writes the shell; Step 5 confirms its position and fields. There is no `# Project` section.

- Project
  **Title:** [unit/master project title]

  **Instructions:** [https://… optional link for this step of the project]

  **Instructions richtext:** [optional written instructions for this step of the project]

  **Workbook:** [https://… link to the student workbook (downloadable)]

  **Printable:** [https://… link to a printable version of the student workbook]

  **Project Overview:** [https://… link to a video or calendar covering each step of the project]

Use only these fields, in this order. There is no Worksheet field. IDs insert the links in the platform; do not author Description, Materials, How This Builds Your Project, or Rubric content here.

## 6. Assignment — Lessons 4 and 8 only

In `# Record`, directly before the Lesson Quiz for Phase 2/3, or directly before the Lesson Game for Phase 1.

### Lesson 4

- Assignment
  **Title:** Submit Your Mid-Project Work

  **Key:** [subject abbrev]_P[#]_U[#]_L4

  **Instructions:** Upload your project work following the requirements in the project instructions. Your coach will review and grade your work before the start of the next class.

  **Points:** [Phase 1: 5 · Phase 2: 7 · Phase 3: 10 — enter the single number for this lesson's phase]

  **Submit:** file, text, video, link

  **Grade Levels:** Phase [#]

### Lesson 8

Use the same fields, with:

- `Title: Submit Your End-of-Project Work`
- `Key: [subject abbrev]_P[#]_U[#]_L8`

Assignment rules:

- Generate an Assignment only for literal Lesson 4 or Lesson 8.
- Preserve the established subject abbreviation.
- `Points:` is 5 for Phase 1, 7 for Phase 2, and 10 for Phase 3.
- Instructions and fixed values are exact. Set `Submit:` to `file, text, video, link`. Do not add a File Types field.
- Do not add due dates, rubrics, categories, or attempt limits.
- Never place both Assignment variants on the same lesson.

## 7. Phase output matrix

| Module | Phase 1 | Phase 2 | Phase 3 |
| --- | --- | --- | --- |
| Project in `# Record` (first module) | 1 | 1 | 1 |
| Assignment in `# Record` | Lesson 4 or 8 only | Lesson 4 or 8 only | Lesson 4 or 8 only |
| Lesson Quiz in `# Record` | No | 1 | 1 |
| Lesson Game in `# Record` | 1 | 1 | 1 |
| Lesson Game review questions | 8 (4 T/F, 4 MC) | No | No |
| Review Quiz in Review It | No | 1 | 1 |
| Assignment Points | 5 | 7 | 10 |

Record order — Phase 1: Project → optional Assignment → Lesson Game, with no Lesson Quiz. Phase 2 and Phase 3: Project → optional Assignment → Lesson Quiz → Lesson Game. No phase has a `# Project` section. Do not create an Assignment heading, note, example, or placeholder for any other lesson.

## 8. Generation procedure

1. Resolve the lesson identity and ensure upstream generation content is present (Steps 1–4).
2. Load the full Lesson Plan, Step 2 production outputs (Props, Materials List, Printables, Scripts), [Lesson template (final LMS import)](https://app.notion.com/p/3b56ba6c5a0d811ea0ede74e8d3eb408), and [LMS Notion Lesson Structure & Import Standard (v1)](https://app.notion.com/p/d74f0ca4ebd24da4ad1531932060055e). Load the approved Step 4 Lesson Quiz question bank for Phase 2/3 only; no Lesson Quiz bank is required for Phase 1.
3. Insert the final approved production video links into the lesson's Learn It fields (or use `[Video URL Placeholder]` if video links are not yet published).
4. Remove every working-only break callout (⏸️ **BREAK n — APPROVED**) from Research. First confirm the Break 1 callout sits directly before Check It and the Break 2 callout directly before Apply It; if either does not, stop and flag it to the ID. Delete only the callout — never move or edit the Learn It, Check It, Apply It, or Review It toggles around it.
5. Remove other working-only content: working-note callouts, structure-check and self-check toggles, manifests, and validation notes.
6. Put the page into the §3 structure, converting the Header Zone and legacy headings and toggles by moving and renaming only.
7. Build `# Record` from the phase template (§4–§7), with the Project toggle first. For Phase 2/3, then build the Review Quiz at the end of Review It (§4). For Phase 1, write the eight Lesson Game review questions below its fixed fields (§4).
8. Write the restructured page in one targeted update.
9. Re-read the lesson page and run the §12 checklist.

## 9. Existing content handling

- Update existing exact destinations rather than creating duplicates.
- If Record contains unknown human-authored modules, stop and ask whether to preserve them.
- Never change the content of an approved module while restructuring.

## 10. Stop conditions

Stop rather than guessing when:

- Lesson identity or subject abbreviation is unresolved, or a required Header Zone value (Course Slug, Unit, Lesson) is missing.
- For Phase 1, a learning objective has no supporting Learn It content for its Lesson Game review questions.
- Required quantities, specifications, files, or media links conflict.
- The page cannot be put into the §3 structure without editing content, or existing Record content cannot be safely reconciled.

## 11. Internal validation only

Do not write a Step 5 manifest, run log, coverage matrix, change log, validation note, or staff-only section on the lesson page. The visible output is the LMS-ready Lesson Plan in the §3 structure.

## 12. Validation checklist

### Structure

- [ ] Header Zone: lesson-title Heading 1, then Course, Course Slug (pulled from previous units if existing), Unit [N]: [Unit Title], Lesson [N]: [Lesson Title] (using cumulative course-relative numbering), Lesson Slug (e.g. hum-p2-u2-l9), Subtitle, and Lesson Description in the standard patterns; nothing else above `# Introduction` except an optional banner image
- [ ] Heading 1 sections in order: `# Introduction`, `# Research`, `# Reason & Relate`, `# Record`
- [ ] No `# Preparation`, `# Project`, `# Other`, numbered section headings, or other section headings remain
- [ ] Every item inside a section is a correctly titled toggle module; no loose text, dividers, or callouts between modules
- [ ] Every field label is one the standard lists for its block, or a listed alias
- [ ] The Lesson Game sits inside `# Record` in every phase. The Lesson Quiz sits inside `# Record` for Phase 2/3 only; Phase 1 has no Lesson Quiz or separate quiz section

### Introduction and Preparation

- [ ] Learning Objectives toggle: `Learning Objectives:` with three numbered objectives (1, 2, 3), then the Faith Connection, which shares a key noun/verb with one objective
- [ ] `# Introduction` holds, after the Learning Objectives toggle, one Materials toggle with `Instructions:`, `Apply It Supplies:` (one supply per bullet), and at most one printable under `Printables:`; no separate Printables toggle
- [ ] No `Academic Concept:` label remains

### Research

- [ ] Final approved production video links are inserted into the correct Learn It fields
- [ ] Toggle order is Learn It → Check It → Learn It → Apply It → Learn It → Review It
- [ ] No ⏸️ BREAK callouts or working notes remain
- [ ] Transcripts hold only what the teacher says: no props-needed notes, prop-prep lines, prop demo titles, or immersive moment titles
- [ ] Review It opens with LEARNING OBJECTIVES and has VOCABULARY; no Quiz Preparation block in any phase
- [ ] Phase 2/3 only: one Review Quiz toggle is the last item in Review It, with the fixed settings and exactly three Lesson Quiz questions, one per objective. Phase 1 has none (expected)

### Reason & Relate

- [ ] Toggle order is Bridge → Learn It → Apply It → Learn It (second Learn It only when there is a pause-for-media cue)
- [ ] Apply It contains 2 application block options per gospel source

### Record

- [ ] Record order matches the phase, with the Project toggle first in every phase
- [ ] Project has Title, Instructions, Instructions richtext, Workbook, Printable, and Project Overview, and no Worksheet field
- [ ] No Activities container appears in Record; Phase 1 has no Lesson Quiz toggle, question bank, settings, or quiz placeholder
- [ ] Assignment exists only for Lesson 4 or Lesson 8, with `Submit: file, text, video, link`, no File Types field, and Points 5 (Phase 1), 7 (Phase 2), or 10 (Phase 3)
- [ ] Phase 2/3 only: Lesson Quiz settings are Title (`[subject abbrev] P# U# L# [lesson name (abbreviated to one or two words if longer)]`), Blueprint, `Status: draft`, `Fresh questions: yes`, and `Max Attempts: 3` — no Multiplayer
- [ ] Phase 2/3 only: Lesson Quiz preserves the complete approved Step 4 bank, and every question has its own `Explanation:` line directly after its Answer line
- [ ] Exactly one generic Lesson Game is the last module in Record, titled `[subject abbrev] P# U# L# [lesson name (abbreviated to one or two words if longer)] — Game`, with Status: published, Multiplayer: yes, and no coach-specific names
- [ ] Phase 1 only: the Lesson Game holds, below its fixed fields, exactly eight review questions in Lesson Quiz import syntax — `### Research`, 4 True / False, then 4 Multiple Choice — each tied to a learning objective (at least two per objective) and each with its own nested Answer and Explanation lines. Phase 2/3 Lesson Games hold no questions
- [ ] Phase 1 only: every Lesson Game True / False statement tests one idea, has no joining clause that adds a second claim or gives the reason, and no review question copies or lightly edits a Learn It sentence

### Delivery

- [ ] The lesson page was re-read
- [ ] No duplicate sections or modules exist
- [ ] No internal generation metadata appears
- [ ] No Lesson Prep page, Materials list, or Printables list was created or updated here
- [ ] Final structure is ready for ID verification and LMS import
