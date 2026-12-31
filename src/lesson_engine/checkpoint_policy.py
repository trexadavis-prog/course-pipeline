"""The rules a reviewer's decision sets off, separated from carrying them out.

:mod:`lesson_engine.gates.checkpoint` answers **what did the reviewer decide?**
-- it reads the approval, validates the selection, resolves a send-back's
defect category to a stage, and returns a :class:`~lesson_engine.gates.
checkpoint.CheckpointOutcome`. What lives here is the next question, **what
does that decision mean for the run?**, and it is the same split
:mod:`lesson_engine.quality_check_policy` makes for the quality checks.

Four rules sit behind four questions, asked at the four moments
:class:`~lesson_engine.engine.Engine` already needs them:

* :meth:`CheckpointPolicy.owners_of_edits` -- a reviewer's edit belongs to the
  stage that *wrote* the block it changes, not to the stage before the node
  they were standing at (#48, ADR 0004 §5). At ``final_review`` the lesson on
  the desk was built by six agents, so "whoever just ran" is the wrong answer;
* :meth:`CheckpointPolicy.stamp_targets` -- which steps an approval stamps.
  The stages before the checkpoint *and the deliveries before it*, because
  work handed back from outside still needs a person to accept it before a
  stage may read it, and only the ones that passed;
* :meth:`CheckpointPolicy.after_send_back` -- reset to the target, or refuse
  because it has been sent back ``max_send_backs`` times already;
* :meth:`CheckpointPolicy.after_refusal` -- what the run says when a
  checkpoint ends it. Both halves, when both exist: the gate's findings *and*
  the reviewer's own sentence.

Two rules are deliberately **not** here. Resetting the stages from a send-back
target onward, and clearing the review note an approval just answered, are
walks over the run record that write as they go. They need the store, and a
rule that needs the store is the thing this module exists to get away from.

Reading blocks off disk is not here either. :meth:`owners_of_edits` is handed
``{step id: the block names it holds}`` and does the matching; the engine does
the reading. That is what lets the ownership rule be asked in a test without a
run directory.

Results that report a problem are frozen dataclasses carrying their own
message, and are never raised -- a reviewer rejecting a lesson is an outcome,
not an error. The message travels with the rule because it *is* the rule:
"sent back 3 times, limit 2" only means anything next to the counting.
Nothing here reads a store, calls a model, or looks at a clock.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from .errors import EngineError
from .gates.checkpoint import STATUS_REJECTED, CheckpointOutcome
from .registry import Pipeline
from .runstore import STATUS_FAILED, STATUS_PASSED, STATUS_PENDING, RunRecord, RunStore
from .sentinels import ApprovalStamp, SentinelBlock

VIDEO_TRACK_REOPEN_STEPS = ("technical_script_edit", "video_production", "video_handoff")


@dataclass(frozen=True)
class Reset:
    """Send-back accepted: re-enter ``target`` and run forward from there."""

    target: str


@dataclass(frozen=True)
class TooManySendBacks:
    """The same stage has been sent back as often as the job allows.

    The run fails here rather than looping. A reviewer who keeps returning the
    same work is telling you something the pipeline cannot fix by re-running.
    """

    message: str


@dataclass(frozen=True)
class Rejected:
    """The reviewer said no. The run ends as rejected, not as failed."""

    message: str


@dataclass(frozen=True)
class Blocked:
    """The checkpoint refused the decision itself, so the run ends as failed.

    An invalid selection, an edit to a block nobody reviewed. Distinct from
    :class:`Rejected`: nobody rejected the lesson, the decision would not stand.
    """

    message: str


@dataclass(frozen=True)
class ScriptReopened:
    """Step 6 script reopen: Video Track steps reset to pending with SME feedback."""

    reset_steps: tuple[str, ...]
    feedback: Mapping[str, Any]


class CheckpointPolicy:
    """What the run does about a reviewer's decision. No store, no clock."""

    # ---- an approval ----------------------------------------------------

    def owners_of_edits(
        self,
        edited: Iterable[str],
        blocks_by_step: Mapping[str, Iterable[str]],
    ) -> dict[str, str]:
        """Which step wrote each edited block, as ``{block: step id}``.

        ``blocks_by_step`` is in pipeline order, so the first step holding a
        block is the one that wrote it. A block the run does not carry is left
        out rather than guessed at: an edit nobody can own is the checkpoint
        gate's to refuse, not this module's to file somewhere.
        """
        wanted = set(edited)
        owners: dict[str, str] = {}
        for step_id, names in blocks_by_step.items():
            for name in names:
                if name in wanted and name not in owners:
                    owners[name] = step_id
        return owners

    def stamp_targets(
        self,
        pipeline: Pipeline,
        checkpoint: str,
        record: RunRecord,
    ) -> tuple[str, ...]:
        """The steps whose blocks this approval stamps, in pipeline order.

        Everything before the checkpoint that produced something a later stage
        may read: the stages, and the external deliveries that handed work back
        into the run. A step that has not passed is skipped -- there is nothing
        settled to stamp, and a stamp is what says a person accepted it.
        """
        candidates = pipeline.stages_before(checkpoint) + pipeline.deliveries_before(checkpoint)
        return tuple(
            step_id
            for step_id in candidates
            if (state := record.stages.get(step_id)) is not None and state.status == STATUS_PASSED
        )

    # ---- a send-back ----------------------------------------------------

    def after_send_back(
        self,
        record: RunRecord,
        *,
        checkpoint: str,
        target: str,
        limit: int,
    ) -> Reset | TooManySendBacks:
        """Whether this send-back may re-enter ``target``, or is one too many.

        The count is the target stage's, not the checkpoint's: the limit is on
        how often one stage can be asked to try again, however many different
        reviewers did the asking.
        """
        state = record.stages.get(target)
        if state is not None and state.send_backs >= limit:
            return TooManySendBacks(
                f"{checkpoint}: stage {target!r} has already been sent back "
                f"{state.send_backs} times (limit {limit})"
            )
        return Reset(target)

    # ---- a rejection, or a decision that would not stand ----------------

    def after_refusal(self, outcome: CheckpointOutcome, label: str) -> Rejected | Blocked:
        """What the run reports when a checkpoint ends it, and how it ends.

        Both halves of the reason, when both exist. A rejection carries the
        reviewer's sentence; a blocked checkpoint carries the gate's findings.
        Preferring the notes alone once left a reviewer whose selection broke
        the rule reading "blocked:" and nothing after it.
        """
        reasons = [error.message for error in outcome.verdict.errors]
        if outcome.decision is not None and outcome.decision.notes:
            reasons.insert(0, outcome.decision.notes)
        message = f"{label} {outcome.status}: " + "; ".join(reasons)
        if outcome.status == STATUS_REJECTED:
            return Rejected(message)
        return Blocked(message)

    # ---- Step 6 script reopen -------------------------------------------

    def after_script_reopen(
        self,
        pipeline: Pipeline,
        record: RunRecord,
        *,
        checkpoint: str,
        notes: str,
        actor: str = "unknown",
        role: str | None = "SME",
        video_steps: tuple[str, ...] = VIDEO_TRACK_REOPEN_STEPS,
    ) -> ScriptReopened:
        """Reset downstream Video Track steps to ``STATUS_PENDING`` and record SME feedback."""
        pipeline_ids = {step.step_id for step in pipeline.steps}
        target_ids = [step_id for step_id in video_steps if step_id in pipeline_ids]
        if target_ids:
            for desc in pipeline.descendants_of(target_ids[0]):
                if desc not in target_ids and desc in record.stages:
                    target_ids.append(desc)
        else:
            target_ids = list(video_steps)

        feedback: dict[str, Any] = {
            "checkpoint": checkpoint,
            "reviewer": actor,
            "role": role,
            "notes": notes,
            "reopen_script": True,
        }
        for step_id in target_ids:
            state = record.stage(step_id)
            if state.status != STATUS_PENDING:
                state.transition(STATUS_PENDING)
            record.registers.pop(step_id, None)
            record.checkpoints.pop(step_id, None)

        for step_id in video_steps:
            if not pipeline_ids or step_id in pipeline_ids:
                record.stage(step_id).review_feedback = [dict(feedback)]

        return ScriptReopened(reset_steps=tuple(target_ids), feedback=feedback)

    # ---- Store-backed post-decision transitions -------------------------

    def reset_from(
        self,
        store: RunStore,
        pipeline: Pipeline,
        target_slug: str,
        *,
        reason: str = "send_back",
    ) -> tuple[str, ...]:
        """Reset ``target_slug`` and all its DAG descendants to pending."""
        reset_slugs = (target_slug, *pipeline.descendants_of(target_slug))
        self._reset_steps(store, reset_slugs, reason=reason)
        return reset_slugs

    @staticmethod
    def _reset_steps(
        store: RunStore,
        reset_slugs: tuple[str, ...],
        *,
        reason: str,
    ) -> None:
        """Unified DAG reset: transition steps to pending, clear registers/checkpoints, retire files."""
        for slug in reset_slugs:
            state = store.record.stages.get(slug)
            if state is not None and state.status != STATUS_PENDING:
                state.transition(STATUS_PENDING)
            store.record.registers.pop(slug, None)
            store.record.checkpoints.pop(slug, None)
            store.retire_approvals(slug, reason=reason)
        store.retire_intake(reset_slugs, reason=reason)
        store.save()

    def apply_approved(
        self,
        store: RunStore,
        pipeline: Pipeline,
        checkpoint: str,
        outcome: CheckpointOutcome,
        *,
        quality_check_judges_step_id: str | None = None,
    ) -> tuple[str, ...]:
        """Persist human edits/stamps/selections/registers, clear settled feedback, and handle reopen.

        Returns any step IDs reset by ``reopen_script=True`` (empty otherwise).
        """
        decision = outcome.decision
        if decision is None:  # pragma: no cover - an approved outcome always carries one
            raise RuntimeError(f"checkpoint {checkpoint!r} was approved without a decision")
        stamp = ApprovalStamp(
            approved_at=decision.at, approved_by=decision.actor, checkpoint=checkpoint
        )
        edits = dict(outcome.edited_blocks)

        blocks_by_step: dict[str, dict[str, SentinelBlock]] = {}
        for slug in self.stamp_targets(pipeline, checkpoint, store.record):
            try:
                blocks_by_step[slug] = store.read_sentinels(slug)
            except EngineError:
                continue
        owners = self.owners_of_edits(edits, blocks_by_step)

        for slug, blocks in blocks_by_step.items():
            owned_edits = {name: edits[name] for name, owner in owners.items() if owner == slug}
            if owned_edits:
                store.write_human_edit(
                    slug,
                    checkpoint,
                    {name: blocks[name] for name in owned_edits},
                    owned_edits,
                )
                store.note(
                    "human_edit", checkpoint=checkpoint, stage=slug, blocks=sorted(owned_edits)
                )
                blocks.update(owned_edits)
            stamped = {
                name: (block if block.is_approved else block.stamped(stamp))
                for name, block in blocks.items()
            }
            store.write_sentinels(slug, stamped)

        if outcome.selected_blocks:
            store.write_sentinels(
                checkpoint,
                {name: block.stamped(stamp) for name, block in outcome.selected_blocks.items()},
            )
            store.record.stage(checkpoint).sentinel_names = sorted(outcome.selected_blocks)
        if outcome.registers:
            store.write_registers(checkpoint, outcome.registers)

        store.record.stage(checkpoint).transition(STATUS_PASSED)
        store.record.stage(checkpoint).review_feedback = []
        for reviewed in pipeline.stages_before(checkpoint):
            settled = store.record.stages.get(reviewed)
            if settled is not None:
                settled.review_feedback = []

        if quality_check_judges_step_id is not None:
            store.record.stage(quality_check_judges_step_id).quality_feedback = []
            store.set_quality_check_awaiting_human(checkpoint, False)
            store.note(
                "quality_check_settled_by_human",
                quality_check=checkpoint,
                actor=decision.actor,
            )

        reopened_steps: tuple[str, ...] = ()
        if decision.reopen_script:
            reopened = self.after_script_reopen(
                pipeline,
                store.record,
                checkpoint=checkpoint,
                notes=decision.notes,
                actor=decision.actor,
                role=decision.role,
            )
            self._reset_steps(store, reopened.reset_steps, reason="reopen_script")
            store.note(
                "script_reopened",
                checkpoint=checkpoint,
                reset_steps=list(reopened.reset_steps),
                notes=decision.notes,
            )
            reopened_steps = reopened.reset_steps

        store.save()
        return reopened_steps

    def apply_send_back(
        self,
        store: RunStore,
        pipeline: Pipeline,
        *,
        checkpoint: str,
        label: str,
        outcome: CheckpointOutcome,
        limit: int,
    ) -> TooManySendBacks | tuple[str, ...]:
        """Enforce send-back cap, reset target + descendants, record feedback, and retire files."""
        target = outcome.target_stage or ""
        sent_back = self.after_send_back(
            store.record,
            checkpoint=checkpoint,
            target=target,
            limit=limit,
        )
        if isinstance(sent_back, TooManySendBacks):
            store.record.stage(checkpoint).transition(STATUS_FAILED)
            return sent_back

        reset_slugs = (target, *pipeline.descendants_of(target))
        self._reset_steps(store, reset_slugs, reason="send_back")
        state = store.record.stage(target)
        state.send_backs += 1
        state.review_feedback = [
            {
                "checkpoint": checkpoint,
                "label": label,
                "reviewer": outcome.decision.actor if outcome.decision else None,
                "defect": outcome.decision.defect if outcome.decision else None,
                "notes": outcome.decision.notes if outcome.decision else None,
            }
        ]
        store.save()
        store.note("sent_back", checkpoint=checkpoint, target_stage=target)
        return reset_slugs


__all__ = [
    "VIDEO_TRACK_REOPEN_STEPS",
    "Blocked",
    "CheckpointPolicy",
    "Rejected",
    "Reset",
    "ScriptReopened",
    "TooManySendBacks",
]
