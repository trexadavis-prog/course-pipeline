"""One behavioural contract every ``GeneratorRunner`` must satisfy.

The Gemini adapter is exercised through an offline protocol double. It makes
the same tool calls that the provider would make, so this suite verifies the
shared harness contract without credentials, network access, or model spend.

Deliberately NOT asserted here: that a runner emits exactly the sentinels it was
asked for. A real model sometimes will not, and catching that is the gate
suite's job, not the runner interface's. Only invariants a real implementation
must honour belong in this file.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

import pytest

from lesson_engine.config import load_config
from lesson_engine.errors import GenerationError
from lesson_engine.generators import (
    FakeGenerator,
    GeminiGeneratorRunner,
    GenerationRequest,
    GenerationResult,
    GeneratorRunner,
    HarnessTools,
)
from lesson_engine.sentinels import SentinelSpec

#: Every runner the harness can be wired with. Add new implementations here and
#: the whole contract below applies to them without further edits.
RUNNER_TYPES: tuple[type, ...] = (FakeGenerator, GeminiGeneratorRunner)

#: Runners that answer without calling a model, and must therefore report
#: ``mocked=True``. A runner that reached a real model while claiming to be
#: mocked would make the run directory understate spend, silently.
OFFLINE_RUNNERS: frozenset[type] = frozenset({FakeGenerator})

CHAIN = ("skills/draft/SKILL.md", "skills/draft/P2.md", "specs/all-phases/cleanup.md")

SPECS = (
    SentinelSpec(name="lesson_draft", type="lesson", durable=True),
    SentinelSpec(name="key_terms", type="list", commitment_type="vocabulary"),
)


@dataclass(frozen=True)
class _Doc:
    """Minimal stand-in for ``SpecDoc``: the harness reads only ``content``."""

    content: str


class _StubLoader:
    """Serves any path in the chain and records what was asked for.

    Structural, like the real seam -- ``HarnessTools`` takes whichever loader the
    run resolved and never imports one.
    """

    def __init__(self) -> None:
        self.requested: list[str] = []

    def load_many(self, relpaths: tuple[str, ...] | list[str]) -> Sequence[_Doc]:
        self.requested.extend(relpaths)
        return [_Doc(content=f"# {path}\n\nbody of {path}\n") for path in relpaths]


class _ToolBlock(SimpleNamespace):
    def model_dump(self, **_: Any) -> dict[str, Any]:
        return vars(self)


class _ContractGeminiClient:
    """Read each requested spec, then return a small final artifact."""

    models: _ContractGeminiClient

    def __init__(self) -> None:
        self.models = self

    def generate_content(self, **kwargs: Any) -> SimpleNamespace:
        contents = kwargs.get("contents", [])
        completed_tools = sum(
            1
            for content in contents
            if getattr(content, "role", None) == "user"
            for part in getattr(content, "parts", [])
            if getattr(part, "function_response", None) is not None
        )
        candidate = SimpleNamespace(content=SimpleNamespace(parts=[]))
        if completed_tools < len(CHAIN):
            fc = SimpleNamespace(
                name="read_spec",
                args={"relpath": CHAIN[completed_tools]},
            )
            return SimpleNamespace(
                candidates=[candidate],
                function_calls=[fc],
                text=None,
                usage_metadata=SimpleNamespace(prompt_token_count=1, candidates_token_count=1),
            )
        else:
            return SimpleNamespace(
                candidates=[candidate],
                function_calls=[],
                text="contract artifact",
                usage_metadata=SimpleNamespace(prompt_token_count=1, candidates_token_count=1),
            )


def _build_runner(runner_type: type) -> GeneratorRunner:
    if runner_type is FakeGenerator:
        return FakeGenerator()
    if runner_type is GeminiGeneratorRunner:
        config = load_config(
            {
                "gcp_project": "contract-project",
                "gcp_region": "contract-region",
                "gemini_model": "gemini-3.8-flash",
            },
            env={},
        )
        return GeminiGeneratorRunner(config=config, client=_ContractGeminiClient())
    raise AssertionError(f"No contract constructor for {runner_type.__name__}")


def make_request(**overrides: Any) -> GenerationRequest:
    data: dict[str, Any] = {
        "step_id": "draft",
        "spec_chain": CHAIN,
        "expected_sentinels": SPECS,
        "instructions": "author the draft",
        "context": {"lesson_id": "u01-l01", "unit": "unit-1"},
    }
    data.update(overrides)
    return GenerationRequest(**data)


def make_tools(loader: _StubLoader | None = None) -> HarnessTools:
    return HarnessTools(
        spec_loader=loader or _StubLoader(),
        spec_chain=CHAIN,
        unit="unit-1",
    )


@pytest.fixture(params=RUNNER_TYPES, ids=lambda runner_type: runner_type.__name__)
def runner(request: pytest.FixtureRequest) -> GeneratorRunner:
    built = _build_runner(request.param)
    assert isinstance(built, GeneratorRunner)
    return built


# ---- the contract itself ---------------------------------------------------


def test_provider_id_is_a_non_empty_string(runner: GeneratorRunner) -> None:
    """The run directory keys agent metadata on this; blank makes runs unattributable."""
    assert isinstance(runner.provider_id, str)
    assert runner.provider_id.strip()


def test_run_returns_an_agent_result(runner: GeneratorRunner) -> None:
    result = runner.run(make_request(), make_tools())
    assert isinstance(result, GenerationResult)
    assert isinstance(result.text, str)
    assert result.text


def test_result_is_attributed_to_the_runner(runner: GeneratorRunner) -> None:
    result = runner.run(make_request(), make_tools())
    assert result.provider_id == runner.provider_id


def test_result_echoes_the_request_fingerprint(runner: GeneratorRunner) -> None:
    """The fingerprint ties a stored output back to the spawn that produced it.

    A runner that drops or invents one breaks the audit trail without breaking
    anything visible at the time.
    """
    request = make_request()
    result = runner.run(request, make_tools())
    assert result.request_fingerprint == request.fingerprint


def test_the_whole_spec_chain_is_read_in_full(runner: GeneratorRunner) -> None:
    """CLAUDE.md's first non-negotiable: load the real spec in full, every run.

    ``missing_attestations`` is what the step runner checks afterwards, so an
    agent that skims must be visible here rather than merely producing worse
    output.
    """
    tools = make_tools()
    runner.run(make_request(), tools)
    assert tools.missing_attestations() == ()


def test_nothing_outside_the_chain_is_read(runner: GeneratorRunner) -> None:
    """The harness decides what an agent may consume, so reads are chain-only."""
    loader = _StubLoader()
    tools = make_tools(loader)
    runner.run(make_request(), tools)
    assert set(loader.requested) <= set(CHAIN)
    assert tools.attested <= set(CHAIN)


def test_the_request_is_not_mutated(runner: GeneratorRunner) -> None:
    """``GenerationRequest`` is frozen, but the mappings inside it are not."""
    request = make_request()
    before = request.to_dict()
    runner.run(request, make_tools())
    assert request.to_dict() == before
    assert request.fingerprint == before["fingerprint"]


def test_mocked_flag_tells_the_truth(runner: GeneratorRunner) -> None:
    """Cost accounting reads this flag."""
    result = runner.run(make_request(), make_tools())
    assert isinstance(result.mocked, bool)
    assert result.mocked is (type(runner) in OFFLINE_RUNNERS)


def test_repeated_spawns_stay_attributable(runner: GeneratorRunner) -> None:
    """Output text may differ between runs -- a real model is not deterministic.

    The attribution attached to it may not.
    """
    request = make_request()
    first = runner.run(request, make_tools())
    second = runner.run(request, make_tools())
    assert first.request_fingerprint == second.request_fingerprint == request.fingerprint
    assert first.provider_id == second.provider_id


def test_a_path_outside_the_chain_is_refused_by_the_tools(runner: GeneratorRunner) -> None:
    """The refusal belongs to the harness, not to any runner's good behaviour."""
    tools = make_tools()
    with pytest.raises(GenerationError, match="not in its resolved"):
        tools.read_spec("specs/somewhere/else.md")
