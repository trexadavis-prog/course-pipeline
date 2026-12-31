<!-- GENERATED -- DO NOT HAND-EDIT
source_page:   3936ba6c-5a0d-8035-8455-ecb90706a494
source_title:  'Step 1 Check (P1)'
blocks:        62
fingerprint:   dc3ad2b4de3323eecff80cf32ad1af191e7a38244e5ebb58b7a255d087b7949a
last_edited:   2026-08-24T22:40:00.000Z
snapshot:      sources/spec-snapshot/pages/3936ba6c-5a0d-8035-8455-ecb90706a494.json
generated_by:  migration/build_specs.py from migration/spec_plan.yaml

To change this file: edit the Notion page, re-run the snapshot,
then re-run the build. Editing it here is lost on the next build
and silently diverges the spec from its source.
-->

# Purpose

Step 1 Check (this document) is intended to be used by AI to ensure the quality and contents of given lesson plans.

# Input

You will be editing a phase 1 lesson plan page. A phase 1 lesson plan is tagged in the same chat as this document is tagged in. Use the criteria listed on this document (Step 1 Check) as a rubric for the tagged lesson plan.

# Output

Make major and minor edits as needed directly in the tagged lesson plan page.

In the chat, you will return:

- “Changes made” log in bulleted list format.
- “Questions/concerns” list in bulleted format.


 **Live Teacher Instructional Module: Also** referred to as “module” or “live module.” In Lesson plan page, these are found under numbered toggles titled with the same name.

**Module Types:** Each Live teacher module has five types of module underneath: Wonder Talk, Activity, Explore, Share, Create (except #1, it only has the first 3). These types may be referred to as  module #_ (number corresponding to which live module it’s underneath) (eg: discussion module #3).

**Recorded Teacher Instructional Video:** also referred to as “video” or “script.” **F**ound under numbered toggles titled with the same name, except for Recorded Teacher Hook Video (may also be referred to as video #1), which also falls under this category. 


# Document Edits


## Highest Priority — Instructional Accuracy & Sequencing

### 🌸Structure of concepts taught in each recorded video🌸

- **Definition:** Concepts are introduced in a logical, teachable sequence within each video and across videos (#1–#4) so students are not asked to use ideas they haven’t been taught yet.
- **Incorrect:** The script jumps between topics, references later concepts early, or requires background knowledge that hasn’t been established in that video/unit sequence, or depends on or references the live teacher modules.
- **Rule (IF/THEN):**
  - **IF** a concept is used before it is taught, **THEN** move the teaching earlier (or move the reference later) and adjust transitions so the sequence makes sense.
  - **IF** a video covers too many distinct concepts, **THEN** simplify: remove or defer non-essential details.
  - **IF** the order is confusing but the concepts are correct, **THEN** reorder paragraphs/sections and rewrite transition sentences (do not just add “also/meanwhile” filler).

### ✨Live teacher modules align to preceding video✨

- **Goal:** The live teacher modules enforce the learning previously done through a variety of ideas without adding new information or being redundant.
- **Definition:** Each Live Teacher Instructional Module (and each module type under it) is based only on content already taught in the immediately preceding recorded video.
- **Incorrect:** Live modules introduce new required knowledge, preview later-video concepts, or use prompts that would confuse a Kindergarten–2nd grader because the recorded lesson hasn’t introduced the content yet.
- **Rule (IF/THEN):**
  - **IF** a live module mentions a concept taught later, **THEN** rewrite it so it uses only concepts from the preceding video.
  - **IF** the recorded video content changes (concepts moved between videos), **THEN** update the live modules to match the new “preceding video” content.
  - **IF** a prompt is developmentally confusing, **THEN** simplify wording and choices until a Kindergarten–2nd could answer using only what was taught.


## High Priority — Content & Structural Requirements

### 🎀References to Live Teacher🎀

- **Definition:** The Recorded Teacher in the videos should not reference or mention a Teacher (Live)
- **Incorrect:** Phrases like, “Your teacher is right there to help you,” “Your teacher has something special to do with you next.”
- **Rule (IF/THEN):**
  - **IF** there are any teacher references in the video section, **THEN** delete those phrases
  - **IF** the context surrounding the deleted phrase depend on the live teacher reference, **THEN** rewrite that context to not need the deleted phrase.

### 💖Chant or Song Rule💖

- **Definition:** The lesson contains 1 chant OR song—not both—in the lesson taught by the recorded video teacher.
- **Incorrect:** A song or chant not included in the lesson; a song and chant are both included in the lesson
- **Rule (IF/THEN):**
  - **IF** there is neither a chant nor song in the lesson, **THEN** add one according to [Phase 1 - Step 1 - Project Instructions](https://app.notion.com/p/6f6b4cc5b19543998bee77633024989f)   requirements in an appropriate spot of the lesson

## Standard Priority — Language & Mechanical Fixes

### ⚜️AI Language⚜️

- **Definition:** Repetitive, unnatural, or overly generic phrasing that sounds AI-generated (rhetorical filler, “isn’t that cool?”, “hold onto that,” “Say it with me,” etc.).
- **Incorrect:** Contains AI-sounding filler, repeated patterns, or unnatural enthusiasm that does not serve instruction.
- **Rule (IF/THEN):**
  - **IF** a phrase sounds like rhetorical filler, **THEN** delete it or replace it with a concrete instructional sentence.
  - **IF** the same sentence pattern appears repeatedly, **THEN** rewrite for variety and clarity.
  - **IF** a sentence adds no instructional value, **THEN** remove it.
- **Note:** For “Say it with me,” leave the meanings, but change up the wording.

### 🌷Explore Module Book Links🌷

- **Definition:** A live teacher module’s explore option recommending a book to read contains a link to a youtube video of the book being read aloud
- **Incorrect:** The “Link or Title:” only has the title following it with no link. e.g:
Instructions: Snuggle in and read a picture book about the hidden world down under the ground.
Link or Title: "Up in the Garden and Down in the Dirt" by Kate Messner (picture book)
- **Rule (IF/THEN):**
  - **IF** there is no link to the book being read aloud included, **THEN** find an appropriate video link of the book being read aloud and insert it in the same quote as the explore module, on the line below.


# Questions/Concerns Log

- **IF** the document recorded video script does not meet the required word count (~800–900), **THEN** tell me in this log.
