# ADR 0006 — Eval over everything: the gate that stops delivery

- **Status:** Accepted; extended by
  [ADR 0008](0008-one-gate-over-the-finished-lesson.md), which merged the
  Step 1 Check judgment rules into this same gate. The placement decided
  here -- after both sign-offs, no retry -- is unchanged.
- **Date:** 2026-09-18
- **Enforced by:** `registry/eval_gates/eval_gate_all.yaml` and
  `registry/eval_gates/eval_gate_unit.yaml`, the whole-scope rules in
  `EvalGateDefinition.load` and `StepRegistry._validate_whole_scope_gate`,
  `defect_owners` in `registry/pipeline.json`,
  `lesson_engine/gate_load.py`, `lesson_engine/unit_pass.py`,
  `tests/test_eval_gate_all.py` and `tests/test_unit_pass.py`.

## Context

Build-order row 9 (#47) asks for a whole-pipeline eval that loops back to
WikiSkill. Eval Gates 0, 1 and 2 each judge one agent's output on its way to
the next agent, which means each of them can only see one link of the chain.
Every defect that matters most is a claim about two links at once: a script
that teaches an objective the quiz never assesses, an activity that outruns
the lesson it grows from, a bridge the reviewer picked and the page did not
use. Nothing in the pipeline was positioned to see any of those.

Three facts about where such a gate has to sit shape everything below.

1. **It runs after two people have signed the lesson off.** Final review and
   PM sign-off are both behind it. Anything it does happens to work a human
   has already approved.
2. **It judges no single agent.** Its criteria are about how agents' outputs
   fit together, so a failure has no natural address.
3. **The one cross-lesson rule cannot live in a lesson run at all.** A lesson
   run holds one lesson, so nothing inside it can compare two.

## Decision

**A gate may declare a scope instead of a judged step.** `judges.scope` is
`step` (the default), `lesson`, or `unit`. A gate with a whole scope names no
`judges.step_id`, and the loader refuses one that tries: naming a step would
say every failure is that step's, which is the question the gate exists to
answer.

**A whole-scope criterion carries an `owner`, and the registry resolves it.**
The criterion names a defect category; `defect_owners` in `pipeline.json` maps
that category to exactly one step id. A judge therefore cannot invent an
address for its own finding, and an owner no `defect_owners` entry resolves is
a registry error rather than a finding that reaches nobody. Every criterion is
still quoted from a skill entry point, so no agent is held to a rule its own
page does not state.

**`retry_cap` is 0 and the gate never re-runs a stage.** A retry here would
send a person's approved work back to a model behind their back. A failure
stops delivery — the run halts at the gate, nothing reaches the emitter — and
a human settles it. Their correction is filed as a WikiSkill pair under the
skill that wrote the block, with the criterion, the scope and the owning agent
attached, so what the gate found teaches the agent that owes the fix.

**The escalation names only the owners that actually failed.** The gate can
address seven criteria to five agents; a verdict that failed one criterion
owes one agent a fix. Naming all five would send four of them looking for a
defect nobody reported.

**The unit-scope gate is not a pipeline step.** `eval_gate_unit` sits in the
registry unreferenced — the only gate allowed to — and runs from the CLI
(`--unit-pass RUN_ID …`) once every lesson in a unit has passed
`eval_gate_all`. It is deterministic and read-only: it opens the ledger to look
rows up and writes nothing, because a pass that could write could settle its
own finding. Its verdict records `kind: deterministic` so nobody reads it as a
model's answer.

**Escalation load is written to the run manifest.** Per gate, per agent, and
in total, on every run including the ones where nothing escalated. CLAUDE.md
names escalation load as the metric that says whether the gate suite is
working, and a number recorded only on bad runs cannot tell a quiet suite from
an asleep one.

## Consequences

The ledger's two holes are now covered, and they are worth naming because
nothing else in the engine covers them. `UNIQUE(unit, commitment_type, value)`
refuses a duplicate row, not a duplicate claim: when a second lesson commits a
term the first already owns, the writer hands back the existing row and the run
carries on, so two lessons teach the same term and neither knows. The
constraint is also exact text, so "Photosynthesis" and "photosynthesis" are two
rows and no rule is broken at all. The unit pass checks both, once for
vocabulary and once for sources.

A unit pass refuses rather than guesses. No lessons, lessons spanning two
units, or a lesson that has not passed `eval_gate_all` are all preconditions,
not criteria: an unfinished unit gets no verdict rather than a failing one. A
commitment type the registry declares and the gate has no criterion for is
likewise a refusal, which is what will fire the day props, hooks or scriptures
get a registry row.

The reviewer at the gate sees the decisions the gate comes after. Every
approval already recorded for the lesson is shown beside the verdict, because
somebody being asked to disagree with two colleagues should be told that is
what they are doing.

Agent 0 is not addressable from this gate. The course map is approved and
judged on the course lane before any lesson runs, so a lesson-scope finding
against it would re-open a course every finished lesson depends on. A defect
in the map is an Eval Gate 0 matter.

## Alternatives considered

**Let the gate retry the owning agent.** Rejected. It would make this a second
critic loop, which the failure ladder in CLAUDE.md forbids, and it would
re-run work a person approved without telling them.

**Give the gate a judged step — the last agent.** Rejected. Agent 5 assembles
the page and owns three of the seven criteria, but the other four belong to
Agents 1, 3 and 4. Pointing every failure at the assembler would charge the
wrong agent four times out of seven and teach the wrong skill each time.

**Run the cross-lesson check inside the last lesson of a unit.** Rejected. It
would make one lesson's run depend on every other lesson's state, and the
"last" lesson is only last by accident of scheduling.

**Let the unit pass write the ledger rows it finds missing.** Rejected. A pass
that can write can settle its own finding, and the row it wrote would look
exactly like a row an agent committed.
