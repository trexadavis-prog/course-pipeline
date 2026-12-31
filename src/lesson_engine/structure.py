"""The course-structure schema seam: WHERE an artifact may land.

The gold-standard course hierarchy (Course -> Phase -> Unit -> Lesson ->
typed artifacts) is snapshotted once as a machine-readable schema, committed
to GitHub, and enforced here by the orchestrator before anything is emitted.
Wrong-place emission is a gate failure, not a warning, and agents are never
pointed at any live destination tree -- only at this committed snapshot.

**This seam fails closed.** A lesson, unit, or phase the schema does not
declare is a rejection -- there is no allow-unknown mode, no wildcard escape,
and no "schema missing an entry, assume it's fine" branch. The committed
Earth Science tree is ``registry/structure/earth_science.json``. The smaller
``stub_course.json`` remains only as a focused test fixture.

Schema changes are reviewed PRs. The engine SHA-stamps the schema file into
run metadata the same way it stamps specs.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import EngineError

SCHEMA_VERSION = 1


class StructureError(EngineError):
    """The structure schema is missing, malformed, or cannot be read."""


@dataclass(frozen=True)
class PlacementFinding:
    """One reason a placement was rejected. Shaped like a gate finding."""

    code: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message}


@dataclass(frozen=True)
class LessonSlot:
    """One pre-built slot a lesson may land in."""

    lesson_id: str
    phase: str
    #: Artifact names this slot accepts. ``None`` means the slot does not
    #: declare an artifact list (location-only enforcement); an EMPTY tuple
    #: means the slot accepts nothing -- absence and emptiness are different.
    artifacts: tuple[str, ...] | None = None


@dataclass(frozen=True)
class StructureSchema:
    """The committed course tree, and the one question it answers."""

    course: str
    path: str
    sha256: str
    #: unit -> lesson_id -> slot
    units: Mapping[str, Mapping[str, LessonSlot]] = field(default_factory=dict)

    @classmethod
    def load(cls, path: str | Path) -> StructureSchema:
        path = Path(path)
        if not path.is_file():
            raise StructureError(f"structure schema not found: {path}")
        text = path.read_text(encoding="utf-8")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise StructureError(f"structure schema {path} is not valid JSON: {exc}") from exc
        if not isinstance(data, Mapping):
            raise StructureError(f"structure schema {path} must contain a mapping")
        version = data.get("schema_version")
        if version != SCHEMA_VERSION:
            raise StructureError(
                f"structure schema {path} declares schema_version {version!r} "
                f"(engine expects {SCHEMA_VERSION})"
            )
        course = str(data.get("course") or "")
        if not course:
            raise StructureError(f"structure schema {path} is missing `course`")
        units_data = data.get("units")
        if not isinstance(units_data, Mapping) or not units_data:
            raise StructureError(
                f"structure schema {path} declares no units; an empty tree "
                "would reject every lesson, which is a broken snapshot, not a policy"
            )

        units: dict[str, dict[str, LessonSlot]] = {}
        for unit, unit_data in units_data.items():
            lessons = (unit_data or {}).get("lessons")
            if not isinstance(lessons, Mapping) or not lessons:
                raise StructureError(f"structure schema {path}: unit {unit!r} declares no lessons")
            slots: dict[str, LessonSlot] = {}
            for lesson_id, slot_data in lessons.items():
                slot_data = slot_data or {}
                phase = str(slot_data.get("phase") or "")
                if not phase:
                    raise StructureError(
                        f"structure schema {path}: lesson {unit!r}/{lesson_id!r} declares no phase"
                    )
                artifacts = slot_data.get("artifacts")
                slots[str(lesson_id)] = LessonSlot(
                    lesson_id=str(lesson_id),
                    phase=phase,
                    artifacts=(None if artifacts is None else tuple(str(a) for a in artifacts)),
                )
            units[str(unit)] = slots

        return cls(
            course=course,
            path=str(path),
            sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            units=units,
        )

    def validate_placement(
        self,
        *,
        unit: str,
        lesson_id: str,
        phase: str,
        artifacts: Iterable[str] = (),
    ) -> list[PlacementFinding]:
        """Every reason this placement is wrong. Empty means the slot exists.

        Fails closed at each level: an unknown unit rejects, an unknown lesson
        within a known unit rejects, a phase mismatch rejects, and -- when the
        slot declares an artifact list -- an undeclared artifact rejects.
        """
        findings: list[PlacementFinding] = []

        slots = self.units.get(unit)
        if slots is None:
            return [
                PlacementFinding(
                    code="unknown_unit",
                    message=(
                        f"unit {unit!r} is not in the structure schema for course "
                        f"{self.course!r} (known units: {sorted(self.units)}); "
                        "refusing to emit into a slot that does not exist"
                    ),
                )
            ]

        slot = slots.get(lesson_id)
        if slot is None:
            return [
                PlacementFinding(
                    code="unknown_lesson",
                    message=(
                        f"lesson {lesson_id!r} is not in unit {unit!r} of the "
                        f"structure schema (known lessons: {sorted(slots)}); "
                        "refusing to emit into a slot that does not exist"
                    ),
                )
            ]

        if slot.phase != phase:
            findings.append(
                PlacementFinding(
                    code="phase_mismatch",
                    message=(
                        f"lesson {lesson_id!r} in unit {unit!r} belongs to phase "
                        f"{slot.phase!r}, but this run declares phase {phase!r}"
                    ),
                )
            )

        if slot.artifacts is not None:
            allowed = set(slot.artifacts)
            for name in artifacts:
                if name not in allowed:
                    findings.append(
                        PlacementFinding(
                            code="artifact_not_in_slot",
                            message=(
                                f"artifact {name!r} is not declared for lesson "
                                f"{lesson_id!r} in unit {unit!r} "
                                f"(slot accepts: {sorted(allowed)})"
                            ),
                        )
                    )

        return findings

    def to_dict(self) -> dict[str, Any]:
        """The reproducibility record stamped into run metadata."""
        return {"course": self.course, "path": self.path, "sha256": self.sha256}
