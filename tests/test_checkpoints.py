"""The Step 0-5 checkpoints: aggregate, halt, select, edit, send back, reject.

Eight human decisions sit between the lesson stages (see registry/pipeline.json).
These tests drive the real :class:`CheckpointGate` with inline option banks,
then the real engine with FakeGenerator, so every assertion about "what a reviewer
was asked" and "what the run did with the answer" is against the shipped code.

The rules a decision sets off -- whose edit is whose, which steps an approval
stamps, when a send-back is one too many, what the run says when a checkpoint
ends it -- live in `lesson_engine.checkpoint_policy` and are asked directly in
`tests/test_checkpoint_policy.py`, with no run around them. What this file
pins is the wiring: that each answer reaches the reviewer, the store and the
run result.
"""

from __future__ import annotations

import json

import pytest
from review_helpers import Reviewer, resume_approving

from lesson_engine.approvals import (
    APPROVE,
    REJECT,
    SEND_BACK,
    ApprovalDecision,
    AutoApproveProvider,
    FileApprovalProvider,
    ScriptedApprovalProvider,
    StubOversightHook,
)
from lesson_engine.gates import GateContext
from lesson_engine.gates.checkpoint import (
    STATUS_APPROVED,
    STATUS_BLOCKED,
    STATUS_HALTED,
    STATUS_REJECTED,
    STATUS_SENT_BACK,
    CheckpointGate,
)
from lesson_engine.runstore import (
    STATUS_COMPLETE,
    STATUS_FAILED,
    STATUS_PASSED,
    RunRecord,
    RunStore,
    StageState,
)
from lesson_engine.runstore import (
    STATUS_HALTED as RUN_HALTED,
)
from lesson_engine.sentinels import SentinelBlock

SCRIPT_REVIEW = "gospel_principle_selection"
FINAL_REVIEW = "final_course_review"
LESSON_CHECKPOINTS = (
    "gospel_principle_selection",
    "lesson_plan_review",
    "apply_it_selection",
    "apply_it_cleanup_review",
    "assessment_selection",
    "final_lesson_approval",
    "script_review",
    "technical_script_edit",
    "video_handoff",
    "final_course_review",
)


def record_with(registry, checkpoint=SCRIPT_REVIEW, *, passed=None, failed=()) -> RunRecord:
    record = RunRecord(run_id="run-1", created_at="2026-09-15T00:00:00Z")
    prior = registry.pipeline.stages_before(checkpoint)
    for slug in prior if passed is None else passed:
        record.stages[slug] = StageState(step_id=slug, status=STATUS_PASSED, attempts=1)
    for slug in failed:
        record.stages[slug] = StageState(step_id=slug, status=STATUS_FAILED, attempts=2)
    return record


def bank(name: str, ids: list[str], *, text: str = "option") -> SentinelBlock:
    options = [
        {"id": ident, "text": f"{text} {ident} says something distinct here"} for ident in ids
    ]
    return SentinelBlock(
        name=name,
        type="json",
        payload=json.dumps({"version": 1, "options": options}),
        durable_block_id=f"blk-stage-1-skill-1-{name}",
    )


def script_blocks(**overrides) -> dict[str, SentinelBlock]:
    blocks = {
        "learn_it_script": SentinelBlock(
            name="learn_it_script",
            type="script",
            payload="Look at the river.\nThe water pushes on the stone.",
            durable_block_id="blk-stage-1-skill-1-learn_it_script",
        ),
        "gospel_bridge_options": bank("gospel_bridge_options", ["A", "B", "C"], text="bridge"),
        "break_proposals": bank("break_proposals", ["BREAK-1", "BREAK-2", "BREAK-3"], text="break"),
    }
    blocks.update(overrides)
    return blocks


def ctx_for(job, record, blocks=None, checkpoint=SCRIPT_REVIEW) -> GateContext:
    return GateContext(
        step_id=checkpoint,
        step=None,
        job=job,
        raw_output="",
        blocks=script_blocks() if blocks is None else blocks,
        run_record=record,
    )


def gate(registry, approvals, name=SCRIPT_REVIEW) -> CheckpointGate:
    """Build the gate the way engine._execute does: from the pipeline entry."""
    entry = registry.pipeline.entry(name)
    return CheckpointGate(
        name,
        pipeline=registry.pipeline,
        approvals=approvals,
        label=entry.label,
        defect_owners=registry.defect_owners,
        selects=entry.selects,
    )


def approve(**selections) -> ApprovalDecision:
    return ApprovalDecision(decision=APPROVE, actor="kmiller", selections=selections)


def as_lists(selections) -> dict[str, list[str]]:
    """ApprovalDecision freezes selections to tuples; compare them as lists."""
    return {target: list(ids) for target, ids in selections.items()}


FIRST_CHOICES = {"gospel_bridge_selected": ["A"], "breaks_selected": ["BREAK-1", "BREAK-2"]}


# ---- aggregate ------------------------------------------------------------------


def test_aggregate_passes_when_every_prior_stage_passed(registry, job):
    verdict = gate(registry, AutoApproveProvider()).evaluate(ctx_for(job, record_with(registry)))
    assert verdict.passed
    assert verdict.metadata["stage_status"] == {"stage-1-skill-1": STATUS_PASSED}


def test_aggregate_fails_when_a_prior_stage_did_not_pass(registry, job):
    record = record_with(registry, passed=(), failed=("stage-1-skill-1",))
    verdict = gate(registry, AutoApproveProvider()).evaluate(ctx_for(job, record))

    assert not verdict.passed
    assert [f.code for f in verdict.errors] == ["stage_not_passed"]
    assert "stage-1-skill-1" in verdict.errors[0].message


def test_missing_stage_state_also_fails_the_aggregate(registry, job):
    """FINAL REVIEW looks back over all seven lesson stages."""
    record = record_with(registry, FINAL_REVIEW, passed=("stage-1-skill-1",))
    verdict = gate(registry, AutoApproveProvider(), FINAL_REVIEW).evaluate(
        ctx_for(job, record, checkpoint=FINAL_REVIEW)
    )
    assert not verdict.passed
    assert len(verdict.errors) == 6


def test_a_missing_option_bank_fails_the_aggregate(registry, job):
    blocks = script_blocks()
    del blocks["break_proposals"]
    verdict = gate(registry, AutoApproveProvider()).evaluate(
        ctx_for(job, record_with(registry), blocks)
    )
    assert [f.code for f in verdict.errors] == ["selection_source_missing"]
    assert "break_proposals" in verdict.errors[0].message


@pytest.mark.parametrize(
    "payload",
    [
        "not json",
        json.dumps({"version": 1}),
        json.dumps({"options": [{"id": "X"}, {"id": "X"}]}),
        json.dumps({"options": [{"text": "no id"}]}),
    ],
)
def test_a_malformed_option_bank_fails_the_aggregate(registry, job, payload):
    """Ids are how a human chooses, so a bank without unique ids is unreviewable."""
    blocks = script_blocks(
        break_proposals=SentinelBlock(name="break_proposals", type="json", payload=payload)
    )
    verdict = gate(registry, AutoApproveProvider()).evaluate(
        ctx_for(job, record_with(registry), blocks)
    )
    assert [f.code for f in verdict.errors] == ["selection_source_invalid"]


def test_an_option_bank_as_bare_list_is_accepted(registry, job):
    """An option bank emitted as a JSON list of options with IDs is valid."""
    bare_list = json.dumps(
        [{"id": "BREAK-1", "label": "Break 1"}, {"id": "BREAK-2", "label": "Break 2"}]
    )
    blocks = script_blocks(
        break_proposals=SentinelBlock(name="break_proposals", type="json", payload=bare_list)
    )
    verdict = gate(registry, AutoApproveProvider()).evaluate(
        ctx_for(job, record_with(registry), blocks)
    )
    assert verdict.passed


def test_blocked_run_never_reaches_a_human(registry, job):
    provider = AutoApproveProvider()
    record = record_with(registry, passed=(), failed=("stage-1-skill-1",))

    outcome = gate(registry, provider).run(ctx_for(job, record))

    assert outcome.status == STATUS_BLOCKED
    assert outcome.may_continue is False
    assert provider.requests == []  # no point asking anyone to bless a broken run


# ---- approval and selection ---------------------------------------------------


def test_mock_mode_auto_approves_taking_the_first_allowed_options(registry, job):
    outcome = gate(registry, AutoApproveProvider()).run(ctx_for(job, record_with(registry)))

    assert outcome.status == STATUS_APPROVED
    assert outcome.may_continue
    assert outcome.decision.approved
    assert outcome.decision.actor == "mock-approver"
    assert as_lists(outcome.decision.selections) == FIRST_CHOICES


def test_default_selections_follow_the_rules_minimum():
    payload = {
        "selects": [
            {"from": "x", "to": "one_of", "min": 1, "max": 1, "option_ids": ["p", "q"]},
            {"from": "y", "to": "two_of", "min": 2, "max": 3, "option_ids": ["a", "b", "c"]},
            {"from": "z", "to": "any_of", "min": 0, "max": None, "option_ids": ["k"]},
        ]
    }
    assert AutoApproveProvider.default_selections(payload) == {
        "one_of": ("p",),
        "two_of": ("a", "b"),
        "any_of": ("k",),  # a minimum of 0 still keeps one, so nothing downstream starves
    }


def test_a_selection_becomes_a_block_and_a_register(registry, job):
    provider = ScriptedApprovalProvider({SCRIPT_REVIEW: [approve(**FIRST_CHOICES)]})
    outcome = gate(registry, provider).run(ctx_for(job, record_with(registry)))

    assert outcome.status == STATUS_APPROVED
    assert set(outcome.selected_blocks) == {"gospel_bridge_selected", "breaks_selected"}
    chosen = json.loads(outcome.selected_blocks["breaks_selected"].payload)
    assert chosen["selected_from"] == "break_proposals"
    assert chosen["checkpoint"] == SCRIPT_REVIEW
    assert [o["id"] for o in chosen["options"]] == ["BREAK-1", "BREAK-2"]
    # the selected block inherits the bank's durable id, so corrections can find it
    assert (
        outcome.selected_blocks["breaks_selected"].durable_block_id
        == "blk-stage-1-skill-1-break_proposals"
    )

    register = outcome.registers["breaks_selected"]
    assert register["selected"] == ["BREAK-1", "BREAK-2"]
    assert register["rejected"] == ["BREAK-3"]
    assert [o["id"] for o in register["rejected_options"]] == ["BREAK-3"]


def test_approving_without_the_required_selection_blocks(registry, job):
    provider = ScriptedApprovalProvider({SCRIPT_REVIEW: [approve(gospel_bridge_selected=["A"])]})
    outcome = gate(registry, provider).run(ctx_for(job, record_with(registry)))

    assert outcome.status == STATUS_BLOCKED
    assert [f.code for f in outcome.verdict.errors] == ["selection_missing"]
    assert "breaks_selected" in outcome.verdict.errors[0].message
    assert "BREAK-1" in outcome.verdict.errors[0].message


@pytest.mark.parametrize(
    ("breaks", "code"),
    [
        (["BREAK-1"], "selection_count"),  # the guide wants two or three breaks
        ([], "selection_count"),
        (["BREAK-9", "BREAK-1"], "selection_unknown"),
    ],
)
def test_a_selection_outside_the_rule_blocks(registry, job, breaks, code):
    provider = ScriptedApprovalProvider(
        {SCRIPT_REVIEW: [approve(gospel_bridge_selected=["A"], breaks_selected=breaks)]}
    )
    outcome = gate(registry, provider).run(ctx_for(job, record_with(registry)))
    assert outcome.status == STATUS_BLOCKED
    assert [f.code for f in outcome.verdict.errors] == [code]


def test_duplicate_ids_in_a_selection_count_once(registry, job):
    provider = ScriptedApprovalProvider(
        {
            SCRIPT_REVIEW: [
                approve(
                    gospel_bridge_selected=["A"], breaks_selected=["BREAK-2", "BREAK-2", "BREAK-3"]
                )
            ]
        }
    )
    outcome = gate(registry, provider).run(ctx_for(job, record_with(registry)))
    assert outcome.status == STATUS_APPROVED
    assert outcome.registers["breaks_selected"]["selected"] == ["BREAK-2", "BREAK-3"]


def test_a_selection_nobody_asked_for_blocks(registry, job):
    provider = ScriptedApprovalProvider(
        {SCRIPT_REVIEW: [approve(**FIRST_CHOICES, lesson_quiz_selected=["Q1"])]}
    )
    outcome = gate(registry, provider).run(ctx_for(job, record_with(registry)))
    assert outcome.status == STATUS_BLOCKED
    assert [f.code for f in outcome.verdict.errors] == ["selection_unknown"]


def test_selections_must_be_lists_of_ids():
    with pytest.raises(ValueError, match="list of option ids"):
        ApprovalDecision(decision=APPROVE, selections={"breaks_selected": "BREAK-1"})


# ---- edits --------------------------------------------------------------------


def test_a_reviewer_edit_replaces_the_block_and_keeps_its_identity(registry, job):
    decision = ApprovalDecision(
        decision=APPROVE,
        actor="kmiller",
        selections=FIRST_CHOICES,
        edits={"learn_it_script": "Look at the river.\nThe water pushes on the stone every day."},
    )
    outcome = gate(registry, ScriptedApprovalProvider({SCRIPT_REVIEW: [decision]})).run(
        ctx_for(job, record_with(registry))
    )
    assert outcome.status == STATUS_APPROVED
    edited = outcome.edited_blocks["learn_it_script"]
    assert edited.payload.endswith("every day.")
    assert edited.type == "script"
    assert edited.durable_block_id == "blk-stage-1-skill-1-learn_it_script"


@pytest.mark.parametrize(
    ("edits", "code"),
    [
        ({"scripts_page": "text"}, "edit_target_unknown"),
        ({"break_proposals": "{not json"}, "edit_not_json"),
        ({"learn_it_script": "   "}, "edit_empty"),
    ],
)
def test_an_edit_that_cannot_be_applied_blocks(registry, job, edits, code):
    decision = ApprovalDecision(decision=APPROVE, selections=FIRST_CHOICES, edits=edits)
    outcome = gate(registry, ScriptedApprovalProvider({SCRIPT_REVIEW: [decision]})).run(
        ctx_for(job, record_with(registry))
    )
    assert outcome.status == STATUS_BLOCKED
    assert [f.code for f in outcome.verdict.errors] == [code]


# ---- the review payload ------------------------------------------------------------


def test_no_decision_yet_halts_the_run(registry, job):
    outcome = gate(registry, ScriptedApprovalProvider()).run(ctx_for(job, record_with(registry)))
    assert outcome.status == STATUS_HALTED
    assert outcome.decision is None


def test_review_payload_carries_what_a_human_needs(registry, job):
    provider = ScriptedApprovalProvider({SCRIPT_REVIEW: [approve(**FIRST_CHOICES)]})
    outcome = gate(registry, provider).run(ctx_for(job, record_with(registry)))
    payload = provider.requests[0]

    assert payload["checkpoint"] == SCRIPT_REVIEW
    assert payload["label"] == "GOSPEL PRINCIPLE & BREAK SELECTION"
    assert payload["run_id"] == "run-1"
    assert payload["lesson"]["lesson_id"] == job.lesson.lesson_id
    assert [s["step_id"] for s in payload["stages"]] == ["stage-1-skill-1"]
    assert payload["reviewable_blocks"] == [
        "break_proposals",
        "gospel_bridge_options",
        "learn_it_script",
    ]
    assert payload["selects"] == [
        {
            "from": "gospel_bridge_options",
            "to": "gospel_bridge_selected",
            "min": 1,
            "max": 1,
            "option_ids": ["A", "B", "C"],
        },
        {
            "from": "break_proposals",
            "to": "breaks_selected",
            "min": 2,
            "max": 3,
            "option_ids": ["BREAK-1", "BREAK-2", "BREAK-3"],
        },
    ]
    assert set(payload["defect_categories"]) == set(registry.defect_owners)
    assert payload["how_to_respond"]["send_back"]["decision"] == SEND_BACK
    assert "selections" in payload["how_to_respond"]["approve"]
    assert outcome.payload["label"] == "GOSPEL PRINCIPLE & BREAK SELECTION"


def test_reject_is_reported_as_rejected(registry, job):
    provider = ScriptedApprovalProvider(
        {SCRIPT_REVIEW: [ApprovalDecision(decision=REJECT, notes="off-standard")]}
    )
    outcome = gate(registry, provider).run(ctx_for(job, record_with(registry)))

    assert outcome.status == STATUS_REJECTED
    assert outcome.decision.notes == "off-standard"


# ---- send back ------------------------------------------------------------------


def test_send_back_by_defect_resolves_to_the_owning_stage(registry, job):
    """A reviewer names what is wrong; the registry says who fixes it."""
    provider = ScriptedApprovalProvider(
        {SCRIPT_REVIEW: [ApprovalDecision(decision=SEND_BACK, defect="gospel_bridge")]}
    )
    outcome = gate(registry, provider).run(ctx_for(job, record_with(registry)))

    assert outcome.status == STATUS_SENT_BACK
    assert outcome.target_stage == "stage-1-skill-1"


def test_send_back_may_still_name_the_stage_directly(registry, job):
    provider = ScriptedApprovalProvider(
        {SCRIPT_REVIEW: [ApprovalDecision(decision=SEND_BACK, target_stage="stage-1-skill-1")]}
    )
    outcome = gate(registry, provider).run(ctx_for(job, record_with(registry)))
    assert outcome.status == STATUS_SENT_BACK
    assert outcome.target_stage == "stage-1-skill-1"


@pytest.mark.parametrize(
    ("decision", "code"),
    [
        (ApprovalDecision(decision=SEND_BACK, defect="typo"), "defect_unknown"),
        (
            ApprovalDecision(decision=SEND_BACK, defect="script", target_stage="stage-1-skill-1.2"),
            "defect_target_conflict",
        ),
        (
            ApprovalDecision(decision=SEND_BACK, target_stage="celebrations"),
            "send_back_target_unknown",
        ),
        (
            ApprovalDecision(decision=SEND_BACK, target_stage="stage-2-skill-2"),
            "send_back_target_downstream",
        ),
        (ApprovalDecision(decision=SEND_BACK, defect="prep_lms"), "send_back_target_downstream"),
    ],
)
def test_a_send_back_that_cannot_be_placed_blocks_the_checkpoint(registry, job, decision, code):
    """A bad decision fails the gate that owns it; it never crashes the run.

    engine._execute calls run() with no try/except, so raising here would take
    down the whole run over a human typo in the decision file.
    """
    provider = ScriptedApprovalProvider({SCRIPT_REVIEW: [decision]})
    outcome = gate(registry, provider).run(ctx_for(job, record_with(registry)))

    assert outcome.status == STATUS_BLOCKED
    assert not outcome.verdict.passed
    assert [f.code for f in outcome.verdict.findings] == [code]


def test_send_back_to_an_unknown_stage_says_so(registry, job):
    provider = ScriptedApprovalProvider(
        {SCRIPT_REVIEW: [ApprovalDecision(decision=SEND_BACK, target_stage="celebrations")]}
    )
    outcome = gate(registry, provider).run(ctx_for(job, record_with(registry)))
    assert "not a pipeline stage" in outcome.verdict.findings[0].message
    assert outcome.verdict.metadata["target_stage"] == "celebrations"


def test_send_back_decision_requires_a_defect_or_a_target():
    with pytest.raises(ValueError, match="defect"):
        ApprovalDecision(decision=SEND_BACK)


def test_unknown_decision_is_rejected():
    with pytest.raises(ValueError, match="unknown approval decision"):
        ApprovalDecision(decision="maybe")


def test_file_provider_waits_then_reads(tmp_path):
    provider = FileApprovalProvider(tmp_path)
    assert provider.request({"checkpoint": SCRIPT_REVIEW}) is None

    (tmp_path / "approvals").mkdir()
    (tmp_path / "approvals" / f"{SCRIPT_REVIEW}.json").write_text(
        json.dumps(
            {
                "decision": "approve",
                "actor": "kmiller",
                "selections": {
                    "gospel_bridge_selected": ["B"],
                    "breaks_selected": ["BREAK-1", "BREAK-3"],
                },
            }
        ),
        encoding="utf-8",
    )
    decision = provider.request({"checkpoint": SCRIPT_REVIEW})
    assert decision.decision == APPROVE
    assert decision.actor == "kmiller"
    assert as_lists(decision.selections) == {
        "gospel_bridge_selected": ["B"],
        "breaks_selected": ["BREAK-1", "BREAK-3"],
    }


def test_file_provider_reads_a_send_back_by_defect(tmp_path):
    provider = FileApprovalProvider(tmp_path)
    (tmp_path / "approvals").mkdir()
    (tmp_path / "approvals" / f"{SCRIPT_REVIEW}.json").write_text(
        '{"decision": "send_back", "defect": "break", "actor": "kmiller"}', encoding="utf-8"
    )
    decision = provider.request({"checkpoint": SCRIPT_REVIEW})
    assert decision.decision == SEND_BACK
    assert decision.defect == "break"
    assert decision.target_stage is None


def test_file_provider_does_not_hand_over_a_decision_twice_for_one_visit(tmp_path):
    """A decision answers one visit to the node.

    The copy in ``answered/`` is how the engine says it has acted. A node is
    visited again after a send-back, and the work waiting there the second
    time is not what the first decision was about -- so the same answer must
    not settle it. The run halts for a person instead.
    """
    provider = FileApprovalProvider(tmp_path)
    (tmp_path / "approvals").mkdir()
    decision = {
        "decision": "send_back",
        "defect": "script",
        "actor": "kmiller",
        "notes": "the hook names a prop we do not own",
        "answers_attempt": 1,
    }
    inbox = tmp_path / "approvals" / f"{SCRIPT_REVIEW}.json"
    inbox.write_text(json.dumps(decision), encoding="utf-8")
    assert provider.request({"checkpoint": SCRIPT_REVIEW}).answers_attempt == 1

    answered = tmp_path / "approvals" / "answered"
    answered.mkdir()
    (answered / f"{SCRIPT_REVIEW}-1.json").write_text(json.dumps(decision), encoding="utf-8")
    assert provider.request({"checkpoint": SCRIPT_REVIEW}) is None

    # The reviewer looks at what came back and answers the second visit.
    inbox.write_text(json.dumps(dict(decision, answers_attempt=2)), encoding="utf-8")
    assert provider.request({"checkpoint": SCRIPT_REVIEW}).answers_attempt == 2


def test_file_provider_takes_a_hand_written_decision_at_face_value(tmp_path):
    """A file a person edits directly names no visit, and is read as given."""
    provider = FileApprovalProvider(tmp_path)
    (tmp_path / "approvals").mkdir()
    (tmp_path / "approvals" / f"{SCRIPT_REVIEW}.json").write_text(
        '{"decision": "approve", "actor": "kmiller"}', encoding="utf-8"
    )
    answered = tmp_path / "approvals" / "answered"
    answered.mkdir()
    (answered / f"{SCRIPT_REVIEW}-1.json").write_text(
        '{"decision": "approve", "actor": "kmiller"}', encoding="utf-8"
    )
    assert provider.request({"checkpoint": SCRIPT_REVIEW}) is not None


# ---- engine-level behaviour -------------------------------------------------


def test_run_halts_at_each_checkpoint_and_resumes_after_approval(job, engine_factory):
    """A halted run is resumable: drop a decision in the run dir and resume.

    Eight halts for eight human decisions; no stage runs twice.
    """
    engine = engine_factory(job, approvals=lambda store: FileApprovalProvider(store.path))
    halted = engine.start(job)

    assert halted.status == RUN_HALTED
    assert halted.halted_at == SCRIPT_REVIEW
    assert "waiting for a human decision" in halted.message
    assert [s["step_id"] for s in halted.stages] == ["stage-1-skill-1"]

    final, visited = resume_approving(engine, halted)

    assert visited == list(LESSON_CHECKPOINTS)
    assert final.status == STATUS_COMPLETE
    assert final.run_dir == halted.run_dir
    # the last resume ran only what sits after FINAL REVIEW
    assert [s["step_id"] for s in final.stages] == ["emit"]


def test_an_approval_stamps_every_block_it_reviewed(job, engine_factory):
    """Downstream stages consume approved blocks only, so the stamp must land."""
    result = engine_factory(job).start(job)
    assert result.status == STATUS_COMPLETE

    sentinels = json.loads(
        (result.run_dir / "stages" / "stage-1-skill-1" / "sentinels.json").read_text(
            encoding="utf-8"
        )
    )
    stamp = sentinels["learn_it_script"]["approval"]
    assert stamp["checkpoint"] == SCRIPT_REVIEW
    assert stamp["approved_by"] == "mock-approver"
    assert stamp["approved_at"]


def test_selected_options_are_written_under_the_checkpoint(job, engine_factory):
    result = engine_factory(job).start(job)
    assert result.status == STATUS_COMPLETE

    selected = json.loads(
        (result.run_dir / "stages" / SCRIPT_REVIEW / "sentinels.json").read_text(encoding="utf-8")
    )
    assert set(selected) == {"gospel_bridge_selected", "breaks_selected"}
    breaks = json.loads(selected["breaks_selected"]["payload"])
    assert [o["id"] for o in breaks["options"]] == ["BREAK-1", "BREAK-2"]
    assert selected["breaks_selected"]["approval"]["checkpoint"] == SCRIPT_REVIEW

    registers = json.loads((result.run_dir / "registers.json").read_text(encoding="utf-8"))
    assert registers[SCRIPT_REVIEW]["breaks_selected"]["rejected"] == ["BREAK-3"]
    assert registers["assessment_selection"]["lesson_quiz_selected"]["selected"] == ["Q1"]


def test_send_back_re_enters_the_owning_stage(job, engine_factory):
    provider = Reviewer(
        {
            "gospel_principle_selection": [ApprovalDecision(decision=APPROVE)],
            "lesson_plan_review": [ApprovalDecision(decision=APPROVE)],
            "apply_it_selection": [
                ApprovalDecision(decision=APPROVE),
                ApprovalDecision(decision=APPROVE),
            ],
            "apply_it_cleanup_review": [
                ApprovalDecision(
                    decision=SEND_BACK, defect="apply_it_options", notes="too passive"
                ),
                ApprovalDecision(decision=APPROVE),
            ],
            "assessment_selection": [ApprovalDecision(decision=APPROVE)],
            "final_lesson_approval": [ApprovalDecision(decision=APPROVE)],
            "script_review": [
                ApprovalDecision(decision=APPROVE),
                ApprovalDecision(decision=APPROVE),
            ],
            "technical_script_edit": [
                ApprovalDecision(decision=APPROVE),
                ApprovalDecision(decision=APPROVE),
            ],
            "video_handoff": [
                ApprovalDecision(decision=APPROVE),
                ApprovalDecision(decision=APPROVE),
            ],
            "final_course_review": [ApprovalDecision(decision=APPROVE)],
        }
    )
    result = engine_factory(job, approvals=provider).start(job)

    assert result.status == STATUS_COMPLETE, result.message
    run_stages = [s["step_id"] for s in result.stages]
    # stage-3-skill-3.1..stage-3-skill-3.2 run twice: before the send-back and after
    assert run_stages.count("stage-3-skill-3.1") == 2
    assert run_stages.count("stage-3-skill-3.2") == 2
    assert run_stages.count("stage-1-skill-1") == 1  # untouched, it sits before the target
    assert run_stages.count("stage-4-skill-4") == 1

    visits = [(c["checkpoint"], c["status"]) for c in result.checkpoints]
    assert ("apply_it_cleanup_review", "sent_back") in visits
    assert visits.count(("apply_it_selection", "approved")) == 2
    assert visits[-1] == ("final_course_review", "approved")


def test_a_final_review_edit_tags_its_author_and_re_runs_nobody(job, tmp_path, engine_factory):
    """Decision #48: the edit stands, the agent that wrote the block is named,
    and nothing runs again.

    `final_review` is the one node where the thing on the desk was built by
    six agents, so "which skill was wrong" is no longer answered by "the one
    that just ran". Here the reviewer rewrites `learn_it_script` -- Agent 1's
    block, seven steps upstream -- and three things have to be true at once:
    the correction is filed under Agent 1 rather than under Agent 5, Agent 1
    does not run a second time, and the run still finishes. The third is the
    one that would break if an edit ever routed: two people have signed this
    lesson off by now.
    """
    edited = "The script, in the reviewer's own words.\n"
    provider = Reviewer(
        {
            name: [ApprovalDecision(decision=APPROVE)]
            for name in LESSON_CHECKPOINTS
            if name != FINAL_REVIEW
        }
        | {
            FINAL_REVIEW: [
                ApprovalDecision(
                    decision=APPROVE,
                    actor="kmiller",
                    role="ID",
                    notes="the hook named a prop we do not own",
                    edits={"learn_it_script": edited},
                )
            ]
        }
    )
    result = engine_factory(job, approvals=provider).start(job)

    assert result.status == STATUS_COMPLETE, result.message

    # 1. the hand edit is recorded in the checkpoint trajectory with before/after
    store = RunStore.open(result.run_dir.parent, result.run_id)
    [trajectory] = store.read_trajectories(FINAL_REVIEW)
    assert len(trajectory.edits) == 1
    edit = trajectory.edits[0]
    assert edit.block == "learn_it_script"
    assert edit.after == edited
    assert edit.before != edit.after
    assert trajectory.human is not None and trajectory.human["role"] == "ID"

    # 2. nothing re-ran -- not the tagged agent, not the stage before the node
    run_stages = [s["step_id"] for s in result.stages]
    assert run_stages.count("stage-1-skill-1") == 1
    assert run_stages.count("stage-5-skill-5") == 1

    # 3. and the node itself was visited once, approved
    visits = [(c["checkpoint"], c["status"]) for c in result.checkpoints]
    assert visits.count((FINAL_REVIEW, "approved")) == 1
    assert [c for c, _ in visits].count(FINAL_REVIEW) == 1


def test_the_send_back_limit_fails_the_run(job_dict, engine_factory):
    """Wiring only. The counting is asked in tests/test_checkpoint_policy.py.

    What is pinned here is that the engine acts on the answer rather than
    looping anyway, and that the policy's message is what the caller reads.
    """
    from lesson_engine.job import JobFile

    job_dict["options"]["max_send_backs"] = 1
    job = JobFile.from_dict(job_dict)
    provider = Reviewer(
        {SCRIPT_REVIEW: [ApprovalDecision(decision=SEND_BACK, defect="script")] * 2}
    )
    result = engine_factory(job, approvals=provider).start(job)

    assert result.status == STATUS_FAILED
    assert "already been sent back" in result.message


def test_a_rejection_ends_the_run(job, engine_factory):
    provider = Reviewer({SCRIPT_REVIEW: [ApprovalDecision(decision=REJECT, notes="wrong lesson")]})
    result = engine_factory(job, approvals=provider).start(job)
    assert result.status == "rejected"
    assert [s["step_id"] for s in result.stages] == ["stage-1-skill-1"]


def test_oversight_hook_can_pause_any_run(job, engine_factory):
    """The oversight seam is not limited to the eight checkpoints."""
    hook = StubOversightHook(pause_before={"stage-1-skill-1.2"})
    result = engine_factory(job, oversight=hook).start(job)

    assert result.status == RUN_HALTED
    assert result.halted_at == "stage-1-skill-1.2"
    assert [s["step_id"] for s in result.stages] == ["stage-1-skill-1"]
    assert any(event.kind == "stage_passed" for event in hook.events)
