"""Deterministic Agent Runtime interface for one lesson job.

Agent Runtime has no public service URL of its own. It proxies the container's
HTTP routes under the reasoningEngines passthrough path, which already ends in
``/api``::

    https://{region}-aiplatform.googleapis.com/reasoningEngines/v1
        /projects/{project}/locations/{region}/reasoningEngines/{id}/api{route}

So the container routes carry no ``/api`` of their own and the external URL
contains exactly one. The same construction is used by ``app/app_utils/a2a.py``
and ``tests/load_test/load_test.py``.

Four routes, and the split between them is the pipeline's shape. Starting a run
is one call; every lesson then **halts** at the first of nine human nodes, so
starting is the smallest part of serving it. The other three are what a person
needs to move a halted run: see the node, decide at it, and -- because the
decision is what unblocks the engine -- have the run carry on from the same
call. Nothing here re-implements a rule: the adapter re-applies the job guards
and the :class:`~lesson_engine.review.ReviewDesk` does the refusing, so the
route and the CLI cannot drift into disagreeing about what a valid decision is.
"""

from __future__ import annotations

import hmac
import os
import uuid
from collections.abc import Callable, Mapping
from typing import Any

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse

from lesson_engine.engine import RunResult
from lesson_engine.errors import (
    EngineError,
    JobFileError,
    ReviewError,
    RunStoreError,
    StepJobError,
)
from lesson_engine.review import Reviewer, Submission, page
from lesson_engine.step_jobs import StepJobService

from .adapter import LessonEngineAdapter

AdapterFactory = Callable[[], LessonEngineAdapter]
StepJobServiceFactory = Callable[[], StepJobService]

#: Container-internal routes. Externally they are reached at ``.../api/...``.
LESSON_JOBS_ROUTE = "/lesson-jobs"
LESSON_RUN_RESUME_ROUTE = "/lesson-runs/{run_id}/resume"
LESSON_RUN_REVIEW_ROUTE = "/lesson-runs/{run_id}/review"
LESSON_RUN_REVIEW_PAGE_ROUTE = "/lesson-runs/{run_id}/review/page"
STEP_JOBS_ROUTE = "/step-jobs"
STEP_JOB_STATUS_ROUTE = "/step-jobs/{step_job_id}"
BUILDER_DEV_TOKEN_HEADER = "X-Builder-Dev-Token"  # noqa: S105
BUILDER_DEV_TOKEN_ENV = "BUILDER_DEV_TOKEN"  # noqa: S105


def _run_result_body(result: RunResult) -> dict[str, Any]:
    return {
        "ok": result.ok,
        "status": result.status,
        "run_id": result.run_id,
        "message": result.message,
        "halted_at": result.halted_at,
        "emit": result.emit.to_dict() if result.emit else None,
    }


def _http_error(exc: EngineError) -> HTTPException:
    """Engine vocabulary to HTTP status, in one place.

    ``RunStoreError`` and ``ReviewError`` are both ``EngineError``, so the
    order here is the mapping: an unknown run is a 404, a request that does
    not fit the run's state is a 422, and anything else the engine refuses --
    a live-emit attempt, a missing runs bucket -- is the 400 the job route has
    always returned.
    """
    if isinstance(exc, RunStoreError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, ReviewError | JobFileError):
        return HTTPException(status_code=422, detail=str(exc))
    return HTTPException(status_code=400, detail=str(exc))


def _submission(payload: Mapping[str, Any]) -> Submission:
    """The posted verdict, in the shape the desk checks.

    Only the envelope is validated here -- whether a verdict was named at all.
    Whether it is a verdict *this node offers*, whether this reviewer sits
    here, and whether a send-back carries its note and defect category are the
    desk's refusals, and they stay there.
    """
    verdict = payload.get("verdict")
    if not isinstance(verdict, str) or not verdict.strip():
        raise HTTPException(status_code=422, detail="a review submission must name a verdict")
    reopen_script = payload.get("reopen_script", False)
    if not isinstance(reopen_script, bool):
        raise HTTPException(status_code=422, detail="`reopen_script` must be a boolean")
    return Submission(
        verdict=verdict,
        reviewer=Reviewer(role=payload.get("role"), name=payload.get("name")),
        reason=str(payload.get("reason") or ""),
        defect=payload.get("defect"),
        selections=payload.get("selections") or {},
        edits=payload.get("edits") or {},
        reopen_script=reopen_script,
    )


def create_lesson_job_router(
    adapter_factory: AdapterFactory = LessonEngineAdapter,
) -> APIRouter:
    """Expose the lesson engine without putting an LLM in control of execution."""
    router = APIRouter()

    @router.post(LESSON_JOBS_ROUTE)
    def run_lesson_job(payload: Mapping[str, Any]) -> dict[str, Any]:
        try:
            return _run_result_body(adapter_factory().run_lesson(payload))
        except EngineError as exc:
            raise _http_error(exc) from exc

    @router.post(LESSON_RUN_RESUME_ROUTE)
    def resume_lesson_run(run_id: str) -> dict[str, Any]:
        """Carry a halted run on.

        Separate from submitting a verdict because not every halt is waiting
        on a person's decision: a run stopped by a spent call budget or a
        failed delivery resumes without anyone reviewing anything.
        """
        try:
            return _run_result_body(adapter_factory().resume_lesson(run_id))
        except EngineError as exc:
            raise _http_error(exc) from exc

    @router.get(LESSON_RUN_REVIEW_ROUTE)
    def read_review(run_id: str, node: str | None = None) -> dict[str, Any]:
        try:
            return adapter_factory().review_packet(run_id, node=node).to_dict()
        except EngineError as exc:
            raise _http_error(exc) from exc

    @router.get(LESSON_RUN_REVIEW_PAGE_ROUTE, response_class=HTMLResponse)
    def read_review_page(run_id: str, node: str | None = None) -> HTMLResponse:
        """The same packet as the HTML a reviewer actually reads.

        The page the halt wrote into the run is addressed ``gs://``, which
        opens in nobody's browser. This renders the current packet on demand
        so the reviewer has somewhere to look that is not a bucket path.
        """
        try:
            packet = adapter_factory().review_packet(run_id, node=node)
        except EngineError as exc:
            raise _http_error(exc) from exc
        return HTMLResponse(page.render(packet))

    @router.post(LESSON_RUN_REVIEW_ROUTE)
    def submit_review(
        run_id: str, payload: Mapping[str, Any], node: str | None = None
    ) -> dict[str, Any]:
        """Record the verdict, then let the engine act on it in the same call."""
        submission = _submission(payload)
        try:
            outcome = adapter_factory().submit_review(run_id, submission, node=node)
        except EngineError as exc:
            raise _http_error(exc) from exc
        written = outcome.submitted
        return {
            "run_id": run_id,
            "node": written.packet.checkpoint,
            "verdict": written.submission.verdict,
            "reviewer": written.submission.reviewer.actor,
            "edited": [edit.block for edit in written.edits],
            "result": _run_result_body(outcome.result) if outcome.result else None,
            # Where the reviewer looks next -- often the same node, re-run.
            "next_node": outcome.next_packet.checkpoint if outcome.next_packet else None,
        }

    return router


def _error_envelope(code: str, message: str, *, reference: str | None = None) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "reference": reference or f"ref-{uuid.uuid4().hex[:10].upper()}",
        }
    }


def _check_dev_token(expected: str | None, supplied: str | None) -> JSONResponse | None:
    if not expected:
        return None
    if not supplied or not hmac.compare_digest(expected, supplied):
        return JSONResponse(
            status_code=401,
            content=_error_envelope(
                "unauthorized",
                "Missing or invalid X-Builder-Dev-Token header.",
            ),
        )
    return None


def create_step_job_router(
    service_factory: StepJobServiceFactory,
    *,
    dev_token: str | None = None,
) -> APIRouter:
    """Expose Course Builder Slice 1 ``/step-jobs`` routes (v1 contract)."""
    router = APIRouter()

    def _expected_token() -> str | None:
        if dev_token is not None:
            return dev_token
        return os.environ.get(BUILDER_DEV_TOKEN_ENV)

    @router.post(STEP_JOBS_ROUTE)
    def start_step_job(
        payload: Mapping[str, Any],
        x_builder_dev_token: str | None = Header(default=None, alias=BUILDER_DEV_TOKEN_HEADER),
    ) -> JSONResponse:
        denied = _check_dev_token(_expected_token(), x_builder_dev_token)
        if denied is not None:
            return denied
        try:
            receipt = service_factory().start_step_job(payload)
        except StepJobError as exc:
            return JSONResponse(
                status_code=exc.status_code,
                content=_error_envelope(exc.code, str(exc), reference=exc.reference),
            )
        except EngineError as exc:
            return JSONResponse(
                status_code=400,
                content=_error_envelope("engine_error", str(exc)),
            )
        status = 200 if receipt.already_running else 202
        return JSONResponse(status_code=status, content=receipt.to_dict())

    @router.get(STEP_JOB_STATUS_ROUTE)
    def get_step_job_status(
        step_job_id: str,
        x_builder_dev_token: str | None = Header(default=None, alias=BUILDER_DEV_TOKEN_HEADER),
    ) -> JSONResponse:
        denied = _check_dev_token(_expected_token(), x_builder_dev_token)
        if denied is not None:
            return denied
        try:
            status = service_factory().get_step_job(step_job_id)
        except StepJobError as exc:
            return JSONResponse(
                status_code=exc.status_code,
                content=_error_envelope(exc.code, str(exc), reference=exc.reference),
            )
        return JSONResponse(status_code=200, content=status)

    return router

