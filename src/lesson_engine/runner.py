"""The ONE generic step runner.

It runs any stage. Every difference between stages comes from the registry and
the stage's skill folder / spec chain -- there is no stage-specific branching
in here, and the runner never authors a word.

Per stage: resolve the spec chain (SHA-stamped) -> spawn the stage's agent
through the GeneratorRunner seam, with harness tools as its only way to read the
law or the ledger -> VERIFY the full-load attestation covers the whole chain ->
parse the agent's output into typed sentinel blocks -> validate the output
contract via the stage's gates -> on PASS write
ledger commitments -> persist everything to the run directory.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from .approvals import render_review_feedback
from .contracts import (
    NORMALIZATION_VERSION,
    RunEnvelope,
    SpecReference,
    StageManifest,
    WriterPatch,
    WriterProposal,
    sha256_text,
    stable_hash,
)
from .curriculum import SpecLayer
from .fanin import FanInCoordinator, FanInReport, FanInTask, SubTaskResult
from .gates.protocol import (
    GateContext,
    GateFinding,
    GateRegistry,
    GateRound,
    GateRunOutcome,
    GateVerdict,
    run_gates,
)
from .generators import (
    GenerationRequest,
    GenerationResult,
    GeneratorRunner,
    HarnessTools,
    TelemetrySource,
)
from .job import COURSE_PIPELINE, JobFile
from .ledger import Commitment, LedgerWriterProtocol, WriteResult
from .quality_checks import render_quality_feedback
from .registry import StepDefinition
from .routing import lesson_route_reason
from .runstore import STATUS_FAILED, STATUS_PASSED, RunStore
from .sentinels import SentinelBlock
from .source_bundle import LoadedSourceBundle
from .specs import SpecDoc, SpecLoader

# The gate ids and the attestation rule moved to stage_attempt (shared with
# the ladder); they stay importable from here because callers and tests
# address them as runner vocabulary.
from .stage_attempt import (  # noqa: F401 - re-exported on purpose
    ATTESTATION_GATE_ID,
    PARSER_GATE_ID,
    PreparationProblem,
    ResponseProblem,
    attestation_verdict,
    interpret_stage_response,
    prepare_stage_attempt,
)


def stage_instructions(
    step: StepDefinition,
    job: JobFile,
    bundle: LoadedSourceBundle | None = None,
) -> str:
    """The per-run task line the agent receives alongside its skill.

    Run data only -- lesson identity, standards, the source bundle. When the
    engine has loaded the bundle (:mod:`lesson_engine.source_bundle`) its
    documents are included verbatim with their hashes; a runner used without
    the engine's loader only has the pointer, and says so. The HOW lives in
    the skill folder; the law lives in the spec chain, which the agent must
    read through the harness tools.
    """
    lesson = job.lesson
    if job.pipeline == COURSE_PIPELINE and job.course is not None:
        # Agent 0 authors for a whole course. The job's `lesson` block is the
        # run's scope identity (ledger unit, phase, lesson type), not a lesson.
        lines = [
            f"Author the `{step.step_id}` stage for one course.",
            job.course.render_for_agent(),
            f"Scope: {lesson.unit} | Phase: {lesson.phase} | Type: {lesson.lesson_type}",
        ]
    else:
        lines = [
            f"Author the `{step.step_id}` stage for one lesson.",
            f"Lesson: {lesson.title or lesson.lesson_id} ({lesson.lesson_id})",
            f"Unit: {lesson.unit} | Phase: {lesson.phase} | Type: {lesson.lesson_type}",
            f"Standards: {', '.join(lesson.standards) or '(none supplied)'}",
        ]
    if job.curriculum is not None:
        cur = job.curriculum
        lines.append(
            f"Curriculum: course={cur.course_id or '(none)'} "
            f"map={cur.curriculum_map.to_dict() if cur.curriculum_map else '(none)'} "
            f"project={cur.project_instructions.to_dict() if cur.project_instructions else '(none)'} "
            f"apply_format_version={cur.apply_format_version}"
        )
    if bundle is not None:
        lines.append(bundle.render_for_agent())
    else:
        pointer = job.source_bundle
        lines.append(
            f"Source bundle: kind={pointer.kind} location={pointer.location} "
            f"reference_docs={list(pointer.reference_docs)}"
        )
        if pointer.notes:
            lines.append(f"Source notes: {pointer.notes}")
    lines.append(
        "Read every file in your spec chain in full before writing anything. "
        "Emit each required sentinel exactly once, by its exact name."
    )
    return "\n".join(lines)


@dataclass
class StageOutcome:
    """Everything one stage produced."""

    step_id: str
    passed: bool
    raw_output: str
    blocks: dict[str, SentinelBlock]
    gate_outcome: GateRunOutcome
    spec_docs: tuple[SpecDoc, ...] = field(default_factory=tuple)
    spec_chain: tuple[str, ...] = field(default_factory=tuple)
    agent: Mapping[str, Any] = field(default_factory=dict)
    write: WriteResult | None = None
    fanin: FanInReport | None = None
    envelope: RunEnvelope | None = None

    @property
    def failures(self) -> list[GateFinding]:
        return self.gate_outcome.failures

    def summary(self) -> dict[str, Any]:
        return {
            "step_id": self.step_id,
            "passed": self.passed,
            "sentinels": sorted(self.blocks),
            "rounds": len(self.gate_outcome.rounds),
            "committed": len(self.write.inserted) if self.write else 0,
            "already_committed": len(self.write.existing) if self.write else 0,
        }


def derive_commitments(
    step: StepDefinition,
    blocks: Mapping[str, SentinelBlock],
    job: JobFile,
    *,
    only: tuple[str, ...] | None = None,
) -> list[Commitment]:
    """Turn commitment-bearing sentinels into ledger commitments.

    Which sentinels those are is declared in the registry (``commitment_type``),
    so the runner stays generic.
    """
    commitments: list[Commitment] = []
    for spec in step.output_contract:
        if not spec.commitment_type:
            continue
        if only is not None and spec.name not in only:
            continue
        block = blocks.get(spec.name)
        if block is None:
            continue
        for value in block.lines():
            commitments.append(
                Commitment(
                    unit=job.lesson.unit,
                    commitment_type=spec.commitment_type,
                    value=value,
                    source_stage=step.step_id,
                    lesson_id=job.lesson.lesson_id,
                    durable_block_id=block.durable_block_id,
                )
            )
    return commitments


class StepRunner:
    """Executes one stage of the pipeline, whichever stage it is."""

    #: Built just before the first model call, so it is absent for every
    #: outcome that hard-stops in pre-flight -- which is why the finaliser
    #: reads it defensively rather than assuming a value.
    _active_envelope: RunEnvelope | None = None
    _active_layers: tuple[SpecLayer, ...] = ()
    #: The loaded source bundle for this run, set by the engine once the
    #: bundle has been read and verified. None means no loader ran (direct
    #: runner use); the agent then receives the pointer, marked as such.
    source_bundle: LoadedSourceBundle | None = None

    def __init__(
        self,
        *,
        agent: GeneratorRunner,
        spec_loader: SpecLoader,
        gate_registry: GateRegistry,
        writer: LedgerWriterProtocol,
        store: RunStore,
        fanin_workers: int = 4,
    ):
        self.agent = agent
        #: The last stage-purpose reply, so the orchestrator's trajectory can
        #: name which provider answered. None until the spawn happens.
        self.last_response: GenerationResult | None = None
        self.spec_loader = spec_loader
        self.gate_registry = gate_registry
        self.writer = writer
        self.store = store
        self.fanin = FanInCoordinator(writer, max_workers=fanin_workers)

    # ---- helpers -------------------------------------------------------
    def _envelope(
        self,
        step: StepDefinition,
        job: JobFile,
        spec_docs: tuple[SpecDoc, ...],
        inputs: Mapping[str, SentinelBlock],
    ) -> RunEnvelope:
        """Build and validate the immutable pre-model contract."""
        phase = f"P{job.lesson.phase}" if job.lesson.phase in {"1", "2", "3"} else job.lesson.phase
        lesson_type = {
            "concept": "standard",
            "capstone": "unit_capstone_review",
        }.get(job.lesson.lesson_type, job.lesson.lesson_type)
        input_identity = {
            "sourceBundle": (
                self.source_bundle.to_record()
                if self.source_bundle is not None
                else job.source_bundle.to_dict()
            ),
            "inputs": {name: sha256_text(block.payload) for name, block in sorted(inputs.items())},
            "specs": {doc.path: doc.sha256 for doc in spec_docs},
        }
        source = self.spec_loader.source.describe.rstrip("/")
        selected = (
            step.deliverables[0]
            if len(step.deliverables) == 1 and step.deliverables[0].name == "unit_test"
            else None
        )
        deliverable = (
            selected.name
            if selected is not None
            else "+".join(spec.name for spec in step.output_contract) or step.step_id
        )
        scope = selected.scope if selected is not None else "lesson"
        target_id = job.lesson.unit if scope == "unit" else job.lesson.lesson_id
        return RunEnvelope(
            run_id=self.store.record.run_id,
            step_id=step.step_id,
            deliverable=deliverable,
            scope=scope,
            phase=phase,
            lesson_type=lesson_type,
            run_mode="draft_preview" if job.options.dry_run_emit else "final",
            target_id=target_id,
            destination_id=f"run:{self.store.record.run_id}/stages/{step.step_id}/sentinels.json",
            input_version=stable_hash(input_identity),
            spec_chain=tuple(
                SpecReference(url=f"{source}#{doc.path}", sha256=doc.sha256) for doc in spec_docs
            ),
            ledger_handle=f"ledger:{self.store.record.run_id}:{job.lesson.unit}",
            writer_authorization=f"run-store:{self.store.record.run_id}",
        )

    def _manifest(
        self,
        step: StepDefinition,
        job: JobFile,
        inputs: Mapping[str, SentinelBlock],
        outcome: StageOutcome,
    ) -> StageManifest:
        envelope = outcome.envelope
        if envelope is None:  # defensive: all current execution paths set it
            raise ValueError(f"stage {step.step_id!r} has no validated run envelope")
        output_version = stable_hash(
            {name: block.to_dict() for name, block in sorted(outcome.blocks.items())}
        )
        patches = tuple(
            WriterPatch(
                region_id=name,
                operation="replace",
                content_hash=sha256_text(block.payload),
                content=block.payload,
            )
            for name, block in sorted(outcome.blocks.items())
        )
        proposed = derive_commitments(step, outcome.blocks, job)
        proposals = tuple(
            {
                "unit": item.unit,
                "commitmentType": item.commitment_type,
                "value": item.value,
                "sourceStage": item.source_stage,
                "lessonId": item.lesson_id,
                "durableBlockId": item.durable_block_id,
            }
            for item in proposed
        )
        final_hashes = {
            name: sha256_text(block.payload) for name, block in sorted(outcome.blocks.items())
        }
        return StageManifest(
            run_envelope=envelope,
            input_artifacts=tuple(
                {
                    "artifactId": name,
                    "version": stable_hash(block.to_dict()),
                    "hash": sha256_text(block.payload),
                    "sourcePointers": [f"prior-stage-sentinel:{name}"],
                }
                for name, block in sorted(inputs.items())
            ),
            locked_values={
                "unit": job.lesson.unit,
                "lessonId": job.lesson.lesson_id,
                "phase": envelope.phase,
                "lessonType": envelope.lesson_type,
            },
            owned_outputs=tuple(
                {
                    "outputId": name,
                    "regionId": block.durable_block_id or name,
                    "hash": final_hashes[name],
                    "status": "passed" if outcome.passed else "blocked",
                }
                for name, block in sorted(outcome.blocks.items())
            ),
            protected_regions=tuple(
                {
                    "regionId": block.durable_block_id or name,
                    "rawHash": final_hashes[name],
                    "normalizationVersion": NORMALIZATION_VERSION,
                }
                for name, block in sorted(outcome.blocks.items())
            ),
            commitment_proposals=proposals,
            source_evidence=tuple(
                {"sourcePointer": ref.url, "sha256": ref.sha256} for ref in envelope.spec_chain
            ),
            gate_results=tuple(outcome.gate_outcome.to_records()),
            repairs=(),
            writer_proposal=WriterProposal(
                destination_id=envelope.destination_id,
                expected_input_version=envelope.input_version,
                idempotency_key=(
                    f"{envelope.run_id}+{step.step_id}+{envelope.target_id}+{output_version}"
                ),
                patches=patches,
                ledger_commits=proposals,
                required_post_write_gates=tuple(step.gates),
                output_version=output_version,
            ),
            telemetry={
                "attempts": len(outcome.gate_outcome.rounds),
                "repairs": 0,
                "tokens": dict(outcome.agent.get("usage") or {}),
                "outputChars": len(outcome.raw_output),
            },
            final_status="passed" if outcome.passed else "blocked",
            post_write_result={
                "status": "persisted",
                "finalHashes": final_hashes,
                "outputVersion": output_version,
                "ledger": outcome.write.to_dict()
                if outcome.write
                else {"inserted": [], "existing": []},
            },
        )

    def _instructions_for(self, step: StepDefinition, job: JobFile) -> str:
        """The task line, plus whatever the last round left for this stage.

        Two channels, both quoting and naming only what failed, the way a
        repair retry quotes violations: eval-gate findings from a failed
        judgment, and a human reviewer's notes from a send-back that routed
        here. A stage sent back by a person re-runs with that person's
        sentence in front of it -- otherwise the correction reaches the model
        as nothing more than "do it again".
        """
        text = stage_instructions(step, job, self.source_bundle)
        store = getattr(self, "store", None)
        if store is not None:
            state = store.record.stages.get(step.step_id)
            if state is not None and state.quality_feedback:
                text += render_quality_feedback(state.quality_feedback)
            if state is not None and state.review_feedback:
                text += render_review_feedback(state.review_feedback)
        return text

    def _spawn(
        self,
        step: StepDefinition,
        job: JobFile,
        chain: tuple[str, ...],
        inputs: Mapping[str, SentinelBlock],
        tools: HarnessTools,
    ) -> tuple[GenerationRequest, GenerationResult]:
        request = GenerationRequest(
            step_id=step.step_id,
            purpose="stage",
            skill_dir=step.skill,
            spec_chain=chain,
            inputs=dict(inputs),
            expected_sentinels=tuple(step.output_contract),
            instructions=self._instructions_for(step, job),
            attempt=1,
            params=dict(step.model_params),
            route_reason=lesson_route_reason(job),
            context={
                "lesson_id": job.lesson.lesson_id,
                "unit": job.lesson.unit,
                "phase": job.lesson.phase,
                # Agent 5's Lesson Quiz and Lesson Game titles are fixed to
                # `[Lesson title] Quiz - Phase [#]`, so the title travels too.
                "title": job.lesson.title,
                # Agent 5 keys its Assignment module `[subj]_P[#]_U[#]_L[4|8]`
                # and writes a module only on lessons 4 and 8, so the numbers
                # and the subject travel with the request rather than being
                # re-parsed out of the ids downstream.
                "unit_number": job.lesson.unit_number,
                "lesson_number": job.lesson.lesson_number,
                "subject": job.lesson.subject,
            },
        )
        return request, self.agent.run(request, tools)

    def _write_commitments(
        self,
        step: StepDefinition,
        job: JobFile,
        blocks: Mapping[str, SentinelBlock],
    ) -> tuple[WriteResult | None, FanInReport | None]:
        """Write after gates pass. Fan-in stages still use the single Writer."""
        if step.fan_in:
            tasks = [
                FanInTask(
                    name=name,
                    run=self._fanin_subtask(step, job, blocks, name),
                )
                for name in step.fan_in
            ]
            report = self.fanin.run(tasks)
            return report.write, report

        commitments = derive_commitments(step, blocks, job)
        if not commitments:
            return None, None
        return self.writer.commit(commitments), None

    def _fanin_subtask(
        self,
        step: StepDefinition,
        job: JobFile,
        blocks: Mapping[str, SentinelBlock],
        sentinel_name: str,
    ) -> Callable[[], SubTaskResult]:
        def _run() -> SubTaskResult:
            # Read-only work happens concurrently; the commitments returned here
            # are proposals -- the coordinator performs the single write.
            commitments = derive_commitments(step, blocks, job, only=(sentinel_name,))
            return SubTaskResult(
                name=sentinel_name,
                commitments=commitments,
                detail={"sentinel": sentinel_name, "proposed": len(commitments)},
            )

        return _run

    def _persist(
        self,
        step: StepDefinition,
        outcome: StageOutcome,
        request: GenerationRequest | None,
    ) -> None:
        slug = step.step_id
        if request is not None:
            self.store.write_generation_request(slug, request.to_dict())
        self.store.write_raw_output(slug, outcome.raw_output)
        self.store.write_sentinels(slug, outcome.blocks)
        self.store.write_gates(slug, outcome.gate_outcome.to_records())
        if self._active_layers:
            self.store.write_spec_precedence(slug, self._active_layers)
        if isinstance(self.agent, TelemetrySource):
            model_calls = self.agent.drain_telemetry()
            if model_calls:
                self.store.write_model_calls(slug, model_calls)
        if outcome.envelope is None:
            outcome.envelope = getattr(self, "_active_envelope", None)
        if outcome.envelope is not None:
            manifest = self._manifest(step, self._active_job, self._active_inputs, outcome)
            self.store.write_stage_manifest(slug, manifest)

        state = self.store.record.stage(slug)
        state.transition(STATUS_PASSED if outcome.passed else STATUS_FAILED)
        state.attempts = len(outcome.gate_outcome.rounds)
        state.sentinel_names = sorted(outcome.blocks)
        state.gate_results = outcome.gate_outcome.to_records()
        state.spec_files = {doc.path: doc.sha256 for doc in outcome.spec_docs}
        state.stage = dict(outcome.agent)
        state.updated_at = self.store._clock()
        self.store.save()

    def _failed_outcome(
        self,
        step: StepDefinition,
        *,
        raw_output: str,
        verdict: GateVerdict,
        spec_docs: tuple[SpecDoc, ...],
        spec_chain: tuple[str, ...],
        agent: Mapping[str, Any],
        request: GenerationRequest | None,
        envelope: RunEnvelope,
    ) -> StageOutcome:
        outcome = StageOutcome(
            step_id=step.step_id,
            passed=False,
            raw_output=raw_output,
            blocks={},
            gate_outcome=GateRunOutcome(
                step_id=step.step_id,
                rounds=[GateRound(attempt=1, verdicts=[verdict])],
            ),
            spec_docs=spec_docs,
            spec_chain=spec_chain,
            agent=agent,
            envelope=envelope,
        )
        self._persist(step, outcome, request)
        return outcome

    # ---- the one entry point -------------------------------------------
    def run(
        self,
        step: StepDefinition,
        job: JobFile,
        prior_blocks: Mapping[str, SentinelBlock],
    ) -> StageOutcome:
        # 1. prepare: resolve the chain, load it SHA-stamped, extract inputs
        #    BY NAME, build the harness tools. In this simple reference runner
        #    a preparation problem is the caller's problem: the carried cause
        #    (SpecSourceError / SentinelContractError) is re-raised, exactly
        #    as the unfactored runner let those exceptions propagate.
        prepared = prepare_stage_attempt(
            step,
            job,
            prior_blocks,
            spec_loader=self.spec_loader,
            ledger_reader=self.writer.reader,
        )
        self._active_layers = prepared.layers
        self.last_response = None
        if isinstance(prepared, PreparationProblem):
            raise prepared.cause
        chain = prepared.chain
        spec_docs = prepared.spec_docs
        inputs = prepared.inputs
        tools = prepared.tools

        # The envelope is validated here, before the model is called.
        envelope = self._envelope(step, job, spec_docs, inputs)
        self._active_job = job
        self._active_inputs = inputs
        self._active_envelope = envelope

        # 2. spawn the stage's agent. Harness tools are its only way to read
        #    the law or the ledger; it never holds a DB handle.
        request, result = self._spawn(step, job, chain, inputs, tools)
        self.last_response = result
        agent_info = result.to_dict()

        # 3. interpret: attestation (the agent read the WHOLE chain, or its
        #    output is rejected before any gate runs -- verified, never
        #    trusted), then the sentinel parse. Either problem fails the
        #    stage the same way here; only the ladder treats them differently.
        interpreted = interpret_stage_response(result.text, tools)
        if isinstance(interpreted, ResponseProblem):
            return self._failed_outcome(
                step,
                raw_output=interpreted.raw_output,
                verdict=interpreted.verdict,
                spec_docs=spec_docs,
                spec_chain=chain,
                agent=agent_info,
                request=request,
                envelope=envelope,
            )

        # 4. gates
        ctx = GateContext(
            step_id=step.step_id,
            step=step,
            job=job,
            raw_output=result.text,
            blocks=dict(interpreted.blocks),  # copy: GateContext is mutated in place
            prior_stages={"__accumulated__": dict(prior_blocks)},
            ledger=self.writer.reader,
            run_record=self.store.record,
            spec_docs=spec_docs,
            spec_chain=chain,
        )
        gate_outcome = run_gates(self.gate_registry.build_all(step.gates), ctx)

        outcome = StageOutcome(
            step_id=step.step_id,
            passed=gate_outcome.passed,
            raw_output=ctx.raw_output,
            blocks=dict(ctx.blocks),
            gate_outcome=gate_outcome,
            spec_docs=spec_docs,
            spec_chain=chain,
            agent=agent_info,
            envelope=envelope,
        )

        # 5. ledger writes happen ONLY after the gates pass. The stage
        #    transition is validated BEFORE the write, not in _persist: an
        #    IllegalTransition raised afterwards would unwind the run with
        #    commitments already durable and no stage record -- the exact
        #    committed-but-not-recorded window ADR 0001 closes. Applying it
        #    here is safe because _persist repeats the same move, and
        #    passed -> passed / failed -> failed are both legal.
        self.store.record.stage(step.step_id).transition(
            STATUS_PASSED if outcome.passed else STATUS_FAILED
        )
        if outcome.passed:
            outcome.write, outcome.fanin = self._write_commitments(step, job, outcome.blocks)

        # 6. persist
        self._persist(step, outcome, request)
        return outcome
