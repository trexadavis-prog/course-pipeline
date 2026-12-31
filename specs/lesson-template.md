<!-- GENERATED -- DO NOT HAND-EDIT
source_page:   3b56ba6c-5a0d-811e-a0ed-e74e8d3eb408
source_title:  'Lesson template (final LMS import)'
blocks:        335
fingerprint:   464011f38a503839d4fc0dd62a011979b8285070e330d57e2854ff7398816f65
last_edited:   2026-12-17T22:30:22.855Z
snapshot:      sources/spec-snapshot/pages/3b56ba6c-5a0d-811e-a0ed-e74e8d3eb408.json
generated_by:  migration/build_specs.py from migration/spec_plan.yaml

To change this file: edit the Notion page, re-run the snapshot,
then re-run the build. Editing it here is lost on the next build
and silently diverges the spec from its source.
-->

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
