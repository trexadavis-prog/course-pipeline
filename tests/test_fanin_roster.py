"""Fan-in roster check: a unit stage accepts exactly the unit's lessons."""

from __future__ import annotations

import pytest

from lesson_engine.fanin import (
    FanInCoordinator,
    FanInTask,
    LessonRef,
    RosterError,
    SubTaskResult,
    check_roster,
)
from lesson_engine.ledger import LedgerWriter

ROSTER = ["u01-l01", "u01-l02", "u01-l03"]


def ref(
    lesson_id: str, *, unit: str = "unit-1", phase: str = "2", version: str | None = "v7"
) -> LessonRef:
    return LessonRef(lesson_id=lesson_id, unit=unit, phase=phase, input_version=version)


def test_the_exact_roster_passes_in_canonical_order():
    provided = [ref("u01-l03"), ref("u01-l01"), ref("u01-l02")]
    check = check_roster(ROSTER, provided, unit="unit-1", phase="2", input_version="v7")
    assert check.ok
    assert check.ordered == ("u01-l01", "u01-l02", "u01-l03")
    assert check.problems() == []


def test_a_missing_lesson_is_reported():
    check = check_roster(ROSTER, [ref("u01-l01"), ref("u01-l02")], unit="unit-1", phase="2")
    assert not check.ok
    assert check.missing == ("u01-l03",)


def test_a_duplicate_lesson_is_reported_once():
    provided = [ref("u01-l01"), ref("u01-l01"), ref("u01-l01"), ref("u01-l02"), ref("u01-l03")]
    check = check_roster(ROSTER, provided, unit="unit-1", phase="2")
    assert check.duplicate == ("u01-l01",)
    assert check.ordered == ("u01-l01", "u01-l02", "u01-l03")


def test_an_extra_lesson_is_reported():
    provided = [ref(lesson) for lesson in ROSTER] + [ref("u01-l09")]
    check = check_roster(ROSTER, provided, unit="unit-1", phase="2")
    assert check.extra == ("u01-l09",)


def test_a_cross_unit_lesson_is_rejected_even_if_its_id_is_on_the_roster():
    provided = [ref("u01-l01"), ref("u01-l02"), ref("u01-l03", unit="unit-2")]
    check = check_roster(ROSTER, provided, unit="unit-1", phase="2")
    assert check.cross_unit == ("u01-l03",)
    assert check.missing == ("u01-l03",)


def test_phase_and_input_version_must_match():
    provided = [ref("u01-l01", phase="1"), ref("u01-l02", version="v6"), ref("u01-l03")]
    check = check_roster(ROSTER, provided, unit="unit-1", phase="2", input_version="v7")
    assert check.phase_mismatch == ("u01-l01",)
    assert check.version_mismatch == ("u01-l02",)
    assert check.ordered == ("u01-l03",)


def test_input_version_is_only_checked_when_the_fan_in_declares_one():
    provided = [ref("u01-l01", version="v6"), ref("u01-l02", version=None), ref("u01-l03")]
    assert check_roster(ROSTER, provided, unit="unit-1", phase="2").ok


def test_the_check_serialises_for_the_run_record():
    check = check_roster(ROSTER, [ref("u01-l01")], unit="unit-1", phase="2")
    data = check.to_dict()
    assert list(data["missing"]) == ["u01-l02", "u01-l03"]
    assert list(data["ordered"]) == ["u01-l01"]


def test_the_coordinator_refuses_to_run_on_an_inexact_roster(ledger_path):
    writer = LedgerWriter(ledger_path, run_id="run-roster")
    ran: list[str] = []

    def task() -> SubTaskResult:
        ran.append("ran")
        return SubTaskResult(name="unit_test_items")

    bad = check_roster(ROSTER, [ref("u01-l01")], unit="unit-1", phase="2")
    with pytest.raises(RosterError, match="missing"):
        FanInCoordinator(writer).run([FanInTask(name="unit_test_items", run=task)], roster=bad)
    assert ran == [], "sub-tasks must not start on an inexact roster"


def test_the_coordinator_runs_on_an_exact_roster(ledger_path):
    writer = LedgerWriter(ledger_path, run_id="run-roster")
    good = check_roster(ROSTER, [ref(lesson) for lesson in ROSTER], unit="unit-1", phase="2")
    report = FanInCoordinator(writer).run(
        [FanInTask(name="unit_test_items", run=lambda: SubTaskResult(name="unit_test_items"))],
        roster=good,
    )
    assert report is not None
