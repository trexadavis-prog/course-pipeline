"""Typed model-routing reasons and how a lesson acquires one.

Gemini 3.8 Flash is the only generation model (ADR 0009), so a route reason no
longer chooses a model. It is the lesson's classification, typed here so that
it is recorded the same way on every call and on the run: a reviewer reading
``model_calls.json`` can see that a lesson was a capstone, a gold fixture or a
sensitive faith-source correction without re-deriving it. A route reason is one
of :data:`ROUTE_REASONS`; nothing else is accepted anywhere a reason travels,
and it travels as a field, never as a free-form string in a context mapping, so
a model cannot reclassify its own request.

Two kinds of reason exist:

* **Requested** reasons come from the job file (``options.route_reason``).
  ``standard`` is the default. The other five name the situations
  ``docs/model-routing-policy.md`` singles out for a reviewer's attention.
* **Derived** reasons are decided by code from facts the repository already
  records. ``capstone`` is derived from the lesson type: CLAUDE.md's registry
  treats ``unit_capstone_review`` as "a distinct type with its own spec", so a
  capstone job is classified without anyone having to remember to ask.

No other derivation exists. In particular nothing here decides that a lesson
is "nuanced", a "voice rescue", or a "sensitive faith or source correction":
the repository records no rule for recognising those, so they stay requested
reasons a human puts on the job.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .errors import RoutingError

ROUTE_STANDARD = "standard"
ROUTE_GOLD_FIXTURE = "gold_fixture"
ROUTE_CAPSTONE = "capstone"
ROUTE_NUANCED = "nuanced"
ROUTE_VOICE_RESCUE = "voice_rescue"
ROUTE_SENSITIVE_FAITH_SOURCE = "sensitive_faith_source"

#: Every reason the engine recognises. The router rejects anything else.
ROUTE_REASONS = frozenset(
    {
        ROUTE_STANDARD,
        ROUTE_GOLD_FIXTURE,
        ROUTE_CAPSTONE,
        ROUTE_NUANCED,
        ROUTE_VOICE_RESCUE,
        ROUTE_SENSITIVE_FAITH_SOURCE,
    }
)

#: Lesson types the repository already treats as the capstone. The registry key
#: is ``unit_capstone_review`` (CLAUDE.md, registry row table); ``runner.py``
#: maps the job-file spelling ``capstone`` onto it for the run envelope.
CAPSTONE_LESSON_TYPES = frozenset({"unit_capstone_review", "capstone"})

#: Where a classification came from, recorded next to the reason so a reviewer
#: can tell a requested classification from a derived one.
SOURCE_JOB = "job"
SOURCE_LESSON_TYPE = "lesson_type"
SOURCE_DEFAULT = "default"


def validate_route_reason(
    value: Any, *, where: str, allowed: frozenset[str] = ROUTE_REASONS
) -> str:
    """Return ``value`` as a route reason, or raise :class:`RoutingError`."""
    if not isinstance(value, str) or value not in allowed:
        raise RoutingError(f"{where} must be one of {', '.join(sorted(allowed))}; got {value!r}")
    return value


@dataclass(frozen=True)
class RouteClassification:
    """The reason a lesson routes the way it does, and who said so."""

    reason: str
    source: str
    lesson_type: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "route_reason": self.reason,
            "source": self.source,
            "lesson_type": self.lesson_type,
        }


def classify_lesson(*, requested: str, lesson_type: str) -> RouteClassification:
    """Deterministically classify one lesson.

    An explicit request wins. Otherwise a capstone lesson type derives
    ``capstone``; otherwise the lesson is ``standard``. Nothing here reads model
    output, so a model cannot promote its own request.
    """
    reason = validate_route_reason(requested, where="options.route_reason", allowed=ROUTE_REASONS)
    if reason != ROUTE_STANDARD:
        return RouteClassification(reason=reason, source=SOURCE_JOB, lesson_type=lesson_type)
    if lesson_type in CAPSTONE_LESSON_TYPES:
        return RouteClassification(
            reason=ROUTE_CAPSTONE, source=SOURCE_LESSON_TYPE, lesson_type=lesson_type
        )
    return RouteClassification(
        reason=ROUTE_STANDARD, source=SOURCE_DEFAULT, lesson_type=lesson_type
    )


def classify_job(job: Any) -> RouteClassification:
    """Classify a job-file-like object (``job.options.route_reason``, ``job.lesson.lesson_type``).

    Tolerates objects without those attributes so the gates' fixtures and the
    reference runner's minimal jobs still classify as ``standard``.
    """
    options = getattr(job, "options", None)
    lesson = getattr(job, "lesson", None)
    requested = getattr(options, "route_reason", ROUTE_STANDARD)
    lesson_type = str(getattr(lesson, "lesson_type", "") or "")
    return classify_lesson(requested=str(requested), lesson_type=lesson_type)


def lesson_route_reason(job: Any) -> str:
    """The typed reason every model call for ``job``'s lesson carries."""
    return classify_job(job).reason


__all__ = [
    "CAPSTONE_LESSON_TYPES",
    "ROUTE_CAPSTONE",
    "ROUTE_GOLD_FIXTURE",
    "ROUTE_NUANCED",
    "ROUTE_REASONS",
    "ROUTE_SENSITIVE_FAITH_SOURCE",
    "ROUTE_STANDARD",
    "ROUTE_VOICE_RESCUE",
    "SOURCE_DEFAULT",
    "SOURCE_JOB",
    "SOURCE_LESSON_TYPE",
    "RouteClassification",
    "classify_job",
    "classify_lesson",
    "lesson_route_reason",
    "validate_route_reason",
]
