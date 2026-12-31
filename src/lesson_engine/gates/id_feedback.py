"""The deterministic half of the ID feedback corpus.

Most of the `Peer Review Checklist` is already enforced by gates that exist
for other reasons -- the BC/AD convention and the banned-phrase scan are hard
caps, the vocabulary rule is P2-G08, the link check is P2-G09. This gate
covers the five items the ID asked for that nothing else does:

* every Learn It video carries its prop-prep line          (ID-40)
* every interactive activity has an inline answer-key table (ID-20)
* every activity carries a time estimate                    (ID-24)
* the post-lesson lists are tables, not bullets             (ID-42)
* the first-listed activity in each module is surfaced      (ID-19, reports)

Every item's disposition -- gate, judgment, no rule in the corpus, or
out of scope -- is recorded in ``registry/gate_config/id_feedback.yaml``, and
``tests/test_id_feedback_corpus.py`` asserts the table covers the whole
checklist. That is the part that matters: a checklist item silently dropped is
indistinguishable from one that passed.

Two of these five REPORT rather than fail, and both because the ID's own
wording asks to be shown something rather than to have it changed.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

from .artifact import LessonArtifact
from .blockread import quoted
from .configs import GateConfig, SourceRef, load_gate_config
from .protocol import SEVERITY_ERROR, SEVERITY_WARNING, GateContext, GateFinding, GateVerdict

GATE_ID = "id_feedback"

#: Activity kinds the ID names as needing an answer key: "every game,
#: competition, puzzle, sorting task, match-up, or similar interactive
#: activity". "Or similar" is an open category, so this is the named list and
#: nothing more -- guessing at the rest would invent the enumeration the
#: source declined to write.
_INTERACTIVE = ("game", "competition", "puzzle", "sorting", "sort ", "match-up", "match up")

#: The ID's own escape hatch: "Skip activities that are inherently subjective
#: ... and add a one-line note inline stating 'Subjective — no answer key
#: needed.'"
_SUBJECTIVE = re.compile(r"(?i)subjective\s*[—–-]\s*no answer key needed")

_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
_TIME_ESTIMATE = re.compile(r"(?i)\b\d+\s*(?:-\s*\d+\s*)?(?:min|mins|minutes)\b")
_PROP_PREP = re.compile(r"(?i)\(props to prep for this video:")

POST_LESSON_LISTS = ("Prop List", "Links Needed", "Handouts Needed")


def _quote(text: str, limit: int = 110) -> str:
    """Evidence for a finding. 110 characters is this gate's limit, not a shared one."""
    return quoted(text, limit)


class IDFeedbackGate:
    """The ID checklist items no other gate covers."""

    gate_id = GATE_ID

    def __init__(self, *, config: GateConfig | None = None):
        self.config = config or load_gate_config()

    def _source(self) -> SourceRef:
        data = self.config["id_feedback"]
        return SourceRef.from_dict(data.get("source"), where="id_feedback.yaml:source")

    def _item(self, item_id: str) -> Mapping[str, Any]:
        items: Iterable[Mapping[str, Any]] = self.config["id_feedback"].get("items") or ()
        for item in items:
            if item.get("id") == item_id:
                return item
        return {}

    def _finding(
        self, item_id: str, code: str, message: str, *, severity: str = SEVERITY_ERROR
    ) -> GateFinding:
        item = self._item(item_id)
        return GateFinding(
            code=code,
            message=f"{item_id}: {message}",
            severity=severity,
            hint=(
                f'the ID checklist says: "{" ".join(str(item.get("text", "")).split())}"'
                f" ({item.get('section', '')})"
            ),
        )

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        artifact = LessonArtifact(ctx.blocks, config=self.config, raw_output=ctx.raw_output)
        findings: list[GateFinding] = []
        metadata: dict[str, Any] = {}

        findings.extend(self._prop_prep_lines(artifact))
        findings.extend(self._answer_keys(artifact))
        findings.extend(self._time_estimates(artifact))
        findings.extend(self._post_lesson_lists(artifact))
        surfaced, top_findings = self._top_of_list(artifact)
        findings.extend(top_findings)
        metadata["top_of_list_activities"] = surfaced

        return GateVerdict.from_findings(
            self.gate_id, findings, attempt=ctx.attempt, metadata=metadata
        )

    # ---- ID-40 ----------------------------------------------------------
    def _prop_prep_lines(self, artifact: LessonArtifact) -> list[GateFinding]:
        """Presence is exact; completeness is not, and is not claimed.

        "the italicized prop-prep line at the top of each video lists every
        object the teacher touches" -- whether it lists EVERY object requires
        reading the script against the line. This checks that the line is
        there, and the finding says which half it checked.
        """
        findings: list[GateFinding] = []
        for video in artifact.videos():
            body = video.transcript or video.body
            if _PROP_PREP.search(body):
                continue
            findings.append(
                self._finding(
                    "ID-40",
                    "missing_prop_prep_line",
                    f"video #{video.number or '(unlabelled)'} has no prop-prep line. "
                    "Write '(Props to prep for this video: …)' as the first line "
                    "under Transcript:, or '(Props to prep for this video: none.)' "
                    "if it uses none. Presence is what this gate checks; whether "
                    "the line lists every object the teacher touches is a reading "
                    "of the script.",
                )
            )
        return findings

    # ---- ID-20 ----------------------------------------------------------
    def _answer_keys(self, artifact: LessonArtifact) -> list[GateFinding]:
        """An interactive activity needs an answer-key table immediately after it."""
        findings: list[GateFinding] = []
        for module in artifact.modules():
            lines = module.lines()
            for index, line in enumerate(lines):
                lowered = line.lower()
                if not any(kind in lowered for kind in _INTERACTIVE):
                    continue
                following = lines[index + 1 : index + 12]
                if any(_TABLE_ROW.match(f) for f in following):
                    continue
                if any(_SUBJECTIVE.search(f) for f in (line, *following)):
                    continue
                findings.append(
                    self._finding(
                        "ID-20",
                        "missing_answer_key",
                        f"module #{module.number or '?'} has an interactive activity "
                        f"with no answer-key table inline after it: {_quote(line)}. "
                        "The key must be a table, immediately after the activity -- "
                        "not at the end of the lesson and not in a separate "
                        "document. If the activity is inherently subjective, write "
                        "'Subjective — no answer key needed.' inline.",
                    )
                )
        return findings

    # ---- ID-24 ----------------------------------------------------------
    def _time_estimates(self, artifact: LessonArtifact) -> list[GateFinding]:
        """Every learning activity carries a time estimate in minutes."""
        findings: list[GateFinding] = []
        for module in artifact.modules():
            if (module.audience or "Teacher") != "Teacher":
                continue
            for type_name in module.types:
                section = self._section_of(module.body, type_name)
                if section is None or _TIME_ESTIMATE.search(section):
                    continue
                findings.append(
                    self._finding(
                        "ID-24",
                        "missing_time_estimate",
                        f"module #{module.number or '?'} {type_name} carries no time "
                        "estimate in minutes, so the teacher cannot make selections",
                    )
                )
        return findings

    @staticmethod
    def _section_of(body: str, type_name: str) -> str | None:
        """The lines belonging to one module type, up to the next type line."""
        lines = body.splitlines()
        start = None
        for index, line in enumerate(lines):
            if line.strip().strip("*").strip() == type_name:
                start = index
                break
        if start is None:
            return None
        for index in range(start + 1, len(lines)):
            stripped = lines[index].strip().strip("*").strip()
            if stripped and stripped.isupper() and ":" not in stripped:
                return "\n".join(lines[start:index])
        return "\n".join(lines[start:])

    # ---- ID-42 ----------------------------------------------------------
    def _post_lesson_lists(self, artifact: LessonArtifact) -> list[GateFinding]:
        """The three production-handoff lists must be tables, where they appear.

        CONFLICT, handled explicitly rather than resolved: the Step 1 documents
        retired the Post-Lesson Structure Check from the lesson page on Aug 13,
        2026 while saying the check is still required as pre-delivery
        verification. So this does NOT require the lists to be present -- that
        would contradict a Step 1 non-negotiable -- and checks only that a list
        the artifact does carry is rendered as a table.
        """
        text = artifact.all_text()
        lines = text.splitlines()
        findings: list[GateFinding] = []
        for name in POST_LESSON_LISTS:
            for index, line in enumerate(lines):
                if name.lower() not in line.lower():
                    continue
                if ":" not in line and not line.strip().strip("*#").strip().lower().startswith(
                    name.lower()
                ):
                    continue
                following = [f for f in lines[index + 1 : index + 8] if f.strip()]
                if not following:
                    continue
                if any(_TABLE_ROW.match(f) for f in following):
                    break
                findings.append(
                    self._finding(
                        "ID-42",
                        "post_lesson_list_not_a_table",
                        f"the {name} is not rendered as a table; the first line "
                        f"under it is {_quote(following[0])}. All three lists must "
                        "be tables with clear column headers so the production "
                        "team can scan them.",
                    )
                )
                break
        return findings

    # ---- ID-19 (reports) -------------------------------------------------
    def _top_of_list(self, artifact: LessonArtifact) -> tuple[dict[str, Any], list[GateFinding]]:
        """Surface the first-listed activity per module type.

        Reports rather than fails: "Surface these to the Instructional Designer
        so they can verify the top-listed activity is the one being recommended
        as best -- not just the first one drafted." The ID asked to be shown
        them, not to have them changed.
        """
        surfaced: dict[str, Any] = {}
        findings: list[GateFinding] = []
        for module in artifact.modules():
            if (module.audience or "Teacher") != "Teacher":
                continue
            per_module: dict[str, str] = {}
            for type_name in module.types:
                section = self._section_of(module.body, type_name)
                if not section:
                    continue
                body_lines = [
                    line.strip()
                    for line in section.splitlines()[1:]
                    if line.strip() and not line.strip().startswith("Recommended")
                ]
                if body_lines:
                    per_module[type_name] = body_lines[0][:120]
            if per_module:
                surfaced[module.number or "?"] = per_module
        if surfaced:
            findings.append(
                self._finding(
                    "ID-19",
                    "top_of_list_activity",
                    "first-listed activity per module, for the ID to confirm it is "
                    f"the one recommended as best rather than the first drafted: "
                    f"{surfaced}",
                    severity=SEVERITY_WARNING,
                )
            )
        return surfaced, findings
