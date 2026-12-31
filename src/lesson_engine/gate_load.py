"""Escalation load: how hard the gate suite is working, per gate and per stage.

CLAUDE.md names this the metric outright -- "Escalation load is the metric
that tells you whether the gate suite is working" -- and it is a metric with a
direction. A gate suite that never escalates is either perfect or asleep. A
gate that escalates on every run is either catching a real recurring defect or
holding an agent to a rule its skill page does not state. Neither reading is
available from a pass/fail line, so the run manifest carries the counts.

Everything here is derived from what the run already wrote: the eval gate
attempts in ``run.json``. Nothing is measured separately, so the numbers
cannot drift from the record they describe.

Two levels, because they answer different questions:

* **per gate** -- is this gate earning its place? Judge calls, failed
  verdicts, retries spent, whether it ended at a person, and which criteria
  actually fail.
* **per stage** -- which skill is the load coming from? A step-scope gate
  charges its judged step. A whole-scope gate has no judged step, so each
  finding is charged to the stage its criterion names as owner. That is the
  whole reason a criterion carries an owner: without it a cross-stage failure
  would be load nobody is accountable for.

Pure functions over plain mappings. This module imports no gate, no registry
and no store, so a reader can see that the metric observes the run rather than
taking part in it.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

#: Bumped when the shape changes, so a reader of an old run.json knows which
#: shape it is holding rather than guessing from the keys present.
GATE_LOAD_VERSION = 1


def _attempts(record: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    return [a for a in (record.get("attempts") or []) if isinstance(a, Mapping)]


def gate_load(gate_id: str, record: Mapping[str, Any]) -> dict[str, Any]:
    """One gate's row.

    ``retries`` is derived rather than counted: every failed verdict either
    sent the judged stage back or ended at a person, and a gate ends at a
    person at most once. Deriving it keeps the number true even for a gate
    whose retry branch the engine never reached.
    """
    attempts = _attempts(record)
    failures = [a for a in attempts if not a.get("passed", False)]
    escalated = bool(record.get("why_human")) or bool(record.get("awaiting_human"))
    failed_criteria: dict[str, int] = {}
    for attempt in failures:
        for finding in attempt.get("findings") or []:
            if isinstance(finding, Mapping) and not finding.get("passed", False):
                key = str(finding.get("criterion_id") or "")
                if key:
                    failed_criteria[key] = failed_criteria.get(key, 0) + 1
    scope = str((attempts[-1].get("definition") or {}).get("scope") or "") if attempts else ""
    return {
        "gate": gate_id,
        "scope": scope,
        "judge_calls": len(attempts),
        "failed_verdicts": len(failures),
        "retries": max(len(failures) - (1 if escalated else 0), 0),
        "escalated": escalated,
        "failed_criteria": failed_criteria,
    }


def _charge(per_stage: dict[str, dict[str, Any]], step_id: str, gate_id: str) -> dict[str, Any]:
    row = per_stage.setdefault(
        step_id, {"step_id": step_id, "findings": 0, "retries": 0, "escalations": 0, "gates": []}
    )
    if gate_id not in row["gates"]:
        row["gates"].append(gate_id)
    return row


def escalation_load(quality_checks: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """The whole run's load, ready to sit in the manifest.

    A step-scope gate charges its judged step: its findings are about that
    step's output, and a retry re-ran that step. A whole-scope gate charges
    each finding's owner instead -- it re-ran nothing, and its escalation is
    charged to every stage a failing criterion named, because each of them has
    something to change.
    """
    per_gate: dict[str, dict[str, Any]] = {}
    per_stage: dict[str, dict[str, Any]] = {}
    for gate_id, record in sorted(quality_checks.items()):
        if not isinstance(record, Mapping):  # pragma: no cover - run.json is ours
            continue
        row = gate_load(gate_id, record)
        per_gate[gate_id] = row
        attempts = _attempts(record)
        whole = row["scope"] not in ("", "step")
        if not whole:
            judged = str(attempts[-1].get("judges") or "") if attempts else ""
            if judged:
                stage = _charge(per_stage, judged, gate_id)
                stage["findings"] += sum(row["failed_criteria"].values())
                stage["retries"] += row["retries"]
                stage["escalations"] += 1 if row["escalated"] else 0
            continue
        owners: set[str] = set()
        for attempt in attempts:
            if attempt.get("passed", False):
                continue
            for finding in attempt.get("findings") or []:
                if not isinstance(finding, Mapping) or finding.get("passed", False):
                    continue
                owner = str(finding.get("owner_step_id") or "")
                if not owner:
                    continue
                owners.add(owner)
                _charge(per_stage, owner, gate_id)["findings"] += 1
        if row["escalated"]:
            for owner in owners:
                _charge(per_stage, owner, gate_id)["escalations"] += 1
    return {
        "version": GATE_LOAD_VERSION,
        "per_gate": per_gate,
        "per_stage": {k: per_stage[k] for k in sorted(per_stage)},
        "totals": {
            "judge_calls": sum(r["judge_calls"] for r in per_gate.values()),
            "failed_verdicts": sum(r["failed_verdicts"] for r in per_gate.values()),
            "retries": sum(r["retries"] for r in per_gate.values()),
            "escalations": sum(1 for r in per_gate.values() if r["escalated"]),
        },
    }
