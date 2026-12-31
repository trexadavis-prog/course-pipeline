"""Course Builder Step Jobs (Slices 1-5): fresh fetch, deterministic run, callbacks.

Orchestrates ``POST /step-jobs`` and ``GET /step-jobs/{step_job_id}`` over
``contracts/lms-engine/v1/`` by delegating pure DAG/co-sign/impact decisions to
:mod:`lesson_engine.builder_policy` and LMS I/O to
:mod:`lesson_engine.lms_client`.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .builder_policy import (
    CONTRACT_VERSION,
    BuilderDagPolicy,
    StageTransition,
    StartStepJobRequest,
    new_error_ref,
    parse_start_request,
)
from .checkpoint_policy import VIDEO_TRACK_REOPEN_STEPS
from .errors import EngineError, LmsClientError, StepJobError
from .gates import default_gate_registry
from .gates.quality_check import GeneratorQualityChecker, QualityChecker
from .generators import FakeGenerator, GeneratorRunner
from .job import (
    COURSE_PIPELINE,
    DEFAULT_PIPELINE,
    PATH_BUILDER,
    CourseFramework,
    CourseUnit,
    JobFile,
    LessonIdentity,
    RunOptions,
    SourceBundle,
)
from .ladder import CallBudget, LadderRunner
from .ledger import LedgerWriter
from .lms_client import CallbackSender, LmsClient, canonical_blocks_sha256
from .registry import StepDefinition, StepRegistry
from .runstore import RunStore
from .sentinels import ApprovalStamp, SentinelBlock
from .source_bundle import LoadedDocument, LoadedSourceBundle
from .specs import parse_spec_source

DEFAULT_CALL_CAP = 45
DEFAULT_RERUN_BUDGET = 20
DEFAULT_REGISTRY_DIR = Path("registry")
DEFAULT_SPECS_DIR = Path("specs")


def _utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _new_step_job_id() -> str:
    return f"sjob-{uuid.uuid4().hex[:12].upper()}"


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _halt_finding(
    *,
    stage_id: int,
    step_id: str,
    source: str,
    rule: str,
    message: str,
    block_name: str | None = None,
    quote: str | None = None,
) -> dict[str, Any]:
    return {
        "stage_id": stage_id,
        "step_id": step_id,
        "source": source,
        "rule": rule,
        "block_name": block_name,
        "quote": quote,
        "message": message,
    }


def _decode_step_blocks(
    step_data: Mapping[str, Any],
    *,
    fallback_checkpoint: str,
    type_by_name: Mapping[str, str],
    now: Callable[[], str],
) -> tuple[str | None, dict[str, SentinelBlock]]:
    """Extract canonical ``SentinelBlock``s (with ``ApprovalStamp`` if approved) from a step."""
    source_obj = step_data.get("working_copy") or step_data.get("latest_engine_version")
    if not isinstance(source_obj, Mapping):
        return None, {}
    digest = str(source_obj["sha256"]) if source_obj.get("sha256") else None

    latest_approval = step_data.get("latest_approval")
    stamp: ApprovalStamp | None = None
    if isinstance(latest_approval, Mapping):
        approved_by = latest_approval.get("approved_by")
        actor = (
            str(approved_by.get("lms_user_id") or "lms")
            if isinstance(approved_by, Mapping)
            else "lms"
        )
        stamp = ApprovalStamp(
            approved_at=str(latest_approval.get("approved_at") or now()),
            approved_by=actor,
            checkpoint=str(latest_approval.get("checkpoint_id") or fallback_checkpoint),
        )

    decoded: dict[str, SentinelBlock] = {}
    for block in source_obj.get("blocks") or ():
        name = str(block["name"])
        blk = SentinelBlock(
            name=name,
            type=type_by_name.get(name, "markdown"),
            payload=str(block["markdown"]),
        )
        decoded[name] = blk.stamped(stamp) if stamp is not None else blk
    return digest, decoded


@dataclass(frozen=True)
class StartStepJobReceipt:
    """Immediate receipt returned by ``POST /step-jobs``."""

    step_job_id: str
    run_id: str
    state: str
    already_running: bool = False

    def to_dict(self) -> dict[str, Any]:
        body: dict[str, Any] = {
            "contract_version": CONTRACT_VERSION,
            "step_job_id": self.step_job_id,
            "run_id": self.run_id,
            "state": self.state,
        }
        if self.already_running:
            body["already_running"] = True
        return body


@dataclass
class _LessonCounters:
    pipeline_calls: int = 0
    call_cap: int = DEFAULT_CALL_CAP
    reruns_used: int = 0
    rerun_budget: int = DEFAULT_RERUN_BUDGET

    def to_dict(self) -> dict[str, int]:
        return {
            "pipeline_calls": self.pipeline_calls,
            "call_cap": self.call_cap,
            "reruns_used": self.reruns_used,
            "rerun_budget": self.rerun_budget,
        }


@dataclass
class _StepJobRecord:
    step_job_id: str
    run_id: str
    lms_lesson_id: str
    step_id: str
    latest_event: dict[str, Any]
    active: bool = False


class _JobEmitter:
    """Internal seam owning v1 ``step_job_event`` assembly and monotonic delivery."""

    def __init__(
        self,
        *,
        lms_course_id: str,
        lms_lesson_id: str,
        step_id: str,
        stage_id: int,
        track: str,
        step_job_id: str,
        run_id: str,
        counters: _LessonCounters,
        sender: CallbackSender,
        now: Callable[[], str],
        record: _StepJobRecord | None = None,
    ) -> None:
        self._lms_course_id = lms_course_id
        self._lms_lesson_id = lms_lesson_id
        self._step_id = step_id
        self._stage_id = stage_id
        self._track = track
        self._step_job_id = step_job_id
        self._run_id = run_id
        self._counters = counters
        self._sender = sender
        self._now = now
        self.record = record

    def _emit(
        self,
        *,
        state: str,
        phase: dict[str, str] | None = None,
        workflow_role: str | None = None,
        checkpoint_id: str | None = None,
        awaiting_checkpoints: Sequence[str] = (),
        co_signoffs: dict[str, Any] | None = None,
        reopen_script: bool = False,
        stale_reason: dict[str, Any] | None = None,
        version_id: str | None = None,
        halt: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "contract_version": CONTRACT_VERSION,
            "step_job_id": self._step_job_id,
            "run_id": self._run_id,
            "lms_course_id": self._lms_course_id,
            "lms_lesson_id": self._lms_lesson_id,
            "step_id": self._step_id,
            "stage_id": self._stage_id,
            "track": self._track,
            "workflow_role": workflow_role,
            "seq": 1,
            "state": state,
            "phase": phase,
            "checkpoint_id": checkpoint_id,
            "awaiting_checkpoints": list(awaiting_checkpoints),
            "co_signoffs": co_signoffs,
            "reopen_script": reopen_script,
            "stale_reason": stale_reason,
            "version_id": version_id,
            "halt": halt,
            "counters": self._counters.to_dict(),
            "at": self._now(),
        }
        sent = self._sender.emit(payload)
        if self.record is not None:
            self.record.latest_event = sent
        return sent

    def queued(self) -> dict[str, Any]:
        return self._emit(state="queued")

    def running(self, code: str, label: str) -> dict[str, Any]:
        return self._emit(state="running", phase={"code": code, "label": label})

    def approved(self, *, version_id: str | None = None) -> dict[str, Any]:
        return self._emit(state="approved", version_id=version_id)

    def skipped(self) -> dict[str, Any]:
        return self._emit(state="skipped")

    def transition(self, transition: StageTransition, *, version_id: str) -> dict[str, Any]:
        return self._emit(
            state=transition.state,
            workflow_role=transition.workflow_role,
            checkpoint_id=transition.checkpoint_id,
            awaiting_checkpoints=transition.awaiting_checkpoints,
            co_signoffs=transition.co_signoffs,
            version_id=version_id,
        )

    def halted(
        self,
        *,
        kind: str,
        message: str,
        findings: Sequence[dict[str, Any]] = (),
        checkpoint_id: str | None = None,
        workflow_role: str | None = None,
    ) -> dict[str, Any]:
        return self._emit(
            state="halted",
            workflow_role=workflow_role,
            checkpoint_id=checkpoint_id,
            awaiting_checkpoints=(checkpoint_id,) if checkpoint_id else (),
            halt={"kind": kind, "message": message, "findings": list(findings)},
        )

    def stale(
        self,
        *,
        stale_reason: dict[str, Any],
        reopen_script: bool = False,
        checkpoint_id: str | None = None,
        workflow_role: str | None = None,
    ) -> dict[str, Any]:
        return self._emit(
            state="stale",
            workflow_role=workflow_role,
            checkpoint_id=checkpoint_id,
            awaiting_checkpoints=(checkpoint_id,) if checkpoint_id else (),
            reopen_script=reopen_script,
            stale_reason=stale_reason,
        )


class StepJobService:
    """Runs Course Builder step jobs deterministically against :class:`LmsClient`."""

    def __init__(
        self,
        *,
        lms_client: LmsClient,
        runs_root: Path,
        registry_path: Path = DEFAULT_REGISTRY_DIR,
        specs_root: Path = DEFAULT_SPECS_DIR,
        generator_factory: Callable[[], GeneratorRunner] = FakeGenerator,
        quality_checker_factory: Callable[[], QualityChecker] | None = None,
        call_cap: int = DEFAULT_CALL_CAP,
        rerun_budget: int = DEFAULT_RERUN_BUDGET,
        now: Callable[[], str] = _utc_now,
    ) -> None:
        self._lms = lms_client
        self._runs_root = Path(runs_root)
        self._runs_root.mkdir(parents=True, exist_ok=True)
        self._registry = StepRegistry.load(registry_path)
        self._policy = BuilderDagPolicy(self._registry)
        self._specs_root = Path(specs_root)
        self._generator_factory = generator_factory
        self._quality_checker_factory = quality_checker_factory or (
            lambda: GeneratorQualityChecker(self._generator_factory())
        )
        self._call_cap = call_cap
        self._rerun_budget = rerun_budget
        self._now = now

        self._by_idempotency: dict[str, str] = {}
        self._jobs: dict[str, _StepJobRecord] = {}
        self._active_by_lesson_step: dict[tuple[str, str], str] = {}
        self._counters_by_lesson: dict[str, _LessonCounters] = {}
        self._run_id_by_lesson: dict[str, str] = {}
        self._run_dir_by_id: dict[str, Path] = {}

    def _counters(self, lms_lesson_id: str) -> _LessonCounters:
        counters = self._counters_by_lesson.get(lms_lesson_id)
        if counters is None:
            counters = _LessonCounters(call_cap=self._call_cap, rerun_budget=self._rerun_budget)
            self._counters_by_lesson[lms_lesson_id] = counters
        return counters

    def raise_call_cap(self, lms_lesson_id: str, new_cap: int) -> dict[str, int]:
        """Raise a lesson's per-lesson pipeline call cap (ADR 0020)."""
        counters = self._counters(lms_lesson_id)
        if isinstance(new_cap, bool) or new_cap <= counters.call_cap:
            raise StepJobError(
                f"new_cap ({new_cap}) must be greater than current call_cap ({counters.call_cap}).",
                code="invalid_call_cap",
                status_code=422,
                reference=new_error_ref(),
            )
        counters.call_cap = new_cap
        return counters.to_dict()

    def get_step_job(self, step_job_id: str) -> dict[str, Any]:
        """Return the latest ``step_job_status`` snapshot for ``step_job_id``."""
        record = self._jobs.get(step_job_id)
        if record is None:
            raise StepJobError(
                f"Unknown step_job_id: {step_job_id}",
                code="step_job_not_found",
                status_code=404,
                reference=new_error_ref(),
            )
        return dict(record.latest_event)

    def run_dir_for(self, run_id: str) -> Path | None:
        """Return the on-disk run directory for ``run_id``, if created."""
        cached = self._run_dir_by_id.get(run_id)
        if cached is not None and (cached / "run.json").exists():
            return cached
        for candidate in sorted(self._runs_root.glob(f"*-{run_id}")):
            if (candidate / "run.json").exists():
                self._run_dir_by_id[run_id] = candidate
                return candidate
        return None

    def compute_impacted_steps(
        self,
        edited_step_id: str,
        edited_blocks: Sequence[str],
        *,
        phase: str = "3",
        lesson_type: str = "standard",
    ) -> list[str]:
        """Compute downstream stages & quality checks impacted by editing ``edited_blocks``."""
        return self._policy.impacted_steps(
            edited_step_id, edited_blocks, phase=phase, lesson_type=lesson_type
        )

    def start_step_job(self, payload: Mapping[str, Any]) -> StartStepJobReceipt:
        """Accept and execute one Course Builder step job."""
        req = parse_start_request(payload)
        if req.idempotency_key in self._by_idempotency:
            existing = self._jobs[self._by_idempotency[req.idempotency_key]]
            return StartStepJobReceipt(
                step_job_id=existing.step_job_id,
                run_id=existing.run_id,
                state=str(existing.latest_event["state"]),
                already_running=True,
            )

        lesson_step_key = (req.lms_lesson_id, req.step_id)
        if lesson_step_key in self._active_by_lesson_step:
            existing = self._jobs[self._active_by_lesson_step[lesson_step_key]]
            return StartStepJobReceipt(
                step_job_id=existing.step_job_id,
                run_id=existing.run_id,
                state=str(existing.latest_event["state"]),
                already_running=True,
            )

        counters = self._counters(req.lms_lesson_id)
        if req.charge == "rerun" and counters.reruns_used >= counters.rerun_budget:
            raise StepJobError(
                f"Re-run budget ({counters.reruns_used} of {counters.rerun_budget}) "
                "has been used for this lesson.",
                code="rerun_budget_used_up",
                status_code=409,
                reference=new_error_ref(),
            )
        if req.charge == "pipeline" and counters.pipeline_calls >= counters.call_cap:
            raise StepJobError(
                f"Pipeline call cap ({counters.pipeline_calls} of {counters.call_cap}) "
                "has been reached for this lesson.",
                code="call_cap_reached",
                status_code=409,
                reference=new_error_ref(),
            )

        step_job_id = _new_step_job_id()
        run_id = (
            req.run_id
            or self._run_id_by_lesson.get(req.lms_lesson_id)
            or f"{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:8]}"
        )
        self._run_id_by_lesson[req.lms_lesson_id] = run_id

        emitter = _JobEmitter(
            lms_course_id=req.lms_course_id,
            lms_lesson_id=req.lms_lesson_id,
            step_id=req.step_id,
            stage_id=req.stage_id,
            track=req.track,
            step_job_id=step_job_id,
            run_id=run_id,
            counters=counters,
            sender=CallbackSender(client=self._lms),
            now=self._now,
        )
        emitted_queued = emitter.queued()
        record = _StepJobRecord(
            step_job_id=step_job_id,
            run_id=run_id,
            lms_lesson_id=req.lms_lesson_id,
            step_id=req.step_id,
            latest_event=emitted_queued,
            active=True,
        )
        emitter.record = record
        self._jobs[step_job_id] = record
        self._by_idempotency[req.idempotency_key] = step_job_id
        self._active_by_lesson_step[lesson_step_key] = step_job_id

        try:
            self._execute_step_job(req, record, emitter, counters)
        finally:
            record.active = False
            self._active_by_lesson_step.pop(lesson_step_key, None)

        return StartStepJobReceipt(step_job_id=step_job_id, run_id=run_id, state="queued")

    def reopen_video_track(
        self,
        *,
        lms_course_id: str,
        lms_lesson_id: str,
        run_id: str,
        reopen_note_id: str,
        triggered_by_user_id: str,
    ) -> list[dict[str, Any]]:
        """Mark Track B steps stale after SME Step 6 ``reopen_script`` (keeps Track A approved)."""
        reopen_note = self._lms.get_send_back(reopen_note_id)
        notes_text = " ".join(
            str(n["text"]).strip()
            for n in (reopen_note.get("notes") or ())
            if isinstance(n, Mapping) and str(n.get("text") or "").strip()
        ) or "Script reopened by SME at Final Lesson Approval."
        stale_reason = {
            "triggered_by_checkpoint": "final_lesson_approval",
            "triggered_by_user_id": triggered_by_user_id,
            "notes": notes_text,
            "at": self._now(),
        }
        counters = self._counters(lms_lesson_id)
        emitted: list[dict[str, Any]] = []
        for track_step_id in VIDEO_TRACK_REOPEN_STEPS:
            role = self._policy.checkpoint_role(track_step_id)
            emitter = _JobEmitter(
                lms_course_id=lms_course_id,
                lms_lesson_id=lms_lesson_id,
                step_id=track_step_id,
                stage_id=2,
                track="video_track",
                step_job_id=_new_step_job_id(),
                run_id=run_id,
                counters=counters,
                sender=CallbackSender(client=self._lms),
                now=self._now,
            )
            emitted.append(
                emitter.stale(
                    stale_reason=stale_reason,
                    reopen_script=True,
                    checkpoint_id=track_step_id if role is not None else None,
                    workflow_role=role,
                )
            )
        self._emit_review_notification(
            notification_type="script_reopened",
            run_id=run_id,
            lms_course_id=lms_course_id,
            lms_lesson_id=lms_lesson_id,
            step_id="technical_script_edit",
            action_roles=["Editor"],
            inform_roles=["Video Editor"],
            summary=notes_text,
            attempt=max(1, counters.reruns_used + 1),
        )
        return emitted

    def mark_downstream_stale(
        self,
        *,
        lms_course_id: str,
        lms_lesson_id: str,
        run_id: str,
        edited_step_id: str,
        edited_blocks: Sequence[str],
        triggered_by_user_id: str,
        notes: str,
        phase: str = "3",
        lesson_type: str = "standard",
    ) -> list[dict[str, Any]]:
        """Emit schema-valid ``state="stale"`` events for every impacted downstream step."""
        impacted = self.compute_impacted_steps(
            edited_step_id, edited_blocks, phase=phase, lesson_type=lesson_type
        )
        if not impacted:
            return []
        edited_def = self._registry.lookup(edited_step_id, phase, lesson_type)
        stale_reason = {
            "triggered_by_checkpoint": edited_def.review_node or "lesson_plan_review",
            "triggered_by_user_id": triggered_by_user_id,
            "notes": notes.strip() or f"Upstream edit on {edited_step_id}.",
            "at": self._now(),
        }
        counters = self._counters(lms_lesson_id)
        emitted: list[dict[str, Any]] = []
        for target_id in impacted:
            stage_id, track = self._policy.stage_and_track(target_id)
            emitter = _JobEmitter(
                lms_course_id=lms_course_id,
                lms_lesson_id=lms_lesson_id,
                step_id=target_id,
                stage_id=stage_id,
                track=track,
                step_job_id=_new_step_job_id(),
                run_id=run_id,
                counters=counters,
                sender=CallbackSender(client=self._lms),
                now=self._now,
            )
            emitted.append(emitter.stale(stale_reason=stale_reason))
        return emitted

    # --- Internal execution flow -----------------------------------------

    def _execute_step_job(
        self,
        req: StartStepJobRequest,
        record: _StepJobRecord,
        emitter: _JobEmitter,
        counters: _LessonCounters,
    ) -> None:
        emitter.running("fetching", "Fetching inputs from LMS")
        try:
            lesson_identity = self._lms.get_lesson_identity(req.lms_lesson_id)
            course_map = self._lms.get_course_map(req.lms_course_id)
            step_current = self._lms.get_step_current(req.lms_lesson_id, req.step_id)
            send_back = (
                self._lms.get_send_back(req.send_back_id)
                if req.send_back_id is not None
                else None
            )
            reopen_note = (
                self._lms.get_send_back(str(req.approval_ref["reopen_note_id"]))
                if (
                    req.approval_ref is not None
                    and req.approval_ref.get("reopen_script") is True
                    and req.approval_ref.get("reopen_note_id")
                )
                else None
            )
        except LmsClientError as exc:
            emitter.halted(
                kind="engine_error",
                message=str(exc),
                findings=[
                    _halt_finding(
                        stage_id=req.stage_id,
                        step_id=req.step_id,
                        source="preflight",
                        rule="lms_fetch_failed",
                        message=str(exc),
                    )
                ],
            )
            return

        # Phase-1 quiz skip (ADR 0024): 0 model calls
        if req.step_id in {str(s) for s in (lesson_identity.get("skipped_step_ids") or ())}:
            emitter.skipped()
            return

        if canonical_blocks_sha256(course_map["blocks"]) != course_map["sha256"]:
            msg = "Fetched course_map sha256 did not match canonical block digest."
            emitter.halted(
                kind="preflight",
                message=msg,
                findings=[
                    _halt_finding(
                        stage_id=req.stage_id,
                        step_id=req.step_id,
                        source="preflight",
                        rule="input_hash_mismatch",
                        message=msg,
                    )
                ],
            )
            return

        cosign_error = self._policy.validate_cosign(req.approval_ref)
        if cosign_error is not None:
            emitter.halted(
                kind="missing_prior_signoff",
                message=cosign_error,
                findings=[
                    _halt_finding(
                        stage_id=req.stage_id,
                        step_id=req.step_id,
                        source="checkpoint",
                        rule="missing_prior_signoff",
                        message=cosign_error,
                    )
                ],
            )
            return

        job, loaded_bundle, prior_blocks = self._build_job_and_inputs(
            lesson_identity=lesson_identity,
            course_map=course_map,
            step_current=step_current,
            send_back=send_back,
            mode=req.mode,
            track=req.track,
        )
        store = self._open_or_create_store(record.run_id, job)
        if req.approval_ref is not None:
            self._mirror_approval_ref(store, req.approval_ref, reopen_note=reopen_note)

        if req.step_id in self._registry.quality_checks:
            self._execute_quality_check(
                req=req,
                record=record,
                emitter=emitter,
                counters=counters,
                job=job,
                store=store,
                course_map=course_map,
                step_current=step_current,
                send_back=send_back,
                reopen_note=reopen_note,
            )
            return

        stale_dep = self._check_join_dependencies(
            req.lms_lesson_id, req.step_id, pipeline_name=job.pipeline
        )
        if stale_dep is not None:
            emitter.halted(
                kind="preflight",
                message=stale_dep,
                findings=[
                    _halt_finding(
                        stage_id=req.stage_id,
                        step_id=req.step_id,
                        source="preflight",
                        rule="stale_upstream_track",
                        message=stale_dep,
                    )
                ],
            )
            return

        step_def = self._registry.lookup(req.step_id, job.lesson.phase, job.lesson.lesson_type)
        try:
            upstream_digests = self._fetch_upstream_blocks(
                lms_lesson_id=req.lms_lesson_id,
                step_id=req.step_id,
                step_def=step_def,
                prior_blocks=prior_blocks,
                pipeline_name=job.pipeline,
            )
        except LmsClientError as exc:
            emitter.halted(
                kind="engine_error",
                message=str(exc),
                findings=[
                    _halt_finding(
                        stage_id=req.stage_id,
                        step_id=req.step_id,
                        source="preflight",
                        rule="lms_fetch_failed",
                        message=str(exc),
                    )
                ],
            )
            return

        self._stamp_fetch_trajectory(
            store=store,
            step_id=req.step_id,
            step_job_id=record.step_job_id,
            course_map=course_map,
            step_current=step_current,
            send_back=send_back,
            reopen_note=reopen_note,
            upstream_digests=upstream_digests,
        )

        emitter.running("writing", f"Writing {step_def.label}")
        writer = LedgerWriter(store.path / "ledger.sqlite3", run_id=record.run_id)
        spec_loader = parse_spec_source(f"local:{self._specs_root}")
        from .specs import SpecLoader

        budget = CallBudget(cap=max(1, counters.call_cap - counters.pipeline_calls))
        runner = LadderRunner(
            agent=self._generator_factory(),
            spec_loader=SpecLoader(spec_loader),
            gate_registry=default_gate_registry(),
            writer=writer,
            store=store,
            notifier=None,  # ADR 0022: zero external notifications on builder path
            budget=budget,
        )
        runner.source_bundle = loaded_bundle

        try:
            outcome = runner.run(step_def, job, prior_blocks=prior_blocks)
        except EngineError as exc:
            emitter.halted(kind="engine_error", message=str(exc))
            return
        finally:
            writer.close()

        if req.charge == "rerun":
            counters.reruns_used += 1
        else:
            counters.pipeline_calls += max(1, budget.spent)

        emitter.running("checking", "Checking deterministic gates")
        if not outcome.passed:
            emitter.halted(
                kind="gates_failed",
                message=f"Deterministic gates failed on {req.step_id}.",
                findings=self._collect_halt_findings(step_def, outcome),
                checkpoint_id=step_def.review_node,
                workflow_role=self._policy.checkpoint_role(step_def.review_node),
            )
            return

        emitter.running("saving", "Saving version to LMS")
        blocks = [
            {"name": name, "markdown": block.payload} for name, block in outcome.blocks.items()
        ]
        spec_sha = {doc.path: doc.sha256 for doc in outcome.spec_docs}
        version_payload: dict[str, Any] = {
            "contract_version": CONTRACT_VERSION,
            "step_job_id": record.step_job_id,
            "run_id": record.run_id,
            "step_id": req.step_id,
            "track": req.track,
            "blocks": blocks,
            "sha256": canonical_blocks_sha256(blocks),
            "source": {
                "stage_id": step_def.stage_id,
                "skill_id": step_def.skill_id,
                "skill_version": self._resolve_skill_version(store, step_def, spec_sha),
                "spec_sha": spec_sha,
            },
        }
        version_id = str(
            self._lms.add_version(req.lms_lesson_id, req.step_id, version_payload)["version_id"]
        )
        transition = self._policy.post_stage_transition(step_def, pipeline_name=job.pipeline)
        emitter.transition(transition, version_id=version_id)
        if transition.state == "needs_review":
            attempt = max(1, counters.reruns_used + 1)
            for cp_id in transition.awaiting_checkpoints:
                cp_role = self._policy.checkpoint_role(cp_id)
                if not cp_role:
                    continue
                self._emit_review_notification(
                    notification_type="review_ready",
                    run_id=record.run_id,
                    lms_course_id=req.lms_course_id,
                    lms_lesson_id=None if req.track == "course" else req.lms_lesson_id,
                    step_id=cp_id,
                    action_roles=[cp_role],
                    inform_roles=[],
                    summary=f"{cp_id.replace('_', ' ').title()} is ready for {cp_role} review.",
                    attempt=attempt,
                )

    def _execute_quality_check(
        self,
        *,
        req: StartStepJobRequest,
        record: _StepJobRecord,
        emitter: _JobEmitter,
        counters: _LessonCounters,
        job: JobFile,
        store: RunStore,
        course_map: Mapping[str, Any],
        step_current: Mapping[str, Any],
        send_back: Mapping[str, Any] | None,
        reopen_note: Mapping[str, Any] | None,
    ) -> None:
        qc_def = self._registry.quality_checks[req.step_id]
        steps_to_judge = (
            self._policy.all_stage_ids(pipeline_name=job.pipeline)
            if qc_def.whole_scope
            else ((qc_def.judges_step_id,) if qc_def.judges_step_id else ())
        )
        judged_blocks: dict[str, SentinelBlock] = {}
        upstream_digests: dict[str, str] = {}
        for target_step_id in steps_to_judge:
            try:
                judged_step = self._lms.get_step_current(req.lms_lesson_id, target_step_id)
            except LmsClientError as exc:
                if qc_def.whole_scope and exc.status_code == 404:
                    continue
                emitter.halted(kind="engine_error", message=str(exc))
                return
            digest, decoded = _decode_step_blocks(
                judged_step,
                fallback_checkpoint=target_step_id,
                type_by_name={},
                now=self._now,
            )
            if digest:
                upstream_digests[target_step_id] = digest
            judged_blocks.update(decoded)

        self._stamp_fetch_trajectory(
            store=store,
            step_id=req.step_id,
            step_job_id=record.step_job_id,
            course_map=course_map,
            step_current=step_current,
            send_back=send_back,
            reopen_note=reopen_note,
            upstream_digests=upstream_digests,
        )

        emitter.running("judging", f"Running {qc_def.label}")
        verdict = self._quality_checker_factory().judge(qc_def, judged_blocks, job, attempt=1)
        if req.charge == "rerun":
            counters.reruns_used += 1
        else:
            counters.pipeline_calls += 1

        if verdict.passed:
            emitter.approved()
            return

        findings = [
            _halt_finding(
                stage_id=req.stage_id,
                step_id=qc_def.judges_step_id or req.step_id,
                source="quality_check",
                rule=f.criterion_id,
                quote=f.evidence or None,
                message=f.reason or f.title,
            )
            for f in verdict.failures
        ]
        emitter.halted(
            kind="quality_check_failed",
            message=f"{qc_def.label} failed with {len(findings)} finding(s).",
            findings=findings,
        )

    def _fetch_upstream_blocks(
        self,
        *,
        lms_lesson_id: str,
        step_id: str,
        step_def: StepDefinition,
        prior_blocks: dict[str, SentinelBlock],
        pipeline_name: str,
    ) -> dict[str, str]:
        type_by_name = {spec.name: spec.type for spec in step_def.input_contract}
        missing = {name for name in type_by_name if name not in prior_blocks}
        if not missing:
            return {}
        digests: dict[str, str] = {}
        for upstream_id in self._policy.upstream_step_ids(step_id, pipeline_name=pipeline_name):
            if not missing:
                break
            try:
                step_data = self._lms.get_step_current(lms_lesson_id, upstream_id)
            except LmsClientError as exc:
                if exc.status_code == 404:
                    continue
                raise
            digest, decoded = _decode_step_blocks(
                step_data,
                fallback_checkpoint=upstream_id,
                type_by_name=type_by_name,
                now=self._now,
            )
            if digest and decoded:
                digests[upstream_id] = digest
            prior_blocks.update(decoded)
            missing.difference_update(decoded.keys())
        return digests

    def _check_join_dependencies(
        self, lms_lesson_id: str, step_id: str, *, pipeline_name: str
    ) -> str | None:
        for dep_id in self._policy.join_dependencies(step_id, pipeline_name=pipeline_name):
            try:
                dep_step = self._lms.get_step_current(lms_lesson_id, dep_id)
            except LmsClientError as exc:
                if exc.status_code == 404:
                    continue
                return str(exc)
            if dep_step.get("state") == "stale":
                return (
                    f"Cannot run {step_id!r} while upstream dependency {dep_id!r} is stale "
                    "(reopened script must complete Video Track handoff first)."
                )
        return None

    def _resolve_skill_version(
        self, store: RunStore, step_def: StepDefinition, spec_sha: Mapping[str, str]
    ) -> str:
        stamped = store.record.skill_versions.get(step_def.step_id)
        if stamped:
            return str(stamped)
        digest_src = "\n".join(f"{k}:{v}" for k, v in sorted(spec_sha.items())) or step_def.step_id
        return f"git:{_sha256_text(digest_src)[:12]}"

    def _build_job_and_inputs(
        self,
        *,
        lesson_identity: Mapping[str, Any],
        course_map: Mapping[str, Any],
        step_current: Mapping[str, Any],
        send_back: Mapping[str, Any] | None,
        mode: str,
        track: str,
    ) -> tuple[JobFile, LoadedSourceBundle, dict[str, SentinelBlock]]:
        unit_num = int(lesson_identity["unit_number"])
        lesson_num = int(lesson_identity["lesson_number"])
        subject = str(lesson_identity["course_slug"]).split("-")[0].upper()
        lesson = LessonIdentity(
            unit=f"unit-{unit_num:02d}-{lesson_identity['unit_id']}",
            lesson_id=str(lesson_identity["lesson_slug"]),
            phase=str(lesson_identity["phase"]),
            lesson_type=str(lesson_identity["lesson_type"]),
            title=str(lesson_identity["title"]),
            lesson_number=lesson_num,
            subject=subject,
        )
        map_text = "\n\n".join(f"## {b['name']}\n\n{b['markdown']}" for b in course_map["blocks"])
        docs = [LoadedDocument(name="course_map.md", sha256=_sha256_text(map_text), text=map_text)]
        if mode == "keep_my_edits" and step_current.get("working_copy") is not None:
            wc = step_current["working_copy"]
            wc_text = "\n\n".join(f"## {b['name']}\n\n{b['markdown']}" for b in wc["blocks"])
            docs.append(
                LoadedDocument(name="working_copy.md", sha256=_sha256_text(wc_text), text=wc_text)
            )
        feedback_text = self._format_send_back_feedback(send_back)
        if feedback_text is not None:
            docs.append(
                LoadedDocument(
                    name="send_back_feedback.md",
                    sha256=_sha256_text(feedback_text),
                    text=feedback_text,
                )
            )
        loaded_bundle = LoadedSourceBundle(
            kind="inline",
            location="lms:course-map",
            documents=tuple(docs),
            sha256=LoadedSourceBundle.bundle_hash(docs),
        )
        is_course_lane = track == "course"
        job = JobFile(
            lesson=lesson,
            source_bundle=SourceBundle(kind="inline", location=map_text),
            options=RunOptions(
                spec_source=f"local:{self._specs_root}",
                model="mock",
                dry_run_emit=True,
                path=PATH_BUILDER,
            ),
            pipeline=COURSE_PIPELINE if is_course_lane else DEFAULT_PIPELINE,
            course=(
                self._course_framework_from_map(course_map, subject=subject)
                if is_course_lane
                else None
            ),
        )
        prior_blocks = {
            str(b["name"]): SentinelBlock(
                name=str(b["name"]), type="markdown", payload=str(b["markdown"])
            )
            for b in course_map["blocks"]
        }
        if is_course_lane and "course_scaffolding" not in prior_blocks:
            prior_blocks["course_scaffolding"] = SentinelBlock(
                name="course_scaffolding", type="text", payload=map_text
            )
        if send_back is not None and mode == "keep_my_edits":
            wc = step_current.get("working_copy")
            if isinstance(wc, Mapping):
                for b in wc.get("blocks") or ():
                    prior_blocks[str(b["name"])] = SentinelBlock(
                        name=str(b["name"]), type="markdown", payload=str(b["markdown"])
                    )
        return job, loaded_bundle, prior_blocks

    def _course_framework_from_map(
        self, course_map: Mapping[str, Any], *, subject: str
    ) -> CourseFramework:
        raw_structure = course_map.get("course_structure")
        raw_units = raw_structure.get("units") if isinstance(raw_structure, Mapping) else None
        units: list[CourseUnit] = []
        if isinstance(raw_units, list):
            for idx, item in enumerate(raw_units, start=1):
                if not isinstance(item, Mapping):
                    continue
                lessons = tuple(
                    str(les.get("title") or f"Lesson {lidx}")
                    for lidx, les in enumerate(item.get("lessons") or (), start=1)
                    if isinstance(les, Mapping)
                ) or ("Lesson 1",)
                units.append(
                    CourseUnit(title=str(item.get("title") or f"Unit {idx}"), lessons=lessons)
                )
        if not units:
            units = [
                CourseUnit(
                    title="Unit 1 — Foundations",
                    lessons=tuple(f"Lesson {i}" for i in range(1, 9)),
                )
            ]
        return CourseFramework(
            subject=subject,
            title=str(course_map["course_title"]),
            description=f"Course outline for {course_map['course_title']}.",
            units=tuple(units),
            course_id=str(course_map["lms_course_id"]),
        )

    def _open_or_create_store(self, run_id: str, job: JobFile) -> RunStore:
        if self.run_dir_for(run_id) is not None:
            return RunStore.open(self._runs_root, run_id)
        store = RunStore.create(self._runs_root, job=job.to_dict(), run_id=run_id)
        self._run_dir_by_id[run_id] = store.path
        return store

    def _stamp_fetch_trajectory(
        self,
        *,
        store: RunStore,
        step_id: str,
        step_job_id: str,
        course_map: Mapping[str, Any],
        step_current: Mapping[str, Any],
        send_back: Mapping[str, Any] | None,
        reopen_note: Mapping[str, Any] | None,
        upstream_digests: Mapping[str, str] | None = None,
    ) -> None:
        traj_dir = store.path / "trajectories"
        traj_dir.mkdir(parents=True, exist_ok=True)
        entry = {
            "kind": "lms_fetch",
            "step_job_id": step_job_id,
            "step_id": step_id,
            "at": self._now(),
            "course_map_version_id": course_map["version_id"],
            "course_map_sha256": course_map["sha256"],
            "working_copy_sha256": (
                step_current["working_copy"]["sha256"]
                if step_current.get("working_copy") is not None
                else None
            ),
            "upstream_digests": dict(upstream_digests or {}),
            "send_back_id": send_back["send_back_id"] if send_back is not None else None,
            "reopen_note_id": reopen_note["send_back_id"] if reopen_note is not None else None,
        }
        with (traj_dir / f"{step_id}.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, sort_keys=True) + "\n")

    def _mirror_approval_ref(
        self,
        store: RunStore,
        approval_ref: Mapping[str, Any],
        *,
        reopen_note: Mapping[str, Any] | None,
    ) -> None:
        approvals_dir = store.path / "approvals"
        approvals_dir.mkdir(parents=True, exist_ok=True)
        checkpoint_id = str(approval_ref.get("checkpoint_id") or "upstream")
        record = {
            "approval_ref": dict(approval_ref),
            "reopen_note": dict(reopen_note) if reopen_note is not None else None,
            "mirrored_at": self._now(),
        }
        (approvals_dir / f"{checkpoint_id}.json").write_text(
            json.dumps(record, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    def _format_send_back_feedback(self, send_back: Mapping[str, Any] | None) -> str | None:
        if send_back is None:
            return None
        lines = [f"Send-back ({send_back['mode']}) from {send_back['from_checkpoint_id']}:"]
        for note in send_back.get("notes") or ():
            block = note.get("block_name") or "overall"
            category = note.get("defect_category") or "general"
            lines.append(f"- [{block} / {category}] {note['text']}")
        return "\n".join(lines)

    def _emit_review_notification(
        self,
        *,
        notification_type: str,
        run_id: str,
        lms_course_id: str,
        lms_lesson_id: str | None,
        step_id: str,
        action_roles: list[str],
        inform_roles: list[str],
        summary: str,
        attempt: int,
    ) -> dict[str, Any]:
        _stage, track = self._policy.stage_and_track(step_id)
        role_tag = "+".join(action_roles) if action_roles else "none"
        payload: dict[str, Any] = {
            "contract_version": CONTRACT_VERSION,
            "notification_type": notification_type,
            "idempotency_key": f"{run_id}:{step_id}:{attempt}:{notification_type}:{role_tag}",
            "run_id": run_id,
            "lms_course_id": lms_course_id,
            "lms_lesson_id": lms_lesson_id,
            "track": track,
            "step_id": step_id,
            "label": step_id.replace("_", " ").upper(),
            "attempt": attempt,
            "action_roles": list(action_roles),
            "inform_roles": list(inform_roles),
            "completed_roles": [],
            "summary": summary,
            "at": self._now(),
        }
        self._lms.post_review_notification(payload)
        return payload

    def _collect_halt_findings(
        self, step_def: StepDefinition, outcome: Any
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for gate_round in getattr(outcome, "rounds", ()):
            for verdict in getattr(gate_round, "verdicts", ()):
                for finding in getattr(verdict, "findings", ()):
                    results.append(
                        _halt_finding(
                            stage_id=int(step_def.stage_id or 0),
                            step_id=step_def.step_id,
                            source="gate",
                            rule=str(finding.code),
                            block_name=finding.sentinel,
                            message=str(finding.message),
                        )
                    )
        return results
