"""Fan-in: concurrent sub-tasks, but exactly one writer."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

from lesson_engine.fanin import FanInCoordinator, FanInTask, SubTaskResult, collect_commitments
from lesson_engine.ledger import Commitment, LedgerWriter


def commitment(value: str, *, ctype: str = "vocabulary") -> Commitment:
    return Commitment(
        unit="unit-1",
        commitment_type=ctype,
        value=value,
        source_stage="extract",
        lesson_id="u01-l01",
    )


def test_subtasks_run_concurrently_but_one_thread_writes(ledger_path):
    writer = LedgerWriter(ledger_path, run_id="run-1")
    seen_threads: set[int] = set()
    barrier = threading.Barrier(3, timeout=5)

    def make(name: str, values: list[str]):
        def _run() -> SubTaskResult:
            seen_threads.add(threading.get_ident())
            barrier.wait()  # proves the three really do overlap
            return SubTaskResult(name=name, commitments=[commitment(v) for v in values])

        return FanInTask(name=name, run=_run)

    report = FanInCoordinator(writer, max_workers=3).run(
        [
            make("vocabulary_commitments", ["xylem", "phloem"]),
            make("entity_commitments", ["Curie"]),
            make("fact_commitments", ["leaves capture light"]),
        ]
    )

    assert report.ok
    assert len(seen_threads) == 3
    assert len(writer.writer_threads) == 1
    assert writer.writer_threads == {threading.get_ident()}
    assert len(report.write.inserted) == 4
    assert writer.reader.count("unit-1") == 4


STAGES = 6
SUBTASKS = 3


def test_concurrent_stage_writes_all_land_through_the_one_writer(ledger_path):
    """Six stages fan in at once, all sharing one writer.

    Generalises the single-stage test above: many threads may *call* the writer
    concurrently, and the invariant that must hold is that every commitment is
    accounted for by a write the writer itself performed -- no lost update when
    two stages propose the same value, and no row that arrived by another route.
    """
    writer = LedgerWriter(ledger_path, run_id="run-1")
    # Every sub-task across every stage waits here, so the overlap is real and
    # not an artefact of scheduling.
    start = threading.Barrier(STAGES * SUBTASKS, timeout=10)

    def run_stage(stage: int):
        def make(index: int) -> FanInTask:
            name = f"s{stage}-t{index}"

            def _run() -> SubTaskResult:
                start.wait()
                return SubTaskResult(
                    name=name,
                    commitments=[
                        # contended: five values shared across all six stages
                        commitment(f"term-{(stage + index) % 5}"),
                        # uncontended: one value only this stage proposes
                        commitment(f"stage-{stage}-only"),
                    ],
                )

            return FanInTask(name=name, run=_run)

        return FanInCoordinator(writer, max_workers=SUBTASKS).run(
            [make(index) for index in range(SUBTASKS)]
        )

    with ThreadPoolExecutor(max_workers=STAGES) as pool:
        reports = [future.result() for future in [pool.submit(run_stage, s) for s in range(STAGES)]]

    assert all(report.ok for report in reports), [r.errors for r in reports]

    expected = {f"term-{i}" for i in range(5)} | {f"stage-{s}-only" for s in range(STAGES)}
    stored = writer.reader.search("unit-1")

    # no lost updates: every distinct value proposed by any stage is present
    assert {row.value for row in stored} == expected
    # and present exactly once, whichever stage got there first
    assert len(stored) == len(expected)

    # no bypass: every stored row is one this writer inserted, stamped with its run
    inserted = sum(len(report.write.inserted) for report in reports)
    assert inserted == len(stored)
    assert {row.run_id for row in stored} == {"run-1"}

    # the contended values were seen as already-present rather than written twice
    existing = sum(len(report.write.existing) for report in reports)
    assert inserted + existing == STAGES * SUBTASKS * 2  # every proposal accounted for

    # one commit per stage, each serialised through the single writer
    assert len(writer.write_log) == STAGES
    assert sum(entry["inserted"] for entry in writer.write_log) == inserted


def test_duplicate_proposals_across_subtasks_are_deduped(ledger_path):
    writer = LedgerWriter(ledger_path, run_id="run-1")
    tasks = [
        FanInTask(
            name=name,
            run=lambda name=name: SubTaskResult(name=name, commitments=[commitment("xylem")]),
        )
        for name in ("a", "b", "c")
    ]

    report = FanInCoordinator(writer).run(tasks)

    assert len(report.write.inserted) == 1
    assert len(report.write.existing) == 2
    assert writer.reader.count("unit-1") == 1


def test_a_failing_subtask_blocks_the_write(ledger_path):
    writer = LedgerWriter(ledger_path, run_id="run-1")

    def boom() -> SubTaskResult:
        raise RuntimeError("sub-task exploded")

    report = FanInCoordinator(writer).run(
        [
            FanInTask(
                name="ok", run=lambda: SubTaskResult(name="ok", commitments=[commitment("xylem")])
            ),
            FanInTask(name="bad", run=boom),
        ]
    )

    assert not report.ok
    assert report.write is None
    assert writer.reader.count("unit-1") == 0
    assert "sub-task exploded" in report.errors[0]


def test_empty_task_list_is_a_no_op(ledger_path):
    report = FanInCoordinator(LedgerWriter(ledger_path, run_id="run-1")).run([])
    assert report.ok
    assert report.write is None


def test_collect_commitments_is_order_stable():
    results = [
        SubTaskResult(name="b", commitments=[commitment("two")]),
        SubTaskResult(name="a", commitments=[commitment("one")]),
    ]
    assert [c.value for c in collect_commitments(results)] == ["one", "two"]


def test_no_step_0_5_row_declares_fan_in_but_the_seam_still_parses(registry):
    """The Step 0-5 guide has no fan-in step (the unit track is parked), so no
    shipped row declares one. The registry field stays, because the unit track
    will need it, and a row that declares it must still round-trip."""
    assert all(step.fan_in == () for step in registry.steps)

    from lesson_engine.registry import StepDefinition

    step = StepDefinition.from_dict(
        {
            "step_id": "unit_roster",
            "fan_in": ["vocabulary_commitments", "source_commitments"],
            "output_contract": [{"name": "unit_roster", "type": "json"}],
        }
    )
    assert step.fan_in == ("vocabulary_commitments", "source_commitments")
    assert step.to_dict()["fan_in"] == ["vocabulary_commitments", "source_commitments"]
