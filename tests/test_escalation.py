"""Teams escalation: payload completeness, and the adapter.

An escalation is where the pipeline stops and asks a person. The tests here
are mostly about one property -- that the payload carries everything the spec
says it must, and refuses to go out when it does not -- because escalation
load is only a useful metric if each escalation is actionable.

Nothing here opens a socket. `TeamsNotifier` posts only when given a
transport, and no test gives it a real one.
"""

from __future__ import annotations

import gate_helpers as H
import pytest

from lesson_engine.escalation import (
    REASON_CALL_CAP,
    REASON_CORRECTION_REFUSED,
    REASON_GATES_AFTER_REPAIR,
    REASON_PREFLIGHT,
    REASONS_REQUIRING_DIFF,
    EscalationError,
    EscalationPayload,
    QuotedFailure,
    RetryRecord,
    build_payload,
    failures_from_verdicts,
)
from lesson_engine.gates.protocol import GateFinding, GateVerdict
from lesson_engine.notifier import (
    CONFIG_KEYS,
    WEBHOOK_TIMEOUT_SECONDS,
    TeamsNotifier,
    post_webhook,
)


def a_failure(**kwargs):
    defaults = {
        "source": "gate",
        "identifier": "migrated_gate_rules",
        "code": "word_count_out_of_range",
        "message": "P2-G08 …: script for video #2 is 1,043 words, over the 900-1000 range by 43",
    }
    defaults.update(kwargs)
    return QuotedFailure(**defaults)


def a_payload(**kwargs) -> EscalationPayload:
    defaults = {
        "reason": REASON_GATES_AFTER_REPAIR,
        "step_id": "draft",
        "job": H.job(),
        "spec_sha": {"specs/stages/draft.md": "abc123"},
        "failures": [a_failure()],
        "retry_history": [
            RetryRecord(
                stage="draft", kind="repair_retry", attempt=2, outcome="applied", model_calls=1
            )
        ],
        "run_id": "run-1",
        "run_dir": "/runs/run-1",
        "model_calls_spent": 3,
    }
    defaults.update(kwargs)
    return build_payload(**defaults)


# ==========================================================================
# Completeness — every field the spec lists
# ==========================================================================


def test_a_complete_payload_carries_every_field_the_spec_names():
    payload = a_payload().to_dict()
    for field in (
        "step_id",
        "phase",
        "lesson_type",
        "lesson_id",
        "spec_sha",
        "failures",
        "retry_history",
    ):
        assert payload[field], field
    assert payload["run_dir"] and payload["run_id"]
    assert payload["resumable"] is True


@pytest.mark.parametrize("field", ["step_id", "phase", "lesson_type", "lesson_id", "spec_sha"])
def test_a_payload_missing_an_identifying_field_refuses_to_go_out(field):
    payload = a_payload()
    setattr(payload, field, "" if field != "spec_sha" else {})
    with pytest.raises(EscalationError, match=field):
        payload.validate()


def test_a_payload_with_no_failures_refuses_to_go_out():
    with pytest.raises(EscalationError, match="failures"):
        a_payload(failures=[]).validate()


def test_an_empty_retry_history_is_valid_because_a_hard_stop_has_none():
    """The most important escalation is the one that spent nothing.

    Requiring a non-empty retry history would make a pre-flight hard stop
    impossible to report.
    """
    payload = a_payload(reason=REASON_PREFLIGHT, retry_history=[])
    payload.validate()
    assert payload.to_dict()["retry_history"] == []


def test_a_failure_with_no_message_refuses_to_go_out():
    """Violations are quoted, never summarised -- and never blank."""
    with pytest.raises(EscalationError, match="quoted, never summarised"):
        a_payload(failures=[a_failure(message="   ")]).validate()


@pytest.mark.parametrize("reason", sorted(REASONS_REQUIRING_DIFF))
def test_the_reason_that_needs_a_diff_refuses_without_one(reason):
    """A correction-path refusal proposes a change that was refused. Without
    the diff the reviewer cannot approve or discard it without reconstructing
    it."""
    with pytest.raises(EscalationError, match="proposed_diff"):
        a_payload(reason=reason).validate()

    a_payload(reason=reason, proposed_diff="--- a\n+++ b\n-x\n+y").validate()


def test_reasons_that_do_not_need_a_diff_do_not_demand_one():
    a_payload(reason=REASON_GATES_AFTER_REPAIR).validate()


def test_the_call_cap_needs_no_findings_but_must_say_what_happened():
    """No rule was broken, so there is nothing to quote -- but a bare label is
    not an escalation either."""
    with pytest.raises(EscalationError, match="warnings"):
        a_payload(reason=REASON_CALL_CAP, failures=[]).validate()

    a_payload(
        reason=REASON_CALL_CAP,
        failures=[],
        warnings=["per-lesson model-call cap of 8 reached"],
    ).validate()


def test_the_subject_identifies_the_lesson_and_the_stage():
    subject = a_payload().subject()
    assert "u01-l03" in subject
    assert "draft" in subject
    assert "phase 2" in subject


def test_the_markdown_renders_the_failures_and_the_retry_history():
    text = a_payload(
        reason=REASON_CORRECTION_REFUSED, proposed_diff="--- a\n+++ b\n-x\n+y"
    ).to_markdown()
    assert "video #2 is 1,043 words" in text
    assert "repair_retry attempt 2" in text
    assert "```diff" in text
    assert "resumable" in text


def test_the_source_quote_travels_with_the_failure():
    """The failure message and the rule's own wording are different things.

    A reviewer needs both: what the artifact did, and what the document says.
    """
    failure = a_failure(
        rule_id="P2-G08", source_quote="Every **Bolded** vocabulary word is reviewed"
    )
    text = a_payload(failures=[failure]).to_markdown()
    assert "Every **Bolded** vocabulary word is reviewed" in text


# ==========================================================================
# Building failures from verdicts
# ==========================================================================


def test_only_errors_become_failures_warnings_travel_separately():
    """A warning is not a reason a run stopped.

    Mixing them would make an escalation read as worse than it is, and the
    two warnings the suite emits are about the world, not the lesson.
    """
    verdict = GateVerdict.from_findings(
        "block_type_catalog",
        [
            GateFinding(code="unknown_block_type", message="WONDERING is not in the catalog"),
            GateFinding(code="catalog_stale", message="snapshot, not a fetch", severity="warning"),
        ],
    )
    failures = failures_from_verdicts([verdict])
    assert [f.code for f in failures] == ["unknown_block_type"]


def test_a_rules_source_quote_is_attached_when_it_is_known():
    verdict = GateVerdict.from_findings(
        "migrated_gate_rules",
        [GateFinding(code="metric_unit_present", message="P2-G10 …: metric unit 'kilometers'")],
    )
    failures = failures_from_verdicts(
        [verdict], rule_quotes={"P2-G10": "IF a measurement is metric, THEN convert"}
    )
    assert failures[0].rule_id == "P2-G10"
    assert failures[0].source_quote.startswith("IF a measurement is metric")


# ==========================================================================
# The adapter
# ==========================================================================


def test_the_notifier_implements_the_hook_a_already_exposed():
    """`CorrectionService` escalates through this interface, so correction-path
    refusals land in the same place as gate failures."""
    from lesson_engine.corrections import (
        BlockMetadata,
        CorrectionRequest,
        CorrectionService,
        InMemoryBlockMetadataProvider,
    )
    from lesson_engine.notifier import StubNotifier

    teams = TeamsNotifier()
    service = CorrectionService(
        blocks=InMemoryBlockMetadataProvider(
            {"b1": BlockMetadata(durable_block_id="b1", teacher_authored=True)}
        ),
        notifier=teams,
    )
    outcome = service.plan(
        CorrectionRequest(
            unit="unit-1", lesson_id="u01-l03", instruction="fix a typo", target_block_id="b1"
        )
    )
    assert outcome.refused
    assert teams.messages, "the refusal must reach the Teams sink"
    assert teams.messages[0]["reason"] == "teacher_authored_block"
    # Same shape as A's stub, so either can be dropped in.
    assert set(teams.messages[0]) >= set(StubNotifier().escalate(reason="r", subject="s"))


def test_the_notifier_records_rather_than_posting_when_no_transport_is_given():
    notifier = TeamsNotifier(webhook_url="https://example.invalid/hook")
    message = notifier.escalate(reason="r", subject="s", detail={})
    assert message["delivered"] is False
    assert "no transport injected" in message["note"]


def test_the_notifier_posts_through_an_injected_transport():
    posted: list[tuple[str, dict]] = []
    notifier = TeamsNotifier(
        webhook_url="https://example.invalid/hook",
        transport=lambda url, card: posted.append((url, card)),
    )
    payload = a_payload()
    message = notifier.send(payload)

    assert message["delivered"] is True
    assert posted[0][0] == "https://example.invalid/hook"
    assert payload.lesson_id in posted[0][1]["title"]


def test_send_validates_before_posting():
    """A payload that cannot be acted on fails loudly instead of landing in a
    channel as a thin alert."""
    posted = []
    notifier = TeamsNotifier(
        webhook_url="https://x.invalid", transport=lambda u, c: posted.append(c)
    )
    with pytest.raises(EscalationError):
        notifier.send(a_payload(reason=REASON_CORRECTION_REFUSED))
    assert posted == [], "nothing may be posted for an invalid payload"


def test_the_webhook_key_is_declared_the_way_an_emitter_declares_its_own():
    from lesson_engine.config import EngineConfig

    config = EngineConfig(env={"TEAMS_WEBHOOK_URL": "https://example.invalid/hook"})
    notifier = TeamsNotifier.from_config(config)
    assert notifier.webhook_url == "https://example.invalid/hook"
    assert CONFIG_KEYS == {"teams_webhook_url": "TEAMS_WEBHOOK_URL"}


def test_no_credential_is_ever_echoed_into_a_payload():
    """The webhook URL is a credential. It identifies a channel anyone who has
    it can post to, and an escalation payload is written to the run directory.
    """
    notifier = TeamsNotifier(webhook_url="https://outlook.office.com/webhook/SECRET")
    payload = a_payload()
    message = notifier.send(payload)
    assert "SECRET" not in str(message)
    assert "SECRET" not in payload.to_markdown()
    assert "SECRET" not in str(payload.to_dict())


@pytest.mark.parametrize("suppressed_val", ["disabled", "DISABLED", "none", "None", "off", "false"])
def test_suppressed_destination_silences_outbound_calls(suppressed_val):
    from lesson_engine.config import EngineConfig
    from lesson_engine.notifier import notifier_destination_configured

    config = EngineConfig(env={"TEAMS_WEBHOOK_URL": suppressed_val})
    assert notifier_destination_configured(config) is True

    transport_called = False

    def fake_transport(url, card):
        nonlocal transport_called
        transport_called = True

    notifier = TeamsNotifier.from_config(config, transport=fake_transport)
    assert notifier.is_suppressed is True

    payload = a_payload()
    message = notifier.send(payload)
    assert transport_called is False
    assert message["delivered"] is True
    assert "suppressed" in message["note"]


class _Response:
    def __init__(self, status_code: int):
        self.status_code = status_code


def test_the_production_transport_posts_one_bounded_json_request(monkeypatch):
    import requests

    calls: list[dict] = []

    def fake_post(url, **kwargs):
        calls.append({"url": url, **kwargs})
        return _Response(200)

    monkeypatch.setattr(requests, "post", fake_post)
    post_webhook("https://example.invalid/hook", {"title": "t"})

    assert calls == [
        {
            "url": "https://example.invalid/hook",
            "json": {"title": "t"},
            "timeout": WEBHOOK_TIMEOUT_SECONDS,
        }
    ]


def test_the_production_transport_fails_loudly_without_echoing_the_url(monkeypatch):
    """A refused post is an error, not a quiet 'delivered'. The URL is a
    credential, so the error names the status and nothing else."""
    import requests

    monkeypatch.setattr(requests, "post", lambda url, **kwargs: _Response(403))
    with pytest.raises(RuntimeError) as excinfo:
        post_webhook("https://outlook.office.com/webhook/SECRET", {"title": "t"})
    assert "403" in str(excinfo.value)
    assert "SECRET" not in str(excinfo.value)
