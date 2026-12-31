from __future__ import annotations

import json

import pytest

from lesson_engine.contracts import (
    RUN_CONTRACT_VERSION,
    STAGE_MANIFEST_VERSION,
    ManifestValidationError,
    RunEnvelope,
    SpecReference,
    StageManifest,
    WriterPatch,
    WriterProposal,
    sha256_text,
)
from lesson_engine.runstore import RunRecord


def envelope() -> RunEnvelope:
    return RunEnvelope(
        run_id="run-1",
        step_id="draft",
        deliverable="lesson_draft",
        scope="lesson",
        phase="P1",
        lesson_type="standard",
        run_mode="final",
        target_id="lesson-1",
        destination_id="page-1",
        input_version="input-v1",
        spec_chain=(SpecReference("notion://spec", "a" * 64),),
        ledger_handle="ledger-1",
        writer_authorization="authorization-1",
    )


def manifest() -> StageManifest:
    content = "draft text"
    proposal = WriterProposal(
        destination_id="page-1",
        expected_input_version="input-v1",
        idempotency_key="run-1+draft+lesson-1+output-v1",
        patches=(WriterPatch("lesson_draft", "replace", sha256_text(content), content),),
        output_version="output-v1",
    )
    return StageManifest(
        run_envelope=envelope(),
        input_artifacts=(
            {
                "artifactId": "outline",
                "version": "v1",
                "hash": "b" * 64,
                "sourcePointers": ["stage:outline"],
            },
        ),
        locked_values={"lessonId": "lesson-1"},
        owned_outputs=(
            {"outputId": "draft", "regionId": "draft", "hash": "c" * 64, "status": "passed"},
        ),
        protected_regions=(
            {"regionId": "draft", "rawHash": "c" * 64, "normalizationVersion": "v1"},
        ),
        commitment_proposals=(),
        source_evidence=(),
        gate_results=(),
        repairs=(),
        writer_proposal=proposal,
        telemetry={"tokens": {"input": 10, "output": 4}},
        final_status="passed",
        post_write_result={"finalHashes": {"draft": "c" * 64}},
    )


def test_manifest_round_trips_with_canonical_json_field_names():
    payload = manifest().to_dict()

    assert payload["manifestVersion"] == STAGE_MANIFEST_VERSION
    assert payload["runEnvelope"]["contractVersion"] == RUN_CONTRACT_VERSION
    assert StageManifest.from_dict(json.loads(json.dumps(payload))) == manifest()


def test_envelope_rejects_the_wrong_contract_version():
    payload = envelope().to_dict()
    payload["contractVersion"] = "future-version"

    with pytest.raises(ManifestValidationError, match="unsupported contractVersion"):
        RunEnvelope.from_dict(payload)


def test_writer_rejects_content_that_does_not_match_its_hash():
    with pytest.raises(ManifestValidationError, match="does not match"):
        WriterPatch("draft", "replace", "d" * 64, "different text")


def test_legacy_run_record_without_contract_or_manifests_still_loads():
    record = RunRecord.from_dict({"run_id": "old", "created_at": "2025-01-01T00:00:00Z"})

    assert record.contract_version is None
    assert record.stages == {}
