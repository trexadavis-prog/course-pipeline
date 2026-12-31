"""The trajectory: what one step attempt saw, did, and was told (PR 2a).

Every step attempt -- a stage run, a human checkpoint, an eval-gate judgment,
the delivery -- leaves exactly one ``Trajectory`` record in the run directory,
under ``trajectories/<step_id>.jsonl``. It carries the full inputs the step
read, the output it produced, every verdict with its reasons, the human's
decision and any before/after edit, and the versions of the instructions it
ran under. It is written by the orchestrator, never by the step itself.

The rule the engine enforces: **a step attempt with no trajectory is a failed
step**, and a run whose passed steps lack trajectories cannot complete. The
check reads the file back from disk -- "we meant to write it" does not count.

``skill_version`` is stamped by the orchestrator: ``git:<sha12>`` of the skill
folder's files as the pinned source delivered them. On a checkpoint or eval-gate
record it is the version of the stage being reviewed or judged. The spec SHAs
pin what the step actually read; the version names the static skill text used.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from .sentinels import SentinelBlock

TRAJECTORY_VERSION = 1

KIND_STAGE = "stage"
KIND_CHECKPOINT = "checkpoint"
KIND_QUALITY_CHECK = "quality_check"
KIND_EMIT = "emit"
#: Work handed to people outside the engine -- the studio filming from Stage
#: 2's production package. No model call, no output blocks: the record says
#: what was handed over and to whom.
KIND_EXTERNAL = "external"
KINDS = (KIND_STAGE, KIND_CHECKPOINT, KIND_QUALITY_CHECK, KIND_EMIT, KIND_EXTERNAL)


def _blocks(blocks: Mapping[str, SentinelBlock] | None) -> dict[str, dict[str, Any]]:
    return {name: block.to_dict() for name, block in sorted((blocks or {}).items())}


@dataclass(frozen=True)
class EditDiff:
    """One block a person changed in place: both sides, always."""

    block: str
    before: str
    after: str

    def to_dict(self) -> dict[str, Any]:
        return {"block": self.block, "before": self.before, "after": self.after}


@dataclass(frozen=True)
class Trajectory:
    run_id: str
    step_id: str
    kind: str
    attempt: int
    at: str
    status: str
    #: Which stage and skill ran (None for human nodes, gates and delivery).
    stage_id: int | None = None
    skill_id: str | None = None
    skill_dir: str | None = None
    #: Filled by PR 2b from the skill store. The slot exists from day one.
    skill_version: str | None = None
    #: Every spec file the step read, with its SHA: ``[{"path", "sha256"}]``.
    spec_docs: tuple[Mapping[str, Any], ...] = field(default_factory=tuple)
    #: Full input blocks, by name -- not names, the blocks.
    inputs: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    #: Full output blocks, by name.
    outputs: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    #: Gate rounds, eval findings, checkpoint verdicts -- with their reasons.
    verdicts: tuple[Mapping[str, Any], ...] = field(default_factory=tuple)
    #: The human decision at a checkpoint (``ApprovalDecision.to_dict()``), if any.
    human: Mapping[str, Any] | None = None
    #: Who decided, when there was a person.
    reviewer: str | None = None
    #: Before/after for every block the person edited in place.
    edits: tuple[EditDiff, ...] = field(default_factory=tuple)
    #: Who answered a model call (provider, mocked, usage) or judged a gate.
    provider: Mapping[str, Any] = field(default_factory=dict)
    #: Anything else the step was told or produced that a reader needs:
    #: eval feedback quoted to the agent, the delivery manifest, the reason a
    #: gate stopped for a person.
    notes: Mapping[str, Any] = field(default_factory=dict)
    version: int = TRAJECTORY_VERSION

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"unknown trajectory kind {self.kind!r}; known: {', '.join(KINDS)}")
        if self.attempt < 1:
            raise ValueError(f"trajectory attempt must be >= 1, got {self.attempt}")

    # ---- constructors per step kind -------------------------------------
    @classmethod
    def for_stage(
        cls,
        *,
        run_id: str,
        step_id: str,
        attempt: int,
        at: str,
        passed: bool,
        stage_id: int | None,
        skill_id: str | None,
        skill_dir: str | None,
        spec_docs: Iterable[Mapping[str, Any]],
        inputs: Mapping[str, SentinelBlock],
        outputs: Mapping[str, SentinelBlock],
        gate_rounds: Iterable[Mapping[str, Any]],
        provider: Mapping[str, Any],
        skill_version: str | None = None,
        notes: Mapping[str, Any] | None = None,
    ) -> Trajectory:
        return cls(
            run_id=run_id,
            step_id=step_id,
            kind=KIND_STAGE,
            attempt=attempt,
            at=at,
            status="passed" if passed else "failed",
            stage_id=stage_id,
            skill_id=skill_id,
            skill_dir=skill_dir,
            skill_version=skill_version,
            spec_docs=tuple(dict(d) for d in spec_docs),
            inputs=_blocks(inputs),
            outputs=_blocks(outputs),
            verdicts=tuple(dict(r) for r in gate_rounds),
            provider=dict(provider),
            notes=dict(notes or {}),
        )

    @classmethod
    def for_checkpoint(
        cls,
        *,
        run_id: str,
        step_id: str,
        attempt: int,
        at: str,
        status: str,
        reviewed: Mapping[str, SentinelBlock],
        verdict: Mapping[str, Any],
        decision: Mapping[str, Any] | None,
        selected: Mapping[str, SentinelBlock],
        edited: Mapping[str, SentinelBlock],
        skill_dir: str | None = None,
        skill_version: str | None = None,
        notes: Mapping[str, Any] | None = None,
    ) -> Trajectory:
        edits = tuple(
            EditDiff(
                block=name,
                before=reviewed[name].payload if name in reviewed else "",
                after=block.payload,
            )
            for name, block in sorted(edited.items())
        )
        return cls(
            run_id=run_id,
            step_id=step_id,
            kind=KIND_CHECKPOINT,
            attempt=attempt,
            at=at,
            status=status,
            skill_dir=skill_dir,
            skill_version=skill_version,
            inputs=_blocks(reviewed),
            outputs=_blocks({**selected, **edited}),
            verdicts=(dict(verdict),),
            human=dict(decision) if decision else None,
            reviewer=str(decision["actor"]) if decision and decision.get("actor") else None,
            edits=edits,
            notes=dict(notes or {}),
        )

    @classmethod
    def for_quality_check(
        cls,
        *,
        run_id: str,
        step_id: str,
        attempt: int,
        at: str,
        passed: bool,
        judged: Mapping[str, SentinelBlock],
        findings: Iterable[Mapping[str, Any]],
        definition: Mapping[str, Any],
        judge: Mapping[str, Any],
        skill_dir: str | None = None,
        skill_version: str | None = None,
        notes: Mapping[str, Any] | None = None,
    ) -> Trajectory:
        return cls(
            run_id=run_id,
            step_id=step_id,
            kind=KIND_QUALITY_CHECK,
            attempt=attempt,
            at=at,
            status="passed" if passed else "failed",
            skill_dir=skill_dir,
            skill_version=skill_version,
            inputs=_blocks(judged),
            verdicts=tuple(dict(f) for f in findings),
            provider=dict(judge),
            notes={"definition": dict(definition), **(notes or {})},
        )

    @classmethod
    def for_external(
        cls,
        *,
        run_id: str,
        step_id: str,
        attempt: int,
        at: str,
        handed_off: Mapping[str, SentinelBlock],
        delivered: Mapping[str, SentinelBlock] | None = None,
        notes: Mapping[str, Any] | None = None,
    ) -> Trajectory:
        """One hand-off to work the engine does not do, and what came back.

        The handed-off blocks are inputs: the engine gave them away and
        produced nothing itself. ``delivered`` is what people handed back --
        the studio's video links -- and those are outputs of the step even
        though no model wrote them, because they are what the rest of the run
        reads from here.

        ``status`` says which of the two happened. ``handed_off`` means the
        run reached the point where people take over; ``delivered`` means
        their work came back in. Neither is ``passed``: nothing was judged.
        """
        return cls(
            run_id=run_id,
            step_id=step_id,
            kind=KIND_EXTERNAL,
            attempt=attempt,
            at=at,
            status="delivered" if delivered else "handed_off",
            inputs=_blocks(handed_off),
            outputs=_blocks(delivered or {}),
            notes=dict(notes or {}),
        )

    @classmethod
    def for_emit(
        cls,
        *,
        run_id: str,
        step_id: str,
        attempt: int,
        at: str,
        status: str,
        delivered: Mapping[str, SentinelBlock],
        result: Mapping[str, Any],
    ) -> Trajectory:
        return cls(
            run_id=run_id,
            step_id=step_id,
            kind=KIND_EMIT,
            attempt=attempt,
            at=at,
            status=status,
            inputs=_blocks(delivered),
            notes={"emit": dict(result)},
        )

    # ---- serialisation -----------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "run_id": self.run_id,
            "step_id": self.step_id,
            "kind": self.kind,
            "attempt": self.attempt,
            "at": self.at,
            "status": self.status,
            "stage_id": self.stage_id,
            "skill_id": self.skill_id,
            "skill_dir": self.skill_dir,
            "skill_version": self.skill_version,
            "spec_docs": [dict(d) for d in self.spec_docs],
            "inputs": {k: dict(v) for k, v in self.inputs.items()},
            "outputs": {k: dict(v) for k, v in self.outputs.items()},
            "verdicts": [dict(v) for v in self.verdicts],
            "human": dict(self.human) if self.human else None,
            "reviewer": self.reviewer,
            "edits": [e.to_dict() for e in self.edits],
            "provider": dict(self.provider),
            "notes": dict(self.notes),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Trajectory:
        return cls(
            run_id=str(data["run_id"]),
            step_id=str(data["step_id"]),
            kind=str(data["kind"]),
            attempt=int(data["attempt"]),
            at=str(data["at"]),
            status=str(data["status"]),
            stage_id=data.get("stage_id"),
            skill_id=data.get("skill_id"),
            skill_dir=data.get("skill_dir"),
            skill_version=data.get("skill_version"),
            spec_docs=tuple(dict(d) for d in data.get("spec_docs") or ()),
            inputs={k: dict(v) for k, v in (data.get("inputs") or {}).items()},
            outputs={k: dict(v) for k, v in (data.get("outputs") or {}).items()},
            verdicts=tuple(dict(v) for v in data.get("verdicts") or ()),
            human=dict(data["human"]) if data.get("human") else None,
            reviewer=data.get("reviewer"),
            edits=tuple(EditDiff(**e) for e in data.get("edits") or ()),
            provider=dict(data.get("provider") or {}),
            notes=dict(data.get("notes") or {}),
            version=int(data.get("version") or TRAJECTORY_VERSION),
        )

    def index_entry(self) -> dict[str, Any]:
        """The small row ``run.json`` keeps per trajectory."""
        return {
            "step_id": self.step_id,
            "kind": self.kind,
            "attempt": self.attempt,
            "status": self.status,
            "at": self.at,
            "path": f"trajectories/{self.step_id}.jsonl",
        }
