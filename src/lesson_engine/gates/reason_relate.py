"""Stage 1.2 deterministic gate for ``# Reason & Relate`` and ``FAITH HOOK`` blocks.

Reads ``registry/gate_config/reason_relate.yaml``, which quotes the verbatim
Skill 1.2 entry page (``specs/skills/stage-1/skill-1.2/SKILL.md``) for every
enforced rule:

1. ``# Reason & Relate`` opens the section and holds toggles in the exact order
   ``Bridge -> Learn It -> Apply It -> Learn It (optional)``, forbidding the
   retired ``Sources``, ``Media``, and ``Prompts`` toggles.
2. Every block inside ``# Reason & Relate`` ``Apply It`` carries a
   ``Block Title:`` field.
3. Curated real sources number ``3-6``, with at most ``2`` of any single source
   type, no whole scripture chapters, and no ``history.com`` links.
4. ``faith_hooks`` defines both Research ``FAITH HOOK`` blocks (``Check It`` and
   ``Apply It``), each carrying ``Prompt:`` and ``Apply It`` carrying
   ``Recommended Block:`` naming an actual block inside ``# Reason & Relate``
   ``Apply It``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from ..sentinels import SentinelBlock
from .blockread import cite as _cite
from .blockread import decoded as _decoded
from .blockread import flattened as _flat
from .blockread import quoted
from .configs import GateConfig, SourceRef, compile_patterns, load_gate_config
from .protocol import SEVERITY_ERROR, GateContext, GateFinding, GateVerdict

CONFIG = "reason_relate"
GATE_ID = "reason_relate"

REASON_RELATE_SENTINELS = ("reason_and_relate", "reason_relate_module")
FAITH_HOOKS_BLOCK = "faith_hooks"
SOURCES_BLOCK = "reason_relate_sources"
SOURCE_CLAIMS_BLOCK = "source_claims"

_H1_RE = re.compile(r"^#\s+(?P<title>.+?)\s*$")
_H2_OR_H3_RE = re.compile(r"^#{2,3}\s+(?P<label>.+?)\s*$")
_BOLD_LINE_RE = re.compile(r"^\*\*(?P<label>[^*\n]+)\*\*\s*$")
_TOP_BULLET_RE = re.compile(r"^[-*+][ \t]+(?P<label>.+?)[ \t]*$")
_NESTED_BULLET_RE = re.compile(r"^[ \t]{2,}[-*+][ \t]+(?P<label>.+?)[ \t]*$")
_TOGGLE_OPEN_RE = re.compile(r"^\s*<toggle>\s*$", re.IGNORECASE)
_TOGGLE_CLOSE_RE = re.compile(r"^\s*</toggle>\s*$", re.IGNORECASE)
_ALL_CAPS_BLOCK_RE = re.compile(
    r"^\s*(?:\*\*)?(?P<kind>[A-Z][A-Z ]{1,30}?)(?:\s*\([^)\n]+\))?(?:\*\*)?\s*$"
)
_BLOCK_LABEL_PATTERN = re.compile(r"(?im)^[ \t]*\**Block Title\**[ \t]*:[ \t]*(.+?)[ \t]*$")
_PROMPT_RE = re.compile(r"(?im)^[ \t]*\**Prompt\**[ \t]*:[ \t]*(.+?)[ \t]*$")
_RECOMMENDED_BLOCK_RE = re.compile(
    r"(?im)^[ \t]*\**Recommended Block\**[ \t]*:[ \t]*(.+?)[ \t]*$"
)
_FAITH_HOOK_HEADING_RE = re.compile(r"(?m)^[ \t]*\**FAITH HOOK\**[ \t]*$")
_VERSE_COLON_RE = re.compile(r":\s*\d+")


def _norm(value: str) -> str:
    return _flat(value).strip("*").strip().casefold()


def _quote(text: str, limit: int = 90) -> str:
    return quoted(text, limit, flatten=True)


def _parse_toggles(text: str, *, ignore_all_caps: set[str]) -> tuple[list[tuple[str, str]], list[str]]:
    """Return ``(top_level_toggles, nested_toggle_titles)`` from ``text``.

    Supports all three structural forms used across the specs and templates:
    1. ``<toggle>...</toggle>`` containers (with nesting depth tracking),
    2. Top-level Markdown bullet toggles (``- Bridge``, ``- Learn It``,
       ``- Apply It`` with indented ``  - **Explore**`` sub-toggles), and
    3. ``## Heading`` / bold module lines, including mixed ``## Apply It``
       sections containing nested ``<toggle>`` blocks.
    """
    top: list[tuple[str, list[str]]] = []
    nested_titles: list[str] = []
    mode: str | None = None  # "tag" | "bullet" | "heading"
    tag_depth = 0
    awaiting_top_tag_label = False
    awaiting_nested_tag_label = False

    def is_module_candidate(raw_label: str) -> str | None:
        cleaned = _flat(raw_label).strip("*").strip()
        if not cleaned or ":" in cleaned:
            return None
        base_upper = re.sub(r"\s*\([^)]*\)\s*$", "", cleaned).strip().upper()
        if base_upper in ignore_all_caps:
            return None
        return cleaned

    for raw in text.splitlines():
        if _TOGGLE_OPEN_RE.match(raw):
            if mode is None:
                mode = "tag"
            tag_depth += 1
            if mode == "tag" and tag_depth == 1:
                awaiting_top_tag_label = True
            else:
                awaiting_nested_tag_label = True
                if top:
                    top[-1][1].append(raw)
            continue

        if _TOGGLE_CLOSE_RE.match(raw):
            if mode == "tag" and tag_depth == 1:
                awaiting_top_tag_label = False
            elif top and tag_depth >= 1:
                top[-1][1].append(raw)
            awaiting_nested_tag_label = False
            tag_depth = max(tag_depth - 1, 0)
            continue

        if tag_depth >= 1:
            if mode == "tag" and tag_depth == 1:
                if awaiting_top_tag_label:
                    if raw.strip():
                        top.append((_flat(raw).strip("*").strip(), []))
                        awaiting_top_tag_label = False
                elif top:
                    top[-1][1].append(raw)
            else:
                if awaiting_nested_tag_label and raw.strip():
                    nested_titles.append(_flat(raw).strip("*").strip())
                    awaiting_nested_tag_label = False
                if top:
                    top[-1][1].append(raw)
            continue

        if mode in (None, "bullet"):
            bullet = _TOP_BULLET_RE.match(raw)
            if bullet is not None:
                candidate = is_module_candidate(bullet.group("label"))
                if candidate is not None:
                    mode = "bullet"
                    top.append((candidate, []))
                    continue
            if mode == "bullet":
                nested_bullet = _NESTED_BULLET_RE.match(raw)
                if nested_bullet is not None:
                    sub_label = _flat(nested_bullet.group("label")).strip("*").strip()
                    if sub_label and ":" not in sub_label and len(sub_label.split()) <= 4:
                        nested_titles.append(sub_label)
                if top:
                    top[-1][1].append(raw)
                continue

        if mode in (None, "heading"):
            heading = _H2_OR_H3_RE.match(raw) or _BOLD_LINE_RE.match(raw)
            if heading is not None:
                candidate = is_module_candidate(heading.group("label"))
                if candidate is not None:
                    mode = "heading"
                    top.append((candidate, []))
                    continue
            if mode == "heading" and top:
                top[-1][1].append(raw)

    return [(label, "\n".join(lines)) for label, lines in top], nested_titles


class ReasonRelateGate:
    """Deterministic post-flight gate for Stage 1.2 (Reason & Relate + Faith Hooks)."""

    gate_id = GATE_ID

    def __init__(self, *, config: GateConfig | None = None):
        self.config = config or load_gate_config()

    def _sourced(self, key: str) -> tuple[dict[str, Any], SourceRef]:
        return self.config.sourced(CONFIG, key)

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        module_name, module_block = self._find_module_block(ctx.blocks)
        faith_block = ctx.blocks.get(FAITH_HOOKS_BLOCK)
        sources_block = ctx.blocks.get(SOURCES_BLOCK)

        if module_block is None and faith_block is None and sources_block is None:
            return GateVerdict.from_findings(
                self.gate_id,
                (),
                attempt=ctx.attempt,
                metadata={
                    "stage": ctx.step_id,
                    "checked": False,
                    "reason": "no Reason & Relate blocks here",
                },
            )

        findings: list[GateFinding] = []
        apply_it_blocks: set[tuple[str, str]] | None = None

        if module_block is None:
            _, source = self._sourced("toggle_structure")
            findings.append(
                GateFinding(
                    code="reason_relate_missing",
                    message="Stage 1.2 output is missing the `# Reason & Relate` block",
                    severity=SEVERITY_ERROR,
                    sentinel=REASON_RELATE_SENTINELS[1],
                    hint=_cite(source),
                )
            )
        else:
            apply_it_blocks, more = self._check_module(module_name, module_block.payload)
            findings.extend(more)

        findings.extend(
            self._check_sources(
                ctx.blocks,
                module_name=module_name,
                module_block=module_block,
                sources_block=sources_block,
            )
        )

        if faith_block is None:
            _, source = self._sourced("faith_hooks")
            findings.append(
                GateFinding(
                    code="faith_hooks_missing",
                    message=f"Stage 1.2 output is missing the {FAITH_HOOKS_BLOCK!r} block",
                    severity=SEVERITY_ERROR,
                    sentinel=FAITH_HOOKS_BLOCK,
                    hint=_cite(source),
                )
            )
        else:
            findings.extend(self._check_faith_hooks(faith_block.payload, apply_it_blocks))

        return GateVerdict.from_findings(
            self.gate_id,
            findings,
            attempt=ctx.attempt,
            metadata={"stage": ctx.step_id, "checked": True},
        )

    @staticmethod
    def _find_module_block(
        blocks: Mapping[str, SentinelBlock],
    ) -> tuple[str, SentinelBlock | None]:
        for name in REASON_RELATE_SENTINELS:
            if name in blocks:
                return name, blocks[name]
        return REASON_RELATE_SENTINELS[1], None

    def _check_module(
        self, sentinel_name: str, payload: str
    ) -> tuple[set[tuple[str, str]] | None, list[GateFinding]]:
        toggle_cfg, toggle_src = self._sourced("toggle_structure")
        blocks_cfg, blocks_src = self._sourced("apply_it_blocks")
        wanted_h1 = _norm(str(toggle_cfg["section_heading"]))
        block_types = {str(t).strip().upper() for t in blocks_cfg["block_types"]}

        lines = payload.splitlines()
        section_lines: list[str] | None = None
        for line in lines:
            h1 = _H1_RE.match(line)
            if h1 is not None:
                if _norm(h1.group("title")) == wanted_h1:
                    section_lines = []
                    continue
                if section_lines is not None:
                    break
            elif section_lines is not None:
                section_lines.append(line)

        if section_lines is None:
            return None, [
                GateFinding(
                    code="missing_reason_relate_heading",
                    message=f"{sentinel_name!r} has no `# {toggle_cfg['section_heading']}` Heading 1",
                    severity=SEVERITY_ERROR,
                    sentinel=sentinel_name,
                    hint=_cite(toggle_src),
                )
            ]

        toggles, nested_titles = _parse_toggles(
            "\n".join(section_lines),
            ignore_all_caps=block_types | {"FAITH HOOK", "SCRIPTURE", "QUOTE", "IMAGE", "OTHER"},
        )
        retired_map = {_norm(str(name)): str(name) for name in toggle_cfg["retired_toggles"]}
        findings: list[GateFinding] = []

        for title in [t for t, _ in toggles] + nested_titles:
            key = _norm(title)
            if key in retired_map:
                findings.append(
                    GateFinding(
                        code="retired_toggle",
                        message=(
                            f"`# Reason & Relate` includes retired {retired_map[key]!r} toggle; "
                            "Sources, Media, and Prompts toggles are retired"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=sentinel_name,
                        hint=_cite(toggle_src),
                    )
                )

        active_order = [_norm(title) for title, _ in toggles if _norm(title) not in retired_map]
        allowed_orders = [
            [_norm(str(part)) for part in order] for order in toggle_cfg["allowed_orders"]
        ]
        if active_order not in allowed_orders:
            shown = [title for title, _ in toggles if _norm(title) not in retired_map]
            findings.append(
                GateFinding(
                    code="toggle_order",
                    message=(
                        f"`# Reason & Relate` has toggle order {shown}; expected "
                        "`Bridge -> Learn It -> Apply It -> Learn It (optional)`"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=sentinel_name,
                    hint=_cite(toggle_src),
                )
            )

        apply_it_body = next(
            (body for title, body in toggles if _norm(title) == "apply it"),
            None,
        )
        if apply_it_body is None:
            return None, findings

        extracted, block_findings = self._extract_apply_it_blocks(
            sentinel_name, apply_it_body, block_types, blocks_src
        )
        findings.extend(block_findings)
        return extracted, findings

    def _extract_apply_it_blocks(
        self,
        sentinel_name: str,
        apply_it_body: str,
        block_types: set[str],
        source: SourceRef,
    ) -> tuple[set[tuple[str, str]], list[GateFinding]]:
        segments: list[tuple[str, list[str]]] = []
        skip_next_toggle_title = False
        for raw in apply_it_body.splitlines():
            if _TOGGLE_OPEN_RE.match(raw):
                skip_next_toggle_title = True
                continue
            if _TOGGLE_CLOSE_RE.match(raw):
                skip_next_toggle_title = False
                continue
            if skip_next_toggle_title and raw.strip():
                skip_next_toggle_title = False
                # Nested Explore toggle title line (e.g. `Explore`) is a container, not a block.
                if _norm(raw) == "explore":
                    continue
            match = _ALL_CAPS_BLOCK_RE.match(raw)
            if match is not None:
                kind = re.sub(r"\s+", " ", match.group("kind")).strip().upper()
                if kind in block_types:
                    segments.append((kind, []))
                    continue
            if segments:
                segments[-1][1].append(raw)

        extracted: set[tuple[str, str]] = set()
        findings: list[GateFinding] = []
        for kind, lines in segments:
            seg_text = "\n".join(lines)
            found_label = _BLOCK_LABEL_PATTERN.search(seg_text)
            label_val = _flat(found_label.group(1)).strip("*").strip() if found_label else ""
            if not label_val:
                findings.append(
                    GateFinding(
                        code="apply_it_block_title_missing",
                        message=(
                            f"`# Reason & Relate` `Apply It` has a {kind} block with no "
                            "`Block Title:` field"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=sentinel_name,
                        hint=_cite(source),
                    )
                )
            else:
                extracted.add((_norm(kind), _norm(label_val)))
        return extracted, findings

    def _check_sources(
        self,
        blocks: Mapping[str, SentinelBlock],
        *,
        module_name: str,
        module_block: SentinelBlock | None,
        sources_block: SentinelBlock | None,
    ) -> list[GateFinding]:
        section, source = self._sourced("sources")
        domain_patterns = compile_patterns(
            section["forbidden_domains"], where="reason_relate.yaml:sources.forbidden_domains"
        )
        whole_chapter_re = re.compile(str(section["whole_chapter_pattern"]))
        prose_chapter_re = re.compile(
            str(section.get("prose_whole_chapter_pattern") or section["whole_chapter_pattern"])
        )
        findings: list[GateFinding] = []

        # 1. Forbidden source domains across Stage 1.2 outputs
        checked_names = [
            name
            for name in (SOURCES_BLOCK, SOURCE_CLAIMS_BLOCK, module_name, FAITH_HOOKS_BLOCK)
            if name in blocks
        ]
        seen_domain = False
        for name in checked_names:
            text = blocks[name].payload
            for pattern, meta in domain_patterns:
                found = pattern.search(text)
                if found is not None and not seen_domain:
                    seen_domain = True
                    findings.append(
                        GateFinding(
                            code="forbidden_source_domain",
                            message=(
                                f"{name!r} cites forbidden domain {meta.get('says', found.group(0))}: "
                                f"{_quote(found.group(0))}"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=name,
                            hint=_cite(source),
                        )
                    )

        # 2. Whole scripture chapter references in prose / claims
        prose_targets: list[tuple[str, str, re.Pattern[str]]] = []
        if module_block is not None:
            prose_targets.append((module_name, module_block.payload, prose_chapter_re))
        if SOURCE_CLAIMS_BLOCK in blocks:
            prose_targets.append(
                (SOURCE_CLAIMS_BLOCK, blocks[SOURCE_CLAIMS_BLOCK].payload, whole_chapter_re)
            )

        chapter_flagged = False
        for target_name, text, pattern in prose_targets:
            chapter_match = pattern.search(text)
            if chapter_match is not None:
                chapter_flagged = True
                findings.append(
                    GateFinding(
                        code="whole_scripture_chapter",
                        message=(
                            f"{target_name!r} cites whole scripture chapter "
                            f"{chapter_match.group(0)!r}; quote only a trimmed verse excerpt"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=target_name,
                        hint=_cite(source),
                    )
                )
                break

        # 3. Structured `reason_relate_sources` count, per-type cap, and scripture verse check
        if sources_block is None:
            findings.append(
                GateFinding(
                    code="sources_missing",
                    message=(
                        f"Stage 1.2 output is missing {SOURCES_BLOCK!r}; "
                        "3-6 curated sources are required"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=SOURCES_BLOCK,
                    hint=_cite(source),
                )
            )
            return findings

        entries = self._decode_source_entries(sources_block)
        if entries is None:
            findings.append(
                GateFinding(
                    code="sources_unreadable",
                    message=(
                        f"{SOURCES_BLOCK!r} is not readable JSON source data: expected an object "
                        "carrying a `sources` list of 3-6 source objects"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=SOURCES_BLOCK,
                    hint=_cite(source),
                )
            )
            return findings

        min_count = int(section["min_count"])
        max_count = int(section["max_count"])
        if not min_count <= len(entries) <= max_count:
            findings.append(
                GateFinding(
                    code="source_count",
                    message=(
                        f"{SOURCES_BLOCK!r} lists {len(entries)} source(s); Reason & Relate "
                        f"curates {min_count}-{max_count} sources"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=SOURCES_BLOCK,
                    hint=_cite(source),
                )
            )

        allowed_types = {str(t).strip().upper() for t in section["allowed_types"]}
        max_per_type = int(section["max_per_type"])
        type_counts: dict[str, int] = {}

        for idx, entry in enumerate(entries, start=1):
            raw_type = str(entry.get("type") or "").strip()
            kind = raw_type.upper()
            if kind not in allowed_types:
                findings.append(
                    GateFinding(
                        code="source_type_unknown",
                        message=(
                            f"source #{idx} declares type {raw_type or '(none)'!r}; allowed "
                            f"source types are {sorted(allowed_types)}"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=SOURCES_BLOCK,
                        hint=_cite(source),
                    )
                )
                continue
            type_counts[kind] = type_counts.get(kind, 0) + 1

            ref_text = " ".join(
                str(entry.get(k) or "").strip()
                for k in ("reference", "citation", "title")
                if entry.get(k)
            )
            if kind == "SCRIPTURE":
                if not _VERSE_COLON_RE.search(ref_text) and not chapter_flagged:
                    chapter_flagged = True
                    findings.append(
                        GateFinding(
                            code="whole_scripture_chapter",
                            message=(
                                f"source #{idx} ({ref_text or 'scripture'!r}) cites a whole "
                                "scripture chapter rather than a verse excerpt"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=SOURCES_BLOCK,
                            hint=_cite(source),
                        )
                    )
            elif whole_chapter_re.search(ref_text) and not chapter_flagged:
                chapter_flagged = True
                findings.append(
                    GateFinding(
                        code="whole_scripture_chapter",
                        message=(
                            f"source #{idx} ({ref_text!r}) cites a whole scripture chapter "
                            f"under {kind}"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=SOURCES_BLOCK,
                        hint=_cite(source),
                    )
                )

        for kind, count in sorted(type_counts.items()):
            if count > max_per_type:
                findings.append(
                    GateFinding(
                        code="source_type_cap",
                        message=(
                            f"{SOURCES_BLOCK!r} includes {count} {kind} sources; at most "
                            f"{max_per_type} of any single source type are allowed"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=SOURCES_BLOCK,
                        hint=_cite(source),
                    )
                )

        return findings

    @staticmethod
    def _decode_source_entries(block: SentinelBlock) -> Sequence[Mapping[str, Any]] | None:
        data = _decoded(block)
        if isinstance(data, list) and all(isinstance(item, Mapping) for item in data):
            return data
        if isinstance(data, Mapping):
            for key in ("sources", "items", "options"):
                candidate = data.get(key)
                if isinstance(candidate, list) and all(
                    isinstance(item, Mapping) for item in candidate
                ):
                    return candidate
        return None

    def _check_faith_hooks(
        self, payload: str, apply_it_blocks: set[tuple[str, str]] | None
    ) -> list[GateFinding]:
        section, source = self._sourced("faith_hooks")
        toggles, _ = _parse_toggles(payload, ignore_all_caps={"FAITH HOOK"})
        by_name = {_norm(title): body for title, body in toggles}
        recommended_target_toggle = _norm(str(section["recommended_on"]))
        findings: list[GateFinding] = []

        for toggle_name in section["required_toggles"]:
            label = str(toggle_name)
            body = by_name.get(_norm(label))
            if body is None or _FAITH_HOOK_HEADING_RE.search(body) is None:
                findings.append(
                    GateFinding(
                        code="faith_hook_missing",
                        message=(
                            f"{FAITH_HOOKS_BLOCK!r} is missing the Research `{label}` "
                            "`FAITH HOOK` block"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=FAITH_HOOKS_BLOCK,
                        hint=_cite(source),
                    )
                )
                continue

            prompt_match = _PROMPT_RE.search(body)
            prompt_val = _flat(prompt_match.group(1)).strip() if prompt_match else ""
            if not prompt_val or (prompt_val.startswith("[") and prompt_val.endswith("]")):
                findings.append(
                    GateFinding(
                        code="faith_hook_prompt_missing",
                        message=f"Research `{label}` `FAITH HOOK` has no `Prompt:` question",
                        severity=SEVERITY_ERROR,
                        sentinel=FAITH_HOOKS_BLOCK,
                        hint=_cite(source),
                    )
                )

            if _norm(label) == recommended_target_toggle:
                rec_match = _RECOMMENDED_BLOCK_RE.search(body)
                rec_val = _flat(rec_match.group(1)).strip("*").strip() if rec_match else ""
                if not rec_val:
                    findings.append(
                        GateFinding(
                            code="recommended_block_missing",
                            message=(
                                f"Research `{label}` `FAITH HOOK` has no `Recommended Block:` "
                                "naming a `# Reason & Relate` `Apply It` block"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=FAITH_HOOKS_BLOCK,
                            hint=_cite(source),
                        )
                    )
                elif apply_it_blocks is not None:
                    findings.extend(
                        self._check_recommended_target(rec_val, apply_it_blocks, source)
                    )

        return findings

    @staticmethod
    def _check_recommended_target(
        rec_val: str, apply_it_blocks: set[tuple[str, str]], source: SourceRef
    ) -> list[GateFinding]:
        if ":" not in rec_val:
            return [
                GateFinding(
                    code="recommended_block_unresolved",
                    message=(
                        f"`Recommended Block: {rec_val}` must be formatted as "
                        "`BLOCK TYPE: Block Title` naming a real R&R `Apply It` block"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=FAITH_HOOKS_BLOCK,
                    hint=_cite(source),
                )
            ]
        raw_kind, raw_title = rec_val.split(":", 1)
        base_kind = re.sub(r"\s*\([^)]*\)\s*$", "", raw_kind).strip()
        target = (_norm(base_kind), _norm(raw_title))
        if target not in apply_it_blocks:
            return [
                GateFinding(
                    code="recommended_block_unresolved",
                    message=(
                        f"`Recommended Block: {rec_val}` does not match any block inside "
                        "`# Reason & Relate` `Apply It`"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=FAITH_HOOKS_BLOCK,
                    hint=_cite(source),
                )
            ]
        return []
