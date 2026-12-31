# ADR 0004 — WikiSkill: versioned skill text behind a hard boundary

- **Status:** Accepted (in force); the refinement loop is **built and off by
  default** — it proposes, and publishes only when the flag is turned on
- **Date:** 2026-09-18
- **Enforced by:** the `forbidden` import-linter contract in `pyproject.toml`
  ("WikiSkill cannot reach gates, eval-gate definitions, the structure schema,
  the ledger, the registry or the orchestrator"), `WikiSkillRoot` in
  `lesson_engine/wikiskill/root.py` (every write goes through one primitive
  that refuses paths outside its root or inside a protected engine path),
  `tests/test_wikiskill.py`, `tests/test_ledger.py` (no `sqlite3` outside the
  ledger) and `tests/test_architecture.py`.

## Context

Decision 5 of the approved Agent 0–5 plan: every human review node is
*approve* or *edit in place*, there is no automatic send-back, and **every**
hand fix is stored as a correction pair. Those pairs are the evidence a
skill-improvement loop ("WikiSkill") will later read to propose better skill
text. PR 2a gave every step attempt a trajectory record with the before/after
of each edit; PR 2b adds the component that keeps those pairs and versions the
skill text they are evidence for.

The user's standing rule for this component:

> Do not touch deterministic gates, eval gate definitions, the structure
> schema, the ledger constraint, or the orchestrator as part of any
> "WikiSkill" component you build — bake that restriction into the code
> structure itself.

The proposal `docs/proposals/step0-5-human-in-the-loop-redesign.md` (Part B,
B4) said all three learning loops "land as reviewed PRs" and "none of these
loops changes a prompt, gate, or spec automatically". That still holds for
gate rules and for anything that would create a new content standard. For
**skill text only**, the approved plan lets WikiSkill publish a new version
without a PR — provided the boundary below makes it structurally impossible
for that publish to touch anything else.

## Decision

### 1. Three fences, all in code

1. **Imports.** `lesson_engine.wikiskill` is its own import-linter layer and a
   `forbidden` contract stops it importing `gates`, `eval_gates`,
   `structure`, `ledger`, `firestore_ledger`, `registry`, `runstore`,
   `engine`, `runner`, `ladder`, `cli`, `emitters` or `corrections`. It may
   import `errors`, `specs` and `trajectory` (read-only data shapes). The
   engine depends on WikiSkill, never the other way round.
2. **Paths.** WikiSkill has exactly one write primitive,
   `WikiSkillRoot.write_text`. The root is configured by
   `LESSON_ENGINE_WIKISKILL_ROOT` and is refused at construction if it lies
   inside, or above, `registry/`, `src/`, the pinned local spec tree, or the
   ledger file. Every relative path is refused if it is empty, absolute,
   contains `..`, or — after symlinks are resolved — lands outside the root or
   inside a protected path. The check is repeated at write time.
3. **Storage.** The store is a **versioned file tree**, not a database:
   `skills/<slug>/versions/<version_id>/{manifest.json, files/…}` plus a
   `current.json` pointer with history, and `corrections/<slug>.jsonl`. The
   plan had said "SQLite `wikiskill.db`"; `tests/test_ledger.py` forbids
   `sqlite3` outside `ledger.py`, and the ledger constraint is one of the
   things WikiSkill must not touch, so the file tree is the deliberate choice.

### 2. Versions, not edits

A skill version is content-addressed (`v` + 12 hex of a digest over the
folder's file SHAs). Publishing writes a new version directory and moves the
pointer; nothing is ever edited or deleted, and `rollback` only moves the
pointer back. A refinement must name its `parent` (the current version, or it
is refused as stale) and cite `evidence` (correction ids, run ids), because a
version nobody can trace to a human correction is an invented rule. Git
remains the seed: the first version of a skill is its pinned-source text.

### 3. Every artifact records its skill version

With no store configured, a stage stamps `git:<sha12>` — a digest of the skill
folder's files exactly as the pinned spec source delivered them. With a store
whose folder has a current version, the stage's spec chain is served from the
store (`WikiSkillSpecSource`, whole folder or nothing) and the stage stamps
that version id. The stamp lands on the stage trajectory, `run.json`
(`stages[*].skill_version`, `skill_versions`), the checkpoint record of the
human node that reviewed the stage, and the eval-gate record that judged it.
The CLI prints one `[skills]` line per run.

### 4. Correction pairs are never lost

When a store is configured, every edit-in-place at a human node is written as
a `CorrectionPair` (before, after, reviewer, run, node, and the producing
stage's skill dir and version) into `corrections/<slug>.jsonl`. Recording is
idempotent by correction id, and a differing pair under the same id is refused
rather than overwritten. Without a store the trajectory record already holds
the before/after, so nothing is lost either way. `CorrectionLog.harvest_run`
can back-fill pairs from any run directory.

### 5. Open, and deferred

- ~~**Routing rule for a final-review reject.**~~ **Decided 18 Sep 2026
  (#48): an edit at `final_review` routes nothing and re-runs nothing. It is
  tagged with the agent that wrote the edited block, and that tag is a
  WikiSkill signal only.**

  The reviewer's text is final. What the edit additionally carries is
  `source_step_id` -- the stage whose sentinel block was edited -- so the
  refine loop improves the skill that produced the defect instead of
  inferring ownership from the text. `Engine._keep_corrections` already
  builds its `origins` map from **every** stage in the run record rather
  than from the node's own preceding stage, which is what makes the tag
  resolve correctly at a late node where the document is assembled from
  six agents' work.

  Re-running the owning agent was rejected. Two reviewers have already
  approved the lesson by the time `final_review` edits it, and a re-run
  would spend model calls to produce text that must then not be allowed to
  replace the human's -- so it either discards a correction, which the
  boundary above forbids, or it writes something nobody asked for.
- Still deferred from the plan: 8-way fan-out, project insertion after quiz
  selection, unit-scope tests, Agent 5 assembly in the LMS, celebrations.

### 6. The refinement loop, as built

`wikiskill/refine.py` runs six steps: batch, propose, check the text,
internal eval, regression, then publish or propose. Four points are worth
recording, because each one closes a way the loop could have gone wrong.

**It proposes a harness binding, not a skill text.** A skill folder has three
regions with three owners: `spec/*` is generated from the upstream snapshot,
the body of `SKILL.md` below its verbatim marker is a verbatim copy of the
page it was pulled from, and the harness binding above that marker is the one
hand-written region this repository owns. `wikiskill/regions.py` is that
fence. The frozen half of a published candidate is copied from the **parent**
rather than taken from the proposal, so the law survives a model that ignored
its instructions, and the reassembled file is still checked — a model that
writes its own verbatim marker is caught. A correction whose real answer is
"the law itself is wrong" therefore comes back as a discard with a stated
reason, a flag for a person, never a quiet edit to somebody else's words.

**The internal eval is a stated check, not a judgment.** The candidate is
re-run against the *before* side of every pair in the batch and scored against
the reviewer's *after*. The parent's own output is the baseline, measured on
the same run rather than assumed, so the bar is: no pair may move away, and at
least one must move closer. The score is a character-pair overlap written out
in the module — coarse on purpose, and arguable with nobody.

**The regression set is counted, not differenced.** `wikiskill/regressions.py`
stores previously-good runs for a skill, excluding any step a reviewer
corrected. A candidate that turns one broken block into three has regressed
even though the finding code already existed, so new findings are counted per
code rather than set-differenced.

**The gate seam is a Protocol, not an import.** The ticket asks for regression
checks on the deterministic gates while the import contract forbids WikiSkill
from importing them. `RefineModel` and `SkillTrial` are declared inside the
package and implemented outside it, in `lesson_engine/wikiskill_trial.py`,
which sits in its own import-linter layer above the engine. Its trial replays
the recorded stage through the real `StepRunner` — spec chain loaded under the
candidate skill folder, the stage's agent called, the deterministic gates run —
inside a scratch run store with an in-memory ledger, so a trial can never leave
a commitment or a run directory behind. Only text and finding-code strings
cross the seam back into the package, and the forbidden contract keeps
`wikiskill` from ever importing the module that supplies them. That is why the
contract stays green rather than being widened. `python -m lesson_engine
--refine SKILL_DIR` runs one pass from the command line.

Publishing is gated by `wikiskill_autonomous_publish`, default off. Every pass
— published, proposed or discarded — appends a `refine` trajectory to the
journal, and a discarded candidate's digest is remembered so the loop does not
re-buy the same failure. Correction pairs are never edited; a bad refinement
is a new discarded version.

### Where this supersedes the proposal

Part B / B4 of the proposal ("all landing as reviewed PRs") is superseded
**for skill text only**. Gate mining and anything that would create a new
content standard still land as reviewed PRs or Notion-side suggestions.

### Where the review surface fits

The correction pairs this ADR keeps have exactly one producer: a person at a
review node. **ADR 0005 — the review desk** records how that person's verdict
reaches here, and why the desk itself never writes the correction store. The
short version: the desk prepares what the reviewer sees and stores what they
decide; the engine remains the only writer of a correction pair, because the
pair's identity is derived from the run, the step and the attempt the engine
owns. Read 0005 alongside this one.
