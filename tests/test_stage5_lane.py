"""The Agent 5 lane: the entry gate, the LMS write boundary, and the emitter.

Build-order row 7. The lane runs::

    <Eval Gate 2> -> stage-5-skill-5 -> [FINAL REVIEW] -> [PM SIGN OFF] -> emit

Three different kinds of thing are pinned here.

* The **entry gate**: Agent 5 refuses to start without every Agent 1-4
  approval, the ID's assessment selection and the production video links, and
  it names the step that owes a missing one. It is pre-flight, so a stop
  costs no model call.
* The **write boundary**: the page shape the LMS importer consumes -- two
  Heading 1 sections in one order, every item a toggle module, the phase
  output matrix, the module order, the fixed quiz fields, the preserved bank,
  the generic game, the empty containers and the Assignment key. Every
  negative fixture starts from a page that passes all of it and breaks
  exactly one rule.
* The **gate configs**: every rule quotes Agent 5's skill page accurately.
  The loader refuses an unsourced rule but cannot tell a real quote from an
  invented one, so each quote is checked against the page it cites.

What is not tested here is judgement -- whether the assembled lesson reads
well, or what a reviewer would say at the final review. No test in this file
calls a model.
"""

from __future__ import annotations

import dataclasses
import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml
from conftest import REGISTRY_PATH
from gate_helpers import LESSON_TITLE, codes, context, one_message
from review_helpers import Reviewer

from lesson_engine.approvals import APPROVE, ApprovalDecision
from lesson_engine.config import load_config
from lesson_engine.engine import Engine
from lesson_engine.fake_payloads import (
    FakePayloads,
    _quiz_module,
    _selected_quiz_items,
    _video_lines,
)
from lesson_engine.gates import (
    ENTRY_GATE_ID,
    PREFLIGHT_GATE_IDS,
    SUITE_FACTORIES,
    GateConfig,
    GateConfigError,
    StageEntryGate,
    entry_table,
    load_gate_config,
)
from lesson_engine.gates.lms_record import (
    MODULE_GATE_ID,
    PAGE_GATE_ID,
    LmsRecordModuleGate,
    LmsRecordPageGate,
)
from lesson_engine.generators import FakeGenerator, GenerationRequest, HarnessTools
from lesson_engine.registry import StepDefinition, StepRegistry
from lesson_engine.runstore import STATUS_COMPLETE, RunStore
from lesson_engine.sentinels import (
    ApprovalStamp,
    SentinelBlock,
    SentinelContract,
    SentinelSpec,
    parse_sentinel_blocks,
)

REPO_ROOT = Path(__file__).resolve().parents[1]

SKILL_5 = "stage-5-skill-5"
PAGE_BLOCK = "lms_lesson_page"
MANIFEST_BLOCK = "lms_record_manifest"
QUIZ_BLOCK = "lesson_quiz_selected"
VIDEO_BLOCK = "video_links"

#: Lesson 1 of unit 1, so no Assignment module. The Assignment tests move to
#: lesson 4, which is one of the two lessons that take one.
LESSON_ID = "u01-l01"
LESSON_4 = "u01-l04"
UNIT = "unit-1"
SUBJECT = "SCI"

VIDEO_URL = "https://mock.invalid/video/u01-l01/video-1.mp4"
LINKS: tuple[Mapping[str, Any], ...] = ({"video": "1", "url": VIDEO_URL},)


# =========================================================================
# Fixtures: whatever FakeGenerator assembles, then one thing broken
# =========================================================================
def stamped(name: str, kind: str, payload: str) -> SentinelBlock:
    """An input block carrying the approval the entry gate looks for."""
    return SentinelBlock(name, kind, payload).stamped(
        ApprovalStamp(approved_at="2026-09-18T00:00:00Z", approved_by="kmiller", checkpoint="x")
    )


def lesson_number(lesson_id: str) -> int:
    found = re.search(r"l(\d+)", lesson_id)
    assert found, lesson_id
    return int(found.group(1))


def written(
    step_id: str,
    name: str,
    kind: str,
    *,
    phase: str = "2",
    lesson_id: str = LESSON_ID,
    inputs: Mapping[str, SentinelBlock] | None = None,
) -> str:
    """What ``FakeGenerator`` writes for one sentinel of one step.

    The fixtures are the fake's real output rather than hand-typed markdown,
    so the gates and the mocked pipeline are held to the same artifact. If the
    fake drifts out of conformance, this is where it shows.
    """
    result = FakeGenerator().run(
        GenerationRequest(
            step_id=step_id,
            instructions="write the block",
            expected_sentinels=(SentinelSpec(name=name, type=kind),),
            context={
                "lesson_id": lesson_id,
                "unit": UNIT,
                "phase": phase,
                "unit_number": 1,
                "lesson_number": lesson_number(lesson_id),
                "subject": SUBJECT,
                "title": LESSON_TITLE,
            },
            inputs=dict(inputs or {}),
        ),
        HarnessTools(),
    )
    return parse_sentinel_blocks(result.text)[name].payload


def quiz_selection(phase: str = "2", keep: int | None = 4) -> str:
    """The ID's approved quiz bank, in the shape a checkpoint selection has."""
    if phase == "1":
        return json.dumps(
            {
                "version": 1,
                "selected_from": "lesson_quiz_bank",
                "checkpoint": "assessment_selection",
                "options": [],
            },
            indent=2,
        )
    bank = json.loads(written("stage-4-skill-4", "lesson_quiz_bank", "json", phase=phase))
    return json.dumps(
        {
            "version": 1,
            "selected_from": "lesson_quiz_bank",
            "checkpoint": "assessment_selection",
            "options": bank["options"][:keep] if keep is not None else bank["options"],
        },
        indent=2,
    )


def inputs(
    phase: str = "2",
    *,
    keep: int | None = 4,
    links: Sequence[Mapping[str, Any]] = LINKS,
) -> dict[str, SentinelBlock]:
    """Every block Agent 5 reads, each approved, each from its owning step."""
    script_txt = written("stage-1-skill-1", "learn_it_script", "script", phase=phase)
    bridge_bank = json.loads(written("stage-1-skill-1", "gospel_bridge_options", "json", phase=phase))
    bridge_sel = SentinelBlock(
        "gospel_bridge_selected",
        "json",
        json.dumps({"version": 1, "options": [bridge_bank["options"][0]]}),
    )
    breaks_sel = SentinelBlock(
        "breaks_selected",
        "json",
        json.dumps({"version": 1, "options": [{"id": "BREAK-1"}, {"id": "BREAK-2"}]}),
    )
    rr_in = {
        "learn_it_script": SentinelBlock("learn_it_script", "script", script_txt),
        "gospel_bridge_selected": bridge_sel,
    }
    rr_txt = written("stage-1-skill-1.2", "reason_and_relate", "lesson", phase=phase, inputs=rr_in)
    fh_txt = written("stage-1-skill-1.2", "faith_hooks", "lesson", phase=phase, inputs=rr_in)
    rr_script = written(
        "stage-1-skill-1.2", "reason_relate_teacher_script", "script", phase=phase, inputs=rr_in
    )
    s2_in = {
        "learn_it_script": SentinelBlock("learn_it_script", "script", script_txt),
        "breaks_selected": breaks_sel,
        "reason_relate_teacher_script": SentinelBlock(
            "reason_relate_teacher_script", "script", rr_script
        ),
    }
    props_txt = written("stage-2-skill-2", "props_page", "text", phase=phase, inputs=s2_in)
    scripts_txt = written("stage-2-skill-2", "scripts_page", "script", phase=phase, inputs=s2_in)
    s32_in = {
        "learn_it_script": SentinelBlock("learn_it_script", "script", script_txt),
        "breaks_selected": breaks_sel,
        "faith_hooks": SentinelBlock("faith_hooks", "lesson", fh_txt),
        "scripts_page": SentinelBlock("scripts_page", "script", scripts_txt),
        "props_page": SentinelBlock("props_page", "text", props_txt),
    }
    res_mod_txt = written(
        "stage-3-skill-3.2", "research_modules_final", "lesson", phase=phase, inputs=s32_in
    )
    mat_txt = written(
        "stage-3-skill-3.2", "materials_module", "lesson", phase=phase, inputs=s32_in
    )
    out: dict[str, SentinelBlock] = {
        "learn_it_script": stamped("learn_it_script", "script", script_txt),
        "reason_and_relate": stamped("reason_and_relate", "lesson", rr_txt),
        "faith_hooks": stamped("faith_hooks", "lesson", fh_txt),
        "props_page": stamped("props_page", "text", props_txt),
        "scripts_page": stamped("scripts_page", "script", scripts_txt),
        "research_modules_final": stamped("research_modules_final", "lesson", res_mod_txt),
        "materials_module": stamped("materials_module", "lesson", mat_txt),
        VIDEO_BLOCK: stamped(
            VIDEO_BLOCK, "json", json.dumps({"version": 1, "links": list(links)}, indent=2)
        ),
    }
    if phase != "1":
        out[QUIZ_BLOCK] = stamped(QUIZ_BLOCK, "json", quiz_selection(phase, keep))
    return out


def page(
    phase: str = "2",
    *,
    lesson_id: str = LESSON_ID,
    approved: Mapping[str, SentinelBlock] | None = None,
) -> str:
    """The page FakeGenerator assembles for one lesson: the positive fixture."""
    return written(
        SKILL_5,
        PAGE_BLOCK,
        "lesson",
        phase=phase,
        lesson_id=lesson_id,
        inputs=dict(approved or inputs(phase)),
    )


def page_context(
    text: str,
    *,
    phase: str = "2",
    lesson_id: str = LESSON_ID,
    approved: Mapping[str, SentinelBlock] | None = None,
    subject: str | None = SUBJECT,
):
    return context(
        {PAGE_BLOCK: SentinelBlock(PAGE_BLOCK, "lesson", text)},
        phase=phase,
        step_id=SKILL_5,
        raw_output=text,
        lesson_id=lesson_id,
        unit=UNIT,
        subject=subject,
        prior=dict(approved or inputs(phase)),
    )


def page_verdict(text: str, **kwargs):
    return LmsRecordPageGate().evaluate(page_context(text, **kwargs))


def module_verdict(text: str, **kwargs):
    return LmsRecordModuleGate().evaluate(page_context(text, **kwargs))


def swap(text: str, old: str, new: str) -> str:
    """Break exactly one thing, and say so loudly if the fixture moved."""
    assert text.count(old) == 1, f"fixture does not carry exactly one {old!r}"
    return text.replace(old, new, 1)


# =========================================================================
# The gate configs quote Agent 5's page accurately
# =========================================================================
def normalised(text: str) -> str:
    return " ".join(text.replace("*", "").replace("`", "").split())


def _quotes(node: Any, path: str = "") -> list[tuple[str, str, str]]:
    """Every (where, file, quote) triple in a config tree, at any depth."""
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


def _rows() -> list[tuple[str, str, str, str]]:
    rows: list[tuple[str, str, str, str]] = []
    for name in ("lms_record", "stage_entry"):
        data = yaml.safe_load((REGISTRY_PATH / "gate_config" / f"{name}.yaml").read_text())
        rows.extend((name, where, file, quote) for where, file, quote in _quotes(data))
    return rows


def _nested_quotes() -> list[tuple[str, str, str, str]]:
    """A row whose own `quote` sits beside a parent section's `file`.

    The matrix rows and the entry-table rows quote a line each without
    repeating the file, so they are resolved against the section above them.
    """
    rows: list[tuple[str, str, str, str]] = []
    data = yaml.safe_load((REGISTRY_PATH / "gate_config" / "lms_record.yaml").read_text())
    file = str(data["matrix"]["source"]["file"])
    for index, row in enumerate(data["matrix"]["rows"]):
        rows.append(("lms_record", f"matrix.rows[{index}]", file, str(row["quote"])))
    entry = yaml.safe_load((REGISTRY_PATH / "gate_config" / "stage_entry.yaml").read_text())
    for table in entry["entry_tables"]:
        file = str(table["source"]["file"])
        step = str(table["step_id"])
        rows.append((step, "identity", file, str(table["identity"]["quote"])))
        for row in table["blocks"]:
            rows.append((step, f"blocks.{row['name']}", file, str(row["quote"])))
    return rows


ALL_QUOTES = _rows() + _nested_quotes()


@pytest.mark.parametrize(
    ("config", "where", "file", "quote"),
    ALL_QUOTES,
    ids=[f"{c}:{w}" for c, w, _, _ in ALL_QUOTES],
)
def test_every_agent_5_rule_quotes_its_page_accurately(config, where, file, quote):
    """A rule is only as trustworthy as the sentence it came from.

    The loader refuses a section with no source but cannot tell an accurate
    quote from an invented one, so a gate could otherwise hold Agent 5 to a
    rule its skill page never states. A quote may elide with `...`, and the
    fragments must appear in order.
    """
    text = normalised((REPO_ROOT / file).read_text(encoding="utf-8"))
    position = 0
    for fragment in (f.strip() for f in quote.split("...")):
        if not fragment:
            continue
        found = text.find(normalised(fragment), position)
        assert found >= 0, f"{config}:{where} quotes {fragment!r}, which {file} does not say"
        position = found + len(normalised(fragment))


def test_both_configs_are_registered_so_the_loader_can_find_them():
    config = load_gate_config()
    assert config.section("lms_record", "sections")["order"] == [
        "Introduction",
        "Research",
        "Reason & Relate",
        "Record",
    ]
    assert entry_table(config, SKILL_5) is not None


def test_both_write_boundary_gates_are_in_the_suite_and_on_the_registry_row():
    """A gate nothing runs is a rule nothing enforces."""
    assert {PAGE_GATE_ID, MODULE_GATE_ID} <= set(SUITE_FACTORIES)
    assert {PAGE_GATE_ID, MODULE_GATE_ID} <= set(agent5_step().gate_set)


# =========================================================================
# The entry gate
# =========================================================================
def agent5_step() -> StepDefinition:
    return StepRegistry.load(REGISTRY_PATH).lookup(SKILL_5, "2", "standard")


def entry_context(
    approved: Mapping[str, SentinelBlock] | None = None,
    *,
    lesson_id: str = LESSON_ID,
    subject: str | None = SUBJECT,
):
    return context(
        {},
        phase="2",
        step_id=SKILL_5,
        raw_output="",
        lesson_id=lesson_id,
        unit=UNIT,
        subject=subject,
        prior=dict(inputs() if approved is None else approved),
        step_definition=agent5_step(),
    )


def entry_verdict(**kwargs):
    return StageEntryGate().evaluate(entry_context(**kwargs))


def test_a_complete_set_of_approved_inputs_starts_the_step():
    """The positive fixture, and the baseline every negative starts from."""
    verdict = entry_verdict()
    assert verdict.passed, codes(verdict)


def test_the_entry_table_names_exactly_what_the_registry_row_consumes():
    """Both directions, because the table and the row check each other.

    A row for a block the step never reads is a rule about nothing; a contract
    entry with no row is an input whose owner the gate could not name, which
    is the whole reason the table exists.
    """
    table, _ = entry_table(load_gate_config(), SKILL_5)
    tabled = {str(row["name"]) for row in table["blocks"]}
    assert tabled == set(agent5_step().input_contract.required_names)


def test_every_entry_owner_is_a_real_node_that_runs_before_agent_5():
    """The owner is config, so it can drift from the pipeline.

    This is the test that stops it. A run cannot be sent to a node that does
    not exist, or to one that has not happened yet when Agent 5 starts.
    """
    pipeline = StepRegistry.load(REGISTRY_PATH).pipeline_named("lesson")
    order = [entry.step_id for entry in pipeline.steps]
    table, _ = entry_table(load_gate_config(), SKILL_5)
    for row in table["blocks"]:
        owner = str(row["owner"])
        assert owner in order, f"{row['name']}: the pipeline has no node named {owner!r}"
        assert order.index(owner) < order.index(SKILL_5), f"{owner} comes after Agent 5"


def test_the_entry_table_never_names_the_bank_a_selection_came_from():
    """ "Never infer requirements from rejected options" is structural here.

    Agent 5's contract names the ID-selected block and never the bank it was
    selected from, so the unselected options are not reachable from this step
    at all. There is no check to bypass because there is nothing to read.
    """
    table, _ = entry_table(load_gate_config(), SKILL_5)
    tabled = {str(row["name"]) for row in table["blocks"]}
    assert QUIZ_BLOCK in tabled
    assert "lesson_quiz_bank" not in tabled
    assert "apply_it_option_bank" not in tabled


def test_a_missing_input_stops_the_run_and_names_the_step_that_owes_it():
    without = inputs()
    without.pop(VIDEO_BLOCK)
    verdict = entry_verdict(approved=without)
    assert not verdict.passed
    assert "video_production" in one_message(verdict, "entry_input_missing")


def test_an_unapproved_input_stops_the_run_and_names_its_review_node():
    unstamped = inputs()
    block = unstamped["research_modules_final"]
    unstamped["research_modules_final"] = SentinelBlock(block.name, block.type, block.payload)
    verdict = entry_verdict(approved=unstamped)
    assert not verdict.passed
    assert "stage-3-skill-3.2" in one_message(verdict, "entry_approval_missing")


def test_a_selection_that_selected_nothing_stops_the_run():
    """An empty options list is present and approved and still means nobody
    chose anything -- so Agent 5 would have to invent a quiz."""
    empty = inputs()
    empty[QUIZ_BLOCK] = stamped(QUIZ_BLOCK, "json", json.dumps({"version": 1, "options": []}))
    verdict = entry_verdict(approved=empty)
    assert not verdict.passed
    assert "assessment_selection" in one_message(verdict, "entry_input_empty")


def test_a_delivery_that_carries_no_links_stops_the_run():
    verdict = entry_verdict(approved=inputs(links=()))
    assert not verdict.passed
    assert "links" in one_message(verdict, "entry_input_empty")


def test_a_run_that_does_not_know_its_subject_stops_before_writing_a_key():
    """The Assignment key carries the subject abbreviation, so a run that
    does not state one stops rather than guessing it."""
    verdict = entry_verdict(subject=None)
    assert not verdict.passed
    assert "subject" in one_message(verdict, "entry_identity_missing")


def test_a_run_that_does_not_know_its_lesson_number_stops():
    """Lesson number decides whether an Assignment module exists at all."""
    verdict = entry_verdict(lesson_id="a-lesson-with-no-number")
    assert not verdict.passed
    assert "lesson_number" in one_message(verdict, "entry_identity_missing")


def test_a_step_with_no_entry_table_gets_the_generic_preflight_and_nothing_more():
    """An entry table is a claim somebody worked out what a step needs.

    Most steps have none, and that is the right default: writing one for a
    step nobody studied would be inventing the claim.
    """
    verdict = StageEntryGate().evaluate(context({}, step_id="stage-1-skill-1"))
    assert verdict.passed
    assert verdict.metadata["checked"] is False


def test_the_entry_gate_runs_at_pre_flight_so_a_missing_input_costs_nothing():
    """Rung 1 of the failure ladder: a hard stop with zero model spend.

    This is why the check is an entry gate and not a member of the step's
    ``gate_set`` -- those run after the call has already been paid for.
    """
    assert ENTRY_GATE_ID in PREFLIGHT_GATE_IDS


def test_a_missing_input_is_a_hard_stop_before_the_agent_is_called(tmp_path):
    """The same rule as the test above, driven through the real ladder.

    ``ENTRY_GATE_ID in PREFLIGHT_GATE_IDS`` says where the gate is declared.
    This says what actually happens: the agent is never called, the run stops
    at rung 1, and the reported failure names the step that owes the block.
    """
    import gate_helpers as H

    from lesson_engine.escalation import REASON_PREFLIGHT
    from lesson_engine.gates.protocol import GateRegistry
    from lesson_engine.ladder import LadderRunner
    from lesson_engine.ledger import LedgerWriter
    from lesson_engine.notifier import TeamsNotifier
    from lesson_engine.specs import SpecLoader, parse_spec_source

    agent = FakeGenerator()
    store = RunStore.create(tmp_path / "runs", job=H.job().to_dict(), pipeline=[])
    runner = LadderRunner(
        agent=agent,
        spec_loader=SpecLoader(parse_spec_source("local:specs")),
        gate_registry=GateRegistry(),
        writer=LedgerWriter.in_directory(store.path, run_id=store.record.run_id),
        store=store,
        notifier=TeamsNotifier(),
    )
    step = StepDefinition.from_dict(
        {
            "step_id": SKILL_5,
            "phase": "2",
            "lesson_type": "*",
            "spec_docs": ["skills/stage-5/skill-5/SKILL.md"],
            "input_contract": [
                {"name": name, "type": "text"}
                for name in agent5_step().input_contract.required_names
            ],
            "output_contract": [{"name": PAGE_BLOCK, "type": "lesson"}],
        }
    )
    arrived = inputs()
    arrived.pop(VIDEO_BLOCK)

    outcome = runner.run_ladder(step, H.job(subject=SUBJECT), arrived)

    assert agent.calls == [], "a pre-flight failure must spend nothing"
    assert outcome.escalation.reason == REASON_PREFLIGHT
    assert outcome.escalation.model_calls_spent == 0
    named = [f.message for f in outcome.escalation.failures if f.code == "entry_input_missing"]
    assert named and "video_production" in named[0]


# =========================================================================
# The write boundary: the page shape
# =========================================================================
def test_the_assembled_page_passes_every_rule_in_every_phase():
    """The positive fixture, and the baseline every negative starts from.

    A fixture built to fail one gate usually fails four, and a test asserting
    "this fails" then proves nothing about the rule it names. Every negative
    below is this page with one thing changed.
    """
    for phase in ("1", "2", "3"):
        text = page(phase)
        assert page_verdict(text, phase=phase).passed, (
            phase,
            codes(page_verdict(text, phase=phase)),
        )
        assert module_verdict(text, phase=phase).passed, (
            phase,
            codes(module_verdict(text, phase=phase)),
        )


def test_a_renamed_section_is_both_a_missing_one_and_a_third_one():
    """The page takes the exact 4 Dec 17 `#` sections."""
    verdict = page_verdict(swap(page(), "# Record", "# Extras"))
    assert "lms_section_missing" in codes(verdict)
    assert "lms_section_extra" in codes(verdict)


def test_a_second_record_section_is_refused():
    verdict = page_verdict(page() + "\n# Record\n\n- Project\n")
    assert "lms_section_duplicate" in codes(verdict)


def test_other_before_record_is_refused():
    """Order is part of the shape: Introduction -> Research -> Reason & Relate -> Record."""
    text = page()
    before_rr, rr_and_rec = text.split("# Reason & Relate", 1)
    rr_part, rec_part = rr_and_rec.split("# Record", 1)
    verdict = page_verdict(
        before_rr + "# Record" + rec_part.rstrip() + "\n\n# Reason & Relate" + rr_part
    )
    assert "lms_section_order" in codes(verdict)


def test_loose_content_inside_a_section_is_refused():
    """Every item inside a section is a toggle module, so content sits inside
    one or it does not sit on the page."""
    verdict = page_verdict(swap(page(), "# Record\n", "# Record\n\nA note for the importer.\n"))
    assert "A note for the importer" in one_message(verdict, "lms_item_not_a_module")


def test_a_duplicated_module_is_refused():
    verdict = page_verdict(page() + "\n- Lesson Game\n\n  **Title:** SCI P2 U1 L1\n")
    assert "lms_module_duplicate" in codes(verdict)


def test_a_phase_2_page_without_its_project_container_is_refused():
    """The phase output matrix: Project in all phases."""
    text = page("2")
    before_proj, after_proj = text.split("- Project\n", 1)
    _, rest = after_proj.split("- Lesson Quiz\n", 1)
    verdict = page_verdict(before_proj + "- Lesson Quiz\n" + rest)
    assert "Phase 2 takes 1" in one_message(verdict, "lms_module_count")


def test_a_phase_1_page_omits_lesson_quiz_and_has_project_and_lesson_game():
    """Phase 1 has Project and bespoke Lesson Game, and 0 Lesson Quiz."""
    p1 = page("1")
    assert "- Project" in p1
    assert "- Lesson Game" in p1
    assert "- Lesson Quiz" not in p1
    verdict = page_verdict(p1 + "\n- Lesson Quiz\n  **Title:** Extra\n", phase="1")
    assert "lms_module_count" in codes(verdict)


def test_an_assignment_module_on_lesson_1_is_refused():
    """The matrix states this as a rule rather than a count: lesson 4 and
    lesson 8 take an Assignment module, and no other lesson does."""
    text = swap(
        page(),
        "- Lesson Quiz",
        "- Assignment\n  **Submit:** file, text, video, link\n  **Points:** 100\n  **Grade Levels:** Phase 2\n\n- Lesson Quiz",
    )
    verdict = page_verdict(text)
    assert "only lessons [4, 8]" in one_message(verdict, "lms_assignment_lesson")


def test_lesson_4_carries_an_assignment_module_and_a_page_without_one_is_refused():
    text = page(lesson_id=LESSON_4)
    assert "- Assignment" in text
    assert page_verdict(text, lesson_id=LESSON_4).passed
    before_asgn, after_asgn = text.split("- Assignment\n", 1)
    _, rest = after_asgn.split("- Lesson Quiz\n", 1)
    verdict = page_verdict(before_asgn + "- Lesson Quiz\n" + rest, lesson_id=LESSON_4)
    assert "lesson 4 takes one Assignment module" in one_message(verdict, "lms_assignment_lesson")


def test_an_assignment_after_the_quiz_is_out_of_order():
    """Project, then Assignment, then Lesson Quiz, then Lesson Game."""
    text = page(lesson_id=LESSON_4)
    before_asgn, after_asgn = text.split("- Assignment\n", 1)
    asgn_body, rest = after_asgn.split("- Lesson Quiz\n", 1)
    moved = before_asgn + "- Lesson Quiz\n" + rest.rstrip() + "\n\n- Assignment\n" + asgn_body
    verdict = page_verdict(moved, lesson_id=LESSON_4)
    assert "lms_module_order" in codes(verdict)


def test_internal_validation_never_reaches_the_lesson_page():
    """The manifest is a block of its own precisely so it is not a section here."""
    verdict = page_verdict(swap(page(), "# Record", "## Record manifest\n\n# Record"))
    assert "a manifest section" in one_message(verdict, "lms_page_ban")


def test_a_delivered_video_link_that_did_not_reach_the_page_is_refused():
    """The links are the one input no model produced: a studio filmed them
    and a person signed them off. A page without them has no video in it."""
    verdict = page_verdict(swap(page(), VIDEO_URL, "https://mock.invalid/video/other.mp4"))
    assert VIDEO_URL in one_message(verdict, "lms_video_link_missing")


def test_the_page_carries_one_link_per_delivered_video():
    approved = inputs(
        links=(
            {"video": "1", "url": "https://mock.invalid/video/u01-l01/video-1.mp4"},
            {"video": "2", "url": "https://mock.invalid/video/u01-l01/video-2.mp4"},
        )
    )
    text = page(approved=approved)
    assert page_verdict(text, approved=approved).passed, codes(
        page_verdict(text, approved=approved)
    )
    assert text.count("https://mock.invalid/video/u01-l01/video-") >= 2


# =========================================================================
# The write boundary: inside each module
# =========================================================================
def test_a_quiz_module_without_its_title_is_refused():
    text = page()
    title_line = next(
        ln
        for ln in text.splitlines()
        if ln.startswith("  **Title:** SCI P2 U1 L1") and "—" not in ln
    )
    verdict = module_verdict(swap(text, title_line + "\n", ""))
    assert "Title" in one_message(verdict, "lms_quiz_field_missing")


def test_a_quiz_blueprint_built_for_another_phase_is_refused():
    verdict = module_verdict(
        swap(page(), "**Blueprint:** Lesson Quiz - Phase 2", "**Blueprint:** Lesson Quiz - Phase 3")
    )
    assert "Lesson Quiz - Phase 2" in one_message(verdict, "lms_quiz_fixed_field")


def test_the_fixed_quiz_fields_are_fixed():
    verdict = module_verdict(swap(page(), "**Max Attempts:** 3", "**Max Attempts:** 5"))
    assert "'3'" in one_message(verdict, "lms_quiz_fixed_field")


def test_a_score_of_record_field_is_refused_on_the_quiz():
    verdict = module_verdict(
        swap(page(), "**Max Attempts:** 3", "**Max Attempts:** 3\n  **Score of record:** yes")
    )
    assert "lms_quiz_banned_field" in codes(verdict)


def test_a_multiplayer_field_is_refused_on_the_quiz():
    verdict = module_verdict(
        swap(page(), "**Max Attempts:** 3", "**Max Attempts:** 3\n  **Multiplayer:** yes")
    )
    assert "Multiplayer" in one_message(verdict, "lms_quiz_banned_field")
    assert "lms_game_banned_field" not in codes(verdict)


def test_a_reworded_quiz_item_is_refused():
    """The ID approved this bank. Agent 5 places it; it does not rewrite it."""
    first_item = json.loads(quiz_selection())["options"][0]["body"].splitlines()[0]
    verdict = module_verdict(swap(page(), first_item, "1. Segment 1 went up."))
    assert "lms_quiz_bank_not_preserved" in codes(verdict)


def test_every_approved_quiz_item_survives_the_move_word_for_word():
    """The positive side of the same rule, stated as preservation."""
    text = page()
    for item in json.loads(quiz_selection())["options"]:
        for line in item["body"].strip().splitlines():
            assert line.strip() in text, item["id"]


def test_a_named_lesson_game_is_refused():
    """One generic game: never a coach, never a class."""
    verdict = module_verdict(
        swap(page(), "**Multiplayer:** yes", "**Multiplayer:** yes\n  Coach Alvarez's review game")
    )
    assert "a coach name" in one_message(verdict, "lms_game_named")


def test_a_scored_lesson_game_is_refused():
    verdict = module_verdict(
        swap(page(), "**Multiplayer:** yes", "**Multiplayer:** yes\n  **Points:** 100")
    )
    assert "lms_game_banned_field" in codes(verdict)


def test_phase_2_lesson_game_shell_rejects_invented_questions():
    verdict = module_verdict(
        page("2") + "\n  ### True / False\n  1. Extra question?\n  **Answer:** True\n",
        phase="2",
    )
    assert "lms_game_questions_forbidden" in codes(verdict)


def test_lesson_game_rejects_extra_prose_description():
    """Issue #80: Phase 2/3 Lesson Game carries only its four fixed fields."""
    verdict = module_verdict(
        swap(
            page("2"),
            "**Multiplayer:** yes",
            "**Multiplayer:** yes\n\n  A generic review game for the whole group, run from the questions above.",
        ),
        phase="2",
    )
    assert "lms_game_extra_content" in codes(verdict)


def test_phase_1_lesson_game_rejects_extra_prose_before_questions():
    """Issue #80: Phase 1 Lesson Game allows no prose description before its questions."""
    verdict = module_verdict(
        swap(
            page("1"),
            "**Multiplayer:** yes",
            "**Multiplayer:** yes\n\n  A generic review game for the whole group.",
        ),
        phase="1",
    )
    assert "lms_game_extra_content" in codes(verdict)


def test_lesson_quiz_rejects_extra_prose_before_question_bank():
    """Issue #80: Lesson Quiz allows no stray prose between fields and ### subheaders."""
    verdict = module_verdict(
        swap(
            page("2"),
            "**Max Attempts:** 3",
            "**Max Attempts:** 3\n\n  Extra directions that do not belong on the quiz.",
        ),
        phase="2",
    )
    assert "lms_quiz_extra_content" in codes(verdict)


def test_the_project_container_carries_its_six_blank_fields():
    verdict = module_verdict(
        swap(
            page(),
            "**Workbook:** https://resources.example.org/projects/u1-workbook.pdf",
            "**Worksheet:** https://resources.example.org/projects/u1-workbook.pdf",
        )
    )
    assert "Workbook" in one_message(verdict, "lms_project_field")
    assert "lms_project_banned_field" in codes(verdict)


def test_a_project_container_missing_a_field_is_refused():
    verdict = module_verdict(swap(page(), "  **Title:** Watershed Landform Model\n", ""))
    assert "Title" in one_message(verdict, "lms_project_field")


def test_an_assignment_without_submit_field_is_refused():
    text = swap(page(lesson_id=LESSON_4), "  **Submit:** file, text, video, link\n", "")
    verdict = module_verdict(text, lesson_id=LESSON_4)
    assert "lms_assignment_fixed_field" in codes(verdict)


def test_an_assignment_grade_levels_belonging_to_another_phase_is_refused():
    text = swap(
        page(lesson_id=LESSON_4),
        "**Grade Levels:** Phase 2",
        "**Grade Levels:** Phase 3",
    )
    verdict = module_verdict(text, lesson_id=LESSON_4)
    assert "Phase 2" in one_message(verdict, "lms_assignment_fixed_field")


def test_a_due_date_on_the_assignment_is_refused():
    text = swap(
        page(lesson_id=LESSON_4),
        "**Points:** 100",
        "**Points:** 100\n  **Due date:** Friday",
    )
    verdict = module_verdict(text, lesson_id=LESSON_4)
    assert "lms_assignment_banned_field" in codes(verdict)


# =========================================================================
# What Agent 5 reads and does not republish
# =========================================================================
def test_the_page_carries_the_approved_lesson_content():
    text = page()
    assert "# Introduction" in text
    assert "# Research" in text
    assert "# Reason & Relate" in text
    assert "# Record" in text


def test_agent_2s_props_and_scripts_are_read_but_never_republished():
    """The settled split: Agent 2 owns the lesson prep, materials and
    printables, and Agent 5 owns none of it. The entry gate still requires
    both -- reading an input is not the same as putting it on the page.
    """
    table, _ = entry_table(load_gate_config(), SKILL_5)
    required = {str(row["name"]) for row in table["blocks"]}
    assert {"props_page", "scripts_page"} <= required

    approved = inputs()
    text = page(approved=approved)
    for name in ("props_page", "scripts_page"):
        first = approved[name].payload.strip().splitlines()[0]
        assert first not in text, f"{name} was republished onto the lesson page"


def test_the_manifest_records_where_each_part_of_the_page_came_from():
    """Internal validation, in a block of its own rather than on the page."""
    approved = inputs()
    manifest = json.loads(written(SKILL_5, MANIFEST_BLOCK, "json", inputs=approved))
    assert manifest["stage"] == SKILL_5
    assert manifest["video_links"] == 1
    assert manifest["quiz_items"] == [
        item["id"] for item in json.loads(quiz_selection())["options"]
    ]


# =========================================================================
# The lane, end to end
# =========================================================================
def engine(job, tmp_path, ledger_path, **kwargs) -> Engine:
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


def lane_reviewer(**overrides) -> Reviewer:
    """A reviewer who approves every human node, taking the top of each bank."""
    queues: dict[str, list[ApprovalDecision]] = {
        name: [ApprovalDecision(decision=APPROVE, actor="kmiller")]
        for name in (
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
    }
    queues.update(overrides)
    return Reviewer(queues)


def test_the_whole_lane_runs_with_every_gate_on(job, tmp_path, ledger_path):
    """Agent 5's assembly, the final course review, and the emit."""
    from fakes import FakeEmitter

    emitter = FakeEmitter()
    result = engine(job, tmp_path, ledger_path, approvals=lane_reviewer(), emitter=emitter).start(
        job
    )

    assert result.status == STATUS_COMPLETE, result.message
    store = RunStore.open(result.run_dir.parent, result.run_id)
    assert store.record.stages[SKILL_5].status == "passed"

    rounds = json.loads(
        (result.run_dir / "stages" / SKILL_5 / "gates.json").read_text(encoding="utf-8")
    )
    ran = {v["gate_id"] for attempt in rounds for v in attempt["verdicts"]}
    assert {PAGE_GATE_ID, MODULE_GATE_ID} <= ran

    [emitted] = emitter.requests
    assembled = emitted.blocks[PAGE_BLOCK].payload
    assert "# Introduction" in assembled and "# Record" in assembled
    assert "mock.invalid" in assembled, "the delivered links reached the page"
    assert MANIFEST_BLOCK in emitted.blocks, "the manifest travels beside the page, not on it"


def test_the_final_course_review_and_quality_check_all_stand_between_agent_5_and_emit():
    """Final course review, then whole-lesson quality check, then emit."""
    pipeline = StepRegistry.load(REGISTRY_PATH).pipeline_named("lesson")
    order = [entry.step_id for entry in pipeline.steps]
    assert order[order.index(SKILL_5) + 1 :] == [
        "final_course_review",
        "quality_check_all",
        "emit",
    ]
    assert pipeline.entry("final_course_review").is_checkpoint
    assert pipeline.entry("quality_check_all").is_quality_check


def test_a_send_back_at_the_final_review_stops_rather_than_emitting(job, tmp_path, ledger_path):
    """A reviewer who sends the lesson back has not approved it."""
    from fakes import FakeEmitter

    from lesson_engine.approvals import SEND_BACK
    from lesson_engine.runstore import STATUS_FAILED

    emitter = FakeEmitter()
    reviewer = lane_reviewer(
        final_course_review=[
            ApprovalDecision(
                decision=SEND_BACK,
                actor="kmiller",
                defect="the quiz bank lost an item in the move",
                notes="send it back to the assembly",
            )
        ]
    )
    result = engine(job, tmp_path, ledger_path, approvals=reviewer, emitter=emitter).start(job)

    assert result.status == STATUS_FAILED
    assert emitter.requests == [], "nothing unapproved reaches the emitter"


# =========================================================================
# Malformed config, and inputs that arrive damaged
# =========================================================================
# Everything above starts from a table somebody wrote and inputs that arrived
# intact. These are the other half: a config edited into a shape the gate
# cannot read, and an approved block whose payload is no longer the thing it
# claims to be. Both end the same way -- the run stops and says which -- and
# neither is allowed to end in a page assembled around the damage.
def entry_config(tmp_path: Path, tables: Any) -> GateConfig:
    """A gate config directory holding one hand-written `stage_entry.yaml`."""
    (tmp_path / "stage_entry.yaml").write_text(
        yaml.safe_dump({"version": 1, "entry_tables": tables}), encoding="utf-8"
    )
    return GateConfig(tmp_path)


def agent5_table(**overrides: Any) -> dict[str, Any]:
    """The shipped table for Agent 5, with pieces replaced or removed."""
    table, _ = entry_table(load_gate_config(), SKILL_5)
    table.update(overrides)
    return {key: value for key, value in table.items() if value is not None}


def entry_gate_on(config: GateConfig, **kwargs: Any):
    return StageEntryGate(config=config).evaluate(entry_context(**kwargs))


def test_an_entry_tables_key_that_is_not_a_list_is_refused(tmp_path):
    """The loader checks a config is version 1 and sourced, not that it is shaped."""
    with pytest.raises(GateConfigError, match="must be a list"):
        entry_table(entry_config(tmp_path, {"stage-5-skill-5": {}}), SKILL_5)


def test_an_entry_table_that_is_not_a_mapping_is_refused(tmp_path):
    with pytest.raises(GateConfigError, match="must be a mapping"):
        entry_table(entry_config(tmp_path, ["stage-5-skill-5"]), SKILL_5)


def test_a_table_that_declares_no_blocks_is_refused(tmp_path):
    """An entry table with no rows checks nothing and reports that it passed."""
    config = entry_config(tmp_path, [agent5_table(blocks=[])])
    with pytest.raises(GateConfigError, match="declares no `blocks`"):
        entry_gate_on(config)


def test_a_block_row_with_no_name_is_refused(tmp_path):
    config = entry_config(tmp_path, [agent5_table(blocks=[{"owner": "video_production"}])])
    with pytest.raises(GateConfigError, match="no `name`"):
        entry_gate_on(config)


def test_a_block_row_that_names_no_owner_is_refused(tmp_path):
    """Naming the owing step is the whole job, so a row that cannot is config rot."""
    config = entry_config(tmp_path, [agent5_table(blocks=[{"name": VIDEO_BLOCK}])])
    with pytest.raises(GateConfigError, match="names no `owner`"):
        entry_gate_on(config)


def test_a_table_with_no_identity_section_checks_blocks_and_stops_there(tmp_path):
    """Identity is a separate claim, and a table may decline to make it.

    Agent 5's table makes it, because Agent 5 writes keys out of it. A step
    that writes no keys needs no such row, and the gate does not invent one.
    """
    config = entry_config(tmp_path, [agent5_table(identity=None)])
    assert entry_gate_on(config).passed
    assert not entry_gate_on(config, subject=None).findings


def test_a_selection_that_is_not_json_is_as_empty_as_no_selection():
    """An approval stamp says a person looked at it, not that it survived the move."""
    damaged = inputs()
    damaged[QUIZ_BLOCK] = stamped(QUIZ_BLOCK, "json", "the ID pasted the wrong thing")
    verdict = entry_verdict(approved=damaged)
    assert not verdict.passed
    assert "assessment_selection" in one_message(verdict, "entry_input_empty")


def test_a_selection_that_is_json_but_not_an_object_is_refused():
    damaged = inputs()
    damaged[QUIZ_BLOCK] = stamped(QUIZ_BLOCK, "json", json.dumps(["q1", "q2"]))
    verdict = entry_verdict(approved=damaged)
    assert not verdict.passed
    assert codes(verdict) == ["entry_input_empty"]


def test_a_table_row_for_a_block_the_step_never_reads_is_refused():
    """The table and the registry row check each other, and this is one direction.

    A required input the step does not consume is a rule about nothing: the
    gate would stop a run over a block no line of Agent 5 ever opens.
    """
    contract = agent5_step().input_contract
    narrowed = dataclasses.replace(
        agent5_step(),
        input_contract=SentinelContract(
            tuple(spec for spec in contract.specs if spec.name != "props_page")
        ),
    )
    verdict = StageEntryGate().evaluate(dataclasses.replace(entry_context(), step=narrowed))
    assert not verdict.passed
    assert "props_page" in one_message(verdict, "entry_table_unread")


def test_an_input_the_step_reads_with_no_table_row_is_refused():
    """The other direction: an input whose owner the gate could not name."""
    contract = agent5_step().input_contract
    widened = dataclasses.replace(
        agent5_step(),
        input_contract=SentinelContract(
            (*contract.specs, SentinelSpec(name="lesson_memory_card", type="lesson"))
        ),
    )
    verdict = StageEntryGate().evaluate(dataclasses.replace(entry_context(), step=widened))
    assert not verdict.passed
    assert "lesson_memory_card" in one_message(verdict, "entry_table_incomplete")


def test_a_context_with_no_registry_row_still_checks_the_inputs():
    """The cross-check needs a contract; the inputs do not.

    A gate that skipped everything when it could not find a registry row
    would be a gate that a missing row silently disables.
    """
    assert StageEntryGate().evaluate(dataclasses.replace(entry_context(), step=None)).passed
    short = inputs()
    short.pop(VIDEO_BLOCK)
    thin = dataclasses.replace(entry_context(approved=short), step=None)
    assert "video_production" in one_message(StageEntryGate().evaluate(thin), "entry_input_missing")


# ---- the assembler, when an input is absent or damaged -------------------
# The gates above mean none of this reaches a real run. It is here because
# the assembler is what runs if one ever does, and a fake that inverts a
# missing link into an invented one would put a lesson on air with no video.
def video_links(payload: str) -> dict[str, SentinelBlock]:
    return {VIDEO_BLOCK: SentinelBlock(VIDEO_BLOCK, "json", payload)}


def test_an_absent_video_delivery_writes_no_video_lines():
    assert _video_lines({}) == []


def test_a_video_delivery_that_is_not_json_writes_no_video_lines():
    assert _video_lines(video_links("the studio replied in an email")) == []


def test_a_video_delivery_that_is_not_an_object_writes_no_video_lines():
    assert _video_lines(video_links(json.dumps([VIDEO_URL]))) == []


def test_only_a_link_entry_carrying_a_url_reaches_the_page():
    """A malformed entry is dropped rather than written out half-formed."""
    lines = _video_lines(
        video_links(
            json.dumps(
                {
                    "version": 1,
                    "links": [
                        "video 1, see email",
                        {"video": "2"},
                        {"video": "3", "url": "   "},
                        {"video": "4", "url": VIDEO_URL},
                    ],
                }
            )
        )
    )
    assert [line for line in lines if line] == [f"Video 4: {VIDEO_URL}"]


def quiz_block(payload: str) -> dict[str, SentinelBlock]:
    return {QUIZ_BLOCK: SentinelBlock(QUIZ_BLOCK, "json", payload)}


def test_an_absent_selection_yields_no_quiz_items():
    assert _selected_quiz_items({}) == []


def test_a_selection_that_is_not_json_yields_no_quiz_items():
    assert _selected_quiz_items(quiz_block("options: all of them")) == []


def test_a_selection_that_is_not_an_object_yields_no_quiz_items():
    assert _selected_quiz_items(quiz_block(json.dumps(["Q1", "Q2"]))) == []


def test_an_option_that_is_not_an_object_is_dropped_from_the_quiz():
    items = _selected_quiz_items(
        quiz_block(json.dumps({"version": 1, "options": ["Q1", {"id": "Q2"}]}))
    )
    assert items == [{"id": "Q2"}]


def test_an_option_with_no_body_adds_nothing_to_the_quiz_module():
    """The fixed fields still publish. An empty option just is not an item."""
    request = GenerationRequest(
        step_id=SKILL_5,
        inputs=quiz_block(json.dumps({"version": 1, "options": [{"id": "Q1", "body": "  "}]})),
        context={"lesson_id": LESSON_ID, "phase": "2"},
    )
    lines = _quiz_module(request, LESSON_ID, "2")
    assert any("**Status:** draft" in ln for ln in lines)
    assert "Q1" not in "\n".join(lines)


def test_phase_one_omits_lesson_quiz_when_absent_from_inputs():
    """Phase 1 skips Stage 4 and omits Lesson Quiz cleanly."""
    full = inputs("1")
    request = GenerationRequest(
        step_id=SKILL_5,
        inputs=full,
        context={
            "lesson_id": LESSON_ID,
            "phase": "1",
            "unit_number": "1",
            "lesson_number": 1,
            "subject": SUBJECT,
        },
    )
    assembled = FakePayloads().payload(SentinelSpec(name="lms_lesson_page"), request)
    assert "- Lesson Quiz" not in assembled
    assert "- Lesson Game" in assembled
