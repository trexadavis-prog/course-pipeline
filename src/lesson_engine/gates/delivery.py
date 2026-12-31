"""Three gates that stand between a finished stage and delivery.

* :class:`SelfCheckGate` -- self-checks are regenerated from the FINAL
  artifact and quote evidence; any unchecked item blocks delivery.
* :class:`MarkdownRenderGate` -- output is native markdown, never escaped, and
  the render is verified before success is reported.
* :class:`StageIsolationGate` -- a stage never authors another stage's
  artifacts, and placeholders are wrapped in sentinel markers.

All three come from CLAUDE.md's non-negotiables rather than from C's split,
because they govern how a stage delivers rather than what a phase's check
document says about lesson content.
"""

from __future__ import annotations

import re
from typing import Any

from .artifact import LessonArtifact
from .blockread import quoted
from .configs import GateConfig, compile_patterns, load_gate_config
from .protocol import SEVERITY_WARNING, GateContext, GateFinding, GateVerdict

SELF_CHECK_GATE_ID = "self_check"
MARKDOWN_GATE_ID = "markdown_render"
ISOLATION_GATE_ID = "stage_isolation"

_CHECKBOX = re.compile(r"^\s*[-*]\s*\[(?P<mark>[ xX])\]\s*(?P<text>.+?)\s*$")
_EVIDENCE = re.compile(r"[\"“](?P<quote>[^\"”]{4,})[\"”]|`(?P<code>[^`]{4,})`")
_SENTINEL_SPAN = re.compile(
    r"<<<LESSON_SENTINEL\s+[^>]*>>>.*?<<<END_LESSON_SENTINEL\s+[^>]*>>>", re.DOTALL
)

_WHITESPACE = re.compile(r"\s+")


def _normalise(text: str) -> str:
    """Fold the differences a quote check is not about.

    Mirrors the folding C's migration uses to verify a gate rule's
    ``source_quote`` against its own source page: emphasis markers and
    whitespace runs differ freely without the quote being any less faithful.
    """
    return _WHITESPACE.sub(" ", re.sub(r"[*_`]+", "", text)).strip().lower()


def _quote(text: str, limit: int = 100) -> str:
    """Evidence for a finding. 100 characters is this gate's limit, not a shared one."""
    return quoted(text, limit)


# --------------------------------------------------------------------------
class SelfCheckGate:
    """The self-check must be true of the artifact it ships with.

        "Self-checks are regenerated from the final artifact state and quote
         evidence. An unchecked item blocks delivery."  -- CLAUDE.md

    Three failures, and the third is the one that matters:

    1. an item is unchecked                -> ``unchecked_item``
    2. a checked item quotes no evidence   -> ``no_evidence``
    3. a checked item quotes evidence that is NOT in the final artifact
       -> ``stale_evidence``

    (3) is what makes "regenerated from the final artifact state" mean
    something. A self-check written against an earlier draft, or written
    optimistically before the repair that was supposed to satisfy it, passes
    (1) and (2) and is exactly the thing that must not ship. Verifying each
    quoted span against the artifact catches it deterministically.
    """

    gate_id = SELF_CHECK_GATE_ID

    def __init__(self, *, config: GateConfig | None = None, require_present: bool = True):
        self.config = config or load_gate_config()
        self.require_present = require_present

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        artifact = LessonArtifact(ctx.blocks, config=self.config, raw_output=ctx.raw_output)
        blocks = artifact.role_blocks("self_check")

        if not blocks:
            if not self.require_present:
                return GateVerdict.from_findings(
                    self.gate_id, [], attempt=ctx.attempt, metadata={"present": False}
                )
            return GateVerdict.from_findings(
                self.gate_id,
                [
                    GateFinding(
                        code="self_check_missing",
                        message=(
                            f"stage {ctx.step_id!r} delivers no self-check block. "
                            "The check is required pre-delivery verification, not an "
                            "optional artifact."
                        ),
                    )
                ],
                attempt=ctx.attempt,
                metadata={"present": False},
            )

        # Evidence is verified against everything EXCEPT the self-check itself,
        # so a self-check cannot satisfy itself by quoting its own text.
        haystack = _normalise(
            "\n".join(
                block.payload for name, block in artifact.blocks.items() if block not in blocks
            )
        )

        findings: list[GateFinding] = []
        items = 0
        checked = 0
        for block in blocks:
            for line in block.payload.splitlines():
                match = _CHECKBOX.match(line)
                if not match:
                    continue
                items += 1
                text = match.group("text")
                if match.group("mark").strip().lower() != "x":
                    findings.append(
                        GateFinding(
                            code="unchecked_item",
                            message=(
                                f"self-check item is unchecked: {_quote(text)}. An "
                                "unchecked item blocks delivery."
                            ),
                            sentinel=block.name,
                        )
                    )
                    continue
                checked += 1
                evidence = [(m.group("quote") or m.group("code")) for m in _EVIDENCE.finditer(text)]
                if not evidence:
                    findings.append(
                        GateFinding(
                            code="no_evidence",
                            message=(
                                f"self-check item is checked but quotes no evidence: "
                                f"{_quote(text)}. Items are regenerated from the final "
                                "artifact and cite it."
                            ),
                            sentinel=block.name,
                            hint='quote the artifact text that satisfies the item, in "quotes" or `backticks`',
                        )
                    )
                    continue
                for span in evidence:
                    if _normalise(span) not in haystack:
                        findings.append(
                            GateFinding(
                                code="stale_evidence",
                                message=(
                                    f"self-check item cites evidence that is not in "
                                    f"the final artifact: {_quote(span)} (item: "
                                    f"{_quote(text)}). The check was not regenerated "
                                    "from the state being delivered."
                                ),
                                sentinel=block.name,
                            )
                        )

        if items == 0:
            # One finding per block, naming each by NAME. Attributing this to
            # `blocks[0]` would be positional addressing, and would name the
            # wrong block whenever a stage emits more than one self-check.
            findings.extend(
                GateFinding(
                    code="self_check_empty",
                    message=(
                        f"self-check block {block.name!r} contains no checkbox "
                        "items, so nothing was verified"
                    ),
                    sentinel=block.name,
                )
                for block in blocks
            )

        return GateVerdict.from_findings(
            self.gate_id,
            findings,
            attempt=ctx.attempt,
            metadata={"present": True, "items": items, "checked": checked},
        )


# --------------------------------------------------------------------------
class MarkdownRenderGate:
    """Native markdown, never escaped -- and the render is verified.

        "Native markdown, never escaped. Render is verified before success is
         reported."  -- CLAUDE.md

    "Verified" is the operative word. Checking only for backslash escapes
    would pass a payload that is one big fenced code block, which renders as
    literal text on the page and imports as nothing. So the gate both rejects
    escaping AND confirms the payload parses into the structure the corpus
    expects -- ``Label: value`` fields, headings, list items -- rather than
    into one undifferentiated blob.
    """

    gate_id = MARKDOWN_GATE_ID

    _ESCAPED = re.compile(r"\\(?P<char>[*_#\[\]()`>~|-])")
    _HTML_ENTITY = re.compile(r"&(?:amp|lt|gt|quot|#\d+);")
    _WHOLE_FENCE = re.compile(r"^\s*```[a-zA-Z]*\s*\n.*\n\s*```\s*$", re.DOTALL)
    _STRUCTURE = re.compile(
        r"(?m)^(?:#{1,6}\s+\S|\s*[-*]\s+\S|\s*\d+\.\s+\S|\s*\**[A-Z][A-Za-z &/]*\**\s*:)"
    )

    def __init__(self, *, config: GateConfig | None = None):
        self.config = config or load_gate_config()

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        findings: list[GateFinding] = []
        rendered: dict[str, Any] = {}

        for name, block in sorted(ctx.blocks.items()):
            payload = block.payload
            if not payload.strip():
                continue

            for match in self._ESCAPED.finditer(payload):
                line = self._line_of(payload, match.start())
                findings.append(
                    GateFinding(
                        code="escaped_markdown",
                        message=(
                            f"sentinel {name!r} escapes markdown: "
                            f"{match.group(0)!r} in {_quote(line)}. Output must be "
                            "native markdown -- an escaped marker publishes the "
                            "backslash."
                        ),
                        sentinel=name,
                    )
                )
                break  # one finding per block is enough to drive a repair

            entity = self._HTML_ENTITY.search(payload)
            if entity:
                findings.append(
                    GateFinding(
                        code="html_entity",
                        message=(
                            f"sentinel {name!r} contains HTML entity "
                            f"{entity.group(0)!r} in "
                            f"{_quote(self._line_of(payload, entity.start()))}; write "
                            "the character itself"
                        ),
                        sentinel=name,
                    )
                )

            if self._WHOLE_FENCE.match(payload):
                findings.append(
                    GateFinding(
                        code="fenced_payload",
                        message=(
                            f"sentinel {name!r} wraps its whole payload in a code "
                            "fence, so it renders as literal text rather than as "
                            "lesson content"
                        ),
                        sentinel=name,
                    )
                )

            if block.type != "json" and not self._STRUCTURE.search(payload):
                findings.append(
                    GateFinding(
                        code="unstructured_render",
                        message=(
                            f"sentinel {name!r} renders as undifferentiated prose: no "
                            "heading, list item, or `Label: value` field was found. "
                            "The importer reads structure, not paragraphs."
                        ),
                        sentinel=name,
                        severity=SEVERITY_WARNING,
                    )
                )

            unbalanced = self._unbalanced_emphasis(payload)
            if unbalanced:
                findings.append(
                    GateFinding(
                        code="unbalanced_emphasis",
                        message=(
                            f"sentinel {name!r} has unbalanced emphasis markers "
                            f"({unbalanced}); the render will bleed formatting past "
                            "the intended span"
                        ),
                        sentinel=name,
                    )
                )

            rendered[name] = {
                "lines": len(payload.splitlines()),
                "structured": bool(self._STRUCTURE.search(payload)),
            }

        return GateVerdict.from_findings(
            self.gate_id, findings, attempt=ctx.attempt, metadata={"rendered": rendered}
        )

    @staticmethod
    def _line_of(text: str, position: int) -> str:
        start = text.rfind("\n", 0, position) + 1
        stop = text.find("\n", position)
        return text[start : stop if stop != -1 else len(text)]

    @staticmethod
    def _unbalanced_emphasis(text: str) -> str | None:
        """Report an odd count of ``**`` on any single line.

        Per line rather than per block: the corpus writes bold labels
        line-by-line, and a block-wide count would let two separate errors
        cancel each other out.
        """
        for line in text.splitlines():
            if line.lstrip().startswith("```"):
                continue
            if line.count("**") % 2:
                return f"odd number of ** on {_quote(line)}"
        return None


# --------------------------------------------------------------------------
class StageIsolationGate:
    """A stage never authors another stage's artifacts.

        "Stage isolation. A stage never authors another stage's artifacts.
         Placeholders instead, wrapped in sentinel markers."  -- CLAUDE.md

    Two halves, both enforced:

    * **Ownership.** ``artifact_labels.yaml`` records which block roles each
      stage owns. A stage emitting a role it does not own has crossed the
      boundary regardless of how good the content is.
    * **Placeholder form.** A placeholder must be a sentinel block. A bare
      "TBD" line sitting in the prose outside every sentinel marker is not a
      placeholder -- it is text that will be published, because the parser
      discards everything outside the markers and the emitter never sees it as
      a slot to fill.
    """

    gate_id = ISOLATION_GATE_ID

    def __init__(self, *, config: GateConfig | None = None):
        self.config = config or load_gate_config()

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        labels = self.config["labels"]
        placeholders = labels.get("placeholders") or {}
        ownership = placeholders.get("ownership") or {}
        roles = labels.get("block_roles") or {}
        artifact = LessonArtifact(ctx.blocks, config=self.config, raw_output=ctx.raw_output)

        findings: list[GateFinding] = []
        stage = ctx.step_id
        owned = ownership.get(stage)

        if owned is None:
            findings.append(
                GateFinding(
                    code="stage_ownership_undeclared",
                    message=(
                        f"stage {stage!r} declares no block-role ownership in "
                        "artifact_labels.yaml, so whether it may author what it "
                        "just authored is undefined"
                    ),
                    severity=SEVERITY_WARNING,
                    hint="add the stage to placeholders.ownership as a reviewed PR",
                )
            )
            owned = []

        owned_set = set(owned)
        for role, spec in roles.items():
            names = set(spec.get("sentinel_names") or ())
            present = sorted(names & set(ctx.blocks))
            if not present or role in owned_set:
                continue
            other = sorted(
                other_stage
                for other_stage, other_roles in ownership.items()
                if role in (other_roles or ())
            )
            findings.append(
                GateFinding(
                    code="foreign_artifact_authored",
                    message=(
                        f"stage {stage!r} emitted {present}, which fills the "
                        f"{role!r} role owned by {other or 'no declared stage'}. A "
                        "stage never authors another stage's artifacts."
                    ),
                    sentinel=present[0],
                    hint=(
                        "emit a placeholder sentinel for the downstream stage to "
                        "fill instead of authoring its content"
                    ),
                )
            )

        findings.extend(self._bare_placeholders(ctx, placeholders))
        findings.extend(self._retired_labels(artifact))

        return GateVerdict.from_findings(
            self.gate_id,
            findings,
            attempt=ctx.attempt,
            metadata={
                "stage": stage,
                "owns": sorted(owned_set),
                "emitted": sorted(ctx.blocks),
            },
        )

    def _bare_placeholders(
        self, ctx: GateContext, placeholders: dict[str, Any]
    ) -> list[GateFinding]:
        patterns = compile_patterns(
            placeholders.get("bare_placeholder_patterns") or (),
            where="artifact_labels.yaml:placeholders.bare_placeholder_patterns",
        )
        outside = _SENTINEL_SPAN.sub("", ctx.raw_output or "")
        findings: list[GateFinding] = []
        for line in outside.splitlines():
            if not line.strip():
                continue
            for pattern, _meta in patterns:
                if pattern.search(line):
                    findings.append(
                        GateFinding(
                            code="unwrapped_placeholder",
                            message=(
                                f"placeholder text sits outside every sentinel "
                                f"marker: {_quote(line)}. Text outside the markers "
                                "is discarded by the parser, so this is not a slot "
                                "a later stage can fill -- wrap it in a sentinel "
                                "block."
                            ),
                        )
                    )
                    break
        return findings

    def _retired_labels(self, artifact: LessonArtifact) -> list[GateFinding]:
        """Segment labels written in a spelling the corpus retired.

        Two extraction labels are still written bold-italic in the source
        corpus (a source defect, flagged there rather than fixed here). This
        gate reads the lesson as it actually is (both spellings are matched)
        and reports the retired one rather than silently accepting it.
        """
        findings: list[GateFinding] = []
        for segment in artifact.retired_labels():
            findings.append(
                GateFinding(
                    code="retired_segment_label",
                    message=(
                        f"segment label {_quote(segment.label)} uses the spelling "
                        f"retired {segment.retired_label}. A line that is not an "
                        "ALL-CAPS module name, an Option header, a "
                        "`Recommended: Yes` marker, or a `Label: value` field "
                        "starts an untyped block and breaks the import."
                    ),
                )
            )
        return findings
