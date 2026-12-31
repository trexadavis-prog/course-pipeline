"""Skill-folder resolution: turning a registry row into a spec chain.

The permanent home for a stage's law is its skill folder::

    skills/
      <step_id>/          # folder name = registry slug, verbatim
        SKILL.md             # lean entry point, written after the fixed-point run
        P1.md / P2.md ...    # phase overrides -- present only where a phase differs
        capstone.md          # lesson-type override
        spec/                # the verbatim migrated law (Pivot Prompt C)
        golden/              # curated golden artifacts -- NOT part of the chain

A registry row that declares ``skill`` resolves its chain from that folder;
a row still declaring explicit ``spec_docs`` keeps them (the transition state
until Pivot Prompt C re-homes the corpus). Either way the chain is what the
agent must read IN FULL, and what the attestation check verifies against.

Chain order encodes the precedence rule the specs already state -- the
phase-specific override comes AFTER the base, because later files override
earlier ones and phase-specific overrides all-phases:

    SKILL.md -> spec/* (sorted) -> P<phase>.md -> <lesson_type>.md

``SKILL.md`` joins the chain when it exists; Pivot Prompt C creates folders
without one (skill entry points are distilled later from the fixed-point run),
and a folder whose chain resolves EMPTY is a hard-stop finding, not a silent
pass -- an empty chain means the stage would generate governed by nothing.

Curriculum layers
-----------------
When the job carries a ``curriculum`` section, further layers follow the
base and lesson-type law in the fixed order of
:data:`lesson_engine.curriculum.PRECEDENCE`::

    course        skills/<slug>/courses/<course_id>.md        (optional)
    curriculum_map   curriculum/maps/<id>/<version>.md        (required)
    project_instructions  curriculum/projects/<id>.md         (required)
    apply_format  curriculum/apply/v<version>.md              (optional)
    job_overrides skills/<slug>/overrides/<id>.md ...         (required)

"Required" means the job named it, so its absence is a load failure and a
hard stop; "optional" means most stages legitimately have nothing to say at
that layer. :func:`resolve_spec_layers` returns the labelled layers (present
or not) so a run can record exactly what governed it; ``resolve_spec_chain``
is the flat list of relpaths the agent must load.
"""

from __future__ import annotations

from .curriculum import (
    LAYER_APPLY_FORMAT,
    LAYER_BASE,
    LAYER_COURSE,
    LAYER_CURRICULUM_MAP,
    LAYER_JOB_OVERRIDES,
    LAYER_LESSON_TYPE,
    LAYER_PROJECT_INSTRUCTIONS,
    SpecLayer,
    apply_format_relpath,
    course_overlay_relpath,
    curriculum_map_relpath,
    job_override_relpath,
    project_instructions_relpath,
)
from .job import CurriculumContext
from .registry import StepDefinition
from .specs import SpecSource

SKILL_ENTRY = "SKILL.md"
SPEC_SUBDIR = "spec"


def resolve_spec_layers(
    step: StepDefinition,
    source: SpecSource,
    *,
    phase: str,
    lesson_type: str,
    curriculum: CurriculumContext | None = None,
) -> tuple[SpecLayer, ...]:
    """Every specification layer that governs this stage, in precedence order.

    Base law (skill entry, ``spec/*``, the phase override) is always present
    when a file exists; the lesson-type override is present when its file
    exists; curriculum layers appear only when the job names them. A layer
    with ``required=True`` and ``present=False`` is a resolved-but-missing
    document: the caller's load will fail on it, which is the intended
    hard stop.
    """
    if not step.skill:
        return tuple(
            SpecLayer(LAYER_BASE, relpath, required=True, present=source.exists(relpath))
            for relpath in step.spec_docs
        )

    base = step.skill.strip("/")
    layers: list[SpecLayer] = []
    seen: set[str] = set()

    def add(layer: str, relpath: str, *, required: bool) -> None:
        if relpath in seen:
            return
        present = source.exists(relpath)
        if not present and not required:
            return
        seen.add(relpath)
        layers.append(SpecLayer(layer, relpath, required=required, present=present))

    add(LAYER_BASE, f"{base}/{SKILL_ENTRY}", required=False)
    for relpath in sorted(source.list_dir(f"{base}/{SPEC_SUBDIR}")):
        add(LAYER_BASE, relpath, required=False)
    add(LAYER_BASE, f"{base}/P{phase}.md", required=False)
    add(LAYER_LESSON_TYPE, f"{base}/{lesson_type}.md", required=False)

    if curriculum is not None:
        if curriculum.course_id:
            add(LAYER_COURSE, course_overlay_relpath(base, curriculum.course_id), required=False)
        if curriculum.curriculum_map is not None:
            ref = curriculum.curriculum_map
            add(LAYER_CURRICULUM_MAP, curriculum_map_relpath(ref.id, ref.version), required=True)
        if curriculum.project_instructions is not None:
            add(
                LAYER_PROJECT_INSTRUCTIONS,
                project_instructions_relpath(curriculum.project_instructions.id),
                required=True,
            )
        add(
            LAYER_APPLY_FORMAT,
            apply_format_relpath(curriculum.apply_format_version),
            required=False,
        )
        for override in curriculum.overrides:
            add(LAYER_JOB_OVERRIDES, job_override_relpath(base, override), required=True)

    return tuple(layers)


def resolve_spec_chain(
    step: StepDefinition,
    source: SpecSource,
    *,
    phase: str,
    lesson_type: str,
    curriculum: CurriculumContext | None = None,
) -> tuple[str, ...]:
    """The relpaths this stage's agent must load in full, in precedence order.

    ``phase`` and ``lesson_type`` come from the JOB's lesson identity, not the
    registry row -- a wildcard row still resolves the override files for the
    concrete lesson it is running. Without a curriculum section the chain is
    exactly the pre-curriculum chain; with one, the curriculum layers follow.
    """
    return tuple(
        layer.relpath
        for layer in resolve_spec_layers(
            step, source, phase=phase, lesson_type=lesson_type, curriculum=curriculum
        )
    )
