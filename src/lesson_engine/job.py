"""The job file: the engine's single entry contract.

A run is always started from a job file (YAML or JSON). The same payload shape is
what a future GCP Agent Runtime worker will receive, so nothing about the local
CLI leaks into it.

Batch is deliberately absent: a batch/unit selector belongs in a thin wrapper
that expands into N single-lesson job files. The engine core only ever sees one
lesson at a time.

A job names its ``pipeline``. ``lesson`` (the default) runs Agents 1-5 for one
lesson. ``course`` runs Agent 0 once for a whole course and must carry the
``course`` section -- the ID's rough framework Skill 0 turns into the course
map. The ``lesson`` section is still required on a course job: ``unit`` is the
scope the ledger snapshot is written under (use the course id), and
``phase`` / ``lesson_type`` drive registry lookup exactly as on a lesson run.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from .curriculum import (
    CURRICULUM_SCHEMA_VERSION,
    DEFAULT_APPLY_FORMAT_VERSION,
    curriculum_map_relpath,
    project_instructions_relpath,
    validate_apply_format_version,
    validate_overlay_id,
    validate_sha256,
)
from .errors import CurriculumError, JobFileError, RoutingError
from .routing import ROUTE_REASONS, ROUTE_STANDARD, validate_route_reason

SCHEMA_VERSION = 1

_TOP_LEVEL_KEYS = {
    "schema_version",
    "pipeline",
    "lesson",
    "course",
    "source_bundle",
    "options",
    "curriculum",
}
#: The pipeline a job runs when it does not say. Names are validated against
#: the registry (``registry/pipeline.json``) at engine start, never here.
DEFAULT_PIPELINE = "lesson"
#: The pipeline whose one agent (Agent 0) reads the ``course`` section.
COURSE_PIPELINE = "course"
_COURSE_KEYS = {"course_id", "subject", "title", "description", "units"}
_COURSE_UNIT_KEYS = {"title", "lessons"}
_LESSON_KEYS = {
    "unit",
    "lesson_id",
    "phase",
    "lesson_type",
    "title",
    "standards",
    "lesson_number",
    "subject",
}
#: How a lesson id and a unit id spell their number when the job does not
#: state one outright. Agent 5 writes an Assignment module on lesson 4 and
#: lesson 8 only, keyed `[subj]_P[#]_U[#]_L[4|8]`, so the run has to know
#: which lesson this is. Derivation is a convenience, never a guess the
#: engine hides: a job may always state `lesson_number` itself, and a run
#: that needs a number nothing supplies is stopped by Agent 5's entry gate
#: naming the field, not quietly written as lesson 1.
# The leading boundary is written out rather than as `\b` because the live
# course ids join their parts with underscores -- `P3_U2_L2` -- and `_` is a
# word character, so `\b` finds no boundary before the `U` or the `L` and the
# frozen GEO candidate's own unit and lesson numbers would read as absent.
_LESSON_NUMBER_RE = re.compile(r"(?i)(?:^|[^a-z0-9])l(?:esson)?[-_ ]?0*(\d{1,2})\s*$")
_UNIT_NUMBER_RE = re.compile(r"(?i)(?:^|[^a-z0-9])u(?:nit)?[-_ ]?0*(\d{1,2})(?![0-9])")
_BUNDLE_KEYS = {"kind", "location", "reference_docs", "notes", "version", "sha256"}
#: Approved source-bundle kinds. Each is loaded by a typed loader
#: (:mod:`lesson_engine.source_bundle`); a job may not name a kind the engine
#: cannot load and verify. ``url`` was removed: an arbitrary fetch is not an
#: approved source.
BUNDLE_KINDS: tuple[str, ...] = ("path", "inline", "gcs")
_CURRICULUM_KEYS = {
    "schema_version",
    "course_id",
    "curriculum_map",
    "project_instructions",
    "apply_format_version",
    "overrides",
}
_MAP_KEYS = {"id", "version", "sha256"}
_PROJECT_KEYS = {"id", "sha256"}
_OPTION_KEYS = {
    "spec_source",
    "model",
    "dry_run_emit",
    "emitter",
    "spec_source_tag",
    "max_send_backs",
    "spec_pins",
    "route_reason",
    "path",
}

PATH_NOTION: Literal["notion"] = "notion"
PATH_BUILDER: Literal["builder"] = "builder"
VALID_PATHS: tuple[Literal["notion", "builder"], ...] = (PATH_NOTION, PATH_BUILDER)


def _require_str(mapping: Mapping[str, Any], key: str, where: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        raise JobFileError(f"{where}.{key} is required and must be a non-empty string")
    return value.strip()


def _reject_unknown(mapping: Mapping[str, Any], allowed: set[str], where: str) -> None:
    unknown = sorted(set(mapping) - allowed)
    if unknown:
        raise JobFileError(f"unknown keys in {where}: {unknown}")


def _lesson_number(data: Mapping[str, Any]) -> int | None:
    """The lesson's number: what the job says, else what its id spells.

    A stated number always wins, and a stated one that is not a positive
    integer is a job-file error rather than a value to fall back from -- a job
    that names the field has an answer in mind, and guessing past it would be
    the engine overriding the person who wrote it.
    """
    stated = data.get("lesson_number")
    if stated is not None:
        try:
            number = int(stated)
        except (TypeError, ValueError):
            raise JobFileError("lesson.lesson_number must be a positive whole number") from None
        if number < 1:
            raise JobFileError("lesson.lesson_number must be a positive whole number")
        return number
    found = _LESSON_NUMBER_RE.search(str(data.get("lesson_id") or ""))
    return int(found.group(1)) if found else None


@dataclass(frozen=True)
class LessonIdentity:
    """Identity of the single lesson this run authors.

    ``unit`` scopes the ledger. ``(step_id, phase, lesson_type)`` drives every
    registry lookup -- phase and lesson_type are free-form strings here and are
    validated against registry contents, never against a hard-coded enum.
    """

    unit: str
    lesson_id: str
    phase: str
    lesson_type: str
    title: str | None = None
    standards: tuple[str, ...] = field(default_factory=tuple)
    #: Which lesson of the unit this is. Stated by the job, or read off the
    #: lesson id when it spells one. Agent 5 writes an Assignment module on
    #: lessons 4 and 8 only, so a wrong number here is a wrong lesson page.
    lesson_number: int | None = None
    #: The established subject abbreviation the Assignment key is built from
    #: (`[subj]_P[#]_U[#]_L4`). Only the job knows it; nothing derives it.
    subject: str | None = None

    @property
    def unit_number(self) -> int | None:
        """The unit's number, when the unit id spells one."""
        found = _UNIT_NUMBER_RE.search(self.unit)
        return int(found.group(1)) if found else None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> LessonIdentity:
        if not isinstance(data, Mapping):
            raise JobFileError("`lesson` must be a mapping")
        _reject_unknown(data, _LESSON_KEYS, "lesson")
        standards = data.get("standards") or []
        if isinstance(standards, str):
            standards = [standards]
        if not isinstance(standards, (list, tuple)):
            raise JobFileError("lesson.standards must be a list of strings")
        return cls(
            unit=_require_str(data, "unit", "lesson"),
            lesson_id=_require_str(data, "lesson_id", "lesson"),
            phase=_require_str(data, "phase", "lesson"),
            lesson_type=_require_str(data, "lesson_type", "lesson"),
            title=(data.get("title") or None),
            standards=tuple(str(s) for s in standards),
            lesson_number=_lesson_number(data),
            subject=(str(data["subject"]).strip() or None if data.get("subject") else None),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "unit": self.unit,
            "lesson_id": self.lesson_id,
            "phase": self.phase,
            "lesson_type": self.lesson_type,
            "title": self.title,
            "standards": list(self.standards),
            "lesson_number": self.lesson_number,
            "subject": self.subject,
        }


@dataclass(frozen=True)
class CourseUnit:
    """One unit of the ID's rough framework: its title and its lesson titles."""

    title: str
    lessons: tuple[str, ...]

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], where: str) -> CourseUnit:
        if not isinstance(data, Mapping):
            raise JobFileError(f"{where} must be a mapping with `title` and `lessons`")
        _reject_unknown(data, _COURSE_UNIT_KEYS, where)
        lessons = data.get("lessons")
        if not isinstance(lessons, (list, tuple)) or not lessons:
            raise JobFileError(f"{where}.lessons must be a non-empty list of lesson titles")
        titles = []
        for index, item in enumerate(lessons, start=1):
            if not isinstance(item, str) or not item.strip():
                raise JobFileError(f"{where}.lessons[{index}] must be a non-empty string")
            titles.append(item.strip())
        return cls(title=_require_str(data, "title", where), lessons=tuple(titles))

    def to_dict(self) -> dict[str, Any]:
        return {"title": self.title, "lessons": list(self.lessons)}


@dataclass(frozen=True)
class CourseFramework:
    """The Instructional Designer's rough course framework -- Agent 0's input.

    Skill 0 (``specs/skills/stage-0/skill-0/SKILL.md``) names it: subject,
    course title, course description, the unit titles and the lesson titles
    under each. The job checks only shape (present, non-empty, well typed).
    Whether the framework has four units of eight lessons is Skill 0's law
    and, once PR 1c lands, Eval Gate 0's judgment -- not a job-file rule, so
    a job cannot quietly redefine it.
    """

    subject: str
    title: str
    description: str
    units: tuple[CourseUnit, ...]
    course_id: str | None = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None) -> CourseFramework | None:
        if data is None:
            return None
        if not isinstance(data, Mapping):
            raise JobFileError("`course` must be a mapping")
        _reject_unknown(data, _COURSE_KEYS, "course")
        units = data.get("units")
        if not isinstance(units, (list, tuple)) or not units:
            raise JobFileError("course.units must be a non-empty list of units")
        course_id = data.get("course_id")
        if course_id is not None and (not isinstance(course_id, str) or not course_id.strip()):
            raise JobFileError("course.course_id must be a non-empty string when given")
        return cls(
            subject=_require_str(data, "subject", "course"),
            title=_require_str(data, "title", "course"),
            description=_require_str(data, "description", "course"),
            units=tuple(
                CourseUnit.from_dict(unit, f"course.units[{index}]")
                for index, unit in enumerate(units, start=1)
            ),
            course_id=course_id.strip() if isinstance(course_id, str) else None,
        )

    @property
    def lesson_count(self) -> int:
        return sum(len(unit.lessons) for unit in self.units)

    def to_dict(self) -> dict[str, Any]:
        return {
            "course_id": self.course_id,
            "subject": self.subject,
            "title": self.title,
            "description": self.description,
            "units": [unit.to_dict() for unit in self.units],
        }

    def render_for_agent(self) -> str:
        """The framework as plain lines for the per-run task text."""
        lines = [
            f"Course framework: {self.title} ({self.subject})",
            f"Course id: {self.course_id or '(none)'}",
            f"Description: {self.description}",
            f"Units: {len(self.units)} | Lessons: {self.lesson_count}",
        ]
        for u_index, unit in enumerate(self.units, start=1):
            lines.append(f"Unit {u_index}: {unit.title}")
            for l_index, lesson in enumerate(unit.lessons, start=1):
                lines.append(f"  Unit {u_index} / Lesson {l_index}: {lesson}")
        return "\n".join(lines)


@dataclass(frozen=True)
class SourceBundle:
    """Pointer to the source material the first lesson step (Agent 1) consumes.

    A lesson that legitimately starts from only a topic plus standards is not a
    special case: its bundle simply contains that.

    The pointer is not the content. The engine loads the bundle through
    :class:`lesson_engine.source_bundle.SourceBundleLoader` before the first
    stage runs, and the loaded documents -- not this pointer -- are what the
    agent receives. ``version`` and ``sha256`` are optional declarations the
    loader verifies: a declared hash that does not match the loaded content
    fails the run before any model call.
    """

    kind: str
    location: str
    reference_docs: tuple[str, ...] = field(default_factory=tuple)
    notes: str | None = None
    version: str | None = None
    sha256: str | None = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> SourceBundle:
        if not isinstance(data, Mapping):
            raise JobFileError("`source_bundle` must be a mapping")
        _reject_unknown(data, _BUNDLE_KEYS, "source_bundle")
        kind = data.get("kind", "path")
        if kind not in BUNDLE_KINDS:
            raise JobFileError(
                f"source_bundle.kind must be one of: {', '.join(BUNDLE_KINDS)} (got {kind!r})"
            )
        refs = data.get("reference_docs") or []
        if not isinstance(refs, (list, tuple)):
            raise JobFileError("source_bundle.reference_docs must be a list")
        version = data.get("version")
        if version is not None and (
            not isinstance(version, (str, int)) or not str(version).strip()
        ):
            raise JobFileError("source_bundle.version must be a non-empty string when given")
        declared = data.get("sha256")
        return cls(
            kind=kind,
            location=_require_str(data, "location", "source_bundle"),
            reference_docs=tuple(str(r) for r in refs),
            notes=(data.get("notes") or None),
            version=str(version).strip() if version is not None else None,
            sha256=_sha256_or_error(declared, where="source_bundle.sha256") if declared else None,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "location": self.location,
            "reference_docs": list(self.reference_docs),
            "notes": self.notes,
            "version": self.version,
            "sha256": self.sha256,
        }


def _sha256_or_error(raw: Any, *, where: str) -> str:
    try:
        return validate_sha256(raw, where=where)
    except CurriculumError as exc:
        raise JobFileError(str(exc)) from exc


def _parse_spec_pins(raw: Any) -> dict[str, str]:
    if raw in (None, {}):
        return {}
    if not isinstance(raw, Mapping):
        raise JobFileError("options.spec_pins must be a mapping of spec path -> sha256")
    pins: dict[str, str] = {}
    for path, sha in raw.items():
        pins[str(path)] = _sha256_or_error(sha, where=f"options.spec_pins[{path!r}]")
    return pins


@dataclass(frozen=True)
class VersionedRef:
    """A named, optionally version-pinned and hash-pinned curriculum document."""

    id: str
    #: Empty for refs that are not versioned (project instructions).
    version: str = ""
    sha256: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"id": self.id}
        if self.version:
            data["version"] = self.version
        if self.sha256 is not None:
            data["sha256"] = self.sha256
        return data


def _parse_ref(raw: Any, *, where: str, allowed: set[str], versioned: bool) -> VersionedRef:
    if isinstance(raw, str):
        raw = {"id": raw}
    if not isinstance(raw, Mapping):
        raise JobFileError(f"{where} must be a mapping with an `id`")
    _reject_unknown(raw, allowed, where)
    ident = validate_overlay_id(raw.get("id"), where=f"{where}.id")
    version = ""
    if versioned:
        version = validate_overlay_id(
            str(raw["version"]) if raw.get("version") is not None else None,
            where=f"{where}.version",
        )
    sha = raw.get("sha256")
    return VersionedRef(
        id=ident,
        version=version,
        sha256=_sha256_or_error(sha, where=f"{where}.sha256") if sha else None,
    )


@dataclass(frozen=True)
class CurriculumContext:
    """The optional, separately versioned ``curriculum`` section of a job.

    Every field is an identifier into the spec source, never content:

    * ``course_id`` selects the per-stage course overlay
      ``skills/<slug>/courses/<course_id>.md`` where one exists.
    * ``curriculum_map`` names ``curriculum/maps/<id>/<version>.md``; the
      document must exist, and a declared ``sha256`` is verified at preflight.
    * ``project_instructions`` names ``curriculum/projects/<id>.md``, likewise.
    * ``apply_format_version`` selects the LMS Apply format; only versions the
      engine supports are accepted.
    * ``overrides`` name per-stage job overrides ``skills/<slug>/overrides/<id>.md``.

    Identifiers are validated by :func:`lesson_engine.curriculum.validate_overlay_id`
    so none can escape its folder. The layers apply in the fixed precedence
    :data:`lesson_engine.curriculum.PRECEDENCE`.
    """

    course_id: str | None = None
    curriculum_map: VersionedRef | None = None
    project_instructions: VersionedRef | None = None
    apply_format_version: str = DEFAULT_APPLY_FORMAT_VERSION
    overrides: tuple[str, ...] = field(default_factory=tuple)
    schema_version: int = CURRICULUM_SCHEMA_VERSION

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None) -> CurriculumContext | None:
        if data is None:
            return None
        if not isinstance(data, Mapping):
            raise JobFileError("`curriculum` must be a mapping")
        _reject_unknown(data, _CURRICULUM_KEYS, "curriculum")
        version = data.get("schema_version", CURRICULUM_SCHEMA_VERSION)
        if int(version) != CURRICULUM_SCHEMA_VERSION:
            raise JobFileError(
                f"unsupported curriculum schema_version {version!r} "
                f"(engine expects {CURRICULUM_SCHEMA_VERSION})"
            )
        try:
            course = data.get("course_id")
            course_id = (
                validate_overlay_id(course, where="curriculum.course_id")
                if course is not None
                else None
            )
            cmap = data.get("curriculum_map")
            curriculum_map = (
                _parse_ref(
                    cmap, where="curriculum.curriculum_map", allowed=_MAP_KEYS, versioned=True
                )
                if cmap is not None
                else None
            )
            proj = data.get("project_instructions")
            project = (
                _parse_ref(
                    proj,
                    where="curriculum.project_instructions",
                    allowed=_PROJECT_KEYS,
                    versioned=False,
                )
                if proj is not None
                else None
            )
            apply_version = validate_apply_format_version(
                data.get("apply_format_version"), where="curriculum.apply_format_version"
            )
            raw_overrides = data.get("overrides") or []
            if not isinstance(raw_overrides, (list, tuple)):
                raise JobFileError("curriculum.overrides must be a list of identifiers")
            overrides = tuple(
                validate_overlay_id(item, where=f"curriculum.overrides[{index}]")
                for index, item in enumerate(raw_overrides)
            )
        except CurriculumError as exc:
            raise JobFileError(str(exc)) from exc
        if len(set(overrides)) != len(overrides):
            raise JobFileError("curriculum.overrides must not repeat an identifier")
        return cls(
            course_id=course_id,
            curriculum_map=curriculum_map,
            project_instructions=project,
            apply_format_version=apply_version,
            overrides=overrides,
            schema_version=CURRICULUM_SCHEMA_VERSION,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "course_id": self.course_id,
            "curriculum_map": self.curriculum_map.to_dict() if self.curriculum_map else None,
            "project_instructions": (
                self.project_instructions.to_dict() if self.project_instructions else None
            ),
            "apply_format_version": self.apply_format_version,
            "overrides": list(self.overrides),
        }

    def spec_pins(self) -> dict[str, str]:
        """Hash pins implied by the curriculum refs, keyed by spec relpath."""
        pins: dict[str, str] = {}
        if self.curriculum_map and self.curriculum_map.sha256:
            pins[curriculum_map_relpath(self.curriculum_map.id, self.curriculum_map.version)] = (
                self.curriculum_map.sha256
            )
        if self.project_instructions and self.project_instructions.sha256:
            pins[project_instructions_relpath(self.project_instructions.id)] = (
                self.project_instructions.sha256
            )
        return pins


@dataclass(frozen=True)
class RunOptions:
    """Optional run knobs. Every field has a safe, offline default."""

    spec_source: str = "local:./specs"
    model: str = "mock"
    dry_run_emit: bool = True
    #: None means "whatever the deployment configures as today's destination"
    emitter: str | None = None
    spec_source_tag: str | None = None
    max_send_backs: int = 2
    #: Spec path -> sha256 the run must load. Empty means "record, do not compare"
    #: (Gate Registry id SPEC_CHAIN_HASH_MATCH; checked by the preflight spec gate).
    spec_pins: Mapping[str, str] = field(default_factory=dict)
    #: Typed route reason (``lesson_engine.routing.ROUTE_REASONS``). Every
    #: call goes to Gemini (ADR 0009); the reason is the lesson's recorded
    #: classification and must be placed here by a human or the registry,
    #: never by a model.
    route_reason: str = ROUTE_STANDARD
    #: Execution surface: ``"notion"`` (legacy local/Notion emitter + notifier)
    #: or ``"builder"`` (Course Builder LMS-owned artifacts, zero TeamsNotifier
    #: calls per ADR 0022).
    path: Literal["notion", "builder"] = PATH_NOTION

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None) -> RunOptions:
        data = data or {}
        if not isinstance(data, Mapping):
            raise JobFileError("`options` must be a mapping")
        _reject_unknown(data, _OPTION_KEYS, "options")
        model = str(data.get("model", "mock"))
        if model not in ("mock", "real"):
            raise JobFileError("options.model must be either 'mock' or 'real'")
        raw_path = data.get("path", PATH_NOTION)
        if raw_path not in VALID_PATHS:
            raise JobFileError("options.path must be either 'notion' or 'builder'")
        path: Literal["notion", "builder"] = raw_path
        try:
            route_reason = validate_route_reason(
                data.get("route_reason", ROUTE_STANDARD),
                where="options.route_reason",
                allowed=ROUTE_REASONS,
            )
        except RoutingError as exc:
            raise JobFileError(str(exc)) from exc
        return cls(
            spec_source=str(data.get("spec_source", "local:./specs")),
            model=model,
            dry_run_emit=bool(data.get("dry_run_emit", True)),
            emitter=(str(data["emitter"]) if data.get("emitter") else None),
            spec_source_tag=(data.get("spec_source_tag") or None),
            max_send_backs=int(data.get("max_send_backs", 2)),
            spec_pins=_parse_spec_pins(data.get("spec_pins")),
            route_reason=route_reason,
            path=path,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "spec_source": self.spec_source,
            "model": self.model,
            "dry_run_emit": self.dry_run_emit,
            "emitter": self.emitter,
            "spec_source_tag": self.spec_source_tag,
            "max_send_backs": self.max_send_backs,
            "spec_pins": dict(self.spec_pins),
            "route_reason": self.route_reason,
            "path": self.path,
        }


@dataclass(frozen=True)
class JobFile:
    """A parsed, validated job file."""

    lesson: LessonIdentity
    source_bundle: SourceBundle
    options: RunOptions = field(default_factory=RunOptions)
    schema_version: int = SCHEMA_VERSION
    origin: str | None = None
    curriculum: CurriculumContext | None = None
    #: Which registry pipeline this run follows (``lesson`` or ``course``).
    #: The registry, not the job, decides whether the name exists.
    pipeline: str = DEFAULT_PIPELINE
    #: Agent 0's input. Required on the ``course`` pipeline; a lesson job may
    #: carry it for context, but Agents 1-5 read the APPROVED course map, not
    #: this rough framework.
    course: CourseFramework | None = None

    @property
    def spec_pins(self) -> dict[str, str]:
        """Every spec hash this job pins: explicit ``options.spec_pins`` plus the
        hashes declared on curriculum refs. An explicit pin wins on conflict."""
        pins = self.curriculum.spec_pins() if self.curriculum else {}
        pins.update(self.options.spec_pins)
        return pins

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], *, origin: str | None = None) -> JobFile:
        if not isinstance(data, Mapping):
            raise JobFileError("job file must contain a mapping at the top level")
        _reject_unknown(data, _TOP_LEVEL_KEYS, "job file")
        version = data.get("schema_version", SCHEMA_VERSION)
        if int(version) != SCHEMA_VERSION:
            raise JobFileError(
                f"unsupported job file schema_version {version!r} (engine expects {SCHEMA_VERSION})"
            )
        if "lesson" not in data:
            raise JobFileError("job file is missing the required `lesson` section")
        if "source_bundle" not in data:
            raise JobFileError("job file is missing the required `source_bundle` section")
        pipeline = data.get("pipeline", DEFAULT_PIPELINE)
        if not isinstance(pipeline, str) or not pipeline.strip():
            raise JobFileError("`pipeline` must be a non-empty string naming a registry pipeline")
        pipeline = pipeline.strip()
        course = CourseFramework.from_dict(data.get("course"))
        if pipeline == COURSE_PIPELINE and course is None:
            raise JobFileError(
                "a `course` pipeline job must carry the `course` section: Agent 0 builds "
                "the course map from that framework (subject, title, description, units)"
            )
        return cls(
            lesson=LessonIdentity.from_dict(data["lesson"]),
            source_bundle=SourceBundle.from_dict(data["source_bundle"]),
            options=RunOptions.from_dict(data.get("options")),
            schema_version=SCHEMA_VERSION,
            origin=origin,
            curriculum=CurriculumContext.from_dict(data.get("curriculum")),
            pipeline=pipeline,
            course=course,
        )

    @classmethod
    def from_text(cls, text: str, *, origin: str | None = None, is_json: bool = False) -> JobFile:
        try:
            if is_json:
                data = json.loads(text)
            else:
                import yaml

                data = yaml.safe_load(text)
        except Exception as exc:
            raise JobFileError(
                f"job file is not valid {'JSON' if is_json else 'YAML'}: {exc}"
            ) from exc
        return cls.from_dict(data or {}, origin=origin)

    @classmethod
    def from_file(cls, path: str | Path) -> JobFile:
        path = Path(path)
        if not path.is_file():
            raise JobFileError(f"job file not found: {path}")
        suffix = path.suffix.lower()
        if suffix not in (".yaml", ".yml", ".json"):
            raise JobFileError(
                f"job file must be .yaml, .yml, or .json (got {suffix or 'no suffix'})"
            )
        return cls.from_text(
            path.read_text(encoding="utf-8"),
            origin=str(path),
            is_json=suffix == ".json",
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "pipeline": self.pipeline,
            "lesson": self.lesson.to_dict(),
            "course": self.course.to_dict() if self.course else None,
            "source_bundle": self.source_bundle.to_dict(),
            "options": self.options.to_dict(),
            "curriculum": self.curriculum.to_dict() if self.curriculum else None,
        }

    def with_options(self, **changes: Any) -> JobFile:
        """Return a copy with CLI-level option overrides applied."""
        merged = self.options.to_dict()
        merged.update({k: v for k, v in changes.items() if v is not None})
        return JobFile(
            lesson=self.lesson,
            source_bundle=self.source_bundle,
            options=RunOptions.from_dict(merged),
            schema_version=self.schema_version,
            origin=self.origin,
            curriculum=self.curriculum,
            pipeline=self.pipeline,
            course=self.course,
        )
