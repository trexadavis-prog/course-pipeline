"""Step Registry: the only place that knows how one step differs from its neighbours.

Key is ``(stage_id, skill_id, phase, lesson_type)``. The engine carries the
first two as one derived string, the **step id** ``stage-{stage_id}-skill-
{skill_id}`` (``stage-1-skill-1.2``), so every run directory, ledger row,
block id and pipeline entry names the same thing the master "Step N" pages
name: the stage and the skill, by number.

The numbers ARE the key (Visual Spec, "Retired 17 Sep 2026" mapping table).
There is no display-only step number any more, and no free-text stage slug:
a row that is not a stage's skill (today only ``emit``) declares a bare
``step_id`` and is "engine-native" -- it has no stage, no skill folder under
``skills/stage-N/`` and no reviewer, because it does no authoring.

Ordering never comes from the numbers either. It comes from the pipeline
sequence, which is data-driven like everything else here.

Valid phases and lesson_types are whatever the registry contents declare. The
runner never hard-codes an enum.
"""

from __future__ import annotations

import heapq
import json
import re
from collections import deque
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import RegistryError
from .quality_checks import SCOPE_UNIT, QualityCheckDefinition, load_quality_check_definitions
from .sentinels import SentinelContract
from .sentinels import SentinelSpec as SentinelSpec

WILDCARD = "*"

#: Canonical 2027-28 workflow roles.
VALID_ROLES = frozenset({"ID", "SME", "Editor", "Video Editor", "LMS"})

STEP_KEYS = {
    # ---- identity: the numbers are the key ------------------------------
    #   `stage_id`  -- which stage (0-5) owns the skill.
    #   `skill_id`  -- the skill number, a string ("1", "1.2", "3.1"); its
    #                  leading number must be the stage's.
    #   `step_id`   -- derived from the two above. May be written out only if
    #                  it agrees with them; an engine-native row (no stage,
    #                  e.g. `emit`) declares it alone.
    "stage_id",
    "skill_id",
    "step_id",
    #: Human-facing name. Metadata only -- never a key, never an ordering.
    "label",
    #: Which model provider the skill runs on. Data only for now; the router
    #: still decides per call (see model_router.py). Recorded here so the
    #: registry row says what the master page says.
    "model",
    #: Whether a quality check judges this stage's output before its human node.
    #: Rows sharing a stage must agree (validate() checks). The check itself
    #: is a pipeline entry of kind `quality_check`, not part of the row.
    "quality_check",
    #: The checkpoint (human review node) that receives this step's output.
    #: Required on every agent row: an ID node is a person, never a model
    #: call, and every agent's work reaches one before the next agent runs.
    "review_node",
    "phase",
    "lesson_type",
    "spec_docs",
    # The skill folder this step's stage runs with (e.g. "skills/stage-1/skill-1").
    # When set, the spec chain resolves from the folder (SKILL.md, spec/*,
    # phase and lesson-type overrides) instead of `spec_docs`.
    "skill",
    "input_contract",
    "output_contract",
    "gates",
    # `gate_set` is the name the visual spec's registry-row table uses for the
    # same field. Both are accepted so the code and the spec can share
    # vocabulary without a rename breaking every existing row; declaring both
    # on one row is an error rather than a silent precedence rule.
    "gate_set",
    "fan_in",
    "model_params",
    # Added for the gate suite. Both come from the spec's registry-row table:
    #   `retry_cap`    -- "Repair attempts before escalation."
    #   `deliverables` -- "List. Each carries its own scope, output contract,
    #                      and gate set."
    "retry_cap",
    "deliverables",
}

#: Keys the 17 Sep 2026 rebuild retired, and what replaced each. A row still
#: written the old way is refused with the replacement named, so the fix is
#: obvious to someone who has never read this module.
RETIRED_STEP_KEYS = {
    "agent_id": "stage_id",
    "eval_gate": "quality_check",
    "stage_slug": "`stage_id` + `skill_id` (or a bare `step_id` for an engine-native row such as emit)",
    "display": "`label`; the number is the key now, so there is no display-only number",
    "step_number": "`stage_id` and `skill_id`",
    "slug": "`step_id`",
}

#: The cap the failure ladder uses when a row declares none.
DEFAULT_RETRY_CAP = 2

STAGE_KIND = "stage"
CHECKPOINT_KIND = "checkpoint"
#: A checker between a stage's output and the next stage. Its definition lives
#: under ``registry/quality_checks/<step_id>.yaml`` (see lesson_engine.quality_checks);
#: the engine judges, retries the judged stage with the findings, then stops
#: for a person.
QUALITY_CHECK_KIND = "quality_check"
#: Work that happens outside the engine: the studio films the lesson from
#: Stage 2's handoff. The engine records what was handed off and makes no
#: model call; the human node after it is what holds the run.
EXTERNAL_KIND = "external"
PIPELINE_KINDS = (STAGE_KIND, CHECKPOINT_KIND, QUALITY_CHECK_KIND, EXTERNAL_KIND)
#: Pipeline entry kinds the engine can execute today. An external step is
#: runnable both ways: the engine records the hand-off, and the intake seam
#: (`lesson_engine.intake`) brings back exactly the blocks `delivers` names.
WIRED_KINDS = (STAGE_KIND, CHECKPOINT_KIND, QUALITY_CHECK_KIND, EXTERNAL_KIND)
#: The pipeline a registry runs when the job does not name one.
DEFAULT_PIPELINE = "lesson"

PIPELINE_ENTRY_KEYS = {
    "kind",
    "step_id",
    "stage_id",
    "skill_id",
    "label",
    "selects",
    #: Checkpoint-only: who sits at this human node ("ID", "SME", ...).
    "reviewers",
    #: External-only: what the outside step hands back into the run.
    "delivers",
    #: Explicit DAG predecessor step IDs; empty defaults to immediately preceding step.
    "depends_on",
    #: Phase filter (e.g. ["2", "3"]); empty means all phases.
    "phases",
    #: Checkpoint-only: ordered co-sign role sequence (e.g. ["ID", "SME"]).
    "signoff_order",
    #: Checkpoint-only: whether approval may carry reopen_script=True.
    "allows_reopen_script",
    #: Checkpoint-only: block names an in-place edit is restricted to (empty = unrestricted).
    "editable_blocks",
}

_SKILL_ID = re.compile(r"^\d+(\.\d+)*$")
_STAGE_STEP_ID = re.compile(r"^stage-(\d+)-skill-(\d+(\.\d+)*)$")


def step_id_for(stage_id: int, skill_id: str) -> str:
    """The one spelling of a stage step's identity: ``stage-1-skill-1.2``."""
    return f"stage-{stage_id}-skill-{skill_id}"


def _load_data_file(path: Path) -> Any:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        return json.loads(text)
    import yaml

    return yaml.safe_load(text)


def _refuse_retired_keys(data: Mapping[str, Any], what: str) -> None:
    retired = [key for key in RETIRED_STEP_KEYS if key in data]
    if retired:
        hints = "; ".join(f"`{key}` -> {RETIRED_STEP_KEYS[key]}" for key in retired)
        raise RegistryError(
            f"{what} uses keys retired on 17 Sep 2026: {retired}. Rewrite them: {hints}"
        )


def _resolve_identity(data: Mapping[str, Any], what: str) -> tuple[str, int | None, str | None]:
    """Turn ``stage_id``/``skill_id``/``step_id`` into one ``(step_id, stage_id, skill_id)``.

    Shared by registry rows and pipeline stage entries so both spell the same
    identity the same way. Rules, in the order they fail:

    * ``stage_id`` and ``skill_id`` come as a pair, or not at all.
    * ``stage_id`` is a whole number, zero or more. ``skill_id`` is a dotted
      number written as a string (``"1.2"``) whose first number is the stage's.
    * an explicit ``step_id`` next to the pair must equal the derived one.
    * with no pair, ``step_id`` is required. A ``step_id`` already spelled
      ``stage-N-skill-X`` is the numbers written the engine's way, so the pair
      is read back out of it (and still checked); any other bare ``step_id``
      is an engine-native row with no stage.
    """
    has_stage = "stage_id" in data and data["stage_id"] is not None
    has_skill = "skill_id" in data and data["skill_id"] is not None
    explicit = data.get("step_id")
    if has_stage != has_skill:
        raise RegistryError(
            f"{what} declares only one of `stage_id`/`skill_id`; declare both, "
            f"or neither plus a bare `step_id`: {dict(data)!r}"
        )
    if not has_stage:
        if not explicit:
            raise RegistryError(
                f"{what} has no identity: give it `stage_id` + `skill_id`, or a bare "
                f"`step_id` for an engine-native row: {dict(data)!r}"
            )
        step_id = str(explicit)
        spelled = _STAGE_STEP_ID.match(step_id)
        if spelled is None:
            return step_id, None, None
        # `stage-1-skill-1.2` IS the numbers, spelled the engine's way; read
        # them back out so a pipeline entry or a test can name a step by its
        # id without repeating the pair. The pair is still checked below.
        data = {**data, "stage_id": int(spelled.group(1)), "skill_id": spelled.group(2)}

    raw_stage = data["stage_id"]
    if isinstance(raw_stage, bool) or not isinstance(raw_stage, int) or raw_stage < 0:
        raise RegistryError(
            f"{what}: `stage_id` must be a whole number (0, 1, 2 ...), got {raw_stage!r}"
        )
    raw_skill = data["skill_id"]
    if isinstance(raw_skill, bool | float):
        raise RegistryError(
            f'{what}: `skill_id` must be written as a string such as "1.2", got '
            f"{raw_skill!r}; a bare decimal loses trailing zeros (1.10 becomes 1.1)"
        )
    skill_id = str(raw_skill)
    if not _SKILL_ID.match(skill_id):
        raise RegistryError(
            f'{what}: `skill_id` must be a dotted number such as "1" or "1.2", got {skill_id!r}'
        )
    major = int(skill_id.split(".", 1)[0])
    if major != raw_stage:
        raise RegistryError(
            f"{what}: skill {skill_id!r} belongs to stage {major}, not stage {raw_stage}; "
            "a skill's leading number is its stage's number"
        )
    step_id = step_id_for(raw_stage, skill_id)
    if explicit and str(explicit) != step_id:
        raise RegistryError(
            f"{what}: `step_id` {explicit!r} disagrees with stage_id={raw_stage} "
            f"skill_id={skill_id!r}, which spell {step_id!r}; drop `step_id` or fix it"
        )
    return step_id, raw_stage, skill_id


def step_identity(data: Mapping[str, Any], what: str) -> tuple[str, int | None, str | None]:
    """Public spelling of :func:`_resolve_identity` for tooling outside the engine.

    ``migration.build_specs`` keys its plan entries on the same identity the
    registry does, so a plan row and a registry row can never disagree about
    what ``stage_id: 1, skill_id: "1.2"`` is called. Retired keys are refused
    with the same rename hints the registry gives.
    """
    _refuse_retired_keys(data, what)
    return _resolve_identity(data, what)


def skill_folder_for(step_id: str, stage_id: int | None, skill_id: str | None) -> str:
    """Where a step's skill folder is expected to live under the spec root.

    Stage skills nest by stage: ``skills/stage-1/skill-1.2``. An engine-native
    step (``emit``) keeps a flat folder, ``skills/emit``. The registry row's
    ``skill`` field is still what the resolver USES; this is the shape the
    build checks that field against, so a typo cannot route a row to a folder
    nobody builds.
    """
    if stage_id is None or skill_id is None:
        return f"skills/{step_id}"
    return f"skills/stage-{stage_id}/skill-{skill_id}"


def _optional_text(data: Mapping[str, Any], key: str, what: str) -> str | None:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise RegistryError(f"{what}: `{key}` must be a non-empty string, got {value!r}")
    return value


@dataclass(frozen=True)
class Deliverable:
    """One artifact a step produces, with its OWN scope and gate set.

        "Scope belongs to the deliverable, not the stage. Several stages emit
         artifacts at two or three different scopes simultaneously. A
         stage-level scope field would be wrong for a third of the pipeline."

    Agent 4 will one day emit a lesson quiz at lesson scope and a unit test at
    unit scope; a single step-level ``scope`` would have to be wrong for one
    of them.
    """

    name: str
    scope: str
    output_contract: SentinelContract = field(default_factory=SentinelContract)
    gate_set: tuple[str, ...] = field(default_factory=tuple)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Deliverable:
        if not isinstance(data, Mapping):
            raise RegistryError("each deliverable must be a mapping")
        unknown = sorted(set(data) - {"name", "scope", "output_contract", "gate_set"})
        if unknown:
            raise RegistryError(f"unknown deliverable keys: {unknown}")
        for required in ("name", "scope"):
            if not data.get(required):
                raise RegistryError(
                    f"deliverable is missing required key `{required}`: {dict(data)!r}"
                )
        return cls(
            name=str(data["name"]),
            scope=str(data["scope"]),
            output_contract=SentinelContract.from_list(data.get("output_contract")),
            gate_set=tuple(str(g) for g in (data.get("gate_set") or ())),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "scope": self.scope,
            "output_contract": [s.name for s in self.output_contract],
            "gate_set": list(self.gate_set),
        }


@dataclass(frozen=True)
class StepDefinition:
    """Everything the generic runner needs in order to execute one step."""

    #: ``stage-{stage_id}-skill-{skill_id}``, or a bare name for an
    #: engine-native step such as ``emit``.
    step_id: str
    phase: str
    lesson_type: str
    stage_id: int | None = None
    skill_id: str | None = None
    #: Human-facing name only. Never a key, never an ordering.
    label: str | None = None
    #: Model provider the master page assigns. Data only; see model_router.py.
    model: str | None = None
    #: A quality check judges this stage's output before its human node.
    quality_check: bool = False
    #: The checkpoint that reviews this step's output. Required for agents.
    review_node: str | None = None
    spec_docs: tuple[str, ...] = field(default_factory=tuple)
    #: Skill folder for this step's agent. When set, the spec chain resolves
    #: from the folder and `spec_docs` is ignored (see skillchain.py).
    skill: str | None = None
    input_contract: SentinelContract = field(default_factory=SentinelContract)
    output_contract: SentinelContract = field(default_factory=SentinelContract)
    gates: tuple[str, ...] = field(default_factory=tuple)
    #: names of sub-tasks this step runs concurrently; ledger writes still funnel
    #: through the single Writer (see fanin.py)
    fan_in: tuple[str, ...] = field(default_factory=tuple)
    model_params: Mapping[str, Any] = field(default_factory=dict)
    #: Repair attempts the failure ladder may spend before escalating. None
    #: means "use the ladder's default", which is the cap the spec states (2).
    retry_cap: int | None = None
    #: Artifacts this step emits, each with its own scope and gate set.
    deliverables: tuple[Deliverable, ...] = field(default_factory=tuple)

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.step_id, self.phase, self.lesson_type)

    @property
    def is_engine_native(self) -> bool:
        """True for a step no stage owns (``emit``): no skill, no reviewer."""
        return self.stage_id is None

    @property
    def gate_set(self) -> tuple[str, ...]:
        """The spec's name for :attr:`gates`. Same tuple, either spelling."""
        return self.gates

    def gates_for(self, deliverable: str) -> tuple[str, ...]:
        """The gate set for one deliverable, falling back to the step's.

        A deliverable that declares no gate set of its own is governed by the
        step's -- which is the common case, and keeps a row from having to
        repeat itself once per artifact.
        """
        for item in self.deliverables:
            if item.name == deliverable:
                return item.gate_set or self.gates
        raise RegistryError(
            f"step {self.step_id!r} declares no deliverable {deliverable!r}; "
            f"it has {[d.name for d in self.deliverables]}"
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> StepDefinition:
        if not isinstance(data, Mapping):
            raise RegistryError("each step must be a mapping")
        _refuse_retired_keys(data, "step")
        unknown = sorted(set(data) - STEP_KEYS)
        if unknown:
            raise RegistryError(f"unknown step keys: {unknown}")
        step_id, stage_id, skill_id = _resolve_identity(data, "step")
        what = f"step {step_id!r}"
        if data.get("spec_docs") and data.get("skill"):
            raise RegistryError(
                f"{what} declares both `spec_docs` and "
                "`skill`; the skill folder resolves the chain, so declaring "
                "both leaves the effective law to a precedence rule nobody "
                "wrote down. Keep one."
            )
        if "gates" in data and "gate_set" in data:
            raise RegistryError(
                f"{what} declares both `gates` and "
                "`gate_set`; they are two names for one field, so declaring "
                "both leaves the effective gate set to a precedence rule "
                "nobody wrote down. Keep one."
            )
        quality_check = data.get("quality_check", False)
        if not isinstance(quality_check, bool):
            raise RegistryError(
                f"{what}: `quality_check` must be true or false, got {quality_check!r}"
            )
        review_node = _optional_text(data, "review_node", what)
        if stage_id is None and review_node is not None:
            raise RegistryError(
                f"{what} is engine-native (no stage) but names a `review_node`; "
                "only a stage's output goes to a human node"
            )
        retry_cap = data.get("retry_cap")
        if retry_cap is not None:
            try:
                retry_cap = int(retry_cap)
            except (TypeError, ValueError) as exc:
                raise RegistryError(
                    f"{what}: retry_cap must be an integer, got {data.get('retry_cap')!r}"
                ) from exc
            if retry_cap < 0:
                raise RegistryError(f"{what}: retry_cap must not be negative, got {retry_cap}")
        return cls(
            step_id=step_id,
            phase=str(data.get("phase", WILDCARD)),
            lesson_type=str(data.get("lesson_type", WILDCARD)),
            stage_id=stage_id,
            skill_id=skill_id,
            label=_optional_text(data, "label", what),
            model=_optional_text(data, "model", what),
            quality_check=quality_check,
            review_node=review_node,
            spec_docs=tuple(str(d) for d in (data.get("spec_docs") or ())),
            skill=(str(data["skill"]) if data.get("skill") else None),
            input_contract=SentinelContract.from_list(data.get("input_contract")),
            output_contract=SentinelContract.from_list(data.get("output_contract")),
            gates=tuple(str(g) for g in (data.get("gates") or data.get("gate_set") or ())),
            fan_in=tuple(str(t) for t in (data.get("fan_in") or ())),
            model_params=dict(data.get("model_params") or {}),
            retry_cap=retry_cap,
            deliverables=tuple(Deliverable.from_dict(d) for d in (data.get("deliverables") or ())),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_id": self.step_id,
            "stage_id": self.stage_id,
            "skill_id": self.skill_id,
            "label": self.label,
            "model": self.model,
            "quality_check": self.quality_check,
            "review_node": self.review_node,
            "phase": self.phase,
            "lesson_type": self.lesson_type,
            "spec_docs": list(self.spec_docs),
            "skill": self.skill,
            "gates": list(self.gates),
            "fan_in": list(self.fan_in),
            "input_contract": [s.name for s in self.input_contract],
            "output_contract": [s.name for s in self.output_contract],
            "retry_cap": self.retry_cap,
            "deliverables": [d.to_dict() for d in self.deliverables],
        }


@dataclass(frozen=True)
class SelectionRule:
    """A checkpoint's declared pick: which option bank the human chooses from.

    ``source`` names an upstream json sentinel shaped ``{"options": [{"id":
    ...}, ...]}``; ``target`` names the approved block the checkpoint writes
    holding only the kept options. ``minimum``/``maximum`` bound how many may
    be kept (``None`` = unbounded above). The rejected options go to the run's
    register so :mod:`lesson_engine.gates.rejected_leak` can prove they never
    flow downstream.
    """

    source: str
    target: str
    minimum: int = 1
    maximum: int | None = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> SelectionRule:
        if not isinstance(data, Mapping):
            raise RegistryError("each `selects` entry must be a mapping")
        unknown = sorted(set(data) - {"from", "to", "min", "max"})
        if unknown:
            raise RegistryError(f"unknown `selects` keys: {unknown}")
        source, target = data.get("from"), data.get("to")
        if not source or not target:
            raise RegistryError(f"a `selects` entry needs both `from` and `to`: {dict(data)!r}")
        if source == target:
            raise RegistryError(
                f"`selects` entry for {source!r} writes back onto its own source; "
                "the selected block must carry a different name so the full "
                "bank and the kept subset are never confused"
            )
        minimum = int(data.get("min", 1))
        maximum = data.get("max")
        maximum = None if maximum is None else int(maximum)
        if minimum < 0 or (maximum is not None and maximum < minimum):
            raise RegistryError(
                f"`selects` entry for {source!r} has an impossible range min={minimum} max={maximum}"
            )
        return cls(source=str(source), target=str(target), minimum=minimum, maximum=maximum)

    def to_dict(self) -> dict[str, Any]:
        return {"from": self.source, "to": self.target, "min": self.minimum, "max": self.maximum}


@dataclass(frozen=True)
class PipelineStep:
    """One entry in the ordered pipeline.

    Four kinds, two of them runnable today:

    * ``stage``      -- a stage's skill (``stage_id`` + ``skill_id``) or an
                        engine-native step (bare ``step_id``). The engine
                        resolves it to a registry row and runs it.
    * ``checkpoint`` -- a human node: an ID or PM looks and decides. Never a
                        model call. May ``select`` from option banks and
                        names its ``reviewers``.
    * ``quality_check`` -- a checker on a stage's output before the next stage
                           reads it. Defined by ``registry/quality_checks/<step_id>.yaml``;
                           FAIL re-runs the judged stage with the findings, then
                           stops for a person once the retries are spent.
    * ``external``   -- work outside the engine (the studio filming from the
                        production handoff). The engine records the hand-off
                        and spends no model call. ``delivers`` names what the
                        outside work hands back into the run; the intake seam
                        asks for exactly those blocks, and a delivery that is
                        missing one -- or carries one nothing declared -- is an
                        error rather than a half-delivery quietly accepted.
    """

    kind: str
    step_id: str
    stage_id: int | None = None
    skill_id: str | None = None
    label: str | None = None
    #: Checkpoint-only: the option banks the reviewer must choose from here.
    selects: tuple[SelectionRule, ...] = field(default_factory=tuple)
    #: Checkpoint-only: who sits at this node.
    reviewers: tuple[str, ...] = field(default_factory=tuple)
    #: External-only: what comes back into the run from outside.
    delivers: tuple[str, ...] = field(default_factory=tuple)
    #: Explicit upstream step IDs in the DAG; empty means immediately preceding step.
    depends_on: tuple[str, ...] = field(default_factory=tuple)
    #: Phases in which this entry executes; empty means every phase.
    phases: tuple[str, ...] = field(default_factory=tuple)
    #: Checkpoint-only: required co-sign role sequence (subset of reviewers).
    signoff_order: tuple[str, ...] = field(default_factory=tuple)
    #: Checkpoint-only: whether an approving reviewer may reopen the Video Track script.
    allows_reopen_script: bool = False
    #: Checkpoint-only: block names editable in place at this checkpoint (empty = any reviewed block).
    editable_blocks: tuple[str, ...] = field(default_factory=tuple)

    @property
    def is_stage(self) -> bool:
        return self.kind == STAGE_KIND

    @property
    def is_checkpoint(self) -> bool:
        return self.kind == CHECKPOINT_KIND

    @property
    def is_quality_check(self) -> bool:
        return self.kind == QUALITY_CHECK_KIND

    @property
    def is_external(self) -> bool:
        return self.kind == EXTERNAL_KIND

    @property
    def is_wired(self) -> bool:
        """Can the engine execute this entry today?"""
        return self.kind in WIRED_KINDS

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> PipelineStep:
        if not isinstance(data, Mapping):
            raise RegistryError("each pipeline entry must be a mapping")
        _refuse_retired_keys(data, "pipeline entry")
        unknown = sorted(set(data) - PIPELINE_ENTRY_KEYS)
        if unknown:
            raise RegistryError(f"unknown pipeline entry keys: {unknown}")
        kind = str(data.get("kind", STAGE_KIND))
        if kind not in PIPELINE_KINDS:
            raise RegistryError(
                f"pipeline entry kind must be one of {list(PIPELINE_KINDS)}, got {kind!r}"
            )
        if kind == STAGE_KIND:
            step_id, stage_id, skill_id = _resolve_identity(data, "pipeline stage")
        else:
            if data.get("stage_id") is not None or data.get("skill_id") is not None:
                reason = (
                    "a checkpoint is a human node, never a model call"
                    if kind == CHECKPOINT_KIND
                    else f"an {kind.replace('_', ' ')} entry is not a stage"
                )
                raise RegistryError(
                    f"pipeline {kind} {data.get('step_id')!r} declares `stage_id`/`skill_id`; {reason}"
                )
            if not data.get("step_id"):
                raise RegistryError(f"pipeline entry is missing `step_id`: {dict(data)!r}")
            step_id, stage_id, skill_id = str(data["step_id"]), None, None

        selects = tuple(SelectionRule.from_dict(item) for item in (data.get("selects") or ()))
        if selects and kind != CHECKPOINT_KIND:
            raise RegistryError(
                f"pipeline {kind} {step_id!r} declares `selects`; only a checkpoint "
                "may ask a human to choose"
            )
        targets = [rule.target for rule in selects]
        if len(set(targets)) != len(targets):
            raise RegistryError(
                f"checkpoint {step_id!r} writes the same selected block twice: {targets}"
            )

        reviewers = _name_list(data.get("reviewers"), "reviewers", step_id)
        if reviewers and kind != CHECKPOINT_KIND:
            raise RegistryError(
                f"pipeline {kind} {step_id!r} declares `reviewers`; only a checkpoint has a person at it"
            )
        unknown_roles = [r for r in reviewers if r not in VALID_ROLES]
        if unknown_roles:
            raise RegistryError(
                f"checkpoint {step_id!r} names unknown reviewer role(s): {unknown_roles}; "
                f"valid roles: {sorted(VALID_ROLES)}"
            )
        delivers = _name_list(data.get("delivers"), "delivers", step_id)
        if delivers and kind != EXTERNAL_KIND:
            raise RegistryError(
                f"pipeline {kind} {step_id!r} declares `delivers`; only an external "
                "step hands work back into the run"
            )
        depends_on = _name_list(data.get("depends_on"), "depends_on", step_id)
        phases = _name_list(data.get("phases"), "phases", step_id)
        signoff_order = _name_list(data.get("signoff_order"), "signoff_order", step_id)
        if signoff_order and kind != CHECKPOINT_KIND:
            raise RegistryError(
                f"pipeline {kind} {step_id!r} declares `signoff_order`; only a checkpoint may co-sign"
            )
        if not (set(signoff_order) <= set(reviewers)):
            raise RegistryError(
                f"checkpoint {step_id!r} `signoff_order` {list(signoff_order)} must be a subset "
                f"of `reviewers` {list(reviewers)}"
            )
        allows_reopen_script = data.get("allows_reopen_script", False)
        if not isinstance(allows_reopen_script, bool):
            raise RegistryError(
                f"pipeline entry {step_id!r}: `allows_reopen_script` must be a boolean, "
                f"got {allows_reopen_script!r}"
            )
        if allows_reopen_script and kind != CHECKPOINT_KIND:
            raise RegistryError(
                f"pipeline {kind} {step_id!r} declares `allows_reopen_script`; only a checkpoint "
                "may reopen the script"
            )
        editable_blocks = _name_list(data.get("editable_blocks"), "editable_blocks", step_id)
        if editable_blocks and kind != CHECKPOINT_KIND:
            raise RegistryError(
                f"pipeline {kind} {step_id!r} declares `editable_blocks`; only a checkpoint "
                "accepts in-place edits"
            )
        return cls(
            kind=kind,
            step_id=step_id,
            stage_id=stage_id,
            skill_id=skill_id,
            label=data.get("label"),
            selects=selects,
            reviewers=reviewers,
            delivers=delivers,
            depends_on=depends_on,
            phases=phases,
            signoff_order=signoff_order,
            allows_reopen_script=allows_reopen_script,
            editable_blocks=editable_blocks,
        )

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"kind": self.kind, "step_id": self.step_id, "label": self.label}
        if self.stage_id is not None:
            data["stage_id"] = self.stage_id
            data["skill_id"] = self.skill_id
        if self.selects:
            data["selects"] = [rule.to_dict() for rule in self.selects]
        if self.reviewers:
            data["reviewers"] = list(self.reviewers)
        if self.delivers:
            data["delivers"] = list(self.delivers)
        if self.depends_on:
            data["depends_on"] = list(self.depends_on)
        if self.phases:
            data["phases"] = list(self.phases)
        if self.signoff_order:
            data["signoff_order"] = list(self.signoff_order)
        if self.allows_reopen_script:
            data["allows_reopen_script"] = True
        if self.editable_blocks:
            data["editable_blocks"] = list(self.editable_blocks)
        return data


def _name_list(raw: Any, key: str, step_id: str) -> tuple[str, ...]:
    if raw is None:
        return ()
    if isinstance(raw, str) or not isinstance(raw, Iterable):
        raise RegistryError(f"pipeline entry {step_id!r}: `{key}` must be a list of names")
    names = tuple(str(item) for item in raw)
    if any(not name.strip() for name in names):
        raise RegistryError(f"pipeline entry {step_id!r}: `{key}` holds an empty name")
    if len(set(names)) != len(names):
        raise RegistryError(f"pipeline entry {step_id!r}: `{key}` repeats a name: {list(names)}")
    return names


@dataclass(frozen=True)
class Pipeline:
    """The fixed, data-driven step sequence including its human checkpoints."""

    steps: tuple[PipelineStep, ...]
    #: which step, once passed, triggers the Emitter. Data-driven so the engine
    #: core never special-cases a step id.
    emit_stage: str | None = None

    @classmethod
    def from_list(
        cls,
        items: Iterable[Mapping[str, Any]],
        *,
        emit_stage: str | None = None,
    ) -> Pipeline:
        steps = tuple(PipelineStep.from_dict(item) for item in items)
        if not steps:
            raise RegistryError("pipeline sequence is empty")
        ids = [s.step_id for s in steps]
        dupes = sorted({s for s in ids if ids.count(s) > 1})
        if dupes:
            raise RegistryError(f"pipeline sequence repeats entries: {dupes}")
        if emit_stage is not None and emit_stage not in ids:
            raise RegistryError(f"emit_stage {emit_stage!r} is not in the pipeline sequence")
        pipeline = cls(steps=steps, emit_stage=emit_stage)
        pipeline._validate_dag()
        return pipeline

    def _validate_dag(self) -> None:
        known = {s.step_id for s in self.steps}
        for step in self.steps:
            for dep in step.depends_on:
                if dep not in known:
                    raise RegistryError(
                        f"pipeline entry {step.step_id!r} depends_on unknown step {dep!r}"
                    )
        ordered = self._topological_order()
        if len(ordered) != len(self.steps):
            ordered_set = set(ordered)
            cycled = [s.step_id for s in self.steps if s.step_id not in ordered_set]
            raise RegistryError(f"pipeline contains a dependency cycle involving: {cycled}")

    def _topological_order(self) -> tuple[str, ...]:
        index_map = {s.step_id: idx for idx, s in enumerate(self.steps)}
        in_degree: dict[str, int] = {}
        children: dict[str, list[str]] = {s.step_id: [] for s in self.steps}
        for step in self.steps:
            preds = self.predecessors_of(step.step_id)
            in_degree[step.step_id] = len(preds)
            for pred in preds:
                children[pred].append(step.step_id)
        heap: list[tuple[int, str]] = [
            (index_map[s.step_id], s.step_id) for s in self.steps if in_degree[s.step_id] == 0
        ]
        heapq.heapify(heap)
        order: list[str] = []
        while heap:
            _, current = heapq.heappop(heap)
            order.append(current)
            for child in children[current]:
                in_degree[child] -= 1
                if in_degree[child] == 0:
                    heapq.heappush(heap, (index_map[child], child))
        return tuple(order)

    def predecessors_of(self, step_id: str) -> tuple[str, ...]:
        """Direct upstream dependencies of ``step_id`` (defaults to preceding entry when empty)."""
        idx = self.index_of(step_id)
        entry = self.steps[idx]
        if entry.depends_on:
            return entry.depends_on
        return () if idx == 0 else (self.steps[idx - 1].step_id,)

    def ancestors_of(self, step_id: str) -> tuple[str, ...]:
        """All transitive upstream step IDs of ``step_id``, in topological order."""
        self.index_of(step_id)
        seen: set[str] = set()
        queue: deque[str] = deque(self.predecessors_of(step_id))
        while queue:
            curr = queue.popleft()
            if curr in seen:
                continue
            seen.add(curr)
            queue.extend(self.predecessors_of(curr))
        return tuple(sid for sid in self._topological_order() if sid in seen)

    def descendants_of(self, step_id: str) -> tuple[str, ...]:
        """All transitive downstream step IDs of ``step_id``, in topological order."""
        self.index_of(step_id)
        children: dict[str, list[str]] = {s.step_id: [] for s in self.steps}
        for step in self.steps:
            for pred in self.predecessors_of(step.step_id):
                children[pred].append(step.step_id)
        seen: set[str] = set()
        queue: deque[str] = deque(children[step_id])
        while queue:
            curr = queue.popleft()
            if curr in seen:
                continue
            seen.add(curr)
            queue.extend(children[curr])
        return tuple(sid for sid in self._topological_order() if sid in seen)

    def ready_steps(self, statuses: Mapping[str, Any]) -> tuple[PipelineStep, ...]:
        """Unsettled steps whose predecessors are all ``passed`` or ``skipped``, in topological order."""
        settled = {
            step_id
            for step_id, state in statuses.items()
            if (state.status if hasattr(state, "status") else str(state)) in ("passed", "skipped")
        }
        return tuple(
            self.entry(sid)
            for sid in self._topological_order()
            if sid not in settled and all(pred in settled for pred in self.predecessors_of(sid))
        )

    @property
    def step_ids(self) -> tuple[str, ...]:
        """The runnable steps (kind ``stage``), in order."""
        return tuple(s.step_id for s in self.steps if s.is_stage)

    @property
    def checkpoint_ids(self) -> tuple[str, ...]:
        return tuple(s.step_id for s in self.steps if s.is_checkpoint)

    @property
    def stage_ids(self) -> tuple[int, ...]:
        """Every stage this pipeline runs, ascending, each once."""
        return tuple(sorted({s.stage_id for s in self.steps if s.stage_id is not None}))

    def index_of(self, step_id: str) -> int:
        for index, step in enumerate(self.steps):
            if step.step_id == step_id:
                return index
        raise RegistryError(f"{step_id!r} is not part of the pipeline sequence")

    def stages_before(self, step_id: str) -> tuple[str, ...]:
        return tuple(sid for sid in self.ancestors_of(step_id) if self.entry(sid).is_stage)

    def stages_after(self, step_id: str) -> tuple[str, ...]:
        return tuple(sid for sid in self.descendants_of(step_id) if self.entry(sid).is_stage)

    def deliveries_before(self, step_id: str) -> tuple[str, ...]:
        """External steps before ``step_id`` that hand work back into the run.

        Work that came back from outside still has to be approved before a
        stage reads it. The person at the sign-off node after filming is the
        one who says the footage is the footage, and the same rule that stops
        an unreviewed agent block from flowing downstream stops an unreviewed
        delivery. An external step is not a stage -- no model call made it --
        so :meth:`stages_before` does not name it, and this is what the
        approval stamp reaches it through.
        """
        return tuple(
            sid
            for sid in self.ancestors_of(step_id)
            if (entry := self.entry(sid)).is_external and entry.delivers
        )

    def entry(self, step_id: str) -> PipelineStep:
        return self.steps[self.index_of(step_id)]

    def checkpoints_after(self, step_id: str) -> tuple[str, ...]:
        """First human checkpoints reachable along outgoing DAG branches from ``step_id``."""
        self.index_of(step_id)
        children: dict[str, list[str]] = {s.step_id: [] for s in self.steps}
        for step in self.steps:
            for pred in self.predecessors_of(step.step_id):
                children[pred].append(step.step_id)
        found: list[str] = []
        queue: deque[tuple[str, bool]] = deque((cid, False) for cid in children[step_id])
        while queue:
            curr_id, crossed_qc = queue.popleft()
            later = self.entry(curr_id)
            if later.is_checkpoint:
                found.append(curr_id)
            elif later.is_quality_check:
                queue.extend((cid, True) for cid in children[curr_id])
            elif later.is_external:
                queue.extend((cid, crossed_qc) for cid in children[curr_id])
            elif crossed_qc:
                queue.extend((cid, False) for cid in children[curr_id])
        return tuple(dict.fromkeys(found))

    def checkpoint_after(self, step_id: str) -> str | None:
        """The human node that reviews ``step_id``'s output, if one follows it."""
        found = self.checkpoints_after(step_id)
        return found[0] if found else None

    def stage_before(self, step_id: str) -> str | None:
        """The nearest stage before ``step_id``: the step whose output it reads."""
        stages = self.stages_before(step_id)
        return stages[-1] if stages else None

    @property
    def selected_block_names(self) -> tuple[str, ...]:
        """Every block a checkpoint in this pipeline writes from a selection."""
        return tuple(rule.target for step in self.steps for rule in step.selects)

    def to_list(self) -> list[dict[str, Any]]:
        return [step.to_dict() for step in self.steps]


def _load_named_pipelines(data: Any, file: Path) -> tuple[dict[str, Pipeline], dict[str, str]]:
    """``pipelines: {name: {sequence, emit_stage} | {parked: reason}}``.

    A parked pipeline is declared so the steps it will one day run are on
    record, but it is not runnable: it carries a ``parked`` reason and no
    sequence. Declaring both is a contradiction and refused.
    """
    if not isinstance(data, Mapping) or not data:
        raise RegistryError(f"registry file {file}: `pipelines` must be a non-empty mapping")
    runnable: dict[str, Pipeline] = {}
    parked: dict[str, str] = {}
    for name, body in data.items():
        if str(name).startswith("_"):
            continue  # `_comment` and friends are for the human reading the file
        if not isinstance(body, Mapping):
            raise RegistryError(f"pipeline {name!r} must be a mapping")
        reason = body.get("parked")
        if reason:
            if body.get("sequence"):
                raise RegistryError(
                    f"pipeline {name!r} is parked ({reason!r}) but also declares a sequence"
                )
            parked[str(name)] = str(reason)
            continue
        if "sequence" not in body:
            raise RegistryError(f"pipeline {name!r} declares neither `sequence` nor `parked`")
        runnable[str(name)] = Pipeline.from_list(
            list(body["sequence"]), emit_stage=body.get("emit_stage")
        )
    if not runnable:
        raise RegistryError(f"registry file {file}: every pipeline is parked; nothing can run")
    return runnable, parked


class StepRegistry:
    """Maps ``(step_id, phase, lesson_type)`` to a :class:`StepDefinition`."""

    def __init__(
        self,
        steps: Iterable[StepDefinition],
        pipeline: Pipeline,
        *,
        source: str | None = None,
        pipelines: Mapping[str, Pipeline] | None = None,
        default_pipeline: str = DEFAULT_PIPELINE,
        defect_owners: Mapping[str, str] | None = None,
        parked_pipelines: Mapping[str, str] | None = None,
        quality_checks: Mapping[str, QualityCheckDefinition] | None = None,
    ):
        self._steps: dict[tuple[str, str, str], StepDefinition] = {}
        for step in steps:
            if step.key in self._steps:
                raise RegistryError(f"registry declares duplicate key {step.key}")
            self._steps[step.key] = step
        #: The pipeline the engine runs by default -- the lesson pipeline.
        self.pipeline = pipeline
        self.default_pipeline = default_pipeline
        #: Quality check definitions by check id, loaded from ``<registry>/quality_checks``.
        self.quality_checks: dict[str, QualityCheckDefinition] = dict(quality_checks or {})
        #: Every named pipeline, the default included.
        self.pipelines: dict[str, Pipeline] = dict(pipelines or {})
        self.pipelines.setdefault(default_pipeline, pipeline)
        if self.pipelines[default_pipeline] is not pipeline:
            raise RegistryError(
                f"default pipeline {default_pipeline!r} is not the pipeline the registry was built with"
            )
        #: Reviewer-facing defect category -> the step that owns the fix.
        self.defect_owners: dict[str, str] = {
            str(k): str(v) for k, v in (defect_owners or {}).items()
        }
        #: Pipelines declared but deliberately not runnable, with the reason.
        self.parked_pipelines: dict[str, str] = dict(parked_pipelines or {})
        self.source = source

    # ---- construction -------------------------------------------------
    @classmethod
    def load(cls, path: str | Path) -> StepRegistry:
        """Load a registry from a directory (``steps/*.json`` + ``pipeline.json``)."""
        path = Path(path)
        if not path.exists():
            raise RegistryError(f"registry path does not exist: {path}")

        step_dicts: list[Mapping[str, Any]] = []
        pipelines: dict[str, Pipeline] | None = None
        parked: dict[str, str] = {}
        default_name = DEFAULT_PIPELINE
        defect_owners: Mapping[str, Any] = {}

        files = (
            [path]
            if path.is_file()
            else sorted(
                p for p in path.rglob("*") if p.suffix.lower() in (".json", ".yaml", ".yml")
            )
        )
        for file in files:
            data = _load_data_file(file)
            if isinstance(data, list):
                step_dicts.extend(data)
                continue
            if not isinstance(data, Mapping):
                raise RegistryError(f"registry file {file} must contain a mapping or a list")
            if "steps" in data:
                step_dicts.extend(data["steps"])
            if "sequence" in data or "pipelines" in data:
                if pipelines is not None:
                    raise RegistryError("registry declares more than one pipeline `sequence`")
                if "sequence" in data and "pipelines" in data:
                    raise RegistryError(
                        f"registry file {file} declares both a bare `sequence` and named "
                        "`pipelines`; keep one"
                    )
                pipelines = {}
                if "sequence" in data:
                    # Single-pipeline shorthand: the one sequence IS the default.
                    pipelines[DEFAULT_PIPELINE] = Pipeline.from_list(
                        list(data["sequence"]), emit_stage=data.get("emit_stage")
                    )
                else:
                    pipelines, parked = _load_named_pipelines(data["pipelines"], file)
                    default_name = str(data.get("default", DEFAULT_PIPELINE))
                    if default_name not in pipelines:
                        raise RegistryError(
                            f"registry default pipeline {default_name!r} is not one of "
                            f"the runnable pipelines {sorted(pipelines)}"
                        )
                defect_owners = data.get("defect_owners") or {}
                if not isinstance(defect_owners, Mapping):
                    raise RegistryError(
                        "registry `defect_owners` must be a mapping of category -> step id"
                    )
                defect_owners = {
                    k: v for k, v in defect_owners.items() if not str(k).startswith("_")
                }

        if pipelines is None:
            raise RegistryError(f"no pipeline `sequence` found under {path}")
        if not step_dicts:
            raise RegistryError(f"no steps found under {path}")

        registry = cls(
            steps=[StepDefinition.from_dict(d) for d in step_dicts],
            pipeline=pipelines[default_name],
            source=str(path),
            pipelines=pipelines,
            default_pipeline=default_name,
            defect_owners=defect_owners,
            parked_pipelines=parked,
            quality_checks=load_quality_check_definitions(path) if path.is_dir() else {},
        )
        registry.validate()
        return registry

    # ---- introspection ------------------------------------------------
    def __len__(self) -> int:
        return len(self._steps)

    @property
    def steps(self) -> tuple[StepDefinition, ...]:
        return tuple(self._steps.values())

    @property
    def step_ids(self) -> tuple[str, ...]:
        return tuple(sorted({step.step_id for step in self._steps.values()}))

    @property
    def stage_ids(self) -> tuple[int, ...]:
        """Every stage the registry knows, ascending."""
        return tuple(sorted({s.stage_id for s in self._steps.values() if s.stage_id is not None}))

    @property
    def known_phases(self) -> tuple[str, ...]:
        """Data-driven: the phases the registry actually declares."""
        return tuple(sorted({s.phase for s in self._steps.values() if s.phase != WILDCARD}))

    @property
    def known_lesson_types(self) -> tuple[str, ...]:
        return tuple(
            sorted({s.lesson_type for s in self._steps.values() if s.lesson_type != WILDCARD})
        )

    # ---- lookup -------------------------------------------------------
    def lookup(self, step_id: str, phase: str, lesson_type: str) -> StepDefinition:
        """Most specific match wins; wildcards let a registry stay small."""
        for candidate in (
            (step_id, phase, lesson_type),
            (step_id, phase, WILDCARD),
            (step_id, WILDCARD, lesson_type),
            (step_id, WILDCARD, WILDCARD),
        ):
            step = self._steps.get(candidate)
            if step is not None:
                return step
        raise RegistryError(
            f"no step registered for step={step_id!r} phase={phase!r} "
            f"lesson_type={lesson_type!r}; registry knows phases={self.known_phases} "
            f"lesson_types={self.known_lesson_types}"
        )

    def lookup_skill(
        self, stage_id: int, skill_id: str, phase: str, lesson_type: str
    ) -> StepDefinition:
        """:meth:`lookup` by the numbers, which is how the master pages name a step."""
        return self.lookup(step_id_for(stage_id, skill_id), phase, lesson_type)

    def pipeline_named(self, name: str) -> Pipeline:
        """The pipeline a job asked for, by name.

        A parked pipeline (``unit_track``) is refused with the reason recorded
        in ``pipeline.json``; an unknown name lists what exists. Nothing falls
        back to the default silently -- a job that names the wrong lane must
        hear about it before any model call is spent.
        """
        if name in self.parked_pipelines:
            raise RegistryError(f"pipeline {name!r} is parked: {self.parked_pipelines[name]}")
        try:
            return self.pipelines[name]
        except KeyError:
            known = ", ".join(sorted(self.pipelines))
            raise RegistryError(
                f"unknown pipeline {name!r}; the registry defines: {known}"
            ) from None

    def resolve_pipeline(
        self, phase: str, lesson_type: str, *, pipeline: str | None = None
    ) -> list[StepDefinition]:
        """Resolve every pipeline step up front so bad identities fail fast.

        ``pipeline`` names the lane (``lesson``, ``course``); ``None`` means the
        registry default.
        """
        chosen = self.pipeline if pipeline is None else self.pipeline_named(pipeline)
        return [
            self.lookup(entry.step_id, phase, lesson_type)
            for entry in chosen.steps
            if entry.is_stage and self._entry_runs_in_phase(entry, phase)
        ]

    def reviewed_step(self, pipeline: Pipeline, entry: PipelineStep) -> str | None:
        """Whose work is under review at ``entry``.

        Two kinds of human node, two answers. At an ordinary checkpoint it is
        the stage before it. At an eval gate's correction node it is the step
        the *judge* read, which is not always the step before -- a gate may sit
        a delivery or another gate away from what it judges.

        ``None`` when nobody in particular: a whole-scope gate judges the
        finished lesson, so it names no step, and the registry stores that
        absence as an empty ``judges_step_id``. Callers get ``None`` for it,
        never ``""``, because "no step" is not a step whose id happens to be
        blank.
        """
        if entry.is_quality_check:
            definition = self.quality_checks.get(entry.step_id)
            return (definition.judges_step_id or None) if definition else None
        owners = {
            step.review_node: step.step_id
            for step in self._steps.values()
            if step.review_node is not None and step.step_id in pipeline.step_ids
        }
        queue: deque[str] = deque([entry.step_id])
        while queue:
            curr = queue.popleft()
            if curr in owners:
                return owners[curr]
            for pred_id in pipeline.predecessors_of(curr):
                if not pipeline.entry(pred_id).is_stage:
                    queue.append(pred_id)
        return pipeline.stage_before(entry.step_id)

    @staticmethod
    def _entry_runs_in_phase(entry: PipelineStep, phase: str) -> bool:
        effective = "2" if phase == "core" else phase
        return not entry.phases or phase == WILDCARD or effective in entry.phases

    def validate(self) -> None:
        """Every step of every pipeline must resolve for every phase/lesson_type pair.

        Also: a defect category must route to a step some pipeline runs; a
        checkpoint's selection must draw from a block an earlier step in its
        own pipeline actually emits -- otherwise the reviewer would be asked to
        choose from a bank that never exists; every agent row names the human
        node right after it; and rows sharing a stage agree on `quality_check`.
        """
        phases = self.known_phases or (WILDCARD,)
        lesson_types = self.known_lesson_types or (WILDCARD,)
        all_step_ids: set[str] = set()
        for name, pipeline in self.pipelines.items():
            pipeline._validate_dag()
            all_step_ids.update(pipeline.step_ids)
            for step_id in pipeline.step_ids:
                if not any(step.step_id == step_id for step in self._steps.values()):
                    raise RegistryError(
                        f"pipeline {name!r} step {step_id!r} has no registered step definition"
                    )
            for phase in phases:
                for lesson_type in lesson_types:
                    for entry in pipeline.steps:
                        if entry.is_stage and self._entry_runs_in_phase(entry, phase):
                            self.lookup(entry.step_id, phase, lesson_type)
            self._validate_selections(name, pipeline, phases, lesson_types)
            self._validate_deliveries(name, pipeline, phases, lesson_types)
        for category, owner in self.defect_owners.items():
            if owner not in all_step_ids:
                raise RegistryError(
                    f"defect_owners routes {category!r} to {owner!r}, which no pipeline runs"
                )
        self._validate_review_nodes()
        self._validate_quality_check_agreement()
        self._validate_quality_checks()

    def _validate_selections(
        self,
        name: str,
        pipeline: Pipeline,
        phases: tuple[str, ...],
        lesson_types: tuple[str, ...],
    ) -> None:
        for entry in pipeline.steps:
            if not entry.selects:
                continue
            emitted: set[str] = set()
            for step_id in pipeline.stages_before(entry.step_id):
                prior_entry = pipeline.entry(step_id)
                for phase in phases:
                    if not (
                        self._entry_runs_in_phase(entry, phase)
                        and self._entry_runs_in_phase(prior_entry, phase)
                    ):
                        continue
                    for lesson_type in lesson_types:
                        step = self.lookup(step_id, phase, lesson_type)
                        emitted.update(spec.name for spec in step.output_contract)
            for rule in entry.selects:
                if rule.source not in emitted:
                    raise RegistryError(
                        f"pipeline {name!r} checkpoint {entry.step_id!r} selects from "
                        f"{rule.source!r}, which no step before it emits"
                    )

    def _validate_deliveries(
        self,
        name: str,
        pipeline: Pipeline,
        phases: tuple[str, ...],
        lesson_types: tuple[str, ...],
    ) -> None:
        """Work handed back from outside has to be work something reads.

        An external step names what comes back in ``delivers``. If no later
        step's input contract asks for that block, the delivery is content
        entering the run that nothing consumes and no gate looks at -- so the
        loader refuses it here rather than letting it arrive unexamined.
        """
        for entry in pipeline.steps:
            if not entry.delivers:
                continue
            consumed: set[str] = set()
            after = pipeline.stages_after(entry.step_id)
            for step_id in after:
                later_entry = pipeline.entry(step_id)
                for phase in phases:
                    if not (
                        self._entry_runs_in_phase(entry, phase)
                        and self._entry_runs_in_phase(later_entry, phase)
                    ):
                        continue
                    for lesson_type in lesson_types:
                        step = self.lookup(step_id, phase, lesson_type)
                        consumed.update(spec.name for spec in step.input_contract)
            unread = sorted(set(entry.delivers) - consumed)
            if unread:
                raise RegistryError(
                    f"pipeline {name!r} external step {entry.step_id!r} hands back "
                    f"{unread}, which no step after it reads. Work coming into a run that "
                    "nothing consumes is work no gate ever looks at"
                )

    def _validate_review_nodes(self) -> None:
        """An agent's output always reaches a person before the next agent runs.

        Every agent row names its ``review_node``, and in every pipeline that
        runs the step, that node is the first checkpoint after it. An ID node
        is a human review, never a model call -- this is where the code keeps
        that promise.
        """
        all_checkpoints = {cp for p in self.pipelines.values() for cp in p.checkpoint_ids}
        for step in self._steps.values():
            if step.is_engine_native:
                continue
            if step.review_node is None:
                raise RegistryError(
                    f"step {step.step_id!r} is stage {step.stage_id}'s work but names no "
                    "`review_node`; every stage's output goes to a human node"
                )
            ran = False
            for name, pipeline in self.pipelines.items():
                if step.step_id not in pipeline.step_ids:
                    continue
                ran = True
                checkpoints = pipeline.checkpoints_after(step.step_id)
                if step.review_node not in checkpoints:
                    actual = checkpoints[0] if checkpoints else None
                    seen = (
                        f"runs {actual!r} there" if actual else "runs no checkpoint right after it"
                    )
                    raise RegistryError(
                        f"step {step.step_id!r} names review_node {step.review_node!r} but "
                        f"pipeline {name!r} {seen}; the review node must be the first "
                        "checkpoint after the step"
                    )
            if not ran and step.review_node not in all_checkpoints:
                raise RegistryError(
                    f"step {step.step_id!r} names review_node {step.review_node!r}, which "
                    "no pipeline declares"
                )

    def _validate_quality_checks(self) -> None:
        """Every quality check in a pipeline is defined and can reach what it judges.

        A step-scope check judges one stage's output on its way to the next
        stage, so it must name a stage that runs earlier in that pipeline, and
        that stage's row must say `quality_check: true`.

        A whole-scope check names no stage at all, so neither check applies to
        it and :meth:`_validate_whole_scope_gate` takes over.

        A ``unit`` check compares lessons, and a lesson run holds one lesson, so
        it is the one check that may not be a step in a pipeline -- and, being
        the only kind that runs outside one, it is also the only kind allowed
        to sit in the folder unreferenced. Both halves are checked, so a check
        nothing runs is a mistake rather than a silence.
        """
        referenced: set[str] = set()
        for name, pipeline in self.pipelines.items():
            for entry in pipeline.steps:
                if not entry.is_quality_check:
                    continue
                referenced.add(entry.step_id)
                definition = self.quality_checks.get(entry.step_id)
                if definition is None:
                    known = ", ".join(sorted(self.quality_checks)) or "(none)"
                    raise RegistryError(
                        f"pipeline {name!r} entry {entry.step_id!r} is a quality check with no "
                        f"definition under registry/quality_checks/ (defined: {known})"
                    )
                if definition.whole_scope:
                    self._validate_whole_scope_gate(name, pipeline, entry, definition)
                    continue
                if definition.judges_step_id not in pipeline.stages_before(entry.step_id):
                    raise RegistryError(
                        f"quality check {entry.step_id!r} judges {definition.judges_step_id!r}, which "
                        f"does not run before it in pipeline {name!r}"
                    )
                rows = [s for s in self._steps.values() if s.step_id == definition.judges_step_id]
                if not any(row.quality_check for row in rows):
                    raise RegistryError(
                        f"quality check {entry.step_id!r} judges {definition.judges_step_id!r}, whose "
                        "registry row says `quality_check: false`; the row and the pipeline must agree"
                    )
                judgeable = {spec.name for row in rows for spec in row.output_contract}
                judgeable |= self._selected_from(
                    pipeline, definition.judges_step_id, entry.step_id, judgeable
                )
                missing = sorted(set(definition.blocks) - judgeable)
                if missing:
                    raise RegistryError(
                        f"quality check {entry.step_id!r} judges blocks {missing} that "
                        f"{definition.judges_step_id!r} never emits, and that no human node "
                        "between them selects from its output"
                    )
        for gate_id, definition in sorted(self.quality_checks.items()):
            if gate_id in referenced or definition.scope == SCOPE_UNIT:
                continue
            raise RegistryError(
                f"quality check {gate_id!r} is defined under registry/quality_checks/ but no pipeline "
                "runs it. Only a `unit` check runs outside a pipeline; a check at any other "
                "scope that nothing names is a check nobody applies."
            )

    def _validate_whole_scope_gate(
        self,
        name: str,
        pipeline: Pipeline,
        entry: PipelineStep,
        definition: QualityCheckDefinition,
    ) -> None:
        """A check that judges the finished work rather than one stage's output.

        Three things have to hold, and each of them is a way the check could
        otherwise be quietly useless:

        * It runs after every stage. A check over "the whole lesson" placed
          before the last stage judges a lesson that is not finished yet. The
          emit stage is the exception -- emitting is the delivery this check
          stands in front of, not a thing it judges.
        * Every block it names is produced somewhere earlier: emitted by a
          stage, written by a checkpoint's selection, or handed back by an
          external step. A check naming a block nothing writes would judge an
          empty string and pass.
        * Every criterion's `owner` is a category `defect_owners` resolves. An
          owner that resolves to nothing is a finding that reaches no
          reviewer, which is the failure mode this whole check exists to
          prevent.
        """
        if definition.scope == SCOPE_UNIT:
            raise RegistryError(
                f"quality check {entry.step_id!r} judges a unit but sits in pipeline {name!r}, "
                "which runs one lesson. A check that compares lessons to each other cannot be "
                "a step inside one of them; it runs after the unit's last lesson passes."
            )
        unknown = sorted(set(definition.owners) - set(self.defect_owners))
        if unknown:
            known = ", ".join(sorted(self.defect_owners)) or "(none)"
            raise RegistryError(
                f"quality check {entry.step_id!r} routes findings to {unknown}, which "
                f"`defect_owners` does not define (defined: {known}). A finding whose owner "
                "resolves to no step reaches no reviewer."
            )
        ancestors = set(pipeline.ancestors_of(entry.step_id))
        after = [
            step.step_id
            for step in pipeline.steps
            if step.is_stage
            and step.step_id != pipeline.emit_stage
            and step.step_id not in ancestors
        ]
        if after:
            raise RegistryError(
                f"quality check {entry.step_id!r} has scope {definition.scope!r} but "
                f"{after} still run after it in pipeline {name!r}; a check over the finished "
                "work cannot run before the work is finished"
            )
        available: set[str] = set()
        for prior_id in pipeline.ancestors_of(entry.step_id):
            prior = pipeline.entry(prior_id)
            if prior.is_stage:
                rows = [s for s in self._steps.values() if s.step_id == prior.step_id]
                available |= {spec.name for row in rows for spec in row.output_contract}
            available |= {rule.target for rule in prior.selects}
            available |= set(prior.delivers)
        missing = sorted(set(definition.blocks) - available)
        if missing:
            raise RegistryError(
                f"quality check {entry.step_id!r} judges blocks {missing} that nothing before it "
                f"in pipeline {name!r} emits, selects or hands back"
            )

    @staticmethod
    def _selected_from(
        pipeline: Pipeline, step_id: str, gate_id: str, emitted: set[str]
    ) -> set[str]:
        """Blocks a human node between the step and the check keeps from its output."""
        between = set(pipeline.descendants_of(step_id)) & set(pipeline.ancestors_of(gate_id))
        return {
            rule.target
            for entry in pipeline.steps
            if entry.step_id in between
            for rule in entry.selects
            if rule.source in emitted
        }

    def _validate_quality_check_agreement(self) -> None:
        by_stage: dict[int, set[bool]] = {}
        for step in self._steps.values():
            if step.stage_id is not None:
                by_stage.setdefault(step.stage_id, set()).add(step.quality_check)
        for stage_id, flags in sorted(by_stage.items()):
            if len(flags) > 1:
                raise RegistryError(
                    f"stage {stage_id}'s rows disagree on `quality_check`; a quality check "
                    "judges the stage, so every row of that stage says the same"
                )
