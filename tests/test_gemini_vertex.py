"""Exercise Gemini on Vertex AI provider protocol and refusals without credentials or network."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from lesson_engine.config import load_config
from lesson_engine.errors import GenerationError
from lesson_engine.generators import (
    FakeGenerator,
    GeminiGeneratorRunner,
    GenerationRequest,
    HarnessTools,
    build_generator_runner,
)
from lesson_engine.model_router import RoutedGeneratorRunner
from lesson_engine.sentinels import SentinelSpec


class MockFunctionCall:
    def __init__(self, name: str, args: dict[str, Any]):
        self.name = name
        self.args = args


class MockCandidate:
    def __init__(self, content: Any = None):
        self.content = content or SimpleNamespace(parts=[])


class MockResponse:
    def __init__(
        self,
        *,
        text: str = "",
        function_calls: list[MockFunctionCall] | None = None,
        prompt_tokens: int = 15,
        candidate_tokens: int = 8,
        candidates: list[Any] | None = None,
    ):
        self.text = text
        self.function_calls = function_calls
        self.candidates = [MockCandidate()] if candidates is None else candidates
        self.usage_metadata = SimpleNamespace(
            prompt_token_count=prompt_tokens,
            candidates_token_count=candidate_tokens,
        )


class MockGenAIModels:
    def __init__(self, responses: list[Any]):
        self.responses = iter(responses)
        self.calls: list[dict[str, Any]] = []

    def generate_content(self, model: str, contents: Any, config: Any) -> Any:
        self.calls.append({"model": model, "contents": contents, "config": config})
        resp = next(self.responses)
        if isinstance(resp, Exception):
            raise resp
        return resp


class MockGenAIClient:
    def __init__(self, responses: list[Any]):
        self.models = MockGenAIModels(responses)


def make_harness(spec_chain: tuple[str, ...] = ("law.md",)) -> HarnessTools:
    loader = SimpleNamespace(load_many=lambda paths: [SimpleNamespace(content="Law content")])
    return HarnessTools(spec_loader=loader, spec_chain=spec_chain, unit="u01")


def make_request(spec_chain: tuple[str, ...] = ("law.md",)) -> GenerationRequest:
    return GenerationRequest(
        step_id="draft",
        spec_chain=spec_chain,
        expected_sentinels=(SentinelSpec(name="lesson_plan", type="block"),),
        instructions="author the draft",
        context={"unit": "u01", "lesson_id": "u01-l01"},
    )


def test_gemini_config_validation():
    with pytest.raises(GenerationError, match="limits must be 1-32 calls"):
        GeminiGeneratorRunner(
            config=load_config(
                {
                    "gcp_project": "p",
                    "gcp_region": "r",
                    "gemini_max_calls": 0,
                },
                env={},
            )
        )

    with pytest.raises(GenerationError, match="limits must be integers"):
        GeminiGeneratorRunner(
            config=load_config(
                {
                    "gcp_project": "p",
                    "gcp_region": "r",
                    "gemini_max_tokens": "invalid",
                },
                env={},
            )
        )


def test_gemini_tool_loop_attestation_and_usage():
    responses = [
        MockResponse(function_calls=[MockFunctionCall("read_spec", {"relpath": "law.md"})]),
        MockResponse(function_calls=[MockFunctionCall("ledger_snapshot", {})]),
        MockResponse(
            text='<<<LESSON_SENTINEL name="lesson_plan" type="block">>>\nContent\n<<<END_LESSON_SENTINEL name="lesson_plan">>>'
        ),
    ]
    client = MockGenAIClient(responses)
    runner = GeminiGeneratorRunner(
        config=load_config(
            {
                "gcp_project": "test-p",
                "gcp_region": "us-central1",
                "gemini_model": "gemini-3.8-flash",
                "gemini_thinking_level": "HIGH",
            },
            env={},
        ),
        client=client,
    )

    tools = make_harness()
    req = make_request()
    res = runner.run(req, tools)

    assert "lesson_plan" in res.text
    assert res.provider_id == "gemini-vertex"
    assert res.usage["api_calls"] == 3
    assert res.usage["input_tokens"] == 45
    assert res.usage["output_tokens"] == 24
    assert res.usage["thinking"] == "HIGH"
    assert len(client.models.calls) == 3


def test_gemini_spec_chain_mismatch_raises():
    runner = GeminiGeneratorRunner(
        config=load_config({"gcp_project": "test-p", "gcp_region": "us-central1"}, env={}),
        client=MockGenAIClient([]),
    )
    tools = make_harness(spec_chain=("law.md",))
    req = make_request(spec_chain=("different.md",))

    with pytest.raises(GenerationError, match="spec chains differ"):
        runner.run(req, tools)


def test_gemini_lazy_client_creation():
    mock_client = MockGenAIClient(
        [
            MockResponse(function_calls=[MockFunctionCall("read_spec", {"relpath": "law.md"})]),
            MockResponse(text="final output"),
        ]
    )
    with patch("lesson_engine.generators.create_vertex_client", return_value=mock_client):
        runner = GeminiGeneratorRunner(
            config=load_config({"gcp_project": "test-p", "gcp_region": "us-central1"}, env={}),
            client=None,
        )
        tools = make_harness()
        req = make_request()
        res = runner.run(req, tools)
        assert res.text == "final output"


def test_create_vertex_client_constructs_and_handles_missing_sdk():
    import builtins
    import types

    from lesson_engine.generators import create_vertex_client

    fake_genai = types.SimpleNamespace(Client=lambda **kwargs: kwargs)
    fake_google = types.SimpleNamespace(genai=fake_genai)
    with patch.dict("sys.modules", {"google": fake_google, "google.genai": fake_genai}):
        assert create_vertex_client("proj", "us-central1") == {
            "vertexai": True,
            "project": "proj",
            "location": "us-central1",
        }

    real_import = builtins.__import__

    def _missing_genai(name, *args, **kwargs):
        if name == "google" or name.startswith("google."):
            raise ImportError("no google.genai")
        return real_import(name, *args, **kwargs)

    with (
        patch.object(builtins, "__import__", side_effect=_missing_genai),
        pytest.raises(GenerationError, match="google-genai"),
    ):
        create_vertex_client("proj", "us-central1")


def test_gemini_network_failure_raises():
    client = MockGenAIClient([RuntimeError("Connection timeout")])
    runner = GeminiGeneratorRunner(
        config=load_config({"gcp_project": "test-p", "gcp_region": "us-central1"}, env={}),
        client=client,
    )
    tools = make_harness()
    req = make_request()

    with pytest.raises(GenerationError, match="Gemini request failed"):
        runner.run(req, tools)


def test_gemini_empty_candidate_raises():
    client = MockGenAIClient([MockResponse(candidates=[])])
    runner = GeminiGeneratorRunner(
        config=load_config({"gcp_project": "test-p", "gcp_region": "us-central1"}, env={}),
        client=client,
    )
    tools = make_harness()
    req = make_request()

    with pytest.raises(GenerationError, match="empty candidate"):
        runner.run(req, tools)


def test_gemini_empty_final_text_raises():
    responses = [
        MockResponse(function_calls=[MockFunctionCall("read_spec", {"relpath": "law.md"})]),
        MockResponse(text="   "),
    ]
    client = MockGenAIClient(responses)
    runner = GeminiGeneratorRunner(
        config=load_config({"gcp_project": "test-p", "gcp_region": "us-central1"}, env={}),
        client=client,
    )
    tools = make_harness()
    req = make_request()

    with pytest.raises(GenerationError, match="empty final response"):
        runner.run(req, tools)


def test_gemini_invalid_read_spec_arguments():
    client = MockGenAIClient(
        [
            MockResponse(function_calls=[MockFunctionCall("read_spec", {"wrong_key": "val"})]),
        ]
    )
    runner = GeminiGeneratorRunner(
        config=load_config({"gcp_project": "test-p", "gcp_region": "us-central1"}, env={}),
        client=client,
    )
    tools = make_harness()
    req = make_request()

    with pytest.raises(GenerationError, match="invalid read_spec arguments"):
        runner.run(req, tools)


def test_gemini_unsupported_tool_raises():
    client = MockGenAIClient(
        [
            MockResponse(function_calls=[MockFunctionCall("unknown_tool", {})]),
        ]
    )
    runner = GeminiGeneratorRunner(
        config=load_config({"gcp_project": "test-p", "gcp_region": "us-central1"}, env={}),
        client=client,
    )
    tools = make_harness()
    req = make_request()

    with pytest.raises(GenerationError, match="unsupported tool"):
        runner.run(req, tools)


def test_gemini_refuses_when_attestation_missing():
    responses = [
        MockResponse(text="final output without reading spec"),
    ]
    client = MockGenAIClient(responses)
    runner = GeminiGeneratorRunner(
        config=load_config({"gcp_project": "test-p", "gcp_region": "us-central1"}, env={}),
        client=client,
    )
    tools = make_harness()
    req = make_request()

    with pytest.raises(GenerationError, match="finished without reading its complete spec chain"):
        runner.run(req, tools)


def test_gemini_exceeding_max_calls_raises_agent_error():
    responses = [
        MockResponse(function_calls=[MockFunctionCall("read_spec", {"relpath": "law.md"})])
        for _ in range(10)
    ]
    client = MockGenAIClient(responses)
    runner = GeminiGeneratorRunner(
        config=load_config(
            {
                "gcp_project": "test-p",
                "gcp_region": "us-central1",
                "gemini_max_calls": 3,
            },
            env={},
        ),
        client=client,
    )
    tools = make_harness()
    req = make_request()

    with pytest.raises(GenerationError, match="exceeded the per-invocation limit of 3 API calls"):
        runner.run(req, tools)


def test_build_agent_runner_modes():
    cfg = load_config({"gcp_project": "p", "gcp_region": "r"}, env={})

    assert isinstance(build_generator_runner("mock", cfg), FakeGenerator)
    assert isinstance(build_generator_runner("real", cfg), RoutedGeneratorRunner)
    assert isinstance(build_generator_runner("routed", cfg), RoutedGeneratorRunner)
    assert isinstance(build_generator_runner("gemini", cfg), GeminiGeneratorRunner)

    for retired_mode in ("claude", "unsupported_mode"):
        with pytest.raises(GenerationError, match="unknown generator mode"):
            build_generator_runner(retired_mode, cfg)


def test_gemini_response_without_usage_metadata():
    responses = [
        MockResponse(
            function_calls=[MockFunctionCall("read_spec", {"relpath": "law.md"})],
            prompt_tokens=0,
            candidate_tokens=0,
        ),
        MockResponse(
            text="Done",
            prompt_tokens=0,
            candidate_tokens=0,
        ),
    ]
    # Remove usage_metadata attribute
    responses[0].usage_metadata = None
    responses[1].usage_metadata = None

    client = MockGenAIClient(responses)
    runner = GeminiGeneratorRunner(
        config=load_config({"gcp_project": "test-p", "gcp_region": "us-central1"}, env={}),
        client=client,
    )
    tools = make_harness()
    req = make_request()
    res = runner.run(req, tools)
    assert res.text == "Done"
    assert res.usage["input_tokens"] == 0
    assert res.usage["output_tokens"] == 0


def test_gemini_unauthorized_spec_path_returns_error_to_model():
    responses = [
        MockResponse(
            function_calls=[MockFunctionCall("read_spec", {"relpath": "unauthorized.md"})]
        ),
        MockResponse(function_calls=[MockFunctionCall("read_spec", {"relpath": "law.md"})]),
        MockResponse(text="Done"),
    ]
    client = MockGenAIClient(responses)
    runner = GeminiGeneratorRunner(
        config=load_config({"gcp_project": "test-p", "gcp_region": "us-central1"}, env={}),
        client=client,
    )
    tools = make_harness()
    req = make_request()
    res = runner.run(req, tools)
    assert res.text == "Done"
    assert (
        "not in its resolved spec chain"
        in client.models.calls[1]["contents"][2].parts[0].function_response.response["result"]
    )
