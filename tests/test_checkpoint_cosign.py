"""2027-28 checkpoint co-signoff (`ID -> SME`), `reopen_script`, and `editable_blocks`."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lesson_engine.approvals import (
    APPROVE,
    REJECT,
    SEND_BACK,
    ApprovalDecision,
    AutoApproveProvider,
    FileApprovalProvider,
    ScriptedApprovalProvider,
)
from lesson_engine.gates.checkpoint import (
    STATUS_APPROVED,
    STATUS_BLOCKED,
    STATUS_HALTED,
    STATUS_REJECTED,
    STATUS_SENT_BACK,
    CheckpointGate,
)
from lesson_engine.gates.protocol import GateContext
from lesson_engine.job import JobFile
from lesson_engine.registry import Pipeline
from lesson_engine.runstore import STATUS_PASSED, RunRecord, StageState
from lesson_engine.sentinels import SentinelBlock

SPECS_PATH = Path(__file__).resolve().parent.parent / "specs"


def _job() -> JobFile:
    return JobFile.from_dict(
        {
            "schema_version": 1,
            "lesson": {
                "unit": "unit-01",
                "lesson_id": "u01-l01",
                "phase": "2",
                "lesson_type": "standard",
                "title": "Test lesson",
                "subject": "SCI",
                "standards": ["SCI-1"],
            },
            "source_bundle": {
                "kind": "path",
                "location": "examples/source_bundle",
                "reference_docs": [],
            },
            "options": {
                "spec_source": f"local:{SPECS_PATH.as_posix()}",
                "model": "mock",
                "dry_run_emit": True,
                "emitter": "notion",
            },
        }
    )


def _cosign_pipeline() -> Pipeline:
    return Pipeline.from_list(
        [
            {"kind": "stage", "stage_id": 1, "skill_id": "1"},
            {"kind": "stage", "stage_id": 1, "skill_id": "1.2"},
            {
                "kind": "checkpoint",
                "step_id": "lesson_plan_review",
                "label": "LESSON PLAN REVIEW",
                "reviewers": ["ID", "SME"],
                "signoff_order": ["ID", "SME"],
            },
            {"kind": "stage", "stage_id": 2, "skill_id": "2"},
            {
                "kind": "checkpoint",
                "step_id": "technical_script_edit",
                "label": "TECHNICAL SCRIPT EDIT",
                "reviewers": ["Editor"],
                "editable_blocks": ["scripts_page"],
            },
            {
                "kind": "checkpoint",
                "step_id": "final_lesson_approval",
                "label": "FINAL LESSON APPROVAL",
                "reviewers": ["SME"],
                "allows_reopen_script": True,
            },
        ]
    )


def _passed_record(pipeline: Pipeline, upto: str) -> RunRecord:
    rec = RunRecord(run_id="run-cosign", created_at="2026-12-18T00:00:00Z")
    for slug in pipeline.stages_before(upto):
        rec.stages[slug] = StageState(step_id=slug, status=STATUS_PASSED, attempts=1)
    return rec


def _blocks() -> dict[str, SentinelBlock]:
    return {
        "learn_it_script": SentinelBlock(
            name="learn_it_script",
            type="script",
            payload="Original learn it script.",
            durable_block_id="blk-1",
        ),
        "scripts_page": SentinelBlock(
            name="scripts_page",
            type="script",
            payload="Original recording script.",
            durable_block_id="blk-2",
        ),
    }


def _ctx(pipeline: Pipeline, checkpoint: str, record: RunRecord | None = None) -> GateContext:
    return GateContext(
        step_id=checkpoint,
        step=None,
        job=_job(),
        raw_output="",
        blocks=_blocks(),
        run_record=record or _passed_record(pipeline, checkpoint),
    )


# =========================================================================
# ApprovalDecision & AutoApproveProvider co_signoffs
# =========================================================================


def test_approval_decision_round_trips_co_signoffs_and_reopen_script():
    decision = ApprovalDecision(
        decision=APPROVE,
        actor="sme-1",
        role="SME",
        notes="Reopening for cue fix",
        co_signoffs=({"role": "ID", "actor": "id-1", "at": "2026-12-18T10:00:00Z"},),
        reopen_script=True,
    )
    dumped = decision.to_dict()
    reloaded = ApprovalDecision.from_dict(dumped)
    assert reloaded.co_signoffs == ({"role": "ID", "actor": "id-1", "at": "2026-12-18T10:00:00Z"},)
    assert reloaded.reopen_script is True

    with pytest.raises(ValueError, match="co_signoffs"):
        ApprovalDecision(decision=APPROVE, co_signoffs="ID")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="co_signoffs"):
        ApprovalDecision(decision=APPROVE, co_signoffs=["ID"])  # type: ignore[list-item]
    with pytest.raises(ValueError, match="reopen_script"):
        ApprovalDecision(decision=APPROVE, reopen_script="yes")  # type: ignore[arg-type]


def test_auto_approve_provider_synthesizes_ordered_co_signoffs_when_signoff_order_present():
    pipeline = _cosign_pipeline()
    provider = AutoApproveProvider(actor="bot")
    gate = CheckpointGate("lesson_plan_review", pipeline=pipeline, approvals=provider)

    outcome = gate.run(_ctx(pipeline, "lesson_plan_review"))
    assert outcome.status == STATUS_APPROVED
    assert outcome.decision is not None
    assert [entry["role"] for entry in outcome.decision.co_signoffs] == ["ID", "SME"]
    assert outcome.awaiting_roles == ()

    # Checkpoint without signoff_order leaves co_signoffs empty.
    plain_gate = CheckpointGate("technical_script_edit", pipeline=pipeline, approvals=provider)
    plain_outcome = plain_gate.run(_ctx(pipeline, "technical_script_edit"))
    assert plain_outcome.status == STATUS_APPROVED
    assert plain_outcome.decision is not None
    assert plain_outcome.decision.co_signoffs == ()


# =========================================================================
# Ordered co-sign (`ID -> SME`): partial halt, sequential resume, blocking
# =========================================================================


def test_cosign_checkpoint_halts_with_full_awaiting_roles_when_unanswered():
    pipeline = _cosign_pipeline()
    gate = CheckpointGate(
        "lesson_plan_review", pipeline=pipeline, approvals=ScriptedApprovalProvider()
    )
    outcome = gate.run(_ctx(pipeline, "lesson_plan_review"))

    assert outcome.status == STATUS_HALTED
    assert outcome.awaiting_roles == ("ID", "SME")
    assert outcome.payload["awaiting_roles"] == ["ID", "SME"]


def test_cosign_partial_id_signoff_halts_awaiting_sme_then_approves_on_sme_signoff():
    pipeline = _cosign_pipeline()
    record = _passed_record(pipeline, "lesson_plan_review")
    provider = ScriptedApprovalProvider(
        {
            "lesson_plan_review": [
                ApprovalDecision(
                    decision=APPROVE,
                    actor="id-kim",
                    role="ID",
                    edits={"learn_it_script": "ID-polished script"},
                ),
                ApprovalDecision(
                    decision=APPROVE,
                    actor="sme-elder",
                    role="SME",
                    notes="Doctrinally sound",
                ),
            ]
        }
    )
    gate = CheckpointGate("lesson_plan_review", pipeline=pipeline, approvals=provider)

    # Visit 1: ID signs -> partial halt awaiting SME!
    first = gate.run(_ctx(pipeline, "lesson_plan_review", record))
    assert first.status == STATUS_HALTED
    assert first.awaiting_roles == ("SME",)
    assert first.payload["awaiting_roles"] == ["SME"]
    assert [c["role"] for c in first.co_signoffs] == ["ID"]
    record.checkpoints["lesson_plan_review"] = first.to_dict()

    # Visit 2: SME signs -> approved, preserving ID's edit!
    second = gate.run(_ctx(pipeline, "lesson_plan_review", record))
    assert second.status == STATUS_APPROVED
    assert second.awaiting_roles == ()
    assert [c["role"] for c in second.co_signoffs] == ["ID", "SME"]
    assert second.edited_blocks["learn_it_script"].payload == "ID-polished script"


@pytest.mark.parametrize(
    "bad_decision",
    [
        # SME signs when ID has not signed yet
        ApprovalDecision(decision=APPROVE, actor="sme-elder", role="SME"),
        # Anonymous decision with neither role nor co_signoffs
        ApprovalDecision(decision=APPROVE, actor="someone"),
        # Reversed order in co_signoffs
        ApprovalDecision(
            decision=APPROVE,
            actor="id-kim",
            role="ID",
            co_signoffs=(
                {"role": "SME", "actor": "sme-elder", "at": "2026-12-18T10:00:00Z"},
                {"role": "ID", "actor": "id-kim", "at": "2026-12-18T10:05:00Z"},
            ),
        ),
        # SME timestamp strictly earlier than ID timestamp
        ApprovalDecision(
            decision=APPROVE,
            actor="sme-elder",
            role="SME",
            co_signoffs=(
                {"role": "ID", "actor": "id-kim", "at": "2026-12-18T12:00:00Z"},
                {"role": "SME", "actor": "sme-elder", "at": "2026-12-18T11:00:00Z"},
            ),
        ),
    ],
)
def test_cosign_blocks_with_missing_prior_signoff_when_order_violated(bad_decision):
    pipeline = _cosign_pipeline()
    provider = ScriptedApprovalProvider({"lesson_plan_review": [bad_decision]})
    gate = CheckpointGate("lesson_plan_review", pipeline=pipeline, approvals=provider)

    outcome = gate.run(_ctx(pipeline, "lesson_plan_review"))
    assert outcome.status == STATUS_BLOCKED
    assert [f.code for f in outcome.verdict.errors] == ["missing_prior_signoff"]


def test_cosign_allows_early_send_back_or_reject_without_waiting_for_second_role():
    pipeline = _cosign_pipeline()
    sb_gate = CheckpointGate(
        "lesson_plan_review",
        pipeline=pipeline,
        approvals=ScriptedApprovalProvider(
            {
                "lesson_plan_review": [
                    ApprovalDecision(
                        decision=SEND_BACK,
                        actor="id-kim",
                        role="ID",
                        target_stage="stage-1-skill-1.2",
                        notes="Bridge needs rewrite",
                    )
                ]
            }
        ),
    )
    sb_outcome = sb_gate.run(_ctx(pipeline, "lesson_plan_review"))
    assert sb_outcome.status == STATUS_SENT_BACK
    assert sb_outcome.target_stage == "stage-1-skill-1.2"

    rej_gate = CheckpointGate(
        "lesson_plan_review",
        pipeline=pipeline,
        approvals=ScriptedApprovalProvider(
            {
                "lesson_plan_review": [
                    ApprovalDecision(
                        decision=REJECT,
                        actor="id-kim",
                        role="ID",
                        notes="Wrong lesson standard",
                    )
                ]
            }
        ),
    )
    rej_outcome = rej_gate.run(_ctx(pipeline, "lesson_plan_review"))
    assert rej_outcome.status == STATUS_REJECTED


def test_file_approval_provider_reads_per_role_files_and_enforces_cosign_order(tmp_path: Path):
    pipeline = _cosign_pipeline()
    approvals_dir = tmp_path / "approvals"
    approvals_dir.mkdir(parents=True)
    provider = FileApprovalProvider(tmp_path)
    gate = CheckpointGate("lesson_plan_review", pipeline=pipeline, approvals=provider)

    # 1. SME signs first on disk -> BLOCKED with missing_prior_signoff!
    sme_file = approvals_dir / "lesson_plan_review.SME.json"
    sme_file.write_text(
        json.dumps({"decision": APPROVE, "actor": "sme-elder", "at": "2026-12-18T10:10:00Z"}),
        encoding="utf-8",
    )
    blocked = gate.run(_ctx(pipeline, "lesson_plan_review"))
    assert blocked.status == STATUS_BLOCKED
    assert [f.code for f in blocked.verdict.errors] == ["missing_prior_signoff"]

    # 2. Remove premature SME file; drop ID file -> HALTED awaiting SME!
    sme_file.unlink()
    id_file = approvals_dir / "lesson_plan_review.ID.json"
    id_file.write_text(
        json.dumps(
            {
                "decision": APPROVE,
                "actor": "id-kim",
                "at": "2026-12-18T10:00:00Z",
                "answers_attempt": 1,
            }
        ),
        encoding="utf-8",
    )
    halted = gate.run(_ctx(pipeline, "lesson_plan_review"))
    assert halted.status == STATUS_HALTED
    assert halted.awaiting_roles == ("SME",)

    # 3. Now SME drops their sign-off after ID -> APPROVED!
    sme_file.write_text(
        json.dumps(
            {
                "decision": APPROVE,
                "actor": "sme-elder",
                "at": "2026-12-18T10:10:00Z",
                "answers_attempt": 1,
            }
        ),
        encoding="utf-8",
    )
    approved = gate.run(_ctx(pipeline, "lesson_plan_review"))
    assert approved.status == STATUS_APPROVED
    assert [c["role"] for c in approved.co_signoffs] == ["ID", "SME"]

    # 4. Once attempt 1 is recorded in answered/, those attempt-1 files are not reused.
    answered = approvals_dir / "answered"
    answered.mkdir()
    (answered / "lesson_plan_review-1.json").write_text(
        json.dumps(approved.decision.to_dict()),  # type: ignore[union-attr]
        encoding="utf-8",
    )
    assert gate.run(_ctx(pipeline, "lesson_plan_review")).status == STATUS_HALTED

    # 5. Per-role send_back file is surfaced directly.
    id_file.write_text(
        json.dumps(
            {
                "decision": SEND_BACK,
                "actor": "id-kim",
                "target_stage": "stage-1-skill-1",
                "notes": "Fix hook",
                "answers_attempt": 2,
            }
        ),
        encoding="utf-8",
    )
    sent_back = gate.run(_ctx(pipeline, "lesson_plan_review"))
    assert sent_back.status == STATUS_SENT_BACK


# =========================================================================
# `reopen_script` and `editable_blocks` enforcement in CheckpointGate
# =========================================================================


def test_reopen_script_requires_allows_reopen_script_and_non_empty_notes():
    pipeline = _cosign_pipeline()

    # 1. Checkpoint where allows_reopen_script is False -> BLOCKED
    disallowed = CheckpointGate(
        "technical_script_edit",
        pipeline=pipeline,
        approvals=ScriptedApprovalProvider(
            {
                "technical_script_edit": [
                    ApprovalDecision(
                        decision=APPROVE,
                        actor="ed1",
                        role="Editor",
                        reopen_script=True,
                        notes="Try reopen",
                    )
                ]
            }
        ),
    ).run(_ctx(pipeline, "technical_script_edit"))
    assert disallowed.status == STATUS_BLOCKED
    assert [f.code for f in disallowed.verdict.errors] == ["reopen_script_not_allowed"]

    # 2. Checkpoint where allows_reopen_script is True, but notes are blank -> BLOCKED
    no_notes = CheckpointGate(
        "final_lesson_approval",
        pipeline=pipeline,
        approvals=ScriptedApprovalProvider(
            {
                "final_lesson_approval": [
                    ApprovalDecision(
                        decision=APPROVE,
                        actor="sme1",
                        role="SME",
                        reopen_script=True,
                        notes="   ",
                    )
                ]
            }
        ),
    ).run(_ctx(pipeline, "final_lesson_approval"))
    assert no_notes.status == STATUS_BLOCKED
    assert [f.code for f in no_notes.verdict.errors] == ["reopen_script_notes_required"]

    # 3. Non-approve with reopen_script=True -> BLOCKED
    non_approve = CheckpointGate(
        "final_lesson_approval",
        pipeline=pipeline,
        approvals=ScriptedApprovalProvider(
            {
                "final_lesson_approval": [
                    ApprovalDecision(
                        decision=REJECT,
                        actor="sme1",
                        role="SME",
                        reopen_script=True,
                        notes="Rejecting",
                    )
                ]
            }
        ),
    ).run(_ctx(pipeline, "final_lesson_approval"))
    assert non_approve.status == STATUS_BLOCKED
    assert [f.code for f in non_approve.verdict.errors] == ["reopen_script_not_allowed"]

    # 4. Valid reopen_script=True with non-empty notes -> APPROVED
    valid = CheckpointGate(
        "final_lesson_approval",
        pipeline=pipeline,
        approvals=ScriptedApprovalProvider(
            {
                "final_lesson_approval": [
                    ApprovalDecision(
                        decision=APPROVE,
                        actor="sme1",
                        role="SME",
                        reopen_script=True,
                        notes="Correct cue in segment 3",
                    )
                ]
            }
        ),
    ).run(_ctx(pipeline, "final_lesson_approval"))
    assert valid.status == STATUS_APPROVED
    assert valid.decision is not None and valid.decision.reopen_script is True


def test_editable_blocks_restricts_editor_to_scripts_page_only():
    pipeline = _cosign_pipeline()

    # Allowed edit to scripts_page succeeds.
    allowed = CheckpointGate(
        "technical_script_edit",
        pipeline=pipeline,
        approvals=ScriptedApprovalProvider(
            {
                "technical_script_edit": [
                    ApprovalDecision(
                        decision=APPROVE,
                        actor="editor-1",
                        role="Editor",
                        edits={"scripts_page": "Teleprompter-polished script."},
                    )
                ]
            }
        ),
    ).run(_ctx(pipeline, "technical_script_edit"))
    assert allowed.status == STATUS_APPROVED
    assert allowed.edited_blocks["scripts_page"].payload == "Teleprompter-polished script."

    # Disallowed edit to learn_it_script at technical_script_edit blocks with edit_not_allowed.
    forbidden = CheckpointGate(
        "technical_script_edit",
        pipeline=pipeline,
        approvals=ScriptedApprovalProvider(
            {
                "technical_script_edit": [
                    ApprovalDecision(
                        decision=APPROVE,
                        actor="editor-1",
                        role="Editor",
                        edits={"learn_it_script": "Unauthorized substantive script rewrite."},
                    )
                ]
            }
        ),
    ).run(_ctx(pipeline, "technical_script_edit"))
    assert forbidden.status == STATUS_BLOCKED
    assert [f.code for f in forbidden.verdict.errors] == ["edit_not_allowed"]


def test_cosign_tracks_per_role_answers_attempt_across_parallel_resumes_and_send_back(
    tmp_path: Path,
):
    from lesson_engine.config import load_config
    from lesson_engine.emitters import build_emitter
    from lesson_engine.engine import Engine
    from lesson_engine.generators import GenerationRequest, GenerationResult, HarnessTools
    from lesson_engine.registry import StepDefinition, StepRegistry
    from lesson_engine.runstore import STATUS_HALTED as RUN_HALTED
    from lesson_engine.runstore import RunStore
    from lesson_engine.sentinels import render_sentinel_blocks
    from lesson_engine.specs import SpecLoader, parse_spec_source

    pipeline = Pipeline.from_list(
        [
            {"kind": "stage", "stage_id": 1, "skill_id": "1"},
            {
                "kind": "checkpoint",
                "step_id": "lesson_plan_review",
                "label": "LESSON PLAN REVIEW",
                "depends_on": ["stage-1-skill-1"],
                "reviewers": ["ID", "SME"],
                "signoff_order": ["ID", "SME"],
            },
            {
                "kind": "checkpoint",
                "step_id": "parallel_branch_review",
                "label": "PARALLEL BRANCH REVIEW",
                "depends_on": ["stage-1-skill-1"],
                "reviewers": ["Editor"],
            },
            {
                "kind": "checkpoint",
                "step_id": "downstream_gate",
                "label": "DOWNSTREAM GATE",
                "depends_on": ["lesson_plan_review", "parallel_branch_review"],
                "reviewers": ["ID"],
            },
            {"kind": "stage", "step_id": "emit", "depends_on": ["downstream_gate"]},
        ],
        emit_stage="emit",
    )
    reg = StepRegistry(
        steps=[
            StepDefinition.from_dict(
                {
                    "stage_id": 1,
                    "skill_id": "1",
                    "review_node": "lesson_plan_review",
                    "spec_docs": ["id-guide.md"],
                    "output_contract": [{"name": "learn_it_script", "type": "script", "durable": True}],
                    "gates": ["structural_sentinels"],
                }
            ),
            StepDefinition.from_dict(
                {
                    "step_id": "emit",
                    "spec_docs": ["id-guide.md"],
                    "input_contract": [{"name": "learn_it_script", "type": "script"}],
                    "output_contract": [{"name": "emit_out", "type": "text"}],
                    "gates": ["structural_sentinels"],
                }
            ),
        ],
        pipeline=pipeline,
        defect_owners={"script": "stage-1-skill-1"},
    )
    reg.validate()

    class _StubGen:
        name = "stub"

        def run(self, req: GenerationRequest, tools: HarnessTools) -> GenerationResult:
            for p in tools.spec_chain:
                tools.read_spec(p)
            blocks = [
                SentinelBlock(
                    name=s.name,
                    type=s.type,
                    payload=f"draft-{req.attempt}",
                    durable_block_id="blk-1" if s.durable else None,
                )
                for s in req.expected_sentinels
            ]
            return GenerationResult(
                text=render_sentinel_blocks(blocks),
                provider_id="mock",
                mocked=True,
                request_fingerprint="fp",
            )

    runs_root = tmp_path / "runs"
    ledger_path = tmp_path / "ledger.sqlite3"
    cfg = load_config({"runs_root": str(runs_root), "ledger_path": str(ledger_path)})
    engine = Engine(
        registry=reg,
        agent=_StubGen(),
        spec_loader=SpecLoader(parse_spec_source(f"local:{SPECS_PATH.as_posix()}")),
        emitter=build_emitter("notion", cfg, dry_run=True),
        config=cfg,
        approvals=lambda store: FileApprovalProvider(store.path),
        ledger_path=ledger_path,
        runs_root=runs_root,
    )

    # 1. Start -> halts at both lesson_plan_review (attempt 1) and parallel_branch_review
    r1 = engine.start(_job())
    assert r1.status == RUN_HALTED
    assert r1.awaiting_checkpoints == ("lesson_plan_review", "parallel_branch_review")
    approvals_dir = r1.run_dir / "approvals"
    approvals_dir.mkdir(exist_ok=True)

    # 2. ID signs lesson_plan_review.ID.json with answers_attempt=2 -> halts awaiting SME
    (approvals_dir / "lesson_plan_review.ID.json").write_text(
        json.dumps(
            {
                "decision": APPROVE,
                "actor": "id-kim",
                "at": "2026-12-18T10:00:00Z",
                "answers_attempt": 2,
                "edits": {"learn_it_script": "ID edited v1"},
            }
        ),
        encoding="utf-8",
    )
    r2 = engine.resume(r1.run_id)
    assert r2.status == RUN_HALTED
    trajectories_after_id = len(RunStore.open(runs_root, r1.run_id).read_trajectories("lesson_plan_review"))

    # 3. Parallel branch approves while SME has NOT signed yet -> NO duplicate halt trajectory!
    (approvals_dir / "parallel_branch_review.json").write_text(
        json.dumps({"decision": APPROVE, "actor": "ed1", "role": "Editor", "answers_attempt": 2}),
        encoding="utf-8",
    )
    r3 = engine.resume(r1.run_id)
    assert r3.awaiting_checkpoints == ("lesson_plan_review",)
    assert (
        len(RunStore.open(runs_root, r1.run_id).read_trajectories("lesson_plan_review"))
        == trajectories_after_id
    )

    # 4. SME signs lesson_plan_review.SME.json with answers_attempt=3 -> approves lesson_plan_review,
    # preserving ID's edit, and halts at downstream_gate!
    (approvals_dir / "lesson_plan_review.SME.json").write_text(
        json.dumps(
            {
                "decision": APPROVE,
                "actor": "sme-elder",
                "at": "2026-12-18T10:05:00Z",
                "answers_attempt": 3,
            }
        ),
        encoding="utf-8",
    )
    r4 = engine.resume(r1.run_id)
    assert r4.awaiting_checkpoints == ("downstream_gate",)

    # 5. downstream_gate sends back to stage-1-skill-1 -> regenerates draft ->
    # lesson_plan_review MUST HALT fresh awaiting ("ID", "SME"), NOT re-consume stale ID/SME files!
    (approvals_dir / "downstream_gate.json").write_text(
        json.dumps(
            {
                "decision": SEND_BACK,
                "actor": "id-kim",
                "role": "ID",
                "defect": "script",
                "notes": "Regenerate script",
                "answers_attempt": 2,
            }
        ),
        encoding="utf-8",
    )
    r5 = engine.resume(r1.run_id)
    assert r5.status == RUN_HALTED
    assert r5.awaiting_checkpoints == ("lesson_plan_review", "parallel_branch_review")
    reopened_store = RunStore.open(runs_root, r1.run_id)
    cp_state = reopened_store.record.checkpoints["lesson_plan_review"]
    assert cp_state["status"] == STATUS_HALTED
    assert cp_state["awaiting_roles"] == ["ID", "SME"]


def test_retired_or_answered_single_checkpoint_file_does_not_shadow_role_files(tmp_path: Path):
    from lesson_engine.runstore import RunStore

    # Part A: An already-answered single <checkpoint>.json falls through to role files.
    provider_dir = tmp_path / "unit_run"
    approvals = provider_dir / "approvals"
    answered = approvals / "answered"
    answered.mkdir(parents=True)
    stale_single = {
        "decision": SEND_BACK,
        "actor": "sme1",
        "role": "SME",
        "defect": "script",
        "notes": "Fix hook",
        "answers_attempt": 1,
    }
    (approvals / "lesson_plan_review.json").write_text(json.dumps(stale_single), encoding="utf-8")
    (answered / "lesson_plan_review-1.json").write_text(json.dumps(stale_single), encoding="utf-8")
    (approvals / "lesson_plan_review.ID.json").write_text(
        json.dumps(
            {
                "decision": APPROVE,
                "actor": "id-kim",
                "at": "2026-12-18T11:00:00Z",
                "answers_attempt": 2,
            }
        ),
        encoding="utf-8",
    )
    (approvals / "lesson_plan_review.SME.json").write_text(
        json.dumps(
            {
                "decision": APPROVE,
                "actor": "sme-elder",
                "at": "2026-12-18T11:05:00Z",
                "answers_attempt": 2,
            }
        ),
        encoding="utf-8",
    )
    provider = FileApprovalProvider(provider_dir)
    resolved = provider.request(
        {"checkpoint": "lesson_plan_review", "signoff_order": ["ID", "SME"]}
    )
    assert resolved is not None
    assert [c["role"] for c in resolved.co_signoffs] == ["ID", "SME"]

    # Part B: A retired <checkpoint>.json written by RunStore.retire_approvals also falls through.
    store = RunStore.create(tmp_path / "runs", job={"schema_version": 1}, run_id="retire-fallthrough")
    store.write_approval(
        "lesson_plan_review",
        {
            "decision": SEND_BACK,
            "actor": "sme1",
            "role": "SME",
            "defect": "script",
            "notes": "Send back via single file",
        },
    )
    store.retire_approvals("lesson_plan_review", reason="send_back")
    assert (store.path / "approvals" / "lesson_plan_review.json").is_file()
    (store.path / "approvals" / "lesson_plan_review.ID.json").write_text(
        json.dumps(
            {
                "decision": APPROVE,
                "actor": "id-kim",
                "at": "2026-12-18T12:00:00Z",
                "answers_attempt": 2,
            }
        ),
        encoding="utf-8",
    )
    (store.path / "approvals" / "lesson_plan_review.SME.json").write_text(
        json.dumps(
            {
                "decision": APPROVE,
                "actor": "sme-elder",
                "at": "2026-12-18T12:05:00Z",
                "answers_attempt": 2,
            }
        ),
        encoding="utf-8",
    )
    retired_provider = FileApprovalProvider(store.path)
    resolved_after_retire = retired_provider.request(
        {"checkpoint": "lesson_plan_review", "signoff_order": ["ID", "SME"]}
    )
    assert resolved_after_retire is not None
    assert [c["role"] for c in resolved_after_retire.co_signoffs] == ["ID", "SME"]


# =========================================================================
# Partial co-sign validation & ISO-8601 timestamp parsing in CheckpointGate
# =========================================================================


def test_partial_cosign_validates_edits_and_selections_immediately_without_poisoning_state():
    pipeline = Pipeline.from_list(
        [
            {"kind": "stage", "stage_id": 1, "skill_id": "1"},
            {
                "kind": "checkpoint",
                "step_id": "cosign_select_edit",
                "label": "COSIGN SELECT EDIT",
                "reviewers": ["ID", "SME"],
                "signoff_order": ["ID", "SME"],
                "editable_blocks": ["scripts_page"],
                "selects": [
                    {"from": "gospel_bridge_options", "to": "gospel_bridge_selected", "min": 1, "max": 1}
                ],
            },
        ]
    )
    blocks = {
        **_blocks(),
        "gospel_bridge_options": SentinelBlock(
            name="gospel_bridge_options",
            type="json",
            payload=json.dumps({"options": [{"id": "OPT-1"}, {"id": "OPT-2"}]}),
        ),
    }
    record = _passed_record(pipeline, "cosign_select_edit")

    def make_ctx() -> GateContext:
        return GateContext(
            step_id="cosign_select_edit",
            step=None,
            job=_job(),
            raw_output="",
            blocks=blocks,
            run_record=record,
        )

    # 1a. ID submits non-editable block edit on step 1 -> STATUS_BLOCKED immediately, no co_signoffs recorded!
    bad_edit_gate = CheckpointGate(
        "cosign_select_edit",
        pipeline=pipeline,
        approvals=ScriptedApprovalProvider(
            {
                "cosign_select_edit": [
                    ApprovalDecision(
                        decision=APPROVE,
                        actor="id-kim",
                        role="ID",
                        edits={"learn_it_script": "Disallowed edit"},
                    )
                ]
            }
        ),
    )
    bad_edit_out = bad_edit_gate.run(make_ctx())
    assert bad_edit_out.status == STATUS_BLOCKED
    assert [f.code for f in bad_edit_out.verdict.errors] == ["edit_not_allowed"]
    assert bad_edit_out.co_signoffs == ()
    assert bad_edit_out.decision is not None and bad_edit_out.decision.co_signoffs == ()

    # 1b. ID submits invalid JSON edit / unknown block / empty edit on step 1 -> STATUS_BLOCKED immediately!
    for bad_edits, expected_code in [
        ({"invented_block": "text"}, "edit_target_unknown"),
        ({"scripts_page": "   "}, "edit_empty"),
        ({"gospel_bridge_options": "{bad json"}, "edit_not_json"),
    ]:
        # Using unrestricted editable_blocks pipeline for json/unknown check
        unrestricted_pipe = Pipeline.from_list(
            [
                {"kind": "stage", "stage_id": 1, "skill_id": "1"},
                {
                    "kind": "checkpoint",
                    "step_id": "cosign_select_edit",
                    "label": "COSIGN SELECT EDIT",
                    "reviewers": ["ID", "SME"],
                    "signoff_order": ["ID", "SME"],
                },
            ]
        )
        out = CheckpointGate(
            "cosign_select_edit",
            pipeline=unrestricted_pipe,
            approvals=ScriptedApprovalProvider(
                {
                    "cosign_select_edit": [
                        ApprovalDecision(
                            decision=APPROVE, actor="id-kim", role="ID", edits=bad_edits
                        )
                    ]
                }
            ),
        ).run(make_ctx())
        assert out.status == STATUS_BLOCKED
        assert [f.code for f in out.verdict.errors] == [expected_code]
        assert out.co_signoffs == ()

    # 1c. ID submits out-of-bounds or unknown selection on step 1 -> STATUS_BLOCKED immediately!
    for bad_sel, expected_code in [
        ({"unknown_bank": ("OPT-1",)}, "selection_unknown"),
        ({"gospel_bridge_selected": ("NOPE",)}, "selection_unknown"),
        ({"gospel_bridge_selected": ("OPT-1", "OPT-2")}, "selection_count"),
    ]:
        out = CheckpointGate(
            "cosign_select_edit",
            pipeline=pipeline,
            approvals=ScriptedApprovalProvider(
                {
                    "cosign_select_edit": [
                        ApprovalDecision(
                            decision=APPROVE, actor="id-kim", role="ID", selections=bad_sel
                        )
                    ]
                }
            ),
        ).run(make_ctx())
        assert out.status == STATUS_BLOCKED
        assert [f.code for f in out.verdict.errors] == [expected_code]
        assert out.co_signoffs == ()

    # 1d. ID signs cleanly without supplying selection yet (leaving selection for SME) -> STATUS_HALTED!
    valid_gate = CheckpointGate(
        "cosign_select_edit",
        pipeline=pipeline,
        approvals=ScriptedApprovalProvider(
            {
                "cosign_select_edit": [
                    ApprovalDecision(
                        decision=APPROVE,
                        actor="id-kim",
                        role="ID",
                        edits={"scripts_page": "Polished scripts page"},
                    ),
                    ApprovalDecision(
                        decision=APPROVE,
                        actor="sme-elder",
                        role="SME",
                        selections={"gospel_bridge_selected": ("OPT-2",)},
                    ),
                ]
            }
        ),
    )
    first_halt = valid_gate.run(make_ctx())
    assert first_halt.status == STATUS_HALTED
    assert first_halt.awaiting_roles == ("SME",)
    record.checkpoints["cosign_select_edit"] = first_halt.to_dict()

    final_approved = valid_gate.run(make_ctx())
    assert final_approved.status == STATUS_APPROVED
    assert final_approved.edited_blocks["scripts_page"].payload == "Polished scripts page"
    assert "OPT-2" in final_approved.selected_blocks["gospel_bridge_selected"].payload


def test_cosign_iso8601_timestamp_comparison_handles_fractional_seconds_and_offsets():
    pipeline = _cosign_pipeline()

    # Valid chronological progressions across fractional `.500Z`, `+00:00`, naive UTC, and missing `at`
    for id_at, sme_at in [
        ("2026-12-18T10:00:00Z", "2026-12-18T10:00:00.500Z"),
        ("2026-12-18T10:00:00Z", "2026-12-18T10:00:01+00:00"),
        ("2026-12-18T10:00:00", "2026-12-18T10:00:00.250Z"),
        ("", "2026-12-18T10:00:00.500Z"),
    ]:
        outcome = CheckpointGate(
            "lesson_plan_review",
            pipeline=pipeline,
            approvals=ScriptedApprovalProvider(
                {
                    "lesson_plan_review": [
                        ApprovalDecision(
                            decision=APPROVE,
                            actor="sme-elder",
                            role="SME",
                            at=sme_at or "2026-12-18T10:00:00Z",
                            co_signoffs=(
                                {"role": "ID", "actor": "id-kim", "at": id_at},
                                {"role": "SME", "actor": "sme-elder", "at": sme_at},
                            ),
                        )
                    ]
                }
            ),
        ).run(_ctx(pipeline, "lesson_plan_review"))
        assert outcome.status == STATUS_APPROVED, (id_at, sme_at)

    # Genuinely earlier timestamp (`.999Z` in previous second) or unparseable timestamp -> BLOCKED!
    for bad_id_at, bad_sme_at in [
        ("2026-12-18T10:00:00Z", "2026-12-18T09:59:59.999Z"),
        ("2026-12-18T10:00:00Z", "not-an-iso-timestamp"),
    ]:
        blocked = CheckpointGate(
            "lesson_plan_review",
            pipeline=pipeline,
            approvals=ScriptedApprovalProvider(
                {
                    "lesson_plan_review": [
                        ApprovalDecision(
                            decision=APPROVE,
                            actor="sme-elder",
                            role="SME",
                            co_signoffs=(
                                {"role": "ID", "actor": "id-kim", "at": bad_id_at},
                                {"role": "SME", "actor": "sme-elder", "at": bad_sme_at},
                            ),
                        )
                    ]
                }
            ),
        ).run(_ctx(pipeline, "lesson_plan_review"))
        assert blocked.status == STATUS_BLOCKED, (bad_id_at, bad_sme_at)
        assert [f.code for f in blocked.verdict.errors] == ["missing_prior_signoff"]


# =========================================================================
# ReviewDesk & ReviewPacket parity: editable_blocks, co-sign, reopen_script, pending_nodes
# =========================================================================


def test_review_desk_parity_for_cosign_editable_blocks_reopen_script_and_pending_nodes(
    tmp_path: Path,
):
    from lesson_engine.config import load_config
    from lesson_engine.emitters import build_emitter
    from lesson_engine.engine import Engine
    from lesson_engine.errors import ReviewError
    from lesson_engine.generators import GenerationRequest, GenerationResult, HarnessTools
    from lesson_engine.intake import AutoDeliveryProvider
    from lesson_engine.registry import StepDefinition, StepRegistry
    from lesson_engine.review import (
        APPROVE_VERDICT,
        EDIT_VERDICT,
        SEND_BACK_VERDICT,
        ReviewDesk,
        Reviewer,
        Submission,
    )
    from lesson_engine.runstore import STATUS_COMPLETE
    from lesson_engine.runstore import STATUS_HALTED as RUN_HALTED
    from lesson_engine.sentinels import render_sentinel_blocks
    from lesson_engine.specs import SpecLoader, parse_spec_source

    pipeline = Pipeline.from_list(
        [
            {"kind": "stage", "stage_id": 1, "skill_id": "1"},
            {
                "kind": "checkpoint",
                "step_id": "lesson_plan_review",
                "label": "LESSON PLAN REVIEW",
                "reviewers": ["ID", "SME"],
                "signoff_order": ["ID", "SME"],
            },
            {"kind": "stage", "stage_id": 2, "skill_id": "2"},
            # Parallel Track A + Track B
            {
                "kind": "checkpoint",
                "step_id": "final_lesson_approval",
                "label": "FINAL LESSON APPROVAL",
                "depends_on": ["stage-2-skill-2"],
                "reviewers": ["SME"],
                "allows_reopen_script": True,
            },
            {
                "kind": "checkpoint",
                "step_id": "technical_script_edit",
                "label": "TECHNICAL SCRIPT EDIT",
                "depends_on": ["stage-2-skill-2"],
                "reviewers": ["Editor"],
                "editable_blocks": ["scripts_page"],
            },
            {
                "kind": "external",
                "step_id": "video_production",
                "label": "VIDEO PRODUCTION",
                "depends_on": ["technical_script_edit"],
                "delivers": ["video_links"],
            },
            {
                "kind": "checkpoint",
                "step_id": "video_handoff",
                "label": "VIDEO HANDOFF",
                "depends_on": ["video_production"],
                "reviewers": ["Video Editor"],
            },
            {
                "kind": "stage",
                "step_id": "emit",
                "depends_on": ["final_lesson_approval", "video_handoff"],
            },
        ],
        emit_stage="emit",
    )
    reg = StepRegistry(
        steps=[
            StepDefinition.from_dict(
                {
                    "stage_id": 1,
                    "skill_id": "1",
                    "review_node": "lesson_plan_review",
                    "spec_docs": ["id-guide.md"],
                    "output_contract": [{"name": "learn_it_script", "type": "script", "durable": True}],
                    "gates": ["structural_sentinels"],
                }
            ),
            StepDefinition.from_dict(
                {
                    "stage_id": 2,
                    "skill_id": "2",
                    "review_node": "technical_script_edit",
                    "spec_docs": ["id-guide.md"],
                    "input_contract": [{"name": "learn_it_script", "type": "script"}],
                    "output_contract": [
                        {"name": "props_page", "type": "text"},
                        {"name": "scripts_page", "type": "script", "durable": True},
                    ],
                    "gates": ["structural_sentinels"],
                }
            ),
            StepDefinition.from_dict(
                {
                    "step_id": "emit",
                    "spec_docs": ["id-guide.md"],
                    "input_contract": [
                        {"name": "scripts_page", "type": "script"},
                        {"name": "video_links", "type": "json"},
                    ],
                    "output_contract": [{"name": "emit_out", "type": "text"}],
                    "gates": ["structural_sentinels"],
                }
            ),
        ],
        pipeline=pipeline,
        defect_owners={"script": "stage-1-skill-1", "production": "stage-2-skill-2"},
    )
    reg.validate()

    class _StubGen:
        name = "stub"

        def run(self, req: GenerationRequest, tools: HarnessTools) -> GenerationResult:
            for p in tools.spec_chain:
                tools.read_spec(p)
            blocks = [
                SentinelBlock(
                    name=s.name,
                    type=s.type,
                    payload="### VIDEO #1\ndraft" if s.name == "scripts_page" else f"{s.name}-draft",
                    durable_block_id=f"blk-{s.name}" if s.durable else None,
                )
                for s in req.expected_sentinels
            ]
            return GenerationResult(
                text=render_sentinel_blocks(blocks),
                provider_id="mock",
                mocked=True,
                request_fingerprint="fp",
            )

    runs_root = tmp_path / "runs"
    ledger_path = tmp_path / "ledger.sqlite3"
    cfg = load_config({"runs_root": str(runs_root), "ledger_path": str(ledger_path)})
    engine = Engine(
        registry=reg,
        agent=_StubGen(),
        spec_loader=SpecLoader(parse_spec_source(f"local:{SPECS_PATH.as_posix()}")),
        emitter=build_emitter("notion", cfg, dry_run=True),
        config=cfg,
        approvals=lambda store: FileApprovalProvider(store.path),
        intake=AutoDeliveryProvider(),
        ledger_path=ledger_path,
        runs_root=runs_root,
    )
    sync_desk = ReviewDesk(runs_root, reg, advancer=engine)
    async_desk = ReviewDesk(runs_root, reg, advancer=None)

    id_rev = Reviewer(role="ID", name="Kim")
    sme_rev = Reviewer(role="SME", name="Elder Vance")
    ed_rev = Reviewer(role="Editor", name="Dana")
    vid_rev = Reviewer(role="Video Editor", name="Sam")

    # --- Part 1: Co-sign via sync desk.decide() & out-of-order SME refusal ---
    r1 = engine.start(_job())
    assert r1.status == RUN_HALTED
    pkt = sync_desk.packet(r1.run_id)
    assert pkt.signoff_order == ("ID", "SME")
    assert pkt.awaiting_roles == ("ID", "SME")
    assert pkt.editable_blocks is None
    assert pkt.allows_reopen_script is False
    assert pkt.to_dict()["signoff_order"] == ["ID", "SME"]
    assert pkt.to_dict()["awaiting_roles"] == ["ID", "SME"]

    # Out-of-order SME approve is refused at the desk before writing anything!
    with pytest.raises(ReviewError, match="awaiting 'ID'"):
        sync_desk.decide(r1.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=sme_rev))
    assert not (r1.run_dir / "approvals").exists()

    # ID signs first via desk.decide() -> writes .ID.json, engine halts awaiting SME!
    id_out = sync_desk.decide(
        r1.run_id,
        Submission(
            verdict=EDIT_VERDICT,
            reviewer=id_rev,
            edits={"learn_it_script": "ID-polished script"},
        ),
    )
    assert id_out.submitted.approval_path.name == "lesson_plan_review.ID.json"
    assert id_out.result.status == RUN_HALTED
    assert id_out.next_packet is not None
    assert id_out.next_packet.awaiting_roles == ("SME",)

    # Duplicate ID approve is refused now that SME is awaited!
    with pytest.raises(ReviewError, match="awaiting 'SME'"):
        sync_desk.decide(r1.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=id_rev))

    # SME signs second via desk.decide() -> writes .SME.json, advances to parallel Track A + Track B!
    sme_out = sync_desk.decide(
        r1.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=sme_rev, reason="Doctrinally clear")
    )
    assert sme_out.submitted.approval_path.name == "lesson_plan_review.SME.json"
    assert sme_out.result.status == RUN_HALTED

    # --- Part 2: Parallel pending_nodes(), editable_blocks refusal, and reopen_script ---
    assert sync_desk.pending_nodes(r1.run_id) == (
        "final_lesson_approval",
        "technical_script_edit",
    )
    assert sync_desk.pending(r1.run_id) == "final_lesson_approval"

    tech_pkt = sync_desk.packet(r1.run_id, node="technical_script_edit")
    assert tech_pkt.editable_blocks == ("scripts_page",)
    assert tech_pkt.to_dict()["editable_blocks"] == ["scripts_page"]

    # Non-editable block (props_page) refused at technical_script_edit!
    with pytest.raises(ReviewError, match="allows editing only"):
        sync_desk.decide(
            r1.run_id,
            Submission(
                verdict=EDIT_VERDICT,
                reviewer=ed_rev,
                edits={"props_page": "Unauthorized prop edit"},
            ),
            node="technical_script_edit",
        )
    # reopen_script=True refused where allows_reopen_script is False!
    with pytest.raises(ReviewError, match="reopen_script"):
        sync_desk.decide(
            r1.run_id,
            Submission(
                verdict=APPROVE_VERDICT,
                reviewer=ed_rev,
                reason="Try reopen",
                reopen_script=True,
            ),
            node="technical_script_edit",
        )

    # Valid technical_script_edit + video_handoff complete Track B first
    sync_desk.decide(
        r1.run_id,
        Submission(
            verdict=EDIT_VERDICT,
            reviewer=ed_rev,
            edits={"scripts_page": "### VIDEO #1\nv1 teleprompter"},
        ),
        node="technical_script_edit",
    )
    sync_desk.decide(
        r1.run_id,
        Submission(verdict=APPROVE_VERDICT, reviewer=vid_rev),
        node="video_handoff",
    )
    assert sync_desk.pending_nodes(r1.run_id) == ("final_lesson_approval",)

    # reopen_script validation on final_lesson_approval: blank reason & send_back both refused!
    final_pkt = sync_desk.packet(r1.run_id, node="final_lesson_approval")
    assert final_pkt.allows_reopen_script is True
    assert final_pkt.to_dict()["allows_reopen_script"] is True
    with pytest.raises(ReviewError, match="reason"):
        sync_desk.decide(
            r1.run_id,
            Submission(
                verdict=APPROVE_VERDICT, reviewer=sme_rev, reason="   ", reopen_script=True
            ),
            node="final_lesson_approval",
        )
    with pytest.raises(ReviewError, match="reopen_script"):
        sync_desk.decide(
            r1.run_id,
            Submission(
                verdict=SEND_BACK_VERDICT,
                reviewer=sme_rev,
                defect="production",
                reason="Send back with reopen",
                reopen_script=True,
            ),
            node="final_lesson_approval",
        )

    # Valid reopen_script=True happy path through ReviewDesk!
    reopen_sub = Submission(
        verdict=APPROVE_VERDICT,
        reviewer=sme_rev,
        reason="Adjust segment 1 pause cue",
        reopen_script=True,
    )
    assert reopen_sub.to_dict()["reopen_script"] is True
    reopen_out = sync_desk.decide(r1.run_id, reopen_sub, node="final_lesson_approval")
    assert reopen_out.result.status == RUN_HALTED
    assert sync_desk.pending_nodes(r1.run_id) == ("technical_script_edit",)

    # Re-approve Track B v2 -> run completes!
    sync_desk.decide(
        r1.run_id,
        Submission(
            verdict=EDIT_VERDICT,
            reviewer=ed_rev,
            edits={"scripts_page": "### VIDEO #1\nv2 teleprompter"},
        ),
        node="technical_script_edit",
    )
    done_out = sync_desk.decide(
        r1.run_id,
        Submission(verdict=APPROVE_VERDICT, reviewer=vid_rev),
        node="video_handoff",
    )
    assert done_out.result.status == STATUS_COMPLETE
    assert sync_desk.pending_nodes(r1.run_id) == ()
    assert sync_desk.pending(r1.run_id) is None

    # --- Part 3: Async desk.submit() (`advancer=None`) co-sign without clobbering ---
    r2 = engine.start(_job())
    with pytest.raises(ReviewError, match="awaiting 'ID'"):
        async_desk.submit(r2.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=sme_rev))

    sub_id = async_desk.submit(
        r2.run_id,
        Submission(
            verdict=EDIT_VERDICT,
            reviewer=id_rev,
            edits={"learn_it_script": "Async ID edit"},
        ),
    )
    assert sub_id.approval_path.name == "lesson_plan_review.ID.json"
    # Packet immediately reflects awaiting SME even before engine.resume() runs!
    assert async_desk.packet(r2.run_id).awaiting_roles == ("SME",)

    sub_sme = async_desk.submit(
        r2.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=sme_rev, reason="Async SME ok")
    )
    assert sub_sme.approval_path.name == "lesson_plan_review.SME.json"
    assert (r2.run_dir / "approvals" / "lesson_plan_review.ID.json").is_file()
    assert (r2.run_dir / "approvals" / "lesson_plan_review.SME.json").is_file()

    # Third async submit when all co-signoffs are already on disk is refused!
    with pytest.raises(ReviewError, match="already has all required co-signoffs"):
        async_desk.submit(r2.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=sme_rev))

    # Single engine.resume() processes both non-clobbered role files cleanly!
    resumed_r2 = engine.resume(r2.run_id)
    assert resumed_r2.status == RUN_HALTED
    assert async_desk.pending_nodes(r2.run_id) == (
        "final_lesson_approval",
        "technical_script_edit",
    )

    # Invalid JSON edit to json block (video_links at video_handoff) is refused upfront by ReviewDesk!
    sync_desk.decide(
        r2.run_id,
        Submission(verdict=APPROVE_VERDICT, reviewer=ed_rev),
        node="technical_script_edit",
    )
    with pytest.raises(ReviewError, match="not valid JSON"):
        sync_desk.decide(
            r2.run_id,
            Submission(
                verdict=EDIT_VERDICT,
                reviewer=vid_rev,
                edits={"video_links": "{not-valid-json"},
            ),
            node="video_handoff",
        )



