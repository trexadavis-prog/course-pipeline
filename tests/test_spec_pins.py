"""SPEC_CHAIN_HASH_MATCH: a pinned spec must load with the pinned digest."""

from __future__ import annotations

import hashlib
from types import SimpleNamespace

import pytest
from gate_helpers import step

from lesson_engine.errors import JobFileError
from lesson_engine.gates.preflight import SpecPresenceGate
from lesson_engine.gates.protocol import GateContext
from lesson_engine.job import JobFile

SPEC = "# Draft spec\n\nWrite the lesson."
DIGEST = hashlib.sha256(SPEC.encode("utf-8")).hexdigest()


def job_with_pins(job_dict, pins) -> JobFile:
    data = dict(job_dict)
    data["options"] = {**job_dict["options"], "spec_pins": pins}
    return JobFile.from_dict(data)


def test_spec_pins_default_to_none(job):
    assert dict(job.options.spec_pins) == {}


def test_spec_pins_round_trip(job_dict):
    job = job_with_pins(job_dict, {"stages/draft.md": DIGEST.upper()})
    assert dict(job.options.spec_pins) == {"stages/draft.md": DIGEST}
    assert job.options.to_dict()["spec_pins"] == {"stages/draft.md": DIGEST}


@pytest.mark.parametrize("bad", [["stages/draft.md"], "abc", 7])
def test_spec_pins_must_be_a_mapping(job_dict, bad):
    with pytest.raises(JobFileError, match="spec_pins"):
        job_with_pins(job_dict, bad)


@pytest.mark.parametrize("digest", ["abc123", DIGEST[:-1], DIGEST + "0", "g" * 64, ""])
def test_a_pin_must_be_a_sha256_hex_digest(job_dict, digest):
    with pytest.raises(JobFileError, match="sha256"):
        job_with_pins(job_dict, {"stages/draft.md": digest})


def _ctx(job, docs):
    return GateContext(
        step_id="draft",
        step=step(),
        job=job,
        raw_output="",
        blocks={},
        spec_docs=tuple(docs),
        spec_chain=tuple(str(d.path) for d in docs),
    )


def doc(path: str = "stages/draft.md", text: str = SPEC):
    return SimpleNamespace(
        path=path, text=text, sha256=hashlib.sha256(text.encode("utf-8")).hexdigest()
    )


def test_a_matching_pin_passes_and_is_recorded(job_dict):
    job = job_with_pins(job_dict, {"stages/draft.md": DIGEST})
    verdict = SpecPresenceGate().evaluate(_ctx(job, [doc()]))
    assert verdict.passed, [f.code for f in verdict.findings]
    assert verdict.metadata["pinned"] == {"stages/draft.md": DIGEST}


def test_a_pinned_spec_that_loads_differently_is_a_hard_stop(job_dict):
    job = job_with_pins(job_dict, {"stages/draft.md": DIGEST})
    changed = doc(text=SPEC + "\n\nOne more rule.")
    verdict = SpecPresenceGate().evaluate(_ctx(job, [changed]))
    assert not verdict.passed
    assert [f.code for f in verdict.errors] == ["spec_hash_mismatch"]
    assert "stages/draft.md" in verdict.errors[0].message


def test_unpinned_specs_are_recorded_but_not_compared(job):
    other = doc(path="stages/all-phases.md", text="# Shared rules")
    verdict = SpecPresenceGate().evaluate(_ctx(job, [doc(), other]))
    assert verdict.passed
    assert verdict.metadata["pinned"] == {}
    assert verdict.metadata["pins_required"] is False
    assert set(verdict.metadata["shas"]) == {"stages/draft.md", "stages/all-phases.md"}


def test_a_live_emit_requires_every_loaded_spec_to_be_pinned(job_dict):
    live = job_with_pins(job_dict, {"stages/draft.md": DIGEST}).with_options(dry_run_emit=False)
    other = doc(path="stages/all-phases.md", text="# Shared rules")
    verdict = SpecPresenceGate().evaluate(_ctx(live, [doc(), other]))

    assert not verdict.passed
    assert [f.code for f in verdict.errors] == ["spec_pin_missing"]
    assert "stages/all-phases.md" in verdict.errors[0].message
    assert verdict.metadata["pins_required"] is True
    assert verdict.metadata["unpinned"] == ["stages/all-phases.md"]


def test_only_the_pinned_document_is_compared(job_dict):
    job = job_with_pins(job_dict, {"stages/draft.md": DIGEST})
    other = doc(path="stages/all-phases.md", text="# Shared rules")
    verdict = SpecPresenceGate().evaluate(_ctx(job, [doc(), other]))
    assert verdict.passed
    assert list(verdict.metadata["pinned"]) == ["stages/draft.md"]
