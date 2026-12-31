"""The Emitter seam: where a finished lesson goes.

The engine core knows only :class:`Emitter`, :class:`EmitRequest`, and
:class:`EmitResult`. Notion is today's destination and lives entirely in
``notion.py`` -- a future SharePoint or direct-to-LMS emitter drops in by
implementing this interface and registering a name in :func:`emitter_class`.

An emitter owns its own credentials: it declares them as
:attr:`Emitter.config_keys` and builds itself from a resolved config view in
:meth:`Emitter.from_config`, so a new destination needs no edit to
``config.py``.

The package ships exactly one implementation. Test doubles belong to the tests:
see ``tests/fakes.py``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, ClassVar, Protocol, runtime_checkable

from ..errors import EmitError
from ..sentinels import SentinelBlock, blocks_to_dict

STATUS_EMITTED = "emitted"
STATUS_DRY_RUN = "dry_run"

# ---- the emit lifecycle (ADR 0001) --------------------------------------
# Emit is the one step that changes something outside this process, so it is
# the one step where "did it happen?" cannot be answered by looking at our own
# files after a crash. The journal below is written to the run *before* the
# outbound call and updated after, so every crash point is distinguishable:
# a run found in EMITTING may or may not have delivered and must be
# reconciled; one found in EMITTED delivered but was never checked; only
# VERIFIED means a read confirmed the artifact.

#: Intent recorded, nothing sent yet -- or sent, and we crashed before knowing.
EMIT_EMITTING = "emitting"

#: The emitter returned success and nothing re-read the artifact. This is
#: where a dry run ends: nothing left the process, so there is nothing a read
#: could tell us that the return value has not already said.
EMIT_EMITTED = "emitted"

#: A read-back confirmed the artifact matches what was sent.
EMIT_VERIFIED = "verified"

#: Delivered, but this destination offers no read path, so nobody can say the
#: artifact matches. Distinct from VERIFIED on purpose -- see Blocker 3.
EMIT_UNVERIFIED = "unverified"

#: The emitter raised. Nothing was delivered, or delivery failed part way.
EMIT_FAILED = "failed"

#: The states in which the emit step is over and the run may keep the terms it
#: claimed. UNVERIFIED is in the set deliberately: with no read path anywhere,
#: excluding it would mean no live run ever confirmed a commitment, and the
#: ledger would fill with reservations nothing could ever settle. What
#: UNVERIFIED costs is recorded on the run, not paid by the ledger.
EMIT_DELIVERED_STATES: frozenset[str] = frozenset({EMIT_EMITTED, EMIT_VERIFIED, EMIT_UNVERIFIED})

#: Every destination :func:`emitter_class` can resolve. Enumerated rather than
#: left implicit in that function's branches so the set can be *asked for* --
#: the deployment-surface test walks it to collect each emitter's
#: ``config_keys`` and check those names reached the deploy path (#58).
KNOWN_EMITTERS: tuple[str, ...] = ("notion",)


@dataclass(frozen=True)
class EmitRequest:
    """A destination-agnostic description of the finished lesson."""

    run_id: str
    lesson: Mapping[str, Any]
    blocks: Mapping[str, SentinelBlock]
    dry_run: bool = True
    metadata: Mapping[str, Any] = field(default_factory=dict)

    @property
    def title(self) -> str:
        return str(self.lesson.get("title") or self.lesson.get("lesson_id") or "Untitled lesson")

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "lesson": dict(self.lesson),
            "dry_run": self.dry_run,
            "metadata": dict(self.metadata),
            "blocks": blocks_to_dict(self.blocks),
        }


@dataclass(frozen=True)
class EmitResult:
    """What the emitter did, in destination-agnostic terms."""

    emitter: str
    status: str
    target_ref: str | None = None
    payload: Mapping[str, Any] = field(default_factory=dict)
    warnings: tuple[str, ...] = field(default_factory=tuple)

    @property
    def delivered(self) -> bool:
        return self.status == STATUS_EMITTED

    def to_dict(self) -> dict[str, Any]:
        return {
            "emitter": self.emitter,
            "status": self.status,
            "target_ref": self.target_ref,
            "warnings": list(self.warnings),
            "payload": dict(self.payload),
        }


#: What a read-back found. ``absent`` is the answer that makes a retry safe;
#: ``mismatch`` is the one that must never be retried without a person.
VERIFY_MATCH = "match"
VERIFY_ABSENT = "absent"
VERIFY_MISMATCH = "mismatch"


@dataclass(frozen=True)
class EmitVerification:
    """The result of re-reading what was emitted."""

    state: str
    detail: str = ""
    target_ref: str | None = None

    @property
    def confirmed(self) -> bool:
        return self.state == VERIFY_MATCH

    def to_dict(self) -> dict[str, Any]:
        return {"state": self.state, "detail": self.detail, "target_ref": self.target_ref}


@runtime_checkable
class VerifyingEmitter(Protocol):
    """A destination that can be asked what it actually holds.

    Optional, and deliberately separate from :class:`Emitter`: no destination
    implements it yet. Notion's API could, but the state that matters for
    reconciliation is per-block identity, which is Blocker 3 -- the same read
    path the LMS developer owes us. Until one exists, the engine records an
    emit as ``unverified`` rather than pretending a send is a confirmation,
    and refuses to resume a run through an un-reconcilable emit.
    """

    def verify_emitted(self, request: EmitRequest, result: EmitResult) -> EmitVerification: ...


@runtime_checkable
class Emitter(Protocol):
    """The one interface the engine calls to deliver a lesson."""

    #: Both of these are read off the CLASS, before any instance exists --
    #: `emitter_class` resolves a name to a type and the config seam then reads
    #: `config_keys` from it. ClassVar states that, and is what makes
    #: `type[Emitter]` a type the checker can honour.
    name: ClassVar[str]

    #: ``config key -> environment variable`` this destination needs. The shared
    #: config table declares none of them -- an emitter owns its credentials, so
    #: adding a destination never edits ``config.py``.
    config_keys: ClassVar[Mapping[str, str]]

    @classmethod
    def from_config(cls, config: Any, *, dry_run: bool = True) -> Emitter:
        """Build from a config view in which :attr:`config_keys` are resolved."""
        ...

    def emit_lesson(self, request: EmitRequest) -> EmitResult: ...


def emitter_class(name: str) -> type[Emitter]:
    """Resolve a name to its implementation, imported only when selected.

    Separate from :func:`build_emitter` because the class must be reachable
    before construction: its :attr:`~Emitter.config_keys` say what to resolve.
    """
    if name == "notion":
        from .notion import NotionEmitter

        return NotionEmitter
    raise EmitError(f"unknown emitter {name!r} (known: {', '.join(KNOWN_EMITTERS)})")


def build_emitter(name: str, config: Any, *, dry_run: bool = True) -> Emitter:
    """Factory used by the engine.

    The chosen implementation says which config keys it needs and the config
    seam collects them, so nothing here knows one destination's credentials
    from another's.
    """
    implementation = emitter_class(name)
    return implementation.from_config(config.with_keys(implementation.config_keys), dry_run=dry_run)
