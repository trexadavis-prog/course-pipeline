"""Gate protocol: pass, fail, and the one evaluation round."""

from __future__ import annotations

import pytest

from lesson_engine.errors import EngineError
from lesson_engine.gates import (
    GateContext,
    GateFinding,
    GateRegistry,
    GateVerdict,
    StructuralSentinelGate,
    default_gate_registry,
    run_gates,
)
from lesson_engine.sentinels import (
    SentinelBlock,
    parse_sentinel_blocks,
    render_sentinel_block,
    splice_block,
)

PREAMBLE = "Author commentary that must survive a block splice.\n\n"


def raw_with(*blocks: SentinelBlock) -> str:
    return PREAMBLE + "\n\n".join(render_sentinel_block(b) for b in blocks) + "\n"


def make_ctx(step, job, raw: str) -> GateContext:
    return GateContext(
        step_id=step.step_id,
        step=step,
        job=job,
        raw_output=raw,
        blocks=parse_sentinel_blocks(raw),
    )


def complete_raw() -> str:
    return raw_with(
        SentinelBlock("learn_it_script", "script", "The script body.", "blk-1"),
        SentinelBlock("vocabulary_terms", "list", "xylem\nphloem"),
    )


def test_reference_gate_passes_a_complete_stage(step_factory, job):
    verdict = StructuralSentinelGate().evaluate(make_ctx(step_factory(), job, complete_raw()))
    assert verdict.passed
    assert verdict.findings == ()
    assert verdict.metadata["expected"] == ["learn_it_script", "vocabulary_terms"]


def test_reference_gate_fails_on_a_missing_sentinel(step_factory, job):
    raw = raw_with(SentinelBlock("learn_it_script", "script", "The script body.", "blk-1"))
    verdict = StructuralSentinelGate().evaluate(make_ctx(step_factory(), job, raw))

    assert not verdict.passed
    assert [f.code for f in verdict.errors] == ["missing_sentinel"]
    assert verdict.errors[0].sentinel == "vocabulary_terms"
    assert "vocabulary_terms" in verdict.errors[0].hint


def test_reference_gate_fails_on_an_empty_sentinel(step_factory, job):
    raw = raw_with(
        SentinelBlock("learn_it_script", "script", "The script body.", "blk-1"),
        SentinelBlock("vocabulary_terms", "list", "   "),
    )
    verdict = StructuralSentinelGate().evaluate(make_ctx(step_factory(), job, raw))
    assert [f.code for f in verdict.errors] == ["empty_sentinel"]


def test_undeclared_sentinel_is_only_a_warning(step_factory, job):
    raw = (
        complete_raw()
        + "\n"
        + render_sentinel_block(SentinelBlock("props_page", "text", "not in the contract"))
    )
    verdict = StructuralSentinelGate().evaluate(make_ctx(step_factory(), job, raw))

    assert verdict.passed
    assert [f.code for f in verdict.findings] == ["undeclared_sentinel"]
    assert verdict.errors == ()


def test_gates_pass_in_one_round(step_factory, job):
    outcome = run_gates([StructuralSentinelGate()], make_ctx(step_factory(), job, complete_raw()))
    assert outcome.passed
    assert len(outcome.rounds) == 1


def test_gates_fail_and_stay_failed(step_factory, job):
    raw = raw_with(SentinelBlock("learn_it_script", "script", "body", "blk-1"))
    outcome = run_gates([StructuralSentinelGate()], make_ctx(step_factory(), job, raw))

    assert not outcome.passed
    assert len(outcome.rounds) == 1
    assert [f.code for f in outcome.failures] == ["missing_sentinel"]


def test_a_second_gate_can_veto(step_factory, job):
    class AlwaysFails:
        gate_id = "always_fails"

        def evaluate(self, ctx):
            return GateVerdict.from_findings(
                self.gate_id, [GateFinding(code="nope", message="never good enough")]
            )

    outcome = run_gates(
        [StructuralSentinelGate(), AlwaysFails()],
        make_ctx(step_factory(), job, complete_raw()),
    )
    assert not outcome.passed
    assert [v.passed for v in outcome.rounds[0].verdicts] == [True, False]


def test_default_registry_ships_the_full_suite():
    """A. shipped one reference gate and said the suite plugs in by registering
    more ids here. This asserts it did exactly that -- same registry, same
    protocol, more ids -- and that the reference gate is still among them.
    """
    from lesson_engine.gates import SUITE_FACTORIES
    from lesson_engine.gates.protocol import Gate

    registry = default_gate_registry()
    assert set(registry.gate_ids) == set(SUITE_FACTORIES)
    assert isinstance(registry.build("structural_sentinels"), StructuralSentinelGate)

    for gate_id in registry.gate_ids:
        gate = registry.build(gate_id)
        assert isinstance(gate, Gate), f"{gate_id} does not satisfy the Gate protocol"
        assert gate.gate_id == gate_id


def test_the_pre_flight_gates_are_not_in_the_registry():
    """The pre-flight gates need a per-run value to construct.

    A `GateRegistry` builds from zero-argument factories, so a gate that runs
    before the model call cannot come from it. The ladder owns them, and
    CLAUDE.md draws them as a distinct box rather than members of a stage's
    gate set.
    """
    from lesson_engine.gates import PREFLIGHT_GATE_IDS

    registry = default_gate_registry()
    for gate_id in PREFLIGHT_GATE_IDS:
        assert gate_id not in registry.gate_ids


def test_unknown_gate_id_is_reported():
    with pytest.raises(EngineError, match="unknown gate id"):
        default_gate_registry().build("pedagogy_suite")


def test_gate_ids_cannot_be_registered_twice():
    registry = GateRegistry()
    registry.register("g", StructuralSentinelGate)
    with pytest.raises(EngineError, match="already registered"):
        registry.register("g", StructuralSentinelGate)


def test_splice_appends_when_absent_and_replaces_when_present():
    block = SentinelBlock("vocabulary_terms", "list", "xylem")
    appended, action = splice_block("prose only\n", block)
    assert action == "appended"

    replaced, action = splice_block(appended, SentinelBlock("vocabulary_terms", "list", "phloem"))
    assert action == "replaced"
    assert parse_sentinel_blocks(replaced)["vocabulary_terms"].payload == "phloem"
    assert replaced.startswith("prose only")

    prose_kept, _ = splice_block(PREAMBLE + appended, block)
    assert prose_kept.startswith(PREAMBLE)


def test_missing_durable_block_id_hint(step_factory, job):
    step = step_factory()
    raw = render_sentinel_block(SentinelBlock("learn_it_script", "script", "content"))
    verdict = StructuralSentinelGate().evaluate(make_ctx(step, job, raw))
    assert not verdict.passed
    assert any(f.code == "missing_durable_block_id" for f in verdict.errors)
    error = next(f for f in verdict.errors if f.code == "missing_durable_block_id")
    assert 'durable_block_id="blk-stage-1-skill-1-learn_it_script"' in error.hint
