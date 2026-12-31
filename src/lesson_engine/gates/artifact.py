"""Reading a lesson artifact by label, never by position.

The gate rules C migrated are mostly about things *inside* one sentinel block:
video #3, the EXPLORE module, the LOOK FOR that belongs only to module #2.
Sentinel blocks are addressed by name (``ctx.blocks[name]``), and this module
extends the same discipline one level down: everything inside a block is found
by the label it carries, never by how far down the payload it sits.

    "Gates address blocks by name only. Section ordering differs between
     phases, so positional indexing is structurally unsafe."  -- CLAUDE.md

There is no fallback to counting. If a video carries no ``#N`` label, this
parser does not decide it must be the next one -- it records an *unlabelled*
segment and moves on. That is what makes C's ``labelled_input`` determinism
class honest: a rule in that class is one whose target is found here, and
:class:`LessonArtifact` reports plainly when the label it needs is absent so
the rule can degrade to its ``critic_counterpart`` instead of guessing.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any

from ..sentinels import SentinelBlock
from .configs import GateConfig, GateConfigError, compile_patterns, load_gate_config

_WORD = re.compile(r"[A-Za-z0-9'’-]+")


def count_words(text: str) -> int:
    """Words, counted the way a word budget means it."""
    return len(_WORD.findall(text))


@dataclass(frozen=True)
class Segment:
    """One labelled segment: a recorded video, or a live module.

    ``number`` is the number the segment's own label declares. It is a string
    because the corpus writes them as text ("#2"), and because comparing
    ``"2"`` to a config's ``["2", "3"]`` must not depend on int coercion.
    """

    kind: str
    number: str | None
    label: str
    body: str
    line_offset: int
    label_id: str = ""
    retired_label: str | None = None
    attrs: Mapping[str, Any] = field(default_factory=dict)

    @property
    def is_labelled(self) -> bool:
        return self.number is not None

    def lines(self) -> list[str]:
        return self.body.splitlines()

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "number": self.number,
            "label": self.label,
            "label_id": self.label_id,
            "retired_label": self.retired_label,
            "words": count_words(self.body),
        }


@dataclass(frozen=True)
class Video(Segment):
    """A recorded-teacher video segment."""

    link: str | None = None
    transcript: str = ""
    counted_words: int = 0
    excluded_lines: tuple[str, ...] = ()


@dataclass(frozen=True)
class Module(Segment):
    """A live teacher (or student) module segment."""

    audience: str | None = None
    #: ALL-CAPS type names in the order the module writes them. Empty means
    #: the module did not label its types -- NOT that it has none.
    types: tuple[str, ...] = ()
    options: tuple[str, ...] = ()
    recommended: tuple[str, ...] = ()
    fields: Mapping[str, list[str]] = field(default_factory=dict)


class LessonArtifact:
    """A parsed view of one stage's output, addressed by label.

    Construction never raises on messy content. A gate's job is to report a
    problem with a quoted violation, so anything this parser cannot understand
    becomes an observable fact on the artifact (an unlabelled segment, a
    retired label, an unknown field) rather than an exception that would deny
    the gate the chance to say so.
    """

    def __init__(
        self,
        blocks: Mapping[str, SentinelBlock],
        *,
        config: GateConfig | None = None,
        raw_output: str = "",
    ):
        self.blocks = dict(blocks)
        self.raw_output = raw_output
        self.config = config or load_gate_config()
        self._labels = self.config["labels"]
        self._roles = self._labels.get("block_roles") or {}

    # ---- block roles ----------------------------------------------------
    def role_blocks(self, role: str) -> list[SentinelBlock]:
        """Blocks filling a declared role, matched by sentinel NAME.

        An unknown role is an error rather than an empty list: a gate asking
        for a role nobody declared has a typo, and returning nothing would
        make it silently pass.
        """
        spec = self._roles.get(role)
        if spec is None:
            raise GateConfigError(
                f"unknown block role {role!r}; artifact_labels.yaml declares {sorted(self._roles)}"
            )
        names = set(spec.get("sentinel_names") or ())
        return [block for name, block in self.blocks.items() if name in names]

    def role_text(self, role: str) -> str:
        return "\n".join(block.payload for block in self.role_blocks(role))

    def all_text(self) -> str:
        """Every block payload. Used by rules whose target is `lesson_text`."""
        return "\n".join(block.payload for block in self.blocks.values())

    # ---- labelled segments ----------------------------------------------
    def _split_segments(
        self, text: str, spec: Mapping[str, Any], kind: str, *, where: str
    ) -> list[Segment]:
        patterns = compile_patterns(spec.get("label_patterns") or (), where=where)
        lines = text.splitlines()
        marks: list[tuple[int, re.Match[str], dict[str, Any]]] = []
        for index, line in enumerate(lines):
            for pattern, meta in patterns:
                match = pattern.search(line)
                if match:
                    marks.append((index, match, meta))
                    break

        segments: list[Segment] = []
        for position, (start, match, meta) in enumerate(marks):
            stop = marks[position + 1][0] if position + 1 < len(marks) else len(lines)
            groups = match.groupdict()
            segments.append(
                Segment(
                    kind=kind,
                    number=groups.get("number"),
                    label=lines[start].strip(),
                    body="\n".join(lines[start + 1 : stop]),
                    line_offset=start,
                    label_id=str(meta.get("id") or ""),
                    retired_label=(
                        str(meta.get("retired")) if meta.get("current") is False else None
                    ),
                    attrs={k: v for k, v in groups.items() if k != "number"},
                )
            )
        return segments

    def videos(self) -> list[Video]:
        """Recorded video segments, in the order the artifact writes them.

        Order here is presentation only. No gate may index this list; every
        gate keys on :attr:`Video.number`.
        """
        spec = self._labels.get("videos") or {}
        text = self.role_text("learn_it_scripts")
        excluded = compile_patterns(
            spec.get("excluded_from_word_count") or (),
            where="artifact_labels.yaml:videos.excluded_from_word_count",
        )
        transcript_marker = str(spec.get("transcript_marker") or "Transcript:")
        link_marker = str(spec.get("link_marker") or "Link:")

        videos: list[Video] = []
        for segment in self._split_segments(
            text, spec, "video", where="artifact_labels.yaml:videos.label_patterns"
        ):
            link: str | None = None
            transcript_lines: list[str] = []
            skipped: list[str] = []
            counted: list[str] = []
            in_transcript = False

            for line in segment.lines():
                stripped = line.strip()
                if stripped.replace("*", "").startswith(link_marker):
                    link = stripped.split(":", 1)[1].strip() or None
                    continue
                if stripped.replace("*", "").startswith(transcript_marker):
                    in_transcript = True
                    continue
                if not in_transcript:
                    continue
                transcript_lines.append(line)
                if any(pattern.search(line) for pattern, _ in excluded):
                    skipped.append(stripped)
                else:
                    counted.append(line)

            videos.append(
                Video(
                    kind="video",
                    number=segment.number,
                    label=segment.label,
                    body=segment.body,
                    line_offset=segment.line_offset,
                    label_id=segment.label_id,
                    retired_label=segment.retired_label,
                    attrs=segment.attrs,
                    link=link,
                    transcript="\n".join(transcript_lines),
                    counted_words=count_words("\n".join(counted)),
                    excluded_lines=tuple(skipped),
                )
            )
        return videos

    def type_line(self, line: str) -> str | None:
        """The module- or source-type name a line declares, if it declares one.

        Two recognisers, for the reason stated in artifact_labels.yaml: the
        corpus writes these names in ALL CAPS in one phase's document and in
        Title Case in the other two, and reading only one casing would report
        half the corpus as unlabelled.
        """
        spec = self._labels.get("modules") or {}
        match = re.match(
            str(spec.get("type_line_pattern") or r"^\s*\**([A-Z][A-Za-z ]{2,40}?)\**\s*$"),
            line,
        )
        if not match:
            return None
        name = match.group("type").strip()
        if name.isupper():
            return name
        vocabulary = {str(v).upper() for v in (spec.get("type_vocabulary") or ())}
        return name if name.upper() in vocabulary else None

    def modules(self) -> list[Module]:
        spec = self._labels.get("modules") or {}
        text = self.role_text("apply_it_teacher") + "\n" + self.role_text("apply_it_student")
        option_re = re.compile(str(spec.get("option_pattern") or r"^\s*Option ([A-Z])"))
        recommended_marker = str(spec.get("recommended_marker") or "Recommended: Yes")
        field_re = re.compile(str((self._labels.get("fields") or {}).get("pattern") or r"^(?!x)x"))

        modules: list[Module] = []
        for segment in self._split_segments(
            text, spec, "module", where="artifact_labels.yaml:modules.label_patterns"
        ):
            types: list[str] = []
            options: list[str] = []
            recommended: list[str] = []
            fields: dict[str, list[str]] = {}
            current_type: str | None = None

            for line in segment.lines():
                stripped = line.strip()
                if not stripped:
                    continue
                # Options first: `Option A` would otherwise read as a type name.
                option_match = option_re.match(line)
                if option_match:
                    options.append(option_match.group("letter"))
                    continue
                type_name = self.type_line(line)
                if type_name:
                    current_type = type_name
                    types.append(current_type)
                    continue
                if stripped.replace("*", "").strip() == recommended_marker:
                    # The marker belongs to the module type it sits under --
                    # "a plain `Recommended: Yes` line directly under that
                    # module's ALL-CAPS name" (P2-G06).
                    recommended.append(current_type or "")
                    continue
                field_match = field_re.match(line)
                if field_match:
                    label = field_match.group("label").strip()
                    fields.setdefault(label, []).append(field_match.group("value").strip())

            modules.append(
                Module(
                    kind="module",
                    number=segment.number,
                    label=segment.label,
                    body=segment.body,
                    line_offset=segment.line_offset,
                    label_id=segment.label_id,
                    retired_label=segment.retired_label,
                    attrs=segment.attrs,
                    audience=segment.attrs.get("audience"),
                    types=tuple(types),
                    options=tuple(options),
                    recommended=tuple(recommended),
                    fields=fields,
                )
            )
        return modules

    def retired_labels(self) -> list[Segment]:
        """Segments written with a label spelling the corpus retired."""
        return [s for s in (*self.videos(), *self.modules()) if s.retired_label]

    # ---- inline elements -------------------------------------------------
    def inline_elements(self, name: str) -> dict[str, list[str]]:
        """Inline labelled elements, grouped by the video number they sit in.

        Prop demonstrations and immersive moments live inside a video toggle
        (P2-G07 confines both to videos #2 and #3), so the useful answer is
        which video each one is in -- keyed, again, by the video's own label.
        """
        spec = (self._labels.get("inline_elements") or {}).get(name)
        if spec is None:
            raise GateConfigError(
                f"unknown inline element {name!r}; artifact_labels.yaml "
                f"declares {sorted(self._labels.get('inline_elements') or {})}"
            )
        patterns = [re.compile(p) for p in (spec.get("patterns") or ())]
        found: dict[str, list[str]] = {}
        for video in self.videos():
            key = video.number if video.number is not None else "__unlabelled__"
            for pattern in patterns:
                for match in pattern.finditer(video.body):
                    found.setdefault(key, []).append(match.group(0))
        return found

    # ---- fields ----------------------------------------------------------
    def field_values(self, label: str) -> list[str]:
        """Every ``Label: value`` line with this label, from any block."""
        pattern = re.compile(str((self._labels.get("fields") or {}).get("pattern") or r"^(?!x)x"))
        values: list[str] = []
        for line in self.all_text().splitlines():
            match = pattern.match(line)
            if match and match.group("label").strip() == label:
                values.append(match.group("value").strip())
        return values

    # ---- reporting -------------------------------------------------------
    def summary(self) -> dict[str, Any]:
        videos = self.videos()
        modules = self.modules()
        return {
            "blocks": sorted(self.blocks),
            "videos": [v.to_dict() for v in videos],
            "modules": [m.to_dict() for m in modules],
            "unlabelled_videos": sum(1 for v in videos if not v.is_labelled),
            "unlabelled_modules": sum(1 for m in modules if not m.is_labelled),
            "retired_labels": [s.label for s in self.retired_labels()],
        }

    def __iter__(self) -> Iterator[SentinelBlock]:
        return iter(self.blocks.values())
