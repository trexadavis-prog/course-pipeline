<!-- GENERATED -- DO NOT HAND-EDIT
source_page:   4eef2337-bed9-4e91-b300-b147e65c249f
source_title:  'Step 4 — Assessment Generation Instructions — All Phases (Master Review, Sep 2026)'
blocks:        235
fingerprint:   0d05ca20017df07581dc3430f8d46c3476fb9565cfd420a9c111ec8ac17f0a61
last_edited:   2026-12-15T22:05:22.317Z
snapshot:      sources/spec-snapshot/pages/4eef2337-bed9-4e91-b300-b147e65c249f.json
generated_by:  migration/build_specs.py from migration/spec_plan.yaml

To change this file: edit the Notion page, re-run the snapshot,
then re-run the build. Editing it here is lost on the next build
and silently diverges the spec from its source.
-->

> 🧭 This is the single authoritative source for Step 4 lesson-assessment generation across all three phases. It contains the binding source guardrails, phase distributions, grade-level standards, item-construction rules, LMS-import format, and validation checklist. If any older or archived Step 4 instruction conflicts with this page, this page supersedes it.

## 0. Core rule

Every assessment question must be supported by a **Learn It script inside the current lesson’s Research section** and must focus on one of the lesson's three Learning Objectives.

- All questions are current-lesson academic Research questions.
- Every question targets one of the three Learning Objectives and tests content thoroughly taught in a current-lesson Learn It script.
- "Supported" means the **concept** is taught in Learn It — not that the question reuses the script's wording. Paraphrase taught ideas and use new scenarios to test understanding (see §1, Supported means taught, not copied).
- There is no Reason & Relate assessment band.
- Reason & Relate is never an assessment source.
- Check It, Apply It, and Review It are never assessment sources, including Review It's Learning Objectives copy, its Vocabulary list, and the Review Quiz.
- Do not generate Spiral Lesson, Spiral Unit, or Reason & Relate questions anywhere (especially not in True/False or Multiple Choice).

## 1. Allowed and forbidden sources

### Allowed

- Current-lesson Learn It scripts located inside the Research section, synced verbatim from the lesson's current Scripts subitem (see §2)
- The Introduction's three Learning Objectives and approved planning inputs as prioritization guides only

### Forbidden

- Reason & Relate scripts, Bridges, Sources, Prompts, or applications
- Check It, Apply It, and Review It blocks, including Review It's Learning Objectives copy, Vocabulary, and Review Quiz
- Knowledge Check, Discussion, Activity (Teacher and Student versions), Explore, Look For, Notebook, Vocabulary, or Review Quiz content
- Introduction and Preparation toggle content, including Apply It Supplies and Printables
- Any leftover old-format Apply It (Teacher) or Apply It (Student) module
- Project content
- Previous lessons or previous units
- Existing or previous assessment questions as instructional evidence
- Facts supplied only by an objective, outline, memory card, or manifest but never taught in a current-lesson Learn It script

> 🚧 A fact, example, term, application, or relationship that appears only in Check It, Apply It, or Review It is not assessable. IDs and teachers choose which options to use, so those blocks cannot prove that every learner received the instruction. Neither the Review It Vocabulary list nor the Phase 2/3 Review Quiz (which Step 5 builds from this bank) ever authorizes a question that Learn It does not support.

If an idea appears in both Learn It and a forbidden section, assess only the version and depth explicitly taught in the current lesson’s Learn It scripts.

### Supported means taught, not copied

The source rule limits **what** may be assessed, not **how** a question is worded. A question is supported when the concept, fact, cause, or relationship it tests is taught in Learn It. It does not need to — and should not — reuse the script's sentences.

- **Paraphrase.** Never lift a script sentence, or lightly edit one, and turn it into a question. Restate the idea in fresh, grade-appropriate words so the student has to recognize the concept, not remember a sentence.
- **Use new situations.** Scenario, example, and application items may describe people, places, or situations that never appear in the script, as long as the correct answer depends only on a concept Learn It taught and needs no outside knowledge.
- **Test understanding, not wording.** Prefer items that ask the student to apply an idea, identify a cause or effect, compare, predict, or spot a misconception over items that only check whether a phrase was heard.
- **Still forbidden:** new facts, dates, names, terms, or relationships the script never taught. A new scenario is a context for a taught concept, never a source of new content.

## 2. Evidence and planning gate

**Script sync first.** Step 4 runs directly from the approved Step 2 Learn It scripts and does not require Step 3.2 activity selections to be completed first. Before building the coverage matrix, sync the Lesson Plan's Research Learn It scripts from the lesson's current `Scripts_[Subj]_[Course]_P[#]_U[#]_L[#]` subitem, following the Script sync section of [ID Guide — New Step 0–5 Course Development Workflow](https://app.notion.com/p/5f53efdb22504252bbd406b455f9b42b). Copy each Research segment verbatim into its matching Learn It (three segments: Segment 1 → Learn It 1, Segment 2 → Learn It 2, Segment 3 → Learn It 3; four segments: Segment 1 + Segment 2 → Learn It 1, Segment 3 → Learn It 2, Segment 4 → Learn It 3); never rewrite, polish, or regenerate it. Copy only what the teacher says: leave out props-needed notes, prop-prep lines, prop demo titles, and immersive moment titles (Step 3.1 §2). If the Lesson Plan and the Scripts subitem differ, the Scripts subitem wins. Write every question only from the synced script. This sync runs automatically as the first action of every Step 4 run; the ID does not sync manually beforehand. Stop for ID resolution before writing questions if the Scripts subitem is missing, it has other than three or four Research segments, the Lesson Plan does not have exactly three Learn Its after the Step 3.1 merge, or a script edit moved or removed a break boundary. Report the result in chat before the bank: "Scripts synced — no changes" or a short list of the Learn Its that changed.

Before writing questions, build and validate an internal coverage matrix. Use it only as temporary generation reasoning; do not write it to the lesson page. Each planned item must include:

- Stable item ID
- Question type
- Objective or concept
- Know/Skill/Attribute classification
- Difficulty
- Proposed answer
- Exact source pointer to the supporting current-lesson Learn It script segment

Objectives and approved planning inputs may guide prioritization, but they cannot authorize unsupported content. If no supporting current-lesson Learn It segment exists, reject or replace the item.

The generator may also maintain a temporary internal run log for validation or troubleshooting. Do not output or retain that log on the lesson page.

## 3. Single-band Research-only structure

Every assessment contains one current-lesson Research question bank. Do not add Spiral Lesson, Spiral Unit, Reason & Relate, Check It, Apply It, or Review It sections.

In the LMS-importable output, use the Heading 3 band name **Research**. Do not use `SECTION 1` or another custom section label.

Number questions continuously within the assessment, grouped by question type in the phase-specific order.

## 4. Current-lesson Research distributions

There are no Fill in the Blank questions in any phase. Every question must focus on one of the three Learning Objectives and be thoroughly taught in a current-lesson Learn It script.

**Cover every objective.** Each of the three Learning Objectives must have at least one question that clearly targets it. Step 5 copies one approved question per objective, word for word, into the Phase 2/3 Review Quiz in Review It.

### Phase 1 — Grades K–2

Phase 1 has no lesson quiz. Step 4 is skipped for Phase 1 — do not generate an assessment bank.

### Phase 2 — Grades 3–5

Quiz bank of 10 questions; 5 questions per quiz attempt.

| Type | Count |
| --- | --- |
| True / False | 2 |
| Multiple Choice, four options | 3 |
| Matching, 4–5 pairs each | 3 |
| Sequencing, 4–5 steps each | 2 |
| **Total** | **10** |

At least 1 of the 3 Multiple Choice questions must be scenario-based.

### Phase 3 — Grades 6–8

Quiz bank of 16 questions; 8 questions per quiz attempt.

| Type | Count |
| --- | --- |
| True / False | 4 |
| Multiple Choice, four options | 4 |
| Matching, 4–5 pairs each | 4 |
| Sequencing, 4–5 steps each | 4 |
| **Total** | **16** |

At least 2 of the 4 Multiple Choice questions must be scenario-based.

## 5. Phase standards

### Phase 1 — Grades K–2

Phase 1 has no lesson quiz, so no assessment questions are generated for Phase 1.

### Phase 2 — connection and early systems thinking

- Cause and effect, application, and relationships
- Plausible, concept-based distractors
- Academic vocabulary from Learn It is expected
- Negative phrasing is rare and unambiguous
- Scenario questions use real-world situations
- Sequencing reflects causal or logical progression

### Phase 3 — systems and multi-step reasoning

- Genuine analysis rather than surface recall
- Sophisticated, plausible distractors
- Precise academic vocabulary
- Clear negative phrasing is permitted
- Scenario questions require interpretation or prediction
- Sequencing reflects multi-step causation or logic
- Higher-order thinking stays fully auto-gradable

## 6. Shared question-type rules

### True / False

- **One idea per statement.** Each statement tests exactly one fact, cause, relationship, or principle. Do not join two claims with *so*, *because*, *and*, *which*, *while*, *after*, *since*, or an added comma clause. If a statement has two parts, the student cannot tell which part they are judging — cut one part or split it into two items.
- **Short and direct.** Usually one clause and under 20 words. Include only what the student needs to judge the statement: no background, setup, dates, or detail that is not the point being tested.
- **Never self-confirming.** The statement must not contain its own justification. A clause that explains or confirms the claim hands the student the answer.
- **Paraphrase, don't quote.** Never copy or lightly edit a Learn It sentence. Restate the taught idea in new words, or test it through a consequence, comparison, or short new situation.
- **Make it require thinking.** At Phases 2 and 3, prefer statements about a cause, effect, consequence, comparison, or application over isolated recall of a date or name.
- **Meaningful false items.** Every bank includes at least one True and at least one False statement. A false statement reflects a plausible misconception — a reversed cause, swapped term, wrong group or person, or wrong result — never a silly or obviously absurd change.
- One defensible truth value; no accidental ambiguity (avoid *always*, *never*, *only*, and *all* unless the script teaches that absolute)
- Test distinct targets

> ✏️ **Example (illustrative)**

> **Weak:** "In 1949, the Soviet Union tested its own atomic bomb, so America was no longer the only nuclear power." Two claims are joined by *so*, the second confirms the first, and the wording is lifted from the script. The answer is obvious.

> **Better (one idea, tests the consequence):** "After 1949, the United States was the only country with atomic weapons." → False. **Explanation:** The Soviet Union tested its first atomic bomb in 1949, so the United States was no longer the only nuclear power.

### Multiple Choice

- Exactly four options; format them as lowercase `a)`–`d)` in the LMS-importable output
- One clearly best answer
- Plausible, non-overlapping distractors
- Randomized correct-answer positions
- **Balanced option length:** Keep all four options of similar length and detail. Never make the correct answer significantly longer than the distractors, which makes the answer obvious.
- No answer clues from grammar, length, or repetition
- Scenario depth follows the phase standard

### Matching

- Each matching question contains 4–5 pairs
- **Import alignment:** In the generated document, present matching prompts and choices aligned directly with their answers (the LMS performs runtime scrambling for quizzes). List the right-side `Choices:` in the exact same order as their matching left-side prompts (the first choice pairs with the first prompt, the second with the second, and so on), so the options and answers stay aligned for import.
- Conceptual matches rather than word-for-word giveaways
- One unambiguous match per prompt
- Phase 3 includes relationships, functions, or system roles

### Sequencing

- Each sequencing question contains 4–5 steps displayed as a scrambled bullet list
- The displayed bullet order must not match the correct order given on the `Answer:` line
- Scramble every item before delivery; never present the steps in correct sequence for LMS upload
- Keep the `Answer:` line in the correct causal or logical order
- Use causal or logical order, not merely the script’s presentation order
- Each transition must be defensible

## 7. Auto-gradability and quality

Every scored response must be fully auto-gradable. Do not include short answer, essays, drawings, or responses requiring human judgment.

Every question must also include a student-visible Explanation. The Explanation is feedback attached to the keyed answer; it is not a student response and does not change auto-gradability.

Quality gates:

- **Source fidelity:** exact current-lesson Learn It support exists (no R&R or Spiral items)
- **Paraphrase and transfer:** items restate taught concepts in fresh words or new situations instead of copying script sentences
- **Distinctness:** items do not test the same target in the same way
- **No leakage:** one item does not reveal another answer
- **Answer integrity:** one defensible answer exists
- **Distractor quality:** alternatives are plausible, balanced in length, and non-overlapping
- **Reading level:** wording matches the phase
- **Coverage balance:** important current-lesson Learn It concepts are represented
- **No unsupported facts:** outside knowledge is not required

Repair only failed items. Preserve passing questions and coverage balance.

## 8. LMS-import formatting and placement

Question syntax follows [LMS Notion Lesson Structure & Import Standard (v1)](https://app.notion.com/p/d74f0ca4ebd24da4ad1531932060055e). If this section and the standard disagree, follow the standard and flag the conflict to the ID.

In the automated generation pipeline, Step 4 places the generated quiz question bank directly inside the **Lesson Quiz** toggle under the `# Record` section of the lesson plan (Phase 2 and Phase 3 only; Phase 1 has no quiz).

Module settings and structure inside the `Lesson Quiz` toggle:

- Lesson Quiz
  **Title:** [subject abbrev] P# U# L[cumulative#] [lesson name (abbreviated to one or two words if longer)] — Lesson Quiz

  **Blueprint:** Phase [2 or 3]

  **Status:** draft

  **Fresh questions:** yes

  **Max Attempts:** 3

  **Research**

  ### True / False

  [questions]

  ### Multiple Choice

  [questions]

  ### Matching

  [questions]

  ### Sequencing

  [Phase 2 and Phase 3 only]
- The module is enclosed in a toggle titled **Lesson Quiz** inside `# Record`.
- Initial settings lines (Title, Blueprint, Status: draft, Fresh questions: yes, Max Attempts: 3) precede the question bank.
- **Cumulative Lesson Numbering in Titles:** The `Title:` line must use the cumulative course-relative lesson number (8 lessons per unit: Unit 1 = Lessons 1–8, Unit 2 = Lessons 9–16, Unit 3 = Lessons 17–24, Unit 4 = Lessons 25–32). For example, Unit 2 Lesson 2 uses `P2 U2 L10` (never `L2`).
- **Research** and each question-type heading are Heading 3.
- Do not use `SECTION 1` or other custom section labels.
- Each question is a numbered list item. The question text is the numbered item itself; never prefix it with `Question:`.
- Every question has exactly one bold `Answer:` line nested beneath it, followed by exactly one bold `Explanation:` line.
- The required Explanation goes on its own bold `Explanation:` line directly after the `Answer:` line, in its own `<p>` block nested under the question. No question may omit it.
- Use `->` for Matching and Sequencing arrows.
- Do not create a separate answer key or retain generation metadata on the page.

### True / False format

Wrap every field beneath the question stem in its own `<p>...</p>` block, indented as a child of the numbered question. Plain indentation without `<p>` tags renders as flat sibling text instead of a nested child of the question — the LMS import cannot associate it with the question, and the quiz fails import. This nesting rule applies to every question type below.

```markdown
1. [A statement that is either true or false.]
   <p>
   **Answer:** True
   </p>

   <p>
   **Explanation:** [Concise student-visible reason the answer is correct.]
   </p>
```

The answer must be exactly `True` or `False`.

### Multiple Choice format

```markdown
1. [Question text]
   <p>
   a) [option]
   </p>

   <p>
   b) [option]
   </p>

   <p>
   c) [option]
   </p>

   <p>
   d) [option]
   </p>

   <p>
   **Answer:** c) [option]
   </p>

   <p>
   **Explanation:** [Concise student-visible reason the answer is correct.]
   </p>
```

- Options use lowercase `a)`, `b)`, `c)`, and `d)`, each on its own indented line.
- Maintain balanced option length across correct answers and distractors.
- The answer repeats both the letter and exact option text.
- Do not use bullet options, `A.`–`D.`, `Option A:`, or `Choice 1:`.

### Matching format

```markdown
1. Match each item to its pair.
   - [Left one] -> ?
   - [Left two] -> ?

   <p>
   **Choices:** [Right one] · [Right two]
   </p>

   <p>
   **Answer:** [Left one] -> [Right one]; [Left two] -> [Right two]
   </p>

   <p>
   **Explanation:** [Concise reason the completed relationships are correct.]
   </p>
```

- Left-side prompts are bullets ending in `-> ?`.
- Put all right-side options on one bold `Choices:` line separated by `·`.
- Align prompt and choice pairs directly in generation for LMS import.
- Pair answers with `->` and separate completed pairs with semicolons. The Explanation goes on its own line after the Answer.
- Every answer value must appear exactly in `Choices:`.
- List `Choices:` in the same left-to-right order as the prompts above them (first choice pairs with the first prompt, second with the second, and so on).

### Sequencing format

```markdown
1. Put these steps in order.
   - [scrambled step]
   - [scrambled step]
   - [scrambled step]
   - [scrambled step]

   <p>
   **Answer:** [first] -> [second] -> [third] -> [fourth]
   </p>

   <p>
   **Explanation:** [Concise reason this causal or logical order is correct.]
   </p>
```

- Present 4–5 steps as bullets in scrambled order.
- The displayed bullet order must differ from the complete correct sequence; compare it against the keyed answer before delivery.
- The bold `Answer:` line sets the correct order using `->`, followed by its own `Explanation:` line.

### Explanation format and quality

- Every question type requires exactly one Explanation, on its own bold `Explanation:` line directly after the Answer line, in its own `<p>` block nested under the question. Never append it to the Answer line.
- **Reteach the concept:** State the relevant fact, relationship, cause, comparison, definition, or sequence in clear student-facing language.
- **Prohibited Explanation phrasing:** Never write wordy rewordings of the answer (e.g., "This is true: an aquifer is an underground rock layer..."), and never use generic validation formulas such as “This is true because the lesson supports this statement,” “The evidence points to this conclusion,” “The lesson identifies [answer] as the fact that fits,” “The lesson places the answer here,” or anything substantially similar.
- Do not merely repeat the answer or assert that the lesson supports it; explain the underlying concept that makes the answer correct.
- For a false True / False item, state the accurate correction.
- For Multiple Choice, explain why the selected option fits the question or scenario; do not introduce untaught facts.
- For Matching, explain the defining relationships represented by the pairs.
- For Sequencing, explain the causal or logical progression.
- Do not use the Explanation to add a second answer, qualify an ambiguous item, or repair a flawed question. Repair the question itself first.

## 9. Pre-delivery self-check

- [ ] Lesson Plan Research Learn It scripts were synced verbatim from the current Scripts subitem before generation
- [ ] Every question has an exact current-lesson Research-section Learn It source pointer
- [ ] Every question focuses on one of the three Learning Objectives and tests content thoroughly taught in Learn It
- [ ] No Reason & Relate question or section appears
- [ ] No question depends on content found only in Check It, Apply It, or Review It (including Vocabulary and the Review Quiz)
- [ ] Each of the three Learning Objectives has at least one clearly targeted question
- [ ] No Spiral Lesson or Spiral Unit question or section appears in True/False or Multiple Choice
- [ ] Counts match the phase
- [ ] Question-type requirements are satisfied
- [ ] Every True / False statement tests exactly one idea, has no joining clause that adds a second claim or confirms the first, and includes no unnecessary background
- [ ] Every True / False bank has at least one True and one False item, and each False item reflects a plausible misconception
- [ ] No question copies or lightly edits a Learn It sentence; items paraphrase taught concepts, and any new scenario adds no untaught facts
- [ ] Phase language and cognitive standards are satisfied
- [ ] Every item is auto-gradable
- [ ] Every item has one defensible answer
- [ ] Multiple Choice options are balanced in length (correct answer is not significantly longer)
- [ ] Matching items are aligned directly for LMS import
- [ ] Distractors are plausible and non-overlapping
- [ ] No question leaks another answer
- [ ] Lesson Quiz is placed inside the `Lesson Quiz` toggle within `# Record` with Blueprint and module settings
- [ ] Research and question types use H3 headings inside the module
- [ ] Every question has one nested bold Answer line
- [ ] Every question has exactly one bold `Explanation:` line directly after its Answer line; no explanation is appended to the Answer line
- [ ] Every Explanation clearly states why the answer is correct using current-lesson Research Learn It content
- [ ] Every Explanation reteaches the assessed concept rather than merely validating or restating the answer
- [ ] No Explanation uses “the lesson supports,” “the evidence points to this conclusion,” “the lesson identifies,” “the lesson places the answer,” “fits the question,” or substantially similar generic template language
- [ ] MC, Matching, and Sequencing syntax matches the LMS format
- [ ] Matching and Sequencing use `->` arrows
- [ ] Every Answer, Explanation, option (a–d), and Choices line is wrapped in its own `<p>` block and indented as a child of its numbered question — never a flat, unindented sibling line
- [ ] Every Sequencing item’s displayed bullets are scrambled and do not match its keyed Answer order
- [ ] No separate answer key, toggles, custom SECTION labels, coverage matrices, assessment manifests, run manifests, change logs, validation notes, staff-only sections, or other generation metadata appear

## 10. Canonical authority

This page is the complete and sole Assessment Generation Instructions source for Phases 1–3. The Step 4 skill must point here and follow this page in full. No phase-specific Step 4 instruction page or synchronized copy is required.
