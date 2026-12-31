"""The block-type catalog gate.

The LMS exposes no block-type catalog endpoint, so the catalog is a snapshot
that carries a staleness warning (CLAUDE.md, Blockers #1). This gate's whole
discipline follows from that:

    "Snapshot the catalog with a staleness warning and a gate that flags
     unknown names instead of guessing"
    "Gate flags ambiguous bare labels rather than passing them"

**It never resolves.** Not an unknown label, not an ambiguous one, not a
retired one. A wrong machine name in an import is silent cross-contamination
-- the same failure mode the correction path refuses a bypass for -- and a
guess is how you get one.

Two collisions are documented and both are handled here:

* ``NOTEBOOK`` maps to two machine names. A bare "NOTEBOOK" picks neither.
* ``QUOTE`` and ``OTHER`` map to the SAME machine name. Two labels collapsing
  into one entry is the mirror failure and is equally unresolvable.

The gate emits the staleness warning on every run, passing or failing. A
catalog that cannot be refreshed does not become fresher by going unmentioned,
and the warning travels into the run directory and the escalation payload.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from .artifact import LessonArtifact
from .configs import GateConfig, SourceRef, load_gate_config
from .protocol import SEVERITY_ERROR, SEVERITY_WARNING, GateContext, GateFinding, GateVerdict

GATE_ID = "block_type_catalog"


@dataclass(frozen=True)
class CatalogEntry:
    label: str
    machine_name: str
    verified: bool
    kind: str
    fields: tuple[str, ...] = ()
    note: str | None = None


@dataclass
class Catalog:
    """The snapshotted catalog, with its collisions precomputed."""

    entries: tuple[CatalogEntry, ...]
    retired: Mapping[str, Mapping[str, Any]]
    snapshot: Mapping[str, Any]
    collision_source: SourceRef | None = None
    declared_ambiguous: frozenset[str] = field(default_factory=frozenset)
    declared_shared: frozenset[str] = field(default_factory=frozenset)
    #: How an artifact may name the catalog entry it means. See the config's
    #: `collisions.disambiguation` for why this exists and when it goes away.
    disambiguation_field: str = "Block Type"
    disambiguation_within: int = 2

    @property
    def labels(self) -> set[str]:
        return {entry.label.upper() for entry in self.entries}

    @property
    def ambiguous_labels(self) -> dict[str, list[str]]:
        """Labels mapping to more than one machine name."""
        by_label: dict[str, set[str]] = defaultdict(set)
        for entry in self.entries:
            by_label[entry.label.upper()].add(entry.machine_name)
        return {label: sorted(names) for label, names in by_label.items() if len(names) > 1}

    @property
    def shared_machine_names(self) -> dict[str, list[str]]:
        """Machine names more than one label maps to."""
        by_machine: dict[str, set[str]] = defaultdict(set)
        for entry in self.entries:
            by_machine[entry.machine_name].add(entry.label.upper())
        return {name: sorted(labels) for name, labels in by_machine.items() if len(labels) > 1}

    def is_stale(self) -> bool:
        return not bool(self.snapshot.get("fetched"))

    def staleness_message(self) -> str:
        return (
            "block-type catalog is a snapshot, not a fetch "
            f"(snapshot_date={self.snapshot.get('snapshot_date')!r}, "
            f"reason={self.snapshot.get('reason')!r}); machine names are "
            f"{'UNVERIFIED' if not self.snapshot.get('machine_names_verified') else 'verified'}. "
            f"Unblocked by: {self.snapshot.get('unblocked_by')}."
        )


def load_catalog(config: GateConfig | None = None) -> Catalog:
    config = config or load_gate_config()
    data = config["catalog"]

    entries: list[CatalogEntry] = []
    for kind in ("modules", "sources"):
        section = data.get(kind) or {}
        SourceRef.from_dict(section.get("source"), where=f"lms_block_catalog.yaml:{kind}")
        for raw in section.get("entries") or ():
            entries.append(
                CatalogEntry(
                    label=str(raw.get("label")),
                    machine_name=str(raw.get("machine_name")),
                    verified=bool(raw.get("verified")),
                    kind=kind,
                    fields=tuple(str(f) for f in raw.get("fields") or ()),
                    note=raw.get("note"),
                )
            )

    retired_section = data.get("retired_modules") or {}
    retired = {
        str(raw.get("label")).upper(): dict(raw) for raw in retired_section.get("entries") or ()
    }

    collisions = data.get("collisions") or {}
    return Catalog(
        entries=tuple(entries),
        retired=retired,
        snapshot=dict(data.get("snapshot") or {}),
        collision_source=(
            SourceRef.from_dict(collisions.get("source"), where="lms_block_catalog.yaml:collisions")
            if collisions.get("source")
            else None
        ),
        declared_ambiguous=frozenset(
            str(x).upper() for x in collisions.get("ambiguous_labels") or ()
        ),
        declared_shared=frozenset(str(x) for x in collisions.get("shared_machine_names") or ()),
        disambiguation_field=str(
            (collisions.get("disambiguation") or {}).get("field_label") or "Block Type"
        ),
        disambiguation_within=int(
            (collisions.get("disambiguation") or {}).get("within_lines") or 2
        ),
    )


class BlockTypeCatalogGate:
    """Validates block-type names against the snapshotted LMS catalog."""

    gate_id = GATE_ID

    def __init__(self, *, config: GateConfig | None = None):
        self.config = config or load_gate_config()

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        catalog = load_catalog(self.config)
        artifact = LessonArtifact(ctx.blocks, config=self.config, raw_output=ctx.raw_output)

        ambiguous = catalog.ambiguous_labels
        shared = catalog.shared_machine_names
        findings: list[GateFinding] = []

        if catalog.is_stale():
            findings.append(
                GateFinding(
                    code="catalog_stale",
                    message=catalog.staleness_message(),
                    severity=SEVERITY_WARNING,
                    hint=(
                        "this warning is emitted on every run, passing or failing, "
                        "and is carried into the escalation payload; it clears when "
                        "the LMS exposes a catalog endpoint"
                    ),
                )
            )

        seen: set[str] = set()
        disambiguated: dict[str, str] = {}
        for name, line, declared in self._candidate_labels(artifact, catalog):
            upper = name.upper()
            if declared:
                disambiguated[upper] = declared
            if upper in seen:
                continue
            seen.add(upper)

            if upper in catalog.retired:
                entry = catalog.retired[upper]
                replacement = entry.get("replaced_by")
                findings.append(
                    GateFinding(
                        code="retired_block_type",
                        message=(
                            f"block type {name!r} is retired "
                            f"({entry.get('retired')}) and appears in {line.strip()!r}"
                            + (f"; use {replacement!r} instead" if replacement else "")
                        ),
                        severity=SEVERITY_ERROR,
                    )
                )
                continue

            if upper not in catalog.labels:
                findings.append(
                    GateFinding(
                        code="unknown_block_type",
                        message=(
                            f"block type {name!r} is not in the snapshotted LMS "
                            f"catalog (appears in {line.strip()!r}). This gate "
                            "flags an unknown name rather than guessing which "
                            "catalog entry was meant. Known: "
                            f"{sorted(catalog.labels)}"
                        ),
                        severity=SEVERITY_ERROR,
                        hint=(
                            "add the name to registry/gate_config/lms_block_catalog.yaml "
                            "as a reviewed PR if the LMS really has it, or correct "
                            "the artifact -- do not resolve it here"
                        ),
                    )
                )
                continue

            if upper in ambiguous:
                # The ARTIFACT may resolve this; the gate never does. A
                # `Block Type:` line under the name states which catalog entry
                # was meant, and the gate only reads the choice.
                declared_here = disambiguated.get(upper)
                if declared_here in ambiguous[upper]:
                    continue
                findings.append(
                    self._collision(
                        catalog,
                        code="ambiguous_block_label",
                        message=(
                            f"bare label {name!r} is ambiguous: it maps to "
                            f"{len(ambiguous[upper])} catalog entries "
                            f"({ambiguous[upper]}). It appears in {line.strip()!r}."
                            + (
                                f" It declares {catalog.disambiguation_field}: "
                                f"{declared_here!r}, which is not one of them."
                                if declared_here
                                else ""
                            )
                            + " Never resolved silently."
                        ),
                        fix=(
                            f"write a `{catalog.disambiguation_field}: "
                            f"<{'|'.join(ambiguous[upper])}>` line directly under "
                            "the ALL-CAPS name"
                        ),
                    )
                )
                continue

            machine = next(
                (e.machine_name for e in catalog.entries if e.label.upper() == upper),
                None,
            )
            if machine and machine in shared:
                others = [label for label in shared[machine] if label != upper]
                if disambiguated.get(upper) == machine:
                    # The artifact named the entry it means. The collision is
                    # still real -- two labels, one machine name -- but the
                    # ambiguity is the LMS's, not this artifact's.
                    continue
                findings.append(
                    self._collision(
                        catalog,
                        code="ambiguous_block_label",
                        message=(
                            f"label {name!r} shares machine name {machine!r} with "
                            f"{others}, so the importer cannot tell them apart. "
                            f"It appears in {line.strip()!r}. Never resolved "
                            "silently."
                        ),
                        fix=(
                            f"write a `{catalog.disambiguation_field}: {machine}` "
                            "line directly under the ALL-CAPS name to state which "
                            "entry is meant"
                        ),
                    )
                )

        return GateVerdict.from_findings(
            self.gate_id,
            findings,
            attempt=ctx.attempt,
            metadata={
                "snapshot": dict(catalog.snapshot),
                "labels_seen": sorted(seen),
                "ambiguous_labels": ambiguous,
                "shared_machine_names": shared,
                "declared_ambiguous": sorted(catalog.declared_ambiguous),
                "declared_shared": sorted(catalog.declared_shared),
                "disambiguated": dict(disambiguated),
            },
        )

    def _collision(
        self, catalog: Catalog, *, code: str, message: str, fix: str = ""
    ) -> GateFinding:
        hint = (
            "the LMS developer owns this collision; until the catalog endpoint "
            "exists the ARTIFACT must say which entry it means -- this gate "
            "never decides for it"
        )
        if fix:
            hint = f"{fix}. {hint}"
        if catalog.collision_source is not None:
            hint = (
                f"{catalog.collision_source.cite()} records it: "
                f'"{catalog.collision_source.quote}". ' + hint
            )
        return GateFinding(code=code, message=message, severity=SEVERITY_ERROR, hint=hint)

    def _candidate_labels(
        self, artifact: LessonArtifact, catalog: Catalog
    ) -> list[tuple[str, str, str | None]]:
        """ALL-CAPS block-type names, each with its line and any declared entry.

        The declared entry comes from a ``Block Type:`` field line sitting
        directly under the name. Reading it is not resolving: an artifact that
        writes nothing gets no resolution, and one that writes a machine name
        the catalog does not have gets reported rather than believed.
        """
        field_label = catalog.disambiguation_field
        declared_re = re.compile(rf"^\s*\**{re.escape(field_label)}\**\s*:\s*(?P<value>\S+)\s*$")
        lines = artifact.all_text().splitlines()
        found: list[tuple[str, str, str | None]] = []

        for index, line in enumerate(lines):
            # The same recogniser the module parser uses, so a Title-Case name
            # from the P1/P3 check documents is seen here too. Recognising only
            # ALL CAPS would let `Wonder Talk` -- a retired name -- pass this
            # gate unmentioned in exactly the phases that still write it.
            name = artifact.type_line(line)
            if not name:
                continue
            declared: str | None = None
            looked = 0
            for follower in lines[index + 1 :]:
                if not follower.strip():
                    continue
                looked += 1
                if looked > catalog.disambiguation_within:
                    break
                declaration = declared_re.match(follower)
                if declaration:
                    declared = declaration.group("value").strip()
                    break
            found.append((name, line, declared))
        return found
