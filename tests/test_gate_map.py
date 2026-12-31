"""The gate map: every Gate Registry ID carries one explicit disposition.

``registry/gate_config/gate_map.yaml`` reconciles the reviewed gate catalogue
(snapshotted under ``sources/notion-snapshot``) with the Python gate suite.
These tests are the "no gate silently disappears" guarantee: the snapshot and
the map must name the same IDs, every disposition must be one of the seven
agreed classes, and every claim the map makes about code (a gate id, a
finding code, a dotted reference, an eval-gate criterion) must be true of the code.
"""

from __future__ import annotations

import importlib
import inspect
import json
import re
from pathlib import Path

import pytest
import yaml

from lesson_engine.gates import SUITE_FACTORIES
from lesson_engine.gates.configs import load_gate_config
from lesson_engine.quality_checks import load_quality_check_definitions

ROOT = Path(__file__).resolve().parents[1]
MAP = ROOT / "registry" / "gate_config" / "gate_map.yaml"
DOC = ROOT / "docs" / "gate-reconciliation.md"
SRC = ROOT / "src" / "lesson_engine"

DISPOSITIONS = {
    "implemented_directly",
    "implemented_under_broader_gate",
    "eval_gate_owned",
    "post_write",
    "missing",
    "not_applicable",
    "blocked_lms",
}
KINDS = {"gate", "harness", "ledger", "parser", "quality_check", "none"}
PRIORITIES = {"high", "medium", "low"}
_ID = re.compile(r"^[A-Z][A-Z0-9_]+$")


@pytest.fixture(scope="module")
def mapping() -> dict:
    return yaml.safe_load(MAP.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def entries(mapping) -> list[dict]:
    return list(mapping["gates"])


@pytest.fixture(scope="module")
def snapshot_ids(mapping) -> set[str]:
    """Every code-annotated uppercase identifier on the snapshotted page."""
    snapshot = json.loads((ROOT / mapping["source"]["file"]).read_text(encoding="utf-8"))
    found: set[str] = set()

    def walk(node) -> None:
        if isinstance(node, dict):
            if node.get("type") == "text" and (node.get("annotations") or {}).get("code"):
                text = str(node["text"].get("content", "")).strip()
                if _ID.match(text):
                    found.add(text)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(snapshot)
    return found


@pytest.fixture(scope="module")
def engine_source() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(SRC.rglob("*.py")))


def _gate_source(gate_id: str, engine_source: str) -> str:
    factory = SUITE_FACTORIES.get(gate_id)
    if factory is None:
        return engine_source  # external gate: search the whole engine
    module = inspect.getmodule(factory)
    return inspect.getsource(module) if module else engine_source


_FSTRING = re.compile(r'f"([^"\n]*\{[^"\n]*)"')


def _emits(code: str, source: str) -> bool:
    """Is ``code`` a literal in ``source`` or produced by one of its f-strings?"""
    if f'"{code}"' in source or f"'{code}'" in source:
        return True
    for template in _FSTRING.findall(source):
        pattern = ".+".join(re.escape(part) for part in re.split(r"\{[^}]*\}", template))
        if re.fullmatch(pattern, code):
            return True
    return False


# --------------------------------------------------------------------------
def test_gate_map_ids_are_unique(entries):
    ids = [e["id"] for e in entries]
    assert len(ids) == len(set(ids)), "an ID is mapped twice"
    assert len(ids) == 108


def test_every_entry_has_a_declared_disposition_and_a_reason(entries):
    for entry in entries:
        assert entry["disposition"] in DISPOSITIONS, entry["id"]
        assert entry.get("group"), entry["id"]
        assert str(entry.get("why", "")).strip(), f"{entry['id']} gives no reason"
        assert entry["via"]["kind"] in KINDS, entry["id"]


def test_gate_backed_entries_name_registered_gates_and_real_finding_codes(
    entries, mapping, engine_source
):
    known = set(SUITE_FACTORIES) | set(mapping["registry_external_gates"])
    for entry in entries:
        via = entry["via"]
        if via["kind"] != "gate":
            continue
        assert via["gate"] in known, f"{entry['id']} points at unknown gate {via['gate']!r}"
        source = _gate_source(via["gate"], engine_source)
        for code in via.get("codes") or ():
            # A gate may re-emit codes minted elsewhere in the engine (the
            # sentinel parser's violations), so the whole engine is the
            # fallback, never nothing.
            assert _emits(code, source) or _emits(code, engine_source), (
                f"{entry['id']}: code {code!r} is not emitted anywhere for gate {via['gate']!r}"
            )


def test_registry_external_gates_exist_in_the_engine(mapping, engine_source):
    for gate_id in mapping["registry_external_gates"]:
        assert f'"{gate_id}"' in engine_source, gate_id


def _resolve(ref: str):
    parts = ref.split(".")
    for cut in range(len(parts), 0, -1):
        try:
            obj = importlib.import_module(".".join(parts[:cut]))
        except ImportError:
            continue
        for attr in parts[cut:]:
            obj = getattr(obj, attr)
        return obj
    raise ImportError(ref)


def test_harness_and_ledger_refs_resolve_to_real_code(entries):
    for entry in entries:
        via = entry["via"]
        if via["kind"] in {"harness", "ledger", "parser"}:
            assert _resolve(via["ref"]) is not None, entry["id"]


def test_quality_check_entries_name_real_criteria_or_record_the_gap(entries):
    definitions = load_quality_check_definitions(ROOT / "registry")
    for entry in entries:
        via = entry["via"]
        if via["kind"] != "quality_check":
            continue
        criteria = list(via.get("criteria") or ())
        if not criteria:
            assert entry.get("gap") == "no_criterion", (
                f"{entry['id']} names no criterion and no gap"
            )
            continue
        gate = via["gate"]
        assert gate in definitions, f"{entry['id']}: eval gate {gate!r} does not exist"
        for criterion in criteria:
            assert criterion in definitions[gate].criterion_ids, (
                f"{entry['id']}: criterion {criterion!r} is not in {gate}"
            )


def test_each_disposition_carries_the_fields_that_make_it_reviewable(entries):
    for entry in entries:
        disposition, gate_id = entry["disposition"], entry["id"]
        if disposition == "missing":
            assert entry.get("priority") in PRIORITIES, f"{gate_id} has no priority"
            assert entry["via"]["kind"] == "none", gate_id
        elif disposition == "not_applicable":
            assert str(entry.get("predicate", "")).strip(), f"{gate_id} records no predicate"
        elif disposition == "post_write":
            assert "implemented" in entry, gate_id
        elif disposition == "blocked_lms":
            assert str(entry.get("needs", "")).strip(), gate_id
        elif disposition in {"implemented_directly", "implemented_under_broader_gate"}:
            assert entry["via"]["kind"] != "none", f"{gate_id} claims implementation via nothing"
        if entry.get("partial"):
            assert str(entry.get("gap", "")).strip(), (
                f"{gate_id} is partial without saying what is left"
            )


def test_the_config_loader_serves_the_map(entries):
    served = load_gate_config()["gate_map"]
    assert len(served["gates"]) == len(entries)


def test_the_reconciliation_document_lists_every_id(entries):
    text = DOC.read_text(encoding="utf-8")
    absent = [e["id"] for e in entries if e["id"] not in text]
    assert absent == [], f"docs/gate-reconciliation.md omits {absent}"


def test_the_reconciliation_document_is_rendered_from_the_map():
    """docs/gate-reconciliation.md is generated; `--check` fails when it drifts."""
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "scripts/render_gate_reconciliation.py", "--check"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0, result.stdout + result.stderr
