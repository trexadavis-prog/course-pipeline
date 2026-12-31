"""The rejected-content-leak gate, exercised directly.

A reviewer's rejection has to hold downstream. The gate reads the run's
registers (what was rejected, at which checkpoint), exempts sentences the
rejected option shares with a *selected* one, and fails any output block that
carries a rejected sentence of six or more words. It must also stay quiet when
the run has no registers, or when the bank a register names is gone or is not
a bank at all -- those are not leaks.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

from gate_helpers import context

from lesson_engine.gates.rejected_leak import RejectedContentLeakGate, sentences_of
from lesson_engine.sentinels import SentinelBlock

REJECTED = "The pioneers crossed the plains with handcarts and faith in every step."
KEPT = "Every lesson begins with the same reminder to the learner."
SHARED = "This sentence is shared boilerplate across every option offered."

BANK = {
    "version": 1,
    "options": [
        {"id": "A", "title": "Kept", "text": f"{KEPT} {SHARED}"},
        {"id": "B", "title": "Rejected", "text": f"{REJECTED} {SHARED}"},
    ],
}


def _register(source="gospel_bridge_options"):
    return {
        "script_review": {
            "gospel_bridge_selected": {
                "source": source,
                "selected": ["A"],
                "rejected": ["B"],
                "rejected_options": [BANK["options"][1]],
            }
        }
    }


def _ctx(output_text, *, registers, bank=BANK):
    prior = {}
    if bank is not None:
        prior["gospel_bridge_options"] = SentinelBlock(
            name="gospel_bridge_options",
            type="json",
            payload=bank if isinstance(bank, str) else json.dumps(bank),
        )
    ctx = context(
        {
            "reason_relate_teacher_script": SentinelBlock(
                name="reason_relate_teacher_script", type="script", payload=output_text
            )
        },
        step_id="stage-1-skill-1.2",
        prior=prior,
    )
    ctx.run_record = SimpleNamespace(registers=registers)
    return ctx


def test_a_rejected_sentence_in_an_output_block_fails_the_stage():
    verdict = RejectedContentLeakGate().evaluate(
        _ctx(f"Today we learn. {REJECTED}", registers=_register())
    )
    assert not verdict.passed
    finding = verdict.findings[0]
    assert finding.code == "rejected_content_leaked"
    assert finding.sentinel == "reason_relate_teacher_script"
    assert "option 'B'" in finding.message and "'script_review'" in finding.message
    assert verdict.metadata["rejected_options_checked"] == 1


def test_boilerplate_shared_with_a_selected_option_is_not_a_leak():
    verdict = RejectedContentLeakGate().evaluate(_ctx(f"{SHARED} {KEPT}", registers=_register()))
    assert verdict.passed, verdict.findings


def test_a_run_with_no_registers_has_nothing_to_leak():
    ctx = _ctx(REJECTED, registers={})
    ctx.run_record = None
    verdict = RejectedContentLeakGate().evaluate(ctx)
    assert verdict.passed
    assert verdict.metadata["rejected_options_checked"] == 0


def test_when_the_bank_is_gone_every_rejected_sentence_still_counts():
    """No bank means no exemptions: the shared sentence is treated as rejected."""
    verdict = RejectedContentLeakGate().evaluate(_ctx(SHARED, registers=_register(), bank=None))
    assert not verdict.passed


def test_a_bank_that_is_not_json_or_not_a_bank_grants_no_exemptions():
    for bank in ("not json at all", {"version": 1, "options": "nope"}):
        verdict = RejectedContentLeakGate().evaluate(_ctx(SHARED, registers=_register(), bank=bank))
        assert not verdict.passed, bank


def test_a_register_whose_source_is_not_a_name_is_read_without_exemptions():
    verdict = RejectedContentLeakGate().evaluate(_ctx(SHARED, registers=_register(source=None)))
    assert not verdict.passed


def test_short_sentences_are_too_generic_to_prove_a_leak():
    assert sentences_of({"id": "B", "text": "Too short to count."}) == set()
    assert sentences_of({"id": "ignored words here in the id", "text": REJECTED})
