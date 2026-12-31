"""The pass over a finished unit: cross-lesson commitments, read off the ledger.

Every other gate sees one lesson. This one sees a unit, and it runs once the
unit's last lesson has passed ``quality_check_all`` -- the Visual Spec's "runs over
a course too: once every lesson in a unit has passed, a unit-level pass checks
cross-lesson commitments against the ledger (no duplicated props, scriptures,
hooks)".

It is defined as a quality check (``registry/quality_checks/quality_check_unit.yaml``) and
decided here, without a model call. Everything it asks is a fact about rows:
who claimed a value first, and whether two claims are the same word in two
spellings. A judge would add nothing to that and could disagree with the
ledger, which is the one thing a commitment record may not do.

What it can see that ``UNIQUE(unit, commitment_type, value)`` cannot:

* the constraint refuses a duplicate **row**, not a duplicate **claim**. When a
  second lesson claims a value the first already owns, the write is absorbed as
  an existing row and the run continues. The lesson ships having taught someone
  else's term, and nothing has reported it.
* the constraint compares exact text. ``Photosynthesis.`` and
  ``photosynthesis`` are two rows and one word.

It reports; it does not repair. A failure carries the owning agent, exactly as
a whole-lesson failure does, and goes to a person -- this is the unit-shaped
half of a gate that already refuses to send approved work back to a model.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .errors import EngineError, RunStoreError
from .gates.quality_check import QualityFinding, QualityVerdict
from .ledger import LedgerReaderProtocol
from .quality_checks import SCOPE_UNIT, QualityCheckDefinition
from .registry import StepRegistry
from .runstore import RunStore

#: Bumped when the shape of a unit-pass report changes, so a stored report
#: says which rules produced it.
UNIT_PASS_VERSION = 1

#: The quality check this module decides. Named once: the yaml file, the
#: registry key and this constant are the same string, and a literal in three
#: places is a literal that drifts.
UNIT_GATE_ID = "quality_check_unit"

#: A value already owned by another lesson in the unit, or owned by nobody
#: because it never reached the ledger.
CHECK_OWNED = "owned"
#: Two lessons holding the same word under two spellings.
CHECK_SPELLING = "spelling"

#: Which commitment type each criterion is about, and which of the two checks
#: decides it. The yaml carries one criterion per type so a failure can name
#: the agent that owns the block; the binding from criterion to type lives
#: here, where the check does, rather than being inferred from rule prose.
#:
#: :func:`check_coverage` refuses to run a pass whose gate has a criterion with
#: no check, or whose registry declares a commitment type no criterion covers
#: -- so adding props, hooks or scriptures to the registry fails loudly instead
#: of going unchecked.
CHECKS: dict[str, tuple[str, str]] = {
    "EGU-C1": ("vocabulary", CHECK_OWNED),
    "EGU-C2": ("vocabulary", CHECK_SPELLING),
    "EGU-C3": ("source", CHECK_OWNED),
    "EGU-C4": ("source", CHECK_SPELLING),
}

#: How many offending pairs a finding quotes. A unit with fifty duplicates is
#: a unit with one problem; the rest is scrolling.
EVIDENCE_LIMIT = 6

_NOISE = re.compile(r"[^0-9a-z\s]+")


class UnitPassError(EngineError):
    """The unit is not in a state a unit pass can read."""


def fold(value: str) -> str:
    """The comparison form: same word, any spelling.

    Case, punctuation and spacing only. Nothing here changes a word into
    another word -- no stemming, no synonyms -- because a pass that decides
    two different terms are "really" the same would be making the editorial
    judgement it exists to avoid.
    """
    return " ".join(_NOISE.sub(" ", value.strip().lower()).split())


@dataclass(frozen=True)
class LessonClaim:
    """One value a lesson claimed, and the block it claimed it in."""

    lesson_id: str
    commitment_type: str
    value: str
    block: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "lesson_id": self.lesson_id,
            "commitment_type": self.commitment_type,
            "value": self.value,
            "block": self.block,
        }


@dataclass(frozen=True)
class UnitLesson:
    """One finished lesson as the unit pass reads it."""

    lesson_id: str
    unit: str
    run_id: str = ""
    #: Did ``quality_check_all`` pass for this lesson? A unit pass over a lesson
    #: that has not passed would be judging work that is not finished.
    passed: bool = False
    claims: tuple[LessonClaim, ...] = ()

    def of_type(self, commitment_type: str) -> tuple[LessonClaim, ...]:
        return tuple(c for c in self.claims if c.commitment_type == commitment_type)


@dataclass(frozen=True)
class UnitPassReport:
    """What the pass found, in the shape a lesson gate's verdict already has."""

    unit: str
    verdict: QualityVerdict
    definition: Mapping[str, Any] = field(default_factory=dict)
    lessons: tuple[str, ...] = ()
    findings: tuple[Mapping[str, Any], ...] = ()
    version: int = UNIT_PASS_VERSION

    @property
    def passed(self) -> bool:
        return self.verdict.passed

    @property
    def owners(self) -> tuple[str, ...]:
        """The steps the failures are addressed to, in order, without repeats."""
        seen: list[str] = []
        for finding in self.findings:
            step = str(finding.get("owner_step_id") or "")
            if step and not finding.get("passed") and step not in seen:
                seen.append(step)
        return tuple(seen)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "unit": self.unit,
            "lessons": list(self.lessons),
            "definition": dict(self.definition),
            "passed": self.passed,
            "findings": [dict(f) for f in self.findings],
            "judge": dict(self.verdict.judge),
        }


# =========================================================================
# Preconditions -- a unit pass refuses rather than guesses
# =========================================================================
def check_ready(lessons: Sequence[UnitLesson]) -> str:
    """The unit these lessons belong to, or raise saying why there isn't one.

    Three refusals, and each is a different mistake:

    * no lessons -- there is nothing to compare;
    * more than one unit -- a cross-lesson check across units would compare
      lessons the ledger never intended to hold apart;
    * a lesson that has not passed ``quality_check_all`` -- the trigger condition is
      "once every lesson in a unit has passed", so running early would judge a
      draft and blame an agent for work still in flight.

    Readiness is a precondition, not a criterion: a unit that is not finished
    has no verdict, rather than a failing one.
    """
    if not lessons:
        raise UnitPassError(
            "a unit pass needs the unit's lessons; it was given none. Nothing to compare "
            "is not the same as nothing wrong."
        )
    units = sorted({lesson.unit for lesson in lessons})
    if len(units) != 1:
        raise UnitPassError(
            f"a unit pass reads one unit; these lessons span {units}. Commitments are held "
            "per unit, so comparing across units would report duplicates the ledger never "
            "claimed were duplicates."
        )
    unfinished = sorted(lesson.lesson_id for lesson in lessons if not lesson.passed)
    if unfinished:
        raise UnitPassError(
            f"the unit pass runs once every lesson in {units[0]!r} has passed; {unfinished} "
            "have not. Judging an unfinished lesson would charge an agent for work still "
            "in flight."
        )
    return units[0]


def check_coverage(definition: QualityCheckDefinition, declared: Mapping[str, str]) -> None:
    """The gate and the registry describe the same commitments.

    ``declared`` is ``{block name: commitment type}`` from
    :func:`declared_commitment_types`. Three things are checked, and each fails
    differently:

    * a criterion with no check is a rule the gate states and never applies;
    * a commitment type with no criterion is a kind of duplicate nobody looks
      for -- which is how props, hooks or scriptures would quietly go
      unchecked the day they are added to a registry row;
    * a block the gate names that carries no commitment, or a commitment block
      the gate does not name, means the gate is reading something other than
      what the registry commits.
    """
    if definition.scope != SCOPE_UNIT:
        raise UnitPassError(
            f"the unit pass runs a `unit` gate; {definition.id!r} is scope {definition.scope!r}"
        )
    unchecked = sorted(c.id for c in definition.criteria if c.id not in CHECKS)
    if unchecked:
        raise UnitPassError(
            f"eval gate {definition.id!r} states {unchecked}, which `CHECKS` in "
            "lesson_engine.unit_pass does not decide. A criterion nothing applies is a rule "
            "the gate only appears to enforce."
        )
    covered = {CHECKS[c.id][0] for c in definition.criteria}
    missing = sorted(set(declared.values()) - covered)
    if missing:
        raise UnitPassError(
            f"the registry declares commitment types {missing} that eval gate "
            f"{definition.id!r} has no criterion for. A commitment type nothing compares "
            "across lessons is a duplicate nobody would ever report."
        )
    if set(definition.blocks) != set(declared):
        raise UnitPassError(
            f"eval gate {definition.id!r} reads blocks {sorted(definition.blocks)}, but the "
            f"registry commits {sorted(declared)}. The gate must name the commitment-bearing "
            "blocks exactly: an extra name reads something the ledger never held, and a "
            "missing one leaves a commitment out of the comparison."
        )


def declared_commitment_types(registry: StepRegistry) -> dict[str, str]:
    """``{block name: commitment type}`` for every block a registry row commits."""
    return {
        spec.name: spec.commitment_type
        for step in registry.steps
        for spec in step.output_contract
        if spec.commitment_type
    }


# =========================================================================
# The two checks
# =========================================================================
def _owned_elsewhere(
    commitment_type: str,
    unit: str,
    lessons: Sequence[UnitLesson],
    reader: LedgerReaderProtocol,
) -> list[str]:
    """Claims the ledger attributes to another lesson, or to nobody."""
    problems: list[str] = []
    for lesson in lessons:
        for claim in lesson.of_type(commitment_type):
            row = reader.find_one(unit, commitment_type, claim.value)
            if row is None:
                problems.append(
                    f"{lesson.lesson_id} claims {claim.value!r} but the ledger has no row "
                    "for it, so nothing stops the next lesson claiming it too"
                )
            elif row.lesson_id and row.lesson_id != lesson.lesson_id:
                problems.append(
                    f"{lesson.lesson_id} claims {claim.value!r}, which the ledger records "
                    f"against {row.lesson_id} (written by {row.source_stage})"
                )
    return problems


def _same_word_twice(commitment_type: str, lessons: Sequence[UnitLesson]) -> list[str]:
    """Values that differ only in case, punctuation or spacing, across lessons."""
    by_form: dict[str, list[tuple[str, str]]] = {}
    for lesson in lessons:
        for claim in lesson.of_type(commitment_type):
            by_form.setdefault(fold(claim.value), []).append((lesson.lesson_id, claim.value))
    problems: list[str] = []
    for form, held in sorted(by_form.items()):
        if not form:
            continue
        spellings = {value for _, value in held}
        owners = {lesson_id for lesson_id, _ in held}
        if len(spellings) > 1 and len(owners) > 1:
            shown = ", ".join(f"{lesson_id} {value!r}" for lesson_id, value in sorted(held))
            problems.append(f"{form!r} is claimed as {shown}")
    return problems


# =========================================================================
# The pass
# =========================================================================
def run_unit_pass(
    definition: QualityCheckDefinition,
    lessons: Sequence[UnitLesson],
    reader: LedgerReaderProtocol,
    *,
    defect_owners: Mapping[str, str] | None = None,
    declared: Mapping[str, str] | None = None,
) -> UnitPassReport:
    """Decide every criterion of the unit check. One answer each, no exceptions."""
    unit = check_ready(lessons)
    check_coverage(definition, dict(declared or {}))
    owners = dict(defect_owners or {})

    findings: list[QualityFinding] = []
    routed: list[Mapping[str, Any]] = []
    for criterion in definition.criteria:
        commitment_type, kind = CHECKS[criterion.id]
        if kind == CHECK_OWNED:
            problems = _owned_elsewhere(commitment_type, unit, lessons, reader)
        else:
            problems = _same_word_twice(commitment_type, lessons)
        passed = not problems
        reason = (
            f"no lesson in {unit} holds another lesson's {commitment_type} commitment"
            if passed
            else f"{len(problems)} {commitment_type} claim(s) break this rule"
        )
        finding = QualityFinding(
            criterion_id=criterion.id,
            title=criterion.title,
            passed=passed,
            reason=reason,
            evidence="\n".join(problems[:EVIDENCE_LIMIT]),
        )
        findings.append(finding)
        routed.append(
            {
                **finding.to_dict(),
                "owner": criterion.owner,
                "owner_step_id": owners.get(criterion.owner, ""),
                "commitment_type": commitment_type,
                "check": kind,
            }
        )

    verdict = QualityVerdict(
        quality_check=definition.id,
        findings=tuple(findings),
        judge={
            # No model answered this, and the record says so rather than
            # leaving a reader to assume one did.
            "kind": "deterministic",
            "by": f"lesson_engine.unit_pass v{UNIT_PASS_VERSION}",
            "scope": definition.scope,
            "unit": unit,
            "lessons": [lesson.lesson_id for lesson in lessons],
        },
    )
    return UnitPassReport(
        unit=unit,
        verdict=verdict,
        definition=definition.stamp(),
        lessons=tuple(lesson.lesson_id for lesson in lessons),
        findings=tuple(routed),
    )


# =========================================================================
# Reading the unit off finished runs
# =========================================================================
def lesson_from_store(store: RunStore, blocks: Mapping[str, str]) -> UnitLesson:
    """One finished run as a :class:`UnitLesson`.

    ``blocks`` is ``{block name: commitment type}`` from
    :func:`declared_commitment_types`. Only those blocks are read, and only by
    name -- the same rule every gate follows.
    """
    record = store.record
    lesson = dict(record.job.get("lesson") or {})
    lesson_id = str(lesson.get("lesson_id") or "")
    claims: list[LessonClaim] = []
    for step_id in record.stages:
        try:
            written = store.read_sentinels(step_id)
        except RunStoreError:
            # A stage the run recorded but never wrote sentinels for -- it was
            # hard-stopped in pre-flight, or it is still in flight. Either way
            # it claimed nothing, so it contributes nothing to compare.
            continue
        for name, commitment_type in blocks.items():
            block = written.get(name)
            if block is None:
                continue
            claims.extend(
                LessonClaim(
                    lesson_id=lesson_id,
                    commitment_type=commitment_type,
                    value=value,
                    block=name,
                )
                for value in block.lines()
            )
    return UnitLesson(
        lesson_id=lesson_id,
        unit=str(lesson.get("unit") or ""),
        run_id=record.run_id,
        passed=gate_passed(record.quality_checks),
        claims=tuple(claims),
    )


def gate_passed(
    quality_checks: Mapping[str, Any], gate_id: str = "quality_check_all"
) -> bool:
    """Did the whole-lesson quality check pass, and is nobody still holding it?

    A check waiting on a person has no verdict yet, whatever its last attempt
    said, so "awaiting" reads as "not passed" rather than as its last answer.
    """
    record = quality_checks.get(gate_id)
    if not isinstance(record, Mapping) or record.get("awaiting_human"):
        return False
    attempts = [a for a in (record.get("attempts") or []) if isinstance(a, Mapping)]
    return bool(attempts) and bool(attempts[-1].get("passed"))


__all__ = [
    "CHECKS",
    "CHECK_OWNED",
    "CHECK_SPELLING",
    "EVIDENCE_LIMIT",
    "UNIT_GATE_ID",
    "UNIT_PASS_VERSION",
    "LessonClaim",
    "UnitLesson",
    "UnitPassError",
    "UnitPassReport",
    "check_coverage",
    "check_ready",
    "declared_commitment_types",
    "fold",
    "gate_passed",
    "lesson_from_store",
    "run_unit_pass",
]
