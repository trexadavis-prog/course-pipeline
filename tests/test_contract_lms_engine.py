"""Contract tests for ``contracts/lms-engine/v1/`` JSON Schemas and examples.

Locks three invariants for the Course Builder frontend and ``lesson-engine``:
1. Every schema in ``contracts/lms-engine/v1/*.schema.json`` is valid Draft 2020-12
   JSON Schema, requires ``contract_version == "v1"``, and forbids unknown keys.
2. Step, stage, skill, checkpoint, role, co-sign order, Phase-1 skipped steps,
   reopen target, and defect-owner enums/consts across all eight schemas match
   ``StepRegistry.load(REPO / "registry")`` with zero drift (and zero retired
   ``agent-*`` / ``PM`` / ``eval_gate`` vocabulary or inline reviewer prose on
   ``POST /step-jobs``).
3. Every valid fixture in ``contracts/lms-engine/v1/examples/*.json`` validates
   against its schema (including exact canonical block SHA-256 hashes), and every
   malformed fixture in ``contracts/lms-engine/v1/examples/invalid/*.invalid.json``
   plus targeted mutation cases are rejected.
"""

from __future__ import annotations

import copy
import hashlib
import json
import tomllib
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from lesson_engine.checkpoint_policy import VIDEO_TRACK_REOPEN_STEPS
from lesson_engine.registry import VALID_ROLES, StepRegistry

REPO = Path(__file__).resolve().parents[1]
CONTRACT_DIR = REPO / "contracts" / "lms-engine" / "v1"
EXAMPLES_DIR = CONTRACT_DIR / "examples"
INVALID_DIR = EXAMPLES_DIR / "invalid"

EXPECTED_SCHEMAS: tuple[str, ...] = (
    "start_step_job.request.schema.json",
    "step_job_status.schema.json",
    "step_job_event.schema.json",
    "lesson_identity.schema.json",
    "course_map.schema.json",
    "step_current.schema.json",
    "send_back.schema.json",
    "add_version.request.schema.json",
    "review_notification.schema.json",
)

EXPECTED_TRACKS: tuple[str, ...] = (
    "course",
    "plan",
    "build3",
    "lesson_track",
    "video_track",
    "publish",
)

EXPECTED_STATES: tuple[str, ...] = (
    "queued",
    "running",
    "needs_review",
    "awaiting_cosign",
    "skipped",
    "stale",
    "approved",
    "halted",
)

# Maps every valid example file to the schema it must satisfy.
VALID_EXAMPLE_MAP: dict[str, str] = {
    "course_map.sample.json": "course_map.schema.json",
    "start_step_job.normal.json": "start_step_job.request.schema.json",
    "start_step_job.rerun.json": "start_step_job.request.schema.json",
    "start_step_job.cosign_approval.json": "start_step_job.request.schema.json",
    "start_step_job.reopen_script.json": "start_step_job.request.schema.json",
    "lesson_identity.phase1.json": "lesson_identity.schema.json",
    "lesson_identity.phase3.json": "lesson_identity.schema.json",
    "step_job_status.running.json": "step_job_status.schema.json",
    "step_job_status.needs_review.json": "step_job_status.schema.json",
    "step_job_event.running.json": "step_job_event.schema.json",
    "step_job_event.needs_review.json": "step_job_event.schema.json",
    "step_job_event.awaiting_cosign.json": "step_job_event.schema.json",
    "step_job_event.skipped.json": "step_job_event.schema.json",
    "step_job_event.stale.json": "step_job_event.schema.json",
    "step_job_event.approved_reopen_script.json": "step_job_event.schema.json",
    "step_job_event.halted.json": "step_job_event.schema.json",
    "step_current.json": "step_current.schema.json",
    "step_current.cosign_needs_review.json": "step_current.schema.json",
    "send_back.json": "send_back.schema.json",
    "send_back.reopen_script.json": "send_back.schema.json",
    "add_version.request.json": "add_version.request.schema.json",
    "review_notification.review_ready.json": "review_notification.schema.json",
    "review_notification.cosign_handoff.json": "review_notification.schema.json",
    "review_notification.script_reopened.json": "review_notification.schema.json",
    "review_notification.intake_ready.json": "review_notification.schema.json",
}

INVALID_EXAMPLE_MAP: dict[str, str] = {
    "start_step_job.request.invalid.json": "start_step_job.request.schema.json",
    "step_job_status.invalid.json": "step_job_status.schema.json",
    "step_job_event.invalid.json": "step_job_event.schema.json",
    "lesson_identity.invalid.json": "lesson_identity.schema.json",
    "course_map.invalid.json": "course_map.schema.json",
    "course_map.out_of_order_cosign.invalid.json": "course_map.schema.json",
    "step_current.invalid.json": "step_current.schema.json",
    "step_current.bad_sha256.invalid.json": "step_current.schema.json",
    "send_back.invalid.json": "send_back.schema.json",
    "add_version.request.invalid.json": "add_version.request.schema.json",
    "review_notification.pii_email.invalid.json": "review_notification.schema.json",
    "review_notification.cosign_both_roles.invalid.json": "review_notification.schema.json",
}


def canonical_blocks_sha256(blocks: list[dict[str, str]]) -> str:
    """Canonical block hash from ``contracts/lms-engine/v1/README.md``."""
    payload = json.dumps(
        [{"name": b["name"], "markdown": b["markdown"]} for b in blocks],
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text(encoding="utf-8")))


def _validator(schema_name: str) -> jsonschema.Draft202012Validator:
    schema = _load_json(CONTRACT_DIR / schema_name)
    jsonschema.Draft202012Validator.check_schema(schema)
    return jsonschema.Draft202012Validator(
        schema,
        format_checker=jsonschema.Draft202012Validator.FORMAT_CHECKER,
    )


def test_pyproject_declares_jsonschema_in_dev_and_lint_extras() -> None:
    pyproject = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    extras = pyproject["project"]["optional-dependencies"]
    for group in ("dev", "lint"):
        deps = [dep.split(">=")[0].split("<")[0].strip() for dep in extras[group]]
        assert "jsonschema" in deps, f"`jsonschema` missing from optional-dependencies.{group}"


def test_contract_readme_and_all_eight_schemas_exist() -> None:
    readme = CONTRACT_DIR / "README.md"
    assert readme.is_file(), "contracts/lms-engine/v1/README.md is missing"
    readme_text = readme.read_text(encoding="utf-8")
    for required_term in (
        "contract_version",
        "sha256",
        "awaiting_cosign",
        "reopen_script",
        "reopen_note_id",
        "lesson_track",
        "video_track",
        "review_notification.schema.json",
    ):
        assert required_term in readme_text

    present_schemas = sorted(p.name for p in CONTRACT_DIR.glob("*.schema.json"))
    assert present_schemas == sorted(EXPECTED_SCHEMAS)


@pytest.mark.parametrize("schema_name", EXPECTED_SCHEMAS)
def test_every_schema_is_valid_draft_2020_12_and_forbids_legacy_terms(schema_name: str) -> None:
    raw = (CONTRACT_DIR / schema_name).read_text(encoding="utf-8")
    for retired in ("agent_id", "agent-0", "agent-1", "eval_gate", '"PM"'):
        assert retired not in raw, f"{schema_name} still carries retired vocabulary {retired!r}"

    schema = json.loads(raw)
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert "contract_version" in schema["required"]
    assert schema["properties"]["contract_version"] == {"type": "string", "const": "v1"}
    assert schema.get("additionalProperties") is False
    jsonschema.Draft202012Validator.check_schema(schema)


def test_start_step_job_carries_ids_only_and_reopen_example_matches_dag_join() -> None:
    start_schema = _load_json(CONTRACT_DIR / "start_step_job.request.schema.json")
    approval_props = start_schema["$defs"]["approval_ref"]["properties"]
    assert "reopen_notes" not in approval_props, (
        "POST /step-jobs must carry IDs only (reopen_note_id), never reviewer prose"
    )
    assert "reopen_note_id" in approval_props

    reopen_req = _load_json(EXAMPLES_DIR / "start_step_job.reopen_script.json")
    reopen_note = _load_json(EXAMPLES_DIR / "send_back.reopen_script.json")
    assert reopen_req["step_id"] in {"stage-5-skill-5", "quality_check_all"}
    assert reopen_req["track"] == "publish"
    assert reopen_req["approval_ref"]["checkpoint_id"] == "final_lesson_approval"
    assert reopen_req["approval_ref"]["reopen_script"] is True
    assert reopen_req["approval_ref"]["reopen_note_id"] == reopen_note["send_back_id"]
    assert reopen_note["kind"] == "reopen_script"
    assert reopen_note["from_checkpoint_id"] == "final_lesson_approval"
    assert reopen_note["target_step_id"] == VIDEO_TRACK_REOPEN_STEPS[0]


def test_contract_enums_match_live_step_registry_without_drift() -> None:
    reg = StepRegistry.load(REPO / "registry")

    generator_stages = sorted({s.step_id for s in reg.steps if s.stage_id is not None})
    quality_checks = sorted(
        {
            step.step_id
            for pipe in reg.pipelines.values()
            for step in pipe.steps
            if step.is_quality_check
        }
    )
    checkpoints = sorted(
        {
            step.step_id
            for pipe in reg.pipelines.values()
            for step in pipe.steps
            if step.is_checkpoint
        }
    )
    all_builder_steps = sorted(
        {
            step.step_id
            for pipe in reg.pipelines.values()
            for step in pipe.steps
            if step.step_id != "emit"
        }
    )
    skill_ids = sorted({str(s.skill_id) for s in reg.steps if s.skill_id is not None})
    cosign_orders = {
        step.signoff_order
        for pipe in reg.pipelines.values()
        for step in pipe.steps
        if step.signoff_order
    }
    assert cosign_orders == {("ID", "SME")}
    expected_signoff_order = list(next(iter(cosign_orders)))

    course_map_review = reg.pipelines["course"].entry("course_map_review")
    phase1_skipped = [
        step.step_id
        for step in reg.pipelines["lesson"].steps
        if step.phases and "1" not in step.phases
    ]

    # 1. start_step_job.request.schema.json
    start_schema = _load_json(CONTRACT_DIR / "start_step_job.request.schema.json")
    assert sorted(start_schema["$defs"]["runnable_step_id"]["enum"]) == sorted(
        generator_stages + quality_checks
    )
    assert sorted(start_schema["$defs"]["workflow_role"]["enum"]) == sorted(VALID_ROLES)
    assert tuple(start_schema["$defs"]["track"]["enum"]) == EXPECTED_TRACKS
    assert sorted(start_schema["$defs"]["checkpoint_id"]["enum"]) == checkpoints
    assert start_schema["$defs"]["stage_number"]["enum"] == list(reg.stage_ids)
    assert (
        start_schema["$defs"]["co_signoffs"]["properties"]["required_order"]["const"]
        == expected_signoff_order
    )

    # 2. step_job_event.schema.json
    event_schema = _load_json(CONTRACT_DIR / "step_job_event.schema.json")
    assert sorted(event_schema["$defs"]["builder_step_id"]["enum"]) == all_builder_steps
    assert sorted(event_schema["$defs"]["checkpoint_id"]["enum"]) == checkpoints
    assert sorted(event_schema["$defs"]["workflow_role"]["enum"]) == sorted(VALID_ROLES)
    assert tuple(event_schema["$defs"]["track"]["enum"]) == EXPECTED_TRACKS
    assert tuple(event_schema["$defs"]["job_state"]["enum"]) == EXPECTED_STATES
    assert event_schema["$defs"]["stage_number"]["enum"] == list(reg.stage_ids)
    assert (
        event_schema["$defs"]["co_signoffs"]["properties"]["required_order"]["const"]
        == expected_signoff_order
    )

    # 3. step_job_status.schema.json (full enum + invariant parity with step_job_event)
    status_schema = _load_json(CONTRACT_DIR / "step_job_status.schema.json")
    assert sorted(status_schema["$defs"]["builder_step_id"]["enum"]) == all_builder_steps
    assert sorted(status_schema["$defs"]["checkpoint_id"]["enum"]) == checkpoints
    assert sorted(status_schema["$defs"]["workflow_role"]["enum"]) == sorted(VALID_ROLES)
    assert tuple(status_schema["$defs"]["track"]["enum"]) == EXPECTED_TRACKS
    assert tuple(status_schema["$defs"]["job_state"]["enum"]) == EXPECTED_STATES
    assert status_schema["$defs"]["stage_number"]["enum"] == list(reg.stage_ids)
    assert status_schema["properties"] == event_schema["properties"]
    assert status_schema["allOf"] == event_schema["allOf"]
    assert status_schema["$defs"] == event_schema["$defs"]

    # 4. step_current.schema.json
    current_schema = _load_json(CONTRACT_DIR / "step_current.schema.json")
    assert sorted(current_schema["$defs"]["builder_step_id"]["enum"]) == all_builder_steps
    assert sorted(current_schema["$defs"]["checkpoint_id"]["enum"]) == checkpoints
    assert sorted(current_schema["$defs"]["workflow_role"]["enum"]) == sorted(VALID_ROLES)
    assert tuple(current_schema["$defs"]["track"]["enum"]) == EXPECTED_TRACKS
    assert tuple(current_schema["$defs"]["job_state"]["enum"]) == EXPECTED_STATES
    assert current_schema["$defs"]["stage_number"]["enum"] == list(reg.stage_ids)
    assert current_schema["$defs"]["approval_ref"] == start_schema["$defs"]["approval_ref"]

    # 5. course_map.schema.json
    course_map_schema = _load_json(CONTRACT_DIR / "course_map.schema.json")
    assert sorted(course_map_schema["$defs"]["workflow_role"]["enum"]) == sorted(VALID_ROLES)
    cm_approval = course_map_schema["properties"]["approval"]["properties"]
    assert cm_approval["checkpoint_id"]["const"] == course_map_review.step_id
    assert cm_approval["workflow_role"]["const"] == course_map_review.signoff_order[-1]
    assert (
        cm_approval["co_signoffs"]["properties"]["required_order"]["const"]
        == list(course_map_review.signoff_order)
    )

    # 6. lesson_identity.schema.json
    lesson_id_schema = _load_json(CONTRACT_DIR / "lesson_identity.schema.json")
    assert (
        lesson_id_schema["properties"]["skipped_step_ids"]["items"]["enum"] == phase1_skipped
    )
    assert (
        lesson_id_schema["allOf"][0]["then"]["properties"]["skipped_step_ids"]["const"]
        == phase1_skipped
    )

    # 7. add_version.request.schema.json
    add_version_schema = _load_json(CONTRACT_DIR / "add_version.request.schema.json")
    assert sorted(add_version_schema["properties"]["step_id"]["enum"]) == generator_stages
    assert add_version_schema["$defs"]["stage_number"]["enum"] == list(reg.stage_ids)
    assert sorted(add_version_schema["$defs"]["skill_id"]["enum"]) == skill_ids
    assert tuple(add_version_schema["$defs"]["track"]["enum"]) == EXPECTED_TRACKS

    # 8. send_back.schema.json
    send_back_schema = _load_json(CONTRACT_DIR / "send_back.schema.json")
    assert sorted(send_back_schema["properties"]["from_checkpoint_id"]["enum"]) == checkpoints
    assert sorted(send_back_schema["$defs"]["generator_step_id"]["enum"]) == generator_stages
    assert (
        send_back_schema["$defs"]["reopen_target_step_id"]["const"]
        == VIDEO_TRACK_REOPEN_STEPS[0]
    )

    # 9. review_notification.schema.json
    external_steps = sorted(
        {
            step.step_id
            for pipe in reg.pipelines.values()
            for step in pipe.steps
            if step.is_external
        }
    )
    notif_schema = _load_json(CONTRACT_DIR / "review_notification.schema.json")
    assert sorted(notif_schema["$defs"]["workflow_role"]["enum"]) == sorted(VALID_ROLES)
    assert tuple(notif_schema["$defs"]["track"]["enum"]) == EXPECTED_TRACKS
    assert sorted(notif_schema["$defs"]["notifiable_step_id"]["enum"]) == sorted(
        checkpoints + external_steps + quality_checks
    )
    assert sorted(send_back_schema["$defs"]["workflow_role"]["enum"]) == sorted(VALID_ROLES)
    assert sorted(send_back_schema["$defs"]["defect_category"]["enum"]) == sorted(reg.defect_owners)


def test_every_example_file_on_disk_is_registered_in_the_test_suite() -> None:
    valid_on_disk = sorted(p.name for p in EXAMPLES_DIR.glob("*.json"))
    assert valid_on_disk == sorted(VALID_EXAMPLE_MAP), (
        "Unregistered or missing valid example in contracts/lms-engine/v1/examples/"
    )
    invalid_on_disk = sorted(p.name for p in INVALID_DIR.glob("*.invalid.json"))
    assert invalid_on_disk == sorted(INVALID_EXAMPLE_MAP), (
        "Unregistered or missing invalid example in contracts/lms-engine/v1/examples/invalid/"
    )
    # Every schema has at least one valid and one invalid fixture.
    assert set(VALID_EXAMPLE_MAP.values()) == set(EXPECTED_SCHEMAS)
    assert set(INVALID_EXAMPLE_MAP.values()) == set(EXPECTED_SCHEMAS)


@pytest.mark.parametrize(("example_name", "schema_name"), sorted(VALID_EXAMPLE_MAP.items()))
def test_valid_examples_pass_schema_and_hash_invariants(
    example_name: str, schema_name: str
) -> None:
    payload = _load_json(EXAMPLES_DIR / example_name)
    _validator(schema_name).validate(payload)

    if "blocks" in payload and "sha256" in payload:
        assert payload["sha256"] == canonical_blocks_sha256(payload["blocks"]), (
            f"{example_name} sha256 does not match canonical block hash"
        )
    for subkey in ("working_copy", "latest_engine_version"):
        sub = payload.get(subkey)
        if isinstance(sub, dict) and "blocks" in sub and "sha256" in sub:
            assert sub["sha256"] == canonical_blocks_sha256(sub["blocks"]), (
                f"{example_name}.{subkey} sha256 does not match canonical block hash"
            )


@pytest.mark.parametrize(("invalid_name", "schema_name"), sorted(INVALID_EXAMPLE_MAP.items()))
def test_invalid_fixture_files_are_rejected(invalid_name: str, schema_name: str) -> None:
    payload = _load_json(INVALID_DIR / invalid_name)
    with pytest.raises(jsonschema.ValidationError):
        _validator(schema_name).validate(payload)


def test_cosign_order_and_pre_sign_state_invariants() -> None:
    # Pre-sign needs_review with signed=[] and awaiting_roles=["ID", "SME"] is valid on event/status/current.
    ev = _load_json(EXAMPLES_DIR / "step_job_event.awaiting_cosign.json")
    pre_sign_ev = copy.deepcopy(ev)
    pre_sign_ev["state"] = "needs_review"
    pre_sign_ev["workflow_role"] = "ID"
    pre_sign_ev["co_signoffs"] = {
        "required_order": ["ID", "SME"],
        "awaiting_roles": ["ID", "SME"],
        "signed": [],
    }
    _validator("step_job_event.schema.json").validate(pre_sign_ev)
    _validator("step_job_status.schema.json").validate(pre_sign_ev)

    # awaiting_cosign rejects signed=[] or first signer == SME.
    empty_awaiting = copy.deepcopy(ev)
    empty_awaiting["co_signoffs"]["signed"] = []
    with pytest.raises(jsonschema.ValidationError):
        _validator("step_job_event.schema.json").validate(empty_awaiting)

    sme_first = copy.deepcopy(ev)
    sme_first["co_signoffs"]["signed"][0]["workflow_role"] = "SME"
    with pytest.raises(jsonschema.ValidationError):
        _validator("step_job_event.schema.json").validate(sme_first)
    with pytest.raises(jsonschema.ValidationError):
        _validator("step_job_status.schema.json").validate(sme_first)

    # Completed co-sign on start_step_job, course_map, and step_current rejects [SME, ID] or [ID, ID].
    cosign_start = _load_json(EXAMPLES_DIR / "start_step_job.cosign_approval.json")
    for roles in (("SME", "ID"), ("ID", "ID")):
        bad_start = copy.deepcopy(cosign_start)
        bad_start["approval_ref"]["co_signoffs"]["signed"][0]["workflow_role"] = roles[0]
        bad_start["approval_ref"]["co_signoffs"]["signed"][1]["workflow_role"] = roles[1]
        with pytest.raises(jsonschema.ValidationError):
            _validator("start_step_job.request.schema.json").validate(bad_start)

        cur = _load_json(EXAMPLES_DIR / "step_current.json")
        cur["latest_approval"] = copy.deepcopy(bad_start["approval_ref"])
        with pytest.raises(jsonschema.ValidationError):
            _validator("step_current.schema.json").validate(cur)


def test_frontend_ergonomic_invariants_reject_cross_field_violations() -> None:
    # 1. Phase 1 lesson_identity cannot claim has_lesson_quiz=True or empty skipped_step_ids.
    phase1 = _load_json(EXAMPLES_DIR / "lesson_identity.phase1.json")
    bad_phase1 = copy.deepcopy(phase1)
    bad_phase1["has_lesson_quiz"] = True
    with pytest.raises(jsonschema.ValidationError):
        _validator("lesson_identity.schema.json").validate(bad_phase1)

    # 2. start_step_job rejects PM role, agent-1-skill-1 step_id, or artifact/reviewer prose smuggling.
    start = _load_json(EXAMPLES_DIR / "start_step_job.normal.json")
    for mutator in (
        lambda d: d["requested_by"].update({"workflow_role": "PM"}),
        lambda d: d.update({"step_id": "agent-1-skill-1"}),
        lambda d: d.update({"markdown": "smuggled artifact text"}),
        lambda d: d["approval_ref"].update({"reopen_notes": "smuggled reviewer prose"}),
        lambda d: d.update({"send_back_id": "sb-1", "charge": "pipeline"}),
    ):
        broken = copy.deepcopy(start)
        mutator(broken)
        with pytest.raises(jsonschema.ValidationError):
            _validator("start_step_job.request.schema.json").validate(broken)

    # 3. reopen_script=True requires final_lesson_approval and non-null reopen_note_id on BOTH start_step_job and step_current.
    reopen_req = _load_json(EXAMPLES_DIR / "start_step_job.reopen_script.json")
    bad_reopen_checkpoint = copy.deepcopy(reopen_req)
    bad_reopen_checkpoint["approval_ref"]["checkpoint_id"] = "script_review"
    with pytest.raises(jsonschema.ValidationError):
        _validator("start_step_job.request.schema.json").validate(bad_reopen_checkpoint)

    bad_reopen_note_id = copy.deepcopy(reopen_req)
    bad_reopen_note_id["approval_ref"]["reopen_note_id"] = None
    with pytest.raises(jsonschema.ValidationError):
        _validator("start_step_job.request.schema.json").validate(bad_reopen_note_id)

    cur = _load_json(EXAMPLES_DIR / "step_current.json")
    cur_bad_reopen = copy.deepcopy(cur)
    cur_bad_reopen["latest_approval"] = copy.deepcopy(bad_reopen_checkpoint["approval_ref"])
    with pytest.raises(jsonschema.ValidationError):
        _validator("step_current.schema.json").validate(cur_bad_reopen)

    # 4. step_job_event & step_job_status enforce identical halt, stale_reason, and reopen_script rules.
    running = _load_json(EXAMPLES_DIR / "step_job_status.running.json")
    for schema_name in ("step_job_event.schema.json", "step_job_status.schema.json"):
        bad_non_stale_reason = copy.deepcopy(running)
        bad_non_stale_reason["stale_reason"] = {
            "triggered_by_checkpoint": "final_lesson_approval",
            "triggered_by_user_id": "usr-sme-peter",
            "notes": "Should not appear on running state.",
            "at": "2026-12-18T04:05:00Z",
        }
        with pytest.raises(jsonschema.ValidationError):
            _validator(schema_name).validate(bad_non_stale_reason)

        bad_reopen_flag = copy.deepcopy(running)
        bad_reopen_flag["reopen_script"] = True
        with pytest.raises(jsonschema.ValidationError):
            _validator(schema_name).validate(bad_reopen_flag)

        bad_stale_missing_reason = copy.deepcopy(running)
        bad_stale_missing_reason["state"] = "stale"
        bad_stale_missing_reason["stale_reason"] = None
        with pytest.raises(jsonschema.ValidationError):
            _validator(schema_name).validate(bad_stale_missing_reason)
