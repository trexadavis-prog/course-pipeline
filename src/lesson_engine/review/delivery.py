"""Getting the review page to the person: what happens when a run halts.

The desk (:mod:`.desk`) is how a verdict comes in. This module is how the
reviewer finds out there is something to decide. Without it the page exists
only when someone runs ``lesson-engine --review RUN_ID`` on the right machine,
which is a page nobody is told about; the run halts, and the halt is a line in
a log.

:class:`ReviewPageDelivery` implements the engine's
:class:`~lesson_engine.approvals.ReviewDelivery` seam. At a halt it

1. assembles the node's :class:`~.packet.ReviewPacket` from the run
   directory, exactly as the desk would (for checkpoints), or reads the
   external intake metadata directly (for external intake steps);
2. renders checkpoint packets with :func:`.page.render` and writes them
   **through the run store**, so the mirror carries
   ``review/<node>-<attempt>.html`` to the runs bucket and the page survives
   the container that wrote it;
3. constructs a role-targeted, PII-free ``ReviewNotification`` payload
   conforming to ``contracts/lms-engine/v1/review_notification.schema.json``
   (naming only the currently active ``action_roles``, never pre-paging the
   second co-signer on ordered ``ID -> SME`` gates, and carrying an
   idempotent deduplication key) and hands it to the :class:`Notifier`.

It reads the run and writes only under ``review/``. It never decides, never
resumes, and never calls a model: the import contract that keeps the review
surface away from gates, the ledger, the engine and the agents applies to
this module as it does to the rest of the package.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from ..notifier import Notifier, TeamsNotifier, post_webhook
from ..registry import PipelineStep, StepRegistry
from ..runstore import RunStore
from . import page
from .packet import ReviewPacket, build_packet, pipeline_of

#: The reason a review notification carries. Not a failure: the pipeline is
#: doing what the diagram says and waiting for the person it names.
REASON_HUMAN_REVIEW = "human_review_required"

_TRACK_BY_STEP: dict[str, str] = {
    "course_outline": "course",
    "course_outline_approval": "course",
    "course_map_review": "course",
    "quality_check_0": "course",
    "gospel_principle_selection": "plan",
    "lesson_plan_review": "plan",
    "quality_check_1": "build3",
    "apply_it_selection": "lesson_track",
    "apply_it_cleanup_review": "lesson_track",
    "assessment_selection": "lesson_track",
    "quality_check_2": "lesson_track",
    "final_lesson_approval": "lesson_track",
    "script_review": "video_track",
    "technical_script_edit": "video_track",
    "video_production": "video_track",
    "video_handoff": "video_track",
    "final_course_review": "publish",
    "quality_check_all": "publish",
}

_EXTERNAL_ACTION_ROLES: dict[str, tuple[str, ...]] = {
    "course_outline": ("SME",),
    "video_production": ("Video Editor",),
}


def _utcnow() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _lesson_line(lesson: Mapping[str, Any], run_id: str) -> str:
    parts = [
        str(lesson.get(key))
        for key in ("unit", "lesson_id", "title")
        if lesson.get(key) not in (None, "")
    ]
    return " · ".join(parts) or run_id


def _lms_ids(store: RunStore, track: str) -> tuple[str, str | None]:
    run_id = store.record.run_id
    job = store.record.job
    lesson = job.get("lesson")
    lesson_map = lesson if isinstance(lesson, Mapping) else {}
    course_raw = (
        job.get("lms_course_id")
        or lesson_map.get("lms_course_id")
        or lesson_map.get("course")
        or run_id
    )
    lms_course_id = str(course_raw)
    if track == "course":
        return lms_course_id, None
    lesson_raw = (
        job.get("lms_lesson_id")
        or lesson_map.get("lms_lesson_id")
        or lesson_map.get("lesson_id")
        or run_id
    )
    return lms_course_id, str(lesson_raw)


def _track_for(node: str, pipeline_name: str) -> str:
    if node in _TRACK_BY_STEP:
        return _TRACK_BY_STEP[node]
    return "course" if pipeline_name == "course" else "lesson_track"


def _has_active_event(
    store: RunStore,
    event_name: str,
    node: str,
    *,
    reviewed_step_id: str | None = None,
) -> bool:
    """True when ``event_name`` targeting ``node`` occurred after the last pass of ``node``."""
    targets = {node}
    if reviewed_step_id:
        targets.add(reviewed_step_id)
    for entry in reversed(store.record.history):
        ev = entry.get("event")
        if ev == event_name:
            if event_name == "script_reopened":
                reset_steps = entry.get("reset_steps")
                if isinstance(reset_steps, list) and node in reset_steps:
                    return True
            elif entry.get("target_stage") in targets:
                return True
        if ev == "checkpoint_passed" and entry.get("stage") == node:
            return False
    return False


def _notification_payload(
    *,
    store: RunStore,
    track: str,
    node: str,
    label: str,
    attempt: int,
    notification_type: str,
    action_roles: list[str],
    inform_roles: list[str],
    completed_roles: list[str],
    summary: str,
) -> dict[str, Any]:
    run_id = store.record.run_id
    lms_course_id, lms_lesson_id = _lms_ids(store, track)
    role_key = "+".join(action_roles)
    return {
        "contract_version": "v1",
        "notification_type": notification_type,
        "idempotency_key": f"{run_id}:{node}:{attempt}:{notification_type}:{role_key}",
        "run_id": run_id,
        "lms_course_id": lms_course_id,
        "lms_lesson_id": lms_lesson_id,
        "track": track,
        "step_id": node,
        "label": label,
        "attempt": max(1, attempt),
        "action_roles": action_roles,
        "inform_roles": inform_roles,
        "completed_roles": completed_roles,
        "summary": summary,
        "at": _utcnow(),
    }


def _markdown(packet: ReviewPacket, path: str, uri: str | None) -> str:
    """The message body a person reads in the channel: where, who, what next."""
    if packet.signoff_order and packet.awaiting_roles:
        active = packet.awaiting_roles[0]
        completed = [r for r in packet.signoff_order if r not in packet.awaiting_roles]
        if completed:
            seats = f"{active} (after {', '.join(completed)} signed off)"
        else:
            seats = f"{active} (co-sign step 1 of {len(packet.signoff_order)})"
    else:
        seats = ", ".join(str(seat) for seat in packet.seats) or "nobody is seated here"
    verdicts = ", ".join(f"`{v}`" for v in packet.verdicts)
    lines = [
        f"**{packet.label}** is waiting for a decision.",
        "",
        f"- Lesson: {_lesson_line(packet.lesson, packet.run_id)}",
        f"- Run: `{packet.run_id}` (attempt {packet.attempt} at this node)",
        f"- Reviewing: `{packet.reviewed_step_id or 'nothing upstream'}`",
        f"- Reviewers: {seats}",
        f"- You may: {verdicts}",
        f"- Review page: `{path}`",
    ]
    if uri:
        lines.append(f"- Durable copy: `{uri}`")
    if packet.gate is not None and not packet.gate.passed:
        failed = ", ".join(f.criterion_id for f in packet.gate.failures) or "(no criterion named)"
        lines.append(
            f"- {packet.gate.label} did not pass on attempt {packet.gate.attempt}: {failed}"
        )
    if packet.banks:
        bounds = "; ".join(f"{bank.target}: keep {bank.bound}" for bank in packet.banks)
        lines.append(f"- Choose from the bank: {bounds}")
    lines += [
        "",
        f"Decide with `lesson-engine --review {packet.run_id} --review-submit VERDICT.json`.",
    ]
    return "\n".join(lines)


class ReviewPageDelivery:
    """Render the halted node's page into the run and tell the reviewer where it is."""

    name = "review-page"

    def __init__(self, *, notifier: Notifier):
        self.notifier = notifier
        #: Every delivery this instance has made, oldest first.
        self.deliveries: list[dict[str, Any]] = []

    @classmethod
    def from_config(cls, config: Any, *, transport: Any = post_webhook) -> ReviewPageDelivery:
        """Deliver through Teams when ``TEAMS_WEBHOOK_URL`` is set; record otherwise.

        The same rule the ladder's escalation follows: the transport is real,
        but nothing leaves the process until the webhook is configured, and
        the notifier says so in its record rather than pretending it posted.
        """
        return cls(notifier=TeamsNotifier.from_config(config, transport=transport))

    def _deliver_external_intake(
        self,
        store: RunStore,
        entry: PipelineStep,
        pipeline_name: str,
    ) -> dict[str, Any]:
        run_id = store.record.run_id
        node = entry.step_id
        label = entry.label or node
        track = _track_for(node, pipeline_name)
        action_roles = list(_EXTERNAL_ACTION_ROLES.get(node, ("ID",)))
        attempt = store.next_trajectory_attempt(node, "external")
        lesson_raw = store.record.job.get("lesson")
        lesson: Mapping[str, Any] = lesson_raw if isinstance(lesson_raw, Mapping) else {}
        delivers = ", ".join(entry.delivers) if entry.delivers else "deliverables"
        summary = f"{label} is ready for {', '.join(action_roles)} to deliver {delivers}."
        payload = _notification_payload(
            store=store,
            track=track,
            node=node,
            label=label,
            attempt=attempt,
            notification_type="intake_ready",
            action_roles=action_roles,
            inform_roles=[],
            completed_roles=[],
            summary=summary,
        )
        detail: dict[str, Any] = {
            "run_id": run_id,
            "node": node,
            "label": label,
            "attempt": attempt,
            "lesson": dict(lesson),
            "seats": action_roles,
            "notification_payload": payload,
            "markdown": f"**{label}** is ready for {', '.join(action_roles)} to deliver `{delivers}`.",
        }
        notification = self.notifier.escalate(
            reason=REASON_HUMAN_REVIEW,
            subject=f"{label}: {_lesson_line(lesson, run_id)}",
            detail=detail,
        )
        record: dict[str, Any] = {
            "node": node,
            "attempt": attempt,
            "page": None,
            "page_uri": None,
            "notifier": getattr(self.notifier, "name", type(self.notifier).__name__),
            "delivered": bool(notification.get("delivered", True)),
            "notification": dict(notification),
            "notification_payload": payload,
        }
        self.deliveries.append(record)
        return record

    def deliver(self, store: RunStore, registry: StepRegistry, node: str) -> Mapping[str, Any]:
        pipeline = pipeline_of(store)
        pipeline_name = str(store.record.job.get("pipeline") or "lesson")
        entry = pipeline.entry(node)
        if entry.is_external:
            return self._deliver_external_intake(store, entry, pipeline_name)

        packet = build_packet(store, registry, node)
        path = store.write_review_page(node, packet.attempt, page.render(packet))
        relpath = store.review_page_relpath(node, packet.attempt)
        uri = store.durable_uri(relpath)

        track = _track_for(node, pipeline_name)
        if packet.signoff_order:
            completed_roles = [r for r in packet.signoff_order if r not in packet.awaiting_roles]
            action_roles = (
                [packet.awaiting_roles[0]]
                if packet.awaiting_roles
                else [packet.signoff_order[0]]
            )
        else:
            completed_roles = []
            action_roles = list(dict.fromkeys(seat.role for seat in packet.seats if seat.role)) or [
                "ID"
            ]

        inform_roles: list[str] = []
        if completed_roles:
            notification_type = "cosign_handoff"
            summary = (
                f"{', '.join(completed_roles)} signed off on {packet.label} — "
                f"now waiting on {', '.join(action_roles)} co-sign."
            )
        elif node == "technical_script_edit" and _has_active_event(store, "script_reopened", node):
            notification_type = "script_reopened"
            inform_roles = ["Video Editor"]
            summary = (
                f"SME reopened the script at Final Lesson Approval — "
                f"{', '.join(action_roles)} action needed on scripts_page; "
                f"Video Editor informed that prior footage is retired."
            )
        elif _has_active_event(
            store, "sent_back", node, reviewed_step_id=packet.reviewed_step_id
        ):
            notification_type = "send_back"
            summary = f"{packet.label} was sent back and is waiting on {', '.join(action_roles)}."
        else:
            notification_type = "review_ready"
            summary = f"{packet.label} is ready for {', '.join(action_roles)} review."

        payload = _notification_payload(
            store=store,
            track=track,
            node=node,
            label=packet.label,
            attempt=packet.attempt,
            notification_type=notification_type,
            action_roles=action_roles,
            inform_roles=inform_roles,
            completed_roles=completed_roles,
            summary=summary,
        )

        detail: dict[str, Any] = {
            "run_id": packet.run_id,
            "node": node,
            "label": packet.label,
            "attempt": packet.attempt,
            "lesson": dict(packet.lesson),
            "reviewed_step_id": packet.reviewed_step_id,
            "seats": [str(seat) for seat in packet.seats],
            "verdicts": list(packet.verdicts),
            "page": str(path),
            "page_uri": uri,
            "gate": (
                {
                    "quality_check": packet.gate.quality_check,
                    "passed": packet.gate.passed,
                    "failed_criteria": [f.criterion_id for f in packet.gate.failures],
                }
                if packet.gate is not None
                else None
            ),
            "notification_payload": payload,
            "markdown": _markdown(packet, str(path), uri),
        }
        notification = self.notifier.escalate(
            reason=REASON_HUMAN_REVIEW,
            subject=f"{packet.label}: {_lesson_line(packet.lesson, packet.run_id)}",
            detail=detail,
        )
        record: dict[str, Any] = {
            "node": node,
            "attempt": packet.attempt,
            "page": str(path),
            "page_uri": uri,
            "notifier": getattr(self.notifier, "name", type(self.notifier).__name__),
            "delivered": bool(notification.get("delivered", True)),
            "notification": dict(notification),
            "notification_payload": payload,
        }
        self.deliveries.append(record)
        return record


__all__ = ["REASON_HUMAN_REVIEW", "ReviewPageDelivery"]
