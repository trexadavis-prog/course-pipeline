"""Correction hooks (policy comes later; the refuse/escalate outcomes are here).

Rules modelled today:

* a correction can only target a specific block when a durable block id exists;
  without one it degrades to full-lesson-only replacement. That degraded path
  reaches NEITHER protection check below -- there is no block to look up -- so
  a FULL_LESSON_ONLY outcome carries ``protections_checked: False`` and a
  caller must treat it as "would overwrite teacher work", not as "cleared",
* a block a teacher authored or customised is never overwritten -- refuse and
  escalate,
* a quiz question a learner has already answered is never overwritten -- refuse
  and escalate.

Escalation goes to a stubbed notifier. The wider correction policy (who may
approve an override, how a replacement is regenerated) is out of scope here.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from .notifier import Notifier, StubNotifier

SCOPE_BLOCK = "block"
SCOPE_FULL_LESSON = "full_lesson"

STATUS_TARGETED = "targeted"
STATUS_FULL_LESSON_ONLY = "full_lesson_only"
STATUS_REFUSED_ESCALATED = "refused_escalated"

REASON_NO_BLOCK_ID = "no_durable_block_id"
REASON_UNKNOWN_BLOCK = "unknown_durable_block_id"
REASON_TEACHER_AUTHORED = "teacher_authored_block"
REASON_LEARNER_ANSWERED = "learner_answered_quiz_question"


@dataclass(frozen=True)
class BlockMetadata:
    """What the engine needs to know before touching an existing block."""

    durable_block_id: str
    step_id: str | None = None
    sentinel_name: str | None = None
    teacher_authored: bool = False
    learner_answered_quiz: bool = False
    is_quiz_question: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "durable_block_id": self.durable_block_id,
            "step_id": self.step_id,
            "sentinel_name": self.sentinel_name,
            "teacher_authored": self.teacher_authored,
            "learner_answered_quiz": self.learner_answered_quiz,
            "is_quiz_question": self.is_quiz_question,
        }


@runtime_checkable
class BlockMetadataProvider(Protocol):
    """Where block provenance comes from (an LMS, the CMS of the day, a future service)."""

    def get(self, durable_block_id: str) -> BlockMetadata | None: ...


class InMemoryBlockMetadataProvider:
    """Reference provider, sufficient for tests and local dev."""

    def __init__(self, blocks: Mapping[str, BlockMetadata] | None = None):
        self._blocks = dict(blocks or {})

    def put(self, metadata: BlockMetadata) -> None:
        self._blocks[metadata.durable_block_id] = metadata

    def get(self, durable_block_id: str) -> BlockMetadata | None:
        return self._blocks.get(durable_block_id)


@dataclass(frozen=True)
class CorrectionRequest:
    """A request to change published lesson content."""

    unit: str
    lesson_id: str
    instruction: str
    target_block_id: str | None = None
    requested_by: str = "unknown"

    def to_dict(self) -> dict[str, Any]:
        return {
            "unit": self.unit,
            "lesson_id": self.lesson_id,
            "instruction": self.instruction,
            "target_block_id": self.target_block_id,
            "requested_by": self.requested_by,
        }


@dataclass(frozen=True)
class CorrectionOutcome:
    """The decision, before any content is touched."""

    status: str
    scope: str
    reason: str | None = None
    message: str = ""
    escalation: Mapping[str, Any] | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)

    @property
    def refused(self) -> bool:
        return self.status == STATUS_REFUSED_ESCALATED

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "scope": self.scope,
            "reason": self.reason,
            "message": self.message,
            "escalation": dict(self.escalation) if self.escalation else None,
            "metadata": dict(self.metadata),
        }


class CorrectionService:
    """Decides how (or whether) a correction may be applied."""

    def __init__(
        self,
        *,
        blocks: BlockMetadataProvider | None = None,
        notifier: Notifier | None = None,
    ):
        self.blocks = blocks or InMemoryBlockMetadataProvider()
        self.notifier = notifier or StubNotifier()

    def plan(self, request: CorrectionRequest) -> CorrectionOutcome:
        if not request.target_block_id:
            return CorrectionOutcome(
                status=STATUS_FULL_LESSON_ONLY,
                scope=SCOPE_FULL_LESSON,
                reason=REASON_NO_BLOCK_ID,
                message=(
                    "no durable block id supplied, so the correction can only be applied "
                    "as a full-lesson replacement; teacher-authored blocks and answered "
                    "quiz questions were NOT checked and would be overwritten"
                ),
                metadata={"protections_checked": False},
            )

        metadata = self.blocks.get(request.target_block_id)
        if metadata is None:
            return CorrectionOutcome(
                status=STATUS_FULL_LESSON_ONLY,
                scope=SCOPE_FULL_LESSON,
                reason=REASON_UNKNOWN_BLOCK,
                message=(
                    f"block {request.target_block_id!r} is not known to the engine, so the "
                    "correction falls back to a full-lesson replacement; teacher-authored "
                    "blocks and answered quiz questions were NOT checked and would be "
                    "overwritten"
                ),
                metadata={"protections_checked": False},
            )

        if metadata.teacher_authored:
            return self._refuse(
                request,
                metadata,
                reason=REASON_TEACHER_AUTHORED,
                message=(
                    f"block {metadata.durable_block_id!r} was authored or customised by a "
                    "teacher; the engine will not overwrite it"
                ),
            )

        if metadata.learner_answered_quiz:
            return self._refuse(
                request,
                metadata,
                reason=REASON_LEARNER_ANSWERED,
                message=(
                    f"block {metadata.durable_block_id!r} is a quiz question a learner has "
                    "already answered; the engine will not overwrite it"
                ),
            )

        return CorrectionOutcome(
            status=STATUS_TARGETED,
            scope=SCOPE_BLOCK,
            message=f"correction may target block {metadata.durable_block_id!r}",
            metadata=metadata.to_dict(),
        )

    def _refuse(
        self,
        request: CorrectionRequest,
        metadata: BlockMetadata,
        *,
        reason: str,
        message: str,
    ) -> CorrectionOutcome:
        escalation = self.notifier.escalate(
            reason=reason,
            subject=f"correction refused for {request.lesson_id} block {metadata.durable_block_id}",
            detail={"request": request.to_dict(), "block": metadata.to_dict()},
        )
        return CorrectionOutcome(
            status=STATUS_REFUSED_ESCALATED,
            scope=SCOPE_BLOCK,
            reason=reason,
            message=message,
            escalation=escalation,
            metadata=metadata.to_dict(),
        )
