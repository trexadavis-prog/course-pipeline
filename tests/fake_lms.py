"""In-memory, JSON-Schema-validated fake LMS for Course Builder Slice 1 tests.

Every response returned by :class:`FakeLms` and every request posted to it
(``add_version``, ``post_step_job_event``) is validated against the Draft 2020-12
schemas in ``contracts/lms-engine/v1/`` so tests cannot drift from the wire
contract.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import jsonschema

from lesson_engine.errors import LmsClientError
from lesson_engine.lms_client import CONTRACT_VERSION, canonical_blocks_sha256

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTRACT_DIR = REPO_ROOT / "contracts" / "lms-engine" / "v1"
EXAMPLES_DIR = CONTRACT_DIR / "examples"


def _load_validator(schema_name: str) -> jsonschema.Draft202012Validator:
    schema = json.loads((CONTRACT_DIR / schema_name).read_text(encoding="utf-8"))
    return jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())


_VALIDATORS: dict[str, jsonschema.Draft202012Validator] = {
    name: _load_validator(name)
    for name in (
        "lesson_identity.schema.json",
        "course_map.schema.json",
        "step_current.schema.json",
        "send_back.schema.json",
        "add_version.request.schema.json",
        "step_job_event.schema.json",
        "step_job_status.schema.json",
        "start_step_job.request.schema.json",
        "review_notification.schema.json",
    )
}


def validate_contract(schema_name: str, payload: Mapping[str, Any]) -> None:
    """Assert ``payload`` conforms to ``contracts/lms-engine/v1/<schema_name>``."""
    _VALIDATORS[schema_name].validate(dict(payload))


def load_example(filename: str) -> dict[str, Any]:
    return json.loads((EXAMPLES_DIR / filename).read_text(encoding="utf-8"))


def step_job_request(
    *,
    idem: str,
    course_id: str,
    lesson_id: str,
    run_id: str | None,
    step_id: str,
    stage_id: int,
    track: str,
    approval_ref: dict[str, Any] | None = None,
    role: str = "ID",
) -> dict[str, Any]:
    """Build a schema-valid v1 ``start_step_job`` request payload for tests."""
    return {
        "contract_version": CONTRACT_VERSION,
        "idempotency_key": idem,
        "lms_course_id": course_id,
        "lms_lesson_id": lesson_id,
        "run_id": run_id,
        "step_id": step_id,
        "stage_id": stage_id,
        "track": track,
        "mode": "normal",
        "charge": "pipeline",
        "approval_ref": approval_ref,
        "send_back_id": None,
        "requested_by": {"lms_user_id": f"usr-{role.lower()}", "workflow_role": role},
    }


class FakeLms:
    """Append-only in-memory Course Builder LMS implementing :class:`LmsClient`."""

    def __init__(self) -> None:
        self.lessons: dict[str, dict[str, Any]] = {}
        self.course_maps: dict[str, dict[str, Any]] = {}
        self.steps: dict[tuple[str, str], dict[str, Any]] = {}
        self.send_backs: dict[str, dict[str, Any]] = {}
        #: Append-only version log per (lms_lesson_id, step_id).
        self.versions: dict[tuple[str, str], list[dict[str, Any]]] = {}
        #: Every step_job_event received in order.
        self.events: list[dict[str, Any]] = []
        #: Every deduplicated ReviewNotification received via /builder/engine/review-notifications.
        self.notifications: list[dict[str, Any]] = []
        self._seen_notification_keys: set[str] = set()
        self._last_seq_by_job: dict[str, int] = {}
        self._version_counter = 0

    @classmethod
    def seeded_slice_1(cls, *, phase: str = "3") -> FakeLms:
        """Seed one Earth Systems course + draft lesson + approved course map."""
        lms = cls()
        course_map = load_example("course_map.sample.json")
        lesson_example = (
            "lesson_identity.phase1.json" if phase == "1" else "lesson_identity.phase3.json"
        )
        lesson = load_example(lesson_example)
        lesson["lms_course_id"] = course_map["lms_course_id"]
        lesson["run_id"] = None

        lms.seed_course_map(course_map)
        lms.seed_lesson(lesson)
        lms.seed_step(
            lesson["lms_lesson_id"],
            "stage-1-skill-1",
            {
                "contract_version": CONTRACT_VERSION,
                "lms_course_id": lesson["lms_course_id"],
                "lms_lesson_id": lesson["lms_lesson_id"],
                "step_id": "stage-1-skill-1",
                "stage_id": 1,
                "track": "plan",
                "state": "queued",
                "editable_blocks": None,
                "working_copy": None,
                "latest_engine_version": None,
                "latest_approval": None,
                "co_signoffs": None,
            },
        )
        return lms

    def seed_lesson(self, payload: Mapping[str, Any]) -> None:
        validate_contract("lesson_identity.schema.json", payload)
        self.lessons[str(payload["lms_lesson_id"])] = copy.deepcopy(dict(payload))

    def seed_course_map(self, payload: Mapping[str, Any]) -> None:
        validate_contract("course_map.schema.json", payload)
        self.course_maps[str(payload["lms_course_id"])] = copy.deepcopy(dict(payload))

    def seed_step(self, lms_lesson_id: str, step_id: str, payload: Mapping[str, Any]) -> None:
        validate_contract("step_current.schema.json", payload)
        self.steps[(lms_lesson_id, step_id)] = copy.deepcopy(dict(payload))

    def seed_queued_step(
        self,
        *,
        course_id: str,
        lesson_id: str,
        step_id: str,
        stage_id: int,
        track: str,
    ) -> None:
        """Seed an empty queued step shell for ``(lesson_id, step_id)``."""
        self.seed_step(
            lesson_id,
            step_id,
            {
                "contract_version": CONTRACT_VERSION,
                "lms_course_id": course_id,
                "lms_lesson_id": lesson_id,
                "step_id": step_id,
                "stage_id": stage_id,
                "track": track,
                "state": "queued",
                "editable_blocks": None,
                "working_copy": None,
                "latest_engine_version": None,
                "latest_approval": None,
                "co_signoffs": None,
            },
        )

    def seed_send_back(self, payload: Mapping[str, Any]) -> None:
        validate_contract("send_back.schema.json", payload)
        self.send_backs[str(payload["send_back_id"])] = copy.deepcopy(dict(payload))

    def edit_working_copy(
        self,
        lms_lesson_id: str,
        step_id: str,
        blocks: list[dict[str, str]],
        *,
        updated_by: str = "usr-id-kylee",
        workflow_role: str = "ID",
        updated_at: str = "2026-12-18T01:10:00Z",
    ) -> dict[str, Any]:
        """Simulate an ID editing and saving the working copy in place."""
        step = self.steps[(lms_lesson_id, step_id)]
        prev_rev = int((step.get("working_copy") or {}).get("revision", 0))
        wc = {
            "revision": prev_rev + 1,
            "updated_by": {"lms_user_id": updated_by, "workflow_role": workflow_role},
            "updated_at": updated_at,
            "blocks": copy.deepcopy(blocks),
            "sha256": canonical_blocks_sha256(blocks),
        }
        step["working_copy"] = wc
        validate_contract("step_current.schema.json", step)
        return copy.deepcopy(wc)

    def approve_step(
        self,
        lms_lesson_id: str,
        step_id: str,
        *,
        checkpoint_id: str,
        extra_blocks: list[dict[str, str]] | None = None,
        workflow_role: str = "ID",
        user_id: str = "usr-id-kylee",
        approved_at: str = "2026-12-18T01:20:00Z",
        co_signoffs: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Simulate approving a step (optionally appending ID selections) and return approval_ref."""
        step = self.steps[(lms_lesson_id, step_id)]
        base_blocks = list((step.get("working_copy") or {}).get("blocks") or [])
        if extra_blocks:
            base_blocks.extend(copy.deepcopy(extra_blocks))
        sha = canonical_blocks_sha256(base_blocks)
        prev_rev = int((step.get("working_copy") or {}).get("revision", 0))
        step["working_copy"] = {
            "revision": prev_rev + 1,
            "updated_by": {"lms_user_id": user_id, "workflow_role": workflow_role},
            "updated_at": approved_at,
            "blocks": copy.deepcopy(base_blocks),
            "sha256": sha,
        }
        snapshot_id = f"snap-{step_id}-{workflow_role.lower()}-{len(self.events) + 1:04d}"
        approval_ref = {
            "checkpoint_id": checkpoint_id,
            "snapshot_id": snapshot_id,
            "sha256": sha,
            "workflow_role": workflow_role,
            "approved_by": {"lms_user_id": user_id},
            "approved_at": approved_at,
            "reopen_script": False,
            "co_signoffs": copy.deepcopy(co_signoffs),
            "reopen_note_id": None,
        }
        step["latest_approval"] = copy.deepcopy(approval_ref)
        step["state"] = "approved"
        if co_signoffs is not None:
            step["co_signoffs"] = copy.deepcopy(co_signoffs)
        validate_contract("step_current.schema.json", step)
        return approval_ref

    # --- LmsClient protocol methods --------------------------------------

    def get_lesson_identity(self, lms_lesson_id: str) -> dict[str, Any]:
        if lms_lesson_id not in self.lessons:
            raise LmsClientError(
                f"lesson not found: {lms_lesson_id}",
                status_code=404,
                code="lms_not_found",
            )
        data = copy.deepcopy(self.lessons[lms_lesson_id])
        validate_contract("lesson_identity.schema.json", data)
        return data

    def get_course_map(self, lms_course_id: str) -> dict[str, Any]:
        if lms_course_id not in self.course_maps:
            raise LmsClientError(
                f"course map not found: {lms_course_id}",
                status_code=404,
                code="lms_not_found",
            )
        data = copy.deepcopy(self.course_maps[lms_course_id])
        validate_contract("course_map.schema.json", data)
        return data

    def get_step_current(self, lms_lesson_id: str, step_id: str) -> dict[str, Any]:
        key = (lms_lesson_id, step_id)
        if key not in self.steps:
            raise LmsClientError(
                f"step not found: {lms_lesson_id}/{step_id}",
                status_code=404,
                code="lms_not_found",
            )
        data = copy.deepcopy(self.steps[key])
        validate_contract("step_current.schema.json", data)
        return data

    def get_send_back(self, send_back_id: str) -> dict[str, Any]:
        if send_back_id not in self.send_backs:
            raise LmsClientError(
                f"send_back not found: {send_back_id}",
                status_code=404,
                code="lms_not_found",
            )
        data = copy.deepcopy(self.send_backs[send_back_id])
        validate_contract("send_back.schema.json", data)
        return data

    def add_version(
        self, lms_lesson_id: str, step_id: str, payload: Mapping[str, Any]
    ) -> dict[str, Any]:
        validate_contract("add_version.request.schema.json", payload)
        expected_sha = canonical_blocks_sha256(payload["blocks"])
        if payload["sha256"] != expected_sha:
            raise LmsClientError(
                "add_version sha256 mismatch",
                status_code=422,
                code="sha256_mismatch",
            )
        self._version_counter += 1
        key = (lms_lesson_id, step_id)
        history = self.versions.setdefault(key, [])
        version_number = len(history) + 1
        version_id = f"ver-{self._version_counter:04d}"
        created_at = "2026-12-18T01:05:00Z"
        record = {
            "version_id": version_id,
            "version_number": version_number,
            "step_job_id": payload["step_job_id"],
            "run_id": payload["run_id"],
            "blocks": copy.deepcopy(list(payload["blocks"])),
            "sha256": payload["sha256"],
            "source": copy.deepcopy(dict(payload["source"])),
            "created_at": created_at,
        }
        history.append(record)

        step = self.steps.get(key)
        if step is not None:
            step["latest_engine_version"] = {
                "version_id": version_id,
                "step_job_id": payload["step_job_id"],
                "blocks": copy.deepcopy(list(payload["blocks"])),
                "sha256": payload["sha256"],
                "created_at": created_at,
            }
            # First engine version initializes working_copy; subsequent engine
            # versions leave working_copy untouched (ADR 0013 §3).
            if step.get("working_copy") is None:
                step["working_copy"] = {
                    "revision": 1,
                    "updated_by": {"lms_user_id": "pipeline-bot", "workflow_role": "ID"},
                    "updated_at": created_at,
                    "blocks": copy.deepcopy(list(payload["blocks"])),
                    "sha256": payload["sha256"],
                }
            validate_contract("step_current.schema.json", step)

        return {"version_id": version_id, "version_number": version_number}

    def post_step_job_event(self, payload: Mapping[str, Any]) -> None:
        validate_contract("step_job_event.schema.json", payload)
        job_id = str(payload["step_job_id"])
        seq = int(payload["seq"])
        last_seq = self._last_seq_by_job.get(job_id, 0)
        if seq <= last_seq:
            return
        self._last_seq_by_job[job_id] = seq
        self.events.append(copy.deepcopy(dict(payload)))

        key = (str(payload["lms_lesson_id"]), str(payload["step_id"]))
        step = self.steps.get(key)
        if step is not None:
            step["state"] = payload["state"]
            if payload.get("co_signoffs") is not None:
                step["co_signoffs"] = copy.deepcopy(payload["co_signoffs"])
            validate_contract("step_current.schema.json", step)

    def post_review_notification(self, payload: Mapping[str, Any]) -> None:
        validate_contract("review_notification.schema.json", payload)
        idem = str(payload["idempotency_key"])
        if idem in self._seen_notification_keys:
            return
        self._seen_notification_keys.add(idem)
        self.notifications.append(copy.deepcopy(dict(payload)))
