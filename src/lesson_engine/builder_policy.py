"""Pure, zero-I/O Course Builder policy module (DAG transitions, co-sign, impact).

Consolidates every Course Builder decision that depends only on
:class:`~lesson_engine.registry.StepRegistry` and request payloads -- zero LMS
I/O, zero filesystem access, zero model calls:

- :func:`parse_start_request`: validates IDs-only ``start_step_job`` payloads
  into a typed :class:`StartStepJobRequest`.
- :class:`BuilderDagPolicy`: resolves checkpoint roles, sequential ``ID -> SME``
  co-sign requirements, post-stage transitions (including parallel forks and
  quality-check handoffs), upstream step dependencies, and transitive
  downstream edit impact (ADR 0013).
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .errors import StepJobError
from .job import DEFAULT_PIPELINE
from .registry import StepDefinition, StepRegistry

CONTRACT_VERSION = "v1"

_VALID_MODES = frozenset({"normal", "keep_my_edits", "fresh"})
_VALID_CHARGES = frozenset({"pipeline", "rerun"})
_VALID_TRACKS = frozenset({"course", "plan", "build3", "lesson_track", "video_track", "publish"})
_REQUIRED_START_KEYS = frozenset(
    {
        "contract_version",
        "idempotency_key",
        "lms_course_id",
        "lms_lesson_id",
        "run_id",
        "step_id",
        "stage_id",
        "track",
        "mode",
        "charge",
        "approval_ref",
        "send_back_id",
        "requested_by",
    }
)

_STEP_STAGE_AND_TRACK: Mapping[str, tuple[int, str]] = {
    "course_outline": (0, "course"),
    "course_outline_approval": (0, "course"),
    "stage-0-skill-0": (0, "course"),
    "course_map_review": (0, "course"),
    "quality_check_0": (0, "course"),
    "stage-1-skill-1": (1, "plan"),
    "gospel_principle_selection": (1, "plan"),
    "stage-1-skill-1.2": (1, "plan"),
    "lesson_plan_review": (1, "plan"),
    "stage-2-skill-2": (2, "build3"),
    "quality_check_1": (2, "build3"),
    "stage-3-skill-3.1": (3, "build3"),
    "apply_it_selection": (3, "lesson_track"),
    "stage-3-skill-3.2": (3, "lesson_track"),
    "apply_it_cleanup_review": (3, "lesson_track"),
    "stage-4-skill-4": (4, "lesson_track"),
    "assessment_selection": (4, "lesson_track"),
    "quality_check_2": (4, "lesson_track"),
    "final_lesson_approval": (4, "lesson_track"),
    "script_review": (2, "video_track"),
    "technical_script_edit": (2, "video_track"),
    "video_production": (2, "video_track"),
    "video_handoff": (2, "video_track"),
    "stage-5-skill-5": (5, "publish"),
    "final_course_review": (5, "publish"),
    "quality_check_all": (5, "publish"),
}


def new_error_ref() -> str:
    """Return a short opaque correlation reference for v1 error envelopes."""
    return f"ref-{uuid.uuid4().hex[:10].upper()}"


@dataclass(frozen=True)
class StartStepJobRequest:
    """Typed, validated ``POST /step-jobs`` request (IDs-only, zero prose)."""

    idempotency_key: str
    lms_course_id: str
    lms_lesson_id: str
    run_id: str | None
    step_id: str
    stage_id: int
    track: str
    mode: str
    charge: str
    approval_ref: Mapping[str, Any] | None
    send_back_id: str | None
    requested_by_user_id: str
    requested_by_role: str


@dataclass(frozen=True)
class StageTransition:
    """Post-stage terminal state derived purely from the registry DAG."""

    state: str
    checkpoint_id: str | None
    workflow_role: str | None
    awaiting_checkpoints: tuple[str, ...]
    co_signoffs: dict[str, Any] | None


def _require_non_empty_str(mapping: Mapping[str, Any], key: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        raise StepJobError(
            f"`{key}` must be a non-empty string",
            code="invalid_request",
            status_code=422,
            reference=new_error_ref(),
        )
    return value.strip()


def _require_optional_str(mapping: Mapping[str, Any], key: str) -> str | None:
    value = mapping.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise StepJobError(
            f"`{key}` must be null or a non-empty string.",
            code="invalid_request",
            status_code=422,
            reference=new_error_ref(),
        )
    return value.strip()


def parse_start_request(payload: Mapping[str, Any]) -> StartStepJobRequest:
    """Validate a v1 ``start_step_job`` payload into a :class:`StartStepJobRequest`."""
    if not isinstance(payload, Mapping):
        raise StepJobError(
            "Request body must be a JSON object.",
            code="invalid_request",
            status_code=422,
            reference=new_error_ref(),
        )
    unknown = sorted(set(payload) - _REQUIRED_START_KEYS)
    if unknown:
        raise StepJobError(
            f"Unknown fields on start_step_job request: {unknown}",
            code="invalid_request",
            status_code=422,
            reference=new_error_ref(),
        )
    missing = sorted(_REQUIRED_START_KEYS - set(payload))
    if missing:
        raise StepJobError(
            f"Missing required fields on start_step_job request: {missing}",
            code="invalid_request",
            status_code=422,
            reference=new_error_ref(),
        )
    if payload.get("contract_version") != CONTRACT_VERSION:
        raise StepJobError(
            f"Unsupported contract_version: {payload.get('contract_version')!r}",
            code="unsupported_contract_version",
            status_code=422,
            reference=new_error_ref(),
        )

    stage_id = payload.get("stage_id")
    if isinstance(stage_id, bool) or not isinstance(stage_id, int) or stage_id not in range(6):
        raise StepJobError(
            "`stage_id` must be an integer between 0 and 5.",
            code="invalid_request",
            status_code=422,
            reference=new_error_ref(),
        )

    track = _require_non_empty_str(payload, "track")
    if track not in _VALID_TRACKS:
        raise StepJobError(
            f"Invalid track: {track!r}",
            code="invalid_request",
            status_code=422,
            reference=new_error_ref(),
        )

    mode = _require_non_empty_str(payload, "mode")
    if mode not in _VALID_MODES:
        raise StepJobError(
            f"Invalid mode: {mode!r}",
            code="invalid_request",
            status_code=422,
            reference=new_error_ref(),
        )

    charge = _require_non_empty_str(payload, "charge")
    if charge not in _VALID_CHARGES:
        raise StepJobError(
            f"Invalid charge: {charge!r}",
            code="invalid_request",
            status_code=422,
            reference=new_error_ref(),
        )

    run_id = _require_optional_str(payload, "run_id")
    send_back_id = _require_optional_str(payload, "send_back_id")
    if charge == "rerun" and send_back_id is None and mode != "normal":
        raise StepJobError(
            "A send-back re-run must provide `send_back_id`.",
            code="missing_send_back_id",
            status_code=422,
            reference=new_error_ref(),
        )

    requested_by = payload.get("requested_by")
    if not isinstance(requested_by, Mapping):
        raise StepJobError(
            "`requested_by` must be an object.",
            code="invalid_request",
            status_code=422,
            reference=new_error_ref(),
        )
    requested_by_user_id = _require_non_empty_str(requested_by, "lms_user_id")
    requested_by_role = _require_non_empty_str(requested_by, "workflow_role")

    raw_approval_ref = payload.get("approval_ref")
    if raw_approval_ref is not None and not isinstance(raw_approval_ref, Mapping):
        raise StepJobError(
            "`approval_ref` must be null or an object.",
            code="invalid_request",
            status_code=422,
            reference=new_error_ref(),
        )

    return StartStepJobRequest(
        idempotency_key=_require_non_empty_str(payload, "idempotency_key"),
        lms_course_id=_require_non_empty_str(payload, "lms_course_id"),
        lms_lesson_id=_require_non_empty_str(payload, "lms_lesson_id"),
        run_id=run_id,
        step_id=_require_non_empty_str(payload, "step_id"),
        stage_id=stage_id,
        track=track,
        mode=mode,
        charge=charge,
        approval_ref=dict(raw_approval_ref) if isinstance(raw_approval_ref, Mapping) else None,
        send_back_id=send_back_id,
        requested_by_user_id=requested_by_user_id,
        requested_by_role=requested_by_role,
    )


class BuilderDagPolicy:
    """Pure DAG policy engine for Course Builder checkpoints, forks, and edit impact."""

    def __init__(self, registry: StepRegistry) -> None:
        self._registry = registry

    def checkpoint_role(self, checkpoint_id: str | None) -> str | None:
        if not checkpoint_id:
            return None
        for pipeline in self._registry.pipelines.values():
            for entry in pipeline.steps:
                if entry.step_id == checkpoint_id:
                    if entry.signoff_order:
                        return entry.signoff_order[0]
                    if entry.reviewers:
                        return entry.reviewers[0]
        return None

    def checkpoint_signoff_order(self, checkpoint_id: str | None) -> tuple[str, ...]:
        if not checkpoint_id:
            return ()
        for pipeline in self._registry.pipelines.values():
            for entry in pipeline.steps:
                if entry.step_id == checkpoint_id:
                    return tuple(entry.signoff_order)
        return ()

    def validate_cosign(self, approval_ref: Mapping[str, Any] | None) -> str | None:
        """Return an error message if ``approval_ref`` lacks required sequential co-sign."""
        if approval_ref is None:
            return None
        checkpoint_id = str(approval_ref.get("checkpoint_id") or "")
        signoff_order = self.checkpoint_signoff_order(checkpoint_id)
        if not signoff_order:
            return None
        co_signoffs = approval_ref.get("co_signoffs")
        if not isinstance(co_signoffs, Mapping):
            return (
                f"Checkpoint {checkpoint_id!r} requires sequential co-sign "
                f"{list(signoff_order)}, but `co_signoffs` was absent."
            )
        awaiting = list(co_signoffs.get("awaiting_roles") or ())
        signed_roles = [
            str(entry.get("workflow_role"))
            for entry in (co_signoffs.get("signed") or ())
            if isinstance(entry, Mapping)
        ]
        if awaiting or signed_roles != list(signoff_order):
            return (
                f"Checkpoint {checkpoint_id!r} requires completed co-sign order "
                f"{list(signoff_order)}; got signed={signed_roles}, awaiting={awaiting}."
            )
        return None

    def post_stage_transition(
        self, step_def: StepDefinition, *, pipeline_name: str = DEFAULT_PIPELINE
    ) -> StageTransition:
        """Compute terminal state, checkpoint, role, parallel fork, and co-sign state."""
        pipeline = self._registry.pipelines.get(pipeline_name)
        if pipeline is not None:
            steps = pipeline.steps
            for idx, entry in enumerate(steps):
                if entry.step_id != step_def.step_id:
                    continue
                if idx + 1 < len(steps) and steps[idx + 1].kind == "quality_check":
                    return StageTransition(
                        state="approved",
                        checkpoint_id=None,
                        workflow_role=None,
                        awaiting_checkpoints=(),
                        co_signoffs=None,
                    )
                forked = tuple(
                    candidate.step_id
                    for candidate in steps
                    if candidate.kind == "checkpoint"
                    and step_def.step_id in candidate.depends_on
                )
                if forked:
                    primary = forked[0]
                    return StageTransition(
                        state="needs_review",
                        checkpoint_id=primary,
                        workflow_role=self.checkpoint_role(primary),
                        awaiting_checkpoints=forked,
                        co_signoffs=None,
                    )
                break

        checkpoint_id = step_def.review_node
        signoff_order = self.checkpoint_signoff_order(checkpoint_id)
        co_signoffs: dict[str, Any] | None = None
        if signoff_order:
            co_signoffs = {
                "required_order": list(signoff_order),
                "awaiting_roles": list(signoff_order),
                "signed": [],
            }
        return StageTransition(
            state="needs_review",
            checkpoint_id=checkpoint_id,
            workflow_role=self.checkpoint_role(checkpoint_id),
            awaiting_checkpoints=(checkpoint_id,) if checkpoint_id else (),
            co_signoffs=co_signoffs,
        )

    def upstream_step_ids(
        self, step_id: str, *, pipeline_name: str = DEFAULT_PIPELINE
    ) -> tuple[str, ...]:
        """Return ordered upstream stage/checkpoint/external step IDs before ``step_id``."""
        pipeline = self._registry.pipelines.get(pipeline_name)
        if pipeline is None:
            return ()
        upstream: list[str] = []
        for entry in pipeline.steps:
            if entry.step_id == step_id:
                break
            if entry.kind in ("stage", "checkpoint", "external"):
                upstream.append(entry.step_id)
        return tuple(upstream)

    def all_stage_ids(self, *, pipeline_name: str = DEFAULT_PIPELINE) -> tuple[str, ...]:
        pipeline = self._registry.pipelines.get(pipeline_name)
        if pipeline is None:
            return ()
        return tuple(entry.step_id for entry in pipeline.steps if entry.kind == "stage")

    def join_dependencies(
        self, step_id: str, *, pipeline_name: str = DEFAULT_PIPELINE
    ) -> tuple[str, ...]:
        pipeline = self._registry.pipelines.get(pipeline_name)
        if pipeline is None:
            return ()
        for entry in pipeline.steps:
            if entry.step_id == step_id:
                return tuple(entry.depends_on)
        return ()

    def stage_and_track(self, step_id: str) -> tuple[int, str]:
        return _STEP_STAGE_AND_TRACK.get(step_id, (5, "publish"))

    def impacted_steps(
        self,
        edited_step_id: str,
        edited_blocks: Sequence[str],
        *,
        phase: str = "3",
        lesson_type: str = "standard",
    ) -> list[str]:
        """Compute downstream stages & quality checks impacted by editing ``edited_blocks``."""
        pipeline = self._registry.pipelines.get(DEFAULT_PIPELINE)
        if pipeline is None:
            return []
        dirty: set[str] = {str(b) for b in edited_blocks}
        impacted: list[str] = []
        seen_edited = False
        for entry in pipeline.steps:
            if entry.step_id == edited_step_id:
                seen_edited = True
                continue
            if not seen_edited:
                continue
            if entry.kind == "stage" and entry.step_id != "emit":
                if phase == "1" and entry.step_id == "stage-4-skill-4":
                    continue
                st = self._registry.lookup(entry.step_id, phase, lesson_type)
                required = {
                    spec.name
                    for spec in st.input_contract
                    if phase not in spec.optional_in_phases
                }
                if required & dirty:
                    impacted.append(entry.step_id)
                    for spec in st.output_contract.specs:
                        dirty.add(spec.name)
                    for deliverable in st.deliverables:
                        for spec in deliverable.output_contract.specs:
                            dirty.add(spec.name)
            elif entry.kind == "quality_check":
                if phase == "1" and entry.step_id == "quality_check_2":
                    continue
                qc = self._registry.quality_checks[entry.step_id]
                if (
                    qc.judges_step_id
                    and (qc.judges_step_id == edited_step_id or qc.judges_step_id in impacted)
                ) or (qc.whole_scope and impacted):
                    impacted.append(entry.step_id)
        return impacted
