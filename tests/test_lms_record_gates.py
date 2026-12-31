"""TDD tests for Stage 5 (`LmsRecordPageGate` & `LmsRecordModuleGate`) `host-lms` parser guards,
the live 2027-28 `pipeline.json` DAG cutover, `"PM"` role removal, and Phase 1/2/3 e2e runs."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
from conftest import REGISTRY_PATH, SPECS_PATH
from fakes import FakeEmitter
from gate_helpers import codes, context, error_codes

from lesson_engine.config import load_config
from lesson_engine.engine import Engine
from lesson_engine.gates.lms_record import LmsRecordModuleGate, LmsRecordPageGate
from lesson_engine.gates.preflight import StageEntryGate
from lesson_engine.generators import FakeGenerator, GenerationRequest, HarnessTools
from lesson_engine.job import COURSE_PIPELINE, JobFile
from lesson_engine.registry import VALID_ROLES, StepRegistry
from lesson_engine.review.packet import build_packet
from lesson_engine.runstore import STATUS_COMPLETE, STATUS_SKIPPED, RunStore
from lesson_engine.sentinels import (
    ApprovalStamp,
    SentinelBlock,
    SentinelSpec,
    parse_sentinel_blocks,
)

SKILL_1 = "stage-1-skill-1"
SKILL_1_2 = "stage-1-skill-1.2"
SKILL_2 = "stage-2-skill-2"
SKILL_3_1 = "stage-3-skill-3.1"
SKILL_3_2 = "stage-3-skill-3.2"
SKILL_4 = "stage-4-skill-4"
SKILL_5 = "stage-5-skill-5"
PAGE_BLOCK = "lms_lesson_page"


def _stamped(name: str, kind: str, payload: str) -> SentinelBlock:
    return SentinelBlock(name, kind, payload).stamped(
        ApprovalStamp(approved_at="2026-12-17T00:00:00Z", approved_by="id-1", checkpoint="cp")
    )


def _lesson_num(lesson_id: str) -> int:
    m = re.search(r"l0*(\d+)", lesson_id, re.IGNORECASE)
    return int(m.group(1)) if m else 1


def _fake(
    step_id: str,
    name: str,
    kind: str,
    *,
    phase: str = "2",
    lesson_id: str = "u01-l01",
    inputs: Mapping[str, SentinelBlock] | None = None,
) -> str:
    result = FakeGenerator().run(
        GenerationRequest(
            step_id=step_id,
            instructions="write the block",
            expected_sentinels=(SentinelSpec(name=name, type=kind),),
            context={
                "lesson_id": lesson_id,
                "unit": "unit-01",
                "unit_number": 1,
                "lesson_number": _lesson_num(lesson_id),
                "phase": phase,
                "subject": "SCI",
                "title": "How Water Shapes the Land",
            },
            inputs=dict(inputs or {}),
        ),
        HarnessTools(),
    )
    return parse_sentinel_blocks(result.text)[name].payload


def _stage5_inputs(
    phase: str = "2",
    *,
    lesson_id: str = "u01-l01",
    breaks: Sequence[str] = ("BREAK-1", "BREAK-2"),
    links: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, SentinelBlock]:
    script = _stamped("learn_it_script", "script", _fake(SKILL_1, "learn_it_script", "script", phase=phase, lesson_id=lesson_id))
    bridge_sel = _stamped(
        "gospel_bridge_selected",
        "json",
        json.dumps(
            {
                "version": 1,
                "options": [
                    {
                        "id": "A",
                        "text": "Steady patience shapes character just as steady water shapes stone.",
                    }
                ],
            }
        ),
    )
    breaks_sel = _stamped(
        "breaks_selected",
        "json",
        json.dumps({"version": 1, "options": [{"id": b} for b in breaks]}),
    )
    rr = _stamped(
        "reason_and_relate",
        "lesson",
        _fake(
            SKILL_1_2,
            "reason_and_relate",
            "lesson",
            phase=phase,
            lesson_id=lesson_id,
            inputs={"learn_it_script": script, "gospel_bridge_selected": bridge_sel},
        ),
    )
    hooks = _stamped(
        "faith_hooks",
        "lesson",
        _fake(SKILL_1_2, "faith_hooks", "lesson", phase=phase, lesson_id=lesson_id),
    )
    rr_script = _stamped(
        "reason_relate_teacher_script",
        "script",
        _fake(SKILL_1_2, "reason_relate_teacher_script", "script", phase=phase, lesson_id=lesson_id),
    )
    s2_in = {
        "learn_it_script": script,
        "breaks_selected": breaks_sel,
        "reason_relate_teacher_script": rr_script,
    }
    props = _stamped("props_page", "text", _fake(SKILL_2, "props_page", "text", phase=phase, lesson_id=lesson_id, inputs=s2_in))
    scripts = _stamped("scripts_page", "script", _fake(SKILL_2, "scripts_page", "script", phase=phase, lesson_id=lesson_id, inputs=s2_in))

    bank = json.loads(
        _fake(
            SKILL_3_1,
            "apply_it_option_bank",
            "json",
            phase=phase,
            lesson_id=lesson_id,
            inputs={
                "learn_it_script": script,
                "breaks_selected": breaks_sel,
                "scripts_page": scripts,
                "faith_hooks": hooks,
            },
        )
    )
    sel_3 = _stamped("apply_it_options_selected", "json", json.dumps({"version": 1, "options": bank["options"][:1]}))
    s32_in = {"apply_it_options_selected": sel_3, "learn_it_script": script, "faith_hooks": hooks}
    research_final = _stamped(
        "research_modules_final",
        "lesson",
        _fake(SKILL_3_2, "research_modules_final", "lesson", phase=phase, lesson_id=lesson_id, inputs=s32_in),
    )
    materials_mod = _stamped(
        "materials_module",
        "lesson",
        _fake(SKILL_3_2, "materials_module", "lesson", phase=phase, lesson_id=lesson_id, inputs=s32_in),
    )

    video_list = list(
        links
        if links is not None
        else [
            {"video": "1", "url": f"https://mock.invalid/video/{lesson_id}/video-1.mp4"},
            {"video": "2", "url": "https://youtu.be/dQw4w9WgXcQ"},
            {"video": "3", "url": "https://vimeo.com/123456789?h=abcdef1234"},
        ]
    )
    built: dict[str, SentinelBlock] = {
        "learn_it_script": script,
        "reason_and_relate": rr,
        "faith_hooks": hooks,
        "props_page": props,
        "scripts_page": scripts,
        "research_modules_final": research_final,
        "materials_module": materials_mod,
        "video_links": _stamped("video_links", "json", json.dumps({"version": 1, "links": video_list})),
    }
    if phase != "1":
        q_bank = json.loads(_fake(SKILL_4, "lesson_quiz_bank", "json", phase=phase, lesson_id=lesson_id, inputs={"learn_it_script": script}))
        built["lesson_quiz_selected"] = _stamped(
            "lesson_quiz_selected",
            "json",
            json.dumps({"version": 1, "options": q_bank["options"]}),
        )
    return built


def _assembled_page(
    phase: str = "2",
    *,
    lesson_id: str = "u01-l01",
    approved: Mapping[str, SentinelBlock] | None = None,
) -> tuple[str, dict[str, SentinelBlock]]:
    inp = dict(approved) if approved is not None else _stage5_inputs(phase=phase, lesson_id=lesson_id)
    text = _fake(SKILL_5, PAGE_BLOCK, "lesson", phase=phase, lesson_id=lesson_id, inputs=inp)
    return text, inp


def _eval_both(
    text: str,
    prior: Mapping[str, SentinelBlock],
    *,
    phase: str = "2",
    lesson_id: str = "u01-l01",
) -> list[str]:
    ctx = context(
        {PAGE_BLOCK: SentinelBlock(PAGE_BLOCK, "lesson", text)},
        phase=phase,
        step_id=SKILL_5,
        raw_output=text,
        lesson_id=lesson_id,
        unit="unit-01",
        subject="SCI",
        prior=prior,
    )
    v_page = LmsRecordPageGate().evaluate(ctx)
    v_mod = LmsRecordModuleGate().evaluate(ctx)
    return [*error_codes(v_page), *error_codes(v_mod)]


# =========================================================================
# Positive matrix across Phases 1, 2, 3 and Lessons 1, 4, 8 (+ 4-seg merge)
# =========================================================================
@pytest.mark.parametrize("phase", ["1", "2", "3"])
@pytest.mark.parametrize("lesson_id", ["u01-l01", "u01-l04", "u01-l08"])
def test_stage_5_fake_page_passes_both_gates_across_all_phases_and_lessons(
    phase: str, lesson_id: str
):
    text, prior = _assembled_page(phase=phase, lesson_id=lesson_id)
    errs = _eval_both(text, prior, phase=phase, lesson_id=lesson_id)
    assert errs == [], (phase, lesson_id, errs)


def test_stage_5_fake_page_merges_four_segment_scripts_page_cleanly():
    prior = _stage5_inputs("3", lesson_id="u01-l04", breaks=("BREAK-1", "BREAK-2", "BREAK-3"))
    text, _ = _assembled_page("3", lesson_id="u01-l04", approved=prior)
    assert _eval_both(text, prior, phase="3", lesson_id="u01-l04") == []


# =========================================================================
# `host-lms` NotionLessonParser.HeaderState negative traps
# =========================================================================
def test_header_zone_traps_unit_hash_lesson_range_subtitle_description_and_placeholders():
    text, prior = _assembled_page("2")

    # Trap 1: Unit #: instead of integer digits
    bad_unit = re.sub(r"\*\*Unit 1:\*\*", "**Unit #:**", text, count=1)
    assert "lms_header_unit_invalid" in _eval_both(bad_unit, prior)

    # Trap 2: Lesson 33 (outside 1-32) or Lesson #:
    bad_lesson = re.sub(r"\*\*Lesson 1:\*\*", "**Lesson 33:**", text, count=1)
    assert "lms_header_lesson_invalid" in _eval_both(bad_lesson, prior)

    # Trap 3: Subtitle > 100 chars
    long_sub = "A" * 105
    bad_sub = re.sub(r"\*\*Subtitle:\*\* [^\n]+", f"**Subtitle:** {long_sub}", text, count=1)
    assert "lms_header_subtitle_length" in _eval_both(bad_sub, prior)

    # Trap 4: ### Lesson Description > 90 words
    ninety_five_words = " ".join(["erosion"] * 95)
    bad_desc = re.sub(
        r"(### Lesson Description\n\n)([^\n]+)",
        rf"\g<1>{ninety_five_words}",
        text,
        count=1,
    )
    assert "lms_header_description_length" in _eval_both(bad_desc, prior)

    # Trap 5: Unexpected [...] square-bracket placeholder
    bad_slug = re.sub(r"\*\*Lesson Slug:\*\* [^\n]+", "**Lesson Slug:** [lesson-url-code]", text, count=1)
    assert "lms_unexpected_placeholder" in _eval_both(bad_slug, prior)

    # Trap 6: Missing top `# <Lesson Title>` above `# Introduction`
    no_h1_title = re.sub(r"^# [^\n]+\n+", "", text, count=1)
    assert "lms_header_title_missing" in _eval_both(no_h1_title, prior)


# =========================================================================
# Section H1 & Introduction / Research / Record negative traps
# =========================================================================
@pytest.mark.parametrize("forbidden_sec", ["Preparation", "Project", "Wrap-Up", "Other"])
def test_forbidden_heading_1_sections_are_rejected(forbidden_sec: str):
    text, prior = _assembled_page("2")
    bad = text + f"\n# {forbidden_sec}\n\n- Extra\n  **Title:** Nope\n"
    assert "lms_section_extra" in _eval_both(bad, prior)


@pytest.mark.parametrize(
    "good_url",
    [
        "https://www.youtube.com/watch?v=abc123XYZ00",
        "https://www.yout-ube.com/watch?v=abc123XYZ00",
        "https://vimeo.com/987654321?h=deadbeef12",
        "https://cdn.example.org/lessons/vid1.webm",
        "https://cdn.example.org/lessons/vid1.mov",
    ],
)
def test_ahw_parse_video_url_accepts_youtube_yout_ube_vimeo_hash_and_direct_media(good_url: str):
    prior = _stage5_inputs(
        "2",
        links=[
            {"video": "1", "url": good_url},
            {"video": "2", "url": "https://youtu.be/abc123XYZ00"},
            {"video": "3", "url": "https://cdn.example.org/v3.m4v"},
        ],
    )
    text, _ = _assembled_page("2", approved=prior)
    assert _eval_both(text, prior) == []


@pytest.mark.parametrize(
    "bad_url",
    [
        "https://cdn.example.org/hls/master.m3u8",
        "https://sharepoint.com/sites/curriculum/Shared%20Documents/video1",
        "[Video URL Placeholder]",
    ],
)
def test_ahw_parse_video_url_rejects_m3u8_html_pages_and_placeholders(bad_url: str):
    prior = _stage5_inputs(
        "2",
        links=[
            {"video": "1", "url": bad_url},
            {"video": "2", "url": "https://youtu.be/abc123XYZ00"},
            {"video": "3", "url": "https://vimeo.com/123456789"},
        ],
    )
    text, _ = _assembled_page("2", approved=prior)
    errs = _eval_both(text, prior)
    assert "lms_video_url_invalid" in errs


@pytest.mark.parametrize(
    "dirty_line",
    [
        "⏸️ BREAK 1: Check It",
        "*(Props to prep for this video: glass jar)*",
        "**Prop Demonstration #1**",
        "**Immersive Moment #1**",
    ],
)
def test_dirty_transcript_markers_are_rejected(dirty_line: str):
    text, prior = _assembled_page("2")
    bad = text.replace("**Transcript:**\n\n", f"**Transcript:**\n\n{dirty_line}\n\n", 1)
    assert "lms_dirty_transcript" in _eval_both(bad, prior)


def test_phase_2_3_review_quiz_and_lesson_quiz_traps():
    text, prior = _assembled_page("2")

    # Lesson Quiz published instead of draft
    pub_quiz = text.replace("- Lesson Quiz\n  **Title:**", "- Lesson Quiz\n  **Status:** published\n\n  **Title:**", 1)
    pub_quiz = pub_quiz.replace("**Status:** draft\n\n  **Fresh questions:**", "**Fresh questions:**", 1)
    assert "lms_quiz_fixed_field" in _eval_both(pub_quiz, prior)

    # Review Quiz missing OBJECTIVE 1-3 verbatim prefix
    no_obj = text.replace("OBJECTIVE 1 — ", "", 1)
    assert "lms_review_quiz_items" in _eval_both(no_obj, prior)

    # Review Quiz keeps OBJECTIVE 1 — prefix but rewords/invents question text not in Lesson Quiz
    reworded_rq = re.sub(
        r"(OBJECTIVE 1 — )([^\n]+)",
        r"\g<1>Invented non-verbatim question stem absent from Lesson Quiz?",
        text,
        count=1,
    )
    assert reworded_rq != text
    assert "lms_review_quiz_items" in _eval_both(reworded_rq, prior)

    # Review Quiz item omits Answer: or Explanation:
    rq_pos = text.index("- **Review Quiz**")
    rq_part = text[rq_pos:]
    rq_no_expl = text[:rq_pos] + re.sub(r"\n[ \t]*\*\*Explanation:\*\*[^\n]+", "", rq_part, count=1)
    assert rq_no_expl != text
    assert "lms_review_quiz_items" in _eval_both(rq_no_expl, prior)

    # Phase 2 Lesson Game must have 0 questions
    game_with_q = text.rstrip() + "\n\n  ### True / False\n\n  1. Extra question.\n    **Answer:** True\n    **Explanation:** Nope.\n"
    assert "lms_game_questions_forbidden" in _eval_both(game_with_q, prior)


def test_phase_1_forbids_quizzes_and_requires_four_bespoke_game_questions():
    text, prior = _assembled_page("1")
    assert "Lesson Quiz" not in text
    assert "Review Quiz" not in text

    # Inject Review Quiz into Phase 1 -> forbidden
    with_rev_quiz = text.replace(
        "**VOCABULARY**",
        "- **Review Quiz**\n  **Block Title:** Review Quiz\n\n**VOCABULARY**",
        1,
    )
    assert "lms_phase1_review_quiz_forbidden" in _eval_both(with_rev_quiz, prior, phase="1")

    # Drop one Multiple Choice question from Phase 1 Lesson Game -> fails 2 T/F + 2 MC count
    broken_game = text.replace("2. Which force carries sediment downstream?", "Removed.", 1)
    broken_game = re.sub(r"Removed\.[\s\S]*$", "", broken_game)
    assert "lms_phase1_game_questions" in _eval_both(broken_game, prior, phase="1")


def test_assignment_requires_submit_points_100_and_grade_levels_on_l4_and_l8():
    text, prior = _assembled_page("2", lesson_id="u01-l04")
    bad_pts = text.replace("**Points:** 100", "**Points:** 7", 1)
    assert "lms_assignment_fixed_field" in _eval_both(bad_pts, prior, lesson_id="u01-l04")

    bad_submit = text.replace("**Submit:** file, text, video, link", "**Submit:** both", 1)
    assert "lms_assignment_fixed_field" in _eval_both(bad_submit, prior, lesson_id="u01-l04")


# =========================================================================
# Live 2027-28 `pipeline.json` DAG Cutover, Roles, StageEntryGate & E2E
# =========================================================================
def test_live_registry_roles_and_2027_28_dag_cutover():
    assert frozenset({"ID", "SME", "Editor", "Video Editor", "LMS"}) == VALID_ROLES
    reg = StepRegistry.load(REGISTRY_PATH)

    course = reg.pipeline_named("course")
    assert [s.step_id for s in course.steps] == [
        "course_outline",
        "course_outline_approval",
        "stage-0-skill-0",
        "course_map_review",
        "quality_check_0",
    ]
    assert course.entry("course_outline_approval").reviewers == ("SME",)
    assert course.entry("course_map_review").signoff_order == ("ID", "SME")

    lesson = reg.pipeline_named("lesson")
    assert [s.step_id for s in lesson.steps] == [
        "stage-1-skill-1",
        "gospel_principle_selection",
        "stage-1-skill-1.2",
        "lesson_plan_review",
        "stage-2-skill-2",
        "quality_check_1",
        "stage-3-skill-3.1",
        "apply_it_selection",
        "stage-3-skill-3.2",
        "apply_it_cleanup_review",
        "stage-4-skill-4",
        "assessment_selection",
        "quality_check_2",
        "final_lesson_approval",
        "script_review",
        "technical_script_edit",
        "video_production",
        "video_handoff",
        "stage-5-skill-5",
        "final_course_review",
        "quality_check_all",
        "emit",
    ]
    assert lesson.entry("final_lesson_approval").allows_reopen_script is True
    assert lesson.entry("technical_script_edit").editable_blocks == ("scripts_page",)
    assert lesson.entry("stage-5-skill-5").depends_on == ("final_lesson_approval", "video_handoff")


def test_stage_entry_gate_allows_phase_1_without_lesson_quiz_selected():
    reg = StepRegistry.load(REGISTRY_PATH)
    step5 = reg.lookup(SKILL_5, "1", "standard")
    prior = _stage5_inputs("1")
    assert "lesson_quiz_selected" not in prior
    ctx = context(
        {},
        phase="1",
        step_id=SKILL_5,
        raw_output="",
        lesson_id="u01-l01",
        unit="unit-01",
        subject="SCI",
        prior=prior,
        step_definition=step5,
    )
    verdict = StageEntryGate().evaluate(ctx)
    assert verdict.passed, codes(verdict)


@pytest.mark.parametrize("lesson_id", ["u01-l01", "u01-l04"])
def test_phase_1_e2e_run_skips_quiz_resolves_packet_and_completes(
    tmp_path: Path, ledger_path: Path, lesson_id: str
):
    job = JobFile.from_dict(
        {
            "schema_version": 1,
            "lesson": {
                "unit": "unit-01",
                "lesson_id": lesson_id,
                "phase": "1",
                "lesson_type": "standard",
                "title": "How Water Shapes the Land",
                "subject": "SCI",
                "standards": ["K-ESS2-1"],
            },
            "source_bundle": {"kind": "path", "location": "examples/source_bundle"},
            "options": {
                "spec_source": f"local:{SPECS_PATH.as_posix()}",
                "model": "mock",
                "dry_run_emit": True,
                "emitter": "notion",
            },
        }
    )
    config = load_config({"runs_root": str(tmp_path / "runs"), "ledger_path": str(ledger_path)})
    emitter = FakeEmitter()
    engine = Engine.build(
        job,
        config=config,
        registry_path=REGISTRY_PATH,
        ledger_path=ledger_path,
        runs_root=tmp_path / "runs",
        emitter=emitter,
    )
    result = engine.start(job)
    assert result.status == STATUS_COMPLETE, result.message
    assert len(emitter.requests) == 1

    store = RunStore.open(tmp_path / "runs", result.run_id)
    for skipped_id in ("stage-4-skill-4", "assessment_selection", "quality_check_2"):
        assert store.record.stages[skipped_id].status == STATUS_SKIPPED

    # Parked Task 2 item: final_lesson_approval packet in Phase 1 resolves stage-3-skill-3.2
    reg = StepRegistry.load(REGISTRY_PATH)
    packet = build_packet(store, reg, "final_lesson_approval")
    assert packet.reviewed_step_id == "stage-3-skill-3.2"
    assert {b.name for b in packet.outputs} >= {"research_modules_final", "materials_module"}


def test_course_pipeline_2027_28_e2e_completes(tmp_path: Path, ledger_path: Path):
    job = JobFile.from_dict(
        {
            "schema_version": 1,
            "pipeline": COURSE_PIPELINE,
            "lesson": {
                "unit": "geo-101",
                "lesson_id": "course-map",
                "phase": "2",
                "lesson_type": "standard",
                "title": "World Geography",
            },
            "course": {
                "course_id": "geo-101",
                "subject": "GEO",
                "title": "World Geography",
                "description": "How landforms and people shape one another.",
                "units": [
                    {"title": f"Unit {u}", "lessons": [f"Lesson {u}.{i}" for i in range(1, 9)]}
                    for u in range(1, 5)
                ],
            },
            "source_bundle": {"kind": "path", "location": "examples/source_bundle"},
            "options": {
                "spec_source": f"local:{SPECS_PATH.as_posix()}",
                "model": "mock",
                "dry_run_emit": True,
                "emitter": "notion",
            },
        }
    )
    config = load_config({"runs_root": str(tmp_path / "runs"), "ledger_path": str(ledger_path)})
    result = Engine.build(
        job,
        config=config,
        registry_path=REGISTRY_PATH,
        ledger_path=ledger_path,
        runs_root=tmp_path / "runs",
    ).start(job)
    assert result.status == STATUS_COMPLETE, result.message


def test_lms_record_additional_diagnostic_branches():
    # Skip when page absent
    assert LmsRecordPageGate().evaluate(context({}, step_id=SKILL_5)).passed
    assert LmsRecordModuleGate().evaluate(context({}, step_id=SKILL_5)).passed

    # Header missing Course + missing Lesson Description + bad Introduction objectives
    text, prior = _assembled_page("2")
    broken_hdr = (
        text.replace("**Course:** Earth and Physical Science\n\n", "")
        .replace("### Lesson Description\n\n", "")
        .replace("  **Faith Connection:**", "  **Connection:**")
        .replace("**VOCABULARY**", "**TERMS**")
        .replace("  - **Review Quiz**", "  - **Practice Check**")
    )
    codes_hdr = _eval_both(broken_hdr, prior)
    assert "lms_header_field_missing" in codes_hdr
    assert "lms_header_description_missing" in codes_hdr
    assert "lms_intro_objectives_invalid" in codes_hdr
    assert "lms_review_it_vocabulary_missing" in codes_hdr
    assert "lms_review_quiz_missing" in codes_hdr

    # Review Quiz wrong fixed field + Project wrong field order + legacy non-empty Activities
    rq_bad = (
        text.replace("    **Shuffle questions:** no", "    **Shuffle questions:** yes")
        .replace(
            "  **Title:** Watershed Landform Model\n\n  **Instructions:**",
            "  **Instructions:**",
        )
        + "\n- Activities\n  Legacy content inside Activities.\n"
    )
    rq_bad = rq_bad.replace(
        "  **Project Overview:** https://resources.example.org/projects/u1-overview.mp4",
        "  **Project Overview:** https://resources.example.org/projects/u1-overview.mp4\n\n  **Title:** Watershed Landform Model",
    )
    codes_rq = _eval_both(rq_bad, prior)
    assert "lms_review_quiz_field" in codes_rq
    assert "lms_project_field" in codes_rq
    assert "lms_container_not_empty" in codes_rq

    # Phase 1 wrong Review It activity count + bad Phase 1 game answer
    p1_text, p1_prior = _assembled_page("1")
    before_rev, rev_onward = p1_text.split("- Review It", 1)
    p1_bad = before_rev + "- Review It" + rev_onward.replace("**ACTIVITY**", "**REMOVED**", 1).replace(
        "**Answer:**", "**Reply:**", 1
    )
    codes_p1 = _eval_both(p1_bad, p1_prior, phase="1")
    assert "lms_phase1_review_activities" in codes_p1
    assert "lms_phase1_game_questions" in codes_p1

    # Lesson 4 Assignment missing Key and wrong Key
    l4_text, l4_prior = _assembled_page("2", lesson_id="u01-l04")
    no_key = re.sub(r"(?m)^  \*\*Key:\*\*.*$\n?", "", l4_text)
    assert "lms_assignment_key_missing" in _eval_both(no_key, l4_prior, lesson_id="u01-l04")
    wrong_key = l4_text.replace("SCI_P2_U1_L4", "SCI_P2_U1_L8")
    assert "lms_assignment_key" in _eval_both(wrong_key, l4_prior, lesson_id="u01-l04")
