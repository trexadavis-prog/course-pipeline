"""The Agent 1 lane: Skill 1, the script review, Skill 1.2, the Reason & Relate review.

Build-order row 3 of the Visual Spec: *"Agent 1, Skills 1 and 1.2, with ID
review loops -- Rejects must loop back to the same skill, not restart the
lesson."*

Two halves:

* the break-marker fidelity gate on its own (``src/lesson_engine/gates/break_markers.py``),
  which enforces the Skill 1.2 hard rule "a break marker added, removed, or
  relocated";
* the lane end to end through the real engine with ``FakeGenerator`` -- the two
  skills, the two human nodes, the selection rules, the two send-back loops,
  defect routing, the commitments and the trajectories.

Nothing here calls a model, and no test simulates a reviewer with one: the two
ID nodes are answered by scripted human decisions, which is what they are.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import REGISTRY_PATH
from gate_helpers import codes, context, error_codes, one_message
from review_helpers import Reviewer

from lesson_engine.approvals import (
    APPROVE,
    SEND_BACK,
    ApprovalDecision,
    render_review_feedback,
)
from lesson_engine.config import load_config
from lesson_engine.engine import Engine
from lesson_engine.gates import SUITE_FACTORIES
from lesson_engine.gates.break_markers import (
    GATE_ID,
    BreakMarkerFidelityGate,
    break_numbers,
)
from lesson_engine.gates.checkpoint import CheckpointGate
from lesson_engine.gates.protocol import GateContext
from lesson_engine.generators import FakeGenerator
from lesson_engine.runstore import STATUS_COMPLETE, STATUS_FAILED, RunRecord, RunStore, StageState
from lesson_engine.runstore import STATUS_PASSED as STAGE_PASSED
from lesson_engine.sentinels import SentinelBlock, render_sentinel_blocks

SKILL_1 = "stage-1-skill-1"
SKILL_1_2 = "stage-1-skill-1.2"
SCRIPT_REVIEW = "gospel_principle_selection"
REASON_RELATE_REVIEW = "lesson_plan_review"

#: What mock mode selects at the script review: the first bridge, the first
#: two breaks (``AutoApproveProvider.default_selections``).
APPROVED_BREAKS = ["BREAK-1", "BREAK-2"]


# =========================================================================
# The break-marker fidelity gate
# =========================================================================
def option_bank(*options: dict) -> str:
    return json.dumps({"version": 1, "options": list(options)})


def approved(*options: dict) -> dict[str, SentinelBlock]:
    """The block the ID's approval writes at the script review."""
    return {
        "breaks_selected": SentinelBlock(
            name="breaks_selected", type="json", payload=option_bank(*options)
        )
    }


TWO_APPROVED = ({"id": "BREAK-1", "after_segment": 1}, {"id": "BREAK-2", "after_segment": 2})


def module(text: str) -> dict[str, SentinelBlock]:
    """A Skill 1.2 output block, as prose."""
    return {
        "reason_and_relate": SentinelBlock(
            name="reason_and_relate", type="lesson", payload=text
        )
    }


def manifest(*options: dict) -> dict[str, SentinelBlock]:
    """A Skill 1.2 output block that re-renders the break manifest."""
    return {
        "reason_relate_sources": SentinelBlock(
            name="reason_relate_sources", type="json", payload=option_bank(*options)
        )
    }


def gate_verdict(blocks: dict[str, SentinelBlock], prior: dict[str, SentinelBlock]):
    ctx = context(blocks, step_id=SKILL_1_2, prior=prior)
    return BreakMarkerFidelityGate().evaluate(ctx)


def test_the_gate_names_itself_the_way_the_registry_names_it():
    assert BreakMarkerFidelityGate().gate_id == GATE_ID == "break_marker_fidelity"


def test_a_stage_the_approved_manifest_has_not_reached_has_nothing_to_check():
    """No ``breaks_selected`` in the run: the gate passes and says it checked nothing.

    Inventing a finding here would fail every stage that runs before the
    script review.
    """
    verdict = gate_verdict(module("A module that mentions break 7."), prior={})

    assert verdict.passed
    assert verdict.findings == ()
    assert verdict.metadata["checked"] is False
    assert verdict.metadata["approved_breaks"] is None
    assert verdict.metadata["stage"] == SKILL_1_2


def test_building_on_the_approved_breaks_passes():
    verdict = gate_verdict(
        module("At break 1 the learner sketches. At break 2 they predict."),
        prior=approved(*TWO_APPROVED),
    )

    assert verdict.passed
    assert verdict.metadata == {
        "stage": SKILL_1_2,
        "approved_breaks": ["1", "2"],
        "checked": True,
    }


def test_a_break_the_reviewer_never_approved_fails_the_run():
    verdict = gate_verdict(
        module("At break 1 the learner sketches, and at break 3 they act it out."),
        prior=approved(*TWO_APPROVED),
    )

    assert not verdict.passed
    assert error_codes(verdict) == ["break_marker_added"]
    message = one_message(verdict, "break_marker_added")
    assert "names break 3" in message
    assert "['1', '2']" in message
    assert verdict.findings[0].sentinel == "reason_and_relate"


@pytest.mark.parametrize("spelling", ["BREAK-3", "BREAK 3", "break 3", "Break #3", "break_3"])
def test_the_id_form_and_the_prose_form_name_the_same_break(spelling):
    """A break is named however the writer felt like naming it."""
    assert break_numbers(f"The module works {spelling} in here.") == {"3"}
    verdict = gate_verdict(module(f"Text naming {spelling}."), prior=approved(*TWO_APPROVED))
    assert error_codes(verdict) == ["break_marker_added"]


def test_dropping_an_approved_break_fails_the_run():
    verdict = gate_verdict(
        manifest({"id": "BREAK-1", "after_segment": 1}), prior=approved(*TWO_APPROVED)
    )

    assert error_codes(verdict) == ["break_marker_removed"]
    assert "approved break 2" in one_message(verdict, "break_marker_removed")


def test_moving_an_approved_break_fails_the_run():
    verdict = gate_verdict(
        manifest(
            {"id": "BREAK-1", "after_segment": 9},
            {"id": "BREAK-2", "after_segment": 2},
        ),
        prior=approved(*TWO_APPROVED),
    )

    assert error_codes(verdict) == ["break_marker_relocated"]
    message = one_message(verdict, "break_marker_relocated")
    assert "places break 1 at 9" in message
    assert "approved 1" in message


def test_a_break_id_is_read_when_the_option_carries_no_id_of_its_own():
    """Agent 3's banks key on ``break_id``; the approved manifest may too."""
    verdict = gate_verdict(
        manifest({"break_id": "BREAK-1", "after": 1}, {"break_id": "BREAK-2", "after": 2}),
        prior=approved({"break_id": "BREAK-1", "after": 1}, {"break_id": "BREAK-2", "after": 2}),
    )
    assert verdict.passed
    assert verdict.metadata["approved_breaks"] == ["1", "2"]


def test_a_placement_nobody_recorded_is_not_a_relocation():
    """Silence about where a break sits is not a claim that it moved."""
    verdict = gate_verdict(
        manifest({"id": "BREAK-1", "after_segment": 4}, {"id": "BREAK-2"}),
        prior=approved({"id": "BREAK-1"}, {"id": "BREAK-2", "after_segment": 2}),
    )
    assert verdict.passed


@pytest.mark.parametrize(
    "payload", ["not json at all", '{"version": 1}', "[]", '{"options": [{"text": "no id"}]}']
)
def test_an_approval_block_the_gate_cannot_read_leaves_nothing_approved(payload):
    """The checkpoint gate already refuses a malformed bank, so this gate does
    not repeat the diagnosis -- it just has nothing to hold the output to."""
    verdict = gate_verdict(
        {
            "reason_and_relate": SentinelBlock(
                name="reason_and_relate", type="lesson", payload="Prose."
            )
        },
        prior={
            "breaks_selected": SentinelBlock(name="breaks_selected", type="json", payload=payload)
        },
    )
    assert verdict.passed
    assert verdict.metadata == {"stage": SKILL_1_2, "approved_breaks": [], "checked": True}


def test_prose_and_option_lists_without_break_ids_are_not_manifests():
    """Only a block that re-renders the manifest can drop or move a break.

    The teacher script names no breaks and the sources block is a list of
    citations; neither is evidence that an approved break disappeared.
    """
    blocks = {
        "reason_relate_teacher_script": SentinelBlock(
            name="reason_relate_teacher_script", type="script", payload="Open the module."
        ),
        "reason_relate_sources": SentinelBlock(
            name="reason_relate_sources",
            type="json",
            payload=option_bank({"id": "S-1", "reference": "2 Nephi 28:30"}),
        ),
    }
    verdict = gate_verdict(blocks, prior=approved(*TWO_APPROVED))
    assert verdict.passed
    assert codes(verdict) == []


def test_the_gate_is_built_the_way_the_suite_builds_every_gate(registry):
    """It takes a config it does not need, and the registry row asks for it."""
    assert SUITE_FACTORIES[GATE_ID] is BreakMarkerFidelityGate
    assert BreakMarkerFidelityGate(config=None).config is None
    row = registry.lookup(SKILL_1_2, "core", "concept")
    assert GATE_ID in row.gates
    assert GATE_ID not in registry.lookup(SKILL_1, "core", "concept").gates


# =========================================================================
# The lane, end to end
# =========================================================================
def sentinels(run_dir: Path, step_id: str) -> dict:
    path = run_dir / "stages" / step_id / "sentinels.json"
    return json.loads(path.read_text(encoding="utf-8"))


def trajectories(run_dir: Path, step_id: str) -> list[dict]:
    path = run_dir / "trajectories" / f"{step_id}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def stage_calls(engine, step_id: str) -> list:
    return [c for c in engine.agent.calls if c.step_id == step_id and c.purpose == "stage"]


def bank(name: str, ids: list[str], *, text: str = "option") -> SentinelBlock:
    options = [{"id": i, "text": f"{text} {i} says something distinct here"} for i in ids]
    return SentinelBlock(
        name=name, type="json", payload=json.dumps({"version": 1, "options": options})
    )


def review_blocks() -> dict[str, SentinelBlock]:
    """What sits in front of a reviewer at the script review."""
    return {
        "learn_it_script": SentinelBlock(
            name="learn_it_script", type="script", payload="Look at the river."
        ),
        "gospel_bridge_options": bank("gospel_bridge_options", ["A", "B", "C"], text="bridge"),
        "break_proposals": bank("break_proposals", ["BREAK-1", "BREAK-2", "BREAK-3"], text="break"),
    }


def approve(**kwargs) -> ApprovalDecision:
    return ApprovalDecision(decision=APPROVE, actor="kmiller", **kwargs)


def send_back(defect: str, notes: str) -> ApprovalDecision:
    return ApprovalDecision(decision=SEND_BACK, actor="kmiller", defect=defect, notes=notes)


def lane_reviewer(**overrides) -> Reviewer:
    """Approve every lesson checkpoint, overriding the ones a test cares about."""
    queues: dict[str, list[ApprovalDecision]] = {
        name: [approve()]
        for name in (
            SCRIPT_REVIEW,
            REASON_RELATE_REVIEW,
            "apply_it_selection",
            "apply_it_cleanup_review",
            "assessment_selection",
            "final_lesson_approval",
            "script_review",
            "technical_script_edit",
            "video_handoff",
            "final_course_review",
        )
    }
    queues.update(overrides)
    return Reviewer(queues)


def test_the_lane_runs_skill_1_the_review_skill_1_2_and_its_review(job, engine_factory):
    """Both skills run, in order, as two passes -- never as one."""
    engine = engine_factory(job)
    result = engine.start(job)
    assert result.status == STATUS_COMPLETE, result.message

    ran = [s["step_id"] for s in result.stages]
    assert ran[:2] == [SKILL_1, SKILL_1_2]
    assert [c["checkpoint"] for c in result.checkpoints][:2] == [
        SCRIPT_REVIEW,
        REASON_RELATE_REVIEW,
    ]

    # every output landed in the run directory under its block name
    assert set(sentinels(result.run_dir, SKILL_1)) == {
        "learn_it_script",
        "vocabulary_terms",
        "break_proposals",
        "gospel_bridge_options",
        "research_validation_report",
    }
    assert set(sentinels(result.run_dir, SKILL_1_2)) == {
        "reason_and_relate",
        "faith_hooks",
        "reason_relate_sources",
        "source_claims",
        "reason_relate_teacher_script",
    }

    # the ID's choices became blocks of their own, under the checkpoint
    chosen = sentinels(result.run_dir, SCRIPT_REVIEW)
    assert set(chosen) == {"gospel_bridge_selected", "breaks_selected"}
    bridges = json.loads(chosen["gospel_bridge_selected"]["payload"])["options"]
    breaks = json.loads(chosen["breaks_selected"]["payload"])["options"]
    assert [o["id"] for o in bridges] == ["A"]
    assert [o["id"] for o in breaks] == APPROVED_BREAKS

    # Skill 1.2 read the approved script and the selected bridge, not the bank
    [call] = stage_calls(engine, SKILL_1_2)
    assert set(call.inputs) == {"learn_it_script", "gospel_bridge_selected"}
    assert all(block.approval for block in call.inputs.values())


@pytest.mark.parametrize(
    ("selections", "code"),
    [
        (
            {"gospel_bridge_selected": ["A", "B"], "breaks_selected": APPROVED_BREAKS},
            "selection_count",
        ),
        ({"gospel_bridge_selected": ["A"], "breaks_selected": ["BREAK-1"]}, "selection_count"),
        ({"gospel_bridge_selected": ["A"]}, "selection_missing"),
        (
            {"gospel_bridge_selected": ["A"], "breaks_selected": ["BREAK-1", "BREAK-9"]},
            "selection_unknown",
        ),
    ],
)
def test_the_reviewer_must_pick_one_bridge_and_two_or_three_breaks(
    job, engine_factory, selections, code
):
    """Exactly one gospel bridge, two to three breaks. Anything else stops the run."""
    reviewer = lane_reviewer(**{SCRIPT_REVIEW: [approve(selections=selections)]})
    result = engine_factory(job, approvals=reviewer).start(job)

    assert result.status == STATUS_FAILED
    verdict = result.checkpoints[0]["verdict"]
    assert [f["code"] for f in verdict["findings"]] == [code]
    assert "breaks_selected" in result.message or "gospel_bridge_selected" in result.message


def test_a_send_back_at_the_script_review_re_runs_only_skill_1(job, engine_factory):
    """The diagram's "reject back to the same skill": Skill 1 runs again, alone.

    (``reject`` in the engine's vocabulary ends the run; the loop the diagram
    draws is ``send_back``.)
    """
    note = "The third paragraph states a date the validation report does not support."
    reviewer = lane_reviewer(**{SCRIPT_REVIEW: [send_back("script", note), approve()]})
    engine = engine_factory(job, approvals=reviewer)
    result = engine.start(job)

    assert result.status == STATUS_COMPLETE, result.message
    ran = [s["step_id"] for s in result.stages]
    assert ran.count(SKILL_1) == 2
    assert ran.count(SKILL_1_2) == 1  # nothing downstream re-ran; it had not run yet

    visits = [(c["checkpoint"], c["status"]) for c in result.checkpoints][:3]
    assert visits == [
        (SCRIPT_REVIEW, "sent_back"),
        (SCRIPT_REVIEW, "approved"),
        (REASON_RELATE_REVIEW, "approved"),
    ]

    # the reviewer's sentence is quoted back to the skill that has to fix it
    first, second = stage_calls(engine, SKILL_1)
    assert note not in first.instructions
    assert note in second.instructions
    assert "Sent back by a human reviewer" in second.instructions
    assert "kmiller" in second.instructions


def test_a_send_back_at_the_reason_relate_review_re_runs_only_skill_1_2(job, engine_factory):
    """The approved script, bridge and breaks survive the loop untouched.

    This is what "never discard a human correction" means here: a defect in
    Reason & Relate costs one skill's work, not the lesson's.
    """
    note = "The bridge is restated instead of used; open on the learner's own week."
    reviewer = lane_reviewer(
        **{REASON_RELATE_REVIEW: [send_back("reason_relate", note), approve()]}
    )
    engine = engine_factory(job, approvals=reviewer)
    result = engine.start(job)

    assert result.status == STATUS_COMPLETE, result.message
    ran = [s["step_id"] for s in result.stages]
    assert ran.count(SKILL_1) == 1, "the approved script was never regenerated"
    assert ran.count(SKILL_1_2) == 2

    first, second = stage_calls(engine, SKILL_1_2)
    assert note in second.instructions
    # byte-identical inputs: the approved script and the chosen bridge
    assert {n: b.payload for n, b in first.inputs.items()} == {
        n: b.payload for n, b in second.inputs.items()
    }
    # and the ID's break selection still stands
    breaks = json.loads(sentinels(result.run_dir, SCRIPT_REVIEW)["breaks_selected"]["payload"])
    assert [o["id"] for o in breaks["options"]] == APPROVED_BREAKS

    # the script review was answered once and never re-opened
    visits = [(c["checkpoint"], c["status"]) for c in result.checkpoints][:3]
    assert visits == [
        (SCRIPT_REVIEW, "approved"),
        (REASON_RELATE_REVIEW, "sent_back"),
        (REASON_RELATE_REVIEW, "approved"),
    ]


def test_an_answered_note_is_not_handed_to_a_later_re_run(job, engine_factory):
    """Approval settles the note. A second send-back carries its own words only."""
    reviewer = lane_reviewer(
        **{
            SCRIPT_REVIEW: [
                send_back("script", "first complaint"),
                approve(),
                approve(),
            ],
            REASON_RELATE_REVIEW: [send_back("script", "second complaint"), approve()],
        }
    )
    engine = engine_factory(job, approvals=reviewer)
    result = engine.start(job)
    assert result.status == STATUS_COMPLETE, result.message

    third = stage_calls(engine, SKILL_1)[2]
    assert "second complaint" in third.instructions
    assert "first complaint" not in third.instructions


def test_the_note_is_quoted_not_summarised():
    """The renderer never paraphrases: a note reaches the agent verbatim."""
    rendered = render_review_feedback(
        [
            {
                "checkpoint": SCRIPT_REVIEW,
                "label": "STEP 1 SCRIPT REVIEW",
                "reviewer": "kmiller",
                "defect": "script",
                "notes": "Segment 2 claims 1847; the source says 1874.",
            }
        ]
    )
    assert "Segment 2 claims 1847; the source says 1874." in rendered
    assert "STEP 1 SCRIPT REVIEW, kmiller [script]" in rendered
    assert render_review_feedback([]) == ""
    # a send-back with no note still names where it came from
    assert "(no note given)" in render_review_feedback([{"checkpoint": SCRIPT_REVIEW}])


@pytest.mark.parametrize(
    ("checkpoint", "defect", "owner"),
    [
        (SCRIPT_REVIEW, "script", SKILL_1),
        (SCRIPT_REVIEW, "break", SKILL_1),
        (SCRIPT_REVIEW, "gospel_bridge", SKILL_1),
        (REASON_RELATE_REVIEW, "reason_relate", SKILL_1_2),
    ],
)
def test_each_defect_the_lane_owns_routes_to_the_skill_that_owns_it(
    registry, job, checkpoint, defect, owner
):
    """A reviewer names what is wrong; ``defect_owners`` says who fixes it."""
    assert registry.defect_owners[defect] == owner

    record = RunRecord(run_id="run-1", created_at="2026-09-18T00:00:00Z")
    for step_id in registry.pipeline.stages_before(checkpoint):
        record.stages[step_id] = StageState(step_id=step_id, status=STAGE_PASSED, attempts=1)
    entry = registry.pipeline.entry(checkpoint)
    gate = CheckpointGate(
        checkpoint,
        pipeline=registry.pipeline,
        approvals=Reviewer({checkpoint: [send_back(defect, "needs work")]}),
        label=entry.label,
        defect_owners=registry.defect_owners,
        selects=entry.selects,
    )
    outcome = gate.run(
        GateContext(
            step_id=checkpoint,
            step=None,
            job=job,
            raw_output="",
            blocks=review_blocks(),
            run_record=record,
        )
    )

    assert outcome.status == "sent_back"
    assert outcome.target_stage == owner


def test_a_hand_edit_at_either_node_becomes_the_block_and_no_model_call_follows(
    job, engine_factory
):
    """PR 1c's rule, on this lane: an edited block is never re-run."""
    script = "Look at the river.\nThe water pushes on the stone every single day."
    reviewer = lane_reviewer(
        **{
            SCRIPT_REVIEW: [approve(edits={"learn_it_script": script})],
            REASON_RELATE_REVIEW: [
                approve(edits={"reason_and_relate": "# Reason & Relate\n\nHand written."})
            ],
        }
    )
    engine = engine_factory(job, approvals=reviewer)
    result = engine.start(job)
    assert result.status == STATUS_COMPLETE, result.message

    assert len(stage_calls(engine, SKILL_1)) == 1
    assert len(stage_calls(engine, SKILL_1_2)) == 1
    assert sentinels(result.run_dir, SKILL_1)["learn_it_script"]["payload"] == script

    # both sides of the edit are kept, which is what makes a correction pair
    [record] = [t for t in trajectories(result.run_dir, SCRIPT_REVIEW) if t["kind"] == "checkpoint"]
    [edit] = record["edits"]
    assert edit["block"] == "learn_it_script"
    assert edit["after"] == script
    assert edit["before"] != script
    assert edit["before"], "the model's version is kept beside the human's"


def test_both_skills_leave_a_trajectory_stamped_with_the_skill_version(job, engine_factory):
    result = engine_factory(job).start(job)
    assert result.status == STATUS_COMPLETE

    for step_id, skill_dir in (
        (SKILL_1, "skills/stage-1/skill-1"),
        (SKILL_1_2, "skills/stage-1/skill-1.2"),
    ):
        [record] = trajectories(result.run_dir, step_id)
        assert record["status"] == "passed"
        assert record["skill_dir"] == skill_dir
        assert record["skill_version"], f"{step_id} ran without a recorded skill version"
        assert record["spec_docs"], "the spec chain it read is on the record"


def test_the_lanes_commitments_reach_the_unit_ledger_only_after_its_gates_pass(job, engine_factory):
    """``vocabulary_terms`` from Skill 1 and ``source_claims`` from Skill 1.2."""
    result = engine_factory(job).start(job)
    assert result.status == STATUS_COMPLETE

    snapshot = json.loads((result.run_dir / "ledger_snapshot.json").read_text(encoding="utf-8"))
    assert set(snapshot["by_type"]) >= {"vocabulary", "source"}
    assert snapshot["unit"] == job.lesson.unit


def test_a_relocated_break_marker_fails_the_run_and_commits_nothing(job, engine_factory):
    """The Skill 1.2 hard rule, through the real engine: a failed run, not a warning."""
    moved = render_sentinel_blocks(
        [
            SentinelBlock(
                name="reason_and_relate",
                type="lesson",
                payload="## Reason & Relate\n\nBuilt on the approved bridge, at break 1 and break 2.",
                durable_block_id=f"blk-{SKILL_1_2}-reason_and_relate",
            ),
            SentinelBlock(
                name="faith_hooks",
                type="lesson",
                payload="## Check It\n\n**FAITH HOOK**\n\n**Prompt:** Why does this matter?",
                durable_block_id=f"blk-{SKILL_1_2}-faith_hooks",
            ),
            SentinelBlock(
                name="reason_relate_sources",
                type="json",
                # BREAK-1 was approved after segment 1, not segment 9.
                payload=option_bank(
                    {"id": "BREAK-1", "after_segment": 9},
                    {"id": "BREAK-2", "after_segment": 2},
                ),
            ),
            SentinelBlock(name="source_claims", type="list", payload="2 Nephi 28:30\nMosiah 4:27"),
            SentinelBlock(
                name="reason_relate_teacher_script",
                type="script",
                payload="Open the module.\nClose the module.",
            ),
        ]
    )
    engine = engine_factory(job, agent=FakeGenerator(scripted={SKILL_1_2: moved}))
    result = engine.start(job)

    assert result.status == STATUS_FAILED
    failed = next(s for s in result.stages if s["step_id"] == SKILL_1_2)
    assert not failed["passed"]
    rounds = json.loads(
        (result.run_dir / "stages" / SKILL_1_2 / "gates.json").read_text(encoding="utf-8")
    )
    reported = {f["code"] for attempt in rounds for v in attempt["verdicts"] for f in v["findings"]}
    assert "break_marker_relocated" in reported

    # nothing the failed stage claimed reached the unit's ledger
    snapshot = json.loads((result.run_dir / "ledger_snapshot.json").read_text(encoding="utf-8"))
    assert "source" not in snapshot["by_type"]


def test_a_hand_fix_at_either_node_is_kept_in_the_checkpoint_trajectory(
    job, tmp_path, ledger_path
):
    """Both review nodes record the before/after edit in their checkpoint trajectory."""
    config = load_config(
        {
            "runs_root": str(tmp_path / "runs"),
            "ledger_path": str(ledger_path),
        }
    )
    script = "Look at the river.\nThe ID rewrote this line by hand."
    relate = "## Reason & Relate\n\nThe ID rewrote this module by hand."
    reviewer = lane_reviewer(
        **{
            SCRIPT_REVIEW: [approve(edits={"learn_it_script": script})],
            REASON_RELATE_REVIEW: [approve(edits={"reason_and_relate": relate})],
        }
    )
    engine = Engine.build(
        job,
        config=config,
        registry_path=REGISTRY_PATH,
        ledger_path=ledger_path,
        runs_root=tmp_path / "runs",
        agent=FakeGenerator(),
        approvals=reviewer,
    )
    result = engine.start(job)
    assert result.status == STATUS_COMPLETE, result.message

    store = RunStore.open(tmp_path / "runs", result.run_id)
    [one] = store.read_trajectories(SCRIPT_REVIEW)
    assert one.skill_dir == "skills/stage-1/skill-1"
    assert one.reviewer == "kmiller"
    assert len(one.edits) == 1
    assert one.edits[0].block == "learn_it_script"
    assert one.edits[0].after == script and one.edits[0].before != script

    [two] = store.read_trajectories(REASON_RELATE_REVIEW)
    assert two.skill_dir == "skills/stage-1/skill-1.2"
    assert len(two.edits) == 1
    assert two.edits[0].block == "reason_and_relate"
    assert two.edits[0].after == relate and two.edits[0].before != relate
