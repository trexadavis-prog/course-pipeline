"""The failure ladder.

CLAUDE.md states it as a table, and this module implements it rung for rung:

    | Failure                          | Response                          | Spend |
    | Spec missing/empty, contract unmet | Hard stop before any model call  | None  |
    | Deterministic gate fails         | Repair retry, violations quoted    | 1-2   |
    |                                  | back. Cap 2 (registry `retry_cap`) |       |
    | Per-lesson call cap reached      | Stop and escalate                  | None  |
    | Anything self-flagged            | BANNED. Flag-and-continue is not   | --    |
    |                                  | a valid outcome.                   |       |

**The last row is enforced, not documented.** :meth:`LadderRunner.run` routes
every terminal state through :meth:`LadderRunner._terminal`, which asserts that
an outcome marked passing carries no error findings and that an outcome
carrying error findings is either escalated or failed. There is no branch that
records a violation and proceeds, and ``tests/test_ladder.py`` asserts the
guard fires if one is ever added.

**Why this is not in A's ``run_gates``.** A's ``run_gates`` is a single
evaluation of the gate set against the artifact as it stands. The ladder adds
what sits around that evaluation: a capped, targeted repair rung driven by the
deterministic findings, and the escalation routes each failure takes. A's
``run_gates`` is left untouched and still serves its own callers.

**One deep module.** The failure ladder is a unified concern: the sequencing of
the rungs (:meth:`LadderRunner.run_ladder`), the call accounting and repair
policy (:class:`CallBudget`, :class:`RepairAgent`), and the delivery of
escalations (:class:`EscalationPublisher`) live together here behind the
:class:`LadderRunner` interface, keeping the failure ladder in the one place
it belongs (ADR 0002).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .errors import EngineError, SentinelError
from .escalation import (
    REASON_ATTESTATION,
    REASON_CALL_CAP,
    REASON_GATES_AFTER_REPAIR,
    REASON_PREFLIGHT,
    EscalationPayload,
    QuotedFailure,
    RetryRecord,
    build_payload,
    failures_from_verdicts,
)
from .gates.configs import GateConfig, load_gate_config
from .gates.preflight import (
    PREFLIGHT_GATE_IDS,
    InputContractGate,
    LedgerReachableGate,
    SpecPresenceGate,
    StageEntryGate,
)
from .gates.protocol import (
    Gate,
    GateContext,
    GateFinding,
    GateRound,
    GateRunOutcome,
    GateVerdict,
)
from .generators import GenerationRequest, GenerationResult, HarnessTools
from .notifier import Notifier
from .routing import classify_job
from .runner import StageOutcome, StepRunner
from .runstore import RunStore
from .sentinels import (
    SentinelBlock,
    SentinelSpec,
    parse_sentinel_blocks,
    render_sentinel_blocks,
    splice_block,
)
from .specs import SpecDoc
from .stage_attempt import (
    PreparationProblem,
    ResponseProblem,
    ResponseProblemKind,
    interpret_stage_response,
    prepare_stage_attempt,
)

#: The cap CLAUDE.md states, used when a registry row declares none.
DEFAULT_RETRY_CAP = 2


class CallCapReached(EngineError):
    """The per-lesson model-call cap was hit."""


@dataclass
class CallBudget:
    """Per-lesson model-call accounting.

    Shared across every stage of one lesson, because the cap is per lesson.
    Reaching it stops the run and escalates -- it does not degrade to a
    cheaper path, which would be flag-and-continue wearing a budget's clothes.
    """

    cap: int | None = None
    spent: int = 0
    by_purpose: dict[str, int] = field(default_factory=dict)

    def check(self) -> None:
        if self.cap is not None and self.spent >= self.cap:
            raise CallCapReached(
                f"per-lesson model-call cap of {self.cap} reached "
                f"({self.by_purpose}); stopping rather than continuing"
            )

    def record(self, purpose: str) -> None:
        self.spent += 1
        self.by_purpose[purpose] = self.by_purpose.get(purpose, 0) + 1

    def spend(self, purpose: str) -> None:
        """Charge one call, refusing at the cap rather than continuing."""
        self.check()
        self.record(purpose)

    def to_dict(self) -> dict[str, Any]:
        return {"cap": self.cap, "spent": self.spent, "by_purpose": dict(self.by_purpose)}


def resolve_retry_cap(step: Any) -> int:
    """The repair cap for a registry row.

    ``or`` would read a declared 0 as "not set" and spend two repair calls the
    row explicitly refused. registry.py validates and accepts 0, so only
    ``None`` means "use the default".
    """
    declared = getattr(step, "retry_cap", None)
    return DEFAULT_RETRY_CAP if declared is None else int(declared)


def gate_errors(verdicts: Iterable[GateVerdict]) -> list[GateFinding]:
    return [f for verdict in verdicts for f in verdict.errors]


def gate_warnings(verdicts: Iterable[GateVerdict]) -> list[str]:
    return [f.message for verdict in verdicts for f in verdict.findings if not f.is_error]


def preparation_problem_verdict(problem: PreparationProblem) -> GateVerdict:
    """Translate a preparation problem into a hard-stop verdict.

    Ladder policy: the ladder reports preparation problems as pre-flight
    findings, never tracebacks.
    """
    return GateVerdict.from_findings(
        f"preflight_{problem.kind}",
        [GateFinding(code=str(problem.kind), message=str(problem.cause))],
    )


def quote_violations(findings: Sequence[GateFinding]) -> str:
    """The violations, verbatim, for a repair prompt.

    Verbatim is the requirement: "Repair retries quote the specific violations
    back; they never trigger full regeneration." A summarised violation gives
    the repair a paraphrase to work from and loses the exact text, cap, or
    block name the finding was careful to include.
    """
    lines: list[str] = []
    for finding in findings:
        lines.append(f"- [{finding.code}] {finding.message}")
        if finding.sentinel:
            lines.append(f"  block: {finding.sentinel}")
        if finding.hint:
            lines.append(f"  {finding.hint}")
    return "\n".join(lines)


class RepairAgent:
    """The repair-retry rung: targeted, quoted, never a regeneration.

    Re-spawns the stage's agent with the violations quoted back, asking for
    replacements for exactly the blocks the findings name, and splices them
    into the existing output. The stage is not re-run from scratch: a
    regeneration would discard everything the findings did not complain
    about, including whatever the previous attempt got right.
    """

    name = "repair-agent"

    def __init__(self, agent: Any):
        self.agent = agent

    def repair(
        self,
        ctx: GateContext,
        findings: Sequence[GateFinding],
        *,
        attempt: int,
        tools: Any | None = None,
        purpose: str = "repair",
    ) -> tuple[str, dict[str, SentinelBlock], list[str]]:
        """Ask the agent to repair exactly the blocks the findings name.

        The request's typed route reason is derived here, not passed in: a
        repair carries the lesson's own classification, and the router keeps
        deterministic-gate repairs on Gemini whatever that classification is.
        """
        # The repair re-uses the stage's own tools (chain already served and
        # attested this run); a bare toolset with an empty chain is the
        # fallback for callers that have none.
        if tools is None:
            tools = HarnessTools(spec_chain=())
        targets = self._targets(ctx, findings)
        route_reason = classify_job(ctx.job).reason
        lesson = getattr(ctx.job, "lesson", None)

        if not targets:
            instructions = "\n".join(
                [
                    f"Repair attempt {attempt}. Fix the unparseable output format. "
                    "Return output using the exact sentinel marker convention, and nothing else.",
                    "",
                    "Violations to fix, quoted verbatim from the gates:",
                    quote_violations(findings),
                ]
            )
            contract_specs = tuple(getattr(ctx.step, "output_contract", ()) or ())
            request = GenerationRequest(
                step_id=ctx.step_id,
                purpose="stage",
                skill_dir=getattr(ctx.step, "skill", None),
                spec_chain=tuple(tools.spec_chain),
                expected_sentinels=contract_specs,
                instructions=instructions,
                current_output=ctx.raw_output,
                attempt=attempt,
                params=dict(getattr(ctx.step, "model_params", {}) or {}),
                route_reason=route_reason,
                context={
                    "lesson_id": getattr(lesson, "lesson_id", ""),
                    "unit": getattr(lesson, "unit", ""),
                },
            )
            response = self.agent.run(request, tools)
            try:
                repaired = parse_sentinel_blocks(response.text)
            except SentinelError as exc:
                return ctx.raw_output, dict(ctx.blocks), [f"repair output unparseable: {exc}"]
            return response.text, repaired, ["repaired unparseable stage output"]

        raw = ctx.raw_output
        notes: list[str] = []

        for target in targets:
            target_findings = [f for f in findings if f.sentinel == target] or list(findings)
            target_specs = tuple(
                spec for spec in getattr(ctx.step, "output_contract", ()) if spec.name == target
            )
            if not target_specs:
                target_specs = (SentinelSpec(name=target, type="block"),)

            target_raw = raw
            try:
                parsed_blocks = parse_sentinel_blocks(target_raw)
            except SentinelError:
                parsed_blocks = {}
            if target not in parsed_blocks:
                placeholder = SentinelBlock(
                    name=target,
                    type=target_specs[0].type if target_specs else "text",
                    payload="",
                )
                if parsed_blocks:
                    target_raw, _ = splice_block(target_raw, placeholder)
                else:
                    target_raw = render_sentinel_blocks([placeholder])

            instructions = "\n".join(
                [
                    f"Repair attempt {attempt}. Fix ONLY the violations quoted "
                    f"below for block {target!r}. Do not rewrite anything they do not name, do not "
                    "regenerate the stage, and do not change structure, links, "
                    "scripture, numbers, or proper nouns unless a violation "
                    "explicitly requires it. Return each repaired block using the "
                    "exact sentinel marker convention, and nothing else.",
                    "",
                    "Blocks you may return:",
                    f"- {target}",
                    "",
                    "Violations to fix, quoted verbatim from the gates:",
                    quote_violations(target_findings),
                ]
            )

            request = GenerationRequest(
                step_id=ctx.step_id,
                purpose=purpose,
                skill_dir=getattr(ctx.step, "skill", None),
                spec_chain=tuple(tools.spec_chain),
                expected_sentinels=target_specs,
                instructions=instructions,
                current_output=target_raw,
                attempt=attempt,
                params=dict(getattr(ctx.step, "model_params", {}) or {}),
                route_reason=route_reason,
                context={
                    "lesson_id": getattr(lesson, "lesson_id", ""),
                    "unit": getattr(lesson, "unit", ""),
                },
            )
            response = self.agent.run(request, tools)

            try:
                repaired = parse_sentinel_blocks(response.text)
            except SentinelError as exc:
                notes.append(f"repair output for {target!r} unparseable: {exc}")
                continue

            block = repaired.get(target)
            if block is None:
                notes.append(f"repair returned no replacement for {target!r}")
                continue
            raw, action = splice_block(raw, block)
            notes.append(f"{action} {target!r}")

        if raw == ctx.raw_output:
            return raw, dict(ctx.blocks), notes or ["repair changed nothing"]
        try:
            return raw, parse_sentinel_blocks(raw), notes
        except SentinelError as exc:  # pragma: no cover - defensive
            return ctx.raw_output, dict(ctx.blocks), [f"spliced output unparseable: {exc}"]

    @staticmethod
    def _targets(ctx: GateContext, findings: Sequence[GateFinding]) -> list[str]:
        named = [f.sentinel for f in findings if f.sentinel]
        known = set(ctx.blocks)
        contract = {spec.name for spec in getattr(ctx.step, "output_contract", ())}
        targets = [n for n in dict.fromkeys(named) if n in known or n in contract]
        return targets or sorted(known & contract) or sorted(known)


class EscalationPublisher:
    """Owns everything between "the ladder gave up" and "a human can act".

    Internal to the ladder: constructed by ``LadderRunner`` from the run's own
    store, notifier, and budget. It is not a seam for callers to swap -- the
    notifier already is one.
    """

    def __init__(
        self,
        *,
        store: RunStore,
        budget: CallBudget,
        notifier: Notifier | None = None,
    ):
        self.store = store
        self.budget = budget
        self.notifier = notifier

    def publish(
        self,
        reason: str,
        *,
        step_id: str,
        job: Any,
        spec_docs: Sequence[SpecDoc],
        history: Sequence[RetryRecord],
        failures: Sequence[QuotedFailure] = (),
        warnings: Sequence[str] = (),
        proposed_diff: str | None = None,
        note: str = "",
        spec_chain: Sequence[str] = (),
    ) -> EscalationPayload:
        payload = self._build(
            reason,
            step_id=step_id,
            job=job,
            spec_docs=spec_docs,
            history=history,
            failures=failures,
            warnings=warnings,
            proposed_diff=proposed_diff,
            note=note,
            spec_chain=spec_chain,
        )
        # Validate BEFORE sending: a payload that cannot be acted on should
        # fail loudly here rather than land in a channel as a thin alert.
        payload.validate()
        self._notify(payload)
        self._persist(payload, step_id=step_id)
        return payload

    # ---- the three steps, separately, so each reads as one thing ---------
    def _build(
        self,
        reason: str,
        *,
        step_id: str,
        job: Any,
        spec_docs: Sequence[SpecDoc],
        history: Sequence[RetryRecord],
        failures: Sequence[QuotedFailure],
        warnings: Sequence[str],
        proposed_diff: str | None,
        note: str,
        spec_chain: Sequence[str] = (),
    ) -> EscalationPayload:
        # The spec identity is every doc that loaded, by SHA, plus every doc of
        # the resolved chain that did NOT load, marked None. A hard stop for a
        # missing spec therefore still says which spec it was stopped against
        # instead of failing validation with an empty identity.
        spec_sha: dict[str, Any] = {doc.path: doc.sha256 for doc in spec_docs}
        for relpath in spec_chain:
            spec_sha.setdefault(relpath, None)
        return build_payload(
            reason=reason,
            step_id=step_id,
            job=job,
            spec_sha=spec_sha,
            failures=list(failures),
            retry_history=list(history),
            proposed_diff=proposed_diff,
            run_id=self.store.record.run_id,
            run_dir=str(self.store.path),
            model_calls_spent=self.budget.spent,
            warnings=[*warnings, *([note] if note else [])],
        )

    def _notify(self, payload: EscalationPayload) -> None:
        if self.notifier is None:
            return
        self.notifier.escalate(
            reason=payload.reason,
            subject=payload.subject(),
            detail={**payload.to_dict(), "markdown": payload.to_markdown()},
        )

    def _persist(self, payload: EscalationPayload, *, step_id: str) -> None:
        # The run stops "in a resumable, fully inspectable state (run directory
        # + SQLite run state)", so the payload is written next to the stage it
        # belongs to. Same-package access to the store's writer, as the runner
        # already does for its clock.
        self.store._write_json(f"stages/{step_id}/escalation.json", payload.to_dict())
        self.store.note(
            "escalated",
            stage=step_id,
            reason=payload.reason,
            failures=len(payload.failures),
        )


@dataclass
class LadderOutcome:
    """A stage's result, plus everything the ladder did to get there."""

    stage: StageOutcome
    escalation: EscalationPayload | None = None
    retry_history: list[RetryRecord] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.stage.passed and self.escalation is None

    @property
    def escalated(self) -> bool:
        return self.escalation is not None

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage.summary(),
            "passed": self.passed,
            "escalated": self.escalated,
            "escalation": self.escalation.to_dict() if self.escalation else None,
            "retry_history": [r.to_dict() for r in self.retry_history],
            "warnings": list(self.warnings),
        }


class LadderRunner(StepRunner):
    """A :class:`StepRunner` that walks the full failure ladder.

    Subclasses rather than replaces A's runner: spec loading, prompt assembly,
    the model seam, commitment derivation, fan-in, and run-directory
    persistence are all A's and are reused unchanged. What is overridden is
    :meth:`run`, which is where the ladder lives.
    """

    def __init__(
        self,
        *,
        notifier: Notifier | None = None,
        gate_config: GateConfig | None = None,
        budget: CallBudget | None = None,
        repair_agent: RepairAgent | None = None,
        **kwargs: Any,
    ):
        super().__init__(**kwargs)
        self.gate_config = gate_config or load_gate_config()
        self.notifier = notifier
        self.budget = budget or CallBudget()
        self.repair_agent = repair_agent or RepairAgent(self.agent)
        #: Every escalation reason ends the same way; the publisher owns that
        #: tail so the rungs below decide only WHICH reason applies.
        self.escalations = EscalationPublisher(
            store=self.store, budget=self.budget, notifier=notifier
        )
        self.outcomes: list[LadderOutcome] = []
        #: The stage-purpose reply of the current attempt (see StepRunner).
        self.last_response: GenerationResult | None = None
        #: The agent request the stage under way was spawned from, so every
        #: terminal path persists it to the run directory. Per-stage state:
        #: `run_ladder` sets it before the spawn and stages run in sequence,
        #: exactly as `self.outcomes` accumulates.
        self._request: GenerationRequest | None = None
        #: The stage spawn's harness tools (chain + attestation record), reused
        #: by the repair rung so a repair re-reads the same served law.
        self._tools: Any = None

    # ---- model accounting -----------------------------------------------
    def _spend(self, purpose: str) -> None:
        self.budget.spend(purpose)

    # ---- entry point -----------------------------------------------------
    def run(
        self,
        step: Any,
        job: Any,
        prior_blocks: Mapping[str, SentinelBlock],
    ) -> StageOutcome:
        outcome = self.run_ladder(step, job, prior_blocks)
        self.outcomes.append(outcome)
        return outcome.stage

    def run_ladder(
        self,
        step: Any,
        job: Any,
        prior_blocks: Mapping[str, SentinelBlock],
    ) -> LadderOutcome:
        # Preparation problems are NOT raised here: a chain file that cannot
        # be read, or an unmet input contract, is exactly what the pre-flight
        # rung exists to report -- as a hard stop, not a traceback. Both
        # problem kinds carry the resolved chain (and any docs that DID load),
        # so the pre-flight contexts keep the run's full identity.
        prepared = prepare_stage_attempt(
            step,
            job,
            prior_blocks,
            spec_loader=self.spec_loader,
            ledger_reader=self.writer.reader,
        )
        chain = prepared.chain
        spec_docs = prepared.spec_docs
        self._request = None
        self.last_response = None
        self._active_envelope = None
        self._active_layers = prepared.layers
        history: list[RetryRecord] = []
        warnings: list[str] = []

        def make_ctx(
            raw_output: str,
            blocks: Mapping[str, SentinelBlock],
            *,
            attempt: int = 1,
        ) -> GateContext:
            """Every ladder GateContext, built from the identity this run shares.

            The contexts below differ only in raw_output/blocks/attempt --
            the rest (step, job, prior_stages, ledger, run_record, spec_docs,
            spec_chain) is this run's identity and must not drift between them.
            """
            return GateContext(
                step_id=step.step_id,
                step=step,
                job=job,
                raw_output=raw_output,
                blocks=dict(blocks),
                prior_stages={"__accumulated__": dict(prior_blocks)},
                ledger=self.writer.reader,
                run_record=self.store.record,
                spec_docs=spec_docs,
                spec_chain=chain,
                attempt=attempt,
            )

        # ---- rung 1: pre-flight. Zero model spend on failure. -----------
        pre_ctx = make_ctx("", {})
        pre_verdicts = [
            gate.evaluate(pre_ctx)
            for gate in (
                SpecPresenceGate(),
                InputContractGate(),
                LedgerReachableGate(),
                StageEntryGate(config=self.gate_config),
            )
        ]
        if any(not v.passed for v in pre_verdicts):
            return self._hard_stop(step, job, spec_docs, pre_verdicts, history, spec_chain=chain)
        if isinstance(prepared, PreparationProblem):
            # The pre-flight gates usually re-detect a preparation problem
            # first, but only by coincidence of shape: InputContractGate
            # checks the flattened union of every prior_stages value, while
            # extract() checks the accumulated map alone, and those agree
            # only while make_ctx puts exactly ONE key in prior_stages. Give
            # a second key and the gate sees a superset, passes, and this
            # becomes the live path -- so it is measured, not pragma'd out.
            return self._hard_stop(
                step,
                job,
                spec_docs,
                [preparation_problem_verdict(prepared)],
                history,
                spec_chain=chain,
            )

        # ---- the stage's own agent spawn ---------------------------------
        try:
            self._spend("stage")
        except CallCapReached as exc:
            return self._call_cap(step, job, spec_docs, history, str(exc))

        inputs = prepared.inputs
        tools = prepared.tools
        # The canonical envelope is checked before the first model call.
        self._active_job = job
        self._active_inputs = inputs
        self._active_envelope = self._envelope(step, job, spec_docs, inputs)
        self._tools = tools
        request, response = self._spawn(step, job, chain, inputs, tools)
        self._request = request
        self.last_response = response

        # ---- interpretation: attestation (the agent read the WHOLE chain,
        # or its output is rejected before any gate spend -- verified, never
        # trusted), then the sentinel parse. What each problem MEANS is
        # ladder policy: attestation escalates, a parse failure enters the
        # repair rung as the round-1 verdict. --------------------------------
        interpreted = interpret_stage_response(response.text, tools)
        if (
            isinstance(interpreted, ResponseProblem)
            and interpreted.kind is ResponseProblemKind.NOT_ATTESTED
        ):
            attestation = interpreted.verdict
            ctx = make_ctx(response.text, {})
            return self._escalate(
                REASON_ATTESTATION,
                step,
                job,
                spec_docs,
                ctx,
                [GateRound(attempt=1, verdicts=[attestation])],
                history,
                failures=failures_from_verdicts([attestation]),
                warnings=warnings,
                note=(
                    "the agent's output is rejected: the full-load attestation "
                    "does not cover the resolved spec chain "
                    f"(missing: {list(attestation.metadata.get('missing', []))})"
                ),
            )

        if isinstance(interpreted, ResponseProblem):  # UNPARSEABLE
            blocks: Mapping[str, SentinelBlock] = {}
            parse_failure = interpreted.verdict
        else:
            blocks = interpreted.blocks
            parse_failure = None

        ctx = make_ctx(response.text, blocks)

        gates = self.gate_registry.build_all(step.gates)
        rounds: list[GateRound] = []

        # ---- rung 2: post-flight gates, then repair retries (cap 2) -----
        verdicts = [parse_failure] if parse_failure else self._evaluate(gates, ctx, 1)
        rounds.append(GateRound(attempt=1, verdicts=list(verdicts)))
        warnings.extend(gate_warnings(verdicts))

        retry_cap = resolve_retry_cap(step)
        attempt = 1
        while gate_errors(verdicts) and attempt <= retry_cap:
            attempt += 1
            ctx.set_attempt(attempt)
            try:
                self._spend("repair")
            except CallCapReached as exc:
                return self._call_cap(step, job, spec_docs, history, str(exc), ctx=ctx)

            raw, repaired_blocks, notes = self.repair_agent.repair(
                ctx, gate_errors(verdicts), attempt=attempt, tools=self._tools
            )
            changed = raw != ctx.raw_output
            history.append(
                RetryRecord(
                    stage=step.step_id,
                    kind="repair_retry",
                    attempt=attempt,
                    outcome="applied" if changed else "no change",
                    model_calls=1,
                    detail={"notes": notes},
                )
            )
            if not changed:
                break
            ctx.apply_repair(raw, repaired_blocks)
            verdicts = self._evaluate(gates, ctx, attempt)
            rounds.append(GateRound(attempt=attempt, verdicts=list(verdicts)))
            warnings.extend(gate_warnings(verdicts))

        if gate_errors(verdicts):
            return self._escalate(
                REASON_GATES_AFTER_REPAIR,
                step,
                job,
                spec_docs,
                ctx,
                rounds,
                history,
                failures=failures_from_verdicts(verdicts),
                warnings=warnings,
                note=(
                    f"{len(gate_errors(verdicts))} gate error(s) remain after "
                    f"{attempt - 1} repair retr(ies) against a cap of {retry_cap}"
                ),
            )

        return self._terminal(step, job, ctx, rounds, spec_docs, history, warnings=warnings)

    # ---- rungs -----------------------------------------------------------
    def _evaluate(self, gates: Sequence[Gate], ctx: GateContext, attempt: int) -> list[GateVerdict]:
        ctx.set_attempt(attempt)
        return [gate.evaluate(ctx) for gate in gates]

    # ---- terminal states -------------------------------------------------
    def _payload(
        self,
        reason: str,
        step: Any,
        job: Any,
        spec_docs: tuple[SpecDoc, ...],
        history: Sequence[RetryRecord],
        *,
        failures: Sequence[QuotedFailure] = (),
        warnings: Sequence[str] = (),
        proposed_diff: str | None = None,
        note: str = "",
        spec_chain: Sequence[str] = (),
    ) -> EscalationPayload:
        return self.escalations.publish(
            reason,
            step_id=step.step_id,
            job=job,
            spec_docs=spec_docs,
            history=history,
            failures=failures,
            warnings=warnings,
            proposed_diff=proposed_diff,
            note=note,
            spec_chain=spec_chain,
        )

    def _hard_stop(
        self,
        step: Any,
        job: Any,
        spec_docs: tuple[SpecDoc, ...],
        verdicts: Sequence[GateVerdict],
        history: list[RetryRecord],
        *,
        spec_chain: Sequence[str] = (),
    ) -> LadderOutcome:
        """Pre-flight failed. Zero model spend, and the reason reported."""
        rounds = [GateRound(attempt=1, verdicts=list(verdicts))]
        payload = self._payload(
            REASON_PREFLIGHT,
            step,
            job,
            spec_docs,
            history,
            failures=failures_from_verdicts(verdicts),
            spec_chain=spec_chain,
            note=(f"hard stop before any model call; gates run: {list(PREFLIGHT_GATE_IDS)}"),
        )
        stage = StageOutcome(
            step_id=step.step_id,
            passed=False,
            raw_output="",
            blocks={},
            gate_outcome=GateRunOutcome(step_id=step.step_id, rounds=rounds),
            spec_docs=spec_docs,
            agent={"calls": 0, "hard_stop": True},
        )
        # No agent was spawned: the run stopped before any spend.
        self._persist(step, stage, request=None)
        return LadderOutcome(stage=stage, escalation=payload, retry_history=history)

    def _call_cap(
        self,
        step: Any,
        job: Any,
        spec_docs: tuple[SpecDoc, ...],
        history: list[RetryRecord],
        message: str,
        *,
        ctx: GateContext | None = None,
    ) -> LadderOutcome:
        payload = self._payload(REASON_CALL_CAP, step, job, spec_docs, history, note=message)
        stage = StageOutcome(
            step_id=step.step_id,
            passed=False,
            raw_output=ctx.raw_output if ctx else "",
            blocks=dict(ctx.blocks) if ctx else {},
            gate_outcome=GateRunOutcome(step_id=step.step_id, rounds=[]),
            spec_docs=spec_docs,
            agent=self.budget.to_dict(),
        )
        self._persist(step, stage, request=self._request)
        return LadderOutcome(stage=stage, escalation=payload, retry_history=history)

    def _escalate(
        self,
        reason: str,
        step: Any,
        job: Any,
        spec_docs: tuple[SpecDoc, ...],
        ctx: GateContext,
        rounds: list[GateRound],
        history: list[RetryRecord],
        *,
        failures: Sequence[QuotedFailure],
        warnings: Sequence[str] = (),
        proposed_diff: str | None = None,
        note: str = "",
    ) -> LadderOutcome:
        payload = self._payload(
            reason,
            step,
            job,
            spec_docs,
            history,
            failures=failures,
            warnings=warnings,
            proposed_diff=proposed_diff,
            note=note,
        )
        return self._terminal(
            step,
            job,
            ctx,
            rounds,
            spec_docs,
            history,
            escalation=payload,
            warnings=warnings,
        )

    def _terminal(
        self,
        step: Any,
        job: Any,
        ctx: GateContext,
        rounds: list[GateRound],
        spec_docs: tuple[SpecDoc, ...],
        history: list[RetryRecord],
        *,
        escalation: EscalationPayload | None = None,
        warnings: Sequence[str] = (),
    ) -> LadderOutcome:
        """The single exit. Every terminal state passes through here.

        This is where flag-and-continue is made impossible rather than merely
        discouraged: an outcome cannot be marked passing while errors stand,
        and an outcome with errors cannot leave without being escalated or
        failed.
        """
        gate_outcome = GateRunOutcome(step_id=step.step_id, rounds=rounds)
        errors = gate_outcome.failures
        passed = escalation is None and not errors and bool(rounds)

        if passed and errors:  # pragma: no cover - guard, must never trigger
            raise EngineError(
                "flag-and-continue is banned: a stage cannot pass while gate "
                f"errors stand ({[f.code for f in errors]})"
            )
        if errors and escalation is None and passed:  # pragma: no cover - guard
            raise EngineError("flag-and-continue is banned: errors recorded with no escalation")

        stage = StageOutcome(
            step_id=step.step_id,
            passed=passed,
            raw_output=ctx.raw_output,
            blocks=dict(ctx.blocks),
            gate_outcome=gate_outcome,
            spec_docs=spec_docs,
            spec_chain=tuple(getattr(ctx, "spec_chain", ()) or ()),
            agent=self.budget.to_dict(),
        )

        # Ledger writes happen ONLY after gates pass.
        if passed:
            stage.write, stage.fanin = self._write_commitments(step, job, stage.blocks)

        self._persist(step, stage, request=self._request)
        self.store.write_gates(step.step_id, gate_outcome.to_records())
        return LadderOutcome(
            stage=stage,
            escalation=escalation,
            retry_history=history,
            warnings=list(warnings),
        )


def ladder_runner_factory(
    *,
    notifier: Notifier | None = None,
    gate_config: GateConfig | None = None,
    budget: CallBudget | None = None,
) -> Callable[..., LadderRunner]:
    """A ``runner_factory`` for :class:`lesson_engine.engine.Engine`.

    The engine calls the factory with A's own runner arguments; this closure
    adds the ladder's.
    """

    def factory(**kwargs: Any) -> LadderRunner:
        return LadderRunner(
            notifier=notifier,
            gate_config=gate_config,
            budget=budget or CallBudget(),
            **kwargs,
        )

    return factory


#: Re-exported so the ladder stays the import site the tests and callers use.
__all__ = [
    "DEFAULT_RETRY_CAP",
    "CallBudget",
    "CallCapReached",
    "EscalationPublisher",
    "LadderOutcome",
    "LadderRunner",
    "RepairAgent",
    "gate_errors",
    "gate_warnings",
    "ladder_runner_factory",
    "preparation_problem_verdict",
    "quote_violations",
    "resolve_retry_cap",
]
