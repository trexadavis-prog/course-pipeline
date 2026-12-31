"""Quality check definitions: what a checker checks, where the rule comes from.

A quality check sits between a stage's output and the next stage. It is a
judgment pass -- one model call that answers PASS or FAIL per criterion with
quoted evidence -- not a deterministic gate, so its rules are data the
organisation reviews rather than code the engine invents:

* every definition is one YAML file under ``registry/quality_checks/``, changed
  only through a reviewed pull request, and stamped by SHA on every verdict
  it produces;
* every criterion cites its ``source`` -- the spec file and the wording the
  rule is lifted from. A criterion with no source is an invented rule and the
  loader refuses it, exactly as ``registry/gate_config/hard_caps.yaml`` does;
* the folder lives under ``registry/`` alongside the pipeline and gate configs,
  outside ``specs/skills/`` so evaluation criteria stay separate from stage
  instructions.

A quality check has a **scope**. Most checks judge one stage's output on its way
to the next stage, so the check names that stage and a FAIL re-runs it with the
findings quoted back. One check does not: ``quality_check_all`` judges the
finished lesson across every stage that built it. It runs after the PM has signed
off, which is exactly why it cannot retry anything -- sending an approved lesson
back to a model would throw two reviewers' decisions away. So a whole-scope
check names no step, carries ``retry_cap: 0``, and every criterion says which
stage owns a failure of it (``owner``, a category the registry resolves
through ``defect_owners``). A failure stops delivery and goes to a person.

This module only loads and describes definitions. Running a checker is the
gates package's job (:mod:`lesson_engine.gates.quality_check`); wiring the ladder
around it is the engine's.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .errors import RegistryError

#: Folder under the registry root that holds the definitions.
QUALITY_CHECKS_DIR = "quality_checks"

DEFINITION_KEYS = {
    "version",
    "id",
    "label",
    "judges",
    "retry_cap",
    "criteria",
    "on_exhausted",
    "optional_blocks_in_phases",
}
JUDGES_KEYS = {"step_id", "blocks", "scope", "optional_blocks_in_phases"}
CRITERION_KEYS = {"id", "title", "rule", "source", "owner"}
SOURCE_KEYS = {"file", "section", "page", "quote"}
#: What happens once the retries are spent. One value today, named so the
#: file says it rather than the engine assuming it.
ON_EXHAUSTED_HUMAN = "human_correction"

#: A gate that judges one stage's output on its way to the next stage. Eval
#: Gates 0, 1 and 2. On a FAIL the judged stage re-runs with the findings
#: quoted back, so the gate names exactly one step.
SCOPE_STEP = "step"
#: A gate that judges the finished lesson across every agent that built it.
#: There is no single step to re-run: by the time it runs, two human nodes
#: have signed the lesson off, and sending it back to a model would throw
#: their decisions away. So it names no step, carries `retry_cap: 0`, and
#: every criterion says which agent owns a failure of it.
SCOPE_LESSON = "lesson"
#: The same, over a unit once every lesson in it has passed.
SCOPE_UNIT = "unit"
SCOPES = (SCOPE_STEP, SCOPE_LESSON, SCOPE_UNIT)
#: The scopes that judge finished work rather than work in flight.
WHOLE_SCOPES = (SCOPE_LESSON, SCOPE_UNIT)


def _require_mapping(value: Any, what: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise RegistryError(f"quality check {what} must be a mapping, got {type(value).__name__}")
    return value


def _refuse_unknown(data: Mapping[str, Any], allowed: set[str], what: str) -> None:
    unknown = sorted(set(map(str, data)) - allowed)
    if unknown:
        raise RegistryError(f"quality check {what} has unknown keys: {unknown}")


@dataclass(frozen=True)
class CriterionSource:
    """Where a criterion's wording comes from. Required, never inferred."""

    file: str
    quote: str
    section: str | None = None
    page: str | None = None

    @classmethod
    def from_dict(cls, data: Any, criterion_id: str) -> CriterionSource:
        mapping = _require_mapping(data, f"criterion {criterion_id!r} `source`")
        _refuse_unknown(mapping, SOURCE_KEYS, f"criterion {criterion_id!r} `source`")
        file = str(mapping.get("file") or "").strip()
        quote = str(mapping.get("quote") or "").strip()
        if not file or not quote:
            raise RegistryError(
                f"quality check criterion {criterion_id!r} needs a `source` with both `file` and "
                "`quote`; a criterion nobody wrote down is an invented rule"
            )
        return cls(
            file=file,
            quote=quote,
            section=str(mapping["section"]) if mapping.get("section") else None,
            page=str(mapping["page"]) if mapping.get("page") else None,
        )

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"file": self.file, "quote": self.quote}
        if self.section:
            data["section"] = self.section
        if self.page:
            data["page"] = self.page
        return data


@dataclass(frozen=True)
class QualityCriterion:
    """One PASS/FAIL question the checker answers, with the law behind it."""

    id: str
    title: str
    rule: str
    source: CriterionSource
    #: Whole-lesson checks only: the defect category a failure routes to. The
    #: registry resolves it to a step through `defect_owners`, so the routing
    #: lives in one place and the checker never names a step itself.
    owner: str = ""

    @classmethod
    def from_dict(cls, data: Any) -> QualityCriterion:
        mapping = _require_mapping(data, "criterion")
        criterion_id = str(mapping.get("id") or "").strip()
        if not criterion_id:
            raise RegistryError(f"quality check criterion is missing `id`: {dict(mapping)!r}")
        _refuse_unknown(mapping, CRITERION_KEYS, f"criterion {criterion_id!r}")
        title = str(mapping.get("title") or "").strip()
        rule = str(mapping.get("rule") or "").strip()
        if not title or not rule:
            raise RegistryError(
                f"quality check criterion {criterion_id!r} needs both `title` and `rule`"
            )
        return cls(
            id=criterion_id,
            title=title,
            rule=rule,
            source=CriterionSource.from_dict(mapping.get("source"), criterion_id),
            owner=str(mapping.get("owner") or "").strip(),
        )

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.id,
            "title": self.title,
            "rule": self.rule,
            "source": self.source.to_dict(),
        }
        if self.owner:
            data["owner"] = self.owner
        return data

    def as_rule(self) -> dict[str, Any]:
        """The shape a judgment request carries in ``GenerationRequest.rules``."""
        rule = {"id": self.id, "title": self.title, "rule": self.rule, "source": self.source.file}
        if self.owner:
            rule["owner"] = self.owner
        return rule


@dataclass(frozen=True)
class QualityCheckDefinition:
    """One quality check: which stage's blocks it judges and by what criteria."""

    id: str
    label: str
    #: The stage whose output the check judges. On a FAIL this is the stage
    #: that re-runs with the findings quoted back. Empty for a whole-lesson
    #: check, which judges what every stage built together.
    judges_step_id: str
    #: The blocks of that stage the checker reads. By name, never by position.
    blocks: tuple[str, ...]
    #: Retries of the judged stage before the check stops for a human.
    retry_cap: int
    criteria: tuple[QualityCriterion, ...]
    on_exhausted: str = ON_EXHAUSTED_HUMAN
    #: What the check judges: one step's output, or the finished lesson or unit.
    scope: str = SCOPE_STEP
    #: sha256 of the definition file's bytes; stamped on every verdict.
    sha256: str = ""
    path: str | None = None
    version: int = 1
    #: ``{phase: (block_name, ...)}`` naming judged blocks that may be absent in a phase.
    optional_blocks_in_phases: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    _by_id: dict[str, QualityCriterion] = field(default_factory=dict, repr=False, compare=False)

    def __post_init__(self) -> None:
        self._by_id.update({c.id: c for c in self.criteria})

    @classmethod
    def from_dict(
        cls, data: Any, *, sha256: str = "", path: str | None = None
    ) -> QualityCheckDefinition:
        mapping = _require_mapping(data, "definition")
        _refuse_unknown(mapping, DEFINITION_KEYS, "definition")
        gate_id = str(mapping.get("id") or "").strip()
        if not gate_id:
            raise RegistryError(f"quality check definition {path or ''} is missing `id`")
        label = str(mapping.get("label") or gate_id.replace("_", " ").upper())

        judges = _require_mapping(mapping.get("judges"), f"{gate_id!r} `judges`")
        _refuse_unknown(judges, JUDGES_KEYS, f"{gate_id!r} `judges`")
        scope = str(judges.get("scope") or SCOPE_STEP).strip()
        if scope not in SCOPES:
            raise RegistryError(
                f"quality check {gate_id!r} has `judges.scope` {scope!r}; it must be one of {list(SCOPES)}"
            )
        step_id = str(judges.get("step_id") or "").strip()
        if scope == SCOPE_STEP and not step_id:
            raise RegistryError(
                f"quality check {gate_id!r} must say which stage it judges (`judges.step_id`)"
            )
        if scope != SCOPE_STEP and step_id:
            raise RegistryError(
                f"quality check {gate_id!r} has scope {scope!r} but names `judges.step_id` "
                f"{step_id!r}. A check over the finished work judges what every stage built "
                "together; naming one step would say a failure is always that step's fault. "
                "Route failures with a criterion `owner` instead."
            )
        raw_blocks = judges.get("blocks")
        if (
            not isinstance(raw_blocks, list)
            or not raw_blocks
            or not all(isinstance(b, str) and b.strip() for b in raw_blocks)
        ):
            raise RegistryError(
                f"quality check {gate_id!r} must name the blocks it judges (`judges.blocks`, by name)"
            )
        blocks = tuple(str(b).strip() for b in raw_blocks)
        if len(set(blocks)) != len(blocks):
            raise RegistryError(f"quality check {gate_id!r} lists the same block twice: {list(blocks)}")

        if "optional_blocks_in_phases" in judges and "optional_blocks_in_phases" in mapping:
            raise RegistryError(
                f"quality check {gate_id!r} declares `optional_blocks_in_phases` in both `judges` "
                "and top-level; declare it in one place"
            )
        raw_opt_blocks = (
            judges["optional_blocks_in_phases"]
            if "optional_blocks_in_phases" in judges
            else mapping.get("optional_blocks_in_phases")
        )
        optional_blocks_in_phases: dict[str, tuple[str, ...]] = {}
        if raw_opt_blocks is not None:
            if not isinstance(raw_opt_blocks, Mapping):
                raise RegistryError(
                    f"quality check {gate_id!r}: `optional_blocks_in_phases` must be a mapping"
                )
            block_set = set(blocks)
            for raw_phase, raw_names in raw_opt_blocks.items():
                phase_key = str(raw_phase).strip()
                if not phase_key:
                    raise RegistryError(
                        f"quality check {gate_id!r}: `optional_blocks_in_phases` has an empty phase key"
                    )
                if (
                    not isinstance(raw_names, list)
                    or not raw_names
                    or not all(isinstance(n, str) and n.strip() for n in raw_names)
                ):
                    raise RegistryError(
                        f"quality check {gate_id!r}: `optional_blocks_in_phases[{phase_key!r}]` "
                        "must be a non-empty list of block names"
                    )
                names_tuple = tuple(str(n).strip() for n in raw_names)
                if len(set(names_tuple)) != len(names_tuple):
                    raise RegistryError(
                        f"quality check {gate_id!r}: `optional_blocks_in_phases[{phase_key!r}]` "
                        f"repeats block names: {list(names_tuple)}"
                    )
                unknown_opt = sorted(set(names_tuple) - block_set)
                if unknown_opt:
                    raise RegistryError(
                        f"quality check {gate_id!r}: `optional_blocks_in_phases[{phase_key!r}]` "
                        f"names blocks not in `judges.blocks`: {unknown_opt}"
                    )
                optional_blocks_in_phases[phase_key] = names_tuple

        retry_cap = mapping.get("retry_cap")
        if isinstance(retry_cap, bool) or not isinstance(retry_cap, int) or retry_cap < 0:
            raise RegistryError(f"quality check {gate_id!r} needs an integer `retry_cap` >= 0")
        if scope != SCOPE_STEP and retry_cap != 0:
            raise RegistryError(
                f"quality check {gate_id!r} has scope {scope!r} and `retry_cap` {retry_cap}; it must "
                "be 0. By the time this check runs the lesson carries human sign-offs, and a "
                "retry would send a person's approved work back to a model behind their back. "
                "A failure here stops delivery and goes to a person."
            )

        raw_criteria = mapping.get("criteria")
        if not isinstance(raw_criteria, list) or not raw_criteria:
            raise RegistryError(f"quality check {gate_id!r} needs a non-empty `criteria` list")
        criteria = tuple(QualityCriterion.from_dict(item) for item in raw_criteria)
        ids = [c.id for c in criteria]
        dupes = sorted({c for c in ids if ids.count(c) > 1})
        if dupes:
            raise RegistryError(f"quality check {gate_id!r} repeats criterion ids: {dupes}")
        ownerless = sorted(c.id for c in criteria if not c.owner)
        owned = sorted(c.id for c in criteria if c.owner)
        if scope != SCOPE_STEP and ownerless:
            raise RegistryError(
                f"quality check {gate_id!r} has scope {scope!r}, so every criterion needs an "
                f"`owner` saying which stage fixes it; {ownerless} have none. A finding nobody "
                "owns is a finding that reaches no reviewer and teaches no skill."
            )
        if scope == SCOPE_STEP and owned:
            raise RegistryError(
                f"quality check {gate_id!r} judges one step, so {owned} may not carry an `owner`; "
                "the check already names the step a failure routes to."
            )

        on_exhausted = str(mapping.get("on_exhausted") or ON_EXHAUSTED_HUMAN)
        if on_exhausted != ON_EXHAUSTED_HUMAN:
            raise RegistryError(
                f"quality check {gate_id!r}: `on_exhausted` must be {ON_EXHAUSTED_HUMAN!r}; a check "
                "whose retries run out always stops for a person"
            )
        version = mapping.get("version", 1)
        if not isinstance(version, int) or version < 1:
            raise RegistryError(f"quality check {gate_id!r} `version` must be a positive integer")

        return cls(
            id=gate_id,
            label=label,
            judges_step_id=step_id,
            blocks=blocks,
            retry_cap=retry_cap,
            criteria=criteria,
            on_exhausted=on_exhausted,
            scope=scope,
            sha256=sha256,
            path=path,
            version=version,
            optional_blocks_in_phases=optional_blocks_in_phases,
        )

    @classmethod
    def load(cls, path: Path) -> QualityCheckDefinition:
        raw = path.read_bytes()
        try:
            data = yaml.safe_load(raw.decode("utf-8"))
        except yaml.YAMLError as exc:
            raise RegistryError(f"quality check definition {path} is not valid YAML: {exc}") from exc
        definition = cls.from_dict(data, sha256=hashlib.sha256(raw).hexdigest(), path=str(path))
        if definition.id != path.stem:
            raise RegistryError(
                f"quality check definition {path} declares id {definition.id!r}; the file must be "
                f"named after its check ({definition.id}.yaml) so the pipeline entry and the "
                "file cannot drift apart"
            )
        return definition

    @property
    def whole_scope(self) -> bool:
        """Does this gate judge finished work rather than work in flight?"""
        return self.scope in WHOLE_SCOPES

    @property
    def owners(self) -> tuple[str, ...]:
        """Every defect category this gate can route a failure to, in order."""
        seen: list[str] = []
        for criterion in self.criteria:
            if criterion.owner and criterion.owner not in seen:
                seen.append(criterion.owner)
        return tuple(seen)

    def criterion(self, criterion_id: str) -> QualityCriterion | None:
        return self._by_id.get(criterion_id)

    @property
    def criterion_ids(self) -> tuple[str, ...]:
        return tuple(c.id for c in self.criteria)

    def rules(self) -> tuple[dict[str, Any], ...]:
        return tuple(c.as_rule() for c in self.criteria)

    def stamp(self) -> dict[str, Any]:
        """What every verdict records about the definition it was judged by."""
        return {
            "id": self.id,
            "version": self.version,
            "scope": self.scope,
            "sha256": self.sha256,
            "path": self.path,
        }

    def required_blocks_for_phase(self, phase: str | None = None) -> tuple[str, ...]:
        """Blocks that MUST be present when judging ``phase``."""
        if phase is None:
            return self.blocks
        optional = set(self.optional_blocks_in_phases.get(str(phase), ()))
        return tuple(b for b in self.blocks if b not in optional)

    def to_dict(self) -> dict[str, Any]:
        judges_dict: dict[str, Any] = {
            "step_id": self.judges_step_id,
            "blocks": list(self.blocks),
            "scope": self.scope,
        }
        if self.optional_blocks_in_phases:
            judges_dict["optional_blocks_in_phases"] = {
                k: list(v) for k, v in self.optional_blocks_in_phases.items()
            }
        return {
            "version": self.version,
            "id": self.id,
            "label": self.label,
            "judges": judges_dict,
            "retry_cap": self.retry_cap,
            "on_exhausted": self.on_exhausted,
            "criteria": [c.to_dict() for c in self.criteria],
            "sha256": self.sha256,
        }


def load_quality_check_definitions(registry_root: Path) -> dict[str, QualityCheckDefinition]:
    """Every ``<registry>/quality_checks/*.yaml``, keyed by check id. Empty when the folder is absent."""
    folder = Path(registry_root) / QUALITY_CHECKS_DIR
    if not folder.is_dir():
        return {}
    definitions: dict[str, QualityCheckDefinition] = {}
    for path in sorted(folder.glob("*.yaml")):
        definition = QualityCheckDefinition.load(path)
        definitions[definition.id] = definition
    return definitions


def render_quality_feedback(findings: list[Mapping[str, Any]]) -> str:
    """The retry instruction: findings quoted back, nothing else changes.

    Mirrors the repair convention: the stage is told what failed and why, in
    the checker's words, and is not told to regenerate anything the findings do
    not name.
    """
    if not findings:
        return ""
    lines = [
        "",
        "Quality check findings from the previous attempt. Address every one; "
        "leave what they do not name as it was:",
    ]
    for finding in findings:
        gate = finding.get("quality_check", "")
        lines.append(
            f"- [{gate}] {finding.get('criterion_id')} {finding.get('title', '')}: "
            f"{finding.get('reason') or 'no reason given'}"
        )
    return "\n".join(lines)
