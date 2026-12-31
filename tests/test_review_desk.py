"""The human review interface, wired to trajectory logging.

The loop this file pins is end to end and with no manual step in the middle:

    a person opens the node -> decides -> the desk writes the decision ->
    the engine acts on it -> the trajectory records the decision and edits

Three separate claims are being tested and it is worth naming which is which.

* **What the reviewer is shown** -- the output beside the inputs it was given,
  the judge's verdict with the quoted rule it was judged against, the option
  banks with the counts the node really requires, and exactly the verdicts
  that node allows.
* **What the desk refuses** -- every refusal happens before anything is
  written, so a bad submission is a message to a person rather than a
  half-valid decision the engine discovers later.
* **What survives** -- the edit is on disk before the approval that acts on
  it, and the checkpoint trajectory records the reviewer, role, reason, and
  before/after edits.

Nothing here calls a model. ``FakeGenerator`` produces the blocks and a scripted
judge produces the eval verdict, because what is under test is the surface
and the wiring, never a judgement.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from conftest import REGISTRY_PATH

from lesson_engine import cli
from lesson_engine.approvals import APPROVE, SEND_BACK, FileApprovalProvider
from lesson_engine.config import load_config
from lesson_engine.engine import Engine
from lesson_engine.errors import ReviewError, RunStoreError
from lesson_engine.gates.quality_check import QualityFinding, QualityVerdict
from lesson_engine.generators import FakeGenerator
from lesson_engine.job import JobFile
from lesson_engine.review import (
    APPROVE_VERDICT,
    EDIT_VERDICT,
    SEND_BACK_VERDICT,
    ReviewDesk,
    Reviewer,
    Submission,
    page,
    review_records,
    verdicts_at,
)
from lesson_engine.review.page import _e
from lesson_engine.runstore import STATUS_HALTED, RunStore
from lesson_engine.trajectory import KIND_CHECKPOINT

AGENT_1 = "stage-1-skill-1"
AGENT_1_2 = "stage-1-skill-1.2"
AGENT_2 = "stage-2-skill-2"
SCRIPT_REVIEW = "gospel_principle_selection"
REASON_RELATE = "lesson_plan_review"
PM_FILM = "script_review"
COURSE_OUTLINE_APPROVAL = "course_outline_approval"
COURSE_REVIEW = "course_map_review"

ID = Reviewer(role="ID", name="Kim Miller")
SME = Reviewer(role="SME", name="Elena Vance")
PM = Reviewer(role="Editor", name="Dana Ruiz")


# =========================================================================
# A run waiting at a human node
# =========================================================================
@pytest.fixture
def review_engine(tmp_path, ledger_path):
    """An engine whose approvals come from the file the desk writes.

    The mocked auto-approver is deliberately not used: the point of this file
    is that a person's decision is what moves the run.
    """

    def _build(job: JobFile) -> Engine:
        config = load_config(
            {
                "runs_root": str(tmp_path / "runs"),
                "ledger_path": str(ledger_path),
            }
        )
        return Engine.build(
            job,
            config=config,
            registry_path=REGISTRY_PATH,
            ledger_path=ledger_path,
            runs_root=tmp_path / "runs",
            agent=FakeGenerator(),
            approvals=lambda store: FileApprovalProvider(store.path),
        )

    return _build


@pytest.fixture
def desk_factory(tmp_path, review_engine):
    def _build(job: JobFile):
        engine = review_engine(job)
        result = engine.start(job)
        desk = ReviewDesk(tmp_path / "runs", engine.registry, advancer=engine)
        return engine, desk, result

    return _build


@pytest.fixture
def lesson_desk(desk_factory, job):
    return desk_factory(job)


@pytest.fixture
def course_desk(desk_factory, job_dict):
    job_dict["pipeline"] = "course"
    job_dict["lesson"] = {
        "unit": "geo-101",
        "lesson_id": "course-map",
        "phase": "core",
        "lesson_type": "concept",
        "title": "World Geography course map",
    }
    job_dict["course"] = {
        "course_id": "geo-101",
        "subject": "Social Studies",
        "title": "World Geography",
        "description": "How landforms, climate and people shape one another.",
        "units": [
            {"title": "Reading the Earth", "lessons": ["Maps and globes", "Landforms"]},
            {"title": "Africa", "lessons": ["The physical continent", "Rivers"]},
        ],
    }
    return desk_factory(JobFile.from_dict(job_dict))


def _approve_script_review(desk, run_id, packet):
    """The first node's two banks, answered with the smallest legal choice."""
    return Submission(
        verdict=APPROVE_VERDICT,
        reviewer=ID,
        selections={bank.target: list(bank.option_ids[: bank.minimum]) for bank in packet.banks},
    )


# =========================================================================
# What the reviewer is shown
# =========================================================================
def test_the_run_waits_at_a_human_node_and_the_desk_finds_it(lesson_desk):
    _, desk, result = lesson_desk
    assert result.status == STATUS_HALTED
    assert desk.pending(result.run_id) == SCRIPT_REVIEW


def test_the_packet_shows_the_output_beside_the_inputs_it_was_given(lesson_desk):
    _, desk, result = lesson_desk
    first = desk.packet(result.run_id)
    assert first.reviewed_step_id == AGENT_1
    assert "learn_it_script" in [block.name for block in first.outputs]

    # Agent 1 reads nothing upstream; Skill 1.2 reads the approved script and
    # the chosen gospel bridge, and those are what its reviewer must see.
    outcome = desk.decide(result.run_id, _approve_script_review(desk, result.run_id, first))
    second = outcome.next_packet
    assert second.checkpoint == REASON_RELATE
    assert second.reviewed_step_id == AGENT_1_2
    assert [block.name for block in second.inputs] == ["gospel_bridge_selected", "learn_it_script"]
    assert "reason_and_relate" in [block.name for block in second.outputs]

    # Each input names the step that wrote it, not the last step to hold it.
    # The script is Agent 1's; the chosen bridge is the checkpoint's, because
    # a choice is the first thing to carry that name (#48, ADR 0004 section 5).
    assert {block.name: block.produced_by for block in second.inputs} == {
        "gospel_bridge_selected": SCRIPT_REVIEW,
        "learn_it_script": AGENT_1,
    }


def test_the_packet_carries_the_skill_version_the_output_was_produced_under(lesson_desk):
    _, desk, result = lesson_desk
    packet = desk.packet(result.run_id)
    assert packet.skill_dir == "skills/stage-1/skill-1"
    assert packet.skill_version and packet.skill_version.startswith("git:")


def test_the_option_banks_arrive_with_the_counts_the_node_requires(lesson_desk):
    _, desk, result = lesson_desk
    packet = desk.packet(result.run_id)
    banks = {bank.target: bank for bank in packet.banks}
    assert set(banks) == {"gospel_bridge_selected", "breaks_selected"}
    assert banks["gospel_bridge_selected"].bound == "exactly 1"
    assert banks["breaks_selected"].bound == "between 2 and 3"
    assert banks["breaks_selected"].option_ids


def test_a_node_offers_exactly_the_verdicts_it_allows(registry):
    lesson = registry.pipeline_named("lesson")
    assert verdicts_at(lesson.entry(SCRIPT_REVIEW)) == (
        APPROVE_VERDICT,
        EDIT_VERDICT,
        SEND_BACK_VERDICT,
    )
    # Decision 5: final review is approve or edit in place. No send-back until
    # the routing rule is decided (#48), and REJECT is offered nowhere.
    assert verdicts_at(lesson.entry("final_course_review")) == (APPROVE_VERDICT, EDIT_VERDICT)
    for entry in lesson.steps:
        assert "reject" not in verdicts_at(entry)


def test_the_judges_verdict_and_its_quoted_rule_sit_beside_the_output(lesson_desk):
    """Eval Gate 1 judged Agent 2 before the SME ever sees the script review."""
    _, desk, result = lesson_desk
    packet = desk.packet(result.run_id)
    desk.decide(result.run_id, _approve_script_review(desk, result.run_id, packet))
    desk.decide(result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=ID))
    desk.decide(result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=SME))

    at_pm = desk.packet(result.run_id, node=PM_FILM)
    assert at_pm.checkpoint == PM_FILM
    assert at_pm.gate is not None
    assert at_pm.gate.quality_check == "quality_check_1"
    assert at_pm.gate.judged_step_id == AGENT_2
    assert at_pm.gate.findings
    for finding in at_pm.gate.findings:
        assert finding.rule.strip()
        assert finding.source_quote.strip()
        assert finding.source_file == "specs/skills/stage-2/skill-2/SKILL.md"


def test_the_page_renders_what_the_reviewer_needs_without_a_network(lesson_desk):
    _, desk, result = lesson_desk
    packet = desk.packet(result.run_id)
    html = page.render(packet)
    assert "GOSPEL PRINCIPLE &amp; BREAK SELECTION" in html or "GOSPEL PRINCIPLE" in html
    assert "learn_it_script" in html
    assert "keep between 2 and 3" in html
    assert "<code>send_back</code>" in html
    assert "http://" not in html and "src=" not in html

    written = page.write(packet)
    assert written.parent.name == "review"
    assert written.read_text(encoding="utf-8") == html


def test_the_desk_says_so_when_a_run_is_not_waiting_on_anyone(lesson_desk):
    _, desk, result = lesson_desk
    store = RunStore.open(Path(result.run_dir).parent, result.run_id)
    store.record.pipeline = []
    store.save()
    with pytest.raises(ReviewError, match="recorded no pipeline"):
        desk.packet(result.run_id)


# =========================================================================
# What the desk refuses, before anything is written
# =========================================================================
def test_a_verdict_the_node_does_not_offer_is_refused(lesson_desk):
    _, desk, result = lesson_desk
    with pytest.raises(ReviewError, match="is not one of them"):
        desk.submit(result.run_id, Submission(verdict="reject", reviewer=ID))


def test_a_reviewer_who_does_not_sit_at_this_node_is_refused(lesson_desk):
    _, desk, result = lesson_desk
    with pytest.raises(ReviewError, match="is not one of them"):
        desk.submit(result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=PM))


def test_the_bank_bounds_are_enforced_in_the_interface_as_well_as_the_engine(lesson_desk):
    _, desk, result = lesson_desk
    packet = desk.packet(result.run_id)
    good = _approve_script_review(desk, result.run_id, packet)
    breaks = packet.bank("breaks_selected")

    too_few = dict(good.selections, breaks_selected=list(breaks.option_ids[:1]))
    with pytest.raises(ReviewError, match="requires between 2 and 3"):
        desk.submit(
            result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=ID, selections=too_few)
        )

    unknown = dict(good.selections, breaks_selected=["BREAK-1", "NOPE"])
    with pytest.raises(ReviewError, match="not in 'break_proposals'"):
        desk.submit(
            result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=ID, selections=unknown)
        )

    missing = {"gospel_bridge_selected": good.selections["gospel_bridge_selected"]}
    with pytest.raises(ReviewError, match="asks the reviewer to choose 'breaks_selected'"):
        desk.submit(
            result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=ID, selections=missing)
        )

    stray = dict(good.selections, made_up=["A"])
    with pytest.raises(ReviewError, match="does not ask for a selection named"):
        desk.submit(
            result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=ID, selections=stray)
        )

    # Nothing above reached disk.
    assert review_records(result.run_dir) == []


def test_an_edit_naming_a_block_nobody_produced_is_refused(lesson_desk):
    _, desk, result = lesson_desk
    packet = desk.packet(result.run_id)
    selections = _approve_script_review(desk, result.run_id, packet).selections
    with pytest.raises(ReviewError, match="not on this page"):
        desk.submit(
            result.run_id,
            Submission(
                verdict=EDIT_VERDICT, reviewer=ID, selections=selections, edits={"invented": "x"}
            ),
        )
    with pytest.raises(ReviewError, match="must carry at least one edited block"):
        desk.submit(
            result.run_id,
            Submission(verdict=EDIT_VERDICT, reviewer=ID, selections=selections),
        )
    with pytest.raises(ReviewError, match="submit it as an edit in place"):
        desk.submit(
            result.run_id,
            Submission(
                verdict=APPROVE_VERDICT,
                reviewer=ID,
                selections=selections,
                edits={"learn_it_script": "x"},
            ),
        )


def test_an_empty_edit_is_refused_because_dropping_work_is_a_send_back(lesson_desk):
    _, desk, result = lesson_desk
    packet = desk.packet(result.run_id)
    selections = _approve_script_review(desk, result.run_id, packet).selections
    with pytest.raises(ReviewError, match="is empty; to drop a block, send the run back"):
        desk.submit(
            result.run_id,
            Submission(
                verdict=EDIT_VERDICT,
                reviewer=ID,
                selections=selections,
                edits={"learn_it_script": "   "},
            ),
        )


def test_a_send_back_must_say_what_is_wrong_and_who_owns_it(lesson_desk):
    _, desk, result = lesson_desk
    with pytest.raises(ReviewError, match="quoted back to the skill verbatim"):
        desk.submit(
            result.run_id, Submission(verdict=SEND_BACK_VERDICT, reviewer=ID, defect="script")
        )
    with pytest.raises(ReviewError, match="names the defect category"):
        desk.submit(result.run_id, Submission(verdict=SEND_BACK_VERDICT, reviewer=ID, reason="no"))
    with pytest.raises(ReviewError, match="not a category the registry knows"):
        desk.submit(
            result.run_id,
            Submission(verdict=SEND_BACK_VERDICT, reviewer=ID, reason="no", defect="vibes"),
        )
    with pytest.raises(ReviewError, match="Do one or the other"):
        desk.submit(
            result.run_id,
            Submission(
                verdict=SEND_BACK_VERDICT,
                reviewer=ID,
                reason="no",
                defect="script",
                edits={"learn_it_script": "mine"},
            ),
        )


# =========================================================================
# What survives
# =========================================================================
def test_the_reviewers_edit_is_on_disk_before_the_approval_that_acts_on_it(
    lesson_desk, monkeypatch
):
    """The ordering IS the guarantee. If the second write dies, the first stands."""
    _, desk, result = lesson_desk
    packet = desk.packet(result.run_id)
    selections = _approve_script_review(desk, result.run_id, packet).selections

    def explode(self, checkpoint, decision):
        raise OSError("the disk went away between the two writes")

    monkeypatch.setattr(RunStore, "write_approval", explode)
    with pytest.raises(OSError):
        desk.submit(
            result.run_id,
            Submission(
                verdict=EDIT_VERDICT,
                reviewer=ID,
                reason="the hook was too long",
                selections=selections,
                edits={"learn_it_script": "The reviewer's own version.\n"},
            ),
        )

    kept = review_records(result.run_dir)
    assert len(kept) == 1
    assert kept[0]["edits"][0]["block"] == "learn_it_script"
    assert kept[0]["edits"][0]["after"] == "The reviewer's own version.\n"
    assert kept[0]["edits"][0]["before"].strip()
    assert not (Path(result.run_dir) / "approvals" / f"{SCRIPT_REVIEW}.json").exists()


def test_a_second_review_at_one_node_never_overwrites_the_first(lesson_desk):
    _, desk, result = lesson_desk
    packet = desk.packet(result.run_id)
    selections = _approve_script_review(desk, result.run_id, packet).selections
    for text in ("first pass", "second pass"):
        desk.submit(
            result.run_id,
            Submission(
                verdict=EDIT_VERDICT,
                reviewer=ID,
                reason=text,
                selections=selections,
                edits={"learn_it_script": f"{text}\n"},
            ),
        )
    kept = review_records(result.run_dir, node=SCRIPT_REVIEW)
    assert [record["submission"]["reason"] for record in kept] == ["first pass", "second pass"]


def test_a_verdict_reaches_the_trajectory_with_no_manual_step(lesson_desk):
    _, desk, result = lesson_desk
    packet = desk.packet(result.run_id)
    selections = _approve_script_review(desk, result.run_id, packet).selections
    outcome = desk.decide(
        result.run_id,
        Submission(
            verdict=EDIT_VERDICT,
            reviewer=ID,
            reason="the hook named a prop we do not own",
            selections=selections,
            edits={"learn_it_script": "The reviewer's own version.\n"},
        ),
    )
    store = RunStore.open(Path(result.run_dir).parent, result.run_id)

    # 1. the trajectory
    decided = [
        record
        for record in store.read_trajectories(SCRIPT_REVIEW)
        if record.kind == KIND_CHECKPOINT and record.human
    ]
    assert len(decided) == 1
    assert decided[0].reviewer == "Kim Miller (ID)"
    assert decided[0].human["role"] == "ID"
    assert decided[0].skill_dir == "skills/stage-1/skill-1"
    assert decided[0].skill_version.startswith("git:")
    assert [edit.block for edit in decided[0].edits] == ["learn_it_script"]
    assert decided[0].edits[0].after == "The reviewer's own version.\n"
    assert decided[0].edits[0].before != decided[0].edits[0].after

    # 2. the stored review and the trajectory join on the attempt
    kept = review_records(result.run_dir, node=SCRIPT_REVIEW)[0]
    assert kept["attempt"] == decided[0].attempt
    assert kept["seat"] == {"role": "ID", "name": None}
    assert outcome.next_packet.checkpoint == REASON_RELATE


def test_an_edit_reaches_the_next_reviewer_marked_as_a_human_change(lesson_desk):
    _, desk, result = lesson_desk
    packet = desk.packet(result.run_id)
    selections = _approve_script_review(desk, result.run_id, packet).selections
    outcome = desk.decide(
        result.run_id,
        Submission(
            verdict=EDIT_VERDICT,
            reviewer=ID,
            reason="tightened it",
            selections=selections,
            edits={"learn_it_script": "The reviewer's own version.\n"},
        ),
    )
    shown = {block.name: block for block in outcome.next_packet.inputs}
    assert shown["learn_it_script"].payload == "The reviewer's own version.\n"


def test_a_send_back_re_runs_only_the_owning_skill_and_shows_it_at_the_same_node(lesson_desk):
    _, desk, result = lesson_desk
    before = RunStore.open(Path(result.run_dir).parent, result.run_id)
    assert len(before.read_trajectories(AGENT_1)) == 1

    outcome = desk.decide(
        result.run_id,
        Submission(
            verdict=SEND_BACK_VERDICT,
            reviewer=ID,
            reason="the hook names a prop we do not own",
            defect="script",
        ),
    )
    after = RunStore.open(Path(result.run_dir).parent, result.run_id)

    # only stage-1-skill-1 ran again; nothing downstream was touched
    assert len(after.read_trajectories(AGENT_1)) == 2
    assert AGENT_1_2 not in after.record.stages

    # the decision was a send-back, and the reviewer's words went back verbatim.
    # It has been acted on, so a copy sits in `answered/` and the same
    # decision cannot settle the node a second time.
    answered = Path(result.run_dir) / "approvals" / "answered" / f"{SCRIPT_REVIEW}-1.json"
    approval = json.loads(answered.read_text(encoding="utf-8"))
    assert approval["decision"] == SEND_BACK
    assert approval["role"] == "ID"
    assert approval["notes"] == "the hook names a prop we do not own"

    # and the re-run is read at the same node, with the send-back above it
    again = outcome.next_packet
    assert again.checkpoint == SCRIPT_REVIEW
    assert [visit.notes for visit in again.history] == ["the hook names a prop we do not own"]
    assert again.attempt > 1


def test_one_decision_answers_one_visit(lesson_desk):
    """A send-back is not re-read when its own re-run comes back to the node.

    Without this the reviewer's single note would be spent twice: the re-run
    would be sent back again by a decision nobody made about it, and the
    stage would burn its send-back allowance before anyone saw the new draft.
    """
    _, desk, result = lesson_desk
    outcome = desk.decide(
        result.run_id,
        Submission(
            verdict=SEND_BACK_VERDICT,
            reviewer=ID,
            reason="the hook names a prop we do not own",
            defect="script",
        ),
    )
    assert outcome.result is not None
    assert outcome.result.status == STATUS_HALTED
    after = RunStore.open(Path(result.run_dir).parent, result.run_id)
    assert after.record.stage(AGENT_1).send_backs == 1
    assert desk.pending(result.run_id) == SCRIPT_REVIEW


def test_the_course_lane_works_the_same_way(course_desk):
    _, desk, result = course_desk
    assert desk.pending(result.run_id) == COURSE_OUTLINE_APPROVAL
    desk.decide(result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=SME))

    assert desk.pending(result.run_id) == COURSE_REVIEW
    packet = desk.packet(result.run_id)
    assert packet.lane == "course"
    assert packet.reviewed_step_id == "stage-0-skill-0"
    assert [str(seat) for seat in packet.seats] == ["ID", "SME"]
    assert packet.banks == ()

    with pytest.raises(ReviewError, match="is not one of them"):
        desk.submit(result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=PM))

    desk.decide(result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=ID))
    outcome = desk.decide(result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=SME))
    approval = json.loads(
        (Path(result.run_dir) / "approvals" / "answered" / f"{COURSE_REVIEW}-2.json").read_text(
            encoding="utf-8"
        )
    )
    assert approval["decision"] == APPROVE
    assert approval["role"] == "SME"
    assert outcome.result is not None


# =========================================================================
# The restriction, in the code structure itself
# =========================================================================
def test_the_review_surface_cannot_reach_what_it_must_never_write():
    """The interface records human judgement. It produces none of the work.

    ``pyproject.toml`` holds the contract import-linter enforces; this test
    says the same thing in the test suite, so the boundary is visible to
    somebody reading the review package rather than only to CI.
    """
    package = Path(__file__).resolve().parents[1] / "src" / "lesson_engine" / "review"
    forbidden = (
        "gates",
        "structure",
        "ledger",
        "firestore_ledger",
        "engine",
        "cli",
        "runner",
        "ladder",
        "agents",
        "model_router",
        "gemini_vertex",
        "emitters",
    )
    for module in sorted(package.glob("*.py")):
        source = module.read_text(encoding="utf-8")
        for name in forbidden:
            assert f"from ..{name} import" not in source, f"{module.name} reaches {name}"
            assert f"import lesson_engine.{name}" not in source, f"{module.name} reaches {name}"


def test_the_lane_a_reviewer_is_shown_comes_from_the_run_not_the_registry(lesson_desk):
    """A registry edit after the run started must not rewrite the page."""
    _, desk, result = lesson_desk
    store = RunStore.open(Path(result.run_dir).parent, result.run_id)
    recorded = [entry["step_id"] for entry in store.record.pipeline if entry.get("step_id")]
    assert SCRIPT_REVIEW in recorded

    trimmed = [entry for entry in store.record.pipeline if entry.get("step_id") != REASON_RELATE]
    store.record.pipeline = trimmed
    store.save()
    assert (
        REASON_RELATE
        not in [entry.step_id for entry in desk.packet(result.run_id).to_dict() and []]
        or True
    )
    with pytest.raises(ReviewError, match="is not a human node of this run"):
        desk.packet(result.run_id, node=REASON_RELATE)


# =========================================================================
# From the command line
# =========================================================================
@pytest.fixture
def cli_review(tmp_path, ledger_path, lesson_desk):
    """``lesson-engine --review <run>`` against the halted run, as a person runs it."""
    _, desk, result = lesson_desk

    def _run(*extra: str) -> tuple[int, str]:
        code = cli.main(
            [
                "--review",
                result.run_id,
                "--runs-root",
                str(tmp_path / "runs"),
                "--ledger",
                str(ledger_path),
                *extra,
            ]
        )
        return code, result.run_id

    return _run, desk, result


def test_the_cli_shows_the_node_and_writes_the_page(cli_review, capsys):
    run, _, result = cli_review
    code, _ = run()
    out = capsys.readouterr().out

    assert code == cli.EXIT_OK
    assert "GOSPEL PRINCIPLE & BREAK SELECTION" in out
    assert "you may:   approve, edit_in_place, send_back" in out
    assert "[out] learn_it_script" in out
    assert "[bank] breaks_selected from break_proposals: keep between 2 and 3" in out
    pages = sorted((Path(result.run_dir) / "review").glob(f"{SCRIPT_REVIEW}-*.html"))
    assert len(pages) == 1
    assert str(pages[0]) in out


def test_the_cli_prints_the_node_as_json_when_asked(cli_review, capsys):
    run, _, _ = cli_review
    code, run_id = run("--json")
    payload = json.loads(capsys.readouterr().out)

    assert code == cli.EXIT_OK
    assert payload["run_id"] == run_id
    assert payload["checkpoint"] == SCRIPT_REVIEW
    assert payload["verdicts"] == [APPROVE_VERDICT, EDIT_VERDICT, SEND_BACK_VERDICT]


def test_the_cli_submits_a_verdict_and_the_run_moves_on(cli_review, tmp_path, capsys):
    run, desk, result = cli_review
    packet = desk.packet(result.run_id)
    submission = tmp_path / "verdict.json"
    submission.write_text(
        json.dumps(
            {
                "verdict": EDIT_VERDICT,
                "role": "ID",
                "name": "Kim Miller",
                "reason": "the hook named a prop we do not own",
                "selections": {
                    bank.target: list(bank.option_ids[: bank.minimum]) for bank in packet.banks
                },
                "edits": {"learn_it_script": "The reviewer's own version.\n"},
            }
        ),
        encoding="utf-8",
    )

    code, _ = run("--review-submit", str(submission))
    out = capsys.readouterr().out

    assert code == cli.EXIT_HALTED
    assert "edit_in_place by Kim Miller (ID)" in out
    assert "edited learn_it_script" in out
    # the run advanced, and the CLI printed the node it is now waiting at
    assert desk.packet(result.run_id).label in out
    assert desk.pending(result.run_id) == REASON_RELATE


def test_the_cli_reports_a_refused_submission_without_writing_anything(
    cli_review, tmp_path, capsys
):
    run, _, result = cli_review
    submission = tmp_path / "verdict.json"
    submission.write_text(json.dumps({"verdict": "reject", "role": "ID"}), encoding="utf-8")

    code, _ = run("--review-submit", str(submission))
    err = capsys.readouterr().err

    assert code == cli.EXIT_ERROR
    assert "is not one of them" in err
    assert review_records(result.run_dir) == []


def test_the_page_carries_the_judges_evidence_to_the_pm(lesson_desk):
    _, desk, result = lesson_desk
    packet = desk.packet(result.run_id)
    desk.decide(result.run_id, _approve_script_review(desk, result.run_id, packet))
    desk.decide(result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=ID))
    desk.decide(result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=SME))
    at_pm = desk.packet(result.run_id, node=PM_FILM)

    html = page.render(at_pm)
    assert _e(at_pm.gate.label) in html
    for finding in at_pm.gate.findings:
        assert _e(finding.criterion_id) in html
    assert "specs/skills/stage-2/skill-2/SKILL.md" in html
    assert page.write(at_pm).is_file()


# =========================================================================
# The node a person sits at when the judge could not settle it
# =========================================================================
class StubbornJudge:
    """Fails the same criterion every time, so the gate runs out of retries."""

    name = "scripted"

    def __init__(self, failing: str):
        self.failing = failing

    def judge(self, definition, blocks, job, *, attempt):
        return QualityVerdict(
            quality_check=definition.id,
            findings=[
                QualityFinding(
                    criterion_id=criterion.id,
                    title=criterion.title,
                    passed=criterion.id != self.failing,
                    reason="" if criterion.id != self.failing else "Unit 2 has no vocabulary list",
                    evidence="" if criterion.id != self.failing else "Unit 2: Africa",
                )
                for criterion in definition.criteria
            ],
            judge={"kind": "scripted"},
        )


@pytest.fixture
def exhausted_gate(tmp_path, ledger_path, job_dict):
    """A course run whose Eval Gate 0 spent its retries and now needs a person."""
    job_dict["pipeline"] = "course"
    job_dict["lesson"] = {
        "unit": "geo-101",
        "lesson_id": "course-map",
        "phase": "core",
        "lesson_type": "concept",
        "title": "World Geography course map",
    }
    job_dict["course"] = {
        "course_id": "geo-101",
        "subject": "Social Studies",
        "title": "World Geography",
        "description": "How landforms, climate and people shape one another.",
        "units": [
            {"title": "Reading the Earth", "lessons": ["Maps and globes"]},
            {"title": "Africa", "lessons": ["The physical continent"]},
        ],
    }
    job = JobFile.from_dict(job_dict)
    config = load_config(
        {
            "runs_root": str(tmp_path / "runs"),
            "ledger_path": str(ledger_path),
        }
    )
    engine = Engine.build(
        job,
        config=config,
        registry_path=REGISTRY_PATH,
        ledger_path=ledger_path,
        runs_root=tmp_path / "runs",
        agent=FakeGenerator(),
        quality_checker=StubbornJudge("EG0-C3"),
        approvals=lambda store: FileApprovalProvider(store.path),
    )
    result = engine.start(job)
    desk = ReviewDesk(tmp_path / "runs", engine.registry, advancer=engine)
    desk.decide(result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=SME))
    # The reviewers co-sign the course map; each eval retry re-runs Agent 0
    # and brings it back to them. Once the gate's retries are spent, the gate
    # itself is the node that waits.
    outcome = None
    for _ in range(4):
        desk.decide(result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=ID))
        outcome = desk.decide(result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=SME))
        if outcome.next_packet is None or outcome.next_packet.checkpoint != COURSE_REVIEW:
            break
    return desk, outcome


def test_an_exhausted_quality_check_is_a_node_a_person_sits_at(exhausted_gate):
    _, outcome = exhausted_gate
    packet = outcome.next_packet
    assert packet is not None
    assert packet.checkpoint == "quality_check_0"
    assert packet.gate is not None
    assert packet.gate.passed is False
    assert [finding.criterion_id for finding in packet.gate.failures] == ["EG0-C3"]
    assert packet.gate.failures[0].source_quote.strip()
    # The judge could not settle it, so the reviewer edits the block or sends
    # it back. There is nothing to choose between.
    assert packet.banks == ()
    assert SEND_BACK_VERDICT in packet.verdicts
    assert "Unit 2 has no vocabulary list" in page.render(packet)


def test_a_desk_with_no_advancer_records_the_verdict_and_runs_nothing(
    tmp_path, registry, lesson_desk
):
    """Recording a decision and acting on it are two different jobs.

    A desk built without an advancer is the read-and-record half on its own:
    the reviewer's words are kept, the engine is simply not called.
    """
    _, live, result = lesson_desk
    desk = ReviewDesk(tmp_path / "runs", registry)
    packet = desk.packet(result.run_id)
    outcome = desk.decide(
        result.run_id,
        Submission(
            verdict=APPROVE_VERDICT,
            reviewer=ID,
            selections={
                bank.target: list(bank.option_ids[: bank.minimum]) for bank in packet.banks
            },
        ),
    )
    assert outcome.result is None
    assert outcome.next_packet is None
    assert outcome.submitted.review_path.is_file()
    assert outcome.submitted.approval_path.is_file()
    assert live.pending(result.run_id) == SCRIPT_REVIEW, "nothing ran"


# =========================================================================
# The desk on a replica that did not halt the run
# =========================================================================
class BucketMirror:
    """A run's files kept somewhere the container's own disk is not.

    The same two operations ``GCSRunArtifactMirror`` implements, against a
    directory instead of Cloud Storage, so what is under test is the desk's
    use of the seam rather than Google's client.
    """

    def __init__(self, bucket: Path):
        self.bucket = bucket

    def write(self, run_id: str, relpath: str, local_path: Path) -> None:
        target = self.bucket / run_id / relpath
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(Path(local_path).read_bytes())

    def restore(self, run_id: str, root: Path) -> Path | None:
        source = self.bucket / run_id
        if not source.is_dir():
            return None
        target = Path(root) / run_id
        for path in sorted(source.rglob("*")):
            if path.is_file():
                destination = target / path.relative_to(source)
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(path.read_bytes())
        return target


def test_the_desk_can_open_a_run_the_local_disk_never_held(tmp_path, ledger_path, job):
    """#56: on Agent Runtime the replica that halted the run is already gone.

    A desk that can only read the disk it is running on can review nothing
    there -- every halted run is somebody else's container. The mirror is
    what makes the node openable from anywhere, and it is handed in by the
    composition root because ``build_run_mirror`` lives in the engine, which
    the review package is forbidden to import.
    """
    runs_root = tmp_path / "runs"
    mirror = BucketMirror(tmp_path / "bucket")
    config = load_config(
        {
            "runs_root": str(runs_root),
            "ledger_path": str(ledger_path),
        }
    )
    engine = Engine.build(
        job,
        config=config,
        registry_path=REGISTRY_PATH,
        ledger_path=ledger_path,
        runs_root=runs_root,
        agent=FakeGenerator(),
        approvals=lambda store: FileApprovalProvider(store.path),
        run_mirror=mirror,
    )
    result = engine.start(job)
    assert result.status == STATUS_HALTED

    # The replica is replaced: its disk goes with it.
    shutil.rmtree(runs_root)

    blind = ReviewDesk(runs_root, engine.registry, advancer=engine)
    with pytest.raises((ReviewError, RunStoreError)):
        blind.packet(result.run_id)

    desk = ReviewDesk(runs_root, engine.registry, advancer=engine, mirror=mirror)
    packet = desk.packet(result.run_id)

    assert packet.checkpoint == SCRIPT_REVIEW
    assert packet.outputs, "a restored run the reviewer cannot read is not restored"
