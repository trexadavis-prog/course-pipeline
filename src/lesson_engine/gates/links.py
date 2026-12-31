"""Expiring links: nothing time-limited is published.

``PACKAGE_NO_EXPIRING_LINKS``: every URL in the stage's output is matched
against the signed / time-limited URL shapes links.yaml lists (pre-signed
object-store URLs, expiry query tokens, SAS tokens, the workspace file proxy).
A hit is an error before the write, because an expired link is reported by the
importer only as a warning while the old asset silently stays in place
(CLAUDE.md, non-negotiables).

The check is pattern-based and says so in the map: a time-limited URL with no
recognisable marker passes.

``MalformedLinkGate`` is the other half, and a different question. An expiring
link resolves today and breaks tomorrow; a malformed one never resolved at all.
EGJ-C18 asks whether every link is "real and verifiable", but the judge cannot
fetch, so the only evidence it has is the text -- and the part of that question
the text answers on its own, whether the address is one a browser could resolve,
is mechanical. It runs here, where it costs no model call, and leaves the judge
the part it alone can do: whether a resolvable address points at what the line
says it does.
"""

from __future__ import annotations

import re
from typing import Any

from .configs import GateConfig, load_gate_config
from .protocol import GateContext, GateFinding, GateVerdict

GATE_ID = "expiring_links"
WELLFORMED_GATE_ID = "link_wellformed"

CODE_EXPIRING = "expiring_link"
CODE_MALFORMED = "malformed_link"

_TRAILING = ".,;:!?'\""
#: Closing punctuation a URL may be wrapped in. Wider than ``_TRAILING``
#: because the tail of a truncated address is read back out of the raw line,
#: brackets and all, rather than out of a match the pattern already excluded
#: them from.
_TAIL_TRAILING = _TRAILING + "]})>"

_AUTHORITY = re.compile(r"^(?P<host>[A-Za-z0-9._~%-]+)(?::(?P<port>\d+))?$")
#: A ``%`` that does not begin a two-digit escape -- a space typed as a bare
#: ``%`` rather than ``%20`` is the usual way this arrives.
_BAD_ESCAPE = re.compile(r"%(?![0-9A-Fa-f]{2})")


def _shown(url: str) -> str:
    """The address as a finding quotes it: long enough to identify it, short
    enough that the repair prompt is still mostly the rule.

    A long address is elided in the **middle**, because both ends carry the
    evidence -- an expiry token sits in the query string and a truncated
    filename sits at the very end, and cutting the tail off would quote back
    the one part of the line that looks fine.
    """
    if len(url) <= 90:
        return url
    return url[:45] + "…" + url[-44:]


class ExpiringLinkGate:
    """Every URL in every block, against the configured expiring-URL shapes."""

    gate_id = GATE_ID

    def __init__(self, *, config: GateConfig | None = None):
        self.config = config or load_gate_config()
        expiring, self._source = self.config.sourced("links", "expiring")
        self._url = re.compile(str(expiring["url_pattern"]))
        self._patterns = [
            (re.compile(str(entry["pattern"])), str(entry.get("label") or entry["pattern"]))
            for entry in expiring["patterns"]
        ]

    def _label(self, url: str) -> str | None:
        for pattern, label in self._patterns:
            if pattern.search(url):
                return label
        return None

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        findings: list[GateFinding] = []
        checked = 0
        for name, block in ctx.blocks.items():
            for index, line in enumerate(block.payload.splitlines(), start=1):
                for raw in self._url.findall(line):
                    url = raw.rstrip(_TRAILING)
                    checked += 1
                    label = self._label(url)
                    if label is None:
                        continue
                    shown = _shown(url)
                    findings.append(
                        GateFinding(
                            code=CODE_EXPIRING,
                            message=f"{name}: {label} at line {index}: {shown}",
                            sentinel=name,
                            hint=f"publish only durable links; upload the asset first ({self._source.cite()})",
                        )
                    )
        metadata: dict[str, Any] = {"links_checked": checked, "expiring": len(findings)}
        return GateVerdict.from_findings(GATE_ID, findings, attempt=ctx.attempt, metadata=metadata)


class MalformedLinkGate:
    """Every URL in every block, against what an address has to be to resolve.

    Only defects the text settles on its own are errors here. "This link does
    not go where the line says" is EGJ-C18's, because answering it needs the
    page; "this is not an address" needs nothing at all.
    """

    gate_id = WELLFORMED_GATE_ID

    def __init__(self, *, config: GateConfig | None = None):
        self.config = config or load_gate_config()
        rules, self._source = self.config.sourced("links", "wellformed")
        self._url = re.compile(str(rules["url_pattern"]))
        self._allowed_hosts = {str(host).lower() for host in rules.get("host_allowlist") or ()}
        truncation = rules["truncation"]
        self._max_words = int(truncation["max_words"])
        self._word = re.compile(str(truncation["word_pattern"]))
        self._extensions = tuple(
            "." + str(ext).lower().lstrip(".") for ext in truncation["extensions"]
        )

    def _unresolvable(self, url: str) -> str | None:
        """Why the address could not resolve as written, or None."""
        _, _, rest = url.partition("://")
        if not rest or rest.startswith("/"):
            return "no host after the scheme"
        authority = re.split(r"[/?#]", rest, maxsplit=1)[0]
        matched = _AUTHORITY.match(authority)
        if matched is None:
            return f"{authority!r} is not a hostname"
        host = matched["host"].rstrip(".").lower()
        if host not in self._allowed_hosts and "." not in host:
            return f"host {host!r} has no domain"
        if _BAD_ESCAPE.search(url):
            return "a % that does not begin a two-digit escape"
        return None

    def _continuation(self, url: str, tail: str) -> str | None:
        """The rest of the address, when `tail` continues it rather than prose.

        The URL pattern stops at the first space, so an address written with
        literal spaces in it arrives here already cut in half. What follows is
        the other half only when it reads like one: a few path-shaped words,
        no punctuation, ending in a media or document extension the matched
        part does not already carry.
        """
        if url.lower().endswith(self._extensions):
            return None
        words = tail.rstrip(_TAIL_TRAILING).split()
        if not words or len(words) > self._max_words:
            return None
        if not all(self._word.match(word) for word in words):
            return None
        if not words[-1].lower().endswith(self._extensions):
            return None
        return " ".join(words)

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        findings: list[GateFinding] = []
        checked = 0
        for name, block in ctx.blocks.items():
            for index, line in enumerate(block.payload.splitlines(), start=1):
                for match in self._url.finditer(line):
                    url = match.group(0).rstrip(_TRAILING)
                    checked += 1
                    rest = self._continuation(url, line[match.end() :])
                    if rest is not None:
                        reason = "an unencoded space in the address"
                        quoted = f"{url} {rest}"
                    else:
                        reason = self._unresolvable(url) or ""
                        if not reason:
                            continue
                        quoted = url
                    findings.append(
                        GateFinding(
                            code=CODE_MALFORMED,
                            message=f"{name}: {reason} at line {index}: {_shown(quoted)}",
                            sentinel=name,
                            hint=(
                                "publish an address that resolves as written; percent-encode "
                                f"a space as %20 ({self._source.cite()})"
                            ),
                        )
                    )
        metadata: dict[str, Any] = {"links_checked": checked, "malformed": len(findings)}
        return GateVerdict.from_findings(
            WELLFORMED_GATE_ID, findings, attempt=ctx.attempt, metadata=metadata
        )
