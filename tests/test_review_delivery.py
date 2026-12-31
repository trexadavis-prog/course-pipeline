"""When a run halts at a human node, the reviewer is told, and told where.

Before this seam existed the page was rendered only when someone ran
``lesson-engine --review RUN_ID`` on a machine that had the run directory. On
Agent Runtime nobody has that machine: the container that halted is gone, the
run directory lives on in the bucket, and the halt was a line in a log. What
is pinned here is the other half of the review desk (ADR 0005): at every halt

* the page is written **into the run**, through the store, so the mirror
  carries it to the bucket with the rest of the run;
* its location -- path, durable URI when the store has one, and the command
  that submits a verdict -- goes out through the same notifier the failure
  ladder escalates through;
* the run records what happened either way, and a delivery that fails does
  not un-halt the run or leak the webhook into the run record.

Nothing here calls a model or posts anywhere. The notifier is the stub, or a
Teams notifier with a captured transport. The engine never imports the review
package -- it is handed a :class:`~lesson_engine.approvals.ReviewDelivery`
by the composition root, and that is what this file wires by hand.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import REGISTRY_PATH

from lesson_engine import cli
from lesson_engine.approvals import FileApprovalProvider, ReviewDelivery
from lesson_engine.config import load_config
from lesson_engine.engine import Engine
from lesson_engine.errors import RunStoreError
from lesson_engine.gcs_store import GCSRunArtifactMirror, GCSStorageClient
from lesson_engine.generators import FakeGenerator
from lesson_engine.intake import FileIntakeProvider
from lesson_engine.notifier import StubNotifier
from lesson_engine.review import (
    APPROVE_VERDICT,
    REASON_HUMAN_REVIEW,
    ReviewDesk,
    Reviewer,
    ReviewPageDelivery,
    Submission,
    page,
)
from lesson_engine.review.delivery import _markdown
from lesson_engine.review.packet import Evidence, GateReport
from lesson_engine.runstore import STATUS_HALTED, RunStore

SCRIPT_REVIEW = "gospel_principle_selection"
REASON_RELATE = "lesson_plan_review"
ID = Reviewer(role="ID", name="Kim Miller")
WEBHOOK = "https://example.invalid/webhookb2/secret-path-nobody-may-see"


# =========================================================================
# Wiring
# =========================================================================
@pytest.fixture
def runs_root(tmp_path) -> Path:
    return tmp_path / "runs"


@pytest.fixture
def halted(tmp_path, ledger_path, runs_root):
    """Start a lesson run that halts at the first human node, with ``delivery`` wired."""

    def _start(job, delivery, **kwargs):
        config = load_config({"runs_root": str(runs_root), "ledger_path": str(ledger_path)})
        engine = Engine.build(
            job,
            config=config,
            registry_path=REGISTRY_PATH,
            ledger_path=ledger_path,
            runs_root=runs_root,
            agent=FakeGenerator(),
            approvals=lambda store: FileApprovalProvider(store.path),
            review_delivery=delivery,
            **kwargs,
        )
        result = engine.start(job)
        assert result.status == STATUS_HALTED
        assert result.halted_at == SCRIPT_REVIEW
        return engine, result

    return _start


def pages(result, node: str) -> list[Path]:
    """The pages written for ``node``, whatever attempt number the run is on.

    The number is the trajectory attempt the reviewer's decision will be
    recorded as, so at a fresh halt it is already 2 (the halt itself is
    attempt 1). The desk counts the same way; what matters here is that the
    two agree, not what the number is.
    """
    review = Path(result.run_dir) / "review"
    return sorted(review.glob(f"{node}-*.html")) if review.exists() else []


def events(runs_root: Path, run_id: str, name: str) -> list[dict]:
    history = RunStore.open(runs_root, run_id).record.history
    return [entry for entry in history if entry["event"] == name]


class FailingNotifier:
    name = "broken-pager"

    def escalate(self, *, reason, subject, detail=None):
        raise ConnectionError(f"pager is down; not posting {WEBHOOK}")


class RecordingMirror:
    """A mirror that knows where it put things, like the GCS one does."""

    def __init__(self) -> None:
        self.written: list[str] = []

    def write(self, run_id: str, relpath: str, local_path: Path) -> None:
        assert local_path.is_file()
        self.written.append(relpath)

    def restore(self, run_id: str, root: Path) -> Path | None:
        return None

    def uri(self, run_id: str, relpath: str) -> str:
        return f"gs://fake-bucket/runs/{run_id}/{relpath}"


def test_the_delivery_is_the_engines_seam():
    assert isinstance(ReviewPageDelivery(notifier=StubNotifier()), ReviewDelivery)
    assert ReviewPageDelivery.name == "review-page"


# =========================================================================
# The page lands in the run and the reviewer hears about it
# =========================================================================
def test_a_halt_writes_the_page_into_the_run_and_pages_the_reviewer(job, halted, runs_root):
    notifier = StubNotifier()
    engine, result = halted(job, ReviewPageDelivery(notifier=notifier))

    [page_path] = pages(result, SCRIPT_REVIEW)
    assert page_path == Path(result.review["page"])
    # exactly what the desk would show, so the two can never disagree
    desk = ReviewDesk(runs_root, engine.registry, advancer=engine)
    packet = desk.packet(result.run_id)
    assert page_path.name == f"{SCRIPT_REVIEW}-{packet.attempt}.html"
    assert page_path.read_text(encoding="utf-8") == page.render(packet)

    [message] = notifier.messages
    assert message["reason"] == REASON_HUMAN_REVIEW
    assert "GOSPEL PRINCIPLE & BREAK SELECTION" in message["subject"]
    detail = message["detail"]
    assert detail["page"] == str(page_path)
    assert detail["node"] == SCRIPT_REVIEW
    assert detail["run_id"] == result.run_id
    assert detail["reviewed_step_id"] == "stage-1-skill-1"
    assert detail["verdicts"] == ["approve", "edit_in_place", "send_back"]
    assert detail["seats"] == ["ID"]
    assert str(page_path) in detail["markdown"]
    assert f"lesson-engine --review {result.run_id}" in detail["markdown"]
    assert "keep between 2 and 3" in detail["markdown"]


def test_the_result_and_the_run_record_say_where_the_page_went(job, halted, runs_root):
    _, result = halted(job, ReviewPageDelivery(notifier=StubNotifier()))

    assert result.review is not None
    assert result.review["node"] == SCRIPT_REVIEW
    attempt = result.review["attempt"]
    assert result.review["page"].endswith(f"review/{SCRIPT_REVIEW}-{attempt}.html")
    assert result.review["page_uri"] is None
    assert result.review["notifier"] == "stub-notifier"
    assert result.review["delivered"] is True
    assert result.to_dict()["review"] == result.review

    assert result.review["page"] in result.message
    assert "sent to stub-notifier" in result.message
    assert "drop a decision at" in result.message

    [note] = events(runs_root, result.run_id, "review_delivered")
    assert note["checkpoint"] == SCRIPT_REVIEW
    assert note["page"] == result.review["page"]
    assert note["notifier"] == "stub-notifier"
    assert events(runs_root, result.run_id, "review_not_delivered") == []
    assert events(runs_root, result.run_id, "review_delivery_failed") == []


def test_the_page_is_mirrored_and_its_durable_address_is_what_gets_posted(job, halted):
    mirror = RecordingMirror()
    notifier = StubNotifier()
    _, result = halted(job, ReviewPageDelivery(notifier=notifier), run_mirror=mirror)

    relpath = f"review/{SCRIPT_REVIEW}-{result.review['attempt']}.html"
    assert relpath in mirror.written
    uri = f"gs://fake-bucket/runs/{result.run_id}/{relpath}"
    assert result.review["page_uri"] == uri
    assert uri in result.message
    assert notifier.messages[0]["detail"]["page_uri"] == uri
    assert uri in notifier.messages[0]["detail"]["markdown"]


def test_the_page_is_written_again_each_time_the_node_is_reached(job, halted, runs_root):
    notifier = StubNotifier()
    delivery = ReviewPageDelivery(notifier=notifier)
    engine, result = halted(job, delivery)
    desk = ReviewDesk(runs_root, engine.registry, advancer=engine)
    first = desk.packet(result.run_id)

    outcome = desk.decide(
        result.run_id,
        Submission(
            verdict=APPROVE_VERDICT,
            reviewer=ID,
            selections={b.target: list(b.option_ids[: b.minimum]) for b in first.banks},
        ),
    )

    assert outcome.result.halted_at == REASON_RELATE
    assert len(pages(result, REASON_RELATE)) == 1
    assert [d["node"] for d in delivery.deliveries] == [SCRIPT_REVIEW, REASON_RELATE]
    assert [m["detail"]["node"] for m in notifier.messages] == [SCRIPT_REVIEW, REASON_RELATE]


def test_the_message_names_the_failed_criteria_when_a_judge_sent_the_work_here(
    job, halted, runs_root
):
    """An eval-gate FAIL lands at a review node; the note says what failed."""
    engine, result = halted(job, ReviewPageDelivery(notifier=StubNotifier()))
    desk = ReviewDesk(runs_root, engine.registry, advancer=engine)
    packet = replace(
        desk.packet(result.run_id),
        gate=GateReport(
            quality_check="quality_check_1",
            label="EVAL GATE 1",
            judged_step_id="stage-2-skill-2",
            attempt=2,
            passed=False,
            awaiting_human=True,
            findings=(
                Evidence("EG1-C2", "Handoff names props", True, "", ""),
                Evidence("EG1-C4", "Vocabulary matches", False, "term drifted", "Unit 2"),
            ),
        ),
    )

    text = _markdown(packet, "/runs/x/review/pm_film_sign_off-2.html", None)

    assert "EVAL GATE 1 did not pass on attempt 2: EG1-C4" in text
    assert "EG1-C2" not in text.split("did not pass")[1]
    assert "Durable copy" not in text


# =========================================================================
# What happens when nobody can be told
# =========================================================================
def test_an_engine_with_no_delivery_still_halts_and_says_nobody_was_told(job, halted, runs_root):
    _, result = halted(job, None)

    assert result.review is None
    assert "nobody has been told" in result.message
    assert not (Path(result.run_dir) / "review").exists()
    [note] = events(runs_root, result.run_id, "review_not_delivered")
    assert note["checkpoint"] == SCRIPT_REVIEW


def test_a_failing_notifier_is_recorded_and_the_run_stays_halted(job, halted, runs_root):
    _, result = halted(job, ReviewPageDelivery(notifier=FailingNotifier()))

    assert result.status == STATUS_HALTED
    assert result.review is None
    # the page was still written: the failure is in telling, not in rendering
    assert len(pages(result, SCRIPT_REVIEW)) == 1
    assert "could not be delivered (ConnectionError: pager is down" in result.message
    [note] = events(runs_root, result.run_id, "review_delivery_failed")
    assert note["error"].startswith("ConnectionError: pager is down")
    # the store is still open for the reviewer who finds the run by hand
    assert RunStore.open(runs_root, result.run_id).record.status == STATUS_HALTED


def test_a_teams_notifier_without_a_webhook_records_and_says_so(job, halted):
    config = load_config({}, env={})
    delivery = ReviewPageDelivery.from_config(config)
    _, result = halted(job, delivery)

    assert result.review["notifier"] == "teams"
    assert result.review["delivered"] is False
    assert result.review["notification"]["note"] == (
        "no teams_webhook_url configured; recorded, not posted"
    )
    assert "notification recorded, not posted (teams)" in result.message


def test_a_configured_teams_webhook_gets_the_card_and_never_the_run_record(job, halted, runs_root):
    posted: list[tuple[str, dict]] = []
    config = load_config({}, env={"TEAMS_WEBHOOK_URL": WEBHOOK})
    delivery = ReviewPageDelivery.from_config(
        config, transport=lambda url, card: posted.append((url, dict(card)))
    )
    _, result = halted(job, delivery)

    [(url, card)] = posted
    assert url == WEBHOOK
    assert card["title"].startswith("GOSPEL PRINCIPLE & BREAK SELECTION")
    assert result.review["page"] in card["text"]
    assert f"lesson-engine --review {result.run_id}" in card["text"]
    assert result.review["delivered"] is True

    # the webhook is a credential: not in the message, the run, or the result
    run_json = (Path(result.run_dir) / "run.json").read_text(encoding="utf-8")
    assert WEBHOOK not in run_json
    assert WEBHOOK not in result.message
    assert WEBHOOK not in json.dumps(result.to_dict())


# =========================================================================
# The CLI and the adapter wire it
# =========================================================================
def test_the_cli_delivers_the_next_node_after_a_submitted_verdict(
    job, halted, runs_root, ledger_path, tmp_path, capsys
):
    engine, result = halted(job, None)  # started with nothing wired, as an old run might be
    desk = ReviewDesk(runs_root, engine.registry, advancer=engine)
    first = desk.packet(result.run_id)
    verdict = tmp_path / "verdict.json"
    verdict.write_text(
        json.dumps(
            {
                "verdict": APPROVE_VERDICT,
                "role": "ID",
                "name": "Kim Miller",
                "selections": {b.target: list(b.option_ids[: b.minimum]) for b in first.banks},
            }
        ),
        encoding="utf-8",
    )

    code = cli.main(
        [
            "--review",
            result.run_id,
            "--runs-root",
            str(runs_root),
            "--ledger",
            str(ledger_path),
            "--review-submit",
            str(verdict),
        ]
    )
    out = capsys.readouterr().out

    assert code == cli.EXIT_HALTED
    [next_page] = pages(result, REASON_RELATE)
    assert f"review page: {next_page}" in out
    assert "reviewer notified via teams: recorded, not posted" in out
    [note] = events(runs_root, result.run_id, "review_delivered")
    assert note["checkpoint"] == REASON_RELATE


def test_the_adapter_wires_the_delivery(tmp_path, ledger_path, job_dict, monkeypatch):
    from app.adapter import LessonEngineAdapter

    seen: list[Engine] = []
    original = Engine.build

    def spy(job, **kwargs):
        engine = original(job, **kwargs)
        seen.append(engine)
        return engine

    monkeypatch.setattr(Engine, "build", staticmethod(spy))
    config = load_config(
        {"runs_root": str(tmp_path / "runs"), "ledger_path": str(ledger_path)}, env={}
    )
    adapter = LessonEngineAdapter(config=config, registry_path=REGISTRY_PATH)
    # a dry run auto-approves every node, so this one never halts: the claim
    # is only that the adapter hands the engine a delivery, wired from config
    result = adapter.run_lesson(job_dict)

    assert isinstance(seen[0].review_delivery, ReviewPageDelivery)
    assert seen[0].review_delivery.notifier.name == "teams"
    assert result.review is None


# =========================================================================
# The store and the mirror know where the page lives
# =========================================================================
def test_the_store_names_the_page_and_has_no_durable_address_without_a_mirror(tmp_path):
    store = RunStore.create(tmp_path, job={"schema_version": 1}, run_id="run-1")
    assert store.review_page_relpath("script_review", 2) == "review/script_review-2.html"
    written = store.write_review_page("script_review", 2, "<p>hi</p>")
    assert written == store.path / "review" / "script_review-2.html"
    assert written.read_text(encoding="utf-8") == "<p>hi</p>"
    assert store.durable_uri("review/script_review-2.html") is None


def test_the_gcs_mirror_knows_the_address_it_writes_to_without_a_network_call():
    mirror = GCSRunArtifactMirror(GCSStorageClient("gs://lesson-runs", client=object()))
    assert (
        mirror.uri("run-7", "review/script_review-1.html")
        == "gs://lesson-runs/runs/run-7/review/script_review-1.html"
    )
    with pytest.raises(RunStoreError):
        mirror.uri("run-7", "../escape.html")


# =========================================================================
# Role-targeted ReviewNotification payloads (co-sign, fork, reopen, intake)
# =========================================================================
def _notification_validator():
    import jsonschema

    schema_path = (
        Path(__file__).resolve().parents[1]
        / "contracts"
        / "lms-engine"
        / "v1"
        / "review_notification.schema.json"
    )
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    return jsonschema.Draft202012Validator(
        schema, format_checker=jsonschema.Draft202012Validator.FORMAT_CHECKER
    )


def test_cosign_delivery_pages_only_id_first_then_hands_off_to_sme(job, halted, runs_root):
    validator = _notification_validator()
    notifier = StubNotifier()
    delivery = ReviewPageDelivery(notifier=notifier)
    engine, result = halted(job, delivery)
    desk = ReviewDesk(runs_root, engine.registry, advancer=engine)

    # Approve gospel_principle_selection -> halts at lesson_plan_review (ID -> SME co-sign)
    first_pkt = desk.packet(result.run_id)
    outcome = desk.decide(
        result.run_id,
        Submission(
            verdict=APPROVE_VERDICT,
            reviewer=ID,
            selections={b.target: list(b.option_ids[: b.minimum]) for b in first_pkt.banks},
        ),
    )
    assert outcome.result.halted_at == REASON_RELATE
    first_cosign = delivery.deliveries[-1]["notification_payload"]
    validator.validate(first_cosign)
    assert first_cosign["notification_type"] == "review_ready"
    assert first_cosign["action_roles"] == ["ID"]
    assert first_cosign["completed_roles"] == []
    assert first_cosign["inform_roles"] == []
    assert "recipient_email" not in first_cosign

    # ID signs lesson_plan_review -> re-halts for SME co-sign handoff
    outcome2 = desk.decide(
        result.run_id,
        Submission(verdict=APPROVE_VERDICT, reviewer=ID),
    )
    assert outcome2.result.halted_at == REASON_RELATE
    handoff = delivery.deliveries[-1]["notification_payload"]
    validator.validate(handoff)
    assert handoff["notification_type"] == "cosign_handoff"
    assert handoff["action_roles"] == ["SME"]
    assert handoff["completed_roles"] == ["ID"]
    assert handoff["idempotency_key"] != first_cosign["idempotency_key"]


def test_parallel_fork_emits_distinct_role_scoped_notifications(job, halted, runs_root):
    validator = _notification_validator()
    notifier = StubNotifier()
    delivery = ReviewPageDelivery(notifier=notifier)
    engine, result = halted(job, delivery)
    desk = ReviewDesk(runs_root, engine.registry, advancer=engine)
    sme = Reviewer(role="SME", name="Dr. Rivera")

    first_pkt = desk.packet(result.run_id)
    desk.decide(
        result.run_id,
        Submission(
            verdict=APPROVE_VERDICT,
            reviewer=ID,
            selections={b.target: list(b.option_ids[: b.minimum]) for b in first_pkt.banks},
        ),
    )
    desk.decide(result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=ID))
    fork_outcome = desk.decide(result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=sme))

    assert set(fork_outcome.result.awaiting_checkpoints) == {
        "apply_it_selection",
        "script_review",
    }
    by_step = {
        d["notification_payload"]["step_id"]: d["notification_payload"]
        for d in delivery.deliveries[-2:]
    }
    for payload in by_step.values():
        validator.validate(payload)
    assert by_step["apply_it_selection"]["action_roles"] == ["ID"]
    assert by_step["apply_it_selection"]["track"] == "lesson_track"
    assert by_step["script_review"]["action_roles"] == ["SME"]
    assert by_step["script_review"]["track"] == "video_track"
    assert (
        by_step["apply_it_selection"]["idempotency_key"]
        != by_step["script_review"]["idempotency_key"]
    )


def test_reopen_script_notifies_editor_and_informs_video_editor(job, halted, runs_root):
    validator = _notification_validator()
    notifier = StubNotifier()
    delivery = ReviewPageDelivery(notifier=notifier)
    engine, result = halted(
        job,
        delivery,
        intake=lambda store: FileIntakeProvider(store.path),
    )
    desk = ReviewDesk(runs_root, engine.registry, advancer=engine)
    sme = Reviewer(role="SME", name="Dr. Rivera")
    editor = Reviewer(role="Editor", name="Alex Chen")
    video_ed = Reviewer(role="Video Editor", name="Sam Patel")

    # Advance through pre-fork
    pkt = desk.packet(result.run_id)
    desk.decide(
        result.run_id,
        Submission(
            verdict=APPROVE_VERDICT,
            reviewer=ID,
            selections={b.target: list(b.option_ids[: b.minimum]) for b in pkt.banks},
        ),
    )
    desk.decide(result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=ID))
    desk.decide(result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=sme))

    # Track B: script_review -> technical_script_edit -> intake video_production -> video_handoff
    desk.decide(result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=sme), node="script_review")
    desk.decide(
        result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=editor), node="technical_script_edit"
    )
    # External intake halt at video_production must emit intake_ready for Video Editor
    intake_payloads = [
        d["notification_payload"]
        for d in delivery.deliveries
        if d["notification_payload"]["step_id"] == "video_production"
    ]
    assert intake_payloads, "expected intake_ready notification when video_production halts"
    validator.validate(intake_payloads[-1])
    assert intake_payloads[-1]["notification_type"] == "intake_ready"
    assert intake_payloads[-1]["action_roles"] == ["Video Editor"]

    # Deliver v1 video_links and approve video_handoff
    store = RunStore.open(runs_root, result.run_id)
    store.write_intake(
        "video_production",
        {
            "step_id": "video_production",
            "delivered_by": "Sam Patel",
            "blocks": {"video_links": "https://vimeo.com/123456789"},
        },
    )
    engine.resume(result.run_id)
    desk.decide(result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=video_ed), node="video_handoff")

    # Track A through final_lesson_approval with reopen_script=True
    a_pkt = desk.packet(result.run_id, node="apply_it_selection")
    desk.decide(
        result.run_id,
        Submission(
            verdict=APPROVE_VERDICT,
            reviewer=ID,
            selections={b.target: list(b.option_ids[: b.minimum]) for b in a_pkt.banks},
        ),
        node="apply_it_selection",
    )
    desk.decide(
        result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=ID), node="apply_it_cleanup_review"
    )
    q_pkt = desk.packet(result.run_id, node="assessment_selection")
    desk.decide(
        result.run_id,
        Submission(
            verdict=APPROVE_VERDICT,
            reviewer=ID,
            selections={b.target: list(b.option_ids[: b.minimum]) for b in q_pkt.banks},
        ),
        node="assessment_selection",
    )
    desk.decide(
        result.run_id,
        Submission(
            verdict=APPROVE_VERDICT,
            reviewer=sme,
            reopen_script=True,
            reason="Fix map callout in segment 2",
        ),
        node="final_lesson_approval",
    )

    reopen_payloads = [
        d["notification_payload"]
        for d in delivery.deliveries
        if d["notification_payload"]["notification_type"] == "script_reopened"
    ]
    assert reopen_payloads, "expected script_reopened notification at technical_script_edit"
    reopen = reopen_payloads[-1]
    validator.validate(reopen)
    assert reopen["step_id"] == "technical_script_edit"
    assert reopen["action_roles"] == ["Editor"]
    assert reopen["inform_roles"] == ["Video Editor"]

    # Editor approves reopened script -> video_production halts a SECOND time with attempt=2
    desk.decide(
        result.run_id, Submission(verdict=APPROVE_VERDICT, reviewer=editor), node="technical_script_edit"
    )
    intake_payloads_v2 = [
        d["notification_payload"]
        for d in delivery.deliveries
        if d["notification_payload"]["step_id"] == "video_production"
    ]
    assert len(intake_payloads_v2) >= 2
    assert intake_payloads_v2[-1]["attempt"] == 2
    assert intake_payloads_v2[-1]["idempotency_key"] != intake_payloads[0]["idempotency_key"]
    validator.validate(intake_payloads_v2[-1])

    # Post-approval, script_reopened is no longer active on technical_script_edit
    from lesson_engine.review.delivery import _has_active_event

    store_after = RunStore.open(runs_root, result.run_id)
    assert _has_active_event(store_after, "script_reopened", "technical_script_edit") is False


def test_send_back_emits_send_back_notification_for_upstream_stage_target(job, halted, runs_root):
    validator = _notification_validator()
    notifier = StubNotifier()
    delivery = ReviewPageDelivery(notifier=notifier)
    engine, result = halted(job, delivery)
    desk = ReviewDesk(runs_root, engine.registry, advancer=engine)

    desk.decide(
        result.run_id,
        Submission(
            verdict="send_back",
            reviewer=ID,
            defect="script",
            reason="Tighten opening hook",
        ),
    )
    latest = delivery.deliveries[-1]["notification_payload"]
    validator.validate(latest)
    assert latest["step_id"] == SCRIPT_REVIEW
    assert latest["notification_type"] == "send_back"
    assert latest["action_roles"] == ["ID"]


def test_course_track_notification_sets_null_lms_lesson_id_and_fallback_track(tmp_path):
    from lesson_engine.review.delivery import _lms_ids, _track_for

    store = RunStore.create(
        tmp_path,
        job={"schema_version": 1, "lms_course_id": "course-101", "pipeline": "course"},
        run_id="run-course-1",
    )
    assert _lms_ids(store, "course") == ("course-101", None)
    assert _track_for("custom_course_step", "course") == "course"
    assert _track_for("custom_lesson_step", "lesson") == "lesson_track"


def test_repeated_delivery_same_attempt_is_idempotent(job, halted, runs_root):
    validator = _notification_validator()
    notifier = StubNotifier()
    delivery = ReviewPageDelivery(notifier=notifier)
    engine, result = halted(job, delivery)
    store = RunStore.open(runs_root, result.run_id)

    first = delivery.deliveries[-1]["notification_payload"]
    again = delivery.deliver(store, engine.registry, SCRIPT_REVIEW)["notification_payload"]
    validator.validate(first)
    validator.validate(again)
    assert first["idempotency_key"] == again["idempotency_key"]
