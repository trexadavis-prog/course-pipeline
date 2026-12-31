# ADR 0013 — An upstream edit offers re-runs and never imposes them

- **Status:** Accepted (design only; nothing built)
- **Date:** 2026-10-08
- **Decided in:** #88, on the course-builder map (#83).
- **Builds on:** ADR 0012, under which the LMS owns every artifact and the
  next agent always reads the current text.
- **Touches:** "Nothing re-runs by itself" and "A human edit is never
  re-run" in CLAUDE.md, and ADR 0008's per-lesson call cap. All three still
  hold. This ADR records how.

## Context

In the course builder an ID can edit any artifact at any time, including one
that is already approved. Agents that have not run yet pick the edit up for
free, because they read the current text (ADR 0012). The open question was
what happens to agents that **already ran** after the edited step.

The user leaned toward re-running them automatically. Two settled rules stood
in the way:
- **"Nothing re-runs by itself."**
- **"A human edit is never re-run."** This is a non-negotiable.

Two practical costs also argued against it:
- Every save would spend model calls.
- Every save would overwrite downstream text an ID had already corrected.

## Decision

1. **Re-running is offered, never automatic.** Saving an edit to an approved
   step that later steps depend on shows "This changes N later steps" with
   three choices:
   - **Re-run all**
   - **Mark stale**
   - **Keep as is**

   Nothing runs until a person picks.
2. **Only dependent steps are flagged, by step, from the registry.** A step
   is affected when its `input_contract` reads a block that changed, directly
   or through a step in between. Each flagged step shows which upstream block
   changed, before and after. This costs no model call. Highlighting the
   affected *sections* is a follow-on. It needs each step to declare which
   input feeds which output, and model-judged highlighting was rejected
   because it spends the call budget on every save.
3. **A re-run is a proposal beside the ID's version.** It comes in two modes:
   - **Keep my edits:** the model is told about the ID's edits to that step
     and asked to keep them where they still fit.
   - **Fresh:** the model runs without being told about the edits.

   Either way, the new output appears beside the current one and the ID
   chooses block by block. Both versions stay in the history.
4. **A re-run step goes back to "needs review",** and its eval gate runs
   again. **A stale step keeps Approved** with a "stale" badge, because its
   text has not changed. The badge only says that its input moved.
5. **Filmed scripts.** Once the PM has signed off filming, the Step 1 script
   and Reason & Relate can still be edited. The step is then flagged "doesn't
   match the filmed video" until the PM confirms it or re-films. No re-run is
   offered for what was filmed.
6. **Re-runs have their own budget.** ID-requested re-runs count against a
   separate, visible counter: 20 per lesson by default, and adjustable.
   ADR 0008's cap of 45 is unchanged and still guards the pipeline's own
   calls.
7. **An edit to the Approved Course Map works the same way.** The prompt
   lists only the lessons whose course-map entry changed. Lessons past filming
   get the filming flag instead of a re-run.

## How the two rules still hold

- **"Nothing re-runs by itself."** Every re-run is a person's choice, made
  once per edit.
- **"A human edit is never re-run."** This has always meant that the pipeline
  never replaces a person's text with model output on its own. A re-run here
  only ever produces a proposal beside the ID's version, and the ID's text
  stays until the ID picks otherwise, block by block. "Keep my edits" mode
  shows the model the ID's text. The model still cannot overwrite it.

## Consequences

- **The builder needs a block-by-block compare-and-choose screen.** It is
  the one place where both re-run modes land.
- **Stale is a per-step badge kept alongside approval,** not a new run
  status. The run lifecycle in `runstate.py` is unchanged.
- **The run record carries a second counter** for ID-requested re-runs,
  separate from the call budget.
- **Section-level highlighting waits on a declared input→output map** in the
  step registry.
