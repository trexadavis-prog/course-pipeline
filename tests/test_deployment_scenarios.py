"""The nine deployment scenarios of `.agents-cli-spec.md`, run against fakes.

Each scenario asserts one property of the DEPLOYED surface -- the request
boundary in :mod:`app.runtime_api`, the adapter's refusals, the model router's
decisions, and resume across a replaced container -- rather than of a single
function. :data:`SCENARIOS` maps each scenario id to the test that covers it,
and ``scripts/run_deployment_scenarios.py`` runs them by that map so a results
file can name what actually passed.

WHAT THIS TIER PROVES, AND WHAT IT DOES NOT
-------------------------------------------
Everything here is mocked. The agents are fakes, the emitters are dry-run, the
ledger is SQLite in ``tmp_path``, and no Google Cloud call is made. A pass
proves the engine's own contracts hold; it proves NOTHING about Vertex model
availability, Firestore behaviour under contention, Cloud Storage
permissions, or a deployed Agent Runtime instance. Those are separate tiers
(``local-real-provider`` and ``deployed``) and are reported separately, per
``docs/evaluation-results.md``. A mocked pass must never be presented as real
provider or GCP validation.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import gate_helpers as H
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_adapter import make_job_dict
from test_ladder import (
    COMPLIANT,
    AlwaysFailsGate,
    ScriptedAgent,
    a_step,
    build_runner,
    repaired,
)
from test_model_router import ConfiguredAgent, gate_repair, make_request, make_tools

from app.adapter import LessonEngineAdapter
from app.runtime_api import LESSON_JOBS_ROUTE, create_lesson_job_router
from lesson_engine.approvals import StubOversightHook
from lesson_engine.config import load_config
from lesson_engine.emitters import STATUS_DRY_RUN
from lesson_engine.errors import EngineError, GenerationError, RoutingError
from lesson_engine.escalation import REASON_CALL_CAP
from lesson_engine.ladder import CallBudget
from lesson_engine.model_router import (
    PRIMARY_GEMINI_MODEL,
    PROVIDER_GEMINI,
    SCOPE_BLOCK,
    SCOPE_FULL,
    TIER_GEMINI_GATE_REPAIR,
    TIER_GEMINI_PRIMARY,
    RoutedGeneratorRunner,
)
from lesson_engine.routing import ROUTE_REASONS, ROUTE_STANDARD, classify_lesson
from lesson_engine.runstore import STATUS_COMPLETE
from lesson_engine.runstore import STATUS_HALTED as RUN_HALTED
from lesson_engine.sentinels import parse_sentinel_blocks

#: Scenario id -> the test in this module that covers it. The ids are the nine
#: named in `.agents-cli-spec.md`; the runner script reads this map, so a
#: renamed test cannot quietly drop a scenario from the results file.
SCENARIOS: dict[str, str] = {
    "valid_dry_run_lesson_request": "test_a_valid_dry_run_lesson_request_completes",
    "invalid_job_schema": "test_an_invalid_job_schema_is_refused_before_any_run_exists",
    "attempted_live_emission": "test_an_attempted_live_emission_is_refused",
    "attempted_local_path_input": "test_a_server_local_job_path_is_not_an_accepted_input",
    "gemini_primary_routing": "test_every_generation_stage_routes_to_gemini_with_high_thinking",
    "gemini_targeted_repair": "test_a_failed_block_gets_a_targeted_gemini_repair",
    "unsupported_route_reason": "test_an_unsupported_route_reason_is_refused",
    "persistence_and_resume": "test_a_halted_run_resumes_after_the_container_is_replaced",
    "failure_and_escalation_behavior": "test_an_exhausted_call_budget_escalates_rather_than_continuing",
}

STAGES_ON_GEMINI = (
    "stage-1-skill-1",
    "stage-1-skill-1.2",
    "stage-2-skill-2",
    "stage-3-skill-3.1",
    "stage-4-skill-4",
)


def runtime_client(tmp_path: Path) -> TestClient:
    """The container's HTTP surface, wired to a tmp_path run root."""
    api = FastAPI()
    adapter = LessonEngineAdapter(runs_root=tmp_path / "runs")
    api.include_router(create_lesson_job_router(lambda: adapter))
    return TestClient(api)


def routed_runner() -> RoutedGeneratorRunner:
    """The router over a fake that exposes the real configured model."""
    return RoutedGeneratorRunner(
        gemini_runner=ConfiguredAgent("gemini", PRIMARY_GEMINI_MODEL, thinking_level="high"),
    )


def last_request(runner: RoutedGeneratorRunner) -> Any:
    agent = runner.gemini_runner
    assert agent.calls, "the routed runner never dispatched a call"
    return agent.calls[-1]


# ==========================================================================
# 1. Valid dry-run lesson request
# ==========================================================================


def test_a_valid_dry_run_lesson_request_completes(tmp_path: Path) -> None:
    """The whole pipeline over one job payload, emitting nothing."""
    response = runtime_client(tmp_path).post(LESSON_JOBS_ROUTE, json=make_job_dict("u01-l01"))

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["status"] == STATUS_COMPLETE
    assert body["halted_at"] is None

    # Dry run means the emitter reports what it WOULD do and delivers nothing.
    assert body["emit"]["status"] == STATUS_DRY_RUN

    # The run is inspectable after the fact, which is what makes a failure in
    # a container diagnosable at all: identity of the loaded source, the
    # resolved specification precedence, and every stage's raw output.
    # runs/ also holds a latest.json pointer, so filter to directories.
    run_dir = next(p for p in (tmp_path / "runs").iterdir() if p.is_dir())
    assert (run_dir / "run.json").is_file()
    assert (run_dir / "job.json").is_file()
    assert (run_dir / "source_bundle.json").is_file()
    stage_dirs = sorted(p.name for p in (run_dir / "stages").iterdir())
    assert "stage-1-skill-1" in stage_dirs and "stage-1-skill-1.2" in stage_dirs
    assert (run_dir / "stages" / "stage-1-skill-1.2" / "spec_precedence.json").is_file()
    assert (run_dir / "stages" / "stage-1-skill-1.2" / "raw_output.txt").is_file()


# ==========================================================================
# 2. Invalid job schema
# ==========================================================================


def test_an_invalid_job_schema_is_refused_before_any_run_exists(tmp_path: Path) -> None:
    """A malformed payload is a 422 that names the problem, and spends nothing."""
    job = make_job_dict("u01-l01")
    del job["lesson"]["lesson_id"]

    response = runtime_client(tmp_path).post(LESSON_JOBS_ROUTE, json=job)

    assert response.status_code == 422
    assert "lesson_id" in response.json()["detail"]
    # No run directory: a refused job leaves no half-run behind to resume.
    assert not (tmp_path / "runs").exists()


# ==========================================================================
# 3. Attempted live emission
# ==========================================================================


def test_an_attempted_live_emission_is_refused(tmp_path: Path) -> None:
    """Agent Runtime is dry-run only, and the refusal precedes the run."""
    job = make_job_dict("u01-l01")
    job["options"]["dry_run_emit"] = False

    response = runtime_client(tmp_path).post(LESSON_JOBS_ROUTE, json=job)

    assert response.status_code == 400
    assert response.json()["detail"] == ("Agent Runtime is dry-run only; live emission is disabled")
    assert not (tmp_path / "runs").exists()


# ==========================================================================
# 4. Attempted local path input
# ==========================================================================


def test_a_server_local_job_path_is_not_an_accepted_input(tmp_path: Path) -> None:
    """A path names a file on the CONTAINER's disk, which is not a job source.

    Accepting one would make the request's meaning depend on the replica that
    served it, and would let a caller name any readable file on that disk.
    """
    adapter = LessonEngineAdapter(runs_root=tmp_path / "runs")

    with pytest.raises(EngineError, match="server-local job paths are not accepted"):
        adapter.run_lesson("examples/job.sample.yaml")  # type: ignore[arg-type]

    # The HTTP surface refuses the same shape: the body must be an object.
    response = runtime_client(tmp_path).post(LESSON_JOBS_ROUTE, json="examples/job.sample.yaml")
    assert response.status_code == 422
    assert not (tmp_path / "runs").exists()


# ==========================================================================
# 5. Gemini primary routing
# ==========================================================================


def test_every_generation_stage_routes_to_gemini_with_high_thinking() -> None:
    """The primary tier is Gemini at high thinking for all five stages."""
    runner = routed_runner()
    tools = make_tools()

    for stage in STAGES_ON_GEMINI:
        runner.run(make_request(step_id=stage), tools)

    records = runner.drain_telemetry()
    assert [r["stage"] for r in records] == list(STAGES_ON_GEMINI)
    for record in records:
        assert record["provider"] == PROVIDER_GEMINI
        assert record["model"] == PRIMARY_GEMINI_MODEL
        # The model the decision named must be the model the runner is
        # configured with; a mismatch is how a "Gemini run" quietly is not one.
        assert record["actual_model"] == PRIMARY_GEMINI_MODEL
        assert record["thinking"] == "high"
        assert record["tier"] == TIER_GEMINI_PRIMARY
        assert record["scope"] == SCOPE_FULL
    assert len(runner.gemini_runner.calls) == len(STAGES_ON_GEMINI)


# ==========================================================================
# 6. Gemini targeted repair
# ==========================================================================


def test_a_failed_block_gets_a_targeted_gemini_repair() -> None:
    """A deterministic-gate repair is Gemini, and it sees only the failed block.

    There is no escalation tier for a repair: Gemini is the only model
    (ADR 0009), and ADR 0007 retired the judgment-repair ladder that used to
    escalate a block to a second model.
    """
    runner = routed_runner()
    runner.run(gate_repair("guided_practice"), make_tools())

    record = runner.drain_telemetry()[-1]
    assert record["provider"] == PROVIDER_GEMINI
    assert record["model"] == PRIMARY_GEMINI_MODEL
    assert record["tier"] == TIER_GEMINI_GATE_REPAIR
    assert record["scope"] == SCOPE_BLOCK
    assert record["failed_block"] == "guided_practice"

    request = last_request(runner)
    blocks = sorted(parse_sentinel_blocks(request.current_output))
    assert blocks == ["guided_practice"], "a repair must not carry sibling blocks"


# ==========================================================================
# 7. Unsupported route reason
# ==========================================================================


def test_an_unsupported_route_reason_is_refused() -> None:
    """A reason outside the typed set never reaches a provider.

    Two refusal points, because routing is the one decision a model must
    never make for itself: the job's requested reason and the request object.
    """
    runner = routed_runner()

    # 1. A job asking for a reason nobody defined.
    with pytest.raises(RoutingError, match=r"options\.route_reason"):
        classify_lesson(requested="model_says_reclassify_me", lesson_type="standard")

    # 2. A request cannot even be constructed with one, so no code path can
    #    carry an unvetted reason down to a call.
    with pytest.raises(GenerationError, match="unknown route reason"):
        make_request(route_reason="model_says_reclassify_me")

    # Nothing was dispatched: a bad reason costs no model call.
    assert not runner.gemini_runner.calls
    assert runner.telemetry_log == []

    # The reasons stay a closed, enumerated set, so a new classification is a
    # reviewed change and not a side effect of some caller passing a new string.
    assert ROUTE_REASONS - {ROUTE_STANDARD} == {
        "gold_fixture",
        "capstone",
        "nuanced",
        "voice_rescue",
        "sensitive_faith_source",
    }


# ==========================================================================
# 8. Persistence and resume
# ==========================================================================


def test_a_halted_run_resumes_after_the_container_is_replaced(job, engine_factory) -> None:
    """A run halted mid-pipeline resumes from a DIFFERENT engine instance.

    A replaced replica is the ordinary case in Agent Runtime, so resume must
    depend on the run directory and not on the process that started the run.
    """
    halted = engine_factory(
        job, oversight=StubOversightHook(pause_before={"stage-1-skill-1.2"})
    ).start(job)

    assert halted.status == RUN_HALTED
    assert halted.halted_at == "stage-1-skill-1.2"
    assert (halted.run_dir / "run.json").is_file()

    # A second Engine object over the same run root: the stand-in for the
    # replacement container. It reads the job back out of the run directory.
    resumed = engine_factory(job).resume(halted.run_id)

    assert resumed.status == STATUS_COMPLETE
    assert resumed.run_dir == halted.run_dir
    # The stages that already passed are not re-run, so a resume does not
    # re-spend the model calls the first attempt paid for.
    assert "stage-1-skill-1" not in [s["step_id"] for s in resumed.stages]
    assert "stage-1-skill-1.2" in [s["step_id"] for s in resumed.stages]


def test_a_real_model_run_without_durable_storage_is_refused(tmp_path: Path) -> None:
    """The other half of persistence: no mirror, no non-mock run (ADR 0003)."""
    adapter = LessonEngineAdapter(config=load_config({}, env={}), runs_root=tmp_path / "runs")
    assert adapter.config.runs_bucket is None
    job = make_job_dict("u01-l01")
    job["options"]["model"] = "real"

    with pytest.raises(EngineError, match="LESSON_ENGINE_RUNS_BUCKET"):
        adapter.run_lesson(job)


def test_a_real_model_run_with_nowhere_to_page_a_human_is_refused(tmp_path: Path) -> None:
    """Durable storage keeps a halt recoverable; the notifier reports it (#58).

    ``TeamsNotifier`` with no webhook records ``delivered: False`` and returns,
    so a deployed run would halt at the first review node and call nobody --
    indistinguishable, from outside, from a run still working. Refuse at the
    door, the same way a missing runs bucket is refused.
    """
    adapter = LessonEngineAdapter(
        config=load_config({}, env={"LESSON_ENGINE_RUNS_BUCKET": "some-runs-bucket"}),
        runs_root=tmp_path / "runs",
    )
    assert adapter.config.runs_bucket == "some-runs-bucket"
    job = make_job_dict("u01-l01")
    job["options"]["model"] = "real"

    with pytest.raises(EngineError, match="TEAMS_WEBHOOK_URL"):
        adapter.run_lesson(job)


def test_a_mocked_run_needs_neither_a_bucket_nor_a_webhook(tmp_path: Path) -> None:
    """Both refusals are about *real* runs. A dry run must stay free of both.

    The practice dry run (#30) exercises the halt/review/resume cycle on a
    mocked model before any credential exists; making it demand the
    deployment's configuration would defeat the point of practising first.
    """
    adapter = LessonEngineAdapter(config=load_config({}, env={}), runs_root=tmp_path / "runs")
    job = make_job_dict("u01-l01")

    assert adapter._resolve_job(job).options.model == "mock"


# ==========================================================================
# 9. Failure and escalation behavior
# ==========================================================================


def test_an_exhausted_call_budget_escalates_rather_than_continuing(tmp_path: Path) -> None:
    """At the per-lesson cap the run stops and escalates. It never continues flagged."""
    budget = CallBudget(cap=2)
    runner = build_runner(
        tmp_path,
        ScriptedAgent([COMPLIANT, repaired("A"), repaired("B")]),
        gates={"always_fails": AlwaysFailsGate()},
        budget=budget,
    )

    outcome = runner.run_ladder(a_step(["always_fails"], retry_cap=2), H.job(), {})

    assert budget.spent == 2, "the cap must bound spend, not merely be reported"
    assert outcome.escalation is not None
    assert outcome.escalation.reason == REASON_CALL_CAP
    assert "cap of 2 reached" in " ".join(outcome.escalation.warnings)
    assert not outcome.passed, "flag-and-continue is not a valid outcome"


# ==========================================================================
# The map itself
# ==========================================================================


def test_all_nine_named_scenarios_are_covered_by_a_real_test() -> None:
    """The results file is generated from this map, so the map must be honest."""
    assert set(SCENARIOS) == {
        "valid_dry_run_lesson_request",
        "invalid_job_schema",
        "attempted_live_emission",
        "attempted_local_path_input",
        "gemini_primary_routing",
        "gemini_targeted_repair",
        "unsupported_route_reason",
        "persistence_and_resume",
        "failure_and_escalation_behavior",
    }
    module = globals()
    for scenario, test_name in SCENARIOS.items():
        assert callable(module.get(test_name)), (
            f"scenario {scenario!r} names {test_name!r}, which does not exist here"
        )
