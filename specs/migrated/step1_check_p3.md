<!-- GENERATED -- DO NOT HAND-EDIT
source_page:   39e6ba6c-5a0d-80ee-ab0e-fcab982659eb
source_title:  'Step 1 Check (P3)'
blocks:        118
fingerprint:   eee9760068f6d4eb1120696fb845a510f5c20a089c470881d8845525cc1638bd
last_edited:   2026-07-27T18:28:00.000Z
snapshot:      sources/spec-snapshot/pages/39e6ba6c-5a0d-80ee-ab0e-fcab982659eb.json
generated_by:  migration/build_specs.py from migration/spec_plan.yaml

To change this file: edit the Notion page, re-run the snapshot,
then re-run the build. Editing it here is lost on the next build
and silently diverges the spec from its source.
-->

# Purpose

Step 1 Check (this document) is intended to be used by AI to ensure the quality and contents of given lesson plans.

# Input

You will be editing a phase 3 lesson plan page. A phase 3 lesson plan is tagged in the same chat as this document is tagged in. Use the criteria listed on this document (Step 1 Check) as a rubric for the tagged lesson plan.

# Output

Make edits as needed directly in the tagged lesson plan page.

In the chat, you will return:

- “Changes made” log in bulleted list format. Start each bullet with the rule ID it addresses (e.g., [2.1]).
- “Questions/concerns” list in bulleted format. Start each bullet with the relevant rule ID where applicable.


# Glossary

**Live Teacher Instructional Module:** Also referred to as “module” or “live module.” In Lesson plan page, these are found under numbered toggles titled with the same name.

**Module Types:** Each Live teacher module has six types of module underneath, Discussion, Activity, Explore, Share, Notebook, Look for (except #1, it only has the first 3). These types may be referred to as  module #_ (number corresponding to which live module it’s underneath) (eg: discussion module #3).

**Recorded Teacher Instructional Video:** also referred to as “video” or “script.” Found under numbered toggles titled with the same name, except for Recorded Teacher Hook Video (may also be referred to as video #1), which also falls under this category. 


# Process

1. Read the tagged lesson plan in full, including all toggles.
2. Apply criteria in priority order (#1–#4).
3. Make edits directly in the lesson plan page.
4. Post the "Changes made" and "Questions/concerns" lists in chat.


# Scope Guardrails

The following must *not* be touched or changed while making edits:

- Toggle titles
- Number of toggles
- Properties


## Highest priority fixes (#1)

### 1.1 Structure of concepts taught in each recorded video

- **Definition:** Concepts are introduced in a logical, teachable sequence within each recorded video and across recorded videos (#1 → #4) so students are not asked to use ideas they haven’t been taught yet.
- **Incorrect:** The recorded video jumps between topics, references later concepts early, or requires background knowledge that hasn’t been established in that recorded video/unit sequence, or depends on or references the live modules.
- **Rule (IF/THEN):**
  - **IF** a concept is used before it is taught, **THEN** move the teaching earlier (or move the reference later) and adjust transitions so the sequence makes sense.
  - **IF** a recorded video covers too many distinct concepts, **THEN** simplify: remove or defer non-essential details.
  - **IF** the order is confusing but the concepts are correct, **THEN** reorder paragraphs/sections and rewrite transition sentences (do not just add “also/meanwhile” filler).

## Content quality (#2 importance)

### 2.1 Immersive moment composition

- **Definition:** An immersive moment is a *real* story/event/person/invention/experience from the world that connects directly to the concept being taught and includes concrete details.
- **Incorrect:** Uses “Imagine you’re… / Close your eyes… / Picture this…” or any invented scenario as the “immersive moment,” or gives a real example with no concrete details (too vague).
- **Rule (IF/THEN):**
  - **IF** the moment is imaginary or “pretend,” **THEN** replace it with a real-world story/example.
  - **IF** it is real but vague, **THEN** add 2–4 concrete details (who/what, where/when, and one meaningful detail such as scale, impact, or an interesting fact).
  - **IF** the immersive moment does not connect to the lesson concept, **THEN** replace it with one that does.

### 2.2 Live modules align to preceding recorded video

- **Definition:** Each live module (and each module type under it) is based only on content already taught in the immediately preceding recorded video.
- **Incorrect:** Live modules introduce new required knowledge, preview concepts from later recorded videos, or use prompts that would confuse a 6th–8th grader because the recorded video hasn’t introduced the content yet.
- **Rule (IF/THEN):**
  - **IF** a live module mentions a concept taught later, **THEN** rewrite it so it uses only concepts from the preceding video.
  - **IF** the recorded video content changes (concepts moved between recorded videos), **THEN** update the live modules to match the new “preceding recorded video” content.
  - **IF** a prompt is developmentally confusing, **THEN** simplify wording and choices until a 6th–8th grader could answer using only what was taught.

### 2.3 Age-appropriate language (6th–8th grade; target ~7th)

- **Definition:** Vocabulary, sentence length, and examples match a typical 6rd–8th grade learner (with a 7th-grade target) while remaining scientifically accurate.
- **Incorrect:** Overly technical vocabulary, long abstract sentences, or too many new terms at once.
- **Rule (IF/THEN):**
  - **IF** a term is too advanced, **THEN** replace with simpler wording or teach it briefly with an in-context definition.
  - **IF** the Phase 3 lesson uses advanced vocabulary, **THEN** keep only what is necessary and simplify the rest for Phase 2.
  - **IF** a sentence is long or abstract, **THEN** split it and add a concrete example.

### 2.4 Reason & Relate media sources (variety + approved types)

- **Definition:** Media options include a variety of short videos, live-action stories, interviews, and church leader addresses from approved sources (The official Church of Jesus Christ website and media library, affiliated youtube channels), and they directly reinforce the lesson concept(s).
- **Incorrect:** Media is repetitive (all one type), off-topic, too long/advanced, or from unapproved sources.
- **Rule (IF/THEN):**
  - **IF** media lacks variety, **THEN** swap/add items so at least 2 different media types are represented.
  - **IF** a media item is off-topic or too advanced, **THEN** replace it with a simpler, concept-aligned source from the approved set.

### 2.5 Explore module sources

- **Definition:** Explore module links are for appropriate sites that match the tone and mission of Example Academy worldwide and don’t show heavy bias.
- **Incorrect:** History Channel/History.com, Crash Course
- **Rule (IF/THEN):**
  - **IF** the link of any explore module is incorrect, **THEN** replace it with a more suitable link.

## Polish (#3)

### 3.1 Unit system (American/US customary)

- **Definition:** Measurements use the American/US customary system when applicable (e.g., miles, feet, Fahrenheit) and numbers are adjusted correctly when converting.
- **Incorrect:** Uses metric units (Celsius, kilometers, centimeters, etc.) or converts units without adjusting the numbers accurately.
- **Rule (IF/THEN):**
  - **IF** a measurement is metric, **THEN** convert to US customary *and* update the number to its equivalent (do not keep the same number).
  - **IF** a measurement is not essential to learning, **THEN** you may remove the number instead of converting (prefer clarity over needless precision).

### 3.2 AI language (“AI effect” phrases)

- **Definition:** Repetitive, unnatural, or overly generic phrasing that sounds AI-generated (rhetorical filler, “isn’t that cool?”, “hold onto that,” etc.).
- **Incorrect:** Contains AI-sounding filler, repeated patterns, or unnatural enthusiasm that does not serve instruction.
- **Rule (IF/THEN):**
  - **IF** a phrase sounds like rhetorical filler, **THEN** delete it or replace it with a concrete instructional sentence.
  - **IF** the same sentence pattern appears repeatedly, **THEN** rewrite for variety and clarity.
  - **IF** a sentence adds no instructional value, **THEN** remove it.

## Validation (#4)

### 4.1 Explore module links work

- **Definition:** Every link in every Explore module opens and matches the stated teaching purpose.
- **Incorrect:** Broken link, irrelevant link, or link that teaches a different concept than the module prompt.
- **Rule (IF/THEN):**
  - **IF** a link is broken, **THEN** replace it with a working link that teaches the same principle.
  - **IF** you are unsure whether a link works, **THEN** leave it (do not guess).

### 4.2 Word count

- **Defitinition:** The word count of the recorded videos combined is between 1,000–1,100
- **Incorrect:** The recorded videos combined are less than 1,000 or more than 1,100 words
- **Rule (IF/THEN):**
  - **IF** the word count is incorrect, **THEN** notify in the chat as part of the Questions/Concerns output.

### 4.3 Primary sources

- **Defitinition:** Each Explore module has at least 1 primary source as an option. Ensure prompts and questions regarding the primary source are age appropriate.
- **Incorrect:** The explore modules don’t include any direct primary sources
- **Rule (IF/THEN):**
  - **IF** neither option in an explore module features a primary source, **THEN** add a third option (”Option C”) to the explore module with a primary source. 

## Escalation (applies to all criteria)

### E.1 No invented facts — escalate instead

- **Definition:** Every fact, story, statistic, name, date, and link used in an edit must be real and verifiable. When a rule cannot be satisfied with confidence, escalate instead of guessing.
- **Incorrect:** Inventing or embellishing a story, statistic, or detail to satisfy a rule (e.g., fabricating an "immersive moment"), or swapping in an unverified fact or link just to complete a fix.
- **Rule (IF/THEN):**
  - **IF** you cannot verify a fact, story, statistic, or link needed to complete a fix, **THEN** do not invent it — leave the content in place and add the issue to the Questions/concerns list.
  - **IF** a fix would require information you do not have, **THEN** describe what is needed in the Questions/concerns list instead of editing.

# AI Phrases

Phrases similar to these in any way:

- “Pretty amazing/cool/interesting/etc, right?”
- “Isn’t that cool/awesome/etc?”
- “Sit with that”
- “One concept… another concept… existing together.”
- “Hold onto that”
- “pull together”
- “Here is what amazes me”/”Here is the part I love most. “
- Any other phrase you mark as blatantly AI or repetitive


- 
