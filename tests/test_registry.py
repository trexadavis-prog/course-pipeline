"""Registry lookup: keyed on (step_id, phase, lesson_type), never on step number.

The registry mirrors the Notion "ID Guide -- New Step 0-5 Course Development
Workflow". Every assertion about a slug, a checkpoint, or a selection rule
here is a statement about that guide, and changes when it does -- see
docs/notion-authority.md.
"""

from __future__ import annotations

import json

import pytest

from lesson_engine.errors import RegistryError
from lesson_engine.quality_checks import QualityCheckDefinition
from lesson_engine.registry import WILDCARD, Pipeline, StepDefinition, StepRegistry

LESSON_STAGES = (
    "stage-1-skill-1",
    "stage-1-skill-1.2",
    "stage-2-skill-2",
    "stage-3-skill-3.1",
    "stage-3-skill-3.2",
    "stage-4-skill-4",
    "stage-5-skill-5",
    "emit",
)

LESSON_CHECKPOINTS = (
    "gospel_principle_selection",
    "lesson_plan_review",
    "apply_it_selection",
    "apply_it_cleanup_review",
    "assessment_selection",
    "final_lesson_approval",
    "script_review",
    "technical_script_edit",
    "video_handoff",
    "final_course_review",
)


def test_pipeline_sequence_is_the_declared_order(registry):
    assert registry.pipeline.step_ids == LESSON_STAGES
    assert registry.pipeline.checkpoint_ids == LESSON_CHECKPOINTS


def test_the_default_pipeline_is_the_lesson_track(registry):
    assert registry.default_pipeline == "lesson"
    assert set(registry.pipelines) == {"course", "lesson"}
    assert registry.pipeline is registry.pipelines["lesson"]
    assert registry.pipeline.emit_stage == "emit"


def test_the_course_pipeline_maps_then_stops_for_review(registry):
    """Step 0 runs course_outline -> approval -> stage-0-skill-0 -> review -> quality_check_0."""
    course = registry.pipelines["course"]
    assert course.step_ids == ("stage-0-skill-0",)
    assert course.checkpoint_ids == ("course_outline_approval", "course_map_review")
    assert course.emit_stage is None
    assert course.entry("course_outline_approval").label == "COURSE OUTLINE APPROVAL"
    assert course.entry("course_map_review").label == "COURSE MAP REVIEW"


def test_the_unit_track_is_parked_rather_than_silently_missing(registry):
    """The guide names a unit track but has no page for it yet.

    Parking it with a reason keeps the gap visible; dropping it would make the
    registry claim the guide has no unit work at all.
    """
    assert "unit_track" in registry.parked_pipelines
    assert registry.parked_pipelines["unit_track"].strip()
    assert "unit_track" not in registry.pipelines


def test_there_is_no_celebrations_stage(registry):
    assert "celebrations" not in registry.pipeline.step_ids
    assert "celebrations" not in registry.step_ids


def test_checkpoints_sit_between_the_right_stages(registry):
    pipeline = registry.pipeline
    assert pipeline.stages_before("gospel_principle_selection") == ("stage-1-skill-1",)
    assert pipeline.stages_before("lesson_plan_review") == (
        "stage-1-skill-1",
        "stage-1-skill-1.2",
    )
    assert pipeline.stages_before("apply_it_selection")[-1] == "stage-3-skill-3.1"
    assert pipeline.stages_before("apply_it_cleanup_review")[-1] == "stage-3-skill-3.2"
    assert pipeline.stages_before("assessment_selection")[-1] == "stage-4-skill-4"
    assert pipeline.stages_before("final_lesson_approval")[-1] == "stage-4-skill-4"
    assert pipeline.stages_before("script_review")[-1] == "stage-3-skill-3.1"
    assert pipeline.stages_before("technical_script_edit")[-1] == "stage-3-skill-3.1"
    assert pipeline.stages_before("video_handoff")[-1] == "stage-3-skill-3.1"
    assert pipeline.stages_before("final_course_review")[-1] == "stage-5-skill-5"
    # One whole-lesson eval gate is the only thing between the last sign-off
    # and delivery: the cross-agent check and the judgment rules in a single
    # judge pass (ADR 0008), then emit. It is not a model stage.
    assert pipeline.index_of("quality_check_all") == pipeline.index_of("final_course_review") + 1
    assert pipeline.index_of("emit") == pipeline.index_of("quality_check_all") + 1


def test_every_checkpoint_carries_its_notion_label(registry):
    labels = {
        slug: registry.pipeline.entry(slug).label for slug in registry.pipeline.checkpoint_ids
    }
    assert labels == {
        "gospel_principle_selection": "GOSPEL PRINCIPLE & BREAK SELECTION",
        "lesson_plan_review": "LESSON PLAN REVIEW",
        "apply_it_selection": "APPLY IT SELECTION",
        "apply_it_cleanup_review": "APPLY IT CLEANUP REVIEW",
        "assessment_selection": "ASSESSMENT SELECTION",
        "final_lesson_approval": "FINAL LESSON APPROVAL",
        "script_review": "SCRIPT REVIEW",
        "technical_script_edit": "TECHNICAL SCRIPT EDIT",
        "video_handoff": "VIDEO HANDOFF",
        "final_course_review": "FINAL COURSE REVIEW",
    }


def test_every_human_selection_reads_an_upstream_bank(registry):
    """A checkpoint that asks a human to choose names the bank and the bounds.

    The bounds are the guide's: one gospel bridge, two or three breaks, at
    least one Apply It option, at least one quiz item.
    """
    rules = {rule.target: rule for step in registry.pipeline.steps for rule in step.selects}
    assert set(rules) == {
        "gospel_bridge_selected",
        "breaks_selected",
        "apply_it_options_selected",
        "lesson_quiz_selected",
    }
    assert (
        rules["gospel_bridge_selected"].source,
        rules["gospel_bridge_selected"].minimum,
        rules["gospel_bridge_selected"].maximum,
    ) == ("gospel_bridge_options", 1, 1)
    assert (
        rules["breaks_selected"].source,
        rules["breaks_selected"].minimum,
        rules["breaks_selected"].maximum,
    ) == ("break_proposals", 2, 3)
    assert (
        rules["apply_it_options_selected"].source,
        rules["apply_it_options_selected"].minimum,
        rules["apply_it_options_selected"].maximum,
    ) == ("apply_it_option_bank", 1, None)
    assert (
        rules["lesson_quiz_selected"].source,
        rules["lesson_quiz_selected"].minimum,
        rules["lesson_quiz_selected"].maximum,
    ) == ("lesson_quiz_bank", 1, None)
    assert set(registry.pipeline.selected_block_names) == set(rules)


def test_checkpoints_without_a_selection_are_plain_approvals(registry):
    for slug in (
        "lesson_plan_review",
        "apply_it_cleanup_review",
        "final_lesson_approval",
        "script_review",
        "technical_script_edit",
        "video_handoff",
        "final_course_review",
    ):
        assert registry.pipeline.entry(slug).selects == ()


def test_lookup_falls_back_to_wildcards(registry):
    step = registry.lookup("stage-1-skill-1", "core", "concept")
    assert step.step_id == "stage-1-skill-1"
    assert step.phase == WILDCARD
    assert step.lesson_type == WILDCARD


def test_every_row_is_phase_neutral_until_notion_says_otherwise(registry):
    """The guide has one procedure per step, not one per phase.

    Phase and lesson-type rows come back when a Notion workflow page says a
    step differs by phase -- and not before, because a row with no governing
    page would be the engine inventing a rule.
    """
    assert registry.known_phases == ()
    assert registry.known_lesson_types == ()
    for slug in registry.pipeline.step_ids:
        assert registry.lookup(slug, "anything", "whatever").key == (slug, WILDCARD, WILDCARD)


def test_unknown_stage_is_reported_with_context(registry):
    with pytest.raises(RegistryError, match="no step registered"):
        registry.lookup("celebrations", "core", "concept")


def test_every_pipeline_stage_resolves(registry):
    steps = registry.resolve_pipeline("core", "concept")
    assert [s.step_id for s in steps] == list(registry.pipeline.step_ids)


def test_the_numbers_are_the_key_and_the_label_is_only_a_label(registry):
    """Agent and skill numbers ARE the identity (Visual Spec, "Retired 17 Sep
    2026" mapping table). The step id is how the engine spells them, and the
    label is free text that resolves nothing."""
    step = registry.lookup("stage-1-skill-1", "core", "concept")
    assert (step.stage_id, step.skill_id) == (1, "1")
    assert step.key == ("stage-1-skill-1", WILDCARD, WILDCARD)
    assert step.label == "Research and Learn It script"
    assert step.label not in step.key
    # The guide's Step 3 is two skills of Agent 3 and Step 1 has a 1.2 half;
    # a registry keyed by a bare step number could not say that.
    assert registry.lookup_skill(3, "3.1", "core", "concept").step_id == "stage-3-skill-3.1"
    assert registry.lookup_skill(3, "3.2", "core", "concept").step_id == "stage-3-skill-3.2"
    assert registry.lookup_skill(1, "1.2", "core", "concept").step_id == "stage-1-skill-1.2"
    assert registry.stage_ids == (0, 1, 2, 3, 4, 5)
    # emit is engine-native: the Delivery box, not an agent.
    emit = registry.lookup("emit", "core", "concept")
    assert emit.is_engine_native and emit.stage_id is None and emit.skill_id is None


def test_a_step_id_spelled_as_an_agent_carries_its_own_numbers():
    """`stage-1-skill-1.2` IS the numbers, so a row or pipeline entry may name
    a step by its id alone; the pair is read back out of it."""
    step = StepDefinition.from_dict({"step_id": "stage-1-skill-1.2"})
    assert (step.stage_id, step.skill_id) == (1, "1.2")
    # ... but the id and an explicit pair must agree.
    with pytest.raises(RegistryError, match="disagrees"):
        StepDefinition.from_dict({"step_id": "stage-1-skill-1.2", "stage_id": 2, "skill_id": "2"})
    # and a skill's leading number is its agent's number.
    with pytest.raises(RegistryError, match="belongs to stage 2"):
        StepDefinition.from_dict({"stage_id": 1, "skill_id": "2.1"})
    with pytest.raises(RegistryError, match="only one of"):
        StepDefinition.from_dict({"stage_id": 1})


def test_retired_keys_are_refused_with_the_replacement_named():
    """A row still written the pre-17-Sep-2026 way is refused, and the message
    says what to write instead, so the fix needs no archaeology."""
    for key, value in (
        ("stage_slug", "draft"),
        ("display", {"step_number": 2}),
        ("step_number", 2),
        ("slug", "draft"),
        ("agent_id", 1),
    ):
        with pytest.raises(RegistryError, match=f"retired on 17 Sep 2026.*{key}"):
            StepDefinition.from_dict({"step_id": "draft", key: value})


def test_retired_agent_id_key_mentions_stage_id():
    """A row still using the retired `agent_id` key is refused and names `stage_id`."""
    with pytest.raises(RegistryError, match="stage_id"):
        StepDefinition.from_dict({"agent_id": 1, "skill_id": "1"})


def test_input_contract_names_match_upstream_outputs(registry):
    """Hand-offs are by name, so every declared input must be produced upstream.

    "Upstream" includes the checkpoints: a stage may consume a block a human
    selected (``breaks_selected``) as long as the selection happens before it.
    It also includes the one thing external work does produce -- the blocks it
    declares it hands BACK into the run, such as the video links that come
    home from filming. An eval gate produces nothing: the judge reads blocks
    and answers, and that is not a registry row.
    """
    produced: set[str] = set()
    for entry in registry.pipeline.steps:
        if entry.is_checkpoint:
            produced.update(rule.target for rule in entry.selects)
            continue
        if entry.is_external:
            produced.update(entry.delivers)
            continue
        if not entry.is_stage:
            continue
        step = registry.lookup(entry.step_id, "core", "concept")
        for spec in step.input_contract:
            assert spec.name in produced, (
                f"{entry.step_id} consumes {spec.name!r} that nothing produced"
            )
        produced.update(step.output_contract.names)


def test_stages_consume_the_human_selection_not_the_bank(registry):
    """What flows downstream is what the human chose, never the whole bank."""
    production = registry.lookup("stage-2-skill-2", "core", "concept")
    assert "breaks_selected" in production.input_contract.names
    assert "break_proposals" not in production.input_contract.names
    cleanup = registry.lookup("stage-3-skill-3.2", "core", "concept")
    assert "apply_it_options_selected" in cleanup.input_contract.names
    assert "apply_it_option_bank" not in cleanup.input_contract.names
    prep = registry.lookup("stage-5-skill-5", "core", "concept")
    assert "lesson_quiz_selected" in prep.input_contract.names
    assert "lesson_quiz_bank" not in prep.input_contract.names


def test_defect_owners_point_at_stages_the_pipeline_runs(registry):
    """A send-back names a defect; the registry says which stage owns it."""
    assert registry.defect_owners["script"] == "stage-1-skill-1"
    assert registry.defect_owners["gospel_bridge"] == "stage-1-skill-1"
    assert registry.defect_owners["break"] == "stage-1-skill-1"
    assert registry.defect_owners["reason_relate"] == "stage-1-skill-1.2"
    assert registry.defect_owners["apply_it_options"] == "stage-3-skill-3.1"
    assert registry.defect_owners["apply_it_cleanup"] == "stage-3-skill-3.2"
    assert registry.defect_owners["teacher_activity"] == "stage-3-skill-3.1"
    assert registry.defect_owners["student_adaptation"] == "stage-3-skill-3.2"
    assert registry.defect_owners["assessment"] == "stage-4-skill-4"
    assert registry.defect_owners["prep_lms"] == "stage-5-skill-5"
    assert set(registry.defect_owners.values()) <= set(registry.pipeline.step_ids)


def test_the_ledger_still_receives_commitments(registry):
    """Vocabulary and source claims are the unit-wide promises the ledger keeps."""
    research = registry.lookup("stage-1-skill-1", "core", "concept")
    assert research.output_contract.spec_for("vocabulary_terms").commitment_type == "vocabulary"
    relate = registry.lookup("stage-1-skill-1.2", "core", "concept")
    assert relate.output_contract.spec_for("source_claims").commitment_type == "source"


def test_the_pages_humans_review_carry_durable_ids(registry):
    reviewed = {
        "stage-1-skill-1": "learn_it_script",
        "stage-1-skill-1.2": "reason_and_relate",
        "stage-2-skill-2": "scripts_page",
        "stage-3-skill-3.2": "research_modules_final",
        "stage-5-skill-5": "lms_lesson_page",
    }
    for slug, name in reviewed.items():
        spec = registry.lookup(slug, "core", "concept").output_contract.spec_for(name)
        assert spec.durable, (slug, name)
    faith_spec = (
        registry.lookup("stage-1-skill-1.2", "core", "concept")
        .output_contract.spec_for("faith_hooks")
    )
    assert faith_spec.durable
    materials_spec = (
        registry.lookup("stage-3-skill-3.2", "core", "concept")
        .output_contract.spec_for("materials_module")
    )
    assert materials_spec.durable


def test_option_banks_are_json_so_a_checkpoint_can_read_their_ids(registry):
    banks = {
        "stage-1-skill-1": ("gospel_bridge_options", "break_proposals"),
        "stage-3-skill-3.1": ("apply_it_option_bank",),
        "stage-4-skill-4": ("lesson_quiz_bank",),
    }
    for slug, names in banks.items():
        step = registry.lookup(slug, "core", "concept")
        for name in names:
            assert step.output_contract.spec_for(name).type == "json", (slug, name)


def test_duplicate_registry_keys_are_rejected():
    step = StepDefinition.from_dict({"step_id": "outline"})
    with pytest.raises(RegistryError, match="duplicate key"):
        StepRegistry(
            steps=[step, step],
            pipeline=Pipeline.from_list([{"kind": "stage", "step_id": "outline"}]),
        )


def test_pipeline_rejects_repeated_entries():
    with pytest.raises(RegistryError, match="repeats entries"):
        Pipeline.from_list(
            [{"kind": "stage", "step_id": "draft"}, {"kind": "stage", "step_id": "draft"}]
        )


def test_emit_stage_must_be_in_the_sequence():
    with pytest.raises(RegistryError, match="emit_stage"):
        Pipeline.from_list([{"kind": "stage", "step_id": "draft"}], emit_stage="emit")


def test_unknown_step_keys_are_rejected():
    with pytest.raises(RegistryError, match="unknown step keys"):
        StepDefinition.from_dict({"step_id": "draft", "colour": "blue"})


def test_prompt_templates_are_gone_from_the_registry_vocabulary():
    """The pivot killed the model-call template field; a row still carrying it
    is stale config, not a tolerated alias."""
    with pytest.raises(RegistryError, match="unknown step keys"):
        StepDefinition.from_dict({"step_id": "draft", "prompt_template": "stage.txt"})


def test_a_row_cannot_declare_both_spec_docs_and_a_skill():
    with pytest.raises(RegistryError, match="both"):
        StepDefinition.from_dict(
            {"step_id": "draft", "spec_docs": ["stages/draft.md"], "skill": "skills/draft"}
        )


def test_registry_requires_a_pipeline_sequence(tmp_path):
    (tmp_path / "steps.json").write_text(
        json.dumps({"steps": [{"step_id": "draft"}]}),
        encoding="utf-8",
    )
    with pytest.raises(RegistryError, match="no pipeline"):
        StepRegistry.load(tmp_path)


def test_registry_validates_pipeline_coverage(tmp_path):
    (tmp_path / "registry.json").write_text(
        json.dumps(
            {
                "sequence": [
                    {"kind": "stage", "step_id": "outline"},
                    {"kind": "stage", "step_id": "draft"},
                ],
                "steps": [{"step_id": "outline"}],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(RegistryError, match="draft"):
        StepRegistry.load(tmp_path)


# ==========================================================================
# Malformed rows: config is code, so a bad row must fail review, not runtime
# ==========================================================================


def test_a_step_that_is_not_a_mapping_is_rejected():
    with pytest.raises(RegistryError, match="each step must be a mapping"):
        StepDefinition.from_dict(["step_id", "draft"])


def test_a_step_without_an_identity_is_rejected():
    """The numbers (or a bare step id for an engine-native row) are the
    identity. A row without one is unaddressable, and the lookup that should
    have found it would report a missing step instead."""
    with pytest.raises(RegistryError, match="has no identity"):
        StepDefinition.from_dict({"phase": "2"})


def test_a_row_cannot_declare_both_gates_and_gate_set():
    """Two names for one field. Accepting both would make the effective gate
    set depend on a precedence rule nobody wrote down."""
    with pytest.raises(RegistryError, match="two names for one field"):
        StepDefinition.from_dict({"step_id": "draft", "gates": ["a"], "gate_set": ["b"]})


def test_gate_set_is_readable_under_either_spelling():
    from_gates = StepDefinition.from_dict({"step_id": "draft", "gates": ["a"]})
    from_gate_set = StepDefinition.from_dict({"step_id": "draft", "gate_set": ["a"]})
    assert from_gates.gate_set == from_gate_set.gates == ("a",)


@pytest.mark.parametrize("value", ["two", [], {}], ids=repr)
def test_a_non_integer_retry_cap_is_rejected(value):
    """The ladder spends this many model calls. A string here would raise deep
    inside a repair loop, after the spend rather than before it."""
    with pytest.raises(RegistryError, match="retry_cap must be an integer"):
        StepDefinition.from_dict({"step_id": "draft", "retry_cap": value})


def test_a_negative_retry_cap_is_rejected():
    with pytest.raises(RegistryError, match="must not be negative"):
        StepDefinition.from_dict({"step_id": "draft", "retry_cap": -1})


def test_zero_retries_is_a_legitimate_cap():
    """Distinct from unset: zero means escalate on the first failure, which is
    a real policy for a stage where a repair retry cannot help."""
    assert StepDefinition.from_dict({"step_id": "draft", "retry_cap": 0}).retry_cap == 0
    assert StepDefinition.from_dict({"step_id": "draft"}).retry_cap is None


def test_a_step_round_trips_through_to_dict(registry):
    """`to_dict` is what the run directory records, so it has to carry the
    fields a later reader needs to explain what ran."""
    step = registry.lookup("stage-2-skill-2", "core", "concept")
    payload = step.to_dict()
    assert payload["step_id"] == "stage-2-skill-2"
    assert (payload["stage_id"], payload["skill_id"]) == (2, "2")
    assert payload["label"] == "Production handoff"
    assert payload["quality_check"] is True
    assert payload["review_node"] == "script_review"
    assert payload["deliverables"][0]["name"] == "production_handoff"
    assert payload["deliverables"][0]["scope"] == "lesson"
    assert payload["output_contract"] == list(step.output_contract.names)


# ---- deliverables ---------------------------------------------------------


def test_a_deliverable_that_is_not_a_mapping_is_rejected():
    with pytest.raises(RegistryError, match="each deliverable must be a mapping"):
        StepDefinition.from_dict({"step_id": "assess", "deliverables": ["unit_test"]})


def test_unknown_deliverable_keys_are_rejected():
    with pytest.raises(RegistryError, match="unknown deliverable keys"):
        StepDefinition.from_dict(
            {
                "step_id": "assess",
                "deliverables": [{"name": "unit_test", "scope": "unit", "gates": []}],
            }
        )


@pytest.mark.parametrize("missing", ["name", "scope"])
def test_a_deliverable_needs_both_a_name_and_a_scope(missing):
    """Scope belongs to the deliverable, not the stage -- so a deliverable
    without one has no scope at all, and nothing would say so."""
    data = {"name": "unit_test", "scope": "unit"}
    data.pop(missing)
    with pytest.raises(RegistryError, match=f"missing required key `{missing}`"):
        StepDefinition.from_dict({"step_id": "assess", "deliverables": [data]})


def test_a_deliverable_inherits_the_stage_gate_set_unless_it_declares_one():
    step = StepDefinition.from_dict(
        {
            "step_id": "assess",
            "gates": ["stage_gate"],
            "deliverables": [
                {"name": "lesson_quiz", "scope": "lesson"},
                {"name": "unit_test", "scope": "unit", "gate_set": ["unit_gate"]},
            ],
        }
    )
    assert step.gates_for("lesson_quiz") == ("stage_gate",)
    assert step.gates_for("unit_test") == ("unit_gate",)


def test_asking_for_an_undeclared_deliverable_names_what_exists():
    step = StepDefinition.from_dict(
        {"step_id": "assess", "deliverables": [{"name": "unit_test", "scope": "unit"}]}
    )
    with pytest.raises(RegistryError, match=r"declares no deliverable 'course_test'"):
        step.gates_for("course_test")


# ---- the pipeline ---------------------------------------------------------


def test_a_pipeline_entry_of_an_unknown_kind_is_rejected():
    with pytest.raises(RegistryError, match="kind must be one of"):
        Pipeline.from_list([{"kind": "milestone", "step_id": "draft"}])


def test_a_pipeline_entry_without_an_identity_is_rejected():
    with pytest.raises(RegistryError, match="has no identity"):
        Pipeline.from_list([{"kind": "stage"}])


def test_an_empty_pipeline_is_rejected():
    """An empty sequence would run zero stages and report success."""
    with pytest.raises(RegistryError, match="pipeline sequence is empty"):
        Pipeline.from_list([])


def test_index_of_reports_a_slug_the_pipeline_does_not_contain():
    pipeline = Pipeline.from_list([{"kind": "stage", "step_id": "draft"}])
    with pytest.raises(RegistryError, match="not part of the pipeline sequence"):
        pipeline.index_of("celebrations")


# ---- loading --------------------------------------------------------------


def test_a_missing_registry_path_is_reported(tmp_path):
    with pytest.raises(RegistryError, match="does not exist"):
        StepRegistry.load(tmp_path / "nowhere")


def test_a_bare_list_of_steps_is_accepted(tmp_path):
    """Steps may be split across files, so a file holding only a list of rows
    is a normal shape rather than a malformed one."""
    (tmp_path / "steps.json").write_text(json.dumps([{"step_id": "draft"}]), encoding="utf-8")
    (tmp_path / "pipeline.json").write_text(
        json.dumps({"sequence": [{"kind": "stage", "step_id": "draft"}]}), encoding="utf-8"
    )
    registry = StepRegistry.load(tmp_path)
    assert registry.step_ids == ("draft",)
    assert registry.source == str(tmp_path)


def test_a_registry_file_that_is_neither_mapping_nor_list_is_rejected(tmp_path):
    (tmp_path / "steps.json").write_text(json.dumps("just a string"), encoding="utf-8")
    with pytest.raises(RegistryError, match="must contain a mapping or a list"):
        StepRegistry.load(tmp_path)


def test_two_pipeline_sequences_are_rejected(tmp_path):
    """Which one runs would otherwise depend on filename sort order."""
    for name in ("a.json", "b.json"):
        (tmp_path / name).write_text(
            json.dumps(
                {
                    "sequence": [{"kind": "stage", "step_id": "draft"}],
                    "steps": [{"step_id": "draft"}],
                }
            ),
            encoding="utf-8",
        )
    with pytest.raises(RegistryError, match="more than one pipeline"):
        StepRegistry.load(tmp_path)


def test_a_pipeline_with_no_steps_is_rejected(tmp_path):
    (tmp_path / "pipeline.json").write_text(
        json.dumps({"sequence": [{"kind": "stage", "step_id": "draft"}]}), encoding="utf-8"
    )
    with pytest.raises(RegistryError, match="no steps found"):
        StepRegistry.load(tmp_path)


def test_a_registry_may_be_a_single_yaml_file(tmp_path):
    """`.json`, `.yaml`, and `.yml` are all accepted, and a file path loads as
    readily as a directory."""
    import yaml

    path = tmp_path / "registry.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "sequence": [{"kind": "stage", "step_id": "draft"}],
                "emit_stage": "draft",
                "steps": [{"step_id": "draft", "label": "Draft"}],
            }
        ),
        encoding="utf-8",
    )
    registry = StepRegistry.load(path)
    assert len(registry) == 1
    assert registry.pipeline.emit_stage == "draft"
    assert registry.steps[0].label == "Draft"


def test_the_pipeline_serialises_for_the_run_record(registry):
    """The run directory records the sequence that ran, checkpoints included,
    so a later reader can see where a run stopped rather than inferring it."""
    entries = registry.pipeline.to_list()
    assert [e["step_id"] for e in entries] == [s.step_id for s in registry.pipeline.steps]
    checkpoints = [e for e in entries if e["kind"] == "checkpoint"]
    assert [e["step_id"] for e in checkpoints] == list(LESSON_CHECKPOINTS)
    assert set(entries[0]) == {"kind", "step_id", "label", "stage_id", "skill_id"}
    assert (entries[0]["stage_id"], entries[0]["skill_id"]) == (1, "1")
    assert set(entries[-1]) >= {"kind", "step_id", "label"}  # emit: engine-native
    # a checkpoint that asks for a selection records the rule it applied
    gospel_selection = next(e for e in checkpoints if e["step_id"] == "gospel_principle_selection")
    assert gospel_selection["selects"] == [
        {"from": "gospel_bridge_options", "to": "gospel_bridge_selected", "min": 1, "max": 1},
        {"from": "break_proposals", "to": "breaks_selected", "min": 2, "max": 3},
    ]
    plain = next(e for e in checkpoints if e["step_id"] == "final_course_review")
    assert "selects" not in plain


# ==========================================================================
# Refusals: config is code, so every bad row fails at load rather than at run
#
# The registry is the one file that decides what runs, in what order, and who
# reviews it. A row it accepts is a row the engine trusts for the rest of the
# run, so every branch below is a door that has to stay shut. These tests are
# the door handles -- one per refusal the loader can raise.
# ==========================================================================


# ---- the numbers are the key ---------------------------------------------


@pytest.mark.parametrize("value", [True, "1", -1, 1.0], ids=repr)
def test_an_agent_id_that_is_not_a_whole_number_is_refused(value):
    """`stage_id` is the first half of the key. A string "1" and the number 1
    would build the same step id but sort and compare differently, and a
    negative agent is not a thing the Agent 0-5 model has."""
    with pytest.raises(RegistryError, match="must be a whole number"):
        StepDefinition.from_dict({"stage_id": value, "skill_id": "1"})


@pytest.mark.parametrize("value", [1.2, True], ids=repr)
def test_a_skill_id_written_as_a_number_is_refused(value):
    """Skill 1.10 is not skill 1.1. Written as a bare decimal the trailing
    zero is gone before the loader ever sees it, so the only safe spelling is
    a string -- and the message says so."""
    with pytest.raises(RegistryError, match="loses trailing zeros"):
        StepDefinition.from_dict({"stage_id": 1, "skill_id": value})


@pytest.mark.parametrize(
    ("key", "value"),
    [("label", 7), ("label", "   "), ("model", ""), ("review_node", 3)],
    ids=repr,
)
def test_an_optional_field_is_either_absent_or_real_text(key, value):
    """A blank label or an empty model name is not "unset" -- it is a field
    somebody meant to fill in. Absent says that honestly; blank does not."""
    with pytest.raises(RegistryError, match="must be a non-empty string"):
        StepDefinition.from_dict({"step_id": "emit", key: value})


@pytest.mark.parametrize("value", ["yes", 1, None], ids=repr)
def test_quality_check_must_be_written_as_true_or_false(value):
    """Whether a judge reads the output before a person does is a yes/no fact
    about the agent. A truthy string would read as "yes" here and as "no" in
    the next place that checks it."""
    if value is None:  # absent is the legitimate spelling of "no"
        assert StepDefinition.from_dict({"stage_id": 1, "skill_id": "1"}).quality_check is False
        return
    with pytest.raises(RegistryError, match="must be true or false"):
        StepDefinition.from_dict({"stage_id": 1, "skill_id": "1", "quality_check": value})


def test_an_engine_native_step_may_not_name_a_review_node():
    """`emit` is the engine writing a file, not an agent producing work. A
    human node after it would be a person reviewing the engine's own bookkeeping."""
    with pytest.raises(RegistryError, match="engine-native"):
        StepDefinition.from_dict({"step_id": "emit", "review_node": "final_review"})


# ---- malformed pipeline entries ------------------------------------------


def test_a_pipeline_entry_that_is_not_a_mapping_is_rejected():
    with pytest.raises(RegistryError, match="each pipeline entry must be a mapping"):
        Pipeline.from_list([["kind", "stage"]])


def test_unknown_pipeline_entry_keys_are_rejected():
    """The same rule the step rows follow: a key the loader ignores is a
    setting somebody believes is in force."""
    with pytest.raises(RegistryError, match=r"unknown pipeline entry keys: \['colour'\]"):
        Pipeline.from_list([{"kind": "stage", "step_id": "emit", "colour": "blue"}])


def test_a_checkpoint_may_not_carry_an_agents_numbers():
    """The standing rule in code: an ID node is a human review, never a model
    call. Numbers on a checkpoint are how that would quietly stop being true."""
    with pytest.raises(RegistryError, match="a checkpoint is a human node, never a model call"):
        Pipeline.from_list([{"kind": "checkpoint", "step_id": "script_review", "stage_id": 1}])


@pytest.mark.parametrize(
    ("kind", "step_id", "field"),
    [("quality_check", "quality_check_1", "skill_id"), ("external", "filming", "stage_id")],
)
def test_a_gate_or_an_external_step_may_not_carry_an_agents_numbers(kind, step_id, field):
    """Neither is an agent. A judge reads work and answers; a studio films it."""
    value = "1" if field == "skill_id" else 1
    with pytest.raises(RegistryError, match="is not a stage"):
        Pipeline.from_list([{"kind": kind, "step_id": step_id, field: value}])


def test_a_non_stage_entry_needs_a_step_id():
    """A stage gets its id from its numbers. Nothing else has numbers, so an
    entry with neither is an entry no run record can name."""
    with pytest.raises(RegistryError, match="missing `step_id`"):
        Pipeline.from_list([{"kind": "checkpoint"}])


def test_only_a_checkpoint_may_ask_a_human_to_choose():
    """`selects` is the shape of a person picking from a bank. On a stage it
    would mean the model chose, with no reviewer between the bank and the pick."""
    with pytest.raises(RegistryError, match="only a checkpoint may ask a human to choose"):
        Pipeline.from_list(
            [{"kind": "stage", "step_id": "emit", "selects": [{"from": "bank", "to": "picked"}]}]
        )


def test_a_checkpoint_may_not_write_the_same_selected_block_twice():
    """Two rules writing one target means the second silently wins, and which
    bank the downstream stage actually read would depend on file order."""
    with pytest.raises(RegistryError, match="writes the same selected block twice"):
        Pipeline.from_list(
            [
                {
                    "kind": "checkpoint",
                    "step_id": "script_review",
                    "selects": [
                        {"from": "break_proposals", "to": "picked"},
                        {"from": "gospel_bridge_options", "to": "picked"},
                    ],
                }
            ]
        )


# ---- whose work is under review ------------------------------------------
#
# One rule with two homes until now: the engine had its own copy and the
# review surface had another, because they sit on the same import-linter layer
# line and may not import each other. Asked here, once.


def _reviewing_pipeline():
    """A gate that judges a stage two steps back, so position is not the answer."""
    return Pipeline.from_list(
        [
            {"kind": "stage", "stage_id": 2, "skill_id": "2"},
            {"kind": "external", "step_id": "filming", "delivers": ["raw_footage"]},
            {"kind": "checkpoint", "step_id": "pm_film_sign_off"},
            {"kind": "stage", "stage_id": 4, "skill_id": "4"},
            {"kind": "quality_check", "step_id": "quality_check_1"},
            {"kind": "quality_check", "step_id": "quality_check_all"},
        ]
    )


def _reviewing_registry():
    return StepRegistry(
        steps=[],
        pipeline=_reviewing_pipeline(),
        quality_checks={
            "quality_check_1": QualityCheckDefinition(
                id="quality_check_1",
                label="EVAL GATE 1",
                judges_step_id="stage-2-skill-2",
                blocks=("production_handoff",),
                retry_cap=2,
                criteria=(),
                scope="step",
            ),
            "quality_check_all": QualityCheckDefinition(
                id="quality_check_all",
                label="EVAL GATE ALL",
                judges_step_id="",
                blocks=("lms_lesson_page",),
                retry_cap=0,
                criteria=(),
                scope="lesson",
            ),
        },
    )


def test_the_stage_before_a_human_node_is_the_one_it_reviews():
    """A checkpoint reviews the nearest stage, not the nearest entry: the
    external step between them handed work back, it did not author any."""
    assert _reviewing_pipeline().stage_before("pm_film_sign_off") == "stage-2-skill-2"


def test_a_node_with_no_stage_before_it_reviews_nothing():
    pipeline = Pipeline.from_list(
        [
            {"kind": "checkpoint", "step_id": "course_map_review"},
            {"kind": "stage", "step_id": "emit"},
        ]
    )
    assert pipeline.stage_before("course_map_review") is None


def test_the_stage_before_a_step_no_pipeline_runs_is_refused():
    """Not None: "nothing before it" and "not in this run" are different
    answers, and only one of them is a caller's mistake."""
    with pytest.raises(RegistryError, match="not part of the pipeline sequence"):
        _reviewing_pipeline().stage_before("celebrations")


def test_an_ordinary_checkpoint_reviews_the_stage_before_it():
    registry = _reviewing_registry()
    entry = registry.pipeline.entry("pm_film_sign_off")
    assert registry.reviewed_step(registry.pipeline, entry) == "stage-2-skill-2"


def test_an_quality_check_reviews_what_its_judge_read_not_what_sits_before_it():
    """Agent 4 ran between the judged stage and the gate. Position says
    Agent 4; the gate says Agent 2, and the gate is right."""
    registry = _reviewing_registry()
    entry = registry.pipeline.entry("quality_check_1")
    assert registry.pipeline.stage_before("quality_check_1") == "stage-4-skill-4"
    assert registry.reviewed_step(registry.pipeline, entry) == "stage-2-skill-2"


def test_a_whole_scope_gate_reviews_nobody_in_particular():
    """None, never "". It judges the finished lesson, so there is no step to
    name, and an empty string reads downstream as a step id that is blank."""
    registry = _reviewing_registry()
    entry = registry.pipeline.entry("quality_check_all")
    assert registry.reviewed_step(registry.pipeline, entry) is None


def test_a_gate_the_registry_never_loaded_reviews_nobody():
    registry = StepRegistry(steps=[], pipeline=_reviewing_pipeline())
    entry = registry.pipeline.entry("quality_check_1")
    assert registry.reviewed_step(registry.pipeline, entry) is None


def test_the_last_step_in_a_pipeline_has_no_checkpoint_after_it():
    """`checkpoint_after` answers "who reviews this", and at the end of the
    sequence the honest answer is nobody. It says so rather than raising,
    because `emit` legitimately has no reviewer behind it."""
    pipeline = Pipeline.from_list([{"kind": "stage", "step_id": "emit"}])
    assert pipeline.checkpoint_after("emit") is None


# ---- whole-registry agreement --------------------------------------------


def _mini_registry(steps, sequence):
    """A two-step registry: enough to run `validate` and nothing more.

    Built by hand rather than by mutating the real one, so each test below
    names the single disagreement it is about.
    """
    return StepRegistry(
        steps=[StepDefinition.from_dict(s) for s in steps],
        pipeline=Pipeline.from_list(sequence),
    )


LESSON_SHAPED = [
    {"kind": "stage", "stage_id": 1, "skill_id": "1"},
    {"kind": "checkpoint", "step_id": "script_review"},
    {"kind": "stage", "step_id": "emit"},
]


def test_every_agent_row_names_the_human_node_after_it():
    """CLAUDE.md's non-negotiable: an agent's output always reaches a person
    before the next agent reads it. A row with no `review_node` is a step
    whose output nobody was asked to look at."""
    registry = _mini_registry(
        [{"stage_id": 1, "skill_id": "1"}, {"step_id": "emit"}], LESSON_SHAPED
    )
    with pytest.raises(RegistryError, match="names no `review_node`"):
        registry.validate()


def test_a_review_node_must_be_the_checkpoint_the_pipeline_actually_runs():
    """Naming a node the pipeline runs somewhere else would send the packet to
    a reviewer who is not looking at this step's work."""
    registry = _mini_registry(
        [{"stage_id": 1, "skill_id": "1", "review_node": "final_review"}, {"step_id": "emit"}],
        LESSON_SHAPED,
    )
    with pytest.raises(RegistryError, match="runs 'script_review' there"):
        registry.validate()


def test_a_review_node_is_refused_when_the_pipeline_runs_no_checkpoint_there():
    """The failure the rule exists to catch: one agent's output read straight
    into the next agent, with the review node still named in the row."""
    registry = _mini_registry(
        [{"stage_id": 1, "skill_id": "1", "review_node": "script_review"}, {"step_id": "emit"}],
        [{"kind": "stage", "stage_id": 1, "skill_id": "1"}, {"kind": "stage", "step_id": "emit"}],
    )
    with pytest.raises(RegistryError, match="runs no checkpoint right after it"):
        registry.validate()


def test_a_row_no_pipeline_runs_still_has_to_name_a_real_checkpoint():
    """A row parked out of the sequence is checked against every checkpoint any
    pipeline declares, so a typo cannot hide until the row is switched on."""
    registry = _mini_registry(
        [
            {"stage_id": 1, "skill_id": "1", "review_node": "script_review"},
            {"stage_id": 2, "skill_id": "2", "review_node": "pm_film_sign_offf"},
            {"step_id": "emit"},
        ],
        LESSON_SHAPED,
    )
    with pytest.raises(RegistryError, match="which no pipeline declares"):
        registry.validate()


def test_an_agents_rows_must_agree_on_whether_a_gate_judges_it():
    """The eval gate judges the agent, not the phase. Rows disagreeing would
    mean a Phase 2 lesson is judged and a Phase 1 lesson of the same agent is
    not, which is a policy nobody decided."""
    registry = _mini_registry(
        [
            {"stage_id": 1, "skill_id": "1", "review_node": "script_review", "quality_check": True},
            {
                "stage_id": 1,
                "skill_id": "1",
                "phase": "2",
                "review_node": "script_review",
                "quality_check": False,
            },
            {"step_id": "emit"},
        ],
        LESSON_SHAPED,
    )
    with pytest.raises(RegistryError, match="disagree on `quality_check`"):
        registry.validate()


@pytest.mark.parametrize("value", ["one", "1.x", "1.", ""], ids=repr)
def test_a_skill_id_that_is_not_a_dotted_number_is_refused(value):
    """Skill ids are numbers with an optional decimal part. A word here would
    build a step id nothing resolves, and the run would report a missing step
    rather than a malformed row."""
    with pytest.raises(RegistryError, match="must be a dotted number"):
        StepDefinition.from_dict({"stage_id": 1, "skill_id": value})


def test_only_a_checkpoint_may_name_reviewers():
    """`reviewers` is who sits at a human node. On a stage it would name people
    for a step no person is asked to look at."""
    with pytest.raises(RegistryError, match="only a checkpoint has a person at it"):
        Pipeline.from_list([{"kind": "stage", "step_id": "emit", "reviewers": ["id"]}])


def test_only_an_external_step_may_declare_what_it_hands_back():
    """`delivers` is the contract for work the engine did not produce -- the
    video links coming home from filming. Anywhere else it would be a door
    content enters the run through that no gate is watching."""
    with pytest.raises(RegistryError, match="only an external"):
        Pipeline.from_list(
            [{"kind": "checkpoint", "step_id": "pm_film_sign_off", "delivers": ["video_links"]}]
        )


def test_retired_eval_gate_step_key_is_refused():
    """Clean breaking cutover: a registry row using the retired `eval_gate` key
    fails fast and names `quality_check` as the replacement."""
    with pytest.raises(RegistryError, match="quality_check"):
        StepDefinition.from_dict(
            {"stage_id": 0, "skill_id": "0", "review_node": "course_map_review", "eval_gate": True}
        )


def test_retired_eval_gate_pipeline_kind_is_refused():
    """Clean breaking cutover: a pipeline entry with `kind: "eval_gate"` fails fast."""
    with pytest.raises(RegistryError, match="eval_gate"):
        Pipeline.from_list([{"kind": "eval_gate", "step_id": "quality_check_0"}])
