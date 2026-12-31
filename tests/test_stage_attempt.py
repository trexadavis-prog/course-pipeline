"""Stage Attempt: the two shared operations, and the runner divergences.

The first half unit-tests `prepare_stage_attempt` / `interpret_stage_response`
as pure mechanics: problems come back as typed values carrying their cause,
never raised, never pre-judged.

The second half pins the POLICY divergences that make the two runners
different on purpose. If a refactor ever makes the StepRunner escalate, or the
ladder raise, these tests are the tripwire.
"""

from __future__ import annotations

import pytest
from conftest import SPECS_PATH

from lesson_engine.errors import SentinelContractError, SpecSourceError
from lesson_engine.escalation import (
    REASON_ATTESTATION,
    REASON_GATES_AFTER_REPAIR,
    REASON_PREFLIGHT,
)
from lesson_engine.gates import default_gate_registry
from lesson_engine.generators import (
    FakeGenerator,
    GenerationRequest,
    GenerationResult,
    HarnessTools,
)
from lesson_engine.ladder import LadderRunner
from lesson_engine.ledger import LedgerWriter
from lesson_engine.notifier import TeamsNotifier
from lesson_engine.runner import StepRunner
from lesson_engine.runstore import RunStore
from lesson_engine.sentinels import SentinelBlock, render_sentinel_blocks
from lesson_engine.specs import LocalSpecSource, SpecLoader
from lesson_engine.stage_attempt import (
    ATTESTATION_GATE_ID,
    PARSER_GATE_ID,
    ParsedResponse,
    PreparationProblem,
    PreparationProblemKind,
    PreparedAttempt,
    ResponseProblem,
    ResponseProblemKind,
    interpret_stage_response,
    prepare_stage_attempt,
)

# The chain is the hand-authored entry point followed by the folder's spec/
# law: the shared house style, then the step's own migrated Notion page.
SCRIPT_CHAIN = (
    "skills/stage-1/skill-1/SKILL.md",
    "skills/stage-1/skill-1/spec/00_house_style.md",
    "skills/stage-1/skill-1/spec/research_script.md",
)

MALFORMED = '<<<LESSON_SENTINEL name="learn_it_script" type="script">>>\nno close tag'


def spec_loader() -> SpecLoader:
    return SpecLoader(LocalSpecSource(SPECS_PATH))


def script_step(registry, job):
    """Step 1.1: the first lesson stage, with no inputs."""
    return registry.lookup("stage-1-skill-1", job.lesson.phase, job.lesson.lesson_type)


def assessment_step(registry, job):
    """Step 4: consumes the approved learn_it_script and nothing else."""
    return registry.lookup("stage-4-skill-4", job.lesson.phase, job.lesson.lesson_type)


# ==========================================================================
# prepare_stage_attempt
# ==========================================================================


def test_prepare_assembles_chain_docs_inputs_and_tools(registry, job):
    result = prepare_stage_attempt(
        script_step(registry, job), job, {}, spec_loader=spec_loader(), ledger_reader=None
    )

    assert isinstance(result, PreparedAttempt)
    assert result.chain == SCRIPT_CHAIN
    assert tuple(doc.path for doc in result.spec_docs) == SCRIPT_CHAIN
    assert all(len(doc.sha256) == 64 for doc in result.spec_docs)
    assert dict(result.inputs) == {}  # research_script declares no inputs
    # the tools are scoped to exactly this chain, and nothing is attested yet
    assert result.tools.spec_chain == SCRIPT_CHAIN
    assert result.tools.unit == job.lesson.unit
    assert result.tools.missing_attestations() == SCRIPT_CHAIN


def test_prepare_returns_a_typed_problem_when_a_spec_doc_is_missing(step_factory, job):
    step = step_factory(spec_docs=["skills/stage-1/skill-1/spec/does_not_exist.md"])
    result = prepare_stage_attempt(step, job, {}, spec_loader=spec_loader(), ledger_reader=None)

    assert isinstance(result, PreparationProblem)
    assert result.kind is PreparationProblemKind.MISSING_SPEC_DOCS
    assert isinstance(result.cause, SpecSourceError)
    # the resolved chain is carried so the runner can report full identity;
    # no docs loaded, so none are carried
    assert result.chain == ("skills/stage-1/skill-1/spec/does_not_exist.md",)
    assert result.spec_docs == ()


def test_prepare_returns_a_typed_problem_when_the_input_contract_is_unmet(registry, job):
    result = prepare_stage_attempt(
        assessment_step(registry, job), job, {}, spec_loader=spec_loader(), ledger_reader=None
    )

    assert isinstance(result, PreparationProblem)
    assert result.kind is PreparationProblemKind.MISSING_INPUTS
    assert isinstance(result.cause, SentinelContractError)
    assert "learn_it_script" in str(result.cause)
    # the docs DID load before the contract failed, and are carried
    assert result.chain
    assert tuple(doc.path for doc in result.spec_docs) == result.chain


# ==========================================================================
# interpret_stage_response
# ==========================================================================


def attested_tools(chain: tuple[str, ...] = ()) -> HarnessTools:
    tools = HarnessTools(spec_loader=spec_loader(), spec_chain=chain)
    for relpath in chain:
        tools.read_spec(relpath)
    return tools


def test_interpret_returns_typed_blocks_for_a_compliant_response():
    text = render_sentinel_blocks(
        [SentinelBlock("learn_it_script", "script", "Look at the leaf. Light goes in.")]
    )
    result = interpret_stage_response(text, attested_tools())

    assert isinstance(result, ParsedResponse)
    assert result.raw_output == text
    assert set(result.blocks) == {"learn_it_script"}


def test_interpret_rejects_an_unattested_response_before_parsing():
    # unread chain AND malformed text: attestation is checked first, so the
    # problem reported is NOT_ATTESTED, not UNPARSEABLE
    tools = HarnessTools(spec_loader=spec_loader(), spec_chain=SCRIPT_CHAIN)
    result = interpret_stage_response(MALFORMED, tools)

    assert isinstance(result, ResponseProblem)
    assert result.kind is ResponseProblemKind.NOT_ATTESTED
    assert result.raw_output == MALFORMED
    assert result.verdict.gate_id == ATTESTATION_GATE_ID
    assert result.verdict.errors[0].code == "spec_not_attested"
    assert list(result.verdict.metadata["missing"]) == list(SCRIPT_CHAIN)


def test_interpret_returns_a_parser_verdict_for_malformed_markers():
    result = interpret_stage_response(MALFORMED, attested_tools())

    assert isinstance(result, ResponseProblem)
    assert result.kind is ResponseProblemKind.UNPARSEABLE
    assert result.raw_output == MALFORMED
    assert result.verdict.gate_id == PARSER_GATE_ID
    assert result.verdict.errors[0].code == "sentinel_parse_error"


def test_the_gate_ids_stay_importable_as_runner_vocabulary():
    from lesson_engine import runner as runner_mod

    assert runner_mod.ATTESTATION_GATE_ID is ATTESTATION_GATE_ID
    assert runner_mod.PARSER_GATE_ID is PARSER_GATE_ID


# ==========================================================================
# The runners translate the SAME shared results into DIFFERENT policy.
# These pins are the point of the split: StepRunner stays the simple
# reference runner (raises / fails), the ladder owns escalation.
# ==========================================================================


class ScriptedAgent:
    """Replies in order; reads every chain file unless told to skip."""

    provider_id = "scripted"

    def __init__(self, replies: list[str], *, skip_reads: tuple[str, ...] = ()):
        self.replies = list(replies)
        self.skip_reads = tuple(skip_reads)
        self.calls: list[GenerationRequest] = []

    def run(self, request: GenerationRequest, tools) -> GenerationResult:
        self.calls.append(request)
        for relpath in request.spec_chain:
            if relpath not in self.skip_reads:
                tools.read_spec(relpath)
        text = self.replies.pop(0) if self.replies else ""
        return GenerationResult(text=text, provider_id=self.provider_id, mocked=True)

    def purposes(self) -> list[str]:
        return [c.purpose for c in self.calls]


@pytest.fixture
def step_runner_factory(tmp_path, ledger_path, job):
    def _build(agent=None):
        store = RunStore.create(tmp_path / "runs-step", job=job.to_dict())
        writer = LedgerWriter(ledger_path, run_id=store.record.run_id)
        return StepRunner(
            agent=agent or FakeGenerator(),
            spec_loader=spec_loader(),
            gate_registry=default_gate_registry(),
            writer=writer,
            store=store,
        )

    return _build


@pytest.fixture
def ladder_factory(tmp_path, job):
    def _build(agent):
        store = RunStore.create(tmp_path / "runs-ladder", job=job.to_dict(), pipeline=[])
        writer = LedgerWriter.in_directory(store.path, run_id=store.record.run_id)
        return LadderRunner(
            agent=agent,
            spec_loader=spec_loader(),
            gate_registry=default_gate_registry(),
            writer=writer,
            store=store,
            notifier=TeamsNotifier(),
        )

    return _build


def test_preparation_problem_raises_in_step_runner_but_hard_stops_the_ladder(
    step_runner_factory, ladder_factory, registry, job
):
    # StepRunner: the carried cause is re-raised, exactly as the unfactored
    # runner let it propagate. No outcome, no escalation machinery.
    with pytest.raises(SentinelContractError, match="learn_it_script"):
        step_runner_factory().run(assessment_step(registry, job), job, {})

    # Ladder: the SAME problem is a pre-flight hard stop with zero model spend.
    agent = ScriptedAgent(["irrelevant"])
    outcome = ladder_factory(agent).run_ladder(assessment_step(registry, job), job, {})
    assert agent.calls == [], "a pre-flight failure must spend nothing"
    assert outcome.escalated
    assert outcome.escalation.reason == REASON_PREFLIGHT
    assert not outcome.passed


def test_attestation_failure_fails_the_stage_in_step_runner_but_escalates_the_ladder(
    step_runner_factory, ladder_factory, registry, job
):
    step = script_step(registry, job)

    # StepRunner: a failed StageOutcome, nothing raised, nothing escalated.
    fake = FakeGenerator(skip_reads={"stage-1-skill-1": list(SCRIPT_CHAIN)})
    outcome = step_runner_factory(fake).run(step, job, {})
    assert not outcome.passed
    assert outcome.gate_outcome.rounds[0].verdicts[0].gate_id == ATTESTATION_GATE_ID

    # Ladder: the SAME verdict routes to a Teams escalation.
    agent = ScriptedAgent(["irrelevant"], skip_reads=SCRIPT_CHAIN)
    ladder_outcome = ladder_factory(agent).run_ladder(step, job, {})
    assert ladder_outcome.escalated
    assert ladder_outcome.escalation.reason == REASON_ATTESTATION
    assert SCRIPT_CHAIN[0] in str(ladder_outcome.escalation.to_dict())


def test_parse_failure_fails_the_stage_in_step_runner_but_enters_the_repair_rung(
    step_runner_factory, ladder_factory, registry, job
):
    step = script_step(registry, job)

    # StepRunner: fail the stage, spend nothing more. One agent call total.
    outcome = step_runner_factory(FakeGenerator(scripted={"stage-1-skill-1": MALFORMED})).run(
        step, job, {}
    )
    assert not outcome.passed
    assert outcome.gate_outcome.rounds[0].verdicts[0].gate_id == PARSER_GATE_ID

    # Ladder: a parse failure is repair-eligible -- the repair rung is entered
    # and spends a call before the run terminally escalates.
    agent = ScriptedAgent([MALFORMED, ""])
    ladder_outcome = ladder_factory(agent).run_ladder(step, job, {})
    assert "repair" in agent.purposes()
    assert ladder_outcome.escalated
    assert ladder_outcome.escalation.reason == REASON_GATES_AFTER_REPAIR


def test_step_runner_carries_no_ladder_machinery(step_runner_factory):
    """Q1: the simple reference runner must not grow policy seams."""
    runner = step_runner_factory()
    for attr in (
        "notifier",
        "budget",
        "repair_agent",
        "gate_config",
    ):
        assert not hasattr(runner, attr), f"StepRunner must not carry {attr!r}"


# ==========================================================================
# The approved-inputs pre-flight: a downstream stage never reads an input a
# human has not signed off. Checked before any model call.
# ==========================================================================


def test_an_unstamped_input_fails_the_approved_inputs_preflight(registry, job):
    from lesson_engine.sentinels import ApprovalStamp
    from lesson_engine.stage_attempt import (
        APPROVED_INPUTS_GATE_ID,
        approved_inputs_verdict,
        unapproved_inputs,
    )

    step = assessment_step(registry, job)
    raw = SentinelBlock("learn_it_script", "script", "Look at the leaf.", "blk-1")

    assert unapproved_inputs(step, {"learn_it_script": raw}) == ("learn_it_script",)
    verdict = approved_inputs_verdict(step, {"learn_it_script": raw})
    assert verdict.gate_id == APPROVED_INPUTS_GATE_ID
    assert not verdict.passed
    assert [f.code for f in verdict.errors] == ["input_not_approved"]
    assert verdict.errors[0].sentinel == "learn_it_script"

    stamped = raw.stamped(
        ApprovalStamp(
            approved_at="2026-09-15T00:00:00Z", approved_by="kmiller", checkpoint="script_review"
        )
    )
    assert unapproved_inputs(step, {"learn_it_script": stamped}) == ()
    assert approved_inputs_verdict(step, {"learn_it_script": stamped}).passed


def test_a_stage_with_no_inputs_passes_the_preflight_trivially(registry, job):
    from lesson_engine.stage_attempt import approved_inputs_verdict

    assert approved_inputs_verdict(script_step(registry, job), {}).passed
