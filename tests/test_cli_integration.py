"""Integration: one full CLI run of one lesson, mocked model, zero external calls.

The lesson pipeline is Agents 1-5 of the ID Guide: eight stages with eight
human checkpoints between them. In mocked mode the checkpoints are approved
by the `mock-approver`, so a run goes end to end without a person -- and the
run directory records every one of those approvals as what it was.
"""

from __future__ import annotations

import json
import sqlite3

import pytest

from lesson_engine import cli
from lesson_engine.registry import skill_folder_for, step_identity

STAGES = (
    "stage-1-skill-1",
    "stage-1-skill-1.2",
    "stage-2-skill-2",
    "stage-3-skill-3.1",
    "stage-3-skill-3.2",
    "stage-4-skill-4",
    "stage-5-skill-5",
    "emit",
)

CHECKPOINTS = (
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

#: The run record interleaves stages and checkpoints in pipeline order.
RECORD_ORDER = (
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
)

STAGE_FILES = {
    "generation_request.json",
    "raw_output.txt",
    "sentinels.json",
    "gates.json",
    "manifest.json",
    "spec_precedence.json",
}


@pytest.fixture(autouse=True)
def no_network_no_credentials(monkeypatch):
    """Any HTTP call, or any credential in the environment, fails the test."""
    import requests

    def _forbidden(*args, **kwargs):  # pragma: no cover - only runs on failure
        raise AssertionError(f"the mocked run attempted a network call: {args} {kwargs}")

    for name in ("get", "post", "put", "patch", "delete", "request"):
        monkeypatch.setattr(requests, name, _forbidden)
    monkeypatch.setattr(requests.sessions.Session, "request", _forbidden)

    for var in ("ANTHROPIC_API_KEY", "NOTION_API_TOKEN", "NOTION_PARENT_PAGE_ID", "GITHUB_TOKEN"):
        monkeypatch.delenv(var, raising=False)


@pytest.fixture
def cli_args(tmp_path, job_file):
    return [
        "--job",
        str(job_file),
        "--runs-root",
        str(tmp_path / "runs"),
        "--ledger",
        str(tmp_path / "ledger.sqlite3"),
    ]


@pytest.fixture
def completed_run(tmp_path, cli_args, capsys):
    code = cli.main(cli_args)
    out = capsys.readouterr().out
    run_dir = next((tmp_path / "runs").glob("*-*"))
    return code, out, run_dir


def _stage_lines(out: str) -> dict[str, str]:
    lines = {}
    for line in out.splitlines():
        if "[ok  ]" in line:
            slug = line.split("[ok  ]", 1)[1].split()[0]
            lines[slug] = line
    return lines


def test_cli_run_completes(completed_run):
    code, out, _ = completed_run
    assert code == cli.EXIT_OK
    assert ": complete" in out
    assert "all stages passed" in out


def test_stdout_reports_every_stage_checkpoint_and_the_emit(completed_run):
    _, out, _ = completed_run
    assert list(_stage_lines(out)) == list(STAGES)
    for checkpoint in CHECKPOINTS:
        assert f"[gate] {checkpoint}: approved by mock-approver" in out
    assert "[emit] notion: dry_run" in out


def test_run_directory_holds_every_artefact(completed_run):
    _, _, run_dir = completed_run

    for name in ("job.json", "run.json", "ledger_snapshot.json", "emit.json", "registers.json"):
        assert (run_dir / name).is_file(), name
    for name in CHECKPOINTS:
        assert (run_dir / "checkpoints" / f"{name}.json").is_file(), name

    for stage in STAGES:
        stage_dir = run_dir / "stages" / stage
        assert {p.name for p in stage_dir.iterdir()} == STAGE_FILES, stage


def test_selection_checkpoints_leave_the_chosen_blocks_as_sentinels(completed_run):
    """A checkpoint that SELECTS writes the reviewer's picks as sentinels of
    its own, so the downstream stage reads `breaks_selected` the same way it
    reads any stage's output -- by name, from the run directory."""
    _, _, run_dir = completed_run

    def sentinels(name: str) -> dict:
        path = run_dir / "stages" / name / "sentinels.json"
        return json.loads(path.read_text(encoding="utf-8"))

    assert set(sentinels("gospel_principle_selection")) == {
        "gospel_bridge_selected",
        "breaks_selected",
    }
    assert set(sentinels("apply_it_selection")) == {"apply_it_options_selected"}
    assert set(sentinels("assessment_selection")) == {"lesson_quiz_selected"}
    # Review-only checkpoints select nothing and so leave no sentinel file.
    for name in (
        "lesson_plan_review",
        "apply_it_cleanup_review",
        "final_lesson_approval",
        "script_review",
        "technical_script_edit",
        "video_handoff",
        "final_course_review",
    ):
        assert not (run_dir / "stages" / name).exists(), name


def test_run_record_pins_the_specs_and_every_stage(completed_run):
    _, _, run_dir = completed_run
    record = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))

    assert record["status"] == "complete"
    assert record["job"]["lesson"]["lesson_id"] == "u01-l01"
    assert set( record["stages"] ) == set( RECORD_ORDER )
    assert {s["status"] for s in record["stages"].values()} == {"passed"}

    stamp = record["spec_stamp"]
    assert stamp["commit_sha"].startswith("localtree-")
    # Every stage's chain includes its own house-style copy (decision D-3),
    # so one appears in the stamp per stage that ran.
    for stage in STAGES:
        folder = skill_folder_for(*step_identity({"step_id": stage}, "test"))
        assert stamp["files"][f"{folder}/spec/00_house_style.md"], stage

    # per-stage SHAs too, so a stage can be traced to the exact spec text.
    # The sample job's phase is "core", which has no P<phase>.md override, so
    # the resolved chain is the hand-authored entry point plus the folder's
    # spec/ law: the shared house style and the stage's own document.
    assert set(record["stages"]["stage-1-skill-1"]["spec_files"]) == {
        "skills/stage-1/skill-1/SKILL.md",
        "skills/stage-1/skill-1/spec/00_house_style.md",
        "skills/stage-1/skill-1/spec/research_script.md",
    }
    assert record["history"][0]["event"] == "run_started"


def test_sentinels_are_persisted_and_handed_off_by_name(completed_run):
    _, _, run_dir = completed_run

    def sentinels(stage: str) -> dict:
        return json.loads(
            (run_dir / "stages" / stage / "sentinels.json").read_text(encoding="utf-8")
        )

    def request(stage: str) -> dict:
        return json.loads(
            (run_dir / "stages" / stage / "generation_request.json").read_text(encoding="utf-8")
        )

    # Step 1.1 emits the script plus the option banks the reviewer picks from.
    assert set(sentinels("stage-1-skill-1")) == {
        "learn_it_script",
        "vocabulary_terms",
        "break_proposals",
        "gospel_bridge_options",
        "research_validation_report",
    }
    assert set(sentinels("stage-4-skill-4")) == {"lesson_quiz_bank"}
    assert sentinels("stage-5-skill-5")["lms_lesson_page"]["durable_block_id"] == (
        "blk-stage-5-skill-5-lms_lesson_page"
    )

    # Step 2 reads the reviewer's break selection, not the raw proposals.
    production = request("stage-2-skill-2")
    assert "breaks_selected" in production["inputs"]
    assert "break_proposals" not in production["inputs"]

    # Step 3's cleanup half reads the Apply It options the reviewer kept.
    assert "apply_it_options_selected" in request("stage-3-skill-3.2")["inputs"]

    # Step 5 assembles from every upstream stage plus the selected quiz.
    prep = request("stage-5-skill-5")
    assert {
        "lesson_quiz_selected",
        "props_page",
        "scripts_page",
        "research_modules_final",
        "materials_module",
    } <= set(prep["inputs"])

    # the emit stage consumed the prep page and the LMS record, resolved by name
    assert set(request("emit")["inputs"]) == {"lms_lesson_page", "lms_record_manifest"}


def test_gate_results_are_recorded_for_each_stage(completed_run):
    _, _, run_dir = completed_run
    gates = json.loads(
        (run_dir / "stages" / "stage-1-skill-1" / "gates.json").read_text(encoding="utf-8")
    )

    assert len(gates) == 1
    assert gates[0]["passed"] is True
    assert [v["gate_id"] for v in gates[0]["verdicts"]] == [
        "structural_sentinels",
        "markdown_render",
        "stage_isolation",
        "rejected_content_leak",
    ]


def test_checkpoints_auto_approved_in_mocked_mode(completed_run):
    _, _, run_dir = completed_run

    def checkpoint(name: str) -> dict:
        return json.loads((run_dir / "checkpoints" / f"{name}.json").read_text(encoding="utf-8"))

    script = checkpoint("gospel_principle_selection")
    assert script["status"] == "approved"
    assert script["verdict"]["passed"] is True
    assert script["decision"]["actor"] == "mock-approver"
    assert [s["step_id"] for s in script["payload"]["stages"]] == ["stage-1-skill-1"]
    # The approver had to pick: one gospel bridge, two or three breaks. The
    # picks and the rejects both land in the checkpoint's registers, so the
    # leak gate downstream knows which text must not reappear.
    assert set(script["selected_blocks"]) == {"breaks_selected", "gospel_bridge_selected"}
    picks = script["decision"]["selections"]
    assert len(picks["gospel_bridge_selected"]) == 1
    assert 2 <= len(picks["breaks_selected"]) <= 3
    bridge = script["registers"]["gospel_bridge_selected"]
    assert bridge["source"] == "gospel_bridge_options"
    assert set(bridge["selected"]) | set(bridge["rejected"]) == {"A", "B", "C"}

    final = checkpoint("final_course_review")
    assert final["status"] == "approved"
    assert [s["step_id"] for s in final["payload"]["stages"]] == [
        "stage-1-skill-1",
        "stage-1-skill-1.2",
        "stage-2-skill-2",
        "stage-3-skill-3.1",
        "stage-3-skill-3.2",
        "stage-4-skill-4",
        "stage-5-skill-5",
    ]

    for name in CHECKPOINTS:
        assert checkpoint(name)["decision"]["actor"] == "mock-approver", name


def test_ledger_holds_the_unit_commitments(tmp_path, completed_run):
    _, _, run_dir = completed_run

    connection = sqlite3.connect(tmp_path / "ledger.sqlite3")
    connection.row_factory = sqlite3.Row
    rows = [dict(r) for r in connection.execute("SELECT * FROM commitments ORDER BY id")]

    assert rows, "the run should have recorded commitments"
    assert {r["unit"] for r in rows} == {"unit-01"}
    # Step 1.1 commits the vocabulary it teaches; Step 1.2 commits the
    # sources it cites, so no two lessons in a unit lean on the same claim.
    assert {r["commitment_type"] for r in rows} == {"vocabulary", "source"}
    assert {r["source_stage"] for r in rows} == {"stage-1-skill-1", "stage-1-skill-1.2"}
    assert all(r["run_id"] and r["created_at"] for r in rows)

    # UNIQUE(unit, commitment_type, value) really holds
    keys = [(r["unit"], r["commitment_type"], r["value"]) for r in rows]
    assert len(keys) == len(set(keys))

    snapshot = json.loads((run_dir / "ledger_snapshot.json").read_text(encoding="utf-8"))
    assert snapshot["count"] == len(rows)
    assert snapshot["unit"] == "unit-01"


def test_emit_payload_is_a_dry_run(completed_run):
    _, _, run_dir = completed_run
    emit = json.loads((run_dir / "emit.json").read_text(encoding="utf-8"))

    assert emit["emitter"] == "notion"
    assert emit["status"] == "dry_run"
    assert emit["target_ref"] is None
    assert "no Notion token configured; dry run only" in emit["warnings"]

    headings = [
        block["heading_2"]["rich_text"][0]["text"]["content"]
        for block in emit["payload"]["children"]
        if block["type"] == "heading_2"
    ]
    assert "Lms Lesson Page  [blk-stage-5-skill-5-lms_lesson_page]" in headings
    assert "Delivery Manifest" in headings
    assert "Delivery Summary" in headings
    # The reviewer's selections travel with the lesson, not just the raw banks.
    assert "Breaks Selected" in headings
    assert "Gospel Bridge Selected" in headings


def test_resume_of_a_completed_run_is_a_no_op(tmp_path, cli_args, completed_run, capsys):
    _, _, run_dir = completed_run
    run_id = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))["run_id"]

    code = cli.main(
        [
            "--resume-run",
            run_id,
            "--runs-root",
            str(tmp_path / "runs"),
            "--ledger",
            str(tmp_path / "ledger.sqlite3"),
        ]
    )
    out = capsys.readouterr().out

    assert code == cli.EXIT_OK
    assert f"run {run_id}: complete" in out
    assert "[ok  ]" not in out  # nothing needed re-running
    assert len(list((tmp_path / "runs").glob("*-*"))) == 1  # same directory, not a new one


def test_json_output_is_machine_readable(tmp_path, cli_args, capsys):
    code = cli.main([*cli_args, "--json"])
    payload = json.loads(capsys.readouterr().out)

    assert code == cli.EXIT_OK
    assert payload["status"] == "complete"
    assert [s["step_id"] for s in payload["stages"]] == list(STAGES)
    assert payload["emit"]["status"] == "dry_run"
    assert len(payload["checkpoints"]) == len(CHECKPOINTS)


def test_a_second_run_of_the_same_unit_reuses_the_ledger(tmp_path, cli_args, capsys):
    assert cli.main(cli_args) == cli.EXIT_OK
    capsys.readouterr()
    assert cli.main(cli_args) == cli.EXIT_OK
    out = capsys.readouterr().out

    assert "already=" in out
    # the second run re-commits at least one value it finds already recorded
    already = sum(
        int(line.split("already=")[1].split()[0]) for line in out.splitlines() if "already=" in line
    )
    assert already > 0
    assert len(list((tmp_path / "runs").glob("*-*"))) == 2


def test_run_local_ledger_lands_inside_the_run_directory(tmp_path, job_file, capsys):
    code = cli.main(
        ["--job", str(job_file), "--runs-root", str(tmp_path / "runs"), "--ledger", ":run:"]
    )
    assert code == cli.EXIT_OK
    capsys.readouterr()

    run_dir = next((tmp_path / "runs").glob("*-*"))
    ledger_path = run_dir / "ledger.sqlite3"
    assert ledger_path.is_file(), "the sentinel should put the ledger in the run dir"
    assert not (tmp_path / ":run:").exists(), "the sentinel must never be used as a filename"

    connection = sqlite3.connect(ledger_path)
    rows = connection.execute("SELECT unit FROM commitments").fetchall()
    connection.close()
    assert rows, "the run-local ledger should hold this run's commitments"


def test_each_run_local_ledger_starts_empty(tmp_path, job_file, capsys):
    args = ["--job", str(job_file), "--runs-root", str(tmp_path / "runs"), "--ledger", ":run:"]
    assert cli.main(args) == cli.EXIT_OK
    capsys.readouterr()
    assert cli.main(args) == cli.EXIT_OK
    out = capsys.readouterr().out

    # The inverse of test_a_second_run_of_the_same_unit_reuses_the_ledger: a rerun
    # against its own ledger finds nothing already committed.
    already = sum(
        int(line.split("already=")[1].split()[0]) for line in out.splitlines() if "already=" in line
    )
    assert already == 0
    assert len(list((tmp_path / "runs").glob("*-*"))) == 2
    assert len(list((tmp_path / "runs").glob("*-*/ledger.sqlite3"))) == 2


def test_resume_reopens_the_run_local_ledger(tmp_path, job_file, capsys):
    args = ["--job", str(job_file), "--runs-root", str(tmp_path / "runs"), "--ledger", ":run:"]
    assert cli.main(args) == cli.EXIT_OK
    capsys.readouterr()

    run_dir = next((tmp_path / "runs").glob("*-*"))
    run_id = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))["run_id"]

    # start and resume share one funnel, so resume resolves the sentinel too.
    code = cli.main(
        ["--resume-run", run_id, "--runs-root", str(tmp_path / "runs"), "--ledger", ":run:"]
    )
    assert code == cli.EXIT_OK
    assert [p.name for p in sorted(tmp_path.rglob("*.sqlite3"))] == ["ledger.sqlite3"]


def test_missing_arguments_are_reported(capsys):
    assert cli.main([]) == cli.EXIT_ERROR
    assert "one of --job or --resume-run" in capsys.readouterr().err


def test_unreadable_job_file_is_reported(tmp_path, capsys):
    assert cli.main(["--job", str(tmp_path / "nope.yaml")]) == cli.EXIT_ERROR
    assert "not found" in capsys.readouterr().err


def test_unknown_run_id_is_reported(tmp_path, capsys):
    code = cli.main(["--resume-run", "deadbeef", "--runs-root", str(tmp_path / "runs")])
    assert code == cli.EXIT_ERROR
    assert "no resumable run" in capsys.readouterr().err


# ---- the per-lesson model-call cap ----------------------------------------
#
# The last rung of CLAUDE.md's failure ladder. The accounting lives in
# `CallBudget`; these tests are about the run actually stopping, because the
# cap was unreachable from the command line until it was wired here.


def test_a_run_with_no_cap_is_the_default(tmp_path, cli_args, capsys):
    """Nothing changes for a run that does not ask for a cap: the lesson goes
    end to end, and nothing announces a budget that was never set."""
    assert cli.main(cli_args) == cli.EXIT_OK
    assert "call-cap" not in capsys.readouterr().out


def test_reaching_the_cap_stops_the_lesson_and_escalates(tmp_path, cli_args, capsys):
    """A cap of one call is spent by the first stage, so the second stage is
    refused before its call is made. The run fails, the escalation names the
    cap as the reason and the refused stage, and the record says how many calls
    were actually spent (one -- the refused call is never charged)."""
    assert cli.main([*cli_args, "--call-cap", "1"]) == cli.EXIT_FAILED
    assert "per-lesson model-call cap: 1" in capsys.readouterr().out

    escalation_file = next((tmp_path / "runs").rglob("escalation.json"))
    escalation = json.loads(escalation_file.read_text(encoding="utf-8"))
    assert escalation["reason"] == "per_lesson_call_cap_reached"
    assert escalation["step_id"] == STAGES[1]
    assert escalation["model_calls_spent"] == 1
    assert any("stopping rather than continuing" in w for w in escalation["warnings"])
    # Stopping is not losing the run: the work so far is still on disk.
    assert escalation["resumable"] is True


def test_a_capped_run_leaves_no_commitment_from_the_stopped_stage(tmp_path, cli_args):
    """CLAUDE.md's ledger rule: rows append only after gates pass. The stage the
    cap stopped never passed its gates, so it cannot leave claimed vocabulary or
    scriptures that a later lesson would then be refused; the stage before it
    did pass, and its rows stay, which is what makes the run resumable."""
    assert cli.main([*cli_args, "--call-cap", "1"]) == cli.EXIT_FAILED
    ledger = tmp_path / "ledger.sqlite3"
    assert ledger.exists()
    with sqlite3.connect(ledger) as db:
        by_stage = dict(
            db.execute("select source_stage, count(*) from commitments group by source_stage")
        )
    assert STAGES[1] not in by_stage
    assert set(by_stage) == {STAGES[0]}


def test_a_cap_that_is_not_a_number_stops_before_any_spend(tmp_path, cli_args, capsys):
    """Refused at the command line, before a run directory exists -- the same
    place a missing spec is refused, and for the same reason."""
    assert cli.main([*cli_args, "--call-cap", "0"]) == cli.EXIT_ERROR
    assert "at least 1" in capsys.readouterr().err
    assert not (tmp_path / "runs").exists()
