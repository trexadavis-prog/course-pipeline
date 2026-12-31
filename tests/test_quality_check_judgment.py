"""The Step 1 Check judgment rules, judged instead of repaired.

Until ADR 0007 the failure ladder ran a judgment critic after every model
stage, carrying the 31 rules in ``specs/skills/critic/P1.md``, ``P2.md`` and
``P3.md``, and repaired a failing block with one Gemini call and one Fable
call before escalating. That critic is retired. The same rules became the
criteria of a whole-lesson eval gate, and ADR 0008 merged that gate into Eval
Gate ALL, so they are now the ``EGJ-`` criteria of the one gate over the
finished lesson::

    stage-5-skill-5 -> [FINAL REVIEW - ID] -> [PM SIGN OFF]
        -> <EVAL GATE ALL> -> emit

This file covers the ``EGJ-`` half of that gate; ``test_quality_check_all.py``
covers the ``EGA-`` half and the gate's own machinery. What it pins, each in
its own section: that every critic rule still has a criterion carrying it,
that each criterion is lifted verbatim from the migrated Step 1 Check page it
cites, that the judge is told which phase's page applies, that a failure stops
delivery and names the agent that owes the fix, and that the gate sits where
the lane says. Nothing here calls a model.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from conftest import REGISTRY_PATH
from fakes import FakeEmitter
from test_quality_check_all import ScriptedJudge, build

from lesson_engine.gates.quality_check import checker_instructions
from lesson_engine.quality_checks import (
    SCOPE_LESSON,
    QualityCheckDefinition,
    load_quality_check_definitions,
)
from lesson_engine.runstore import STATUS_COMPLETE, STATUS_HALTED, RunStore

GATE = "quality_check_all"
FINAL_COURSE_REVIEW = "final_course_review"

REPO = Path(__file__).resolve().parents[1]
CRITIC_RULES = REPO / "specs" / "skills" / "critic"
MIGRATED = REPO / "specs" / "migrated"

#: The critic rule the migration recorded as excluded, and left excluded.
EXCLUDED = {"P2-C14"}

#: Which agent owes the fix when each criterion fails. Written out rather than
#: read off the yaml on purpose: this table IS the routing rule.
ROUTING = {
    "EGJ-C01": ("script", "stage-1-skill-1"),
    "EGJ-C02": ("teacher_activity", "stage-3-skill-3.1"),
    "EGJ-C03": ("script", "stage-1-skill-1"),
    "EGJ-C04": ("script", "stage-1-skill-1"),
    "EGJ-C05": ("script", "stage-1-skill-1"),
    "EGJ-C06": ("teacher_activity", "stage-3-skill-3.1"),
    "EGJ-C07": ("script", "stage-1-skill-1"),
    "EGJ-C08": ("script", "stage-1-skill-1"),
    "EGJ-C09": ("teacher_activity", "stage-3-skill-3.1"),
    "EGJ-C10": ("script", "stage-1-skill-1"),
    "EGJ-C11": ("script", "stage-1-skill-1"),
    "EGJ-C12": ("reason_relate", "stage-1-skill-1.2"),
    "EGJ-C13": ("script", "stage-1-skill-1"),
    "EGJ-C14": ("teacher_activity", "stage-3-skill-3.1"),
    "EGJ-C15": ("teacher_activity", "stage-3-skill-3.1"),
    "EGJ-C16": ("teacher_activity", "stage-3-skill-3.1"),
    "EGJ-C17": ("script", "stage-1-skill-1"),
    "EGJ-C18": ("script", "stage-1-skill-1"),
}

#: Criteria the Step 1 Check pages state for one or two phases only, and the
#: phases they apply to. Everything else applies to every phase.
PHASE_ONLY = {
    "EGJ-C04": {"1"},
    "EGJ-C06": {"1"},
    "EGJ-C07": {"2"},
    "EGJ-C08": {"2", "3"},
    "EGJ-C09": {"2"},
    "EGJ-C10": {"2"},
    "EGJ-C12": {"2", "3"},
    "EGJ-C13": {"2", "3"},
    "EGJ-C14": {"2", "3"},
    "EGJ-C15": {"3"},
    "EGJ-C16": {"3"},
    "EGJ-C17": {"2"},
}

_RULE_HEADING = re.compile(r"^##\s+(?P<id>P[123]-C\d{2})\b", re.MULTILINE)
_MAP_LINE = re.compile(
    r"^#\s+((?:P[123]-C\d{2}\s+)+)\s*->\s+(?P<criterion>EGJ-C\d{2})\b", re.MULTILINE
)


@pytest.fixture
def definition(registry) -> QualityCheckDefinition:
    return registry.quality_checks[GATE]


def judgment_criteria(definition) -> list:
    """The `EGJ-` half of the merged gate: the Step 1 Check judgment rules."""
    return [c for c in definition.criteria if c.id.startswith("EGJ-")]


def critic_rule_ids() -> set[str]:
    ids: set[str] = set()
    for page in ("P1.md", "P2.md", "P3.md"):
        ids |= set(_RULE_HEADING.findall((CRITIC_RULES / page).read_text(encoding="utf-8")))
    return ids


def rule_map(definition) -> dict[str, str]:
    """The `RULE MAP` block in the gate file's header: critic rule -> criterion."""
    text = Path(definition.path).read_text(encoding="utf-8")
    mapping: dict[str, str] = {}
    for rules, criterion in _MAP_LINE.findall(text):
        for rule in rules.split():
            assert rule not in mapping, f"{rule} is mapped twice"
            mapping[rule] = criterion
    return mapping


# =========================================================================
# Every critic rule still has a home
# =========================================================================
def test_the_critic_pages_hold_the_thirty_one_rules_the_gate_was_built_from():
    ids = critic_rule_ids()
    assert len(ids) == 31
    assert {i[:2] for i in ids} == {"P1", "P2", "P3"}


def test_every_critic_rule_maps_to_a_criterion_that_exists(definition):
    """The rule map in the gate file is the migration record, so it is checked.

    A rule heading added to P1-P3.md with no map line, or a map line naming a
    criterion the gate does not define, fails here. P2-C14 stays excluded
    exactly as the critic file recorded it.
    """
    mapping = rule_map(definition)
    judgment = {c.id for c in judgment_criteria(definition)}
    assert set(mapping) == critic_rule_ids() - EXCLUDED
    assert set(mapping.values()) <= judgment
    assert set(mapping.values()) == judgment, "a criterion nobody asked for"


def test_the_gate_carries_the_criteria_the_routing_table_names(definition):
    assert [c.id for c in judgment_criteria(definition)] == sorted(ROUTING)


# =========================================================================
# The definition
# =========================================================================
def test_the_gate_judges_a_lesson_and_names_no_step(definition):
    assert definition.scope == SCOPE_LESSON
    assert definition.whole_scope
    assert not definition.judges_step_id
    assert definition.retry_cap == 0
    assert definition.on_exhausted == "human_correction"


def test_every_criterion_is_lifted_from_a_migrated_step_1_check_page(definition):
    """The judgment rules come from the Notion Step 1 Check pages, verbatim.

    The critic's own P1-P3.md files are hand-authored summaries of those
    pages. The criteria cite the verbatim migration, not the summary, so the
    quote test in test_agent2_lane.py checks each one against the words the
    reviewers actually wrote. Every criterion quotes one of the three pages.
    """
    cited = set()
    for criterion in judgment_criteria(definition):
        path = Path(criterion.source.file)
        assert path.parts[:2] == ("specs", "migrated"), criterion.id
        assert re.fullmatch(r"step1_check_p[123]\.md", path.name), criterion.id
        assert criterion.source.quote.strip(), criterion.id
        assert (REPO / path).is_file(), criterion.id
        cited.add(path.name)
    assert cited == {"step1_check_p1.md", "step1_check_p2.md", "step1_check_p3.md"}


def test_the_definition_lives_outside_the_skill_tree():
    path = Path(load_quality_check_definitions(REGISTRY_PATH)[GATE].path)
    assert "specs" not in path.parts
    assert path.parts[-3:] == ("registry", "quality_checks", f"{GATE}.yaml")


def test_the_judged_blocks_are_all_written_before_the_gate_runs(registry, definition):
    pipeline = registry.pipeline_named("lesson")
    produced = {spec.name for step in registry.steps for spec in step.output_contract}
    selected = {rule.target for entry in pipeline.steps for rule in entry.selects}
    delivered = {name for entry in pipeline.steps for name in entry.delivers}
    for name in definition.blocks:
        assert name in produced | selected | delivered, name
    # The judgment rules read prose an agent wrote. The merged gate also reads
    # the reviewer's selections and the studio's links for its `EGA-` half, so
    # the prose blocks are a subset here, not the whole list.
    assert {"learn_it_script", "scripts_page", "reason_and_relate"} <= set(definition.blocks)


@pytest.mark.parametrize("criterion_id", sorted(PHASE_ONLY))
def test_a_phase_only_criterion_says_so_and_tells_the_judge_what_to_do_elsewhere(
    definition, criterion_id
):
    """The Step 1 Check pages are per phase; a Phase 1 lesson has no immersive
    moments to judge. A criterion one page states names its phases and tells
    the judge to PASS, with the reason quoted, for the others."""
    rule = definition.criterion(criterion_id).rule
    for phase in sorted(PHASE_ONLY[criterion_id]):
        assert f"Phase {phase}" in rule, criterion_id
    assert "output PASS with the reason" in rule, criterion_id


@pytest.mark.parametrize("criterion_id", sorted(set(ROUTING) - set(PHASE_ONLY)))
def test_an_all_phase_criterion_says_it_applies_everywhere(definition, criterion_id):
    assert definition.criterion(criterion_id).rule.startswith("All phases"), criterion_id


# =========================================================================
# The judge is told the phase
# =========================================================================
def test_the_judge_is_told_which_phase_the_lesson_is(definition, job):
    """The blocks carry no phase and the rules are written per phase, so the
    prompt has to say it -- before the criteria, where it cannot be missed."""
    text = checker_instructions(definition, job, attempt=1)
    lines = text.splitlines()
    assert lines[1] == f"The lesson is Phase {job.lesson.phase}."
    assert lines.index("Criteria:") > 1
    assert "Do not rewrite the blocks." in text, "the judge judges; it never repairs"


# =========================================================================
# Routing: a criterion names a category, the registry names the step
# =========================================================================
@pytest.mark.parametrize(
    ("criterion_id", "owner", "step_id"),
    [(c, owner, step) for c, (owner, step) in sorted(ROUTING.items())],
)
def test_each_criterion_routes_to_the_agent_that_owes_the_fix(
    registry, definition, criterion_id, owner, step_id
):
    criterion = definition.criterion(criterion_id)
    assert criterion is not None
    assert criterion.owner == owner
    assert registry.defect_owners[owner] == step_id
    assert step_id in registry.pipeline_named("lesson").stages_before(GATE)


def test_the_judgment_rules_address_the_three_agents_that_write_judged_prose(definition):
    """The Step 1 Check pages judge the recorded script, the live teacher
    modules and the Reason & Relate media -- Agent 1 (both skills) and Agent
    3.1. Agents 2, 4 and 5 assemble, select and record; Eval Gates 1 and 2 and
    the gate's own `EGA-` criteria cover them."""
    assert {c.owner for c in judgment_criteria(definition)} == {
        "script",
        "teacher_activity",
        "reason_relate",
    }


# =========================================================================
# What a verdict does to the run
# =========================================================================
def test_the_gate_sits_between_the_last_sign_off_and_delivery(registry):
    """One gate, not two. ADR 0008 merged them: run in series the first FAIL
    halted the run, so the second gate never judged and the reviewer met its
    findings only on the next pass."""
    pipeline = registry.pipeline_named("lesson")
    assert pipeline.index_of(GATE) == pipeline.index_of(FINAL_COURSE_REVIEW) + 1
    assert pipeline.index_of("emit") == pipeline.index_of(GATE) + 1
    assert pipeline.entry(GATE).is_quality_check
    gates = [e.step_id for e in pipeline.steps if e.is_quality_check]
    assert gates.count(GATE) == 1
    assert "quality_check_judgment" not in gates


def test_a_passing_gate_lets_the_lesson_emit(job, tmp_path, ledger_path):
    emitter = FakeEmitter()
    judge = ScriptedJudge(gate=GATE)
    result = build(job, tmp_path, ledger_path, emitter=emitter, quality_checker=judge).start(job)

    assert result.status == STATUS_COMPLETE, result.message
    assert len(emitter.requests) == 1
    order = [a["quality_check"] for a in result.quality_checks]
    assert order[-1] == GATE
    assert len(judge.calls_for(GATE)) == 1, "judged once, over the finished lesson"
    assert judge.calls_for(GATE)[0]["blocks"] == sorted(
        load_quality_check_definitions(REGISTRY_PATH)[GATE].blocks
    )


@pytest.mark.parametrize("criterion_id", sorted(ROUTING))
def test_a_failing_criterion_stops_delivery_and_names_its_owner(
    job, tmp_path, ledger_path, criterion_id
):
    """The critic used to repair this with a model call. Now nothing does:
    the run halts at the gate, nothing emits, and the finding carries the
    address of the agent that owes the fix."""
    owner, step_id = ROUTING[criterion_id]
    emitter = FakeEmitter()
    judge = ScriptedJudge(criterion_id, gate=GATE)
    result = build(job, tmp_path, ledger_path, emitter=emitter, quality_checker=judge).start(job)

    assert result.status == STATUS_HALTED
    assert result.halted_at == GATE
    assert emitter.requests == []

    store = RunStore.open(Path(result.run_dir).parent, result.run_id)
    attempts = store.record.quality_checks[GATE]["attempts"]
    failures = [dict(f) for f in attempts[-1]["findings"] if not f["passed"]]
    assert [f["criterion_id"] for f in failures] == [criterion_id]
    assert failures[0]["owner"] == owner
    assert failures[0]["owner_step_id"] == step_id
    assert store.record.quality_checks[GATE].get("awaiting_human") is True


def test_a_failure_never_sends_the_approved_lesson_back_to_a_model(job, tmp_path, ledger_path):
    """This is the whole point of the move. A judgment failure used to cost
    one Gemini repair and one Fable repair on a block two reviewers had not
    seen. Now the stage counts do not move."""
    judge = ScriptedJudge("EGJ-C05", gate=GATE)
    engine = build(job, tmp_path, ledger_path, quality_checker=judge)
    result = engine.start(job)
    assert result.status == STATUS_HALTED

    store = RunStore.open(Path(result.run_dir).parent, result.run_id)
    for step_id in {step for _, step in ROUTING.values()}:
        assert len(store.read_trajectories(step_id)) == 1, step_id
    assert len(judge.calls_for(GATE)) == 1
