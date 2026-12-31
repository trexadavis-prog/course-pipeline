"""The mocked lesson lane's page has the GEO P3 U2 L2 candidate's structure.

Every passing gate said nothing about #68 or #70: both pages were the wrong
shape, and only a hand comparison against the LMS-Ready Sample found them. This
test is that comparison. ``scripts/compare_structure.py`` reduces both pages to
section / toggle / band / field paths; each difference must have an entry in
``fixtures/candidates/geo-p3-u2-l2.known-gaps.json`` naming its owner, and each
entry must still match a difference.

The candidate is a structure candidate, not an approved quality oracle
(``fixtures/README.md``), so a failure here asks a person to fix the page or
record the difference; it does not say the sample is right.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lesson_engine import cli
from scripts import compare_structure as cs

ROOT = Path(__file__).resolve().parent.parent

TEACHER_TOGGLE = """\
## Research

<toggle>
Learn It #2

**Link:** https://mock.invalid/video.mp4
</toggle>

<toggle>
Apply It (Teacher) #2

### KNOWLEDGE CHECK
**Review Question:** Say it back.

<toggle>
**EXPLORE**

**Instructions:** Look outside.
</toggle>
</toggle>
"""

NOTION_EXPORT = """\
# Wrapper title

# The Lesson

**Course:** Geography

# Research

- Learn It

    **Link:** https://vimeo.com/x

- 🧰 Apply It (Teacher)

    **KNOWLEDGE CHECK**

    **Review Question**: Say it back.

    **EXPLORE**

    **Instructions**: Look outside.
"""


def test_engine_and_notion_markup_reduce_to_the_same_outline():
    engine = cs.outline(TEACHER_TOGGLE, title="The Lesson")
    notion = cs.outline(NOTION_EXPORT, title="The Lesson", skip_to_title=True)

    assert ("(header)", "Course:") in notion
    assert [p for p in notion if p[0] != "(header)"] == engine
    assert engine == [
        ("Research",),
        ("Research", "Learn It"),
        ("Research", "Learn It", "Link:"),
        ("Research", "Apply It (Teacher)"),
        ("Research", "Apply It (Teacher)", "KNOWLEDGE CHECK"),
        ("Research", "Apply It (Teacher)", "KNOWLEDGE CHECK", "Review Question:"),
        ("Research", "Apply It (Teacher)", "EXPLORE"),
        ("Research", "Apply It (Teacher)", "EXPLORE", "Instructions:"),
    ]


def test_sub_headings_nest_under_their_section():
    paths = cs.outline("# Reason & Relate\n\n## Lesson Quiz\n\n### Matching\n\n**Answer:** b\n")
    assert ("Reason & Relate", "Lesson Quiz", "Matching", "Answer:") in paths


def test_triage_reports_new_gaps_and_stale_entries():
    gaps = [cs.Gap("missing", ("Project", "Rubric")), cs.Gap("extra", ("Other",))]
    known = [
        cs.Known("missing", ("Project",), "tabled", prefix=True),
        cs.Known("missing", ("Introduction",), "closed long ago"),
    ]
    new, stale = cs.triage(gaps, known)
    assert new == [cs.Gap("extra", ("Other",))]
    assert [k.path for k in stale] == [("Introduction",)]


def test_every_known_gap_names_its_owner():
    entries = cs.load_known()
    assert entries
    assert all(e.side in {"missing", "extra"} and e.why.strip() for e in entries)


@pytest.fixture(scope="module")
def geo_run(tmp_path_factory) -> Path:
    runs = tmp_path_factory.mktemp("structure") / "runs"
    code = cli.main(
        [
            "--job",
            str(ROOT / "examples" / "job.geo-p3-u2-l2.yaml"),
            "--runs-root",
            str(runs),
            "--ledger",
            ":run:",
            "--structure-schema",
            str(ROOT / "registry" / "structure" / "earth_science.json"),
        ]
    )
    assert code == cli.EXIT_OK
    (run_dir,) = (p for p in runs.iterdir() if p.is_dir())
    return run_dir


def test_mocked_page_matches_candidate_structure_up_to_known_gaps(geo_run):
    page, title = cs.page_from_run(geo_run)
    gaps = cs.diff(cs.outline(page, title=title), cs.candidate_outline())
    new, stale = cs.triage(gaps, cs.load_known())

    hint = "Run `python scripts/compare_structure.py <run_dir>`; see the known-gaps file header."
    assert not new, "\n".join([hint, *(g.render() for g in new)])
    assert not stale, "\n".join([hint, *(f"stale: {k.side} {' > '.join(k.path)}" for k in stale)])


def test_known_gaps_file_is_valid_json_with_comment():
    data = json.loads(cs.KNOWN_GAPS.read_text(encoding="utf-8"))
    assert data["_comment"]
