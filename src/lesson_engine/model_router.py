"""Deterministic single-model router.

Implements ``docs/model-routing-policy.md`` as code:

- Gemini 3.8 Flash with high thinking is the only generation model. Every
  stage, every deterministic-gate repair and every eval-gate judge call goes to
  it (ADR 0009 retired the Claude Fable tier on 19 Sep 2026).
- A deterministic-gate repair is scoped to the one failed block: the request
  the runner sees carries that block and nothing else.
- The lesson's typed route reason (:mod:`lesson_engine.routing`) still travels
  as a typed request field and is recorded on every call. A ``route_reason``
  smuggled through ``context`` or ``params`` is rejected, so a model cannot
  reclassify its own request.
- Every call is recorded with the provider, the model the decision named, the
  model the runner is actually configured with, thinking level, stage, purpose,
  attempt, target block, scope, tokens, and a cost estimate or an explicit
  ``"unavailable"``.

The router sits below :mod:`lesson_engine.generators` in the import layering, so it
types requests structurally rather than importing ``GenerationRequest``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from .errors import GenerationError, SentinelError
from .routing import ROUTE_REASONS, ROUTE_STANDARD
from .sentinels import parse_sentinel_blocks, render_sentinel_blocks

PROVIDER_GEMINI = "google-vertex"

#: Defaults the policy names. A deployment's configured runner overrides them:
#: :class:`RoutedGeneratorRunner` builds its router from the runner's own model.
PRIMARY_GEMINI_MODEL = "gemini-3.8-flash"
GEMINI_THINKING = "high"

# Tier labels, recorded in telemetry so a reviewer can see WHY a call took the
# shape it did without re-deriving the policy.
TIER_GEMINI_PRIMARY = "gemini_primary"
TIER_GEMINI_GATE_REPAIR = "gemini_gate_repair"

SCOPE_FULL = "full_artifact"
SCOPE_BLOCK = "single_block"

PURPOSE_STAGE = "stage"
PURPOSE_REPAIR = "repair"

COST_UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class RouteDecision:
    """The routing decision code makes before any model is called."""

    provider: str
    model: str
    thinking: str
    #: The typed reason carried by the request (one of ``ROUTE_REASONS``).
    route_reason: str
    #: Which policy tier produced the decision (``TIER_*``).
    tier: str
    scope: str
    failed_block: str | None = None


@dataclass
class CallTelemetry:
    """What the run directory records about one model call."""

    provider: str
    model: str
    actual_model: str | None
    thinking: str
    stage: str
    purpose: str
    attempt: int
    route_reason: str
    tier: str
    failed_block: str | None
    scope: str
    input_tokens: int = 0
    output_tokens: int = 0
    call_count: int = 1
    estimated_cost: float | None = None
    mocked: bool = False

    @property
    def model_verified(self) -> bool:
        """True when the runner exposed its configured model and it matched."""
        return self.actual_model is not None and self.actual_model == self.model

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "actual_model": self.actual_model,
            "model_verified": self.model_verified,
            "thinking": self.thinking,
            "stage": self.stage,
            "purpose": self.purpose,
            "attempt": self.attempt,
            "route_reason": self.route_reason,
            "tier": self.tier,
            "failed_block": self.failed_block,
            "scope": self.scope,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "call_count": self.call_count,
            "estimated_cost": (
                COST_UNAVAILABLE if self.estimated_cost is None else self.estimated_cost
            ),
            "mocked": self.mocked,
        }


class ModelRouter:
    """Pure policy: structured request metadata in, :class:`RouteDecision` out."""

    def __init__(
        self,
        *,
        primary_gemini_model: str = PRIMARY_GEMINI_MODEL,
        gemini_thinking: str = GEMINI_THINKING,
    ):
        self.primary_gemini_model = primary_gemini_model
        self.gemini_thinking = gemini_thinking.lower()

    # ---- decisions -------------------------------------------------------
    def decide(self, request: Any) -> RouteDecision:
        purpose = str(getattr(request, "purpose", PURPOSE_STAGE))
        reason = self._route_reason(request)

        if purpose == PURPOSE_REPAIR:
            # A deterministic-gate repair sees only the block that failed.
            return self._gemini(
                reason,
                TIER_GEMINI_GATE_REPAIR,
                SCOPE_BLOCK,
                failed_block=self._target_block(request),
            )

        return self._gemini(reason, TIER_GEMINI_PRIMARY, SCOPE_FULL)

    # ---- helpers ---------------------------------------------------------
    @staticmethod
    def _route_reason(request: Any) -> str:
        for carrier in ("context", "params"):
            mapping = getattr(request, carrier, None) or {}
            if "route_reason" in mapping:
                raise GenerationError(
                    f"route_reason must travel as a typed request field, not in {carrier}"
                )
        reason = getattr(request, "route_reason", ROUTE_STANDARD)
        if reason not in ROUTE_REASONS:
            raise GenerationError(f"unknown route reason {reason!r}")
        return str(reason)

    @staticmethod
    def _target_block(request: Any) -> str:
        expected = tuple(getattr(request, "expected_sentinels", ()) or ())
        if len(expected) != 1:
            raise GenerationError("a repair request must name exactly one failed block")
        name = getattr(expected[0], "name", None)
        if not isinstance(name, str) or not name:
            raise GenerationError("a repair request must name exactly one failed block")
        return name

    def _gemini(
        self, reason: str, tier: str, scope: str, *, failed_block: str | None = None
    ) -> RouteDecision:
        return RouteDecision(
            provider=PROVIDER_GEMINI,
            model=self.primary_gemini_model,
            thinking=self.gemini_thinking,
            route_reason=reason,
            tier=tier,
            scope=scope,
            failed_block=failed_block,
        )


CostEstimator = Callable[[RouteDecision, int, int], float | None]


class RoutedGeneratorRunner:
    """A ``GeneratorRunner`` that sends every call to Gemini by policy.

    The router is built from the runner's own configured model unless one is
    supplied, and every dispatch re-checks that the runner about to be called
    is configured with the model and thinking level the decision named. A
    runner that exposes no ``model`` (the fakes) is dispatched but recorded as
    unverified. Repairs reach the runner scoped to their one failed block, and
    each call leaves a telemetry record for the run directory.
    """

    provider_id = "routed-router"

    def __init__(
        self,
        *,
        gemini_runner: Any,
        router: ModelRouter | None = None,
        cost_estimator: CostEstimator | None = None,
    ):
        self.gemini_runner = gemini_runner
        self.router = router or ModelRouter(
            primary_gemini_model=str(getattr(gemini_runner, "model", PRIMARY_GEMINI_MODEL)),
            gemini_thinking=str(getattr(gemini_runner, "thinking_level", GEMINI_THINKING)),
        )
        self.cost_estimator = cost_estimator
        #: Every call this runner has made, oldest first. Never cleared.
        self.telemetry_log: list[CallTelemetry] = []
        self._drained = 0

    def run(self, request: Any, tools: Any) -> Any:
        decision = self.router.decide(request)
        runner = self.gemini_runner
        actual_model = self._verify_runner(decision, runner)
        routed_request = self._scope_request(request, decision)

        result = runner.run(routed_request, tools)

        usage = dict(getattr(result, "usage", {}) or {})
        in_tokens = int(usage.get("input_tokens", 0) or 0)
        out_tokens = int(usage.get("output_tokens", 0) or 0)
        calls = int(usage.get("api_calls", 1) or 1)
        cost = (
            self.cost_estimator(decision, in_tokens, out_tokens)
            if self.cost_estimator is not None and (in_tokens or out_tokens)
            else None
        )

        telemetry = CallTelemetry(
            provider=decision.provider,
            model=decision.model,
            actual_model=actual_model,
            thinking=decision.thinking,
            stage=str(getattr(request, "step_id", "")),
            purpose=str(getattr(request, "purpose", PURPOSE_STAGE)),
            attempt=int(getattr(request, "attempt", 1)),
            route_reason=decision.route_reason,
            tier=decision.tier,
            failed_block=decision.failed_block,
            scope=decision.scope,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            call_count=calls,
            estimated_cost=cost,
            mocked=bool(getattr(result, "mocked", False)),
        )
        self.telemetry_log.append(telemetry)

        usage["routing"] = telemetry.to_dict()
        object.__setattr__(result, "usage", usage)
        return result

    def drain_telemetry(self) -> list[dict[str, Any]]:
        """Records made since the last drain, for the run directory."""
        fresh = self.telemetry_log[self._drained :]
        self._drained = len(self.telemetry_log)
        return [record.to_dict() for record in fresh]

    @staticmethod
    def _verify_runner(decision: RouteDecision, runner: Any) -> str | None:
        """The runner's configured model, checked against the decision."""
        actual = getattr(runner, "model", None)
        if actual is None:
            return None
        actual_model = str(actual)
        if actual_model != decision.model:
            raise GenerationError(
                f"router selected {decision.model!r} on {decision.provider} but the "
                f"runner is configured for {actual_model!r}; refusing to call a model "
                "the decision did not name"
            )
        thinking = getattr(runner, "thinking_level", None)
        if thinking is not None and str(thinking).lower() != decision.thinking:
            raise GenerationError(
                f"router selected thinking {decision.thinking!r} but the runner is "
                f"configured for {str(thinking).lower()!r}"
            )
        return actual_model

    @staticmethod
    def _scope_request(request: Any, decision: RouteDecision) -> Any:
        if decision.scope != SCOPE_BLOCK:
            return request
        try:
            blocks = parse_sentinel_blocks(request.current_output)
        except SentinelError as exc:
            raise GenerationError("cannot isolate the failed repair block") from exc
        if decision.failed_block is None:  # pragma: no cover - decide() always sets it
            raise GenerationError("single-block routing requires a failed block name")
        block = blocks.get(decision.failed_block)
        if block is None:
            raise GenerationError(f"failed block {decision.failed_block!r} is absent from the artifact")
        return replace(
            request,
            current_output=render_sentinel_blocks([block]),
            inputs={},
        )


__all__ = [
    "COST_UNAVAILABLE",
    "PRIMARY_GEMINI_MODEL",
    "PROVIDER_GEMINI",
    "SCOPE_BLOCK",
    "SCOPE_FULL",
    "TIER_GEMINI_GATE_REPAIR",
    "TIER_GEMINI_PRIMARY",
    "CallTelemetry",
    "ModelRouter",
    "RouteDecision",
    "RoutedGeneratorRunner",
]
