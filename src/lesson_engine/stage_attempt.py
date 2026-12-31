"""Stage Attempt: policy-neutral mechanics shared by the runners.

Exactly two operations live here:

- :func:`prepare_stage_attempt` — resolve the spec chain, load the docs,
  extract the declared inputs, and build the harness tools for ONE
  stage-agent invocation.
- :func:`interpret_stage_response` — verify the full-load attestation and
  parse the agent's text into typed sentinel blocks.

Both return discriminated result types. Problems are returned as typed
values, never raised and never pre-judged: what a missing spec doc or an
unparseable response *means* is runner policy. The StepRunner re-raises the
carried cause / fails the stage; the LadderRunner hard-stops, escalates, or
feeds the failure to its repair rung. Runners own pre-flight handling,
budgets, retries, escalation, and final outcome translation —
none of that belongs in this module, and none of it may creep in.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from .curriculum import SpecLayer
from .errors import SentinelContractError, SentinelError, SpecSourceError
from .gates.protocol import GateFinding, GateVerdict
from .generators import HarnessTools
from .job import JobFile
from .ledger import LedgerReaderProtocol
from .registry import StepDefinition
from .sentinels import SentinelBlock, parse_sentinel_blocks
from .skillchain import resolve_spec_layers
from .specs import SpecDoc, SpecLoader

PARSER_GATE_ID = "sentinel_parser"
ATTESTATION_GATE_ID = "spec_attestation"
APPROVED_INPUTS_GATE_ID = "approved_inputs"


def unapproved_inputs(step: StepDefinition, blocks: Mapping[str, SentinelBlock]) -> tuple[str, ...]:
    """Declared inputs that are present but carry no human approval stamp.

    Every block a stage consumes must have been approved at a checkpoint: a
    stage that reads AI output nobody reviewed is exactly the failure mode the
    human-in-the-loop workflow exists to prevent. Absent inputs are not
    reported here -- the contract extraction owns that problem.
    """
    return tuple(
        spec.name
        for spec in step.input_contract
        if spec.name in blocks and not blocks[spec.name].is_approved
    )


def approved_inputs_verdict(
    step: StepDefinition, blocks: Mapping[str, SentinelBlock]
) -> GateVerdict:
    """The pre-flight verdict for :func:`unapproved_inputs`; failing = no model call."""
    findings = [
        GateFinding(
            code="input_not_approved",
            message=(
                f"stage {step.step_id!r} would read {name!r}, which no human has "
                "approved at a checkpoint; unreviewed content never flows downstream"
            ),
            sentinel=name,
            hint="the checkpoint before this stage must approve the block first",
        )
        for name in unapproved_inputs(step, blocks)
    ]
    return GateVerdict.from_findings(APPROVED_INPUTS_GATE_ID, findings)


def attestation_verdict(tools: HarnessTools, *, attempt: int = 1) -> GateVerdict:
    """Did the agent read the WHOLE resolved chain, in full, through the tools?

    "Loaded in full" is verified by the harness, never by trust. A missing
    attestation on any file in the chain -- SKILL.md, an override file, or a
    file under ``spec/`` -- is a hard stop: the output is rejected before any
    gate spend, reported as spec-not-loaded, never a warning.
    """
    missing = tools.missing_attestations()
    findings = [
        GateFinding(
            code="spec_not_attested",
            message=(
                f"the agent never read {relpath!r} in full through the harness "
                "tools; generating against an unread spec is banned, so the "
                "output is rejected"
            ),
            hint="every file in the resolved spec chain must be read, in full, every run",
        )
        for relpath in missing
    ]
    return GateVerdict.from_findings(
        ATTESTATION_GATE_ID,
        findings,
        attempt=attempt,
        metadata={
            "chain": list(tools.spec_chain),
            "attested": sorted(tools.attested),
            "missing": list(missing),
        },
    )


class PreparationProblemKind(StrEnum):
    MISSING_SPEC_DOCS = "missing_spec_docs"
    MISSING_INPUTS = "missing_inputs"


class ResponseProblemKind(StrEnum):
    NOT_ATTESTED = "not_attested"
    UNPARSEABLE = "unparseable"


@dataclass(frozen=True)
class PreparedAttempt:
    """Everything one stage-agent spawn needs, assembled and typed."""

    chain: tuple[str, ...]
    spec_docs: tuple[SpecDoc, ...]
    inputs: Mapping[str, SentinelBlock]
    tools: HarnessTools
    layers: tuple[SpecLayer, ...] = ()


@dataclass(frozen=True)
class PreparationProblem:
    """Preparation could not complete. The runner decides what that means.

    ``chain`` and ``spec_docs`` are carried alongside the cause because the
    ladder still needs the resolved chain (and any docs that DID load) to
    build its pre-flight contexts and report the stop with full identity.
    They are always meaningful: a MISSING_SPEC_DOCS problem carries the chain
    that failed to load (and no docs); a MISSING_INPUTS problem carries the
    chain and the docs that loaded before the contract failed.
    """

    kind: PreparationProblemKind
    cause: SpecSourceError | SentinelContractError
    chain: tuple[str, ...]
    spec_docs: tuple[SpecDoc, ...] = ()
    layers: tuple[SpecLayer, ...] = ()


PreparationResult = PreparedAttempt | PreparationProblem


@dataclass(frozen=True)
class ParsedResponse:
    """The agent's output, attested and parsed into typed blocks."""

    raw_output: str
    blocks: dict[str, SentinelBlock]


@dataclass(frozen=True)
class ResponseProblem:
    """The response failed attestation or parsing.

    The verdict is included because both runners record the problem as a
    gate verdict (identically constructed); they differ only in what they do
    next -- the StepRunner fails the stage, the ladder escalates
    (NOT_ATTESTED) or feeds it to the repair rung (UNPARSEABLE).
    """

    kind: ResponseProblemKind
    raw_output: str
    verdict: GateVerdict


ResponseResult = ParsedResponse | ResponseProblem


def prepare_stage_attempt(
    step: StepDefinition,
    job: JobFile,
    prior_blocks: Mapping[str, SentinelBlock],
    *,
    spec_loader: SpecLoader,
    ledger_reader: LedgerReaderProtocol,
) -> PreparationResult:
    """Resolve chain, load docs SHA-stamped, extract inputs, build tools.

    Chain resolution itself is unguarded: both runners let a resolution
    failure propagate today, because a registry row that cannot even name its
    chain is a programming/configuration error, not a run-time problem.
    """
    layers = resolve_spec_layers(
        step,
        spec_loader.source,
        phase=job.lesson.phase,
        lesson_type=job.lesson.lesson_type,
        curriculum=job.curriculum,
    )
    chain = tuple(layer.relpath for layer in layers)

    try:
        spec_docs = tuple(spec_loader.load_many(chain))
    except SpecSourceError as exc:
        return PreparationProblem(
            kind=PreparationProblemKind.MISSING_SPEC_DOCS,
            cause=exc,
            chain=chain,
            layers=layers,
        )

    # inputs come from prior stages BY NAME, never by position
    try:
        inputs = step.input_contract.extract(dict(prior_blocks), phase=job.lesson.phase)
    except SentinelContractError as exc:
        return PreparationProblem(
            kind=PreparationProblemKind.MISSING_INPUTS,
            cause=exc,
            chain=chain,
            spec_docs=spec_docs,
            layers=layers,
        )

    tools = HarnessTools(
        spec_loader=spec_loader,
        spec_chain=chain,
        ledger_reader=ledger_reader,
        unit=job.lesson.unit,
    )
    return PreparedAttempt(
        chain=chain, spec_docs=spec_docs, inputs=inputs, tools=tools, layers=layers
    )


def interpret_stage_response(text: str, tools: HarnessTools) -> ResponseResult:
    """Attestation check, then sentinel parse. Interpretation only.

    Attestation is checked first: an output generated against an unread spec
    is rejected before its structure is even looked at.
    """
    attestation = attestation_verdict(tools)
    if not attestation.passed:
        return ResponseProblem(
            kind=ResponseProblemKind.NOT_ATTESTED,
            raw_output=text,
            verdict=attestation,
        )

    try:
        blocks = parse_sentinel_blocks(text)
    except SentinelError as exc:
        return ResponseProblem(
            kind=ResponseProblemKind.UNPARSEABLE,
            raw_output=text,
            verdict=GateVerdict.from_findings(
                PARSER_GATE_ID,
                [
                    GateFinding(
                        code="sentinel_parse_error",
                        message=str(exc),
                        hint="check the sentinel marker convention",
                    )
                ],
            ),
        )

    return ParsedResponse(raw_output=text, blocks=blocks)
