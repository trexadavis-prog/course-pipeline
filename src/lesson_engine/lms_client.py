"""Typed client and callback sender for the Course Builder LMS bot endpoints.

Implements the engine -> LMS side of ``contracts/lms-engine/v1/``:
- ``GET  /builder/engine/lessons/{lessonId}``
- ``GET  /builder/engine/courses/{courseId}/course-map``
- ``GET  /builder/engine/lessons/{lessonId}/steps/{stepId}``
- ``GET  /builder/engine/send-backs/{sendBackId}``
- ``POST /builder/engine/lessons/{lessonId}/steps/{stepId}/versions``
- ``POST /builder/engine/step-job-events``

Every block digest uses :func:`canonical_blocks_sha256`, matching the
specification in ``contracts/lms-engine/v1/README.md``.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.parse import quote

import requests

from .errors import LmsClientError

CONTRACT_VERSION = "v1"


def canonical_blocks_sha256(blocks: Sequence[Mapping[str, Any]]) -> str:
    """Canonical SHA-256 over ordered ``[{name, markdown}]`` blocks (v1 §1.4)."""
    normalized = [
        {"name": str(block["name"]), "markdown": str(block["markdown"])} for block in blocks
    ]
    encoded = json.dumps(
        normalized,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class LmsClient(Protocol):
    """Engine-side interface to the Course Builder LMS ``/builder/engine/*`` API."""

    def get_lesson_identity(self, lms_lesson_id: str) -> dict[str, Any]: ...

    def get_course_map(self, lms_course_id: str) -> dict[str, Any]: ...

    def get_step_current(self, lms_lesson_id: str, step_id: str) -> dict[str, Any]: ...

    def get_send_back(self, send_back_id: str) -> dict[str, Any]: ...

    def add_version(
        self, lms_lesson_id: str, step_id: str, payload: Mapping[str, Any]
    ) -> dict[str, Any]: ...

    def post_step_job_event(self, payload: Mapping[str, Any]) -> None: ...

    def post_review_notification(self, payload: Mapping[str, Any]) -> None: ...


class HttpLmsClient:
    """HTTP implementation of :class:`LmsClient` backed by ``requests.Session``."""

    def __init__(
        self,
        base_url: str,
        *,
        token: str | None = None,
        timeout_seconds: float = 30.0,
        session: requests.Session | None = None,
    ) -> None:
        cleaned = base_url.strip().rstrip("/")
        if not cleaned:
            raise LmsClientError("LMS base_url must be non-empty", code="invalid_base_url")
        self._base_url = cleaned
        self._token = token
        self._timeout = timeout_seconds
        self._session = session or requests.Session()

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    def _request_json(
        self,
        method: str,
        path: str,
        *,
        payload: Mapping[str, Any] | None = None,
        expect_body: bool = True,
    ) -> dict[str, Any]:
        url = f"{self._base_url}{path}"
        try:
            response = self._session.request(
                method,
                url,
                headers=self._headers(),
                json=dict(payload) if payload is not None else None,
                timeout=self._timeout,
            )
        except requests.RequestException as exc:
            raise LmsClientError(
                f"LMS request {method} {path} failed: {type(exc).__name__}",
                code="lms_unreachable",
            ) from exc

        if response.status_code >= 400:
            raise LmsClientError(
                f"LMS returned HTTP {response.status_code} for {method} {path}",
                status_code=response.status_code,
                code="lms_http_error",
            )

        if not expect_body or not response.text.strip():
            return {}

        try:
            data = response.json()
        except ValueError as exc:
            raise LmsClientError(
                f"LMS returned non-JSON response for {method} {path}",
                status_code=response.status_code,
                code="lms_invalid_json",
            ) from exc
        if not isinstance(data, dict):
            raise LmsClientError(
                f"LMS returned non-object JSON for {method} {path}",
                status_code=response.status_code,
                code="lms_invalid_json",
            )
        return dict(data)

    def get_lesson_identity(self, lms_lesson_id: str) -> dict[str, Any]:
        return self._request_json(
            "GET", f"/builder/engine/lessons/{quote(lms_lesson_id, safe='')}"
        )

    def get_course_map(self, lms_course_id: str) -> dict[str, Any]:
        return self._request_json(
            "GET", f"/builder/engine/courses/{quote(lms_course_id, safe='')}/course-map"
        )

    def get_step_current(self, lms_lesson_id: str, step_id: str) -> dict[str, Any]:
        return self._request_json(
            "GET",
            f"/builder/engine/lessons/{quote(lms_lesson_id, safe='')}"
            f"/steps/{quote(step_id, safe='')}",
        )

    def get_send_back(self, send_back_id: str) -> dict[str, Any]:
        return self._request_json(
            "GET", f"/builder/engine/send-backs/{quote(send_back_id, safe='')}"
        )

    def add_version(
        self, lms_lesson_id: str, step_id: str, payload: Mapping[str, Any]
    ) -> dict[str, Any]:
        return self._request_json(
            "POST",
            f"/builder/engine/lessons/{quote(lms_lesson_id, safe='')}"
            f"/steps/{quote(step_id, safe='')}/versions",
            payload=payload,
        )

    def post_step_job_event(self, payload: Mapping[str, Any]) -> None:
        self._request_json(
            "POST",
            "/builder/engine/step-job-events",
            payload=payload,
            expect_body=False,
        )

    def post_review_notification(self, payload: Mapping[str, Any]) -> None:
        self._request_json(
            "POST",
            "/builder/engine/review-notifications",
            payload=payload,
            expect_body=False,
        )


@dataclass
class CallbackSender:
    """Delivers ``step_job_event`` callbacks with monotonic ``seq`` and bounded retries."""

    client: LmsClient
    max_attempts: int = 3
    backoff_seconds: float = 0.05
    sleep: Callable[[float], None] = field(default=time.sleep)
    _seq: int = field(default=0, init=False)

    @property
    def last_seq(self) -> int:
        return self._seq

    def next_seq(self) -> int:
        self._seq += 1
        return self._seq

    def emit(self, event: Mapping[str, Any]) -> dict[str, Any]:
        """Stamp the next monotonic ``seq`` and post ``event`` with bounded retries."""
        payload = dict(event)
        payload["seq"] = self.next_seq()
        last_error: LmsClientError | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                self.client.post_step_job_event(payload)
                return payload
            except LmsClientError as exc:
                last_error = exc
                if attempt < self.max_attempts and self.backoff_seconds > 0:
                    self.sleep(self.backoff_seconds * attempt)
        if last_error is not None:
            raise last_error
        raise LmsClientError("CallbackSender max_attempts must be >= 1", code="invalid_config")
