# ADR 0007 — The judgment rules move to an eval gate; both critics retire

- **Status:** Accepted; amended by
  [ADR 0008](0008-one-gate-over-the-finished-lesson.md), which merged
  `eval_gate_judgment` into `eval_gate_all`. The rules, their owners and
  their sources are unchanged; only the file that holds them moved.
- **Date:** 2026-09-18
- **Decided by:** the user, 18 Sep 2026: "Delete the language critic, the
  eval with wikiskill will improve the language. Do your recommendation (A)
  with migrating the judgment critic into the eval gates."
- **Enforced by:** the `EGJ-` criteria of
  `registry/eval_gates/eval_gate_all.yaml` and its place in
  `registry/pipeline.json`, the phase line in
  `lesson_engine/gates/eval_gate.py::judge_instructions`,
  `tests/test_eval_gate_judgment.py`, and the absence of
  `lesson_engine/critic.py`, `lesson_engine/gates/critic.py`,
  `lesson_engine/gates/diffscope.py` and `lesson_engine/ladder_judgment.py`.

## Context

The failure ladder in `CLAUDE.md` had a rung after every model stage that ran
two critics over the stage's output:

- a **judgment critic** that read the 31 rules in
  `specs/skills/critic/P1.md`, `P2.md` and `P3.md` (the judgment half of the
  Notion *Step 1 Check* pages, split off by the migration) and reported
  PASS/FAIL per rule. A FAIL sent the failing block through a two-tier repair:
  one targeted Gemini call, then one targeted Fable call, then escalation
  (`ladder_judgment.py`, route reason `judgment_repair`);
- a **language critic** that rewrote wording in place from
  `specs/skills/critic/spec/language_cleanup.md`, followed by a **diff-scope
  gate** (`gates/diffscope.py`) that rejected the pass if the diff touched
  anything but language.

Three things had changed underneath that design since it was drawn.

1. **Eval gates exist now** (ADR 0006). They judge with quoted evidence, they
   route a finding to the agent that owns the fix, and a whole-scope gate
   refuses to re-run approved work. The judgment critic was doing the first
   of those three after every stage, and then doing the opposite of the third.
2. **Every agent's output already reaches a human review node** before the
   next agent reads it. The judgment critic's verdict on a block was
   followed, a moment later, by a person reading the same block.
3. **WikiSkill exists now** (ADR 0004). The language critic patched one
   lesson's wording; the correction loop improves the skill text so the next
   lesson is written right. Those two mechanisms pull in opposite directions,
   and the second is the one the architecture bet on.

The judgment critic and the language critic together were about 14 of the
roughly 24 model calls in a clean lesson run. The language critic was also the
only automated writer with no reviewer behind it, which is the sole reason the
diff-scope gate existed.

## Decision

**The 31 judgment rules become the criteria of one whole-lesson eval gate,
`eval_gate_judgment`.** It sits after PM sign-off and before Eval Gate ALL
(ADR 0008 later merged the two, and these criteria now run inside Eval Gate
ALL under the same ids):

    agent-5-skill-5 -> [FINAL REVIEW] -> [PM SIGN OFF]
        -> <EVAL GATE JUDGMENT> -> <EVAL GATE ALL> -> emit

It is a whole-scope gate under ADR 0006's rules: `judges.scope: lesson`,
`retry_cap: 0`, every criterion carries an `owner`, and a FAIL stops delivery
and calls a person with each finding addressed to the agent that owes the fix.
Thirty rules map onto eighteen criteria (several rules are one rule stated on
two or three phase pages); the map is the `RULE MAP` block in the gate file
and `tests/test_eval_gate_judgment.py` fails if a heading in P1–P3.md is not
on it. P2-C14 stays excluded, as the critic file already recorded.

**The criteria cite the verbatim Notion migration, not the critic's summary.**
`source.file` is `specs/migrated/step1_check_p{1,2,3}.md`, so the existing
quote sweep checks each criterion against the words the reviewers wrote. The
hand-authored `specs/skills/critic/P1–P3.md` stay in the tree as the
migration's record of the split and as the thing the rule map is checked
against; nothing runs them.

**The judge is told the lesson's phase.** The Step 1 Check pages are per
phase and the blocks carry no phase, so `judge_instructions` now states
`The lesson is Phase N.` before the criteria, and each phase-only criterion
says which phases it applies to and tells the judge to PASS, reason quoted,
for the others.

**The language critic is deleted, and the diff-scope gate with it.** Wording
is improved by the eval gates' findings feeding the WikiSkill loop, not by a
model rewriting the lesson in place. With no automated writer left behind the
reviewers, there is nothing for the diff-scope gate to guard.

**The judgment-repair tier is deleted.** `judgment_repair` leaves the route
reasons, `ladder_judgment.py` leaves the ladder, and the model router no
longer has a Gemini-then-Fable block-repair tier. A judgment finding is now a
person's decision, made once, over the finished lesson. (Fable left the
stages too on 19 Sep 2026, [ADR 0009](0009-gemini-is-the-only-model.md).)

**The failure ladder loses three rungs.** "Critic diff touches content",
"Gates still fail after the critic" and "Judgment call fails" are gone from
`CLAUDE.md`; "Judgment call fails" is now a row of the whole-lesson eval gate: stop
delivery, name the owner, no model spend.

## Consequences

A clean lesson run spends roughly 11 model calls instead of 24: one per
stage, one per eval gate. The per-lesson cap of 60 (set 18 Sep 2026) is
unchanged and now has far more headroom.

A judgment defect is caught later than it was — after Agent 5, not after the
stage that wrote it. That is deliberate. The block was going to be read by a
person at the next review node anyway, and the gate's finding reaches the
owning agent's skill as a WikiSkill correction pair, so the fix lands where
the next lesson is written rather than in this lesson's text behind two
reviewers' backs. If review load at the gate shows that a class of defect
should be caught earlier, the answer is a criterion on Eval Gate 1 or a new
step gate after Agent 1 or 3, recorded here, not a critic.

The judge does not open links. Two criteria the Step 1 pages phrase as "opens
and matches" are judged on what the link text and address say; the criterion
tells the judge to PASS with the reason quoted rather than guess when the text
gives it nothing. Link liveness is a deterministic check if it is wanted.

"No invented facts — escalate instead" (P3 E.1, P2 fact checking) becomes a
criterion the judge FAILs when it cannot verify a claim. The person at the
gate is the escalation.

The gate reconciliation map (`registry/gate_config/gate_map.yaml`) loses the
`judgment_critic_owned` disposition; those entries now point at the criteria
that carry them. `id_feedback.yaml` items that named a `critic_rule` name the
criterion instead.

## Alternatives considered

**Keep the judgment critic as a read-only reporter after each stage.**
Rejected. It would be a second judge over the same block a person is about
to read, at one model call per stage, and its findings would have no address:
a step-gate finding re-runs the step, which is what the human review node
exists to decide.

**Put the rules on new step gates after Agents 1 and 3 instead of one
whole-lesson gate.** Rejected for now. The user's pipeline diagram, which is
the primary source, has eval gates only after Agents 0, 2 and 4; adding gates
that re-run agents is a diagram change the user has not made. Recorded above
as the move to make if the gate's review load says so.

**Fold the rules into Eval Gate ALL.** Rejected here, and **reversed the next
day by [ADR 0008](0008-one-gate-over-the-finished-lesson.md)**. The reasoning
below weighed how the two files read. What it missed is what two gates in
series cost a person: the first FAIL halts the run, so the second gate never
judges, and the reviewer meets its findings only on the next pass. The
original wording, kept for the record: "That gate's header restricts it to
claims that span two or more agents, and the judgment rules are mostly claims
about one agent's prose. Two gates with two jobs read better than one gate
with twenty-five criteria and two headers."

**Keep the language critic but run it only once, over the finished lesson.**
Rejected by the user: the language is the WikiSkill loop's to improve. A
writer with no reviewer behind it would also have kept the diff-scope gate
alive for one call per lesson.
