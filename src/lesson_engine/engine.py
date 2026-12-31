"""The orchestrator: walks the data-driven pipeline for one lesson.

It owns control flow only -- stage behaviour lives in the registry + specs and is
executed by the single :class:`~lesson_engine.runner.StepRunner`. Checkpoints,
send-backs, oversight pauses, resume, and the emit hand-off are decided here.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar

from .approvals import (
    PAUSE,
    ApprovalProvider,
    AutoApproveProvider,
    FileApprovalProvider,
    OversightEvent,
    OversightHook,
    ReviewDelivery,
    StubOversightHook,
)
from .checkpoint_policy import CheckpointPolicy, Rejected, TooManySendBacks
from .commit_protocol import (
    RESERVATION_LEASE_SECONDS,
    CommitProtocol,
    PlacementRejected,
)
from .config import LEDGER_BACKEND_FIRESTORE, EngineConfig, load_config
from .emitters import (
    EmitResult,
    Emitter,
    build_emitter,
)
from .errors import EngineError, RegistryError, SourceBundleError
from .gate_load import escalation_load
from .gates import (
    CheckpointGate,
    GateContext,
    GateRegistry,
    default_gate_registry,
)
from .gates.checkpoint import (
    STATUS_APPROVED,
    STATUS_HALTED,
    STATUS_SENT_BACK,
)
from .gates.quality_check import (
    QUALITY_CHECK_PURPOSE,
    GeneratorQualityChecker,
    QualityChecker,
    QualityCheckGate,
)
from .gcs_store import build_run_mirror
from .generators import GeneratorRunner, build_generator_runner
from .intake import (
    AutoDeliveryProvider,
    FileIntakeProvider,
    IntakeError,
    IntakeProvider,
    NoIntakeProvider,
)
from .job import JobFile
from .ladder import CallBudget, CallCapReached
from .ledger import LedgerWriter, LedgerWriterProtocol
from .quality_check_policy import CannotJudge, Passed, QualityCheckPolicy, StopForHuman
from .registry import Pipeline, PipelineStep, StepRegistry
from .runner import StageOutcome, StepRunner
from .runstate import RunStatus
from .runstore import (
    STATUS_COMPLETE,
    STATUS_FAILED,
    STATUS_PASSED,
    STATUS_PENDING,
    STATUS_RUNNING,
    STATUS_SKIPPED,
    RunArtifactMirror,
    RunStore,
)
from .runstore import (
    STATUS_HALTED as RUN_HALTED,
)
from .sentinels import ApprovalStamp, SentinelBlock
from .source_bundle import LoadedSourceBundle, SourceBundleLoader
from .specs import SpecDoc, SpecLoader, parse_spec_source
from .stage_attempt import APPROVED_INPUTS_GATE_ID, approved_inputs_verdict
from .structure import StructureSchema
from .trajectory import KIND_EXTERNAL, Trajectory

_Provider = TypeVar("_Provider")


def _resolve_provider(
    value: _Provider | Callable[[RunStore], _Provider], store: RunStore
) -> _Provider:
    """A provider, or a factory that builds one for this run's store.

    Providers are told apart from factories by the ``request`` method every
    provider protocol declares; a bare callable without one is the factory.
    """
    if callable(value) and not hasattr(value, "request"):
        return value(store)
    return value  # type: ignore[return-value]


RUN_REJECTED = RunStatus.REJECTED

DEFAULT_REGISTRY_PATH = Path("registry")


def build_ledger_writer(
    config: EngineConfig,
    *,
    run_id: str,
    run_dir: Path,
    ledger_path: Path | None = None,
) -> LedgerWriterProtocol:
    """Open the commitment ledger for one run on the configured backend.

    ``sqlite`` (the default) opens ``ledger_path`` or, for a run-local ledger,
    the file inside ``run_dir``. ``firestore`` is used only when
    ``LESSON_ENGINE_LEDGER_BACKEND`` names it; it never engages because a GCP
    project happens to be configured.
    """
    backend = config.ledger_backend
    if backend == LEDGER_BACKEND_FIRESTORE:
        from .firestore_ledger import FirestoreLedgerWriter

        return FirestoreLedgerWriter.from_project(
            config.firestore_project,
            collection=config.firestore_collection,
            run_id=run_id,
        )
    if ledger_path is not None:
        return LedgerWriter(ledger_path, run_id=run_id)
    if config.ledger_is_run_local:
        return LedgerWriter.in_directory(run_dir, run_id=run_id)
    return LedgerWriter(config.ledger_path, run_id=run_id)


def build_source_bundle_loader(config: EngineConfig) -> SourceBundleLoader:
    """The loader for approved source kinds. ``gcs`` reads lazily through the
    project the runtime already uses for its runs bucket, when one is set."""
    from .gcs_store import GCSObjectReader

    return SourceBundleLoader(
        Path.cwd(), gcs_reader=GCSObjectReader(project=config.firestore_project)
    )


def _seed_skill_version(skill_dir: str, spec_docs: Mapping[str, str]) -> str | None:
    """Content digest of the static pinned spec files under ``skill_dir``."""
    prefix = skill_dir.strip("/") + "/"
    own = {path: sha for path, sha in spec_docs.items() if path.startswith(prefix)}
    if not own:
        return None
    digest = hashlib.sha256()
    for relpath in sorted(own):
        digest.update(relpath.encode("utf-8"))
        digest.update(b"\0")
        digest.update(own[relpath].encode("utf-8"))
        digest.update(b"\n")
    return f"git:{digest.hexdigest()[:12]}"


@dataclass
class RunResult:
    """The outcome of a run attempt."""

    run_id: str
    status: str
    run_dir: Path
    stages: list[dict[str, Any]] = field(default_factory=list)
    checkpoints: list[dict[str, Any]] = field(default_factory=list)
    #: One record per checker attempt, in the order they happened.
    quality_checks: list[dict[str, Any]] = field(default_factory=list)
    #: The run.json index of every trajectory written (``trajectories/`` holds
    #: the records). Empty on a completed run is impossible: see ``_finish``.
    trajectories: list[dict[str, Any]] = field(default_factory=list)
    #: step_id -> the skill version each stage ran under (``git:<sha12>``
    #: digest of the static pinned skill files). Every artifact records its
    #: skill version.
    skill_versions: dict[str, str] = field(default_factory=dict)
    emit: EmitResult | None = None
    halted_at: str | None = None
    awaiting_checkpoints: tuple[str, ...] = field(default_factory=tuple)
    message: str = ""
    #: Where the reviewer was pointed when the run halted at a human node:
    #: the page path, its durable URI and the notification record. None when
    #: the run did not halt for a person, or no delivery was wired.
    review: dict[str, Any] | None = None

    @property
    def ok(self) -> bool:
        return self.status == STATUS_COMPLETE

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "status": self.status,
            "run_dir": str(self.run_dir),
            "stages": self.stages,
            "checkpoints": self.checkpoints,
            "quality_checks": self.quality_checks,
            "trajectories": self.trajectories,
            "skill_versions": dict(self.skill_versions),
            "emit": self.emit.to_dict() if self.emit else None,
            "halted_at": self.halted_at,
            "awaiting_checkpoints": list(self.awaiting_checkpoints),
            "message": self.message,
            "review": self.review,
        }


@dataclass
class RunTranscript:
    """What the run has done so far, gathered as it goes.

    The run loop used to carry three lists and an emit result by hand and pass
    them to every exit, and there are fourteen exits. Nothing checked that a
    new one passed all of them: a branch that forgot ``quality_checks=`` dropped
    the judge attempts silently -- no error, no failing test, just a thinner
    ``run.json``. There is nothing left to forget, because
    :meth:`Engine._finish` reads them off the transcript instead of being
    handed them.

    A parameter object, deliberately. It gathers; it decides nothing. The
    moment a method here answers a question about the run rather than writing
    something down, the rule belongs in a policy module, next to
    :mod:`lesson_engine.checkpoint_policy` and
    :mod:`lesson_engine.quality_check_policy`.
    """

    stages: list[dict[str, Any]] = field(default_factory=list)
    checkpoints: list[dict[str, Any]] = field(default_factory=list)
    #: One record per checker attempt, in the order they happened.
    quality_checks: list[dict[str, Any]] = field(default_factory=list)
    #: The emit, once a run gets that far. Still ``None`` on every exit before.
    emit: EmitResult | None = None

    def stage(self, summary: dict[str, Any]) -> None:
        """Record one stage that finished."""
        self.stages.append(summary)

    def checkpoint(self, record: dict[str, Any]) -> None:
        """Record one reviewer decision."""
        self.checkpoints.append(record)

    def quality_check_attempt(self, record: dict[str, Any]) -> None:
        """Record one checker attempt. A check that retries appends each one."""
        self.quality_checks.append(record)


@dataclass
class _QualityCheckStep:
    """What the run loop does after a quality check has been consulted."""

    PASSED = "passed"
    RETRY = "retry"
    HUMAN = "human"
    FAILED = "failed"

    kind: str
    target: str | None = None
    gate: CheckpointGate | None = None
    message: str = ""


@dataclass(frozen=True)
class _Awaiting:
    """Declared work that has not come back into the run yet.

    Not a failure: filming takes days. The run halts where a person can
    resume it once the work exists, which is the same thing an unanswered
    checkpoint does.
    """

    message: str


class Engine:
    """Wires the seams together and runs one lesson."""

    #: How long another run's ``running`` record may go untouched before this
    #: one may reclaim its ledger reservations (ADR 0001). An attribute rather
    #: than a constant so a test can compress it; nothing in the engine's
    #: configuration sets it, because the right value is a property of how
    #: often a run writes, not of where it is deployed.
    reservation_lease_seconds: float = RESERVATION_LEASE_SECONDS

    def __init__(
        self,
        *,
        registry: StepRegistry,
        agent: GeneratorRunner,
        spec_loader: SpecLoader,
        emitter: Emitter,
        config: EngineConfig,
        gate_registry: GateRegistry | None = None,
        approvals: ApprovalProvider | Callable[[RunStore], ApprovalProvider] | None = None,
        intake: IntakeProvider | Callable[[RunStore], IntakeProvider] | None = None,
        oversight: OversightHook | None = None,
        ledger_path: str | Path | None = None,
        runs_root: str | Path | None = None,
        structure: StructureSchema | None = None,
        runner_factory: Callable[..., StepRunner] | None = None,
        run_mirror: RunArtifactMirror | None = None,
        ledger_factory: Callable[[str, Path], LedgerWriterProtocol] | None = None,
        source_bundle_loader: SourceBundleLoader | None = None,
        quality_checker: QualityChecker | None = None,
        review_delivery: ReviewDelivery | None = None,
    ):
        self.registry = registry
        #: The quality checks' rules: the retry ladder, the two overrides that
        #: protect a person's decision, and which stage owes a finding.
        #: Pure, so those questions can be asked without an engine.
        self._quality_policy = QualityCheckPolicy(registry.defect_owners)
        #: The same split for a reviewer's decision: whose edit is whose, which
        #: steps an approval stamps, when a send-back is one too many, and what
        #: the run says when a checkpoint ends it. Also pure.
        self._checkpoint_policy = CheckpointPolicy()
        #: Who answers a quality check. Default: one model call through the same
        #: generator runner the stages use, so it is routed and recorded like any
        #: call. Tests pass a scripted checker.
        self.quality_checker: QualityChecker = quality_checker or GeneratorQualityChecker(agent)
        #: Builds the per-run step runner. Defaults to A's `StepRunner`, so
        #: nothing changes for callers that do not pass one. `lesson_engine.
        #: ladder.ladder_runner_factory` returns one that walks the full
        #: failure ladder (pre-flight, repair retries, escalation) using the
        #: same constructor arguments.
        self.runner_factory = runner_factory or StepRunner
        self.agent = agent
        self.spec_loader = spec_loader
        self.emitter = emitter
        #: The committed course-structure schema, when one is wired. Placement
        #: is validated against it before ANY emit; wrong-place emission is a
        #: gate failure, not a warning. None means the seam is not yet active
        #: (the real snapshot is a separate, tracked task).
        self.structure = structure
        self.config = config
        self.gate_registry = gate_registry or default_gate_registry()
        self._approvals = approvals
        #: Where work handed back from outside comes from -- the studio's
        #: video links today. The default waits rather than inventing them,
        #: so an engine nobody has handed anything to halts instead of
        #: assembling a lesson page with no video on it.
        self._intake: IntakeProvider | Callable[[RunStore], IntakeProvider] = (
            intake if intake is not None else NoIntakeProvider()
        )
        self.oversight = oversight or StubOversightHook()
        #: Who puts a halted human node in front of its reviewer. The engine
        #: cannot render the page itself -- the review surface sits on its own
        #: layer line -- so the composition root (the CLI, the Agent Runtime
        #: adapter) wires ``ReviewPageDelivery`` here. With none wired the run
        #: still halts, and records that nobody was told.
        self.review_delivery = review_delivery
        # A run-local ledger has no path until the run directory exists, so it
        # stays None here and is resolved in _execute, the one funnel start and
        # resume share. The engine holds a path, never an open database.
        self.ledger_path: Path | None = (
            None
            if config.ledger_is_run_local
            else Path(ledger_path if ledger_path is not None else config.ledger_path)
        )
        self._writer: LedgerWriterProtocol | None = None
        #: Builds the run's ledger writer. Defaults to the configured backend
        #: (SQLite unless LESSON_ENGINE_LEDGER_BACKEND=firestore); tests and
        #: embedders may supply their own to run against any conforming store.
        self.ledger_factory: Callable[[str, Path], LedgerWriterProtocol] = (
            ledger_factory or self._default_ledger_factory
        )
        self.runs_root = Path(runs_root or config.runs_root)
        #: Durable copy of every run-directory write. Built from
        #: LESSON_ENGINE_RUNS_BUCKET only when that key is set, so local
        #: development never imports Google libraries or needs credentials.
        self.run_mirror: RunArtifactMirror | None = (
            run_mirror if run_mirror is not None else build_run_mirror(config)
        )
        #: Turns the job's source-bundle pointer into loaded, hashed content
        #: before the first stage. Repository-relative paths resolve against
        #: the process working directory; ``gcs`` bundles read through the
        #: lazily constructed Cloud Storage reader.
        self.source_bundle_loader: SourceBundleLoader = (
            source_bundle_loader
            if source_bundle_loader is not None
            else build_source_bundle_loader(config)
        )

    # ---- wiring --------------------------------------------------------
    @classmethod
    def build(
        cls,
        job: JobFile,
        *,
        config: EngineConfig | None = None,
        registry_path: str | Path = DEFAULT_REGISTRY_PATH,
        agent: GeneratorRunner | None = None,
        emitter: Emitter | None = None,
        approvals: ApprovalProvider | Callable[[RunStore], ApprovalProvider] | None = None,
        intake: IntakeProvider | Callable[[RunStore], IntakeProvider] | None = None,
        oversight: OversightHook | None = None,
        ledger_path: str | Path | None = None,
        runs_root: str | Path | None = None,
        structure: StructureSchema | str | Path | None = None,
        gate_suite: bool = True,
        run_mirror: RunArtifactMirror | None = None,
        ledger_factory: Callable[[str, Path], LedgerWriterProtocol] | None = None,
        source_bundle_loader: SourceBundleLoader | None = None,
        quality_checker: QualityChecker | None = None,
        review_delivery: ReviewDelivery | None = None,
    ) -> Engine:
        """Wire an engine from a job file.

        ``gate_suite`` selects the runner. On (the default) walks the full
        failure ladder from :mod:`lesson_engine.ladder` -- pre-flight hard
        stop, repair retries capped per registry row, Teams escalation. Off
        falls back to A's
        :class:`~lesson_engine.runner.StepRunner`, which is still what the
        engine's own unit tests exercise.
        """
        config = config or load_config()
        registry = StepRegistry.load(registry_path)
        spec_source = parse_spec_source(job.options.spec_source, token=config.get("github_token"))
        agent = agent or build_generator_runner(job.options.model, config)
        if structure is None:
            structure = config.get("structure_schema")
        if structure is not None and not isinstance(structure, StructureSchema):
            structure = StructureSchema.load(structure)
        emitter = emitter or build_emitter(
            job.options.emitter or config.default_emitter,
            config,
            dry_run=job.options.dry_run_emit,
        )
        if approvals is None and job.options.model == "mock":
            # Mocked mode auto-passes approvals so runs stay zero-touch.
            approvals = AutoApproveProvider()
        if approvals is None:
            approvals = lambda store: FileApprovalProvider(store.path)  # noqa: E731
        if intake is None and job.options.model == "mock":
            # No camera behind a mocked run. The stand-in says so in every
            # link it writes, so a mocked page cannot pass for a filmed one.
            intake = AutoDeliveryProvider()
        if intake is None:
            intake = lambda store: FileIntakeProvider(store.path)  # noqa: E731

        runner_factory = None
        if gate_suite:
            from .ladder import ladder_runner_factory
            from .notifier import TeamsNotifier, post_webhook

            # One budget for the whole build, because the cap is per lesson and
            # an engine is built per lesson. Unset means uncapped, which is what
            # every run does today until somebody chooses a number.
            #
            # The real transport is injected here and nowhere else. The
            # notifier still posts nothing until TEAMS_WEBHOOK_URL is set, so a
            # test that builds an engine stays offline.
            runner_factory = ladder_runner_factory(
                notifier=TeamsNotifier.from_config(config, transport=post_webhook),
                budget=CallBudget(cap=config.call_cap),
            )

        return cls(
            registry=registry,
            agent=agent,
            spec_loader=SpecLoader(spec_source),
            emitter=emitter,
            config=config,
            approvals=approvals,
            intake=intake,
            oversight=oversight,
            ledger_path=ledger_path,
            runs_root=runs_root,
            structure=structure,
            runner_factory=runner_factory,
            run_mirror=run_mirror,
            ledger_factory=ledger_factory,
            source_bundle_loader=source_bundle_loader,
            quality_checker=quality_checker,
            review_delivery=review_delivery,
        )

    def _delivered_types(self, names: Sequence[str]) -> dict[str, str]:
        """The block type each delivered name is declared with downstream.

        The pipeline says a block comes back; the registry row that reads it
        says what shape it is. Taking the type from the consumer rather than
        from the delivery means the studio cannot change a block's type by
        handing back something else.
        """
        types: dict[str, str] = {}
        for step in self.registry.steps:
            for spec in step.input_contract:
                if spec.name in names:
                    types[spec.name] = spec.type
        return types

    def _intake_provider(self, store: RunStore) -> IntakeProvider:
        return _resolve_provider(self._intake, store)

    def _approval_provider(self, store: RunStore) -> ApprovalProvider:
        return _resolve_provider(self._approvals, store)  # type: ignore[return-value]

    # ---- entry points --------------------------------------------------
    def start(self, job: JobFile, *, run_id: str | None = None) -> RunResult:
        """Begin a fresh run from a job file."""
        # Resolving the whole pipeline up front turns a bad phase/lesson_type into
        # an immediate, readable error rather than a mid-run surprise.
        # The job names its lane (`lesson` or `course`); the registry refuses
        # a parked or unknown name here, before a run directory exists.
        pipeline = self._pipeline_for(job)
        self.registry.resolve_pipeline(
            job.lesson.phase, job.lesson.lesson_type, pipeline=job.pipeline
        )

        store = RunStore.create(
            self.runs_root,
            job=job.to_dict(),
            pipeline=pipeline.to_list(),
            run_id=run_id,
            mirror=self.run_mirror,
        )
        store.note("run_started", spec_source=job.options.spec_source, model=job.options.model)
        return self._execute(store, job)

    def resume(self, run_id: str) -> RunResult:
        """Resume from the last stage that passed its gates."""
        store = RunStore.open(self.runs_root, run_id, mirror=self.run_mirror)
        job = JobFile.from_dict(store.record.job, origin=str(store.path / "job.json"))
        # Re-entering RUNNING is the one legal exit from a terminal status, so
        # run.json stops claiming "halted"/"failed" while the run is live again.
        # A COMPLETE run has nothing left to resume. Walking it through
        # RUNNING and back would rewrite run.json with a fresh timestamp and
        # return a fabricated second completion -- no stages, emit=None,
        # "all stages passed" -- indistinguishable from a run that finished
        # without emitting. Report the stored outcome instead: no stages,
        # because nothing re-ran, but the recorded emit and a message that
        # says why.
        if store.record.status == STATUS_COMPLETE:
            store.note("run_resume_noop", reason="run already complete")
            stored = store.record.emit or {}
            return RunResult(
                run_id=store.record.run_id,
                status=STATUS_COMPLETE,
                run_dir=store.path,
                emit=(
                    EmitResult(
                        emitter=stored.get("emitter", "unknown"),
                        status=stored.get("status", ""),
                        target_ref=stored.get("target_ref"),
                        payload=stored.get("payload", {}),
                        warnings=tuple(stored.get("warnings", ())),
                    )
                    if stored
                    else None
                ),
                message="run already complete; nothing to resume",
            )
        store.record.transition(STATUS_RUNNING)
        store.note(
            "run_resumed",
            resumed_from=store.resume_index(self._pipeline_step_ids(self._pipeline_for(job))),
        )
        return self._execute(store, job)

    # ---- internals -----------------------------------------------------
    def _pipeline_for(self, job: JobFile) -> Pipeline:
        """The registry pipeline the job runs. Raises for a parked or unknown name."""
        try:
            return self.registry.pipeline_named(job.pipeline)
        except RegistryError as exc:
            raise EngineError(f"job names pipeline {job.pipeline!r}: {exc}") from exc

    @staticmethod
    def _pipeline_step_ids(pipeline: Pipeline) -> list[str]:
        return [entry.step_id for entry in pipeline.steps]

    def _accumulate_blocks(self, store: RunStore, pipeline: Pipeline) -> dict[str, SentinelBlock]:
        """Rebuild the hand-off map from entries that have passed, in topological order.

        Checkpoints count: an approved checkpoint writes the blocks the human
        selected under its own slug, and those are what downstream stages read.
        """
        return {
            name: block
            for name, (_, block) in store.read_accumulated_blocks(
                pipeline._topological_order()
            ).items()
        }

    def _hand_off(
        self,
        store: RunStore,
        pipeline: Pipeline,
        entry: PipelineStep,
        accumulated: Mapping[str, SentinelBlock],
    ) -> bool | _Awaiting | RunResult:
        """An external step: record what people were handed, spend nothing.

        The studio films from Agent 2's package. The engine cannot do that
        work, so the honest thing to do is write down exactly what was handed
        over -- the blocks of the stage before it -- and step past. No model
        call, no gates, no output blocks: the engine produced nothing here.

        What holds the run is the human node after it. Filming is followed by
        the PM's film sign-off, so nothing downstream runs until a person has
        decided, and that is a property of the sequence rather than a rule
        this method enforces.

        An entry that declares ``delivers`` also has work coming BACK: the
        studio hands over the production video links, and Agent 5 cannot
        assemble a page without them. Those blocks are asked of the intake
        seam (:mod:`lesson_engine.intake`), checked against what the entry
        declared, and written as this step's own sentinels so everything
        downstream reads them exactly like a stage's output. Nothing here
        invents them: if they have not come back, the run halts.

        Returns False when the trajectory did not land (the caller fails the
        step), an :class:`_Awaiting` when the declared work has not come back
        yet, or a failed :class:`RunResult` message carrier when what came
        back is not what the entry declared.
        """
        source = self.registry.reviewed_step(pipeline, entry)
        handed = dict(store.read_sentinels(source)) if source else {}
        for name in tuple(handed):
            if name in accumulated:
                handed[name] = accumulated[name]
        label = entry.label or entry.step_id
        delivered: dict[str, SentinelBlock] = {}
        delivery = None
        if entry.delivers:
            provider = self._intake_provider(store)
            delivery = provider.request(
                {
                    "step_id": entry.step_id,
                    "label": label,
                    "delivers": list(entry.delivers),
                    "lesson_id": store.record.job.get("lesson", {}).get("lesson_id"),
                    "from_step": source,
                    "handed_off": sorted(handed),
                    "handed_text": "\n".join(block.payload for block in handed.values()),
                }
            )
            if delivery is None:
                return _Awaiting(
                    f"external step {entry.step_id!r} is waiting on "
                    f"{list(entry.delivers)} to come back from outside the engine"
                )
            try:
                delivery.check(entry.delivers)
            except IntakeError as refused:
                return RunResult(
                    run_id=store.record.run_id,
                    status=STATUS_FAILED,
                    run_dir=store.path,
                    message=str(refused),
                )
            delivered = delivery.sentinels(self._delivered_types(entry.delivers))

        payload = {
            "step_id": entry.step_id,
            "label": label,
            "at": store.now(),
            "from_step": source,
            "handed_off": sorted(handed),
            "delivered": sorted(delivered),
            "delivered_by": delivery.actor if delivery else None,
            "delivery_notes": delivery.notes if delivery else "",
            "note": (
                "work outside the engine; no model call was made and no block was written "
                "here by the engine. The human node after it is what holds the run."
            ),
        }
        store.write_external(entry.step_id, payload)
        if delivered:
            store.write_sentinels(entry.step_id, delivered)
        landed = self._record_trajectory(
            store,
            Trajectory.for_external(
                run_id=store.record.run_id,
                step_id=entry.step_id,
                attempt=store.next_trajectory_attempt(entry.step_id, KIND_EXTERNAL),
                at=store.now(),
                handed_off=handed,
                delivered=delivered,
                notes={
                    "label": label,
                    "from_step": source,
                    "skill_dir": self._skill_dir_of(source),
                    "skill_version": store.record.skill_versions.get(source or ""),
                    "delivered_by": delivery.actor if delivery else None,
                },
            ),
        )
        if not landed:
            return False
        store.record.stage(entry.step_id).transition(STATUS_PASSED)
        store.save()
        store.note(
            "handed_off",
            step=entry.step_id,
            from_step=source,
            blocks=sorted(handed),
            delivered=sorted(delivered),
        )
        self._observe(store, "handed_off", entry.step_id, from_step=source)
        return True

    def _judge(
        self,
        store: RunStore,
        job: JobFile,
        pipeline: Pipeline,
        gate_id: str,
        accumulated: Mapping[str, SentinelBlock],
        transcript: RunTranscript,
    ) -> _QualityCheckStep:
        """Run one quality check and act on what the policy decides.

        The rules themselves -- the retry ladder, the two overrides, and which
        stage owes a finding -- live in :mod:`lesson_engine.quality_check_policy`
        and can be asked there without building an engine. What happens here is
        the consultation: charge the call, call the checker, write the attempt,
        stamp the trajectory, and translate the decision into a loop step.
        """
        definition = self.registry.quality_checks[gate_id]
        whole = definition.whole_scope
        owner = definition.judges_step_id
        gate_state = store.record.stage(gate_id)
        record = store.record.quality_checks.get(gate_id) or {}

        def human_gate(decision: StopForHuman) -> _QualityCheckStep:
            store.set_quality_check_awaiting_human(gate_id, True)
            return _QualityCheckStep(
                _QualityCheckStep.HUMAN,
                gate=QualityCheckGate(
                    definition,
                    findings=[dict(finding) for finding in decision.findings],
                    reason=decision.reason,
                    pipeline=pipeline,
                    approvals=self._approval_provider(store),
                    defect_owners=self.registry.defect_owners,
                ),
            )

        before = self._quality_policy.before_judging(
            definition, accumulated, record, phase=job.lesson.phase
        )
        if isinstance(before, StopForHuman):
            # Already a person's, from an earlier attempt. The reason is
            # whatever was recorded then, so nothing is written back here.
            return human_gate(before)
        if isinstance(before, CannotJudge):
            return _QualityCheckStep(_QualityCheckStep.FAILED, message=before.message)

        # The checker reads the blocks with a model, so its call is charged to
        # the same per-lesson budget every stage call is charged to -- an
        # uncounted call is a cap that quietly does not hold. The charge is
        # taken before the call, which is what makes the cap a stop rather
        # than an after-the-fact report. A scripted checker calls no model and
        # is charged nothing.
        if isinstance(self.quality_checker, GeneratorQualityChecker):
            budget = getattr(self.runner, "budget", None)
            if budget is not None:
                try:
                    budget.spend(QUALITY_CHECK_PURPOSE)
                except CallCapReached as exc:
                    return _QualityCheckStep(_QualityCheckStep.FAILED, message=str(exc))

        gate_state.attempts += 1
        store.save()
        judged_blocks = {name: accumulated[name] for name in definition.blocks if name in accumulated}
        verdict = self.quality_checker.judge(
            definition,
            judged_blocks,
            job,
            attempt=gate_state.attempts,
        )
        attempt_record = {
            "attempt": gate_state.attempts,
            "at": store.record.updated_at,
            "definition": definition.stamp(),
            "judges": owner or definition.scope,
            "blocks": list(judged_blocks),
            **verdict.to_dict(),
        }
        if whole:
            attempt_record["findings"] = self._quality_policy.routed_findings(definition, verdict)
        store.write_quality_check(gate_id, attempt_record)
        transcript.quality_check_attempt(attempt_record)
        self._record_trajectory(
            store,
            Trajectory.for_quality_check(
                run_id=store.record.run_id,
                step_id=gate_id,
                attempt=gate_state.attempts,
                at=store.now(),
                passed=verdict.passed,
                judged=judged_blocks,
                findings=list(attempt_record["findings"]),
                definition=definition.stamp(),
                judge=dict(verdict.judge),
                # A whole-scope check judges no one skill, so it stamps no skill
                # version. Attributing the verdict to a step would say the check
                # is about that step, which is the thing it is not.
                skill_dir=None if whole else self._skill_dir_of(owner),
                skill_version=None if whole else store.record.skill_versions.get(owner),
                notes={
                    "judges": owner or definition.scope,
                    "scope": definition.scope,
                    "retry_cap": definition.retry_cap,
                    **(
                        {"owners": list(self._quality_policy.owner_steps(definition))}
                        if whole
                        else {}
                    ),
                },
            ),
        )
        gate_state.gate_results.append(
            {
                "gate": gate_id,
                "attempt": gate_state.attempts,
                "passed": verdict.passed,
                "failed_criteria": [f.criterion_id for f in verdict.failures],
            }
        )

        decision = self._quality_policy.after_verdict(
            definition,
            verdict,
            attempts=gate_state.attempts,
            owner_edited=bool(owner) and store.has_human_edits(owner),
        )

        if isinstance(decision, Passed):
            gate_state.transition(STATUS_PASSED)
            if not whole:
                store.record.stage(owner).quality_feedback = []
                # When a step-scope quality check chains directly into a downstream stage
                # (e.g. Build #3 stage-2-skill-2 -> quality_check_1 -> stage-3-skill-3.1),
                # stamp the judged stage's unstamped blocks so the chained stage can read them.
                chains_into_stage = any(
                    s.is_stage and gate_id in pipeline.predecessors_of(s.step_id)
                    for s in pipeline.steps
                )
                if chains_into_stage:
                    try:
                        owner_blocks = store.read_sentinels(owner)
                        qc_stamp = ApprovalStamp(
                            approved_at=store.now(), approved_by=gate_id, checkpoint=gate_id
                        )
                        store.write_sentinels(
                            owner,
                            {
                                name: (blk if blk.is_approved else blk.stamped(qc_stamp))
                                for name, blk in owner_blocks.items()
                            },
                        )
                    except EngineError:
                        pass
            store.save()
            store.note("quality_check_passed", quality_check=gate_id, attempt=gate_state.attempts)
            self._observe(store, "quality_check_passed", gate_id, attempt=gate_state.attempts)
            return _QualityCheckStep(_QualityCheckStep.PASSED)

        gate_state.transition(STATUS_FAILED)
        store.save()
        failed = [f.criterion_id for f in verdict.failures]
        store.note(
            "quality_check_failed",
            quality_check=gate_id,
            attempt=gate_state.attempts,
            criteria=failed,
        )
        self._observe(
            store, "quality_check_failed", gate_id, attempt=gate_state.attempts, criteria=failed
        )

        if isinstance(decision, StopForHuman):
            store.record.quality_checks[gate_id]["why_human"] = decision.reason
            return human_gate(decision)

        # Retry: the judged stage runs again with the findings quoted back.
        # Everything from it onward -- its human review included -- is pending
        # again, because the stage's output changes and a person must see the
        # new version before the check judges it.
        store.record.stage(decision.step_id).quality_feedback = [
            dict(finding) for finding in decision.feedback
        ]
        self._checkpoint_policy.reset_from(
            store, pipeline, decision.step_id, reason="quality_check_retry"
        )
        store.note(
            "quality_check_retry",
            quality_check=gate_id,
            target_stage=decision.step_id,
            retry=decision.retry,
            retry_cap=definition.retry_cap,
            criteria=failed,
        )
        return _QualityCheckStep(_QualityCheckStep.RETRY, target=decision.step_id)

    def _observe(self, store: RunStore, kind: str, slug: str | None = None, **detail: Any) -> str:
        return self.oversight.observe(
            OversightEvent(
                run_id=store.record.run_id,
                kind=kind,
                step_id=slug,
                detail=detail,
            )
        )

    def _finish(
        self,
        store: RunStore,
        job: JobFile,
        status: str,
        transcript: RunTranscript,
        *,
        halted_at: str | None = None,
        awaiting_checkpoints: tuple[str, ...] = (),
        message: str = "",
        review: dict[str, Any] | None = None,
    ) -> RunResult:
        """End the run and report what it did, from the transcript it kept."""
        if awaiting_checkpoints and halted_at is None:
            halted_at = awaiting_checkpoints[0]
        if status == STATUS_COMPLETE:
            # A run only completes when every passed step left its trajectory
            # on disk. The index in run.json is not trusted; the files are read.
            missing = [
                step_id
                for step_id, state in store.record.stages.items()
                if state.status == STATUS_PASSED and not store.read_trajectories(step_id)
            ]
            if missing:
                status = STATUS_FAILED
                message = (
                    f"no trajectory on disk for passed step(s) {missing}; a step without a "
                    "trajectory is a failed step, so the run cannot complete"
                )
                store.note("trajectory_missing", steps=missing)
        # Derived last, from what the run wrote: how much the gate suite
        # escalated, per gate and per agent. A run that ends any way at all --
        # complete, failed or halted for a person -- carries the number, because
        # a suite that stops runs is exactly the case worth measuring.
        store.record.gate_load = escalation_load(store.record.quality_checks)
        store.record.transition(status)
        writer = self._writer
        if writer is None:  # pragma: no cover - _execute wires it before any finish
            raise EngineError("run finished before a ledger writer was wired")
        # Before the snapshot, so the snapshot shows the unit as it now stands
        # rather than as it stood while this run still had claims out.
        self._commit_protocol().settle(store, writer, status)
        store.write_ledger_snapshot(writer.reader.snapshot(job.lesson.unit))
        store.note("run_finished", status=status, message=message)
        return RunResult(
            run_id=store.record.run_id,
            status=status,
            run_dir=store.path,
            stages=list(transcript.stages),
            checkpoints=list(transcript.checkpoints),
            quality_checks=list(transcript.quality_checks),
            trajectories=list(store.record.trajectories),
            skill_versions=dict(store.record.skill_versions),
            emit=transcript.emit,
            halted_at=halted_at,
            awaiting_checkpoints=awaiting_checkpoints,
            message=message,
            review=review,
        )

    def _deliver_review(
        self, store: RunStore, node: str, label: str
    ) -> tuple[dict[str, Any] | None, str]:
        """Put the halted node in front of its reviewer; say where it went.

        Returns the delivery record (None when nothing was delivered) and the
        sentence the halt message carries about it. A delivery that raises
        does not un-halt the run: the halt is already on disk and a person
        can still open the run directory, so the failure is recorded in the
        run and quoted in the message rather than thrown past the result.
        """
        if (store.record.job.get("options") or {}).get("path") == "builder":
            store.note(
                "review_not_delivered",
                checkpoint=node,
                reason="builder path suppresses external review notifications (ADR 0022)",
            )
            return None, "builder path records review in LMS only (no external notification)"
        if self.review_delivery is None:
            store.note("review_not_delivered", checkpoint=node, reason="no review delivery wired")
            return None, "no review delivery is wired, so nobody has been told"
        try:
            record = dict(self.review_delivery.deliver(store, self.registry, node))
        except Exception as exc:  # recorded, quoted, never swallowed
            error = f"{type(exc).__name__}: {exc}"
            store.note("review_delivery_failed", checkpoint=node, error=error)
            self._observe(store, "review_delivery_failed", node, error=error)
            return None, f"the review page could not be delivered ({error})"
        store.note(
            "review_delivered",
            checkpoint=node,
            page=record.get("page"),
            page_uri=record.get("page_uri"),
            notifier=record.get("notifier"),
            delivered=record.get("delivered"),
        )
        self._observe(store, "review_delivered", node, page=record.get("page"))
        where = f"review page {record.get('page')}"
        if record.get("page_uri"):
            where += f" (durable copy {record.get('page_uri')})"
        told = (
            f"{label} sent to {record.get('notifier')}"
            if record.get("delivered")
            else f"notification recorded, not posted ({record.get('notifier')})"
        )
        return record, f"{where}; {told}"

    def _skill_dir_of(self, step_id: str | None) -> str | None:
        if not step_id:
            return None
        for step in self.registry.steps:
            if step.step_id == step_id:
                return step.skill or None
        return None

    def _skill_version(self, skill_dir: str | None, spec_docs: Iterable[SpecDoc]) -> str | None:
        """Content digest of the static pinned skill files a stage ran under.

        ``git:<sha12>`` over the skill folder's files as the pinned spec source
        delivered them, or ``None`` for a step without a skill folder.
        """
        if not skill_dir:
            return None
        return _seed_skill_version(skill_dir, {doc.path: doc.sha256 for doc in spec_docs})

    @staticmethod
    def _ladder_notes(runner: Any, stage: StageOutcome) -> dict[str, Any]:
        """What the failure ladder did on this attempt, when the ladder ran.

        The simple reference runner has no ladder; the notes are then empty.
        Repair retries and escalations are what a learning loop most needs
        to see, so they ride in the record.
        """
        outcomes = getattr(runner, "outcomes", None)
        if not outcomes or outcomes[-1].stage is not stage:
            return {}
        last = outcomes[-1]
        return {
            "ladder": {
                "retry_history": [r.to_dict() for r in last.retry_history],
                "escalation": last.escalation.to_dict() if last.escalation else None,
                "warnings": list(last.warnings),
            }
        }

    def _record_trajectory(self, store: RunStore, trajectory: Trajectory) -> bool:
        """Write one trajectory and confirm it landed by reading the file back.

        Returns False when the record is not on disk afterwards. The caller
        treats that as the step having failed: the orchestrator marks it, not
        the store, because the rule is the orchestrator's ("no trajectory, no
        step"), and a store that silently dropped a write must not be the one
        reporting on itself.
        """
        store.write_trajectory(trajectory)
        landed = store.has_trajectory(trajectory.step_id, trajectory.attempt, trajectory.kind)
        if not landed:
            store.note(
                "trajectory_missing",
                step=trajectory.step_id,
                kind=trajectory.kind,
                attempt=trajectory.attempt,
            )
        return landed

    def _fail_without_trajectory(
        self,
        store: RunStore,
        job: JobFile,
        step_id: str,
        transcript: RunTranscript,
    ) -> RunResult:
        state = store.record.stage(step_id)
        if state.status == STATUS_PASSED:
            # The lifecycle only lets a passed stage fail via pending; the
            # stage did pass its gates, it is the missing record that fails it.
            state.transition(STATUS_PENDING)
        if state.status != STATUS_FAILED:
            state.transition(STATUS_FAILED)
        store.save()
        self._observe(store, "stage_failed", step_id)
        return self._finish(
            store,
            job,
            STATUS_FAILED,
            transcript,
            halted_at=step_id,
            message=(
                f"{step_id}: no trajectory was recorded for this attempt; a step without a "
                "trajectory is a failed step"
            ),
        )

    def _commit_protocol(self) -> CommitProtocol:
        return CommitProtocol(
            runs_root=self.runs_root,
            emitter=self.emitter,
            structure=self.structure,
            run_mirror=self.run_mirror,
            reservation_lease_seconds=self.reservation_lease_seconds,
            on_event=lambda store, kind, step_id, payload: self._observe(
                store, kind, step_id, **payload
            ),
            record_trajectory=self._record_trajectory,
        )

    def _default_ledger_factory(self, run_id: str, run_dir: Path) -> LedgerWriterProtocol:
        return build_ledger_writer(
            self.config, run_id=run_id, run_dir=run_dir, ledger_path=self.ledger_path
        )

    def _load_source_bundle(
        self, store: RunStore, job: JobFile, transcript: RunTranscript
    ) -> LoadedSourceBundle | RunResult:
        """Load and verify the bundle, or finish the run FAILED with the reason.

        The loaded identity is recorded once, on the first load. A resume that
        loads different content is refused: the stages already recorded were
        authored from the earlier material, and silently continuing from
        different sources would make the run's provenance false.
        """
        try:
            loaded = self.source_bundle_loader.load(job.source_bundle)
        except SourceBundleError as exc:
            store.note("source_bundle_rejected", reason=str(exc))
            return self._finish(
                store,
                job,
                STATUS_FAILED,
                transcript,
                message=f"source bundle rejected: {exc}",
            )
        recorded = store.record.source_bundle
        if recorded is None:
            store.write_source_bundle(loaded.to_record())
        elif recorded.get("sha256") != loaded.sha256:
            store.note(
                "source_bundle_changed",
                recorded_sha256=recorded.get("sha256"),
                loaded_sha256=loaded.sha256,
            )
            return self._finish(
                store,
                job,
                STATUS_FAILED,
                transcript,
                message=(
                    "source bundle content changed since this run started "
                    f"(recorded {recorded.get('sha256')}, loaded {loaded.sha256}); "
                    "start a new run for the new material"
                ),
            )
        return loaded

    def _execute(self, store: RunStore, job: JobFile) -> RunResult:
        writer = self.ledger_factory(store.record.run_id, store.path)
        self._writer = writer
        transcript = RunTranscript()
        loaded = self._load_source_bundle(store, job, transcript)
        if isinstance(loaded, RunResult):
            return loaded
        runner = self.runner_factory(
            agent=self.agent,
            spec_loader=self.spec_loader,
            gate_registry=self.gate_registry,
            writer=writer,
            store=store,
        )
        runner.source_bundle = loaded
        #: The CLI and tests reach the ladder's per-stage record (escalations,
        #: retry history) through here.
        self.runner = runner

        pipeline = self._pipeline_for(job)
        # ADR 0001, in this order: an emit whose outcome nobody can establish
        # stops the run before it touches anything else, and only a run that
        # is going to carry on looks at what earlier runs left reserved.
        reconcile_halt = self._commit_protocol().reconcile_and_sweep(
            store, writer, emit_stage=pipeline.emit_stage
        )
        if reconcile_halt is not None:
            return self._finish(
                store,
                job,
                RUN_HALTED,
                transcript,
                halted_at=reconcile_halt.halted_at,
                message=reconcile_halt.message,
            )

        accumulated = self._accumulate_blocks(store, pipeline)
        halted_ids: set[str] = set()
        halted_checkpoints: list[str] = []
        halted_messages: dict[str, str] = {}
        halted_reviews: dict[str, dict[str, Any] | None] = {}
        halted_other: tuple[str, str] | None = None

        def _clear_halted(slugs_to_clear: Iterable[str]) -> None:
            for s_id in slugs_to_clear:
                halted_ids.discard(s_id)
                if s_id in halted_checkpoints:
                    halted_checkpoints.remove(s_id)
                halted_messages.pop(s_id, None)
                halted_reviews.pop(s_id, None)

        while True:
            ready = [
                candidate
                for candidate in pipeline.ready_steps(store.record.stages)
                if candidate.step_id not in halted_ids
            ]
            if not ready:
                break
            entry = ready[0]

            if not entry.is_wired:
                # A kind the pipeline schema accepts so the sequence can say
                # where the work sits, but the engine cannot run. Refusing
                # here is what keeps "declared" from being mistaken for
                # "built".
                raise EngineError(
                    f"pipeline entry {entry.step_id!r} has kind {entry.kind!r}, which the "
                    "engine cannot run"
                )

            effective_phase = "2" if job.lesson.phase == "core" else job.lesson.phase
            if entry.phases and effective_phase not in entry.phases:
                store.record.stage(entry.step_id).transition(STATUS_SKIPPED)
                store.note(
                    "step_skipped",
                    step=entry.step_id,
                    phase=job.lesson.phase,
                    phases=list(entry.phases),
                )
                self._observe(store, "step_skipped", entry.step_id, phase=job.lesson.phase)
                continue

            if self._observe(store, "stage_start", entry.step_id) == PAUSE:
                return self._finish(
                    store,
                    job,
                    RUN_HALTED,
                    transcript,
                    halted_at=entry.step_id,
                    message=f"oversight hook paused the run before {entry.step_id!r}",
                )

            if entry.is_external:
                handed = self._hand_off(store, pipeline, entry, accumulated)
                if isinstance(handed, _Awaiting):
                    if self.review_delivery is not None:
                        self._deliver_review(store, entry.step_id, entry.label or entry.step_id)
                    halted_ids.add(entry.step_id)
                    if halted_other is None:
                        halted_other = (entry.step_id, handed.message)
                    continue
                if isinstance(handed, RunResult):
                    return self._finish(
                        store,
                        job,
                        STATUS_FAILED,
                        transcript,
                        halted_at=entry.step_id,
                        message=handed.message,
                    )
                if not handed:
                    return self._fail_without_trajectory(
                        store,
                        job,
                        entry.step_id,
                        transcript,
                    )
                if entry.delivers:
                    # What came back is this step's output, and the rest of
                    # the run reads it exactly like a stage's.
                    accumulated = self._accumulate_blocks(store, pipeline)
                continue

            gate: CheckpointGate | None = None
            if entry.is_quality_check:
                judged = self._judge(store, job, pipeline, entry.step_id, accumulated, transcript)
                if judged.kind == _QualityCheckStep.PASSED:
                    accumulated = self._accumulate_blocks(store, pipeline)
                    continue
                if judged.kind == _QualityCheckStep.RETRY:
                    retry_target = judged.target or ""
                    _clear_halted((retry_target, *pipeline.descendants_of(retry_target)))
                    accumulated = self._accumulate_blocks(store, pipeline)
                    continue
                if judged.kind == _QualityCheckStep.FAILED:
                    return self._finish(
                        store,
                        job,
                        STATUS_FAILED,
                        transcript,
                        halted_at=entry.step_id,
                        message=judged.message,
                    )
                gate = judged.gate

            if entry.is_checkpoint:
                gate = CheckpointGate(
                    entry.step_id,
                    pipeline=pipeline,
                    approvals=self._approval_provider(store),
                    label=entry.label,
                    defect_owners=self.registry.defect_owners,
                    selects=entry.selects,
                )

            if gate is not None:
                prior_cp = store.record.checkpoints.get(entry.step_id) or {}
                already_halted = prior_cp.get("status") == STATUS_HALTED
                prior_cosign_count = len(prior_cp.get("co_signoffs") or ())
                ctx = GateContext(
                    step_id=entry.step_id,
                    step=None,
                    job=job,
                    raw_output="",
                    blocks=dict(accumulated),
                    run_record=store.record,
                )
                outcome = gate.run(ctx)
                if (
                    outcome.status == STATUS_HALTED
                    and already_halted
                    and len(outcome.co_signoffs) == prior_cosign_count
                ):
                    halted_ids.add(entry.step_id)
                    halted_checkpoints.append(entry.step_id)
                    halted_messages[entry.step_id] = (
                        f"{gate.label} is waiting for a human decision; "
                        f"drop a decision at "
                        f"{store.approval_path(entry.step_id)} and resume"
                    )
                    halted_reviews[entry.step_id] = None
                    continue
                if outcome.decision is not None:
                    # The decision (including a newly recorded partial co-signoff)
                    # has been acted on. Saying so is what stops the next visit to
                    # this node -- after a send-back, or on an unrelated branch
                    # resume -- from being settled by the same file a second time.
                    store.answer_approval(entry.step_id, outcome.decision.to_dict())
                store.write_checkpoint(entry.step_id, outcome.to_dict())
                store.record.checkpoints[entry.step_id] = outcome.to_dict()
                transcript.checkpoint(outcome.to_dict())
                reviewed_step = self.registry.reviewed_step(pipeline, entry)
                reviewed_skill = self._skill_dir_of(reviewed_step)
                checkpoint_trajectory = Trajectory.for_checkpoint(
                    run_id=store.record.run_id,
                    step_id=entry.step_id,
                    attempt=store.next_trajectory_attempt(entry.step_id, "checkpoint"),
                    at=store.now(),
                    status=str(outcome.status),
                    reviewed=dict(accumulated),
                    verdict=outcome.verdict.to_dict(),
                    decision=outcome.decision.to_dict() if outcome.decision else None,
                    selected=dict(outcome.selected_blocks),
                    edited=dict(outcome.edited_blocks),
                    skill_dir=reviewed_skill,
                    skill_version=store.record.skill_versions.get(reviewed_step or ""),
                    notes={
                        "label": gate.label,
                        "node": "quality_check_human_correction"
                        if entry.is_quality_check
                        else "checkpoint",
                        "resolved_target": outcome.resolved_target,
                        "reviewed_step": reviewed_step,
                    },
                )
                landed = self._record_trajectory(store, checkpoint_trajectory)
                if not landed:
                    return self._fail_without_trajectory(
                        store,
                        job,
                        entry.step_id,
                        transcript,
                    )

                if outcome.status == STATUS_APPROVED:
                    store.note("checkpoint_passed", stage=entry.step_id)
                    qc_judges = (
                        self.registry.quality_checks[entry.step_id].judges_step_id
                        if entry.is_quality_check
                        else None
                    )
                    reopened_steps = self._checkpoint_policy.apply_approved(
                        store,
                        pipeline,
                        entry.step_id,
                        outcome,
                        quality_check_judges_step_id=qc_judges,
                    )
                    if entry.is_quality_check:
                        self._observe(store, "quality_check_settled_by_human", entry.step_id)
                    if reopened_steps:
                        _clear_halted(reopened_steps)
                    accumulated = self._accumulate_blocks(store, pipeline)
                    continue

                if outcome.status == STATUS_SENT_BACK:
                    sent_back = self._checkpoint_policy.apply_send_back(
                        store,
                        pipeline,
                        checkpoint=entry.step_id,
                        label=gate.label,
                        outcome=outcome,
                        limit=job.options.max_send_backs,
                    )
                    if isinstance(sent_back, TooManySendBacks):
                        return self._finish(
                            store,
                            job,
                            STATUS_FAILED,
                            transcript,
                            halted_at=entry.step_id,
                            message=sent_back.message,
                        )
                    _clear_halted(sent_back)
                    accumulated = self._accumulate_blocks(store, pipeline)
                    continue

                if outcome.status == STATUS_HALTED:
                    store.record.stage(entry.step_id).transition(STATUS_PENDING)
                    store.save()
                    # The halt is on disk before anyone is told about it, so a
                    # reviewer who opens the link finds the run already waiting.
                    review, told = self._deliver_review(store, entry.step_id, gate.label)
                    halted_ids.add(entry.step_id)
                    halted_checkpoints.append(entry.step_id)
                    halted_messages[entry.step_id] = (
                        f"{gate.label} is waiting for a human decision; {told}; "
                        f"drop a decision at "
                        f"{store.approval_path(entry.step_id)} and resume"
                    )
                    halted_reviews[entry.step_id] = review
                    continue

                refusal = self._checkpoint_policy.after_refusal(outcome, gate.label)
                store.record.stage(entry.step_id).transition(STATUS_FAILED)
                return self._finish(
                    store,
                    job,
                    RUN_REJECTED if isinstance(refusal, Rejected) else STATUS_FAILED,
                    transcript,
                    halted_at=entry.step_id,
                    message=refusal.message,
                )

            # ---- an ordinary stage ----
            step = self.registry.lookup(entry.step_id, job.lesson.phase, job.lesson.lesson_type)

            # Pre-flight, before any model call: every input this stage reads
            # must carry a human approval stamp. An unstamped input is a hard
            # stop the run records as a failed gate, never a warning.
            approved = approved_inputs_verdict(step, accumulated)
            if not approved.passed:
                store.write_gates(entry.step_id, [approved.to_dict()])
                store.record.stage(entry.step_id).transition(STATUS_FAILED)
                store.note(
                    APPROVED_INPUTS_GATE_ID,
                    stage=entry.step_id,
                    unapproved=[f.sentinel for f in approved.errors],
                )
                self._observe(store, "stage_failed", entry.step_id)
                return self._finish(
                    store,
                    job,
                    STATUS_FAILED,
                    transcript,
                    halted_at=entry.step_id,
                    message="; ".join(f.message for f in approved.errors),
                )

            inputs = {
                name: accumulated[name] for name in step.input_contract.names if name in accumulated
            }
            outcome_stage: StageOutcome = runner.run(step, job, accumulated)
            transcript.stage(outcome_stage.summary())
            stage_state = store.record.stage(entry.step_id)
            skill_version = self._skill_version(step.skill, outcome_stage.spec_docs)
            stage_state.skill_version = skill_version
            if skill_version is not None:
                store.record.skill_versions[entry.step_id] = skill_version
            answered = getattr(runner, "last_response", None)
            ladder_notes = self._ladder_notes(runner, outcome_stage)
            landed = self._record_trajectory(
                store,
                Trajectory.for_stage(
                    run_id=store.record.run_id,
                    step_id=entry.step_id,
                    attempt=store.next_trajectory_attempt(entry.step_id, "stage"),
                    at=store.now(),
                    passed=outcome_stage.passed,
                    stage_id=step.stage_id,
                    skill_id=step.skill_id,
                    skill_dir=step.skill,
                    skill_version=skill_version,
                    spec_docs=[doc.to_dict() for doc in outcome_stage.spec_docs],
                    inputs=inputs,
                    outputs=outcome_stage.blocks,
                    gate_rounds=outcome_stage.gate_outcome.to_records(),
                    provider=answered.to_dict()
                    if answered is not None
                    else dict(outcome_stage.agent),
                    notes={
                        "quality_feedback": list(stage_state.quality_feedback),
                        "review_feedback": list(stage_state.review_feedback),
                        "send_backs": stage_state.send_backs,
                        "gate_rounds": len(outcome_stage.gate_outcome.rounds),
                        "calls": dict(outcome_stage.agent),
                        **ladder_notes,
                    },
                ),
            )
            if not landed:
                return self._fail_without_trajectory(
                    store,
                    job,
                    entry.step_id,
                    transcript,
                )

            # Re-stamp after every stage: the stamp accumulates each spec file the
            # run has actually read, so run.json always pins the whole run.
            store.record.spec_stamp = self.spec_loader.stamp().to_dict()
            store.save()

            if not outcome_stage.passed:
                self._observe(store, "stage_failed", entry.step_id)
                return self._finish(
                    store,
                    job,
                    STATUS_FAILED,
                    transcript,
                    halted_at=entry.step_id,
                    message="; ".join(f.message for f in outcome_stage.failures)
                    or f"stage {entry.step_id!r} failed its gates",
                )

            accumulated.update(outcome_stage.blocks)
            self._observe(
                store, "stage_passed", entry.step_id, sentinels=sorted(outcome_stage.blocks)
            )

            if pipeline.emit_stage == entry.step_id:
                delivered = self._commit_protocol().deliver(
                    store, job, accumulated, stage_id=entry.step_id
                )
                if isinstance(delivered, PlacementRejected):
                    return self._finish(
                        store,
                        job,
                        STATUS_FAILED,
                        transcript,
                        halted_at=entry.step_id,
                        message=delivered.message,
                    )
                transcript.emit = delivered

        if halted_checkpoints:
            primary = halted_checkpoints[0]
            return self._finish(
                store,
                job,
                RUN_HALTED,
                transcript,
                halted_at=primary,
                awaiting_checkpoints=tuple(halted_checkpoints),
                message="; ".join(halted_messages[cid] for cid in halted_checkpoints),
                review=halted_reviews[primary],
            )
        if halted_other is not None:
            other_id, other_message = halted_other
            return self._finish(
                store,
                job,
                RUN_HALTED,
                transcript,
                halted_at=other_id,
                message=other_message,
            )

        return self._finish(
            store,
            job,
            STATUS_COMPLETE,
            transcript,
            message="all stages passed",
        )
