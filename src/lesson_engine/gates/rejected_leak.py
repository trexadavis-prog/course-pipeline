"""The rejected-content-leak gate.

When a reviewer chooses from an option bank, the options they did NOT choose
go to the run's register. Nothing downstream may reuse them: a rejected
gospel bridge must not resurface inside the Reason & Relate module, a
rejected break must not appear in the production scripts. Because every
downstream stage reads only the *selected* block, a leak means an agent
reconstructed rejected text from somewhere it should not have looked -- or
the harness handed it the wrong block. Either way it is a failed stage.

The check is textual and deterministic: every sentence of six or more words
in a rejected option, normalised, must not appear inside any output block.
Sentences a rejected option shares with a *selected* option are exempt --
shared boilerplate is not evidence of a leak.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from typing import Any

from .configs import GateConfig
from .protocol import SEVERITY_ERROR, GateContext, GateFinding, GateVerdict

GATE_ID = "rejected_content_leak"

#: A sentence shorter than this is too generic to prove anything.
MIN_WORDS = 6

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
_NON_WORD = re.compile(r"[^a-z0-9 ]+")
_SPACES = re.compile(r"\s+")


def _normalise(text: str) -> str:
    return _SPACES.sub(" ", _NON_WORD.sub(" ", text.lower())).strip()


def _strings(value: Any) -> Iterator[str]:
    """Every string inside a JSON-ish value, ids excluded."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for key, item in value.items():
            if key == "id":
                continue
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def sentences_of(value: Any) -> set[str]:
    """Normalised sentences of at least :data:`MIN_WORDS` words inside ``value``."""
    found: set[str] = set()
    for text in _strings(value):
        for raw in _SENTENCE_SPLIT.split(text):
            sentence = _normalise(raw)
            if len(sentence.split()) >= MIN_WORDS:
                found.add(sentence)
    return found


class RejectedContentLeakGate:
    """Rejected option text never flows past the checkpoint that rejected it."""

    gate_id = GATE_ID

    def __init__(self, *, config: GateConfig | None = None):
        # The gate reads the run's registers, not a config file; ``config`` is
        # accepted so the suite can build every gate the same way.
        self.config = config

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        registers = dict(getattr(ctx.run_record, "registers", {}) or {})
        findings: list[GateFinding] = []
        outputs = {name: _normalise(block.payload) for name, block in ctx.blocks.items()}
        checked = 0

        for checkpoint, banks in registers.items():
            for target, register in (banks or {}).items():
                rejected = list(register.get("rejected_options") or [])
                selected_ids = {str(i) for i in register.get("selected") or ()}
                allowed = sentences_of(
                    [
                        o
                        for o in _bank_options(ctx, register.get("source"))
                        if str(o.get("id")) in selected_ids
                    ]
                )
                for option in rejected:
                    checked += 1
                    ident = option.get("id") if isinstance(option, Mapping) else None
                    for sentence in sorted(sentences_of(option) - allowed):
                        for name, text in sorted(outputs.items()):
                            if sentence in text:
                                findings.append(
                                    GateFinding(
                                        code="rejected_content_leaked",
                                        message=(
                                            f"output {name!r} contains text from option {ident!r}, "
                                            f"which the reviewer rejected at {checkpoint!r} "
                                            f"({target!r}): {sentence[:80]!r}"
                                        ),
                                        severity=SEVERITY_ERROR,
                                        sentinel=name,
                                        hint="build only on the selected block; rejected options are off limits",
                                    )
                                )
                                break

        return GateVerdict.from_findings(
            self.gate_id,
            findings,
            attempt=ctx.attempt,
            metadata={"stage": ctx.step_id, "rejected_options_checked": checked},
        )


def _bank_options(ctx: GateContext, source: Any) -> list[Mapping[str, Any]]:
    """The full option bank a register drew from, if the run still has it."""
    if not isinstance(source, str):
        return []
    accumulated = ctx.prior_stages.get("__accumulated__") or {}
    block = accumulated.get(source) if isinstance(accumulated, Mapping) else None
    if block is None:
        return []
    try:
        data = block.as_json()
    except Exception:
        return []
    if isinstance(data, list):
        return [o for o in data if isinstance(o, Mapping)]
    if not isinstance(data, Mapping) or not isinstance(data.get("options"), list):
        return []
    return [o for o in data["options"] if isinstance(o, Mapping)]
