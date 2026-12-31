"""The eval gate examples under fixtures/quality_checks/ stay tied to the registry.

Each record is an excerpt with an expected verdict. Two drifts would make the
set worthless: a record naming a criterion the gate definition no longer has,
and a record written against a gate definition that has since changed. Both
fail here. A FAIL record that names no criterion must say in `gap` which owner
is missing, so the gaps stay visible instead of implied.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
import yaml

from lesson_engine.gates import default_gate_registry
from lesson_engine.quality_checks import load_quality_check_definitions

REPO = Path(__file__).resolve().parents[1]
EXAMPLES = REPO / "fixtures" / "quality_checks"
SCHEMA = "cp-eval-example-v1"
KINDS = {"candidate": "CANDIDATE", "good": "PASS", "bad": "FAIL"}
REQUIRED = {
    "schemaVersion",
    "exampleId",
    "gate",
    "kind",
    "label",
    "block",
    "artifactScope",
    "inputExcerpt",
    "externalArtifact",
    "expectedDecision",
    "defectCodes",
    "expectedFailingCriteria",
    "exercisedCriteria",
    "deterministicGates",
    "gap",
    "pairedWith",
    "rationale",
    "notGoldBecause",
    "source",
    "specVersion",
    "humanApproved",
    "approvedBy",
    "approvedOn",
}


def _records() -> list[dict]:
    paths = sorted(EXAMPLES.rglob("*.example.json"))
    assert paths, "no eval gate examples found"
    return [json.loads(p.read_text(encoding="utf-8")) for p in paths]


@pytest.fixture(scope="module")
def records() -> list[dict]:
    return _records()


@pytest.fixture(scope="module")
def definitions():
    return load_quality_check_definitions(REPO / "registry")


def test_every_record_has_the_full_shape_and_a_unique_id(records):
    ids = [r["exampleId"] for r in records]
    assert len(ids) == len(set(ids)), "duplicate exampleId"
    for r in records:
        assert r["schemaVersion"] == SCHEMA, r["exampleId"]
        assert set(r) == REQUIRED, f"{r['exampleId']}: keys {set(r) ^ REQUIRED}"
        assert r["kind"] in KINDS and r["label"] == KINDS[r["kind"]], r["exampleId"]
        assert r["humanApproved"] is True and r["approvedBy"], r["exampleId"]
        assert r["rationale"], f"{r['exampleId']} gives no rationale"


def test_records_live_under_the_gate_they_name(records, definitions):
    for path in sorted(EXAMPLES.rglob("*.example.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        assert record["gate"] in definitions, f"{path.name}: unknown gate {record['gate']!r}"
        assert path.parent.name == record["gate"], f"{path.name} is filed under the wrong gate"


def test_every_record_names_a_block_the_gate_judges(records, definitions):
    for r in records:
        blocks = definitions[r["gate"]].blocks
        assert r["block"] in blocks, f"{r['exampleId']}: {r['block']!r} not in {blocks}"


def test_every_criterion_id_exists_in_the_gate_definition(records, definitions):
    for r in records:
        known = set(definitions[r["gate"]].criterion_ids)
        for cid in [*r["expectedFailingCriteria"], *r["exercisedCriteria"]]:
            assert cid in known, f"{r['exampleId']} names {cid!r}; {r['gate']} has {sorted(known)}"


def test_every_deterministic_gate_named_is_registered(records):
    """Suite gates come from the Python registry; pre-flight gates run before it
    and are listed by the gate map as ``registry_external_gates``."""
    gate_map = yaml.safe_load((REPO / "registry/gate_config/gate_map.yaml").read_text("utf-8"))
    registered = set(default_gate_registry().gate_ids) | set(gate_map["registry_external_gates"])
    for r in records:
        for entry in r["deterministicGates"]:
            assert entry["gate"] in registered, (
                f"{r['exampleId']} names deterministic gate {entry['gate']!r}; "
                f"registered: {sorted(registered)}"
            )


def test_verdict_fields_agree_with_kind(records):
    for r in records:
        rid = r["exampleId"]
        if r["kind"] == "candidate":
            assert r["expectedDecision"] is None and r["inputExcerpt"] is None, rid
            assert r["externalArtifact"] and r["notGoldBecause"], (
                f"{rid} must say why it is not gold"
            )
            assert not r["expectedFailingCriteria"] and not r["defectCodes"], rid
        elif r["kind"] == "good":
            assert r["expectedDecision"] == "accept" and r["inputExcerpt"], rid
            assert not r["expectedFailingCriteria"] and not r["defectCodes"] and r["gap"] is None, (
                rid
            )
            assert r["exercisedCriteria"], f"{rid} says which criteria it satisfies"
        else:
            assert r["expectedDecision"] == "reject" and r["inputExcerpt"], rid
            assert r["defectCodes"], f"{rid} preserves a defect but names none"
            if not r["expectedFailingCriteria"]:
                assert r["gap"] or r["deterministicGates"], (
                    f"{rid} is a FAIL with no criterion, no deterministic gate and no `gap`"
                )


def test_pairs_point_at_each_other(records):
    by_id = {r["exampleId"]: r for r in records}
    for r in records:
        if r["pairedWith"] is not None:
            other = by_id.get(r["pairedWith"])
            assert other is not None, f"{r['exampleId']} pairs with unknown {r['pairedWith']!r}"
            assert other["pairedWith"] == r["exampleId"], f"{r['exampleId']} pair is one-way"
            assert {r["kind"], other["kind"]} == {"good", "bad"}, r["exampleId"]


def test_every_record_is_pinned_to_the_current_gate_definition(records):
    for r in records:
        pin = r["specVersion"]
        path = REPO / pin["id"]
        assert path.name == f"{r['gate']}.yaml", r["exampleId"]
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        assert pin["sha256"] == actual, (
            f"{r['exampleId']} was written against a different {pin['id']}; re-read the example "
            "against the current criteria and re-pin (fixtures/quality_checks/README.md)"
        )


def test_fixture_catalog_does_not_read_examples():
    """The oracle catalog must keep ignoring this folder: different schema, no promotion."""
    from lesson_engine.oracles import FixtureCatalog

    catalog = FixtureCatalog.load(REPO / "fixtures")
    assert not any(fid.startswith("gate") for fid in catalog.records)
