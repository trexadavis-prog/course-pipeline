"""Skill-folder resolution: registry row -> spec chain, with override precedence."""

from __future__ import annotations

import pytest

from lesson_engine.gates.preflight import SpecPresenceGate
from lesson_engine.gates.protocol import GateContext
from lesson_engine.generators import FakeGenerator
from lesson_engine.registry import StepDefinition
from lesson_engine.skillchain import resolve_spec_chain
from lesson_engine.specs import LocalSpecSource


def skill_step(**overrides) -> StepDefinition:
    data = {
        "step_id": "draft",
        "skill": "skills/draft",
        "output_contract": [{"name": "lesson_draft", "type": "lesson"}],
    }
    data.update(overrides)
    return StepDefinition.from_dict(data)


@pytest.fixture
def skills_root(tmp_path):
    """A fixture skill folder. Prompt A ships resolution logic and fixtures
    ONLY -- no real skill content is authored here."""
    root = tmp_path / "specroot"
    draft = root / "skills" / "draft"
    (draft / "spec").mkdir(parents=True)
    (draft / "SKILL.md").write_text("# draft skill (fixture)", encoding="utf-8")
    (draft / "spec" / "b_second_law.md").write_text("second law", encoding="utf-8")
    (draft / "spec" / "a_first_law.md").write_text("first law", encoding="utf-8")
    (draft / "P3.md").write_text("phase 3 override", encoding="utf-8")
    (draft / "capstone.md").write_text("capstone override", encoding="utf-8")
    (draft / "golden").mkdir()
    (draft / "golden" / "example.md").write_text("golden artifact", encoding="utf-8")
    return root


def test_the_chain_is_entry_law_then_overrides_in_precedence_order(skills_root):
    chain = resolve_spec_chain(
        skill_step(), LocalSpecSource(skills_root), phase="3", lesson_type="capstone"
    )
    assert chain == (
        "skills/draft/SKILL.md",
        "skills/draft/spec/a_first_law.md",
        "skills/draft/spec/b_second_law.md",
        "skills/draft/P3.md",
        "skills/draft/capstone.md",
    )


def test_absent_overrides_simply_do_not_join_the_chain(skills_root):
    chain = resolve_spec_chain(
        skill_step(), LocalSpecSource(skills_root), phase="1", lesson_type="standard"
    )
    assert chain == (
        "skills/draft/SKILL.md",
        "skills/draft/spec/a_first_law.md",
        "skills/draft/spec/b_second_law.md",
    )


def test_golden_artifacts_are_never_part_of_the_chain(skills_root):
    chain = resolve_spec_chain(
        skill_step(), LocalSpecSource(skills_root), phase="3", lesson_type="capstone"
    )
    assert not any("golden" in relpath for relpath in chain)


def test_a_folder_without_a_skill_md_still_resolves_the_law(skills_root):
    """Pivot Prompt C creates folders WITHOUT a SKILL.md (entry points are
    distilled later from the fixed-point run); the law must still resolve."""
    (skills_root / "skills" / "draft" / "SKILL.md").unlink()
    chain = resolve_spec_chain(
        skill_step(), LocalSpecSource(skills_root), phase="1", lesson_type="standard"
    )
    assert chain == (
        "skills/draft/spec/a_first_law.md",
        "skills/draft/spec/b_second_law.md",
    )


def test_a_row_without_a_skill_keeps_its_explicit_spec_docs(skills_root):
    step = skill_step(skill=None, spec_docs=["stages/draft.md"])
    chain = resolve_spec_chain(
        step, LocalSpecSource(skills_root), phase="1", lesson_type="standard"
    )
    assert chain == ("stages/draft.md",)


def test_an_empty_skill_folder_is_a_hard_stop_not_a_silent_pass(tmp_path):
    """A skill folder that resolves to nothing means the stage would generate
    governed by nothing. The pre-flight spec gate refuses."""
    root = tmp_path / "specroot"
    (root / "skills" / "draft").mkdir(parents=True)
    step = skill_step()
    chain = resolve_spec_chain(step, LocalSpecSource(root), phase="1", lesson_type="standard")
    assert chain == ()

    ctx = GateContext(
        step_id="draft",
        step=step,
        job=None,
        raw_output="",
        blocks={},
        spec_docs=(),
        spec_chain=chain,
    )
    verdict = SpecPresenceGate().evaluate(ctx)
    assert not verdict.passed
    assert [f.code for f in verdict.errors] == ["skill_chain_empty"]


def test_the_runner_resolves_a_skill_row_end_to_end(tmp_path, skills_root, job):
    """A registry row routing to a skill folder runs through the real
    StepRunner: chain resolved, served through the tools, attested, stamped."""
    from lesson_engine.gates import default_gate_registry
    from lesson_engine.ledger import LedgerWriter
    from lesson_engine.runner import StepRunner
    from lesson_engine.runstore import RunStore
    from lesson_engine.specs import SpecLoader

    store = RunStore.create(tmp_path / "runs", job=job.to_dict())
    writer = LedgerWriter(tmp_path / "ledger.sqlite3", run_id=store.record.run_id)
    runner = StepRunner(
        agent=FakeGenerator(),
        spec_loader=SpecLoader(LocalSpecSource(skills_root)),
        gate_registry=default_gate_registry(),
        writer=writer,
        store=store,
    )
    step = skill_step(gates=["structural_sentinels"])
    outcome = runner.run(step, job, {})

    assert outcome.passed
    assert outcome.spec_chain == (
        "skills/draft/SKILL.md",
        "skills/draft/spec/a_first_law.md",
        "skills/draft/spec/b_second_law.md",
    )
    stamped = store.record.stages["draft"].spec_files
    assert set(stamped) == set(outcome.spec_chain)


def test_skipping_an_override_file_fails_attestation_even_if_spec_was_read(
    tmp_path, skills_root, job
):
    """Override files carry judgment rules and are part of the law. Reading
    spec/ in full does not excuse skipping P<phase>.md."""
    from lesson_engine.gates import default_gate_registry
    from lesson_engine.ledger import LedgerWriter
    from lesson_engine.runner import ATTESTATION_GATE_ID, StepRunner
    from lesson_engine.runstore import RunStore
    from lesson_engine.specs import SpecLoader

    job3 = job.__class__.from_dict(
        {**job.to_dict(), "lesson": {**job.to_dict()["lesson"], "phase": "3"}}
    )
    store = RunStore.create(tmp_path / "runs", job=job3.to_dict())
    writer = LedgerWriter(tmp_path / "ledger.sqlite3", run_id=store.record.run_id)
    runner = StepRunner(
        agent=FakeGenerator(skip_reads={"draft": ["skills/draft/P3.md"]}),
        spec_loader=SpecLoader(LocalSpecSource(skills_root)),
        gate_registry=default_gate_registry(),
        writer=writer,
        store=store,
    )
    outcome = runner.run(skill_step(gates=["structural_sentinels"]), job3, {})

    assert not outcome.passed
    verdict = outcome.gate_outcome.rounds[0].verdicts[0]
    assert verdict.gate_id == ATTESTATION_GATE_ID
    assert "skills/draft/P3.md" in verdict.errors[0].message
