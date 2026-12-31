"""Stage 1.2 Reason & Relate and FAITH HOOK deterministic gate tests."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
import yaml
from conftest import REGISTRY_PATH
from gate_helpers import codes, context, error_codes, one_message

from lesson_engine.gates import (
    REASON_RELATE_GATE_ID,
    SUITE_FACTORIES,
    load_gate_config,
)
from lesson_engine.gates.reason_relate import GATE_ID, ReasonRelateGate
from lesson_engine.generators import FakeGenerator, GenerationRequest, HarnessTools
from lesson_engine.sentinels import SentinelBlock, SentinelSpec, parse_sentinel_blocks

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_1_2 = "stage-1-skill-1.2"


def _normalised(text: str) -> str:
    return " ".join(text.replace("*", "").replace("`", "").split())


def _config_quotes() -> list[tuple[str, str, str]]:
    path = REGISTRY_PATH / "gate_config" / "reason_relate.yaml"
    if not path.is_file():
        return [("missing", "specs/skills/stage-1/skill-1.2/SKILL.md", "__MISSING_CONFIG__")]
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    found: list[tuple[str, str, str]] = []

    def walk(node: Any, where: str = "") -> None:
        if isinstance(node, Mapping):
            if "quote" in node and "file" in node:
                found.append((where, str(node["file"]), str(node["quote"])))
            for key, value in node.items():
                if key != "quote":
                    walk(value, f"{where}.{key}" if where else str(key))
        elif isinstance(node, list):
            for idx, value in enumerate(node):
                walk(value, f"{where}[{idx}]")

    walk(data)
    return found


def _fake_stage_1_2_blocks(*, module_sentinel: str = "reason_relate_module") -> dict[str, SentinelBlock]:
    specs = (
        SentinelSpec(name=module_sentinel, type="lesson", durable=True),
        SentinelSpec(name="faith_hooks", type="lesson", durable=True),
        SentinelSpec(name="reason_relate_sources", type="json"),
        SentinelSpec(name="source_claims", type="list", commitment_type="source"),
        SentinelSpec(name="reason_relate_teacher_script", type="script"),
    )
    bridge = SentinelBlock(
        "gospel_bridge_selected",
        "json",
        json.dumps(
            {
                "version": 1,
                "options": [
                    {
                        "id": "A",
                        "title": "Steadiness under pressure",
                        "text": "Consistent daily care shapes rock and character alike.",
                    }
                ],
            }
        ),
    )
    result = FakeGenerator().run(
        GenerationRequest(
            step_id=SKILL_1_2,
            instructions="write Reason & Relate",
            expected_sentinels=specs,
            context={"lesson_id": "u01-l02", "unit": "unit-1", "phase": "2"},
            inputs={"gospel_bridge_selected": bridge},
        ),
        HarnessTools(),
    )
    return parse_sentinel_blocks(result.text)


def _verdict(blocks: Mapping[str, SentinelBlock], *, step_id: str = SKILL_1_2):
    raw = "\n\n".join(b.payload for b in blocks.values())
    ctx = context(blocks, phase="2", step_id=step_id, raw_output=raw)
    return ReasonRelateGate().evaluate(ctx)


# =========================================================================
# Registration, config citations, and registry contract
# =========================================================================
def test_reason_relate_gate_is_registered_in_suite_and_step_row(registry):
    assert ReasonRelateGate().gate_id == GATE_ID == REASON_RELATE_GATE_ID == "reason_relate"
    assert SUITE_FACTORIES[REASON_RELATE_GATE_ID] is ReasonRelateGate

    config = load_gate_config()
    assert config["reason_relate"]["version"] == 1

    step = registry.lookup(SKILL_1_2, "2", "standard")
    assert REASON_RELATE_GATE_ID in step.gate_set
    faith_spec = step.output_contract.spec_for("faith_hooks")
    assert faith_spec.type == "lesson"
    assert faith_spec.durable is True


@pytest.mark.parametrize(
    ("where", "file", "quote"),
    _config_quotes(),
    ids=[w for w, _, _ in _config_quotes()],
)
def test_every_reason_relate_rule_quotes_its_skill_page_accurately(where, file, quote):
    page = _normalised((REPO_ROOT / file).read_text(encoding="utf-8"))
    position = 0
    for fragment in (f.strip() for f in quote.split("...")):
        if not fragment:
            continue
        found = page.find(_normalised(fragment), position)
        assert found >= 0, (where, fragment)
        position = found + len(_normalised(fragment))


def test_stage_with_no_reason_relate_blocks_skips_cleanly():
    other = {"learn_it_script": SentinelBlock("learn_it_script", "script", "Look at the river.")}
    verdict = _verdict(other, step_id="stage-1-skill-1")
    assert verdict.passed
    assert verdict.findings == ()
    assert verdict.metadata["checked"] is False


# =========================================================================
# Positive baselines (3-toggle and 4-toggle + nested Explore, both sentinel names)
# =========================================================================
@pytest.mark.parametrize("sentinel_name", ["reason_relate_module", "reason_and_relate"])
def test_fake_stage_1_2_output_passes_reason_relate_gate(sentinel_name):
    blocks = _fake_stage_1_2_blocks(module_sentinel=sentinel_name)
    verdict = _verdict(blocks)
    assert verdict.passed, codes(verdict)
    assert verdict.metadata["checked"] is True


def test_optional_second_learn_it_and_nested_explore_toggle_pass():
    blocks = _fake_stage_1_2_blocks()
    mod = blocks["reason_relate_module"].payload
    with_nested_and_second_learn_it = mod.rstrip() + (
        "\n\n<toggle>\nLearn It\n\n**Audience:** Student\n\n**Link:**\n\n"
        "**Transcript:**\n\nNotice what stood out as you reflected.\n</toggle>\n"
    )
    with_nested_and_second_learn_it = with_nested_and_second_learn_it.replace(
        "**NOTEBOOK**",
        "<toggle>\nExplore\n\n**VIDEO**\n\n**Block Title:** Living Water\n\n"
        "**Instructions:** Watch Elder Uchtdorf describe steady discipleship.\n\n"
        "**Link:** https://media2.ldscdn.org/assets/general-conference/living-water.mp4\n"
        "</toggle>\n\n**NOTEBOOK**",
        1,
    )
    blocks["reason_relate_module"] = SentinelBlock(
        "reason_relate_module", "lesson", with_nested_and_second_learn_it
    )
    verdict = _verdict(blocks)
    assert verdict.passed, codes(verdict)


# =========================================================================
# # Reason & Relate heading, toggle order, and retired toggles
# =========================================================================
def test_missing_reason_relate_heading_is_refused():
    blocks = _fake_stage_1_2_blocks()
    blocks["reason_relate_module"] = SentinelBlock(
        "reason_relate_module",
        "lesson",
        blocks["reason_relate_module"].payload.replace("# Reason & Relate", "## Gospel Bridge", 1),
    )
    verdict = _verdict(blocks)
    assert error_codes(verdict) == ["missing_reason_relate_heading"]


def test_missing_reason_relate_block_when_faith_hooks_present_is_refused():
    blocks = _fake_stage_1_2_blocks()
    blocks.pop("reason_relate_module")
    verdict = _verdict(blocks)
    assert "reason_relate_missing" in error_codes(verdict)


def test_missing_faith_hooks_block_when_reason_relate_present_is_refused():
    blocks = _fake_stage_1_2_blocks()
    blocks.pop("faith_hooks")
    verdict = _verdict(blocks)
    assert "faith_hooks_missing" in error_codes(verdict)


def test_wrong_toggle_order_is_refused():
    blocks = _fake_stage_1_2_blocks()
    # Swap Learn It and Apply It so order becomes Bridge -> Apply It -> Learn It
    bad_module = """# Reason & Relate

<toggle>
Bridge

**Bridge Statement:** Consistent daily care shapes rock and character alike.

**Instructions:** Weave faith connections throughout the lesson as appropriate (the Faith Hook’s recommended block is one helpful option). Use the Apply It activities to build understanding of the principle and strengthen students' relationship with Christ. Leading with the Spirit, invite active group discussion and bear your own witness of Gospel truth.
</toggle>

<toggle>
Apply It

**DISCUSSION**

**Block Title:** Steadiness in Daily Practice

**Expand Learning:** Alma 32:21 teaches faith as a seed. When have small choices helped you grow?
</toggle>

<toggle>
Learn It

**Audience:** Student

**Link:**

**Transcript:**

Consider how water shapes stone one drop at a time.
</toggle>
"""
    blocks["reason_relate_module"] = SentinelBlock("reason_relate_module", "lesson", bad_module)
    # Point faith_hooks at the DISCUSSION block above so only toggle_order fires
    blocks["faith_hooks"] = SentinelBlock(
        "faith_hooks",
        "lesson",
        blocks["faith_hooks"].payload.replace(
            blocks["faith_hooks"].payload.split("**Recommended Block:**")[1].splitlines()[0].strip(),
            "DISCUSSION: Steadiness in Daily Practice",
        ),
    )
    verdict = _verdict(blocks)
    assert error_codes(verdict) == ["toggle_order"]


@pytest.mark.parametrize("retired", ["Sources", "Media", "Prompts"])
def test_retired_reason_relate_toggles_are_refused(retired):
    blocks = _fake_stage_1_2_blocks()
    injected = blocks["reason_relate_module"].payload + (
        f"\n<toggle>\n{retired}\n\n**Title:** Legacy toggle\n</toggle>\n"
    )
    blocks["reason_relate_module"] = SentinelBlock("reason_relate_module", "lesson", injected)
    verdict = _verdict(blocks)
    assert error_codes(verdict) == ["retired_toggle"]
    assert retired in one_message(verdict, "retired_toggle")


# =========================================================================
# Curated real sources: count 3-6, max 2 per type, no whole chapter, no history.com
# =========================================================================
def test_fewer_than_three_sources_is_refused():
    blocks = _fake_stage_1_2_blocks()
    data = json.loads(blocks["reason_relate_sources"].payload)
    data["sources"] = data["sources"][:2]
    blocks["reason_relate_sources"] = SentinelBlock(
        "reason_relate_sources", "json", json.dumps(data)
    )
    verdict = _verdict(blocks)
    assert error_codes(verdict) == ["source_count"]


def test_more_than_six_sources_is_refused():
    blocks = _fake_stage_1_2_blocks()
    sources = [
        {"id": "S1", "type": "SCRIPTURE", "reference": "2 Nephi 28:30", "url": "https://www.churchofjesuschrist.org/study/scriptures/bofm/2-ne/28?lang=eng&id=p30#p30"},
        {"id": "S2", "type": "SCRIPTURE", "reference": "Alma 32:21", "url": "https://www.churchofjesuschrist.org/study/scriptures/bofm/alma/32?lang=eng&id=p21#p21"},
        {"id": "S3", "type": "QUOTE", "reference": "Dieter F. Uchtdorf, Of Things That Matter Most", "url": "https://www.churchofjesuschrist.org/study/general-conference/2010/10/of-things-that-matter-most?lang=eng"},
        {"id": "S4", "type": "QUOTE", "reference": "Russell M. Nelson, The Power of Spiritual Momentum", "url": "https://www.churchofjesuschrist.org/study/general-conference/2022/04/47nelson?lang=eng"},
        {"id": "S5", "type": "VIDEO", "title": "Patterns of Light", "url": "https://media2.ldscdn.org/assets/youth/patterns-of-light.mp4"},
        {"id": "S6", "type": "IMAGE", "title": "Grand Canyon Strata", "url": "https://www.nps.gov/grca/strata.jpg"},
        {"id": "S7", "type": "OTHER", "title": "How Firm a Foundation", "url": "https://www.churchofjesuschrist.org/music/library/hymns/how-firm-a-foundation?lang=eng"},
    ]
    blocks["reason_relate_sources"] = SentinelBlock(
        "reason_relate_sources", "json", json.dumps({"version": 1, "sources": sources})
    )
    verdict = _verdict(blocks)
    assert error_codes(verdict) == ["source_count"]


def test_more_than_two_sources_of_one_type_is_refused():
    blocks = _fake_stage_1_2_blocks()
    sources = [
        {"id": "S1", "type": "SCRIPTURE", "reference": "2 Nephi 28:30", "url": "https://www.churchofjesuschrist.org/study/scriptures/bofm/2-ne/28?lang=eng&id=p30#p30"},
        {"id": "S2", "type": "SCRIPTURE", "reference": "Alma 32:21", "url": "https://www.churchofjesuschrist.org/study/scriptures/bofm/alma/32?lang=eng&id=p21#p21"},
        {"id": "S3", "type": "SCRIPTURE", "reference": "Mosiah 4:27", "url": "https://www.churchofjesuschrist.org/study/scriptures/bofm/mosiah/4?lang=eng&id=p27#p27"},
        {"id": "S4", "type": "QUOTE", "reference": "Dieter F. Uchtdorf, Of Things That Matter Most", "url": "https://www.churchofjesuschrist.org/study/general-conference/2010/10/of-things-that-matter-most?lang=eng"},
    ]
    blocks["reason_relate_sources"] = SentinelBlock(
        "reason_relate_sources", "json", json.dumps({"version": 1, "sources": sources})
    )
    verdict = _verdict(blocks)
    assert error_codes(verdict) == ["source_type_cap"]


def test_unknown_source_type_is_refused():
    blocks = _fake_stage_1_2_blocks()
    data = json.loads(blocks["reason_relate_sources"].payload)
    data["sources"][0]["type"] = "BLOG_POST"
    blocks["reason_relate_sources"] = SentinelBlock(
        "reason_relate_sources", "json", json.dumps(data)
    )
    verdict = _verdict(blocks)
    assert error_codes(verdict) == ["source_type_unknown"]


def test_unreadable_sources_json_is_refused():
    blocks = _fake_stage_1_2_blocks()
    blocks["reason_relate_sources"] = SentinelBlock(
        "reason_relate_sources", "json", "not valid json"
    )
    verdict = _verdict(blocks)
    assert error_codes(verdict) == ["sources_unreadable"]


@pytest.mark.parametrize("chapter_ref", ["Alma 32", "Matthew 5", "Doctrine and Covenants 88", "1 Nephi Chapter 3"])
def test_whole_scripture_chapter_is_refused(chapter_ref):
    blocks = _fake_stage_1_2_blocks()
    data = json.loads(blocks["reason_relate_sources"].payload)
    data["sources"][0] = {
        "id": "S1",
        "type": "SCRIPTURE",
        "reference": chapter_ref,
        "url": "https://www.churchofjesuschrist.org/study/scriptures",
    }
    blocks["reason_relate_sources"] = SentinelBlock(
        "reason_relate_sources", "json", json.dumps(data)
    )
    verdict = _verdict(blocks)
    assert "whole_scripture_chapter" in error_codes(verdict)


def test_whole_scripture_chapter_disguised_as_other_or_in_module_is_refused():
    blocks = _fake_stage_1_2_blocks()
    blocks["reason_relate_module"] = SentinelBlock(
        "reason_relate_module",
        "lesson",
        blocks["reason_relate_module"].payload + "\nRead all of Alma 32 together.\n",
    )
    verdict = _verdict(blocks)
    assert error_codes(verdict) == ["whole_scripture_chapter"]


def test_history_dot_com_is_refused():
    for banned_url in (
        "https://history.com/topics/landmarks/grand-canyon",
        "https://www.history.com/topics/landmarks/grand-canyon",
        "https://watch.history.com/shows/the-earth",
    ):
        blocks = _fake_stage_1_2_blocks()
        data = json.loads(blocks["reason_relate_sources"].payload)
        data["sources"][-1]["url"] = banned_url
        blocks["reason_relate_sources"] = SentinelBlock(
            "reason_relate_sources", "json", json.dumps(data)
        )
        verdict = _verdict(blocks)
        assert error_codes(verdict) == ["forbidden_source_domain"], banned_url
        assert "history.com" in one_message(verdict, "forbidden_source_domain").lower()


def test_domains_merely_ending_in_history_dot_com_are_not_falsely_refused():
    for safe_url in (
        "https://naturalhistory.com/features/grand-canyon-strata",
        "https://www.worldhistory.com/articles/ancient-maps",
        "https://oralhistory.com/collections/canyon-expeditions",
    ):
        blocks = _fake_stage_1_2_blocks()
        data = json.loads(blocks["reason_relate_sources"].payload)
        data["sources"][-1]["url"] = safe_url
        blocks["reason_relate_sources"] = SentinelBlock(
            "reason_relate_sources", "json", json.dumps(data)
        )
        verdict = _verdict(blocks)
        assert verdict.passed, (safe_url, [f.message for f in verdict.errors])


# =========================================================================
# Research FAITH HOOK blocks (Check It + Apply It) and Recommended Block resolution
# =========================================================================
def test_missing_check_it_faith_hook_is_refused():
    blocks = _fake_stage_1_2_blocks()
    only_apply_it = """<toggle>
Apply It

**FAITH HOOK**

**Prompt:** How does Learn It 2 help you apply steady faith in your choices?

**Recommended Block:** DISCUSSION: Steadiness in Daily Practice
</toggle>
"""
    blocks["faith_hooks"] = SentinelBlock("faith_hooks", "lesson", only_apply_it)
    verdict = _verdict(blocks)
    assert error_codes(verdict) == ["faith_hook_missing"]
    assert "Check It" in one_message(verdict, "faith_hook_missing")


def test_missing_prompt_in_faith_hook_is_refused():
    blocks = _fake_stage_1_2_blocks()
    no_prompt = blocks["faith_hooks"].payload.replace("**Prompt:**", "**Notes:**", 1)
    blocks["faith_hooks"] = SentinelBlock("faith_hooks", "lesson", no_prompt)
    verdict = _verdict(blocks)
    assert error_codes(verdict) == ["faith_hook_prompt_missing"]


def test_missing_recommended_block_on_apply_it_faith_hook_is_refused():
    blocks = _fake_stage_1_2_blocks()
    lines = [
        line
        for line in blocks["faith_hooks"].payload.splitlines()
        if "Recommended Block:" not in line
    ]
    blocks["faith_hooks"] = SentinelBlock("faith_hooks", "lesson", "\n".join(lines) + "\n")
    verdict = _verdict(blocks)
    assert error_codes(verdict) == ["recommended_block_missing"]


def test_recommended_block_naming_nonexistent_apply_it_block_is_refused():
    blocks = _fake_stage_1_2_blocks()
    bad_ref = blocks["faith_hooks"].payload.replace(
        "DISCUSSION: Steadiness in Daily Practice",
        "DISCUSSION: Nonexistent Block Title",
    )
    blocks["faith_hooks"] = SentinelBlock("faith_hooks", "lesson", bad_ref)
    verdict = _verdict(blocks)
    assert error_codes(verdict) == ["recommended_block_unresolved"]


def test_apply_it_block_missing_block_title_is_refused():
    blocks = _fake_stage_1_2_blocks()
    stripped = blocks["reason_relate_module"].payload.replace(
        "**Block Title:** Quiet Observation\n\n", "", 1
    )
    blocks["reason_relate_module"] = SentinelBlock("reason_relate_module", "lesson", stripped)
    verdict = _verdict(blocks)
    assert error_codes(verdict) == ["apply_it_block_title_missing"]


def test_heading_style_toggles_and_following_h1_section_pass():
    blocks = _fake_stage_1_2_blocks()
    heading_module = """# Reason & Relate

## Bridge

**Bridge Statement:** Consistent daily care shapes rock and character alike.

## Learn It

**Audience:** Student

**Transcript:**

Steady steps build lasting strength.

## Apply It

**DISCUSSION**

**Block Title:** Steadiness in Daily Practice

**Expand Learning:** In 2 Nephi 28:30, truth comes line upon line.

# Record

**Project**
"""
    heading_hooks = """## Check It

**FAITH HOOK**

**Prompt:** How do small steps build strength?

## Apply It

**FAITH HOOK**

**Prompt:** Where can you apply patience today?

**Recommended Block:** DISCUSSION: Steadiness in Daily Practice
"""
    blocks["reason_relate_module"] = SentinelBlock(
        "reason_relate_module", "lesson", heading_module
    )
    blocks["faith_hooks"] = SentinelBlock("faith_hooks", "lesson", heading_hooks)
    verdict = _verdict(blocks)
    assert verdict.passed, codes(verdict)


def test_module_missing_apply_it_toggle_reports_toggle_order():
    blocks = _fake_stage_1_2_blocks()
    no_apply = """# Reason & Relate

<toggle>
Bridge

**Bridge Statement:** Steady care.
</toggle>

<toggle>
Learn It

**Audience:** Student
</toggle>
"""
    blocks["reason_relate_module"] = SentinelBlock("reason_relate_module", "lesson", no_apply)
    verdict = _verdict(blocks)
    assert error_codes(verdict) == ["toggle_order"]


def test_whole_scripture_chapter_under_other_source_type_is_refused():
    blocks = _fake_stage_1_2_blocks()
    data = json.loads(blocks["reason_relate_sources"].payload)
    data["sources"][-1] = {
        "id": "S3",
        "type": "OTHER",
        "title": "Alma 32",
        "url": "https://www.churchofjesuschrist.org/study/scriptures",
    }
    blocks["reason_relate_sources"] = SentinelBlock(
        "reason_relate_sources", "json", json.dumps(data)
    )
    verdict = _verdict(blocks)
    assert error_codes(verdict) == ["whole_scripture_chapter"]


def test_sources_accepts_top_level_list_and_refuses_object_without_list():
    blocks = _fake_stage_1_2_blocks()
    raw_list = json.loads(blocks["reason_relate_sources"].payload)["sources"]
    blocks["reason_relate_sources"] = SentinelBlock(
        "reason_relate_sources", "json", json.dumps(raw_list)
    )
    assert _verdict(blocks).passed

    blocks["reason_relate_sources"] = SentinelBlock(
        "reason_relate_sources", "json", json.dumps({"version": 1})
    )
    assert error_codes(_verdict(blocks)) == ["sources_unreadable"]

    blocks.pop("reason_relate_sources")
    assert error_codes(_verdict(blocks)) == ["sources_missing"]


def test_recommended_block_without_type_colon_format_is_refused():
    blocks = _fake_stage_1_2_blocks()
    no_colon = blocks["faith_hooks"].payload.replace(
        "DISCUSSION: Steadiness in Daily Practice",
        "Steadiness in Daily Practice",
    )
    blocks["faith_hooks"] = SentinelBlock("faith_hooks", "lesson", no_colon)
    verdict = _verdict(blocks)
    assert error_codes(verdict) == ["recommended_block_unresolved"]


def test_lesson_template_markdown_bullet_toggles_and_nested_explore_pass():
    blocks = _fake_stage_1_2_blocks()
    bullet_module = """# Reason & Relate

- Bridge
  **Bridge Statement:** Consistent daily care shapes rock and character alike.

  **Instructions:** Weave faith connections throughout the lesson as appropriate (the Faith Hook’s recommended block is one helpful option). Use the Apply It activities to build understanding of the principle and strengthen students' relationship with Christ. Leading with the Spirit, invite active group discussion and bear your own witness of Gospel truth.
- Learn It
  **Audience:** Student

  **Link:**

  **Transcript:**

  Steady choices shape character over time.
- Apply It
  **DISCUSSION**

  **Block Title:** Steadiness in Daily Practice

  **Expand Learning:** In 2 Nephi 28:30, truth comes line upon line.

  - **Explore**
    **VIDEO**

    **Block Title:** Living Water

    **Instructions:** Watch how small habits build spiritual momentum.

    **Link:** https://media2.ldscdn.org/assets/youth/living-water.mp4

  **NOTEBOOK**

  **Block Title:** Quiet Observation

  **Prompt:** Record one step you will take this week.
- Learn It
  **Audience:** Student

  **Link:**

  **Transcript:**

  Close with what stood out to you.
"""
    bullet_hooks = """- Check It
  **FAITH HOOK**

  **Prompt:** Consider how small forces reshape stone in Learn It 1.
- Apply It
  **FAITH HOOK**

  **Prompt:** How does Learn It 2 connect to steady discipleship?

  **Recommended Block:** *DISCUSSION: Steadiness in Daily Practice*
"""
    blocks["reason_relate_module"] = SentinelBlock(
        "reason_relate_module", "lesson", bullet_module
    )
    blocks["faith_hooks"] = SentinelBlock("faith_hooks", "lesson", bullet_hooks)
    verdict = _verdict(blocks)
    assert verdict.passed, codes(verdict)

    # Retired toggle in bullet mode is still caught
    with_retired = bullet_module + "- Sources\n  **SCRIPTURE**\n"
    blocks["reason_relate_module"] = SentinelBlock(
        "reason_relate_module", "lesson", with_retired
    )
    assert error_codes(_verdict(blocks)) == ["retired_toggle"]


def test_mixed_heading_toggles_with_nested_toggle_tag_pass():
    blocks = _fake_stage_1_2_blocks()
    mixed_module = """# Reason & Relate

## Bridge

**Bridge Statement:** Consistent daily care shapes rock and character alike.

## Learn It

**Audience:** Student

**Transcript:**

Steady steps build lasting strength.

## Apply It

**DISCUSSION**

**Block Title:** Steadiness in Daily Practice

**Expand Learning:** In 2 Nephi 28:30, truth comes line upon line.

<toggle>
Explore

**VIDEO**

**Block Title:** Living Water

**Instructions:** Watch how steady effort builds faith.

**Link:** https://media2.ldscdn.org/assets/youth/living-water.mp4
</toggle>
"""
    blocks["reason_relate_module"] = SentinelBlock("reason_relate_module", "lesson", mixed_module)
    verdict = _verdict(blocks)
    assert verdict.passed, codes(verdict)

    nested_retired = mixed_module.replace("<toggle>\nExplore", "<toggle>\nPrompts")
    blocks["reason_relate_module"] = SentinelBlock(
        "reason_relate_module", "lesson", nested_retired
    )
    assert error_codes(_verdict(blocks)) == ["retired_toggle"]


@pytest.mark.parametrize(
    "prose_line",
    [
        "**Instructions:** Mark 1 step you want to practice this week.",
        "Numbers 1–3 show the pattern clearly on the chart.",
        "Water Acts 2 ways when heated and cooled.",
        "Job 1 is to observe carefully before speaking.",
        "Each group Judges 2 examples from daily life.",
    ],
)
def test_english_homograph_words_in_prose_do_not_false_positive_whole_chapter(prose_line):
    blocks = _fake_stage_1_2_blocks()
    blocks["reason_relate_module"] = SentinelBlock(
        "reason_relate_module",
        "lesson",
        blocks["reason_relate_module"].payload + f"\n{prose_line}\n",
    )
    verdict = _verdict(blocks)
    assert verdict.passed, (prose_line, codes(verdict))


def test_scripture_context_homograph_book_still_flags_whole_chapter():
    blocks = _fake_stage_1_2_blocks()
    blocks["reason_relate_module"] = SentinelBlock(
        "reason_relate_module",
        "lesson",
        blocks["reason_relate_module"].payload + "\nRead all of Mark 4 together as a class.\n",
    )
    assert error_codes(_verdict(blocks)) == ["whole_scripture_chapter"]
