"""Checkpoints: where the run halts and a human decides.

The Step 0-5 workflow puts a human decision after almost every stage. Each
checkpoint is a distinct gate type, not an ordinary per-stage gate. It:

1. aggregates and confirms every prior stage passed its gates,
2. HALTS the run and emits a human-review payload,
3. resumes only on an approval signal,
4. supports REJECT and SEND-BACK, where a send-back names a *defect
   category* the registry maps to the stage that owns the fix,
5. where the pipeline declares ``selects``, turns the reviewer's choice among
   an option bank into an approved block and a register of what was rejected,
6. accepts the reviewer's own edits to a block as the approved version.

In mocked mode the approval provider auto-passes, so tests stay zero-touch.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from ..approvals import APPROVE, REJECT, SEND_BACK, ApprovalDecision, ApprovalProvider
from ..decision_validation import (
    ValidationIssue,
    evaluate_cosign,
    parse_option_bank,
    validate_edits,
    validate_reopen_script,
    validate_selection_choices,
)
from ..registry import Pipeline, SelectionRule
from ..runstore import STATUS_PASSED, STATUS_SKIPPED
from ..sentinels import SentinelBlock
from .protocol import SEVERITY_ERROR, GateContext, GateFinding, GateVerdict

STATUS_APPROVED = "approved"
STATUS_HALTED = "halted"
STATUS_REJECTED = "rejected"
STATUS_SENT_BACK = "sent_back"
STATUS_BLOCKED = "blocked"


@dataclass
class CheckpointOutcome:
    """What happened at a checkpoint."""

    name: str
    status: str
    verdict: GateVerdict
    decision: ApprovalDecision | None = None
    payload: Mapping[str, Any] = field(default_factory=dict)
    #: SEND_BACK: the stage to re-enter, after the defect category is resolved.
    resolved_target: str | None = None
    #: APPROVED: the blocks this checkpoint writes from the reviewer's selections.
    selected_blocks: dict[str, SentinelBlock] = field(default_factory=dict)
    #: APPROVED: per selected block, what was kept and what was thrown away.
    registers: dict[str, dict[str, Any]] = field(default_factory=dict)
    #: APPROVED: the reviewer's own versions of upstream blocks.
    edited_blocks: dict[str, SentinelBlock] = field(default_factory=dict)
    #: HALTED on co-sign checkpoints: ordered roles still owed a sign-off.
    awaiting_roles: tuple[str, ...] = field(default_factory=tuple)
    #: Co-sign records collected so far at this checkpoint.
    co_signoffs: tuple[Mapping[str, Any], ...] = field(default_factory=tuple)

    @property
    def may_continue(self) -> bool:
        return self.status == STATUS_APPROVED

    @property
    def target_stage(self) -> str | None:
        if self.resolved_target is not None:
            return self.resolved_target
        return self.decision.target_stage if self.decision else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "checkpoint": self.name,
            "status": self.status,
            "verdict": self.verdict.to_dict(),
            "decision": self.decision.to_dict() if self.decision else None,
            "target_stage": self.target_stage,
            "selected_blocks": sorted(self.selected_blocks),
            "edited_blocks": sorted(self.edited_blocks),
            "registers": self.registers,
            "awaiting_roles": list(self.awaiting_roles),
            "co_signoffs": [dict(item) for item in self.co_signoffs],
            "payload": dict(self.payload),
        }


def _to_finding(issue: ValidationIssue) -> GateFinding:
    return GateFinding(
        code=issue.code,
        message=issue.message,
        severity=SEVERITY_ERROR,
        sentinel=issue.sentinel,
        hint=issue.hint,
    )


class CheckpointGate:
    """A named checkpoint that aggregates prior gates and waits on a human."""

    kind = "checkpoint"

    def __init__(
        self,
        name: str,
        *,
        pipeline: Pipeline,
        approvals: ApprovalProvider,
        label: str | None = None,
        defect_owners: Mapping[str, str] | None = None,
        selects: tuple[SelectionRule, ...] | None = None,
    ):
        self.gate_id = name
        self.name = name
        self.label = label or name.replace("_", " ").upper()
        self.pipeline = pipeline
        self.approvals = approvals
        self.defect_owners = dict(defect_owners or {})
        entry = pipeline.entry(name) if name in pipeline.checkpoint_ids else None
        if selects is None:
            selects = entry.selects if entry is not None else ()
        self.selects = tuple(selects)
        self.reviewers = entry.reviewers if entry is not None else ()
        self.signoff_order = entry.signoff_order if entry is not None else ()
        self.allows_reopen_script = entry.allows_reopen_script if entry is not None else False
        self.editable_blocks = entry.editable_blocks if entry is not None else ()

    # ---- aggregation ---------------------------------------------------
    def evaluate(self, ctx: GateContext) -> GateVerdict:
        """Confirm every stage before this checkpoint passed its gates (or was phase-skipped)."""
        record = ctx.run_record
        findings: list[GateFinding] = []
        summary: dict[str, Any] = {}

        for slug in self.pipeline.stages_before(self.name):
            state = getattr(record, "stages", {}).get(slug) if record is not None else None
            status = state.status if state is not None else "missing"
            summary[slug] = status
            if status not in (STATUS_PASSED, STATUS_SKIPPED):
                findings.append(
                    GateFinding(
                        code="stage_not_passed",
                        message=f"stage {slug!r} has status {status!r}; {self.label} requires 'passed'",
                        severity=SEVERITY_ERROR,
                        hint=f"re-run stage {slug!r} before requesting review",
                    )
                )

        for rule in self.selects:
            findings.extend(self._bank_findings(rule, ctx.blocks))

        return GateVerdict.from_findings(
            self.gate_id,
            findings,
            attempt=ctx.attempt,
            metadata={"checkpoint": self.name, "stage_status": summary},
        )

    def _bank_findings(
        self, rule: SelectionRule, blocks: Mapping[str, SentinelBlock]
    ) -> list[GateFinding]:
        """The option bank a selection draws from must exist and be well-formed."""
        block = blocks.get(rule.source)
        if block is None:
            return [
                GateFinding(
                    code="selection_source_missing",
                    message=(
                        f"{self.label} asks the reviewer to choose from {rule.source!r}, "
                        "but no passed stage produced that block"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=rule.source,
                )
            ]
        options = self._options(block)
        if options is None:
            return [
                GateFinding(
                    code="selection_source_invalid",
                    message=(
                        f"option bank {rule.source!r} is not JSON shaped "
                        '{"options": [{"id": ...}, ...]} with a unique id per option'
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=rule.source,
                    hint="the producing stage must emit one id per option; ids are how a human chooses",
                )
            ]
        return []

    @staticmethod
    def _options(block: SentinelBlock) -> dict[str, Any] | None:
        """``{id: option}`` for a well-formed bank, else ``None``."""
        return parse_option_bank(block)

    # ---- human review --------------------------------------------------
    def build_payload(self, ctx: GateContext, verdict: GateVerdict) -> dict[str, Any]:
        record = ctx.run_record
        lesson = ctx.job.lesson
        stages: list[dict[str, Any]] = []
        for slug in self.pipeline.stages_before(self.name):
            state = getattr(record, "stages", {}).get(slug) if record is not None else None
            stages.append(
                {
                    "step_id": slug,
                    "status": state.status if state else "missing",
                    "attempts": state.attempts if state else 0,
                    "sentinels": list(state.sentinel_names) if state else [],
                }
            )
        selects: list[dict[str, Any]] = []
        for rule in self.selects:
            block = ctx.blocks.get(rule.source)
            options = self._options(block) if block is not None else None
            selects.append(
                {
                    **rule.to_dict(),
                    "option_ids": sorted(options) if options else [],
                }
            )
        how: dict[str, Any] = {
            "approve": {
                "decision": APPROVE,
                "actor": "<you>",
                "selections": {rule.target: ["<option id>", "..."] for rule in self.selects},
                "edits": {"<block_name>": "<your version of the block>"},
            },
            "reject": {"decision": REJECT, "actor": "<you>", "notes": "<why>"},
            "send_back": {
                "decision": SEND_BACK,
                "actor": "<you>",
                "defect": "<one of defect_categories>",
                "notes": "<what to change>",
            },
            "file": f"<run_dir>/approvals/{self.name}.json",
        }
        return {
            "checkpoint": self.name,
            "label": self.label,
            "run_id": getattr(record, "run_id", None),
            "lesson": lesson.to_dict(),
            "aggregate_verdict": verdict.to_dict(),
            "stages": stages,
            "reviewable_blocks": sorted(ctx.blocks),
            "selects": selects,
            "reviewers": list(self.reviewers),
            "signoff_order": list(self.signoff_order),
            "allows_reopen_script": self.allows_reopen_script,
            "editable_blocks": list(self.editable_blocks),
            "defect_categories": dict(self.defect_owners),
            "spec_stamp": dict(getattr(record, "spec_stamp", {}) or {}),
            "how_to_respond": how,
        }

    # ---- applying a decision -------------------------------------------
    def _blocked(
        self,
        ctx: GateContext,
        decision: ApprovalDecision,
        payload: Mapping[str, Any],
        findings: list[GateFinding],
        **metadata: Any,
    ) -> CheckpointOutcome:
        # A human mistake in the decision file is a BLOCKED checkpoint, not a
        # crash: engine._execute calls run() with no try, so a bare raise
        # would take down the run instead of failing the gate that owns the
        # problem. The reviewer fixes the file and resumes.
        return CheckpointOutcome(
            name=self.name,
            status=STATUS_BLOCKED,
            verdict=GateVerdict.from_findings(
                self.gate_id,
                findings,
                attempt=ctx.attempt,
                metadata={"checkpoint": self.name, **metadata},
            ),
            decision=decision,
            payload=payload,
        )

    def _resolve_send_back(
        self, decision: ApprovalDecision
    ) -> tuple[str | None, GateFinding | None]:
        """A send-back names a defect category or a stage; either must resolve."""
        target = decision.target_stage
        if decision.defect is not None:
            owner = self.defect_owners.get(decision.defect)
            if owner is None:
                return None, GateFinding(
                    code="defect_unknown",
                    message=(
                        f"send_back defect {decision.defect!r} is not a known category: "
                        f"{sorted(self.defect_owners)}"
                    ),
                    severity=SEVERITY_ERROR,
                    hint="name one of the defect categories and resume",
                )
            if target is not None and target != owner:
                return None, GateFinding(
                    code="defect_target_conflict",
                    message=(
                        f"send_back names defect {decision.defect!r} (owned by {owner!r}) "
                        f"but also target_stage {target!r}; say one thing"
                    ),
                    severity=SEVERITY_ERROR,
                )
            target = owner
        if target not in self.pipeline.step_ids:
            return None, GateFinding(
                code="send_back_target_unknown",
                message=f"send_back target {target!r} is not a pipeline stage: {self.pipeline.step_ids}",
                severity=SEVERITY_ERROR,
                hint="name a defect category (or one of the pipeline stages) and resume",
            )
        if target not in self.pipeline.stages_before(self.name):
            return None, GateFinding(
                code="send_back_target_downstream",
                message=(
                    f"send_back target {target!r} runs after {self.label}; a checkpoint can "
                    "only send the run back to a stage it already reviewed"
                ),
                severity=SEVERITY_ERROR,
            )
        return target, None

    def _apply_selections(
        self,
        decision: ApprovalDecision,
        blocks: Mapping[str, SentinelBlock],
        *,
        require_all: bool = True,
    ) -> tuple[dict[str, SentinelBlock], dict[str, dict[str, Any]], list[GateFinding]]:
        selected: dict[str, SentinelBlock] = {}
        registers: dict[str, dict[str, Any]] = {}
        findings: list[GateFinding] = []
        declared = {rule.target for rule in self.selects}
        for name in sorted(set(decision.selections) - declared):
            findings.append(
                GateFinding(
                    code="selection_unknown",
                    message=f"{self.label} does not ask for a selection named {name!r}; it asks for {sorted(declared)}",
                    severity=SEVERITY_ERROR,
                )
            )
        for rule in self.selects:
            block = blocks.get(rule.source)
            options = self._options(block) if block is not None else None
            if options is None:  # pragma: no cover - evaluate() already blocked on this
                continue
            chosen = decision.selections.get(rule.target)
            if chosen is None:
                if require_all:
                    findings.append(
                        GateFinding(
                            code="selection_missing",
                            message=(
                                f"approving {self.label} requires choosing {rule.target!r} "
                                f"from {rule.source!r} (ids {sorted(options)})"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=rule.source,
                            hint=f'add "selections": {{"{rule.target}": [<ids>]}} to the decision',
                        )
                    )
                continue
            kept, issue = validate_selection_choices(
                label=self.label,
                target=rule.target,
                source=rule.source,
                minimum=rule.minimum,
                maximum=rule.maximum,
                valid_ids=sorted(options),
                chosen=chosen,
            )
            if issue is not None:
                findings.append(_to_finding(issue))
                continue
            rejected = [ident for ident in options if ident not in kept]
            if block is None:  # pragma: no cover - a bank with options was read from a block
                raise RuntimeError(f"option bank {rule.source!r} has options but no block")
            selected[rule.target] = SentinelBlock(
                name=rule.target,
                type="json",
                payload=json.dumps(
                    {
                        "version": 1,
                        "selected_from": rule.source,
                        "checkpoint": self.name,
                        "options": [options[ident] for ident in kept],
                    },
                    indent=2,
                ),
                durable_block_id=block.durable_block_id,
            )
            registers[rule.target] = {
                "source": rule.source,
                "selected": kept,
                "rejected": rejected,
                "rejected_options": [options[ident] for ident in rejected],
            }
        return selected, registers, findings

    def _apply_edits(
        self, decision: ApprovalDecision, blocks: Mapping[str, SentinelBlock]
    ) -> tuple[dict[str, SentinelBlock], list[GateFinding]]:
        issues = validate_edits(
            label=self.label,
            edits=decision.edits,
            available_blocks={name: blk.type for name, blk in blocks.items()},
            editable_blocks=self.editable_blocks if self.editable_blocks else None,
        )
        findings = [_to_finding(issue) for issue in issues]
        bad_names = {issue.sentinel for issue in issues if issue.sentinel is not None}
        edited: dict[str, SentinelBlock] = {}
        for name, payload in decision.edits.items():
            if name in bad_names or name not in blocks:
                continue
            original = blocks[name]
            edited[name] = SentinelBlock(
                name=name,
                type=original.type,
                payload=payload,
                durable_block_id=original.durable_block_id,
            )
        return edited, findings

    def _prior_halted_cosignoffs(self, ctx: GateContext) -> list[dict[str, Any]]:
        checkpoints = getattr(ctx.run_record, "checkpoints", None) or {}
        prior = checkpoints.get(self.name) or {}
        if prior.get("status") == STATUS_HALTED:
            return [dict(item) for item in (prior.get("co_signoffs") or ())]
        return []

    def _validate_reopen_script(self, decision: ApprovalDecision) -> GateFinding | None:
        issue = validate_reopen_script(
            label=self.label,
            allows_reopen_script=self.allows_reopen_script,
            reopen_script=decision.reopen_script,
            is_approve=decision.decision == APPROVE,
            notes=decision.notes,
        )
        return _to_finding(issue) if issue is not None else None

    def _evaluate_cosign(
        self, ctx: GateContext, decision: ApprovalDecision
    ) -> tuple[
        tuple[dict[str, Any], ...],
        tuple[str, ...],
        ApprovalDecision,
        GateFinding | None,
    ]:
        result = evaluate_cosign(
            label=self.label,
            signoff_order=self.signoff_order,
            prior_signoffs=self._prior_halted_cosignoffs(ctx),
            decision=decision,
        )
        return (
            result.co_signoffs,
            result.awaiting_roles,
            result.decision,
            _to_finding(result.issue) if result.issue is not None else None,
        )

    def run(self, ctx: GateContext) -> CheckpointOutcome:
        """Aggregate, then halt for a human. Never asks a human to bless a failed run."""
        verdict = self.evaluate(ctx)
        payload = self.build_payload(ctx, verdict)

        if not verdict.passed:
            return CheckpointOutcome(
                name=self.name,
                status=STATUS_BLOCKED,
                verdict=verdict,
                payload=payload,
            )

        decision = self.approvals.request(payload)
        if decision is None:
            prior_cosign = self._prior_halted_cosignoffs(ctx)
            awaiting = self.signoff_order[len(prior_cosign) :]
            payload_with_roles = {
                **payload,
                "awaiting_roles": list(awaiting),
                "co_signoffs": prior_cosign,
            }
            return CheckpointOutcome(
                name=self.name,
                status=STATUS_HALTED,
                verdict=verdict,
                payload=payload_with_roles,
                awaiting_roles=awaiting,
                co_signoffs=tuple(prior_cosign),
            )

        reopen_problem = self._validate_reopen_script(decision)
        if reopen_problem is not None:
            return self._blocked(ctx, decision, payload, [reopen_problem])

        status = {
            APPROVE: STATUS_APPROVED,
            REJECT: STATUS_REJECTED,
            SEND_BACK: STATUS_SENT_BACK,
        }[decision.decision]

        if status == STATUS_SENT_BACK:
            target, problem = self._resolve_send_back(decision)
            if problem is not None:
                return self._blocked(
                    ctx, decision, payload, [problem], target_stage=decision.target_stage
                )
            return CheckpointOutcome(
                name=self.name,
                status=status,
                verdict=verdict,
                decision=decision,
                payload=payload,
                resolved_target=target,
            )

        if status == STATUS_APPROVED:
            co_signoffs: tuple[Mapping[str, Any], ...] = decision.co_signoffs
            if self.signoff_order:
                raw_decision = decision
                cosign_records, awaiting_roles, merged_decision, cosign_problem = (
                    self._evaluate_cosign(ctx, raw_decision)
                )
                if cosign_problem is not None:
                    return self._blocked(ctx, raw_decision, payload, [cosign_problem])
                if awaiting_roles:
                    _, _, partial_findings = self._apply_selections(
                        merged_decision, ctx.blocks, require_all=False
                    )
                    _, partial_edit_findings = self._apply_edits(merged_decision, ctx.blocks)
                    partial_findings.extend(partial_edit_findings)
                    if partial_findings:
                        return self._blocked(ctx, raw_decision, payload, partial_findings)
                    partial_payload = {
                        **payload,
                        "awaiting_roles": list(awaiting_roles),
                        "co_signoffs": [dict(item) for item in cosign_records],
                    }
                    return CheckpointOutcome(
                        name=self.name,
                        status=STATUS_HALTED,
                        verdict=verdict,
                        decision=merged_decision,
                        payload=partial_payload,
                        awaiting_roles=awaiting_roles,
                        co_signoffs=cosign_records,
                    )
                decision = merged_decision
                co_signoffs = cosign_records

            selected, registers, findings = self._apply_selections(decision, ctx.blocks)
            edited, edit_findings = self._apply_edits(decision, ctx.blocks)
            findings.extend(edit_findings)
            if findings:
                return self._blocked(ctx, decision, payload, findings)
            return CheckpointOutcome(
                name=self.name,
                status=status,
                verdict=verdict,
                decision=decision,
                payload={
                    **payload,
                    "awaiting_roles": [],
                    "co_signoffs": [dict(item) for item in co_signoffs],
                },
                selected_blocks=selected,
                registers=registers,
                edited_blocks=edited,
                co_signoffs=co_signoffs,
            )

        return CheckpointOutcome(
            name=self.name,
            status=status,
            verdict=verdict,
            decision=decision,
            payload=payload,
        )
