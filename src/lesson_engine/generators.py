"""The generator seam: how the harness invokes the stateless generator that produces the words.

The core principle: **code decides when and whether something runs;
stateless generators decide what the words are.** The harness never assembles a
freeform prompt and never cedes control to a model. It invokes one generator per
stage through :class:`GeneratorRunner`, handing it the stage's skill folder, its
typed inputs (by name, never position), and the resolved SHA-stamped spec chain
-- then verifies what came back.

Two invariants live here rather than in any skill's prose:

* **Harness tools are the only paths by which a generator reads its spec context.**
  :class:`HarnessTools` serves spec files and a read-only ledger snapshot.
  A generator never holds a DB handle, and it cannot read a file the resolved
  chain does not name.
* **"Spec loaded in full" is verified, never trusted.** Every full-file read
  through the tools is recorded. The runner checks the attestation covers the
  ENTIRE resolved spec chain -- SKILL.md, the applicable override file(s), and
  every file under ``spec/`` -- before the stage's output is accepted. A
  missing attestation is a hard stop, not a warning.

The production adapter calls Gemini through Vertex AI. Hosting the harness is a
separate deployment decision. :class:`FakeGenerator` is deterministic -- identical
requests produce byte-identical output -- so the whole pipeline remains
testable with zero API spend, no network, and no credentials.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from .errors import GenerationError, SpecSourceError
from .fake_payloads import FakePayloads
from .routing import ROUTE_REASONS, ROUTE_STANDARD
from .sentinels import (
    SentinelBlock,
    SentinelSpec,
    render_sentinel_blocks,
)


@dataclass(frozen=True)
class GenerationRequest:
    """One generator call. ``purpose`` separates stage authoring from repair passes.

    Everything here is structured data, not an assembled prompt. The generator's
    behaviour comes from its skill folder (``skill_dir`` + ``spec_chain``);
    ``instructions`` carries only the per-call task -- violations quoted back
    for a repair, the judgment rules under evaluation -- never a template.
    """

    step_id: str
    purpose: str = "stage"
    #: The stage's skill folder (e.g. ``skills/draft``), when the registry row
    #: routes to one. ``None`` for rows still on explicit spec_docs.
    skill_dir: str | None = None
    #: The resolved spec chain, in precedence order. The generator must read
    #: every file in it, in full, through the harness tools.
    spec_chain: tuple[str, ...] = field(default_factory=tuple)
    #: Typed inputs from prior stages, by name. Never positional.
    inputs: Mapping[str, SentinelBlock] = field(default_factory=dict)
    expected_sentinels: tuple[SentinelSpec, ...] = field(default_factory=tuple)
    #: The per-call task: repair violations quoted verbatim, judgment rules, etc.
    instructions: str = ""
    #: For repair passes: the artifact as it currently stands.
    current_output: str = ""
    #: For judgment passes: the rules under evaluation, as plain mappings
    #: (id, title, tier, body).
    rules: tuple[Mapping[str, Any], ...] = field(default_factory=tuple)
    attempt: int = 1
    params: Mapping[str, Any] = field(default_factory=dict)
    context: Mapping[str, Any] = field(default_factory=dict)
    #: Typed model-routing reason (``lesson_engine.routing.ROUTE_REASONS``).
    #: This is the ONLY channel by which a reason reaches the router; the
    #: router rejects a ``route_reason`` smuggled through ``context`` or
    #: ``params``, so nothing a model writes can promote its own request.
    route_reason: str = ROUTE_STANDARD

    def __post_init__(self) -> None:
        if self.route_reason not in ROUTE_REASONS:
            raise GenerationError(
                f"unknown route reason {self.route_reason!r}; expected one of "
                f"{', '.join(sorted(ROUTE_REASONS))}"
            )

    @property
    def fingerprint(self) -> str:
        """Stable hash of everything that could change the output."""
        digest = hashlib.sha256()
        for part in (
            self.step_id,
            self.purpose,
            str(self.attempt),
            self.route_reason,
            self.skill_dir or "",
            ",".join(self.spec_chain),
            ",".join(sorted(self.inputs)),
            ",".join(s.name for s in self.expected_sentinels),
            self.instructions,
            self.current_output,
            ",".join(str(rule.get("id", "")) for rule in self.rules),
            repr(sorted(self.params.items())),
        ):
            digest.update(part.encode("utf-8"))
            digest.update(b"\x00")
        return digest.hexdigest()

    def to_dict(self) -> dict[str, Any]:
        """What the run directory records about this generator call."""
        return {
            "step_id": self.step_id,
            "purpose": self.purpose,
            "skill_dir": self.skill_dir,
            "spec_chain": list(self.spec_chain),
            "inputs": sorted(self.inputs),
            "expected_sentinels": [s.name for s in self.expected_sentinels],
            "instructions": self.instructions,
            "rules": [str(rule.get("id", "")) for rule in self.rules],
            "attempt": self.attempt,
            "route_reason": self.route_reason,
            "fingerprint": self.fingerprint,
        }


@dataclass(frozen=True)
class GenerationResult:
    text: str
    provider_id: str
    mocked: bool = False
    usage: Mapping[str, Any] = field(default_factory=dict)
    request_fingerprint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "mocked": self.mocked,
            "usage": dict(self.usage),
            "request_fingerprint": self.request_fingerprint,
            "chars": len(self.text),
        }


class SpecDocLike(Protocol):
    """The only attribute the harness reads off a loaded spec.

    Declared read-only on purpose: the real ``SpecDoc`` is a frozen
    dataclass, and a bare ``content: str`` member would demand a settable
    attribute it cannot offer.
    """

    @property
    def content(self) -> str: ...


class SpecLoaderLike(Protocol):
    """Structural, not nominal: the harness is wired with whichever loader the
    run resolved (local, GitHub, or a test double) and must not import one.
    """

    def load_many(self, relpaths: tuple[str, ...] | list[str]) -> Sequence[SpecDocLike]: ...


class LedgerReaderLike(Protocol):
    """Read side only. There is deliberately no write method to describe."""

    def snapshot(self, unit: str) -> Mapping[str, Any]: ...


class GeneratorConfigLike(Protocol):
    """The small configuration surface needed by a model adapter."""

    def get(self, key: str, default: Any = None) -> Any: ...

    def require(self, key: str, *, why: str) -> Any: ...


class HarnessTools:
    """The only paths by which a generator reads its spec and ledger context.

    * :meth:`read_spec` serves a file from the resolved chain and records the
      full read -- the attestation the runner later verifies. A path outside
      the chain is refused: the harness decides what a generator may consume.
    * :meth:`ledger_snapshot` is a read-only view of the unit's commitments.
      There is no write method here. Ledger writes belong to the single
      Writer, after gates pass, and no generator ever holds it.
    """

    def __init__(
        self,
        *,
        spec_loader: SpecLoaderLike | None = None,
        spec_chain: Sequence[str] = (),
        ledger_reader: LedgerReaderLike | None = None,
        unit: str = "",
    ):
        self._spec_loader = spec_loader
        self.spec_chain = tuple(spec_chain)
        self._ledger_reader = ledger_reader
        self.unit = unit
        #: relpaths the generator has read IN FULL through this tool.
        self.attested: set[str] = set()

    def read_spec(self, relpath: str) -> str:
        if relpath not in self.spec_chain:
            raise GenerationError(
                f"generator asked to read {relpath!r}, which is not in its resolved "
                f"spec chain {list(self.spec_chain)}; the harness serves only "
                "the chain"
            )
        if self._spec_loader is None:
            raise GenerationError("no spec loader wired into the harness tools")
        try:
            doc = self._spec_loader.load_many([relpath])[0]
        except SpecSourceError:
            raise
        self.attested.add(relpath)
        return doc.content

    def ledger_snapshot(self) -> Mapping[str, Any]:
        if self._ledger_reader is None:
            return {"unit": self.unit, "by_type": {}}
        return self._ledger_reader.snapshot(self.unit)

    def missing_attestations(self) -> tuple[str, ...]:
        """Chain files the generator did NOT read in full. Empty means attested."""
        return tuple(sorted(set(self.spec_chain) - self.attested))


@runtime_checkable
class GeneratorRunner(Protocol):
    """The one interface the harness uses to invoke a stage generator."""

    provider_id: str

    def run(self, request: GenerationRequest, tools: HarnessTools) -> GenerationResult: ...


@runtime_checkable
class TelemetrySource(Protocol):
    """A generator runner that records per-call routing telemetry.

    The step runner drains it after every stage and writes the records to
    ``stages/<slug>/model_calls.json``, so the run directory says which
    provider and model handled each call, at what thinking level, for which
    block, and what it is estimated to have cost.
    """

    def drain_telemetry(self) -> list[dict[str, Any]]: ...


class FakeGenerator:
    """Deterministic offline generator.

    Reads every file in the request's spec chain through the harness tools
    (so a well-behaved run attests cleanly), then emits exactly the sentinels
    the caller declared, with payloads derived from the request fingerprint.
    Knobs for tests:

    * ``omit_on_first_attempt`` -- stages whose first attempt drops a required
      sentinel, so the repair path can be exercised.
    * ``scripted`` -- verbatim output for a stage, for tests that need exact text.
    * ``skip_reads`` -- chain files the generator "forgets" to read, per stage, so
      the attestation hard stop can be exercised. A real generator that skims is
      indistinguishable from this.
    """

    def __init__(
        self,
        *,
        provider_id: str = "fake-generator",
        scripted: Mapping[str, str] | None = None,
        omit_on_first_attempt: Mapping[str, Sequence[str]] | None = None,
        skip_reads: Mapping[str, Sequence[str]] | None = None,
    ):
        self.provider_id = provider_id
        self.scripted = dict(scripted or {})
        self.omit_on_first_attempt = {k: tuple(v) for k, v in (omit_on_first_attempt or {}).items()}
        self.skip_reads = {k: tuple(v) for k, v in (skip_reads or {}).items()}
        self.calls: list[GenerationRequest] = []
        self._payloads = FakePayloads()

    def _judgment_reply(self, request: GenerationRequest) -> str:
        """One PASS line per rule the request carries.

        The fake cannot judge anything; what it can do is answer in the SHAPE
        the quality check parses, so the quality-check step is exercised end to
        end without an API call. A fake that answered in prose would be
        indistinguishable from a real judge having a bad day, and every mocked
        run would escalate.
        """
        return "\n".join(f'{rule.get("id")}: PASS: "fake evidence"' for rule in request.rules)

    def _echo_reply(self, request: GenerationRequest) -> str | None:
        """Return the requested blocks unchanged.

        A real repair that finds nothing to fix returns the text it was given,
        and so does this. Returning freshly generated fake payloads instead
        would look like a repair that rewrote the whole lesson rather than the
        one block it was asked for.
        """
        if not request.current_output:
            return None
        from .errors import SentinelError
        from .sentinels import parse_sentinel_blocks

        try:
            blocks = parse_sentinel_blocks(request.current_output)
        except SentinelError:  # pragma: no cover - defensive
            return None
        wanted = [spec.name for spec in request.expected_sentinels]
        keep = [blocks[name] for name in wanted if name in blocks] or list(blocks.values())
        return render_sentinel_blocks(keep) + "\n" if keep else None

    # ---- the one entry point -------------------------------------------
    def run(self, request: GenerationRequest, tools: HarnessTools) -> GenerationResult:
        self.calls.append(request)

        # A well-behaved generator loads its law in full, every run. The skips
        # are a test knob standing in for a generator that did not.
        skipped = set(self.skip_reads.get(request.step_id, ()))
        for relpath in request.spec_chain:
            if relpath not in skipped:
                tools.read_spec(relpath)

        if request.purpose == "quality_check":
            # A judgment pass answered one line per rule; the quality check's rules
            # are its criteria. The fake passes them all.
            return GenerationResult(
                text=self._judgment_reply(request),
                provider_id=self.provider_id,
                mocked=True,
                request_fingerprint=request.fingerprint,
            )

        if request.purpose == "repair":
            echoed = self._echo_reply(request)
            if echoed is not None:
                return GenerationResult(
                    text=echoed,
                    provider_id=self.provider_id,
                    mocked=True,
                    request_fingerprint=request.fingerprint,
                )

        if request.step_id in self.scripted and request.purpose == "stage":
            return GenerationResult(
                text=self.scripted[request.step_id],
                provider_id=self.provider_id,
                mocked=True,
                request_fingerprint=request.fingerprint,
            )

        omitted: tuple[str, ...] = ()
        if request.attempt == 1 and request.purpose == "stage":
            omitted = self.omit_on_first_attempt.get(request.step_id, ())

        blocks = [
            SentinelBlock(
                name=spec.name,
                type=spec.type,
                payload=self._payloads.payload(spec, request),
                durable_block_id=(f"blk-{request.step_id}-{spec.name}" if spec.durable else None),
            )
            for spec in request.expected_sentinels
            if spec.name not in omitted
        ]

        preamble = f"Fake {request.purpose} output for stage `{request.step_id}`.\n\n"
        return GenerationResult(
            text=preamble + render_sentinel_blocks(blocks) + "\n",
            provider_id=self.provider_id,
            mocked=True,
            usage={"input_tokens": 0, "output_tokens": 0},
            request_fingerprint=request.fingerprint,
        )


def create_vertex_client(project: str, region: str) -> Any:
    """Optional Vertex GenAI SDK setup; credentials use Google's default identity chain."""
    try:
        from google import genai
    except ImportError:
        raise GenerationError("Install Google GenAI support with: uv add google-genai") from None
    return genai.Client(vertexai=True, project=project, location=region)


class GeminiGeneratorRunner:
    """Gemini on Vertex AI, with bounded calls, high thinking, and harness-only tools.

    The client is created lazily: construction checks configuration but does
    not authenticate or contact Google.
    """

    provider_id = "gemini-vertex"

    def __init__(self, *, config: GeneratorConfigLike, client: Any = None):
        self.project = str(config.require("gcp_project", why="Gemini on Vertex AI"))
        self.region = str(config.require("gcp_region", why="Gemini on Vertex AI"))
        self.model = str(config.get("gemini_model", "gemini-3.8-flash"))
        self.thinking_level = str(config.get("gemini_thinking_level", "HIGH")).upper()
        try:
            self.max_calls = int(config.get("gemini_max_calls", 8))
            self.max_tokens = int(config.get("gemini_max_tokens", 32768))
        except (TypeError, ValueError):
            raise GenerationError("Gemini call and token limits must be integers") from None
        if not 1 <= self.max_calls <= 32 or not 1 <= self.max_tokens <= 65536:
            raise GenerationError("Gemini limits must be 1-32 calls and 1-65536 output tokens")
        self._client = client

    def run(self, request: GenerationRequest, tools: HarnessTools) -> GenerationResult:
        if tuple(request.spec_chain) != tools.spec_chain:
            raise GenerationError("request and harness spec chains differ")
        if self._client is None:
            self._client = create_vertex_client(self.project, self.region)

        from google.genai import types

        read_spec_func = types.FunctionDeclaration(
            name="read_spec",
            description="Read one complete authorized specification file from spec_chain.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={"relpath": types.Schema(type=types.Type.STRING)},
                required=["relpath"],
            ),
        )
        ledger_func = types.FunctionDeclaration(
            name="ledger_snapshot",
            description="Read this unit's existing commitments.",
            parameters=types.Schema(
                type=types.Type.OBJECT,
                properties={},
            ),
        )
        genai_tools: list[Any] = [types.Tool(function_declarations=[read_spec_func, ledger_func])]

        thinking_level_enum = getattr(
            types.ThinkingLevel, self.thinking_level, types.ThinkingLevel.HIGH
        )

        expected_names = [s.name for s in request.expected_sentinels]
        expected_desc_lines = []
        for s in request.expected_sentinels:
            desc = f'- name="{s.name}" (type="{s.type}", required={s.required})'
            if s.durable:
                desc += f' [DURABLE: opening tag MUST include attribute durable_block_id="blk-{request.step_id}-{s.name}"]'
            expected_desc_lines.append(desc)
        expected_desc = "\n".join(expected_desc_lines)
        if request.purpose == "repair":
            task_intro = (
                f"You are repairing failed output for step '{request.step_id}'. "
                f"Fix ONLY the target block ({', '.join(expected_names)}) according to the violations provided."
            )
            format_instruction = (
                "MANDATORY OUTPUT FORMAT:\n"
                "1. Output ONLY the repaired sentinel block. No introductory text, no conversational filler, "
                "and no markdown code fence wrappers (```) around sentinel markers.\n"
                "2. The block must strictly use this syntax:\n"
                '<<<LESSON_SENTINEL name="NAME" type="TYPE">>>\n'
                "CONTENT\n"
                '<<<END_LESSON_SENTINEL name="NAME">>>\n'
                'NOTE: If the block is durable, opening tag MUST include durable_block_id: '
                '<<<LESSON_SENTINEL name="NAME" type="TYPE" durable_block_id="blk-<step_id>-<name>">>>\n\n'
                "3. Any JSON sentinel block representing option banks (e.g. gospel_bridge_options, break_proposals) "
                'must be a valid JSON object: {"options": [{"id": "...", ...}]} with a unique "id" for each option.\n\n'
                f"You must emit block: {', '.join(expected_names)}"
            )
            spec_protocol = (
                "SPEC PROTOCOL:\n"
                "The spec chain has already been loaded for this stage. You may call `read_spec` "
                "or `ledger_snapshot` only if needed to resolve the violation, or proceed directly "
                "to emitting the repaired sentinel block.\n\n"
            )
        elif request.purpose == "quality_check":
            task_intro = (
                "You are a quality check judge evaluating a stage output against criteria rubrics. "
            )
            format_instruction = (
                "MANDATORY OUTPUT FORMAT:\n"
                "For judgment requests, follow the exact verdict-line format in the request instructions. "
                "Output one line per criterion: CRITERION_ID: PASS or CRITERION_ID: FAIL reason."
            )
            spec_protocol = ""
        else:
            task_intro = (
                f"You are executing stage '{request.step_id}' in the lesson authoring engine. "
                "You MUST generate ALL required sentinel blocks in full."
            )
            format_instruction = (
                "MANDATORY OUTPUT FORMAT:\n"
                "1. Output ONLY sentinel blocks. No conversational introductory text, no pleasantries, "
                "and no markdown code fence wrappers (```) around sentinel markers.\n"
                "2. Every block must use this exact syntax:\n"
                '<<<LESSON_SENTINEL name="NAME" type="TYPE">>>\n'
                "CONTENT\n"
                '<<<END_LESSON_SENTINEL name="NAME">>>\n'
                'NOTE: If a sentinel is durable (marked [DURABLE] in the expected list), its opening tag MUST include '
                'durable_block_id="blk-<step_id>-<name>".\n\n'
                "3. Any JSON sentinel block representing option banks (e.g. gospel_bridge_options, break_proposals) "
                'must be a valid JSON object: {"options": [{"id": "...", ...}]} with a unique "id" for each option.\n\n'
                f"EXPECTED SENTINEL BLOCKS:\n{expected_desc}\n\n"
                f"You MUST emit each of the expected sentinel blocks listed above ({', '.join(expected_names)})."
            )
            spec_protocol = (
                "MANDATORY SPEC PROTOCOL:\n"
                "1. You MUST call `read_spec` for every file in `spec_chain` before producing final output. "
                "Call `read_spec` only for paths listed in `spec_chain`.\n"
                "2. If `ledger_snapshot` is present, call it to inspect commitments.\n\n"
            )

        system_instruction = (
            f"{task_intro}\n\n"
            f"{spec_protocol}"
            f"{format_instruction}"
        )

        payload = {
            **request.to_dict(),
            "inputs": {name: block.to_dict() for name, block in request.inputs.items()},
            "expected_sentinels": [
                {
                    "name": spec.name,
                    "type": spec.type,
                    "required": spec.required,
                    "allow_empty": spec.allow_empty,
                    "description": spec.description,
                    "durable": spec.durable,
                    "durable_block_id": (
                        f"blk-{request.step_id}-{spec.name}" if spec.durable else None
                    ),
                }
                for spec in request.expected_sentinels
            ],
            "context": dict(request.context),
            "current_output": request.current_output,
            "rules": [dict(rule) for rule in request.rules],
        }

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=genai_tools,
            max_output_tokens=self.max_tokens,
            thinking_config=types.ThinkingConfig(thinking_level=thinking_level_enum),
        )

        contents: list[Any] = [
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=json.dumps(payload, ensure_ascii=False))],
            )
        ]

        usage: dict[str, Any] = {
            "provider": "google-vertex",
            "model": self.model,
            "region": self.region,
            "thinking": self.thinking_level,
            "api_calls": 0,
            "input_tokens": 0,
            "output_tokens": 0,
        }

        for _ in range(self.max_calls):
            try:
                response = self._client.models.generate_content(
                    model=self.model,
                    contents=contents,
                    config=config,
                )
            except Exception as exc:
                raise GenerationError(f"Gemini request failed ({type(exc).__name__})") from None

            usage["api_calls"] += 1
            if getattr(response, "usage_metadata", None):
                usage["input_tokens"] += (
                    getattr(response.usage_metadata, "prompt_token_count", 0) or 0
                )
                usage["output_tokens"] += (
                    getattr(response.usage_metadata, "candidates_token_count", 0) or 0
                )

            candidate = response.candidates[0] if getattr(response, "candidates", None) else None
            if not candidate or not candidate.content:
                finish_reason = getattr(candidate, "finish_reason", None)
                raise GenerationError(f"Gemini returned an empty candidate (finish_reason={finish_reason})")
            finish_reason = getattr(candidate, "finish_reason", None)
            if finish_reason and "MAX_TOKENS" in str(finish_reason):
                raise GenerationError(
                    f"Gemini output truncated: reached max_output_tokens limit ({self.max_tokens}). "
                    "Increase gemini_max_tokens in configuration."
                )

            function_calls = getattr(response, "function_calls", None)
            if not function_calls:
                if request.purpose != "repair" and tools.missing_attestations():
                    raise GenerationError("Gemini finished without reading its complete spec chain")
                text = getattr(response, "text", "") or ""
                if not text.strip():
                    raise GenerationError("Gemini returned an empty final response")
                return GenerationResult(
                    text=text,
                    provider_id=self.provider_id,
                    usage=usage,
                    request_fingerprint=request.fingerprint,
                )

            contents.append(candidate.content)

            response_parts: list[Any] = []
            for call in function_calls:
                call_args = getattr(call, "args", {}) or {}
                if getattr(call, "name", "") == "read_spec" and isinstance(call_args, dict):
                    path = call_args.get("relpath")
                    if not isinstance(path, str) or set(call_args) != {"relpath"}:
                        raise GenerationError("invalid read_spec arguments")
                    try:
                        result_str = tools.read_spec(path)
                    except GenerationError as err:
                        result_str = f"Error: {err}"
                elif getattr(call, "name", "") == "ledger_snapshot" and not call_args:
                    result_str = json.dumps(tools.ledger_snapshot(), ensure_ascii=False)
                else:
                    raise GenerationError("Gemini requested an unsupported tool or arguments")
                response_parts.append(
                    types.Part.from_function_response(
                        name=call.name,
                        response={"result": result_str},
                    )
                )

            contents.append(types.Content(role="user", parts=response_parts))

        raise GenerationError(f"Gemini exceeded the per-invocation limit of {self.max_calls} API calls")


def build_generator_runner(mode: str, config: GeneratorConfigLike) -> GeneratorRunner:
    """Factory used by the CLI. ``mock`` needs no credentials and no network."""
    if mode == "mock":
        return FakeGenerator()
    if mode in ("real", "routed"):
        from .model_router import RoutedGeneratorRunner

        return RoutedGeneratorRunner(gemini_runner=GeminiGeneratorRunner(config=config))
    if mode == "gemini":
        return GeminiGeneratorRunner(config=config)
    raise GenerationError(f"unknown generator mode {mode!r} (expected 'mock' or 'real')")
