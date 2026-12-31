"""One answer to "which Python does this project run on" (#66).

There used to be four, and they disagreed in ways nothing reported:
`requires-python` said 3.11, the CI matrix tested 3.11-3.13, the verify and
deploy jobs pinned 3.11, the Dockerfile shipped 3.12, and the development venv
on this machine was 3.14 -- the one version nothing tested. So the interpreter
people wrote code on was untested, and the interpreter that shipped was not the
one the gating job ran.

There are still two numbers, because there are two questions, and collapsing
them would be the wrong fix:

* the **floor** is what `requires-python` promises. Ruff's `target-version` and
  mypy's `python_version` track it, so the checkers refuse syntax that would
  break the oldest interpreter this package claims to support.
* the **runtime** is what the Dockerfile ships and therefore what Agent Runtime
  executes. Every workflow that installs an interpreter pins it, so the job
  gating a merge runs on the interpreter production runs on.

And the **matrix** has to span them and reach the development venv, so no
version anybody uses is a version CI has never executed.

`pr_checks.yaml` carried that relationship as a comment, and a comment cannot
enforce it. This file reads the same files a developer reads.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = REPO_ROOT / ".github" / "workflows"

#: The oldest interpreter this package supports. `enum.StrEnum`, which
#: `runstate.py` is built on, is what put the floor at 3.11.
FLOOR = "3.11"

#: What the container ships, and so what Agent Runtime executes.
RUNTIME = "3.12"

#: Every interpreter CI executes. Must reach from the floor to the version the
#: development venv runs, with the runtime version inside it.
SUPPORTED = ("3.11", "3.12", "3.13", "3.14")

#: Workflows that install an interpreter, and must install the runtime one.
PINNING_WORKFLOWS = ("pr_checks.yaml", "staging.yaml", "deploy-to-prod.yaml")


def pyproject() -> dict:
    return tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def workflow_text(name: str) -> str:
    return (WORKFLOWS / name).read_text(encoding="utf-8")


# ---- the floor -----------------------------------------------------------


def test_requires_python_is_the_floor() -> None:
    assert pyproject()["project"]["requires-python"] == f">={FLOOR}"


def test_the_checkers_target_the_floor_not_the_runtime() -> None:
    """A checker targeting the runtime would let 3.12-only syntax through.

    `requires-python` promises 3.11 works. Ruff and mypy are what make that
    promise true rather than aspirational, so they target the floor even
    though nothing deploys on it.
    """
    config = pyproject()["tool"]
    assert config["ruff"]["target-version"] == "py" + FLOOR.replace(".", "")
    assert config["mypy"]["python_version"] == FLOOR


# ---- the runtime ---------------------------------------------------------


def test_the_container_ships_the_runtime_version() -> None:
    dockerfile = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    tags = re.findall(r"^FROM python:(\S+)", dockerfile, flags=re.MULTILINE)
    assert tags, "the Dockerfile no longer builds from a python base image"
    for tag in tags:
        assert tag.startswith(f"{RUNTIME}-"), f"image {tag} is not the runtime version"


@pytest.mark.parametrize("name", PINNING_WORKFLOWS)
def test_every_workflow_installs_the_runtime_version(name: str) -> None:
    """The job that gates a merge runs the interpreter production runs.

    Pinning the floor here instead would mean the shipped interpreter is
    exercised only by a matrix leg that gates nothing.
    """
    pinned = set(re.findall(r"--python (\d+\.\d+)", workflow_text(name)))
    assert pinned, f"{name} installs no interpreter; the pin was removed, not moved"
    assert pinned == {RUNTIME}, f"{name} pins {sorted(pinned)}, not {RUNTIME}"


@pytest.mark.parametrize("name", PINNING_WORKFLOWS)
def test_a_step_label_never_names_a_version_it_does_not_install(name: str) -> None:
    """The label is what a reader believes; a stale one is worse than none."""
    labelled = set(
        re.findall(r"name: Install locked dependencies \(Python (\d+\.\d+)\)", workflow_text(name))
    )
    assert labelled == {RUNTIME}


# ---- the matrix ----------------------------------------------------------


def test_the_matrix_is_the_supported_set() -> None:
    matrix = re.search(r"python-version: \[(.*?)\]", workflow_text("python-ci.yml"))
    assert matrix is not None, "the CI matrix no longer declares its versions inline"
    assert tuple(re.findall(r"\d+\.\d+", matrix.group(1))) == SUPPORTED


def test_the_matrix_spans_the_floor_and_the_runtime() -> None:
    """Neither number may be a version CI has never executed."""
    assert FLOOR in SUPPORTED
    assert RUNTIME in SUPPORTED


def test_the_readme_states_the_floor() -> None:
    """The one place a person is told which Python to install."""
    assert f"Python {FLOOR} or newer" in (REPO_ROOT / "README.md").read_text(encoding="utf-8")
