"""Durable run-artifact mirror contract."""

from __future__ import annotations

import shutil
from pathlib import Path

from review_helpers import approval_from_payload, checkpoint_payload, resume_approving

from lesson_engine.approvals import FileApprovalProvider, StubOversightHook
from lesson_engine.config import load_config
from lesson_engine.engine import Engine, build_run_mirror
from lesson_engine.gcs_store import GCSRunArtifactMirror
from lesson_engine.generators import FakeGenerator
from lesson_engine.runstore import RunStore

REGISTRY_PATH = Path(__file__).resolve().parent.parent / "registry"


class MemoryRunMirror:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}

    def write(self, run_id: str, relpath: str, local_path: Path) -> None:
        self.objects[(run_id, relpath)] = local_path.read_bytes()

    def restore(self, run_id: str, root: Path) -> Path | None:
        files = {
            relpath: content
            for (stored_run_id, relpath), content in self.objects.items()
            if stored_run_id == run_id
        }
        if not files:
            return None
        target = root / run_id
        for relpath, content in files.items():
            path = target / relpath
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        return target


def test_every_run_artifact_write_is_mirrored_immediately(tmp_path: Path) -> None:
    mirror = MemoryRunMirror()
    store = RunStore.create(
        tmp_path / "local", job={"schema_version": 1}, run_id="run-123", mirror=mirror
    )

    store.write_raw_output("draft", "draft output")

    assert ("run-123", "job.json") in mirror.objects
    assert ("run-123", "run.json") in mirror.objects
    assert mirror.objects[("run-123", "stages/draft/raw_output.txt")] == b"draft output"


def test_a_new_process_can_restore_a_run_from_the_mirror(tmp_path: Path) -> None:
    mirror = MemoryRunMirror()
    store = RunStore.create(
        tmp_path / "first", job={"schema_version": 1}, run_id="run-123", mirror=mirror
    )
    store.write_raw_output("draft", "durable output")

    restored = RunStore.open(tmp_path / "replacement", "run-123", mirror=mirror)

    assert restored.record.run_id == "run-123"
    assert restored.read_raw_output("draft") == "durable output"


def test_engine_start_and_resume_use_the_configured_mirror(tmp_path: Path, job, engine_factory):
    """A run written by one container is resumable from another via the mirror alone."""
    mirror = MemoryRunMirror()
    engine = engine_factory(job, run_mirror=mirror)
    engine.oversight = StubOversightHook(pause_before={"stage-1-skill-1.2"})

    result = engine.start(job, run_id="run-mirrored")

    assert result.halted_at == "stage-1-skill-1.2"
    assert ("run-mirrored", "run.json") in mirror.objects
    assert ("run-mirrored", "stages/stage-1-skill-1/raw_output.txt") in mirror.objects
    # the GOSPEL PRINCIPLE & BREAK SELECTION decision and its selections travel with the run
    assert ("run-mirrored", "checkpoints/gospel_principle_selection.json") in mirror.objects
    assert ("run-mirrored", "stages/gospel_principle_selection/sentinels.json") in mirror.objects
    assert ("run-mirrored", "registers.json") in mirror.objects

    # The first container's disk is gone; only the mirror survives.
    shutil.rmtree(engine.runs_root)
    replacement = engine_factory(job, run_mirror=mirror)
    resumed = replacement.resume("run-mirrored")

    assert resumed.run_id == "run-mirrored"
    assert resumed.status == "complete", resumed.message
    assert resumed.run_dir == replacement.runs_root / "run-mirrored"


def test_approval_decisions_are_run_artifacts_that_survive_replacement(
    tmp_path: Path, job, engine_factory
) -> None:
    """ADR 0003: a human decision is written through the RunStore so the mirror
    carries it to whichever container resumes the run."""
    mirror = MemoryRunMirror()
    engine = engine_factory(
        job, run_mirror=mirror, approvals=lambda store: FileApprovalProvider(store.path)
    )
    halted = engine.start(job, run_id="run-approved")
    assert halted.status == "halted"
    assert halted.halted_at == "gospel_principle_selection"

    # The reviewer's decision lands on the first container ...
    store = RunStore.open(engine.runs_root, "run-approved", mirror=mirror)
    store.write_approval(
        "gospel_principle_selection",
        approval_from_payload(checkpoint_payload(store.path, "gospel_principle_selection")),
    )
    assert ("run-approved", "approvals/gospel_principle_selection.json") in mirror.objects

    # ... whose disk then disappears before anyone resumes.
    shutil.rmtree(engine.runs_root)
    replacement = engine_factory(
        job, run_mirror=mirror, approvals=lambda store: FileApprovalProvider(store.path)
    )
    resumed = replacement.resume("run-approved")

    # The replacement picked up the decision and ran on to the next review.
    assert resumed.status == "halted", resumed.message
    assert resumed.halted_at == "lesson_plan_review"
    assert (
        replacement.runs_root / "run-approved" / "approvals" / "gospel_principle_selection.json"
    ).is_file()

    final, visited = resume_approving(replacement, resumed)
    assert final.status == "complete", final.message
    assert visited == [
        "lesson_plan_review",
        "apply_it_selection",
        "apply_it_cleanup_review",
        "assessment_selection",
        "final_lesson_approval",
        "script_review",
        "technical_script_edit",
        "video_handoff",
        "final_course_review",
    ]


def test_engine_builds_no_mirror_without_a_runs_bucket(job) -> None:
    config = load_config({}, env={})
    assert build_run_mirror(config) is None
    engine = Engine.build(job, config=config, registry_path=REGISTRY_PATH, agent=FakeGenerator())
    assert engine.run_mirror is None


def test_engine_builds_a_gcs_mirror_only_from_the_runs_bucket_setting() -> None:
    config = load_config({}, env={"LESSON_ENGINE_RUNS_BUCKET": "gs://durable-runs"})
    mirror = build_run_mirror(config)
    assert isinstance(mirror, GCSRunArtifactMirror)
    assert mirror.bucket_name == "durable-runs"
    assert mirror.prefix == "runs"
