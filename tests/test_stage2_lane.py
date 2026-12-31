"""Agent 2, Eval Gate 1, the filming hand-off and the PM sign-off.

Build-order row 4 of the Visual Spec: *"Agent 2 + Eval Gate 1 + Film / PM
sign-off -- the priority eval. Nothing reaches filming ungated."*

Agent 2 packages the approved script and the approved Reason & Relate teacher
script into two production pages and a handoff manifest. That package is the
first artifact that costs real money, because a film crew shoots from it, so
it is judged before a person ever sees it:

    stage-2-skill-2 -> <Eval Gate 1> -> filming (external) -> [PM FILM AND SIGN-OFF]

Decided 18 Sep 2026 (#50 item c): no ID peer review sits between the gate and
the PM's joint film/sign-off node.

Three things are being pinned here and it is worth saying which is which.

* The **definition file** -- that it loads, and that every criterion's quote
  really appears in the skill page it cites. The loader does not check that,
  so this file does.
* The **package fixtures** -- for each criterion, a package that satisfies it
  and a package that violates it. ``FakeGenerator`` is not a judge and no test
  here calls a model, so a fixture pins what the judge is *handed*, never
  what a model would say about it.
* The **ladder** -- what the engine does with a verdict: the retry, the
  hand-off, the stop for a person, the correction pair, and where a script
  defect goes. Those are driven by a scripted verdict, because they are
  engine behaviour and not judgement.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest
from conftest import REGISTRY_PATH
from review_helpers import Reviewer

from lesson_engine.approvals import APPROVE, SEND_BACK, ApprovalDecision
from lesson_engine.config import load_config
from lesson_engine.engine import Engine
from lesson_engine.gates.quality_check import QualityFinding, QualityVerdict
from lesson_engine.generators import FakeGenerator
from lesson_engine.intake import (
    VIDEO_LINKS_BLOCK,
    DeliveredWork,
    NoIntakeProvider,
    ScriptedIntakeProvider,
)
from lesson_engine.quality_checks import QualityCheckDefinition, load_quality_check_definitions
from lesson_engine.registry import RegistryError, StepRegistry
from lesson_engine.runstore import (
    STATUS_COMPLETE,
    STATUS_FAILED,
    STATUS_HALTED,
    RunStore,
)
from lesson_engine.sentinels import SentinelBlock, render_sentinel_blocks
from lesson_engine.trajectory import KIND_EXTERNAL

REPO_ROOT = Path(__file__).resolve().parents[1]

AGENT_1 = "stage-1-skill-1"
AGENT_2 = "stage-2-skill-2"
GATE = "quality_check_1"
SCRIPT_REVIEW = "script_review"
FILMING = "video_production"
PM = "video_handoff"
JUDGED_BLOCKS = ("production_handoff_manifest", "props_page", "scripts_page")


# =========================================================================
# The definition file
# =========================================================================
@pytest.fixture
def definition(registry) -> QualityCheckDefinition:
    return registry.quality_checks[GATE]


def test_quality_check_1_is_defined_with_sourced_criteria(definition):
    assert definition.label == "QUALITY CHECK 1"
    assert definition.judges_step_id == AGENT_2
    assert sorted(definition.blocks) == list(JUDGED_BLOCKS)
    assert definition.retry_cap == 2
    assert definition.on_exhausted == "human_correction"
    assert list(definition.criterion_ids) == [f"EG1-C{n}" for n in range(1, 8)]
    for criterion in definition.criteria:
        assert criterion.source.file == "specs/skills/stage-2/skill-2/SKILL.md"
        assert criterion.source.section.strip(), criterion.id
        assert criterion.rule.strip(), criterion.id
    assert len(definition.sha256) == 64


def test_the_criteria_live_outside_the_skill_tree():
    """Eval gate rules live under registry/, separate from specs/skills/."""
    path = Path(load_quality_check_definitions(REGISTRY_PATH)[GATE].path)
    assert "specs" not in path.parts
    assert path.parts[-3:] == ("registry", "quality_checks", f"{GATE}.yaml")


def _normalised(text: str) -> str:
    """Emphasis and line wrapping removed, so a quote matches the page it came from.

    A criterion quotes wording, not formatting. The skill page bolds some of
    these phrases and wraps all of them; the quote in the YAML is folded to
    one line. Neither difference means the sentence is not there.
    """
    return re.sub(r"\s+", " ", text.replace("*", "").replace("`", "")).strip()


def _fragments(quote: str) -> list[str]:
    """A quote's parts. ``...`` marks a jump to a later part of the page."""
    return [part for part in (p.strip() for p in quote.split("...")) if part]


def _all_criteria() -> list[tuple[str, str, object]]:
    gates = load_quality_check_definitions(REGISTRY_PATH)
    return [(gate_id, c.id, c) for gate_id, gate in sorted(gates.items()) for c in gate.criteria]


@pytest.mark.parametrize(
    ("gate_id", "criterion_id", "criterion"),
    _all_criteria(),
    ids=[f"{g}:{c}" for g, c, _ in _all_criteria()],
)
def test_every_criterion_quote_is_really_in_the_spec_it_cites(gate_id, criterion_id, criterion):
    """A criterion is only as trustworthy as its source line.

    The loader refuses a criterion with no quote, but it cannot tell an
    accurate quote from an invented one -- so an eval gate could otherwise
    hold an agent to a rule its skill page never states. Every gate's
    criteria are checked, not just Eval Gate 1's.
    """
    page = _normalised((REPO_ROOT / criterion.source.file).read_text(encoding="utf-8"))
    for fragment in _fragments(criterion.source.quote):
        assert _normalised(fragment) in page, (gate_id, criterion_id, fragment)


# =========================================================================
# The wiring
# =========================================================================
def test_the_gate_judges_the_package_before_anyone_films_from_it(registry):
    """Order on the DAG: Agent 2 -> quality_check_1 -> ... -> video_production -> video_handoff."""
    pipeline = registry.pipeline_named("lesson")
    assert pipeline.predecessors_of(GATE) == (AGENT_2,)
    assert GATE in pipeline.ancestors_of(FILMING)
    assert pipeline.predecessors_of(PM) == (FILMING,)

    by_id = {entry.step_id: entry for entry in pipeline.steps}
    assert by_id[GATE].is_quality_check and not by_id[GATE].is_stage
    assert by_id[FILMING].is_external and by_id[FILMING].delivers == (VIDEO_LINKS_BLOCK,)


def test_the_judge_and_the_studio_do_not_change_who_reviews_the_package(registry):
    """Agent 2's review_node is script_review, and video_handoff reviews video_production."""
    pipeline = registry.pipeline_named("lesson")
    assert pipeline.checkpoint_after(FILMING) == PM
    assert registry.lookup(AGENT_2, "core", "concept").review_node == SCRIPT_REVIEW


def test_nothing_in_the_lesson_pipeline_is_parked_as_unwired():
    """The parked list is gone, because its last member was built.

    It held `quality_check_1`, then `quality_check_2`, then `filming_delivers`. The
    film hand-back was the last one, so the key itself was removed rather
    than left behind as an empty promise.
    """
    data = json.loads((REGISTRY_PATH / "pipeline.json").read_text(encoding="utf-8"))
    assert "_not_wired_yet" not in data


def _registry_copy(tmp_path: Path) -> Path:
    target = tmp_path / "registry"
    shutil.copytree(REGISTRY_PATH, target)
    return target


def test_an_external_step_that_delivers_work_nothing_reads_is_refused(tmp_path):
    """A hand-back has to have a reader, and the loader is what checks.

    Content entering a run that no later input contract consumes is content
    no gate ever looks at. The refusal is at load time, before a run exists,
    so a delivery can never be recorded against a promise nothing keeps.
    """
    root = _registry_copy(tmp_path)
    path = root / "pipeline.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    entry = next(e for e in data["pipelines"]["lesson"]["sequence"] if e.get("step_id") == FILMING)
    entry["delivers"] = ["recorded_video_links"]
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    with pytest.raises(RegistryError) as refused:
        StepRegistry.load(root)

    assert "recorded_video_links" in str(refused.value)
    assert FILMING in str(refused.value)


def test_the_run_waits_rather_than_inventing_the_links(job, tmp_path, ledger_path):
    """No studio, no links, no run -- and no fabrication either.

    The default intake seam answers "nothing has come back". Filming takes
    days, so that is not a failure: the run halts where a person resumes it
    once the links exist.
    """
    engine = _engine(
        job,
        tmp_path,
        ledger_path,
        agent=FakeGenerator(scripted={AGENT_2: package()}),
        approvals=lane_reviewer(),
        quality_checker=ScriptedJudge(),
        intake=NoIntakeProvider(),
    )
    result = engine.start(job)

    assert result.status == STATUS_HALTED
    assert result.halted_at == FILMING
    assert VIDEO_LINKS_BLOCK in result.message
    assert not (result.run_dir / "stages" / FILMING / "sentinels.json").exists()


def test_a_half_delivery_fails_the_run(job, tmp_path, ledger_path):
    """What comes back is checked against what the entry declared.

    A delivery missing a declared block would reach Agent 5 as a lesson page
    with no video in it, so it is refused where it arrives rather than
    discovered three steps later.
    """
    engine = _engine(
        job,
        tmp_path,
        ledger_path,
        agent=FakeGenerator(scripted={AGENT_2: package()}),
        approvals=lane_reviewer(),
        quality_checker=ScriptedJudge(),
        intake=ScriptedIntakeProvider(
            {FILMING: [DeliveredWork(step_id=FILMING, blocks={"b_roll": "{}"}, actor="studio")]}
        ),
    )
    result = engine.start(job)

    assert result.status == STATUS_FAILED
    assert VIDEO_LINKS_BLOCK in result.message
    assert "did not come back" in result.message


def test_a_delivery_carrying_an_undeclared_block_fails_the_run(job, tmp_path, ledger_path):
    """A block nobody declared is a door no gate is watching.

    The pipeline's ``delivers`` list is the whole contract in both
    directions, so extra content is refused for the same reason missing
    content is: nothing downstream was written to examine it.
    """
    engine = _engine(
        job,
        tmp_path,
        ledger_path,
        agent=FakeGenerator(scripted={AGENT_2: package()}),
        approvals=lane_reviewer(),
        quality_checker=ScriptedJudge(),
        intake=ScriptedIntakeProvider(
            {
                FILMING: [
                    DeliveredWork(
                        step_id=FILMING,
                        blocks={VIDEO_LINKS_BLOCK: '{"links": []}', "b_roll": "{}"},
                        actor="studio",
                    )
                ]
            }
        ),
    )
    result = engine.start(job)

    assert result.status == STATUS_FAILED
    assert "b_roll" in result.message
    assert "no gate is watching" in result.message


def test_the_delivered_links_are_approved_at_the_film_sign_off(job, tmp_path, ledger_path):
    """The PM node is where a person accepts the footage.

    Work handed back from outside is not exempt from the rule that a stage
    never reads an unapproved block. The sign-off stamps the delivery the
    same way it stamps Agent 2's package, which is what lets Agent 5 read it.
    """
    engine = _engine(
        job,
        tmp_path,
        ledger_path,
        agent=FakeGenerator(scripted={AGENT_2: package()}),
        approvals=lane_reviewer(),
        quality_checker=ScriptedJudge(),
    )
    result = engine.start(job)

    assert result.status == STATUS_COMPLETE, result.message
    store = RunStore.open(result.run_dir.parent, result.run_id)
    block = store.read_sentinels(FILMING)[VIDEO_LINKS_BLOCK]
    assert block.is_approved
    assert block.approval is not None and block.approval.checkpoint == PM
    links = json.loads(block.payload)["links"]
    assert links and all("mock" in link["url"] for link in links)


# =========================================================================
# The package fixtures
# =========================================================================
PROPS_PAGE = """# Props -- Unit 1 Lesson 1

## Production props
- River stone tray -- Research Segment 1
- Contour map poster -- Research Segment 2
- Erosion tray with sand -- Research Segment 3

## Lesson Prep

### Materials List
- River stone tray -- Research Segment 1
- Sand and water for the erosion tray -- Research Segment 3

### Printables
- Contour map handout -- Research Segment 2
"""

SCRIPTS_PAGE = """# Scripts -- Unit 1 Lesson 1

## Research Segment 1

Look at the river.

[Hold up the river stone tray.]

Water moves the smallest stones first.

## Research Segment 2

A contour map draws height as lines.

## Research Segment 3

Pour the water slowly and watch the bank give way.

## Reason & Relate -- recorded Teacher script

Open the module.
"""

MANIFEST = {
    "lesson": {"unit": "unit-1", "lesson_id": "lesson-1"},
    "approved_breaks": ["BREAK-1", "BREAK-2"],
    "recorded_segments": 3,
    "reason_relate_included": True,
    "prop_count": 3,
    "media_count": 0,
    "materials_list_items": 2,
    "printables_required": True,
    "media_links_verified": True,
    "upstream_conflicts": [],
    "props_page_link": "run://props_page",
    "scripts_page_link": "run://scripts_page",
    "ready_for_agent_3_skill_3_1": "Yes",
}

#: For each criterion: the one change that turns the compliant package into a
#: package that violates it. The judge decides; this says what it is shown.
VIOLATIONS: dict[str, tuple[str, dict[str, str]]] = {
    "EG1-C1": (
        "the spoken lines of Segment 1 collapsed into one paragraph",
        {
            "scripts": SCRIPTS_PAGE.replace(
                "Look at the river.\n\n[Hold up the river stone tray.]\n\nWater moves",
                "Look at the river. [Hold up the river stone tray.] Water moves",
            )
        },
    ),
    "EG1-C2": (
        "an approved line polished instead of extracted",
        {
            "scripts": SCRIPTS_PAGE.replace(
                "Look at the river.", "Take a moment to observe the flowing river."
            )
        },
    ),
    "EG1-C3": (
        "a Materials List item that traces to nothing",
        {
            "props": PROPS_PAGE.replace(
                "- Sand and water for the erosion tray -- Research Segment 3",
                "- Sand and water for the erosion tray",
            )
        },
    ),
    "EG1-C4": (
        "a fourth segment in a two-break lesson",
        {
            "scripts": SCRIPTS_PAGE.replace(
                "## Reason & Relate",
                "## Research Segment 4\n\nOne more look at the bank.\n\n## Reason & Relate",
            )
        },
    ),
    "EG1-C5": (
        "an Apply It supply inferred into the Printables",
        {
            "props": PROPS_PAGE.replace(
                "- Contour map handout -- Research Segment 2",
                "- Contour map handout -- Research Segment 2\n- Apply It group worksheet",
            )
        },
    ),
    "EG1-C6": (
        "an invented greeting and timestamp",
        {
            "scripts": SCRIPTS_PAGE.replace(
                "## Research Segment 1\n\nLook",
                "## Research Segment 1\n\n[00:00] Welcome back, everyone!\n\nLook",
            )
        },
    ),
    "EG1-C7": (
        "a readiness line that is neither Yes nor No",
        {"manifest": json.dumps({**MANIFEST, "ready_for_agent_3_skill_3_1": "pending"}, indent=2)},
    ),
}


def package(
    *,
    props: str = PROPS_PAGE,
    scripts: str = SCRIPTS_PAGE,
    manifest: str | None = None,
) -> str:
    """One Agent 2 reply, as the three blocks its output contract names."""
    return render_sentinel_blocks(
        [
            SentinelBlock(name="props_page", type="text", payload=props),
            SentinelBlock(
                name="scripts_page",
                type="script",
                payload=scripts,
                durable_block_id=f"blk-{AGENT_2}-scripts_page",
            ),
            SentinelBlock(
                name="production_handoff_manifest",
                type="json",
                payload=manifest if manifest is not None else json.dumps(MANIFEST, indent=2),
            ),
        ]
    )


# =========================================================================
# Helpers for driving the lane
# =========================================================================
def _engine(job, tmp_path, ledger_path, *, registry_path: Path | None = None, **kwargs) -> Engine:
    config = load_config({"runs_root": str(tmp_path / "runs"), "ledger_path": str(ledger_path)})
    kwargs.setdefault("agent", FakeGenerator())
    return Engine.build(
        job,
        config=config,
        registry_path=registry_path or REGISTRY_PATH,
        ledger_path=ledger_path,
        runs_root=tmp_path / "runs",
        **kwargs,
    )


def _verdict(definition: QualityCheckDefinition, failing: tuple[str, ...] = ()) -> QualityVerdict:
    return QualityVerdict(
        quality_check=definition.id,
        findings=[
            QualityFinding(
                criterion_id=c.id,
                title=c.title,
                passed=c.id not in failing,
                reason="" if c.id not in failing else f"{c.title}: the package does not hold",
                evidence="quoted from the package",
            )
            for c in definition.criteria
        ],
        judge={"kind": "scripted"},
    )


class ScriptedJudge:
    """Answers each judge call from a queue; passes once the queue is empty.

    The queue belongs to ONE gate -- Eval Gate 1, which is what this file is
    about. The lesson lane runs Eval Gate 2 as well, on Agent 4's selected quiz
    items, and a verdict written for Eval Gate 1's criteria would mean nothing
    there: every other gate is simply passed. `calls_for` is how a test counts
    the calls its own gate received without the rest of the lane's traffic.
    """

    name = "scripted"

    def __init__(self, *verdicts: QualityVerdict, gate: str = GATE):
        self.gate = gate
        self.queue = list(verdicts)
        self.calls: list[dict] = []

    def judge(self, definition, blocks, job, *, attempt):
        self.calls.append({"attempt": attempt, "blocks": sorted(blocks), "gate": definition.id})
        if definition.id != self.gate:
            return _verdict(definition)
        return self.queue.pop(0) if self.queue else _verdict(definition)

    def calls_for(self, gate: str) -> list[dict]:
        return [call for call in self.calls if call["gate"] == gate]


def approve(actor: str = "kmiller", **kwargs) -> ApprovalDecision:
    return ApprovalDecision(decision=APPROVE, actor=actor, **kwargs)


def lane_reviewer(**overrides) -> Reviewer:
    """Approve every human node of the lesson lane, overriding what a test cares about."""
    queues = {
        name: [approve()]
        for name in (
            "gospel_principle_selection",
            "lesson_plan_review",
            "apply_it_selection",
            "apply_it_cleanup_review",
            "assessment_selection",
            "final_lesson_approval",
            SCRIPT_REVIEW,
            "technical_script_edit",
            PM,
            "final_course_review",
        )
    }
    queues.update(overrides)
    return Reviewer(queues)


def _trajectories(run_dir: Path, step_id: str) -> list[dict]:
    path = run_dir / "trajectories" / f"{step_id}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _stage_calls(engine, step_id: str) -> list:
    return [c for c in engine.agent.calls if c.step_id == step_id and c.purpose == "stage"]


def _gate_file(result) -> dict:
    return json.loads((result.run_dir / "quality_checks" / f"{GATE}.json").read_text(encoding="utf-8"))


# =========================================================================
# The run: a package that passes
# =========================================================================
def test_a_passing_gate_hands_the_package_to_filming_and_stops_at_the_pm(
    job, tmp_path, ledger_path
):
    judge = ScriptedJudge()
    engine = _engine(
        job,
        tmp_path,
        ledger_path,
        agent=FakeGenerator(scripted={AGENT_2: package()}),
        approvals=lane_reviewer(**{PM: []}),
        quality_checker=judge,
    )
    result = engine.start(job)

    assert result.status == STATUS_HALTED
    assert result.halted_at == PM, result.message
    assert judge.calls_for(GATE) == [{"attempt": 1, "blocks": list(JUDGED_BLOCKS), "gate": GATE}]
    assert (GATE, True) in [(a["quality_check"], a["passed"]) for a in result.quality_checks]

    store = RunStore.open(result.run_dir.parent, result.run_id)
    assert store.record.stages[GATE].status == "passed"
    assert store.record.stages[FILMING].status == "passed"
    assert GATE in [
        e["quality_check"]
        for e in store.record.history
        if e["event"] == "quality_check_passed"
    ]


def test_the_hand_off_records_what_the_studio_was_given(job, tmp_path, ledger_path):
    """The external file is the receipt: what was handed over, when, from where."""
    engine = _engine(
        job,
        tmp_path,
        ledger_path,
        agent=FakeGenerator(scripted={AGENT_2: package()}),
        approvals=lane_reviewer(**{PM: []}),
        quality_checker=ScriptedJudge(),
    )
    result = engine.start(job)

    handed = json.loads(
        (result.run_dir / "external" / f"{FILMING}.json").read_text(encoding="utf-8")
    )
    assert handed["step_id"] == FILMING
    assert handed["label"] == "VIDEO PRODUCTION"
    assert handed["from_step"] == AGENT_2
    assert handed["handed_off"] == list(JUDGED_BLOCKS)
    assert handed["delivered"] == [VIDEO_LINKS_BLOCK]
    assert handed["delivered_by"] == "mock-studio"
    assert "no lesson was filmed" in handed["delivery_notes"]
    assert handed["at"]

    [row] = _trajectories(result.run_dir, FILMING)
    assert row["kind"] == KIND_EXTERNAL
    assert row["status"] == "delivered"
    assert sorted(row["inputs"]) == list(JUDGED_BLOCKS)
    assert sorted(row["outputs"]) == [VIDEO_LINKS_BLOCK]
    assert row["notes"]["from_step"] == AGENT_2


def test_filming_spends_no_model_call(job, tmp_path, ledger_path):
    """Human and external nodes are never model calls."""
    engine = _engine(
        job,
        tmp_path,
        ledger_path,
        agent=FakeGenerator(scripted={AGENT_2: package()}),
        approvals=lane_reviewer(),
        quality_checker=ScriptedJudge(),
    )
    result = engine.start(job)

    assert result.status == STATUS_COMPLETE, result.message
    assert [c for c in engine.agent.calls if c.step_id == FILMING] == []
    # The directory exists now -- the hand-back is written there -- but there
    # is no agent output and no gate round, because the engine wrote nothing.
    stage_dir = result.run_dir / "stages" / FILMING
    assert not (stage_dir / "output.md").exists()
    assert not (stage_dir / "gates.json").exists()


def test_the_judge_call_is_charged_to_the_per_lesson_budget(job, tmp_path, ledger_path):
    """The budget counts calls, not intentions -- the judge makes a real one."""
    engine = _engine(job, tmp_path, ledger_path, approvals=lane_reviewer())
    result = engine.start(job)

    assert result.status == STATUS_COMPLETE, result.message
    budget = engine.runner.budget
    # Three: Eval Gate 1, Eval Gate 2, and Eval Gate ALL over the finished
    # lesson. The last is a judge call like the others and is charged like the
    # others -- an uncounted call is a cap that quietly does not hold.
    assert budget.by_purpose.get("quality_check") == 3
    assert budget.spent == len(engine.agent.calls)


# =========================================================================
# The package fixtures, one criterion at a time
# =========================================================================
@pytest.mark.parametrize("criterion_id", sorted(VIOLATIONS))
def test_a_violating_package_is_sent_back_naming_only_that_criterion(
    criterion_id, job, tmp_path, ledger_path, registry
):
    """The negative fixture of each criterion, through the real ladder.

    The scripted judge supplies the FAIL, because judging is a model's job
    and nothing here calls one. What the test pins is everything after it:
    Agent 2 re-runs, the findings are quoted back, and no criterion the judge
    passed is mentioned to the agent.
    """
    definition = registry.quality_checks[GATE]
    why, change = VIOLATIONS[criterion_id]
    scripted = {AGENT_2: package(**change)}
    judge = ScriptedJudge(_verdict(definition, failing=(criterion_id,)))
    engine = _engine(
        job,
        tmp_path,
        ledger_path,
        agent=FakeGenerator(scripted=scripted),
        approvals=lane_reviewer(),
        quality_checker=judge,
    )
    result = engine.start(job)

    assert result.status == STATUS_COMPLETE, result.message
    assert [c["attempt"] for c in judge.calls_for(GATE)] == [1, 2], why
    assert [(a["quality_check"], a["passed"]) for a in result.quality_checks] == [
        (GATE, False),
        (GATE, True),
        ("quality_check_2", True),
        ("quality_check_all", True),
    ]

    calls = _stage_calls(engine, AGENT_2)
    assert len(calls) == 2, "Agent 2 repackaged; nothing upstream re-ran"
    assert "Eval gate findings" not in calls[0].instructions
    assert f"[{GATE}] {criterion_id}" in calls[1].instructions
    for other in definition.criterion_ids:
        if other != criterion_id:
            assert other not in calls[1].instructions


def test_a_package_that_satisfies_every_criterion_reaches_the_camera(job, tmp_path, ledger_path):
    """The positive fixture: one judge call, no re-run, straight to filming."""
    judge = ScriptedJudge()
    engine = _engine(
        job,
        tmp_path,
        ledger_path,
        agent=FakeGenerator(scripted={AGENT_2: package()}),
        approvals=lane_reviewer(),
        quality_checker=judge,
    )
    result = engine.start(job)

    assert result.status == STATUS_COMPLETE, result.message
    assert len(judge.calls_for(GATE)) == 1
    assert len(_stage_calls(engine, AGENT_2)) == 1
    assert len(_trajectories(result.run_dir, FILMING)) == 1


def test_a_package_the_gate_rejected_is_filmed_only_after_it_passes(
    job, tmp_path, ledger_path, registry
):
    """The gate runs before the studio, so a rejected package is never filmed.

    Agent 2 repackages, the judge reads it again, and only the package that
    passed is handed over -- one hand-off, not one per attempt.
    """
    judge = ScriptedJudge(_verdict(registry.quality_checks[GATE], failing=("EG1-C1",)))
    engine = _engine(
        job,
        tmp_path,
        ledger_path,
        agent=FakeGenerator(scripted={AGENT_2: package()}),
        approvals=lane_reviewer(),
        quality_checker=judge,
    )
    result = engine.start(job)

    assert result.status == STATUS_COMPLETE, result.message
    assert len(_stage_calls(engine, AGENT_2)) == 2
    rows = _trajectories(result.run_dir, FILMING)
    assert [r["kind"] for r in rows] == [KIND_EXTERNAL]


# =========================================================================
# The ladder: retries, the person, the correction pair
# =========================================================================
def test_spent_retries_stop_the_run_for_a_person(job, tmp_path, ledger_path, registry):
    definition = registry.quality_checks[GATE]
    failing = _verdict(definition, failing=("EG1-C2",))
    judge = ScriptedJudge(failing, failing, failing)
    engine = _engine(
        job,
        tmp_path,
        ledger_path,
        agent=FakeGenerator(scripted={AGENT_2: package(**VIOLATIONS["EG1-C2"][1])}),
        approvals=lane_reviewer(),
        quality_checker=judge,
    )
    result = engine.start(job)

    assert result.status == STATUS_HALTED
    assert result.halted_at == GATE
    assert [c["attempt"] for c in judge.calls_for(GATE)] == [1, 2, 3], "1 cold + retry_cap retries"
    assert not (result.run_dir / "external" / f"{FILMING}.json").exists(), "nobody filmed"

    payload = json.loads(
        (result.run_dir / "checkpoints" / f"{GATE}.json").read_text(encoding="utf-8")
    )["payload"]
    assert payload["label"] == "QUALITY CHECK 1 -- HUMAN CORRECTION"
    assert set(JUDGED_BLOCKS) <= set(payload["reviewable_blocks"]), (
        "the judged package is in front of them"
    )
    assert payload["quality_check"]["sha256"] == definition.sha256
    assert [f["criterion_id"] for f in payload["quality_check"]["findings"]] == ["EG1-C2"]
    assert _gate_file(result)["awaiting_human"] is True


def test_the_persons_fix_is_kept_as_a_correction_pair(job, tmp_path, ledger_path, registry):
    """The hand fix is stored beside the original in human_edits/."""
    definition = registry.quality_checks[GATE]
    failing = _verdict(definition, failing=("EG1-C2",))
    reviewer = lane_reviewer()
    engine = _engine(
        job,
        tmp_path,
        ledger_path,
        agent=FakeGenerator(scripted={AGENT_2: package(**VIOLATIONS["EG1-C2"][1])}),
        approvals=reviewer,
        quality_checker=ScriptedJudge(failing, failing, failing),
    )
    halted = engine.start(job)
    assert halted.status == STATUS_HALTED and halted.halted_at == GATE

    reviewer.queues[GATE] = [approve(actor="elder-snow", edits={"scripts_page": SCRIPTS_PAGE})]
    done = engine.resume(halted.run_id)

    assert done.status == STATUS_COMPLETE, done.message
    pair = json.loads(
        (done.run_dir / "stages" / AGENT_2 / "human_edits" / f"{GATE}.json").read_text(
            encoding="utf-8"
        )
    )
    assert pair["checkpoint"] == GATE
    assert pair["edited"]["scripts_page"]["payload"] == SCRIPTS_PAGE
    assert pair["original"]["scripts_page"]["payload"] != SCRIPTS_PAGE

    store = RunStore.open(done.run_dir.parent, done.run_id)
    block = store.read_sentinels(AGENT_2)["scripts_page"]
    assert block.payload == SCRIPTS_PAGE
    assert block.approval.approved_by == "elder-snow"
    assert "quality_check_settled_by_human" in [e["event"] for e in store.record.history]


def test_the_persons_fix_ends_the_ladder_instead_of_starting_it_again(
    job, tmp_path, ledger_path, registry
):
    """Never discard a human correction.

    Once the reviewer has rewritten the package by hand, the gate is settled
    by that decision. Agent 2 is not asked again -- a further re-run would
    hand the model the person's words to improve on.
    """
    definition = registry.quality_checks[GATE]
    failing = _verdict(definition, failing=("EG1-C1",))
    reviewer = lane_reviewer()
    judge = ScriptedJudge(failing, failing, failing)
    engine = _engine(
        job,
        tmp_path,
        ledger_path,
        agent=FakeGenerator(scripted={AGENT_2: package(**VIOLATIONS["EG1-C1"][1])}),
        approvals=reviewer,
        quality_checker=judge,
    )
    halted = engine.start(job)
    assert halted.halted_at == GATE
    assert len(_stage_calls(engine, AGENT_2)) == 3, "one cold run and the two retries"

    reviewer.queues[GATE] = [approve(actor="elder-snow", edits={"scripts_page": SCRIPTS_PAGE})]
    done = engine.resume(halted.run_id)

    assert done.status == STATUS_COMPLETE, done.message
    assert len(_stage_calls(engine, AGENT_2)) == 3, "the hand fix did not go back to the model"
    assert len(judge.calls_for(GATE)) == 3, "and it was not re-judged behind the reviewer's back"
    assert _gate_file(done)["awaiting_human"] is False


def test_a_script_defect_goes_back_to_agent_1_not_to_agent_2(job, tmp_path, ledger_path, registry):
    """Agent 2 may not touch approved prose, so it cannot own a script defect.

    The reviewer at the correction gate names the defect category; the
    registry resolves ``script`` to Skill 1, and the run re-enters there.
    """
    definition = registry.quality_checks[GATE]
    failing = _verdict(definition, failing=("EG1-C2",))
    reviewer = lane_reviewer()
    engine = _engine(
        job,
        tmp_path,
        ledger_path,
        agent=FakeGenerator(scripted={AGENT_2: package(**VIOLATIONS["EG1-C2"][1])}),
        approvals=reviewer,
        quality_checker=ScriptedJudge(failing, failing, failing),
    )
    halted = engine.start(job)
    assert halted.halted_at == GATE

    before = len(_stage_calls(engine, AGENT_1))
    reviewer.queues[GATE] = [
        ApprovalDecision(
            decision=SEND_BACK,
            actor="kmiller",
            defect="script",
            notes="Segment 1 reads as a rewrite of the approved line.",
        )
    ]
    engine.resume(halted.run_id)

    assert registry.defect_owners["script"] == AGENT_1
    assert len(_stage_calls(engine, AGENT_1)) == before + 1, "Skill 1 re-ran"
    calls = _stage_calls(engine, AGENT_1)
    assert "Segment 1 reads as a rewrite" in calls[-1].instructions
