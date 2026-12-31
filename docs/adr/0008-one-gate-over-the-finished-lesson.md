# ADR 0008 — One gate over the finished lesson; the ID owns the final review

- **Status:** Accepted (in force)
- **Date:** 2026-09-19
- **Decided by:** the user, 19 Sep 2026, after an assessment of what in the
  workflow was unnecessary: "Merge the two final checks into one. Lower the
  cap to your recommended amount. Remove PM sign off from the Final review.
  The final review is supposed to be for the ID, then when they pass it off,
  it goes to the PM."
- **Enforced by:** `registry/eval_gates/eval_gate_all.yaml` (25 criteria, both
  prefixes), the lesson lane in `registry/pipeline.json`, the
  `lesson_engine_call_cap` variable in both Terraform roots, and
  `tests/test_eval_gate_all.py`, `tests/test_eval_gate_judgment.py`,
  `tests/test_registry.py`.

## Context

Three things in the lesson lane had outlived the reasoning that put them
there.

**Two whole-lesson gates ran back to back.** Eval Gate JUDGMENT (ADR 0007, 18
criteria) and Eval Gate ALL (ADR 0006, 7 criteria) both sat after both
sign-offs, both carried `judges.scope: lesson` and `retry_cap: 0`, and neither
could change anything: a FAIL stops delivery and calls a person. Their judged
blocks overlapped, JUDGMENT's six being a subset of ALL's nine. Because a
whole-scope FAIL returns a human gate immediately, the second gate never
judged when the first one failed. A reviewer met one list of findings, settled
it, resumed, and only then met the second list. Two round trips with a person
for one lesson, where the second list was knowable at the same moment as the
first.

**The per-lesson call cap could no longer be reached.** It was set to 60 on 18
Sep 2026, when a clean lesson spent about 24 calls and a legitimate worst case
about 55. ADR 0007 retired both critics and the two-tier judgment repair, and
recorded that the cap was "unchanged and now has far more headroom." With the
critics gone a clean lesson spends 11 calls. A cap nothing can reach is not a
rung of the failure ladder; it is decoration.

**Final review asked the PM twice.** `final_review` listed `["ID", "PM"]` and
`pm_sign_off` listed `["PM"]`, with no model step between them. The PM was
stopped on the lesson, then stopped again on the same lesson, and when the ID
made no edit at final review the second stop was on identical content.

## Decision

**One gate over the finished lesson.** Eval Gate JUDGMENT is merged into Eval
Gate ALL and its file is deleted. The surviving gate carries all 25 criteria
under their original ids: `EGA-C1`–`EGA-C7` for the chain between agents,
`EGJ-C01`–`EGJ-C18` for the Step 1 Check judgment rules. Nothing about a
criterion changes — same rule text, same `owner`, same `source` file, section
and quote. Provenance lives on the criterion, not on which file holds it, so
the merge loses none of it, and the rule map tying all 31 critic rules to
their criteria moves into the surviving file's header where the tests still
check it.

`eval_gate_all` is the survivor rather than `eval_gate_judgment` because the
Visual Spec and the Agent 5 skill page both name it, ADR 0006 defines it, and
`unit_pass.gate_passed` already keys the unit pass off it.

**The cap is 45.** Read off the registry rather than estimated: eight stages
at `retry_cap: 2` is three calls per activation, Agent 2 and Agent 4 can each
be sent back twice by their eval gate so they activate three times, and the
three judge calls can run up to seven times between them. A clean lesson
spends 10 and the legitimate worst case is 43, so the cap sits just above it
at 45 — the same relationship the 60 had to the old worst case of 55.

**Final review is the ID's.** `final_review` is `["ID"]`. The PM's stop is
`pm_sign_off`, immediately after, and it is now the only place the PM is
asked. The ID reviews and edits, hands the lesson over, and the PM signs off
on the version the ID settled.

## Consequences

A clean lesson now spends 10 model calls, down from 11, because one judge call
disappeared. That is the smaller half of the gain.

The larger half is human: a failing lesson produces one list of findings
instead of two, at one moment instead of two, and both bodies of rules reach
the reviewer together. The findings still carry their owners, so a chain
failure and a judgment failure on the same lesson arrive addressed to
different agents in the same packet.

Both sign-offs are still required and the gate still runs after them, so ADR
0006's placement holds unchanged. Nothing here collapses a human review node:
there are still eight stops per lesson, and the PM's two stops become one
because the first was a duplicate, not because a review was removed.

The cap can now actually fire. A run that reaches 45 calls has taken every
retry available to it and is by definition not a clean run, so the stop is
informative rather than decorative.

## Alternatives considered

**Keep both gates but run them unconditionally**, so a FAIL at the first still
lets the second judge. This fixes the round-trip problem without a merge, but
it leaves two judge calls, two verdict records and two sets of escalation
prose describing one moment, and it needs a special case in the engine for
whole-scope gates that do not halt. The merge is smaller than the special
case.

**A new gate id such as `eval_gate_final`** covering the union. Rejected: it
renames a gate the Visual Spec, the Agent 5 skill page and `unit_pass` all
name, for no gain in meaning. "Eval over everything" already describes a gate
that judges everything.

**Leave them as two files because two gates with two jobs read better than
one gate with twenty-five criteria**, which is the reason
[ADR 0007](0007-judgment-rules-move-to-an-eval-gate.md) gave for rejecting
this merge one day earlier. That reason was about how the files read. It is
real, and the merged file is longer and carries two headers. It is outweighed
by what the two-gate arrangement costs a person every time a lesson fails:
a second round trip carrying findings that were knowable in the first. The
two criterion prefixes and the section break in the file keep the two bodies
of rules legible where it matters.

**Lower the cap to 30**, which is close to the clean run and would have looked
tighter. Rejected on the arithmetic: a legitimate worst case is 43, so 30
would stop lawful runs that had merely taken their retries, turning a backstop
into a trap.
