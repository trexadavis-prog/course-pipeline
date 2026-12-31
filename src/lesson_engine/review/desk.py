"""The review desk: where a person's verdict enters the run.

The desk is the whole of the human-review interface's write path, and it is
deliberately small:

1. It **shows** a :class:`~lesson_engine.review.packet.ReviewPacket` -- the
   agent's output beside its inputs, the judge's evidence, the option banks.
2. It **checks** a submission against that packet before anything is written:
   a verdict the node does not offer, a reviewer who does not sit here, a bank
   kept outside its declared count, an edit naming a block nobody produced --
   each is refused to the person's face rather than written out and discovered
   by the engine two steps later.
3. It **writes the person's work first** (``review/<node>-<attempt>.json``,
   with the before and after of every edited block) and the decision the
   engine reads second. A correction therefore exists on disk before anything
   can act on it, which is what "never discard a human correction" means when
   the process can be interrupted.
4. It **hands the run back to the engine**, which is the only thing that
   writes trajectories, correction pairs, blocks or the ledger.

What the desk cannot do is as much of the design as what it does. It holds no
model, no agent and no router, so it cannot answer for the reviewer; it holds
no engine, only a resume seam, so it cannot run a stage itself; and it writes
nothing outside ``review/`` and ``approvals/`` in the run directory. The
import contract in ``pyproject.toml`` is what makes those structural rather
than intended.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from ..approvals import APPROVE, SEND_BACK, ApprovalDecision
from ..decision_validation import (
    validate_edits,
    validate_next_cosign_role,
    validate_reopen_script,
)
from ..errors import ReviewError
from ..registry import StepRegistry
from ..runstore import RunArtifactMirror, RunStore, read_review_records
from .packet import (
    APPROVE_VERDICT,
    EDIT_VERDICT,
    SEND_BACK_VERDICT,
    Reviewer,
    ReviewPacket,
    build_packet,
    pipeline_of,
)

#: Which engine decision each offered verdict becomes. An edit in place is an
#: approval carrying the person's own text: the run goes on, and what changed
#: is the correction pair.
ENGINE_DECISION = {
    APPROVE_VERDICT: APPROVE,
    EDIT_VERDICT: APPROVE,
    SEND_BACK_VERDICT: SEND_BACK,
}


@runtime_checkable
class RunAdvancer(Protocol):
    """The one thing the desk asks of the engine: carry on from where we are.

    Satisfied by :class:`lesson_engine.engine.Engine`. The desk holds this
    seam and not the engine itself, so the review surface cannot run a stage,
    judge a gate, or write a block on the reviewer's behalf.
    """

    def resume(self, run_id: str) -> Any: ...


@dataclass(frozen=True)
class Submission:
    """What one reviewer did at one node."""

    verdict: str
    reviewer: Reviewer
    #: Why. Required for a send-back; kept with the correction pair otherwise.
    reason: str = ""
    #: Send-back only: the defect category the registry maps to the owning skill.
    defect: str | None = None
    selections: Mapping[str, Sequence[str]] = field(default_factory=dict)
    #: ``{block name: the reviewer's own version}``.
    edits: Mapping[str, str] = field(default_factory=dict)
    #: Step 6 SME flag that approves Track A while reopening Track B script editing.
    reopen_script: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict,
            "reviewer": self.reviewer.to_dict(),
            "reason": self.reason,
            "defect": self.defect,
            "selections": {k: list(v) for k, v in self.selections.items()},
            "edits": dict(self.edits),
            "reopen_script": self.reopen_script,
        }


@dataclass(frozen=True)
class EditRecord:
    """One block changed in place, both sides, before the engine sees either."""

    block: str
    before: str
    after: str
    produced_by: str | None
    skill_dir: str | None
    skill_version: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "block": self.block,
            "before": self.before,
            "after": self.after,
            "produced_by": self.produced_by,
            "skill_dir": self.skill_dir,
            "skill_version": self.skill_version,
        }


@dataclass(frozen=True)
class SubmittedReview:
    """The receipt: what was written, where, and what the engine will read."""

    packet: ReviewPacket
    submission: Submission
    decision: ApprovalDecision
    edits: tuple[EditRecord, ...]
    review_path: Path
    approval_path: Path


@dataclass(frozen=True)
class ReviewOutcome:
    """A verdict taken all the way: written, then acted on by the engine."""

    submitted: SubmittedReview
    result: Any = None
    #: Where the reviewer looks next -- often the same node, re-run.
    next_packet: ReviewPacket | None = None


class ReviewDesk:
    """One run's human nodes, as a surface a person can act through."""

    def __init__(
        self,
        runs_root: str | Path,
        registry: StepRegistry,
        *,
        advancer: RunAdvancer | None = None,
        mirror: RunArtifactMirror | None = None,
    ):
        self.runs_root = Path(runs_root)
        self.registry = registry
        self.advancer = advancer
        # Without this the desk can only review runs that halted on the same
        # disk it is reading. On Agent Runtime that disk is gone: the replica
        # that halted the run was replaced, and the run lives in the bucket.
        # The mirror is what makes the desk openable from anywhere, and it is
        # handed in by the composition root because `build_run_mirror` lives
        # in the engine, which the review surface may not import.
        self.mirror = mirror

    # ---- reading --------------------------------------------------------
    def store(self, run_id: str) -> RunStore:
        return RunStore.open(self.runs_root, run_id, mirror=self.mirror)

    def pending_nodes(self, run_id: str) -> tuple[str, ...]:
        """All human nodes this run is currently waiting at, in topological order."""
        return self._pending_nodes(self.store(run_id))

    def pending(self, run_id: str) -> str | None:
        """The human node this run is waiting at, if it is waiting at one."""
        return self._pending(self.store(run_id))

    @staticmethod
    def _pending_nodes(store: RunStore) -> tuple[str, ...]:
        pipeline = pipeline_of(store)
        waiting: list[str] = []
        for entry in pipeline.ready_steps(store.record.stages):
            if entry.is_checkpoint:
                waiting.append(entry.step_id)
            elif entry.is_quality_check:
                gate = store.record.quality_checks.get(entry.step_id) or {}
                # Until its retries are spent the gate is a judge, not a node a
                # person sits at. Only an exhausted gate is waiting for anyone.
                if gate.get("awaiting_human"):
                    waiting.append(entry.step_id)
        return tuple(waiting)

    @classmethod
    def _pending(cls, store: RunStore) -> str | None:
        nodes = cls._pending_nodes(store)
        return nodes[0] if nodes else None

    def packet(self, run_id: str, node: str | None = None) -> ReviewPacket:
        """What the reviewer at ``node`` is shown; by default, wherever the run waits."""
        store = self.store(run_id)
        target = node or self._pending(store)
        if target is None:
            raise ReviewError(
                f"run {run_id} is not waiting at a human node "
                f"(status {store.record.status!r}); there is nothing to review"
            )
        return build_packet(store, self.registry, target)

    # ---- writing --------------------------------------------------------
    def submit(
        self, run_id: str, submission: Submission, *, node: str | None = None
    ) -> SubmittedReview:
        """Check a verdict against the node, then write it. Runs nothing."""
        store = self.store(run_id)
        target = node or self._pending(store)
        if target is None:
            raise ReviewError(f"run {run_id} is not waiting at a human node; nothing to decide")
        packet = build_packet(store, self.registry, target)
        self._refuse_bad_submission(packet, submission)

        edits = self._edit_records(packet, submission)
        decision = ApprovalDecision(
            decision=ENGINE_DECISION[submission.verdict],
            actor=submission.reviewer.actor,
            role=submission.reviewer.role,
            notes=submission.reason,
            defect=submission.defect,
            selections={k: tuple(str(i) for i in v) for k, v in submission.selections.items()},
            edits=dict(submission.edits),
            # the visit this answers, so it can never settle a later one
            answers_attempt=packet.attempt,
            reopen_script=submission.reopen_script,
        )

        # The person's work lands first: the edit is on disk (and in the run
        # mirror) before the decision that acts on it exists.
        review_path = store.write_review(
            packet.checkpoint,
            {
                "run_id": packet.run_id,
                "node": packet.checkpoint,
                "label": packet.label,
                "attempt": packet.attempt,
                "reviewed_step_id": packet.reviewed_step_id,
                "skill_dir": packet.skill_dir,
                "skill_version": packet.skill_version,
                "submission": submission.to_dict(),
                "seat": packet.seat_for(submission.reviewer).to_dict(),
                "edits": [edit.to_dict() for edit in edits],
                "quality_check": packet.gate.to_dict() if packet.gate else None,
            },
        )
        approval_role = submission.reviewer.role if packet.signoff_order else None
        approval_path = (
            store.write_approval(packet.checkpoint, decision.to_dict(), role=approval_role)
            if approval_role
            else store.write_approval(packet.checkpoint, decision.to_dict())
        )
        store.note(
            "review_submitted",
            node=packet.checkpoint,
            verdict=submission.verdict,
            reviewer=submission.reviewer.actor,
            role=submission.reviewer.role,
            edited=[edit.block for edit in edits],
        )
        store.save()
        return SubmittedReview(
            packet=packet,
            submission=submission,
            decision=decision,
            edits=tuple(edits),
            review_path=review_path,
            approval_path=approval_path,
        )

    def decide(
        self, run_id: str, submission: Submission, *, node: str | None = None
    ) -> ReviewOutcome:
        """Submit a verdict and let the engine act on it, in one step.

        This is the whole point of the ticket: the reviewer decides, and the
        trajectory record and the correction store are written by the engine
        on the same call. Nobody copies anything anywhere.

        With no advancer configured the verdict is still written and the run
        simply waits -- the desk never pretends work happened.
        """
        submitted = self.submit(run_id, submission, node=node)
        if self.advancer is None:
            return ReviewOutcome(submitted=submitted)
        result = self.advancer.resume(run_id)
        store = self.store(run_id)
        waiting = self._pending(store)
        return ReviewOutcome(
            submitted=submitted,
            result=result,
            next_packet=build_packet(store, self.registry, waiting) if waiting else None,
        )

    # ---- refusals -------------------------------------------------------
    def _refuse_bad_submission(self, packet: ReviewPacket, submission: Submission) -> None:
        if not packet.offers(submission.verdict):
            raise ReviewError(
                f"{packet.label} offers {list(packet.verdicts)}; "
                f"{submission.verdict!r} is not one of them"
            )
        packet.seat_for(submission.reviewer)

        reopen_issue = validate_reopen_script(
            label=packet.label,
            allows_reopen_script=packet.allows_reopen_script,
            reopen_script=submission.reopen_script,
            is_approve=submission.verdict in (APPROVE_VERDICT, EDIT_VERDICT),
            notes=submission.reason,
            verdict_label="approve or edit_in_place verdict",
            notes_field="`reason`",
        )
        if reopen_issue is not None:
            raise ReviewError(reopen_issue.message)

        if submission.verdict == SEND_BACK_VERDICT:
            if not submission.reason.strip():
                raise ReviewError(
                    "a send-back must say what to change: the note is quoted back to the "
                    "skill verbatim, so an empty one sends the agent nothing to act on"
                )
            if not submission.defect:
                raise ReviewError(
                    "a send-back names the defect category that owns the fix: "
                    f"{sorted(packet.defect_categories)}"
                )
            if submission.defect not in packet.defect_categories:
                raise ReviewError(
                    f"defect {submission.defect!r} is not a category the registry knows: "
                    f"{sorted(packet.defect_categories)}"
                )
            if submission.edits:
                raise ReviewError(
                    "a send-back asks the skill to redo the work; an edit in place keeps "
                    "the reviewer's own text. Do one or the other, not both"
                )
            return

        cosign_issue = validate_next_cosign_role(
            label=packet.label,
            signoff_order=packet.signoff_order,
            awaiting_roles=packet.awaiting_roles,
            role=submission.reviewer.role,
        )
        if cosign_issue is not None:
            raise ReviewError(cosign_issue.message)

        if submission.verdict == EDIT_VERDICT and not submission.edits:
            raise ReviewError("an edit in place must carry at least one edited block")
        if submission.verdict == APPROVE_VERDICT and submission.edits:
            raise ReviewError(
                "this approval carries edits; submit it as an edit in place so the record "
                "says the work was changed"
            )

        available_blocks = {b.name: b.type for b in (*packet.outputs, *packet.inputs)}
        edit_issues = validate_edits(
            label=packet.label,
            edits=submission.edits,
            available_blocks=available_blocks,
            editable_blocks=packet.editable_blocks,
            unknown_detail="which is not on this page",
        )
        if edit_issues:
            raise ReviewError(edit_issues[0].message)

        declared = {bank.target for bank in packet.banks}
        unknown = sorted(set(submission.selections) - declared)
        if unknown:
            raise ReviewError(
                f"{packet.label} does not ask for a selection named {unknown}; "
                f"it asks for {sorted(declared)}"
            )
        require_all_banks = len(packet.awaiting_roles) <= 1 if packet.signoff_order else True
        for bank in packet.banks:
            chosen = submission.selections.get(bank.target)
            if chosen is None:
                if not require_all_banks or bank.target in packet.satisfied_selections:
                    continue
                raise ReviewError(
                    f"{packet.label} asks the reviewer to choose {bank.target!r} from "
                    f"{bank.source!r} ({bank.bound} of {list(bank.option_ids)})"
                )
            problem = bank.refuse(list(chosen))
            if problem is not None:
                raise ReviewError(problem)

    @staticmethod
    def _edit_records(packet: ReviewPacket, submission: Submission) -> list[EditRecord]:
        records: list[EditRecord] = []
        for name, payload in sorted(submission.edits.items()):
            block = packet.block(name)
            before = block.payload if block else ""
            records.append(
                EditRecord(
                    block=name,
                    before=before,
                    after=str(payload),
                    produced_by=block.produced_by if block else None,
                    skill_dir=packet.skill_dir,
                    skill_version=packet.skill_version,
                )
            )
        return records


def review_records(run_dir: str | Path, node: str | None = None) -> list[dict[str, Any]]:
    """Every review submitted in a run, in order. Read-only, for tests and audits."""
    return read_review_records(run_dir, node=node)


__all__ = [
    "ENGINE_DECISION",
    "EditRecord",
    "ReviewDesk",
    "ReviewOutcome",
    "RunAdvancer",
    "Submission",
    "SubmittedReview",
    "review_records",
]
