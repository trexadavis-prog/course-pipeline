"""The HTTP surface Agent Runtime serves.

Starting a run is the smallest part of it. Every lesson halts at the first of
nine human nodes, so a service that can only start one is a service nobody can
finish a lesson through (#55, #56). What is pinned here is that the other three
routes exist, that they refuse the same things the desk refuses, and that they
carry no ``/api`` prefix of their own -- Agent Runtime's passthrough already
ends in one, and a second would 404 every route at once.

Nothing here calls a model or reaches a bucket. The runs are mocked; the only
deliberate departure from ``run_lesson``'s defaults is the approval provider,
because a mocked run auto-approves and so never stops for anybody. That knob is
on the adapter for the same reason a practice dry run needs it (#30): without
it, deploying proves the start route works and nothing else.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_adapter import make_job_dict

from app.adapter import LessonEngineAdapter
from app.runtime_api import (
    LESSON_JOBS_ROUTE,
    LESSON_RUN_RESUME_ROUTE,
    LESSON_RUN_REVIEW_PAGE_ROUTE,
    LESSON_RUN_REVIEW_ROUTE,
    create_lesson_job_router,
)
from lesson_engine.approvals import FileApprovalProvider
from lesson_engine.review import APPROVE_VERDICT

#: The first human node on the lesson lane, from registry/pipeline.json.
SCRIPT_REVIEW = "gospel_principle_selection"


def client_for(adapter: LessonEngineAdapter) -> TestClient:
    app = FastAPI()
    app.include_router(create_lesson_job_router(lambda: adapter))
    return TestClient(app)


def runtime_client(tmp_path: Path) -> TestClient:
    return client_for(LessonEngineAdapter(runs_root=tmp_path / "runs"))


@pytest.fixture
def waiting(tmp_path: Path) -> tuple[TestClient, str]:
    """A started run, stopped at the first human node, and the client to work it."""
    adapter = LessonEngineAdapter(
        runs_root=tmp_path / "runs",
        approvals=lambda store: FileApprovalProvider(store.path),
    )
    client = client_for(adapter)
    started = client.post(LESSON_JOBS_ROUTE, json=make_job_dict("u01-l01")).json()
    assert started["status"] == "halted", started
    assert started["halted_at"] == SCRIPT_REVIEW
    return client, started["run_id"]


def review_url(run_id: str) -> str:
    return LESSON_RUN_REVIEW_ROUTE.format(run_id=run_id)


# =========================================================================
# Starting a run
# =========================================================================
def test_runtime_accepts_one_complete_lesson_job_payload(tmp_path: Path) -> None:
    response = runtime_client(tmp_path).post(LESSON_JOBS_ROUTE, json=make_job_dict("u01-l01"))

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["status"] == "complete"
    assert body["run_id"]


def test_runtime_rejects_live_emission_before_a_run_is_created(tmp_path: Path) -> None:
    job = make_job_dict("u01-l01")
    job["options"]["dry_run_emit"] = False

    response = runtime_client(tmp_path).post(LESSON_JOBS_ROUTE, json=job)

    assert response.status_code == 400
    assert response.json() == {"detail": "Agent Runtime is dry-run only; live emission is disabled"}
    assert not (tmp_path / "runs").exists()


# =========================================================================
# Routing
# =========================================================================
def test_no_route_carries_an_api_prefix_of_its_own() -> None:
    """Agent Runtime's passthrough already ends in /api; a second one would 404."""
    declared = {
        LESSON_JOBS_ROUTE,
        LESSON_RUN_RESUME_ROUTE,
        LESSON_RUN_REVIEW_ROUTE,
        LESSON_RUN_REVIEW_PAGE_ROUTE,
    }
    routes = {getattr(route, "path", None) for route in create_lesson_job_router().routes}

    assert routes == declared
    assert not any(route.startswith("/api") for route in declared)


def test_the_service_can_move_a_halted_run_not_only_start_one() -> None:
    """#55/#56: starting was the whole surface, and every lesson halts."""
    router = create_lesson_job_router()
    verbs = {
        (getattr(route, "path", None), verb)
        for route in router.routes
        for verb in getattr(route, "methods", set())
    }

    assert (LESSON_RUN_RESUME_ROUTE, "POST") in verbs
    assert (LESSON_RUN_REVIEW_ROUTE, "GET") in verbs
    assert (LESSON_RUN_REVIEW_ROUTE, "POST") in verbs
    assert (LESSON_RUN_REVIEW_PAGE_ROUTE, "GET") in verbs


# =========================================================================
# Reading the node a run waits at
# =========================================================================
def test_the_packet_says_where_the_run_waits_and_what_may_be_decided(
    waiting: tuple[TestClient, str],
) -> None:
    client, run_id = waiting

    response = client.get(review_url(run_id))

    assert response.status_code == 200
    packet = response.json()
    assert packet["checkpoint"] == SCRIPT_REVIEW
    assert APPROVE_VERDICT in packet["verdicts"]
    assert packet["outputs"], "a reviewer with nothing to read cannot review"


def test_the_page_route_renders_the_same_packet_as_html(
    waiting: tuple[TestClient, str],
) -> None:
    """The page written at the halt is addressed gs://, which opens in no browser."""
    client, run_id = waiting

    packet = client.get(review_url(run_id)).json()
    response = client.get(LESSON_RUN_REVIEW_PAGE_ROUTE.format(run_id=run_id))

    import html

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert f"<h1>{html.escape(packet['label'])}</h1>" in response.text
    assert run_id in response.text


def test_an_unknown_run_is_a_404_not_a_500(tmp_path: Path) -> None:
    response = runtime_client(tmp_path).get(review_url("run-nobody-started"))

    assert response.status_code == 404
    assert "run-nobody-started" in response.json()["detail"]


# =========================================================================
# Deciding, and the run carrying on from the same call
# =========================================================================
def test_a_verdict_is_recorded_and_the_run_moves_on_in_one_call(
    waiting: tuple[TestClient, str],
) -> None:
    client, run_id = waiting

    packet = client.get(review_url(run_id)).json()
    selections = {bank["to"]: bank["option_ids"][: bank["min"]] for bank in packet["banks"]}
    response = client.post(
        review_url(run_id),
        json={
            "verdict": APPROVE_VERDICT,
            "role": "ID",
            "name": "Kim Miller",
            "selections": selections,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["node"] == SCRIPT_REVIEW
    assert body["verdict"] == APPROVE_VERDICT
    assert body["reviewer"] == "Kim Miller (ID)"
    # The decision is what unblocks the engine, so the same call carries the
    # run to wherever it stops next -- here, the node after this one.
    assert body["result"]["status"] == "halted"
    assert body["result"]["halted_at"] != SCRIPT_REVIEW
    assert body["next_node"] == body["result"]["halted_at"]


def test_the_desk_does_the_refusing_not_the_route(
    waiting: tuple[TestClient, str],
) -> None:
    """A verdict this node does not offer is a 422, and the desk's own sentence."""
    client, run_id = waiting

    response = client.post(review_url(run_id), json={"verdict": "ship_it", "role": "ID"})

    assert response.status_code == 422
    assert "ship_it" in response.json()["detail"]
    # Refused means refused: the run is still waiting at the same node.
    assert client.get(review_url(run_id)).json()["checkpoint"] == SCRIPT_REVIEW


def test_a_submission_naming_no_verdict_is_refused(
    waiting: tuple[TestClient, str],
) -> None:
    client, run_id = waiting

    response = client.post(review_url(run_id), json={"role": "ID", "name": "Kim Miller"})

    assert response.status_code == 422
    assert "verdict" in response.json()["detail"]


# =========================================================================
# Resuming without a decision
# =========================================================================
def test_resume_carries_a_halted_run_on_without_anyone_reviewing(
    waiting: tuple[TestClient, str],
) -> None:
    """Not every halt waits on a person; a spent budget or failed delivery does not."""
    client, run_id = waiting

    response = client.post(LESSON_RUN_RESUME_ROUTE.format(run_id=run_id))

    assert response.status_code == 200
    body = response.json()
    assert body["run_id"] == run_id
    # Nobody decided, so the node still needs its reviewer and the run is
    # returned to it rather than being carried past it.
    assert body["status"] == "halted"
    assert body["halted_at"] == SCRIPT_REVIEW


def test_resuming_a_run_that_does_not_exist_is_a_404(tmp_path: Path) -> None:
    response = runtime_client(tmp_path).post(
        LESSON_RUN_RESUME_ROUTE.format(run_id="run-nobody-started")
    )

    assert response.status_code == 404
