<!-- GENERATED -- DO NOT HAND-EDIT
source_page:   3896ba6c-5a0d-80fd-9c77-c099b1c9c9b1
source_title:  'Step 1 Check (P2)'
blocks:        137
fingerprint:   2ed9ca8789507941f7e820be333b0d07ce2ad0745e0cceabc3dc2df4340140ca
last_edited:   2026-08-10T18:28:00.000Z
snapshot:      sources/spec-snapshot/pages/3896ba6c-5a0d-80fd-9c77-c099b1c9c9b1.json
generated_by:  migration/build_specs.py from migration/spec_plan.yaml

To change this file: edit the Notion page, re-run the snapshot,
then re-run the build. Editing it here is lost on the next build
and silently diverges the spec from its source.
-->

# Purpose

Step 1 Check (this document) is intended to be used by AI to ensure the quality and contents of given lesson plans.

# Input

You will be editing a phase 2 lesson plan page. A phase 2 lesson plan is tagged in the same chat as this document is tagged in. Use the criteria listed on this document (Step 1 Check) as a rubric for the tagged lesson plan.

# Output

Make major and minor edits as needed directly in the tagged lesson plan page.

In the chat, you will return:

- “Changes made” log in bulleted list format.
- “Questions/concerns” list in bulleted format.


# Glossary

 **Live Teacher Instructional Module: Also** referred to as “module” or “live module.” In Lesson plan page, these are found under numbered toggles titled with the same name.

**Module Types:** Each Live teacher module contains module types in this fixed order: **KNOWLEDGE CHECK → DISCUSSION → ACTIVITY → EXPLORE → LOOK FOR → NOTEBOOK**. Which types appear depends on the module number: **#1** = Knowledge Check, Discussion, Activity, Explore. **#2** = all six. **#3** = Knowledge Check, Discussion, Activity, Explore, Notebook. So **LOOK FOR appears in Module #2 only** (exactly one per lesson) and **NOTEBOOK appears in Modules #2 and #3 only**. There is **no SHARE module** — it is deprecated, and any standalone “Share Prompt” field is deprecated with it. These types may be referred to as  module #_ (number corresponding to which live module it’s underneath) (eg: discussion module #3).

**Recorded Teacher Instructional Video:** also referred to as “video” or “script.” **F**ound under numbered toggles titled with the same name, except for Recorded Teacher Hook Video (may also be referred to as video #1), which also falls under this category. 


## Highest priority fixes (#1)

### Structure of concepts taught in each recorded video

- **Definition:** Concepts are introduced in a logical, teachable sequence within each video and across videos (#1 → #4) so students are not asked to use ideas they haven’t been taught yet.
- **Incorrect:** The script jumps between topics, references later concepts early, or requires background knowledge that hasn’t been established in that video/unit sequence, or depends on or references the live teacher modules.
- **Rule (IF/THEN):**
  - **IF** a concept is used before it is taught, **THEN** move the teaching earlier (or move the reference later) and adjust transitions so the sequence makes sense.
  - **IF** a video covers too many distinct concepts, **THEN** simplify: remove or defer non-essential details.
  - **IF** the order is confusing but the concepts are correct, **THEN** reorder paragraphs/sections and rewrite transition sentences (do not just add “also/meanwhile” filler).

### Alignment to [Phase 2 - Step 1 - Project Instructions](https://app.notion.com/p/3586ba6c5a0d8009b8edcb4ab3814e7d) 

- **Definition:** The lesson meets all Step 1 requirements for Phase 2 (structure, required components, and quality expectations) as defined in the Step 1 instructions page.
- **Incorrect:** Missing required elements, includes disallowed elements, or uses a structure that contradicts Step 1 requirements.
- **Rule (IF/THEN):**
  - **IF** any Step 1 requirement is missing, **THEN** add it in the correct location for that lesson format.
  - **IF** any Step 1 rule is violated, **THEN** revise to comply even if it requires a major rewrite.
  - **IF** you must choose between “keeping original wording” and “meeting Step 1 requirements,” **THEN** prioritize meeting Step 1 requirements.

## Content quality (#2 importance)

### Immersive moment composition

- **Definition:** An immersive moment is a *real* story/event/person/invention/experience from the world that connects directly to the concept being taught and includes concrete details.
- **Incorrect:** Uses “Imagine you’re… / Close your eyes… / Picture this…” or any invented scenario as the “immersive moment,” or gives a real example with no concrete details (too vague).
- **Rule (IF/THEN):**
  - **IF** the moment is imaginary or “pretend,” **THEN** replace it with a real-world story/example.
  - **IF** it is real but vague, **THEN** add 2–4 concrete details (who/what, where/when, and one meaningful detail such as scale, impact, or an interesting fact).
  - **IF** the immersive moment does not connect to the lesson concept, **THEN** replace it with one that does.

### Live modules align to preceding recorded video

- **Definition:** Each Live Teacher Instructional Module (and each module type under it) is based only on content already taught in the immediately preceding recorded video.
- **Incorrect:** Live modules introduce new required knowledge, preview later-video concepts, or use prompts that would confuse a 3rd–5th grader because the recorded lesson hasn’t introduced the content yet.
- **Rule (IF/THEN):**
  - **IF** a live module mentions a concept taught later, **THEN** rewrite it so it uses only concepts from the preceding video.
  - **IF** the recorded video content changes (concepts moved between videos), **THEN** update the live modules to match the new “preceding video” content.
  - **IF** a prompt is developmentally confusing, **THEN** simplify wording and choices until a 3rd–5th grader could answer using only what was taught.

### Prop demonstrations and immersive moment placement (Videos #2 and #3 only)

- **Definition:** Both prop demonstrations and both immersive moments occur in **Video #2 and Video #3** (none in #1 or #4). The lesson’s order, transitions, and modules must be updated so this placement is coherent.
- **Incorrect:** Any prop demonstration or immersive moment appears in Video #1 or #4, or the placement causes awkward/confusing transitions.
- **Rule (IF/THEN):**
  - **IF** a prop demo or immersive moment appears in Video #1 or #4, **THEN** move it to Video #2 or #3 and rewrite transitions to fit.
  - **IF** moving content changes what is taught in each video, **THEN** update the corresponding live modules so they align to the new preceding-video content.
  - **IF** the moved content no longer fits the surrounding concept flow, **THEN** reorder nearby teaching points (do not force it in with unnatural phrasing).

### Age-appropriate language (3rd–5th grade; target ~4th)

- **Definition:** Vocabulary, sentence length, and examples match a typical 3rd–5th grade learner (with a 4th-grade target) while remaining scientifically accurate.
- **Incorrect:** Overly technical vocabulary, long abstract sentences, or too many new terms at once.
- **Rule (IF/THEN):**
  - **IF** a term is too advanced, **THEN** replace with simpler wording or teach it briefly with an in-context definition.
  - **IF** the Phase 3 lesson uses advanced vocabulary, **THEN** keep only what is necessary and simplify the rest for Phase 2.
  - **IF** a sentence is long or abstract, **THEN** split it and add a concrete example.

### Reason & Relate media sources (variety + approved types)

- **Definition:** Media options include a variety of short animated videos, live-action stories, interviews, and church leader addresses from approved sources, and they directly reinforce the lesson concept(s).
- **Incorrect:** Media is repetitive (all one type), off-topic, too long/advanced, or from unapproved sources.
- **Rule (IF/THEN):**
  - **IF** media lacks variety, **THEN** swap/add items so at least 2 different media types are represented.
  - **IF** a media item is off-topic or too advanced, **THEN** replace it with a simpler, concept-aligned source from the approved set.

## Polish (#3)

### Unit system (American/US customary)

- **Definition:** Measurements use the American/US customary system when applicable (e.g., miles, feet, Fahrenheit) and numbers are adjusted correctly when converting.
- **Incorrect:** Uses metric units (Celsius, kilometers, centimeters, etc.) or converts units without adjusting the numbers accurately.
- **Rule (IF/THEN):**
  - **IF** a measurement is metric, **THEN** convert to US customary *and* update the number to its equivalent (do not keep the same number).
  - **IF** a measurement is not essential to learning, **THEN** you may remove the number instead of converting (prefer clarity over needless precision).

### AI language (“AI effect” phrases)

- **Definition:** Repetitive, unnatural, or overly generic phrasing that sounds AI-generated (rhetorical filler, “isn’t that cool?”, “hold onto that,” etc.).
- **Incorrect:** Contains AI-sounding filler, repeated patterns, or unnatural enthusiasm that does not serve instruction.
- **Rule (IF/THEN):**
  - **IF** a phrase sounds like rhetorical filler, **THEN** delete it or replace it with a concrete instructional sentence.
  - **IF** the same sentence pattern appears repeatedly, **THEN** rewrite for variety and clarity.
  - **IF** a sentence adds no instructional value, **THEN** remove it.

## Validation (#4)

### Explore module links work

- **Definition:** Every link in every Explore module opens and matches the stated teaching purpose.
- **Incorrect:** Broken link, irrelevant link, or link that teaches a different concept than the module prompt.
- **Rule (IF/THEN):**
  - **IF** a link is broken, **THEN** replace it with a working link that teaches the same principle.
  - **IF** you are unsure whether a link works, **THEN** leave it (do not guess).


# Initial instructions

Please edit this lesson to match the following criteria:
1. "imagine you're..." "Close your eyes..." even "Picture this...” do not count as immersive moments. An immersive moment is something in the world that has actually happened. "Immersive" to us is sharing a real life story, experience, event, person, invention, etc. that relates to what we’re studying. For example, in a particular lesson, the script invites students to imaging a burning camp fire. That's not immersive. An immersive moment would be sharing the story of one of the largest forest fires in the US--where/when it happened, how many acres burned, how many people it displaced, damage caused, etc.

1. I would like both prop demonstrations and both immersive moments in videos #2 and #3. None should be in videos #4 or #1. Update what you need for the transition sentences, order of the lesson, phrasing and wording for it to make sense
2. Update the corresponding modules if concepts move between videos.
3. Follow the vocabulary words and things taught in the corresponding phase 3 lesson [Earth Science P3 — Unit 4: Meteorology](https://app.notion.com/p/8912a192ee3c45069772a627f28c3f4c) , except teach it to be appropriate for a fourth grade learner. Take out complicated vocabulary as needed. 
4. Ensure its continuity regarding previous courses in the unit parent file.
5. When rewriting a lesson if necessary, follow all instructions in [Phase 2 - Step 1 - Project Instructions](https://app.notion.com/p/3586ba6c5a0d8009b8edcb4ab3814e7d)  and build the lesson again. Take ideas and prop demonstrations as desired from the lesson’s corresponding lesson in [Earth Science P3 — Unit 4: Meteorology](https://app.notion.com/p/8912a192ee3c45069772a627f28c3f4c) 

# AI Phrases

Please go through this lesson plan and mark any phrases (see the following criteria) in red highlighter.

Phrases similar to these in any way:

- “Pretty amazing/cool/interesting/etc, right?”
- “Isn’t that cool/awesome/etc?”
- “Sit with that”
- “One concept… another concept… existing together.”
- “Hold onto that”
- “pull together”
- “Here is what amazes me”/”Here is the part I love most. “
- Any other phrase you mark as blatantly AI or repetitive


# Live DO Module Check

- Every **LOOK FOR** module type is a guided observation of a specific image/map/chart/photo displayed in class, paired with a question asking students to compare, contrast, notice, or infer from what they see.
  - If a LOOK FOR is written as a "look for this in your life / at home sometime this week" take-home prompt (or any prompt that doesn't point to a visual shown in the moment), rewrite it to anchor to a specific displayed visual with a compare/infer question.
- **Module order and composition match the LMS-Ready Sample.** Inside every Apply It (Teacher) block the types run KNOWLEDGE CHECK → DISCUSSION → ACTIVITY → EXPLORE → LOOK FOR → NOTEBOOK, with LOOK FOR in Module #2 only and NOTEBOOK in Modules #2 and #3 only.
  - If a module is out of order, reorder it. If a SHARE module or a standalone Share Prompt module is present, remove it — the Share Prompt belongs inside DISCUSSION as a field, not as its own module.
  - If a LOOK FOR appears in Module #1 or #3, remove it. If Module #2 has no LOOK FOR, add one.
- **Exactly one recommended module per block, marked correctly.** Each Apply It block marks one module recommended with a plain `Recommended: Yes` line directly under that module’s ALL-CAPS name.
  - If the recommendation is marked with a `→` arrow, asterisks, bolding, or any other marker, rewrite it as a `Recommended: Yes` line. The arrow marker is retired.
  - If a block has zero or more than one recommended module, fix it so there is exactly one.
- Every link in every Explore module works
  - If they don’t, find a new link that does work, preferably teaching the principle already mentioned in the explore module, and replace the broken link
  - If you are unsure if a link works or not, leave it.
- All the options of each Live teacher module is about the content covered in the Previous video. THIS INCLUDES ANY TOPICS THAT ARE COVERED IN LATER VIDEOS. 
  - If any types/options would be confusing to a 3rd–5th grader or bring up new information before it’s introduced in the recorded video, rewrite it. 
- No new necessary information (things mentioned in the KNOW curriculum guidelines) is introduced in these modules 


# Recorded Teacher Segment

- The topics mentioned in the video are taught in an understandable order. They do not jump around.
  - In the chat, notify me if they do.
- The language is one an online teacher would use, not an in-person one


# Consistency

- Every **Bolded** vocabulary word is reviewed (along with a brief definition/connection to other topics) in the conclusion (video #4). 
  - If not, please insert in the conclusion. There should be no more than one line per word and words may share a line if they connect. 
- Ensure we are using the American system of units in measurement
  - Replace and adjust (make sure the numbers are adjusted to their equivalent)
- Fact check every fact shared to ensure they’re accurate
- 


# Reason & Relate

- The media sources offered should have a variety of short animated videos, live action stories, interviews, church leader addresses from the approved sources.
