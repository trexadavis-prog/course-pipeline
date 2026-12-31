"""Run the nine deployment scenarios and write a tier-labelled results file.

There are three tiers, and a pass in one proves nothing about the others:

``mocked``
    ``tests/test_deployment_scenarios.py`` against fakes. No Google Cloud call,
    no provider call, no network. This tier is runnable anywhere, including CI.

``local-real-provider``
    The same scenarios with a real Vertex provider, from a workstation holding
    Application Default Credentials. Not implemented here, because the
    scenarios' fakes are what make them deterministic; this tier needs the
    engine pointed at a live provider and a budget the operator has approved.

``deployed``
    The scenarios driven over HTTP against a deployed Agent Runtime instance.
    Needs a deployment, which needs the user's explicit approval.

The two real tiers therefore REFUSE to run rather than reporting anything. A
results file for them is written only with ``"status": "not_run"`` and the
prerequisites that are missing, so a mocked pass can never be mistaken for
real provider or GCP validation.

Usage::

    python scripts/run_deployment_scenarios.py                     # mocked
    python scripts/run_deployment_scenarios.py --tier deployed \\
        --url https://...  # records what is missing, runs nothing
"""

from __future__ import annotations

import argparse
import ast
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
SUITE = Path("tests/test_deployment_scenarios.py")
OUTPUT_DIR = REPO / "artifacts" / "eval"

TIER_MOCKED = "mocked"
TIER_LOCAL_REAL = "local-real-provider"
TIER_DEPLOYED = "deployed"
TIERS = (TIER_MOCKED, TIER_LOCAL_REAL, TIER_DEPLOYED)

#: What each tier would actually exercise. Written into the results file so a
#: reader of the file alone -- not of this script -- knows what it covers.
TIER_MEANING = {
    TIER_MOCKED: (
        "Engine contracts against fakes. No provider call, no Google Cloud call, "
        "no network. Proves the refusals and routing decisions hold; proves "
        "nothing about model availability, Firestore, Cloud Storage, or a "
        "deployed instance."
    ),
    TIER_LOCAL_REAL: (
        "The same scenarios with a live Vertex provider under Application "
        "Default Credentials. Costs real model calls."
    ),
    TIER_DEPLOYED: (
        "The scenarios driven over HTTP against a deployed Agent Runtime "
        "instance, through the reasoningEngines /api passthrough."
    ),
}

#: Missing prerequisites are reported, not worked around.
TIER_PREREQUISITES = {
    TIER_LOCAL_REAL: (
        "A chosen GOOGLE_CLOUD_PROJECT and region",
        "Application Default Credentials with Vertex AI User",
        "Verified availability of gemini-3.8-flash in that region",
        "LESSON_ENGINE_RUNS_BUCKET, because a non-mock run refuses to start without it",
        "An operator-approved budget for real model calls",
    ),
    TIER_DEPLOYED: (
        "Every local-real-provider prerequisite",
        "A deployed Agent Runtime instance and its --url",
        "The user's explicit approval of that deployment",
    ),
}


def _load_scenarios() -> dict[str, str]:
    """Read the scenario map out of the suite's source, without importing it.

    Parsed rather than imported: importing the module would pull in pytest
    fixtures and the whole app package for what is a dictionary of strings.
    """
    tree = ast.parse((REPO / SUITE).read_text(encoding="utf-8"))
    for node in tree.body:
        targets = getattr(node, "targets", []) or [getattr(node, "target", None)]
        names = [t.id for t in targets if isinstance(t, ast.Name)]
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and "SCENARIOS" in names and node.value is not None:
            scenarios = ast.literal_eval(node.value)
            return {str(k): str(v) for k, v in scenarios.items()}
    raise SystemExit(f"{SUITE} declares no SCENARIOS map")


def _run_mocked(scenarios: dict[str, str]) -> tuple[dict[str, Any], int]:
    """Run each scenario's test as its own pytest node, one result each."""
    outcomes: dict[str, Any] = {}
    failed = 0
    for scenario, test_name in scenarios.items():
        node = f"{SUITE.as_posix()}::{test_name}"
        completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
            [sys.executable, "-m", "pytest", "-q", "-p", "no:warnings", node],
            cwd=REPO,
            capture_output=True,
            text=True,
        )
        passed = completed.returncode == 0
        failed += 0 if passed else 1
        outcomes[scenario] = {
            "test": node,
            "result": "pass" if passed else "fail",
            # The tail is enough to see WHICH assertion failed without
            # pasting a whole pytest run into the results file.
            "detail": "" if passed else completed.stdout.strip()[-2000:],
        }
        print(f"  {'PASS' if passed else 'FAIL'}  {scenario}")
    return outcomes, failed


def _not_run(scenarios: dict[str, str]) -> dict[str, Any]:
    reason = (
        "This tier is not implemented in this repository state. It requires "
        "prerequisites the environment does not have, and reporting a mocked "
        "result under this tier would misrepresent what was verified."
    )
    return {
        scenario: {
            "test": f"{SUITE.as_posix()}::{test_name}",
            "result": "not_run",
            "detail": reason,
        }
        for scenario, test_name in scenarios.items()
    }


def _write(payload: dict[str, Any], tier: str) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    path = OUTPUT_DIR / f"{tier}-{stamp}.json"
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tier", choices=TIERS, default=TIER_MOCKED)
    parser.add_argument(
        "--url",
        default=None,
        help="Deployed Agent Runtime base URL. Recorded, but does not make the "
        "deployed tier runnable on its own.",
    )
    args = parser.parse_args(argv)
    tier = args.tier
    scenarios = _load_scenarios()

    payload: dict[str, Any] = {
        "tier": tier,
        "tier_meaning": TIER_MEANING[tier],
        "generated_at": datetime.now(UTC).isoformat(),
        "suite": SUITE.as_posix(),
        "scenario_count": len(scenarios),
        # Stated on every tier, so no reader has to infer it.
        "validates_real_provider": False,
        "validates_gcp": False,
    }

    if tier == TIER_MOCKED:
        print(f"Running {len(scenarios)} mocked deployment scenarios")
        outcomes, failed = _run_mocked(scenarios)
        payload["status"] = "complete"
        payload["scenarios"] = outcomes
        payload["passed"] = sum(1 for o in outcomes.values() if o["result"] == "pass")
        payload["failed"] = failed
        path = _write(payload, tier)
        print(f"\n{payload['passed']}/{len(scenarios)} passed -> {path}")
        print(
            "This is the MOCKED tier. It is not provider or GCP validation; see "
            "docs/evaluation-results.md."
        )
        return 1 if failed else 0

    payload["status"] = "not_run"
    payload["missing_prerequisites"] = list(TIER_PREREQUISITES[tier])
    payload["scenarios"] = _not_run(scenarios)
    if args.url:
        payload["url"] = args.url
    path = _write(payload, tier)
    print(f"Tier {tier!r} was NOT run. Prerequisites:")
    for item in TIER_PREREQUISITES[tier]:
        print(f"  - {item}")
    print(f"Recorded as not_run -> {path}")
    # Non-zero: nothing was verified, and a green exit code here would be the
    # exact confusion this script exists to prevent.
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
