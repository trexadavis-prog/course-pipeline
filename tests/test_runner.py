"""The generic step runner: agent spawns, attestation, gate-gated writes, resume."""

from __future__ import annotations

import json

import pytest
from conftest import SPECS_PATH

from lesson_engine.errors import SentinelContractError
from lesson_engine.gates import default_gate_registry
from lesson_engine.generators import FakeGenerator
from lesson_engine.ledger import LedgerWriter
from lesson_engine.runner import ATTESTATION_GATE_ID, PARSER_GATE_ID, StepRunner, derive_commitments
from lesson_engine.runstore import STATUS_FAILED, STATUS_PASSED, RunStore
from lesson_engine.sentinels import SentinelBlock, render_sentinel_blocks
from lesson_engine.specs import LocalSpecSource, SpecDoc, SpecLoader


@pytest.fixture
def runner_factory(tmp_path, ledger_path, job):
    def _build(*, agent=None, store=None):
        store = store or RunStore.create(tmp_path / "runs", job=job.to_dict())
        agent = agent or FakeGenerator()
        writer = LedgerWriter(ledger_path, run_id=store.record.run_id)
        runner = StepRunner(
            agent=agent,
            spec_loader=SpecLoader(LocalSpecSource(SPECS_PATH)),
            gate_registry=default_gate_registry(),
            writer=writer,
            store=store,
        )
        return runner, store, writer

    return _build


# Step 1.1 (research_script) is the first lesson stage: no inputs, five outputs.
# Step 4 (assessment) consumes only the approved script, so the pair makes the
# simplest two-stage hand-off. Step 3 (apply_it_teacher) also consumes the
# reviewer's chosen breaks, which is how the by-name input resolution is shown.
SCRIPT_OUTPUTS = {
    "learn_it_script",
    "vocabulary_terms",
    "break_proposals",
    "gospel_bridge_options",
    "research_validation_report",
}
SCRIPT_CHAIN = (
    "skills/stage-1/skill-1/SKILL.md",
    "skills/stage-1/skill-1/spec/00_house_style.md",
    "skills/stage-1/skill-1/spec/research_script.md",
)


def script_step(registry, job):
    return registry.lookup("stage-1-skill-1", job.lesson.phase, job.lesson.lesson_type)


def assessment_step(registry, job):
    return registry.lookup("stage-4-skill-4", job.lesson.phase, job.lesson.lesson_type)


def teacher_step(registry, job):
    return registry.lookup("stage-3-skill-3.1", job.lesson.phase, job.lesson.lesson_type)


def breaks_selected() -> SentinelBlock:
    """What STEP 1 SCRIPT REVIEW hands forward once a reviewer picks the breaks."""
    return SentinelBlock(
        "breaks_selected",
        "json",
        json.dumps(
            {"version": 1, "selected_from": "break_proposals", "options": [{"id": "BREAK-1"}]}
        ),
        "blk-stage-1-skill-1-break_proposals",
    )


def test_one_runner_runs_any_stage(runner_factory, registry, job):
    runner, store, _ = runner_factory()
    script = runner.run(script_step(registry, job), job, {})
    quiz = runner.run(assessment_step(registry, job), job, script.blocks)

    assert script.passed and quiz.passed
    assert set(script.blocks) == SCRIPT_OUTPUTS
    assert set(quiz.blocks) == {"lesson_quiz_bank"}
    assert store.record.stages["stage-4-skill-4"].status == STATUS_PASSED


def test_a_deliverable_sets_scope_and_target_in_the_envelope(runner_factory, registry, job):
    """Step 2's production hand-off is the one named deliverable in the lesson
    pipeline; the unit-scoped ones are parked with the unit track.

    The envelope only singles out a deliverable when it is the unit test (the
    parked unit track); a lesson-scoped deliverable rides under the joined
    output-contract name, so the emitter and the ledger see the same key."""
    runner, _, _ = runner_factory()
    step = registry.lookup("stage-2-skill-2", job.lesson.phase, job.lesson.lesson_type)

    docs = (SpecDoc(path="skills/stage-2/skill-2/SKILL.md", sha256="0" * 64, content=""),)
    envelope = runner._envelope(step, job, docs, {})

    assert envelope.deliverable == "props_page+scripts_page+production_handoff_manifest"
    assert envelope.scope == "lesson"
    assert envelope.target_id == job.lesson.lesson_id


def test_inputs_are_resolved_by_name_from_prior_stages(runner_factory, registry, job):
    runner, store, _ = runner_factory()
    script = runner.run(script_step(registry, job), job, {})

    # extra unrelated blocks, and reversed insertion order, change nothing
    production = runner.run(
        registry.lookup("stage-2-skill-2", job.lesson.phase, job.lesson.lesson_type),
        job,
        {
            **script.blocks,
            "breaks_selected": breaks_selected(),
            "reason_relate_teacher_script": SentinelBlock(
                "reason_relate_teacher_script", "script", "Reason & Relate script."
            ),
        },
    )
    assert production.passed
    prior = {
        "noise": SentinelBlock("noise", "text", "ignore me"),
        "breaks_selected": breaks_selected(),
        "faith_hooks": SentinelBlock(
            "faith_hooks", "lesson", "## Check It\n\n**FAITH HOOK**\n\n**Prompt:** Reflect."
        ),
        **production.blocks,
    }
    prior.update(dict(reversed(list(script.blocks.items()))))
    teacher = runner.run(teacher_step(registry, job), job, prior)

    assert teacher.passed
    request = json.loads(
        (store.path / "stages" / "stage-3-skill-3.1" / "generation_request.json").read_text(
            encoding="utf-8"
        )
    )
    assert request["inputs"] == [
        "breaks_selected",
        "faith_hooks",
        "learn_it_script",
        "scripts_page",
    ]
    assert "noise" not in request["inputs"]  # undeclared inputs are never fed forward
    assert "break_proposals" not in request["inputs"]  # the bank stays behind; the choice goes on


def test_missing_upstream_sentinel_is_a_contract_error(runner_factory, registry, job):
    runner, _, _ = runner_factory()
    with pytest.raises(SentinelContractError, match="learn_it_script"):
        runner.run(assessment_step(registry, job), job, {})


def test_agent_reads_the_whole_chain_through_the_tools(runner_factory, registry, job):
    """The FakeGenerator attests every chain file; the request records the chain."""
    runner, store, _ = runner_factory()
    outcome = runner.run(script_step(registry, job), job, {})

    assert outcome.passed
    # The chain is the hand-authored entry point, then the folder's spec/ law:
    # the shared house style and the step's own migrated Notion page.
    assert outcome.spec_chain == SCRIPT_CHAIN
    request = json.loads(
        (store.path / "stages" / "stage-1-skill-1" / "generation_request.json").read_text(
            encoding="utf-8"
        )
    )
    assert request["spec_chain"] == list(SCRIPT_CHAIN)


def test_unattested_spec_is_a_hard_stop_before_any_gate(runner_factory, registry, job):
    """An agent that skipped a chain file has its output rejected outright."""
    agent = FakeGenerator(
        skip_reads={"stage-1-skill-1": ["skills/stage-1/skill-1/spec/00_house_style.md"]}
    )
    runner, store, writer = runner_factory(agent=agent)
    outcome = runner.run(script_step(registry, job), job, {})

    assert not outcome.passed
    assert outcome.blocks == {}
    verdict = outcome.gate_outcome.rounds[0].verdicts[0]
    assert verdict.gate_id == ATTESTATION_GATE_ID
    assert verdict.errors[0].code == "spec_not_attested"
    assert "skills/stage-1/skill-1/spec/00_house_style.md" in verdict.errors[0].message
    # rejected before gates ran, and nothing was committed
    assert len(outcome.gate_outcome.rounds) == 1
    assert writer.reader.count(job.lesson.unit) == 0
    assert store.record.stages["stage-1-skill-1"].status == STATUS_FAILED


def test_spec_shas_are_recorded_per_stage(runner_factory, registry, job):
    runner, store, _ = runner_factory()
    outcome = runner.run(script_step(registry, job), job, {})

    stamped = store.record.stages["stage-1-skill-1"].spec_files
    assert set(stamped) == set(SCRIPT_CHAIN)
    assert all(len(sha) == 64 for sha in stamped.values())
    assert stamped == {doc.path: doc.sha256 for doc in outcome.spec_docs}


def test_commitments_are_written_only_after_gates_pass(runner_factory, registry, job):
    """research_script emits the vocabulary the ledger tracks; when its script
    is missing the stage fails and the vocabulary is not claimed."""
    agent = FakeGenerator(omit_on_first_attempt={"stage-1-skill-1": ["learn_it_script"]})
    runner, store, writer = runner_factory(agent=agent)

    outcome = runner.run(script_step(registry, job), job, {})

    assert not outcome.passed
    assert outcome.write is None
    assert "vocabulary_terms" in outcome.blocks  # it was emitted ...
    assert writer.reader.count(job.lesson.unit) == 0  # ... and NOT committed
    assert store.record.stages["stage-1-skill-1"].status == STATUS_FAILED


def test_malformed_markers_fail_the_stage_without_raising(runner_factory, registry, job):
    agent = FakeGenerator(
        scripted={
            "stage-1-skill-1": '<<<LESSON_SENTINEL name="learn_it_script" type="script">>>\nno close tag'
        }
    )
    runner, store, _ = runner_factory(agent=agent)
    outcome = runner.run(script_step(registry, job), job, {})

    assert not outcome.passed
    assert outcome.blocks == {}
    verdict = outcome.gate_outcome.rounds[0].verdicts[0]
    assert verdict.gate_id == PARSER_GATE_ID
    assert verdict.errors[0].code == "sentinel_parse_error"
    assert (store.path / "stages" / "stage-1-skill-1" / "raw_output.txt").is_file()


def test_repeat_run_of_a_stage_is_idempotent_in_the_ledger(runner_factory, registry, job):
    """Same stage output twice: the second pass inserts nothing new.

    The output is pinned here on purpose. A live re-run may legitimately produce
    different text once the ledger carries the first pass's commitments -- that
    is the ledger doing its job, not idempotency failing.
    """
    bank = json.dumps(
        {"version": 1, "options": [{"id": "X-1", "text": "one"}, {"id": "X-2", "text": "two"}]}
    )
    fixed = render_sentinel_blocks(
        [
            SentinelBlock(
                "learn_it_script", "script", "Look at the leaf. Light goes in.", "blk-script"
            ),
            SentinelBlock("vocabulary_terms", "list", "photosynthesis" + chr(10) + "chlorophyll"),
            SentinelBlock("break_proposals", "json", bank),
            SentinelBlock("gospel_bridge_options", "json", bank),
            SentinelBlock(
                "research_validation_report", "text", "All claims traced to the source bundle."
            ),
        ]
    )
    runner, _, writer = runner_factory(agent=FakeGenerator(scripted={"stage-1-skill-1": fixed}))

    first = runner.run(script_step(registry, job), job, {})
    second = runner.run(script_step(registry, job), job, {})

    assert first.passed, first.gate_outcome
    assert [r.value for r in first.write.inserted] == ["photosynthesis", "chlorophyll"]
    assert second.write.inserted == []
    assert len(second.write.existing) == len(first.write.inserted)
    assert writer.reader.count(job.lesson.unit) == 2


def test_derive_commitments_reads_the_registry_not_the_stage_name(registry, job):
    step = script_step(registry, job)
    blocks = {
        "learn_it_script": SentinelBlock("learn_it_script", "script", "body", "blk-1"),
        "vocabulary_terms": SentinelBlock("vocabulary_terms", "list", "xylem\nphloem\n"),
    }
    commitments = derive_commitments(step, blocks, job)

    assert [c.value for c in commitments] == ["xylem", "phloem"]
    assert {c.commitment_type for c in commitments} == {"vocabulary"}
    assert {c.source_stage for c in commitments} == {"stage-1-skill-1"}
    # learn_it_script declares no commitment_type, so it contributes nothing
    assert all(c.commitment_type != "script" for c in commitments)


def test_run_directory_is_inspectable(runner_factory, registry, job):
    runner, store, _ = runner_factory()
    runner.run(script_step(registry, job), job, {})

    stage_dir = store.path / "stages" / "stage-1-skill-1"
    assert {p.name for p in stage_dir.iterdir()} == {
        "generation_request.json",
        "raw_output.txt",
        "sentinels.json",
        "gates.json",
        "manifest.json",
        "spec_precedence.json",
    }
    manifest = json.loads((stage_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["manifestVersion"] == "cp-stage-manifest-v1"
    assert manifest["runEnvelope"]["contractVersion"] == "cp-pipeline-v1"
    record = json.loads((store.path / "run.json").read_text(encoding="utf-8"))
    assert record["stages"]["stage-1-skill-1"]["sentinel_names"] == sorted(SCRIPT_OUTPUTS)
    assert record["stages"]["stage-1-skill-1"]["stage"]["mocked"] is True


def test_resume_index_points_at_the_first_unpassed_entry(runner_factory, registry, job):
    runner, store, _ = runner_factory()
    slugs = [entry.step_id for entry in registry.pipeline.steps]
    assert store.resume_index(slugs) == 0

    runner.run(script_step(registry, job), job, {})
    assert store.resume_index(slugs) == 1  # next up: STEP 1 SCRIPT REVIEW

    reopened = RunStore.open(store.path.parent, store.record.run_id)
    assert reopened.resume_index(slugs) == 1
    assert reopened.record.stages["stage-1-skill-1"].status == STATUS_PASSED


class _QuietTelemetryAgent(FakeGenerator):
    """A routed agent that reports telemetry but made no routed calls this stage."""

    def drain_telemetry(self) -> list[dict]:
        return []


def test_empty_telemetry_writes_no_model_calls_file(runner_factory, registry, job):
    runner, store, _ = runner_factory(agent=_QuietTelemetryAgent())
    outcome = runner.run(script_step(registry, job), job, {})

    assert outcome.passed
    # An empty telemetry drain must not leave a misleading empty model_calls.json.
    assert not (store.path / "stages" / "stage-1-skill-1" / "model_calls.json").exists()
    assert (store.path / "stages" / "stage-1-skill-1" / "manifest.json").exists()


def test_manifest_refuses_an_outcome_without_a_validated_envelope(runner_factory, registry, job):
    runner, _, _ = runner_factory()
    step = script_step(registry, job)
    outcome = runner.run(step, job, {})
    outcome.envelope = None

    with pytest.raises(ValueError, match="no validated run envelope"):
        runner._manifest(step, job, {}, outcome)
