"""Helpers that play the human reviewer at Step 0-5 checkpoints.

Nothing here calls a model. The point of these helpers is that a test can
say "a reviewer approved, taking the first allowed options" without hard-
coding the option ids FakeGenerator happens to generate.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from pathlib import Path

from lesson_engine.approvals import APPROVE, ApprovalDecision, AutoApproveProvider
from lesson_engine.runstore import STATUS_HALTED


def checkpoint_payload(run_dir: Path, checkpoint: str) -> dict:
    """The review payload the engine wrote when it halted at ``checkpoint``."""
    path = run_dir / "checkpoints" / f"{checkpoint}.json"
    return json.loads(path.read_text(encoding="utf-8"))["payload"]


def approval_from_payload(payload: Mapping, *, actor: str = "kmiller") -> dict:
    """An approve decision that keeps the first ``min`` ids of every bank."""
    signoff_order = tuple(str(r) for r in (payload.get("signoff_order") or ()))
    out: dict = {
        "decision": APPROVE,
        "actor": actor,
        "selections": AutoApproveProvider.default_selections(payload),
    }
    if signoff_order:
        out["role"] = signoff_order[-1]
        out["co_signoffs"] = [
            {"role": role, "actor": f"{actor}-{role.lower().replace(' ', '-')}"}
            for role in signoff_order
        ]
    return out


def approve_from_payload(run_dir: Path, checkpoint: str, *, actor: str = "kmiller") -> Path:
    """Drop an approve decision (with selections) where FileApprovalProvider looks."""
    decision = approval_from_payload(checkpoint_payload(run_dir, checkpoint), actor=actor)
    approvals = run_dir / "approvals"
    approvals.mkdir(exist_ok=True)
    path = approvals / f"{checkpoint}.json"
    path.write_text(json.dumps(decision), encoding="utf-8")
    return path


def resume_approving(engine, result, *, actor: str = "kmiller", limit: int = 20):
    """Approve every halt in turn and resume, until the run stops halting.

    Returns ``(final_result, visited)`` where ``visited`` lists the checkpoints
    approved, in order.
    """
    visited: list[str] = []
    while result.status == STATUS_HALTED and len(visited) < limit:
        approve_from_payload(result.run_dir, result.halted_at, actor=actor)
        visited.append(result.halted_at)
        result = engine.resume(result.run_id)
    return result, visited


class Reviewer:
    """Queued decisions per checkpoint, like ScriptedApprovalProvider, except
    that an approval with no selections takes the first allowed options from
    the payload -- the way a reviewer who accepts the top of each bank would.
    """

    name = "reviewer"

    def __init__(self, queues: Mapping[str, Iterable[ApprovalDecision]] | None = None):
        self.queues = {name: list(items) for name, items in (queues or {}).items()}
        self.requests: list[Mapping] = []

    def request(self, payload: Mapping) -> ApprovalDecision | None:
        self.requests.append(payload)
        queue = self.queues.get(str(payload["checkpoint"]))
        if not queue:
            return None
        decision = queue.pop(0)
        signoff_order = tuple(str(r) for r in (payload.get("signoff_order") or ()))
        need_selections = (
            decision.approved and not decision.selections and bool(payload.get("selects"))
        )
        need_cosign = decision.approved and not decision.co_signoffs and bool(signoff_order)
        if need_selections or need_cosign:
            co_signoffs = (
                tuple(
                    {
                        "role": role,
                        "actor": f"{decision.actor}-{role.lower().replace(' ', '-')}",
                        "at": decision.at,
                    }
                    for role in signoff_order
                )
                if need_cosign
                else decision.co_signoffs
            )
            return ApprovalDecision(
                decision=APPROVE,
                actor=decision.actor,
                role=decision.role or (signoff_order[-1] if signoff_order else None),
                at=decision.at,
                answers_attempt=decision.answers_attempt,
                notes=decision.notes,
                edits=dict(decision.edits),
                selections=(
                    AutoApproveProvider.default_selections(payload)
                    if need_selections
                    else decision.selections
                ),
                co_signoffs=co_signoffs,
                reopen_script=decision.reopen_script,
            )
        return decision
