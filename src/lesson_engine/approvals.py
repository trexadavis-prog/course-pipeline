"""Human-on-the-loop seams: checkpoint approvals and run-wide oversight.

Three distinct hooks live here:

* :class:`ApprovalProvider` -- consulted by the two named checkpoint gates.
  Returning ``None`` means "no decision yet", which halts the run in a
  resumable state rather than failing it.
* :class:`OversightHook` -- consulted at every stage and gate boundary, so a
  human can inspect or pause ANY run, not just at the two checkpoints.
* :class:`ReviewDelivery` -- consulted once, when a run has halted at a human
  node, to put that node in front of the person who owns it. The engine
  cannot render a review page itself (the review surface sits on its own
  layer line), so it hands the halted run to whatever was wired here.

In mocked/test mode :class:`AutoApproveProvider` answers APPROVE immediately, so
the suite stays zero-touch. The file-backed provider is the stub that a real
review UI or GCP-side approval service replaces.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from .runstore import (
    read_answered_approval_attempts,
    read_pending_approval,
    read_pending_role_approvals,
)

if TYPE_CHECKING:
    from .registry import StepRegistry
    from .runstore import RunStore

APPROVE = "approve"
REJECT = "reject"
SEND_BACK = "send_back"

CONTINUE = "continue"
PAUSE = "pause"


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def render_review_feedback(notes: list[Mapping[str, Any]]) -> str:
    """The send-back instruction: the reviewer's words quoted back, nothing else.

    Mirrors :func:`lesson_engine.quality_checks.render_quality_feedback` and the
    repair convention. A send-back is a human saying what is wrong with one
    stage's work; the stage re-runs with that sentence in front of it and
    changes nothing the reviewer did not name. The reviewer's note is quoted,
    never summarised -- an engine that paraphrased a correction would be
    discarding part of it.
    """
    if not notes:
        return ""
    lines = [
        "",
        "Sent back by a human reviewer. Address what the note names; "
        "leave everything it does not name as it was:",
    ]
    for note in notes:
        who = note.get("reviewer") or "the reviewer"
        where = note.get("label") or note.get("checkpoint") or "a review node"
        defect = f" [{note['defect']}]" if note.get("defect") else ""
        said = note.get("notes") or "(no note given)"
        lines.append(f"- {where}, {who}{defect}: {said}")
    return "\n".join(lines)


def _freeze_selections(raw: Mapping[str, Any] | None) -> dict[str, tuple[str, ...]]:
    """``{block_name: [option ids]}`` with every id coerced to str.

    Option ids arrive from a JSON file a human wrote; ``1`` and ``"1"`` mean
    the same option, so both compare equal to the bank's ``"id": "1"``.
    """
    frozen: dict[str, tuple[str, ...]] = {}
    for name, ids in (raw or {}).items():
        if isinstance(ids, (str, bytes)) or not isinstance(ids, Iterable):
            raise ValueError(f"selections[{name!r}] must be a list of option ids")
        frozen[str(name)] = tuple(str(item) for item in ids)
    return frozen


@dataclass(frozen=True)
class ApprovalDecision:
    """A human verdict on a checkpoint.

    Beyond approve / reject / send back, a decision can carry the reviewer's
    work product:

    * ``selections`` -- for each option bank the checkpoint declares, the ids
      of the options to keep. The engine writes the kept options as the
      approved block and records the rejected ones so they can never leak.
    * ``edits`` -- ``{block_name: new_payload}``: the reviewer's own version
      of a block. It replaces the AI text as the approved block; the original
      is kept on disk so the pipeline can learn from the diff.
    * ``defect`` -- for SEND_BACK: a reviewer-facing category (``script``,
      ``assessment``...) the registry maps to the stage that owns the fix, so
      the reviewer never has to know stage slugs. ``target_stage`` still
      works for callers that do.
    """

    decision: str
    actor: str = "unknown"
    #: the reviewer's role at this node (``ID``, ``PM``) when one was given.
    #: Identity, never authentication: it says which seat the verdict came
    #: from so a correction pair can record whose judgement it carries.
    role: str | None = None
    notes: str = ""
    #: for SEND_BACK: the stage the run must re-enter
    target_stage: str | None = None
    at: str = field(default_factory=_now)
    selections: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    edits: Mapping[str, str] = field(default_factory=dict)
    #: for SEND_BACK: the defect category, resolved to a stage by the registry
    defect: str | None = None
    #: which visit to the node this decision answers, when the writer knows.
    #: A node is visited again after a send-back or an eval-gate retry, and
    #: the work waiting there the second time is not the work that was
    #: judged the first time -- so a decision says which visit it is about,
    #: and the engine will not settle a later visit with an earlier answer.
    answers_attempt: int | None = None
    #: ordered co-sign records ``({"role": ..., "actor": ..., "at": ...}, ...)``
    co_signoffs: tuple[Mapping[str, Any], ...] = field(default_factory=tuple)
    #: Step 6 SME flag that approves Track A while reopening Track B script editing
    reopen_script: bool = False

    def __post_init__(self) -> None:
        if self.decision not in (APPROVE, REJECT, SEND_BACK):
            raise ValueError(f"unknown approval decision {self.decision!r}")
        if self.decision == SEND_BACK and not (self.target_stage or self.defect):
            raise ValueError("a send_back decision must name a `defect` category or a target_stage")
        if self.decision == REJECT and not str(self.notes or "").strip():
            # A rejection ends the run. The reason is the only record of why
            # the work was thrown away, so it is not optional.
            raise ValueError("a reject decision must say why: `notes` is required")
        if not isinstance(self.reopen_script, bool):
            raise ValueError(f"`reopen_script` must be a boolean, got {self.reopen_script!r}")
        raw_cosign = self.co_signoffs or ()
        if isinstance(raw_cosign, (str, bytes, Mapping)) or not isinstance(raw_cosign, Iterable):
            raise ValueError("`co_signoffs` must be a sequence of sign-off mappings")
        frozen_cosign: list[dict[str, Any]] = []
        for entry in raw_cosign:
            if not isinstance(entry, Mapping):
                raise ValueError("each entry in `co_signoffs` must be a mapping")
            frozen_cosign.append(dict(entry))
        object.__setattr__(self, "co_signoffs", tuple(frozen_cosign))
        object.__setattr__(self, "selections", _freeze_selections(self.selections))
        object.__setattr__(self, "edits", {str(k): str(v) for k, v in (self.edits or {}).items()})

    @property
    def approved(self) -> bool:
        return self.decision == APPROVE

    def to_dict(self) -> dict[str, Any]:
        return {
            "decision": self.decision,
            "actor": self.actor,
            "role": self.role,
            "notes": self.notes,
            "target_stage": self.target_stage,
            "defect": self.defect,
            "at": self.at,
            "answers_attempt": self.answers_attempt,
            "selections": {k: list(v) for k, v in self.selections.items()},
            "edits": dict(self.edits),
            "co_signoffs": [dict(item) for item in self.co_signoffs],
            "reopen_script": self.reopen_script,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ApprovalDecision:
        return cls(
            decision=str(data["decision"]),
            actor=str(data.get("actor", "unknown")),
            role=(str(data["role"]) if data.get("role") else None),
            notes=str(data.get("notes", "")),
            target_stage=data.get("target_stage"),
            defect=data.get("defect"),
            at=str(data.get("at") or _now()),
            answers_attempt=(int(data["answers_attempt"]) if data.get("answers_attempt") else None),
            selections=_freeze_selections(data.get("selections")),
            edits=dict(data.get("edits") or {}),
            co_signoffs=tuple(data.get("co_signoffs") or ()),
            reopen_script=bool(data.get("reopen_script", False)),
        )


@runtime_checkable
class ApprovalProvider(Protocol):
    """Where a checkpoint decision comes from."""

    name: str

    def request(self, payload: Mapping[str, Any]) -> ApprovalDecision | None:
        """Return a decision, or ``None`` to halt the run until one arrives."""
        ...


class AutoApproveProvider:
    """Mock-mode provider: approves immediately so tests stay zero-touch.

    A checkpoint that asks for a choice cannot be approved without one, so the
    mock reviewer keeps the first ``minimum`` option ids of every bank the
    payload's ``selects`` list offers (ids arrive sorted). That makes a mocked
    run exercise the same selection, register and leak machinery a human
    decision does, with the least surprising choice.
    """

    name = "auto-approve"

    def __init__(self, *, actor: str = "mock-approver"):
        self.actor = actor
        self.requests: list[Mapping[str, Any]] = []

    @staticmethod
    def default_selections(payload: Mapping[str, Any]) -> dict[str, tuple[str, ...]]:
        selections: dict[str, tuple[str, ...]] = {}
        for rule in payload.get("selects") or ():
            ids = tuple(str(item) for item in rule.get("option_ids") or ())
            keep = max(int(rule.get("min") or 1), 1)
            selections[str(rule["to"])] = ids[:keep]
        return selections

    def request(self, payload: Mapping[str, Any]) -> ApprovalDecision:
        self.requests.append(payload)
        signoff_order = tuple(str(role) for role in (payload.get("signoff_order") or ()))
        at = _now()
        co_signoffs = tuple(
            {
                "role": role,
                "actor": f"{self.actor}-{role.lower().replace(' ', '-')}",
                "at": at,
            }
            for role in signoff_order
        )
        return ApprovalDecision(
            decision=APPROVE,
            actor=self.actor,
            role=signoff_order[-1] if signoff_order else None,
            at=at,
            notes="auto-approved in mocked mode",
            selections=self.default_selections(payload),
            co_signoffs=co_signoffs,
        )


class ScriptedApprovalProvider:
    """Test/dev provider: a queued decision per checkpoint visit.

    Used to exercise reject and send-back paths without a human.
    """

    name = "scripted"

    def __init__(self, script: Mapping[str, list[ApprovalDecision]] | None = None):
        self.script = {k: list(v) for k, v in (script or {}).items()}
        self.requests: list[Mapping[str, Any]] = []

    def request(self, payload: Mapping[str, Any]) -> ApprovalDecision | None:
        self.requests.append(payload)
        queue = self.script.get(str(payload.get("checkpoint")))
        if not queue:
            return None
        return queue.pop(0)


class FileApprovalProvider:
    """Stub for a real review surface: a JSON file dropped into the run directory.

    ``<run_dir>/approvals/<checkpoint>.json`` containing e.g.::

        {"decision": "send_back", "defect": "script", "actor": "kmiller",
         "notes": "the second segment addresses the class, not one learner"}

    or, at a checkpoint that asks for a choice::

        {"decision": "approve", "actor": "kmiller",
         "selections": {"gospel_bridge_selected": ["B"], "breaks_selected": ["BREAK-1", "BREAK-3"]},
         "edits": {"learn_it_script": "...the reviewer's own version of the block..."}}

    Absent file means the run halts and waits.

    A decision answers ONE visit to the node. Once the engine has acted on it
    the decision is copied to ``approvals/answered/<checkpoint>-<n>.json``
    (through the RunStore, so it is mirrored like every other run artifact).
    A decision that says which visit it answers -- ``answers_attempt``, which
    the review desk always fills in -- is handed over only once: after that
    the node reports "no decision yet" and the run halts for a person to look
    at what came back.

    That rule is what keeps a send-back from being read a second time the
    moment its own re-run reaches the node again. Without it the reviewer
    would never see the new draft, and the stage would spend its whole
    send-back allowance on a note nobody wrote twice.

    A decision dropped in by hand with no ``answers_attempt`` is taken at face
    value every time it is read, which is the older behaviour and still the
    right one for a file a person is editing directly.
    """

    name = "file"

    def __init__(self, run_dir: str | Path):
        self.run_dir = Path(run_dir)
        self.dir = self.run_dir / "approvals"

    def request(self, payload: Mapping[str, Any]) -> ApprovalDecision | None:
        checkpoint = str(payload.get("checkpoint"))
        answered = read_answered_approval_attempts(self.run_dir, checkpoint)
        raw = read_pending_approval(self.run_dir, checkpoint)
        if raw is not None:
            decision = ApprovalDecision.from_dict(raw)
            if decision.answers_attempt is None or decision.answers_attempt not in answered:
                return decision
        return self._request_role_files(checkpoint, payload, answered)

    def _request_role_files(
        self, checkpoint: str, payload: Mapping[str, Any], answered: set[int]
    ) -> ApprovalDecision | None:
        signoff_order = tuple(str(r) for r in (payload.get("signoff_order") or ()))
        role_entries: list[tuple[int, str, ApprovalDecision]] = []
        for file_role, filename, raw in read_pending_role_approvals(self.run_dir, checkpoint):
            raw.setdefault("role", file_role)
            decision = ApprovalDecision.from_dict(raw)
            if decision.answers_attempt is not None and decision.answers_attempt in answered:
                continue
            rank = (
                signoff_order.index(decision.role)
                if decision.role in signoff_order
                else len(signoff_order)
            )
            role_entries.append((rank, filename, decision))

        if not role_entries:
            return None
        role_entries.sort(key=lambda item: (item[0], item[1]))
        decisions = [item[2] for item in role_entries]
        for decision in decisions:
            if decision.decision != APPROVE:
                return decision

        merged_selections: dict[str, tuple[str, ...]] = {}
        merged_edits: dict[str, str] = {}
        co_signoffs: list[dict[str, Any]] = []
        for decision in decisions:
            merged_selections.update(decision.selections)
            merged_edits.update(decision.edits)
            entry_dict: dict[str, Any] = {
                "role": decision.role,
                "actor": decision.actor,
                "at": decision.at,
                "notes": decision.notes,
                "selections": {k: list(v) for k, v in decision.selections.items()},
                "edits": dict(decision.edits),
            }
            if decision.answers_attempt is not None:
                entry_dict["answers_attempt"] = decision.answers_attempt
            co_signoffs.append(entry_dict)
        last = decisions[-1]
        return ApprovalDecision(
            decision=APPROVE,
            actor=last.actor,
            role=last.role,
            notes=last.notes,
            at=last.at,
            answers_attempt=last.answers_attempt,
            selections=merged_selections,
            edits=merged_edits,
            co_signoffs=tuple(co_signoffs),
            reopen_script=any(d.reopen_script for d in decisions),
        )


@dataclass(frozen=True)
class OversightEvent:
    """What the engine tells an observer at each boundary."""

    run_id: str
    kind: str
    step_id: str | None = None
    detail: Mapping[str, Any] = field(default_factory=dict)


@runtime_checkable
class OversightHook(Protocol):
    """Lets a human inspect or pause ANY run, at any boundary."""

    name: str

    def observe(self, event: OversightEvent) -> str:
        """Return :data:`CONTINUE` or :data:`PAUSE`."""
        ...


@runtime_checkable
class ReviewDelivery(Protocol):
    """Puts a halted human node in front of the person who owns it.

    Called by the engine after the halt is recorded and before the run result
    is returned, with the store of the halted run, the registry the run was
    built from and the node the run is waiting at. What comes back is a record
    of where the reviewer can find the node (a page path, a durable URI, the
    notification that went out); the engine writes it into the run and quotes
    it in the halt message, so the location of the review is never only in a
    chat channel.

    Delivering is not deciding: an implementation reads the run and writes
    only under ``review/``. The decision still enters through the review desk.
    """

    name: str

    def deliver(self, store: RunStore, registry: StepRegistry, node: str) -> Mapping[str, Any]: ...


class StubOversightHook:
    """Default hook: records boundaries, never pauses."""

    name = "stub-oversight"

    def __init__(self, *, pause_before: set[str] | None = None):
        self.pause_before = set(pause_before or ())
        self.events: list[OversightEvent] = []

    def observe(self, event: OversightEvent) -> str:
        self.events.append(event)
        if event.step_id in self.pause_before and event.kind == "stage_start":
            return PAUSE
        return CONTINUE
