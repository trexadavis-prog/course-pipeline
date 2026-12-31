"""Pure human-decision, option-bank, edit, and co-sign validation.

Shared by both :mod:`lesson_engine.review` (at submission time, surfacing
:class:`~lesson_engine.errors.ReviewError`) and
:mod:`lesson_engine.gates.checkpoint` (at gate evaluation time, surfacing
:class:`~lesson_engine.gates.base.GateFinding`). Sitting below both packages
keeps ADR 0005's isolation intact while making parity structural.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import pairwise
from typing import Any

from .approvals import ApprovalDecision
from .sentinels import SentinelBlock


@dataclass(frozen=True)
class ValidationIssue:
    """One pure validation failure, translatable to either ReviewError or GateFinding."""

    code: str
    message: str
    sentinel: str | None = None
    hint: str | None = None


@dataclass(frozen=True)
class CosignResult:
    """Outcome of merging and validating ordered co-signoffs for a checkpoint."""

    co_signoffs: tuple[dict[str, Any], ...]
    awaiting_roles: tuple[str, ...]
    decision: ApprovalDecision
    issue: ValidationIssue | None = None


def _option_id(option: Any) -> str | None:
    if isinstance(option, Mapping) and option.get("id") is not None:
        return str(option["id"])
    return None


def parse_option_bank(block: SentinelBlock) -> dict[str, Any] | None:
    """Return ``{id: option}`` for a well-formed JSON option bank, else ``None``."""
    try:
        data = json.loads(block.payload)
    except json.JSONDecodeError:
        return None
    if isinstance(data, list):
        raw_options = data
    elif isinstance(data, Mapping) and isinstance(data.get("options"), list):
        raw_options = data["options"]
    else:
        return None
    options: dict[str, Any] = {}
    for option in raw_options:
        ident = _option_id(option)
        if ident is None or ident in options:
            return None
        options[ident] = option
    return options


def format_selection_bound(minimum: int, maximum: int | None) -> str:
    """Human-readable cardinality phrase for an option bank."""
    if maximum is None:
        return f"at least {minimum}"
    if maximum == minimum:
        return f"exactly {minimum}"
    return f"between {minimum} and {maximum}"


def validate_selection_choices(
    *,
    label: str,
    target: str,
    source: str,
    minimum: int,
    maximum: int | None,
    valid_ids: Sequence[str],
    chosen: Sequence[str],
) -> tuple[list[str], ValidationIssue | None]:
    """Validate and deduplicate chosen option IDs for one option bank."""
    valid_set = set(valid_ids)
    kept = list(dict.fromkeys(str(item) for item in chosen))
    unknown = sorted(set(kept) - valid_set)
    if unknown:
        return [], ValidationIssue(
            code="selection_unknown",
            message=(
                f"{target!r} names option ids {unknown} that are not in {source!r}: "
                f"{list(valid_ids)}"
            ),
            sentinel=source,
        )
    too_few = len(kept) < minimum
    too_many = maximum is not None and len(kept) > maximum
    if too_few or too_many:
        bound = format_selection_bound(minimum, maximum)
        return [], ValidationIssue(
            code="selection_count",
            message=f"{target!r} keeps {len(kept)} option(s); {label} requires {bound}",
            sentinel=source,
        )
    return kept, None


def validate_reopen_script(
    *,
    label: str,
    allows_reopen_script: bool,
    reopen_script: bool,
    is_approve: bool,
    notes: str,
    verdict_label: str = "`approve` decision",
    notes_field: str = "`notes`",
) -> ValidationIssue | None:
    """Validate Step 6 ``reopen_script=True`` eligibility and rationale."""
    if not reopen_script:
        return None
    if not is_approve or not allows_reopen_script:
        return ValidationIssue(
            code="reopen_script_not_allowed",
            message=(
                f"{label} does not allow `reopen_script=True` "
                f"(requires an {verdict_label} at a checkpoint with `allows_reopen_script: true`)"
            ),
        )
    if not notes.strip():
        return ValidationIssue(
            code="reopen_script_notes_required",
            message=(
                f"{label} with `reopen_script=True` requires non-empty {notes_field} "
                "explaining what must change on the script"
            ),
        )
    return None


def validate_edits(
    *,
    label: str,
    edits: Mapping[str, str],
    available_blocks: Mapping[str, str],
    editable_blocks: Sequence[str] | None,
    unknown_detail: str = "which no reviewed stage produced",
) -> list[ValidationIssue]:
    """Validate human in-place block edits against scope, presence, non-emptiness, and JSON."""
    issues: list[ValidationIssue] = []
    for name, payload in edits.items():
        if editable_blocks is not None and name not in editable_blocks:
            issues.append(
                ValidationIssue(
                    code="edit_not_allowed",
                    message=(
                        f"{label} allows editing only {list(editable_blocks)}; "
                        f"editing {name!r} is not permitted at this checkpoint"
                    ),
                    sentinel=name,
                )
            )
            continue
        block_type = available_blocks.get(name)
        if block_type is None:
            issues.append(
                ValidationIssue(
                    code="edit_target_unknown",
                    message=(
                        f"edit names block {name!r}, {unknown_detail}: "
                        f"{sorted(available_blocks)}"
                    ),
                )
            )
            continue
        if not str(payload).strip():
            issues.append(
                ValidationIssue(
                    code="edit_empty",
                    message=(
                        f"edit to {name!r} is empty; to drop a block, send the run back instead"
                    ),
                    sentinel=name,
                )
            )
            continue
        if block_type == "json":
            try:
                json.loads(payload)
            except json.JSONDecodeError as exc:
                issues.append(
                    ValidationIssue(
                        code="edit_not_json",
                        message=f"edit to json block {name!r} is not valid JSON: {exc}",
                        sentinel=name,
                    )
                )
                continue
    return issues


def validate_next_cosign_role(
    *,
    label: str,
    signoff_order: Sequence[str],
    awaiting_roles: Sequence[str],
    role: str | None,
) -> ValidationIssue | None:
    """Validate that a newly submitted co-signoff matches the next awaited role."""
    if not signoff_order:
        return None
    if not awaiting_roles:
        return ValidationIssue(
            code="cosign_already_complete",
            message=f"{label} already has all required co-signoffs {list(signoff_order)}",
        )
    expected_role = awaiting_roles[0]
    if role != expected_role:
        return ValidationIssue(
            code="missing_prior_signoff",
            message=(
                f"{label} requires ordered co-signoff {list(signoff_order)} "
                f"and is awaiting {expected_role!r}; got {role!r}"
            ),
        )
    return None


def _parse_iso_timestamp(raw: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed


def _cosign_out_of_order(earlier: Mapping[str, Any], later: Mapping[str, Any]) -> bool:
    earlier_raw = str(earlier.get("at") or "").strip()
    later_raw = str(later.get("at") or "").strip()
    if not earlier_raw or not later_raw:
        return False
    earlier_dt = _parse_iso_timestamp(earlier_raw)
    later_dt = _parse_iso_timestamp(later_raw)
    if earlier_dt is None or later_dt is None:
        return True
    return later_dt < earlier_dt


def evaluate_cosign(
    *,
    label: str,
    signoff_order: Sequence[str],
    prior_signoffs: Sequence[Mapping[str, Any]],
    decision: ApprovalDecision,
) -> CosignResult:
    """Merge prior and incoming co-signoffs and enforce ordered sign-off + monotonic timestamps."""
    order = tuple(signoff_order)
    if decision.co_signoffs:
        incoming = [dict(item) for item in decision.co_signoffs]
    elif decision.role:
        incoming = [
            {
                "role": decision.role,
                "actor": decision.actor,
                "at": decision.at,
                "notes": decision.notes,
                "selections": {k: list(v) for k, v in decision.selections.items()},
                "edits": dict(decision.edits),
                **(
                    {"answers_attempt": decision.answers_attempt}
                    if decision.answers_attempt is not None
                    else {}
                ),
            }
        ]
    else:
        incoming = []

    by_role: dict[str, dict[str, Any]] = {}
    for item in (*prior_signoffs, *incoming):
        by_role.setdefault(str(item.get("role") or ""), dict(item))
    merged = list(by_role.values())

    if not merged or len(merged) > len(order) or any(
        str(entry.get("role") or "") != order[idx] for idx, entry in enumerate(merged)
    ):
        signed_roles = [str(entry.get("role") or "") for entry in merged]
        return CosignResult(
            co_signoffs=tuple(merged),
            awaiting_roles=(),
            decision=decision,
            issue=ValidationIssue(
                code="missing_prior_signoff",
                message=(
                    f"{label} requires ordered co-signoff {list(order)}, "
                    f"got {signed_roles}; an earlier role must sign off first"
                ),
            ),
        )

    if any(_cosign_out_of_order(earlier, later) for earlier, later in pairwise(merged)):
        return CosignResult(
            co_signoffs=tuple(merged),
            awaiting_roles=(),
            decision=decision,
            issue=ValidationIssue(
                code="missing_prior_signoff",
                message=(
                    f"{label} requires ordered co-signoff {list(order)}; "
                    "a later role's timestamp precedes an earlier role's sign-off"
                ),
            ),
        )

    awaiting = order[len(merged) :]
    merged_selections: dict[str, Any] = {}
    merged_edits: dict[str, str] = {}
    for item in merged:
        merged_selections.update(item.get("selections") or {})
        merged_edits.update(item.get("edits") or {})
    merged_selections.update(decision.selections)
    merged_edits.update(decision.edits)
    updated = ApprovalDecision(
        decision=decision.decision,
        actor=decision.actor,
        role=decision.role,
        notes=decision.notes,
        target_stage=decision.target_stage,
        defect=decision.defect,
        at=decision.at,
        answers_attempt=decision.answers_attempt,
        selections=merged_selections,
        edits=merged_edits,
        co_signoffs=tuple(merged),
        reopen_script=decision.reopen_script,
    )
    return CosignResult(
        co_signoffs=tuple(merged),
        awaiting_roles=awaiting,
        decision=updated,
        issue=None,
    )


__all__ = [
    "CosignResult",
    "ValidationIssue",
    "evaluate_cosign",
    "format_selection_bound",
    "parse_option_bank",
    "validate_edits",
    "validate_next_cosign_role",
    "validate_reopen_script",
    "validate_selection_choices",
]
