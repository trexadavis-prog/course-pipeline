"""TDD tests for Stage 3.1 (`ApplyItOptionBankGate`) and Stage 3.2 (`ApplyItCleanupGate`),
plus the Dec 17 `lms_block_catalog.yaml` & `artifact_labels.yaml` cutover."""

from __future__ import annotations

import copy
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml
from conftest import REGISTRY_PATH
from gate_helpers import codes, context, error_codes

from lesson_engine.gates.apply_it import (
    CLEANUP_GATE_ID,
    GATE_ID,
    MATERIALS_BLOCK,
    OPTION_BANK_BLOCK,
    RESEARCH_MODULES_BLOCK,
    ApplyItCleanupGate,
    ApplyItOptionBankGate,
)
from lesson_engine.gates.catalog import BlockTypeCatalogGate, load_catalog
from lesson_engine.gates.configs import GateConfig, load_gate_config
from lesson_engine.gates.delivery import StageIsolationGate
from lesson_engine.generators import FakeGenerator, GenerationRequest, HarnessTools
from lesson_engine.sentinels import SentinelBlock, SentinelSpec, parse_sentinel_blocks

REPO_ROOT = Path(__file__).resolve().parents[1]

SKILL_1 = "stage-1-skill-1"
SKILL_1_2 = "stage-1-skill-1.2"
SKILL_2 = "stage-2-skill-2"
SKILL_3_1 = "stage-3-skill-3.1"
SKILL_3_2 = "stage-3-skill-3.2"


def _selection(name: str, ids: Sequence[str]) -> SentinelBlock:
    payload = json.dumps({"version": 1, "options": [{"id": i} for i in ids]})
    return SentinelBlock(name, "json", payload)


def _fake(
    step_id: str,
    name: str,
    block_type: str,
    *,
    phase: str = "2",
    lesson_id: str = "u01-l01",
    inputs: Mapping[str, SentinelBlock] | None = None,
) -> str:
    result = FakeGenerator().run(
        GenerationRequest(
            step_id=step_id,
            instructions="write the block",
            expected_sentinels=(SentinelSpec(name=name, type=block_type),),
            context={
                "lesson_id": lesson_id,
                "unit": "unit-01",
                "unit_number": 1,
                "lesson_number": 1,
                "phase": phase,
                "subject": "SCI",
                "title": "How Water Shapes the Land",
            },
            inputs=dict(inputs or {}),
        ),
        HarnessTools(),
    )
    return parse_sentinel_blocks(result.text)[name].payload


def _upstream_3_1(
    phase: str = "2",
    breaks: Sequence[str] = ("BREAK-1", "BREAK-2"),
) -> dict[str, SentinelBlock]:
    script = SentinelBlock("learn_it_script", "script", _fake(SKILL_1, "learn_it_script", "script", phase=phase))
    breaks_sel = _selection("breaks_selected", breaks)
    rr_script = SentinelBlock(
        "reason_relate_teacher_script",
        "script",
        _fake(SKILL_1_2, "reason_relate_teacher_script", "script", phase=phase),
    )
    faith_hooks = SentinelBlock(
        "faith_hooks",
        "lesson",
        _fake(SKILL_1_2, "faith_hooks", "lesson", phase=phase),
    )
    scripts_page = SentinelBlock(
        "scripts_page",
        "script",
        _fake(
            SKILL_2,
            "scripts_page",
            "script",
            phase=phase,
            inputs={
                "learn_it_script": script,
                "breaks_selected": breaks_sel,
                "reason_relate_teacher_script": rr_script,
            },
        ),
    )
    props_page = SentinelBlock(
        "props_page",
        "text",
        _fake(
            SKILL_2,
            "props_page",
            "text",
            phase=phase,
            inputs={
                "learn_it_script": script,
                "breaks_selected": breaks_sel,
                "reason_relate_teacher_script": rr_script,
            },
        ),
    )
    return {
        "learn_it_script": script,
        "breaks_selected": breaks_sel,
        "faith_hooks": faith_hooks,
        "scripts_page": scripts_page,
        "props_page": props_page,
    }


def _bank_payload(
    phase: str = "2",
    breaks: Sequence[str] = ("BREAK-1", "BREAK-2"),
) -> tuple[dict[str, Any], dict[str, SentinelBlock]]:
    prior = _upstream_3_1(phase=phase, breaks=breaks)
    raw = _fake(SKILL_3_1, OPTION_BANK_BLOCK, "json", phase=phase, inputs=prior)
    return json.loads(raw), prior


def _bank_verdict(
    payload: Mapping[str, Any],
    prior: Mapping[str, SentinelBlock],
    *,
    phase: str = "2",
):
    raw = json.dumps(payload, indent=2)
    ctx = context(
        {OPTION_BANK_BLOCK: SentinelBlock(OPTION_BANK_BLOCK, "json", raw)},
        phase=phase,
        step_id=SKILL_3_1,
        raw_output=raw,
        prior=prior,
    )
    return ApplyItOptionBankGate().evaluate(ctx)


def _cleanup_blocks(phase: str = "2") -> tuple[str, str, dict[str, SentinelBlock]]:
    bank, prior = _bank_payload(phase=phase)
    selected = SentinelBlock(
        "apply_it_options_selected",
        "json",
        json.dumps({"version": 1, "options": bank["options"][:1]}),
    )
    inputs_3_2 = {
        "apply_it_options_selected": selected,
        "learn_it_script": prior["learn_it_script"],
        "faith_hooks": prior["faith_hooks"],
    }
    research = _fake(SKILL_3_2, RESEARCH_MODULES_BLOCK, "lesson", phase=phase, inputs=inputs_3_2)
    materials = _fake(SKILL_3_2, MATERIALS_BLOCK, "lesson", phase=phase, inputs=inputs_3_2)
    return research, materials, prior


def _cleanup_verdict(
    research: str | None,
    materials: str | None,
    prior: Mapping[str, SentinelBlock] | None = None,
    *,
    phase: str = "2",
    step_id: str = SKILL_3_2,
):
    blocks: dict[str, SentinelBlock] = {}
    if research is not None:
        blocks[RESEARCH_MODULES_BLOCK] = SentinelBlock(RESEARCH_MODULES_BLOCK, "lesson", research)
    if materials is not None:
        blocks[MATERIALS_BLOCK] = SentinelBlock(MATERIALS_BLOCK, "lesson", materials)
    ctx = context(
        blocks,
        phase=phase,
        step_id=step_id,
        raw_output="\n\n".join(b.payload for b in blocks.values()),
        prior=dict(prior or {}),
    )
    return ApplyItCleanupGate().evaluate(ctx)


# =========================================================================
# Sentinel & Catalog Config Cutover
# =========================================================================
def test_sentinel_constants_match_2027_28_cutover():
    assert OPTION_BANK_BLOCK == "apply_it_option_bank"
    assert RESEARCH_MODULES_BLOCK == "research_modules_final"
    assert MATERIALS_BLOCK == "materials_module"
    assert GATE_ID == "apply_it_option_bank"
    assert CLEANUP_GATE_ID == "apply_it_cleanup"


def test_lms_block_catalog_covers_dec_17_template_and_ahw_slugs():
    raw = yaml.safe_load((REGISTRY_PATH / "gate_config" / "lms_block_catalog.yaml").read_text())
    catalog = load_catalog()
    expected_labels = {
        "LEARNING OBJECTIVES",
        "FAITH HOOK",
        "MATERIALS",
        "TEACHER VIDEO",
        "KNOWLEDGE CHECK",
        "DISCUSSION",
        "ACTIVITY",
        "EXPLORE",
        "EXPLORE LINK",
        "LOOK FOR",
        "NOTEBOOK",
        "VOCABULARY",
        "PROJECT",
        "ASSIGNMENT",
        "SCRIPTURE",
        "QUOTE",
        "VIDEO",
        "IMAGE",
        "OTHER",
    }
    assert expected_labels <= catalog.labels
    by_label = {e.label.upper(): e for e in catalog.entries}
    assert by_label["NOTEBOOK"].machine_name == "notebook"
    assert by_label["QUOTE"].machine_name == "quotes"
    assert by_label["TEACHER VIDEO"].machine_name == "teacher_video"
    assert list(by_label["PROJECT"].fields) == [
        "Title",
        "Instructions",
        "Instructions richtext",
        "Workbook",
        "Printable",
        "Project Overview",
    ]
    assert {"Submit", "Points", "Grade Levels"} <= set(by_label["ASSIGNMENT"].fields)
    directives = set(raw.get("directives") or ())
    assert {"Block Title", "Audience", "Recommended"} <= directives


def test_block_type_catalog_gate_handles_clean_retired_unknown_and_collisions():
    # Clean Dec 17 blocks pass with no errors (only staleness warning)
    clean_ctx = context(
        {
            "research_modules_final": SentinelBlock(
                "research_modules_final",
                "lesson",
                "**FAITH HOOK**\n**Prompt:** Think.\n\n**NOTEBOOK**\n**Prompt:** Write.\n\n**QUOTE**\n**Quote:** Truth.\n**Reference:** Source.\n",
            )
        },
        step_id=SKILL_3_2,
    )
    verdict = BlockTypeCatalogGate().evaluate(clean_ctx)
    assert verdict.passed, error_codes(verdict)

    # Retired and unknown labels still fail
    bad_ctx = context(
        {
            "research_modules_final": SentinelBlock(
                "research_modules_final",
                "lesson",
                "**WONDER TALK**\n**Prompt:** Old.\n\n**INVENTED BLOCK**\n**Prompt:** Nope.\n",
            )
        },
        step_id=SKILL_3_2,
    )
    bad_verdict = BlockTypeCatalogGate().evaluate(bad_ctx)
    assert "retired_block_type" in error_codes(bad_verdict)
    assert "unknown_block_type" in error_codes(bad_verdict)

    # Custom colliding config exercises ambiguous & shared_machine_names branches
    base_cfg = load_gate_config()
    custom_cat = copy.deepcopy(dict(base_cfg["catalog"]))
    custom_cat["collisions"]["ambiguous_labels"] = ["NOTEBOOK"]
    custom_cat["collisions"]["shared_machine_names"] = ["shared_slug"]
    custom_cat["modules"]["entries"].append(
        {"label": "NOTEBOOK", "machine_name": "notebook_alt", "verified": False}
    )
    custom_cat["sources"]["entries"].extend(
        [
            {"label": "QUOTE", "machine_name": "shared_slug", "verified": False},
            {"label": "OTHER", "machine_name": "shared_slug", "verified": False},
        ]
    )
    colliding_cfg = GateConfig(REGISTRY_PATH / "gate_config")
    colliding_cfg._cache["catalog"] = custom_cat
    amb_ctx = context(
        {
            "research_modules_final": SentinelBlock(
                "research_modules_final",
                "lesson",
                "**NOTEBOOK**\n**Prompt:** Bare.\n\n**OTHER**\n**Title:** Song\n**Instructions:** Listen.\n",
            )
        },
        step_id=SKILL_3_2,
    )
    amb_verdict = BlockTypeCatalogGate(config=colliding_cfg).evaluate(amb_ctx)
    assert "ambiguous_block_label" in error_codes(amb_verdict)


def test_stage_isolation_enforces_new_sentinel_ownership():
    # Stage 3.1 owns apply_it_option_bank, NOT research_modules_final or course_scaffolding
    bad_ctx = context(
        {
            "research_modules_final": SentinelBlock("research_modules_final", "lesson", "leak"),
            "course_scaffolding": SentinelBlock("course_scaffolding", "text", "outline"),
        },
        step_id=SKILL_3_1,
    )
    verdict = StageIsolationGate().evaluate(bad_ctx)
    assert "foreign_artifact_authored" in error_codes(verdict)


# =========================================================================
# Stage 3.1: ApplyItOptionBankGate
# =========================================================================
@pytest.mark.parametrize(("phase", "expected_total"), [("1", 23), ("2", 19), ("3", 19)])
def test_stage_3_1_fake_bank_passes_all_phases(phase: str, expected_total: int):
    payload, prior = _bank_payload(phase=phase)
    assert len(payload["options"]) == expected_total
    verdict = _bank_verdict(payload, prior, phase=phase)
    assert verdict.passed, (phase, codes(verdict), [f.message for f in verdict.errors])


def test_stage_3_1_merges_four_segment_scripts_page_into_three_learn_its():
    payload, prior = _bank_payload(phase="2", breaks=("BREAK-1", "BREAK-2", "BREAK-3"))
    assert len(payload["learn_it_segments"]) == 3
    assert len(payload["options"]) == 19
    verdict = _bank_verdict(payload, prior, phase="2")
    assert verdict.passed, [f.message for f in verdict.errors]


def test_stage_3_1_rejects_unmerged_four_learn_it_segments():
    payload, prior = _bank_payload(phase="2", breaks=("BREAK-1", "BREAK-2", "BREAK-3"))
    payload["learn_it_segments"].append("Extra fourth Learn It segment that was never merged.")
    verdict = _bank_verdict(payload, prior, phase="2")
    assert "learn_it_segment_count" in error_codes(verdict)


def test_stage_3_1_rejects_learn_it_transcript_unsynced_with_scripts_page():
    payload, prior = _bank_payload(phase="2")
    payload["learn_it_segments"][0] = "Completely rewritten transcript text that is not on scripts_page."
    verdict = _bank_verdict(payload, prior, phase="2")
    assert "scripts_sync_mismatch" in error_codes(verdict)


def test_stage_3_1_enforces_exact_per_segment_merge_map_and_nonempty_headings():
    # 4-segment scripts_page: must merge 1+2 -> Learn It 1, 3 -> Learn It 2, 4 -> Learn It 3
    four_seg_script = (
        "## Research Segment 1\n\n"
        "First segment introduces mountain runoff cutting into steep bedrock channels.\n\n"
        "## Research Segment 2\n\n"
        "Second segment demonstrates sand grains tumbling downstream inside fast currents.\n\n"
        "## Research Segment 3\n\n"
        "Third segment compares wide floodplain bends across gentle valley floors.\n\n"
        "## Research Segment 4\n\n"
        "Fourth segment traces fine silt settling into coastal river deltas.\n"
    )
    payload, prior = _bank_payload(phase="2", breaks=("BREAK-1", "BREAK-2", "BREAK-3"))
    four_prior = {**prior, "scripts_page": SentinelBlock("scripts_page", "script", four_seg_script)}

    # Case A: Segment 2 dropped ([S1, S3, S4]) -> fails scripts_sync_mismatch
    dropped_seg2 = {
        **payload,
        "learn_it_segments": [
            "First segment introduces mountain runoff cutting into steep bedrock channels.",
            "Third segment compares wide floodplain bends across gentle valley floors.",
            "Fourth segment traces fine silt settling into coastal river deltas.",
        ],
    }
    assert "scripts_sync_mismatch" in error_codes(_bank_verdict(dropped_seg2, four_prior, phase="2"))

    # Case B: Segment 2 merged into Learn It 2 ([S1, S2+S3, S4]) -> fails scripts_sync_mismatch
    wrong_merge = {
        **payload,
        "learn_it_segments": [
            "First segment introduces mountain runoff cutting into steep bedrock channels.",
            (
                "Second segment demonstrates sand grains tumbling downstream inside fast currents.\n\n"
                "Third segment compares wide floodplain bends across gentle valley floors."
            ),
            "Fourth segment traces fine silt settling into coastal river deltas.",
        ],
    }
    assert "scripts_sync_mismatch" in error_codes(_bank_verdict(wrong_merge, four_prior, phase="2"))

    # Case C: Non-empty scripts_page with 0 segment headings -> fails scripts_segment_count
    no_headings_prior = {
        **prior,
        "scripts_page": SentinelBlock(
            "scripts_page",
            "script",
            "Plain narrative text without any Research Video or Segment headings at all.",
        ),
    }
    assert "scripts_segment_count" in error_codes(_bank_verdict(payload, no_headings_prior, phase="2"))


@pytest.mark.parametrize(
    "bad_heading",
    [
        "**ACTIVITY — Option A**",
        "**ACTIVITY - Competition**",
        "**KNOWLEDGE CHECK:**",
        "**A**",
        "**THIS BLOCK HEADING IS WAY TOO LONG FOR THE LMS PARSER TO ACCEPT**",
    ],
)
def test_stage_3_1_rejects_ahw_invalid_block_headings(bad_heading: str):
    payload, prior = _bank_payload(phase="2")
    payload["options"][0]["body"] = f"{bad_heading}\n\n**Review Question:** What happened?\n\n**Possible Answers:** Erosion."
    verdict = _bank_verdict(payload, prior, phase="2")
    assert "invalid_block_heading" in error_codes(verdict)


def test_stage_3_1_requires_faith_hooks_in_check_it_and_apply_it():
    payload, prior = _bank_payload(phase="2")
    payload["faith_hooks"] = {"Check It": ""}
    verdict = _bank_verdict(payload, prior, phase="2")
    assert "faith_hook_missing" in error_codes(verdict)


def test_stage_3_1_enforces_section_counts_and_category_order():
    payload, prior = _bank_payload(phase="2")
    # Drop one Check It NOTEBOOK option -> Check It count 3 != 4 and total 18 != 19
    dropped = next(
        o for o in payload["options"] if o["module"] == "Check It" and o["category"] == "NOTEBOOK"
    )
    payload["options"].remove(dropped)
    verdict = _bank_verdict(payload, prior, phase="2")
    assert "option_count" in error_codes(verdict)
    assert "bank_total" in error_codes(verdict)

    # Swap order in Check It: NOTEBOOK before KNOWLEDGE CHECK
    payload2, prior2 = _bank_payload(phase="2")
    check_it = [o for o in payload2["options"] if o["module"] == "Check It"]
    rest = [o for o in payload2["options"] if o["module"] != "Check It"]
    payload2["options"] = [*reversed(check_it), *rest]
    verdict2 = _bank_verdict(payload2, prior2, phase="2")
    assert "category_order" in error_codes(verdict2)


def test_stage_3_1_explore_requires_nested_toggle_valid_block_types_and_fields():
    payload, prior = _bank_payload(phase="2")
    explore = next(o for o in payload["options"] if o["category"] == "EXPLORE")
    # Missing Block Title: and forbidden Image: field
    explore["body"] = (
        "**EXPLORE LINK**\n\n"
        "**Instructions:** Read the USGS river gauge page.\n\n"
        "**Link:** https://www.usgs.gov/water\n\n"
        "**Image:** river.png"
    )
    verdict = _bank_verdict(payload, prior, phase="2")
    assert "explore_field_missing" in error_codes(verdict)
    assert "explore_forbidden_field" in error_codes(verdict)

    # Two-link EXPLORE block missing Instructions 2 / Link 2
    payload2, prior2 = _bank_payload(phase="2")
    two_link = next(
        o for o in payload2["options"] if o["category"] == "EXPLORE" and "**EXPLORE**\n" in o["body"]
    )
    two_link["body"] = (
        "**EXPLORE**\n\n"
        "**Block Title:** Comparing Two Valleys\n\n"
        "**Instructions:** Compare the first valley map.\n\n"
        "**Link:** https://www.nps.gov/yose"
    )
    verdict2 = _bank_verdict(payload2, prior2, phase="2")
    assert "explore_field_missing" in error_codes(verdict2)

    # Missing nested Explore toggle container
    payload3, prior3 = _bank_payload(phase="2")
    payload3["explore_toggle"] = ""
    verdict3 = _bank_verdict(payload3, prior3, phase="2")
    assert "explore_toggle_missing" in error_codes(verdict3)


def test_stage_3_1_look_for_must_be_blank_instructor_placeholder():
    payload, prior = _bank_payload(phase="2")
    look_for = next(o for o in payload["options"] if o["category"] == "LOOK FOR")
    look_for["body"] += "\n\n**Teacher Notes:** Point to the ridge."
    verdict = _bank_verdict(payload, prior, phase="2")
    assert "look_for_forbidden_field" in error_codes(verdict)


def test_stage_3_1_review_it_verifies_verbatim_objectives_vocabulary_and_bans_quiz_prep():
    payload, prior = _bank_payload(phase="2")
    payload["review_it"]["learning_objectives"] = "1. Reworded objective one.\n2. Two.\n3. Three."
    verdict = _bank_verdict(payload, prior, phase="2")
    assert "learning_objectives_mismatch" in error_codes(verdict)

    payload2, prior2 = _bank_payload(phase="2")
    payload2["review_it"]["vocabulary"] = ""
    verdict2 = _bank_verdict(payload2, prior2, phase="2")
    assert "vocabulary_block_missing" in error_codes(verdict2)

    payload3, prior3 = _bank_payload(phase="2")
    payload3["options"][-1]["body"] += "\n\nQuiz Preparation: study your notes."
    verdict3 = _bank_verdict(payload3, prior3, phase="2")
    assert "forbidden_quiz_preparation" in error_codes(verdict3)


def test_stage_3_1_phase_1_review_it_requires_six_objective_titled_activities():
    payload, prior = _bank_payload(phase="1")
    rev_acts = [o for o in payload["options"] if o["module"] == "Review It" and o["category"] == "ACTIVITY"]
    assert len(rev_acts) == 6
    # Break Objective 2's Block Title prefix
    rev_acts[2]["body"] = rev_acts[2]["body"].replace("**Block Title:** 2.", "**Block Title:** Two -")
    verdict = _bank_verdict(payload, prior, phase="1")
    assert "review_it_objective_title" in error_codes(verdict)


def test_stage_3_1_requires_six_field_project_shell_and_forbids_worksheet():
    payload, prior = _bank_payload(phase="2")
    payload["project_shell"] = payload["project_shell"].replace("**Workbook:**", "**Worksheet:**")
    verdict = _bank_verdict(payload, prior, phase="2")
    assert "project_shell_field" in error_codes(verdict)
    assert "project_shell_forbidden_field" in error_codes(verdict)


# =========================================================================
# Stage 3.2: ApplyItCleanupGate
# =========================================================================
@pytest.mark.parametrize("phase", ["1", "2", "3"])
def test_stage_3_2_fake_cleanup_passes_all_phases(phase: str):
    research, materials, prior = _cleanup_blocks(phase=phase)
    verdict = _cleanup_verdict(research, materials, prior, phase=phase)
    assert verdict.passed, (phase, codes(verdict), [f.message for f in verdict.errors])


def test_stage_3_2_rejects_surviving_option_identifiers_and_activity_labels():
    research, materials, prior = _cleanup_blocks(phase="2")
    bad = research.replace("**KNOWLEDGE CHECK**", "**KNOWLEDGE CHECK** Option A", 1)
    assert "option_identifier_left" in error_codes(_cleanup_verdict(bad, materials, prior))

    bad_label = research.replace("**ACTIVITY**", "**ACTIVITY (Competition)**", 1)
    assert "activity_label_left" in error_codes(_cleanup_verdict(bad_label, materials, prior))


def test_stage_3_2_enforces_back_to_back_activity_pairs_and_field_order():
    research, materials, prior = _cleanup_blocks(phase="2")
    # Remove Audience: Student block -> unpaired Teacher activity
    idx = research.index("**Audience:** Student")
    act_heading = research.rfind("**ACTIVITY**", 0, idx)
    next_block = research.find("- **Explore**", idx)
    unpaired = research[:act_heading] + research[next_block:]
    verdict = _cleanup_verdict(unpaired, materials, prior)
    assert "activity_pair_mismatch" in error_codes(verdict)

    # Wrong field order on Teacher ACTIVITY (Online Accommodations before Answer Key)
    swapped = research.replace(
        "  **Answer Key:** Check that each layer sits in causal order.\n\n"
        "  **Online Accommodations:** Learners hold their sketch up to the webcam.",
        "  **Online Accommodations:** Learners hold their sketch up to the webcam.\n\n"
        "  **Answer Key:** Check that each layer sits in causal order.",
        1,
    )
    assert swapped != research
    verdict2 = _cleanup_verdict(swapped, materials, prior)
    assert "activity_field_order" in error_codes(verdict2)


def test_stage_3_2_forbids_teacher_fields_on_student_and_online_text_in_instructions():
    research, materials, prior = _cleanup_blocks(phase="2")
    # Inject Teacher Notes & Online Accommodations onto Student ACTIVITY
    student_idx = research.index("**Audience:** Student")
    end_student = research.find("- **Explore**", student_idx)
    with_teacher_note = (
        research[:end_student]
        + "**Teacher Notes:** Secret teacher timing.\n\n"
        + "**Online Accommodations:** Use breakout rooms.\n\n"
        + research[end_student:]
    )
    verdict = _cleanup_verdict(with_teacher_note, materials, prior)
    assert "student_forbidden_field" in error_codes(verdict)

    # Inject Zoom/online text into Teacher Instructions
    zoom_in_instr = research.replace(
        "**Instructions:** Guide the group through building",
        "**Instructions:** On Zoom, open breakout rooms and guide the group through building",
        1,
    )
    assert zoom_in_instr != research
    verdict2 = _cleanup_verdict(zoom_in_instr, materials, prior)
    assert "online_text_in_wrong_field" in error_codes(verdict2)


def test_stage_3_2_validates_materials_toggle_supplies_stationery_props_and_printables():
    research, materials, prior = _cleanup_blocks(phase="2")

    # Missing em-dash activity attribution
    no_dash = materials.replace("—", "for")
    assert "materials_supply_attribution" in error_codes(_cleanup_verdict(research, no_dash, prior))

    # Basic stationery included
    with_pencil = materials.replace(
        "**Apply It Supplies:**\n\n",
        "**Apply It Supplies:**\n\n- Pencils and notebook paper — Landform Sketch activity\n",
    )
    assert "materials_basic_stationery" in error_codes(_cleanup_verdict(research, with_pencil, prior))

    # Stage 2 filming prop leaked from props_page
    with_stage2_prop = materials.replace(
        "**Apply It Supplies:**\n\n",
        "**Apply It Supplies:**\n\n- Clear glass cylinder — Landform Sketch activity\n",
    )
    assert "materials_stage2_prop" in error_codes(_cleanup_verdict(research, with_stage2_prop, prior))

    # More than 1 printable
    two_printables = materials.rstrip() + "\n- Second extra printable handout for home.\n"
    assert "materials_printables_cap" in error_codes(_cleanup_verdict(research, two_printables, prior))

    # Craft/disposable paper supplies and colored pencils are allowed (not basic stationery)
    craft_supplies = materials.replace(
        "**Apply It Supplies:**\n\n",
        "**Apply It Supplies:**\n\n"
        "  - Paper cups — Sink or Float activity (Apply It)\n"
        "  - Paper towels — Spill Cleanup activity (Apply It)\n"
        "  - Paper plates — Landform Tray activity (Apply It)\n"
        "  - Paper clips — Channel Marker activity (Apply It)\n"
        "  - Colored pencils — Map Key activity (Apply It)\n",
    )
    craft_verdict = _cleanup_verdict(research, craft_supplies, prior)
    assert craft_verdict.passed, [f.message for f in craft_verdict.errors]


def test_stage_3_2_catches_ahw_colon_prefixed_prose_lines_inside_fields():
    research, materials, prior = _cleanup_blocks(phase="2")
    trapped = research.replace(
        "**Review Question:**",
        "**Review Question:** Watch closely.\n\nHere is the trick: compare the two layers.",
        1,
    )
    verdict = _cleanup_verdict(trapped, materials, prior)
    assert "colon_prefixed_prose_line" in error_codes(verdict)

    # Prose line ending in colon at EOL ("Here's the trick:") must fail
    eol_colon = research.replace(
        "**Review Question:**",
        "**Review Question:** Watch closely.\n\nHere's the trick:\n",
        1,
    )
    assert "colon_prefixed_prose_line" in error_codes(_cleanup_verdict(eol_colon, materials, prior))

    # Bolded non-schema prose label ("**Step 1:** pour slowly") must fail
    bold_non_schema = research.replace(
        "**Instructions:** Guide the group",
        "**Instructions:** Follow the sequence.\n\n  **Step 1:** pour slowly",
        1,
    )
    assert "colon_prefixed_prose_line" in error_codes(_cleanup_verdict(bold_non_schema, materials, prior))

    # Valid unbolded or colon-outside-bold LMS field lines pass without false positives
    unbolded_valid = (
        research.replace("**Audience:** Teacher", "Audience: Teacher", 1)
        .replace("**Title:** Landform Sketch", "Title: Landform Sketch", 1)
        .replace("**Title:** Landform Sketch", "**Title**: Landform Sketch", 1)
    )
    valid_verdict = _cleanup_verdict(unbolded_valid, materials, prior)
    assert valid_verdict.passed, [f.message for f in valid_verdict.errors]

    # Additional positive traps: apostrophe label, unbolded labels, bolded label at EOL
    for positive_trap in (
        "Here's the trick: tilt the tray slightly.",
        "Step one: pour the water gently.",
        "Note: keep the sand damp.",
        "**Materials needed:**",
    ):
        trapped_case = research.replace(
            "**Review Question:**",
            f"**Review Question:** Observe carefully.\n\n{positive_trap}\n",
            1,
        )
        assert "colon_prefixed_prose_line" in error_codes(
            _cleanup_verdict(trapped_case, materials, prior)
        ), positive_trap

    # Safe lines with scripture citations, clock times, ratios, multi-sentence colons, and URLs
    safe_prose_lines = (
        "Read Alma 32:21 together.\n\n"
        "At 10:30 AM we begin.\n\n"
        "The ratio is 1:100.\n\n"
        "Draw your map. Remember: label the rivers.\n\n"
        "Visit https://example.org for details."
    )
    safe_research = research.replace(
        "**Review Question:**",
        f"**Review Question:** Observe carefully.\n\n{safe_prose_lines}\n\n**Prompt:** Compare.",
        1,
    )
    safe_verdict = _cleanup_verdict(safe_research, materials, prior)
    assert "colon_prefixed_prose_line" not in error_codes(safe_verdict), [
        f.message for f in safe_verdict.errors
    ]


def test_stage_3_1_explore_bans_history_dot_com_and_subdomains_without_false_positives():
    import re

    for banned_url in (
        "https://history.com/topics/volcanoes",
        "https://www.history.com/topics/volcanoes",
        "https://watch.history.com/shows/volcanoes",
    ):
        payload, prior = _bank_payload(phase="2")
        explore = next(o for o in payload["options"] if o["category"] == "EXPLORE")
        explore["body"] = re.sub(r"https?://\S+", banned_url, explore["body"], count=1)
        assert banned_url in explore["body"]
        assert "explore_banned_domain" in error_codes(_bank_verdict(payload, prior, phase="2")), (
            banned_url
        )

    for safe_url in (
        "https://naturalhistory.com/features/volcanoes",
        "https://www.worldhistory.com/articles/pompeii",
        "https://oralhistory.com/collections/eruptions",
    ):
        payload, prior = _bank_payload(phase="2")
        explore = next(o for o in payload["options"] if o["category"] == "EXPLORE")
        explore["body"] = re.sub(r"https?://\S+", safe_url, explore["body"], count=1)
        assert safe_url in explore["body"]
        verdict = _bank_verdict(payload, prior, phase="2")
        assert "explore_banned_domain" not in error_codes(verdict), (
            safe_url,
            [f.message for f in verdict.errors],
        )


def test_stage_3_1_and_3_2_edge_branches_for_complete_gate_diagnostics():
    # Skip paths when blocks are absent
    assert ApplyItOptionBankGate().evaluate(context({}, step_id=SKILL_3_1)).passed
    assert ApplyItCleanupGate().evaluate(context({}, step_id=SKILL_3_2)).passed

    # scripts_segment_count (2 segments instead of 3 or 4) + scripts_sync_mismatch
    payload, prior = _bank_payload(phase="2")
    two_seg_prior = {
        **prior,
        "scripts_page": SentinelBlock(
            "scripts_page",
            "script",
            "## Research Segment 1\n\nAlpha line.\n\n## Research Segment 2\n\nBeta line.\n",
        ),
    }
    assert "scripts_segment_count" in error_codes(_bank_verdict(payload, two_seg_prior, phase="2"))

    unsynced = {**payload, "learn_it_segments": [*payload["learn_it_segments"][:2], "Totally invented unapproved sentence for segment three."]}
    assert "scripts_sync_mismatch" in error_codes(_bank_verdict(unsynced, prior, phase="2"))

    # Missing faith_hooks mapping and missing Recommended Block
    no_fh = {k: v for k, v in payload.items() if k != "faith_hooks"}
    assert "faith_hook_missing" in error_codes(_bank_verdict(no_fh, prior, phase="2"))
    no_rec = {
        **payload,
        "faith_hooks": {
            "Check It": payload["faith_hooks"]["Check It"],
            "Apply It": "**FAITH HOOK**\n\n**Prompt:** Why?",
        },
    }
    assert "faith_hook_missing" in error_codes(_bank_verdict(no_rec, prior, phase="2"))

    # Invalid Explore block heading + non-empty Look For Images + Look For field order
    bad_exp = json.loads(json.dumps(payload))
    exp = next(o for o in bad_exp["options"] if o["category"] == "EXPLORE")
    exp["body"] = exp["body"].replace("**VIDEO**", "**PODCAST**", 1).replace("**EXPLORE LINK**", "**PODCAST**", 1)
    lf = next(o for o in bad_exp["options"] if o["category"] == "LOOK FOR")
    lf["body"] = "**LOOK FOR**\n\n**Images:** photo.png\n\n**Prompt:** [To be added by instructor]\n\n**Image Key:**"
    codes_out = error_codes(_bank_verdict(bad_exp, prior, phase="2"))
    assert "explore_invalid_block_type" in codes_out
    assert "look_for_non_empty_image" in codes_out
    assert "look_for_field_order" in codes_out

    # Missing review_it mapping & missing project_shell / reordered project_shell
    no_rev = {k: v for k, v in payload.items() if k != "review_it"} | {"project_shell": ""}
    codes_rev = error_codes(_bank_verdict(no_rev, prior, phase="2"))
    assert "vocabulary_block_missing" in codes_rev
    assert "project_shell_field" in codes_rev

    reordered_proj = {
        **payload,
        "project_shell": (
            "- Project\n"
            "  **Workbook:** https://x.invalid/w\n"
            "  **Title:** Model\n"
            "  **Instructions:** https://x.invalid/i\n"
            "  **Instructions richtext:** Build it.\n"
            "  **Printable:** https://x.invalid/p\n"
            "  **Project Overview:** https://x.invalid/o\n"
        ),
    }
    assert "project_shell_field_order" in error_codes(_bank_verdict(reordered_proj, prior, phase="2"))

    # Stage 3.2: audience outside ACTIVITY, mismatched pair titles, missing required Teacher field,
    # missing VOCABULARY and mismatched Review It objectives
    research, materials, c_prior = _cleanup_blocks(phase="2")
    bad_cleanup = (
        "**Audience:** Teacher\n\n"
        + research.replace("**VOCABULARY**", "**GLOSSARY**", 1)
        .replace("**Online Accommodations:**", "**Extra Note:**", 1)
        .replace("1. ", "1. Completely altered objective: ", 1)
    )
    c_codes = error_codes(_cleanup_verdict(bad_cleanup, materials, {k: v for k, v in c_prior.items() if k != "props_page"}))
    assert "audience_outside_activity" in c_codes
    assert "activity_field_order" in c_codes
    assert "vocabulary_block_missing" in c_codes
    assert "learning_objectives_mismatch" in c_codes
