"""The typing marker has to survive packaging, not just exist in the tree.

PEP 561 makes this an all-or-nothing signal: with no ``py.typed`` in the
installed distribution, a consumer importing ``lesson_engine`` gets ``Any`` for
every symbol no matter how strictly the package checks in CI. The failure is
silent on both sides -- our build stays green, and theirs simply stops finding
type errors.

Two ways to lose it, so two assertions: the file can be deleted from the source
tree, or the ``package-data`` declaration that copies it into the wheel can be
dropped while the file stays put. Building a wheel here would catch both, but at
the cost of a build in the unit-test suite; asserting the two halves separately
buys the same coverage for the price of a file read.
"""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = REPO_ROOT / "src" / "lesson_engine"


def test_py_typed_marker_exists() -> None:
    marker = PACKAGE_ROOT / "py.typed"
    assert marker.is_file(), (
        "src/lesson_engine/py.typed is missing. Without it the package's "
        "annotations do not ship and consumers see Any for every symbol."
    )


def test_py_typed_is_declared_as_package_data() -> None:
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    package_data = pyproject["tool"]["setuptools"]["package-data"]
    assert "py.typed" in package_data.get("lesson_engine", []), (
        "pyproject.toml no longer declares py.typed under "
        "[tool.setuptools.package-data]. The file would stay in the source tree "
        "and vanish from the wheel."
    )


def test_marker_is_empty() -> None:
    """PEP 561 defines no content for the marker; anything in it is noise."""
    assert (PACKAGE_ROOT / "py.typed").read_bytes() == b""


def test_python_floor_matches_the_syntax_in_use() -> None:
    """`runstate` uses ``enum.StrEnum``, which is 3.11+. Keep the floor honest."""
    assert sys.version_info >= (3, 11)
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["project"]["requires-python"] == ">=3.11"
