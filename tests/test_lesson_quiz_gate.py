"""Stage 4 LessonQuizDistributionGate & LessonQuizFormatGate tests (Dec 17 spec + LMS parser)."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
import yaml
from conftest import REGISTRY_PATH
from gate_helpers import codes, context, error_codes, one_message

from lesson_engine.gates.lesson_quiz import (
    FORMAT_GATE_ID,
    GATE_ID,
    QUIZ_BANK_BLOCK,
    LessonQuizDistributionGate,
    LessonQuizFormatGate,
)
from lesson_engine.generators import FakeGenerator, GenerationRequest, HarnessTools
from lesson_engine.sentinels import SentinelBlock, SentinelSpec, parse_sentinel_blocks

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_4 = "stage-4-skill-4"


def _normalised(text: str) -> str:
    return " ".join(text.replace("*", "").replace("`", "").split())


def _quiz_config_quotes() -> list[tuple[str, str, str]]:
    data = yaml.safe_load((REGISTRY_PATH / "gate_config" / "lesson_quiz.yaml").read_text())
    found: list[tuple[str, str, str]] = []

    def walk(node: Any, where: str = "", inherited_file: str = "") -> None:
        if isinstance(node, Mapping):
            current_file = str(node.get("file") or inherited_file)
            if "source" in node and isinstance(node["source"], Mapping):
                current_file = str(node["source"].get("file") or current_file)
            if "quote" in node and current_file:
                found.append((where, current_file, str(node["quote"])))
            for key, value in node.items():
                if key != "quote":
                    walk(value, f"{where}.{key}" if where else str(key), current_file)
        elif isinstance(node, list):
            for idx, value in enumerate(node):
                walk(value, f"{where}[{idx}]", inherited_file)

    walk(data)
    return found


def quiz_payload(phase: str = "2") -> dict[str, Any]:
    result = FakeGenerator().run(
        GenerationRequest(
            step_id=SKILL_4,
            instructions="write quiz bank",
            expected_sentinels=(SentinelSpec(name=QUIZ_BANK_BLOCK, type="json"),),
            context={"lesson_id": "u01-l03", "unit": "unit-1", "phase": phase},
        ),
        HarnessTools(),
    )
    return json.loads(parse_sentinel_blocks(result.text)[QUIZ_BANK_BLOCK].payload)


def quiz_context(payload: Mapping[str, Any], phase: str = "2", *, page: str = ""):
    raw = json.dumps(payload, indent=2)
    return context(
        {QUIZ_BANK_BLOCK: SentinelBlock(QUIZ_BANK_BLOCK, "json", raw)},
        phase=phase,
        step_id=SKILL_4,
        raw_output=page or raw,
    )


def distribution_verdict(payload: Mapping[str, Any], phase: str = "2"):
    return LessonQuizDistributionGate().evaluate(quiz_context(payload, phase))


def format_verdict(payload: Mapping[str, Any], phase: str = "2", *, page: str = ""):
    return LessonQuizFormatGate().evaluate(quiz_context(payload, phase, page=page))


def first_of(payload: Mapping[str, Any], kind: str) -> dict[str, Any]:
    return next(item for item in payload["options"] if item["type"] == kind)


# =========================================================================
# Config citations & gate registration
# =========================================================================
@pytest.mark.parametrize(
    ("where", "file", "quote"),
    _quiz_config_quotes(),
    ids=[w for w, _, _ in _quiz_config_quotes()],
)
def test_every_lesson_quiz_quote_including_table_rows_matches_spec(where, file, quote):
    page = _normalised((REPO_ROOT / file).read_text(encoding="utf-8"))
    position = 0
    for fragment in (f.strip() for f in quote.split("...")):
        if not fragment:
            continue
        found = page.find(_normalised(fragment), position)
        assert found >= 0, (where, fragment)
        position = found + len(_normalised(fragment))


def test_gate_ids_and_non_quiz_stage_skip():
    assert LessonQuizDistributionGate().gate_id == GATE_ID == "lesson_quiz_distribution"
    assert LessonQuizFormatGate().gate_id == FORMAT_GATE_ID == "lesson_quiz_format"

    ctx = context(
        {"learn_it_script": SentinelBlock("learn_it_script", "script", "Hello.")},
        phase="1",
        step_id="stage-1-skill-1",
    )
    assert LessonQuizDistributionGate().evaluate(ctx).metadata["checked"] is False
    assert LessonQuizFormatGate().evaluate(ctx).metadata["checked"] is False


# =========================================================================
# Phase 1 immediate refusal
# =========================================================================
@pytest.mark.parametrize(
    "bank",
    [
        {"version": 1, "options": []},
        {"version": 1, "options": [{"id": "Q1", "number": 1, "type": "True / False", "band": "Research", "body": "1. Test.\n**Answer:** True\n**Explanation:** Reteaches."}]},
    ],
)
def test_phase_one_is_refused_immediately_by_both_gates(bank):
    dist = distribution_verdict(bank, "1")
    fmt = format_verdict(bank, "1")

    assert not dist.passed
    assert error_codes(dist) == ["phase_1_has_no_quiz"]
    assert not fmt.passed
    assert error_codes(fmt) == ["phase_1_has_no_quiz"]


# =========================================================================
# Phase 2 (10 items) and Phase 3 (16 items) distributions & scenarios
# =========================================================================
@pytest.mark.parametrize(
    ("phase", "total", "by_type"),
    [
        ("2", 10, {"True / False": 2, "Multiple Choice": 3, "Matching": 3, "Sequencing": 2}),
        ("3", 16, {"True / False": 4, "Multiple Choice": 4, "Matching": 4, "Sequencing": 4}),
    ],
)
def test_fake_quiz_bank_passes_both_gates_at_exact_dec_17_distributions(phase, total, by_type):
    payload = quiz_payload(phase)
    assert len(payload["options"]) == total
    counts: dict[str, int] = {}
    for item in payload["options"]:
        counts[item["type"]] = counts.get(item["type"], 0) + 1
    assert counts == by_type

    dist = distribution_verdict(payload, phase)
    fmt = format_verdict(payload, phase)
    assert dist.passed, codes(dist)
    assert fmt.passed, codes(fmt)


def test_phase_two_requires_at_least_one_scenario_mc():
    payload = quiz_payload("2")
    mcs = [i for i in payload["options"] if i["type"] == "Multiple Choice"]
    for item in mcs:
        item.pop("scenario", None)
    assert "scenario_items_missing" in error_codes(distribution_verdict(payload, "2"))

    mcs[0]["scenario"] = True
    assert distribution_verdict(payload, "2").passed


def test_phase_three_requires_at_least_two_scenario_mcs():
    payload = quiz_payload("3")
    mcs = [i for i in payload["options"] if i["type"] == "Multiple Choice"]
    for item in mcs:
        item.pop("scenario", None)
    mcs[0]["scenario"] = True
    assert "scenario_items_missing" in error_codes(distribution_verdict(payload, "3"))

    mcs[1]["scenario"] = True
    assert distribution_verdict(payload, "3").passed


def test_fill_in_the_blank_item_is_rejected_with_forbidden_question_type():
    payload = quiz_payload("3")
    payload["options"][-1] = {
        "id": "Q16",
        "number": 16,
        "type": "Fill in the Blank",
        "band": "Research",
        "body": "16. Water turns to vapor during __.\n**Answer:** evaporation\n**Explanation:** Heat turns liquid water into vapor.",
    }
    dist = distribution_verdict(payload, "3")
    fmt = format_verdict(payload, "3")
    assert "forbidden_question_type" in error_codes(dist)
    assert "forbidden_question_type" in error_codes(fmt)


def test_fill_in_the_blank_section_header_is_rejected_with_forbidden_question_type():
    payload = quiz_payload("2")
    page = "## Lesson Quiz\nBlueprint: Phase 2\n\n### Research\n\n### Fill in the Blank\n"
    fmt = format_verdict(payload, "2", page=page)
    assert "forbidden_question_type" in error_codes(fmt)


def test_unknown_question_type_emits_quiz_type_unknown():
    payload = quiz_payload("2")
    payload["options"][0]["type"] = "Short Answer"
    assert "quiz_type_unknown" in error_codes(distribution_verdict(payload, "2"))


# =========================================================================
# LMS NotionLessonParser / QuizAuthoringParser format rules
# =========================================================================
@pytest.mark.parametrize(
    "bad_subheader",
    ["True / False", "**True / False**", "## True / False", "*True / False*"],
)
def test_plain_or_bold_question_section_subheader_in_bank_is_refused(bad_subheader):
    payload = quiz_payload("2")
    payload["section_headings"] = [
        bad_subheader if h == "### True / False" else h for h in payload["section_headings"]
    ]
    verdict = format_verdict(payload, "2")
    assert "unheaded_question_section" in error_codes(verdict)
    assert one_message(verdict, "unheaded_question_section")


def test_missing_question_type_h3_subheader_is_refused():
    payload = quiz_payload("2")
    payload["section_headings"] = [h for h in payload["section_headings"] if "Matching" not in h]
    verdict = format_verdict(payload, "2")
    assert error_codes(verdict) == ["unheaded_question_section"]


def test_rendered_page_with_bold_or_unheaded_question_sections_is_refused():
    payload = quiz_payload("2")
    bold_page = (
        "## Lesson Quiz\nBlueprint: Phase 2\n\n### Research\n\n"
        "**True / False**\n\n1. Statement.\n"
    )
    assert "unheaded_question_section" in error_codes(format_verdict(payload, "2", page=bold_page))

    unheaded_page = (
        "## Lesson Quiz\nBlueprint: Phase 2\n\n### Research\n\n"
        "1. Statement with no question-type Heading 3.\n"
    )
    assert "unheaded_question_section" in error_codes(
        format_verdict(payload, "2", page=unheaded_page)
    )


def test_rendered_page_with_proper_h3_subheaders_passes():
    payload = quiz_payload("2")
    good_page = (
        "## Lesson Quiz\nBlueprint: Phase 2\n\n### Research\n\n"
        "### True / False\n1. First.\n\n"
        "### Multiple Choice\n3. Third.\n\n"
        "### Matching\n6. Sixth.\n\n"
        "### Sequencing\n9. Ninth.\n"
    )
    verdict = format_verdict(payload, "2", page=good_page)
    assert verdict.passed, codes(verdict)


def test_matching_requires_ascii_arrow_syntax():
    payload = quiz_payload("2")
    item = first_of(payload, "Matching")
    unicode_prompts = item["body"].replace("-> ?", "→ ?")
    item["body"] = unicode_prompts
    assert "matching_prompts" in error_codes(format_verdict(payload, "2"))

    payload2 = quiz_payload("2")
    item2 = first_of(payload2, "Matching")
    lines = [
        line.replace("->", "→") if line.lstrip().startswith("**Answer:**") else line
        for line in item2["body"].splitlines()
    ]
    item2["body"] = "\n".join(lines)
    assert "matching_pair" in error_codes(format_verdict(payload2, "2"))


def test_sequencing_requires_ascii_arrow_in_answer_and_scrambled_bullets():
    payload = quiz_payload("2")
    item = first_of(payload, "Sequencing")
    semicolon_answer = "\n".join(
        line.replace(" -> ", "; ") if line.lstrip().startswith("**Answer:**") else line
        for line in item["body"].splitlines()
    )
    item["body"] = semicolon_answer
    assert error_codes(format_verdict(payload, "2")) == ["sequencing_arrow"]

    payload2 = quiz_payload("2")
    seq = first_of(payload2, "Sequencing")
    keyed = [
        part.strip()
        for part in next(
            line for line in seq["body"].splitlines() if line.lstrip().startswith("**Answer:**")
        )
        .split("**Answer:**", 1)[1]
        .split("->")
    ]
    non_bullets = [line for line in seq["body"].splitlines() if not line.lstrip().startswith("- ")]
    seq["body"] = "\n".join([non_bullets[0], *[f"- {step}" for step in keyed], *non_bullets[1:]])
    assert error_codes(format_verdict(payload2, "2")) == ["sequencing_not_scrambled"]


@pytest.mark.parametrize(
    ("kind", "appended"),
    [
        ("True / False", " — Because the segment showed heat rising."),
        ("Multiple Choice", " — Because that instrument reads volume."),
        ("Sequencing", " — Heat warms the water before vapor rises."),
    ],
)
def test_explanation_appended_via_em_dash_onto_answer_is_refused(kind, appended):
    payload = quiz_payload("2")
    item = first_of(payload, kind)
    item["body"] = "\n".join(
        (line + appended) if line.lstrip().startswith("**Answer:**") else line
        for line in item["body"].splitlines()
    )
    verdict = format_verdict(payload, "2")
    assert "answer_appended_explanation" in error_codes(verdict)


def test_explanation_must_stand_directly_after_answer_allowing_p_wrappers():
    # Valid with <p> wrappers between Answer and Explanation
    payload = quiz_payload("2")
    item = payload["options"][0]
    stem = item["body"].splitlines()[0]
    item["body"] = (
        f"{stem}\n"
        "   <p>\n   **Answer:** True\n   </p>\n\n"
        "   <p>\n   **Explanation:** Heat drove the measured value higher across the trial.\n   </p>"
    )
    assert format_verdict(payload, "2").passed, codes(format_verdict(payload, "2"))

    # Invalid when another field sits between Answer and Explanation
    interleaved = (
        f"{stem}\n"
        "**Answer:** True\n"
        "**Points:** 1\n"
        "**Explanation:** Heat drove the measured value higher across the trial."
    )
    item["body"] = interleaved
    assert error_codes(format_verdict(payload, "2")) == ["explanation_not_direct"]


def test_base_json_and_skill_md_document_band_and_section_headings(registry):
    step = registry.lookup(SKILL_4, "2", "standard")
    desc = step.output_contract.spec_for(QUIZ_BANK_BLOCK).description
    assert "band_heading" in desc
    assert "section_headings" in desc

    skill_md = (REPO_ROOT / "specs/skills/stage-4/skill-4/SKILL.md").read_text(encoding="utf-8")
    harness_binding = skill_md.split("\n---\n", 1)[0]
    assert "band_heading" in harness_binding
    assert "section_headings" in harness_binding


def test_h3_question_type_subheaders_inside_item_bodies_satisfy_gate_and_missing_names_field():
    payload = quiz_payload("2")
    payload.pop("section_headings", None)
    payload.pop("band_heading", None)

    # Without top-level section_headings OR H3 lines in item bodies, the error names section_headings
    missing = format_verdict(payload, "2")
    assert error_codes(missing) == ["unheaded_question_section"]
    msg = one_message(missing, "unheaded_question_section")
    assert "section_headings" in msg

    # Adding `### <Question Type>` on the first item of each type (repair / post-selection shape) passes
    seen: set[str] = set()
    for item in payload["options"]:
        kind = item["type"]
        if kind not in seen:
            seen.add(kind)
            item["body"] = f"### {kind}\n{item['body']}"
    repaired = format_verdict(payload, "2")
    assert repaired.passed, codes(repaired)


def test_lesson_quiz_options_sentinel_name_is_accepted_by_both_gates():
    payload = quiz_payload("2")
    raw = json.dumps(payload, indent=2)
    ctx = context(
        {"lesson_quiz_options": SentinelBlock("lesson_quiz_options", "json", raw)},
        phase="2",
        step_id=SKILL_4,
        raw_output=raw,
    )
    dist = LessonQuizDistributionGate().evaluate(ctx)
    fmt = LessonQuizFormatGate().evaluate(ctx)
    assert dist.metadata["checked"] is True
    assert fmt.metadata["checked"] is True
    assert dist.passed, codes(dist)
    assert fmt.passed, codes(fmt)


def test_em_dashes_inside_valid_matching_choices_and_sequencing_steps_pass():
    payload = quiz_payload("2")

    matching = first_of(payload, "Matching")
    matching["body"] = (
        f"{matching['number']}. Match each boundary to its motion.\n"
        "- Divergent -> ?\n"
        "- Convergent -> ?\n"
        "- Transform -> ?\n"
        "- Subduction -> ?\n"
        "**Choices:** Rift — plates move apart · Collision — plates push together · "
        "Fault — plates slide past · Trench — one plate sinks\n"
        "**Answer:** Divergent -> Rift — plates move apart; "
        "Convergent -> Collision — plates push together; "
        "Transform -> Fault — plates slide past; "
        "Subduction -> Trench — one plate sinks\n"
        "**Explanation:** Each boundary is defined by the direction the plates move."
    )

    seq = first_of(payload, "Sequencing")
    steps = (
        "Sun warms water — evaporation begins",
        "Vapor rises — air cools aloft",
        "Droplets condense — clouds thicken",
        "Precipitation falls — runoff returns",
    )
    shown = [steps[2], steps[3], steps[0], steps[1]]
    seq["body"] = "\n".join(
        [
            f"{seq['number']}. Order the stages of the cycle.",
            *[f"- {s}" for s in shown],
            "**Answer:** " + " -> ".join(steps),
            "**Explanation:** Heating evaporates water before cooling condenses it into rain.",
        ]
    )

    verdict = format_verdict(payload, "2")
    assert verdict.passed, codes(verdict)


def test_per_item_section_heading_and_emphasized_body_h3_validation():
    payload = quiz_payload("2")
    payload.pop("section_headings", None)
    payload.pop("band_heading", None)

    for item in payload["options"]:
        item["section_heading"] = f"### {item['type']}"
    assert format_verdict(payload, "2").passed

    payload["options"][0]["section_heading"] = "**True / False**"
    bad_item_h3 = format_verdict(payload, "2")
    assert "unheaded_question_section" in error_codes(bad_item_h3)

    payload["options"][0]["section_heading"] = f"### {payload['options'][0]['type']}"
    payload["options"][0]["body"] = f"### **{payload['options'][0]['type']}**\n{payload['options'][0]['body']}"
    bad_body_h3 = format_verdict(payload, "2")
    assert "unheaded_question_section" in error_codes(bad_body_h3)
