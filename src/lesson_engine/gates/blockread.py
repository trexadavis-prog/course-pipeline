"""How a gate reads a sentinel block and quotes what it found.

Four of the Agent-lane gate modules carried byte-identical private copies of
these readers, and five carried near-identical quoting helpers that differed
only in their length limit. One copy drifting from the rest would not fail a
test. It would change the evidence a gate puts in a finding, and that evidence
is what a person acts on at the review node (ADR 0006). So the readers live
here once, and the per-gate decision -- how long a quote may be, whether the
source's own wording is flattened first -- stays an argument at the call site.

Nothing here decides anything: these are readers and formatters. Every rule
stays in the gate module that owns it.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any

from ..sentinels import SentinelBlock
from .configs import SourceRef

_WHITESPACE = re.compile(r"\s+")


def decoded(block: SentinelBlock | None) -> Any:
    """A block's payload as JSON, or ``None`` when it is not JSON.

    A gate that cannot read its block reports that it could not read it. It
    never raises, because a malformed payload is a finding the person needs to
    see, not an exception that hides the stage that wrote it.
    """
    if block is None:
        return None
    try:
        return json.loads(block.payload)
    except ValueError:
        return None


def options(value: Any) -> list[Mapping[str, Any]]:
    """The option list of an option-bank payload, or an empty list."""
    if isinstance(value, list):
        return [o for o in value if isinstance(o, Mapping)]
    if not isinstance(value, Mapping) or not isinstance(value.get("options"), list):
        return []
    return [o for o in value["options"] if isinstance(o, Mapping)]


def flattened(text: str) -> str:
    """Markdown emphasis dropped and whitespace collapsed, for exact-line checks."""
    return _WHITESPACE.sub(" ", str(text).replace("*", "").replace("`", "")).strip()


def quoted(text: str, limit: int, *, flatten: bool = False) -> str:
    """One line of evidence, truncated with an ellipsis at ``limit``.

    ``flatten`` also drops markdown emphasis. A gate reading a JSON payload
    wants it (the payload's ``*`` is the author's, not the page's); a gate
    reading a page does not, because the emphasis is part of what it checks.
    """
    flat = flattened(text) if flatten else " ".join(str(text).split())
    return repr(flat if len(flat) <= limit else flat[: limit - 1] + "…")


def cite(source: SourceRef, quote: str | None = None, *, flatten: bool = False) -> str:
    """``<page> says: "<the line the rule comes from>"``."""
    said = quote or source.quote
    return f'{source.cite()} says: "{flattened(said) if flatten else said}"'
