"""Seams of the reference runner that no Step 0-5 row exercises today.

The unit track is parked, so no live row fans in; no mocked agent reports
routing telemetry; and the sample jobs carry no source-bundle notes. Each seam
still has to work when a row does use it, so it is pinned here against a
synthetic row rather than left to rot until the unit track returns.
"""

from __future__ import annotations

import json
from dataclasses import replace

from conftest import SPECS_PATH

from lesson_engine.gates import default_gate_registry
from lesson_engine.generators import FakeGenerator
from lesson_engine.job import JobFile
from lesson_engine.ledger import LedgerWriter
from lesson_engine.runner import StepRunner, stage_instructions
from lesson_engine.runstore import RunStore
from lesson_engine.sentinels import SentinelBlock
from lesson_engine.specs import LocalSpecSource, SpecLoader

STAGE = "stage-1-skill-1"


def _runner(tmp_path, job, agent=None):
    store = RunStore.create(tmp_path / "runs", job=job.to_dict())
    writer = LedgerWriter(tmp_path / "ledger.sqlite3", run_id=store.record.run_id)
    runner = StepRunner(
        agent=agent or FakeGenerator(),
        spec_loader=SpecLoader(LocalSpecSource(SPECS_PATH)),
        gate_registry=default_gate_registry(),
        writer=writer,
        store=store,
    )
    return runner, store


def _fan_in_step(registry):
    real = registry.lookup(STAGE, "core", "standard")
    return replace(real, fan_in=("vocabulary_terms",))


def test_a_fan_in_row_proposes_per_sentinel_and_writes_once(tmp_path, registry, job_dict):
    """Each fan-in sub-task derives its own sentinel's commitments read-only;
    the coordinator performs the single ledger write."""
    job = JobFile.from_dict(job_dict)
    runner, _ = _runner(tmp_path, job)
    blocks = {
        "vocabulary_terms": SentinelBlock(
            name="vocabulary_terms", type="list", payload="photosynthesis\nchlorophyll"
        )
    }

    write, report = runner._write_commitments(_fan_in_step(registry), job, blocks)

    assert report is not None and write is not None
    assert [task.name for task in report.results] == ["vocabulary_terms"]
    assert report.results[0].detail == {"sentinel": "vocabulary_terms", "proposed": 2}
    assert runner.writer.reader.count(job.lesson.unit) == 2


def test_a_row_with_nothing_to_commit_writes_nothing(tmp_path, registry, job_dict):
    job = JobFile.from_dict(job_dict)
    runner, _ = _runner(tmp_path, job)
    step = registry.lookup(STAGE, "core", "standard")

    assert runner._write_commitments(step, job, {}) == (None, None)


class TelemetryFakeAgent(FakeGenerator):
    """A mocked agent that also reports where each call was routed."""

    def drain_telemetry(self):
        return [{"provider": "mock", "model": "fake", "block": "learn_it_script"}]


def test_an_agent_that_reports_telemetry_gets_it_written_beside_the_stage(
    tmp_path, registry, job_dict
):
    job = JobFile.from_dict(job_dict)
    runner, store = _runner(tmp_path, job, agent=TelemetryFakeAgent())
    step = registry.lookup(STAGE, "core", "standard")

    outcome = runner.run(step, job, {})

    assert outcome.passed, outcome
    written = json.loads((store.path / "stages" / STAGE / "model_calls.json").read_text())
    assert written[0]["provider"] == "mock"


def test_source_bundle_notes_reach_the_agents_instructions(registry, job_dict):
    job_dict["source_bundle"]["notes"] = "The teacher's edition is the authority on dates."
    job = JobFile.from_dict(job_dict)
    step = registry.lookup(STAGE, "core", "standard")

    text = stage_instructions(step, job)

    assert "Source notes: The teacher's edition is the authority on dates." in text
