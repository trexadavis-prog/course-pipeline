<!-- GENERATED -- DO NOT HAND-EDIT
path:          skills/stage-5/skill-5/spec/lesson_prep_lms.md
generated_by:  migration/build_specs.py from migration/spec_plan.yaml

Several source documents serve this slot. They are
concatenated in authoring order and NOT merged
(decision D-4): each keeps its own heading and
source_page marker, so any sentence traces to one
Notion page and the drift check can still map each
segment to its live source.
-->

# stage-5-skill-5 — lesson_prep_lms.md

---

## Step 5 — Lesson Assembly & Record Generation Instructions (All Phases)

<!-- source_page: 342079d8-d24f-4e0c-b6a4-1c06b461f3d5 | blocks: 250 | fingerprint: c9adfd80ff1767d41ab859b1b43839a511b31ee1c17a949636f022c4c016156d -->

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

---

## Lesson template (final LMS import)

<!-- source_page: 3b56ba6c-5a0d-811e-a0ed-e74e8d3eb408 | blocks: 335 | fingerprint: 464011f38a503839d4fc0dd62a011979b8285070e330d57e2854ff7398816f65 -->

> 🔧 **Niceties the LMS could still add.** Nothing in this template needs them. An edit in Lesson Definitions, not code.

- **The IMAGE block has no Title field.** A source picture has a name as well as a prompt about it, and there is one field for both. Nothing below needs it; it would just read better.

---

> 📐 **This is the lesson template.** Duplicate this page for every new lesson, then replace the text in [square brackets]. Anything you delete is simply absent; nothing here is required except the lesson title and one section. Structure and syntax follow [LMS Notion Lesson Structure & Import Standard (v1)](https://app.notion.com/p/d74f0ca4ebd24da4ad1531932060055e). If this template and the standard ever disagree, this template wins — flag the difference to the ID so the standard gets updated.

### The rules

- **Sections are Heading 1, in this order:** Introduction, Research, Reason & Relate, Record. The name has to match an LMS section name. There is no Preparation section (materials live in the Materials module under Introduction) and no Project section (the Project toggle lives inside Record, for all phases). Never add Other or Wrap-Up.
- **Modules are toggles.** Learning Objectives, Materials, Learn It, Check It, Apply It, Review It, Bridge, Assignment, Lesson Quiz, Lesson Game, Project.
- **Blocks are ALL-CAPS lines inside a toggle.** LEARNING OBJECTIVES, FAITH HOOK, KNOWLEDGE CHECK, DISCUSSION, ACTIVITY, EXPLORE, EXPLORE LINK, LOOK FOR, NOTEBOOK, VOCABULARY, SCRIPTURE, QUOTE, VIDEO, IMAGE, OTHER.
- **Fields are "Label: value" lines.** The label has to be one the block actually has (or one of its aliases). The reference below lists every one.
- **Introduction holds two toggles:** Learning Objectives (numbered 1, 2, 3, then Faith Connection) → Materials. There is no Preparation toggle or separate Printables toggle.
- **Materials is one toggle:** Instructions, Apply It Supplies, then Printables. Every supply is its own bullet — split an activity's supplies into separate bullets — and say which activity it's for so teachers aren't overwhelmed (example: Multiple colors of play dough — Make a Rock activity). Apply It Supplies should not include basic supplies that students are expected to have in every lesson such as paper, pencil, or notebook. Printables go under the Printables field inside Materials. Keep it to one printable per lesson, and only when the lesson needs it.
- **Every block name and field is its own text block.** Press Enter between lines, not Shift+Enter (which adds a line break inside the same block). If the first EXPLORE in a toggle is one block holding EXPLORE, Instructions and Link, the importer reads the toggle as a field and the Explore import breaks. To check, click into a line and press Esc: the highlight shows the whole block. If several lines highlight together, delete each line break and press Enter.
- **A field can run over several lines.** Paragraphs, bullets, numbered lists, tables or nested toggles directly under a "Label:" line all belong to that field, until the next label or ALL-CAPS line.
- **A field can be a toggle**. If a toggle is placed below an ALL-CAPS block heading and is given a valid field name for that block, the toggle and its contents function as an ordinary field. This is done occasionally for the sake of readability when the contents of a field take up a lot of space. It is most common with any `Image` field, VOCABULARY’s `Vocabulary List`, and ACTIVITY’s `Teacher Notes` and `Answer Key`. Importantly a Block Type (ACTIVITY, SCRIPTURE, etc) cannot be turned into a toggle. Doing this makes the importer expect a module, so it will not recognize any of the fields inside it.
- **Fields can be indented**. Field text blocks below an ALL-CAPS block heading can be indented one level and still be recognized. This can be useful for selecting and manipulating an entire Block Type with all its fields at once. If there is not an ALL-CAPS heading, the fields cannot and should not be indented (such as when a Block Type is implied by a toggle). The contents of individual fields cannot and should not be indented, otherwise the contents will not be recognized (bulleted lists and toggles that are kept in line cause no issues).
- **A picture goes on the line under its field label.** Paste it straight into the page under `Images:`, `Image Key:` or `Image:` with nothing in between — the label above is how the importer knows which field the picture belongs to. Several under one label all come across. Write nothing else under an image label: it would be read as part of the picture.
- **A picture above** **`# Introduction`** **is the lesson banner.** The one that shows on the course page and the start screen. The first image in the header zone is the banner; anything else is left alone.
- **Record holds, in order:** Project (all phases) → Assignment (Lessons 4 and 8 only) → Lesson Quiz (Phases 2 and 3 only) → Lesson Game. Phase 1 has no Lesson Quiz — delete it. Delete the ones this lesson doesn't get.
- **The quiz is a toggle inside Record (Phases 2 and 3 only).** Settings lines first, then a `### Research` band heading, then a Heading 3 per question type. Each question is a numbered item with its options and answer indented underneath. The explanation goes on its own Explanation line directly under the Answer line; matching and sequencing use `->`. Question types are True / False, Multiple Choice, Matching and Sequencing only — Fill in the Blank is no longer used. In Matching, list Choices in the same order as the left column (the LMS shuffles them). First lessons of a unit have no Spiral Lesson questions.
- **The Lesson Game has a bank of questions (Phase 1 only).** In phases 2/3, the Lesson Game pulls its questions from the Lesson Quiz, and thus has no question bank itself. However phase 1 has no Lesson Quiz, so it needs bespoke questions written inside the Lesson Game. Each Game has four questions: two True/False and two Multiple Choice. They are formatted the same way as the normal quiz questions and placed directly beneath the settings lines.
- **Anything in [square brackets] counts as not filled in.** So a slug left as [lesson-url-code] is treated as missing rather than imported literally. Replace the brackets and the value counts.
- **Inside a toggle, write fields, not loose notes.** A line that is neither an ALL-CAPS block name nor a "Label: value" field starts a block with no type, which stops the import. Put working notes above the lesson-title Heading 1, where this guidance lives.
- **Research runs Learn It → Check It → Learn It → Apply It → Learn It → Review It.** Both Check It and Apply It open with a FAITH HOOK block (Prompt for Check It; Prompt and Recommended Block for Apply It). Review It always opens with a LEARNING OBJECTIVES block whose Learning Objectives field repeats the Introduction's numbered objectives word for word, and every Review It has a VOCABULARY block. Phase 2/3 Review It: LEARNING OBJECTIVES, VOCABULARY and the Review Quiz (three questions, one per objective, copied from the Lesson Quiz), plus an optional ACTIVITY. Phase 1 Review It: LEARNING OBJECTIVES, three ACTIVITY blocks (one per objective, with a field called “Block Title” at the top with the number and a keyword, e.g. **Block Title:** 1. Sediments) and VOCABULARY. **Phase 1 has no Review Quiz or quiz prep block — that is expected, not an error.**
- **Reason & Relate runs Bridge → Learn It → Apply It → Learn It (optional)**. The Bridge Statement Instructions include boilerplate text encouraging teachers to weave connections through the lesson, use Apply It activities, and bear testimony. The Learn It toggles are  `Audience: Student` Apply It is populated by standard Apply It blocks (ACTIVITY, DISCUSSION, NOTEBOOK, LOOK FOR, Explore toggle, etc.), each with a custom `Block Title` describing the principle or doctrine focus. Each block functions the same as its standard Apply It counterpart, except these ones are all inspired by a source (scripture, quote, talk, hymn, etc.), and feature a direct reference to that source in the instructions/ prompt. If the lesson script pauses for media before concluding, follow Apply It with a second Learn It toggle.
- **Only ACTIVITY blocks get teacher and student versions.** Write each activity twice, back to back, with the same heading and Title: first with `Audience: Teacher` (keeps Teacher Notes), then with `Audience: Student` (student-facing "you" wording). Both versions keep the Answer Key whenever the activity has answers. Fields go in this order: Title → Instructions → Link → Teacher Notes (teacher version) → Answer Key → Online Accommodations. Every other block is written once.
- **Online accommodations get their own field.** Every teacher version of an ACTIVITY ends with an `Online Accommodations:` field; the student version does not. Anything written about online or Zoom classes goes in that field — never inside Instructions, Teacher Notes or the Introduction.
- **Variant labels on block headings go in parentheses, never after a dash.** `ACTIVITY (Option A, Competition)`, not `ACTIVITY — Option A`. No colon inside an ALL-CAPS line.
- **No line inside a field may start like a label.** A transcript or instruction sentence that ends in a colon, or starts with a few words and a colon ("Here's the trick:"), is read as a new field and splits the text. Use a period or a dash instead.
- **Transcripts are only what the teacher says, ready to copy and paste.** No props-needed notes, prop-prep lines, prop demo titles, immersive moment titles or "Learn It Video 1" headings. Short stage directions (like "take a big breath") can stay — they help parents who read or summarize the script.
- **Every EXPLORE option gets a Block Title**, and the options sit inside a nested `Explore` toggle in Apply It, one EXPLORE line each — never a duplicated EXPLORE line.
- **No dividers or extra headings between sections.** Only the Heading 1 section names above.

### Optional lines you can add anywhere they apply

- `Audience: Teacher` — On a module toggle or a block. Hides it from students. Use Student for the student-facing twin. Without this line everyone sees it.
- `Recommended: yes` — On a block, under its ALL-CAPS line. Stars it as the option to pick when a module offers a choice. One per module.
- `Estimated Time: 20` — Minutes. On a block or on a module toggle, NOT on the lesson header: the lesson duration is added up from the parts, so a lesson-level line would do nothing. This is also the field to use on an EXPLORE block to mark how long a video or reading should take, since EXPLORE has no dedicated duration field.
- `Block Title: [name]` — On a block. Names the block itself without touching its `Title:` content field.
- `Type: project` — On a module toggle (or block) whose name is deliberately different from the LMS type. Keeps your wording and still imports as the right thing. Use sparingly.
- `Spiral: yes` · `Points: 1` · `Band: Research` — Under a quiz question. Spiral marks a question that revisits an earlier lesson; Band is only needed when the question isn't under a band heading.

### Reference: every section, module and block, and the fields each one takes

- Sections (Heading 1)
  - **Introduction** (Intro, Overview, Prep, Preparation & Materials, Materials & Prep)
  - **Research** (Learn, Explore & Learn)
  - **Reason & Relate** (Reason, Relate, Reason and Relate)
  - **Record** (Reflect & Record, Assignment, Project, Unit Project)
  - *Wrap-Up and Other exist in the LMS but are not used in our lessons.*
- Modules (toggle names; aliases in brackets)
  - **Learning Objectives** (Introduction, Academic Concept) — Learning Objectives and Faith Connection directly inside, no ALL-CAPS line
  - **Materials** (Preparation) — Instructions, Apply It Supplies, Optional Supplies, Printables directly inside (no separate Printables toggle)
  - **Learn It** (Know, Watch & Learn, Teacher Video) — Link, Transcript
  - **Check It** — FAITH HOOK, KNOWLEDGE CHECK, and NOTEBOOK blocks after the first Learn It
  - **Apply It** (Do, Practice, Hands-On) — one toggle; FAITH HOOK, KNOWLEDGE CHECK, DISCUSSION, ACTIVITY (teacher + student versions), nested Explore toggle, LOOK FOR, NOTEBOOK
  - **Review It** — LEARNING OBJECTIVES first, then VOCABULARY. Phase 2/3 add the Review Quiz and an optional ACTIVITY (teacher + student versions). Phase 1 adds three ACTIVITY blocks, one per objective, and has no Review Quiz
  - **Bridge** (Bridge Statement) — Bridge Statement and Instructions directly inside
  - **Assignment** (Graded Assignment, Student Assignment) — fields directly inside
  - **Lesson Quiz** · **Lesson Game** (Class Game) · **Question Bank** · **Review Quiz** — quiz containers, toggle or Heading 2
  - **Project** (Unit Project) — fields directly inside
  - Variants: add `(Name)` to a toggle title, e.g. Apply It (Teacher), to label a variant of the same module.
- Blocks and their fields (required fields marked *)
  - **LEARNING OBJECTIVES** (implicit inside Learning Objectives toggle) *Learning Objectives* · Faith Connection (Gospel Connection, Spiritual Connection) —* Faith Connection is required in the introduction toggle, but not in the Review It. First block in Review It; same objectives as the Introduction.
  - **FAITH HOOK** *Prompt* · Recommended Block (teacher only; Apply It only)*
  - **MATERIALS** (implicit inside Materials toggle)  *Instructions (Prep Instructions, Preparation, Teacher Prep) · Apply It Supplies (Supplies, Materials, Required Supplies, Required Materials) · Optional Supplies (Optional Materials) · Printables (one per lesson)* — Optional Supplies never includes materials for reproducing a Recorded Teacher demo, and Instructions must not include a line like "The list of Optional Supplies is provided for teachers who choose to complete Recorded Teacher demos with their class."
  - **TEACHER VIDEO** (implicit at the top of Learn It)  *Link (YouTube URL, Video URL) · Transcript (Video Transcript)**
  - **KNOWLEDGE CHECK**  *Review Question* · Follow Up · Possible Answers**
  - **DISCUSSION**  *Expand Learning* · Follow-up · Possible Answers & Instructions* · Share Prompt*
  - **ACTIVITY**  *Title* · Instructions* · Link (Resource, Worksheet) · Teacher Notes · Answer Key · Online Accommodations* *·  —* include the Answer Key whenever the activity has answers, in both versions. Online accommodations go only in the Online Accommodations field, never in Instructions or Teacher Notes. Online Accommodations should never be included in the student-facing versions of Activities (ie with `Audience: Student`)
  - **EXPLORE**  *Title · Instructions* · Link* · Instructions 2 · Link 2* — no duration or "what to read" field; put the reading/watching scope in Instructions. To be used when placing two Explore sources inside the same block because they’re related in some way.
  - **EXPLORE LINK** *Instructions* · Link* · Image* — only to be used inside an Explore toggle for a single non-video link.
  - **LOOK FOR**  *Prompt* · Instructions · Images · Image Key · Link*
  - **NOTEBOOK**  *Prompt**
  - **BRIDGE STATEMENT** (implicit inside Bridge)  *Bridge Statement* · Instructions*
  - **VOCABULARY** *Vocabulary List** — the Vocabulary List field is generated as a toggle by default
  - **SCRIPTURE**  *Passage* · Reference* · Link*
  - **QUOTE**  *Quote* · Reference* · Link*
  - **VIDEO**  *Title · Link* · Link nonvideo · Duration* — To be used inside an Explore toggle or under Reason & Relate Sources toggle. The Link Nonvideo field is to be used sparingly for links that do not support embedded videos (eg a link to an article with a video at the top).
  - **IMAGE**  *Image* · Prompt · Link*
  - **OTHER**  *Title · Instructions* · Link* — To be used when a Reason & Relate source doesn’t fit into any of the other block options such as songs, articles (without videos), or study helps.
  - **REASON PROMPTS** (implicit inside Prompts)  *Reason (Relate) · Reflect*
  - **ASSIGNMENT** (implicit inside Assignment)  *Title* · Key · Instructions* · Video · Resources · Points · Graded · Required · Resubmissions · Grade Levels · Submit (Example Academy: file, text, video, link; no File Types field)*
  - **PROJECT** (implicit inside Project)  *Title* · Instructions · Instructions Richtext · Workbook · Printable · Project Overview* — All fields only accept urls except for Title and Instructions Richtext.
  - **Quiz settings** (implicit inside Review Quiz, Lesson Quiz, and Lesson Game) *Title · Status ·* *Blueprint · Time Limit · Reveal Answers · Fresh Questions · Instructions · Passing Score · Max Attempts · Shuffle Questions · Question Count · Scoring · Multiplayer*

> ⚠️ If a block needs a field that is not on this list, say so rather than inventing a label. An unknown label is kept but never displayed, and the import preview will tell you which ones those were.

---

# [Lesson title]

**Course:** [Course name as it reads to a parent]

**Course Slug:** [course-url-code]

**Unit #:** [Unit name without “Unit #”]

**Lesson #:** [Lesson title without “Lesson #”]

**Lesson Slug:** [lesson-url-code, never changes once live, if one does not exist it is subjectabbrev-p#-u#-l#]

**Subtitle:** [~70 characters (no more than 100), shows under the title on the course page]

### Lesson Description

[One paragraph, ~70 words (no more than 90), for the course page and the lesson start screen, only summarizes the Learn It videos in the Research section]

# Introduction

- Learning Objectives 
  **Learning Objectives:** 

  1. [Learning objective 1]
  2. [Learning objective 2]
  3. [Learning objective 3]

  **Faith Connection:** [how that idea connects to the gospel]
- Materials
  **Instructions:** *Every lesson requires basic supplies such as paper and pencils. The following are additional materials used in activities for this lesson. Your final customized lesson may reduce the supplies needed.*

  **Apply It Supplies:**

  - [One supply per bullet — what the Activities need across Check It, Apply It, and Review It, with the Activity's name after an em dash. Do not include links to images used in the modules. Do not include basic supplies such as pencil, paper, or notebook.]
  - [Next supply (activity it's for)]

  **Printables:** 

  - [The one printable for this lesson, only if needed — one sentence on what it is and which activity uses it]

# Research

- Learn It
  **Link:** [https://youtu.be/… or a Vimeo link — teacher video 1]

  **Transcript:** 

  [Only what the teacher says, one paragraph per line — no props-needed notes, prop demo titles or immersive moment titles.]
- Check It
  **FAITH HOOK**

  **Prompt:** [broad Socratic question or prompt connecting to the gospel principle, e.g. "Consider this..." or "As you learn about..."]

  **KNOWLEDGE CHECK**

  **Review Question:** [what you ask straight after the video]

  **Follow Up:** [the second question, optional]

  **Possible Answers:** [what to listen for]

  **NOTEBOOK**

  **Prompt:** [what they write in their notebook]
- Learn It
  **Link:** [https://youtu.be/… or a Vimeo link — teacher video 2]

  **Transcript:** 

  [Only what the teacher says, one paragraph per line — no props-needed notes, prop demo titles or immersive moment titles.]
- Apply It
  **FAITH HOOK**

  **Prompt:** [discussion question applying the faith principle to what students just learned. Related to the Check It Faith Hook]

  **Recommended Block:** *[Title of recommended block from Reason & Relate Apply It. Use nomenclature BLOCK TYPE: Block Title]*

  **KNOWLEDGE CHECK**

  **Review Question:** [question]

  **Follow Up:** [the second question, optional]

  **Possible Answers:** [what to listen for]

  **DISCUSSION**

  **Expand Learning:** [the discussion question]

  **Follow-up:** [where to take it next]

  **Possible Answers & Instructions:** [what to listen for and how to run it, Phases 3 & 2: ~50 words (no more than 70), Phase 1: ~30 words (no more than 50)]

  **ACTIVITY ([Type])**

  **Audience:** Teacher

  **Title:** [Name of the activity]

  **Instructions:** [what the class does, written for the teacher, ~70 words (no more than 100)]

  **Link:** [https://… the handout or worksheet, if there is one]

  **Teacher Notes:** [setup notes and timing]

  **Answer Key:** [the answers, if the activity has them]

  **Online Accommodations:** [how a Zoom or online teacher may complete this activity]

  **ACTIVITY ([Type])**

  **Audience:** Student

  **Title:** [Same name as the teacher version]

  **Instructions:** [the same instructions, adapted and written for independent students, Phases 3 & 2: ~70 words (no more than 100), Phase 1: ~40 words (no more than 60)]

  **Link:** [https://… the handout or worksheet, if there is one]

  **Answer Key:** [the answers, if the activity has them]

  - **Explore**
    **VIDEO**

    **Block Title:** [name of this path]

    **Instructions:** [what to look for, student facing language, ~15 words (no more than 30)]

    **Link:** [https://… video link]

    **Link nonvideo:** [https://… video link for a non-embedded video (like an article with a video at the top)]

    **EXPLORE LINK**

    **Block Title:** [name of this path]

    **Instructions:** [what to look for, student facing language, ~15 words (no more than 30)]

    **Link:** [https://… link to the article or webpage]

    **EXPLORE**

    **Block Title:** [name of this path]

    **Instructions:** [what to look for, student facing language, ~15 words (no more than 30)]

    **Link:** [https://… the first of two related links]

    **Instructions 2:** [What to look for in the second link, student facing language, ~10 words (no more than 20)]

    **Link 2:** [https://… the second of two related links]

  **LOOK FOR**

  **Prompt:** [what to notice in the image]

  **Images:** 

  **Image Key:** 

  **NOTEBOOK**

  **Prompt:** [what they write in their notebook]
- Learn It
  **Link:** [https://youtu.be/… or a Vimeo link — teacher video 3]

  **Transcript:** 

  [Only what the teacher says, one paragraph per line — no props-needed notes, prop demo titles or immersive moment titles.]
- Review It
  **LEARNING OBJECTIVES**

  **Learning Objectives:** 

  1. [Learning objective 1 — same as Introduction]
  2. [Learning objective 2 — same as Introduction]
  3. [Learning objective 3 — same as Introduction]

  **ACTIVITY ([Type])**

  **Audience:** Teacher

  **Title:** [Name of the activity]

  **Instructions:** [what the class does, written for the teacher, ~70 words (no more than 100)]

  **Link:** [https://… the handout or worksheet, if there is one]

  **Teacher Notes:** [setup notes and timing]

  **Answer Key:** [the answers, if the activity has them]

  **Online Accommodations:** [how a Zoom or online teacher may complete this activity]

  **ACTIVITY ([Type])**

  **Audience:** Student

  **Title:** [Same name as the teacher version]

  **Instructions:** [the same instructions, adapted and written for independent students, Phases 3 & 2: ~70 words (no more than 100), Phase 1: ~30 words (no more than 50)]

  **Link:** [https://… the handout or worksheet, if there is one]

  **Answer Key:** [the answers, if the activity has them]

  **VOCABULARY**

    - Vocabulary List 
      <u>**Objective 1 Terms**</u>

      - **[Term taught in the Learn Its relating to Learning Objective 1]** — [definition]
      - **[Term taught in the Learn Its relating to Learning Objective 1]** — [definition]
      - **[Etc]**

      <u>**Objective 2 Terms**</u>

      - **[Term taught in the Learn Its relating to Learning Objective 2]** — [definition]
      - **[Term taught in the Learn Its relating to Learning Objective 2]** — [definition]
      - **[Etc]**

      <u>**Objective 3 Terms**</u>

      - **[Term taught in the Learn Its relating to Learning Objective 3]** — [definition]
      - **[Term taught in the Learn Its relating to Learning Objective 3]** — [definition]
      - **[Etc]**

  - **Review Quiz**
    **Block Title:** Review Quiz

    **Title:** [subject abbrev] P# U# L# [lesson name (abbreviated to one or two words if longer)] — Mini Quiz

    **Status:** draft

    **Shuffle questions:** no

    **Max attempts:** unlimited

    **Reveal Answers:** after each question

    **Instructions:** This is an optional practice quiz to help you review. It has no effect on your grade.

    ### [Question Type]

    1. OBJECTIVE 1 — [Question copied exactly from the lesson quiz relating to learning objective 1, with proper answer and explanation fields]

    ### [Question Type]

    1. OBJECTIVE 2 — [Question copied exactly from the lesson quiz relating to learning objective 2, with proper answer and explanation fields]

    ### [Question Type]

    1. OBJECTIVE 3 — [Question copied exactly from the lesson quiz relating to learning objective 3, with proper answer and explanation fields]

# Reason & Relate

- Bridge
  **Bridge Statement:** [the sentence that carries the academic idea into the gospel one]

  **Instructions:** Weave faith connections throughout the lesson as appropriate (the Faith Hook’s recommended block is one helpful option). Use the Apply It activities to build understanding of the principle and strengthen students' relationship with Christ. Leading with the Spirit, invite active group discussion and bear your own witness of Gospel truth.
- Learn It
  **Audience:** Student

  **Link:** [https://youtu.be/… the opening Reason & Relate video]

  **Transcript:** 

  [The opening transcript.]
- Apply It
  **DISCUSSION**

  **Block Title:** [Principle or doctrine focus, e.g. Love Your Enemies]

  **Expand Learning:** [connecting a gospel source to a discussion question]

  **Follow-up:** [where to take it next]

  **Possible Answers & Instructions:** [what to listen for and how to run it, Phases 3 & 2: ~50 words (no more than 70), Phase 1: ~30 words (no more than 50)]

  **ACTIVITY ([Type])**

  **Audience:** Teacher

  **Block Title:** [Principle or doctrine focus, e.g. Love Your Enemies]

  **Title:** [Name of the activity]

  **Instructions:** [based on a gospel source, what the class does, written for the teacher, ~70 words (no more than 100), including a source reference]

  **Link:** [https://… the handout or worksheet, if there is one]

  **Teacher Notes:** [setup notes and timing]

  **Answer Key:** [the answers, if the activity has them]

  **Online Accommodations:** [how a Zoom or online teacher may complete this activity]

  **ACTIVITY ([Type])**

  **Audience:** Student

  **Block Title:** [Same block title as the teacher version]

  **Title:** [Same name as the teacher version]

  **Instructions:** [the same instructions, adapted and written for independent students, Phases 3 & 2: ~70 words (no more than 100), Phase 1: ~40 words (no more than 60), including a source reference]

  **Link:** [https://… the handout or worksheet, if there is one]

  **Answer Key:** [the answers, if the activity has them]

  - **Explore**
    **VIDEO**

    **Block Title:** [name of this path]

    **Instructions:** [what to look for, student facing language, ~30 words (no more than 40)]

    **Link:** [https://… video link to a gospel source]

    **Link nonvideo:** [https://… video link for a non-embedded video (like an article with a video at the top)]

    **EXPLORE LINK**

    **Block Title:** [name of this path]

    **Instructions:** [what to look for, student facing language, ~15 words (no more than 30)]

    **Link:** [https://… link to the gospel source article or webpage]

    **EXPLORE**

    **Block Title:** [name of this path]

    **Instructions:** [what to look for, student facing language, ~15 words (no more than 30)]

    **Link:** [https://… the first of two related gospel links]

    **Instructions 2:** [What to look for in the second link, student facing language, ~10 words (no more than 20)]

    **Link 2:** [https://… the second of two related gospel links]

  **LOOK FOR**

  **Prompt:** [a prompt based on a gospel source or church related image]

  **Images:** 

  **Image Key:** 

  **NOTEBOOK**

  **Prompt:** [Prompt text connecting a source reference to what they write/draw in their notebook]
- Learn It
  **Audience:** Student

  **Link:** [https://youtu.be/… optional closing video, if script pauses for Apply It / Media]

  **Transcript:** 

  [The closing transcript, if applicable.]

# Record

- Project
  **Title:** [unit/master project title]

  **Instructions:** [https://… optional link for this step of the project]

  **Instructions richtext:** [optional written instructions for this step of the project]

  **Workbook:** [https://… link to the student workbook (downloadable)]

  **Printable:** [https://… link to a printable version of the student workbook]

  **Project Overview:** [https://… link to a video or calendar covering each step of the project]
- Assignment
  **Title:** [Submit Your Mid-Project Work / Submit Your End-of-Project Work]

  **Key:** [subject abbrev_P#_U#_L4 or L8]

  **Instructions:** Upload your project work following the requirements in the project instructions. Your coach will review and grade your work before the start of the next class.

  **Points:** [Phase 1: 5 · Phase 2: 7 · Phase 3: 10 — enter the single number for this lesson's phase]

  **Submit:** file, text, video, link

  **Grade Levels:** [Phase #]
- Lesson Quiz
  **Title:** [subject abbrev] P# U# L# [lesson name (abbreviated to one or two words if longer)]

  **Blueprint:** [Lesson Quiz - Phase #]

  **Status:** draft

  **Fresh questions:** yes

  **Max Attempts:** 3

  ### Research

  ### True / False

  1. [A statement that is either true or false.]
    **Answer:** [True/False]

    **Explanation:** [why]

  ### Multiple Choice

  1. [The question.]
    a) [option]

    b) [option]

    c) [option]

    d) [option]

    **Answer:** c) [option]

    **Explanation:** [why]

  ### Matching

  1. [Match each thing to its pair.]
    - [Left one] -> ?
    - [Left two] -> ?

    **Choices:** [Right one] · [Right two]

    **Answer:** [Left one] -> [Right one]; [Left two] -> [Right two]

    **Explanation:** [why]

  ### Sequencing

  1. [Put these in order.]
    - [Second step]
    - [Third step]
    - [First step]

    **Answer:** [First step] -> [Second step] -> [Third step]

    **Explanation:** [why]
- Lesson Game
  **Title:** [subject abbrev] P# U# L# [lesson name (abbreviated to one or two words if longer)] — Game

  **Blueprint:** [Lesson Game - Phase #]

  **Status:** published

  **Multiplayer:** yes

---

## LMS Notion Lesson Structure & Import Standard (v1)

<!-- source_page: d74f0ca4-ebd2-4da4-ad15-31932060055e | blocks: 110 | fingerprint: 020ca058fb039c793f4034b55a97221ecff00c683e18a2b68c128c72d6f2c44d -->

> ⭐ **Current standard (adopted** **2026-10-20****).** This is the LMS's own Notion lesson structure and import specification (payload `schema_version: 1`). Use it as the authority for page structure, headings, module toggles, block headings, field labels, and quiz syntax whenever a lesson is created, restructured, or checked for LMS import, except where the Lesson template differs. Curriculum content and step ownership still come from the Step 0–5 masters; if a master's structure conflicts with this standard, follow this standard and flag the master to the ID. **Example Academy alignment:** the Quick reference and JSON below were updated to match [Lesson template (final LMS import)](https://app.notion.com/p/3b56ba6c5a0d811ea0ede74e8d3eb408), the most current Example Academy authoring pattern (10/29 meeting). **If this standard and the Lesson template ever disagree, the template wins**; flag the difference to the ID so this page gets updated.

[file: file](notion-file-block://487e7d84-ca46-4416-966d-f95a2c2b7e93/5d1fd6d9-1606-4019-b3c7-6550ee1872e8)

Original file: lms-notion-lesson-structure.json

## Quick reference

**Hierarchy the importer reads:** (1) Header Zone above the first Heading 1 → (2) Section Heading 1 → (3) Module toggles inside a section → (4) ALL-CAPS block headings followed by `Label: value` fields inside module toggles.

**Placeholder rule:** Any value wrapped completely in square brackets like '[Course Name]' or '[100-150 word narrative]' is treated by the LMS parser as an unfilled template placeholder and skipped during import.

### Header Zone

- The first Heading 1 ('# Lesson Title') sets the lesson title if it does not match a known section name; otherwise the Notion page title is used.
- `Course: <Course Name>` → `lesson.course_title` (optional)
- `Course Slug: <course-url-slug>` → `lesson.course_slug` (required to publish)
- `Unit <N>: <Unit Title> (or 'Unit: <N>')` → `lesson.unit_number, lesson.unit_title` (required to publish)
- `Lesson <N>: <Lesson Title> (or 'Lesson: <N>')` → `lesson.lesson_index, lesson.title` (required to publish)
- `Lesson Slug: <lesson-url-slug>` → `lesson.slug` (optional) — Auto-derived from title if omitted.
- `Subtitle: <one-line subtitle>` → `lesson.subtitle` (optional)
- `### Lesson Description` (H3): following paragraphs become the lesson description.
- `### Lesson Image` (H3, optional): the first image in the Header Zone becomes the lesson banner.

### Sections (Heading 1)

Example Academy lessons use exactly four sections, in this order: **Introduction → Research → Reason & Relate → Record**. No dividers or extra headings between them.

| Section | Accepted aliases | Example Academy use |
| --- | --- | --- |
| Introduction | Intro, Overview, Prep, Preparation & Materials, Materials & Prep | Section 1. Learning Objectives and Preparation toggles. There is no separate Preparation section. |
| Research | Learn, Explore & Learn | Section 2 |
| Reason & Relate | Reason, Relate, Reason and Relate | Section 3 |
| Record | Reflect & Record, Notebook | Section 4 |
| Project | Unit Project, Hands-On Project | Not used as a section. The Project toggle goes inside Record, for all phases. |
| Wrap-Up | Wrap Up, Review, Conclusion, Assessment | Exists in the LMS; never used. |
| Other | Additional, Extensions | Exists in the LMS; never used. |

### Modules (toggles inside a section)

- Each Toggle block directly inside a Section Heading 1 becomes a Module. Put module content inside the toggle's children.
- Variants: Append `' - <Variant Name>'` or `' (<Variant Name>)'` to the toggle title (e.g. 'Apply It - Hands On' or 'Apply It (Group)') to set variant_label while matching the base module.
- Directives inside a module toggle: `Audience: Teacher | Student`; `Estimated Time: <minutes>`; `Type: <module_slug>`. In Example Academy lessons Apply It is one toggle; only ACTIVITY blocks get Teacher and Student versions.
- **Module order:** Introduction: Learning Objectives → Preparation. Research: Learn It → Check It → Learn It → Apply It → Learn It → Review It. Reason & Relate: Bridge → Sources → Learn It → Media → Learn It → Prompts. Record: Project → Assignment (Lessons 4 and 8 only) → Lesson Quiz (Phases 2 and 3 only) → Lesson Game. Delete the ones a lesson doesn't get.

| Toggle title | Typical section | Notes |
| --- | --- | --- |
| Learning Objectives (Introduction module) | Introduction | No ALL-CAPS block heading. Put `Learning Objectives:` (numbered 1, 2, 3), then `Faith Connection:`, directly inside. The LMS v1 catalog calls this toggle Introduction with an `Academic Concept:` field. |
| Preparation (alias Materials) | Introduction | One toggle. `Instructions:`, `Apply It Supplies:` (one supply per bullet, with the activity it's for named after an em dash, e.g. Multiple colors of play dough — Make a Rock activity (Apply It)), optional `Optional Supplies:`, then `Printables:` (one per lesson, only if needed). |
| Printables | — | Retired for Example Academy lessons. Use the Printables field inside Preparation. |
| Learn It | Research / Reason & Relate | `Link:` and `Transcript:` (optional `Prop Notes:`) at the top. Transcripts are only what the teacher says. Reason & Relate Learn Its add `Audience: Student`. |
| Check It | Research | After the first Learn It: KNOWLEDGE CHECK, then NOTEBOOK. |
| Apply It | Research | One toggle. KNOWLEDGE CHECK, DISCUSSION, ACTIVITY (teacher + student versions), a nested `Explore` toggle with the VIDEO / EXPLORE LINK / EXPLORE options (each with a Block Title), LOOK FOR, NOTEBOOK, SHARE. |
| Review It | Research | Opens with LEARNING OBJECTIVES (same as the Introduction, word for word) and always has VOCABULARY. Phase 2/3: plus the Review Quiz toggle (three questions, one per objective, copied from the Lesson Quiz) and an optional ACTIVITY pair. Phase 1: three ACTIVITY blocks (one per objective, each with `Block Title:` at the top holding the number and a keyword, e.g. `Block Title: 1. Sediments`) and no Review Quiz. |
| Bridge | Reason & Relate | `Audience: Teacher`, then `Bridge Statement:` and `Instructions:`. |
| Sources | Reason & Relate | `Audience: Teacher`. 3–6 source blocks (SCRIPTURE, QUOTE, VIDEO, IMAGE, OTHER), at most two of any one type. |
| Media | Reason & Relate | `Audience: Student`, then `Title:`, `Instructions:`, `Link:`. Delete Media and the second Learn It if the script has no pause for media. |
| Prompts | Reason & Relate | `Reason:` (or `Relate:`) and `Reflect:`. Phase 1 adds `Audience: Teacher`; Phase 2/3 have no Audience line. |
| Project | Record | All phases. `Title:`, `Instructions:` (link), `Instructions richtext:`, `Workbook:`, `Printable:`, `Project Overview:`. |
| Assignment | Record | Lessons 4 and 8 only. Creates a graded or ungraded LMS assignment. |
| Lesson Quiz · Lesson Game | Record | Quiz containers. Lesson Quiz is Phases 2 and 3 only. See Quizzes below. |

### Blocks and fields (inside module toggles)

- Inside a module toggle, an ALL-CAPS line (e.g., 'DISCUSSION' or 'ACTIVITY (Hands On)') starts a new content block. Subsequent 'Label: value' lines populate that block's fields.
- Unlabeled paragraphs, bulleted lists, numbered lists, tables, callouts, quotes, or nested toggles immediately following a 'Label: value' line are appended to that same field until the next 'Label: value' line or ALL-CAPS block heading.
- **Every block name and field is its own text block.** Press Enter between lines, not Shift+Enter.
- **Variant labels on block headings go in parentheses**, e.g. `ACTIVITY (Option A, Competition)`, never after a dash. No colon inside an ALL-CAPS line.
- **No line inside a field may start like a label** (a sentence ending in a colon, or a few words then a colon). Use a period or dash instead.
- **Write fields, not loose notes, inside a toggle.** A line that is neither an ALL-CAPS block name nor a `Label: value` field stops the import.
- Block directives: `Recommended: yes`; `Audience: Teacher | Student`; `Estimated Time: <minutes>`; `Block Title: <custom title>`; `Type: <block_slug>`.

| Block heading | Fields (* = required) |
| --- | --- |
| (Implicit inside Learning Objectives / Introduction toggle) | Learning Objectives* (numbered 1, 2, 3), Faith Connection. LMS v1 field name: Academic Concept*. |
| (Implicit inside Preparation toggle) | Instructions, Apply It Supplies, Optional Supplies, Printables (one per lesson) |
| (Implicit inside Printables toggle) | Retired for Example Academy lessons. Use the Printables field in Preparation. |
| TEACHER VIDEO (or implicit at top of Learn It toggle) | Link, Transcript, Prop Notes |
| LEARNING OBJECTIVES | Learning Objectives*. First block in Review It; same objectives as the Introduction. |
| KNOWLEDGE CHECK | Review Question*, Follow Up, Possible Answers. Review It quiz-prep checks use `Block Title: Quiz Prep — Objective 1, Option A`. |
| DISCUSSION | Expand Learning*, Follow-up, Possible Answers & Instructions, Share Prompt |
| ACTIVITY | Title, Instructions*, Link, Teacher Notes (teacher version only), Answer Key (both versions, whenever there are answers), Online Accommodations (teacher version only). Written twice, back to back: `Audience: Teacher`, then `Audience: Student`. Online/Zoom notes go only in Online Accommodations. |
| EXPLORE | Block Title, Title, Instructions*, Link, Instructions 2, Link 2, Teacher Notes. Use `Estimated Time:` for how long it should take. |
| EXPLORE LINK | Block Title, Instructions, Link |
| VIDEO (Explore option) | Block Title, Instructions, Link, Link nonvideo |
| LOOK FOR | Prompt*, Instructions, Images, Image Key, Link |
| NOTEBOOK | Prompt* |
| SHARE | Prompt* |
| VOCABULARY | Vocabulary List (bulleted). Every Review It. |
| BRIDGE STATEMENT (or implicit inside Bridge toggle) | Bridge Statement*, Instructions |
| SCRIPTURE | Passage*, Reference*, Link |
| QUOTE | Quote*, Reference*, Link |
| VIDEO (source) | Title, Link*, Link nonvideo, Duration |
| IMAGE | Image*, Prompt, Link |
| OTHER | Block Title (what the source is: song, poem, article…), Title, Instructions*, Link |
| REASON PROMPTS (or implicit inside Prompts toggle) | Reason, Reflect |
| (Implicit inside Media toggle) | Title, Instructions, Link |
| PROJECT (or implicit inside Project toggle) | Title, Instructions (link), Instructions richtext, Workbook, Printable, Project Overview. LMS v1 also accepts Description, Materials, How This Builds Your Project, Rubric; not used in the Example Academy template. |
| ASSIGNMENT (or implicit inside Assignment toggle) | Title*, Key, Instructions*, Video, Resources, Points, Graded, Required, Resubmissions, Grade Levels, Submit, File Types (LMS v1 catalog). Example Academy: Key `[subject abbrev]_P#_U#_L4` or `L8`; Points Phase 1: 5 · Phase 2: 7 · Phase 3: 10; `Submit: file, text, video, link`; omit File Types. The older v1 enum and the dated Import Guide differ on accepted submission values; confirm this exact value in the LMS preview. |
| TEACHER TIPS | Content* |
| ANSWER KEY | Content* |
| PACING NOTE | Content* |

Field aliases, types, and image-field notes are in the full JSON below. If a block needs a field that isn't listed, flag it rather than inventing a label: an unknown label is kept but never displayed.

### Quizzes, games, and question banks

- Containers (Heading 2 or toggle): `Lesson Quiz` → quiz; `Class Game` / `Lesson Game` → class_game; `Question Bank` → bank_questions.
- **Example Academy placement:** Lesson Quiz (Phases 2 and 3 only) and Lesson Game are toggles inside Record. The Review Quiz is a toggle inside Review It (Phases 2 and 3 only). Phase 1 has no Lesson Quiz or Review Quiz.
- **Lesson Quiz settings, in order:** `Title: [subject abbrev] U# L# quiz [lesson name]` · `Blueprint: Lesson Quiz - Phase #` · `Status: draft` · `Fresh questions: yes` · `Max Attempts: 3`. Then a `### Research` band heading, then a Heading 3 per question type.
- **Review Quiz settings:** `Block Title: Review Quiz` · `Title: [subject abbrev] U# L# [lesson name] — Mini Quiz` · `Status: draft` · `Shuffle questions: no` · `Max attempts: unlimited` · `Reveal Answers: after each question` · `Instructions: This is an optional practice quiz to help you review. It has no effect on your grade.` Three questions, one per objective, copied from the Lesson Quiz.
- **Lesson Game settings:** `Title: [subject abbrev] U# L# game [lesson name]` · `Blueprint: Lesson Game - Phase #` · `Status: published` · `Multiplayer: yes`.
- Other quiz settings lines the LMS accepts: `Blueprint: <blueprint name>`; `Time Limit: <minutes>`; `Passing Score: <percent>`; `Max Attempts: <count>`; `Shuffle Questions: yes | no`; `Question Count: <count>`; `Scoring: highest | latest | average`.
- Bands: Heading 3 matching a band name ('Research', 'Reason & Relate') or per-question `Band: <name>` child line.
- Question types: Heading 3 specifying the question type: 'True / False', 'Multiple Choice', 'Matching' or 'Sequencing'. Fill in the Blank is no longer used in Example Academy lessons.
- Items: Each question is a numbered_list_item ('1. Question prompt text'). All options, answers, and metadata for that question are indented children of that numbered list item.
- **Explanation:** goes on its own `Explanation:` line directly under the `Answer:` line, never after an em dash on the Answer line.
- **Spiral:** first lessons of a unit have no Spiral questions.
- **True / False** (`tf`): `Answer: True` · `Explanation: [why]` · `Spiral: yes (optional)` · `Band: Research (optional if not under a Band Heading 3)` · `Points: 1 (optional)`
- **Multiple Choice** (`mc`): `a) First choice` · `b) Second choice` · `c) Third choice` · `d) Fourth choice` · `Answer: c) Third choice` · `Explanation: [why]`
- **Matching** (`matching`): `Bullet item per prompt: 'Divergent boundary -> ?'` · `Choices: Plates move apart · Plates collide · Plates slide past each other` (same order as the left column; the LMS shuffles them) · `Answer: Divergent boundary -> Plates move apart; Convergent boundary -> Plates collide; Transform boundary -> Plates slide past each other` · `Explanation: [why]`
- **Sequencing** (`ordering`): `Bullet items showing the items to order (shuffled display order)` · `Answer: Step 1 -> Step 2 -> Step 3 -> Step 4` · `Explanation: [why]`
- **Fill in the Blank** (`fill_blank`): **Not used in Example Academy lessons. Do not author.** LMS v1 syntax, kept for reference: Include '__' (double underscore) inside the numbered question prompt where the blank belongs. `Answer: lithosphere | tectonic plate` (pipe-separated accepted answers) · `Explanation: [why]`

## Full specification (JSON)

> ⚠️ **About the JSON below.** This is the LMS team's v1 spec, updated in place for the Example Academy Lesson template: quiz answers now use a separate Explanation line, Fill in the Blank is marked not used, sections and modules carry Example Academy placement notes, and new Example Academy fields and blocks (Learning Objectives, Printables, Online Accommodations, Instructions 2, Link nonvideo, Vocabulary List, EXPLORE LINK, Media, Check It, Review It, Review Quiz, Project link fields) are added with `"key": null` or `"slug": null` until the LMS team confirms them. The attached JSON file and the payload example are still the original v1.

Authoring specification:

```json
{
  "$comment": "Host LMS LMS Notion Lesson Structure & Import Specification. Give this JSON file to Notion AI or curriculum authors so they know (1) how to structure a Notion page for zero-error LMS import and (2) the exact JSON payload (schema_version: 1) produced by the LMS Notion parser.",
  "notion_authoring_specification": {
    "overview": "The LMS imports Notion pages by reading a strict 4-level visual hierarchy: (1) Header Zone above the first Section Heading 1, (2) Section Heading 1 blocks, (3) Module Toggle blocks inside Sections, and (4) ALL-CAPS Block Heading paragraphs followed by 'Label: value' fields inside Module Toggles.",
    "placeholder_rule": "Any value wrapped completely in square brackets like '[Course Name]' or '[100-150 word narrative]' is treated by the LMS parser as an unfilled template placeholder and skipped during import.",
    "header_zone": {
      "description": "Everything at the top of the Notion page BEFORE the first Section Heading 1 ('Introduction').",
      "title_rule": "The first Heading 1 ('# Lesson Title') sets the lesson title if it does not match a known section name; otherwise the Notion page title is used.",
      "metadata_lines": [
        {
          "pattern": "Course: <Course Name>",
          "maps_to": "lesson.course_title",
          "required_to_publish": false,
          "example": "Course: Earth Science"
        },
        {
          "pattern": "Course Slug: <course-url-slug>",
          "maps_to": "lesson.course_slug",
          "required_to_publish": true,
          "example": "Course Slug: earth-science"
        },
        {
          "pattern": "Unit <N>: <Unit Title> (or 'Unit: <N>')",
          "maps_to": "lesson.unit_number, lesson.unit_title",
          "required_to_publish": true,
          "example": "Unit 2: Dynamic Earth"
        },
        {
          "pattern": "Lesson <N>: <Lesson Title> (or 'Lesson: <N>')",
          "maps_to": "lesson.lesson_index, lesson.title",
          "required_to_publish": true,
          "example": "Lesson 3: Plate Boundaries"
        },
        {
          "pattern": "Lesson Slug: <lesson-url-slug>",
          "maps_to": "lesson.slug",
          "required_to_publish": false,
          "note": "Auto-derived from title if omitted.",
          "example": "Lesson Slug: plate-boundaries"
        },
        {
          "pattern": "Subtitle: <one-line subtitle>",
          "maps_to": "lesson.subtitle",
          "required_to_publish": false,
          "example": "Subtitle: How moving plates reshape continents and ocean floors"
        }
      ],
      "description_zone": {
        "heading": "### Lesson Description (Heading 3)",
        "content": "One or more paragraph blocks immediately following the Heading 3 become lesson.description (HTML)."
      },
      "banner_image_zone": {
        "heading": "### Lesson Image (Heading 3, optional)",
        "content": "The first Notion Image block anywhere in the Header Zone becomes the lesson banner (lesson.lesson_img)."
      }
    },
    "sections": {
      "notion_block_type": "heading_1",
      "description": "Top-level lesson phases. Use Heading 1 with one of the canonical titles below. Example Academy lessons use exactly four, in this order: Introduction, Research, Reason & Relate, Record. No dividers or extra headings between sections.",
      "allowed_sections": [
        {
          "title": "Introduction",
          "slug": "introduction",
          "aliases": [
            "Intro",
            "Overview",
            "Prep",
            "Preparation & Materials",
            "Materials & Prep"
          ],
          "ahs_use": "Section 1 of 4. Holds the Learning Objectives and Preparation toggles. There is no separate Preparation section."
        },
        {
          "title": "Research",
          "slug": "research",
          "aliases": [
            "Learn",
            "Explore & Learn"
          ]
        },
        {
          "title": "Reason & Relate",
          "slug": "reason_relate",
          "aliases": [
            "Reason",
            "Relate",
            "Reason and Relate"
          ]
        },
        {
          "title": "Record",
          "slug": "record",
          "aliases": [
            "Reflect & Record",
            "Notebook"
          ]
        },
        {
          "title": "Project",
          "slug": "project",
          "ahs_use": "Not used as a section. The Project toggle goes inside Record, for all phases.",
          "aliases": [
            "Unit Project",
            "Hands-On Project"
          ]
        },
        {
          "title": "Wrap-Up",
          "slug": "wrap_up",
          "ahs_use": "Exists in the LMS but never used in Example Academy lessons.",
          "aliases": [
            "Wrap Up",
            "Review",
            "Conclusion",
            "Assessment"
          ]
        },
        {
          "title": "Other",
          "slug": "other",
          "ahs_use": "Exists in the LMS but never used in Example Academy lessons.",
          "aliases": [
            "Additional",
            "Extensions"
          ]
        }
      ]
    },
    "modules": {
      "notion_block_type": "toggle (or heading_2)",
      "description": "Each Toggle block directly inside a Section Heading 1 becomes a Module. Put module content inside the toggle's children.",
      "ahs_module_order": {
        "Introduction": "Learning Objectives -> Preparation",
        "Research": "Learn It -> Check It -> Learn It -> Apply It -> Learn It -> Review It",
        "Reason & Relate": "Bridge -> Sources -> Learn It -> Media -> Learn It -> Prompts",
        "Record": "Project -> Assignment (Lessons 4 and 8 only) -> Lesson Quiz (Phases 2 and 3 only) -> Lesson Game"
      },
      "variant_syntax": "Append ' - <Variant Name>' or ' (<Variant Name>)' to the toggle title (e.g. 'Apply It - Hands On' or 'Apply It (Group)') to set variant_label while matching the base module.",
      "directives_inside_module_toggle": [
        "Audience: Teacher | Student  (sets module audience; Example Academy uses one Apply It toggle, and only ACTIVITY blocks get Teacher and Student versions)",
        "Estimated Time: <minutes>   (integer minutes, e.g. 'Estimated Time: 20')",
        "Type: <module_slug>         (explicitly binds a custom toggle title to a catalog module slug)"
      ],
      "catalog": [
        {
          "toggle_title": "Introduction",
          "slug": "introduction",
          "typical_section": "Introduction",
          "default_block_slug": "introduction",
          "notes": "Example Academy: the toggle is titled 'Learning Objectives'. No ALL-CAPS block heading; put 'Learning Objectives:' (numbered 1, 2, 3) and then 'Faith Connection:' directly inside the toggle. The LMS catalog field is 'Academic Concept:'; confirm with the LMS team that the importer maps the Learning Objectives toggle and field."
        },
        {
          "toggle_title": "Preparation",
          "aliases": [
            "Materials"
          ],
          "slug": "materials",
          "typical_section": "Introduction",
          "default_block_slug": "materials",
          "notes": "Example Academy: one toggle, second in Introduction. Put 'Instructions:', 'Apply It Supplies:' (one supply per bullet, with the activity it's for named after an em dash), optional 'Optional Supplies:', then 'Printables:' (one printable per lesson, only if needed) directly inside the toggle. No separate Printables toggle."
        },
        {
          "toggle_title": "Printables",
          "slug": "printables",
          "typical_section": "Not used in Example Academy lessons",
          "default_block_slug": "printables",
          "notes": "Retired for Example Academy lessons: use the 'Printables:' field inside the Preparation toggle instead. (The LMS still accepts 'For Students:', 'Resources:', 'For Teachers:', 'Resources 2:' here.)"
        },
        {
          "toggle_title": "Learn It",
          "slug": "know",
          "aliases": [
            "Know",
            "Watch & Learn",
            "Teacher Video"
          ],
          "typical_section": "Research / Reason & Relate",
          "default_block_slug": "teacher_video",
          "notes": "Put 'Link:' and 'Transcript:' (optional 'Prop Notes:') at the top of the toggle for the video. Transcripts are only what the teacher says, ready to copy and paste. Example Academy: Research has three Learn Its; the Reason & Relate Learn Its add 'Audience: Student'. The knowledge check after the first video goes in Check It."
        },
        {
          "toggle_title": "Apply It",
          "slug": "do",
          "aliases": [
            "Do",
            "Practice",
            "Hands-On"
          ],
          "typical_section": "Research",
          "default_block_slug": "activity",
          "notes": "Example Academy: one toggle (no separate Teacher and Student Apply It toggles). Contains KNOWLEDGE CHECK, DISCUSSION, ACTIVITY (written twice: 'Audience: Teacher' then 'Audience: Student'), a nested 'Explore' toggle holding the VIDEO / EXPLORE LINK / EXPLORE options (each with 'Block Title:'), LOOK FOR, NOTEBOOK and SHARE."
        },
        {
          "toggle_title": "Check It",
          "slug": null,
          "typical_section": "Research",
          "notes": "Example Academy: comes right after the first Learn It. Holds a KNOWLEDGE CHECK block, then a NOTEBOOK block. Confirm the catalog slug with the LMS team."
        },
        {
          "toggle_title": "Review It",
          "slug": null,
          "typical_section": "Research",
          "notes": "Example Academy: last module in Research. Opens with LEARNING OBJECTIVES (same objectives as the Introduction, word for word) and always has a VOCABULARY block. Phase 2/3: plus the Review Quiz toggle (three questions, one per objective, copied from the Lesson Quiz) and an optional ACTIVITY pair. Phase 1: three ACTIVITY blocks (one per objective, each with 'Block Title:' at the top holding the number and a keyword, e.g. 'Block Title: 1. Sediments') and no Review Quiz. Confirm the catalog slug with the LMS team."
        },
        {
          "toggle_title": "Bridge",
          "slug": "bridge",
          "aliases": [
            "Bridge Statement"
          ],
          "typical_section": "Reason & Relate",
          "default_block_slug": "bridge_statement",
          "notes": "Example Academy: starts with 'Audience: Teacher' (teacher view only), then 'Bridge Statement:' and 'Instructions:' directly inside the toggle."
        },
        {
          "toggle_title": "Sources",
          "slug": "sources",
          "aliases": [
            "Primary Sources",
            "Source Material"
          ],
          "typical_section": "Reason & Relate",
          "default_block_slug": null,
          "notes": "Example Academy: starts with 'Audience: Teacher'. Holds 3-6 ALL-CAPS source blocks ('SCRIPTURE', 'QUOTE', 'VIDEO', 'IMAGE', 'OTHER'), at most two of any one type."
        },
        {
          "toggle_title": "Media",
          "slug": null,
          "typical_section": "Reason & Relate",
          "notes": "Example Academy: sits between the two Reason & Relate Learn Its. 'Audience: Student', then 'Title:', 'Instructions:' and 'Link:'. If the script has no pause for media, delete Media and the second Learn It. Confirm the catalog slug and field keys with the LMS team."
        },
        {
          "toggle_title": "Prompts",
          "slug": "prompts",
          "aliases": [
            "Reason Prompts",
            "Relate",
            "Relate Prompts",
            "Discussion Prompts"
          ],
          "typical_section": "Reason & Relate",
          "default_block_slug": "reason_prompts",
          "notes": "Put 'Reason:' (or 'Relate:') and 'Reflect:' directly inside the toggle, optionally followed by 'NOTEBOOK' or 'SHARE' blocks. Example Academy: Phase 1 adds 'Audience: Teacher' (teacher view only); Phase 2/3 Prompts have no Audience line, so students see them too."
        },
        {
          "toggle_title": "Project",
          "slug": "project",
          "aliases": [
            "Unit Project"
          ],
          "typical_section": "Record",
          "default_block_slug": "project",
          "notes": "Example Academy: first toggle in Record, all phases. Put 'Title:', 'Instructions:' (link), 'Instructions richtext:', 'Workbook:', 'Printable:' and 'Project Overview:' directly inside. (The LMS also accepts 'Description:' and nested toggles 'Materials', 'Instructions', 'How This Builds Your Project' and 'Rubric'; not used in the Example Academy template.)"
        },
        {
          "toggle_title": "Assignment",
          "slug": "assignment",
          "aliases": [
            "Graded Assignment",
            "Student Assignment"
          ],
          "typical_section": "Record",
          "default_block_slug": "assignment",
          "notes": "Creates a graded or ungraded LMS assignment. Example Academy: Lessons 4 and 8 only, inside Record after Project. Use Submit: file, text, video, link and omit File Types; verify the Submit value in the LMS preview against the older v1 catalog."
        },
        {
          "toggle_title": "Activities",
          "slug": null,
          "typical_section": "Record",
          "notes": "Not used in Example Academy lessons; do not create an Activities toggle in Record."
        }
      ]
    },
    "blocks_and_fields": {
      "notion_block_type": "ALL-CAPS paragraph (or Heading 3 / Toggle) inside a Module toggle",
      "description": "Inside a module toggle, an ALL-CAPS line (e.g., 'DISCUSSION' or 'ACTIVITY (Hands On)') starts a new content block. Subsequent 'Label: value' lines populate that block's fields.",
      "ahs_authoring_rules": [
        "Every block name and field is its own text block: press Enter between lines, not Shift+Enter.",
        "Variant labels on block headings go in parentheses, e.g. 'ACTIVITY (Option A, Competition)', never after a dash. No colon inside an ALL-CAPS line.",
        "No line inside a field may start like a label (a sentence ending in a colon, or a few words then a colon). Use a period or dash instead.",
        "Inside a toggle, write fields, not loose notes. A line that is neither an ALL-CAPS block name nor a 'Label: value' field stops the import.",
        "If a block needs a field that is not in this catalog, flag it rather than inventing a label."
      ],
      "multi_paragraph_continuation_rule": "Unlabeled paragraphs, bulleted lists, numbered lists, tables, callouts, quotes, or nested toggles immediately following a 'Label: value' line are appended to that same field until the next 'Label: value' line or ALL-CAPS block heading.",
      "block_directives": [
        "Recommended: yes            (marks the block as ★ Recommended)",
        "Audience: Teacher | Student (overrides the block's audience)",
        "Estimated Time: <minutes>   (sets estimated minutes on the block)",
        "Block Title: <custom title> (sets block.title without colliding with the 'Title:' content field)",
        "Type: <block_slug>          (explicitly maps a custom heading to a block definition slug)"
      ],
      "catalog": [
        {
          "block_heading": "(Implicit inside Introduction toggle)",
          "ahs_note": "The Example Academy toggle is titled 'Learning Objectives' and uses 'Learning Objectives:' (numbered 1, 2, 3) in place of 'Academic Concept:', then 'Faith Connection:'. Confirm the importer mapping with the LMS team.",
          "slug": "introduction",
          "fields": [
            {
              "label": "Academic Concept",
              "key": "academic_concept",
              "type": "richtext",
              "required": true
            },
            {
              "label": "Faith Connection",
              "key": "faith_connection",
              "type": "richtext",
              "required": false,
              "aliases": [
                "Gospel Connection",
                "Spiritual Connection"
              ]
            }
          ]
        },
        {
          "block_heading": "(Implicit inside Preparation toggle)",
          "slug": "materials",
          "fields": [
            {
              "label": "Instructions",
              "key": "instructions",
              "type": "richtext",
              "required": false,
              "aliases": [
                "Prep Instructions",
                "Preparation",
                "Teacher Prep"
              ]
            },
            {
              "label": "Apply It Supplies",
              "key": "apply_it_supplies",
              "type": "richtext",
              "required": false,
              "aliases": [
                "Supplies",
                "Materials",
                "Required Supplies",
                "Required Materials"
              ]
            },
            {
              "label": "Optional Supplies",
              "key": "optional_supplies",
              "type": "richtext",
              "required": false,
              "aliases": [
                "Optional Materials"
              ]
            },
            {
              "label": "Printables",
              "key": null,
              "type": "richtext",
              "required": false,
              "note": "Example Academy: one printable per lesson, only if needed (replaces the separate Printables toggle). Confirm key with the LMS team."
            }
          ]
        },
        {
          "block_heading": "(Implicit inside Printables toggle)",
          "ahs_note": "Not used in Example Academy lessons. Use the Printables field in Preparation.",
          "slug": "printables",
          "fields": [
            {
              "label": "For Students",
              "key": "for_students",
              "type": "richtext",
              "required": false,
              "aliases": [
                "Student Printables",
                "Students"
              ]
            },
            {
              "label": "Resources",
              "key": "resources",
              "type": "url",
              "required": false,
              "aliases": [
                "Student Link",
                "Student Resource",
                "Link"
              ]
            },
            {
              "label": "For Teachers",
              "key": "for_teachers",
              "type": "richtext",
              "required": false,
              "aliases": [
                "Teacher Printables",
                "Teachers"
              ]
            },
            {
              "label": "Resources 2",
              "key": "resources_2",
              "type": "url",
              "required": false,
              "aliases": [
                "Teacher Link",
                "Teacher Resource",
                "Link 2"
              ]
            }
          ]
        },
        {
          "block_heading": "TEACHER VIDEO (or implicit at top of Learn It toggle)",
          "slug": "teacher_video",
          "fields": [
            {
              "label": "Link",
              "key": "video_url",
              "type": "url",
              "required": false,
              "aliases": [
                "YouTube URL",
                "Video URL",
                "Video",
                "URL"
              ]
            },
            {
              "label": "Transcript",
              "key": "transcript",
              "type": "richtext",
              "required": false,
              "aliases": [
                "Video Transcript"
              ]
            },
            {
              "label": "Prop Notes",
              "key": "prop_notes",
              "type": "richtext",
              "required": false,
              "aliases": [
                "Props",
                "Teacher Notes",
                "Notes"
              ]
            }
          ]
        },
        {
          "block_heading": "KNOWLEDGE CHECK",
          "slug": "knowledge_check",
          "aliases": [
            "CHECK FOR UNDERSTANDING",
            "QUICK CHECK"
          ],
          "fields": [
            {
              "label": "Review Question",
              "key": "review_question",
              "type": "richtext",
              "required": true,
              "aliases": [
                "Question",
                "Prompt"
              ]
            },
            {
              "label": "Follow Up",
              "key": "follow_up",
              "type": "richtext",
              "required": false,
              "aliases": [
                "Follow-up",
                "Follow-Up Question"
              ]
            },
            {
              "label": "Possible Answers",
              "key": "possible_answers",
              "type": "richtext",
              "required": false,
              "aliases": [
                "Answer",
                "Answers",
                "Sample Answers"
              ]
            }
          ]
        },
        {
          "block_heading": "DISCUSSION",
          "slug": "discussion",
          "fields": [
            {
              "label": "Expand Learning",
              "key": "expand_learning",
              "type": "richtext",
              "required": true,
              "aliases": [
                "Prompt",
                "Question",
                "Discussion Prompt",
                "Discussion Question"
              ]
            },
            {
              "label": "Follow-up",
              "key": "follow_up",
              "type": "richtext",
              "required": false,
              "aliases": [
                "Follow Up",
                "Follow-Up"
              ]
            },
            {
              "label": "Possible Answers & Instructions",
              "key": "possible_answers",
              "type": "richtext",
              "required": false,
              "aliases": [
                "Possible Answers",
                "Answers",
                "Teacher Notes",
                "Instructions"
              ]
            },
            {
              "label": "Share Prompt",
              "key": "share_prompt",
              "type": "richtext",
              "required": false,
              "aliases": [
                "Share"
              ]
            }
          ]
        },
        {
          "block_heading": "ACTIVITY",
          "slug": "activity",
          "aliases": [
            "HANDS-ON ACTIVITY",
            "GROUP ACTIVITY"
          ],
          "ahs_note": "Only ACTIVITY blocks get two versions. Write each activity twice, back to back, with the same heading and Title: first 'Audience: Teacher' (keeps Teacher Notes), then 'Audience: Student' (student-facing wording). Both keep the Answer Key whenever the activity has answers. Field order: Title, Instructions, Link, Teacher Notes (teacher version), Answer Key, Online Accommodations (teacher version only).",
          "fields": [
            {
              "label": "Title",
              "key": "title",
              "type": "string",
              "required": false,
              "aliases": [
                "Activity Title",
                "Name"
              ]
            },
            {
              "label": "Instructions",
              "key": "instructions",
              "type": "richtext",
              "required": true,
              "aliases": [
                "Directions",
                "Steps",
                "Procedure"
              ]
            },
            {
              "label": "Link",
              "key": "link",
              "type": "url",
              "required": false,
              "aliases": [
                "Resource",
                "URL",
                "Worksheet"
              ]
            },
            {
              "label": "Teacher Notes",
              "key": "teacher_notes",
              "type": "richtext",
              "required": false,
              "aliases": [
                "Notes",
                "Facilitation Notes",
                "Tips"
              ]
            },
            {
              "label": "Answer Key",
              "key": "answer_key",
              "type": "richtext",
              "required": false,
              "aliases": [
                "Answers",
                "Solution"
              ]
            },
            {
              "label": "Online Accommodations",
              "key": null,
              "type": "richtext",
              "required": false,
              "note": "Example Academy: last field of every teacher-version ACTIVITY; the student version has none. Anything about online or Zoom classes goes here, never in Instructions or Teacher Notes. Confirm key with the LMS team."
            }
          ]
        },
        {
          "block_heading": "EXPLORE",
          "slug": "explore",
          "aliases": [
            "EXPLORATION",
            "VIRTUAL LAB",
            "SIMULATION"
          ],
          "ahs_note": "Example Academy: Explore options sit inside a nested 'Explore' toggle in Apply It, one block line each, each with 'Block Title:'. Option types: VIDEO (Block Title, Instructions, Link, Link nonvideo), EXPLORE LINK (Block Title, Instructions, Link) and EXPLORE (Block Title, Instructions, Link, Instructions 2, Link 2). Mark how long it should take with 'Estimated Time:'.",
          "fields": [
            {
              "label": "Title",
              "key": "title",
              "type": "string",
              "required": false
            },
            {
              "label": "Instructions",
              "key": "instructions",
              "type": "richtext",
              "required": true
            },
            {
              "label": "Link",
              "key": "link",
              "type": "url",
              "required": false,
              "aliases": [
                "URL",
                "Resource"
              ]
            },
            {
              "label": "Instructions 2",
              "key": null,
              "type": "richtext",
              "required": false,
              "note": "Example Academy: what to look for in the second link. Confirm key with the LMS team."
            },
            {
              "label": "Link 2",
              "key": "link_2",
              "type": "url",
              "required": false,
              "aliases": [
                "Second Link",
                "Resource 2"
              ]
            },
            {
              "label": "Teacher Notes",
              "key": "teacher_notes",
              "type": "richtext",
              "required": false
            }
          ]
        },
        {
          "block_heading": "LOOK FOR",
          "slug": "look_for",
          "aliases": [
            "OBSERVE",
            "VISUAL ANALYSIS"
          ],
          "fields": [
            {
              "label": "Prompt",
              "key": "prompt",
              "type": "richtext",
              "required": true,
              "aliases": [
                "Question",
                "Look For"
              ]
            },
            {
              "label": "Instructions",
              "key": "instructions",
              "type": "richtext",
              "required": false
            },
            {
              "label": "Images",
              "key": "images",
              "type": "image",
              "required": false,
              "note": "Write 'Images:' on its own line and place a Notion Image block immediately below it."
            },
            {
              "label": "Image Key",
              "key": "image_key",
              "type": "image",
              "required": false,
              "note": "Write 'Image Key:' on its own line and place the annotated answer-key Notion Image block immediately below it."
            },
            {
              "label": "Link",
              "key": "link",
              "type": "url",
              "required": false
            }
          ]
        },
        {
          "block_heading": "NOTEBOOK",
          "slug": "notebook",
          "aliases": [
            "JOURNAL",
            "RECORD PROMPT"
          ],
          "fields": [
            {
              "label": "Prompt",
              "key": "prompt",
              "type": "richtext",
              "required": true,
              "aliases": [
                "Notebook Prompt",
                "Journal Prompt",
                "Instructions"
              ]
            }
          ]
        },
        {
          "block_heading": "SHARE",
          "slug": "share",
          "fields": [
            {
              "label": "Prompt",
              "key": "prompt",
              "type": "richtext",
              "required": true,
              "aliases": [
                "Share Prompt",
                "Instructions"
              ]
            }
          ]
        },
        {
          "block_heading": "BRIDGE STATEMENT (or implicit inside Bridge toggle)",
          "slug": "bridge_statement",
          "fields": [
            {
              "label": "Bridge Statement",
              "key": "bridge_statement",
              "type": "richtext",
              "required": true,
              "aliases": [
                "Statement",
                "Bridge"
              ]
            },
            {
              "label": "Instructions",
              "key": "instructions",
              "type": "richtext",
              "required": false,
              "aliases": [
                "Teacher Instructions",
                "Notes"
              ]
            }
          ]
        },
        {
          "block_heading": "SCRIPTURE",
          "slug": "scripture",
          "fields": [
            {
              "label": "Passage",
              "key": "passage",
              "type": "richtext",
              "required": true,
              "aliases": [
                "Text",
                "Verse",
                "Quote",
                "Scripture"
              ]
            },
            {
              "label": "Reference",
              "key": "reference",
              "type": "string",
              "required": true,
              "aliases": [
                "Citation",
                "Source",
                "Verse Reference"
              ]
            },
            {
              "label": "Link",
              "key": "link",
              "type": "url",
              "required": false,
              "aliases": [
                "URL"
              ]
            }
          ]
        },
        {
          "block_heading": "QUOTE",
          "slug": "quote",
          "fields": [
            {
              "label": "Quote",
              "key": "quote",
              "type": "richtext",
              "required": true,
              "aliases": [
                "Text",
                "Passage"
              ]
            },
            {
              "label": "Reference",
              "key": "reference",
              "type": "string",
              "required": true,
              "aliases": [
                "Attribution",
                "Author",
                "Source",
                "Citation"
              ]
            },
            {
              "label": "Link",
              "key": "link",
              "type": "url",
              "required": false,
              "aliases": [
                "URL"
              ]
            }
          ]
        },
        {
          "block_heading": "VIDEO",
          "slug": "video",
          "fields": [
            {
              "label": "Title",
              "key": "title",
              "type": "string",
              "required": false
            },
            {
              "label": "Link",
              "key": "link",
              "type": "url",
              "required": true,
              "aliases": [
                "URL",
                "YouTube URL",
                "Video URL"
              ]
            },
            {
              "label": "Link nonvideo",
              "key": null,
              "type": "url",
              "required": false,
              "note": "Example Academy: link to a non-embedded video (e.g. a conference talk page or an article with a video at the top). Confirm key with the LMS team."
            },
            {
              "label": "Duration",
              "key": "duration",
              "type": "string",
              "required": false,
              "aliases": [
                "Length",
                "Time"
              ]
            }
          ]
        },
        {
          "block_heading": "IMAGE",
          "slug": "image",
          "fields": [
            {
              "label": "Image",
              "key": "image",
              "type": "image",
              "required": true,
              "note": "Write 'Image:' and place a Notion Image block directly underneath."
            },
            {
              "label": "Prompt",
              "key": "prompt",
              "type": "richtext",
              "required": false,
              "aliases": [
                "Caption",
                "Description"
              ]
            },
            {
              "label": "Link",
              "key": "link",
              "type": "url",
              "required": false
            }
          ]
        },
        {
          "block_heading": "OTHER",
          "slug": "other_source",
          "ahs_note": "Example Academy: start with 'Block Title:' naming what the source is (song, poem, article...), then 'Title:' for the source's name.",
          "fields": [
            {
              "label": "Title",
              "key": "title",
              "type": "string",
              "required": false
            },
            {
              "label": "Instructions",
              "key": "instructions",
              "type": "richtext",
              "required": true,
              "aliases": [
                "Content",
                "Description",
                "Text"
              ]
            },
            {
              "label": "Link",
              "key": "link",
              "type": "url",
              "required": false
            }
          ]
        },
        {
          "block_heading": "REASON PROMPTS (or implicit inside Prompts toggle)",
          "slug": "reason_prompts",
          "fields": [
            {
              "label": "Reason",
              "key": "reason",
              "type": "richtext",
              "required": false,
              "aliases": [
                "Relate",
                "Reason Questions",
                "Questions"
              ]
            },
            {
              "label": "Reflect",
              "key": "reflect",
              "type": "richtext",
              "required": false,
              "aliases": [
                "Reflect Questions",
                "Reflection"
              ]
            }
          ]
        },
        {
          "block_heading": "PROJECT (or implicit inside Project toggle)",
          "ahs_fields": ["Title", "Instructions (link)", "Instructions richtext", "Workbook (link)", "Printable (link)", "Project Overview (link)"],
          "ahs_note": "The Example Academy template uses only ahs_fields. Confirm keys for Instructions richtext, Workbook, Printable and Project Overview with the LMS team.",
          "slug": "project",
          "fields": [
            {
              "label": "Title",
              "key": "title",
              "type": "string",
              "required": true
            },
            {
              "label": "Description",
              "key": "description",
              "type": "richtext",
              "required": false
            },
            {
              "label": "Materials",
              "key": "materials",
              "type": "richtext",
              "required": false,
              "note": "Can be a 'Materials:' line or a nested Toggle named 'Materials'."
            },
            {
              "label": "Instructions",
              "key": "instructions",
              "type": "richtext",
              "required": false,
              "note": "Can be an 'Instructions:' line or a nested Toggle named 'Instructions'."
            },
            {
              "label": "How This Builds Your Project",
              "key": "project_connection",
              "type": "richtext",
              "required": false,
              "note": "Can be a labeled line or a nested Toggle named 'How This Builds Your Project'."
            },
            {
              "label": "Rubric",
              "key": "rubric",
              "type": "richtext",
              "required": false,
              "note": "Can be a 'Rubric:' line or a nested Toggle named 'Rubric' containing a Notion table."
            }
          ]
        },
        {
          "block_heading": "ASSIGNMENT (or implicit inside Assignment toggle)",
          "slug": "assignment",
          "fields": [
            {
              "label": "Title",
              "key": "title",
              "type": "string",
              "required": true
            },
            {
              "label": "Key",
              "key": "key",
              "type": "string",
              "required": false,
              "note": "Stable slug identifier for the assignment; auto-derived from Title if omitted."
            },
            {
              "label": "Instructions",
              "key": "instructions",
              "type": "richtext",
              "required": true
            },
            {
              "label": "Video",
              "key": "video",
              "type": "url",
              "required": false
            },
            {
              "label": "Resources",
              "key": "resources",
              "type": "richtext",
              "required": false,
              "note": "Links or bullet list of downloadable resources."
            },
            {
              "label": "Points",
              "key": "points",
              "type": "integer",
              "required": false,
              "example": "Points: 20"
            },
            {
              "label": "Graded",
              "key": "graded",
              "type": "boolean",
              "required": false,
              "example": "Graded: yes"
            },
            {
              "label": "Required",
              "key": "required",
              "type": "boolean",
              "required": false,
              "example": "Required: yes"
            },
            {
              "label": "Resubmissions",
              "key": "resubmissions",
              "type": "boolean",
              "required": false,
              "example": "Resubmissions: yes"
            },
            {
              "label": "Grade Levels",
              "key": "grade_levels",
              "type": "string",
              "required": false,
              "example": "Grade Levels: 6-8, 9-12"
            },
            {
              "label": "Submit",
              "key": "submit",
              "type": "enum(text|file|both)",
              "required": false,
              "example": "Submit: both"
            },
            {
              "label": "File Types",
              "key": "file_types",
              "type": "string",
              "required": false,
              "example": "File Types: pdf, docx, jpg, png"
            }
          ]
        },
        {
          "block_heading": "LEARNING OBJECTIVES",
          "slug": null,
          "ahs_note": "First block in Review It. Repeats the Introduction's numbered objectives word for word. Confirm slug and key with the LMS team.",
          "fields": [
            {
              "label": "Learning Objectives",
              "key": null,
              "type": "richtext",
              "required": true
            }
          ]
        },
        {
          "block_heading": "VOCABULARY",
          "slug": null,
          "ahs_note": "Every Review It has one. Confirm slug and key with the LMS team.",
          "fields": [
            {
              "label": "Vocabulary List",
              "key": null,
              "type": "richtext",
              "required": false,
              "note": "A bulleted list of vocabulary terms from the lesson."
            }
          ]
        },
        {
          "block_heading": "EXPLORE LINK",
          "slug": null,
          "ahs_note": "Explore option for one article or webpage, inside the nested Explore toggle, with 'Block Title:'. Confirm slug and keys with the LMS team.",
          "fields": [
            {
              "label": "Instructions",
              "key": null,
              "type": "richtext",
              "required": false
            },
            {
              "label": "Link",
              "key": null,
              "type": "url",
              "required": false
            }
          ]
        },
        {
          "block_heading": "(Implicit inside Media toggle)",
          "slug": null,
          "ahs_note": "Reason & Relate Media toggle, 'Audience: Student'. Confirm slug and keys with the LMS team.",
          "fields": [
            {
              "label": "Title",
              "key": null,
              "type": "string",
              "required": false
            },
            {
              "label": "Instructions",
              "key": null,
              "type": "richtext",
              "required": false
            },
            {
              "label": "Link",
              "key": null,
              "type": "url",
              "required": false
            }
          ]
        },
        {
          "block_heading": "TEACHER TIPS",
          "slug": "teacher_note",
          "aliases": [
            "TEACHER NOTE",
            "TEACHER NOTES"
          ],
          "fields": [
            {
              "label": "Content",
              "key": "content",
              "type": "richtext",
              "required": true,
              "aliases": [
                "Note",
                "Tips",
                "Instructions"
              ]
            }
          ]
        },
        {
          "block_heading": "ANSWER KEY",
          "slug": "answer_key",
          "fields": [
            {
              "label": "Content",
              "key": "content",
              "type": "richtext",
              "required": true,
              "aliases": [
                "Answers",
                "Key"
              ]
            }
          ]
        },
        {
          "block_heading": "PACING NOTE",
          "slug": "pacing_note",
          "aliases": [
            "PACING"
          ],
          "fields": [
            {
              "label": "Content",
              "key": "content",
              "type": "richtext",
              "required": true,
              "aliases": [
                "Pacing",
                "Note"
              ]
            }
          ]
        }
      ]
    },
    "quizzes_and_games": {
      "containers": [
        {
          "heading_or_toggle": "Lesson Quiz (Heading 2 or Toggle)",
          "maps_to": "quiz"
        },
        {
          "heading_or_toggle": "Class Game / Lesson Game (Heading 2 or Toggle)",
          "maps_to": "class_game"
        },
        {
          "heading_or_toggle": "Question Bank (Heading 2 or Toggle)",
          "maps_to": "bank_questions"
        },
        {
          "heading_or_toggle": "Review Quiz (Toggle inside Review It, Phases 2 and 3 only)",
          "maps_to": null,
          "note": "Example Academy mini quiz: three questions, one per objective, copied from the Lesson Quiz. Confirm how the LMS maps it."
        }
      ],
      "ahs_placement": "Lesson Quiz (Phases 2 and 3 only) and Lesson Game are toggles inside Record, after Project and the optional Assignment. Phase 1 has no Lesson Quiz and no Review Quiz.",
      "ahs_lesson_quiz_settings": [
        "Title: [subject abbrev] U# L# quiz [lesson name]",
        "Blueprint: Lesson Quiz - Phase #",
        "Status: draft",
        "Fresh questions: yes",
        "Max Attempts: 3"
      ],
      "ahs_review_quiz_settings": [
        "Block Title: Review Quiz",
        "Title: [subject abbrev] U# L# [lesson name] — Mini Quiz",
        "Status: draft",
        "Shuffle questions: no",
        "Max attempts: unlimited",
        "Reveal Answers: after each question",
        "Instructions: This is an optional practice quiz to help you review. It has no effect on your grade."
      ],
      "ahs_lesson_game_settings": [
        "Title: [subject abbrev] U# L# game [lesson name]",
        "Blueprint: Lesson Game - Phase #",
        "Status: published",
        "Multiplayer: yes"
      ],
      "quiz_settings_lines": [
        "Title: <quiz title>",
        "Blueprint: <blueprint name>   (e.g. 'Blueprint: Standard 6-8 Lesson Quiz')",
        "Time Limit: <minutes>         (e.g. 'Time Limit: 15')",
        "Passing Score: <percent>      (e.g. 'Passing Score: 80%' or '80')",
        "Max Attempts: <count>         (e.g. 'Max Attempts: 2')",
        "Shuffle Questions: yes | no",
        "Question Count: <count>",
        "Scoring: highest | latest | average",
        "Status: draft | published",
        "Fresh questions: yes | no"
      ],
      "question_organization": {
        "band_heading_optional": "Heading 3 matching a band name ('Research', 'Reason & Relate') or per-question 'Band: <name>' child line.",
        "question_type_heading": "Heading 3 specifying the question type: 'True / False', 'Multiple Choice', 'Matching' or 'Sequencing'. Example Academy lessons no longer use 'Fill in the Blank'.",
        "question_item": "Each question is a numbered_list_item ('1. Question prompt text'). All options, answers, and metadata for that question are indented children of that numbered list item.",
        "explanation_rule": "The explanation goes on its own 'Explanation:' line directly under the 'Answer:' line, never after an em dash on the Answer line.",
        "spiral_rule": "First lessons of a unit have no Spiral questions."
      },
      "question_types": [
        {
          "heading_3": "True / False",
          "type_code": "tf",
          "indented_children_format": [
            "Answer: True",
            "Explanation: [why, on its own line directly under Answer]",
            "Spiral: yes (optional)",
            "Band: Research (optional if not under a Band Heading 3)",
            "Points: 1 (optional)"
          ]
        },
        {
          "heading_3": "Multiple Choice",
          "type_code": "mc",
          "indented_children_format": [
            "a) First choice",
            "b) Second choice",
            "c) Third choice",
            "d) Fourth choice",
            "Answer: c) Third choice",
            "Explanation: [why, on its own line directly under Answer]"
          ]
        },
        {
          "heading_3": "Matching",
          "type_code": "matching",
          "indented_children_format": [
            "Bullet item per prompt: 'Divergent boundary -> ?'",
            "Choices: Plates move apart · Plates collide · Plates slide past each other  (list in the same order as the left column; the LMS shuffles them)",
            "Answer: Divergent boundary -> Plates move apart; Convergent boundary -> Plates collide; Transform boundary -> Plates slide past each other",
            "Explanation: [why, on its own line directly under Answer]"
          ]
        },
        {
          "heading_3": "Sequencing",
          "type_code": "ordering",
          "indented_children_format": [
            "Bullet items showing the items to order (shuffled display order)",
            "Answer: Step 1 -> Step 2 -> Step 3 -> Step 4",
            "Explanation: [why, on its own line directly under Answer]"
          ]
        },
        {
          "heading_3": "Fill in the Blank",
          "ahs_status": "Not used in Example Academy lessons. Do not author.",
          "type_code": "fill_blank",
          "prompt_rule": "Include '__' (double underscore) inside the numbered question prompt where the blank belongs.",
          "indented_children_format": [
            "Answer: lithosphere | tectonic plate  (pipe-separated accepted answers)",
            "Explanation: [why, on its own line directly under Answer]"
          ]
        }
      ]
    }
  }
}
```

LMS import payload example (what the parser produces):

```json
{
  "lms_import_payload_example": {
    "schema_version": 1,
    "source": {
      "system": "notion",
      "page_id": "3b56ba6c-5a0d-8165-8b97-f35e2d9e8d91",
      "fetched_at": "2026-10-20T16:00:00Z"
    },
    "lesson": {
      "course_title": "Earth Science",
      "course_slug": "earth-science",
      "unit_number": 2,
      "unit_title": "Dynamic Earth",
      "lesson_index": 3,
      "title": "Plate Boundaries",
      "slug": "plate-boundaries",
      "subtitle": "How moving plates reshape continents and ocean floors",
      "description": "<p>Students investigate divergent, convergent, and transform plate boundaries and discover how Earth's tectonic system reflects order and purpose in Creation.</p>",
      "lesson_img": "image_slot_lesson_banner"
    },
    "sections": [
      {
        "slug": "introduction",
        "title": "Introduction",
        "position": 0,
        "modules": [
          {
            "slug": "introduction",
            "title": "Introduction",
            "variant_label": null,
            "audience": "both",
            "estimated_minutes": 5,
            "position": 0,
            "blocks": [
              {
                "slug": "introduction",
                "title": null,
                "audience": null,
                "is_recommended": false,
                "estimated_minutes": null,
                "position": 0,
                "fields": {
                  "academic_concept": "<p>Earth's lithosphere is divided into tectonic plates that interact along divergent, convergent, and transform boundaries.</p>",
                  "faith_connection": "<p>Just as tectonic forces build mountains and renew the crust according to divine laws, God uses pressure and movement in our lives to shape enduring spiritual strength.</p>"
                }
              }
            ]
          }
        ]
      },
      {
        "slug": "preparation",
        "title": "Preparation",
        "position": 1,
        "modules": [
          {
            "slug": "materials",
            "title": "Materials",
            "variant_label": null,
            "audience": "teacher",
            "estimated_minutes": 5,
            "position": 0,
            "blocks": [
              {
                "slug": "materials",
                "title": null,
                "audience": null,
                "is_recommended": false,
                "estimated_minutes": null,
                "position": 0,
                "fields": {
                  "instructions": "<p>Set out graham crackers and frosting on wax paper stations before class begins.</p>",
                  "apply_it_supplies": "<ul><li>Graham crackers (2 per student)</li><li>Whipped frosting (2 tbsp per station)</li><li>Wax paper</li></ul>",
                  "optional_supplies": "<ul><li>World physical map</li><li>Colored pencils</li></ul>"
                }
              }
            ]
          },
          {
            "slug": "printables",
            "title": "Printables",
            "variant_label": null,
            "audience": "both",
            "estimated_minutes": null,
            "position": 1,
            "blocks": [
              {
                "slug": "printables",
                "title": null,
                "audience": null,
                "is_recommended": false,
                "estimated_minutes": null,
                "position": 0,
                "fields": {
                  "for_students": "<p>Plate Boundary Observation Chart (1 copy per student)</p>",
                  "resources": "https://example.com/printables/plate-boundary-chart.pdf",
                  "for_teachers": "<p>Plate Boundary Teacher Answer Key</p>",
                  "resources_2": "https://example.com/printables/plate-boundary-key.pdf"
                }
              }
            ]
          }
        ]
      },
      {
        "slug": "research",
        "title": "Research",
        "position": 2,
        "modules": [
          {
            "slug": "know",
            "title": "Learn It",
            "variant_label": null,
            "audience": "both",
            "estimated_minutes": 15,
            "position": 0,
            "blocks": [
              {
                "slug": "teacher_video",
                "title": null,
                "audience": null,
                "is_recommended": false,
                "estimated_minutes": 8,
                "position": 0,
                "fields": {
                  "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                  "transcript": "<p>Welcome back! Today we are exploring where Earth's giant puzzle pieces meet...</p>",
                  "prop_notes": "<p>Hold up two foam blocks to demonstrate subduction and transform sliding.</p>"
                }
              },
              {
                "slug": "knowledge_check",
                "title": null,
                "audience": "teacher",
                "is_recommended": false,
                "estimated_minutes": 3,
                "position": 1,
                "fields": {
                  "review_question": "<p>What are the three primary types of tectonic plate boundaries?</p>",
                  "follow_up": "<p>Which boundary type creates new oceanic crust?</p>",
                  "possible_answers": "<p>Divergent, convergent, and transform boundaries. Divergent boundaries create new oceanic crust at mid-ocean ridges.</p>"
                }
              },
              {
                "slug": "discussion",
                "title": null,
                "audience": "teacher",
                "is_recommended": true,
                "estimated_minutes": 4,
                "position": 2,
                "fields": {
                  "expand_learning": "<p>Why doesn't Earth keep expanding if new crust is constantly forming at divergent boundaries?</p>",
                  "follow_up": "<p>Where does the older, denser crust go?</p>",
                  "possible_answers": "<p>Old crust is recycled back into the mantle at convergent subduction zones, keeping Earth's surface area balanced.</p>",
                  "share_prompt": "<p>Explain in your own words how divergent and convergent boundaries balance each other.</p>"
                }
              }
            ]
          },
          {
            "slug": "do",
            "title": "Apply It",
            "variant_label": "Hands On",
            "audience": "teacher",
            "estimated_minutes": 20,
            "position": 1,
            "blocks": [
              {
                "slug": "activity",
                "title": "Edible Plate Boundaries Lab",
                "audience": "teacher",
                "is_recommended": true,
                "estimated_minutes": 15,
                "position": 0,
                "fields": {
                  "title": "Edible Plate Boundaries Lab",
                  "instructions": "<ol><li>Spread a layer of frosting on wax paper to represent the asthenosphere.</li><li>Place two graham crackers side by side and slide them apart, together, and past each other.</li></ol>",
                  "link": "https://example.com/labs/edible-plates-guide.pdf",
                  "teacher_notes": "<p>Remind students to dip one cracker edge briefly in water before modeling continental-continental collision.</p>",
                  "answer_key": "<p>Pulling apart exposes frosting (mid-ocean ridge); pushing wet edges together folds upward (mountain range).</p>"
                }
              },
              {
                "slug": "look_for",
                "title": null,
                "audience": "both",
                "is_recommended": false,
                "estimated_minutes": 5,
                "position": 1,
                "fields": {
                  "prompt": "<p>Identify the mid-ocean ridge, trench, and volcanic arc in the diagram below.</p>",
                  "instructions": "<p>Compare the unlabelled diagram with your lab observations.</p>",
                  "images": "image_slot_look_for_1",
                  "image_key": "image_slot_look_for_key_1",
                  "link": "https://example.com/diagrams/subduction-zone"
                }
              }
            ]
          }
        ]
      },
      {
        "slug": "reason_relate",
        "title": "Reason & Relate",
        "position": 3,
        "modules": [
          {
            "slug": "bridge",
            "title": "Bridge",
            "variant_label": null,
            "audience": "both",
            "estimated_minutes": 3,
            "position": 0,
            "blocks": [
              {
                "slug": "bridge_statement",
                "title": null,
                "audience": null,
                "is_recommended": false,
                "estimated_minutes": null,
                "position": 0,
                "fields": {
                  "bridge_statement": "<p>Earth's crust is not static; God designed a dynamic planet whose moving plates recycle minerals, regulate climate, and sustain habitats for life.</p>",
                  "instructions": "<p>Read the Bridge Statement aloud and ask students to connect the lab model to the Scripture passage below.</p>"
                }
              }
            ]
          },
          {
            "slug": "sources",
            "title": "Sources",
            "variant_label": null,
            "audience": "both",
            "estimated_minutes": 7,
            "position": 1,
            "blocks": [
              {
                "slug": "scripture",
                "title": null,
                "audience": null,
                "is_recommended": true,
                "estimated_minutes": null,
                "position": 0,
                "fields": {
                  "passage": "<p>He set the earth on its foundations; it can never be moved. You covered it with the watery depths as with a garment; the waters stood above the mountains. But at your rebuke the waters fled, at the sound of your thunder they took to flight; they flowed over the mountains, they went down into the valleys, to the place you assigned for them.</p>",
                  "reference": "Psalm 104:5–8",
                  "link": "https://www.biblegateway.com/passage/?search=Psalm+104%3A5-8"
                }
              },
              {
                "slug": "quote",
                "title": null,
                "audience": null,
                "is_recommended": false,
                "estimated_minutes": null,
                "position": 1,
                "fields": {
                  "quote": "<p>Plate tectonics is the grand unifying theory of geology—revealing that every mountain range and ocean basin participates[...]</p>",
                  "reference": "Dr. John Tuzo Wilson, Geophysicist",
                  "link": null
                }
              }
            ]
          },
          {
            "slug": "prompts",
            "title": "Prompts",
            "variant_label": null,
            "audience": "both",
            "estimated_minutes": 10,
            "position": 2,
            "blocks": [
              {
                "slug": "reason_prompts",
                "title": null,
                "audience": null,
                "is_recommended": false,
                "estimated_minutes": null,
                "position": 0,
                "fields": {
                  "reason": "<ul><li>How does the recycling of crust at plate boundaries help keep Earth habitable over long periods?</li></ul>",
                  "reflect": "<ul><li>When have you experienced a 'convergent boundary' moment of pressure that ultimately helped you grow stronger?</li></ul>"
                }
              }
            ]
          }
        ]
      },
      {
        "slug": "record",
        "title": "Record",
        "position": 4,
        "modules": [
          {
            "slug": "assignment",
            "title": "Assignment",
            "variant_label": null,
            "audience": "student",
            "estimated_minutes": 15,
            "position": 0,
            "blocks": [
              {
                "slug": "assignment",
                "title": "Plate Boundary Field Sketch & Reflection",
                "audience": "student",
                "is_recommended": true,
                "estimated_minutes": 15,
                "position": 0,
                "fields": {
                  "title": "Plate Boundary Field Sketch & Reflection",
                  "key": "plate-boundary-field-sketch",
                  "instructions": "<p>Draw and label all three plate boundary types in your science notebook, then write a one-paragraph reflection connecting plate renewal to Psalm 104.</p>",
                  "video": null,
                  "resources": "<p><a href=\"https://example.com/printables/plate-boundary-chart.pdf\">Plate Boundary Observation Chart</a></p>",
                  "points": 20,
                  "graded": true,
                  "required": true,
                  "resubmissions": true,
                  "grade_levels": "6-8",
                  "submit": "both",
                  "file_types": "pdf, jpg, png"
                }
              }
            ]
          }
        ]
      },
      {
        "slug": "project",
        "title": "Project",
        "position": 5,
        "modules": [
          {
            "slug": "project",
            "title": "Project",
            "variant_label": null,
            "audience": "both",
            "estimated_minutes": 25,
            "position": 0,
            "blocks": [
              {
                "slug": "project",
                "title": "Dynamic Earth Relief Map — Milestone 2",
                "audience": "both",
                "is_recommended": false,
                "estimated_minutes": 25,
                "position": 0,
                "fields": {
                  "title": "Dynamic Earth Relief Map — Milestone 2",
                  "description": "<p>Add major plate boundary arrows and elevation features to your unit relief map.</p>",
                  "materials": "<ul><li>Unit base map board</li><li>Red, blue, and yellow modeling clay</li><li>Fine-tip permanent marker</li></ul>",
                  "instructions": "<ol><li>Mark divergent ridges in red clay.</li><li>Build convergent mountain chains and trenches in blue clay.</li><li>Draw transform fault arrows in yellow.</li></ol>",
                  "project_connection": "<p>This milestone adds the structural framework that explains why volcanoes and earthquakes cluster where you will plot them in Lesson 4.</p>",
                  "rubric": "<table><thead><tr><th>Criteria</th><th>Proficient (4)</th><th>Developing (2)</th></tr></thead><tbody><tr><td>Boundary Accuracy</td><td>All 3 boundary types accurately modeled and labeled</td><td>1–2 boundary types missing or mislabeled</td></tr></tbody></table>"
                }
              }
            ]
          }
        ]
      }
    ],
    "quiz": {
      "title": "Lesson Quiz",
      "settings": {
        "blueprint_name": "Standard 6-8 Lesson Quiz",
        "time_limit_minutes": 15,
        "passing_score_percent": 80,
        "max_attempts": 2,
        "shuffle_questions": true,
        "question_count": 5,
        "scoring_policy": "highest"
      },
      "questions": [
        {
          "type": "tf",
          "prompt": "<p>New oceanic crust is formed at divergent plate boundaries.</p>",
          "explanation": "Magma rises between separating plates at mid-ocean ridges and cools to form new oceanic crust.",
          "band": "Research",
          "is_spiral": false,
          "points": 1,
          "time_limit_seconds": null,
          "position": 0,
          "data": {
            "correct_answer": true
          }
        },
        {
          "type": "mc",
          "prompt": "<p>Which geological feature most commonly forms where a dense oceanic plate subducts beneath a continental plate?</p>",
          "explanation": "Subduction creates a deep ocean trench offshore and a volcanic mountain arc on the overriding continent.",
          "band": "Research",
          "is_spiral": false,
          "points": 1,
          "time_limit_seconds": null,
          "position": 1,
          "data": {
            "choices": [
              {
                "key": "a",
                "text": "A mid-ocean rift valley",
                "is_correct": false
              },
              {
                "key": "b",
                "text": "A deep ocean trench and volcanic arc",
                "is_correct": true
              },
              {
                "key": "c",
                "text": "A flat abyssal plain with no seismic activity",
                "is_correct": false
              },
              {
                "key": "d",
                "text": "A hot-spot island chain far from any plate edge",
                "is_correct": false
              }
            ]
          }
        },
        {
          "type": "matching",
          "prompt": "<p>Match each plate boundary type with the relative motion of its plates.</p>",
          "explanation": "Divergent plates move apart, convergent plates collide, and transform plates slide horizontally past each other.",
          "band": "Research",
          "is_spiral": false,
          "points": 3,
          "time_limit_seconds": null,
          "position": 2,
          "data": {
            "pairs": [
              {
                "left": "Divergent boundary",
                "right": "Plates move apart"
              },
              {
                "left": "Convergent boundary",
                "right": "Plates collide"
              },
              {
                "left": "Transform boundary",
                "right": "Plates slide past each other"
              }
            ],
            "distractors": []
          }
        },
        {
          "type": "ordering",
          "prompt": "<p>Place the stages of seafloor spreading in chronological order from earliest to latest.</p>",
          "explanation": "Magma wells up first, cools into new basaltic crust at the ridge crest, and is then pushed outward as newer magma rises.",
          "band": "Reason & Relate",
          "is_spiral": false,
          "points": 2,
          "time_limit_seconds": null,
          "position": 3,
          "data": {
            "items": [
              "Tectonic plates pull apart along a mid-ocean rift",
              "Magma rises from the asthenosphere into the gap",
              "Lava cools and solidifies into new oceanic basalt",
              "Older crust is pushed laterally away from the ridge crest"
            ]
          }
        },
        {
          "type": "fill_blank",
          "prompt": "<p>Earth's rigid outer shell, composed of the crust and uppermost mantle, is called the __.</p>",
          "explanation": "The lithosphere is the rigid outer layer broken into tectonic plates.",
          "band": "Research",
          "is_spiral": true,
          "points": 1,
          "time_limit_seconds": null,
          "position": 4,
          "data": {
            "accepted_answers": [
              "lithosphere"
            ]
          }
        }
      ]
    },
    "class_game": null,
    "bank_questions": [],
    "images": [
      {
        "slot": "image_slot_lesson_banner",
        "source_url": "https://example.com/images/plate-boundaries-banner.jpg",
        "caption": "Tectonic plate boundaries across the globe",
        "alt_text": "World map highlighting tectonic plate boundaries"
      },
      {
        "slot": "image_slot_look_for_1",
        "source_url": "https://example.com/images/subduction-unlabeled.png",
        "caption": "Unlabeled subduction zone diagram",
        "alt_text": "Cross-section of an oceanic plate subducting beneath a continental plate"
      },
      {
        "slot": "image_slot_look_for_key_1",
        "source_url": "https://example.com/images/subduction-labeled-key.png",
        "caption": "Labeled subduction zone answer key",
        "alt_text": "Cross-section of subduction zone with trench, ridge, and volcanic arc labeled"
      }
    ]
  }
}
```
