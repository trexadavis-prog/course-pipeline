"""Producer and consumer contracts across the 2027-28 Step 0-5 pipelines connect by type."""

from pathlib import Path

import pytest

from lesson_engine.registry import StepRegistry

REGISTRY = Path(__file__).resolve().parent.parent / "registry"
PHASE = "core"
LESSON_TYPE = "standard"

#: (producer, block, consumers) for every block one stage hands another.
HAND_OFFS = (
    (
        "stage-1-skill-1",
        "learn_it_script",
        (
            "stage-1-skill-1.2",
            "stage-2-skill-2",
            "stage-3-skill-3.1",
            "stage-3-skill-3.2",
            "stage-4-skill-4",
            "stage-5-skill-5",
        ),
    ),
    ("stage-1-skill-1.2", "reason_relate_teacher_script", ("stage-2-skill-2",)),
    ("stage-1-skill-1.2", "reason_and_relate", ("stage-5-skill-5",)),
    ("stage-1-skill-1.2", "faith_hooks", ("stage-3-skill-3.1", "stage-3-skill-3.2", "stage-5-skill-5")),
    ("stage-2-skill-2", "props_page", ("stage-5-skill-5",)),
    ("stage-2-skill-2", "scripts_page", ("stage-3-skill-3.1", "stage-5-skill-5")),
    ("stage-3-skill-3.2", "research_modules_final", ("stage-5-skill-5",)),
    ("stage-3-skill-3.2", "materials_module", ("stage-5-skill-5",)),
    ("stage-5-skill-5", "lms_lesson_page", ("emit",)),
    ("stage-5-skill-5", "lms_record_manifest", ("emit",)),
)

#: Blocks a CHECKPOINT writes from a stage's option bank, and who reads them.
SELECTIONS = (
    ("stage-1-skill-1", "gospel_bridge_options", "gospel_bridge_selected", ("stage-1-skill-1.2",)),
    (
        "stage-1-skill-1",
        "break_proposals",
        "breaks_selected",
        ("stage-2-skill-2", "stage-3-skill-3.1"),
    ),
    (
        "stage-3-skill-3.1",
        "apply_it_option_bank",
        "apply_it_options_selected",
        ("stage-3-skill-3.2",),
    ),
    ("stage-4-skill-4", "lesson_quiz_bank", "lesson_quiz_selected", ("stage-5-skill-5",)),
)


@pytest.fixture(scope="module")
def registry():
    return StepRegistry.load(REGISTRY)


def lookup(registry, slug):
    return registry.lookup(slug, PHASE, LESSON_TYPE)


@pytest.mark.parametrize(("producer", "block", "consumers"), HAND_OFFS)
def test_every_hand_off_agrees_on_the_blocks_type(registry, producer, block, consumers):
    produced = lookup(registry, producer).output_contract.spec_for(block)
    for consumer in consumers:
        consumed = lookup(registry, consumer).input_contract.spec_for(block)
        assert consumed.type == produced.type, (producer, block, consumer)


@pytest.mark.parametrize(("producer", "bank", "selected", "consumers"), SELECTIONS)
def test_every_selection_is_read_as_the_type_of_the_bank_it_came_from(
    registry, producer, bank, selected, consumers
):
    bank_spec = lookup(registry, producer).output_contract.spec_for(bank)
    assert bank_spec.type == "json", (producer, bank)
    for consumer in consumers:
        consumed = lookup(registry, consumer).input_contract.spec_for(selected)
        assert consumed.type == bank_spec.type, (bank, selected, consumer)


def test_the_script_is_the_one_durable_block_every_stage_reads(registry):
    script = lookup(registry, "stage-1-skill-1").output_contract.spec_for("learn_it_script")
    assert script.type == "script"
    assert script.durable is True


def test_every_declared_input_has_a_producer(registry):
    produced = {
        name for slug in registry.step_ids for name in lookup(registry, slug).output_contract.names
    }
    selected = {row[2] for row in SELECTIONS}
    delivered = {
        name
        for pipe in registry.pipelines.values()
        for entry in pipe.steps
        if entry.is_external
        for name in entry.delivers
    }
    for slug in registry.step_ids:
        for name in lookup(registry, slug).input_contract.names:
            assert name in produced | selected | delivered, (slug, name)
