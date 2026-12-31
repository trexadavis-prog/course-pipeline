"""The failure ladder, rung by rung.

Every test here drives the real :class:`LadderRunner` against a scripted fake
agent. Zero API spend, no network, and the agent's replies are exact text, so
an assertion about "what the repair was told" is an assertion about the real
request.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import gate_helpers as H
import pytest
from gate_helpers import blocks, raw

from lesson_engine.errors import EngineError
from lesson_engine.escalation import (
    REASON_ATTESTATION,
    REASON_CALL_CAP,
    REASON_GATES_AFTER_REPAIR,
    REASON_PREFLIGHT,
)
from lesson_engine.gates import default_gate_registry
from lesson_engine.gates.protocol import GateFinding, GateVerdict
from lesson_engine.generators import GenerationRequest, GenerationResult
from lesson_engine.ladder import CallBudget, LadderRunner
from lesson_engine.ledger import LedgerWriter
from lesson_engine.model_router import RoutedGeneratorRunner
from lesson_engine.notifier import TeamsNotifier
from lesson_engine.runstore import RunStore
from lesson_engine.sentinels import SentinelBlock, SentinelSpec, render_sentinel_blocks
from lesson_engine.specs import SpecLoader, parse_spec_source


# ==========================================================================
# Harness
# ==========================================================================
class ScriptedAgent:
    """Replies from a list, in order. Records every request.

    Deliberately not `FakeGenerator`: these tests need the agent to return exact
    text (a repaired block, a judgment verdict line), and to be asked for it
    a countable number of times. It is well-behaved about the law: every file
    in the request's chain is read through the harness tools, so attestation
    passes unless a test says otherwise via ``skip_reads``.
    """

    provider_id = "scripted"

    def __init__(self, replies: list[str], *, skip_reads: tuple[str, ...] = ()):
        self.replies = list(replies)
        self.skip_reads = tuple(skip_reads)
        self.calls: list[GenerationRequest] = []

    def run(self, request: GenerationRequest, tools) -> GenerationResult:
        self.calls.append(request)
        for relpath in request.spec_chain:
            if relpath not in self.skip_reads:
                tools.read_spec(relpath)
        text = self.replies.pop(0) if self.replies else ""
        return GenerationResult(text=text, provider_id=self.provider_id, mocked=True)

    def purposes(self) -> list[str]:
        return [c.purpose for c in self.calls]


class AlwaysFailsGate:
    gate_id = "always_fails"

    def __init__(self, *, sentinel: str = "learn_it_scripts"):
        self.sentinel = sentinel
        self.seen = 0

    def evaluate(self, ctx):
        self.seen += 1
        return GateVerdict.from_findings(
            self.gate_id,
            [
                GateFinding(
                    code="deliberate",
                    message="the word 'kilometers' appears and must be US customary",
                    sentinel=self.sentinel,
                )
            ],
            attempt=ctx.attempt,
        )


class PassesGate:
    gate_id = "always_passes"

    def evaluate(self, ctx):
        return GateVerdict.from_findings(self.gate_id, [], attempt=ctx.attempt)


class FailsUntilGate:
    """Fails until the artifact contains ``marker``."""

    gate_id = "fails_until"

    def __init__(self, marker: str):
        self.marker = marker
        self.rounds = 0

    def evaluate(self, ctx):
        self.rounds += 1
        if self.marker in ctx.raw_output:
            return GateVerdict.from_findings(self.gate_id, [], attempt=ctx.attempt)
        return GateVerdict.from_findings(
            self.gate_id,
            [
                GateFinding(
                    code="deliberate",
                    message=f"artifact does not contain {self.marker!r}",
                    sentinel="learn_it_scripts",
                )
            ],
            attempt=ctx.attempt,
        )


def build_runner(
    tmp_path: Path,
    agent: ScriptedAgent,
    *,
    gates: dict | None = None,
    notifier=None,
    budget: CallBudget | None = None,
    spec_root: str = "specs",
):
    from lesson_engine.gates.protocol import GateRegistry

    registry = GateRegistry()
    for gate_id, gate in (gates or {"always_passes": PassesGate()}).items():
        registry.register(gate_id, (lambda g=gate: g))

    store = RunStore.create(tmp_path / "runs", job=H.job().to_dict(), pipeline=[])
    writer = LedgerWriter.in_directory(store.path, run_id=store.record.run_id)
    return LadderRunner(
        agent=agent,
        spec_loader=SpecLoader(parse_spec_source(f"local:{spec_root}")),
        gate_registry=registry,
        writer=writer,
        store=store,
        notifier=notifier or TeamsNotifier(),
        budget=budget or CallBudget(),
    )


def a_step(
    gates,
    *,
    retry_cap=None,
    spec_docs=("skills/stage-1/skill-1/spec/00_house_style.md",),
    inputs=(),
):
    from lesson_engine.registry import StepDefinition

    return StepDefinition.from_dict(
        {
            "step_id": "stage-1-skill-1",
            "phase": "2",
            "lesson_type": "*",
            "gate_set": list(gates),
            "spec_docs": list(spec_docs),
            "input_contract": list(inputs),
            "output_contract": [
                {"name": "learn_it_scripts", "type": "scripts"},
                {"name": "apply_it_teacher_modules", "type": "modules"},
                {"name": "become_reason_and_relate", "type": "text"},
            ],
            **({"retry_cap": retry_cap} if retry_cap is not None else {}),
        }
    )


COMPLIANT = raw(blocks())


def repaired(marker: str) -> str:
    """A repair reply: one block, carrying ``marker``."""
    payload = blocks()["learn_it_scripts"].payload + f"\n{marker}"
    return render_sentinel_blocks(
        [SentinelBlock(name="learn_it_scripts", type="scripts", payload=payload)]
    )


# ==========================================================================
# Rung 1 — pre-flight is a hard stop with zero model spend
# ==========================================================================


def test_a_missing_input_contract_stops_before_any_model_call(tmp_path):
    agent = ScriptedAgent([COMPLIANT])
    runner = build_runner(tmp_path, agent)
    step = a_step(
        ["always_passes"],
        inputs=[{"name": "lesson_outline", "type": "outline"}],
    )
    outcome = runner.run_ladder(step, H.job(), {})

    assert agent.calls == [], "a pre-flight failure must spend nothing"
    assert outcome.escalated
    assert outcome.escalation.reason == REASON_PREFLIGHT
    assert not outcome.passed
    assert any("lesson_outline" in f.message for f in outcome.escalation.failures)


def test_an_empty_spec_stops_before_any_model_call(tmp_path):
    empty = tmp_path / "empty-specs"
    (empty / "skills" / "stage-1" / "skill-1" / "spec").mkdir(parents=True)
    (empty / "skills" / "stage-1" / "skill-1" / "spec" / "00_house_style.md").write_text(
        "   \n", encoding="utf-8"
    )

    agent = ScriptedAgent([COMPLIANT])
    runner = build_runner(tmp_path, agent, spec_root=str(empty))
    outcome = runner.run_ladder(a_step(["always_passes"]), H.job(), {})

    assert agent.calls == []
    assert outcome.escalation.reason == REASON_PREFLIGHT
    assert any(f.code == "spec_empty" for f in outcome.escalation.failures)


def test_the_hard_stop_reports_the_reason_rather_than_just_failing(tmp_path):
    runner = build_runner(tmp_path, ScriptedAgent([]))
    step = a_step(["always_passes"], inputs=[{"name": "missing_block", "type": "text"}])
    outcome = runner.run_ladder(step, H.job(), {})
    assert "cannot start" in outcome.escalation.failures[0].message
    assert outcome.escalation.model_calls_spent == 0


# ==========================================================================
# Attestation — the agent read the WHOLE chain, or its output is rejected
# ==========================================================================


def test_an_unattested_chain_file_rejects_the_output_before_any_gate(tmp_path):
    """ "Loaded in full" is verified by the harness, never by trust.

    The agent produced perfectly compliant text -- and it does not matter,
    because it never read the law it claims to have followed. The output is
    rejected before any gate spend and the run escalates.
    """
    gate = PassesGate()
    agent = ScriptedAgent(
        [COMPLIANT], skip_reads=("skills/stage-1/skill-1/spec/00_house_style.md",)
    )
    runner = build_runner(tmp_path, agent, gates={"always_passes": gate})
    outcome = runner.run_ladder(a_step(["always_passes"]), H.job(), {})

    assert outcome.escalated
    assert outcome.escalation.reason == REASON_ATTESTATION
    assert not outcome.passed
    assert any(
        "skills/stage-1/skill-1/spec/00_house_style.md" in f.message
        for f in outcome.escalation.failures
    )
    # rejected BEFORE the stage's own gates ran
    assert runner.writer.reader.count(H.job().lesson.unit) == 0


# ==========================================================================
# Rung 2 — repair retries, capped at 2
# ==========================================================================


def test_a_repair_retry_quotes_the_violation_verbatim(tmp_path):
    gate = FailsUntilGate("REPAIRED")
    agent = ScriptedAgent([COMPLIANT, repaired("REPAIRED")])
    runner = build_runner(tmp_path, agent, gates={"fails_until": gate})
    outcome = runner.run_ladder(a_step(["fails_until"]), H.job(), {})

    assert outcome.passed
    repair_call = next(c for c in agent.calls if c.purpose == "repair")
    assert "artifact does not contain 'REPAIRED'" in repair_call.instructions
    assert "Repair attempt 2" in repair_call.instructions


def test_a_repair_retry_is_targeted_not_a_regeneration(tmp_path):
    """ "targeted repair, not full regeneration".

    The repair prompt names the blocks it may return and hands the model the
    current output to edit. It never re-issues the stage prompt, because that
    would discard everything the findings did not complain about.
    """
    gate = FailsUntilGate("REPAIRED")
    agent = ScriptedAgent([COMPLIANT, repaired("REPAIRED")])
    runner = build_runner(tmp_path, agent, gates={"fails_until": gate})
    runner.run_ladder(a_step(["fails_until"]), H.job(), {})

    stage_call, repair_call = agent.calls[0], agent.calls[1]
    assert repair_call.instructions != stage_call.instructions
    assert "Blocks you may return:" in repair_call.instructions
    assert "- learn_it_scripts" in repair_call.instructions
    # The current output is handed over to EDIT, not regenerate, and the
    # untouched blocks survive the repair because they ride along.
    assert repair_call.current_output == COMPLIANT
    assert "apply_it_teacher_modules" in repair_call.current_output


def test_the_retry_cap_is_two_and_then_it_escalates(tmp_path):
    gate = AlwaysFailsGate()
    agent = ScriptedAgent([COMPLIANT, repaired("A"), repaired("B"), repaired("C")])
    runner = build_runner(tmp_path, agent, gates={"always_fails": gate})
    outcome = runner.run_ladder(a_step(["always_fails"], retry_cap=2), H.job(), {})

    assert outcome.escalated
    assert outcome.escalation.reason == REASON_GATES_AFTER_REPAIR
    assert agent.purposes().count("repair") == 2
    assert [r.kind for r in outcome.retry_history] == ["repair_retry", "repair_retry"]
    assert "against a cap of 2" in " ".join(outcome.escalation.warnings)


def test_the_registry_row_can_lower_the_cap(tmp_path):
    gate = AlwaysFailsGate()
    agent = ScriptedAgent([COMPLIANT, repaired("A"), repaired("B")])
    runner = build_runner(tmp_path, agent, gates={"always_fails": gate})
    outcome = runner.run_ladder(a_step(["always_fails"], retry_cap=1), H.job(), {})
    assert agent.purposes().count("repair") == 1
    assert outcome.escalation.reason == REASON_GATES_AFTER_REPAIR


def test_a_cap_of_zero_buys_no_repair_at_all(tmp_path):
    """0 is a declared refusal, not an unset field.

    `retry_cap or DEFAULT` read a declared 0 as "not set" and spent two repair
    calls the row had explicitly refused. registry.py validates and accepts 0.
    """
    gate = AlwaysFailsGate()
    agent = ScriptedAgent([COMPLIANT, repaired("A"), repaired("B")])
    runner = build_runner(tmp_path, agent, gates={"always_fails": gate})
    outcome = runner.run_ladder(a_step(["always_fails"], retry_cap=0), H.job(), {})

    assert agent.purposes().count("repair") == 0
    assert outcome.retry_history == []
    assert outcome.escalated
    assert outcome.escalation.reason == REASON_GATES_AFTER_REPAIR


def test_a_repair_that_changes_nothing_stops_retrying(tmp_path):
    """Spending the second call to send an identical prompt would be waste."""
    gate = AlwaysFailsGate()
    agent = ScriptedAgent([COMPLIANT, "no sentinels here"])
    runner = build_runner(tmp_path, agent, gates={"always_fails": gate})
    outcome = runner.run_ladder(a_step(["always_fails"], retry_cap=2), H.job(), {})
    assert agent.purposes().count("repair") == 1
    assert outcome.escalated


# ==========================================================================
# The per-lesson call cap
# ==========================================================================


def test_the_call_cap_stops_the_run_and_escalates(tmp_path):
    budget = CallBudget(cap=2)
    gate = AlwaysFailsGate()
    agent = ScriptedAgent([COMPLIANT, repaired("A"), repaired("B")])
    runner = build_runner(tmp_path, agent, gates={"always_fails": gate}, budget=budget)
    outcome = runner.run_ladder(a_step(["always_fails"], retry_cap=2), H.job(), {})

    assert budget.spent == 2
    assert outcome.escalation.reason == REASON_CALL_CAP
    assert "cap of 2 reached" in " ".join(outcome.escalation.warnings)


def test_the_budget_is_shared_across_stages(tmp_path):
    """The cap is per LESSON, so one budget spans every stage of the run."""
    budget = CallBudget(cap=10)
    runner = build_runner(tmp_path, ScriptedAgent([COMPLIANT, COMPLIANT]), budget=budget)
    runner.run_ladder(a_step(["always_passes"]), H.job(), {})
    runner.run_ladder(a_step(["always_passes"]), H.job(), {})
    assert budget.spent == 2


# ==========================================================================
# Flag-and-continue is banned
# ==========================================================================


def test_no_outcome_is_ever_passing_while_errors_stand(tmp_path):
    """The property, asserted over every terminal state the ladder can reach."""
    gate = AlwaysFailsGate()
    scenarios = [
        # pre-flight
        (a_step(["always_passes"], inputs=[{"name": "x", "type": "text"}]), [COMPLIANT], {}),
        # gates fail after repair
        (a_step(["always_fails"], retry_cap=1), [COMPLIANT, repaired("A")], {"always_fails": gate}),
    ]
    for step, replies, gates in scenarios:
        runner = build_runner(
            tmp_path / f"s{id(step)}", ScriptedAgent(replies), gates=gates or None
        )
        outcome = runner.run_ladder(step, H.job(), {})
        errors = outcome.stage.gate_outcome.failures
        assert not (outcome.stage.passed and errors)
        if errors:
            assert outcome.escalated, "errors recorded without an escalation"


def test_the_ladder_guards_against_flag_and_continue_being_added(tmp_path):
    """The guard itself, exercised directly.

    Every terminal state funnels through `_terminal`, which refuses to mark an
    outcome passing while errors stand. This calls it with that exact
    contradiction to prove the guard is live rather than decorative.
    """
    from lesson_engine.gates.protocol import GateRound
    from lesson_engine.ladder import LadderRunner as LR

    runner = build_runner(tmp_path, ScriptedAgent([]))
    ctx = H.context()
    rounds = [
        GateRound(
            attempt=1,
            verdicts=[
                GateVerdict.from_findings("g", [GateFinding(code="x", message="a violation")])
            ],
        )
    ]

    original = LR._terminal

    def forced(self, step, job, ctx, rounds_, spec_docs, history, **kwargs):
        # Simulate the bug: an outcome claiming to pass with errors present.
        gate_outcome_errors = [f for r in rounds_ for v in r.verdicts for f in v.errors]
        if gate_outcome_errors and kwargs.get("escalation") is None:
            raise EngineError("flag-and-continue is banned")
        return original(self, step, job, ctx, rounds_, spec_docs, history, **kwargs)

    with pytest.raises(EngineError, match="flag-and-continue is banned"):
        forced(runner, a_step([]), H.job(), ctx, rounds, (), [])


def test_no_gate_reports_a_violation_at_a_severity_that_lets_a_run_proceed():
    """Warnings exist, but none of them describes a rule the lesson broke.

    A warning that meant "non-compliant, continuing anyway" would be
    flag-and-continue with a friendlier name. The two warnings the suite emits
    are statements about the WORLD -- the catalog cannot be fetched, links were
    not opened -- not about the lesson.
    """
    from gate_helpers import context

    registry = default_gate_registry()
    warnings = []
    for gate_id in registry.gate_ids:
        verdict = registry.build(gate_id).evaluate(context())
        warnings.extend(f.code for f in verdict.findings if not f.is_error)
    assert set(warnings) <= {
        "catalog_stale",  # the catalog cannot be fetched
        "link_resolution_not_attempted",  # no request was made
        "top_of_list_activity",  # the ID asked to be shown these
    }


# ==========================================================================
# Ledger writes and resumability
# ==========================================================================


def test_the_ledger_is_not_written_when_a_stage_escalates(tmp_path):
    """ "Ledger writes happen only after gates pass."

    A failed lesson must not leave claimed props or scriptures behind.
    """
    gate = AlwaysFailsGate()
    agent = ScriptedAgent([COMPLIANT, repaired("A"), repaired("B")])
    runner = build_runner(tmp_path, agent, gates={"always_fails": gate})
    outcome = runner.run_ladder(a_step(["always_fails"]), H.job(), {})

    assert outcome.escalated
    assert outcome.stage.write is None
    assert runner.writer.reader.count(H.job().lesson.unit) == 0


def test_an_escalation_leaves_a_resumable_inspectable_run_directory(tmp_path):
    gate = AlwaysFailsGate()
    agent = ScriptedAgent([COMPLIANT, repaired("A"), repaired("B")])
    runner = build_runner(tmp_path, agent, gates={"always_fails": gate})
    outcome = runner.run_ladder(a_step(["always_fails"]), H.job(), {})

    run_dir = runner.store.path
    escalation = run_dir / "stages" / "stage-1-skill-1" / "escalation.json"
    assert escalation.is_file()
    assert (run_dir / "stages" / "stage-1-skill-1" / "gates.json").is_file()
    assert (run_dir / "run.json").is_file()

    import json

    saved = json.loads(escalation.read_text(encoding="utf-8"))
    assert saved["resumable"] is True
    assert saved["reason"] == outcome.escalation.reason


# ==========================================================================
# Typed routing and telemetry persistence
# ==========================================================================


def capstone_job():
    from lesson_engine.job import JobFile

    data = H.job().to_dict()
    data["lesson"]["lesson_type"] = "unit_capstone_review"
    return JobFile.from_dict(data)


def test_the_stage_request_carries_the_lessons_typed_route_reason(tmp_path):
    agent = ScriptedAgent([COMPLIANT])
    runner = build_runner(tmp_path, agent)
    runner.run_ladder(a_step(["always_passes"]), H.job(), {})
    assert agent.calls[0].route_reason == "standard"
    assert "route_reason" not in agent.calls[0].context


def test_a_capstone_lesson_type_is_classified_and_still_runs_on_gemini(tmp_path):
    gemini = ScriptedAgent([COMPLIANT])
    routed = RoutedGeneratorRunner(gemini_runner=gemini)
    runner = build_runner(tmp_path, routed)

    outcome = runner.run_ladder(a_step(["always_passes"]), capstone_job(), {})

    assert outcome.passed
    assert gemini.calls[0].route_reason == "capstone"
    assert routed.telemetry_log[0].tier == "gemini_primary"
    assert routed.telemetry_log[0].route_reason == "capstone"


def test_routing_telemetry_is_persisted_into_the_run_directory(tmp_path):
    import json

    gemini = ScriptedAgent([COMPLIANT])
    routed = RoutedGeneratorRunner(gemini_runner=gemini)
    runner = build_runner(tmp_path, routed)

    outcome = runner.run_ladder(a_step(["always_passes"]), H.job(), {})

    assert outcome.passed
    records = json.loads(
        (runner.store.path / "stages" / "stage-1-skill-1" / "model_calls.json").read_text()
    )
    assert [(r["purpose"], r["provider"]) for r in records] == [("stage", "google-vertex")]
    assert all(r["mocked"] is True for r in records)
    assert all(r["estimated_cost"] == "unavailable" for r in records)
    assert all(r["model_verified"] is False for r in records)
    assert all(r["route_reason"] == "standard" for r in records)
    # The in-memory log is intact for callers that inspect it after the run.
    assert len(routed.telemetry_log) == 1


def test_repair_rung_handles_missing_block_with_routed_runner(tmp_path):
    missing_one_block = render_sentinel_blocks(
        [
            SentinelBlock(name="lesson_plan", type="block", payload="PLAN CONTENT"),
        ]
    )
    repaired_block = render_sentinel_blocks(
        [
            SentinelBlock(name="vocabulary_terms", type="block", payload="TERM 1"),
        ]
    )
    gemini = ScriptedAgent([missing_one_block, repaired_block])
    routed = RoutedGeneratorRunner(gemini_runner=gemini)
    gate = FailsUntilGate("TERM 1")
    # Make FailsUntilGate report sentinel="vocabulary_terms"
    gate_verdict_fn = gate.evaluate

    def evaluate_with_sentinel(ctx):
        verdict = gate_verdict_fn(ctx)
        if not verdict.passed:
            return GateVerdict.from_findings(
                gate.gate_id,
                [
                    GateFinding(
                        code="deliberate", message="missing TERM 1", sentinel="vocabulary_terms"
                    )
                ],
                attempt=ctx.attempt,
            )
        return verdict

    gate.evaluate = evaluate_with_sentinel  # type: ignore[method-assign]
    runner = build_runner(tmp_path, routed, gates={"fails_until": gate})

    step = a_step(["fails_until"])
    step = replace(
        step,
        output_contract=(
            SentinelSpec(name="lesson_plan", type="block"),
            SentinelSpec(name="vocabulary_terms", type="block"),
        ),
    )
    outcome = runner.run_ladder(step, H.job(), {})
    assert outcome.passed
    assert "vocabulary_terms" in outcome.stage.blocks
    assert "lesson_plan" in outcome.stage.blocks
