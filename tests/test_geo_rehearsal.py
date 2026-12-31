"""The frozen GEO candidate can traverse the complete mocked workflow."""

from __future__ import annotations

import json
from pathlib import Path

from lesson_engine import cli

ROOT = Path(__file__).resolve().parent.parent


def test_geo_p3_u2_l2_mock_rehearsal_completes(tmp_path, capsys):
    code = cli.main(
        [
            "--job",
            str(ROOT / "examples" / "job.geo-p3-u2-l2.yaml"),
            "--runs-root",
            str(tmp_path / "runs"),
            "--ledger",
            ":run:",
            "--structure-schema",
            str(ROOT / "registry" / "structure" / "earth_science.json"),
            "--json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)

    assert code == cli.EXIT_OK
    assert payload["status"] == "complete"
    assert payload["message"] == "all stages passed"
    assert payload["halted_at"] is None
    # Steps 1-5 of the ID Guide: seven authoring stages plus the emit.
    assert len(payload["stages"]) == 8
    assert all(stage["passed"] for stage in payload["stages"])
    # Ten human checkpoints in the 2027-28 Phase 3 DAG, every one
    # auto-approved in mocked mode.
    assert [checkpoint["status"] for checkpoint in payload["checkpoints"]] == ["approved"] * 10
