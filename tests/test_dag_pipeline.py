"""2027-28 DAG pipeline engine: branching/joining, Phase-1 skip, and script reopen."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from lesson_engine.approvals import (
    APPROVE,
    SEND_BACK,
    ApprovalDecision,
    AutoApproveProvider,
    FileApprovalProvider,
    ScriptedApprovalProvider,
)
from lesson_engine.checkpoint_policy import CheckpointPolicy, ScriptReopened
from lesson_engine.config import load_config
from lesson_engine.engine import Engine
from lesson_engine.errors import RegistryError, SentinelContractError, SentinelError
from lesson_engine.gates.configs import GateConfig, GateConfigError
from lesson_engine.gates.preflight import InputContractGate, StageEntryGate
from lesson_engine.gates.protocol import GateContext
from lesson_engine.generators import GenerationRequest, GenerationResult, HarnessTools
from lesson_engine.intake import AutoDeliveryProvider, FileIntakeProvider
from lesson_engine.job import JobFile
from lesson_engine.quality_check_policy import CannotJudge, Judge, QualityCheckPolicy
from lesson_engine.quality_checks import QualityCheckDefinition
from lesson_engine.registry import (
    VALID_ROLES,
    Pipeline,
    PipelineStep,
    StepDefinition,
    StepRegistry,
)
from lesson_engine.runstore import (
    STATUS_COMPLETE,
    STATUS_HALTED,
    STATUS_PASSED,
    STATUS_PENDING,
    STATUS_SKIPPED,
    RunRecord,
    RunStore,
    StageState,
)
from lesson_engine.sentinels import (
    ApprovalStamp,
    SentinelBlock,
    SentinelContract,
    SentinelSpec,
    render_sentinel_blocks,
)

SPECS_PATH = Path(__file__).resolve().parent.parent / "specs"


def _dag_sequence() -> list[dict[str, Any]]:
    """Representative 2027-28 lesson DAG with Track A, Track B, P2/3 quiz, and join."""
    return [
        {"kind": "stage", "stage_id": 1, "skill_id": "1"},
        {
            "kind": "checkpoint",
            "step_id": "gospel_principle_selection",
            "label": "GOSPEL PRINCIPLE SELECTION",
            "reviewers": ["ID"],
            "selects": [
                {"from": "gospel_bridge_options", "to": "gospel_bridge_selected", "min": 1, "max": 1}
            ],
        },
        {"kind": "stage", "stage_id": 1, "skill_id": "1.2"},
        {
            "kind": "checkpoint",
            "step_id": "lesson_plan_review",
            "label": "LESSON PLAN REVIEW",
            "reviewers": ["ID", "SME"],
            "signoff_order": ["ID", "SME"],
        },
        {"kind": "stage", "stage_id": 2, "skill_id": "2"},
        {"kind": "quality_check", "step_id": "quality_check_1", "label": "QUALITY CHECK 1"},
        {"kind": "stage", "stage_id": 3, "skill_id": "3.1"},
        # Track A: Lesson Track
        {
            "kind": "checkpoint",
            "step_id": "apply_it_selection",
            "label": "APPLY IT SELECTION",
            "depends_on": ["stage-3-skill-3.1"],
            "reviewers": ["ID"],
            "selects": [
                {"from": "apply_it_option_bank", "to": "apply_it_selected", "min": 1, "max": None}
            ],
        },
        {
            "kind": "stage",
            "stage_id": 3,
            "skill_id": "3.2",
            "depends_on": ["apply_it_selection"],
        },
        {
            "kind": "checkpoint",
            "step_id": "apply_it_cleanup_review",
            "label": "APPLY IT CLEANUP REVIEW",
            "depends_on": ["stage-3-skill-3.2"],
            "reviewers": ["ID"],
        },
        {
            "kind": "stage",
            "stage_id": 4,
            "skill_id": "4",
            "depends_on": ["apply_it_cleanup_review"],
            "phases": ["2", "3"],
        },
        {
            "kind": "checkpoint",
            "step_id": "assessment_selection",
            "label": "ASSESSMENT SELECTION",
            "depends_on": ["stage-4-skill-4"],
            "phases": ["2", "3"],
            "reviewers": ["ID"],
            "selects": [
                {"from": "lesson_quiz_bank", "to": "lesson_quiz_selected", "min": 1, "max": None}
            ],
        },
        {
            "kind": "quality_check",
            "step_id": "quality_check_2",
            "label": "QUALITY CHECK 2",
            "depends_on": ["assessment_selection"],
            "phases": ["2", "3"],
        },
        {
            "kind": "checkpoint",
            "step_id": "final_lesson_approval",
            "label": "FINAL LESSON APPROVAL",
            "depends_on": ["quality_check_2"],
            "reviewers": ["SME"],
            "allows_reopen_script": True,
        },
        # Track B: Video Track (branches in parallel from stage-3-skill-3.1)
        {
            "kind": "checkpoint",
            "step_id": "script_review",
            "label": "SCRIPT REVIEW",
            "depends_on": ["stage-3-skill-3.1"],
            "reviewers": ["SME"],
        },
        {
            "kind": "checkpoint",
            "step_id": "technical_script_edit",
            "label": "TECHNICAL SCRIPT EDIT",
            "depends_on": ["script_review"],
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
        # Join at Stage 5
        {
            "kind": "stage",
            "stage_id": 5,
            "skill_id": "5",
            "depends_on": ["final_lesson_approval", "video_handoff"],
        },
        {
            "kind": "checkpoint",
            "step_id": "final_course_review",
            "label": "FINAL COURSE REVIEW",
            "depends_on": ["stage-5-skill-5"],
            "reviewers": ["ID"],
        },
        {
            "kind": "quality_check",
            "step_id": "quality_check_all",
            "label": "QUALITY CHECK ALL",
            "depends_on": ["final_course_review"],
        },
        {"kind": "stage", "step_id": "emit", "depends_on": ["quality_check_all"]},
    ]


def _dag_steps() -> list[dict[str, Any]]:
    return [
        {
            "stage_id": 1,
            "skill_id": "1",
            "label": "Research script",
            "review_node": "gospel_principle_selection",
            "spec_docs": ["id-guide.md"],
            "input_contract": [],
            "output_contract": [
                {"name": "learn_it_script", "type": "script", "durable": True},
                {"name": "gospel_bridge_options", "type": "json"},
            ],
            "gates": ["structural_sentinels"],
        },
        {
            "stage_id": 1,
            "skill_id": "1.2",
            "label": "Reason & Relate",
            "review_node": "lesson_plan_review",
            "spec_docs": ["id-guide.md"],
            "input_contract": [
                {"name": "learn_it_script", "type": "script"},
                {"name": "gospel_bridge_selected", "type": "json"},
            ],
            "output_contract": [{"name": "reason_and_relate", "type": "lesson", "durable": True}],
            "gates": ["structural_sentinels"],
        },
        {
            "stage_id": 2,
            "skill_id": "2",
            "label": "Production",
            "quality_check": True,
            "review_node": "script_review",
            "spec_docs": ["id-guide.md"],
            "input_contract": [{"name": "learn_it_script", "type": "script"}],
            "output_contract": [
                {"name": "props_page", "type": "text"},
                {"name": "scripts_page", "type": "script", "durable": True},
            ],
            "gates": ["structural_sentinels"],
        },
        {
            "stage_id": 3,
            "skill_id": "3.1",
            "label": "Apply It options",
            "review_node": "apply_it_selection",
            "spec_docs": ["id-guide.md"],
            "input_contract": [{"name": "scripts_page", "type": "script"}],
            "output_contract": [{"name": "apply_it_option_bank", "type": "json"}],
            "gates": ["structural_sentinels"],
        },
        {
            "stage_id": 3,
            "skill_id": "3.2",
            "label": "Apply It cleanup",
            "review_node": "apply_it_cleanup_review",
            "spec_docs": ["id-guide.md"],
            "input_contract": [{"name": "apply_it_selected", "type": "json"}],
            "output_contract": [
                {"name": "research_modules_final", "type": "lesson", "durable": True}
            ],
            "gates": ["structural_sentinels"],
        },
        {
            "stage_id": 4,
            "skill_id": "4",
            "label": "Lesson quiz",
            "quality_check": True,
            "review_node": "assessment_selection",
            "spec_docs": ["id-guide.md"],
            "input_contract": [{"name": "research_modules_final", "type": "lesson"}],
            "output_contract": [{"name": "lesson_quiz_bank", "type": "json"}],
            "gates": ["structural_sentinels"],
        },
        {
            "stage_id": 5,
            "skill_id": "5",
            "label": "Lesson assembly",
            "review_node": "final_course_review",
            "spec_docs": ["id-guide.md"],
            "input_contract": [
                {"name": "scripts_page", "type": "script"},
                {"name": "reason_and_relate", "type": "lesson"},
                {"name": "research_modules_final", "type": "lesson"},
                {
                    "name": "lesson_quiz_selected",
                    "type": "json",
                    "optional_in_phases": ["1"],
                },
                {"name": "video_links", "type": "json"},
            ],
            "output_contract": [{"name": "lms_lesson_page", "type": "lesson", "durable": True}],
            "gates": ["structural_sentinels"],
        },
        {
            "step_id": "emit",
            "label": "Emit",
            "spec_docs": ["id-guide.md"],
            "input_contract": [{"name": "lms_lesson_page", "type": "lesson"}],
            "output_contract": [{"name": "emit_receipt", "type": "json"}],
            "gates": ["structural_sentinels"],
        },
    ]


def _dag_quality_checks() -> dict[str, QualityCheckDefinition]:
    src = {"file": "specs/id-guide.md", "quote": "Course Map"}
    return {
        "quality_check_1": QualityCheckDefinition.from_dict(
            {
                "version": 1,
                "id": "quality_check_1",
                "label": "QUALITY CHECK 1",
                "judges": {"step_id": "stage-2-skill-2", "blocks": ["scripts_page"]},
                "retry_cap": 1,
                "criteria": [{"id": "QC1-1", "title": "Scripts", "rule": "Valid.", "source": src}],
            }
        ),
        "quality_check_2": QualityCheckDefinition.from_dict(
            {
                "version": 1,
                "id": "quality_check_2",
                "label": "QUALITY CHECK 2",
                "judges": {"step_id": "stage-4-skill-4", "blocks": ["lesson_quiz_selected"]},
                "retry_cap": 1,
                "criteria": [{"id": "QC2-1", "title": "Quiz", "rule": "Valid.", "source": src}],
            }
        ),
        "quality_check_all": QualityCheckDefinition.from_dict(
            {
                "version": 1,
                "id": "quality_check_all",
                "label": "QUALITY CHECK ALL",
                "judges": {
                    "scope": "lesson",
                    "blocks": [
                        "scripts_page",
                        "research_modules_final",
                        "lesson_quiz_selected",
                        "lms_lesson_page",
                    ],
                    "optional_blocks_in_phases": {"1": ["lesson_quiz_selected"]},
                },
                "retry_cap": 0,
                "criteria": [
                    {
                        "id": "QCA-1",
                        "title": "Whole lesson",
                        "rule": "Coherent.",
                        "owner": "prep_lms",
                        "source": src,
                    }
                ],
            }
        ),
    }


def _dag_registry() -> StepRegistry:
    pipeline = Pipeline.from_list(_dag_sequence(), emit_stage="emit")
    reg = StepRegistry(
        steps=[StepDefinition.from_dict(s) for s in _dag_steps()],
        pipeline=pipeline,
        defect_owners={
            "script": "stage-1-skill-1",
            "reason_relate": "stage-1-skill-1.2",
            "production": "stage-2-skill-2",
            "apply_it_options": "stage-3-skill-3.1",
            "apply_it_cleanup": "stage-3-skill-3.2",
            "assessment": "stage-4-skill-4",
            "prep_lms": "stage-5-skill-5",
        },
        quality_checks=_dag_quality_checks(),
    )
    reg.validate()
    return reg


class StubDagGenerator:
    """Deterministic generator counting model calls by step_id."""

    name = "stub-dag"

    def __init__(self) -> None:
        self.calls: list[GenerationRequest] = []

    def run(self, request: GenerationRequest, tools: HarnessTools) -> GenerationResult:
        self.calls.append(request)
        for path in tools.spec_chain:
            tools.read_spec(path)
        if request.purpose == "quality_check":
            reply = "\n".join(f'{r["id"]}: PASS: "verified"' for r in request.rules)
            return GenerationResult(
                text=reply,
                provider_id="mock",
                mocked=True,
                request_fingerprint="fp-qc",
            )

        blocks: list[SentinelBlock] = []
        for spec in request.expected_sentinels:
            if spec.type == "json" and spec.name.endswith(("_options", "_bank")):
                payload = json.dumps(
                    {"version": 1, "options": [{"id": "OPT-1", "text": f"{spec.name} choice 1"}]}
                )
            elif spec.type == "json":
                payload = json.dumps({"ok": True, "step": request.step_id})
            elif spec.name == "scripts_page":
                payload = (
                    "### VIDEO #1\nSegment 1 line.\n\n"
                    "### VIDEO #2\nSegment 2 line.\n\n"
                    "### VIDEO #3\nSegment 3 line."
                )
            else:
                scripts_in = request.inputs.get("scripts_page")
                marker = f" [from:{scripts_in.payload}]" if scripts_in else ""
                payload = f"{spec.name} content from {request.step_id}{marker}"
            blocks.append(
                SentinelBlock(
                    name=spec.name,
                    type=spec.type,
                    payload=payload,
                    durable_block_id=f"blk-{request.step_id}-{spec.name}" if spec.durable else None,
                )
            )
        return GenerationResult(
            text=render_sentinel_blocks(blocks),
            provider_id="mock",
            mocked=True,
            request_fingerprint=f"fp-{request.step_id}-{len(self.calls)}",
        )


def _job(phase: str = "2") -> JobFile:
    return JobFile.from_dict(
        {
            "schema_version": 1,
            "lesson": {
                "unit": "unit-01",
                "lesson_id": f"u01-l01-p{phase}",
                "phase": phase,
                "lesson_type": "standard",
                "title": "Photosynthesis",
                "subject": "SCI",
                "lesson_number": 1,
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


def _build_engine(
    tmp_path: Path,
    *,
    approvals: Any = None,
    generator: StubDagGenerator | None = None,
    registry: StepRegistry | None = None,
) -> tuple[Engine, StubDagGenerator]:
    from lesson_engine.emitters import build_emitter
    from lesson_engine.specs import SpecLoader, parse_spec_source

    reg = registry or _dag_registry()
    gen = generator or StubDagGenerator()
    runs_root = tmp_path / "runs"
    ledger_path = tmp_path / "ledger.sqlite3"
    config = load_config({"runs_root": str(runs_root), "ledger_path": str(ledger_path)})
    spec_source = parse_spec_source(f"local:{SPECS_PATH.as_posix()}")
    engine = Engine(
        registry=reg,
        agent=gen,
        spec_loader=SpecLoader(spec_source),
        emitter=build_emitter("notion", config, dry_run=True),
        config=config,
        approvals=approvals if approvals is not None else AutoApproveProvider(),
        intake=AutoDeliveryProvider(),
        ledger_path=ledger_path,
        runs_root=runs_root,
    )
    return engine, gen


# =========================================================================
# Registry roles, PipelineStep fields & DAG topology
# =========================================================================


def test_valid_roles_exact_2027_28_roles():
    assert set(VALID_ROLES) == {"ID", "SME", "Editor", "Video Editor", "LMS"}


def test_linear_pipeline_defaults_preserve_implicit_sequential_dependencies():
    pipeline = Pipeline.from_list(
        [
            {"kind": "stage", "stage_id": 1, "skill_id": "1"},
            {"kind": "checkpoint", "step_id": "script_review", "reviewers": ["ID"]},
            {"kind": "stage", "step_id": "emit"},
        ],
        emit_stage="emit",
    )
    assert pipeline.predecessors_of("stage-1-skill-1") == ()
    assert pipeline.predecessors_of("script_review") == ("stage-1-skill-1",)
    assert pipeline.predecessors_of("emit") == ("script_review",)
    assert pipeline.ancestors_of("emit") == ("stage-1-skill-1", "script_review")
    assert pipeline.descendants_of("stage-1-skill-1") == ("script_review", "emit")
    assert [s.step_id for s in pipeline.ready_steps({})] == ["stage-1-skill-1"]
    assert [s.step_id for s in pipeline.ready_steps({"stage-1-skill-1": STATUS_PASSED})] == [
        "script_review"
    ]


def test_dag_ancestry_isolates_parallel_tracks_and_joins_at_stage_5():
    reg = _dag_registry()
    pipeline = reg.pipeline

    assert pipeline.predecessors_of("apply_it_selection") == ("stage-3-skill-3.1",)
    assert pipeline.predecessors_of("script_review") == ("stage-3-skill-3.1",)
    assert pipeline.predecessors_of("stage-5-skill-5") == (
        "final_lesson_approval",
        "video_handoff",
    )

    # Track B does NOT see Track A stages as predecessors/ancestors, even though Track A
    # sits earlier in sequence JSON.
    assert "stage-3-skill-3.2" not in pipeline.ancestors_of("video_handoff")
    assert "stage-4-skill-4" not in pipeline.stages_before("video_handoff")
    assert pipeline.stage_before("video_production") == "stage-3-skill-3.1"

    # Track A does NOT see Track B external deliveries before join.
    assert pipeline.deliveries_before("final_lesson_approval") == ()
    assert pipeline.deliveries_before("video_handoff") == ("video_production",)
    assert pipeline.deliveries_before("final_course_review") == ("video_production",)

    # Join sees every stage across both tracks.
    assert set(pipeline.stages_before("stage-5-skill-5")) == {
        "stage-1-skill-1",
        "stage-1-skill-1.2",
        "stage-2-skill-2",
        "stage-3-skill-3.1",
        "stage-3-skill-3.2",
        "stage-4-skill-4",
    }
    assert "stage-5-skill-5" in pipeline.stages_after("video_production")
    assert "stage-5-skill-5" in pipeline.descendants_of("apply_it_selection")


def test_pipeline_step_dag_and_checkpoint_fields_round_trip_in_to_dict():
    step = PipelineStep.from_dict(
        {
            "kind": "checkpoint",
            "step_id": "final_lesson_approval",
            "label": "FINAL LESSON APPROVAL",
            "depends_on": ["quality_check_2"],
            "phases": ["2", "3"],
            "reviewers": ["ID", "SME"],
            "signoff_order": ["ID", "SME"],
            "allows_reopen_script": True,
            "editable_blocks": ["scripts_page"],
        }
    )
    dumped = step.to_dict()
    reloaded = PipelineStep.from_dict(dumped)
    assert reloaded == step
    assert dumped["depends_on"] == ["quality_check_2"]
    assert dumped["phases"] == ["2", "3"]
    assert dumped["signoff_order"] == ["ID", "SME"]
    assert dumped["allows_reopen_script"] is True
    assert dumped["editable_blocks"] == ["scripts_page"]


@pytest.mark.parametrize(
    ("sequence", "match"),
    [
        (
            [{"kind": "stage", "step_id": "a", "depends_on": ["ghost"]}],
            "depends_on unknown step",
        ),
        (
            [{"kind": "stage", "step_id": "a", "depends_on": ["a"]}],
            "cycle",
        ),
        (
            [
                {"kind": "stage", "step_id": "a", "depends_on": ["b"]},
                {"kind": "stage", "step_id": "b", "depends_on": ["a"]},
            ],
            "cycle",
        ),
        (
            [{"kind": "checkpoint", "step_id": "cp", "reviewers": ["Director"]}],
            "unknown reviewer role",
        ),
        (
            [
                {
                    "kind": "checkpoint",
                    "step_id": "cp",
                    "reviewers": ["ID"],
                    "signoff_order": ["ID", "SME"],
                }
            ],
            "signoff_order",
        ),
        (
            [
                {
                    "kind": "checkpoint",
                    "step_id": "cp",
                    "reviewers": ["ID", "Sheryl"],
                    "signoff_order": ["ID", "Sheryl"],
                }
            ],
            "unknown reviewer role",
        ),
        (
            [
                {
                    "kind": "checkpoint",
                    "step_id": "cp",
                    "reviewers": ["ID", "SME"],
                    "signoff_order": ["ID", "ID"],
                }
            ],
            "signoff_order",
        ),
        (
            [{"kind": "stage", "step_id": "emit", "signoff_order": ["ID"]}],
            "only a checkpoint",
        ),
        (
            [{"kind": "stage", "step_id": "emit", "allows_reopen_script": True}],
            "only a checkpoint",
        ),
        (
            [{"kind": "checkpoint", "step_id": "cp", "allows_reopen_script": "yes"}],
            "allows_reopen_script",
        ),
        (
            [{"kind": "stage", "step_id": "emit", "editable_blocks": ["scripts_page"]}],
            "only a checkpoint",
        ),
    ],
)
def test_pipeline_and_registry_refuse_invalid_dag_roles_and_checkpoint_options(sequence, match):
    with pytest.raises(RegistryError, match=match):
        Pipeline.from_list(sequence)


# =========================================================================
# Phase-1 optionality across SentinelSpec, StageEntryGate, QualityChecks
# =========================================================================


def test_sentinel_spec_optional_in_phases_allows_absence_only_in_listed_phases():
    contract = SentinelContract.from_list(
        [
            {"name": "scripts_page", "type": "script"},
            {"name": "lesson_quiz_selected", "type": "json", "optional_in_phases": ["1"]},
        ]
    )
    blocks = {"scripts_page": SentinelBlock(name="scripts_page", type="script", payload="hello")}
    assert contract.check(blocks, phase="1") == []
    assert set(contract.extract(blocks, phase="1")) == {"scripts_page"}

    violations = contract.check(blocks, phase="2")
    assert [v.code for v in violations] == ["missing_sentinel"]
    with pytest.raises(SentinelContractError):
        contract.extract(blocks, phase="2")

    with pytest.raises(SentinelError, match="optional_in_phases"):
        SentinelSpec.from_dict({"name": "x", "optional_in_phases": "1"})


def test_input_contract_gate_respects_optional_in_phases():
    step = StepDefinition.from_dict(
        {
            "stage_id": 5,
            "skill_id": "5",
            "review_node": "final_course_review",
            "input_contract": [
                {"name": "scripts_page", "type": "script"},
                {"name": "lesson_quiz_selected", "type": "json", "optional_in_phases": ["1"]},
            ],
        }
    )
    blocks = {"scripts_page": SentinelBlock(name="scripts_page", type="script", payload="hello")}
    p1_ctx = GateContext(
        step_id=step.step_id,
        step=step,
        job=_job(phase="1"),
        raw_output="",
        blocks={},
        prior_stages={"prior": blocks},
    )
    p2_ctx = GateContext(
        step_id=step.step_id,
        step=step,
        job=_job(phase="2"),
        raw_output="",
        blocks={},
        prior_stages={"prior": blocks},
    )
    assert InputContractGate().evaluate(p1_ctx).passed
    p2_verdict = InputContractGate().evaluate(p2_ctx)
    assert not p2_verdict.passed
    assert [f.code for f in p2_verdict.errors] == ["missing_sentinel"]


def test_stage_entry_gate_skips_optional_in_phases_block_in_phase_1(tmp_path: Path):
    import yaml

    cfg_dir = tmp_path / "gate_config"
    cfg_dir.mkdir()
    (cfg_dir / "stage_entry.yaml").write_text(
        yaml.safe_dump(
            {
                "version": 1,
                "entry_tables": [
                    {
                        "source": {
                            "file": "specs/id-guide.md",
                            "quote": "Step 5",
                        },
                        "step_id": "stage-5-skill-5",
                        "blocks": [
                            {"name": "scripts_page", "owner": "stage-2-skill-2"},
                            {
                                "name": "lesson_quiz_selected",
                                "owner": "assessment_selection",
                                "options_non_empty": True,
                                "optional_in_phases": ["1"],
                            },
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    step = StepDefinition.from_dict(
        {
            "stage_id": 5,
            "skill_id": "5",
            "review_node": "final_course_review",
            "input_contract": [
                {"name": "scripts_page", "type": "script"},
                {"name": "lesson_quiz_selected", "type": "json", "optional_in_phases": ["1"]},
            ],
        }
    )
    stamp = ApprovalStamp(
        approved_at="2026-12-18T00:00:00Z", approved_by="id", checkpoint="script_review"
    )
    available = {
        "scripts_page": SentinelBlock(
            name="scripts_page", type="script", payload="hello", approval=stamp
        )
    }
    gate = StageEntryGate(config=GateConfig(cfg_dir))

    p1_verdict = gate.evaluate(
        GateContext(
            step_id="stage-5-skill-5",
            step=step,
            job=_job(phase="1"),
            raw_output="",
            blocks={},
            prior_stages={"prior": available},
        )
    )
    assert p1_verdict.passed

    p2_verdict = gate.evaluate(
        GateContext(
            step_id="stage-5-skill-5",
            step=step,
            job=_job(phase="2"),
            raw_output="",
            blocks={},
            prior_stages={"prior": available},
        )
    )
    assert not p2_verdict.passed
    assert [f.code for f in p2_verdict.errors] == ["entry_input_missing"]

    # Malformed optional_in_phases in stage_entry.yaml raises GateConfigError.
    (cfg_dir / "stage_entry.yaml").write_text(
        yaml.safe_dump(
            {
                "version": 1,
                "entry_tables": [
                    {
                        "source": {"file": "specs/id-guide.md", "quote": "Step 5"},
                        "step_id": "stage-5-skill-5",
                        "blocks": [
                            {
                                "name": "lesson_quiz_selected",
                                "owner": "assessment_selection",
                                "optional_in_phases": "1",
                            }
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(GateConfigError, match="optional_in_phases"):
        StageEntryGate(config=GateConfig(cfg_dir)).evaluate(
            GateContext(
                step_id="stage-5-skill-5",
                step=step,
                job=_job(phase="1"),
                raw_output="",
                blocks={},
                prior_stages={"prior": available},
            )
        )


def test_quality_check_definition_optional_blocks_in_phases_validation_and_policy():
    qca = _dag_quality_checks()["quality_check_all"]
    assert qca.optional_blocks_in_phases == {"1": ("lesson_quiz_selected",)}
    assert "lesson_quiz_selected" not in qca.required_blocks_for_phase("1")
    assert "lesson_quiz_selected" in qca.required_blocks_for_phase("2")
    assert qca.to_dict()["judges"]["optional_blocks_in_phases"] == {"1": ["lesson_quiz_selected"]}

    # Also support top-level optional_blocks_in_phases, while rejecting duplicates/bad shapes.
    top_level = QualityCheckDefinition.from_dict(
        {
            "version": 1,
            "id": "quality_check_all",
            "judges": {"scope": "lesson", "blocks": ["lms_lesson_page", "lesson_quiz_selected"]},
            "optional_blocks_in_phases": {"1": ["lesson_quiz_selected"]},
            "retry_cap": 0,
            "criteria": [
                {
                    "id": "C1",
                    "title": "T",
                    "rule": "R",
                    "owner": "prep_lms",
                    "source": {"file": "specs/id-guide.md", "quote": "q"},
                }
            ],
        }
    )
    assert top_level.optional_blocks_in_phases == {"1": ("lesson_quiz_selected",)}

    for bad_opt in (
        "not-a-dict",
        {"": ["lesson_quiz_selected"]},
        {"1": "lesson_quiz_selected"},
        {"1": []},
        {"1": ["unknown_block"]},
        {"1": ["lesson_quiz_selected", "lesson_quiz_selected"]},
    ):
        with pytest.raises(RegistryError):
            QualityCheckDefinition.from_dict(
                {
                    "version": 1,
                    "id": "quality_check_all",
                    "judges": {
                        "scope": "lesson",
                        "blocks": ["lms_lesson_page", "lesson_quiz_selected"],
                        "optional_blocks_in_phases": bad_opt,
                    },
                    "retry_cap": 0,
                    "criteria": [
                        {
                            "id": "C1",
                            "title": "T",
                            "rule": "R",
                            "owner": "prep_lms",
                            "source": {"file": "specs/id-guide.md", "quote": "q"},
                        }
                    ],
                }
            )

    with pytest.raises(RegistryError, match="optional_blocks_in_phases"):
        QualityCheckDefinition.from_dict(
            {
                "version": 1,
                "id": "quality_check_all",
                "judges": {
                    "scope": "lesson",
                    "blocks": ["lms_lesson_page", "lesson_quiz_selected"],
                    "optional_blocks_in_phases": {"1": ["lesson_quiz_selected"]},
                },
                "optional_blocks_in_phases": {"1": ["lesson_quiz_selected"]},
                "retry_cap": 0,
                "criteria": [
                    {
                        "id": "C1",
                        "title": "T",
                        "rule": "R",
                        "owner": "prep_lms",
                        "source": {"file": "specs/id-guide.md", "quote": "q"},
                    }
                ],
            }
        )

    policy = QualityCheckPolicy({"prep_lms": "stage-5-skill-5"})
    blocks_no_quiz = {
        name: SentinelBlock(name=name, type="text", payload="ok")
        for name in ("scripts_page", "research_modules_final", "lms_lesson_page")
    }
    assert isinstance(policy.before_judging(qca, blocks_no_quiz, {}, phase="1"), Judge)
    assert isinstance(policy.before_judging(qca, blocks_no_quiz, {}, phase="2"), CannotJudge)


# =========================================================================
# End-to-end DAG execution: branching, out-of-order tracks, Phase 1, reopen
# =========================================================================


def _write_approval(run_dir: Path, checkpoint: str, payload: dict[str, Any]) -> None:
    folder = run_dir / "approvals"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{checkpoint}.json").write_text(json.dumps(payload), encoding="utf-8")


def test_dag_concurrent_halt_reports_all_awaiting_checkpoints_and_completes_out_of_order(
    tmp_path: Path,
):
    engine, _ = _build_engine(
        tmp_path, approvals=lambda store: FileApprovalProvider(store.path)
    )
    job = _job(phase="2")

    # 1. Start -> halts at gospel_principle_selection
    res = engine.start(job)
    assert res.status == STATUS_HALTED
    assert res.halted_at == "gospel_principle_selection"
    assert res.awaiting_checkpoints == ("gospel_principle_selection",)

    # 2. Approve gospel_principle_selection -> halts at lesson_plan_review (co-sign)
    _write_approval(
        res.run_dir,
        "gospel_principle_selection",
        {
            "decision": APPROVE,
            "actor": "id1",
            "role": "ID",
            "selections": {"gospel_bridge_selected": ["OPT-1"]},
        },
    )
    res = engine.resume(res.run_id)
    assert res.halted_at == "lesson_plan_review"
    assert res.awaiting_checkpoints == ("lesson_plan_review",)

    # 3. Co-sign lesson_plan_review -> Stage 2 -> QC1 -> Stage 3.1 -> FORK!
    # Both Track A (apply_it_selection) and Track B (script_review) halt concurrently!
    _write_approval(
        res.run_dir,
        "lesson_plan_review",
        {
            "decision": APPROVE,
            "actor": "sme1",
            "role": "SME",
            "co_signoffs": [
                {"role": "ID", "actor": "id1", "at": "2026-12-18T10:00:00Z"},
                {"role": "SME", "actor": "sme1", "at": "2026-12-18T10:05:00Z"},
            ],
        },
    )
    res = engine.resume(res.run_id)
    assert res.status == STATUS_HALTED
    assert res.awaiting_checkpoints == ("apply_it_selection", "script_review")
    assert res.halted_at == "apply_it_selection"

    # 4. Complete ALL of Track B OUT OF ORDER while Track A stays waiting at apply_it_selection!
    _write_approval(res.run_dir, "script_review", {"decision": APPROVE, "actor": "sme1", "role": "SME"})
    res = engine.resume(res.run_id)
    assert res.awaiting_checkpoints == ("apply_it_selection", "technical_script_edit")

    _write_approval(
        res.run_dir,
        "technical_script_edit",
        {
            "decision": APPROVE,
            "actor": "ed1",
            "role": "Editor",
            "edits": {"scripts_page": "Edited prompter script line 1\n"},
        },
    )
    res = engine.resume(res.run_id)
    # video_production auto-delivers via AutoDeliveryProvider -> halts at video_handoff alongside apply_it_selection
    assert res.awaiting_checkpoints == ("apply_it_selection", "video_handoff")

    _write_approval(
        res.run_dir,
        "video_handoff",
        {"decision": APPROVE, "actor": "vid1", "role": "Video Editor"},
    )
    res = engine.resume(res.run_id)
    # Track B is 100% done! Stage 5 still waits for Track A!
    assert res.status == STATUS_HALTED
    assert res.awaiting_checkpoints == ("apply_it_selection",)
    assert res.halted_at == "apply_it_selection"
    store = RunStore.open(tmp_path / "runs", res.run_id)
    assert store.record.stage("video_handoff").status == STATUS_PASSED
    assert "stage-5-skill-5" not in store.record.stages

    # 5. Now advance Track A to join with already-completed Track B!
    _write_approval(
        res.run_dir,
        "apply_it_selection",
        {
            "decision": APPROVE,
            "actor": "id1",
            "role": "ID",
            "selections": {"apply_it_selected": ["OPT-1"]},
        },
    )
    res = engine.resume(res.run_id)
    assert res.awaiting_checkpoints == ("apply_it_cleanup_review",)

    _write_approval(
        res.run_dir, "apply_it_cleanup_review", {"decision": APPROVE, "actor": "id1", "role": "ID"}
    )
    res = engine.resume(res.run_id)
    assert res.awaiting_checkpoints == ("assessment_selection",)

    _write_approval(
        res.run_dir,
        "assessment_selection",
        {
            "decision": APPROVE,
            "actor": "id1",
            "role": "ID",
            "selections": {"lesson_quiz_selected": ["OPT-1"]},
        },
    )
    res = engine.resume(res.run_id)
    assert res.awaiting_checkpoints == ("final_lesson_approval",)

    _write_approval(
        res.run_dir,
        "final_lesson_approval",
        {"decision": APPROVE, "actor": "sme1", "role": "SME"},
    )
    res = engine.resume(res.run_id)
    # Both tracks joined -> stage-5-skill-5 ran -> halted at final_course_review!
    assert res.awaiting_checkpoints == ("final_course_review",)

    _write_approval(
        res.run_dir, "final_course_review", {"decision": APPROVE, "actor": "id1", "role": "ID"}
    )
    res = engine.resume(res.run_id)
    assert res.status == STATUS_COMPLETE


def test_phase_1_run_marks_quiz_lane_skipped_with_zero_model_calls_and_completes(tmp_path: Path):
    engine, gen = _build_engine(tmp_path, approvals=AutoApproveProvider())
    result = engine.start(_job(phase="1"))

    assert result.status == STATUS_COMPLETE, result.message
    store = RunStore.open(tmp_path / "runs", result.run_id)

    for skipped_id in ("stage-4-skill-4", "assessment_selection", "quality_check_2"):
        assert store.record.stage(skipped_id).status == STATUS_SKIPPED
        assert store.record.stage(skipped_id).attempts == 0

    called_steps = [req.step_id for req in gen.calls]
    assert "stage-4-skill-4" not in called_steps
    assert "quality_check_2" not in called_steps
    assert "stage-5-skill-5" in called_steps
    assert "quality_check_all" in called_steps


def test_checkpoint_policy_after_script_reopen_resets_video_track_and_records_feedback():
    pipeline = _dag_registry().pipeline
    record = RunRecord(run_id="r-reopen", created_at="2026-12-18T00:00:00Z")
    for slug in (
        "stage-3-skill-3.2",
        "final_lesson_approval",
        "script_review",
        "technical_script_edit",
        "video_production",
        "video_handoff",
    ):
        record.stages[slug] = StageState(step_id=slug, status=STATUS_PASSED, attempts=1)

    policy = CheckpointPolicy()
    reopened = policy.after_script_reopen(
        pipeline,
        record,
        checkpoint="final_lesson_approval",
        notes="Segment 2 date needs correction",
        actor="sme-jones",
        role="SME",
    )
    assert isinstance(reopened, ScriptReopened)
    assert reopened.reset_steps == ("technical_script_edit", "video_production", "video_handoff")
    for slug in ("technical_script_edit", "video_production", "video_handoff"):
        assert record.stage(slug).status == STATUS_PENDING
        assert record.stage(slug).review_feedback[0]["notes"] == "Segment 2 date needs correction"
        assert record.stage(slug).review_feedback[0]["reopen_script"] is True

    # Track A and upstream script_review remain passed!
    assert record.stage("stage-3-skill-3.2").status == STATUS_PASSED
    assert record.stage("final_lesson_approval").status == STATUS_PASSED
    assert record.stage("script_review").status == STATUS_PASSED


def test_step_6_reopen_script_resets_track_b_without_rerunning_track_a(tmp_path: Path):
    script = {
        "gospel_principle_selection": [
            ApprovalDecision(
                decision=APPROVE,
                actor="id1",
                role="ID",
                selections={"gospel_bridge_selected": ["OPT-1"]},
            )
        ],
        "lesson_plan_review": [
            ApprovalDecision(
                decision=APPROVE,
                actor="sme1",
                role="SME",
                co_signoffs=(
                    {"role": "ID", "actor": "id1", "at": "2026-12-18T10:00:00Z"},
                    {"role": "SME", "actor": "sme1", "at": "2026-12-18T10:05:00Z"},
                ),
            )
        ],
        # Track B finishes its first pass completely while Track A halts at final_lesson_approval!
        "script_review": [ApprovalDecision(decision=APPROVE, actor="sme1", role="SME")],
        "technical_script_edit": [
            ApprovalDecision(
                decision=APPROVE,
                actor="ed1",
                role="Editor",
                edits={"scripts_page": "v1 script before reopen"},
            ),
        ],
        "video_handoff": [
            ApprovalDecision(decision=APPROVE, actor="vid1", role="Video Editor"),
        ],
        # Track A runs up to Step 6 final_lesson_approval and halts first so Track B finishes pass 1!
        "apply_it_selection": [
            ApprovalDecision(
                decision=APPROVE,
                actor="id1",
                role="ID",
                selections={"apply_it_selected": ["OPT-1"]},
            )
        ],
        "apply_it_cleanup_review": [ApprovalDecision(decision=APPROVE, actor="id1", role="ID")],
        "assessment_selection": [
            ApprovalDecision(
                decision=APPROVE,
                actor="id1",
                role="ID",
                selections={"lesson_quiz_selected": ["OPT-1"]},
            )
        ],
        "final_lesson_approval": [],
        "final_course_review": [ApprovalDecision(decision=APPROVE, actor="id1", role="ID")],
    }
    provider = ScriptedApprovalProvider(script)
    engine, gen = _build_engine(tmp_path, approvals=provider)

    # Pass 1: Track B completes all the way through video_handoff; Track A halts at Step 6!
    before_reopen = engine.start(_job(phase="2"))
    assert before_reopen.status == STATUS_HALTED
    assert before_reopen.awaiting_checkpoints == ("final_lesson_approval",)
    pre_store = RunStore.open(tmp_path / "runs", before_reopen.run_id)
    assert pre_store.record.stage("technical_script_edit").status == STATUS_PASSED
    assert pre_store.record.stage("video_production").status == STATUS_PASSED
    assert pre_store.record.stage("video_handoff").status == STATUS_PASSED

    # Pass 2: SME approves Step 6 WITH reopen_script=True -> resets Track B;
    # Editor applies v2 script edit; video_production re-delivers; halts at second video_handoff!
    provider.script["final_lesson_approval"] = [
        ApprovalDecision(
            decision=APPROVE,
            actor="sme1",
            role="SME",
            reopen_script=True,
            notes="Fix factual date in segment 2 script",
        )
    ]
    provider.script["technical_script_edit"] = [
        ApprovalDecision(
            decision=APPROVE,
            actor="ed1",
            role="Editor",
            edits={"scripts_page": "v2 script fixed after SME reopen"},
        )
    ]
    halted = engine.resume(before_reopen.run_id)
    assert halted.status == STATUS_HALTED
    assert halted.awaiting_checkpoints == ("video_handoff",)
    assert halted.halted_at == "video_handoff"

    store = RunStore.open(tmp_path / "runs", halted.run_id)
    assert store.record.stage("final_lesson_approval").status == STATUS_PASSED
    assert store.record.stage("technical_script_edit").status == STATUS_PASSED
    assert store.record.stage("video_production").status == STATUS_PASSED
    assert store.record.stage("video_handoff").status == STATUS_PENDING
    assert (
        store.record.stage("video_handoff").review_feedback[0]["notes"]
        == "Fix factual date in segment 2 script"
    )

    # Supply second video_handoff approval -> Stage 5 joins with v2 script and finishes!
    provider.script["video_handoff"] = [
        ApprovalDecision(decision=APPROVE, actor="vid1", role="Video Editor")
    ]
    completed = engine.resume(halted.run_id)
    assert completed.status == STATUS_COMPLETE, completed.message

    # Track A stages ran strictly ONCE (not reset by reopen_script)!
    stage_calls = [req.step_id for req in gen.calls if req.purpose == "stage"]
    assert stage_calls.count("stage-3-skill-3.2") == 1
    assert stage_calls.count("stage-4-skill-4") == 1
    assert stage_calls.count("stage-5-skill-5") == 1

    # Stage 5 received the post-reopen v2 scripts_page!
    final_store = RunStore.open(tmp_path / "runs", completed.run_id)
    lms_page = final_store.read_sentinels("stage-5-skill-5")["lms_lesson_page"].payload
    assert "v2 script fixed after SME reopen" in lms_page


def test_branch_send_back_on_track_a_does_not_reset_track_b(tmp_path: Path):
    script = {
        "gospel_principle_selection": [
            ApprovalDecision(
                decision=APPROVE,
                actor="id1",
                role="ID",
                selections={"gospel_bridge_selected": ["OPT-1"]},
            )
        ],
        "lesson_plan_review": [
            ApprovalDecision(
                decision=APPROVE,
                actor="sme1",
                role="SME",
                co_signoffs=(
                    {"role": "ID", "actor": "id1", "at": "2026-12-18T10:00:00Z"},
                    {"role": "SME", "actor": "sme1", "at": "2026-12-18T10:05:00Z"},
                ),
            )
        ],
        "apply_it_selection": [
            ApprovalDecision(
                decision=APPROVE,
                actor="id1",
                role="ID",
                selections={"apply_it_selected": ["OPT-1"]},
            )
        ],
        "apply_it_cleanup_review": [
            ApprovalDecision(
                decision=SEND_BACK,
                actor="id1",
                role="ID",
                defect="apply_it_cleanup",
                notes="Tighten student instructions",
            ),
            ApprovalDecision(decision=APPROVE, actor="id1", role="ID"),
        ],
        "script_review": [ApprovalDecision(decision=APPROVE, actor="sme1", role="SME")],
        "technical_script_edit": [
            ApprovalDecision(decision=APPROVE, actor="ed1", role="Editor")
        ],
        "video_handoff": [
            ApprovalDecision(decision=APPROVE, actor="vid1", role="Video Editor")
        ],
        "final_lesson_approval": [ApprovalDecision(decision=APPROVE, actor="sme1", role="SME")],
        "final_course_review": [ApprovalDecision(decision=APPROVE, actor="id1", role="ID")],
    }
    engine, gen = _build_engine(tmp_path, approvals=ScriptedApprovalProvider(script))
    completed = engine.start(_job(phase="1"))
    assert completed.status == STATUS_COMPLETE, completed.message
    stage_calls = [req.step_id for req in gen.calls if req.purpose == "stage"]
    assert stage_calls.count("stage-3-skill-3.2") == 2
    assert len(RunStore.open(tmp_path / "runs", completed.run_id).read_trajectories("video_handoff")) == 1


# =========================================================================
# Fix Round 1 regressions: Track B Stage 2 ownership, mirror-safe reopen,
# and per-phase validation with phase-restricted stages
# =========================================================================


def test_track_b_resolves_stage_2_for_handoff_and_review_packets(tmp_path: Path):
    from lesson_engine.review import ReviewDesk, build_packet

    reg = _dag_registry()
    pipeline = reg.pipeline
    for track_b_node in ("script_review", "technical_script_edit", "video_production", "video_handoff"):
        assert reg.reviewed_step(pipeline, pipeline.entry(track_b_node)) == "stage-2-skill-2"
    assert reg.reviewed_step(pipeline, pipeline.entry("apply_it_selection")) == "stage-3-skill-3.1"

    engine, _ = _build_engine(
        tmp_path, registry=reg, approvals=lambda store: FileApprovalProvider(store.path)
    )
    res = engine.start(_job(phase="2"))
    _write_approval(
        res.run_dir,
        "gospel_principle_selection",
        {
            "decision": APPROVE,
            "actor": "id1",
            "role": "ID",
            "selections": {"gospel_bridge_selected": ["OPT-1"]},
        },
    )
    res = engine.resume(res.run_id)
    _write_approval(
        res.run_dir,
        "lesson_plan_review",
        {
            "decision": APPROVE,
            "actor": "sme1",
            "role": "SME",
            "co_signoffs": [
                {"role": "ID", "actor": "id1", "at": "2026-12-18T10:00:00Z"},
                {"role": "SME", "actor": "sme1", "at": "2026-12-18T10:05:00Z"},
            ],
        },
    )
    res = engine.resume(res.run_id)
    assert res.awaiting_checkpoints == ("apply_it_selection", "script_review")

    # Advance Track A all the way through quality_check_2 -> final_lesson_approval BEFORE
    # inspecting Track B's script_review packet to prove Track A's quality_check_2 never leaks
    # onto Track B's script_review packet!
    _write_approval(
        res.run_dir,
        "apply_it_selection",
        {"decision": APPROVE, "actor": "id1", "role": "ID", "selections": {"apply_it_selected": ["OPT-1"]}},
    )
    res = engine.resume(res.run_id)
    _write_approval(
        res.run_dir, "apply_it_cleanup_review", {"decision": APPROVE, "actor": "id1", "role": "ID"}
    )
    res = engine.resume(res.run_id)
    _write_approval(
        res.run_dir,
        "assessment_selection",
        {"decision": APPROVE, "actor": "id1", "role": "ID", "selections": {"lesson_quiz_selected": ["OPT-1"]}},
    )
    res = engine.resume(res.run_id)
    assert res.awaiting_checkpoints == ("final_lesson_approval", "script_review")

    desk = ReviewDesk(tmp_path / "runs", reg)
    script_pkt = desk.packet(res.run_id, node="script_review")
    assert script_pkt.reviewed_step_id == "stage-2-skill-2"
    assert [b.name for b in script_pkt.outputs] == ["props_page", "scripts_page"]
    assert script_pkt.gate is not None
    assert script_pkt.gate.quality_check == "quality_check_1"

    # SME edits scripts_page at script_review; Editor must see that edit at technical_script_edit!
    sme_script = (
        "### VIDEO #1\nSME segment 1.\n\n### VIDEO #2\nSME segment 2.\n\n### VIDEO #3\nSME segment 3."
    )
    _write_approval(
        res.run_dir,
        "script_review",
        {"decision": APPROVE, "actor": "sme1", "role": "SME", "edits": {"scripts_page": sme_script}},
    )
    res = engine.resume(res.run_id)
    tech_pkt = desk.packet(res.run_id, node="technical_script_edit")
    assert tech_pkt.reviewed_step_id == "stage-2-skill-2"
    scripts_out = tech_pkt.block("scripts_page")
    assert scripts_out is not None and scripts_out.payload == sme_script and scripts_out.edited is True

    # Editor polishes scripts_page -> video_production receives all 3 VIDEO headings + Editor cue!
    editor_script = sme_script + "\n\nEditor prompter cue."
    _write_approval(
        res.run_dir,
        "technical_script_edit",
        {"decision": APPROVE, "actor": "ed1", "role": "Editor", "edits": {"scripts_page": editor_script}},
    )
    res = engine.resume(res.run_id)
    assert "video_handoff" in res.awaiting_checkpoints

    ext_receipt = json.loads((res.run_dir / "external" / "video_production.json").read_text(encoding="utf-8"))
    assert ext_receipt["from_step"] == "stage-2-skill-2"
    assert ext_receipt["handed_off"] == ["props_page", "scripts_page"]

    handoff_pkt = desk.packet(res.run_id, node="video_handoff")
    assert handoff_pkt.reviewed_step_id == "stage-2-skill-2"
    vlinks_block = handoff_pkt.block("video_links")
    assert vlinks_block is not None and vlinks_block.produced_by == "video_production"
    links_data = json.loads(vlinks_block.payload)
    assert [item["video"] for item in links_data["links"]] == ["1", "2", "3"]

    # Complete both tracks and check final_course_review packet inputs reflect Editor's script edit!
    _write_approval(res.run_dir, "video_handoff", {"decision": APPROVE, "actor": "vid1", "role": "Video Editor"})
    _write_approval(res.run_dir, "final_lesson_approval", {"decision": APPROVE, "actor": "sme1", "role": "SME"})
    res = engine.resume(res.run_id)
    assert res.awaiting_checkpoints == ("final_course_review",)
    store = RunStore.open(tmp_path / "runs", res.run_id)
    final_pkt = build_packet(store, reg, "final_course_review")
    in_scripts = next(b for b in final_pkt.inputs if b.name == "scripts_page")
    assert "Editor prompter cue." in in_scripts.payload


class _DirMirror:
    """In-filesystem RunArtifactMirror stand-in (append-only writes, never unlinks)."""

    def __init__(self, bucket: Path) -> None:
        self.bucket = bucket

    def write(self, run_id: str, relpath: str, local_path: Path) -> None:
        dest = self.bucket / run_id / relpath
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(Path(local_path).read_bytes())

    def restore(self, run_id: str, root: Path) -> Path | None:
        src = self.bucket / run_id
        if not src.is_dir():
            return None
        dest_root = Path(root) / run_id
        for item in sorted(src.rglob("*")):
            if item.is_file():
                out = dest_root / item.relative_to(src)
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(item.read_bytes())
        return dest_root


def test_reopen_script_retires_approvals_through_runstore_mirror_without_unlink(tmp_path: Path):
    from lesson_engine.emitters import build_emitter
    from lesson_engine.specs import SpecLoader, parse_spec_source

    reg = _dag_registry()
    gen = StubDagGenerator()
    runs_root = tmp_path / "runs"
    mirror = _DirMirror(tmp_path / "mirror")
    ledger_path = tmp_path / "ledger.sqlite3"
    config = load_config({"runs_root": str(runs_root), "ledger_path": str(ledger_path)})

    def make_engine() -> Engine:
        return Engine(
            registry=reg,
            agent=gen,
            spec_loader=SpecLoader(parse_spec_source(f"local:{SPECS_PATH.as_posix()}")),
            emitter=build_emitter("notion", config, dry_run=True),
            config=config,
            approvals=lambda store: FileApprovalProvider(store.path),
            intake=AutoDeliveryProvider(),
            ledger_path=ledger_path,
            runs_root=runs_root,
            run_mirror=mirror,
        )

    engine = make_engine()
    res = engine.start(_job(phase="1"))
    store = RunStore.open(runs_root, res.run_id, mirror=mirror)
    store.write_approval(
        "gospel_principle_selection",
        {"decision": APPROVE, "actor": "id1", "role": "ID", "selections": {"gospel_bridge_selected": ["OPT-1"]}},
    )
    res = engine.resume(res.run_id)
    store = RunStore.open(runs_root, res.run_id, mirror=mirror)
    store.write_approval(
        "lesson_plan_review",
        {
            "decision": APPROVE,
            "actor": "sme1",
            "role": "SME",
            "co_signoffs": [
                {"role": "ID", "actor": "id1", "at": "2026-12-18T10:00:00Z"},
                {"role": "SME", "actor": "sme1", "at": "2026-12-18T10:05:00Z"},
            ],
        },
    )
    res = engine.resume(res.run_id)

    # Complete Track B with hand-written approvals (no answers_attempt) mirrored via RunStore!
    store = RunStore.open(runs_root, res.run_id, mirror=mirror)
    store.write_approval("script_review", {"decision": APPROVE, "actor": "sme1", "role": "SME"})
    store.write_approval(
        "technical_script_edit",
        {"decision": APPROVE, "actor": "ed1", "role": "Editor", "edits": {"scripts_page": "### VIDEO #1\nv1"}},
    )
    store.write_approval("video_handoff", {"decision": APPROVE, "actor": "vid1", "role": "Video Editor"})
    # Advance Track A to Step 6 final_lesson_approval
    store.write_approval(
        "apply_it_selection",
        {"decision": APPROVE, "actor": "id1", "role": "ID", "selections": {"apply_it_selected": ["OPT-1"]}},
    )
    res = engine.resume(res.run_id)
    store = RunStore.open(runs_root, res.run_id, mirror=mirror)
    store.write_approval("apply_it_cleanup_review", {"decision": APPROVE, "actor": "id1", "role": "ID"})
    res = engine.resume(res.run_id)
    assert res.awaiting_checkpoints == ("final_lesson_approval",)

    # SME approves final_lesson_approval with reopen_script=True!
    store = RunStore.open(runs_root, res.run_id, mirror=mirror)
    store.write_approval(
        "final_lesson_approval",
        {"decision": APPROVE, "actor": "sme1", "role": "SME", "reopen_script": True, "notes": "Fix cue"},
    )
    reopened = engine.resume(res.run_id)
    assert reopened.status == STATUS_HALTED
    assert reopened.awaiting_checkpoints == ("technical_script_edit",)

    # Simulate container replacement: wipe local runs_root and resume strictly from mirror!
    shutil.rmtree(runs_root)
    restored_res = make_engine().resume(res.run_id)
    assert restored_res.status == STATUS_HALTED
    assert restored_res.awaiting_checkpoints == ("technical_script_edit",)


def test_registry_validates_per_phase_rows_when_stage_is_restricted_to_phases_2_and_3():
    steps = []
    for raw in _dag_steps():
        if raw.get("stage_id") == 4:
            # Stage 4 ONLY exists for Phase 2 and Phase 3 (no Phase 1 or wildcard row!)
            for p in ("2", "3"):
                steps.append(StepDefinition.from_dict({**raw, "phase": p}))
        elif raw.get("stage_id") == 1 and raw.get("skill_id") == "1":
            for p in ("1", "2", "3"):
                steps.append(StepDefinition.from_dict({**raw, "phase": p}))
        else:
            steps.append(StepDefinition.from_dict(raw))

    reg = StepRegistry(
        steps=steps,
        pipeline=Pipeline.from_list(_dag_sequence(), emit_stage="emit"),
        defect_owners={
            "script": "stage-1-skill-1",
            "reason_relate": "stage-1-skill-1.2",
            "production": "stage-2-skill-2",
            "apply_it_options": "stage-3-skill-3.1",
            "apply_it_cleanup": "stage-3-skill-3.2",
            "assessment": "stage-4-skill-4",
            "prep_lms": "stage-5-skill-5",
        },
        quality_checks=_dag_quality_checks(),
    )
    reg.validate()
    assert reg.known_phases == ("1", "2", "3")


def test_quality_check_1_human_settlement_seats_sme_from_stage_2_review_node(tmp_path: Path):
    from lesson_engine.gates.quality_check import QualityFinding, QualityVerdict
    from lesson_engine.review.packet import build_packet, seats_at

    reg = _dag_registry()
    pipeline = reg.pipeline
    qc1_entry = pipeline.entry("quality_check_1")
    seats = seats_at(pipeline, qc1_entry, "stage-2-skill-2", whole_scope=False, registry=reg)
    assert [s.role for s in seats] == ["SME"]

    class _FailingQc1Judge:
        name = "scripted"

        def judge(self, definition: Any, blocks: Any, job: Any, *, attempt: int) -> QualityVerdict:
            should_fail = definition.id == "quality_check_1"
            return QualityVerdict(
                quality_check=definition.id,
                findings=[
                    QualityFinding(
                        criterion_id=c.id,
                        title=c.title,
                        passed=not should_fail,
                        reason="Cue mismatch" if should_fail else "",
                        evidence="VIDEO #1" if should_fail else "",
                    )
                    for c in definition.criteria
                ],
                judge={"kind": "scripted"},
            )

    engine, _ = _build_engine(
        tmp_path,
        registry=reg,
        approvals=lambda store: FileApprovalProvider(store.path),
    )
    engine.quality_checker = _FailingQc1Judge()
    res = engine.start(_job(phase="1"))
    _write_approval(
        res.run_dir,
        "gospel_principle_selection",
        {"decision": APPROVE, "actor": "id1", "role": "ID", "selections": {"gospel_bridge_selected": ["OPT-1"]}},
    )
    res = engine.resume(res.run_id)
    for attempt_idx in range(3):
        _write_approval(
            res.run_dir,
            "lesson_plan_review",
            {
                "decision": APPROVE,
                "actor": "sme1",
                "role": "SME",
                "at": f"2026-12-18T10:0{attempt_idx}:00Z",
                "co_signoffs": [
                    {"role": "ID", "actor": "id1", "at": f"2026-12-18T10:0{attempt_idx}:00Z"},
                    {"role": "SME", "actor": "sme1", "at": f"2026-12-18T10:0{attempt_idx}:30Z"},
                ],
            },
        )
        res = engine.resume(res.run_id)
        if "quality_check_1" in res.awaiting_checkpoints:
            break

    assert "quality_check_1" in res.awaiting_checkpoints
    store = RunStore.open(tmp_path / "runs", res.run_id)
    pkt = build_packet(store, reg, "quality_check_1")
    assert pkt.reviewed_step_id == "stage-2-skill-2"
    assert [s.role for s in pkt.seats] == ["SME"]


def test_reopen_script_and_send_back_retire_intake_through_mirror_and_await_v2_delivery(
    tmp_path: Path,
):
    from lesson_engine.emitters import build_emitter
    from lesson_engine.specs import SpecLoader, parse_spec_source

    reg = _dag_registry()
    gen = StubDagGenerator()
    runs_root = tmp_path / "runs"
    mirror = _DirMirror(tmp_path / "mirror")
    ledger_path = tmp_path / "ledger.sqlite3"
    config = load_config({"runs_root": str(runs_root), "ledger_path": str(ledger_path)})

    def make_engine() -> Engine:
        return Engine(
            registry=reg,
            agent=gen,
            spec_loader=SpecLoader(parse_spec_source(f"local:{SPECS_PATH.as_posix()}")),
            emitter=build_emitter("notion", config, dry_run=True),
            config=config,
            approvals=lambda store: FileApprovalProvider(store.path),
            intake=lambda store: FileIntakeProvider(store.path),
            ledger_path=ledger_path,
            runs_root=runs_root,
            run_mirror=mirror,
        )

    engine = make_engine()
    res = engine.start(_job(phase="1"))
    store = RunStore.open(runs_root, res.run_id, mirror=mirror)
    # Idempotent retire when intake folder does not exist yet
    store.retire_intake(["video_production"], reason="noop")

    store.write_approval(
        "gospel_principle_selection",
        {
            "decision": APPROVE,
            "actor": "id1",
            "role": "ID",
            "selections": {"gospel_bridge_selected": ["OPT-1"]},
        },
    )
    res = engine.resume(res.run_id)
    store = RunStore.open(runs_root, res.run_id, mirror=mirror)
    store.write_approval(
        "lesson_plan_review",
        {
            "decision": APPROVE,
            "actor": "sme1",
            "role": "SME",
            "co_signoffs": [
                {"role": "ID", "actor": "id1", "at": "2026-12-18T10:00:00Z"},
                {"role": "SME", "actor": "sme1", "at": "2026-12-18T10:05:00Z"},
            ],
        },
    )
    res = engine.resume(res.run_id)

    # Track B v1: approve script_review & technical_script_edit -> halts at video_production!
    store = RunStore.open(runs_root, res.run_id, mirror=mirror)
    store.write_approval("script_review", {"decision": APPROVE, "actor": "sme1", "role": "SME"})
    store.write_approval(
        "technical_script_edit",
        {
            "decision": APPROVE,
            "actor": "ed1",
            "role": "Editor",
            "edits": {"scripts_page": "### VIDEO #1\nv1 script"},
        },
    )
    store.write_approval(
        "apply_it_selection",
        {
            "decision": APPROVE,
            "actor": "id1",
            "role": "ID",
            "selections": {"apply_it_selected": ["OPT-1"]},
        },
    )
    res = engine.resume(res.run_id)
    assert res.status == STATUS_HALTED
    assert res.halted_at in ("apply_it_cleanup_review", "video_production")

    # Deliver v1 footage via RunStore.write_intake (mirrored!) and finish Track B v1 + Track A to Step 6
    v1_links = json.dumps(
        {"version": 1, "links": [{"video": "1", "url": "https://cdn.example/v1.mp4"}]}
    )
    store = RunStore.open(runs_root, res.run_id, mirror=mirror)
    store.write_intake(
        "video_production",
        {"actor": "studio", "notes": "v1 shoot", "blocks": {"video_links": v1_links}},
    )
    store.write_approval(
        "video_handoff", {"decision": APPROVE, "actor": "vid1", "role": "Video Editor"}
    )
    store.write_approval(
        "apply_it_cleanup_review", {"decision": APPROVE, "actor": "id1", "role": "ID"}
    )
    res = engine.resume(res.run_id)
    assert res.awaiting_checkpoints == ("final_lesson_approval",)
    assert RunStore.open(runs_root, res.run_id).record.stages["video_handoff"].status == STATUS_PASSED

    # SME approves Step 6 final_lesson_approval with reopen_script=True!
    store = RunStore.open(runs_root, res.run_id, mirror=mirror)
    store.write_approval(
        "final_lesson_approval",
        {
            "decision": APPROVE,
            "actor": "sme1",
            "role": "SME",
            "reopen_script": True,
            "notes": "Re-shoot segment 1 cue",
        },
    )
    reopened = engine.resume(res.run_id)
    assert reopened.status == STATUS_HALTED
    assert reopened.awaiting_checkpoints == ("technical_script_edit",)

    # Simulate container replacement (wipe local runs_root so mirror.restore runs)
    # and Editor re-approves technical_script_edit on v2 script.
    shutil.rmtree(runs_root)
    store = RunStore.open(runs_root, reopened.run_id, mirror=mirror)
    # Idempotent second retire_intake on an already-retired file
    store.retire_intake(["video_production"], reason="reopen_script")
    store.write_approval(
        "technical_script_edit",
        {
            "decision": APPROVE,
            "actor": "ed1",
            "role": "Editor",
            "edits": {"scripts_page": "### VIDEO #1\nv2 script"},
        },
    )
    after_edit = make_engine().resume(reopened.run_id)
    # MUST halt at video_production awaiting v2 footage -- NOT silently reuse v1 video_links!
    assert after_edit.status == STATUS_HALTED
    assert after_edit.halted_at == "video_production"
    assert RunStore.open(runs_root, reopened.run_id).record.stages["video_production"].status == STATUS_PENDING

    # Test send_back retiring intake as well: deliver v2a, then send_back from video_handoff to stage-2-skill-2!
    v2a_links = json.dumps(
        {"version": 1, "links": [{"video": "1", "url": "https://cdn.example/v2a-bad-audio.mp4"}]}
    )
    store = RunStore.open(runs_root, reopened.run_id, mirror=mirror)
    store.write_intake(
        "video_production",
        {"actor": "studio", "notes": "v2a shoot", "blocks": {"video_links": v2a_links}},
    )
    store.write_approval(
        "video_handoff",
        {
            "decision": SEND_BACK,
            "actor": "vid1",
            "role": "Video Editor",
            "defect": "production",
            "notes": "Props list missing",
            "answers_attempt": 2,
        },
    )
    after_sb = make_engine().resume(reopened.run_id)
    assert after_sb.status == STATUS_HALTED
    raw_intake_after_sb = json.loads(
        (mirror.bucket / reopened.run_id / "intake" / "video_production.json").read_text(
            encoding="utf-8"
        )
    )
    assert raw_intake_after_sb["_retired"] is True

    # Re-approve regenerated branches; confirm video_production halts again until final v2b intake arrives!
    shutil.rmtree(runs_root)
    store = RunStore.open(runs_root, reopened.run_id, mirror=mirror)
    store.write_approval(
        "apply_it_selection",
        {
            "decision": APPROVE,
            "actor": "id1",
            "role": "ID",
            "selections": {"apply_it_selected": ["OPT-1"]},
        },
    )
    store.write_approval("script_review", {"decision": APPROVE, "actor": "sme1", "role": "SME"})
    store.write_approval(
        "technical_script_edit",
        {
            "decision": APPROVE,
            "actor": "ed1",
            "role": "Editor",
            "edits": {"scripts_page": "### VIDEO #1\nv2b final script"},
        },
    )
    res = make_engine().resume(reopened.run_id)
    store = RunStore.open(runs_root, reopened.run_id, mirror=mirror)
    store.write_approval(
        "apply_it_cleanup_review", {"decision": APPROVE, "actor": "id1", "role": "ID"}
    )
    res = make_engine().resume(reopened.run_id)
    store = RunStore.open(runs_root, reopened.run_id, mirror=mirror)
    store.write_approval(
        "final_lesson_approval", {"decision": APPROVE, "actor": "sme1", "role": "SME"}
    )
    res = make_engine().resume(reopened.run_id)
    assert res.status == STATUS_HALTED
    assert res.halted_at == "video_production"

    # Deliver v2b footage and complete the run cleanly!
    v2b_links = json.dumps(
        {"version": 1, "links": [{"video": "1", "url": "https://cdn.example/v2b-final.mp4"}]}
    )
    store = RunStore.open(runs_root, reopened.run_id, mirror=mirror)
    store.write_intake(
        "video_production",
        {"actor": "studio", "notes": "v2b final shoot", "blocks": {"video_links": v2b_links}},
    )
    store.write_approval(
        "video_handoff", {"decision": APPROVE, "actor": "vid1", "role": "Video Editor"}
    )
    res = make_engine().resume(reopened.run_id)
    assert res.awaiting_checkpoints == ("final_course_review",)
    store = RunStore.open(runs_root, reopened.run_id, mirror=mirror)
    assert "v2b-final.mp4" in store.read_sentinels("video_production")["video_links"].payload
    store.write_approval(
        "final_course_review", {"decision": APPROVE, "actor": "id1", "role": "ID"}
    )
    done = make_engine().resume(reopened.run_id)
    assert done.status == STATUS_COMPLETE



