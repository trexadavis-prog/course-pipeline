"""Job file parse + validation: the entry contract."""

from __future__ import annotations

import json

import pytest

from lesson_engine.errors import JobFileError
from lesson_engine.job import JobFile


def test_parses_yaml_job_file(tmp_path, job_dict):
    import yaml

    path = tmp_path / "job.yaml"
    path.write_text(yaml.safe_dump(job_dict), encoding="utf-8")

    job = JobFile.from_file(path)

    assert job.lesson.unit == "unit-01"
    assert job.lesson.lesson_id == "u01-l01"
    assert job.lesson.phase == "core"
    assert job.lesson.lesson_type == "concept"
    assert job.lesson.standards == ("TS-1",)
    assert job.source_bundle.kind == "path"
    assert job.options.model == "mock"
    assert job.options.dry_run_emit is True
    assert job.origin == str(path)


def test_parses_json_job_file(job_file):
    job = JobFile.from_file(job_file)
    assert job.lesson.lesson_id == "u01-l01"


def test_defaults_are_offline_and_safe(job_dict):
    job_dict.pop("options")
    job = JobFile.from_dict(job_dict)
    assert job.options.model == "mock"
    assert job.options.dry_run_emit is True
    assert job.options.spec_source.startswith("local:")


@pytest.mark.parametrize("missing", ["unit", "lesson_id", "phase", "lesson_type"])
def test_lesson_identity_fields_are_required(job_dict, missing):
    job_dict["lesson"].pop(missing)
    with pytest.raises(JobFileError, match=missing):
        JobFile.from_dict(job_dict)


def test_missing_source_bundle_is_rejected(job_dict):
    job_dict.pop("source_bundle")
    with pytest.raises(JobFileError, match="source_bundle"):
        JobFile.from_dict(job_dict)


def test_a_topic_plus_standards_bundle_is_not_a_special_case(job_dict):
    """A lesson may start from only a topic + standards; the bundle just says so."""
    job_dict["source_bundle"] = {"kind": "inline", "location": "topic: photosynthesis"}
    job = JobFile.from_dict(job_dict)
    assert job.source_bundle.kind == "inline"
    assert job.source_bundle.reference_docs == ()


def test_unknown_keys_are_rejected(job_dict):
    job_dict["batch"] = ["u01-l01", "u01-l02"]
    with pytest.raises(JobFileError, match="unknown keys"):
        JobFile.from_dict(job_dict)


def test_unknown_option_is_rejected(job_dict):
    job_dict["options"]["celebrations"] = True
    with pytest.raises(JobFileError, match="unknown keys in options"):
        JobFile.from_dict(job_dict)


def test_bad_model_option_is_rejected(job_dict):
    job_dict["options"]["model"] = "sorta-real"
    with pytest.raises(JobFileError, match="model"):
        JobFile.from_dict(job_dict)


def test_schema_version_must_match(job_dict):
    job_dict["schema_version"] = 99
    with pytest.raises(JobFileError, match="schema_version"):
        JobFile.from_dict(job_dict)


def test_missing_file_is_reported(tmp_path):
    with pytest.raises(JobFileError, match="not found"):
        JobFile.from_file(tmp_path / "nope.yaml")


def test_bad_suffix_is_reported(tmp_path):
    path = tmp_path / "job.txt"
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(JobFileError, match=r"must be \.yaml"):
        JobFile.from_file(path)


def test_malformed_json_is_reported(tmp_path):
    path = tmp_path / "job.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(JobFileError, match="not valid JSON"):
        JobFile.from_file(path)


def test_with_options_overrides_only_given_values(job):
    updated = job.with_options(model="real", dry_run_emit=None)
    assert updated.options.model == "real"
    assert updated.options.dry_run_emit is True
    assert updated.lesson == job.lesson


def test_round_trips_through_dict(job_dict):
    job = JobFile.from_dict(job_dict)
    again = JobFile.from_dict(json.loads(json.dumps(job.to_dict())))
    assert again.to_dict() == job.to_dict()


def test_route_reason_defaults_to_standard(job_dict):
    job = JobFile.from_dict(job_dict)
    assert job.options.route_reason == "standard"
    assert job.to_dict()["options"]["route_reason"] == "standard"


@pytest.mark.parametrize(
    "reason", ["gold_fixture", "capstone", "nuanced", "voice_rescue", "sensitive_faith_source"]
)
def test_the_classified_reasons_are_requestable(job_dict, reason):
    job_dict["options"]["route_reason"] = reason
    assert JobFile.from_dict(job_dict).options.route_reason == reason


def test_an_arbitrary_route_reason_is_rejected(job_dict):
    job_dict["options"]["route_reason"] = "the model asked nicely"
    with pytest.raises(JobFileError, match=r"options\.route_reason"):
        JobFile.from_dict(job_dict)
