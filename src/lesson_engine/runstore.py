"""The run directory: every run is inspectable on disk and resumable from it.

Layout::

    runs/20260824T120000Z-a1b2c3d4/
        run.json                  run record: status, spec SHAs, per-stage state
        job.json                  the job file exactly as parsed
        stages/<slug>/generation_request.json
        stages/<slug>/raw_output.txt
        stages/<slug>/sentinels.json
        stages/<slug>/gates.json
        stages/<slug>/model_calls.json
        checkpoints/<slug>.json   human-review payload + decision
        quality_checks/<slug>.json every checker attempt of a quality check
        trajectories/<slug>.jsonl one Trajectory per step attempt (see trajectory.py)
        ledger_snapshot.json
        emit.json

Resume reads ``run.json``: the run continues at the first pipeline entry that has
not yet passed its gates.
"""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from .contracts import RUN_CONTRACT_VERSION, StageManifest
from .curriculum import PRECEDENCE, SpecLayer
from .errors import EngineError, RunStoreError, SentinelError
from .runstate import (
    RunStatus,
    StageStatus,
    ensure_run_transition,
    ensure_stage_transition,
)
from .sentinels import SentinelBlock, blocks_from_dict, blocks_to_dict
from .trajectory import Trajectory


@runtime_checkable
class RunArtifactMirror(Protocol):
    """Persist and restore files using run-relative paths."""

    def write(self, run_id: str, relpath: str, local_path: Path) -> None: ...

    def restore(self, run_id: str, root: Path) -> Path | None: ...

# Long-standing aliases, kept so existing imports keep working. The enum
# members are str subclasses, so equality, dict keys, and json.dumps behave
# exactly as the old plain strings did. STATUS_FAILED aliases the stage enum;
# it compares equal to RunStatus.FAILED as well ("failed" == "failed").
STATUS_PENDING = StageStatus.PENDING
STATUS_RUNNING = RunStatus.RUNNING
STATUS_PASSED = StageStatus.PASSED
STATUS_FAILED = StageStatus.FAILED
STATUS_SKIPPED = StageStatus.SKIPPED
STATUS_HALTED = RunStatus.HALTED
STATUS_COMPLETE = RunStatus.COMPLETE

_SAFE = re.compile(r"[^A-Za-z0-9_.-]+")


def _utcnow_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _timestamp_slug(iso: str) -> str:
    return _SAFE.sub("", iso.replace("-", "").replace(":", ""))


def new_run_id() -> str:
    return uuid.uuid4().hex[:12]


@dataclass
class StageState:
    """Per-stage state, enough to resume without re-running passed stages."""

    step_id: str
    status: str = STATUS_PENDING
    attempts: int = 0
    send_backs: int = 0
    sentinel_names: list[str] = field(default_factory=list)
    gate_results: list[dict[str, Any]] = field(default_factory=list)
    spec_files: dict[str, str] = field(default_factory=dict)
    stage: dict[str, Any] = field(default_factory=dict)
    manifest: StageManifest | None = None
    updated_at: str | None = None
    #: Findings from a quality check that failed this stage's output. The next
    #: attempt quotes them back to the stage; the check clears them on PASS.
    quality_feedback: list[dict[str, Any]] = field(default_factory=list)
    #: The reviewer's notes from a send-back that named this stage as the
    #: owner of the defect. The stage's next attempt quotes them back; the
    #: checkpoint clears them once it approves what came back.
    review_feedback: list[dict[str, Any]] = field(default_factory=list)
    #: The skill version the stage ran under (``git:<sha12>`` for the pinned
    #: source's body). None only for steps with no skill folder.
    skill_version: str | None = None

    def transition(self, new_status: str) -> None:
        """Move to ``new_status``, enforcing the stage lifecycle.

        Raises :class:`~lesson_engine.runstate.IllegalTransition` on a move the
        lifecycle forbids -- notably ``passed -> failed``, which would lie to
        resume. ``from_dict`` stays lenient so legacy run.json files still
        load; enforcement happens only when something tries to *change* state.
        """
        self.status = ensure_stage_transition(self.status, new_status)

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_id": self.step_id,
            "status": self.status,
            "attempts": self.attempts,
            "send_backs": self.send_backs,
            "sentinel_names": list(self.sentinel_names),
            "gate_results": list(self.gate_results),
            "spec_files": dict(self.spec_files),
            "stage": dict(self.stage),
            "manifest": self.manifest.to_dict() if self.manifest else None,
            "updated_at": self.updated_at,
            "quality_feedback": list(self.quality_feedback),
            "review_feedback": list(self.review_feedback),
            "skill_version": self.skill_version,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> StageState:
        return cls(
            step_id=data["step_id"],
            status=data.get("status", STATUS_PENDING),
            attempts=int(data.get("attempts", 0)),
            send_backs=int(data.get("send_backs", 0)),
            sentinel_names=list(data.get("sentinel_names") or []),
            gate_results=list(data.get("gate_results") or []),
            spec_files=dict(data.get("spec_files") or {}),
            stage=dict(data.get("stage") or {}),
            manifest=(StageManifest.from_dict(data["manifest"]) if data.get("manifest") else None),
            updated_at=data.get("updated_at"),
            quality_feedback=list(data.get("quality_feedback") or []),
            review_feedback=list(data.get("review_feedback") or []),
            skill_version=data.get("skill_version"),
        )


@dataclass
class RunRecord:
    """The durable summary of a run."""

    run_id: str
    created_at: str
    status: str = STATUS_RUNNING
    job: dict[str, Any] = field(default_factory=dict)
    spec_stamp: dict[str, Any] = field(default_factory=dict)
    #: Identity of the loaded source bundle (kind, location, version, per-
    #: document and bundle sha256) -- never its text. Written once when the
    #: bundle first loads; a resume that loads different content fails.
    source_bundle: dict[str, Any] | None = None
    pipeline: list[dict[str, Any]] = field(default_factory=list)
    stages: dict[str, StageState] = field(default_factory=dict)
    checkpoints: dict[str, dict[str, Any]] = field(default_factory=dict)
    emit: dict[str, Any] | None = None
    #: The emit journal (ADR 0001): ``{"state": ..., "at": ..., ...}``, written
    #: *before* the outbound call and updated after it. A run found in
    #: ``emitting`` crashed inside the one window where our own files cannot
    #: say whether the lesson was delivered.
    emit_state: dict[str, Any] | None = None
    history: list[dict[str, Any]] = field(default_factory=list)
    updated_at: str | None = None
    contract_version: str | None = RUN_CONTRACT_VERSION
    #: What each checkpoint's reviewer kept and threw away, per option bank:
    #: ``{checkpoint: {block: {"selected": [...], "rejected": [...]}}}``. The
    #: rejected entries are what the rejected-content-leak gate checks against.
    registers: dict[str, dict[str, Any]] = field(default_factory=dict)
    #: Per quality check: every checker attempt so far and whether the check is
    #: waiting on a person (``{check: {"attempts": [...], "awaiting_human": bool}}``).
    quality_checks: dict[str, dict[str, Any]] = field(default_factory=dict)
    #: One small row per trajectory written (``Trajectory.index_entry()``).
    #: The records themselves live under ``trajectories/``.
    trajectories: list[dict[str, Any]] = field(default_factory=list)
    #: ``{step_id: skill_version}`` for every stage that has run -- the run
    #: manifest's answer to "which skill text produced this".
    skill_versions: dict[str, str] = field(default_factory=dict)
    #: Escalation load per check and per stage, derived from ``quality_checks`` when
    #: the run finishes (:func:`lesson_engine.gate_load.escalation_load`). The
    #: metric CLAUDE.md names for "is the gate suite working"; carried in the
    #: manifest so it can be read without re-deriving it from the run.
    gate_load: dict[str, Any] = field(default_factory=dict)

    def transition(self, new_status: str) -> None:
        """Move to ``new_status``, enforcing the run lifecycle.

        A terminal status (complete/failed/halted/rejected) can only move back
        to ``running`` -- the resume path. Terminal-to-terminal writes raise
        :class:`~lesson_engine.runstate.IllegalTransition`.
        """
        self.status = ensure_run_transition(self.status, new_status)

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "contract_version": self.contract_version,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "status": self.status,
            "job": self.job,
            "spec_stamp": self.spec_stamp,
            "source_bundle": self.source_bundle,
            "pipeline": self.pipeline,
            "stages": {slug: state.to_dict() for slug, state in self.stages.items()},
            "checkpoints": self.checkpoints,
            "emit": self.emit,
            "emit_state": self.emit_state,
            "history": self.history,
            "registers": self.registers,
            "quality_checks": self.quality_checks,
            "trajectories": self.trajectories,
            "skill_versions": dict(self.skill_versions),
            "gate_load": dict(self.gate_load),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> RunRecord:
        return cls(
            run_id=data["run_id"],
            # Missing means this is a legacy record.  Loading remains lenient;
            # new manifests themselves are always strictly versioned.
            contract_version=data.get("contract_version"),
            created_at=data["created_at"],
            status=data.get("status", STATUS_RUNNING),
            job=dict(data.get("job") or {}),
            spec_stamp=dict(data.get("spec_stamp") or {}),
            source_bundle=(
                dict(data["source_bundle"]) if data.get("source_bundle") is not None else None
            ),
            pipeline=list(data.get("pipeline") or []),
            stages={
                slug: StageState.from_dict(state)
                for slug, state in (data.get("stages") or {}).items()
            },
            checkpoints=dict(data.get("checkpoints") or {}),
            emit=data.get("emit"),
            emit_state=data.get("emit_state"),
            history=list(data.get("history") or []),
            updated_at=data.get("updated_at"),
            registers=dict(data.get("registers") or {}),
            quality_checks=dict(data.get("quality_checks") or {}),
            trajectories=list(data.get("trajectories") or []),
            skill_versions=dict(data.get("skill_versions") or {}),
            gate_load=dict(data.get("gate_load") or {}),
        )

    def stage(self, slug: str) -> StageState:
        return self.stages.setdefault(slug, StageState(step_id=slug))


class RunStore:
    """Owns one run directory."""

    def __init__(
        self,
        path: Path,
        record: RunRecord,
        *,
        clock: Callable[[], str] = _utcnow_iso,
        mirror: RunArtifactMirror | None = None,
    ):
        self.path = path
        self.record = record
        self._clock = clock
        self._mirror = mirror

    # ---- lifecycle -----------------------------------------------------
    @classmethod
    def create(
        cls,
        root: str | Path,
        *,
        job: Mapping[str, Any],
        pipeline: list[dict[str, Any]] | None = None,
        run_id: str | None = None,
        clock: Callable[[], str] = _utcnow_iso,
        mirror: RunArtifactMirror | None = None,
    ) -> RunStore:
        run_id = run_id or new_run_id()
        created_at = clock()
        path = Path(root) / f"{_timestamp_slug(created_at)}-{run_id}"
        if path.exists():
            raise RunStoreError(f"run directory already exists: {path}")
        (path / "stages").mkdir(parents=True)
        (path / "checkpoints").mkdir(parents=True)

        record = RunRecord(
            run_id=run_id,
            created_at=created_at,
            job=dict(job),
            pipeline=list(pipeline or []),
        )
        store = cls(path, record, clock=clock, mirror=mirror)
        store._write_json("job.json", dict(job))
        store.save()
        store._update_latest_pointer(Path(root))
        return store

    @classmethod
    def open(
        cls,
        root: str | Path,
        run_id: str,
        *,
        clock: Callable[[], str] = _utcnow_iso,
        mirror: RunArtifactMirror | None = None,
    ) -> RunStore:
        root = Path(root)
        matches = sorted(p for p in root.glob(f"*-{run_id}") if (p / "run.json").is_file())
        if not matches:
            # also accept a full directory name or a path
            direct = Path(run_id)
            if (direct / "run.json").is_file():
                matches = [direct]
            elif (root / run_id / "run.json").is_file():
                matches = [root / run_id]
        if not matches:
            restored = mirror.restore(run_id, root) if mirror is not None else None
            if restored is not None and (restored / "run.json").is_file():
                matches = [restored]
        if not matches:
            raise RunStoreError(f"no resumable run found for run_id {run_id!r} under {root}")
        path = matches[-1]
        record = RunRecord.from_dict(json.loads((path / "run.json").read_text(encoding="utf-8")))
        return cls(path, record, clock=clock, mirror=mirror)

    def _update_latest_pointer(self, root: Path) -> None:
        (root / "latest.json").write_text(
            json.dumps({"run_id": self.record.run_id, "path": str(self.path)}, indent=2),
            encoding="utf-8",
        )

    # ---- primitives ----------------------------------------------------
    def _write_json(self, relpath: str, data: Any) -> Path:
        target = self.path / relpath
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data, indent=2, sort_keys=False), encoding="utf-8")
        if self._mirror is not None:
            self._mirror.write(self.record.run_id, relpath, target)
        return target

    def _write_text(self, relpath: str, text: str) -> Path:
        target = self.path / relpath
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        if self._mirror is not None:
            self._mirror.write(self.record.run_id, relpath, target)
        return target

    def save(self) -> None:
        self.record.updated_at = self._clock()
        self._write_json("run.json", self.record.to_dict())

    def note(self, event: str, **detail: Any) -> None:
        self.record.history.append({"at": self._clock(), "event": event, **detail})
        self.save()

    # ---- stage artefacts ----------------------------------------------
    def stage_dir(self, step_id: str) -> Path:
        path = self.path / "stages" / step_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def write_generation_request(self, step_id: str, request: Mapping[str, Any]) -> None:
        """What the harness handed the generator: chain, inputs, instructions."""
        self._write_json(f"stages/{step_id}/generation_request.json", dict(request))

    def write_raw_output(self, step_id: str, raw: str) -> None:
        self._write_text(f"stages/{step_id}/raw_output.txt", raw)

    def write_sentinels(self, step_id: str, blocks: Mapping[str, SentinelBlock]) -> None:
        self._write_json(f"stages/{step_id}/sentinels.json", blocks_to_dict(blocks))

    def write_gates(self, step_id: str, results: list[dict[str, Any]]) -> None:
        self._write_json(f"stages/{step_id}/gates.json", results)

    def write_model_calls(self, step_id: str, records: list[dict[str, Any]]) -> None:
        """Append routing telemetry for one stage. Never overwrites earlier calls."""
        relpath = f"stages/{step_id}/model_calls.json"
        existing: list[dict[str, Any]] = []
        target = self.path / relpath
        if target.exists():
            loaded = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                existing = list(loaded)
        self._write_json(relpath, existing + list(records))

    def write_spec_precedence(self, step_id: str, layers: Iterable[SpecLayer]) -> None:
        """Record which specification layers governed a stage, in applied order."""
        self._write_json(
            f"stages/{step_id}/spec_precedence.json",
            {
                "precedence": list(PRECEDENCE),
                "layers": [layer.to_dict() for layer in layers],
            },
        )

    def write_source_bundle(self, record: Mapping[str, Any]) -> Path:
        """Record the loaded source bundle's identity on the run and on disk."""
        self.record.source_bundle = dict(record)
        target = self._write_json("source_bundle.json", self.record.source_bundle)
        self.save()
        return target

    def write_stage_manifest(self, step_id: str, manifest: StageManifest) -> None:
        self.record.stage(step_id).manifest = manifest
        self._write_json(f"stages/{step_id}/manifest.json", manifest.to_dict())

    def read_sentinels(self, step_id: str) -> dict[str, SentinelBlock]:
        target = self.path / "stages" / step_id / "sentinels.json"
        if not target.is_file():
            raise RunStoreError(f"no persisted sentinels for stage {step_id!r} in {self.path}")
        return blocks_from_dict(json.loads(target.read_text(encoding="utf-8")))

    def read_raw_output(self, step_id: str) -> str:
        target = self.path / "stages" / step_id / "raw_output.txt"
        if not target.is_file():
            raise RunStoreError(f"no persisted output for stage {step_id!r} in {self.path}")
        return target.read_text(encoding="utf-8")

    # ---- checkpoints, ledger, emit -------------------------------------
    def write_approval(
        self, checkpoint: str, decision: Mapping[str, Any], *, role: str | None = None
    ) -> Path:
        """Record a human decision as a run artifact, so it is mirrored durably.

        :class:`~lesson_engine.approvals.FileApprovalProvider` reads exactly
        this file on resume; a replacement container restores it from the
        mirror along with the rest of the run directory. When ``role`` is
        given (e.g. at a co-sign checkpoint), writes ``<checkpoint>.<role>.json``
        so co-signers never overwrite each other's sign-off.
        """
        filename = f"{checkpoint}.{role}.json" if role else f"{checkpoint}.json"
        return self._write_json(f"approvals/{filename}", dict(decision))

    def write_intake(self, step_id: str, payload: Mapping[str, Any]) -> Path:
        """Record work handed back from outside the engine, mirrored durably.

        :class:`~lesson_engine.intake.FileIntakeProvider` reads ``intake/<step_id>.json``
        on resume; writing through the store mirrors it alongside the rest of
        the run directory.
        """
        return self._write_json(f"intake/{step_id}.json", dict(payload))

    def retire_intake(self, step_ids: Iterable[str], *, reason: str = "reset") -> None:
        """Retire stale ``intake/<step_id>.json`` files through the mirror.

        ``RunArtifactMirror`` is append-only (no delete), so unlinking local
        intake files would let restored copies come back on container
        replacement. Overwriting with ``{"_retired": True, "step_id": step_id}``
        through ``_write_json`` updates both local disk and the mirror so
        :class:`~lesson_engine.intake.FileIntakeProvider` waits for fresh
        delivery after ``reopen_script`` or ``send_back``.
        """
        folder = self.path / "intake"
        if not folder.is_dir():
            return
        names = (step_ids,) if isinstance(step_ids, str) else step_ids
        for step_id in names:
            target = folder / f"{step_id}.json"
            if not target.is_file():
                continue
            try:
                raw = json.loads(target.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):  # pragma: no cover - unreadable copy
                raw = {}
            if isinstance(raw, Mapping) and raw.get("_retired") is True:
                continue
            self._write_json(
                f"intake/{step_id}.json",
                {
                    "_retired": True,
                    "step_id": step_id,
                    "reason": reason,
                    "at": self.now(),
                },
            )

    def answer_approval(self, checkpoint: str, decision: Mapping[str, Any]) -> Path:
        """Record that the engine has acted on a decision, and on which one.

        ``approvals/answered/<checkpoint>-<n>.json`` is a copy, never a move:
        the mirror carries writes, so a file taken away locally would come
        back on the next container. Keeping both means the run directory says
        what was decided AND what has already been acted on, and the provider
        can tell a fresh decision from one it has already handed over.
        """
        folder = self.path / "approvals" / "answered"
        index = 1 + len(list(folder.glob(f"{checkpoint}-*.json"))) if folder.is_dir() else 1
        while (folder / f"{checkpoint}-{index}.json").exists():  # pragma: no cover - paranoia
            index += 1
        return self._write_json(f"approvals/answered/{checkpoint}-{index}.json", dict(decision))

    def retire_approvals(self, checkpoint: str, *, reason: str = "reset") -> None:
        """Retire stale approval files for ``checkpoint`` through the mirror.

        ``RunArtifactMirror`` is append-only (no delete), so unlinking local
        files would let restored copies come back on container replacement.
        Writing a retired marker through ``_write_json`` updates both local
        disk and the mirror while keeping prior decisions intact in
        ``approvals/answered/``.
        """
        folder = self.path / "approvals"
        if not folder.is_dir():
            return
        targets = [
            folder / f"{checkpoint}.json",
            *sorted(folder.glob(f"{checkpoint}.*.json")),
        ]
        retired_any = False
        for target in targets:
            if not target.is_file():
                continue
            try:
                raw = json.loads(target.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):  # pragma: no cover - unreadable copy
                raw = {}
            if isinstance(raw, Mapping) and raw.get("_retired"):
                continue
            self._write_json(
                f"approvals/{target.name}",
                {
                    "_retired": True,
                    "checkpoint": checkpoint,
                    "reason": reason,
                    "at": self.now(),
                },
            )
            retired_any = True
        if retired_any:
            self.answer_approval(
                checkpoint,
                {"retired": True, "checkpoint": checkpoint, "reason": reason, "at": self.now()},
            )

    def approval_path(self, checkpoint: str, *, role: str | None = None) -> Path:
        """Path where a pending approval decision file lives for ``checkpoint``."""
        filename = f"{checkpoint}.{role}.json" if role else f"{checkpoint}.json"
        return self.path / "approvals" / filename

    def answered_approval_attempts(self, checkpoint: str) -> set[int]:
        """Visits to ``checkpoint`` whose decisions have already been acted on."""
        return read_answered_approval_attempts(self.path, checkpoint)

    def read_pending_approval(self, checkpoint: str) -> dict[str, Any] | None:
        """Read ``approvals/<checkpoint>.json``, or ``None`` if absent or retired."""
        return read_pending_approval(self.path, checkpoint)

    def read_pending_role_approvals(
        self, checkpoint: str
    ) -> list[tuple[str, str, dict[str, Any]]]:
        """Read all active ``approvals/<checkpoint>.<role>.json`` files."""
        return read_pending_role_approvals(self.path, checkpoint)

    def read_pending_intake(self, step_id: str) -> dict[str, Any] | None:
        """Read ``intake/<step_id>.json``, or ``None`` if absent or retired."""
        return read_pending_intake(self.path, step_id)

    def read_review_records(self, node: str | None = None) -> list[dict[str, Any]]:
        """Read every review submission in this run, optionally filtered by ``node``."""
        return read_review_records(self.path, node=node)

    def read_accumulated_blocks(
        self, step_ids: Iterable[str]
    ) -> dict[str, tuple[str, SentinelBlock]]:
        """``{block_name: (first_author_step_id, newest_block)}`` over passed steps.

        Preserves the first step that produced each block name as its author
        while returning the newest block version (including human edits or
        checkpoint selections).
        """
        found: dict[str, tuple[str, SentinelBlock]] = {}
        for step_id in step_ids:
            state = self.record.stages.get(step_id)
            if state is None or state.status != STATUS_PASSED:
                continue
            try:
                blocks = self.read_sentinels(step_id)
            except (OSError, EngineError, RunStoreError, SentinelError):
                continue
            for name, block in blocks.items():
                author = found[name][0] if name in found else step_id
                found[name] = (author, block)
        return found

    def write_review(self, node: str, record: Mapping[str, Any]) -> Path:
        """Keep what a reviewer submitted, before the engine is told about it.

        ``review/<node>-<n>.json`` holds the verdict, who gave it, and the
        before/after of every block they edited. It is written first and the
        approval second, so a human correction exists on disk -- and in the
        mirror -- before anything can act on it.

        ``n`` counts submissions at this node, not attempts: it is chosen
        from what is already on disk and never reuses a name. Two reviewers
        deciding the same visit therefore keep two files rather than one
        overwriting the other, which is the same rule as "never discard a
        human correction", applied to the file name.
        """
        folder = self.path / "review"
        index = 1 + len(list(folder.glob(f"{node}-*.json"))) if folder.is_dir() else 1
        while (folder / f"{node}-{index}.json").exists():  # pragma: no cover - paranoia
            index += 1
        return self._write_json(f"review/{node}-{index}.json", dict(record))

    def review_page_relpath(self, node: str, attempt: int) -> str:
        """Where the page for one visit to a human node lives, run-relative."""
        return f"review/{node}-{attempt}.html"

    def write_review_page(self, node: str, attempt: int, html: str) -> Path:
        """Keep the rendered review page as a run artifact.

        Written through the store rather than straight to disk so the mirror
        carries it: on Agent Runtime the container that halted may not be the
        one a reviewer's resume lands on, and a page only on the first
        container's disk would be a page nobody can open.
        """
        return self._write_text(self.review_page_relpath(node, attempt), html)

    def durable_uri(self, relpath: str) -> str | None:
        """The mirror's address for one run-relative file, when it has one.

        ``None`` with no mirror, or with a mirror that does not name its
        copies; a caller that needs to point a person at the durable copy
        must cope with either rather than invent a location.
        """
        locate = getattr(self._mirror, "uri", None)
        if locate is None:
            return None
        return str(locate(self.record.run_id, relpath))

    def write_checkpoint(self, name: str, payload: Mapping[str, Any]) -> Path:
        return self._write_json(f"checkpoints/{name}.json", dict(payload))

    def write_external(self, name: str, payload: Mapping[str, Any]) -> Path:
        """Record one hand-off to work outside the engine, e.g. filming.

        The file is the receipt: what was handed over, when, and from which
        stage. It is what a person reads to know the package the studio got.
        """
        return self._write_json(f"external/{name}.json", dict(payload))

    def write_quality_check(self, name: str, attempt: Mapping[str, Any]) -> Path:
        """Append one checker attempt to ``quality_checks/<name>.json`` and the run record.

        Every attempt is kept: the file is the check's trajectory, and a later
        reader must see the failures that led to the pass (or to the person).
        """
        entry = self.record.quality_checks.setdefault(
            name, {"attempts": [], "awaiting_human": False}
        )
        entry["attempts"].append(dict(attempt))
        self.save()
        return self._write_json(f"quality_checks/{name}.json", entry)

    def set_quality_check_awaiting_human(self, name: str, waiting: bool) -> None:
        entry = self.record.quality_checks.setdefault(
            name, {"attempts": [], "awaiting_human": False}
        )
        entry["awaiting_human"] = waiting
        self.save()
        self._write_json(f"quality_checks/{name}.json", entry)

    # ---- trajectories ----------------------------------------------------
    def write_trajectory(self, trajectory: Trajectory) -> Path:
        """Append one step attempt's trajectory and index it in run.json."""
        relpath = f"trajectories/{trajectory.step_id}.jsonl"
        path = self.path / relpath
        existing = path.read_text(encoding="utf-8") if path.is_file() else ""
        line = json.dumps(trajectory.to_dict(), sort_keys=True) + "\n"
        # Rewritten whole rather than appended so the mirror receives the full
        # file every time: a replacement container restores the same records.
        self._write_text(relpath, existing + line)
        self.record.trajectories.append(trajectory.index_entry())
        self.save()
        return path

    def now(self) -> str:
        """The store's clock, for records the engine stamps itself."""
        return str(self._clock())

    def read_trajectories(self, step_id: str) -> list[Trajectory]:
        """Every trajectory recorded for ``step_id``, read back from disk."""
        path = self.path / "trajectories" / f"{step_id}.jsonl"
        if not path.is_file():
            return []
        return [
            Trajectory.from_dict(json.loads(line))
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def next_trajectory_attempt(self, step_id: str, kind: str) -> int:
        """1 + the number of ``kind`` records already on disk for ``step_id``.

        A step id can carry two kinds -- ``emit`` is both the last stage and
        the delivery -- so attempts count per kind.
        """
        return 1 + sum(1 for t in self.read_trajectories(step_id) if t.kind == kind)

    def has_trajectory(self, step_id: str, attempt: int, kind: str | None = None) -> bool:
        """Is this attempt's trajectory on disk? Reads the file; trusts nothing else."""
        return any(
            t.attempt == attempt and (kind is None or t.kind == kind)
            for t in self.read_trajectories(step_id)
        )

    def has_human_edits(self, step_id: str) -> bool:
        """Has any checkpoint edited this stage's blocks in place?"""
        folder = self.path / "stages" / step_id / "human_edits"
        return folder.is_dir() and any(folder.glob("*.json"))

    def write_registers(self, checkpoint: str, registers: Mapping[str, Any]) -> Path:
        """Record what a checkpoint's reviewer selected and rejected, per bank."""
        self.record.registers[checkpoint] = dict(registers)
        self.save()
        return self._write_json("registers.json", self.record.registers)

    def write_human_edit(
        self,
        step_id: str,
        checkpoint: str,
        original: Mapping[str, SentinelBlock],
        edited: Mapping[str, SentinelBlock],
    ) -> Path:
        """Keep the AI original beside the reviewer's version of an edited block.

        The diff between the two is the training signal the self-learning
        phase reads; overwriting the original would throw it away.
        """
        return self._write_json(
            f"stages/{step_id}/human_edits/{checkpoint}.json",
            {
                "checkpoint": checkpoint,
                "step_id": step_id,
                "original": blocks_to_dict(original),
                "edited": blocks_to_dict(edited),
            },
        )

    def write_ledger_snapshot(self, snapshot: Mapping[str, Any]) -> Path:
        return self._write_json("ledger_snapshot.json", dict(snapshot))

    def write_emit(self, payload: Mapping[str, Any]) -> Path:
        self.record.emit = dict(payload)
        self.save()
        return self._write_json("emit.json", dict(payload))

    def write_emit_state(self, state: str, **detail: Any) -> dict[str, Any]:
        """Record where the emit got to, before and after the outbound call.

        Saved to ``run.json`` immediately -- an intent written after the call
        would record nothing about the crash it exists to describe. Returned
        so the caller can quote it without re-reading.
        """
        entry: dict[str, Any] = {"state": state, "at": self.now(), **detail}
        self.record.emit_state = entry
        self.save()
        self._write_json("emit_state.json", entry)
        return entry

    def emit_state(self) -> dict[str, Any] | None:
        """The journal as last written, or None if emit was never attempted."""
        return self.record.emit_state

    # ---- resume --------------------------------------------------------
    def resume_index(self, pipeline_slugs: list[str]) -> int:
        """Index of the first pipeline entry that has not passed or been skipped."""
        for index, slug in enumerate(pipeline_slugs):
            state = self.record.stages.get(slug)
            if state is None or state.status not in (STATUS_PASSED, STATUS_SKIPPED):
                return index
        return len(pipeline_slugs)


# ---- run-directory file-protocol readers (shared by RunStore & file providers) ----


def read_answered_approval_attempts(run_dir: str | Path, checkpoint: str) -> set[int]:
    """Visit numbers already answered for ``checkpoint`` in ``approvals/answered/``."""
    folder = Path(run_dir) / "approvals" / "answered"
    if not folder.is_dir():
        return set()
    answered: set[int] = set()
    for path in sorted(folder.glob(f"{checkpoint}-*.json")):
        try:
            prior = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):  # pragma: no cover - unreadable copy
            continue
        if prior.get("answers_attempt"):
            answered.add(int(prior["answers_attempt"]))
        for item in prior.get("co_signoffs") or ():
            if isinstance(item, Mapping) and item.get("answers_attempt"):
                answered.add(int(item["answers_attempt"]))
    return answered


def read_pending_approval(run_dir: str | Path, checkpoint: str) -> dict[str, Any] | None:
    """Read ``approvals/<checkpoint>.json``, returning ``None`` if absent or retired."""
    target = Path(run_dir) / "approvals" / f"{checkpoint}.json"
    if not target.is_file():
        return None
    raw = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(raw, Mapping) or raw.get("_retired"):
        return None
    return dict(raw)


def read_pending_role_approvals(
    run_dir: str | Path, checkpoint: str
) -> list[tuple[str, str, dict[str, Any]]]:
    """Return ``[(file_role, filename, payload), ...]`` for active role approval files."""
    folder = Path(run_dir) / "approvals"
    if not folder.is_dir():
        return []
    prefix = f"{checkpoint}."
    entries: list[tuple[str, str, dict[str, Any]]] = []
    for path in sorted(folder.glob(f"{checkpoint}.*.json")):
        file_role = path.stem[len(prefix) :]
        loaded = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(loaded, Mapping) or loaded.get("_retired"):
            continue
        entries.append((file_role, path.name, dict(loaded)))
    return entries


def read_pending_intake(run_dir: str | Path, step_id: str) -> dict[str, Any] | None:
    """Read ``intake/<step_id>.json``, returning ``None`` if absent or retired."""
    target = Path(run_dir) / "intake" / f"{step_id}.json"
    if not target.is_file():
        return None
    raw = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(raw, Mapping) or raw.get("_retired") is True:
        return None
    return dict(raw)


def read_review_records(run_dir: str | Path, node: str | None = None) -> list[dict[str, Any]]:
    """Every review submitted in a run, in order. Read-only, for tests and audits."""
    folder = Path(run_dir) / "review"
    if not folder.is_dir():
        return []
    records = [
        dict(json.loads(path.read_text(encoding="utf-8"))) for path in sorted(folder.glob("*.json"))
    ]
    return [r for r in records if node is None or r.get("node") == node]
