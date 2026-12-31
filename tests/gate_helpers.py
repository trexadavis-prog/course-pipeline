"""Builders for gate tests: a compliant lesson, and knobs to break one thing.

Every gate test starts from :func:`lesson` -- an artifact that passes the whole
suite -- and perturbs exactly one thing. That shape matters: a fixture built to
fail one gate usually fails four, and a test asserting "this fails" then proves
nothing about the gate it names.

Phase 2 is the baseline phase. Not arbitrary: Phase 1's check document and
Phase 1's Step 1 instructions contradict each other about module vocabulary
(``Wonder Talk``/``Create`` versus the shared ALL-CAPS names that replaced them
on Aug 10, 2026). Both are implemented as written, so no Phase 1 lesson can
satisfy both at once -- see ``test_gate_suite.py`` for the test that documents
that conflict, and the PR description for the flag. Phase 2's two documents
agree, so it makes a baseline that is compliant rather than merely
almost-compliant.

Nothing here calls a model or touches a network.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from lesson_engine.gates.protocol import GateContext
from lesson_engine.job import JobFile
from lesson_engine.registry import StepDefinition
from lesson_engine.sentinels import SentinelBlock, render_sentinel_blocks

# --- filler ---------------------------------------------------------------
#: One thought per line, as teleprompter formatting requires. Deterministic, so
#: a word-count assertion is stable across runs.
_LINES = (
    "Look at the river as it moves past the rocks.",
    "The water pushes on the stone every single day.",
    "Little by little the stone wears away.",
    "That is how a canyon starts to form.",
    "You can see the same thing in a rain gutter.",
    "Water always finds the lowest path it can take.",
    "Watch how the sand shifts when the water speeds up.",
    "The heavier stones stay behind while the light ones move.",
)


def filler(words: int) -> str:
    """Roughly ``words`` words of teleprompter-formatted script."""
    lines: list[str] = []
    count = 0
    index = 0
    while count < words:
        line = _LINES[index % len(_LINES)]
        lines.append(line)
        count += len(line.split())
        index += 1
    return "\n".join(lines)


# --- the pieces -----------------------------------------------------------
@dataclass
class Video:
    number: str
    props: str = "a jar of water, a flat stone"
    link: str = "https://vimeo.com/000000001"
    words: int = 210
    body_extra: Sequence[str] = ()
    bold_terms: Sequence[str] = ()
    transcript: str | None = None

    def render(self) -> str:
        lines = [
            f"**Learn It** (Video #{self.number})",
            f"**Link:** {self.link}",
            "**Transcript:**",
            f"*(Props to prep for this video: {self.props}.)*",
        ]
        lines.extend(self.body_extra)
        for term in self.bold_terms:
            lines.append(f"We call that **{term}**.")
        lines.append(self.transcript if self.transcript is not None else filler(self.words))
        return "\n".join(lines)


#: Labels the snapshotted LMS catalog cannot resolve on their own, and the
#: entry a compliant artifact declares for each. See
#: registry/gate_config/lms_block_catalog.yaml, `collisions.disambiguation`.
DISAMBIGUATED = {"NOTEBOOK": "lms_notebook"}


@dataclass
class Module:
    number: str
    types: Sequence[str]
    recommended: str
    audience: str = "Teacher"
    explore_link: str = "https://www.nps.gov/example"
    minutes: int = 8
    extra: Mapping[str, Sequence[str]] = field(default_factory=dict)

    def render(self) -> str:
        lines = [f"**Apply It ({self.audience})** #{self.number}"]
        for name in self.types:
            lines.append(f"**{name}**")
            # NOTEBOOK collides with itself in the LMS catalog (two machine
            # names), so a compliant artifact says which entry it means. The
            # gate reads that choice; it never makes one. Temporary, and
            # removable when the catalog endpoint lands.
            if name.upper() in DISAMBIGUATED:
                lines.append(f"**Block Type**: {DISAMBIGUATED[name.upper()]}")
            if name == self.recommended:
                lines.append("Recommended: Yes")
            # Case-insensitive: P2's check document names these in ALL CAPS,
            # P1's and P3's in Title Case, and a module renders the same either
            # way.
            if name.upper() == "KNOWLEDGE CHECK":
                lines.append("**Review Question**: What moves the sand downstream?")
                lines.append("**Possible Answers**: moving water")
            elif name.upper() == "EXPLORE":
                lines.append("**Option A**")
                lines.append(f"**Link or Title**: {self.explore_link}")
                lines.append("**Option B**")
                lines.append("**Link or Title**: https://www.loc.gov/example")
            else:
                lines.append(f"**Instructions**: run the {name.lower()} beat.")
            # ID-24: the ID asked for a time estimate next to every learning
            # activity so the teacher can make selections.
            lines.append(f"**Estimated Time**: {self.minutes} minutes")
            for line in self.extra.get(name, ()):
                lines.append(line)
        return "\n".join(lines)


# --- the compliant baseline ----------------------------------------------
#: Phase 2 composition, straight from the P2 check document's Glossary.
P2_MODULES = (
    Module("1", ["KNOWLEDGE CHECK", "DISCUSSION", "ACTIVITY", "EXPLORE"], "ACTIVITY"),
    Module(
        "2",
        ["KNOWLEDGE CHECK", "DISCUSSION", "ACTIVITY", "EXPLORE", "LOOK FOR", "NOTEBOOK"],
        "EXPLORE",
    ),
    Module(
        "3",
        ["KNOWLEDGE CHECK", "DISCUSSION", "ACTIVITY", "EXPLORE", "NOTEBOOK"],
        "DISCUSSION",
    ),
)


#: P2-G07: both prop demonstrations and both immersive moments in videos #2/#3.
#: P2-G08: bolded vocabulary in the earlier videos, reviewed in video #4.
def default_videos(*, words: int = 235) -> list[Video]:
    return [
        Video("1", words=words),
        Video(
            "2",
            words=words,
            body_extra=["**Prop Demonstration #1**", "**Immersive Moment #1**"],
            bold_terms=["erosion"],
        ),
        Video(
            "3",
            words=words,
            body_extra=["**Prop Demonstration #2**", "**Immersive Moment #2**"],
            bold_terms=["sediment"],
        ),
        Video(
            "4",
            words=words,
            transcript="\n".join(
                [
                    filler(words),
                    "Remember erosion, when water wears the stone away.",
                    "Remember sediment, the bits the water carries along.",
                ]
            ),
        ),
    ]


BECOME = "\n".join(
    [
        "**Bridge**",
        "**Bridge Statement**: Small steady effort changes hard things.",
        "**Sources**",
        "SCRIPTURE",
        "**Passage**: Line upon line, precept upon precept.",
        "**Reference**: 2 Nephi 28:30",
        "VIDEO",
        "**Title**: A short video about steady work",
        "**Link**: https://www.churchofjesuschrist.org/media/example",
        "**Duration**: 3:10",
        "**Prompts**",
        "**Reason**: Where have you seen small effort add up?",
        "**Reflect**: What is one steady thing you can do this week?",
        "**Learn It**",
        "Steady effort shapes you the way water shapes a canyon.",
    ]
)


def blocks(
    *,
    videos: Iterable[Video] | None = None,
    modules: Iterable[Module] | None = None,
    become: str = BECOME,
    extra: Mapping[str, SentinelBlock] | None = None,
) -> dict[str, SentinelBlock]:
    """The named sentinel blocks a Phase 2 draft stage emits."""
    videos = list(default_videos() if videos is None else videos)
    modules = list(P2_MODULES if modules is None else modules)
    built = {
        "learn_it_scripts": SentinelBlock(
            name="learn_it_scripts",
            type="scripts",
            payload="\n\n".join(v.render() for v in videos),
        ),
        "apply_it_teacher_modules": SentinelBlock(
            name="apply_it_teacher_modules",
            type="modules",
            payload="\n\n".join(m.render() for m in modules),
        ),
        "become_reason_and_relate": SentinelBlock(
            name="become_reason_and_relate", type="text", payload=become
        ),
    }
    built.update(extra or {})
    return built


def raw(block_map: Mapping[str, SentinelBlock]) -> str:
    return render_sentinel_blocks(block_map.values())


# --- fakes ----------------------------------------------------------------
@dataclass
class FakeLedgerRow:
    lesson_id: str | None
    unit: str = "unit-1"


class FakeLedger:
    """A ledger reader that answers the two questions gates ask of it.

    Real enough for the gates: `snapshot` for reachability, `search` for
    "has any other lesson in this unit committed anything yet", which is how
    the first-lesson cap is decided.
    """

    def __init__(self, *, rows: Sequence[FakeLedgerRow] = (), fail: bool = False):
        self.rows = list(rows)
        self.fail = fail

    def snapshot(self, unit: str) -> dict[str, Any]:
        if self.fail:
            raise RuntimeError("ledger is gone")
        return {"by_type": {}, "unit": unit}

    def search(self, unit: str, **kwargs: Any) -> list[FakeLedgerRow]:
        if self.fail:
            raise RuntimeError("ledger is gone")
        return [row for row in self.rows if row.unit == unit]


#: Every gate test's job states this title. Agent 5's Lesson Quiz and
#: Lesson Game titles are built from it, so the fake needs the same one.
LESSON_TITLE = "How water shapes the land"


def job(
    phase: str = "2",
    *,
    lesson_id: str = "u01-l03",
    unit: str = "unit-1",
    subject: str | None = None,
) -> JobFile:
    return JobFile.from_dict(
        {
            "schema_version": 1,
            "lesson": {
                "unit": unit,
                "lesson_id": lesson_id,
                "phase": phase,
                "lesson_type": "standard",
                "title": LESSON_TITLE,
                # Agent 5 builds its Assignment key from the subject
                # abbreviation, so a gate test for that key needs to state one.
                **({"subject": subject} if subject else {}),
            },
            "source_bundle": {"kind": "path", "location": "examples/source_bundle"},
            "options": {"model": "mock", "dry_run_emit": True},
        }
    )


def step(
    *,
    step_id: str = "stage-1-skill-1",
    phase: str = "2",
    gates: Sequence[str] = (),
    output: Sequence[Mapping[str, Any]] | None = None,
    retry_cap: int | None = None,
) -> StepDefinition:
    return StepDefinition.from_dict(
        {
            "step_id": step_id,
            "phase": phase,
            "lesson_type": "*",
            "gate_set": list(gates),
            "output_contract": list(
                output
                if output is not None
                else [
                    {"name": "learn_it_scripts", "type": "scripts"},
                    {"name": "apply_it_teacher_modules", "type": "modules"},
                    {"name": "become_reason_and_relate", "type": "text"},
                ]
            ),
            **({"retry_cap": retry_cap} if retry_cap is not None else {}),
        }
    )


def context(
    block_map: Mapping[str, SentinelBlock] | None = None,
    *,
    phase: str = "2",
    step_id: str = "stage-1-skill-1",
    ledger: Any | None = None,
    raw_output: str | None = None,
    lesson_id: str = "u01-l03",
    unit: str = "unit-1",
    spec_docs: Sequence[Any] = (),
    prior: Mapping[str, SentinelBlock] | None = None,
    output: Sequence[Mapping[str, Any]] | None = None,
    subject: str | None = None,
    step_definition: StepDefinition | None = None,
) -> GateContext:
    block_map = blocks() if block_map is None else dict(block_map)
    return GateContext(
        step_id=step_id,
        step=(
            step_definition
            if step_definition is not None
            else step(step_id=step_id, phase=phase, output=output)
        ),
        job=job(phase, lesson_id=lesson_id, unit=unit, subject=subject),
        raw_output=raw(block_map) if raw_output is None else raw_output,
        blocks=dict(block_map),
        prior_stages={"__accumulated__": dict(prior or {})},
        ledger=FakeLedger() if ledger is None else ledger,
        spec_docs=tuple(spec_docs),
    )


# --- assertions -----------------------------------------------------------
def codes(verdict: Any) -> list[str]:
    return [f.code for f in verdict.findings]


def error_codes(verdict: Any) -> list[str]:
    return [f.code for f in verdict.errors]


def messages(verdict: Any, code: str) -> list[str]:
    return [f.message for f in verdict.findings if f.code == code]


def one_message(verdict: Any, code: str) -> str:
    found = messages(verdict, code)
    assert found, f"no finding with code {code!r}; got {codes(verdict)}"
    return found[0]
