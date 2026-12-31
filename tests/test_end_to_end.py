"""One lesson through A's CLI, with the gate suite wired in.

    "The retry ladder and Teams escalation run end to end on one lesson
     through A's CLI with mocked model calls."
    -- the definition of done, less the two critics retired by ADR 0007

Two runs, because the ladder has two shapes worth proving:

* a clean lesson runs the whole Step 1-5 pipeline to completion, spending
  exactly the model calls it made;
* a lesson whose first stage keeps failing a structural gate is repaired once,
  refused again, and escalated, leaving a resumable run directory with a
  complete payload in it.

Both use the mock agent. Zero API spend, no network, no credentials.

The escalating run cannot be driven through the CLI alone: the mock agent's
repair rung honours the gate's request and puts the missing block back, which
is the right behaviour for a mock and the wrong one for this test. So the
second run wraps the mock in an agent that drops the `learn_it_script` block
on every attempt, which is what a model that never learns to obey the
contract looks like from the gate's side.
"""

from __future__ import annotations

import json
import re
from dataclasses import replace
from pathlib import Path

import pytest

from lesson_engine import cli
from lesson_engine.generators import FakeGenerator
from lesson_engine.runner import StepRunner

FAILING_STAGE = "stage-1-skill-1"
DROPPED_SENTINEL = "learn_it_script"
_DROPPED_BLOCK = re.compile(
    rf'<<<LESSON_SENTINEL name="{DROPPED_SENTINEL}".*?'
    rf'<<<END_LESSON_SENTINEL name="{DROPPED_SENTINEL}">>>\n?',
    re.S,
)


class NeverObeysAgent(FakeGenerator):
    """The mock, minus the one block the first stage's contract requires.

    Stripping the block from every reply -- the stage call AND the repair --
    is what makes the ladder walk all of its rungs: fail, repair, fail again,
    escalate. The other stages never run because the first one never passes.
    """

    def run(self, request, tools):  # type: ignore[override]
        result = super().run(request, tools)
        if request.step_id == FAILING_STAGE:
            return replace(result, text=_DROPPED_BLOCK.sub("", result.text))
        return result


def write_job(tmp_path: Path, *, phase: str, lesson_type: str = "standard") -> Path:
    job = {
        "schema_version": 1,
        "lesson": {
            "unit": "u07-e2e",
            "lesson_id": "u01-l01",
            "phase": phase,
            "lesson_type": lesson_type,
            "title": "How water shapes the land",
            "subject": "SCI",
            "standards": ["TS-1"],
        },
        "source_bundle": {
            "kind": "path",
            "location": "examples/source_bundle",
            "reference_docs": [],
        },
        "options": {
            "spec_source": "local:specs",
            "model": "mock",
            "dry_run_emit": True,
            "emitter": "notion",
        },
    }
    path = tmp_path / "job.json"
    path.write_text(json.dumps(job), encoding="utf-8")
    return path


def run_cli(tmp_path: Path, job: Path, *extra: str) -> tuple[int, Path]:
    runs = tmp_path / "runs"
    code = cli.main(
        [
            "--job",
            str(job),
            "--runs-root",
            str(runs),
            "--ledger",
            str(tmp_path / "ledger.db"),
            *extra,
        ]
    )
    # `runs/` also holds a `latest.json` pointer, so filter to directories.
    run_dirs = sorted(p for p in runs.iterdir() if p.is_dir()) if runs.exists() else []
    return code, (run_dirs[-1] if run_dirs else runs)


def run_escalating_engine(tmp_path: Path, *, notifier=None):
    """The second run's shape, shared by the module fixture and the sink test."""
    from lesson_engine.engine import Engine
    from lesson_engine.job import JobFile
    from lesson_engine.ladder import ladder_runner_factory

    job = JobFile.from_file(write_job(tmp_path, phase="core"))
    engine = Engine.build(
        job,
        runs_root=tmp_path / "runs",
        ledger_path=tmp_path / "ledger.db",
        agent=NeverObeysAgent(),
    )
    engine.runner_factory = ladder_runner_factory(notifier=notifier)
    result = engine.start(job)
    return result, Path(result.run_dir)


# ==========================================================================
# The wiring
# ==========================================================================


def test_the_cli_uses_the_ladder_by_default(tmp_path):
    from lesson_engine.engine import Engine
    from lesson_engine.job import JobFile

    job = JobFile.from_file(write_job(tmp_path, phase="core"))
    engine = Engine.build(job, runs_root=tmp_path / "runs")
    assert engine.runner_factory is not StepRunner


def test_the_built_engine_can_actually_post_an_escalation(tmp_path, monkeypatch):
    """The Teams notifier records unless it is given a transport. The engine's
    builder is the one place that hands it the real one; before this test a
    configured webhook URL was recorded as 'no transport injected' forever."""
    from lesson_engine import notifier as notifier_module
    from lesson_engine.engine import Engine
    from lesson_engine.job import JobFile

    seen: dict = {}
    original = notifier_module.TeamsNotifier.from_config

    def capture(config, **kwargs):
        seen.update(kwargs)
        return original(config, **kwargs)

    monkeypatch.setattr(notifier_module.TeamsNotifier, "from_config", capture)
    job = JobFile.from_file(write_job(tmp_path, phase="core"))
    Engine.build(job, runs_root=tmp_path / "runs")
    assert seen["transport"] is notifier_module.post_webhook


def test_the_reference_runner_is_still_reachable(tmp_path):
    """A. shipped a runner and it stays usable. `--no-gate-suite` selects it."""
    from lesson_engine.engine import Engine
    from lesson_engine.job import JobFile

    job = JobFile.from_file(write_job(tmp_path, phase="core"))
    engine = Engine.build(job, runs_root=tmp_path / "runs", gate_suite=False)
    assert engine.runner_factory is StepRunner


# ==========================================================================
# Run 1 — a lesson that completes
# ==========================================================================


def test_a_full_pipeline_run_completes_with_the_ladder(tmp_path):
    code, run_dir = run_cli(tmp_path, write_job(tmp_path, phase="core"))
    assert code == cli.EXIT_OK, (run_dir / "run.json").read_text(encoding="utf-8")[:2000]

    record = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert record["status"] == "complete"
    # No escalation anywhere: nothing failed.
    assert list(run_dir.rglob("escalation.json")) == []


def test_a_completed_run_spent_exactly_the_calls_it_made(tmp_path):
    """The budget counts calls, not intentions.

    Every charge to the per-lesson budget is a call the agent really made --
    stage, repair, or eval-gate judge -- otherwise a cap would be consumed by
    rungs that never ran.
    """
    from lesson_engine.engine import Engine
    from lesson_engine.job import JobFile

    job = JobFile.from_file(write_job(tmp_path, phase="core"))
    engine = Engine.build(job, runs_root=tmp_path / "runs", ledger_path=tmp_path / "ledger.db")
    engine.start(job)

    budget = engine.runner.budget
    assert budget.spent == len(engine.agent.calls)
    assert set(budget.by_purpose) <= {"stage", "repair", "quality_check"}


def test_the_ledger_holds_the_units_commitments_after_a_clean_run(tmp_path):
    """ "Ledger writes are the only path to a commitment", and they happen only
    after gates pass -- so a completed run must have written some."""
    code, run_dir = run_cli(tmp_path, write_job(tmp_path, phase="core"))
    assert code == cli.EXIT_OK
    snapshot = json.loads((run_dir / "ledger_snapshot.json").read_text(encoding="utf-8"))
    assert snapshot["by_type"], snapshot


# ==========================================================================
# Run 2 — a lesson that escalates
# ==========================================================================


@pytest.fixture(scope="module")
def escalated(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("escalated")
    result, run_dir = run_escalating_engine(tmp_path)
    return result, run_dir


def _escalation(run_dir: Path) -> dict:
    path = run_dir / "stages" / FAILING_STAGE / "escalation.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_a_stage_that_keeps_failing_its_gates_fails_the_run(escalated):
    """The structural gate refuses a reply missing a required block, the
    repair rung gets the same reply, and the ladder stops the run. That is
    the point: the suite is wired, and it bites."""
    result, run_dir = escalated
    assert result.status == "failed"
    record = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert record["status"] == "failed"
    assert record["stages"][FAILING_STAGE]["status"] == "failed"


def test_the_failure_stops_the_pipeline_at_the_failing_stage(escalated):
    """Nothing downstream of a failed stage runs, and no checkpoint opens:
    a reviewer is never asked to approve a script that does not exist."""
    _, run_dir = escalated
    record = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert list(record["stages"]) == [FAILING_STAGE]
    stage_dirs = sorted(p.name for p in (run_dir / "stages").iterdir())
    assert stage_dirs == [FAILING_STAGE]


def test_the_escalation_is_written_next_to_the_stage_that_raised_it(escalated):
    _, run_dir = escalated
    path = run_dir / "stages" / FAILING_STAGE / "escalation.json"
    assert path.is_file()


def test_the_escalation_payload_is_complete(escalated):
    """Every field the spec lists, on a real run rather than a constructed one."""
    _, run_dir = escalated
    payload = _escalation(run_dir)

    assert payload["reason"] == "gates_failed_after_repair_retries"
    assert payload["step_id"] == FAILING_STAGE
    assert payload["phase"] == "core"
    assert payload["lesson_type"] == "standard"
    assert payload["lesson_id"] == "u01-l01"
    assert payload["run_id"] and payload["run_dir"]
    assert payload["resumable"] is True

    # The spec SHA the run was stamped with — the real three-file chain the
    # registry routes Step 1.1 to, not a stub.
    assert set(payload["spec_sha"]) == {
        "skills/stage-1/skill-1/SKILL.md",
        "skills/stage-1/skill-1/spec/00_house_style.md",
        "skills/stage-1/skill-1/spec/research_script.md",
    }
    assert all(len(sha) == 64 for sha in payload["spec_sha"].values())

    # The exact failures, with the missing block named.
    assert payload["failures"]
    assert all(f["message"].strip() for f in payload["failures"])
    missing = [f for f in payload["failures"] if f["code"] == "missing_sentinel"]
    assert missing and missing[0]["sentinel"] == DROPPED_SENTINEL
    assert DROPPED_SENTINEL in missing[0]["message"]

    # Retry history.
    assert payload["retry_history"]
    assert payload["retry_history"][0]["kind"] == "repair_retry"


def test_the_escalation_reached_the_teams_sink(tmp_path):
    from lesson_engine.notifier import TeamsNotifier

    notifier = TeamsNotifier()
    run_escalating_engine(tmp_path, notifier=notifier)

    assert notifier.messages, "no escalation reached the notifier"
    message = notifier.messages[0]
    assert message["reason"] == "gates_failed_after_repair_retries"
    assert "u01-l01" in message["subject"]
    assert FAILING_STAGE in message["subject"]
    assert "markdown" in message["detail"]


def test_the_repair_retry_ran_before_the_escalation(escalated):
    """The ladder does not escalate on first failure; it repairs first."""
    _, run_dir = escalated
    payload = _escalation(run_dir)
    assert payload["model_calls_spent"] >= 2  # the stage call plus a repair
    assert [r["kind"] for r in payload["retry_history"]] == ["repair_retry"]

    gates = json.loads(
        (run_dir / "stages" / FAILING_STAGE / "gates.json").read_text(encoding="utf-8")
    )
    # The repair rung handed back nothing new, so the ladder recorded the
    # refusal it already had rather than re-running the gates on a no-op.
    assert gates and not any(attempt["passed"] for attempt in gates)


def test_no_ledger_commitment_survives_a_failed_stage(escalated):
    """ "A failed lesson cannot leave claimed props or scriptures behind."

    Step 1.1 is the stage that commits vocabulary; it failed, so the unit's
    ledger snapshot is empty rather than holding terms from a script that
    was never accepted.
    """
    _, run_dir = escalated
    snapshot = json.loads((run_dir / "ledger_snapshot.json").read_text(encoding="utf-8"))
    assert snapshot["unit"] == "u07-e2e"
    assert snapshot["count"] == 0
    assert snapshot["by_type"] == {}


def test_the_run_is_resumable_and_fully_inspectable(escalated):
    """ "the run stops in a resumable, fully inspectable state (run directory +
    SQLite run state)"."""
    _, run_dir = escalated
    for relative in (
        "run.json",
        "job.json",
        f"stages/{FAILING_STAGE}/generation_request.json",
        f"stages/{FAILING_STAGE}/raw_output.txt",
        f"stages/{FAILING_STAGE}/gates.json",
        f"stages/{FAILING_STAGE}/escalation.json",
    ):
        assert (run_dir / relative).is_file(), relative

    # And the request is the real one, not a placeholder.
    request = json.loads(
        (run_dir / "stages" / FAILING_STAGE / "generation_request.json").read_text(encoding="utf-8")
    )
    assert request["step_id"] == FAILING_STAGE
    assert request["spec_chain"]
