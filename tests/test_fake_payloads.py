"""The mock run mode's block content: dispatch, claim windows, fallbacks.

`fake_payloads.py` is what the fake agent puts inside each sentinel block, and
`mock` is a production run mode -- `build_generator_runner` reaches it, so this ships
in the wheel. Three things are pinned here, none of them the wording of any one
block:

* **Dispatch.** `FakePayloads.payload` resolves four families of builder in a
  fixed order (commitment, option bank, assembled, written) and falls back to a
  stub in the declared shape. Each family is reached, and the two conditions
  that gate a family -- a commitment type, a `json` spec -- actually gate it.
* **The claim window.** Commitment terms are allocated in windows so no two
  sentinels in one run can claim the same prop, and a repair re-claims rather
  than inventing a second set. This is the subtlest thing in the module and the
  only part that is stateful.
* **The fallbacks.** An undeclared sentinel still returns something in its
  declared shape rather than raising.

The lane tests cover what the assembled page says; this file covers how the
composer picks a builder. No test here calls a model.
"""

from __future__ import annotations

import json

import pytest

from lesson_engine.fake_payloads import (
    _ASSEMBLED_BLOCKS,
    _FAKE_TERMS,
    _WRITTEN_BLOCKS,
    FakePayloads,
    PayloadRequest,
)
from lesson_engine.generators import GenerationRequest
from lesson_engine.sentinels import SentinelBlock, SentinelSpec


def _request(step_id: str = "stage-3-skill-3.2", **context: object) -> GenerationRequest:
    base: dict[str, object] = {"lesson_id": "L1", "phase": "1"}
    base.update(context)
    return GenerationRequest(step_id=step_id, context=base)


# ---- the structural type ------------------------------------------------


def test_agent_request_satisfies_payload_request() -> None:
    """The reason this module can sit below `agents` in the layering.

    `PayloadRequest` is a Protocol so the payload builders never import
    `GenerationRequest` back upward. That only holds if the real request still
    matches it, which nothing else checks.
    """
    assert isinstance(_request(), PayloadRequest)


# ---- dispatch -----------------------------------------------------------


def test_commitment_short_circuits_before_every_other_family() -> None:
    """A commitment payload stays a clean one-value-per-line list.

    `lesson_quiz_bank` has an option-bank builder and a `json` spec here, so
    anything but the commitment branch would return an object.
    """
    spec = SentinelSpec(name="lesson_quiz_bank", type="json", commitment_type="prop")
    out = FakePayloads().payload(spec, _request())

    lines = out.splitlines()
    assert lines and all(line in _FAKE_TERMS for line in lines)


def test_option_bank_renders_only_for_a_json_spec() -> None:
    """The `json` condition on the bank branch is load-bearing, not decoration."""
    request = _request()
    payloads = FakePayloads()

    rendered = payloads.payload(SentinelSpec(name="gospel_bridge_options", type="json"), request)
    data = json.loads(rendered)
    assert data["version"] == 1
    assert data["options"]

    text = payloads.payload(SentinelSpec(name="gospel_bridge_options", type="text"), request)
    assert text.startswith("## [fake:")


def test_apply_it_option_bank_carries_its_extra_keys() -> None:
    """`apply_it_option_bank` puts `learn_it_segments`, `faith_hooks`, `review_it`, and `project_shell` beside `options`."""
    out = FakePayloads().payload(
        SentinelSpec(name="apply_it_option_bank", type="json"),
        _request(step_id="stage-3-skill-3.1", phase="2"),
    )
    decoded = json.loads(out)
    assert len(decoded["options"]) == 19
    assert len(decoded["learn_it_segments"]) == 3
    assert decoded["project_shell"]


def test_lesson_quiz_bank_carries_h3_section_headings_and_dec_17_counts() -> None:
    payloads = FakePayloads()
    p2 = json.loads(
        payloads.payload(
            SentinelSpec(name="lesson_quiz_bank", type="json"),
            _request(step_id="stage-4-skill-4", phase="2"),
        )
    )
    p3 = json.loads(
        payloads.payload(
            SentinelSpec(name="lesson_quiz_bank", type="json"),
            _request(step_id="stage-4-skill-4", phase="3"),
        )
    )
    assert len(p2["options"]) == 10
    assert len(p3["options"]) == 16
    assert p2["band_heading"] == "### Research"
    assert p2["section_headings"] == [
        "### True / False",
        "### Multiple Choice",
        "### Matching",
        "### Sequencing",
    ]


def test_lesson_quiz_options_sentinel_renders_full_quiz_bank_and_extras() -> None:
    payloads = FakePayloads()
    p2 = json.loads(
        payloads.payload(
            SentinelSpec(name="lesson_quiz_options", type="json"),
            _request(step_id="stage-4-skill-4", phase="2"),
        )
    )
    p3 = json.loads(
        payloads.payload(
            SentinelSpec(name="lesson_quiz_options", type="json"),
            _request(step_id="stage-4-skill-4", phase="3"),
        )
    )
    assert len(p2["options"]) == 10
    assert len(p3["options"]) == 16
    assert p2["band_heading"] == "### Research"
    assert p2["section_headings"] == [
        "### True / False",
        "### Multiple Choice",
        "### Matching",
        "### Sequencing",
    ]


def test_stage_1_2_reason_relate_and_faith_hooks_payloads_align() -> None:
    payloads = FakePayloads()
    req = _request(step_id="stage-1-skill-1.2", phase="2")
    rr = payloads.payload(SentinelSpec(name="reason_and_relate", type="lesson"), req)
    hooks = payloads.payload(SentinelSpec(name="faith_hooks", type="lesson"), req)
    sources = json.loads(
        payloads.payload(SentinelSpec(name="reason_relate_sources", type="json"), req)
    )
    assert "# Reason & Relate" in rr
    assert "**Recommended Block:** DISCUSSION: Steadiness in Daily Practice" in hooks
    assert len(sources["sources"]) == 3


def test_assembled_block_copies_an_approved_input() -> None:
    """Assembled builders read `request.inputs`; written builders cannot.

    That asymmetry is why assembled is tried first, and preservation is the
    behaviour that would be lost silently if it were not.
    """
    approved = "- Check It\n  **NOTEBOOK**\n\n  **Prompt:** A sentence a reviewer approved and nothing generated."
    request = GenerationRequest(
        step_id="stage-5-skill-5",
        context={"lesson_id": "L1", "phase": "1"},
        inputs={"research_modules_final": SentinelBlock("research_modules_final", "lesson", approved)},
    )

    page = FakePayloads().payload(SentinelSpec(name="lms_lesson_page"), request)
    assert "A sentence a reviewer approved and nothing generated." in page


def test_no_name_is_both_assembled_and_written() -> None:
    """Keeps the documented dispatch order from mattering silently.

    Assembled wins over written today. A name landing in both tables would
    make that ordering the only thing deciding which builder runs, with
    nothing at the call site saying so.
    """
    assert not set(_ASSEMBLED_BLOCKS) & set(_WRITTEN_BLOCKS)


def test_assembled_cleanup_block_strips_option_identifiers() -> None:
    out = FakePayloads().payload(SentinelSpec(name="research_modules_final"), _request())
    assert "- Check It" in out
    assert "Option A" not in out


# ---- the claim window ---------------------------------------------------


def test_sentinels_in_one_run_never_claim_the_same_term() -> None:
    """The invariant the windows exist for.

    Each sentinel takes two or three terms, so three of them stay inside one
    pass of the 12-term vocabulary -- the range the claim is actually made
    over. Drawing at random made two stages claiming the identical prop a coin
    flip, which switched the ledger's duplicate path on and off with inputs
    that have nothing to do with commitments.
    """
    payloads = FakePayloads()
    request = _request()
    spec = SentinelSpec(name="props", commitment_type="prop")

    claimed: list[str] = []
    for step in ("stage-1-skill-1", "stage-2-skill-2", "stage-3-skill-3.1"):
        out = payloads.payload(spec, _request(step_id=step))
        claimed += out.splitlines()

    assert len(claimed) == len(set(claimed))
    assert 0 < len(claimed) <= len(_FAKE_TERMS)
    assert payloads.payload(spec, request).splitlines()  # unchanged by the loop


def test_a_repair_reclaims_what_the_block_already_claimed() -> None:
    """The key is the stage and the sentinel, so a second pass is not a second claim."""
    payloads = FakePayloads()
    spec = SentinelSpec(name="props", commitment_type="prop")
    request = _request()

    first = payloads.payload(spec, request)
    second = payloads.payload(spec, request)
    assert first == second


def test_two_runs_are_independent() -> None:
    """The cursor spans one fake agent, not the process."""
    spec = SentinelSpec(name="props", commitment_type="prop")
    request = _request()
    assert FakePayloads().payload(spec, request) == FakePayloads().payload(spec, request)


# ---- fallbacks ----------------------------------------------------------


@pytest.mark.parametrize("sentinel_type", ["json", "text"])
def test_an_undeclared_sentinel_still_returns_its_declared_shape(sentinel_type: str) -> None:
    out = FakePayloads().payload(
        SentinelSpec(name="nothing_builds_this", type=sentinel_type, description="a description"),
        _request(),
    )

    if sentinel_type == "json":
        stub = json.loads(out)
        assert stub["sentinel"] == "nothing_builds_this"
        assert stub["stage"] == "stage-3-skill-3.2"
        assert stub["items"] == []
    else:
        assert out.startswith("## [fake:stage-3-skill-3.2] nothing_builds_this for L1")
        assert "a description" in out


def test_the_text_stub_names_the_missing_description() -> None:
    out = FakePayloads().payload(SentinelSpec(name="undeclared"), _request())
    assert "no description declared in the registry" in out
