"""The unit pass: the one check that reads more than one lesson.

Ticket #47 asks for a gate that "runs over a course too: once every lesson in
a unit has passed, a unit-level pass checks cross-lesson commitments against
the ledger (no duplicated props, scriptures, hooks)."

The reason it exists is a gap in the ledger, and it is worth stating plainly
because nothing else in the engine covers it. The ledger's
``UNIQUE(unit, commitment_type, value)`` refuses a duplicate *row*. It does not
refuse a duplicate *claim*: when a second lesson commits a term the first
already owns, the writer finds the existing row and hands it back as
``existing``, and the run carries on. Two lessons then teach the same
vocabulary term and neither of them knows. The constraint is also exact text,
so "Photosynthesis" and "photosynthesis" are two rows and no rule is broken at
all.

So the unit pass is deterministic -- no model answers any of it -- and the
verdict says so. It is also read-only: it opens the ledger to look rows up and
never writes, because a pass that could write could settle its own finding.

The four criteria of ``quality_check_unit`` are those two holes, once for
vocabulary and once for sources::

    EGU-C1  no lesson teaches a term another lesson owns      -> script
    EGU-C2  two lessons spell one term two ways               -> script
    EGU-C3  no lesson cites a source another lesson owns      -> reason_relate
    EGU-C4  two lessons spell one source two ways             -> reason_relate
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import REGISTRY_PATH

from lesson_engine import cli
from lesson_engine.ledger import LedgerRow
from lesson_engine.quality_checks import SCOPE_LESSON, SCOPE_UNIT
from lesson_engine.registry import StepRegistry
from lesson_engine.runstore import RunStore
from lesson_engine.unit_pass import (
    CHECK_OWNED,
    CHECK_SPELLING,
    CHECKS,
    EVIDENCE_LIMIT,
    UNIT_GATE_ID,
    UNIT_PASS_VERSION,
    LessonClaim,
    UnitLesson,
    UnitPassError,
    check_coverage,
    check_ready,
    declared_commitment_types,
    fold,
    gate_passed,
    lesson_from_store,
    run_unit_pass,
)

UNIT = "unit-01"
OWNERS = {"script": "stage-1-skill-1", "reason_relate": "stage-1-skill-1.2"}


# =========================================================================
# Helpers
# =========================================================================
@pytest.fixture
def definition(registry):
    return registry.quality_checks[UNIT_GATE_ID]


@pytest.fixture
def declared(registry) -> dict[str, str]:
    return declared_commitment_types(registry)


class FakeLedger:
    """The ledger's read face, holding exactly the rows a test puts in it.

    A real SQLite ledger is exercised by the end-to-end test at the bottom.
    Up here the rows are the fixture: the interesting cases are a row missing
    and a row attributed to the wrong lesson, and both are hard to arrange by
    running a pipeline and easy to state directly.
    """

    def __init__(self, *rows: tuple[str, str, str]):
        self.rows = [
            LedgerRow(
                id=index + 1,
                unit=UNIT,
                commitment_type=commitment_type,
                value=value,
                source_stage="stage-1-skill-1",
                run_id="run-x",
                created_at="2026-09-18T00:00:00Z",
                lesson_id=lesson_id,
            )
            for index, (commitment_type, value, lesson_id) in enumerate(rows)
        ]
        self.lookups: list[tuple[str, str, str]] = []

    def search(self, unit, *, commitment_type=None, value=None):
        return tuple(
            row
            for row in self.rows
            if row.unit == unit
            and (commitment_type is None or row.commitment_type == commitment_type)
            and (value is None or row.value == value)
        )

    def find_one(self, unit, commitment_type, value):
        self.lookups.append((unit, commitment_type, value))
        found = self.search(unit, commitment_type=commitment_type, value=value)
        return found[0] if found else None

    def count(self, unit=None):
        return len([r for r in self.rows if unit is None or r.unit == unit])

    def snapshot(self, unit):
        return {"unit": unit, "rows": [row.to_dict() for row in self.rows]}


def lesson(lesson_id: str, *claims: tuple[str, str], passed: bool = True) -> UnitLesson:
    return UnitLesson(
        lesson_id=lesson_id,
        unit=UNIT,
        run_id=f"run-{lesson_id}",
        passed=passed,
        claims=tuple(
            LessonClaim(lesson_id=lesson_id, commitment_type=kind, value=value, block=kind)
            for kind, value in claims
        ),
    )


def report_for(definition, lessons, ledger, declared):
    return run_unit_pass(definition, lessons, ledger, defect_owners=OWNERS, declared=declared)


def finding(report, criterion_id: str) -> dict:
    return next(dict(f) for f in report.findings if f["criterion_id"] == criterion_id)


def owned_rows(*lessons: UnitLesson) -> tuple[tuple[str, str, str], ...]:
    """Ledger rows that agree with every claim: nothing wrong anywhere."""
    return tuple(
        (claim.commitment_type, claim.value, item.lesson_id)
        for item in lessons
        for claim in item.claims
    )


# =========================================================================
# The definition
# =========================================================================
def test_the_unit_gate_is_scoped_to_a_unit_and_never_retries(definition):
    assert definition.scope == SCOPE_UNIT
    assert definition.whole_scope is True
    assert definition.judges_step_id == ""
    assert definition.retry_cap == 0
    assert definition.on_exhausted == "human_correction"
    assert sorted(definition.criterion_ids) == ["EGU-C1", "EGU-C2", "EGU-C3", "EGU-C4"]


def test_every_criterion_has_a_check_and_an_owner(definition):
    for criterion in definition.criteria:
        assert criterion.id in CHECKS, criterion.id
        assert criterion.owner in OWNERS, criterion.id
        assert criterion.source.file.startswith("specs/skills/"), criterion.id


def test_the_two_commitment_types_the_registry_declares_are_both_covered(definition, declared):
    """The gate and the registry describe the same commitments, today and later.

    Only vocabulary and sources are committed right now. When props, hooks or
    scriptures are added to a registry row, ``check_coverage`` fails until a
    criterion covers them -- which is the point: a commitment type nothing
    compares across lessons is a duplicate nobody would ever report.
    """
    assert declared == {"vocabulary_terms": "vocabulary", "source_claims": "source"}
    assert set(definition.blocks) == set(declared)
    check_coverage(definition, declared)


# =========================================================================
# fold -- what "the same word" means here
# =========================================================================
@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("Photosynthesis", "photosynthesis"),
        ("Cell wall", "cell  wall"),
        ("Mitochondria.", "mitochondria"),
        (" Osmosis ", "osmosis"),
    ],
)
def test_case_punctuation_and_spacing_are_the_same_word(left, right):
    assert fold(left) == fold(right)


@pytest.mark.parametrize(
    ("left", "right"),
    [("cell", "cells"), ("photosynthesis", "photosynthetic"), ("mitosis", "meiosis")],
)
def test_nothing_else_is(left, right):
    """No stemming and no synonyms.

    A pass that decided two different terms are "really" the same would be
    making the editorial judgement it exists to avoid, and it would make that
    judgement with nobody reading it.
    """
    assert fold(left) != fold(right)


# =========================================================================
# EGU-C1 / EGU-C3 -- a claim the ledger gives to someone else
# =========================================================================
def test_a_clean_unit_passes_every_criterion(definition, declared):
    lessons = [
        lesson("u01-l01", ("vocabulary", "photosynthesis"), ("source", "Alma 32")),
        lesson("u01-l02", ("vocabulary", "osmosis"), ("source", "Moses 1")),
    ]
    report = report_for(definition, lessons, FakeLedger(*owned_rows(*lessons)), declared)

    assert report.passed is True
    assert report.unit == UNIT
    assert report.lessons == ("u01-l01", "u01-l02")
    assert [f["criterion_id"] for f in report.findings] == list(definition.criterion_ids)
    assert report.owners == ()


def test_a_term_the_ledger_records_against_another_lesson_fails(definition, declared):
    """The hole the UNIQUE constraint leaves open.

    Lesson 2 committed a term lesson 1 already owned. The writer found the
    existing row and handed it back rather than inserting one, so the run
    carried on and nothing reported it. Here it is reported.
    """
    first = lesson("u01-l01", ("vocabulary", "photosynthesis"))
    second = lesson("u01-l02", ("vocabulary", "photosynthesis"))
    ledger = FakeLedger(("vocabulary", "photosynthesis", "u01-l01"))
    report = report_for(definition, [first, second], ledger, declared)

    assert report.passed is False
    failed = finding(report, "EGU-C1")
    assert failed["passed"] is False
    assert "u01-l02" in failed["evidence"]
    assert "u01-l01" in failed["evidence"]
    assert finding(report, "EGU-C2")["passed"] is True


def test_a_claim_with_no_ledger_row_at_all_fails(definition, declared):
    """A commitment nothing recorded stops nothing.

    The ledger's whole job is to make a second claim impossible. A term that
    never reached a row is a term the next lesson may take, so an unrecorded
    claim is a finding rather than a silence.
    """
    only = lesson("u01-l01", ("vocabulary", "photosynthesis"))
    report = report_for(definition, [only], FakeLedger(), declared)

    failed = finding(report, "EGU-C1")
    assert failed["passed"] is False
    assert "no row" in failed["evidence"]


def test_a_source_another_lesson_owns_fails_its_own_criterion(definition, declared):
    """Sources are checked separately from terms, and route to a different agent."""
    first = lesson("u01-l01", ("source", "Alma 32:28"))
    second = lesson("u01-l02", ("source", "Alma 32:28"))
    ledger = FakeLedger(("source", "Alma 32:28", "u01-l01"))
    report = report_for(definition, [first, second], ledger, declared)

    failed = finding(report, "EGU-C3")
    assert failed["passed"] is False
    assert failed["commitment_type"] == "source"
    assert failed["check"] == CHECK_OWNED
    assert finding(report, "EGU-C1")["passed"] is True


def test_a_lesson_holding_its_own_claim_is_not_a_duplicate(definition, declared):
    """The obvious false positive, ruled out.

    Every lesson's own terms are in the ledger under its own name. A check
    that read "this term is in the ledger" as a problem would fail every unit
    that ever ran.
    """
    only = lesson("u01-l01", ("vocabulary", "photosynthesis"), ("source", "Alma 32"))
    report = report_for(definition, [only], FakeLedger(*owned_rows(only)), declared)
    assert report.passed is True


def test_the_evidence_is_capped_so_a_finding_stays_readable(definition, declared):
    many = lesson("u01-l01", *[("vocabulary", f"term {n}") for n in range(20)])
    report = report_for(definition, [many], FakeLedger(), declared)

    lines = finding(report, "EGU-C1")["evidence"].splitlines()
    assert len(lines) == EVIDENCE_LIMIT
    assert "20 vocabulary claim(s)" in finding(report, "EGU-C1")["reason"]


# =========================================================================
# EGU-C2 / EGU-C4 -- one word, two spellings
# =========================================================================
def test_two_lessons_spelling_one_term_two_ways_fails(definition, declared):
    """The second hole: UNIQUE compares exact text.

    "Photosynthesis" and "photosynthesis" are two rows, so the constraint is
    satisfied and two lessons teach the same term anyway. Nothing but a
    comparison on the folded form can see it.
    """
    first = lesson("u01-l01", ("vocabulary", "Photosynthesis"))
    second = lesson("u01-l02", ("vocabulary", "photosynthesis"))
    ledger = FakeLedger(*owned_rows(first, second))
    report = report_for(definition, [first, second], ledger, declared)

    failed = finding(report, "EGU-C2")
    assert failed["passed"] is False
    assert failed["check"] == CHECK_SPELLING
    assert "'photosynthesis' is claimed as" in failed["evidence"]
    # Both rows exist and each belongs to its own lesson, so the ownership
    # criterion is satisfied. That is exactly why this second check is needed.
    assert finding(report, "EGU-C1")["passed"] is True


def test_two_spellings_of_one_source_fail_the_source_criterion(definition, declared):
    first = lesson("u01-l01", ("source", "Alma 32:28"))
    second = lesson("u01-l02", ("source", "alma 32 28"))
    ledger = FakeLedger(*owned_rows(first, second))
    report = report_for(definition, [first, second], ledger, declared)

    assert finding(report, "EGU-C4")["passed"] is False
    assert finding(report, "EGU-C2")["passed"] is True


def test_one_lesson_spelling_its_own_term_twice_is_not_a_cross_lesson_defect(definition, declared):
    """Two spellings inside one lesson are that lesson's problem, not the unit's.

    This pass reports commitments that cross lessons. A lesson inconsistent
    with itself is a defect its own eval gate and its own reviewer see, and
    reporting it here would send the unit a finding it cannot act on.
    """
    only = lesson("u01-l01", ("vocabulary", "Photosynthesis"), ("vocabulary", "photosynthesis"))
    report = report_for(definition, [only], FakeLedger(*owned_rows(only)), declared)
    assert finding(report, "EGU-C2")["passed"] is True


def test_two_lessons_using_the_identical_spelling_is_the_other_criterion(definition, declared):
    """Same text is an ownership defect, not a spelling one.

    The two criteria are meant to stay distinct: one says a lesson took what
    another owns, the other says the ledger could not tell they were the same
    word. Reporting one defect under both names would double-charge an agent.
    """
    first = lesson("u01-l01", ("vocabulary", "photosynthesis"))
    second = lesson("u01-l02", ("vocabulary", "photosynthesis"))
    ledger = FakeLedger(("vocabulary", "photosynthesis", "u01-l01"))
    report = report_for(definition, [first, second], ledger, declared)

    assert finding(report, "EGU-C1")["passed"] is False
    assert finding(report, "EGU-C2")["passed"] is True


# =========================================================================
# Routing and the shape of the verdict
# =========================================================================
@pytest.mark.parametrize(
    ("criterion_id", "owner"),
    [
        ("EGU-C1", "script"),
        ("EGU-C2", "script"),
        ("EGU-C3", "reason_relate"),
        ("EGU-C4", "reason_relate"),
    ],
)
def test_each_finding_carries_the_agent_that_owes_the_fix(
    definition, declared, criterion_id, owner
):
    report = report_for(definition, [lesson("u01-l01")], FakeLedger(), declared)
    found = finding(report, criterion_id)
    assert found["owner"] == owner
    assert found["owner_step_id"] == OWNERS[owner]


def test_the_report_names_the_agents_its_failures_belong_to(definition, declared):
    first = lesson("u01-l01", ("vocabulary", "photosynthesis"), ("source", "Alma 32"))
    second = lesson("u01-l02", ("vocabulary", "photosynthesis"), ("source", "Alma 32"))
    ledger = FakeLedger(
        ("vocabulary", "photosynthesis", "u01-l01"), ("source", "Alma 32", "u01-l01")
    )
    report = report_for(definition, [first, second], ledger, declared)

    assert report.owners == ("stage-1-skill-1", "stage-1-skill-1.2")


def test_the_verdict_says_no_model_answered_it(definition, declared):
    """A deterministic verdict recorded as one.

    Everything else in the eval-gate record is a judge's answer. A reader who
    assumed a model decided this would weigh it the same way, and it should be
    weighed differently: this one is arithmetic over the ledger.
    """
    lessons = [lesson("u01-l01"), lesson("u01-l02")]
    report = report_for(definition, lessons, FakeLedger(), declared)

    assert report.verdict.judge == {
        "kind": "deterministic",
        "by": f"lesson_engine.unit_pass v{UNIT_PASS_VERSION}",
        "scope": SCOPE_UNIT,
        "unit": UNIT,
        "lessons": ["u01-l01", "u01-l02"],
    }
    assert report.definition["id"] == UNIT_GATE_ID
    assert len(report.definition["sha256"]) == 64


def test_the_pass_reads_the_ledger_and_writes_nothing(definition, declared):
    """Read-only, checked against the object it was handed.

    ``FakeLedger`` has no write method at all, so a pass that tried to commit
    anything would fail here rather than quietly settling its own finding in
    a real run.
    """
    ledger = FakeLedger(("vocabulary", "photosynthesis", "u01-l01"))
    report_for(definition, [lesson("u01-l01", ("vocabulary", "photosynthesis"))], ledger, declared)

    assert ledger.lookups == [(UNIT, "vocabulary", "photosynthesis")]
    assert not hasattr(ledger, "commit")


def test_the_report_serialises_to_the_file_the_cli_writes(definition, declared):
    failing = lesson("u01-l01", ("vocabulary", "photosynthesis"))
    report = report_for(definition, [failing], FakeLedger(), declared)
    data = json.loads(json.dumps(report.to_dict()))

    assert data["version"] == UNIT_PASS_VERSION
    assert data["unit"] == UNIT
    assert data["lessons"] == ["u01-l01"]
    assert data["passed"] is False
    assert [f["criterion_id"] for f in data["findings"]] == list(definition.criterion_ids)


# =========================================================================
# Preconditions -- the pass refuses rather than guessing
# =========================================================================
def test_a_unit_with_no_lessons_is_refused():
    with pytest.raises(UnitPassError, match="Nothing to compare"):
        check_ready([])


def test_lessons_from_two_units_are_refused():
    with pytest.raises(UnitPassError, match="duplicates the ledger never claimed"):
        check_ready(
            [lesson("u01-l01"), UnitLesson(lesson_id="u02-l01", unit="unit-02", passed=True)]
        )


def test_a_unit_whose_lessons_have_not_all_passed_is_refused():
    """The trigger condition, enforced.

    "Once every lesson in a unit has passed" is the ticket's wording. Running
    early would compare a finished lesson against a draft and charge an agent
    for work still in flight.
    """
    with pytest.raises(UnitPassError, match=r"\['u01-l02'\] have not"):
        check_ready([lesson("u01-l01"), lesson("u01-l02", passed=False)])


def test_a_ready_unit_returns_the_unit_it_belongs_to():
    assert check_ready([lesson("u01-l01"), lesson("u01-l02")]) == UNIT


def test_a_lesson_gate_cannot_be_run_as_a_unit_pass(registry, declared):
    with pytest.raises(UnitPassError, match=f"scope '{SCOPE_LESSON}'"):
        check_coverage(registry.quality_checks["quality_check_all"], declared)


def test_a_criterion_nothing_decides_is_refused(definition, declared, monkeypatch):
    monkeypatch.delitem(CHECKS, "EGU-C4")
    with pytest.raises(UnitPassError, match="only appears to enforce"):
        check_coverage(definition, declared)


def test_a_commitment_type_no_criterion_covers_is_refused(definition, declared):
    """The check that fires the day a new commitment type is added.

    Props, hooks and scriptures are named in CLAUDE.md as commitments. When
    one gets a registry row, this refuses the unit pass until the gate has a
    criterion for it -- rather than passing a unit it never compared.
    """
    with pytest.raises(UnitPassError, match=r"\['prop'\]"):
        check_coverage(definition, {**declared, "prop_list": "prop"})


def test_a_gate_reading_blocks_the_registry_does_not_commit_is_refused(definition, declared):
    with pytest.raises(UnitPassError, match="name the commitment-bearing"):
        check_coverage(
            definition, {name: kind for name, kind in declared.items() if name != "source_claims"}
        )


# =========================================================================
# gate_passed -- what "finished" means
# =========================================================================
def test_a_lesson_is_finished_when_its_last_gate_attempt_passed():
    assert gate_passed({"quality_check_all": {"attempts": [{"passed": True}]}}) is True


def test_a_lesson_still_waiting_on_a_person_is_not_finished():
    """Awaiting reads as not passed, whatever the last attempt said.

    A gate held open for a human correction has no verdict yet. Reading its
    last answer would let a unit pass run over a lesson somebody is still
    deciding about.
    """
    record = {"quality_check_all": {"attempts": [{"passed": True}], "awaiting_human": True}}
    assert gate_passed(record) is False


def test_a_lesson_whose_gate_never_ran_is_not_finished():
    assert gate_passed({}) is False
    assert gate_passed({"quality_check_all": {"attempts": []}}) is False
    assert gate_passed({"quality_check_all": {"attempts": [{"passed": False}]}}) is False


# =========================================================================
# End to end: real runs, a real ledger, the CLI
# =========================================================================
@pytest.fixture
def two_lessons(tmp_path, job_dict, capsys):
    """Two finished lessons of one unit, sharing one ledger."""
    runs_root = tmp_path / "runs"
    ledger = tmp_path / "ledger.sqlite3"
    run_ids = []
    for lesson_id in ("u01-l01", "u01-l03"):
        data = json.loads(json.dumps(job_dict))
        data["lesson"]["lesson_id"] = lesson_id
        path = tmp_path / f"job-{lesson_id}.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        args = [
            "--job",
            str(path),
            "--runs-root",
            str(runs_root),
            "--ledger",
            str(ledger),
            "--json",
        ]
        assert cli.main(args) == cli.EXIT_OK
        run_ids.append(json.loads(capsys.readouterr().out)["run_id"])
    return runs_root, ledger, run_ids


def test_a_finished_run_reads_back_as_a_unit_lesson(two_lessons):
    """Claims come off the durable blocks by name, as every gate reads them."""
    runs_root, _, run_ids = two_lessons
    registry = StepRegistry.load(REGISTRY_PATH)
    blocks = declared_commitment_types(registry)
    store = RunStore.open(runs_root, run_ids[0])

    read = lesson_from_store(store, blocks)
    assert read.lesson_id == "u01-l01"
    assert read.unit == UNIT
    assert read.run_id == run_ids[0]
    assert read.passed is True
    assert {claim.block for claim in read.claims} == set(blocks)
    assert {claim.commitment_type for claim in read.claims} == set(blocks.values())
    assert all(claim.lesson_id == "u01-l01" for claim in read.claims)


def test_the_cli_passes_a_unit_whose_lessons_claimed_different_things(two_lessons, capsys):
    runs_root, ledger, run_ids = two_lessons
    code = cli.main(
        ["--unit-pass", *run_ids, "--runs-root", str(runs_root), "--ledger", str(ledger)]
    )
    out = capsys.readouterr().out

    assert code == cli.EXIT_OK, out
    assert f"unit {UNIT}: passed (2 lessons)" in out
    for criterion_id in ("EGU-C1", "EGU-C2", "EGU-C3", "EGU-C4"):
        assert f"[PASS] {criterion_id}" in out


def test_the_cli_writes_the_report_beside_the_runs(two_lessons):
    runs_root, ledger, run_ids = two_lessons
    cli.main(["--unit-pass", *run_ids, "--runs-root", str(runs_root), "--ledger", str(ledger)])

    written = json.loads((runs_root / "unit_pass" / f"{UNIT}.json").read_text(encoding="utf-8"))
    assert written["unit"] == UNIT
    assert written["passed"] is True
    assert written["lessons"] == ["u01-l01", "u01-l03"]
    assert written["judge"]["kind"] == "deterministic"


def test_the_cli_refuses_a_partial_unit(two_lessons, capsys):
    """One run of a two-lesson unit is not a unit.

    The pass would happily compare one lesson against itself and report
    nothing wrong, which is the most misleading answer available.
    """
    runs_root, ledger, run_ids = two_lessons
    store = RunStore.open(runs_root, run_ids[1])
    record = store.record
    record.quality_checks["quality_check_all"]["awaiting_human"] = True
    store.save()

    code = cli.main(
        ["--unit-pass", *run_ids, "--runs-root", str(runs_root), "--ledger", str(ledger)]
    )
    err = capsys.readouterr().err
    assert code == cli.EXIT_ERROR
    assert "have not" in err


def test_the_cli_reports_a_real_cross_lesson_duplicate(two_lessons, capsys):
    """The end-to-end case the ticket describes, with a real ledger behind it.

    Lesson 2's claim is rewritten to a term lesson 1 owns -- exactly what a
    second lesson repeating a vocabulary term looks like on disk -- and the
    pass finds it by looking the value up in the ledger the runs wrote.
    """
    runs_root, ledger, run_ids = two_lessons
    registry = StepRegistry.load(REGISTRY_PATH)
    blocks = declared_commitment_types(registry)
    first = lesson_from_store(RunStore.open(runs_root, run_ids[0]), blocks)
    stolen = next(c for c in first.claims if c.commitment_type == "vocabulary")

    second = RunStore.open(runs_root, run_ids[1])
    target = Path(second.path) / "stages" / "stage-1-skill-1" / "sentinels.json"
    written = json.loads(target.read_text(encoding="utf-8"))
    written["vocabulary_terms"]["payload"] = stolen.value + "\n"
    target.write_text(json.dumps(written, indent=2), encoding="utf-8")

    code = cli.main(
        ["--unit-pass", *run_ids, "--runs-root", str(runs_root), "--ledger", str(ledger)]
    )
    out = capsys.readouterr().out

    assert code == cli.EXIT_FAILED
    assert "[FAIL] EGU-C1" in out
    assert "owner: script -> stage-1-skill-1" in out
    assert "u01-l01" in out
