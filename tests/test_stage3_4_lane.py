"""The Agent 3 and Agent 4 lane: Apply It, the quiz bank, and Eval Gate 2.

Build-order row 6 of the Visual Spec: *"Agent 3 (Skills 3.1 and 3.2), Agent 4's
quiz bank, the quiz selection, and Eval Gate 2."*

The lane runs:

    stage-3-skill-3.1 -> [TEACHER ACTIVITY SELECTION] -> stage-3-skill-3.2
      -> [STUDENT ADAPTATION REVIEW] -> stage-4-skill-4
      -> [ASSESSMENT SELECTION] -> <Eval Gate 2>

Three things are pinned here, and they are different kinds of thing.

* The **gate configs** -- that every rule quotes its skill page accurately. The
  loader refuses an unsourced rule but cannot tell a real quote from an
  invented one, so this file checks each one against the page it cites.
* The **deterministic gates** -- counts, field order, forbidden text, and the
  import format. Each negative fixture starts from output that passes
  everything and breaks exactly one rule, because a fixture built to fail one
  gate usually fails four and then proves nothing about the gate it names.
* **Eval Gate 2** -- that it is defined, wired after the selection node, and
  judges the ID's selection rather than the bank. What a judge would *say*
  about a selection is not tested anywhere: no test here calls a model.

Eval Gate 2's criterion quotes are checked by the parametrized test in
``test_agent2_lane.py``, which walks every gate's criteria, not just Eval Gate
1's.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml
from conftest import REGISTRY_PATH
from gate_helpers import codes, context, messages
from review_helpers import Reviewer

from lesson_engine.approvals import APPROVE, ApprovalDecision
from lesson_engine.config import load_config
from lesson_engine.engine import Engine
from lesson_engine.gates import SUITE_FACTORIES
from lesson_engine.gates.apply_it import (
    CLEANUP_GATE_ID,
    ApplyItCleanupGate,
    ApplyItOptionBankGate,
)
from lesson_engine.gates.apply_it import (
    GATE_ID as OPTION_BANK_GATE_ID,
)
from lesson_engine.gates.lesson_quiz import (
    FORMAT_GATE_ID,
    LessonQuizDistributionGate,
    LessonQuizFormatGate,
)
from lesson_engine.gates.lesson_quiz import (
    GATE_ID as DISTRIBUTION_GATE_ID,
)
from lesson_engine.generators import FakeGenerator, GenerationRequest, HarnessTools
from lesson_engine.registry import RegistryError, StepRegistry
from lesson_engine.runstore import STATUS_COMPLETE, STATUS_FAILED, RunStore
from lesson_engine.sentinels import (
    SentinelBlock,
    SentinelSpec,
    parse_sentinel_blocks,
    render_sentinel_blocks,
)

REPO_ROOT = Path(__file__).resolve().parents[1]

SKILL_3_1 = "stage-3-skill-3.1"
SKILL_3_2 = "stage-3-skill-3.2"
SKILL_4 = "stage-4-skill-4"
TEACHER_SELECTION = "apply_it_selection"
STUDENT_REVIEW = "apply_it_cleanup_review"
ASSESSMENT_SELECTION = "assessment_selection"
GATE = "quality_check_2"

BANK_BLOCK = "apply_it_option_bank"
TEACHER_BLOCK = "research_modules_final"
STUDENT_BLOCK = "materials_module"
QUIZ_BLOCK = "lesson_quiz_bank"
SELECTED_QUIZ_BLOCK = "lesson_quiz_selected"

DEFAULT_BREAKS = ("BREAK-1", "BREAK-2")


# =========================================================================
# Fixtures: whatever FakeGenerator writes for the step, then one thing broken
# =========================================================================
def _selection(name: str, ids: Sequence[str]) -> SentinelBlock:
    payload = json.dumps({"version": 1, "options": [{"id": i} for i in ids]})
    return SentinelBlock(name, "json", payload)


def _fake(step_id: str, name: str, block_type: str, *, phase: str, inputs=None) -> str:
    """What ``FakeGenerator`` writes for one sentinel of one step.

    The fixtures are the fake's real output rather than hand-typed markdown,
    so a gate and the mocked pipeline are held to the same artifact. If the
    fake drifts out of conformance, these tests are where it shows.
    """
    result = FakeGenerator().run(
        GenerationRequest(
            step_id=step_id,
            instructions="write the block",
            expected_sentinels=(SentinelSpec(name=name, type=block_type),),
            context={"lesson_id": "u01-l03", "unit": "unit-1", "phase": phase},
            inputs=dict(inputs or {}),
        ),
        HarnessTools(),
    )
    return parse_sentinel_blocks(result.text)[name].payload


def _stage3_inputs(phase: str = "2", breaks: Sequence[str] = DEFAULT_BREAKS) -> dict[str, SentinelBlock]:
    script = _fake("stage-1-skill-1", "learn_it_script", "script", phase=phase)
    faith = _fake("stage-1-skill-1.2", "faith_hooks", "lesson", phase=phase)
    rr_script = _fake("stage-1-skill-1.2", "reason_relate_teacher_script", "script", phase=phase)
    sel_breaks = _selection("breaks_selected", breaks)
    s2_in = {
        "learn_it_script": SentinelBlock("learn_it_script", "script", script),
        "breaks_selected": sel_breaks,
        "reason_relate_teacher_script": SentinelBlock("reason_relate_teacher_script", "script", rr_script),
    }
    scripts_page = _fake("stage-2-skill-2", "scripts_page", "script", phase=phase, inputs=s2_in)
    props_page = _fake("stage-2-skill-2", "props_page", "text", phase=phase, inputs=s2_in)
    return {
        "learn_it_script": SentinelBlock("learn_it_script", "script", script),
        "breaks_selected": sel_breaks,
        "faith_hooks": SentinelBlock("faith_hooks", "lesson", faith),
        "scripts_page": SentinelBlock("scripts_page", "script", scripts_page),
        "props_page": SentinelBlock("props_page", "text", props_page),
    }


def bank_payload(phase: str = "1", breaks: Sequence[str] = DEFAULT_BREAKS) -> dict[str, Any]:
    inputs = _stage3_inputs(phase=phase, breaks=breaks)
    return json.loads(_fake(SKILL_3_1, BANK_BLOCK, "json", phase=phase, inputs=inputs))


def quiz_payload(phase: str) -> dict[str, Any]:
    return json.loads(_fake(SKILL_4, QUIZ_BLOCK, "json", phase=phase))


def modules(student: bool, phase: str = "1") -> str:
    name = STUDENT_BLOCK if student else TEACHER_BLOCK
    inputs = _stage3_inputs(phase=phase)
    return _fake(SKILL_3_2, name, "lesson", phase=phase, inputs=inputs)


def bank_verdict(
    payload: Mapping[str, Any],
    *,
    phase: str = "1",
    breaks: Sequence[str] = DEFAULT_BREAKS,
    script: str = "",
):
    raw = json.dumps(payload, indent=2)
    prior = _stage3_inputs(phase=phase, breaks=breaks)
    if script:
        prior["learn_it_script"] = SentinelBlock("learn_it_script", "lesson", script)
    ctx = context(
        {BANK_BLOCK: SentinelBlock(BANK_BLOCK, "json", raw)},
        phase=phase,
        step_id=SKILL_3_1,
        raw_output=raw,
        prior=prior,
    )
    return ApplyItOptionBankGate().evaluate(ctx)


def cleanup_verdict(teacher: str, student: str, *, phase: str = "1"):
    ctx = context(
        {
            TEACHER_BLOCK: SentinelBlock(TEACHER_BLOCK, "lesson", teacher),
            STUDENT_BLOCK: SentinelBlock(STUDENT_BLOCK, "lesson", student),
        },
        phase=phase,
        step_id=SKILL_3_2,
        raw_output=f"{teacher}\n{student}",
        prior=_stage3_inputs(phase=phase),
    )
    return ApplyItCleanupGate().evaluate(ctx)


def quiz_context(payload: Mapping[str, Any], phase: str, *, page: str = ""):
    raw = json.dumps(payload, indent=2)
    return context(
        {QUIZ_BLOCK: SentinelBlock(QUIZ_BLOCK, "json", raw)},
        phase=phase,
        step_id=SKILL_4,
        raw_output=page or raw,
    )


def distribution_verdict(payload: Mapping[str, Any], phase: str = "2"):
    return LessonQuizDistributionGate().evaluate(quiz_context(payload, phase))


def format_verdict(payload: Mapping[str, Any], phase: str = "2", *, page: str = ""):
    return LessonQuizFormatGate().evaluate(quiz_context(payload, phase, page=page))


def option(payload: Mapping[str, Any], category: str, module: str = "Apply It") -> dict[str, Any]:
    """The first option of one category in one module, so a fixture can break it."""
    return next(
        o for o in payload["options"] if o["category"] == category and o["module"] == module
    )


def first_of(payload: Mapping[str, Any], kind: str) -> dict[str, Any]:
    """The first item of one question type, so a fixture can break just it."""
    return next(item for item in payload["options"] if item["type"] == kind)


# =========================================================================
# The gate configs quote their pages accurately
# =========================================================================
def _normalised(text: str) -> str:
    return " ".join(text.replace("*", "").replace("`", "").split())


def _quotes(node: Any, path: str = "") -> list[tuple[str, str, str]]:
    """Every ``quote`` in a config, with the file it cites and where it sits."""
    found: list[tuple[str, str, str]] = []
    if isinstance(node, Mapping):
        if "quote" in node and "file" in node:
            found.append((path, str(node["file"]), str(node["quote"])))
        for key, value in node.items():
            if key != "quote":
                found.extend(_quotes(value, f"{path}.{key}" if path else str(key)))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            found.extend(_quotes(value, f"{path}[{index}]"))
    return found


def _config_quotes() -> list[tuple[str, str, str, str]]:
    rows: list[tuple[str, str, str, str]] = []
    for name in ("apply_it", "lesson_quiz", "reason_relate"):
        data = yaml.safe_load((REGISTRY_PATH / "gate_config" / f"{name}.yaml").read_text())
        rows.extend((name, where, file, quote) for where, file, quote in _quotes(data))
    return rows


@pytest.mark.parametrize(
    ("config", "where", "file", "quote"),
    _config_quotes(),
    ids=[f"{c}:{w}" for c, w, _, _ in _config_quotes()],
)
def test_every_gate_rule_quotes_its_page_accurately(config, where, file, quote):
    """A rule is only as trustworthy as the sentence it came from.

    ``load_gate_config`` refuses a section with no source, but it cannot tell
    an accurate quote from an invented one -- so a gate could otherwise hold an
    agent to a rule its skill page never states. Every quote in both Agent 3/4
    configs is checked, the distribution table rows included.
    """
    page = _normalised((REPO_ROOT / file).read_text(encoding="utf-8"))
    position = 0
    for fragment in (f.strip() for f in quote.split("...")):
        if not fragment:
            continue
        found = page.find(_normalised(fragment), position)
        assert found >= 0, (config, where, fragment)
        position = found + len(_normalised(fragment))


def test_both_configs_are_registered_so_the_loader_can_find_them():
    from lesson_engine.gates.configs import load_gate_config

    config = load_gate_config()
    assert config.section("apply_it", "module_counts")["totals_by_phase"]["2"] == 19
    assert config.section("lesson_quiz", "distribution")["totals"]["counts"]["3"] == 16


# =========================================================================
# Skill 3.1: the Apply It option bank (Dec 17 2027-28 template)
# =========================================================================
def test_the_fake_bank_passes_every_rule_in_every_phase():
    """The positive fixture, and the baseline every negative starts from."""
    for phase in ("1", "2", "3"):
        verdict = bank_verdict(bank_payload(phase), phase=phase)
        assert verdict.passed, (phase, codes(verdict))


def test_a_three_break_lesson_merges_to_three_segments_and_passes():
    """Dec 17 Stage 3.1 merges 4 segments from 3 breaks into 3 Learn It modules (23 options in P1, 19 in P2/3)."""
    breaks = ("BREAK-1", "BREAK-2", "BREAK-3")
    payload = bank_payload("1", breaks)
    assert len(payload["options"]) == 23
    assert bank_verdict(payload, phase="1", breaks=breaks).passed
    p2 = bank_payload("2", breaks)
    assert len(p2["options"]) == 19
    assert bank_verdict(p2, phase="2", breaks=breaks).passed


def test_a_module_short_of_an_option_is_named_with_its_category():
    payload = bank_payload("2")
    dropped = next(o for o in payload["options"] if o["module"] == "Apply It" and o["category"].startswith("EXPLORE"))
    payload["options"].remove(dropped)

    verdict = bank_verdict(payload, phase="2")
    assert "option_count" in codes(verdict)
    assert any("Apply It" in m for m in messages(verdict, "option_count")), messages(
        verdict, "option_count"
    )


def test_a_bank_missing_check_it_or_review_it_is_refused():
    payload = bank_payload("2")
    payload["options"] = [o for o in payload["options"] if o["module"] != "Review It"]
    verdict = bank_verdict(payload, phase="2")
    assert "bank_total" in codes(verdict)
    assert "option_count" in codes(verdict)


def test_notebook_and_look_for_are_refused_in_check_it():
    payload = bank_payload("2")
    later = next(o for o in payload["options"] if o["category"] == "NOTEBOOK")
    payload["options"].append({**later, "id": "CI-NB-9", "module": "Check It"})

    verdict = bank_verdict(payload, phase="2")
    assert "option_count" in codes(verdict)


def test_the_fixed_category_order_is_enforced():
    payload = bank_payload("2")
    options = payload["options"]
    first_module = [o for o in options if o["module"] == "Check It"]
    payload["options"] = [first_module[-1], *first_module[:-1]] + [
        o for o in options if o["module"] != "Check It"
    ]

    assert "category_order" in codes(bank_verdict(payload, phase="2"))


def test_a_recommendation_marker_outside_recommended_block_is_refused():
    payload = bank_payload("2")
    payload["options"][0]["body"] += "\nRecommended: Yes"

    assert "recommendation_marker" in codes(bank_verdict(payload, phase="2"))


def test_a_real_asset_in_an_explore_option_is_refused():
    payload = bank_payload("2")
    explore = next(o for o in payload["options"] if o["category"] == "EXPLORE")
    explore["body"] += "\n**Link:** https://www.history.com/topics/volcanoes"

    assert "explore_banned_domain" in codes(bank_verdict(payload, phase="2"))


def test_a_school_context_is_refused_because_the_learner_may_be_at_home():
    payload = bank_payload("2")
    payload["options"][0]["body"] += "\nLine them up in the hallway by the lockers."

    assert "school_building_context" in codes(bank_verdict(payload, phase="2"))


def test_a_forbidden_field_is_refused():
    payload = bank_payload("2")
    payload["options"][0]["body"] += "\nEstimated Time: 6 minutes"

    assert "forbidden_field" in codes(bank_verdict(payload, phase="2"))


def test_phase_one_may_not_use_a_later_phases_activity_label():
    payload = bank_payload("1")
    activity = next(o for o in payload["options"] if o["category"] == "ACTIVITY")
    activity["body"] = activity["body"].replace("Movement", "Competition")

    assert "activity_label_phase" in codes(bank_verdict(payload, phase="1"))


def test_the_two_activity_options_may_not_share_a_label():
    payload = bank_payload("2")
    activities = [o for o in payload["options"] if o["category"] == "ACTIVITY" and o["module"] == "Apply It"]
    activities[1]["body"] = activities[1]["body"].replace("(Build)", "(Experiment)")

    assert "activity_label_repeated" in codes(bank_verdict(payload, phase="2"))


def test_a_prep_list_inside_an_option_body_is_refused():
    payload = bank_payload("2")
    payload["options"][0]["body"] += "\n## Materials List\n- one jar"

    assert "prep_not_agent_3" in codes(bank_verdict(payload, phase="2"))


def test_phase_two_extra_review_it_activities_are_refused():
    payload = bank_payload("2")
    p1 = bank_payload("1")
    extra = next(o for o in p1["options"] if o["module"] == "Review It")
    payload["options"].append({**extra, "id": "RI-EXTRA-9"})

    assert "option_count" in codes(bank_verdict(payload, phase="2"))


# =========================================================================
# Skill 3.2: cleanup + Materials toggle
# =========================================================================
def test_the_fake_modules_are_already_cleaned():
    verdict = cleanup_verdict(modules(student=False, phase="2"), modules(student=True, phase="2"), phase="2")
    assert verdict.passed, codes(verdict)


def test_a_surviving_option_letter_fails_the_cleanup():
    teacher = modules(student=False, phase="2").replace("**KNOWLEDGE CHECK**", "**KNOWLEDGE CHECK A**", 1)
    assert "option_identifier_left" in codes(cleanup_verdict(teacher, modules(student=True, phase="2"), phase="2"))


def test_a_surviving_activity_label_fails_the_cleanup():
    teacher = modules(student=False, phase="2").replace("**ACTIVITY**", "**ACTIVITY (Movement)**", 1)
    assert "activity_label_left" in codes(cleanup_verdict(teacher, modules(student=True, phase="2"), phase="2"))


def test_an_online_activity_missing_after_teacher_guided_fails_cleanup():
    teacher = modules(student=False, phase="2").replace("**Audience:** Student", "**Audience:** Teacher", 1)
    assert "activity_pair_mismatch" in codes(cleanup_verdict(teacher, modules(student=True, phase="2"), phase="2"))


def test_materials_toggle_missing_instructions_fails_cleanup():
    mat = "\n".join(
        line for line in modules(student=True, phase="2").splitlines() if "**Instructions:**" not in line
    )
    assert "materials_field_missing" in codes(cleanup_verdict(modules(student=False, phase="2"), mat, phase="2"))


# =========================================================================
# Agent 4: the quiz bank against the phase table
# =========================================================================
@pytest.mark.parametrize(("phase", "total"), [("2", 10), ("3", 16)])
def test_the_fake_quiz_bank_passes_both_gates_at_every_phase(phase, total):
    payload = quiz_payload(phase)
    assert len(payload["options"]) == total

    distribution = distribution_verdict(payload, phase)
    formatting = format_verdict(payload, phase)
    assert distribution.passed, codes(distribution)
    assert formatting.passed, codes(formatting)


def test_phase_one_has_no_quiz_and_is_refused_immediately():
    payload = quiz_payload("1")
    assert payload["options"] == []
    assert codes(distribution_verdict(payload, "1")) == ["phase_1_has_no_quiz"]
    assert codes(format_verdict(payload, "1")) == ["phase_1_has_no_quiz"]


def test_a_bank_one_item_short_of_the_phase_table_is_refused():
    payload = quiz_payload("2")
    payload["options"] = payload["options"][:-1]

    verdict = distribution_verdict(payload, "2")
    assert "quiz_type_count" in codes(verdict)
    assert "quiz_total" in codes(verdict)


def test_phase_two_needs_at_least_one_scenario_item():
    payload = quiz_payload("2")
    for item in payload["options"]:
        item.pop("scenario", None)

    assert "scenario_items_missing" in codes(distribution_verdict(payload, "2"))


def test_phase_three_needs_its_two_scenario_items():
    payload = quiz_payload("3")
    for item in payload["options"]:
        item.pop("scenario", None)
    first_of(payload, "Multiple Choice")["scenario"] = True

    assert "scenario_items_missing" in codes(distribution_verdict(payload, "3"))


def test_a_custom_band_label_is_refused():
    payload = quiz_payload("2")
    payload["options"][0]["band"] = "SECTION 1"

    assert "quiz_band" in codes(distribution_verdict(payload, "2"))


def test_numbering_runs_continuously_and_grouped_by_type():
    payload = quiz_payload("2")
    payload["options"] = [payload["options"][-1], *payload["options"][:-1]]

    assert "quiz_numbering" in codes(distribution_verdict(payload, "2"))


# =========================================================================
# Agent 4: the format rules the page says fail the import
# =========================================================================
def test_an_item_with_no_explanation_is_refused():
    payload = quiz_payload("2")
    item = payload["options"][0]
    item["body"] = "\n".join(
        line for line in item["body"].splitlines() if not line.startswith("**Explanation:**")
    )

    assert "explanation_line_missing" in codes(format_verdict(payload, "2"))


def test_a_question_prefix_is_refused():
    payload = quiz_payload("2")
    item = payload["options"][0]
    item["body"] = "Question: " + item["body"]

    assert "question_prefix" in codes(format_verdict(payload, "2"))


def test_multiple_choice_needs_exactly_four_lowercase_options():
    payload = quiz_payload("2")
    item = first_of(payload, "Multiple Choice")
    item["body"] = "\n".join(
        line for line in item["body"].splitlines() if not line.strip().startswith("d)")
    )

    assert "mc_option_count" in codes(format_verdict(payload, "2"))


def test_an_upper_case_option_letter_is_refused():
    payload = quiz_payload("2")
    item = first_of(payload, "Multiple Choice")
    item["body"] = item["body"].replace("  a) ", "  A. ", 1)

    assert "mc_option_style" in codes(format_verdict(payload, "2"))


def test_a_matching_answer_that_is_not_offered_is_refused():
    payload = quiz_payload("2")
    item = first_of(payload, "Matching")
    lines = item["body"].splitlines()
    for index, line in enumerate(lines):
        if line.startswith("**Answer:**"):
            lines[index] = line.replace(
                line.split("->")[1].split(";")[0].strip(), "a wall clock", 1
            )
            break
    item["body"] = "\n".join(lines)

    assert "matching_answer_not_offered" in codes(format_verdict(payload, "2"))


def test_a_sequencing_item_displayed_in_its_keyed_order_is_refused():
    payload = quiz_payload("2")
    item = first_of(payload, "Sequencing")
    keyed = [
        part.strip()
        for part in next(
            line for line in item["body"].splitlines() if line.startswith("**Answer:**")
        )
        .removeprefix("**Answer:**")
        .split("->")
    ]
    head = [line for line in item["body"].splitlines() if not line.lstrip().startswith("- ")]
    body = [head[0], *[f"- {step}" for step in keyed], *head[1:]]
    item["body"] = "\n".join(body)

    assert "sequencing_not_scrambled" in codes(format_verdict(payload, "2"))


def test_fill_in_the_blank_is_forbidden_in_every_phase():
    payload = quiz_payload("3")
    payload["options"][-1] = {
        "id": "Q16",
        "number": 16,
        "type": "Fill in the Blank",
        "band": "Research",
        "body": "16. Water changes state during __.\n**Answer:** evaporation\n**Explanation:** Liquid turns to vapor.",
    }
    assert "forbidden_question_type" in codes(distribution_verdict(payload, "3"))
    assert "forbidden_question_type" in codes(format_verdict(payload, "3"))


def test_a_generic_explanation_is_refused():
    payload = quiz_payload("2")
    item = payload["options"][0]
    item["body"] = "\n".join(
        "**Explanation:** This is true because the lesson supports this statement."
        if line.startswith("**Explanation:**")
        else line
        for line in item["body"].splitlines()
    )

    assert "explanation_generic" in codes(format_verdict(payload, "2"))


def test_a_heading_four_anywhere_in_the_bank_is_refused():
    payload = quiz_payload("2")
    payload["options"][0]["body"] += "\n#### Extra notes"

    assert "heading_too_deep" in codes(format_verdict(payload, "2"))


def test_generation_metadata_never_reaches_an_item():
    payload = quiz_payload("2")
    payload["options"][0]["body"] += "\nCoverage matrix: 4 of 6 objectives"

    assert "quiz_metadata" in codes(format_verdict(payload, "2"))


# =========================================================================
# Skill 3.1: the rest of the bank's rules, one fixture per rule
# =========================================================================
def test_something_that_is_not_an_option_bank_is_named_as_such():
    """The ID selects from this bank, so every option has to be addressable."""
    verdict = bank_verdict({"version": 1, "modules": ["a wall of prose"]})
    assert "option_bank_unreadable" in codes(verdict)


def test_an_option_that_does_not_say_which_module_it_belongs_to_is_refused():
    payload = bank_payload("2")
    payload["options"][0].pop("module")

    assert "option_module_missing" in codes(bank_verdict(payload, phase="2"))


def test_a_category_the_page_does_not_name_is_refused():
    payload = bank_payload("2")
    payload["options"][0]["category"] = "WARM UP"

    assert "option_category_unknown" in codes(bank_verdict(payload, phase="2"))


def test_modules_must_be_check_it_apply_it_review_it():
    payload = bank_payload("2")
    for item in payload["options"]:
        if item["module"] == "Apply It":
            item["module"] = "Module 3"

    assert "option_module_missing" in codes(bank_verdict(payload, phase="2"))


def test_a_lettered_category_carries_a_and_b():
    payload = bank_payload("2")
    for item in payload["options"]:
        if item["category"] == "DISCUSSION" and item["module"] == "Apply It":
            item["letter"] = "A"

    assert "option_letters" in codes(bank_verdict(payload, phase="2"))


def test_an_unlettered_category_carries_no_letter():
    """Explore and Look For are ranked, not lettered."""
    payload = bank_payload("2")
    option(payload, "EXPLORE")["letter"] = "A"

    assert "option_letters" in codes(bank_verdict(payload, phase="2"))


def test_a_block_quote_is_refused_because_an_untyped_line_breaks_the_import():
    payload = bank_payload("2")
    payload["options"][0]["body"] += "\n> remember the jar"

    assert "block_quote" in codes(bank_verdict(payload, phase="2"))


def test_a_project_shell_without_its_six_exact_blank_fields_is_refused():
    payload = bank_payload("2")
    payload["project_shell"] = "## Project\n**Instructions:** see the packet"

    assert "project_shell_field" in codes(bank_verdict(payload, phase="2"))


def test_an_explore_option_missing_a_field_is_refused():
    payload = bank_payload("2")
    explore = option(payload, "EXPLORE")
    explore["body"] = "\n".join(
        line for line in explore["body"].splitlines() if "**Link:**" not in line
    )

    assert "explore_field_missing" in codes(bank_verdict(payload, phase="2"))


def test_an_explore_option_that_still_prints_an_image_field_is_refused():
    payload = bank_payload("2")
    option(payload, "EXPLORE")["body"] += "\n**Image:** [image inserted by ID in platform]"

    assert "explore_forbidden_field" in codes(bank_verdict(payload, phase="2"))


def test_explore_fields_out_of_order_are_refused():
    payload = bank_payload("2")
    explore = option(payload, "EXPLORE")
    lines = [ln for ln in explore["body"].splitlines() if ln.strip()]
    explore["body"] = "\n".join([lines[0], lines[-1], *lines[1:-1]])

    assert "explore_field_order" in codes(bank_verdict(payload, phase="2"))


def test_a_look_for_option_missing_a_field_is_refused():
    payload = bank_payload("2")
    look = option(payload, "LOOK FOR")
    look["body"] = "\n".join(
        line for line in look["body"].splitlines() if "**Images:**" not in line
    )

    assert "look_for_field_missing" in codes(bank_verdict(payload, phase="2"))


def test_a_look_for_option_with_authored_prose_is_refused():
    payload = bank_payload("2")
    look = option(payload, "LOOK FOR")
    look["body"] = look["body"].replace("[To be added by instructor]", "Find three landforms")

    assert "look_for_prompt_invalid" in codes(bank_verdict(payload, phase="2"))


def test_an_activity_option_with_no_format_label_is_refused():
    payload = bank_payload("2")
    activity = option(payload, "ACTIVITY")
    activity["body"] = activity["body"].replace(" (Experiment)", "")

    assert "activity_label_missing" in codes(bank_verdict(payload, phase="2"))


def test_an_invented_format_label_is_refused():
    payload = bank_payload("2")
    activity = option(payload, "ACTIVITY")
    activity["body"] = activity["body"].replace("(Experiment)", "(Roleplay)")

    assert "activity_label_invented" in codes(bank_verdict(payload, phase="2"))


def test_a_term_the_script_teaches_after_the_break_is_sent_back_to_skill_one():
    payload = bank_payload("2")
    option(payload, "KNOWLEDGE CHECK", module="Check It")["vocabulary"] = ["sublimation"]
    script = "The jar warms up.\nBREAK-1\nNow we name sublimation.\nBREAK-2\n"

    verdict = bank_verdict(payload, phase="2", script=script)
    assert "vocabulary_not_yet_taught" in codes(verdict)
    assert any("stage-1-skill-1" in m for m in messages(verdict, "vocabulary_not_yet_taught"))


def test_a_term_taught_before_the_break_passes():
    payload = bank_payload("2")
    option(payload, "KNOWLEDGE CHECK", module="Check It")["vocabulary"] = ["erosion"]
    verdict = bank_verdict(payload, phase="2")

    assert verdict.passed, codes(verdict)


# =========================================================================
# Agent 4: the rest of the item rules, one fixture per rule
# =========================================================================
def test_something_that_is_not_a_quiz_bank_is_named_as_such():
    assert "quiz_bank_unreadable" in codes(distribution_verdict({"version": 1}, "2"))


def test_a_question_type_the_table_does_not_list_is_refused():
    payload = quiz_payload("2")
    payload["options"][0]["type"] = "Short Answer"

    assert "quiz_type_unknown" in codes(distribution_verdict(payload, "2"))


def test_an_item_with_no_question_number_is_refused():
    payload = quiz_payload("2")
    payload["options"][0].pop("number")

    assert "quiz_number_missing" in codes(distribution_verdict(payload, "2"))


def test_items_are_grouped_by_type_in_the_phase_order():
    payload = quiz_payload("2")
    matching = first_of(payload, "Matching")
    payload["options"].remove(matching)
    payload["options"].insert(0, matching)
    for number, item in enumerate(payload["options"], start=1):
        item["number"] = number

    assert "quiz_grouping" in codes(distribution_verdict(payload, "2"))


def test_an_item_with_no_answer_line_is_refused():
    payload = quiz_payload("2")
    item = payload["options"][0]
    item["body"] = "\n".join(
        line for line in item["body"].splitlines() if not line.startswith("**Answer:**")
    )

    assert "answer_line_missing" in codes(format_verdict(payload, "2"))


def test_an_explanation_printed_before_its_answer_is_refused():
    payload = quiz_payload("2")
    item = payload["options"][0]
    lines = item["body"].splitlines()
    item["body"] = "\n".join([lines[0], lines[2], lines[1]])

    assert "answer_explanation_order" in codes(format_verdict(payload, "2"))


def test_an_explanation_that_only_repeats_the_answer_is_refused():
    payload = quiz_payload("2")
    item = payload["options"][0]
    item["body"] = "\n".join(
        "**Explanation:** True" if line.startswith("**Explanation:**") else line
        for line in item["body"].splitlines()
    )

    assert "explanation_repeats_answer" in codes(format_verdict(payload, "2"))


def test_a_toggle_around_a_question_is_refused():
    payload = quiz_payload("2")
    payload["options"][0]["body"] += "\n<details><summary>answer</summary>"

    assert "quiz_toggle" in codes(format_verdict(payload, "2"))


def test_an_answer_that_does_not_repeat_the_option_text_is_refused():
    payload = quiz_payload("2")
    item = first_of(payload, "Multiple Choice")
    item["body"] = item["body"].replace(
        "**Answer:** b) a graduated cylinder", "**Answer:** b) the measuring one"
    )

    assert "mc_answer_text" in codes(format_verdict(payload, "2"))


def test_an_answer_that_never_names_its_option_letter_is_refused():
    payload = quiz_payload("2")
    item = first_of(payload, "Multiple Choice")
    item["body"] = item["body"].replace("**Answer:** b) ", "**Answer:** ")

    assert "mc_answer_letter" in codes(format_verdict(payload, "2"))


def test_every_multiple_choice_answer_on_one_letter_is_refused():
    """A weak check by design: it cannot prove randomness, only catch a bank
    that never moved the correct answer at all."""
    payload = quiz_payload("2")
    for item in payload["options"]:
        if item["type"] != "Multiple Choice":
            continue
        lines = []
        for line in item["body"].splitlines():
            if line.startswith("**Answer:**"):
                first = next(
                    row.strip() for row in item["body"].splitlines() if row.strip().startswith("a)")
                )
                line = f"**Answer:** {first}"
            lines.append(line)
        item["body"] = "\n".join(lines)

    assert "mc_answer_position" in codes(format_verdict(payload, "2"))


def test_a_matching_item_with_too_few_pairs_is_refused():
    payload = quiz_payload("2")
    item = first_of(payload, "Matching")
    item["body"] = "\n".join(
        line for line in item["body"].splitlines() if not line.startswith("- Clock")
    )

    assert "matching_prompts" in codes(format_verdict(payload, "2"))


def test_a_matching_item_with_no_choices_line_is_refused():
    payload = quiz_payload("2")
    item = first_of(payload, "Matching")
    item["body"] = "\n".join(
        line for line in item["body"].splitlines() if not line.startswith("**Choices:**")
    )

    assert "matching_choices_missing" in codes(format_verdict(payload, "2"))


def test_a_matching_answer_that_is_not_paired_is_refused():
    payload = quiz_payload("2")
    item = first_of(payload, "Matching")
    item["body"] = item["body"].replace("Ruler -> length;", "Ruler and length;")

    assert "matching_pair" in codes(format_verdict(payload, "2"))


def test_a_sequencing_item_with_too_few_steps_is_refused():
    payload = quiz_payload("2")
    item = first_of(payload, "Sequencing")
    lines = item["body"].splitlines()
    item["body"] = "\n".join([line for line in lines if not line.startswith("- The droplets")])

    assert "sequencing_steps" in codes(format_verdict(payload, "2"))


def test_a_bold_paragraph_question_section_subheader_is_refused():
    payload = quiz_payload("2")
    payload["section_headings"][0] = "**True / False**"

    assert "unheaded_question_section" in codes(format_verdict(payload, "2"))


def test_an_explanation_appended_to_answer_via_em_dash_is_refused():
    payload = quiz_payload("2")
    item = payload["options"][0]
    item["body"] = item["body"].replace(
        "**Answer:** True", "**Answer:** True — The reading climbed with heat."
    )

    assert "answer_appended_explanation" in codes(format_verdict(payload, "2"))


def test_a_quiz_page_whose_blueprint_line_is_not_directly_beneath_is_refused():
    """Agent 4 writes a bank and Agent 5 places the page, so this fires only
    when the output really does carry the heading."""
    payload = quiz_payload("2")
    page = "## Lesson Quiz\n\n### Research\n\n### True / False\n\nBlueprint: Phase 2\n"

    assert "quiz_blueprint_line" in codes(format_verdict(payload, "2", page=page))


# =========================================================================
# The wiring
# =========================================================================
def test_every_new_gate_is_registered_in_the_suite():
    for gate_id in (OPTION_BANK_GATE_ID, CLEANUP_GATE_ID, DISTRIBUTION_GATE_ID, FORMAT_GATE_ID):
        assert gate_id in SUITE_FACTORIES


def test_each_step_runs_the_gates_written_for_it(registry):
    def gates(step_id: str) -> set[str]:
        return set(registry.lookup(step_id, "core", "concept").gate_set)

    assert OPTION_BANK_GATE_ID in gates(SKILL_3_1)
    assert CLEANUP_GATE_ID in gates(SKILL_3_2)
    assert {DISTRIBUTION_GATE_ID, FORMAT_GATE_ID} <= gates(SKILL_4)
    # Skill 3.1 writes a bank, not finished modules: the cleanup gate has
    # nothing to say there and is not in its set.
    assert CLEANUP_GATE_ID not in gates(SKILL_3_1)


def test_quality_check_2_judges_the_selection_after_the_human_node(registry):
    """The one gate that runs after its review node, because the ID's choice
    is the thing that reaches a learner."""
    pipeline = registry.pipeline_named("lesson")
    ids = [entry.step_id for entry in pipeline.steps]
    assert ids[ids.index(SKILL_4) : ids.index(SKILL_4) + 3] == [
        SKILL_4,
        ASSESSMENT_SELECTION,
        GATE,
    ]

    definition = registry.quality_checks[GATE]
    assert definition.judges_step_id == SKILL_4
    assert list(definition.blocks) == [SELECTED_QUIZ_BLOCK]
    assert definition.retry_cap == 2
    assert definition.on_exhausted == "human_correction"
    assert [c.id for c in definition.criteria] == [f"EG2-C{n}" for n in range(1, 9)]
    for criterion in definition.criteria:
        assert criterion.source.file == "specs/skills/stage-4/skill-4/SKILL.md"
        assert criterion.rule.strip(), criterion.id


def test_the_criteria_live_outside_the_skill_tree(registry):
    """Eval gate rules live under registry/, separate from specs/skills/."""
    path = Path(registry.quality_checks[GATE].path)
    assert "specs" not in path.parts
    assert path.parts[-3:] == ("registry", "quality_checks", f"{GATE}.yaml")


def test_a_gate_judging_a_block_nothing_selects_is_refused(tmp_path):
    """The widening that let Eval Gate 2 exist is exactly one rule wide.

    A gate may judge a block its step never wrote only when a human node
    between them selects it from a block the step did write. Take that
    selection away and the registry refuses to load, because nothing would
    connect the judged block to the step the gate re-runs on a FAIL.
    """
    root = tmp_path / "registry"
    shutil.copytree(REGISTRY_PATH, root)
    path = root / "pipeline.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    entry = next(
        e
        for e in data["pipelines"]["lesson"]["sequence"]
        if e.get("step_id") == ASSESSMENT_SELECTION
    )
    entry["selects"] = [s for s in entry["selects"] if s["from"] != QUIZ_BLOCK]
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    with pytest.raises(RegistryError) as raised:
        StepRegistry.load(root)
    assert SELECTED_QUIZ_BLOCK in str(raised.value)
    assert SKILL_4 in str(raised.value)


def test_the_selection_block_the_gate_judges_is_the_one_the_node_writes(registry):
    entry = registry.pipeline_named("lesson").entry(ASSESSMENT_SELECTION)
    rule = next(r for r in entry.selects if r.source == QUIZ_BLOCK)
    assert rule.target == SELECTED_QUIZ_BLOCK


# =========================================================================
# The lane through the real engine
# =========================================================================
def _engine(job, tmp_path, ledger_path, **kwargs) -> Engine:
    config = load_config({"runs_root": str(tmp_path / "runs"), "ledger_path": str(ledger_path)})
    kwargs.setdefault("agent", FakeGenerator())
    return Engine.build(
        job,
        config=config,
        registry_path=REGISTRY_PATH,
        ledger_path=ledger_path,
        runs_root=tmp_path / "runs",
        **kwargs,
    )


def _lane_reviewer(**overrides) -> Reviewer:
    """A reviewer who approves every human node, taking the top of each bank."""
    queues: dict[str, list[ApprovalDecision]] = {
        name: [ApprovalDecision(decision=APPROVE, actor="kmiller")]
        for name in (
            "gospel_principle_selection",
            "lesson_plan_review",
            TEACHER_SELECTION,
            STUDENT_REVIEW,
            ASSESSMENT_SELECTION,
            "final_lesson_approval",
            "script_review",
            "technical_script_edit",
            "video_handoff",
            "final_course_review",
        )
    }
    queues.update(overrides)
    return Reviewer(queues)


def test_the_whole_lane_runs_with_every_gate_on(job, tmp_path, ledger_path):
    """End to end: both Agent 3 skills, Agent 4, both selections, Eval Gate 2."""
    engine = _engine(job, tmp_path, ledger_path, approvals=_lane_reviewer())
    result = engine.start(job)

    assert result.status == STATUS_COMPLETE, result.message
    store = RunStore.open(result.run_dir.parent, result.run_id)
    for step_id in (SKILL_3_1, SKILL_3_2, SKILL_4, GATE):
        assert store.record.stages[step_id].status == "passed", step_id
    # Eval Gate 2 is the last gate on THIS lane; Eval Gate ALL runs later,
    # over the finished lesson, and is not part of what Agents 3 and 4 clear.
    assert [a["quality_check"] for a in result.quality_checks][-2:] == [
        GATE,
        "quality_check_all",
    ]


def test_agent_4_never_begins_until_the_cleanup_has_happened(job, tmp_path, ledger_path):
    """The page's own words: Skill 3.2 is not complete -- and Agent 4 must not
    begin -- until every module is stripped of option identifiers."""
    dirty = modules(student=False, phase="2").replace("**DISCUSSION**", "**DISCUSSION B**", 1)
    scripted = {
        SKILL_3_2: render_sentinel_blocks(
            [
                SentinelBlock(TEACHER_BLOCK, "lesson", dirty, f"blk-{SKILL_3_2}-{TEACHER_BLOCK}"),
                SentinelBlock(
                    STUDENT_BLOCK,
                    "lesson",
                    modules(student=True, phase="2"),
                    f"blk-{SKILL_3_2}-{STUDENT_BLOCK}",
                ),
            ]
        )
    }
    engine = _engine(
        job,
        tmp_path,
        ledger_path,
        agent=FakeGenerator(scripted=scripted),
        approvals=_lane_reviewer(),
    )
    result = engine.start(job)

    assert result.status == STATUS_FAILED
    assert [c for c in engine.agent.calls if c.step_id == SKILL_4] == [], "Agent 4 stayed put"
