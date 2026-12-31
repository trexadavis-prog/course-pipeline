"""Narrow adapter between Google Agent Runtime and the Lesson Engine."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from lesson_engine.approvals import ApprovalProvider
from lesson_engine.config import EngineConfig, load_config
from lesson_engine.engine import Engine, RunResult
from lesson_engine.errors import EngineError
from lesson_engine.gcs_store import build_run_mirror
from lesson_engine.job import JobFile
from lesson_engine.notifier import notifier_destination_configured
from lesson_engine.review import (
    ReviewDesk,
    ReviewOutcome,
    ReviewPacket,
    ReviewPageDelivery,
    Submission,
)
from lesson_engine.runstore import RunArtifactMirror, RunStore


class LessonEngineAdapter:
    """Execute exactly one validated, dry-run lesson job payload."""

    def __init__(
        self,
        *,
        config: EngineConfig | None = None,
        registry_path: Path | str | None = None,
        runs_root: Path | str | None = None,
        approvals: ApprovalProvider | Callable[[RunStore], ApprovalProvider] | None = None,
    ):
        self.config = config or load_config()
        self.registry_path = Path(registry_path) if registry_path else Path("registry")
        self.runs_root = Path(runs_root) if runs_root else self.config.runs_root
        # Left unset, ``Engine.build`` auto-approves a mocked run so it needs
        # nobody, and reads decisions off disk for a real one. A deployment
        # that wants the halt/review/resume cycle exercised *before* a real
        # model is pointed at it -- the practice dry run -- sets this to the
        # file provider and gets a mocked run that stops at every human node
        # like the real thing does.
        self.approvals = approvals

    def _resolve_job(
        self,
        job_or_spec: Mapping[str, Any] | JobFile,
        overrides: Mapping[str, Any] | None = None,
    ) -> JobFile:
        if isinstance(job_or_spec, JobFile):
            job = job_or_spec
        elif isinstance(job_or_spec, Mapping):
            job = JobFile.from_dict(job_or_spec)
        else:
            raise EngineError(
                "Agent Runtime requires a complete job payload; server-local job paths "
                "are not accepted"
            )

        if overrides:
            job = job.with_options(**overrides)
        if not job.options.dry_run_emit:
            raise EngineError("Agent Runtime is dry-run only; live emission is disabled")
        if job.options.model != "mock" and self.config.runs_bucket is None:
            # ADR 0003: a container's disk is not durable. Without a mirror, a run
            # that halts for a human decision could never be resumed after the
            # replica is replaced, so a real-model run must not start.
            raise EngineError(
                "Agent Runtime requires durable run storage for non-mock runs; set "
                "LESSON_ENGINE_RUNS_BUCKET so halted runs and approval decisions "
                "survive container replacement"
            )
        if job.options.model != "mock" and not notifier_destination_configured(self.config):
            # The other half of the same argument (#58). Durable storage keeps
            # a halt recoverable; the notifier is what tells anyone it
            # happened. Without a destination the notifier records
            # ``delivered: False`` and the run waits forever on a person who
            # was never called -- a silence that looks exactly like a run
            # still working. Refuse at the door instead.
            raise EngineError(
                "Agent Runtime requires a notification destination for non-mock runs; "
                "set TEAMS_WEBHOOK_URL so a halted human node can page someone. "
                "Without it every escalation and review page is recorded with "
                "delivered: false and nobody is called"
            )
        return job

    # ---- resuming a run someone else's replica started -------------------
    def _mirror(self) -> RunArtifactMirror | None:
        """The bucket, when one is configured.

        Built here rather than left to ``Engine.build`` because the job has to
        be read back out of the run *before* an engine can be built for it,
        and on Agent Runtime that read is the mirror's restore.
        """
        return build_run_mirror(self.config)

    def _engine_for(self, run_id: str, mirror: RunArtifactMirror | None) -> Engine:
        """Rebuild the engine a halted run needs, from the run's own job.

        The stored job goes back through ``_resolve_job``, so a run cannot be
        resumed into a configuration the same payload would be refused for
        today -- if the runs bucket has since been unset, a real-model resume
        is refused here rather than half-completing onto a disk that is about
        to disappear.
        """
        store = RunStore.open(self.runs_root, run_id, mirror=mirror)
        job = self._resolve_job(store.record.job)
        return Engine.build(
            job,
            config=self.config,
            registry_path=self.registry_path,
            runs_root=self.runs_root,
            run_mirror=mirror,
            approvals=self.approvals,
            review_delivery=ReviewPageDelivery.from_config(self.config),
        )

    def _desk(self, run_id: str) -> tuple[ReviewDesk, RunArtifactMirror | None]:
        mirror = self._mirror()
        engine = self._engine_for(run_id, mirror)
        return (
            ReviewDesk(self.runs_root, engine.registry, advancer=engine, mirror=mirror),
            mirror,
        )

    def resume_lesson(self, run_id: str) -> RunResult:
        """Carry a halted run on from the last stage that passed its gates."""
        mirror = self._mirror()
        return self._engine_for(run_id, mirror).resume(run_id)

    def review_packet(self, run_id: str, *, node: str | None = None) -> ReviewPacket:
        """What the reviewer at ``node`` is shown; by default, wherever the run waits."""
        desk, _ = self._desk(run_id)
        return desk.packet(run_id, node)

    def submit_review(
        self,
        run_id: str,
        submission: Submission,
        *,
        node: str | None = None,
    ) -> ReviewOutcome:
        """Record a verdict and let the engine act on it, in one call.

        The desk does the refusing: a verdict the node does not offer, a
        reviewer who does not sit there, a send-back with no note or no defect
        category. None of that is re-implemented at the HTTP edge, so the
        route and the CLI cannot drift into disagreeing about what a valid
        decision is.
        """
        desk, _ = self._desk(run_id)
        return desk.decide(run_id, submission, node=node)

    def run_lesson(
        self,
        job_spec: Mapping[str, Any] | JobFile,
        *,
        run_id: str | None = None,
        overrides: Mapping[str, Any] | None = None,
    ) -> RunResult:
        """Run a single lesson through the complete engine pipeline."""
        job = self._resolve_job(job_spec, overrides)
        engine = Engine.build(
            job,
            config=self.config,
            registry_path=self.registry_path,
            runs_root=self.runs_root,
            run_mirror=self._mirror(),
            approvals=self.approvals,
            # A run that halts here is on a container the reviewer never sees.
            # The page goes into the run (mirrored to the bucket) and its
            # location to Teams, so the halt is findable from outside.
            review_delivery=ReviewPageDelivery.from_config(self.config),
        )
        return engine.start(job, run_id=run_id)
