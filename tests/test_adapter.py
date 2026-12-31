"""Tests for LessonEngineAdapter and sequential auto-progression."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.adapter import LessonEngineAdapter
from lesson_engine.config import load_config
from lesson_engine.errors import EngineError


def make_job_dict(
    lesson_id: str = "u01-l01",
    unit: str = "unit-01",
    phase: str = "2",
    lesson_type: str = "standard",
) -> dict:
    return {
        "schema_version": 1,
        "lesson": {
            "unit": unit,
            "lesson_id": lesson_id,
            "phase": phase,
            "lesson_type": lesson_type,
            "title": f"Lesson {lesson_id}",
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


def test_adapter_runs_single_lesson(tmp_path: Path):
    adapter = LessonEngineAdapter(runs_root=tmp_path / "runs")
    job = make_job_dict("u01-l01")
    result = adapter.run_lesson(job)

    assert result.ok is True
    assert result.status == "complete"
    assert result.run_id is not None
    assert (tmp_path / "runs").exists()


def test_adapter_refuses_a_live_emit_request(tmp_path: Path):
    adapter = LessonEngineAdapter(runs_root=tmp_path / "runs")
    job = make_job_dict("u01-l01")
    job["options"]["dry_run_emit"] = False

    with pytest.raises(EngineError, match="dry-run only"):
        adapter.run_lesson(job)


def test_adapter_refuses_server_local_job_paths(tmp_path: Path):
    adapter = LessonEngineAdapter(runs_root=tmp_path / "runs")

    with pytest.raises(EngineError, match="job payload"):
        adapter.run_lesson(Path("job.yaml"))


def test_adapter_refuses_real_model_runs_without_durable_run_storage(tmp_path: Path):
    """ADR 0003: no runs bucket means a halted run could never be resumed."""
    adapter = LessonEngineAdapter(config=load_config({}, env={}), runs_root=tmp_path / "runs")
    job = make_job_dict("u01-l01")
    job["options"]["model"] = "real"

    with pytest.raises(EngineError, match="LESSON_ENGINE_RUNS_BUCKET"):
        adapter.run_lesson(job)
    assert not (tmp_path / "runs").exists()


def test_adapter_allows_mock_runs_without_a_runs_bucket(tmp_path: Path):
    adapter = LessonEngineAdapter(config=load_config({}, env={}), runs_root=tmp_path / "runs")

    result = adapter.run_lesson(make_job_dict("u01-l01"))

    assert result.status == "complete"
