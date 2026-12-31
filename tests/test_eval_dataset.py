"""Guards on the evaluation dataset and how results are reported.

Two failure modes have already happened here once and are cheap to prevent.

The dataset drifted: it kept grading the agent against tool names that had been
deleted, so a case could pass by reciting a capability the runtime no longer
has. The agent now exposes no tools at all, and these tests fail if a case
starts naming one again.

The reporting could blur: a mocked pass presented as provider or GCP validation
is the single most misleading thing this repository could emit. So the results
document must keep saying, in the tier table itself, that the two real tiers
were not run.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.agent import root_agent

REPO = Path(__file__).resolve().parent.parent
DATASET = REPO / "tests" / "eval" / "datasets" / "basic-dataset.json"
RESULTS_DOC = REPO / "docs" / "evaluation-results.md"

#: Tools that existed once and no longer do. A dataset that names one is
#: grading the agent on a capability nothing implements.
DELETED_TOOL_NAMES = ("generate_lesson", "generate_unit_sequence")


@pytest.fixture(scope="module")
def cases() -> list[dict]:
    data = json.loads(DATASET.read_text(encoding="utf-8"))
    return list(data["eval_cases"])


def _all_text(case: dict) -> str:
    parts = [p["text"] for p in case["prompt"]["parts"]]
    reference = case.get("reference", {}).get("response", {})
    parts.extend(p["text"] for p in reference.get("parts", []))
    return "\n".join(parts)


def test_every_case_has_an_id_and_a_prompt(cases: list[dict]) -> None:
    ids = [case["eval_case_id"] for case in cases]
    assert len(ids) == len(set(ids)), "duplicate eval_case_id"
    for case in cases:
        assert case["prompt"]["role"] == "user"
        assert all(part["text"].strip() for part in case["prompt"]["parts"])


def test_no_case_names_a_deleted_tool(cases: list[dict]) -> None:
    for case in cases:
        text = _all_text(case)
        for name in DELETED_TOOL_NAMES:
            assert name not in text, (
                f"{case['eval_case_id']} still grades the agent on {name!r}, which no longer exists"
            )


def test_the_agent_the_dataset_grades_really_has_no_tools() -> None:
    """The premise of every reference answer: description, never execution."""
    assert list(root_agent.tools) == []


def test_the_references_describe_the_deterministic_route(cases: list[dict]) -> None:
    """At least one case must pin down where execution actually happens."""
    corpus = "\n".join(_all_text(case) for case in cases)
    assert "/lesson-jobs" in corpus
    assert "no authority" in corpus


def test_the_results_document_still_reports_the_real_tiers_as_not_run() -> None:
    """No mocked pass may be presented as provider or GCP validation."""
    text = RESULTS_DOC.read_text(encoding="utf-8")
    for tier in ("local-real-provider", "deployed"):
        row = next(line for line in text.splitlines() if line.startswith(f"| `{tier}`"))
        assert "Not run" in row, f"tier {tier} is claimed as run in the tier table"
    assert "is not provider or GCP validation" in text
