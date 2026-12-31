"""Eval gates: the judge between an approved agent output and the next agent (PR 1c).

Eval Gate 0 sits on the course lane right after [COURSE MAP REVIEW]. Its
criteria are a PR-gated YAML definition under ``registry/quality_checks/``; each
criterion quotes the spec line it comes from. The ladder on FAIL:

    judge -> re-run Agent 0 with the findings quoted back (up to retry_cap)
          -> then stop for a person, who approves or edits in place.

Two rules the tests pin hardest: a human-edited map never goes back to the
model, and a gate that is waiting on a person is not re-judged on resume.
Every test drives the real engine with FakeGenerator; nothing calls a model.

The rules themselves live in `lesson_engine.quality_check_policy` and are asked
directly in `tests/test_quality_check_policy.py` -- the counting, the two overrides
and the routing, with no run around them. What this file pins is the wiring:
that each decision reaches the agent, the reviewer and the disk.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from review_helpers import Reviewer

from lesson_engine.approvals import APPROVE, ApprovalDecision
from lesson_engine.errors import RegistryError
from lesson_engine.gates.quality_check import (
    GeneratorQualityChecker,
    QualityFinding,
    QualityVerdict,
    parse_checker_reply,
)
from lesson_engine.generators import FakeGenerator
from lesson_engine.job import COURSE_PIPELINE, JobFile
from lesson_engine.quality_checks import (
    QualityCheckDefinition,
    load_quality_check_definitions,
    render_quality_feedback,
)
from lesson_engine.registry import StepRegistry
from lesson_engine.runstore import STATUS_COMPLETE, STATUS_HALTED, RunStore

REGISTRY = Path(__file__).resolve().parents[1] / "registry"
OUTLINE_REVIEW = "course_outline_approval"
AGENT_0 = "stage-0-skill-0"
REVIEW = "course_map_review"
GATE = "quality_check_0"


# ---- helpers ---------------------------------------------------------------------


@pytest.fixture
def course_dict(job_dict) -> dict:
    job_dict["pipeline"] = COURSE_PIPELINE
    job_dict["lesson"] = {
        "unit": "geo-101",
        "lesson_id": "course-map",
        "phase": "core",
        "lesson_type": "concept",
        "title": "World Geography course map",
    }
    job_dict["course"] = {
        "course_id": "geo-101",
        "subject": "Social Studies",
        "title": "World Geography",
        "description": "How landforms, climate and people shape one another.",
        "units": [
            {"title": "Reading the Earth", "lessons": ["Maps and globes", "Landforms"]},
            {"title": "Africa", "lessons": ["The physical continent", "Rivers and settlement"]},
        ],
    }
    return job_dict


@pytest.fixture
def course_job(course_dict) -> JobFile:
    return JobFile.from_dict(course_dict)


@pytest.fixture
def definition(registry) -> QualityCheckDefinition:
    return registry.quality_checks[GATE]


def _verdict(definition: QualityCheckDefinition, failing: tuple[str, ...] = ()) -> QualityVerdict:
    return QualityVerdict(
        quality_check=definition.id,
        findings=[
            QualityFinding(
                criterion_id=c.id,
                title=c.title,
                passed=c.id not in failing,
                reason="" if c.id not in failing else f"{c.title} is missing for Unit 2",
                evidence="fake evidence",
            )
            for c in definition.criteria
        ],
        judge={"kind": "scripted"},
    )


class ScriptedJudge:
    """Answers each judge call from a queue; passes once the queue is empty."""

    name = "scripted"

    def __init__(self, *verdicts: QualityVerdict):
        self.queue = list(verdicts)
        self.calls: list[dict] = []

    def judge(self, definition, blocks, job, *, attempt):
        self.calls.append({"attempt": attempt, "blocks": sorted(blocks), "gate": definition.id})
        return self.queue.pop(0) if self.queue else _verdict(definition)


def _store(result) -> RunStore:
    return RunStore.open(result.run_dir.parent, result.run_id)


def _gate_file(result) -> dict:
    return json.loads((result.run_dir / "quality_checks" / f"{GATE}.json").read_text())


def _approve(actor="sheryl", **edits) -> ApprovalDecision:
    return ApprovalDecision(decision=APPROVE, actor=actor, edits=edits)


# ---- the definition file ---------------------------------------------------------


def test_quality_check_0_is_defined_with_sourced_criteria(definition):
    assert definition.label == "QUALITY CHECK 0"
    assert definition.judges_step_id == AGENT_0
    assert definition.blocks == ("course_map",)
    assert definition.retry_cap == 2
    assert definition.on_exhausted == "human_correction"
    assert len(definition.criteria) == 5
    for criterion in definition.criteria:
        assert criterion.source.file.startswith("specs/skills/stage-0/skill-0/")
        assert criterion.source.quote.strip()
    assert len(definition.sha256) == 64
    assert definition.stamp()["path"].endswith(f"quality_checks/{GATE}.yaml")


def test_the_definitions_folder_is_outside_the_skill_tree():
    """Eval gate criteria live under registry/, separate from specs/skills/."""
    path = Path(load_quality_check_definitions(REGISTRY)[GATE].path)
    assert "specs" not in path.parts
    assert path.parts[-3:] == ("registry", "quality_checks", f"{GATE}.yaml")


def _write_definition(root: Path, data: dict, name: str = "quality_check_0") -> Path:
    folder = root / "quality_checks"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def _minimal_definition() -> dict:
    return {
        "version": 1,
        "id": "quality_check_0",
        "label": "EVAL GATE 0",
        "judges": {"step_id": AGENT_0, "blocks": ["course_map"]},
        "retry_cap": 1,
        "on_exhausted": "human_correction",
        "criteria": [
            {
                "id": "EG0-C1",
                "title": "Every unit is on the map",
                "rule": "All units appear.",
                "source": {"file": "specs/skills/stage-0/skill-0/SKILL.md", "quote": "four units"},
            }
        ],
    }


def test_a_criterion_without_a_source_quote_is_refused(tmp_path):
    data = _minimal_definition()
    del data["criteria"][0]["source"]["quote"]
    _write_definition(tmp_path, data)
    with pytest.raises(RegistryError, match="invented rule"):
        load_quality_check_definitions(tmp_path)


def test_unknown_keys_are_refused(tmp_path):
    data = _minimal_definition()
    data["severity"] = "high"
    _write_definition(tmp_path, data)
    with pytest.raises(RegistryError, match="severity"):
        load_quality_check_definitions(tmp_path)


def test_the_id_must_match_the_filename(tmp_path):
    _write_definition(tmp_path, _minimal_definition(), name="quality_check_9")
    with pytest.raises(RegistryError, match="quality_check_9"):
        load_quality_check_definitions(tmp_path)


def test_retry_cap_must_be_a_whole_number(tmp_path):
    data = _minimal_definition()
    data["retry_cap"] = True
    _write_definition(tmp_path, data)
    with pytest.raises(RegistryError, match="retry_cap"):
        load_quality_check_definitions(tmp_path)


def test_exhausting_retries_can_only_lead_to_a_person(tmp_path):
    data = _minimal_definition()
    data["on_exhausted"] = "skip"
    _write_definition(tmp_path, data)
    with pytest.raises(RegistryError, match="human_correction"):
        load_quality_check_definitions(tmp_path)


def test_a_missing_folder_means_no_gates(tmp_path):
    assert load_quality_check_definitions(tmp_path) == {}


# ---- every other way a definition can be refused ---------------------------------
#
# The loader is the whole point of this module: a definition nobody reviewed is
# a rule nobody agreed to, so every shape it refuses is pinned here.


@pytest.mark.parametrize(
    ("break_it", "match"),
    [
        pytest.param(lambda d: d.pop("id"), "is missing `id`", id="no gate id"),
        pytest.param(
            lambda d: d["judges"].update(scope="paragraph"), "must be one of", id="unknown scope"
        ),
        pytest.param(
            lambda d: d["judges"].pop("step_id"), "which stage it judges", id="step scope, no step"
        ),
        pytest.param(
            lambda d: d["judges"].update(blocks=[]), "must name the blocks", id="no blocks"
        ),
        pytest.param(
            lambda d: d["judges"].update(blocks=["course_map", "course_map"]),
            "same block twice",
            id="repeated block",
        ),
        pytest.param(lambda d: d.update(criteria=[]), "non-empty `criteria`", id="no criteria"),
        pytest.param(
            lambda d: d["criteria"][0].pop("id"), "missing `id`", id="criterion without an id"
        ),
        pytest.param(
            lambda d: d["criteria"][0].pop("rule"),
            "`title` and `rule`",
            id="criterion without a rule",
        ),
        pytest.param(
            lambda d: d["criteria"].append(dict(d["criteria"][0])),
            "repeats criterion ids",
            id="two criteria, one id",
        ),
        pytest.param(
            lambda d: d["criteria"][0].update(owner="agent-1"),
            "may not carry an `owner`",
            id="step gate routing by owner",
        ),
        pytest.param(lambda d: d.update(version=0), "positive integer", id="version zero"),
    ],
)
def test_the_loader_refuses_a_definition_it_cannot_trust(tmp_path, break_it, match):
    data = _minimal_definition()
    break_it(data)
    _write_definition(tmp_path, data)
    with pytest.raises(RegistryError, match=match):
        load_quality_check_definitions(tmp_path)


def test_a_definition_that_is_not_a_mapping_is_refused(tmp_path):
    folder = tmp_path / "quality_checks"
    folder.mkdir(parents=True)
    (folder / "quality_check_0.yaml").write_text("- quality_check_0\n", encoding="utf-8")
    with pytest.raises(RegistryError, match="must be a mapping"):
        load_quality_check_definitions(tmp_path)


def test_a_file_that_is_not_yaml_names_the_file(tmp_path):
    folder = tmp_path / "quality_checks"
    folder.mkdir(parents=True)
    (folder / "quality_check_0.yaml").write_text("id: [unclosed\n", encoding="utf-8")
    with pytest.raises(RegistryError, match="is not valid YAML"):
        load_quality_check_definitions(tmp_path)


def test_the_rendered_definition_carries_every_optional_field_it_was_given(tmp_path):
    """``to_dict`` is what a reviewer's packet shows, so an optional field must survive it.

    It renders; it does not round-trip. It adds ``sha256``, which ``from_dict``
    refuses, because a stamp belongs to the bytes on disk and never to a
    definition someone hands the loader.
    """
    data = _minimal_definition()
    data["criteria"][0]["source"].update(section="Unit map", page="3")
    _write_definition(tmp_path, data)
    rendered = load_quality_check_definitions(tmp_path)["quality_check_0"].to_dict()

    assert rendered["criteria"][0]["source"] == {
        "file": "specs/skills/stage-0/skill-0/SKILL.md",
        "quote": "four units",
        "section": "Unit map",
        "page": "3",
    }
    assert "owner" not in rendered["criteria"][0]


def test_a_whole_lesson_gate_renders_the_agent_each_finding_belongs_to(tmp_path):
    data = _minimal_definition()
    data["judges"] = {"blocks": ["lesson_page"], "scope": "lesson"}
    data["retry_cap"] = 0
    data["criteria"][0]["owner"] = "script"
    _write_definition(tmp_path, data)
    definition = load_quality_check_definitions(tmp_path)["quality_check_0"]

    assert definition.whole_scope
    assert definition.owners == ("script",)
    assert definition.to_dict()["criteria"][0]["owner"] == "script"
    # The judge is handed the owner too, so a finding arrives already addressed.
    assert definition.rules()[0]["owner"] == "script"


def test_a_verdict_stamps_the_definition_it_was_judged_by(tmp_path):
    """A verdict is only auditable if it says which bytes produced it."""
    path = _write_definition(tmp_path, _minimal_definition())
    definition = load_quality_check_definitions(tmp_path)["quality_check_0"]
    assert definition.stamp() == {
        "id": "quality_check_0",
        "version": 1,
        "scope": "step",
        "sha256": definition.sha256,
        "path": str(path),
    }
    assert len(definition.sha256) == 64


def test_no_findings_means_nothing_is_quoted_back():
    assert render_quality_feedback([]) == ""


# ---- registry validation ---------------------------------------------------------


def _copy_registry(tmp_path: Path) -> Path:
    import shutil

    target = tmp_path / "registry"
    shutil.copytree(REGISTRY, target)
    return target


def _edit_pipeline(root: Path, mutate) -> None:
    path = root / "pipeline.json"
    data = json.loads(path.read_text())
    mutate(data)
    path.write_text(json.dumps(data, indent=2))


def test_an_quality_check_entry_without_a_definition_is_refused(tmp_path):
    root = _copy_registry(tmp_path)
    (root / "quality_checks" / f"{GATE}.yaml").unlink()
    with pytest.raises(RegistryError, match="no definition under registry/quality_checks"):
        StepRegistry.load(root)


def test_an_quality_check_must_judge_a_stage_that_ran_before_it(tmp_path):
    root = _copy_registry(tmp_path)

    def move_gate_first(data):
        seq = data["pipelines"]["course"]["sequence"]
        gate = next(e for e in seq if e.get("kind") == "quality_check")
        seq.remove(gate)
        seq.insert(0, gate)

    _edit_pipeline(root, move_gate_first)
    with pytest.raises(RegistryError, match="does not run before it"):
        StepRegistry.load(root)


def test_the_judged_row_must_agree_it_has_an_quality_check(tmp_path):
    root = _copy_registry(tmp_path)
    path = root / "steps" / "base.json"
    data = json.loads(path.read_text())
    next(r for r in data["steps"] if r.get("stage_id") == 0)["quality_check"] = False
    path.write_text(json.dumps(data))
    with pytest.raises(RegistryError, match="quality_check: false"):
        StepRegistry.load(root)


def test_the_judged_blocks_must_be_ones_the_stage_emits(tmp_path):
    root = _copy_registry(tmp_path)
    path = root / "quality_checks" / f"{GATE}.yaml"
    data = yaml.safe_load(path.read_text())
    data["judges"]["blocks"] = ["course_map", "lesson_quiz_bank"]
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(RegistryError, match="lesson_quiz_bank"):
        StepRegistry.load(root)


# ---- the judge -------------------------------------------------------------------


def test_parse_checker_reply_reads_one_line_per_criterion(definition):
    reply = "\n".join(
        [
            "EG0-C1: PASS: all 32 lessons listed",
            "EG0-C2 | FAIL | Unit 3 Lesson 4 has no assessment target",
            "EG0-C3: pass",
            "EG0-C4: PASS",
            "EG0-C5: PASS: nothing downstream",
            "EG0-C99: PASS: not a real criterion",
        ]
    )
    verdict = QualityVerdict(quality_check=GATE, findings=list(parse_checker_reply(reply, definition)))
    assert not verdict.passed
    assert [f.criterion_id for f in verdict.failures] == ["EG0-C2"]
    assert verdict.failures[0].reason == "Unit 3 Lesson 4 has no assessment target"
    assert {f.criterion_id for f in verdict.findings} == set(definition.criterion_ids)


def test_an_unanswered_criterion_fails_the_gate(definition):
    """An unchecked item blocks delivery -- the judge does not get to skip one."""
    findings = parse_checker_reply("EG0-C1: PASS\nEG0-C2: PASS\n", definition)
    verdict = QualityVerdict(quality_check=GATE, findings=list(findings))
    assert not verdict.passed
    unanswered = {f.criterion_id: f.reason for f in verdict.failures}
    assert set(unanswered) == {"EG0-C3", "EG0-C4", "EG0-C5"}
    assert all("did not answer" in reason for reason in unanswered.values())


def test_the_agent_judge_is_one_routed_model_call(definition, course_job):
    agent = FakeGenerator()
    judge = GeneratorQualityChecker(agent)
    from lesson_engine.sentinels import SentinelBlock

    blocks = {"course_map": SentinelBlock(name="course_map", type="text", payload="# map")}
    verdict = judge.judge(definition, blocks, course_job, attempt=1)

    assert verdict.passed
    assert verdict.judge["kind"] == "generator"
    assert verdict.judge["mocked"] is True
    request = agent.calls[-1]
    assert request.purpose == "quality_check"
    assert request.step_id == GATE
    assert [r["id"] for r in request.rules] == list(definition.criterion_ids)
    assert "World Geography" in request.instructions, "the judge sees the course framework"
    assert "EG0-C1" in request.instructions and "SKILL.md" in request.instructions


def test_rendered_feedback_names_only_what_failed(definition):
    verdict = _verdict(definition, failing=("EG0-C3",))
    text = render_quality_feedback(verdict.feedback())
    assert "Address every one; leave what they do not name as it was" in text
    assert "[quality_check_0] EG0-C3" in text and "missing for Unit 2" in text
    assert "EG0-C1" not in text


# ---- the engine: pass ------------------------------------------------------------


def test_a_passing_gate_lets_the_course_run_complete(course_job, engine_factory, definition):
    reviewer = Reviewer({OUTLINE_REVIEW: [_approve()], REVIEW: [_approve()]})
    judge = ScriptedJudge()
    result = engine_factory(course_job, approvals=reviewer, quality_checker=judge).start(course_job)

    assert result.status == STATUS_COMPLETE
    assert judge.calls == [{"attempt": 1, "blocks": ["course_map"], "gate": GATE}]
    assert [(a["quality_check"], a["passed"], a["attempt"]) for a in result.quality_checks] == [
        (GATE, True, 1)
    ]

    on_disk = _gate_file(result)
    assert on_disk["awaiting_human"] is False
    [attempt] = on_disk["attempts"]
    assert attempt["definition"] == definition.stamp()
    assert attempt["definition"]["sha256"] == definition.sha256, (
        "every judgment names the rules it used"
    )
    assert attempt["judges"] == AGENT_0
    assert len(attempt["findings"]) == 5
    assert _store(result).record.stages[GATE].status == "passed"
    assert [
        e["event"] for e in _store(result).record.history if e["event"].startswith("quality_check")
    ] == ["quality_check_passed"]


def test_the_default_judge_is_the_fake_agent_in_tests(course_job, engine_factory):
    """No quality_checker passed: the engine judges through the agent runner, which
    in tests is FakeGenerator -- so the gate passes and the call is on record."""
    agent = FakeGenerator()
    reviewer = Reviewer({OUTLINE_REVIEW: [_approve()], REVIEW: [_approve()]})
    result = engine_factory(course_job, approvals=reviewer, agent=agent).start(course_job)

    assert result.status == STATUS_COMPLETE
    purposes = [c.purpose for c in agent.calls]
    assert purposes.count("quality_check") == 1
    assert result.quality_checks[0]["judge"]["kind"] == "generator"


def test_the_gate_runs_after_the_human_not_before(course_job, engine_factory):
    """Diagram D1: A0 -> [COURSE MAP REVIEW] -> <Eval Gate 0>. A halt at the
    review means the judge has not been asked yet."""
    judge = ScriptedJudge()
    result = engine_factory(
        course_job, approvals=Reviewer({OUTLINE_REVIEW: [_approve()]}), quality_checker=judge
    ).start(course_job)
    assert result.status == STATUS_HALTED
    assert result.halted_at == REVIEW
    assert judge.calls == []
    assert not (result.run_dir / "quality_checks").exists()


# ---- the engine: the retry ladder ------------------------------------------------


def test_a_failed_gate_reruns_agent_0_with_the_findings(course_job, engine_factory, definition):
    agent = FakeGenerator()
    judge = ScriptedJudge(_verdict(definition, failing=("EG0-C2", "EG0-C3")))
    reviewer = Reviewer(
        {OUTLINE_REVIEW: [_approve()], REVIEW: [_approve(), _approve(actor="elder-snow")]}
    )
    result = engine_factory(course_job, approvals=reviewer, agent=agent, quality_checker=judge).start(
        course_job
    )

    assert result.status == STATUS_COMPLETE
    assert [c["attempt"] for c in judge.calls] == [1, 2]
    assert [a["passed"] for a in result.quality_checks] == [False, True]

    stage_calls = [c for c in agent.calls if c.step_id == AGENT_0 and c.purpose == "stage"]
    assert len(stage_calls) == 2, "Agent 0 ran twice: once cold, once with the findings"
    assert "Eval gate findings" not in stage_calls[0].instructions
    assert "[quality_check_0] EG0-C2" in stage_calls[1].instructions
    assert "[quality_check_0] EG0-C3" in stage_calls[1].instructions
    assert "EG0-C1" not in stage_calls[1].instructions
    # What the agent was asked is on disk too.
    request = json.loads((result.run_dir / "stages" / AGENT_0 / "generation_request.json").read_text())
    assert "[quality_check_0] EG0-C2" in request["instructions"]

    # The person saw the new map before the judge did: two reviews, in order.
    assert [c["checkpoint"] for c in result.checkpoints] == [OUTLINE_REVIEW, REVIEW, REVIEW]
    assert len(reviewer.requests) == 3

    record = _store(result).record
    assert record.stages[AGENT_0].send_backs == 0, "an eval retry is not a human send-back"
    assert record.stages[AGENT_0].quality_feedback == [], "feedback is cleared once the gate passes"
    events = [e["event"] for e in record.history if e["event"].startswith("quality_check")]
    assert events == ["quality_check_failed", "quality_check_retry", "quality_check_passed"]
    retry = next(e for e in record.history if e["event"] == "quality_check_retry")
    assert (
        retry["retry"] == 1
        and retry["retry_cap"] == 2
        and retry["criteria"] == ["EG0-C2", "EG0-C3"]
    )


def test_spent_retries_halt_the_run_for_a_person(course_job, engine_factory, definition):
    failing = _verdict(definition, failing=("EG0-C4",))
    judge = ScriptedJudge(failing, failing, failing)
    reviewer = Reviewer({OUTLINE_REVIEW: [_approve()], REVIEW: [_approve(), _approve(), _approve()]})
    result = engine_factory(course_job, approvals=reviewer, quality_checker=judge).start(course_job)

    assert result.status == STATUS_HALTED
    assert result.halted_at == GATE
    assert [c["attempt"] for c in judge.calls] == [1, 2, 3], "1 cold + retry_cap retries"
    assert "waiting for a human decision" in result.message

    payload = json.loads((result.run_dir / "checkpoints" / f"{GATE}.json").read_text())["payload"]
    assert payload["label"] == "QUALITY CHECK 0 -- HUMAN CORRECTION"
    assert payload["reviewable_blocks"] == ["course_map", "course_scaffolding"]
    gate = payload["quality_check"]
    assert gate["id"] == GATE and gate["sha256"] == definition.sha256
    assert "2 retries" in gate["why_you_are_here"]
    assert [f["criterion_id"] for f in gate["findings"]] == ["EG0-C4"]
    assert gate["findings"][0]["passed"] is False

    on_disk = _gate_file(result)
    assert on_disk["awaiting_human"] is True
    assert len(on_disk["attempts"]) == 3


def test_a_resumed_halt_is_not_re_judged_and_the_human_edit_settles_it(
    course_job, engine_factory, definition
):
    failing = _verdict(definition, failing=("EG0-C4",))
    judge = ScriptedJudge(failing, failing, failing)
    reviewer = Reviewer({OUTLINE_REVIEW: [_approve()], REVIEW: [_approve(), _approve(), _approve()]})
    engine = engine_factory(course_job, approvals=reviewer, quality_checker=judge)
    halted = engine.start(course_job)
    assert halted.status == STATUS_HALTED and halted.halted_at == GATE
    assert len(judge.calls) == 3

    # Resume with no decision queued: still waiting, still not re-judged.
    still = engine.resume(halted.run_id)
    assert still.status == STATUS_HALTED and still.halted_at == GATE
    assert len(judge.calls) == 3, "a gate waiting on a person is not re-run behind their back"

    edited = "# World Geography\n\nUnit 1 / Lesson 1: Maps and globes -- coherence stated."
    reviewer.queues[GATE] = [_approve(actor="elder-snow", course_map=edited)]
    done = engine.resume(halted.run_id)

    assert done.status == STATUS_COMPLETE
    assert len(judge.calls) == 3
    assert [(c["checkpoint"], c["status"]) for c in done.checkpoints][-1] == (GATE, "approved")

    store = _store(done)
    block = store.read_sentinels(AGENT_0)["course_map"]
    assert block.payload == edited
    assert block.approval.approved_by == "elder-snow"
    pair = json.loads(
        (done.run_dir / "stages" / AGENT_0 / "human_edits" / f"{GATE}.json").read_text()
    )
    assert pair["checkpoint"] == GATE
    assert pair["edited"]["course_map"]["payload"] == edited
    assert pair["original"]["course_map"]["payload"] != edited, (
        "the correction pair keeps both sides"
    )
    assert _gate_file(done)["awaiting_human"] is False
    assert store.record.stages[GATE].status == "passed"
    assert "quality_check_settled_by_human" in [e["event"] for e in store.record.history]


def test_a_human_edited_map_that_fails_the_judge_goes_straight_to_a_person(
    course_job, engine_factory, definition
):
    """Never discard a human correction: once the reviewer edited the map in
    place, a FAIL may not send it back to the model."""
    agent = FakeGenerator()
    judge = ScriptedJudge(_verdict(definition, failing=("EG0-C5",)))
    edited = "# World Geography\n\nUnit 1 / Lesson 1: Maps and globes."
    reviewer = Reviewer(
        {OUTLINE_REVIEW: [_approve()], REVIEW: [_approve(actor="sheryl", course_map=edited)]}
    )
    result = engine_factory(course_job, approvals=reviewer, agent=agent, quality_checker=judge).start(
        course_job
    )

    assert result.status == STATUS_HALTED
    assert result.halted_at == GATE
    stage_calls = [c for c in agent.calls if c.step_id == AGENT_0 and c.purpose == "stage"]
    assert len(stage_calls) == 1, "Agent 0 did not run again"
    assert len(judge.calls) == 1
    payload = json.loads((result.run_dir / "checkpoints" / f"{GATE}.json").read_text())["payload"]
    assert "human correction" in payload["quality_check"]["why_you_are_here"]
    assert _store(result).read_sentinels(AGENT_0)["course_map"].payload == edited
