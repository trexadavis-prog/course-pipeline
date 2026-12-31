"""Curriculum extension seams: identifiers, precedence, and the Apply-format version.

Version 1 of the job file described one lesson against one spec tree. Courses,
curriculum maps, course-specific project instructions, and the LMS Apply
format all vary independently of the lesson, so the job carries an optional,
separately versioned ``curriculum`` section. This module owns the parts of
that section the rest of the engine reasons about:

* **Traversal-safe identifiers.** Every overlay id becomes part of a spec
  relpath, so ``validate_overlay_id`` admits only a conservative slug
  alphabet -- no separators, no dots-only segments, nothing an id could use
  to walk out of its folder.
* **Deterministic precedence.** :data:`PRECEDENCE` is the fixed order in
  which specification layers apply; later layers override earlier ones. The
  order is data here, applied by :mod:`lesson_engine.skillchain`, and written
  into every run's ``spec_precedence.json`` so a reader can see exactly which
  files governed a stage and in what order.
* **The Apply-format seam.** ``SUPPORTED_APPLY_FORMAT_VERSIONS`` names the
  versions the engine knows. Only the current format exists today; a new
  version is added here, given its own overlay document, and selected per
  job, so both versions coexist and the change stays localized.

Business rules do NOT live here. The curriculum map, course specification,
and project instructions are specification documents authored as data under
the spec source; this module only resolves where they live.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .errors import CurriculumError

#: Schema of the ``curriculum`` job section, versioned separately from the
#: job file so a curriculum change never forces a job-schema bump.
CURRICULUM_SCHEMA_VERSION = 1

#: Apply-format versions the engine can run. "1" is the current LMS Apply
#: module format, carried implicitly by every stage's base law. When the new
#: Apply-module requirements arrive they become "2": an overlay document at
#: :func:`apply_format_relpath` and one more entry here -- nothing else.
DEFAULT_APPLY_FORMAT_VERSION = "1"
SUPPORTED_APPLY_FORMAT_VERSIONS: tuple[str, ...] = (DEFAULT_APPLY_FORMAT_VERSION,)

#: ``[a-z0-9]`` start, then up to 63 of ``[a-z0-9._-]``. Lower-case only so an
#: id resolves to the same file on case-insensitive and case-sensitive disks.
OVERLAY_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")

# Layer labels, in precedence order (lowest first).
LAYER_BASE = "base"
LAYER_LESSON_TYPE = "lesson_type"
LAYER_COURSE = "course"
LAYER_CURRICULUM_MAP = "curriculum_map"
LAYER_PROJECT_INSTRUCTIONS = "project_instructions"
LAYER_APPLY_FORMAT = "apply_format"
LAYER_JOB_OVERRIDES = "job_overrides"

#: The deterministic precedence of specification layers. Base lesson rules
#: (skill entry, ``spec/*``, the phase override) come first; each later layer
#: overrides everything before it. Job-specific overrides are last because
#: they are the narrowest scope and the only layer a single run can add.
PRECEDENCE: tuple[str, ...] = (
    LAYER_BASE,
    LAYER_LESSON_TYPE,
    LAYER_COURSE,
    LAYER_CURRICULUM_MAP,
    LAYER_PROJECT_INSTRUCTIONS,
    LAYER_APPLY_FORMAT,
    LAYER_JOB_OVERRIDES,
)

#: Shared (not per-stage) curriculum documents live under this spec-root folder.
CURRICULUM_PREFIX = "curriculum/"
COURSES_SUBDIR = "courses"
MAPS_SUBDIR = "maps"
PROJECTS_SUBDIR = "projects"
APPLY_SUBDIR = "apply"
OVERRIDES_SUBDIR = "overrides"


def validate_overlay_id(value: Any, *, where: str) -> str:
    """Return ``value`` if it is a traversal-safe overlay identifier, else raise."""
    if not isinstance(value, str) or not value:
        raise CurriculumError(f"{where} must be a non-empty string identifier")
    if not OVERLAY_ID_PATTERN.match(value):
        raise CurriculumError(
            f"{where} {value!r} is not a safe identifier: use lower-case letters, "
            "digits, '.', '_' or '-', starting with a letter or digit, at most 64 "
            "characters, and no path separators"
        )
    if set(value) <= {"."}:
        raise CurriculumError(f"{where} {value!r} is not a safe identifier")
    return value


def validate_apply_format_version(value: Any, *, where: str) -> str:
    """The Apply-format version must be one the engine knows how to run."""
    version = str(value).strip() if value is not None else DEFAULT_APPLY_FORMAT_VERSION
    if version not in SUPPORTED_APPLY_FORMAT_VERSIONS:
        raise CurriculumError(
            f"{where} {version!r} is not a supported Apply-format version; the "
            f"engine supports {list(SUPPORTED_APPLY_FORMAT_VERSIONS)}"
        )
    return version


def validate_sha256(value: Any, *, where: str) -> str:
    digest = str(value).strip().lower()
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise CurriculumError(f"{where} is not a sha256 hex digest")
    return digest


# ---- where each overlay lives ------------------------------------------
def course_overlay_relpath(skill_base: str, course_id: str) -> str:
    """Per-stage course specification: ``skills/<slug>/courses/<course_id>.md``."""
    return f"{skill_base.strip('/')}/{COURSES_SUBDIR}/{course_id}.md"


def job_override_relpath(skill_base: str, override_id: str) -> str:
    """Per-stage job override: ``skills/<slug>/overrides/<override_id>.md``."""
    return f"{skill_base.strip('/')}/{OVERRIDES_SUBDIR}/{override_id}.md"


def curriculum_map_relpath(map_id: str, version: str) -> str:
    """Shared curriculum-map constraints: ``curriculum/maps/<id>/<version>.md``."""
    return f"{CURRICULUM_PREFIX}{MAPS_SUBDIR}/{map_id}/{version}.md"


def project_instructions_relpath(project_id: str) -> str:
    """Shared course project instructions: ``curriculum/projects/<id>.md``."""
    return f"{CURRICULUM_PREFIX}{PROJECTS_SUBDIR}/{project_id}.md"


def apply_format_relpath(version: str) -> str:
    """Shared Apply-format overlay: ``curriculum/apply/v<version>.md``."""
    return f"{CURRICULUM_PREFIX}{APPLY_SUBDIR}/v{version}.md"


@dataclass(frozen=True)
class SpecLayer:
    """One resolved entry of a stage's specification chain.

    ``required`` says whether the resolver demands the file: an identified
    curriculum map or job override that does not exist is a hard stop (the
    job asked for law that is not there), while a course overlay or an
    Apply-format document is optional -- most stages have nothing
    course-specific to say.
    """

    layer: str
    relpath: str
    required: bool
    present: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "layer": self.layer,
            "relpath": self.relpath,
            "required": self.required,
            "present": self.present,
        }
