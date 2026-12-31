"""The break-marker fidelity gate.

Skill 1 proposes two or three break markers; the ID approves exactly those at
``script_review`` and the approved manifest becomes ``breaks_selected``. The
stage-1 skill page then states the hard rule this gate enforces:

    A break marker added, removed, or relocated in Skill 1.2

Skill 1.2 builds the Reason & Relate section around the approved breaks. It may
name them. It may not invent one, drop one, or move one, because production
films from the approved manifest and Agent 3 hangs its activities on the same
ids -- a break that moved between the ID's approval and the recording is a
re-shoot, not a note.

The check is deterministic and reads only blocks the run already has:

1. **Added.** Any break marker named in an output block that the approved
   manifest does not carry. Both the manifest's own ids (``BREAK-2``) and the
   prose form (``break 2``) count as naming it.
2. **Removed.** A stage output that re-renders the manifest -- a JSON block
   whose objects carry break ids -- missing an approved break.
3. **Relocated.** The same re-rendered manifest placing an approved break
   after a different segment than the approved one.

A stage the approved manifest has not reached yet is not this gate's business:
with no ``breaks_selected`` in the run, the gate passes and says so in its
metadata rather than inventing a finding.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from typing import Any

#: A block this gate cannot decode is simply not one of the blocks it reads:
#: a text block is not a malformed manifest.
from .blockread import decoded as _payload_json
from .blockread import options as _options
from .configs import GateConfig
from .protocol import SEVERITY_ERROR, GateContext, GateFinding, GateVerdict

GATE_ID = "break_marker_fidelity"

#: The block the ID's approval writes: ``{"version": 1, "options": [...]}``.
APPROVED_BLOCK = "breaks_selected"

#: The field an option uses to say where its break sits in the script.
PLACEMENT_FIELDS = ("after_segment", "after", "placement", "position")

#: ``BREAK-2``, ``BREAK 2`` or ``break 2`` -- the id form and the prose form.
_MARKER = re.compile(r"\bbreak[\s\-_]*#?(\d+)\b", re.IGNORECASE)


def break_numbers(text: str) -> set[str]:
    """Every break number named in ``text``, as strings."""
    return {match.group(1) for match in _MARKER.finditer(text)}


def _number_of(ident: Any) -> str | None:
    """The break number inside an option id, if the id carries one."""
    if ident is None:
        return None
    found = _MARKER.search(str(ident))
    return found.group(1) if found else None


def _placement_of(option: Mapping[str, Any]) -> Any:
    for field in PLACEMENT_FIELDS:
        if field in option:
            return option[field]
    return None


def _rendered_manifests(ctx: GateContext) -> Iterator[tuple[str, list[Mapping[str, Any]]]]:
    """Output blocks that re-render the break manifest, with their options."""
    for name, block in sorted(ctx.blocks.items()):
        options = _options(_payload_json(block))
        if options and all(_number_of(o.get("id") or o.get("break_id")) for o in options):
            yield name, options


class BreakMarkerFidelityGate:
    """The approved break markers survive Skill 1.2 unchanged."""

    gate_id = GATE_ID

    def __init__(self, *, config: GateConfig | None = None):
        # The gate reads the run's own blocks, not a config file; ``config`` is
        # accepted so the suite can build every gate the same way.
        self.config = config

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        accumulated = ctx.prior_stages.get("__accumulated__") or {}
        approved_block = (
            accumulated.get(APPROVED_BLOCK) if isinstance(accumulated, Mapping) else None
        )
        if approved_block is None:
            return GateVerdict.from_findings(
                self.gate_id,
                (),
                attempt=ctx.attempt,
                metadata={"stage": ctx.step_id, "approved_breaks": None, "checked": False},
            )

        approved_options = _options(_payload_json(approved_block))
        approved: dict[str, Any] = {}
        for option in approved_options:
            number = _number_of(option.get("id") or option.get("break_id"))
            if number is not None:
                approved[number] = _placement_of(option)

        findings: list[GateFinding] = []

        for name, block in sorted(ctx.blocks.items()):
            for number in sorted(break_numbers(block.payload) - set(approved)):
                findings.append(
                    GateFinding(
                        code="break_marker_added",
                        message=(
                            f"output {name!r} names break {number}, which the reviewer did not "
                            f"approve at the script review (approved: {sorted(approved) or 'none'})"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=name,
                        hint=f"build only on the approved breaks in {APPROVED_BLOCK!r}",
                    )
                )

        for name, options in _rendered_manifests(ctx):
            rendered = {
                number: _placement_of(option)
                for option, number in (
                    (o, _number_of(o.get("id") or o.get("break_id"))) for o in options
                )
                if number is not None
            }
            for number in sorted(set(approved) - set(rendered)):
                findings.append(
                    GateFinding(
                        code="break_marker_removed",
                        message=(
                            f"output {name!r} re-renders the break manifest without approved "
                            f"break {number}"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=name,
                        hint="an approved break may not be dropped; send the concern to the reviewer",
                    )
                )
            for number in sorted(set(approved) & set(rendered)):
                if approved[number] is None or rendered[number] is None:
                    continue
                if approved[number] != rendered[number]:
                    findings.append(
                        GateFinding(
                            code="break_marker_relocated",
                            message=(
                                f"output {name!r} places break {number} at "
                                f"{rendered[number]!r}; the reviewer approved {approved[number]!r}"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=name,
                            hint="a break marker may not move after the script review",
                        )
                    )

        return GateVerdict.from_findings(
            self.gate_id,
            findings,
            attempt=ctx.attempt,
            metadata={
                "stage": ctx.step_id,
                "approved_breaks": sorted(approved),
                "checked": True,
            },
        )
