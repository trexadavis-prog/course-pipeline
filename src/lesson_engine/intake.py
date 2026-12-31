"""Work coming back into a run from outside it.

The mirror image of :mod:`lesson_engine.approvals`. An approval is a person
deciding about work the engine produced; an intake is a person handing the
engine work it could not produce at all. Filming is the case that exists
today: the studio films from Agent 2's package and the production video links
come back, and Agent 5 cannot assemble a lesson page without them.

An external pipeline entry names what it hands back in ``delivers``. The
engine asks this seam for exactly those blocks, and:

* returning ``None`` means "nothing has come back yet", which halts the run in
  a resumable state rather than failing it -- the same contract an unanswered
  checkpoint has;
* returning a delivery that is missing a declared block, or carries a block
  the entry never declared, is an error. A half-delivery quietly accepted
  would reach Agent 5 as a page with no video in it.

Nothing here invents content in a real run. :class:`AutoDeliveryProvider` does
invent it, and says so in what it writes, because mocked mode has no studio.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from .errors import EngineError
from .runstore import read_pending_intake
from .sentinels import SentinelBlock

#: The block the studio hands back. Named here because two places need to
#: agree on it -- the pipeline's `delivers` list and the mock provider that
#: stands in for a studio -- and a literal in both is a literal that drifts.
VIDEO_LINKS_BLOCK = "video_links"
COURSE_SCAFFOLDING_BLOCK = "course_scaffolding"


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class IntakeError(EngineError):
    """A delivery that does not match what the pipeline entry declared."""


@dataclass(frozen=True)
class DeliveredWork:
    """What came back from outside, and who says so.

    ``blocks`` maps a declared block name to its payload text. The payload is
    written into the run exactly as given: this seam records a hand-back, it
    does not edit one.
    """

    step_id: str
    blocks: Mapping[str, str] = field(default_factory=dict)
    actor: str = "unknown"
    notes: str = ""
    at: str = field(default_factory=_now)

    def __post_init__(self) -> None:
        object.__setattr__(self, "blocks", {str(k): str(v) for k, v in (self.blocks or {}).items()})

    def check(self, declared: Sequence[str]) -> None:
        """Refuse a delivery that is not the one the pipeline asked for.

        Both directions are errors, and for the same reason: the pipeline's
        ``delivers`` list is the contract. A missing block means a downstream
        step's input never arrived; an extra one means content entering the
        run through a door nothing declared, which no gate is watching.
        """
        expected = set(declared)
        arrived = set(self.blocks)
        missing = sorted(expected - arrived)
        if missing:
            raise IntakeError(
                f"external step {self.step_id!r} declares it hands back {sorted(expected)}, "
                f"but the delivery carries no {missing}. Work that did not come back is not "
                "work the run can continue on."
            )
        extra = sorted(arrived - expected)
        if extra:
            raise IntakeError(
                f"external step {self.step_id!r} hands back {sorted(expected)}, but the "
                f"delivery also carries {extra}. Content entering a run through a door the "
                "pipeline never declared is content no gate is watching."
            )
        empty = sorted(name for name, payload in self.blocks.items() if not payload.strip())
        if empty:
            raise IntakeError(
                f"external step {self.step_id!r} handed back {empty} empty. An empty block "
                "is not a delivery; it is a missing one with a name on it."
            )

    def sentinels(self, types: Mapping[str, str] | None = None) -> dict[str, SentinelBlock]:
        """The delivery as sentinel blocks, so downstream reads it like any other."""
        kinds = dict(types or {})
        return {
            name: SentinelBlock(name=name, type=kinds.get(name, "json"), payload=payload)
            for name, payload in self.blocks.items()
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_id": self.step_id,
            "actor": self.actor,
            "notes": self.notes,
            "at": self.at,
            "blocks": dict(self.blocks),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> DeliveredWork:
        return cls(
            step_id=str(data["step_id"]),
            blocks=dict(data.get("blocks") or {}),
            actor=str(data.get("actor", "unknown")),
            notes=str(data.get("notes", "")),
            at=str(data.get("at") or _now()),
        )


@runtime_checkable
class IntakeProvider(Protocol):
    """Where work handed back into a run comes from."""

    name: str

    def request(self, payload: Mapping[str, Any]) -> DeliveredWork | None:
        """Return the delivery, or ``None`` to halt the run until it arrives."""
        ...


class NoIntakeProvider:
    """The default: nothing has come back, so the run waits.

    This is the honest answer for an engine nobody has handed anything to. It
    is not a failure -- filming takes days -- so the run halts where a person
    can resume it once the links exist.
    """

    name = "no-intake"

    def __init__(self) -> None:
        self.requests: list[Mapping[str, Any]] = []

    def request(self, payload: Mapping[str, Any]) -> DeliveredWork | None:
        self.requests.append(payload)
        return None


class ScriptedIntakeProvider:
    """Test/dev provider: a queued delivery per external step."""

    name = "scripted-intake"

    def __init__(self, script: Mapping[str, list[DeliveredWork]] | None = None):
        self.script = {k: list(v) for k, v in (script or {}).items()}
        self.requests: list[Mapping[str, Any]] = []

    def request(self, payload: Mapping[str, Any]) -> DeliveredWork | None:
        self.requests.append(payload)
        queue = self.script.get(str(payload.get("step_id")))
        if not queue:
            return None
        return queue.pop(0)


class FileIntakeProvider:
    """Stub for a real hand-back surface: a JSON file in the run directory.

    ``<run_dir>/intake/<step_id>.json``::

        {"actor": "studio", "notes": "filmed 20 Sep",
         "blocks": {"video_links": "{\\"version\\": 1, \\"links\\": [...]}"}}

    Absent file means the run halts and waits, exactly as an absent approval
    does. This is the same shape the file-backed approval provider uses, so
    the two seams look alike to whoever operates a run by hand.
    """

    name = "file-intake"

    def __init__(self, run_dir: str | Path):
        self.run_dir = Path(run_dir)
        self.dir = self.run_dir / "intake"

    def request(self, payload: Mapping[str, Any]) -> DeliveredWork | None:
        step_id = str(payload.get("step_id"))
        raw = read_pending_intake(self.run_dir, step_id)
        if raw is None:
            return None
        raw.setdefault("step_id", step_id)
        return DeliveredWork.from_dict(raw)


_VIDEO_LABEL = re.compile(r"(?im)^[ \t]*#{0,6}[ \t]*\**[ \t]*VIDEO[ \t]*#?[ \t]*(\d+)")


class AutoDeliveryProvider:
    """Mocked mode: stands in for the studio so a run can reach Agent 5.

    There is no camera behind a mocked run, so this fabricates the links --
    and every link it fabricates says ``mock`` in it, so a page assembled from
    one can never be mistaken for a filmed lesson.

    The count is not invented. It reads the script that was handed off and
    returns one link per labelled video, so a mocked run exercises the same
    "every video has a link" rule a real delivery has to satisfy.
    """

    name = "auto-delivery"

    def __init__(self, *, actor: str = "mock-studio", base: str = "https://mock.invalid/video"):
        self.actor = actor
        self.base = base.rstrip("/")
        self.requests: list[Mapping[str, Any]] = []

    def request(self, payload: Mapping[str, Any]) -> DeliveredWork:
        self.requests.append(payload)
        step_id = str(payload.get("step_id"))
        lesson_id = str(payload.get("lesson_id") or "lesson")
        numbers = self.video_numbers(str(payload.get("handed_text") or ""))
        links = [
            {"video": number, "url": f"{self.base}/{lesson_id}/video-{number}.mp4"}
            for number in numbers
        ]
        blocks = {}
        for name in payload.get("delivers") or ():
            if str(name) == VIDEO_LINKS_BLOCK:
                blocks[str(name)] = json.dumps({"version": 1, "links": links}, indent=2)
            elif str(name) == COURSE_SCAFFOLDING_BLOCK:
                blocks[str(name)] = (
                    "# Course Outline Scaffolding\n\n"
                    "SME-authored 4-unit course scope and 32-lesson sequence."
                )
            else:  # pragma: no cover - no other delivered block exists yet
                blocks[str(name)] = json.dumps({"version": 1, "mock": True}, indent=2)
        return DeliveredWork(
            step_id=step_id,
            blocks=blocks,
            actor=self.actor,
            notes="fabricated in mocked mode; no lesson was filmed",
        )

    @staticmethod
    def video_numbers(text: str) -> tuple[str, ...]:
        """The video numbers the handed-off script labels, in order, deduplicated.

        A script with no labelled video still gets one link. A lesson with no
        video at all is not a thing the pipeline makes, so returning nothing
        would hand Agent 5 an empty delivery and stop the run on a fact about
        the fixture rather than about the lesson.
        """
        seen: list[str] = []
        for found in _VIDEO_LABEL.finditer(text):
            number = found.group(1)
            if number not in seen:
                seen.append(number)
        return tuple(seen) or ("1",)
