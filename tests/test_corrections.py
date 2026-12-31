"""Correction hooks: targeted, full-lesson-only, and refuse-and-escalate."""

from __future__ import annotations

from lesson_engine.corrections import (
    REASON_LEARNER_ANSWERED,
    REASON_NO_BLOCK_ID,
    REASON_TEACHER_AUTHORED,
    REASON_UNKNOWN_BLOCK,
    SCOPE_BLOCK,
    SCOPE_FULL_LESSON,
    STATUS_FULL_LESSON_ONLY,
    STATUS_REFUSED_ESCALATED,
    STATUS_TARGETED,
    BlockMetadata,
    CorrectionRequest,
    CorrectionService,
    InMemoryBlockMetadataProvider,
)
from lesson_engine.notifier import StubNotifier

ENGINE_BLOCK = BlockMetadata(
    durable_block_id="blk-draft-1",
    step_id="draft",
    sentinel_name="lesson_draft",
)
TEACHER_BLOCK = BlockMetadata(
    durable_block_id="blk-draft-2",
    step_id="draft",
    sentinel_name="lesson_draft",
    teacher_authored=True,
)
ANSWERED_QUIZ_BLOCK = BlockMetadata(
    durable_block_id="blk-assess-3",
    step_id="assess",
    sentinel_name="assessment_items",
    is_quiz_question=True,
    learner_answered_quiz=True,
)


def service() -> tuple[CorrectionService, StubNotifier]:
    notifier = StubNotifier()
    provider = InMemoryBlockMetadataProvider(
        {b.durable_block_id: b for b in (ENGINE_BLOCK, TEACHER_BLOCK, ANSWERED_QUIZ_BLOCK)}
    )
    return CorrectionService(blocks=provider, notifier=notifier), notifier


def request(**overrides) -> CorrectionRequest:
    data = {
        "unit": "unit-1",
        "lesson_id": "u01-l01",
        "instruction": "the diagram label is wrong",
        "requested_by": "kmiller",
    }
    data.update(overrides)
    return CorrectionRequest(**data)


def test_engine_authored_block_can_be_targeted():
    svc, notifier = service()
    outcome = svc.plan(request(target_block_id="blk-draft-1"))

    assert outcome.status == STATUS_TARGETED
    assert outcome.scope == SCOPE_BLOCK
    assert outcome.metadata["sentinel_name"] == "lesson_draft"
    assert notifier.messages == []


def test_no_block_id_degrades_to_full_lesson_only():
    svc, notifier = service()
    outcome = svc.plan(request())

    assert outcome.status == STATUS_FULL_LESSON_ONLY
    assert outcome.scope == SCOPE_FULL_LESSON
    assert outcome.reason == REASON_NO_BLOCK_ID
    assert notifier.messages == []


def test_unknown_block_id_degrades_to_full_lesson_only():
    svc, _ = service()
    outcome = svc.plan(request(target_block_id="blk-nope"))

    assert outcome.status == STATUS_FULL_LESSON_ONLY
    assert outcome.reason == REASON_UNKNOWN_BLOCK


def test_teacher_authored_block_is_refused_and_escalated():
    svc, notifier = service()
    outcome = svc.plan(request(target_block_id="blk-draft-2"))

    assert outcome.status == STATUS_REFUSED_ESCALATED
    assert outcome.refused
    assert outcome.reason == REASON_TEACHER_AUTHORED
    assert len(notifier.messages) == 1
    assert notifier.messages[0]["reason"] == REASON_TEACHER_AUTHORED
    assert notifier.messages[0]["detail"]["request"]["requested_by"] == "kmiller"


def test_answered_quiz_question_is_refused_and_escalated():
    svc, notifier = service()
    outcome = svc.plan(request(target_block_id="blk-assess-3"))

    assert outcome.status == STATUS_REFUSED_ESCALATED
    assert outcome.reason == REASON_LEARNER_ANSWERED
    assert outcome.escalation["reason"] == REASON_LEARNER_ANSWERED
    assert len(notifier.messages) == 1


def test_unanswered_quiz_question_may_still_be_targeted():
    notifier = StubNotifier()
    unanswered = BlockMetadata(
        durable_block_id="blk-assess-4",
        sentinel_name="assessment_items",
        is_quiz_question=True,
        learner_answered_quiz=False,
    )
    svc = CorrectionService(
        blocks=InMemoryBlockMetadataProvider({unanswered.durable_block_id: unanswered}),
        notifier=notifier,
    )
    outcome = svc.plan(request(target_block_id="blk-assess-4"))

    assert outcome.status == STATUS_TARGETED
    assert notifier.messages == []


def test_teacher_authorship_is_checked_before_learner_answers():
    """Both flags set: the message names the teacher case, and it still refuses."""
    both = BlockMetadata(
        durable_block_id="blk-x",
        teacher_authored=True,
        is_quiz_question=True,
        learner_answered_quiz=True,
    )
    svc = CorrectionService(blocks=InMemoryBlockMetadataProvider({"blk-x": both}))
    outcome = svc.plan(request(target_block_id="blk-x"))

    assert outcome.status == STATUS_REFUSED_ESCALATED
    assert outcome.reason == REASON_TEACHER_AUTHORED


def test_engine_stamps_durable_block_ids_the_correction_path_needs(job, engine_factory):
    """Corrections need durable ids, so durable sentinels must actually carry them."""
    result = engine_factory(job).start(job)
    assert result.status == "complete"

    import json

    sentinels = json.loads(
        (result.run_dir / "stages" / "stage-5-skill-5" / "sentinels.json").read_text(
            encoding="utf-8"
        )
    )
    assert sentinels["lms_lesson_page"]["durable_block_id"]
    # FINAL COURSE REVIEW approved it, so the page carries the reviewer's stamp too
    assert sentinels["lms_lesson_page"]["approval"]["checkpoint"] == "final_course_review"
