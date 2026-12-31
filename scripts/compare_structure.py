"""Compare an emitted lesson page's structure to the GEO P3 U2 L2 candidate.

The candidate (``fixtures/candidates/geo-p3-u2-l2/lesson.md``) is a Notion
export: toggles are ``- Title`` bullets and bands are ``**KNOWLEDGE CHECK**``.
Agent 5's ``lms_lesson_page`` writes ``<toggle>`` blocks and ``### KNOWLEDGE
CHECK``. Both are reduced to one outline of paths, so the diff is about shape,
never about markup or wording:

    ("Research",)                                         a section (nested by level)
    ("Research", "Apply It (Teacher)")                    a toggle in it
    ("Research", "Apply It (Teacher)", "ACTIVITY")        a band in the toggle
    ("Research", "Apply It (Teacher)", "ACTIVITY", "Title:")  a field label

Toggle numbering (``Learn It #2``) and emoji are dropped, and repeats collapse,
so a two-break mock compares cleanly with a three-break sample. Heading level is
not part of a path: H1 versus H2 for the main sections is an open question.

The candidate is a structure candidate, not an approved quality oracle
(``fixtures/README.md``). A gap here means "differs from the sample", which is
a person's call to accept or fix; ``known-gaps.json`` records each accepted
difference with the issue or decision that owns it.

Usage::

    python scripts/compare_structure.py RUN_DIR             # gaps vs known list
    python scripts/compare_structure.py RUN_DIR --all       # every raw gap
    python scripts/compare_structure.py RUN_DIR --page-out page.md
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CANDIDATE = ROOT / "fixtures" / "candidates" / "geo-p3-u2-l2" / "lesson.md"
KNOWN_GAPS = ROOT / "fixtures" / "candidates" / "geo-p3-u2-l2.known-gaps.json"
HEADER = "(header)"

Path_ = tuple[str, ...]

_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
_BULLET_TOGGLE = re.compile(r"^- (\S.*?)\s*$")
_FIELD = re.compile(r"^\*\*([^*]+?)(:)?\*\*(:)?(\s|$)")
_BAND = re.compile(r"^(?:\*\*)?([A-Z][A-Z &/()-]*[A-Z)])(?:\*\*)?\s*$")
_NUMBER = re.compile(r"\s*#\d+\s*$")


def _clean(title: str) -> str:
    """Strip markup, emoji and break numbering from a toggle or heading title."""
    title = title.replace("**", "").strip()
    title = re.sub(r"^[^\w(\[]+", "", title)  # leading emoji / symbols
    return _NUMBER.sub("", title).strip()


def _band(line: str) -> str | None:
    match = _BAND.match(line)
    return match.group(1) if match else None


def _field(line: str) -> str | None:
    match = _FIELD.match(line)
    if not match or not (match.group(2) or match.group(3)):
        return None
    return match.group(1).strip() + ":"


@dataclass
class _Cursor:
    section: Path_ = (HEADER,)
    toggle: str | None = None
    band: str | None = None

    def path(self, *tail: str) -> Path_:
        head = self.section if self.toggle is None else (*self.section, self.toggle)
        if self.band is not None:
            head = (*head, self.band)
        return (*head, *tail)


def outline(
    markdown: str, *, title: str | None = None, skip_to_title: bool = False
) -> list[Path_]:
    """Ordered, de-duplicated structural paths of a lesson page.

    ``title`` is the lesson title; a heading with that text is the page header,
    not a section. ``skip_to_title`` drops everything before that heading (the
    candidate's wrapper title).
    """
    seen: dict[Path_, None] = {}
    cur = _Cursor()
    stack: list[tuple[int, str]] = []  # open headings, shallowest first
    depth = 0  # <toggle> nesting in emitted pages
    awaiting_title = False
    skipping = skip_to_title

    def add(path: Path_) -> None:
        seen.setdefault(path, None)

    for raw in markdown.splitlines():
        line = raw.strip()
        if not line or line == "---":
            continue
        indented = raw.startswith((" ", "\t"))

        heading = _HEADING.match(raw)
        if heading and depth == 0 and not indented:
            text = _clean(heading.group(2))
            if skipping:
                if text == title:
                    skipping = False
                continue
            if text == title:
                continue
            level = len(heading.group(1))
            if level >= 3 and not stack:
                add((HEADER, text))  # ### Lesson Description / Lesson Image
                continue
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, text))
            cur = _Cursor(section=tuple(name for _, name in stack))
            add(cur.path())
            continue
        if skipping:
            continue

        if line == "<toggle>":
            depth += 1
            awaiting_title = True
            continue
        if line == "</toggle>":
            depth = max(0, depth - 1)
            if depth == 0:
                cur.toggle = cur.band = None
            continue
        if awaiting_title:
            awaiting_title = False
            if depth == 1:
                cur.toggle, cur.band = _clean(line), None
                add(cur.path())
            elif (band := _band(line)) is not None:
                cur.band = band  # a nested <toggle> titled EXPLORE is a band
                add(cur.path())
            continue

        if not indented and depth == 0 and (bullet := _BULLET_TOGGLE.match(raw)):
            cur.toggle, cur.band = _clean(bullet.group(1)), None
            add(cur.path())
            continue

        if heading and (band := _band(heading.group(2))) is not None:
            cur.band = band  # ### KNOWLEDGE CHECK inside a toggle
            add(cur.path())
            continue
        if cur.toggle is not None and (band := _band(line)) is not None:
            cur.band = band
            add(cur.path())
            continue
        if (label := _field(line)) is not None:
            add(cur.path(label))
    return list(seen)


@dataclass(frozen=True)
class Gap:
    side: str  # "missing" (in the candidate only) or "extra" (in the page only)
    path: Path_

    def render(self) -> str:
        return f"{self.side:7} {' > '.join(self.path)}"


def diff(page: list[Path_], candidate: list[Path_]) -> list[Gap]:
    have, want = set(page), set(candidate)
    gaps = [Gap("missing", p) for p in candidate if p not in have]
    gaps += [Gap("extra", p) for p in page if p not in want]
    return gaps


@dataclass(frozen=True)
class Known:
    side: str
    path: Path_
    why: str
    prefix: bool = False

    def covers(self, gap: Gap) -> bool:
        if gap.side != self.side:
            return False
        if self.prefix:
            return gap.path[: len(self.path)] == self.path
        return gap.path == self.path


def load_known(path: Path = KNOWN_GAPS) -> list[Known]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [
        Known(e["side"], tuple(e["path"]), e["why"], bool(e.get("prefix", False)))
        for e in data["gaps"]
    ]


def triage(gaps: list[Gap], known: list[Known]) -> tuple[list[Gap], list[Known]]:
    """Return (gaps no entry covers, entries that cover no gap)."""
    new = [g for g in gaps if not any(k.covers(g) for k in known)]
    stale = [k for k in known if not any(k.covers(g) for g in gaps)]
    return new, stale


def page_from_run(run_dir: Path) -> tuple[str, str]:
    """Agent 5's assembled page and the lesson title from a run directory."""
    sentinels = json.loads(
        (run_dir / "stages" / "stage-5-skill-5" / "sentinels.json").read_text(encoding="utf-8")
    )
    job = json.loads((run_dir / "job.json").read_text(encoding="utf-8"))
    return sentinels["lms_lesson_page"]["payload"], job["lesson"]["title"]


def candidate_outline() -> list[Path_]:
    return outline(
        CANDIDATE.read_text(encoding="utf-8"),
        title="Language Diversity Across the Continent",
        skip_to_title=True,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("run_dir", type=Path, help="a lesson-lane run directory")
    parser.add_argument("--all", action="store_true", help="print every raw gap")
    parser.add_argument("--page-out", type=Path, help="also write the assembled page here")
    parser.add_argument("--known-gaps", type=Path, default=KNOWN_GAPS)
    args = parser.parse_args(argv)

    page, title = page_from_run(args.run_dir)
    if args.page_out:
        args.page_out.write_text(page, encoding="utf-8")
    gaps = diff(outline(page, title=title), candidate_outline())
    if args.all:
        for gap in gaps:
            print(gap.render())
        return 0
    new, stale = triage(gaps, load_known(args.known_gaps))
    for gap in new:
        print("NEW    ", gap.render())
    for entry in stale:
        print("STALE  ", entry.side, " > ".join(entry.path), "--", entry.why)
    print(f"{len(gaps)} gaps, {len(new)} new, {len(stale)} stale known-gap entries")
    return 1 if new or stale else 0


if __name__ == "__main__":
    sys.exit(main())
