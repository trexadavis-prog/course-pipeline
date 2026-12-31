"""Dependency direction, enforced as a test.

The lesson_engine package is deliberately flat -- the architecture lives in
the ``[tool.importlinter]`` contracts in pyproject.toml, not in a folder tree.
This test runs those contracts so a PR that inverts a dependency (a gate
importing the notifier, StepRunner growing escalation) fails in CI instead of
merging silently.
"""

from pathlib import Path

import pytest

# Deliberately NOT pytest.importorskip: skipping would make the contracts fail
# open, and an environment without import-linter would report green while
# nothing was checked. A missing dependency is a failure, not a skip.
PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"


def test_import_contracts_hold(capfd):
    try:
        from importlinter.cli import lint_imports
    except ImportError as exc:  # pragma: no cover - dependency is declared
        pytest.fail(
            "import-linter is not installed, so the architecture contracts were "
            f"not checked; install the dev extras with uv sync --extra dev ({exc})"
        )

    exit_status = lint_imports(config_filename=str(PYPROJECT))
    out, err = capfd.readouterr()
    if exit_status != 0:
        pytest.fail(f"import-linter contracts broken:\n{out}{err}")


# ---- guards that used to live beside the retired reference registry ----------

REPO = PYPROJECT.parent


def _imported_modules(source: str) -> set[str]:
    import ast

    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module.split(".")[0])
    return names


def test_no_module_resolves_documents_by_title_pattern():
    """Documents are addressed by page id, never by fuzzy title matching.

    Notion is the authority and its pages are identified by id. Title regexes
    and difflib are how document resolution decays into guessing, so neither
    is allowed anywhere in the engine or the migration tooling.
    """
    offenders = []
    for root in (REPO / "src" / "lesson_engine", REPO / "migration"):
        for path in root.rglob("*.py"):
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                lowered = line.lower()
                if "title" in lowered and ("re.match" in lowered or "re.search" in lowered):
                    offenders.append(f"{path.relative_to(REPO).as_posix()}:{number}")
                if "difflib" in lowered or "get_close_matches" in lowered:
                    offenders.append(f"{path.relative_to(REPO).as_posix()}:{number}")
    assert offenders == []


def test_the_engine_never_imports_the_migration_tooling():
    """migration/ is not packaged: an import here would break the installed engine."""
    offenders = []
    for path in (REPO / "src" / "lesson_engine").rglob("*.py"):
        if "migration" in _imported_modules(path.read_text(encoding="utf-8")):
            offenders.append(path.relative_to(REPO).as_posix())
    assert offenders == []
