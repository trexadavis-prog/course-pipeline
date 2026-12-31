"""Shared fixtures. Nothing here touches a network or needs a credential."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lesson_engine.config import load_config
from lesson_engine.engine import Engine
from lesson_engine.generators import FakeGenerator
from lesson_engine.job import JobFile
from lesson_engine.registry import StepDefinition, StepRegistry

REPO_ROOT = Path(__file__).resolve().parent.parent
REGISTRY_PATH = REPO_ROOT / "registry"
SPECS_PATH = REPO_ROOT / "specs"


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return REPO_ROOT


@pytest.fixture(scope="session")
def registry() -> StepRegistry:
    return StepRegistry.load(REGISTRY_PATH)


@pytest.fixture
def job_dict() -> dict:
    return {
        "schema_version": 1,
        "lesson": {
            # A unit id that spells its number and a stated subject: Agent 5
            # keys the Assignment module `[subj]_P[#]_U[#]_L[4|8]`, and its
            # entry gate stops a run that would have to guess either.
            "unit": "unit-01",
            "lesson_id": "u01-l01",
            "phase": "core",
            "lesson_type": "concept",
            "title": "Test lesson",
            "subject": "SCI",
            "standards": ["TS-1"],
        },
        "source_bundle": {
            "kind": "path",
            # Fixed, not REPO_ROOT-derived: nothing ever opens this path (grep
            # confirms it's display-only), but it feeds GenerationRequest.fingerprint
            # via stage_instructions(), and FakeGenerator's fake-vocabulary picker
            # has only 24 distinguishable outcomes -- an absolute, machine-
            # dependent path here makes cross-stage term collisions a coin flip
            # that happens to land differently on CI's checkout path than on a
            # dev machine's.
            "location": "examples/source_bundle",
            "reference_docs": [],
        },
        "options": {
            "spec_source": f"local:{SPECS_PATH.as_posix()}",
            "model": "mock",
            "dry_run_emit": True,
            "emitter": "notion",
        },
    }


@pytest.fixture
def job(job_dict) -> JobFile:
    return JobFile.from_dict(job_dict)


@pytest.fixture
def job_file(tmp_path, job_dict) -> Path:
    path = tmp_path / "job.json"
    path.write_text(json.dumps(job_dict), encoding="utf-8")
    return path


@pytest.fixture
def ledger_path(tmp_path) -> Path:
    """Where a test's ledger lives. Only the writer ever opens it."""
    return tmp_path / "ledger.sqlite3"


@pytest.fixture
def engine_factory(tmp_path, ledger_path):
    """Build an Engine wired for offline runs inside tmp_path."""

    def _build(job: JobFile, **kwargs) -> Engine:
        # `config=` lets a test switch on something the default run leaves off
        # -- a call cap, say -- without rebuilding the whole factory.
        config = load_config(
            {
                "runs_root": str(tmp_path / "runs"),
                "ledger_path": str(ledger_path),
                **kwargs.pop("config", {}),
            }
        )
        kwargs.setdefault("agent", FakeGenerator())
        return Engine.build(
            job,
            config=config,
            registry_path=REGISTRY_PATH,
            ledger_path=ledger_path,
            runs_root=tmp_path / "runs",
            **kwargs,
        )

    return _build


@pytest.fixture
def step_factory():
    """Build a StepDefinition inline, for gate and runner unit tests."""

    def _build(**overrides) -> StepDefinition:
        data = {
            "step_id": "stage-1-skill-1",
            "gates": ["structural_sentinels"],
            "input_contract": [],
            "output_contract": [
                {"name": "learn_it_script", "type": "script", "durable": True},
                {
                    "name": "vocabulary_terms",
                    "type": "list",
                    "commitment_type": "vocabulary",
                },
            ],
        }
        data.update(overrides)
        return StepDefinition.from_dict(data)

    return _build
