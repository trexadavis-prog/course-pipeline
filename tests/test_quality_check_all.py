"""Eval Gate ALL: the judge over the finished lesson, and what it may not do.

Whole-pipeline eval gate sitting at the end of the lesson lane::

    stage-5-skill-5 -> [FINAL REVIEW] -> [PM SIGN OFF] -> <EVAL GATE ALL> -> emit

Every other eval gate judges one agent's output on its way to the next agent,
so a FAIL re-runs that agent. This one judges the finished lesson after two
people have signed it off, which changes the whole shape of the thing:

* it names **no** judged step, so a failure has to carry its own address --
  the criterion's `owner` category, resolved through `defect_owners`;
* its `retry_cap` is 0 and it never re-runs a stage, because a retry here
  would send a person's approved work back to a model behind their back;
* a FAIL stops delivery. The lesson does not emit, and a person decides.

Four things are pinned here, each in its own section: the definition, the
routing from a criterion to the agent that owes the fix, what a failure does
to the run, and the escalation-load numbers the run manifest carries. Nothing
in this file calls a model -- the judge is scripted and the agent is FakeGenerator.

Every test here runs the whole lesson lane, because what is being pinned is
what the gate does to a run. The rules behind those outcomes -- why a
whole-scope gate never retries, which owners an escalation names -- are asked
without a run in `tests/test_quality_check_policy.py`.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from conftest import REGISTRY_PATH
from fakes import FakeEmitter
from review_helpers import Reviewer

from lesson_engine.approvals import APPROVE, ApprovalDecision
from lesson_engine.config import load_config
from lesson_engine.engine import Engine
from lesson_engine.errors import RegistryError
from lesson_engine.gate_load import GATE_LOAD_VERSION, escalation_load, gate_load
from lesson_engine.gates.quality_check import QualityFinding, QualityVerdict
from lesson_engine.generators import FakeGenerator
from lesson_engine.quality_checks import (
    SCOPE_LESSON,
    QualityCheckDefinition,
    load_quality_check_definitions,
)
from lesson_engine.registry import StepRegistry
from lesson_engine.review.packet import build_packet
from lesson_engine.review.page import render
from lesson_engine.runstore import STATUS_COMPLETE, STATUS_HALTED, RunStore

GATE = "quality_check_all"
UNIT_GATE = "quality_check_unit"
FINAL_REVIEW = "final_course_review"

#: Which agent owes the fix when each criterion fails. Written out rather than
#: read off the yaml on purpose: this table IS the routing rule, so a criterion
#: quietly re-pointed at another agent has to change a test to land.
ROUTING = {
    "EGA-C1": ("script", "stage-1-skill-1"),
    "EGA-C2": ("assessment", "stage-4-skill-4"),
    "EGA-C3": ("teacher_activity", "stage-3-skill-3.1"),
    "EGA-C4": ("reason_relate", "stage-1-skill-1.2"),
    "EGA-C5": ("prep_lms", "stage-5-skill-5"),
    "EGA-C6": ("prep_lms", "stage-5-skill-5"),
    "EGA-C7": ("prep_lms", "stage-5-skill-5"),
}

HUMAN_NODES = (
    "gospel_principle_selection",
    "lesson_plan_review",
    "apply_it_selection",
    "apply_it_cleanup_review",
    "assessment_selection",
    "final_lesson_approval",
    "script_review",
    "technical_script_edit",
    "video_handoff",
    FINAL_REVIEW,
)


# =========================================================================
# Helpers
# =========================================================================
@pytest.fixture
def definition(registry) -> QualityCheckDefinition:
    return registry.quality_checks[GATE]


class ScriptedJudge:
    """Fails the named criteria of ONE gate and passes everything else.

    The lesson lane runs Eval Gate 1 and Eval Gate 2 as well. A verdict
    written for this gate's criteria would mean nothing at either of them, so
    every other gate is simply passed.
    """

    name = "scripted"

    def __init__(self, *failing: str, gate: str = GATE):
        self.gate = gate
        self.failing = set(failing)
        self.calls: list[dict] = []

    def judge(self, definition, blocks, job, *, attempt):
        self.calls.append({"gate": definition.id, "attempt": attempt, "blocks": sorted(blocks)})
        failing = self.failing if definition.id == self.gate else set()
        return QualityVerdict(
            quality_check=definition.id,
            findings=[
                QualityFinding(
                    criterion_id=c.id,
                    title=c.title,
                    passed=c.id not in failing,
                    reason="" if c.id not in failing else f"{c.title}: the chain does not hold",
                    evidence="quoted from the lesson",
                )
                for c in definition.criteria
            ],
            judge={"kind": "scripted"},
        )

    def calls_for(self, gate: str) -> list[dict]:
        return [call for call in self.calls if call["gate"] == gate]


def lane_reviewer(**overrides) -> Reviewer:
    """Approve every human node of the lesson lane, overriding what a test cares about.

    The gate's own node is deliberately absent from the queue: a run that
    reaches it halts there, which is what "delivery stops" looks like from
    outside.
    """
    queues: dict[str, list[ApprovalDecision]] = {
        name: [ApprovalDecision(decision=APPROVE, actor="kmiller")] for name in HUMAN_NODES
    }
    queues.update(overrides)
    return Reviewer(queues)


def build(job, tmp_path, ledger_path, **kwargs) -> Engine:
    config = load_config(
        {
            "runs_root": str(tmp_path / "runs"),
            "ledger_path": str(ledger_path),
            **kwargs.pop("config", {}),
        }
    )
    kwargs.setdefault("agent", FakeGenerator())
    kwargs.setdefault("approvals", lane_reviewer())
    return Engine.build(
        job,
        config=config,
        registry_path=REGISTRY_PATH,
        ledger_path=ledger_path,
        runs_root=tmp_path / "runs",
        **kwargs,
    )


def gate_record(result) -> dict:
    store = RunStore.open(Path(result.run_dir).parent, result.run_id)
    return dict(store.record.quality_checks[GATE])


def last_findings(result) -> list[dict]:
    attempts = gate_record(result)["attempts"]
    return [dict(f) for f in attempts[-1]["findings"]]


# =========================================================================
# The definition
# =========================================================================
def test_the_gate_judges_a_lesson_and_names_no_step(definition):
    """Scope, not a step id -- and the loader's two consequences of that."""
    assert definition.label == "QUALITY CHECK ALL"
    assert definition.scope == SCOPE_LESSON
    assert definition.whole_scope is True
    assert definition.judges_step_id == ""
    # A gate after the sign-offs has nothing it may retry.
    assert definition.retry_cap == 0
    assert definition.on_exhausted == "human_correction"
    # Both halves of the merged gate (ADR 0008): the chain-between-agents
    # criteria this file covers, then the Step 1 Check judgment rules covered
    # by tests/test_quality_check_judgment.py.
    assert list(definition.criterion_ids) == [f"EGA-C{n}" for n in range(1, 8)] + [
        f"EGJ-C{n:02d}" for n in range(1, 19)
    ]
    assert len(definition.sha256) == 64


def test_every_criterion_is_sourced_to_a_skill_entry_point(definition):
    """No criterion holds an agent to a rule its own skill page does not state.

    The wording of each quote is checked against the page it cites by the
    parametrised test in ``test_agent2_lane.py``, which sweeps every gate.
    What is checked here is that the citation exists at all, and points into
    the skill tree rather than anywhere else. The `EGJ-` half of the merged
    gate cites the migrated Step 1 Check pages instead, which
    ``test_quality_check_judgment.py`` checks.
    """
    for criterion in definition.criteria:
        if criterion.id.startswith("EGJ-"):
            continue
        assert criterion.rule.strip(), criterion.id
        assert criterion.source.file.startswith("specs/skills/"), criterion.id
        assert criterion.source.file.endswith("/SKILL.md"), criterion.id
        assert criterion.source.section.strip(), criterion.id
        assert criterion.source.quote.strip(), criterion.id


def test_the_definition_lives_outside_the_skill_tree():
    """Eval gate rules live under registry/, separate from specs/skills/."""
    path = Path(load_quality_check_definitions(REGISTRY_PATH)[GATE].path)
    assert "specs" not in path.parts
    assert path.parts[-3:] == ("registry", "quality_checks", f"{GATE}.yaml")


def test_the_judged_blocks_are_all_written_before_the_gate_runs(registry, definition):
    """Every block by name, and every name produced by something upstream.

    Six come from an agent's durable output, two from a reviewer's selection
    and one from the studio's hand-back. A gate naming a block nothing writes
    would judge an empty string and pass, which is why the registry refuses
    one -- this test says which door each of today's nine blocks comes in by.
    """
    pipeline = registry.pipeline_named("lesson")
    produced = {spec.name for step in registry.steps for spec in step.output_contract}
    selected = {rule.target for entry in pipeline.steps for rule in entry.selects}
    delivered = {name for entry in pipeline.steps for name in entry.delivers}
    for name in definition.blocks:
        assert name in produced | selected | delivered, name
    assert set(definition.blocks) & selected == {"gospel_bridge_selected", "lesson_quiz_selected"}
    assert set(definition.blocks) & delivered == {"video_links"}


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
    """The judge answers criteria; the registry turns a criterion into an address.

    Nothing between them is a judgement call: the criterion carries a defect
    category, `defect_owners` maps that category to one step, and the step
    runs in the lesson pipeline. A judge can therefore never invent an address
    for its own finding.
    """
    criterion = definition.criterion(criterion_id)
    assert criterion is not None
    assert criterion.owner == owner
    assert registry.defect_owners[owner] == step_id
    assert step_id in registry.pipeline_named("lesson").stages_before(GATE)


def test_the_gate_addresses_five_of_the_six_agents(registry, definition):
    """Agent 0 is the exception, and for a reason worth stating.

    Agent 0 writes the course map, which is approved and judged on the course
    lane before any lesson runs. A lesson-scope gate cannot send a finding
    there without re-opening a course every finished lesson depends on -- so
    a defect in the map is an Eval Gate 0 matter, not this gate's.
    """
    addressed = {registry.defect_owners[c.owner] for c in definition.criteria}
    assert "stage-0-skill-0" not in addressed
    assert addressed == {
        "stage-1-skill-1",
        "stage-1-skill-1.2",
        "stage-3-skill-3.1",
        "stage-4-skill-4",
        "stage-5-skill-5",
    }


# =========================================================================
# The run: a pass delivers, a failure does not
# =========================================================================
def test_a_passing_gate_lets_the_lesson_emit(job, tmp_path, ledger_path):
    emitter = FakeEmitter()
    judge = ScriptedJudge()
    result = build(job, tmp_path, ledger_path, emitter=emitter, quality_checker=judge).start(job)

    assert result.status == STATUS_COMPLETE, result.message
    assert len(emitter.requests) == 1
    record = gate_record(result)
    assert record["attempts"][-1]["passed"] is True
    assert record["attempts"][-1]["judges"] == SCOPE_LESSON
    assert record["attempts"][-1]["definition"]["scope"] == SCOPE_LESSON
    assert not record.get("awaiting_human")


def test_the_gate_reads_across_every_agent_that_built_the_lesson(job, tmp_path, ledger_path):
    """One judge call, holding all nine blocks at once.

    A gate handed one agent's output at a time could not decide a single one
    of its criteria: every one of them is a claim about how two agents' work
    fits together.
    """
    judge = ScriptedJudge()
    build(job, tmp_path, ledger_path, quality_checker=judge).start(job)

    calls = judge.calls_for(GATE)
    assert len(calls) == 1
    assert calls[0]["blocks"] == sorted(load_quality_check_definitions(REGISTRY_PATH)[GATE].blocks)


@pytest.mark.parametrize("criterion_id", sorted(ROUTING))
def test_a_failing_criterion_stops_delivery_and_names_its_owner(
    job, tmp_path, ledger_path, criterion_id
):
    """One fixture per cross-agent criterion. Each one stops the same way.

    The run halts at the gate rather than failing: the lesson is finished and
    approved, and what is missing is a person's decision about a defect, not a
    thing the engine can settle. Delivery is what stops -- nothing reaches the
    emitter.
    """
    owner, step_id = ROUTING[criterion_id]
    emitter = FakeEmitter()
    result = build(
        job, tmp_path, ledger_path, emitter=emitter, quality_checker=ScriptedJudge(criterion_id)
    ).start(job)

    assert result.status == STATUS_HALTED
    assert result.halted_at == GATE
    assert emitter.requests == []

    failures = [f for f in last_findings(result) if not f["passed"]]
    assert [f["criterion_id"] for f in failures] == [criterion_id]
    assert failures[0]["owner"] == owner
    assert failures[0]["owner_step_id"] == step_id


@pytest.mark.parametrize("criterion_id", sorted(ROUTING))
def test_the_reviewers_file_says_which_agent_each_failure_belongs_to(
    job, tmp_path, ledger_path, criterion_id
):
    """The node a person sits at carries the address, per finding.

    Without it the reviewer is handed a list of defects in a finished lesson
    and no way to tell which agent has to change.
    """
    owner, step_id = ROUTING[criterion_id]
    result = build(job, tmp_path, ledger_path, quality_checker=ScriptedJudge(criterion_id)).start(job)

    payload = json.loads(
        (Path(result.run_dir) / "checkpoints" / f"{GATE}.json").read_text(encoding="utf-8")
    )["payload"]
    assert payload["quality_check"]["judges"] == SCOPE_LESSON
    assert payload["quality_check"]["routing"] == [
        {"criterion_id": criterion_id, "owner": owner, "owner_step_id": step_id}
    ]


def test_a_failure_never_sends_an_approved_lesson_back_to_a_model(job, tmp_path, ledger_path):
    """No retry, and no second run of the agent the finding names.

    This is the constraint that separates this gate from every other one: it
    is not a second critic loop. Agent 5 ran once, the judge answered once,
    and the next thing to happen is a person.
    """
    judge = ScriptedJudge("EGA-C5")
    result = build(job, tmp_path, ledger_path, quality_checker=judge).start(job)

    assert result.status == STATUS_HALTED
    assert len(judge.calls_for(GATE)) == 1
    stage = RunStore.open(Path(result.run_dir).parent, result.run_id).record.stages[
        "stage-5-skill-5"
    ]
    # The stage passed and was never sent back: a whole-scope gate has no
    # send-back to give, so nothing it found reached the agent as feedback.
    assert stage.status == "passed"
    assert stage.send_backs == 0
    assert stage.quality_feedback == []
    assert gate_record(result)["awaiting_human"] is True


def test_a_resumed_halt_is_not_re_judged_behind_the_reviewers_back(job, tmp_path, ledger_path):
    """Waiting on a person means waiting, not re-asking the judge."""
    judge = ScriptedJudge("EGA-C1")
    engine = build(job, tmp_path, ledger_path, quality_checker=judge)
    result = engine.start(job)
    assert result.status == STATUS_HALTED

    resumed = engine.resume(result.run_id)
    assert resumed.status == STATUS_HALTED
    assert resumed.halted_at == GATE
    assert len(judge.calls_for(GATE)) == 1


def test_the_person_who_settles_it_carries_the_lesson_to_delivery(job, tmp_path, ledger_path):
    """The decision the gate waits for is a person's, and it is enough.

    The reviewer fixes the block the finding named and approves. Nothing is
    re-judged, nothing is re-run, and the lesson emits -- which is the whole
    difference between a gate that stops delivery and a gate that owns it.
    """
    emitter = FakeEmitter()
    decision = ApprovalDecision(
        decision=APPROVE,
        actor="kmiller",
        role="ID",
        notes="restored the selected bridge",
        edits={"reason_and_relate": "The bridge the ID picked, verbatim.\n"},
    )
    judge = ScriptedJudge("EGA-C4")
    result = build(
        job,
        tmp_path,
        ledger_path,
        emitter=emitter,
        quality_checker=judge,
        approvals=lane_reviewer(**{GATE: [decision]}),
    ).start(job)

    assert result.status == STATUS_COMPLETE, result.message
    assert len(emitter.requests) == 1
    assert len(judge.calls_for(GATE)) == 1


def test_the_trajectory_stamps_no_skill_version_for_a_gate_that_judges_no_skill(
    job, tmp_path, ledger_path
):
    """A whole-scope verdict is not about one agent's skill text.

    Stamping a skill version on it would say the gate judged that skill, which
    is the one thing this gate does not do.
    """
    result = build(job, tmp_path, ledger_path, quality_checker=ScriptedJudge()).start(job)
    store = RunStore.open(Path(result.run_dir).parent, result.run_id)

    verdicts = [t for t in store.read_trajectories(GATE) if t.kind == "quality_check"]
    assert len(verdicts) == 1
    assert verdicts[0].skill_dir is None
    assert verdicts[0].skill_version is None
    assert verdicts[0].notes["scope"] == SCOPE_LESSON
    assert verdicts[0].notes["retry_cap"] == 0


# =========================================================================
# Escalation load -- the metric CLAUDE.md names
# =========================================================================
def test_the_run_manifest_carries_the_load_per_gate_and_per_agent(job, tmp_path, ledger_path):
    """ "Escalation load is the metric that tells you whether the gate suite is working."

    A failing whole-scope gate charges its escalation to the agent its finding
    named -- not to a judged step, because it has none, and not to nobody,
    which is what a cross-agent failure would otherwise cost.
    """
    result = build(job, tmp_path, ledger_path, quality_checker=ScriptedJudge("EGA-C2")).start(job)
    store = RunStore.open(Path(result.run_dir).parent, result.run_id)
    load = store.record.gate_load

    assert load["version"] == GATE_LOAD_VERSION
    assert set(load["per_gate"]) == {"quality_check_1", "quality_check_2", GATE}
    row = load["per_gate"][GATE]
    assert row["scope"] == SCOPE_LESSON
    assert row["judge_calls"] == 1
    assert row["failed_verdicts"] == 1
    assert row["retries"] == 0
    assert row["escalated"] is True
    assert row["failed_criteria"] == {"EGA-C2": 1}

    charged = load["per_stage"]["stage-4-skill-4"]
    assert charged["findings"] == 1
    assert charged["escalations"] == 1
    assert GATE in charged["gates"]
    assert load["totals"] == {
        "judge_calls": 3,
        "failed_verdicts": 1,
        "retries": 0,
        "escalations": 1,
    }


def test_the_load_is_written_even_when_every_gate_passed(job, tmp_path, ledger_path):
    """A suite that never escalates is either perfect or asleep.

    Both readings need the zero written down; a manifest that carried the
    number only on a bad run could not tell them apart.
    """
    result = build(job, tmp_path, ledger_path, quality_checker=ScriptedJudge()).start(job)
    store = RunStore.open(Path(result.run_dir).parent, result.run_id)

    assert result.status == STATUS_COMPLETE, result.message
    assert store.record.gate_load["totals"]["escalations"] == 0
    assert store.record.gate_load["per_stage"] == {
        "stage-2-skill-2": {
            "step_id": "stage-2-skill-2",
            "findings": 0,
            "retries": 0,
            "escalations": 0,
            "gates": ["quality_check_1"],
        },
        "stage-4-skill-4": {
            "step_id": "stage-4-skill-4",
            "findings": 0,
            "retries": 0,
            "escalations": 0,
            "gates": ["quality_check_2"],
        },
    }
    assert (
        json.loads((Path(result.run_dir) / "run.json").read_text(encoding="utf-8"))["gate_load"]
        == store.record.gate_load
    )


def test_a_step_gate_charges_the_step_it_judged():
    """Pure function, no run: a gate between two agents bills that agent."""
    load = escalation_load(
        {
            "quality_check_1": {
                "attempts": [
                    {
                        "passed": False,
                        "judges": "stage-2-skill-2",
                        "definition": {"scope": "step"},
                        "findings": [{"criterion_id": "EG1-C2", "passed": False}],
                    },
                    {
                        "passed": True,
                        "judges": "stage-2-skill-2",
                        "definition": {"scope": "step"},
                        "findings": [{"criterion_id": "EG1-C2", "passed": True}],
                    },
                ]
            }
        }
    )
    assert load["per_gate"]["quality_check_1"]["retries"] == 1
    assert load["per_gate"]["quality_check_1"]["escalated"] is False
    assert load["per_stage"]["stage-2-skill-2"]["findings"] == 1
    assert load["per_stage"]["stage-2-skill-2"]["retries"] == 1


def test_a_whole_scope_gate_charges_each_owner_once_for_the_escalation():
    """Two agents named by two failing criteria; one escalation each.

    The gate escalated once, but two agents each have something to change, so
    each carries the escalation. A gate whose load landed on only one of them
    would under-report the other's skill.
    """
    load = escalation_load(
        {
            GATE: {
                "awaiting_human": True,
                "why_human": "stopped",
                "attempts": [
                    {
                        "passed": False,
                        "judges": "lesson",
                        "definition": {"scope": "lesson"},
                        "findings": [
                            {
                                "criterion_id": "EGA-C1",
                                "passed": False,
                                "owner_step_id": "stage-1-skill-1",
                            },
                            {
                                "criterion_id": "EGA-C5",
                                "passed": False,
                                "owner_step_id": "stage-5-skill-5",
                            },
                            {"criterion_id": "EGA-C4", "passed": True},
                        ],
                    }
                ],
            }
        }
    )
    assert load["per_gate"][GATE]["retries"] == 0
    assert sorted(load["per_stage"]) == ["stage-1-skill-1", "stage-5-skill-5"]
    for row in load["per_stage"].values():
        assert row["findings"] == 1
        assert row["escalations"] == 1
        assert row["retries"] == 0


def test_a_gate_nobody_ran_reports_nothing_rather_than_a_zero_row():
    assert gate_load(GATE, {})["judge_calls"] == 0
    assert escalation_load({})["per_gate"] == {}
    assert escalation_load({})["totals"]["escalations"] == 0


# =========================================================================
# What the registry refuses
# =========================================================================
def _copy_registry(tmp_path: Path) -> Path:
    import shutil

    target = tmp_path / "registry"
    shutil.copytree(REGISTRY_PATH, target)
    return target


def _edit_gate(root: Path, gate_id: str, mutate) -> None:
    path = root / "quality_checks" / f"{gate_id}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    mutate(data)
    path.write_text(yaml.safe_dump(data), encoding="utf-8")


def _edit_pipeline(root: Path, mutate) -> None:
    path = root / "pipeline.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    mutate(data)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def test_a_whole_scope_gate_may_not_name_the_step_it_judges(tmp_path):
    root = _copy_registry(tmp_path)
    _edit_gate(root, GATE, lambda d: d["judges"].update(step_id="stage-5-skill-5"))
    with pytest.raises(RegistryError, match="would say a failure is always that step"):
        StepRegistry.load(root)


def test_a_whole_scope_gate_may_not_retry(tmp_path):
    root = _copy_registry(tmp_path)
    _edit_gate(root, GATE, lambda d: d.update(retry_cap=1))
    with pytest.raises(RegistryError, match="behind their back"):
        StepRegistry.load(root)


def test_a_whole_scope_criterion_without_an_owner_is_refused(tmp_path):
    root = _copy_registry(tmp_path)
    _edit_gate(root, GATE, lambda d: d["criteria"][0].pop("owner"))
    with pytest.raises(RegistryError, match="reaches no reviewer and teaches no skill"):
        StepRegistry.load(root)


def test_an_owner_no_defect_owners_entry_resolves_is_refused(tmp_path):
    root = _copy_registry(tmp_path)
    _edit_gate(root, GATE, lambda d: d["criteria"][0].update(owner="continuity"))
    with pytest.raises(RegistryError, match="continuity"):
        StepRegistry.load(root)


def test_a_gate_over_the_finished_lesson_may_not_run_before_the_last_agent(tmp_path):
    root = _copy_registry(tmp_path)

    def move_gate_before_agent_5(data):
        seq = data["pipelines"]["lesson"]["sequence"]
        gate = next(e for e in seq if e.get("step_id") == GATE)
        seq.remove(gate)
        seq.insert(next(i for i, e in enumerate(seq) if e.get("skill_id") == "5"), gate)

    _edit_pipeline(root, move_gate_before_agent_5)
    with pytest.raises(RegistryError, match="cannot run before the work is finished"):
        StepRegistry.load(root)


def test_a_gate_naming_a_block_nothing_writes_is_refused(tmp_path):
    root = _copy_registry(tmp_path)
    _edit_gate(root, GATE, lambda d: d["judges"]["blocks"].append("unit_alignment_doc"))
    with pytest.raises(RegistryError, match="unit_alignment_doc"):
        StepRegistry.load(root)


def test_a_unit_gate_may_not_be_a_step_inside_one_lesson(tmp_path):
    """A lesson run holds one lesson, so nothing in it can compare lessons."""
    root = _copy_registry(tmp_path)

    def add_unit_gate(data):
        seq = data["pipelines"]["lesson"]["sequence"]
        seq.insert(
            next(i for i, e in enumerate(seq) if e.get("step_id") == "emit"),
            {"kind": "quality_check", "step_id": UNIT_GATE, "label": "EVAL GATE UNIT"},
        )

    _edit_pipeline(root, add_unit_gate)
    with pytest.raises(RegistryError, match="cannot be a step inside one of them"):
        StepRegistry.load(root)


def test_a_gate_nothing_runs_is_refused_unless_it_is_the_unit_gate(tmp_path):
    """The unit gate is the one kind allowed to sit in the folder unreferenced.

    Every other gate is a step in a pipeline, so one that nothing names is a
    gate nobody applies -- a rule written down and never enforced, which is
    worse than no rule at all.
    """
    root = _copy_registry(tmp_path)

    def drop_the_gate(data):
        seq = data["pipelines"]["lesson"]["sequence"]
        seq.remove(next(e for e in seq if e.get("step_id") == GATE))

    _edit_pipeline(root, drop_the_gate)
    with pytest.raises(RegistryError, match="no pipeline"):
        StepRegistry.load(root)


def test_the_unit_gate_sits_unreferenced_and_the_registry_is_still_valid(registry):
    assert UNIT_GATE in registry.quality_checks
    for pipeline in registry.pipelines.values():
        assert UNIT_GATE not in [entry.step_id for entry in pipeline.steps]


# =========================================================================
# The review interface -- #43's surface, at this gate
# =========================================================================
def packet_at_the_gate(job, tmp_path, ledger_path, *failing: str):
    result = build(job, tmp_path, ledger_path, quality_checker=ScriptedJudge(*failing)).start(job)
    assert result.status == STATUS_HALTED
    store = RunStore.open(Path(result.run_dir).parent, result.run_id)
    return build_packet(store, StepRegistry.load(REGISTRY_PATH), GATE)


def test_the_reviewer_is_shown_the_verdict_and_the_rule_behind_it(job, tmp_path, ledger_path):
    """Every finding carries its criterion's rule and the page that states it.

    A reviewer asked to settle a defect in a finished lesson needs to see what
    the gate was applying, not only that it failed. The quote travels with the
    finding so nobody has to go and find the skill page to read it.
    """
    packet = packet_at_the_gate(job, tmp_path, ledger_path, "EGA-C3")

    assert packet.gate is not None
    assert packet.gate.quality_check == GATE
    assert packet.gate.label == "QUALITY CHECK ALL"
    assert packet.gate.passed is False
    assert packet.gate.awaiting_human is True
    assert len(packet.gate.findings) == 25

    failed = packet.gate.failures[0]
    assert failed.criterion_id == "EGA-C3"
    assert failed.owner == "teacher_activity"
    assert failed.owner_step_id == "stage-3-skill-3.1"
    assert failed.rule.strip()
    assert failed.source_file.startswith("specs/skills/")
    assert failed.source_quote.strip()


def test_the_packet_says_this_verdict_is_about_the_lesson_not_one_step(job, tmp_path, ledger_path):
    """No judged step, so the surface must not imply there is one.

    Every other gate report names the stage it judged, and the page shows it.
    Showing a step id here would tell a reviewer the defect is that agent's
    before anyone has read the finding.
    """
    packet = packet_at_the_gate(job, tmp_path, ledger_path, "EGA-C1")

    assert packet.gate is not None
    assert packet.gate.scope == SCOPE_LESSON
    assert packet.gate.whole_scope is True
    assert packet.gate.judged_step_id == ""
    assert packet.reviewed_step_id is None
    assert packet.skill_dir is None
    assert packet.gate.owners == ("stage-1-skill-1",)


def test_the_verdict_stands_next_to_the_approvals_it_comes_after(job, tmp_path, ledger_path):
    """ "Its verdict is shown next to the final review."

    The gate runs after two people have already signed the lesson off, and
    both of those decisions are shown with it. A reviewer looking at a failing
    whole-lesson gate is being asked to disagree with colleagues, and the
    surface should say so rather than present the finding in a vacuum.
    """
    packet = packet_at_the_gate(job, tmp_path, ledger_path, "EGA-C7")

    assert [s.node for s in packet.sign_offs] == list(HUMAN_NODES)
    assert packet.sign_offs[-1].label == "FINAL COURSE REVIEW"
    for entry in packet.sign_offs:
        assert entry.status == "approved"
        assert entry.reviewer


def test_a_step_gate_shows_no_sign_offs_because_nobody_has_signed_yet(job, tmp_path, ledger_path):
    """The contrast, so the sign-off table is not just always-on furniture."""
    result = build(job, tmp_path, ledger_path, quality_checker=ScriptedJudge()).start(job)
    store = RunStore.open(Path(result.run_dir).parent, result.run_id)
    packet = build_packet(store, StepRegistry.load(REGISTRY_PATH), "apply_it_selection")

    assert packet.sign_offs == ()
    assert packet.gate is None or packet.gate.whole_scope is False


def test_everyone_who_signed_the_lesson_off_can_sit_at_the_gate(job, tmp_path, ledger_path):
    """The final course reviewer sits at the whole-lesson gate."""
    packet = packet_at_the_gate(job, tmp_path, ledger_path, "EGA-C2")
    assert sorted({seat.role for seat in packet.seats}) == ["ID"]


def test_the_rendered_page_carries_the_address_and_the_prose_that_explains_it(
    job, tmp_path, ledger_path
):
    """What the person actually reads."""
    packet = packet_at_the_gate(job, tmp_path, ledger_path, "EGA-C6")
    html = render(packet)

    assert "QUALITY CHECK ALL" in html
    assert "EGA-C6" in html
    assert "stage-5-skill-5" in html
    assert "does not go out" in html
    assert "FINAL COURSE REVIEW" in html
