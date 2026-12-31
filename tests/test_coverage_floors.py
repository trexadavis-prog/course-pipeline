"""The floors table is itself config, so it gets the same treatment as config.

``scripts/check_coverage_floors.py`` only compares declared floors against a
measured run. That leaves three ways the table could rot while every build
stays green: a floor could name a file that no longer exists, a floor could
hold a number that is not a percentage, and -- the one that actually matters --
a brand new gate module could land carrying no floor at all, inheriting only
the 90% average the floors exist to escape.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
GATES = REPO / "src" / "lesson_engine" / "gates"


def floors() -> dict[str, int]:
    with (REPO / "pyproject.toml").open("rb") as handle:
        table = tomllib.load(handle)["tool"]["coverage-floors"]
    assert table, "the floors table is empty"
    return table


@pytest.mark.parametrize("path", sorted(floors()))
def test_every_floor_names_a_file_that_exists(path):
    """A floor on a deleted or renamed module enforces nothing, and the run
    that should have caught the rename reports success instead."""
    assert (REPO / path).is_file(), f"{path} has a coverage floor but no file"


@pytest.mark.parametrize("path", sorted(floors()))
def test_every_floor_is_a_percentage(path):
    floor = floors()[path]
    assert isinstance(floor, int), f"{path}: floor must be a whole percent"
    assert 0 <= floor <= 100, f"{path}: {floor} is not a percentage"


def test_every_gate_module_carries_a_floor():
    """The point of the table: a new gate cannot ship unfloored.

    Gates are where coverage means the most and where an average hides the
    most, because most of a gate's lines only run when it refuses.
    """
    declared = set(floors())
    modules = {path.relative_to(REPO).as_posix() for path in GATES.rglob("*.py")}
    missing = sorted(modules - declared)
    assert not missing, (
        "these gate modules have no coverage floor: "
        + ", ".join(missing)
        + " -- add one to [tool.coverage-floors] in pyproject.toml"
    )


def test_floors_are_declared_with_repo_relative_posix_paths():
    """The checker keys measurements the same way. A Windows-style path here
    would silently never match, and the floor would pass by never applying."""
    for path in floors():
        assert not path.startswith("/"), path
        assert "\\" not in path, path
        assert path.startswith("src/lesson_engine/"), path
