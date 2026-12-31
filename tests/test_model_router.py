"""Tests for the deterministic single-model router, its typed reasons, and telemetry."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import pytest

from lesson_engine.errors import GenerationError, RoutingError
from lesson_engine.generators import FakeGenerator, GenerationRequest, HarnessTools
from lesson_engine.model_router import (
    COST_UNAVAILABLE,
    PRIMARY_GEMINI_MODEL,
    PROVIDER_GEMINI,
    SCOPE_BLOCK,
    SCOPE_FULL,
    TIER_GEMINI_GATE_REPAIR,
    TIER_GEMINI_PRIMARY,
    ModelRouter,
    RoutedGeneratorRunner,
)
from lesson_engine.routing import (
    ROUTE_CAPSTONE,
    ROUTE_REASONS,
    ROUTE_STANDARD,
    SOURCE_DEFAULT,
    SOURCE_JOB,
    SOURCE_LESSON_TYPE,
    classify_lesson,
)
from lesson_engine.sentinels import SentinelBlock, SentinelSpec, render_sentinel_blocks


def make_request(
    purpose: str = "stage",
    attempt: int = 1,
    route_reason: str = ROUTE_STANDARD,
    target_block: str | None = None,
    step_id: str = "draft",
) -> GenerationRequest:
    expected = (
        (SentinelSpec(name=target_block, type="block"),)
        if target_block
        else (SentinelSpec(name="lesson_plan", type="block"),)
    )
    current_output = ""
    if purpose == "repair" and target_block:
        current_output = render_sentinel_blocks(
            [SentinelBlock(name=target_block, type="block", payload="TARGET TEXT")]
        )
    return GenerationRequest(
        step_id=step_id,
        purpose=purpose,
        attempt=attempt,
        spec_chain=("specs/test.md",),
        expected_sentinels=expected,
        instructions="test instructions",
        current_output=current_output,
        route_reason=route_reason,
        context={"unit": "u01", "lesson_id": "u01-l01"},
    )


def gate_repair(block: str = "guided_practice", attempt: int = 2) -> GenerationRequest:
    """A deterministic-gate repair: the only block-scoped call the ladder makes."""
    return make_request(purpose="repair", attempt=attempt, target_block=block)


def make_tools() -> HarnessTools:
    class _Doc:
        content = "test content"

    class _StubLoader:
        def load_many(self, relpaths):
            return [_Doc() for _ in relpaths]

    return HarnessTools(spec_loader=_StubLoader(), spec_chain=("specs/test.md",), unit="u01")


class ConfiguredAgent(FakeGenerator):
    """A fake that, like the real runner, exposes its configured model."""

    def __init__(self, provider_id: str, model: str, thinking_level: str | None = None):
        super().__init__(provider_id=provider_id)
        self.model = model
        if thinking_level is not None:
            self.thinking_level = thinking_level


# ==========================================================================
# Classification: how a lesson acquires a reason
# ==========================================================================


def test_the_approved_reasons_are_exactly_the_typed_set():
    assert {
        "standard",
        "gold_fixture",
        "capstone",
        "nuanced",
        "voice_rescue",
        "sensitive_faith_source",
    } == ROUTE_REASONS


def test_a_standard_lesson_classifies_as_standard_by_default():
    decision = classify_lesson(requested=ROUTE_STANDARD, lesson_type="standard")
    assert decision.reason == ROUTE_STANDARD
    assert decision.source == SOURCE_DEFAULT


@pytest.mark.parametrize("lesson_type", ["unit_capstone_review", "capstone"])
def test_a_capstone_lesson_type_derives_the_capstone_reason(lesson_type: str):
    decision = classify_lesson(requested=ROUTE_STANDARD, lesson_type=lesson_type)
    assert decision.reason == ROUTE_CAPSTONE
    assert decision.source == SOURCE_LESSON_TYPE
    assert decision.to_dict() == {
        "route_reason": "capstone",
        "source": "lesson_type",
        "lesson_type": lesson_type,
    }


def test_an_explicit_request_outranks_the_lesson_type():
    decision = classify_lesson(requested="voice_rescue", lesson_type="unit_capstone_review")
    assert decision.reason == "voice_rescue"
    assert decision.source == SOURCE_JOB


def test_an_unknown_requested_reason_is_rejected():
    with pytest.raises(RoutingError, match=r"options\.route_reason"):
        classify_lesson(requested="model_says_use_another_model", lesson_type="standard")


def test_a_request_cannot_be_built_with_an_unknown_reason():
    with pytest.raises(GenerationError, match="unknown route reason"):
        make_request(route_reason="model_says_use_another_model")


# ==========================================================================
# Decisions
# ==========================================================================


def test_primary_generation_is_gemini_at_high_thinking():
    router = ModelRouter()
    for stage in ("outline", "draft", "adapt", "assess", "projects"):
        decision = router.decide(make_request(step_id=stage))
        assert decision.provider == PROVIDER_GEMINI
        assert decision.model == PRIMARY_GEMINI_MODEL
        assert decision.thinking == "high"
        assert decision.route_reason == ROUTE_STANDARD
        assert decision.tier == TIER_GEMINI_PRIMARY
        assert decision.scope == SCOPE_FULL
        assert decision.failed_block is None


@pytest.mark.parametrize("route_reason", sorted(ROUTE_REASONS - {ROUTE_STANDARD}))
def test_every_classified_lesson_still_routes_to_gemini(route_reason: str):
    """ADR 0009: a reason is recorded, it no longer chooses a model."""
    decision = ModelRouter().decide(make_request(purpose="stage", route_reason=route_reason))
    assert decision.provider == PROVIDER_GEMINI
    assert decision.model == PRIMARY_GEMINI_MODEL
    assert decision.route_reason == route_reason
    assert decision.tier == TIER_GEMINI_PRIMARY
    assert decision.scope == SCOPE_FULL


def test_a_gate_repair_routes_to_gemini_at_block_scope():
    decision = ModelRouter().decide(gate_repair("guided_practice"))
    assert decision.provider == PROVIDER_GEMINI
    assert decision.model == PRIMARY_GEMINI_MODEL
    assert decision.tier == TIER_GEMINI_GATE_REPAIR
    assert decision.scope == SCOPE_BLOCK
    assert decision.failed_block == "guided_practice"


def test_a_repair_must_name_its_failed_block():
    request = replace(make_request(purpose="repair"), expected_sentinels=())
    with pytest.raises(GenerationError, match="exactly one failed block"):
        ModelRouter().decide(request)


def test_a_gate_repair_carries_the_lessons_reason_with_it():
    decision = ModelRouter().decide(
        make_request(purpose="repair", attempt=2, route_reason=ROUTE_CAPSTONE, target_block="hook")
    )
    assert decision.provider == PROVIDER_GEMINI
    assert decision.tier == TIER_GEMINI_GATE_REPAIR
    assert decision.scope == SCOPE_BLOCK
    assert decision.failed_block == "hook"
    assert decision.route_reason == ROUTE_CAPSTONE


@pytest.mark.parametrize("carrier", ["context", "params"])
def test_a_reason_smuggled_through_a_mapping_is_rejected(carrier: str):
    request = replace(make_request(), **{carrier: {"route_reason": "gold_fixture"}})
    with pytest.raises(GenerationError, match="typed request field"):
        ModelRouter().decide(request)


def test_a_repair_whose_block_has_no_name_is_rejected():
    request = replace(gate_repair(), expected_sentinels=(SentinelSpec(name="", type="block"),))
    with pytest.raises(GenerationError, match="exactly one failed block"):
        ModelRouter().decide(request)


def test_the_router_refuses_an_unknown_reason_even_past_request_validation():
    """The request type validates its own reason; the router checks again, because
    a stand-in request (a fake, a future type) might not."""
    request = SimpleNamespace(
        purpose="stage", route_reason="model_invented_this", context={}, params={}
    )
    with pytest.raises(GenerationError, match="unknown route reason"):
        ModelRouter().decide(request)


def test_repair_with_multiple_blocks_is_rejected():
    request = replace(
        gate_repair(),
        expected_sentinels=(
            SentinelSpec(name="guided_practice", type="block"),
            SentinelSpec(name="apply_it_teacher_modules", type="block"),
        ),
    )
    with pytest.raises(GenerationError, match="exactly one failed block"):
        ModelRouter().decide(request)


# ==========================================================================
# Dispatch and telemetry
# ==========================================================================


def test_repair_payload_contains_only_the_failed_block():
    gemini_fake = FakeGenerator(provider_id="fake-gemini")
    routed = RoutedGeneratorRunner(gemini_runner=gemini_fake)
    blocks = [
        SentinelBlock(name="guided_practice", type="block", payload="TARGET TEXT"),
        SentinelBlock(name="apply_it_teacher_modules", type="block", payload="SIBLING SECRET"),
    ]
    request = replace(gate_repair(), current_output=render_sentinel_blocks(blocks))

    routed.run(request, make_tools())

    sent = gemini_fake.calls[0]
    assert "TARGET TEXT" in sent.current_output
    assert "SIBLING SECRET" not in sent.current_output
    assert "apply_it_teacher_modules" not in sent.current_output


def test_a_repair_whose_artifact_lacks_the_failed_block_is_refused():
    routed = RoutedGeneratorRunner(gemini_runner=FakeGenerator(provider_id="fake-gemini"))
    other = [SentinelBlock(name="apply_it_teacher_modules", type="block", payload="x")]
    request = replace(gate_repair(), current_output=render_sentinel_blocks(other))
    with pytest.raises(GenerationError, match="absent from the artifact"):
        routed.run(request, make_tools())


def test_a_repair_over_an_unparseable_artifact_is_refused():
    routed = RoutedGeneratorRunner(gemini_runner=FakeGenerator(provider_id="fake-gemini"))
    request = replace(
        gate_repair(),
        current_output='<<<END_LESSON_SENTINEL name="guided_practice">>>\nclosed before it opened',
    )
    with pytest.raises(GenerationError, match="cannot isolate the failed repair block"):
        routed.run(request, make_tools())


def test_routed_runner_dispatches_and_records_telemetry():
    gemini_fake = FakeGenerator(provider_id="fake-gemini")
    tools = make_tools()
    routed = RoutedGeneratorRunner(gemini_runner=gemini_fake)

    res_gen = routed.run(make_request(purpose="stage"), tools)
    assert res_gen.provider_id == "fake-gemini"
    t1 = routed.telemetry_log[-1]
    assert (t1.provider, t1.model, t1.scope) == (PROVIDER_GEMINI, PRIMARY_GEMINI_MODEL, SCOPE_FULL)
    assert res_gen.usage["routing"]["model"] == PRIMARY_GEMINI_MODEL

    res_rep = routed.run(gate_repair("direct_instruction"), tools)
    assert res_rep.provider_id == "fake-gemini"
    t2 = routed.telemetry_log[-1]
    assert (t2.provider, t2.tier, t2.scope, t2.failed_block) == (
        PROVIDER_GEMINI,
        TIER_GEMINI_GATE_REPAIR,
        SCOPE_BLOCK,
        "direct_instruction",
    )

    res_cap = routed.run(make_request(purpose="stage", route_reason="gold_fixture"), tools)
    assert res_cap.provider_id == "fake-gemini"
    t3 = routed.telemetry_log[-1]
    assert (t3.provider, t3.model, t3.route_reason, t3.tier) == (
        PROVIDER_GEMINI,
        PRIMARY_GEMINI_MODEL,
        "gold_fixture",
        TIER_GEMINI_PRIMARY,
    )
    assert len(routed.telemetry_log) == 3
    assert len(gemini_fake.calls) == 3


def test_telemetry_records_every_field_the_policy_requires():
    routed = RoutedGeneratorRunner(gemini_runner=FakeGenerator(provider_id="fake-gemini"))
    routed.run(gate_repair("direct_instruction"), make_tools())

    record = routed.telemetry_log[0].to_dict()
    assert set(record) == {
        "provider",
        "model",
        "actual_model",
        "model_verified",
        "thinking",
        "stage",
        "purpose",
        "attempt",
        "route_reason",
        "tier",
        "failed_block",
        "scope",
        "input_tokens",
        "output_tokens",
        "call_count",
        "estimated_cost",
        "mocked",
    }
    assert record["stage"] == "draft"
    assert record["purpose"] == "repair"
    assert record["attempt"] == 2
    assert record["failed_block"] == "direct_instruction"
    assert record["mocked"] is True


def test_a_mocked_call_is_recorded_as_unverified_and_without_a_cost():
    """A fake has no configured model and no price: the record must say so, not guess."""
    routed = RoutedGeneratorRunner(gemini_runner=FakeGenerator(provider_id="fake-gemini"))
    routed.run(make_request(), make_tools())
    record = routed.telemetry_log[0].to_dict()
    assert record["mocked"] is True
    assert record["actual_model"] is None
    assert record["model_verified"] is False
    assert record["estimated_cost"] == COST_UNAVAILABLE


def test_the_router_is_built_from_the_runners_configured_model():
    gemini = ConfiguredAgent("g", "gemini-configured", thinking_level="HIGH")
    routed = RoutedGeneratorRunner(gemini_runner=gemini)

    routed.run(make_request(), make_tools())
    routed.run(make_request(route_reason="nuanced"), make_tools())

    first, second = (record.to_dict() for record in routed.telemetry_log)
    assert first["model"] == first["actual_model"] == "gemini-configured"
    assert first["thinking"] == "high"
    assert first["model_verified"] is True
    assert second["model"] == second["actual_model"] == "gemini-configured"
    assert second["route_reason"] == "nuanced"
    assert second["model_verified"] is True


def test_a_runner_configured_for_a_different_model_is_refused():
    gemini = ConfiguredAgent("g", "gemini-configured")
    routed = RoutedGeneratorRunner(
        gemini_runner=gemini,
        router=ModelRouter(primary_gemini_model="gemini-the-policy-wanted"),
    )
    with pytest.raises(GenerationError, match="refusing to call a model the decision did not name"):
        routed.run(make_request(), make_tools())
    assert gemini.calls == []
    assert routed.telemetry_log == []


def test_a_runner_at_the_wrong_thinking_level_is_refused():
    gemini = ConfiguredAgent("g", PRIMARY_GEMINI_MODEL, thinking_level="LOW")
    routed = RoutedGeneratorRunner(gemini_runner=gemini, router=ModelRouter())
    with pytest.raises(GenerationError, match="thinking"):
        routed.run(make_request(), make_tools())
    assert gemini.calls == []


def test_a_configured_cost_estimator_prices_the_call():
    routed = RoutedGeneratorRunner(
        gemini_runner=FakeGenerator(provider_id="g"),
        cost_estimator=lambda decision, tokens_in, tokens_out: 0.25,
    )
    routed.run(make_request(), make_tools())
    # The fake reports no tokens, so even a configured estimator has nothing to price.
    assert routed.telemetry_log[0].to_dict()["estimated_cost"] == COST_UNAVAILABLE


def test_drain_returns_only_new_records_and_keeps_the_log():
    routed = RoutedGeneratorRunner(gemini_runner=FakeGenerator(provider_id="g"))
    routed.run(make_request(step_id="outline"), make_tools())
    first = routed.drain_telemetry()
    routed.run(make_request(step_id="draft"), make_tools())
    routed.run(make_request(step_id="draft", purpose="quality_check"), make_tools())
    second = routed.drain_telemetry()

    assert [r["stage"] for r in first] == ["outline"]
    assert [(r["stage"], r["purpose"]) for r in second] == [
        ("draft", "stage"),
        ("draft", "quality_check"),
    ]
    assert routed.drain_telemetry() == []
    assert len(routed.telemetry_log) == 3
