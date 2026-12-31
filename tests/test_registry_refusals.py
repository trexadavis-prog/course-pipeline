"""Registry refusals for the Step 0-5 pipeline vocabulary.

Config is code. A malformed selection rule, a parked pipeline that also
declares a sequence, or a defect category routed to a stage nothing runs must
fail at load -- in review -- rather than at the moment a reviewer's choice is
being applied. Every test here is one such refusal, phrased so the message
names the offending entry.
"""

from __future__ import annotations

import json

import pytest

from lesson_engine.errors import RegistryError
from lesson_engine.registry import (
    Pipeline,
    PipelineStep,
    SelectionRule,
    StepDefinition,
    StepRegistry,
)


def _write(tmp_path, name, data):
    (tmp_path / name).write_text(json.dumps(data), encoding="utf-8")


def _steps(*slugs):
    return [{"step_id": slug} for slug in slugs]


# --------------------------------------------------------------------------
# Selection rules: what a checkpoint may ask a human to choose
# --------------------------------------------------------------------------


def test_a_selection_rule_must_be_a_mapping():
    with pytest.raises(RegistryError, match="must be a mapping"):
        SelectionRule.from_dict(["gospel_bridge_options"])  # type: ignore[arg-type]


def test_a_selection_rule_rejects_unknown_keys():
    with pytest.raises(RegistryError, match="unknown `selects` keys: \\['pick'\\]"):
        SelectionRule.from_dict({"from": "a", "to": "b", "pick": 1})


@pytest.mark.parametrize("data", [{"from": "a"}, {"to": "b"}, {"from": "", "to": "b"}])
def test_a_selection_rule_needs_both_ends(data):
    with pytest.raises(RegistryError, match="needs both `from` and `to`"):
        SelectionRule.from_dict(data)


def test_a_selection_may_not_overwrite_its_own_bank():
    """The full bank and the kept subset must never share a name: the
    rejected-content-leak gate reads the bank, downstream stages read the
    selection, and one name for both would make the leak undetectable."""
    with pytest.raises(RegistryError, match="writes back onto its own source"):
        SelectionRule.from_dict({"from": "gospel_bridge_options", "to": "gospel_bridge_options"})


@pytest.mark.parametrize("bounds", [{"min": -1}, {"min": 3, "max": 2}])
def test_a_selection_rule_with_an_impossible_range_is_refused(bounds):
    with pytest.raises(RegistryError, match="impossible range"):
        SelectionRule.from_dict({"from": "a", "to": "b", **bounds})


def test_only_a_checkpoint_may_select():
    with pytest.raises(RegistryError, match="only a checkpoint may ask a human to choose"):
        PipelineStep.from_dict(
            {"kind": "stage", "step_id": "stage-2-skill-2", "selects": [{"from": "a", "to": "b"}]}
        )


def test_a_checkpoint_may_not_write_the_same_selected_block_twice():
    with pytest.raises(RegistryError, match="writes the same selected block twice"):
        PipelineStep.from_dict(
            {
                "kind": "checkpoint",
                "step_id": "script_review",
                "selects": [{"from": "a", "to": "chosen"}, {"from": "b", "to": "chosen"}],
            }
        )


# --------------------------------------------------------------------------
# Named pipelines: runnable, parked, and the default between them
# --------------------------------------------------------------------------


def _lesson(*slugs):
    return {"sequence": [{"kind": "stage", "step_id": s} for s in slugs]}


def test_pipelines_must_be_a_non_empty_mapping(tmp_path):
    _write(tmp_path, "r.json", {"pipelines": [], "steps": _steps("a")})
    with pytest.raises(RegistryError, match="`pipelines` must be a non-empty mapping"):
        StepRegistry.load(tmp_path)


def test_a_pipeline_body_must_be_a_mapping(tmp_path):
    _write(tmp_path, "r.json", {"pipelines": {"lesson": 3}, "steps": _steps("a")})
    with pytest.raises(RegistryError, match="pipeline 'lesson' must be a mapping"):
        StepRegistry.load(tmp_path)


def test_underscore_keys_are_comments_for_the_reader(tmp_path):
    _write(
        tmp_path,
        "r.json",
        {
            "pipelines": {"_comment": "why the unit track is parked", "lesson": _lesson("a")},
            "steps": _steps("a"),
        },
    )
    registry = StepRegistry.load(tmp_path)
    assert set(registry.pipelines) == {"lesson"}


def test_a_parked_pipeline_may_not_also_declare_a_sequence(tmp_path):
    _write(
        tmp_path,
        "r.json",
        {
            "pipelines": {
                "lesson": _lesson("a"),
                "unit": {"parked": "no Step 0-5 owner yet", **_lesson("a")},
            },
            "steps": _steps("a"),
        },
    )
    with pytest.raises(RegistryError, match=r"is parked .* but also declares a sequence"):
        StepRegistry.load(tmp_path)


def test_a_pipeline_must_be_either_runnable_or_parked(tmp_path):
    _write(
        tmp_path,
        "r.json",
        {"pipelines": {"lesson": _lesson("a"), "unit": {}}, "steps": _steps("a")},
    )
    with pytest.raises(RegistryError, match="declares neither `sequence` nor `parked`"):
        StepRegistry.load(tmp_path)


def test_a_registry_where_everything_is_parked_cannot_run(tmp_path):
    _write(
        tmp_path,
        "r.json",
        {"pipelines": {"unit": {"parked": "later"}}, "steps": _steps("a")},
    )
    with pytest.raises(RegistryError, match="every pipeline is parked"):
        StepRegistry.load(tmp_path)


def test_the_default_must_name_a_runnable_pipeline(tmp_path):
    _write(
        tmp_path,
        "r.json",
        {
            "default": "unit",
            "pipelines": {"lesson": _lesson("a"), "unit": {"parked": "later"}},
            "steps": _steps("a"),
        },
    )
    with pytest.raises(RegistryError, match="default pipeline 'unit' is not one of the runnable"):
        StepRegistry.load(tmp_path)


def test_a_file_may_not_declare_both_a_bare_sequence_and_named_pipelines(tmp_path):
    _write(
        tmp_path,
        "r.json",
        {**_lesson("a"), "pipelines": {"lesson": _lesson("a")}, "steps": _steps("a")},
    )
    with pytest.raises(RegistryError, match="both a bare `sequence` and named `pipelines`"):
        StepRegistry.load(tmp_path)


def test_the_constructor_refuses_a_default_that_is_not_the_pipeline_it_was_built_with():
    step = StepDefinition.from_dict({"step_id": "a"})
    built_with = Pipeline.from_list([{"kind": "stage", "step_id": "a"}])
    other = Pipeline.from_list([{"kind": "stage", "step_id": "a"}])
    with pytest.raises(RegistryError, match="is not the pipeline the registry was built with"):
        StepRegistry(steps=[step], pipeline=built_with, pipelines={"lesson": other})


# --------------------------------------------------------------------------
# Defect owners: where a reviewer's send-back lands
# --------------------------------------------------------------------------


def test_defect_owners_must_be_a_mapping(tmp_path):
    _write(
        tmp_path,
        "r.json",
        {"pipelines": {"lesson": _lesson("a")}, "defect_owners": ["a"], "steps": _steps("a")},
    )
    with pytest.raises(RegistryError, match="`defect_owners` must be a mapping"):
        StepRegistry.load(tmp_path)


def test_a_defect_may_not_be_routed_to_a_stage_nothing_runs(tmp_path):
    """A reviewer who files a `script` defect expects it to land on the stage
    that writes scripts. Routing it to a slug no pipeline runs would accept the
    send-back and then have nowhere to go."""
    _write(
        tmp_path,
        "r.json",
        {
            "pipelines": {"lesson": _lesson("a")},
            "defect_owners": {"_comment": "ignored", "script": "ghost"},
            "steps": _steps("a"),
        },
    )
    with pytest.raises(RegistryError, match="routes 'script' to 'ghost', which no pipeline runs"):
        StepRegistry.load(tmp_path)
