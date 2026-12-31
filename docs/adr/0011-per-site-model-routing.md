# ADR 0011 — Per-site model routing: the map, and why it is not in force yet

- **Status:** Draft. **Nothing in the code changes.** [ADR 0009](0009-gemini-is-the-only-model.md)
  stays in force: Gemini 3.8 Flash at `thinking_level=high` is the only model
  the engine calls. This ADR records the routing to adopt later and the
  evidence that would move it to Accepted.
- **Date:** 2026-09-21
- **Decided by:** the user, 21 Sep 2026: "For testing, I want everything on
  Gemini 3.8 flash high. But in the future I want to run this switch to these
  models."
- **Enforced by:** nothing yet, deliberately. The enforcement that exists is
  ADR 0009's: one provider in `src/lesson_engine/model_router.py`, one runner
  mode in `src/lesson_engine/agents.py`, and the actual-model verification
  that refuses a runner whose configured model does not match the routing
  decision. Adopting this ADR means adding to that surface, not relaxing it.

## Context

ADR 0009 collapsed a two-tier router to one model on 19 Sep 2026. Its argument
was not that Gemini 3.8 Flash is the best model at every site. It was that the
second tier had never been called, doubled the deployment surface to verify,
carried a large price premium on routes nobody had run, and sat behind human
review nodes that turn a weaker draft into a correction rather than a defect.
All four points still hold. No real model call has been made from this
repository.

The question ADR 0009 did not answer is the one asked on 21 Sep: given that
the engine calls a model at a known, finite set of places, which model belongs
at each one. ADR 0009 left the door open for exactly this — "Re-adding a
second model is a new ADR" — and named the evidence it wants: human correction
minutes per accepted lesson.

This ADR writes the map down while the reasoning is fresh, so that the pilot
has something specific to confirm or refute, and so that the first real run is
not also the first time anyone thinks about routing.

### Every site a model is called

Three purposes exist, in `model_router.py`: `stage`, `repair`, `eval_gate`.
Everything else in the engine is deterministic code. In particular the gates
in `src/lesson_engine/gates/`, the emitter, and Eval Gate UNIT contain no
model call at all — `registry/eval_gates/eval_gate_unit.yaml` says so in its
own header, because every criterion it holds is a fact about ledger rows.

**Generation (`purpose: stage`) — eight registry rows in `registry/steps/base.json`:**

| Step | What the call demands | Quality control behind it |
| --- | --- | --- |
| `agent-0-skill-0` course map | Plan a whole unit at once: prop, hook and scripture spread across eight lessons without collision. Longest context. Runs once per course; a defect propagates into every lesson. | ID review, then Eval Gate 0 |
| `agent-1-skill-1` research + Learn It script | The prose a human performs on camera. Voice, sourcing, word budget. The one genuine writing job in the pipeline. | ID review only |
| `agent-1-skill-1.2` Reason & Relate | Short, faith-sensitive prose under the ID-22 hand-off ban. Small output, high judgment density. | ID review only |
| `agent-2-skill-2` production handoff | A restraint task. The skill page forbids it from touching approved prose; it packages. | Eval Gate 1, then PM |
| `agent-3-skill-3.1` teacher option bank | Divergent generation — many options for a human to choose among. | ID selects one |
| `agent-3-skill-3.2` student adaptation | Constrained transform of an already-selected option. | ID review |
| `agent-4-skill-4` lesson quiz bank | Volume plus hard format rules. | `lesson_quiz_distribution`, `lesson_quiz_format`, then ID selection, then Eval Gate 2 |
| `agent-5-skill-5` LMS record | Copy-exact skeleton assembly. Nearly mechanical. | Structural gates, ID final review |

**Repair (`purpose: repair`).** Block-scoped, up to each row's `retry_cap`
(2 everywhere today). The failing block alone goes back to the stage's own
agent with the violations quoted.

**Judging (`purpose: eval_gate`) — four gates:** Eval Gate 0 (5 criteria),
Eval Gate 1 (7), Eval Gate 2 (8), Eval Gate ALL (25: `EGA-C1`–`EGA-C7` plus
`EGJ-C01`–`EGJ-C18`). Eval Gate UNIT (4) is deterministic and is not on this
list.

## Decision

### 1. Testing runs on one model

Every site above uses Gemini 3.8 Flash at `thinking_level=high` until the
pilot produces a measurement. This is ADR 0009 unchanged, restated here so
that the table below is never mistaken for current behaviour.

### 2. The target map

Adopt this only with the evidence in §4.

| Site | Target model | Reason |
| --- | --- | --- |
| `agent-0-skill-0` | **Opus 5** (`claude-opus-5`) | Highest blast radius and lowest frequency. One call per course, amortized over every lesson in it. Nothing downstream can detect a badly spread map except a person's correction time. |
| `agent-1-skill-1` | **Fable 5.1** (`claude-fable-5-1`) | The only site whose output is performed prose, and the only generation site with no deterministic gate or human selector standing behind it — just one ID reading it. Prose quality is the variable ADR 0009 declined to pay for without measurement; this is where the measurement should look first. |
| `agent-1-skill-1.2` | **Fable 5.1** | Same argument, plus faith sensitivity. This is what the `sensitive_faith_source` route reason was invented to name. |
| `agent-2-skill-2` | Gemini 3.8 Flash | The task is not rewriting; it is packaging without rewriting. Instruction-following against a spec, judged immediately by Eval Gate 1. |
| `agent-3-skill-3.1` | Gemini 3.8 Flash | Breadth beats polish when a human picks one option from a bank. More options for the same spend is the better trade. |
| `agent-3-skill-3.2` | Gemini 3.8 Flash | Constrained transform of content a person already approved. |
| `agent-4-skill-4` | Gemini 3.8 Flash | Volume, with two deterministic gates counting and format-checking the whole bank before anyone reads it. |
| `agent-5-skill-5` | Gemini 3.8 Flash | Copy-exact assembly. The structural gates carry the correctness; a stronger model buys nothing a gate is not already deciding. |
| **Every `repair` call** | **Inherits the failed stage's model** | Not a cost decision. A repaired block is merged back into an artifact the rest of which is in the original model's voice. Switching models for the repair seams the artifact, and the seam lands precisely in the block a gate already flagged as marginal. |
| Eval Gate 0 | **Opus 5** | Judges the map before any lesson runs; same amortization as Agent 0. |
| Eval Gate 1 | **Opus 5** | The money gate. A film crew shoots from the package this gate clears, so a missed defect costs a reshoot rather than an edit. |
| Eval Gate 2 | **Sonnet 5** (`claude-sonnet-5`) | Eight criteria on a narrow artifact, with the counting and format work already done deterministically at the agent step. |
| Eval Gate ALL | **Opus 5** | Twenty-five criteria over the finished lesson, `retry_cap: 0`, after both sign-offs. The last thing between a lesson and a learner. |
| Eval Gate UNIT | — | Deterministic. Stays that way. |

Haiku 4.5 is deliberately unassigned. Every site here loads a full spec chain
and either writes long-form against it or renders sourced judgments with
quoted evidence. There is no cheap-classification slot in this design.

### 3. Why the judges are the strongest case

The generation half of the table is a quality bet, and ADR 0009 is right that
quality bets need measurement. The judging half rests on a different argument
that does not reduce to model prestige: **correlated blind spots.** A judge
drawn from the same family as the writer systematically fails to notice what
that family systematically does. Splitting the judge from the writer buys
error decorrelation, which is a property of the pair, not a ranking of either
model. It would be worth doing even if the two models scored identically in
isolation.

That argument is strongest at Eval Gate ALL: one call per lesson, last gate
before delivery, and it cannot re-run anything — its only output is a verdict
and findings for a person.

### 4. What moves this from Draft to Accepted

ADR 0009 named the measurement and this ADR does not lower the bar:
**human correction minutes per accepted lesson**, attributed to the step whose
output was corrected.

The cheapest way to get it is a **shadow judge**: run a second-provider Eval
Gate ALL alongside the Gemini one for a batch of pilot lessons, record both
verdicts, and compare what each catches that the other misses. One extra call
per lesson, no change to what the pipeline delivers, and it tests the
decorrelation claim in §3 directly rather than by argument. If the two judges
produce the same findings, §3 is wrong and the judge rows of the table should
be dropped.

The generation rows need per-step correction-minute data from real ID review,
which the pilot produces as a by-product once lessons are actually being
reviewed.

## Consequences

**If adopted**, the surface ADR 0009 removed comes back, in part and
knowingly: a second provider runner (git holds the deleted `RuntimeAgentRunner`
and the `claude_vertex` client module), a router tier that varies by site
rather than by scope, config keys and their environment variables, the
`anthropic[vertex]` optional dependency and its import-linter layer, a
Terraform variable in both roots, and a second model to enable in Model Garden
and verify at deploy time. Three models rather than one means three model IDs
in the prerequisite list. Keeping Claude on Vertex holds it to a single
platform and a single set of credentials, which is the main thing that makes
the re-expansion cheaper than the one ADR 0009 rejected.

**The per-lesson call cap is unaffected in count but not in cost.** The cap is
45; a clean lesson spends 10 and the legitimate worst case is 43 (ADR 0008).
Routing changes what each call costs, never how many are made. Eval Gate ALL
is one call of the eleven.

**Two routing axes would then exist.** This ADR routes by *site*. ADR 0009
kept the five non-default `route_reason` values (`gold_fixture`, `capstone`,
`nuanced`, `voice_rescue`, `sensitive_faith_source`) as the natural place to
hang a per-*lesson* policy. They compose — a `voice_rescue` lesson could lift
Agent 1's model further — but each axis needs its own measurement, and adding
both at once would make neither legible in the telemetry.

**Telemetry needs one change.** `tier` currently reports `gemini_primary` or
`gemini_gate_repair`, values that describe scope because scope was the only
thing that varied. Under per-site routing the tier has to name the site's
policy, or a reviewer cannot tell from `model_calls.json` whether a call got
the model the map says it should. The actual-model verification already
present is what makes that record trustworthy and must not be weakened.

**Until then, nothing changes.** A reader who finds this file should assume
`model_calls.json` shows `gemini-3.8-flash` at every site, and treat a
deviation as a bug.

## Alternatives considered

**Adopt the map now and measure afterwards.** Rejected by the same reasoning
ADR 0009 used, and by the user's own instruction for the testing phase: the
first real run should have one model to enable and one model ID to verify
before it is asked to prove anything about lessons. A run that changes routing
and provider at the same moment as it first touches a real provider cannot
attribute a failure to either.

**Record nothing and revisit after the pilot.** Rejected: the pilot is the
only chance to collect per-step correction minutes cheaply, and it will not
collect them unless someone decided beforehand which comparison matters. A map
written after the data is a map fitted to it.

**Route only the judges and leave every generation site alone.** This is the
strongest subset and may well be where this ADR lands after §4. It is not the
decision here only because the generation rows cost nothing to record now and
would otherwise have to be re-derived.

**Use a cheaper model for repair calls.** Rejected on coherence grounds, set
out in the table: the repaired block is merged into an artifact written by
another model, at exactly the point a gate already found marginal.
