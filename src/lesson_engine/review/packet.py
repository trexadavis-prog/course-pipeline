"""What one reviewer is shown at one human node, assembled from the run directory.

Build-order row 5: *"Human review interface wired to trajectory logging."* A
:class:`ReviewPacket` is everything a person needs in front of them to decide,
and nothing else:

* the agent's **output beside the inputs it was given** (the blocks its
  ``input_contract`` names), taken from the stage's own trajectory record so
  the surface shows what the step actually read, not what it should have;
* the **eval gate's verdict with its quoted evidence**, when a judge saw the
  work first, so the person is not asked to re-derive what the gate already
  found;
* the **option banks** the node asks the reviewer to choose from, with the
  minimum and maximum the pipeline declares;
* the **verdicts the node allows**, and no others;
* **who may sit here**, by role and by name;
* what happened at this node **before** -- so a stage that was sent back and
  re-ran is reviewed in the same place, against its own history.

The packet is read-only. It opens nothing but the run directory and the
registry, and it holds no reference to the orchestrator: a review surface that
could run a stage would be a surface that could answer for the reviewer.
"""

from __future__ import annotations

import json
from collections import deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from ..approvals import APPROVE
from ..decision_validation import format_selection_bound, validate_selection_choices
from ..errors import ReviewError
from ..registry import VALID_ROLES, Pipeline, PipelineStep, StepRegistry
from ..runstore import STATUS_SKIPPED, RunStore
from ..sentinels import SentinelBlock, blocks_from_dict
from ..trajectory import KIND_CHECKPOINT, KIND_STAGE, Trajectory

#: The three things a reviewer may do here. ``edit_in_place`` is an approval
#: that carries the person's own version of one or more blocks -- the engine
#: sees APPROVE either way, and the difference is what the person did, which
#: is exactly what the correction store needs to know.
APPROVE_VERDICT = "approve"
EDIT_VERDICT = "edit_in_place"
SEND_BACK_VERDICT = "send_back"

#: Offered at every human node unless the node narrows them.
DEFAULT_VERDICTS = (APPROVE_VERDICT, EDIT_VERDICT, SEND_BACK_VERDICT)

#: Decision 5 of the approved plan: the final review approves or edits in
#: place. It does not send work back. Decided 18 Sep 2026 (#48, ADR 0004
#: section 5): an edit here routes nothing and re-runs nobody; the correction
#: pair is only tagged with the agent that wrote the edited block.
NARROWED_VERDICTS: dict[str, tuple[str, ...]] = {
    "final_review": (APPROVE_VERDICT, EDIT_VERDICT),
    "final_course_review": (APPROVE_VERDICT, EDIT_VERDICT),
}

#: Reviewer roles the pipeline names. Anything else in a node's ``reviewers``
#: list is a person's name, not a role.
ROLES = tuple(sorted(VALID_ROLES))


@dataclass(frozen=True)
class Seat:
    """One reviewer the node names: a role, a person, or a named role holder."""

    role: str | None = None
    name: str | None = None

    def __post_init__(self) -> None:
        if not self.role and not self.name:
            raise ReviewError("a reviewer seat names a role, a person, or both")

    @classmethod
    def from_entry(cls, entry: str) -> Seat:
        text = str(entry).strip()
        if text in ROLES:
            return cls(role=text)
        return cls(name=text)

    def accepts(self, reviewer: Reviewer) -> bool:
        if self.name is not None:
            return reviewer.name == self.name
        return reviewer.role == self.role

    def to_dict(self) -> dict[str, Any]:
        return {"role": self.role, "name": self.name}

    def __str__(self) -> str:
        if self.name and self.role:
            return f"{self.name} ({self.role})"
        return self.name or str(self.role)


@dataclass(frozen=True)
class Reviewer:
    """Who is deciding. Identity by role and name only -- never a credential.

    Nothing here is authentication: the surface records who says they are
    reviewing, the same way the paper form it replaces did. A token or a
    password would be a secret in a run directory, and run directories are
    copied, mirrored and attached to tickets.
    """

    role: str | None = None
    name: str | None = None

    def __post_init__(self) -> None:
        if not self.role and not self.name:
            raise ReviewError("a reviewer is identified by role, by name, or both")

    @property
    def actor(self) -> str:
        """The single string the engine's decision record carries."""
        if self.name and self.role:
            return f"{self.name} ({self.role})"
        return self.name or str(self.role)

    def to_dict(self) -> dict[str, Any]:
        return {"role": self.role, "name": self.name, "actor": self.actor}


@dataclass(frozen=True)
class ReviewBlock:
    """One block on the review page, with where it came from."""

    name: str
    type: str
    payload: str
    produced_by: str | None = None
    edited: bool = False

    @classmethod
    def from_block(cls, block: SentinelBlock, *, produced_by: str | None = None) -> ReviewBlock:
        return cls(
            name=block.name,
            type=block.type,
            payload=block.payload,
            produced_by=produced_by,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "type": self.type,
            "payload": self.payload,
            "produced_by": self.produced_by,
            "edited": self.edited,
        }


@dataclass(frozen=True)
class OptionBank:
    """An option bank the node asks the reviewer to choose from.

    The interface enforces the same minimum and maximum the engine does. Two
    enforcements of one rule is not duplication here: the engine's is what
    makes the rule true, and this one is what lets a person find out before
    they submit instead of after the run halts again.
    """

    target: str
    source: str
    minimum: int
    maximum: int | None
    options: tuple[Mapping[str, Any], ...] = ()

    @property
    def option_ids(self) -> tuple[str, ...]:
        return tuple(str(option["id"]) for option in self.options)

    @property
    def bound(self) -> str:
        return format_selection_bound(self.minimum, self.maximum)

    def refuse(self, chosen: Sequence[str]) -> str | None:
        """Why this choice cannot be submitted, or ``None`` if it can."""
        _kept, issue = validate_selection_choices(
            label="this node",
            target=self.target,
            source=self.source,
            minimum=self.minimum,
            maximum=self.maximum,
            valid_ids=self.option_ids,
            chosen=chosen,
        )
        return issue.message if issue is not None else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "to": self.target,
            "from": self.source,
            "min": self.minimum,
            "max": self.maximum,
            "option_ids": list(self.option_ids),
            "options": [dict(option) for option in self.options],
        }


@dataclass(frozen=True)
class Evidence:
    """One eval-gate criterion as the reviewer sees it: verdict and law."""

    criterion_id: str
    title: str
    passed: bool
    reason: str
    evidence: str
    rule: str = ""
    source_file: str = ""
    source_quote: str = ""
    source_section: str | None = None
    #: Only a whole-scope gate fills these. A gate that judges one stage
    #: already names the agent a failure belongs to; a gate that judges the
    #: finished lesson does not, so the criterion carries the defect category
    #: and the registry turns it into the step that owns the fix. Without them
    #: the reviewer is handed a defect with no address.
    owner: str = ""
    owner_step_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "criterion_id": self.criterion_id,
            "title": self.title,
            "passed": self.passed,
            "reason": self.reason,
            "evidence": self.evidence,
            "rule": self.rule,
            "source_file": self.source_file,
            "source_quote": self.source_quote,
            "source_section": self.source_section,
            "owner": self.owner,
            "owner_step_id": self.owner_step_id,
        }


@dataclass(frozen=True)
class GateReport:
    """What the judge said about the work under review, if a judge saw it."""

    quality_check: str
    label: str
    judged_step_id: str
    attempt: int
    passed: bool
    awaiting_human: bool
    findings: tuple[Evidence, ...] = ()
    #: ``step`` for a gate between two agents, ``lesson`` or ``unit`` for one
    #: over the finished work. It changes what the page says, because the two
    #: mean different things to the person reading it: one is "this agent has
    #: to try again", the other is "this lesson does not go out".
    scope: str = "step"

    @property
    def whole_scope(self) -> bool:
        return self.scope not in ("", "step")

    @property
    def failures(self) -> tuple[Evidence, ...]:
        return tuple(f for f in self.findings if not f.passed)

    @property
    def owners(self) -> tuple[str, ...]:
        """The steps this report's failures are addressed to, in order."""
        seen: list[str] = []
        for finding in self.failures:
            if finding.owner_step_id and finding.owner_step_id not in seen:
                seen.append(finding.owner_step_id)
        return tuple(seen)

    def to_dict(self) -> dict[str, Any]:
        return {
            "quality_check": self.quality_check,
            "label": self.label,
            "judged_step_id": self.judged_step_id,
            "scope": self.scope,
            "attempt": self.attempt,
            "passed": self.passed,
            "awaiting_human": self.awaiting_human,
            "findings": [f.to_dict() for f in self.findings],
        }


@dataclass(frozen=True)
class PriorVisit:
    """What happened at this node before -- a send-back and what came back."""

    attempt: int
    at: str
    status: str
    reviewer: str | None
    notes: str
    target_step_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "attempt": self.attempt,
            "at": self.at,
            "status": self.status,
            "reviewer": self.reviewer,
            "notes": self.notes,
            "target_step_id": self.target_step_id,
        }


@dataclass(frozen=True)
class SignOff:
    """A decision already made about this lesson, before this node.

    The whole-lesson gate runs after the final review and the PM sign-off, so
    a reviewer called there is being asked to look again at something two
    people have already approved. Showing the gate's verdict without showing
    those approvals beside it would hide half of the decision.
    """

    node: str
    label: str
    status: str
    reviewer: str | None
    at: str
    role: str | None = None
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "node": self.node,
            "label": self.label,
            "status": self.status,
            "reviewer": self.reviewer,
            "role": self.role,
            "at": self.at,
            "notes": self.notes,
        }


@dataclass(frozen=True)
class ReviewPacket:
    """Everything one human node shows one reviewer, and nothing else."""

    run_id: str
    run_dir: str
    lane: str
    checkpoint: str
    label: str
    lesson: Mapping[str, Any]
    reviewed_step_id: str | None
    skill_dir: str | None
    skill_version: str | None
    #: The trajectory attempt this decision will be recorded as -- the same
    #: number the correction pair's id is built from, so a stored review and
    #: the pair it produced can be joined. It is not a count of people: the
    #: first halt at a node already occupies attempt 1.
    attempt: int
    verdicts: tuple[str, ...]
    seats: tuple[Seat, ...]
    inputs: tuple[ReviewBlock, ...] = ()
    outputs: tuple[ReviewBlock, ...] = ()
    banks: tuple[OptionBank, ...] = ()
    gate: GateReport | None = None
    #: The decisions already made about this lesson, when this node's verdict
    #: stands next to them. Filled only at a whole-scope gate.
    sign_offs: tuple[SignOff, ...] = ()
    defect_categories: Mapping[str, str] = field(default_factory=dict)
    history: tuple[PriorVisit, ...] = ()
    spec_docs: tuple[Mapping[str, Any], ...] = ()
    editable_blocks: tuple[str, ...] | None = None
    signoff_order: tuple[str, ...] = ()
    awaiting_roles: tuple[str, ...] = ()
    allows_reopen_script: bool = False
    satisfied_selections: frozenset[str] = field(default_factory=frozenset)

    # ---- what the surface asks of it ------------------------------------
    def offers(self, verdict: str) -> bool:
        return verdict in self.verdicts

    def bank(self, target: str) -> OptionBank | None:
        return next((bank for bank in self.banks if bank.target == target), None)

    def block(self, name: str) -> ReviewBlock | None:
        for block in (*self.outputs, *self.inputs):
            if block.name == name:
                return block
        return None

    def seat_for(self, reviewer: Reviewer) -> Seat:
        for seat in self.seats:
            if seat.accepts(reviewer):
                return seat
        named = ", ".join(str(seat) for seat in self.seats) or "(nobody)"
        raise ReviewError(
            f"{self.label} is reviewed by {named}; {reviewer.actor} is not one of them"
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "run_dir": self.run_dir,
            "lane": self.lane,
            "checkpoint": self.checkpoint,
            "label": self.label,
            "lesson": dict(self.lesson),
            "reviewed_step_id": self.reviewed_step_id,
            "skill_dir": self.skill_dir,
            "skill_version": self.skill_version,
            "attempt": self.attempt,
            "verdicts": list(self.verdicts),
            "seats": [seat.to_dict() for seat in self.seats],
            "inputs": [block.to_dict() for block in self.inputs],
            "outputs": [block.to_dict() for block in self.outputs],
            "banks": [bank.to_dict() for bank in self.banks],
            "gate": self.gate.to_dict() if self.gate else None,
            "sign_offs": [s.to_dict() for s in self.sign_offs],
            "defect_categories": dict(self.defect_categories),
            "history": [visit.to_dict() for visit in self.history],
            "spec_docs": [dict(doc) for doc in self.spec_docs],
            "editable_blocks": (
                list(self.editable_blocks) if self.editable_blocks is not None else None
            ),
            "signoff_order": list(self.signoff_order),
            "awaiting_roles": list(self.awaiting_roles),
            "allows_reopen_script": self.allows_reopen_script,
        }


# =========================================================================
# Assembly
# =========================================================================
def pipeline_of(store: RunStore) -> Pipeline:
    """The sequence this run was started against, as the run recorded it.

    Read from the run, never re-derived from the registry: a lane that was
    edited after the run started must not silently change what a reviewer is
    told they are looking at.
    """
    if not store.record.pipeline:
        raise ReviewError(f"run {store.record.run_id} recorded no pipeline sequence")
    return Pipeline.from_list(list(store.record.pipeline))


def _accumulated(
    store: RunStore, pipeline: Pipeline, upto: str
) -> dict[str, tuple[str, SentinelBlock]]:
    """``{block name: (the step that wrote it, its newest version)}`` so far."""
    return store.read_accumulated_blocks(pipeline.ancestors_of(upto))


def _last(records: Iterable[Trajectory], kind: str) -> Trajectory | None:
    latest: Trajectory | None = None
    for record in records:
        if record.kind == kind:
            latest = record
    return latest


def _quality_check_before(
    pipeline: Pipeline,
    registry: StepRegistry,
    checkpoint: str,
    reviewed: str | None,
) -> PipelineStep | None:
    """The quality check that judged the same work, along DAG ancestors."""
    queue: deque[str] = deque(pipeline.predecessors_of(checkpoint))
    while queue:
        curr_id = queue.popleft()
        curr = pipeline.entry(curr_id)
        if curr.is_quality_check:
            return curr
        if not curr.is_stage:
            queue.extend(pipeline.predecessors_of(curr_id))
    if reviewed is not None:
        for anc_id in reversed(pipeline.ancestors_of(checkpoint)):
            anc = pipeline.entry(anc_id)
            if anc.is_quality_check:
                definition = registry.quality_checks.get(anc_id)
                if definition is not None and definition.judges_step_id == reviewed:
                    return anc
    return None


def _gate_report(store: RunStore, registry: StepRegistry, entry: PipelineStep) -> GateReport | None:
    record = store.record.quality_checks.get(entry.step_id) or {}
    attempts = list(record.get("attempts") or ())
    if not attempts:
        return None
    last = attempts[-1]
    definition = registry.quality_checks.get(entry.step_id)
    criteria = {c.id: c for c in (definition.criteria if definition else ())}
    findings: list[Evidence] = []
    for finding in last.get("findings") or ():
        criterion = criteria.get(str(finding.get("criterion_id")))
        findings.append(
            Evidence(
                criterion_id=str(finding.get("criterion_id")),
                title=str(finding.get("title") or ""),
                passed=bool(finding.get("passed")),
                reason=str(finding.get("reason") or ""),
                evidence=str(finding.get("evidence") or ""),
                rule=criterion.rule if criterion else "",
                source_file=criterion.source.file if criterion else "",
                source_quote=criterion.source.quote if criterion else "",
                source_section=criterion.source.section if criterion else None,
                owner=str(finding.get("owner") or ""),
                owner_step_id=str(finding.get("owner_step_id") or ""),
            )
        )
    return GateReport(
        quality_check=entry.step_id,
        label=entry.label or (definition.label if definition else entry.step_id),
        judged_step_id=str(
            last.get("judged_step_id") or (definition.judges_step_id if definition else "")
        ),
        scope=str(
            (last.get("definition") or {}).get("scope")
            or (definition.scope if definition else "step")
        ),
        attempt=int(last.get("attempt") or len(attempts)),
        passed=bool(last.get("passed")),
        awaiting_human=bool(record.get("awaiting_human")),
        findings=tuple(findings),
    )


def _sign_offs(store: RunStore, pipeline: Pipeline, node: str) -> tuple[SignOff, ...]:
    """The human decisions already recorded for this lesson, in pipeline order.

    Read straight from the run record's checkpoint outcomes, so it says what
    the people actually did rather than what the pipeline expected of them. A
    node nobody has reached yet contributes nothing.
    """
    signed: list[SignOff] = []
    for step_id in pipeline.ancestors_of(node):
        entry = pipeline.entry(step_id)
        if not entry.is_checkpoint:
            continue
        outcome = store.record.checkpoints.get(entry.step_id)
        if not outcome:
            continue
        decision = dict(outcome.get("decision") or {})
        signed.append(
            SignOff(
                node=entry.step_id,
                label=entry.label or entry.step_id.replace("_", " ").upper(),
                status=str(outcome.get("status") or ""),
                reviewer=decision.get("actor") or None,
                at=str(decision.get("at") or ""),
                role=decision.get("role") or None,
                notes=str(decision.get("notes") or ""),
            )
        )
    return tuple(signed)


def _banks(
    entry: PipelineStep, blocks: Mapping[str, tuple[str, SentinelBlock]]
) -> tuple[OptionBank, ...]:
    banks: list[OptionBank] = []
    for rule in entry.selects:
        banks.append(
            OptionBank(
                target=rule.target,
                source=rule.source,
                minimum=rule.minimum,
                maximum=rule.maximum,
                options=_options(blocks.get(rule.source)),
            )
        )
    return tuple(banks)


def _options(found: tuple[str, SentinelBlock] | None) -> tuple[Mapping[str, Any], ...]:
    if found is None:
        return ()
    try:
        data = json.loads(found[1].payload)
    except json.JSONDecodeError:
        return ()
    if not isinstance(data, Mapping) or not isinstance(data.get("options"), list):
        return ()
    return tuple(
        option
        for option in data["options"]
        if isinstance(option, Mapping) and option.get("id") is not None
    )


def _history(store: RunStore, checkpoint: str) -> tuple[PriorVisit, ...]:
    visits: list[PriorVisit] = []
    for record in store.read_trajectories(checkpoint):
        if record.kind != KIND_CHECKPOINT or not record.human:
            # A halt is the run stopping to wait, not somebody deciding. Only
            # visits that carry a decision belong in a reviewer's history.
            continue
        human = record.human
        visits.append(
            PriorVisit(
                attempt=record.attempt,
                at=record.at,
                status=record.status,
                reviewer=record.reviewer,
                notes=str(human.get("notes") or ""),
                target_step_id=str(record.notes.get("resolved_target"))
                if record.notes.get("resolved_target")
                else None,
            )
        )
    return tuple(visits)


def verdicts_at(entry: PipelineStep) -> tuple[str, ...]:
    """Exactly the verdicts this node allows.

    Every human node offers approve, edit-in-place and send-back, except
    where the approved plan narrows it. Decision 5 narrows ``final_review``
    to approve or edit-in-place: a correction there is kept as a pair, and
    the routing rule for sending a finished lesson back is still open (#48).
    The engine's run-ending REJECT is deliberately not offered anywhere --
    throwing a lesson away is not a review verdict.
    """
    return NARROWED_VERDICTS.get(entry.step_id, DEFAULT_VERDICTS)


def human_node_ids(pipeline: Pipeline) -> tuple[str, ...]:
    """Every entry a person can be sitting at: the checkpoints and the eval gates.

    An eval gate is a judge until its retries are spent; then it becomes the
    node where a person settles what the judge could not, and the reviewer
    there needs the same page as at any other human node.
    """
    return tuple(e.step_id for e in pipeline.steps if e.is_checkpoint or e.is_quality_check)


def seats_at(
    pipeline: Pipeline,
    entry: PipelineStep,
    judged: str | None,
    *,
    whole_scope: bool = False,
    registry: StepRegistry | None = None,
) -> tuple[Seat, ...]:
    """Who may decide here.

    A checkpoint names its reviewers. An eval gate names none -- the registry
    refuses ``reviewers`` on anything but a human node -- so the seats are the
    ones at the checkpoint that reviews the same stage's work: the person who
    reviews the work is the person who settles what the judge could not.

    A whole-scope gate reviews no one stage, so that rule has nothing to point
    at. The seats are instead every human node standing between the last agent
    and the gate -- the people who signed this lesson off. A gate that says an
    approved lesson may not go out is answerable to the people who approved it.
    """
    if entry.is_checkpoint:
        return tuple(Seat.from_entry(name) for name in entry.reviewers)
    if whole_scope:
        seats: list[Seat] = []
        queue: deque[str] = deque(pipeline.predecessors_of(entry.step_id))
        visited: set[str] = set()
        while queue:
            prev_id = queue.popleft()
            if prev_id in visited:
                continue
            visited.add(prev_id)
            previous = pipeline.entry(prev_id)
            if previous.is_stage:
                continue
            for name in previous.reviewers:
                seat = Seat.from_entry(name)
                if seat not in seats:
                    seats.append(seat)
            queue.extend(pipeline.predecessors_of(prev_id))
        return tuple(seats)
    downstream: str | None = None
    if judged and registry is not None:
        for step_def in registry.steps:
            if step_def.step_id == judged and step_def.review_node in pipeline.checkpoint_ids:
                downstream = step_def.review_node
                break
    if downstream is None and judged:
        downstream = pipeline.checkpoint_after(judged)
    if downstream is None:
        return ()
    return tuple(Seat.from_entry(name) for name in pipeline.entry(downstream).reviewers)


def _overlay_accumulated(
    items: Iterable[ReviewBlock],
    blocks: Mapping[str, tuple[str, SentinelBlock]],
) -> tuple[ReviewBlock, ...]:
    return tuple(
        ReviewBlock(
            name=block.name,
            type=block.type,
            payload=blocks[block.name][1].payload if block.name in blocks else block.payload,
            produced_by=block.produced_by,
            edited=block.name in blocks and blocks[block.name][1].payload != block.payload,
        )
        for block in items
    )


def _delivered_before(
    pipeline: Pipeline,
    checkpoint: str,
    blocks: Mapping[str, tuple[str, SentinelBlock]],
    existing_names: set[str],
) -> tuple[ReviewBlock, ...]:
    delivered: list[ReviewBlock] = []
    queue: deque[str] = deque(pipeline.predecessors_of(checkpoint))
    while queue:
        pred_id = queue.popleft()
        pred = pipeline.entry(pred_id)
        if pred.is_stage:
            continue
        if pred.is_external:
            for name in pred.delivers:
                if name in blocks and name not in existing_names:
                    existing_names.add(name)
                    author, block = blocks[name]
                    delivered.append(ReviewBlock.from_block(block, produced_by=author))
        queue.extend(pipeline.predecessors_of(pred_id))
    return tuple(delivered)


def _cosign_state(
    store: RunStore, entry: PipelineStep
) -> tuple[tuple[str, ...], frozenset[str]]:
    if not entry.signoff_order:
        return (), frozenset()
    signed_roles: set[str] = set()
    prior_selected: set[str] = set()
    prior_cp = store.record.checkpoints.get(entry.step_id) or {}
    if prior_cp.get("status") == "halted":
        for item in prior_cp.get("co_signoffs") or ():
            if isinstance(item, Mapping):
                role = str(item.get("role") or "")
                if role:
                    signed_roles.add(role)
                for target in item.get("selections") or {}:
                    prior_selected.add(str(target))

    answered = store.answered_approval_attempts(entry.step_id)
    for file_role, _filename, raw in store.read_pending_role_approvals(entry.step_id):
        role = str(raw.get("role") or file_role)
        if role not in entry.signoff_order or raw.get("decision") != APPROVE:
            continue
        attempt = raw.get("answers_attempt")
        if attempt is not None and int(attempt) in answered:
            continue
        signed_roles.add(role)
        for target in raw.get("selections") or {}:
            prior_selected.add(str(target))

    idx = 0
    while idx < len(entry.signoff_order) and entry.signoff_order[idx] in signed_roles:
        idx += 1
    return entry.signoff_order[idx:], frozenset(prior_selected)


def build_packet(store: RunStore, registry: StepRegistry, checkpoint: str) -> ReviewPacket:
    """Assemble what the reviewer at ``checkpoint`` is shown. Reads only."""
    pipeline = pipeline_of(store)
    if checkpoint not in human_node_ids(pipeline):
        raise ReviewError(
            f"{checkpoint!r} is not a human node of this run: {list(human_node_ids(pipeline))}"
        )
    entry = pipeline.entry(checkpoint)
    reviewed = registry.reviewed_step(pipeline, entry)
    if (
        reviewed
        and (rev_state := store.record.stages.get(reviewed)) is not None
        and rev_state.status == STATUS_SKIPPED
    ):
        reviewed = next(
            (
                sid
                for sid in reversed(pipeline.stages_before(checkpoint))
                if (st := store.record.stages.get(sid)) is None or st.status != STATUS_SKIPPED
            ),
            None,
        )
    blocks = _accumulated(store, pipeline, checkpoint)

    trajectory = _last(store.read_trajectories(reviewed), KIND_STAGE) if reviewed else None
    if trajectory is not None:
        outputs = tuple(
            ReviewBlock.from_block(block, produced_by=reviewed)
            for block in blocks_from_dict(trajectory.outputs).values()
        )
        inputs = tuple(
            ReviewBlock.from_block(block, produced_by=blocks[name][0] if name in blocks else None)
            for name, block in blocks_from_dict(trajectory.inputs).items()
        )
    else:
        outputs, inputs = (), ()

    # An edit made at an earlier node is the block the reviewer here must see.
    outputs = _overlay_accumulated(outputs, blocks)
    inputs = _overlay_accumulated(inputs, blocks)
    outputs = outputs + _delivered_before(
        pipeline, checkpoint, blocks, {block.name for block in outputs}
    )

    gate_entry = (
        entry
        if entry.is_quality_check
        else _quality_check_before(pipeline, registry, checkpoint, reviewed)
    )
    report = _gate_report(store, registry, gate_entry) if gate_entry else None
    whole = bool(report and report.whole_scope and entry.is_quality_check)
    lesson = dict(store.record.job.get("lesson") or {})
    awaiting_roles, satisfied_selections = _cosign_state(store, entry)
    return ReviewPacket(
        run_id=store.record.run_id,
        run_dir=str(store.path),
        lane=str(store.record.job.get("pipeline") or registry.default_pipeline),
        checkpoint=checkpoint,
        label=entry.label or checkpoint.replace("_", " ").upper(),
        lesson=lesson,
        reviewed_step_id=reviewed,
        skill_dir=trajectory.skill_dir if trajectory else None,
        skill_version=trajectory.skill_version if trajectory else None,
        attempt=store.next_trajectory_attempt(checkpoint, KIND_CHECKPOINT),
        verdicts=verdicts_at(entry),
        seats=seats_at(pipeline, entry, reviewed, whole_scope=whole, registry=registry),
        inputs=inputs,
        outputs=outputs,
        banks=_banks(entry, blocks),
        gate=report,
        sign_offs=_sign_offs(store, pipeline, checkpoint) if whole else (),
        defect_categories=dict(registry.defect_owners),
        history=_history(store, checkpoint),
        spec_docs=tuple(dict(doc) for doc in (trajectory.spec_docs if trajectory else ())),
        editable_blocks=tuple(entry.editable_blocks) if entry.editable_blocks else None,
        signoff_order=tuple(entry.signoff_order),
        awaiting_roles=awaiting_roles,
        allows_reopen_script=entry.allows_reopen_script,
        satisfied_selections=satisfied_selections,
    )


__all__ = [
    "APPROVE_VERDICT",
    "DEFAULT_VERDICTS",
    "EDIT_VERDICT",
    "NARROWED_VERDICTS",
    "ROLES",
    "SEND_BACK_VERDICT",
    "Evidence",
    "GateReport",
    "OptionBank",
    "PriorVisit",
    "ReviewBlock",
    "ReviewPacket",
    "Reviewer",
    "Seat",
    "SignOff",
    "build_packet",
    "human_node_ids",
    "pipeline_of",
    "seats_at",
    "verdicts_at",
]
