# ADR 0019 — WikiSkill learns from edits made in the LMS

- **Status:** Accepted (design only; nothing built on either side)
- **Date:** 2026-10-09
- **Decided in:** #91, on the course-builder map (#83).
- **Builds on:**
  - ADR 0004: WikiSkill and correction pairs.
  - ADR 0012: the LMS owns every artifact.
  - ADR 0015: approval snapshots.
  - ADR 0016: editing is not a verdict, and the edit lock.
  - ADR 0017: the LMS places approved parts, and edits continue after
    publish.
  - ADR 0018: the course tree is the map.
- **Changes:**
  - Where correction pairs come from. They used to come from the
    edit-in-place verdict recorded in the trajectory; now they come from the
    LMS's versions.
  - What a pair records about the person. `reviewer` is now their LMS
    account. `reviewer_role` is "Sign-off" at the two PM nodes and the Eval
    Gate ALL re-confirm, and empty at ID nodes, which have no roles
    (ADR 0016).

## Context

In the engine, a correction pair is a before and after of one named block.
It records the run, the node, the reviewer, an optional reason, and the
agent, skill folder and skill version that wrote the block
(`wikiskill/corrections.py`). The edit-in-place verdict produces it. The
engine finds the agent from the block name, even at Final Review, where six
agents' work is on one page (#48). Pairs are stored once, keyed by a
correction id, and never edited.

The builder changes four things:
- **Editing is no longer a verdict.** People simply save new versions
  (ADR 0016).
- **Approved parts become LMS blocks inside the lesson** (ADR 0017), so the
  block names are lost unless something keeps them.
- **Edits keep happening after Publish.**
- **Course map edits happen on the course, its units and its lessons**
  (ADR 0018).

## Decision

### When a pair is cut

1. **At approval.** For each named block:
   - the "before" is the agent's version the ID started from
   - the "after" is the version they approved

   Saves in between are ignored, so the refine loop never learns from a
   draft.
2. **After publish, when the editor lets go of the lesson.** That's when the
   edit lock is released (ADR 0016), by closing the editor, a timeout or
   someone taking over. The LMS tells the engine the lesson changed, and
   the engine compares the tagged blocks.

### How a pair is captured and attributed

3. **The engine works out every pair.**
   - It fetches the agent's version and the approved or published version
     from the LMS.
   - It turns the LMS blocks back into named markdown blocks (the reverse
     of ADR 0017's conversion) and compares them block by block.
   - It records each pair through the existing `CorrectionLog`.
   - The LMS sends nothing beyond the approval snapshot (ADR 0015) and the
     notice after publish. WikiSkill's separation from the rest of the engine
     (ADR 0004) stays where it is.
4. **Each block the LMS places in a lesson carries a source tag.** The tag
   records:
   - the artifact version
   - the block name
   - the agent, skill and skill version that wrote it

   The tag survives edits. Edits at Final Review and after publish are
   attributed through it.
5. **The "before" is always the agent's text.**
   - When a block a person already changed is edited again, the new pair
     records the whole human change from the agent's text.
   - Pairs are never edited, so the refine loop uses only the latest pair
     for each block and skips the earlier ones.

### What counts

6. **These make no pair:**
   - the fixed parts and their set fields, which code wrote
   - pasted video and Project links
   - blocks added by hand, which have no source tag and are recorded only
     as additions to the lesson
   - changes that only affect formatting, judged on text normalised for
     whitespace and the converter's mark-up
   - overruled eval-gate findings, which are evidence about gate rules and
     go to a separate gate-review list instead
7. **Course map edits:**
   - Content edits to map fields after approval (objectives, vocabulary,
     essential questions) make Agent 0 pairs, tagged by field.
   - Structural changes stay in the change record only.
   - Edits at Course Map Review, before approval, count as they do at any
     other node.
8. **Who and why:**
   - `reviewer` is the LMS user who made the edit.
   - `reviewer_role` is "Sign-off" when the edit was made at a node that
     needs that permission (the two PM nodes and the Eval Gate ALL
     re-confirm), and empty otherwise. ID nodes have no roles (ADR 0016).
     The refine loop still sees the role but never the name.
   - An optional "why" box on approval fills the pair's `reason`. It's
     never required and never filled in automatically.

## Consequences

- **The LMS needs:**
  - source tags on placed blocks, kept through edits
  - a "lesson changed" notice to the engine when the edit lock is released
    after publish
  - the gate-review list for overrules
  - the optional "why" box
- **The engine needs:**
  - reading pairs from LMS versions instead of the trajectory
  - turning LMS blocks back into markdown, with normalised comparison
  - the refine loop using only the latest pair for each block
  - Agent 0 pairs for each map field
- **Pairs stay valid when a lesson moves.** A pair records the lesson's LMS
  id and the agent's text, never the lesson's number (ADR 0018).
- **Hand-added blocks are a blind spot.** If IDs keep adding the same kind of
  block, the additions record shows it, but nothing learns from it
  automatically.
- **This closes the map's last question ticket.** The items still listed as
  "Not yet specified" are the open parts of the decision record.
