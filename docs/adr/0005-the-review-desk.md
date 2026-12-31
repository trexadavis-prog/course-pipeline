# ADR 0005 — The review desk: where a person's judgement enters a run

- **Status:** Accepted (in force)
- **Date:** 2026-09-18
- **Enforced by:** the `engine | review` layer line and the `forbidden`
  import-linter contract in `pyproject.toml` ("The review surface records
  human judgement and produces none of the work it judges"),
  `lesson_engine/review/` (packet, desk, page),
  `RunStore.write_review` / `RunStore.answer_approval`,
  `tests/test_review_desk.py` and `tests/test_checkpoints.py`.

## Context

Build-order row 5 (#43) asks for the human review interface, wired to
trajectory logging and to the WikiSkill correction store. Until now a review
node was a JSON file a person wrote by hand into `approvals/<node>.json`:
`FileApprovalProvider` read it and the run moved on. That is enough to test a
pipeline and not enough to run one. A reviewer could not see what they were
judging, could not see the eval gate's findings, could not be told which
verdicts the node allows, and could produce a decision the engine would only
reject three steps later.

Three constraints shape the answer.

1. **Never discard a human correction.** An edit is evidence; it is the input
   to skill refinement, and it must survive a crash between the reviewer
   pressing submit and the engine acting.
2. **ID nodes are human review nodes, never model calls.** The interface must
   not be able to do the work it is judging, and that must be structural
   rather than a matter of discipline.
3. **Decision 5.** Final review is approve or edit-in-place; the engine's
   run-ending REJECT is offered nowhere; the send-back is a re-run of the
   skill that owns the defect (#41), not a new kind of event.

## Decision

**The review surface is three modules with one direction of dependency.**
`review/packet.py` reads a run and builds what the node shows; `review/page.py`
renders that as one self-contained HTML file with no script and no network;
`review/desk.py` is the only writer. The package sits on the engine's layer
line, so neither may import the other, and a forbidden contract additionally
puts gates, the structure schema, the ledger, the registry loader, the agents
and the emitters out of its reach. The desk holds a `RunAdvancer` protocol
with a single `resume(run_id)` method — the seam through which the engine is
called, and the only thing the desk knows about it.

**A verdict is checked before anything is written.** A verdict the node does
not offer, a reviewer with no seat there, a selection outside a bank's bound,
an edit naming a block nobody produced, an empty edit, a send-back with no
reason or an unknown defect: each raises `ReviewError` with nothing on disk.
The reviewer gets a sentence, not a half-valid decision the engine discovers
later.

**The reviewer's work lands before the decision that acts on it.** `submit`
writes `review/<node>-<n>.json` first and `approvals/<node>.json` second. The
review file holds the verdict, the seat, the before/after of every edited
block and the skill version the block was produced under. `n` counts
submissions, not attempts, so a second submission never overwrites a first.

**A decision answers one visit to the node.** Decisions carry
`answers_attempt`, the trajectory attempt they were made at, and the engine
copies each decision it has acted on to `approvals/answered/<node>-<n>.json`
through the RunStore. `FileApprovalProvider` will not hand the same visit's
decision over twice. A decision written by hand with no `answers_attempt` is
still taken at face value, which is the right reading of a file a person is
editing directly.

**The engine remains the only writer of the correction store.** The desk
writes no correction pairs. `Engine._keep_corrections` already derives them
from the checkpoint trajectory, and `correction_id` is a hash of run, step,
attempt and block — a second writer would collide on it and raise. What this
work added was the missing attribution: `ApprovalDecision.role`, carried into
the trajectory's `human` record and out again as `CorrectionPair.reviewer_role`
and `.reason`.

## Consequences

- A reviewer sees the output beside the inputs it was given, the judge's
  per-criterion verdict with the quoted rule and the file it came from, each
  option bank with its real bound, the verdicts the node allows, and the
  decisions already made at that node.
- The interface cannot run a stage, and the engine cannot be written to depend
  on a human interface being present. Both directions are import-linter
  failures, not review comments.
- `lesson-engine --review RUN_ID` shows the node and writes the page;
  `--review-submit FILE` decides and resumes. The review path passes
  `FileApprovalProvider` explicitly, so a mocked run cannot auto-approve over
  a person's decision.
- Nobody has to run that command to find out a run is waiting. At every halt
  the engine calls the `ReviewDelivery` seam it was wired with (19 Sep 2026):
  `ReviewPageDelivery` renders the same page the desk shows, writes it into
  the run as `review/<node>-<attempt>.html` through the run store -- so the
  mirror carries it to the runs bucket with the rest of the run -- and posts
  its path, its `gs://` address when the store has one, and the submit
  command through the notifier the failure ladder already uses. The engine
  still cannot import the review package: the Protocol lives in `approvals`,
  the CLI and the Agent Runtime adapter do the wiring, and an engine with
  nothing wired halts anyway and records `review_not_delivered`. A delivery
  that raises is recorded as `review_delivery_failed`, quoted in the halt
  message, and never un-halts the run.
- An edit made at a node lands in the WikiSkill correction store on the same
  resume, tagged with run id, step id, skill directory, skill version,
  reviewer role and the reason given. No manual step, which is what #43 asks
  for.
- A send-back re-runs only the skill that owns the defect and comes back to
  the same node, where the reviewer reads the new draft. The old decision
  cannot settle it.

## Alternatives considered

- **Let the desk write correction pairs directly.** Rejected: two writers of
  one id space, and the second write of an id raises `WikiSkillError` by
  design. The desk keeps its own durable record instead.
- **Serve the review page from a web application.** Rejected for now: nothing
  is deployed, and deployment is a separate decision (#53). A file that opens
  from the run directory needs no infrastructure to be useful.
- **Move the answered decision aside instead of copying it.** Rejected: run
  artifacts are mirrored, the mirror has no delete, and a file removed locally
  comes back on the next container. The copy is additive and mirrors cleanly.
- **Tell a stale decision apart by its content.** Rejected: a reviewer who
  approves the same node again after a retry writes the same words, and
  suppressing that would strand the run. The visit number is the fact that
  actually distinguishes them.
