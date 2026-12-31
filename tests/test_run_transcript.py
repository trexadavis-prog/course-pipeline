"""What the run loop writes down as it goes.

``RunTranscript`` is a parameter object, so there is not much to ask it. What
is worth pinning is the part the run loop depends on: it starts empty, it keeps
the order things happened in, and a gate that is judged twice leaves two
records rather than one. Everything past that belongs to the engine tests,
which drive a run and read the ``RunResult`` that comes out.
"""

from __future__ import annotations

from lesson_engine.engine import RunTranscript


def test_a_new_transcript_has_recorded_nothing():
    transcript = RunTranscript()

    assert transcript.stages == []
    assert transcript.checkpoints == []
    assert transcript.quality_checks == []
    assert transcript.emit is None


def test_each_kind_of_record_lands_in_its_own_list():
    transcript = RunTranscript()

    transcript.stage({"step_id": "stage-1-skill-1"})
    transcript.checkpoint({"checkpoint": "step_1_script_review"})
    transcript.quality_check_attempt({"attempt": 1})

    assert transcript.stages == [{"step_id": "stage-1-skill-1"}]
    assert transcript.checkpoints == [{"checkpoint": "step_1_script_review"}]
    assert transcript.quality_checks == [{"attempt": 1}]


def test_records_keep_the_order_they_happened_in():
    transcript = RunTranscript()

    transcript.stage({"step_id": "stage-1-skill-1"})
    transcript.stage({"step_id": "stage-1-skill-1.2"})
    transcript.stage({"step_id": "stage-2-skill-2"})

    assert [summary["step_id"] for summary in transcript.stages] == [
        "stage-1-skill-1",
        "stage-1-skill-1.2",
        "stage-2-skill-2",
    ]


def test_a_gate_judged_twice_leaves_both_attempts():
    """One record per judge attempt, not one per gate: the retry is the point."""
    transcript = RunTranscript()

    transcript.quality_check_attempt({"attempt": 1, "status": "FAIL"})
    transcript.quality_check_attempt({"attempt": 2, "status": "PASS"})

    assert [record["attempt"] for record in transcript.quality_checks] == [1, 2]


def test_two_transcripts_do_not_share_their_lists():
    """Mutable defaults on a dataclass are a classic; this is the guard."""
    first = RunTranscript()
    second = RunTranscript()

    first.stage({"step_id": "stage-1-skill-1"})

    assert second.stages == []
