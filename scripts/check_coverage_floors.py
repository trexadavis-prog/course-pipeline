"""Enforce per-file coverage floors declared in ``pyproject.toml``.

``fail_under = 90`` is an average, and an average is exactly the wrong shape for
this codebase. The gate suite's job is refusal: most of its lines are the
``raise`` and the ``findings.append`` that only run when something is wrong. A
module can slide from 95% to 60% -- losing precisely those branches -- while the
total stays green, because well-covered modules elsewhere carry it.

So each file that decides whether a lesson ships carries its own floor, and the
floor only moves up. Adding an uncovered refusal path to a gate now fails the
file that owns it, and the build names that file rather than a total.

Reads ``.coverage`` written by the test step, so it runs after pytest and needs
no second test run.

Usage::

    python scripts/check_coverage_floors.py          # enforce
    python scripts/check_coverage_floors.py --show   # print current percentages
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PYPROJECT = REPO / "pyproject.toml"
COVERAGE_DATA = REPO / ".coverage"

#: The one command that writes ``.coverage``. Named in every error below,
#: because plain ``pytest`` does not write it and leaves the old file in place.
TEST_COMMAND = "uv run pytest --cov=lesson_engine --cov-report=term-missing:skip-covered"

#: How far above its floor a file may sit before the floor is called stale.
#: Advisory, never fatal: a red build must point at one cause, and "your
#: coverage improved" is not a cause worth a failed pipeline.
STALE_MARGIN = 5.0


def declared_floors() -> dict[str, int]:
    """The ``[tool.coverage-floors]`` table, keyed by repo-relative posix path."""
    with PYPROJECT.open("rb") as handle:
        data = tomllib.load(handle)
    table = data.get("tool", {}).get("coverage-floors", {})
    return {str(path): int(floor) for path, floor in table.items()}


def _refuse_stale_data() -> None:
    """Stop if any measured source is newer than the coverage data.

    ``coverage report`` counts statements by re-parsing the source but reads
    which lines ran from ``.coverage``. Feed it stale data and the two disagree
    by however far the line numbers have shifted: added lines look unexecuted
    and the checker names a file as below its floor with total confidence.

    Plain ``pytest`` writes no coverage data at all -- only the ``--cov`` run
    does -- so the stale file survives, and the wrong answer is the *likely*
    one rather than an unlucky one.
    """
    written = COVERAGE_DATA.stat().st_mtime
    newer = sorted(
        path.relative_to(REPO).as_posix()
        for directory in (REPO / "src", REPO / "tests")
        for path in directory.rglob("*.py")
        if path.stat().st_mtime > written
    )
    if newer:
        listed = "\n  ".join(newer[:5])
        more = f"\n  ... and {len(newer) - 5} more" if len(newer) > 5 else ""
        raise SystemExit(
            f"{COVERAGE_DATA.name} is older than the code it measures:\n  "
            f"{listed}{more}\n\n"
            f"Line numbers have moved since it was written, so every result "
            f"below would be measured against the wrong lines. Re-run "
            f"`{TEST_COMMAND}`."
        )

def measured() -> dict[str, float]:
    """Per-file percentages from ``.coverage``, keyed the same way.

    Goes through coverage's own JSON report rather than recomputing from the
    raw data: the number enforced here must be the number pytest-cov prints,
    including branch coverage, or the two disagree and neither is trusted.
    """
    import coverage

    if not COVERAGE_DATA.exists():
        raise SystemExit(
            f"{COVERAGE_DATA} not found. This runs after the test step, which "
            f"writes it; run `{TEST_COMMAND}` first."
        )
    _refuse_stale_data()
    cov = coverage.Coverage(data_file=str(COVERAGE_DATA))
    cov.load()
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "coverage.json"
        cov.json_report(outfile=str(report))
        payload = json.loads(report.read_text(encoding="utf-8"))

    result: dict[str, float] = {}
    for raw_path, entry in payload["files"].items():
        path = Path(raw_path)
        if not path.is_absolute():
            path = REPO / path
        try:
            key = path.resolve().relative_to(REPO).as_posix()
        except ValueError:
            posix_path = path.as_posix()
            if "/src/" in posix_path:
                key = "src/" + posix_path.split("/src/", 1)[1]
            else:
                continue
        result[key] = float(entry["summary"]["percent_covered"])
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--show",
        action="store_true",
        help="print every measured file and its floor, then exit 0",
    )
    args = parser.parse_args()

    floors = declared_floors()
    actual = measured()

    if args.show:
        for path in sorted(actual):
            floor = floors.get(path)
            print(f"{actual[path]:6.2f}  {'--' if floor is None else f'{floor:3d}'}  {path}")
        return 0

    unmeasured = sorted(set(floors) - set(actual))
    below = sorted(
        (path, actual[path], floors[path])
        for path in floors
        if path in actual and actual[path] < floors[path]
    )
    stale = sorted(
        (path, actual[path], floors[path])
        for path in floors
        if path in actual and actual[path] - floors[path] > STALE_MARGIN
    )

    for path, value, floor in stale:
        print(f"note: {path} is at {value:.2f}%, floor {floor}% -- consider raising it")

    if unmeasured:
        # A floor on a file the run never imported is a floor enforcing nothing.
        # Silence here would let a deleted or renamed module take its floor with
        # it and report success.
        print("\nfloors declared for files this run did not measure:")
        for path in unmeasured:
            print(f"  {path}")

    if below:
        print("\nfiles below their declared coverage floor:")
        for path, value, floor in below:
            print(f"  {path}: {value:.2f}% < {floor}%")
        print(
            "\nEach of these files decides whether a lesson ships. Cover the new "
            "path, or -- if the floor is genuinely wrong -- lower it in "
            "pyproject.toml's [tool.coverage-floors] with the reason in the "
            "commit message."
        )

    if below or unmeasured:
        return 1
    print(f"all {len(floors)} declared coverage floors met")
    return 0


if __name__ == "__main__":
    sys.exit(main())
