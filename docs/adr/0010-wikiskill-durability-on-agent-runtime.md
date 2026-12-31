# ADR 0010 — WikiSkill durability on Agent Runtime

- **Status:** Accepted (in force)
- **Date:** 2026-09-21
- **Supersedes nothing.** Completes the gap ADR 0003 left: it made run
  artifacts and the ledger durable and did not decide WikiSkill.
- **Enforced by:** `tests/test_wikiskill_durability.py` (an ephemeral root
  refuses every write and still reads; the derivation from
  `LESSON_ENGINE_RUNS_BUCKET`) and
  `tests/test_wikiskill.py::test_on_a_deployment_a_lost_correction_is_reported_rather_than_lost_quietly`
  (the run note a refused correction leaves, end to end).

## Context

`wikiskill/store.py` is a plain file tree under a `WikiSkillRoot`. On Agent
Runtime that root is container-local disk, which ADR 0003 already established
is not durable: replicas are replaced without notice.

Correction pairs and skill refinements are the pipeline's learning record —
accumulating is the entire point of WikiSkill. On a replica restart the tree
would be empty, and **nothing would report anything wrong**, because an empty
overlay is a legitimate state. It means "no refinements yet", which is exactly
what a freshly wiped tree looks like. The failure is indistinguishable from
correct behaviour, which is what makes it worth an ADR rather than a ticket.

Issue #59 offered three options: mirror it the way runs are mirrored, back it
with Firestore, or declare it out of scope for the first deployment with an
explicit refusal. Investigating the first two changed the shape of the answer,
so both the interim behaviour and the end state are recorded here.

### Why the run mirror is the wrong mechanism

`RunArtifactMirror` is `write(run_id, relpath, local_path)` plus
`restore(run_id, root)`. It fits runs because a run has a **unit** (the run id)
and a **moment** (opening the run) at which the whole unit can be pulled back,
and because **one run lives on one replica at a time** — a halted run resumes
somewhere else, but never in two places at once.

WikiSkill has none of those three properties:

- there is no unit smaller than the whole corpus, so `restore` is an unbounded
  cold-start download on the first step of every run;
- there is no moment — the overlay is read during spec assembly on *every*
  step, not once per run;
- every replica writes it concurrently. Two replicas each refining a skill
  would each mutate their own local tree, and the later mirror write would
  silently win. Runs never face this; WikiSkill would face it constantly.

Reaching for `GCSRunArtifactMirror` because it is already there would look
right and lose refinements under concurrency. That is the trap this ADR exists
to mark.

### Why Firestore is not the answer either

The ledger is Firestore, and the shapes are nothing alike. The ledger is a set
of short rows under a uniqueness constraint. WikiSkill is a tree of documents
addressed by path, where a version body is many files and the version id is a
**content hash** of them. Mapping that onto documents means re-implementing the
store's layout in a second vocabulary, and the import-linter WikiSkill contract
(ADR 0004) forbids WikiSkill from importing the ledger, so none of the existing
Firestore code would be reusable from inside the package anyway.

### What the store's own rules already tell us

Almost everything WikiSkill writes is immutable and content-addressed: a
version id is the hash of its content, an id that already exists is never
rewritten, and nothing is ever deleted. That is object storage's native shape.
Exactly two things mutate — the `current.json` pointer, and the
`corrections/<slug>.jsonl` append — and both have known object-storage answers
(a generation precondition for the pointer's compare-and-set; one object per
correction instead of an append to a shared file).

And WikiSkill already has **one write primitive**: `WikiSkillRoot.write_text`.
There is no second path. Whatever backs the package durably belongs behind that
one method.

## Decision

### 1. The end state is a durable `WikiSkillRoot` backend, not a mirror

When WikiSkill writing is needed on Agent Runtime, the work is a read-through /
write-through object-storage implementation **behind `WikiSkillRoot`** — same
bucket family as runs, no restore step, no cold-start download, a generation
precondition on `current.json`, and one object per correction pair. It is not a
`RunArtifactMirror`, and the mirror must not be adapted into one.

This is recorded now, unbuilt, so the next person does not rediscover the
concurrency problem after writing the mirror adapter.

### 2. For the first deployment, WikiSkill is read-only — and says so

The first deployment is the practice dry run (#30), which is mocked. A mocked
run produces no refinement anyone wants to keep, so building §1 before it would
delay the dry run for a capability the dry run does not exercise.

So option 3, with the refusal made real: on a deployment, the git seed is still
read — a read-only overlay is a legitimate and useful state — and **every write
is refused**. A refusal is a recorded outcome, not a crash: the correction path
already catches `EngineError` and writes a `correction_pairs_not_stored` note
with the reason into the run, so the loss is visible in the run record instead
of being a tree that is quietly empty next time.

The refusal lives in `WikiSkillRoot.write_text`, because that is the single
write primitive and because the property being asserted — "this directory does
not survive" — is a property of the directory.

### 3. Ephemerality is derived, not remembered

A flag a deployer must remember to set is the same silent-default trap in a new
costume. `LESSON_ENGINE_RUNS_BUCKET` already means "this is Agent Runtime and
local disk is not durable" (ADR 0003), so it is the signal:

| `LESSON_ENGINE_RUNS_BUCKET` | `LESSON_ENGINE_WIKISKILL_DURABLE` | WikiSkill writes |
| --- | --- | --- |
| unset | unset | allowed — local disk is durable |
| set | unset | **refused** — a deployment with no WikiSkill backing |
| either | set truthy | allowed — an operator asserting a durable root |
| either | set falsy | refused |

The explicit key exists so that a future mounted-durable root, or §1 once it is
built, can be asserted without editing the derivation. Nothing needs setting
for today's correct behaviour in either direction.

## Consequences

- The dry run can proceed. WikiSkill reads its git seed and refuses to write,
  and every refusal is in the run record.
- **§2 must not survive into a real-model deploy.** A real run produces
  corrections worth keeping, and refusing them is data loss with a receipt
  rather than data loss without one. §1 is the blocker for that milestone,
  tracked on #59.
- `wikiskill_autonomous_publish` (ADR 0004) is unaffected and stays off: it
  governs whether a passing refinement is published without a person, which is
  a separate question from whether a publish persists at all.
- The import-linter WikiSkill contract is untouched. §1's backend sits behind
  `WikiSkillRoot`, inside the package, and needs none of the modules the
  contract forbids.
