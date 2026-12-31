<!-- GENERATED -- DO NOT HAND-EDIT
path:          skills/stage-3/skill-3.2/spec/apply_it_student.md
generated_by:  migration/build_specs.py from migration/spec_plan.yaml

Several source documents serve this slot. They are
concatenated in authoring order and NOT merged
(decision D-4): each keeps its own heading and
source_page marker, so any sentence traces to one
Notion page and the drift check can still map each
segment to its live source.
-->

# stage-3-skill-3.2 — apply_it_student.md

---

## Step 3 — Check It, Apply It & Review It Core Format & Quality Spec (All Phases)

<!-- source_page: b16b1038-2276-4bc8-992b-c9ba507935f0 | blocks: 259 | fingerprint: ebccae5a2ee575439b171f449713aaaf56bdde59826a3e420cfa82fa24266d60 -->

> 🧭 This is the single source of truth for the Step 3 **lesson outline**, **block and category formats**, the **Activity pair**, **quality rules**, **retired/prohibited items**, and **phase adaptations**. It is binding in all three phases. [Step 3.1 — Check It, Apply It & Review It Options (All Phases)](https://app.notion.com/p/c62ab3b94fba43c1b18894061ef9b833) and [Step 3.2 — Cleanup, Activity Pairs & Preparation (All Phases)](https://app.notion.com/p/269e1225f82b465d9afdc37b60f9bc0b) each load this document in full, every run — never a summary, memory, or paraphrase. Where this document and any other document disagree about format, this document wins.

## 0. Lesson outline (fixed)

Every Lesson Plan uses this outline. The LMS importer depends on the block order and on the category order inside each block.

```javascript
HEADER ZONE
  # [Lesson Title]
  Course: [Course name, e.g. Humanities — Year 1: American Classics]
  Course Slug: [course-url-slug, e.g. american-classics-2 — pulled from previous units if they exist]
  Unit [N]: [Unit title without "Unit #", e.g. A Wrinkle in Time (label is Unit 2:)]
  Lesson [N]: [Full lesson title with cumulative course-relative number, e.g. A Time of Big Fears — What Was the Cold War? (label is Lesson 9:)]
  Lesson Slug: [lesson-url-slug with cumulative lesson number, e.g. hum-p2-u2-l9 (never changes once live; if none exists: subjectabbrev-p#-u#-l[cumulative#])]
  Subtitle: [one-line subtitle]
  ### Lesson Description
INTRODUCTION
  LEARNING OBJECTIVES  (Learning Objectives: field, numbered 1–3, then Faith Connection)
  MATERIALS          (Instructions → Apply It Supplies → Printables)
RESEARCH
  LEARN IT 1
  CHECK IT           FAITH HOOK → KNOWLEDGE CHECK → NOTEBOOK
  LEARN IT 2
  APPLY IT           FAITH HOOK → KNOWLEDGE CHECK → DISCUSSION → ACTIVITY → EXPLORE → LOOK FOR → NOTEBOOK
  LEARN IT 3
  REVIEW IT          Phase 2/3: LEARNING OBJECTIVES → ACTIVITY (optional) → VOCABULARY → REVIEW QUIZ
                     Phase 1:   LEARNING OBJECTIVES → ACTIVITY ×3 (one per objective) → VOCABULARY
REASON & RELATE
  BRIDGE             (Bridge Statement → Boilerplate Instructions)
  LEARN IT           (Reason & Relate Video Transcript; split into two at media break)
  APPLY IT           (2 block options per gospel source: DISCUSSION, ACTIVITY, LOOK FOR, EXPLORE, NOTEBOOK)
  LEARN IT           (only if media break)
RECORD
  PROJECT → ASSIGNMENT (Lesson 4/8 only) → LESSON QUIZ (Phase 2/3 only) → LESSON GAME
```

- **Header Zone** (above `# Introduction`): The lesson-title Heading 1, followed by `Course:` (e.g. `Humanities — Year 1: American Classics`), `Course Slug:` (e.g. `american-classics-2` — pulled from previous units if they exist), `Unit [N]:` (Unit title without "Unit #", e.g. `Unit 2: A Wrinkle in Time`), `Lesson [N]:` (full lesson title with cumulative course-relative number, e.g. `Lesson 9: A Time of Big Fears — What Was the Cold War?`), `Lesson Slug:` (e.g. `hum-p2-u2-l9`, never changes once live; if none exists: `[subjectabbrev]-p#-u#-l[cumulative#]`), `Subtitle:`, and `### Lesson Description` paragraph. In the LMS platform, lessons are numbered relative to the whole course (8 lessons per unit: Unit 1 = Lessons 1–8, Unit 2 = Lessons 9–16, Unit 3 = Lessons 17–24, Unit 4 = Lessons 25–32), so internal file names resetting per unit (like `P1_U2_L7`) become `Lesson 15: [Title]` and `Lesson Slug: hum-p1-u2-l15` (e.g. U3_L3 becomes Lesson 19).
- These are the lesson's sections, each an unnumbered Heading 1 with exactly this name, in this order: `# Introduction`, `# Research`, `# Reason & Relate`, `# Record`, per [Lesson template (final LMS import)](https://app.notion.com/p/3b56ba6c5a0d811ea0ede74e8d3eb408) and [LMS Notion Lesson Structure & Import Standard (v1)](https://app.notion.com/p/d74f0ca4ebd24da4ad1531932060055e). Every item inside a section is a toggle module. `# Introduction` holds the **Learning Objectives** toggle, then the **Materials** toggle. `# Reason & Relate` holds **Bridge** (Bridge statement + boilerplate instructions), **Learn It** (video transcript, split at media break if present), and **Apply It** (2 application block options per gospel source). There is no `# Preparation` section, no separate Preparation or Printables toggle, and no `# Project` section — the Project toggle sits first in `# Record` in every phase. The exact LMS skeleton lives in Step 5 §3.
- Valid Check It, Apply It, Explore, and Review It items, as well as working Explore links, may be migrated or copied directly from legacy lesson plans when available.
- Every lesson has exactly **three Learn It toggles and two breaks**. Lessons with four Learn It videos are merged first (Step 3.1 §1).
- Check It sits at Break 1, Apply It at Break 2, and Review It directly after Learn It 3.
- Each block uses only content taught in the Learn Its before it: Check It → Learn It 1; Apply It → Learn Its 1–2; Review It → Learn Its 1–3.
- Never add, remove, rename, or reorder blocks or categories.
- Lessons in an older format are converted to this outline by Step 3.1 §0, never mixed with it.

## 1. One version for every learner

There are no Teacher or Student modules. Every Check It, Apply It, and Review It item is written once and must pass the **both-audience test**: it works as written whether a teacher reads it aloud to a class or one student reads it alone at home.

- Address the learner as *you*. Do not assume a classroom, classmates, a partner, a family member, or a teacher is present.
- Write prompts, questions, and instructions as the exact words the learner reads or hears. Never put teacher directions such as *"Ask students…"* inside a field.
- The only audience-specific content in Check It, Apply It, and Review It is the **Activity pair** (§7).

## 2. Option counts (Step 3.1)

Every category with generated options gets **Option A** and **Option B**, ranked strongest first, unless the table says otherwise.

| Block | Category | Step 3.1 generates |
| --- | --- | --- |
| Introduction | Learning Objectives (three learning objectives) | Written by Step 1.1 — not an option |
| Check It | Faith Hook | A/B |
| Check It | Knowledge Check | A/B |
| Check It | Notebook | A/B |
| Apply It | Faith Hook | A/B (with Recommended Block) |
| Apply It | Knowledge Check | A/B |
| Apply It | Discussion | A/B |
| Apply It | Activity | A/B |
| Apply It | Explore | 4 unlettered `Instructions` lines, ranked |
| Apply It | Look For | 1 blank instructor placeholder |
| Apply It | Notebook | A/B |
| Review It | Learning Objectives | Copied word for word from the Introduction — not an option |
| Review It | Activity (Phase 2/3, optional) | A/B |
| Review It | Activity (Phase 1, one per objective) | A/B for each of the 3 objectives (6 options) |
| Review It | Vocabulary | Terms and definitions taught in the Learn Its — not an option |
| Review It | Review Quiz (Phase 2/3 only) | 3 draft questions pulled from the Lesson Quiz (one per objective) for LMS team review |
| Reason & Relate | Apply It | 2 block options per gospel source (DISCUSSION, ACTIVITY, LOOK FOR, EXPLORE, NOTEBOOK) |

Totals: **Phase 2/3** — Check It 6 · Apply It 15 · Review It 2 · **23 per lesson** (plus R&R Apply It options: 2 per source). **Phase 1** — Check It 6 · Apply It 15 · Review It 6 · **27 per lesson** (plus R&R Apply It options: 2 per source). The Materials toggle (in `# Introduction`) can hold boilerplate text and placeholders during generation and is finalized by the LMS team after activity selections. Valid options and links can be pulled from legacy lesson plans where they exist.

## 3. What each block is for

Learn It carries the lesson. Every academic and spiritual objective is taught completely in the Learn It scripts. Check It, Apply It, and Review It never deliver an objective on their own and never introduce a vital new term, definition, or fact. If a needed term was never taught in a Learn It, flag it back to Step 1.1.

- **Check It** confirms Learn It 1 landed and captures it in writing. Direct recall is allowed.
- **Apply It** answers only three questions: What burning questions and related ideas come to mind? Why does this matter to my life? How could I use it in daily life?
- **Review It** pulls the whole lesson together around the three learning objectives and the lesson vocabulary. In Phase 2/3, its Review Quiz (three Lesson Quiz questions) lets the learner practice before the Lesson Quiz. In Phase 1, it reviews each objective with an Activity and has no quiz.

### Apply It: rooted in, not repeating

Every Apply It idea is **same root, different branch**. It grows out of the Learn Its but does not re-teach them.

- **The lateral test.** Read the idea back. If *"This is just another way to teach the same thing"* fits, reject it.
- **The "what" test.** If the idea asks *what* was just learned, it is a Knowledge Check at best. Apply It asks how, why, when, where, what if, and who decides.
- A video about tectonic plates followed by another video about tectonic plates is a failure. A video about tectonic plates followed by the deepest trench on earth, the two men who went to the bottom of it, and the animals living there with no sunlight is the target.
- Never convert a Learn It prop demonstration into an Activity in any block. That demonstration is spent.

## 4. FAITH HOOK (Check It, Apply It)

The Faith Hook sits first in Check It and Apply It to prime students' reflection on the lesson's gospel principle before reaching Reason & Relate.

- **Check It Faith Hook:** A broad Socratic question or prompt exploring the gospel principle generally. Written in phase-appropriate, student-facing language, often opening with an inviting lead-in like *"Consider this…"* or *"As you learn about…"*.
  - Fields: `Prompt:` (the question).
- **Apply It Faith Hook:** A Socratic question applying the gospel principle directly to what students just learned in Learn Its 1–2.
  - Fields: `Prompt:` and `Recommended Block:` (teacher-facing only; lists the title of the recommended Reason & Relate Apply It activity).

## 5. KNOWLEDGE CHECK (Check It, Apply It)

- First field: `Review Question:`. Second field (optional): `Follow Up:`. Third field: `Possible Answers:`. There is no separate teacher answer field.
- Option A: a straight comprehension question on the block's core idea. Option B: a slightly harder question that holds two facts together or uses a concrete example the video did not name.
- **Review only.** Ask only about content the Learn Its before this block actually taught.

## 6. DISCUSSION (Apply It)

Discussion never reviews *what* was learned. Options A and B use two different angles from these six:

1. **How** — how would that actually get done, measured, built, proven?
2. **Why** — why is it this way and not some other way?
3. **When / where** — where else does this show up, and when does the rule break?
4. **What if** — remove one condition and reason forward.
5. **Who decides / who pays** — the human and economic side.
6. **Judgment call** — a genuine two-sided question with no clean answer.

Rules:

- At least one of the two prompts is a question where a well-informed adult could take either side.
- Every discussion carries a `Follow-up` question. `Expand Learning` and `Follow-up` are the exact words the learner hears or reads.
- Every prompt works for a class conversation and for one learner thinking or talking it through at home (§1).
- Answer guidance goes in `Possible Answers & Instructions:`, naming what strong thinking includes, including the second-order insight a strong thinker reaches on their own. Never write "Students should say…".
- Mining the Explore ideas for a discussion angle is encouraged.

## 7. NOTEBOOK (Check It, Apply It)

Option A and Option B are each one written reflection or capture prompt tied to the block's core idea and short enough to finish in a live lesson. In Check It, Notebook captures Learn It 1. In Apply It, it captures or extends Learn Its 1–2.

## 8. ACTIVITY (Apply It, Review It)

### Options (Step 3.1)

Options A and B in a block must use different formats. Label each option with one canonical format label. Only the Teacher version (with `Online Accommodations:`) is generated during initial option creation; Student-facing versions are crafted after the LMS team selects the activity. Valid options can be reused from legacy versions of the lesson plan.

- **(Competition)** — a game, race, or head-to-head challenge
- **(Bring Back)** — get up, go find something, bring it back
- **(Handout)** — something to fill out or complete on paper
- **(Experiment)** — a hands-on test with a result nobody knows in advance
- **(Build)** — construct or model something

Do not invent variants such as `(Game or competition)`. Phase 1 uses only **(Movement)** and **(Participation)** (§16.3).

In Phase 2/3, the optional Review It Activity reviews across all three Learn Its toward the learning objectives. In Phase 1, Review It has one Activity per objective, in objective order, each opening with a `Block Title:` field that holds the objective number and a keyword (for example, `Block Title: 1. Sediments`); Step 3.1 writes Option A and Option B for each. A Review It Activity may be more direct than an Apply It Activity, but it must still pass the thinking and condescension tests below.

### Activity pair (Step 3.2)

After the ID selects an Activity, Step 3.2 rewrites it as two consecutive Activities in the same slot. Each line is its own text block:

**ACTIVITY**

**Audience:** Teacher

**Title:** [activity title]

**Instructions:** [how a teacher runs it with a group, step by step]

**Link:** [the handout or worksheet, if there is one]

**Teacher Notes:** [setup notes and timing]

**Answer Key:** [the answers, if the activity has them]

**Online Accommodations:** [how a Zoom or online teacher may complete this activity]

**ACTIVITY**

**Audience:** Student

**Title:** [same activity title]

**Instructions:** [how one learner does it alone, every step spelled out]

**Link:** [the handout or worksheet, if there is one]

**Answer Key:** [the answers, if the activity has them]

- Both versions keep the same title, academic goal, and core task. Only the delivery changes. Never substitute a different activity.
- The Teacher version comes first. Each version has exactly one `Audience:` line, directly under its ACTIVITY heading.
- Fields go in this order: Title → Instructions → Link → Teacher Notes (Teacher version only) → Answer Key → Online Accommodations (Teacher version only). Omit Link when there is no handout or resource. Include Answer Key in **both** versions whenever the activity has answers.
- `Teacher Notes` is permanent LMS content in the Teacher version (setup and timing). It never appears in the Student version.
- A class Competition becomes a workable solo challenge or family interview in the Student version, with no substitute format label.
- Student instructions are normal sentences and short paragraphs and are fully self-contained — never assume the student already knows a step.

### Online accommodations

Every Activity option and every **Teacher** version of an Activity pair ends with an `Online Accommodations:` field holding a genuine, actionable accommodation (for example, how a solo student conducts the observation or how a Zoom teacher runs breakout interactions). It is the ACTIVITY's own field and always its last field. The Student version has no `Online Accommodations:` field. Anything about online or Zoom classes goes only in this field — never inside `Instructions`, `Teacher Notes`, or the Introduction. Never output placeholder text such as "Already home-based; runs unchanged."

### Phase appropriateness is non-negotiable

Get-up-and-move activities, games, and mini-competitions are welcome. They are also where the worst failures happen.

- **The condescension test.** "Sort four cards for the four layers of the earth — who can do it fastest?" is fine for K–2 and insulting for Phase 3. Reject any activity that is wrong by the phase's grade-band tolerance — three bands in Phase 3, two in Phase 2. In Phase 1 the failure runs the other way (§16.3).
- **The thinking test.** A competition is won by thinking, judgment, or precision — not by hand speed or by remembering the order of four labels.
- Calibrate to the phase's target learner (§16) internally. Do not output an `Age Calibration` field.
- **Media-dependent activities** include the direct media link in the Activity itself. If the option is really just "listen to X," reclassify it as Explore unless a genuine hands-on or movement task is built around the media.

## 9. EXPLORE (Apply It)

This is the rabbit hole. Explore is where curiosity goes after the video ends.

### Exact output format

Group every Explore item inside ONE nested toggle titled **Explore**, placed after Activity and before Look For. Each of the four ranked items starts with one block-type line — never a duplicated EXPLORE line — chosen by what the item links to:

- **VIDEO** — one video: `Block Title` → `Instructions` → `Link` (add `Link nonvideo:` for a video that cannot be embedded, such as an article with a video at the top).
- **EXPLORE LINK** — one article or webpage: `Block Title` → `Instructions` → `Link`.
- **EXPLORE** — two related links: `Block Title` → `Instructions` → `Link` → `Instructions 2` → `Link 2`.

Every item gets a short `Block Title:` — a few words naming the path, short enough to show without being cut off. **Each line is its own separate text block**, never one block with line breaks inside it. Do not include an `Image:` line. Provide working link options for each prompt by default (working links may be copied from legacy lesson plans where available).

> ⚠️ **Separate blocks are an importer requirement.** If the first item in the nested Explore toggle is a single text block holding the block type, Block Title, Instructions, and Link joined by line breaks (Shift+Enter), the importer reads the whole Explore toggle as a field and the import breaks. Write every Explore item — and every block name and field in every category — as its own separate text block.

Correct output looks like this (each line below is a separate block):

- Explore
  **EXPLORE LINK**

  **Block Title:** The Mariana Trench

  **Instructions:** Let's explore the Mariana Trench—the deepest oceanic trench in the world.

  **Link:** https://oceanexplorer.noaa.gov/okeanos/explorations/ex1605/background/trenches/welcome.html

  **VIDEO**

  **Block Title:** The Dive to the Bottom

  **Instructions:** Would you like to learn about Jacques Piccard and Don Walsh, the two people who reached the bottom?

  **Link:** https://www.youtube.com/watch?v=d_kS3kZ3Lto

  **EXPLORE**

  **Block Title:** Life Without Sunlight

  **Instructions:** Let's discover the rare animals that live there without sunlight.

  **Link:** https://ocean.si.edu/ocean-life/deep-sea/life-deep-sea

  **Instructions 2:** Now find out how they get food in total darkness.

  **Link 2:** https://www.whoi.edu/know-your-ocean/ocean-topics/ocean-life/deep-sea-biology/

  **EXPLORE LINK**

  **Block Title:** Mount St. Helens

  **Instructions:** Want to see how Mount St. Helens connects to the Cascadia subduction system?

  **Link:** https://www.usgs.gov/volcanoes/mount-st.-helens

Write each line as an inviting, concise, specific invitation that works read aloud or read alone.

### The seven Explore directions

1. **The story behind it** — who discovered it, invented it, or first figured it out
2. **Who it happened to** — the people affected, then and now
3. **How do we even know that?** — the instrument, the measurement, the evidence
4. **How do I do this myself?** — testable, doable, at-home
5. **Where does this show up in my life?** — the everyday object or place that runs on this
6. **The weird cousin** — the strange, extreme, or record-holding relative of the idea
7. **Who does this for a living?** — the job, the career, the day in the life

Rules:

- The four items use **at least three different directions**, none twice.
- Sequence at least two or three consecutive ideas so each naturally raises the next question. This is an internal quality rule; do not label it.
- **Real-world stories are a first-class direction, not a bonus.**
- Obscure is good. Loosely related is fine. The only failure is *related but redundant*.
- **Curiosity is not grade-banded.**

## 10. LOOK FOR (Apply It)

Apply It carries one unlettered **LOOK FOR** block in its category-order position. Check It and Review It have none. Generate this exact blank placeholder in all three phases:

**LOOK FOR**

**Prompt:** [To be added by instructor]

**Images:**

**Image Key:**

Leave `Images:` and `Image Key:` as empty labels; the instructor pastes pictures directly under them, and nothing else goes under either label. Do not add hunt tasks, examples, timers, image prompts, Teacher Notes, Answer Key, Follow-up, Link, or answer-key toggles. A blank Look For creates no Preparation requirement. Do not overwrite existing instructor-authored Look For content unless the ID explicitly requests it.

## 11. LEARNING OBJECTIVES (Introduction, Review It)

- **Introduction:** Step 1.1 writes a bold `Learning Objectives:` label in the **Learning Objectives** toggle (the first toggle in `# Introduction`), followed by exactly three numbered learning objectives (1, 2, 3), then the Faith Connection. Each bullet is one detailed, measurable objective aligned to top state standards (Step 1.1 §9).
- **Review It:** LEARNING OBJECTIVES is the first block in Review It in every phase. Step 3.1 copies the three numbered objectives word for word, in order, into a `Learning Objectives:` field under the bold **LEARNING OBJECTIVES** block name. Each objective is its own numbered item.
- Never reword, merge, add, or drop an objective. The Review It copy is identical to the Introduction.
- Models: [Lesson Plan (GEOL): P3_U2_L9 - Minerals](https://app.notion.com/p/a22c75dfcf1f49f7aec9781235fb4304) (science) and [Lesson Plan (HUM): P1_U2_L1 - Meet the Author and a Dark and Stormy Night](https://app.notion.com/p/3d86ba6c5a0d8104826bcbb80dd4e6be) (humanities).
- If the Introduction still uses an `Academic Concept:` label, has an old one-sentence Academic Concept, uses bullets instead of numbers, sits in a toggle titled Introduction, or does not have three objectives, Step 3.1 converts it (Step 3.1 §0). Step 1.1 owns the objectives; Step 3 only copies or converts them.

## 12. VOCABULARY and REVIEW QUIZ (Review It)

### VOCABULARY (all phases)

Step 3.1 writes one VOCABULARY block in Review It, after LEARNING OBJECTIVES and any Review It Activity. It contains key vocabulary terms taught in the lesson along with their definitions, grouped by the learning objective they relate to. Each line is its own text block:

**VOCABULARY**

**Vocabulary List:**

<u>**Objective 1 Terms**</u>

- [term taught in a Learn It relating to Objective 1] — [definition as taught in the lesson]
- [next term] — [definition]

<u>**Objective 2 Terms**</u>

- [term taught in a Learn It relating to Objective 2] — [definition as taught in the lesson]
- [next term] — [definition]

<u>**Objective 3 Terms**</u>

- [term taught in a Learn It relating to Objective 3] — [definition as taught in the lesson]
- [next term] — [definition]

Rules:

- List only terms and definitions that the lesson's Learn It scripts actually teach, one term and definition per bullet, in the order taught.
- Never add a term the Learn Its did not teach. If a needed term is missing, flag it back to Step 1.1 (§3).

### REVIEW QUIZ (Phase 2/3 only)

The Review Quiz is a nested toggle titled **Review Quiz**, the last item in Review It. For Phase 2/3, it is populated with three draft questions pulled from the Lesson Quiz bank — one per objective, in objective order — with their answers and explanations, formatted for LMS review and editing. Its settings lines come first, each its own block:

**Block Title:** Review Quiz

**Title:** [subject abbrev] P# U# L[cumulative#] [lesson name (abbreviated to one or two words if longer)] — Mini Quiz

*Note:* Lesson numbers in titles always use cumulative course-relative numbering (8 lessons per unit: Unit 1 = L1–8, Unit 2 = L9–16, Unit 3 = L17–24, Unit 4 = L25–32). For example, Phase 2 Unit 2 Lesson 2 uses `P2 U2 L10`.

**Status:** draft

**Shuffle questions:** no

**Max attempts:** unlimited

**Reveal Answers:** after each question

**Instructions:** This is an optional practice quiz to help you review. It has no effect on your grade.

- Steps 3.1 and 3.2 do not write or require a Review Quiz. Its absence before Step 5 is expected.
- **Phase 1 has no Review Quiz and no quiz prep block.** That is expected, never an error.
- Quiz Preparation blocks and quiz-prep KNOWLEDGE CHECKs are retired in every phase (§14).

## 13. Materials toggle (Step 3.2) and Project shell (Step 3.1)

### Materials toggle

Inside `# Introduction`, directly after the Learning Objectives toggle, sits one **Materials** toggle. There is no `# Preparation` section and no separate Preparation or Printables toggle. Step 3.2 writes it after cleanup, using only final selected Check It, Apply It, and Review It content — including both Activity versions and every `Online Accommodations` field. Its fields, in order, each its own text block:

**Instructions:** *Every lesson requires basic supplies such as paper and pencils. The following are additional materials used in activities for this lesson. Your final customized lesson may reduce the supplies needed.*

**Apply It Supplies:**

- [one supply — activity it's for]
- [next supply — activity it's for]

**Printables:**

- [the one printable — one sentence on what it is and which activity uses it]

Rules:

- `Instructions:` is always exactly the italic sentence above. Never add a line about Optional Supplies or Recorded Teacher demos.
- `Apply It Supplies:` — one supply per bullet. Split an activity's supplies into separate bullets and name the activity after an em dash, for example `Paper cups — Sink or Float activity`, so teachers are not overwhelmed. Add quantity only when it matters, and mark `(Teacher)` or `(Student)` when only one Activity version needs the item. Deduplicate. If nothing beyond paper and pencil is needed, leave the field empty. Do not include links to images used in the modules.
- `Printables:` — at most **one printable per lesson**, and only when the final content needs it; otherwise omit the field. Never make a separate answer-key version of a handout; an Activity's answers go in that ACTIVITY's `Answer Key` field.
- Never include Learn It filming props (Step 2 owns those on the Props page), Recorded Teacher demo materials, Reason & Relate items, discarded options, or blank Look For placeholders. Flag an implied but unclear item for the ID instead of inventing one.

### Project shell

Step 3.1 writes one **Project** toggle as the **first** toggle in `# Record`, in every phase. IDs fill the values in platform. Its fields, in order, each its own text block, with no Worksheet field:

**Title:** [unit/master project title]

**Instructions:** [https://… optional link for this step of the project]

**Instructions richtext:** [optional written instructions for this step of the project]

**Workbook:** [https://… link to the student workbook (downloadable)]

**Printable:** [https://… link to a printable version of the student workbook]

**Project Overview:** [https://… link to a video or calendar covering each step of the project]

## 14. Audience line

Within Check It, Apply It, and Review It, only the two versions of each Activity carry an `Audience:` line (§7). No other block in those modules carries one. (Reason & Relate module Audience lines are set in Step 5 §3.) The Audience line is permanent LMS content, never stripped during cleanup.

## 15. Retired and prohibited

- **Apply It (Teacher) and Apply It (Student) modules**, **Share Prompt**, and **block-level Audience lines** outside the Activity pair are retired.
- A `# Preparation` section, separate **Materials** and **Printables** toggles, a `# Project` section, and an Introduction-module toggle titled **Introduction** are retired. `# Introduction` holds the Learning Objectives and Materials toggles; the Project toggle sits first in `# Record` in every phase (§13).
- **Quiz Preparation** blocks and quiz-prep KNOWLEDGE CHECKs are retired in every phase. Phase 2/3 Review It uses VOCABULARY and the Review Quiz; Phase 1 uses VOCABULARY and one Activity per objective (§12).
- Bulleted learning objectives are replaced by numbered objectives (§11).
- A nested toggle titled **EXPLORE** with repeated EXPLORE lines, and Explore items without a `Block Title:`, are retired (§9).
- **Essential Question Connection** is retired.
- The `Academic Concept:` label and the old one-sentence **Academic Concept** are replaced by the `Learning Objectives:` field holding three learning-objective bullets (§10).
- Any retired item found on a lesson is converted or deleted by Step 3.1 §0 (or removed in Step 3.2 cleanup), never kept.
- **Image field in Explore** is retired (no images uploaded).
- **Timers in Look For prompts** are prohibited.
- **"Check Yourself"** is replaced by `Possible Answers`.
- Unlabeled italic online-accommodation lines at the end of `Instructions`, and any online or Zoom notes inside Instructions or Teacher Notes, are retired. Every Activity option and Teacher version uses the `Online Accommodations:` field (§7); Student versions have none.
- [history.com](http://history.com) is a banned source.
- Maps and spatial resources are capped at four per unit.
- No block quotes in importable content. Every line must be a labeled field.
- **One block per line.** Every ALL-CAPS block name and every `Label: value` field is its own text block. Never join them with line breaks (Shift+Enter).

## 16. Grade-level adaptations by phase

### 16.1 Phase 3 — Grades 6–8 (Reasoning phase)

- Write to a **thirteen-year-old**. Assume real reasoning capacity.
- An idea that would be **wrong by three grade bands** is rejected.
- Activity labels: the five canonical labels in §7.

### 16.2 Phase 2 — Grades 3–5 (Connection phase)

- Write to a **ten-year-old**. Language target **650–850L**.
- An idea that would be **wrong by two grade bands** is rejected.
- Activity labels: the five canonical labels in §7.

### 16.3 Phase 1 — Grades K–2 (Observation phase)

- Target learner: 6–7 years old. Mr. Rogers standard. 200–400L. Sentences of 8 words or fewer by default, 12 max.
- Knowledge Check: `Review Question` and `Possible Answers`.
- Activity: only **(Movement)** and **(Participation)**.
- Every Activity option and Teacher version ends with an `Online Accommodations:` field; Student versions do not.
- Review It: LEARNING OBJECTIVES → three ACTIVITY blocks (one per objective, each opening with `Block Title:` holding the number and a keyword, e.g. `Block Title: 1. Sediments`; Option A/B for each in Step 3.1) → VOCABULARY. **No Review Quiz and no quiz prep block — expected, never an error.**

---

## Step 3.2 — Cleanup, Activity Pairs & Preparation (All Phases)

<!-- source_page: 269e1225-f82b-465d-9afd-c37b60f9bc0b | blocks: 50 | fingerprint: bb93859af1275071ea004bb73fff1819f13844eaf8a684854a9171fd5699237c -->

> 🧭 This document governs **Step 3.2** — the LMS Dev Team / ID review, adaptation, and cleanup guide for finalizing Step 3 options and activities. Load this document **and** [Step 3 — Check It, Apply It & Review It Core Format & Quality Spec (All Phases)](https://app.notion.com/p/b16b103822764bc8992bc9ba507935f0) in full before writing or editing. The Core spec holds the Activity pair template (§8), Review It VOCABULARY and Review Quiz rules (§12), and Material toggle rules (§13). Where the two disagree about a Step 3.2 process rule, this document wins; where they disagree about format, the Core spec wins.

## What Step 3.2 owns (LMS Team review & adaptation)

1. Selection and cleanup of Check It, Apply It, and Review It options from generated option banks
2. Authoring the **Activity pair** (Teacher + Student) for each selected Activity, following Core spec §8 fields in order; the Teacher version ends with `Online Accommodations:` and the Student version has none
3. Checking and verifying working `Explore` links (or finding links where needed)
4. A final check of Review It: LEARNING OBJECTIVES and VOCABULARY with definitions in every phase; Review Quiz draft questions reviewed and finalized (Phase 2/3)
5. Finalizing the **Materials** toggle inside `# Introduction` from the selected activities: `Instructions:`, `Apply It Supplies:`, and, only when needed, `Printables:` (one printable max)

## Workflow context & non-blocking execution

In the full-draft generation pipeline, Steps 3.1, 4, and 5 can execute as an initial automated pass to create all draft modules (option banks, quizzes, game/assignment toggles, header).

Step 3.2 is performed during the **LMS Dev Team / ID review and polish pass**. Step 4 (Assessment Generation) derives its questions directly from the approved Step 2 Learn It scripts and does not need to wait for Step 3.2 activity selections to be completed.

> 📌 **Activity Selection & Adaptation:** At Step 3.2, the LMS reviewer reviews the generated Teacher activity options, selects the preferred one, and crafts its paired Student-facing adaptation. Discarded option banks are deleted or condensed.

> 🔎 **Explore Links & Verification:** The reviewer checks that all Explore items have valid, working links and clean titles.

## Procedure

1. **Confirm only ID-selected content remains** in every block. Remove any discarded option still on the page; if the ID already condensed the A/B banks, there is nothing to remove — verify and move on.
2. **Strip working labels:** option identifiers (`Option A`, `Option B`, `Objective # — Option A/B`) and every Activity format label. Preserve titles and content.
3. **Review It:** confirm it opens with LEARNING OBJECTIVES and has a VOCABULARY block listing only terms taught in the Learn Its. Delete any Quiz Preparation block or quiz-prep KNOWLEDGE CHECK in any phase. Phase 2/3: the Activity is optional and the Review Quiz is left for Step 5. Phase 1: confirm one selected Activity per objective, each opening with `Block Title:` holding the number and a keyword (`Block Title: 1. Keyword`); if an objective has zero or two, stop for the ID. Phase 1 has no Review Quiz or quiz prep — never flag that.
4. **Activity pairs:** rewrite each selected Activity in Apply It and Review It as the Teacher + Student pair in Core spec §7, in the same slot. Same title, academic goal, and core task; only the delivery changes. Fields go in order: Title → Instructions → Link → Teacher Notes (Teacher version only) → Answer Key (both versions, whenever the activity has answers) → `Online Accommodations:` (Teacher version only; the Student version has no Online Accommodations field). Move any online or Zoom text out of Instructions or Teacher Notes, and convert any unlabeled italic accommodation line, into the Teacher version's `Online Accommodations:` field. Delete an `Online Accommodations:` field from any Student version.
5. **Audience lines:** only the two Activity versions carry one. Remove any leftover block-level Audience line.
6. **Learning Objectives:** confirm Review It's LEARNING OBJECTIVES copy still matches the Learning Objectives toggle's numbered objectives word for word. If the field is still labeled `Academic Concept:`, relabel it `Learning Objectives:`; if the toggle is titled `Introduction`, retitle it `Learning Objectives`; if the objectives are bulleted, number them 1, 2, 3 — all without changing the wording. If the Review It copy does not match, recopy from the Introduction; never reword.
7. **Materials toggle:** write it per Core spec §12, inside `# Introduction`, directly after the Learning Objectives toggle: the fixed italic `Instructions:` line, then `Apply It Supplies:` (one supply per bullet, with the activity it's for named after an em dash, e.g. `Paper cups — Sink or Float activity (Apply It)`), then `Printables:` only when the final content needs a printable — at most one per lesson. If it is missing, create it there. If a legacy Printables toggle or `# Preparation` section exists, delete it (and the empty `# Preparation` heading) and write the Materials toggle from final selections. Never create a `# Materials` section, a separate Materials toggle, or a Printables toggle. Delete any leftover materials or printables content not written from final selections, without carrying it over. Never create a second Preparation toggle.
8. **Project shell:** confirm the Project toggle is the first toggle in `# Record` in every phase, with the Core spec §12 fields. If a `# Project` section exists, move the toggle into `# Record` and delete the heading.

## Preserve approved cross-lesson project dependencies

When a selected item produces an artifact explicitly needed by a later lesson, preserve that artifact, its destination when specified, and its purpose in both Activity versions. If the selections omit an approved prerequisite artifact, or its destination is unclear, pause that item for the ID rather than inventing a fix.

## ID review gate (after Step 3.2)

Confirm:

- Only selected content remains, with all option identifiers and format labels stripped
- Every selected Activity has a Teacher and a Student version with the same title and academic goal
- Review It has LEARNING OBJECTIVES and VOCABULARY, and no Quiz Preparation block (Phase 1: one Activity per objective)
- Review It's Learning Objectives match the Introduction's numbered objectives word for word
- No old-format content remains
- Apply It Supplies is accurate, complete, one supply per bullet, and excludes filming props and discarded options
- Printables (if any) holds one printable with a one-sentence description

## Handoff

Upon completion of Step 3.2 review and adaptation, the lesson plan has verified activity pairs, confirmed explore links, accurate supplies, and finalized assessments ready for LMS platform import. No step creates a separate Lesson Prep page.

## Self-check before delivering

- [ ] No discarded options remain; all option identifiers and Activity format labels removed
- [ ] Every selected Activity is a Teacher + Student pair (Teacher first), each with one `Audience:` line, the same title, fields in order (Title → Instructions → Link → Teacher Notes (Teacher only) → Answer Key → Online Accommodations (Teacher only)), an Answer Key in both versions whenever there are answers, an actionable `Online Accommodations:` field in the Teacher version and none in the Student version — no online or Zoom text in Instructions or Teacher Notes
- [ ] Student Activity instructions are self-contained and spell out every step
- [ ] No other item has an Audience line or a Teacher/Student split
- [ ] Review It has LEARNING OBJECTIVES (first) and VOCABULARY; no Quiz Preparation block in any phase; Phase 1 has one Activity per objective and no quiz (expected)
- [ ] Review It's LEARNING OBJECTIVES match the Introduction's numbered objectives word for word
- [ ] No old-format content remains (Teacher/Student modules, Share Prompts, Recommended lines, block-level Audience lines, a separate `# Preparation` section, Printables toggles, a `# Project` section, Quiz Preparation, `Academic Concept:` labels, unlabeled italic accommodation lines)
- [ ] The Materials toggle inside `# Introduction` (directly after the Learning Objectives toggle) has the fixed `Instructions:` line and `Apply It Supplies:` with one supply per bullet and the activity it's for named after an em dash, deduplicated, with `(Teacher)`/`(Student)` marks where needed
- [ ] `Printables:` appears only when needed and lists at most one printable with a one-sentence description; no separate answer-key version of a handout
- [ ] No filming props, Reason & Relate items, discarded options, or Look For placeholders in Materials
- [ ] Exactly one Materials toggle in `# Introduction`; no separate Materials or Printables toggle and no `# Preparation` section; no prep lists or Lesson Prep page created
- [ ] The Project toggle is first in `# Record`; no `# Project` section
- [ ] Explore items are left as the ID selected them — any count, each keeping its block type and `Block Title:` as written; none added, regenerated, re-ranked, or renamed
- [ ] No placeholder lines remain
- [ ] Every block name and field is its own text block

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
