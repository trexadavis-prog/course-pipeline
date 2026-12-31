"""Stage 3 gates (`ApplyItOptionBankGate` & `ApplyItCleanupGate`).

Enforces the Dec 17 Lesson Template (`specs/lesson-template.md`), Stage 3.1
(`specs/skills/stage-3/skill-3.1/SKILL.md`), Stage 3.2
(`specs/skills/stage-3/skill-3.2/SKILL.md`), and `host-lms`
lesson parser heading/field rules via `registry/gate_config/apply_it.yaml`.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from ..sentinels import SentinelBlock
from .blockread import cite as _cite
from .blockread import decoded as _decoded
from .blockread import flattened as _flat
from .blockread import options as _options
from .blockread import quoted
from .configs import GateConfig, SourceRef, compile_patterns, load_gate_config
from .protocol import SEVERITY_ERROR, GateContext, GateFinding, GateVerdict, resolve_phase

CONFIG = "apply_it"

GATE_ID = "apply_it_option_bank"
CLEANUP_GATE_ID = "apply_it_cleanup"

OPTION_BANK_BLOCK = "apply_it_option_bank"
RESEARCH_MODULES_BLOCK = "research_modules_final"
MATERIALS_BLOCK = "materials_module"
SCRIPT_BLOCK = "learn_it_script"
SCRIPTS_PAGE_BLOCK = "scripts_page"
PROPS_PAGE_BLOCK = "props_page"

_BREAK = re.compile(r"\bbreak[\s\-_]*#?(\d+)\b", re.IGNORECASE)
_CANONICAL_SECTIONS = ("Check It", "Apply It", "Review It")
_SECTION_LOOKUP = {s.casefold(): s for s in _CANONICAL_SECTIONS}
_OBJECTIVE_LINE = re.compile(r"(?m)^\s*([123])\.\s+(.+?)\s*$")
_VIDEO_SEG_HEADING = re.compile(
    r"(?im)^[ \t]*#{1,4}[ \t]*\**(?:Research[ \t]+)?(?:Video|Segment|Learn It)[ \t]*#?(\d+)\b[^\n]*$"
)
_RR_HEADING = re.compile(r"(?im)^[ \t]*#{1,4}[ \t]*\**Reason\s*(?:&|and)\s*Relate\b")


def _unescaped(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, Mapping):
        return "\n".join(_unescaped(v) for v in value.values())
    if isinstance(value, list):
        return "\n".join(_unescaped(v) for v in value)
    return ""


def _label(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip().upper()


def _norm_phase(phase: str) -> str:
    p = str(phase or "").strip()
    return p if p in ("1", "2", "3") else "2"


def _field_line(field: str) -> re.Pattern[str]:
    return re.compile(
        rf"(?im)^[ \t]*\**{re.escape(field)}\**[ \t]*:(?!//)\**[ \t]*(?P<val>.*)$"
    )


def _first_line(text: str) -> str:
    for line in str(text).splitlines():
        if line.strip():
            return line.strip()
    return ""


def _strip_bold(line: str) -> str:
    s = line.strip()
    if s.startswith("**") and s.endswith("**") and len(s) >= 4:
        return s[2:-2].strip()
    return s.replace("**", "").strip()


def _quote(text: str, limit: int = 90) -> str:
    return quoted(text, limit, flatten=True)


def _accumulated(ctx: GateContext) -> Mapping[str, SentinelBlock]:
    merged: dict[str, SentinelBlock] = {}
    for stage_name, blocks in (ctx.prior_stages or {}).items():
        if stage_name != "__accumulated__" and isinstance(blocks, Mapping):
            merged.update(blocks)
    acc = (ctx.prior_stages or {}).get("__accumulated__")
    if isinstance(acc, Mapping):
        merged.update(acc)
    return merged


def _extract_numbered_objectives(text: str) -> list[str]:
    found: dict[str, str] = {}
    for m in _OBJECTIVE_LINE.finditer(text):
        num = m.group(1)
        if num not in found:
            found[num] = _flat(m.group(2))
        if len(found) == 3:
            break
    return [found[k] for k in ("1", "2", "3") if k in found]


def _extract_research_script_segments(scripts_text: str) -> list[str]:
    rr_match = _RR_HEADING.search(scripts_text)
    research_part = scripts_text[: rr_match.start()] if rr_match else scripts_text
    matches = list(_VIDEO_SEG_HEADING.finditer(research_part))
    if not matches:
        return []
    segments: list[str] = []
    for idx, m in enumerate(matches):
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(research_part)
        body = research_part[m.end() : end]
        spoken_lines = [
            ln.strip()
            for ln in body.splitlines()
            if ln.strip()
            and not ln.strip().startswith(("*[", "*(", "**Link:", "Link:", "**Transcript:", "Transcript:"))
            and not re.match(r"^\*{0,3}(?:Prop Demonstration|Immersive Moment)\b", ln.strip())
        ]
        segments.append(_flat(" ".join(spoken_lines)))
    return segments


class _ApplyItGate:
    """Shared config access for Stage 3.1 and Stage 3.2 gates."""

    def __init__(self, *, config: GateConfig | None = None):
        self.config = config or load_gate_config()

    def _sourced(self, key: str) -> tuple[dict[str, Any], SourceRef]:
        return self.config.sourced(CONFIG, key)


class ApplyItOptionBankGate(_ApplyItGate):
    """Stage 3.1 (`apply_it_option_bank`) deterministic gate."""

    gate_id = GATE_ID

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        block = ctx.blocks.get(OPTION_BANK_BLOCK)
        if block is None:
            return GateVerdict.from_findings(
                self.gate_id,
                (),
                attempt=ctx.attempt,
                metadata={"stage": ctx.step_id, "checked": False, "reason": "no option bank here"},
            )

        decoded = _decoded(block)
        options = _options(decoded)
        if not isinstance(decoded, Mapping) or not options:
            return GateVerdict.from_findings(
                self.gate_id,
                [
                    GateFinding(
                        code="option_bank_unreadable",
                        message=(
                            f"{OPTION_BANK_BLOCK!r} is not a readable option bank: expected "
                            '{"version": 1, "options": [...]}'
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=OPTION_BANK_BLOCK,
                        hint="every option in apply_it_option_bank must be addressable by id",
                    )
                ],
                attempt=ctx.attempt,
                metadata={"stage": ctx.step_id, "checked": True, "options": 0},
            )

        fields = self.config.section(CONFIG, "option_fields")
        phase = _norm_phase(resolve_phase(ctx))
        by_section, findings = self._group(options, fields)

        findings.extend(self._learn_it_merge_and_sync(ctx, decoded))
        findings.extend(self._faith_hooks(decoded))
        findings.extend(self._counts(by_section, fields, phase))
        findings.extend(self._order(by_section, fields))
        findings.extend(self._letters(by_section, fields, phase))
        findings.extend(self._bodies(decoded, by_section, fields, phase))
        findings.extend(self._review_it(ctx, decoded, by_section, fields, phase))
        findings.extend(self._project_shell(decoded))
        findings.extend(self._whole_bank(block))
        findings.extend(self._vocabulary(ctx, by_section, fields))

        return GateVerdict.from_findings(
            self.gate_id,
            findings,
            attempt=ctx.attempt,
            metadata={
                "stage": ctx.step_id,
                "checked": True,
                "phase": phase,
                "options": len(options),
                "sections": list(by_section),
            },
        )

    def _group(
        self, options: Sequence[Mapping[str, Any]], fields: Mapping[str, Any]
    ) -> tuple[dict[str, list[Mapping[str, Any]]], list[GateFinding]]:
        order_sec, order_source = self._sourced("category_order")
        known_cats = {_label(name) for name in order_sec["order"]}
        by_section: dict[str, list[Mapping[str, Any]]] = {s: [] for s in _CANONICAL_SECTIONS}
        findings: list[GateFinding] = []
        for option in options:
            raw_mod = str(option.get(str(fields["module"])) or "").strip()
            canon = _SECTION_LOOKUP.get(raw_mod.casefold())
            if canon is None:
                findings.append(
                    GateFinding(
                        code="option_module_missing",
                        message=(
                            f"option {option.get('id', '?')!r} declares module {raw_mod!r}; "
                            f"expected one of {list(_CANONICAL_SECTIONS)}"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=OPTION_BANK_BLOCK,
                        hint=_cite(order_source),
                    )
                )
                continue
            cat = _label(option.get(str(fields["category"])))
            if cat not in known_cats:
                findings.append(
                    GateFinding(
                        code="option_category_unknown",
                        message=(
                            f"option {option.get('id', '?')!r} has unknown category "
                            f"{cat or '(none)'!r}; expected one of {order_sec['order']}"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=OPTION_BANK_BLOCK,
                        hint=_cite(order_source),
                    )
                )
            by_section[canon].append(option)
        return by_section, findings

    def _learn_it_merge_and_sync(
        self, ctx: GateContext, decoded: Mapping[str, Any]
    ) -> list[GateFinding]:
        section, source = self._sourced("learn_it_merge")
        expected = int(section["expected_learn_its"])
        segments = decoded.get("learn_it_segments")
        findings: list[GateFinding] = []
        if not isinstance(segments, list) or len(segments) != expected or any(
            not str(s or "").strip() for s in segments
        ):
            count = len(segments) if isinstance(segments, list) else 0
            findings.append(
                GateFinding(
                    code="learn_it_segment_count",
                    message=(
                        f"{OPTION_BANK_BLOCK!r} carries {count} Learn It segment(s); "
                        f"every lesson must have exactly {expected} Learn Its"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=OPTION_BANK_BLOCK,
                    hint=_cite(source),
                )
            )
            return findings

        scripts_block = _accumulated(ctx).get(SCRIPTS_PAGE_BLOCK)
        if scripts_block is None:
            return findings
        raw_scripts = scripts_block.payload
        if not raw_scripts.strip():
            return findings
        extracted = _extract_research_script_segments(raw_scripts)
        allowed = [int(x) for x in section["allowed_script_segments"]]
        if len(extracted) not in allowed:
            findings.append(
                GateFinding(
                    code="scripts_segment_count",
                    message=(
                        f"scripts_page has {len(extracted)} Research segment(s); "
                        f"Stage 3.1 requires {allowed}"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=OPTION_BANK_BLOCK,
                    hint=_cite(source),
                )
            )
            return findings

        clean_ext = [_flat(re.sub(r"\[[^\]\n]+\]", " ", s)).casefold() for s in extracted]
        targets = (
            [clean_ext[0], clean_ext[1], clean_ext[2]]
            if len(clean_ext) == 3
            else [f"{clean_ext[0]} {clean_ext[1]}", clean_ext[2], clean_ext[3]]
        )
        for idx, (seg, target) in enumerate(zip(segments, targets, strict=True), start=1):
            clean_seg = _flat(re.sub(r"\[[^\]\n]+\]", " ", str(seg))).casefold()
            clauses = [
                _flat(re.sub(r"\[[^\]\n]+\]", " ", part)).casefold()
                for part in str(seg).splitlines()
                if len(_flat(re.sub(r"\[[^\]\n]+\]", " ", part)).split()) >= 5
            ]
            if not clauses:
                clauses = [clean_seg]
            missing_merge_part = False
            if len(clean_ext) == 4 and idx == 1:
                for sub_ext in (clean_ext[0], clean_ext[1]):
                    has_sub = (
                        any(c in sub_ext for c in clauses) or sub_ext in clean_seg
                        if len(sub_ext.split()) >= 5
                        else bool(sub_ext) and sub_ext in clean_seg
                    )
                    if not has_sub:
                        missing_merge_part = True
                        break
            if not clean_seg or any(clause not in target for clause in clauses) or missing_merge_part:
                findings.append(
                    GateFinding(
                        code="scripts_sync_mismatch",
                        message=(
                            f"Learn It {idx} transcript is not synced with `scripts_page`: "
                            f"{_quote(str(seg))}"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=OPTION_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
        return findings

    def _faith_hooks(self, decoded: Mapping[str, Any]) -> list[GateFinding]:
        section, source = self._sourced("faith_hooks")
        hooks = decoded.get("faith_hooks")
        findings: list[GateFinding] = []
        if not isinstance(hooks, Mapping):
            return [
                GateFinding(
                    code="faith_hook_missing",
                    message="apply_it_option_bank is missing the `faith_hooks` mapping",
                    severity=SEVERITY_ERROR,
                    sentinel=OPTION_BANK_BLOCK,
                    hint=_cite(source),
                )
            ]
        for req in section["required_sections"]:
            body = str(hooks.get(str(req)) or "").strip()
            if not body or "FAITH HOOK" not in body or not _field_line("Prompt").search(body):
                findings.append(
                    GateFinding(
                        code="faith_hook_missing",
                        message=f"{req!r} is missing its opening FAITH HOOK block with `Prompt:`",
                        severity=SEVERITY_ERROR,
                        sentinel=OPTION_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
            elif req == "Apply It" and not _field_line("Recommended Block").search(body):
                findings.append(
                    GateFinding(
                        code="faith_hook_missing",
                        message="Apply It FAITH HOOK is missing `Recommended Block:`",
                        severity=SEVERITY_ERROR,
                        sentinel=OPTION_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
        return findings

    def _counts(
        self,
        by_section: Mapping[str, Sequence[Mapping[str, Any]]],
        fields: Mapping[str, Any],
        phase: str,
    ) -> list[GateFinding]:
        section, source = self._sourced("module_counts")
        sec_cfg = section["sections"]
        findings: list[GateFinding] = []
        for sec_name in _CANONICAL_SECTIONS:
            raw_expected = sec_cfg[sec_name]
            expected = (
                raw_expected["by_phase"][phase]
                if "by_phase" in raw_expected
                else raw_expected
            )
            counted: dict[str, int] = {}
            for opt in by_section.get(sec_name, ()):
                cat = _label(opt.get(str(fields["category"])))
                counted[cat] = counted.get(cat, 0) + 1
            for cat, wanted in expected.items():
                found = counted.get(_label(cat), 0)
                if found != int(wanted):
                    findings.append(
                        GateFinding(
                            code="option_count",
                            message=(
                                f"{sec_name} has {found} {cat} option(s); "
                                f"Phase {phase} requires {wanted}"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=OPTION_BANK_BLOCK,
                            hint=_cite(source),
                        )
                    )

        total = sum(len(opts) for opts in by_section.values())
        wanted_total = int(section["totals_by_phase"][phase])
        if total != wanted_total:
            findings.append(
                GateFinding(
                    code="bank_total",
                    message=(
                        f"Phase {phase} requires {wanted_total} total Step 3.1 options; "
                        f"this bank has {total}"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=OPTION_BANK_BLOCK,
                    hint=_cite(source),
                )
            )
        return findings

    def _order(
        self,
        by_section: Mapping[str, Sequence[Mapping[str, Any]]],
        fields: Mapping[str, Any],
    ) -> list[GateFinding]:
        section, source = self._sourced("category_order")
        by_sec_order = section["by_section"]
        findings: list[GateFinding] = []
        for sec_name in _CANONICAL_SECTIONS:
            allowed_order = [_label(c) for c in by_sec_order[sec_name]]
            rank = {c: idx for idx, c in enumerate(allowed_order)}
            highest = -1
            highest_name = ""
            for opt in by_section.get(sec_name, ()):
                cat = _label(opt.get(str(fields["category"])))
                place = rank.get(cat)
                if place is None:
                    findings.append(
                        GateFinding(
                            code="category_order",
                            message=(
                                f"{sec_name} contains {cat}, which is not allowed in {sec_name} "
                                f"(expected {allowed_order})"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=OPTION_BANK_BLOCK,
                            hint=_cite(source),
                        )
                    )
                    break
                if place < highest:
                    findings.append(
                        GateFinding(
                            code="category_order",
                            message=(
                                f"{sec_name} lists {cat} after {highest_name}; "
                                f"fixed order is {' -> '.join(allowed_order)}"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=OPTION_BANK_BLOCK,
                            hint=_cite(source),
                        )
                    )
                    break
                highest, highest_name = place, cat
        return findings

    def _letters(
        self,
        by_section: Mapping[str, Sequence[Mapping[str, Any]]],
        fields: Mapping[str, Any],
        phase: str,
    ) -> list[GateFinding]:
        section, source = self._sourced("module_counts")
        lettered = {_label(n) for n in section["lettered"]}
        unlettered = {_label(n) for n in section["unlettered"]}
        letters = [str(x) for x in section["letters"]]
        findings: list[GateFinding] = []
        for sec_name in _CANONICAL_SECTIONS:
            grouped: dict[str, list[Mapping[str, Any]]] = {}
            for opt in by_section.get(sec_name, ()):
                grouped.setdefault(_label(opt.get(str(fields["category"]))), []).append(opt)
            for cat, group in sorted(grouped.items()):
                given = [str(o.get(str(fields["letter"])) or "").strip() for o in group]
                if cat in lettered:
                    if sec_name == "Review It" and phase == "1" and len(group) == 6:
                        wanted = letters * 3
                    else:
                        wanted = letters[: len(group)]
                    if given != wanted:
                        findings.append(
                            GateFinding(
                                code="option_letters",
                                message=(
                                    f"{sec_name} {cat} has option letters {given}; "
                                    f"expected {wanted}"
                                ),
                                severity=SEVERITY_ERROR,
                                sentinel=OPTION_BANK_BLOCK,
                                hint=_cite(source),
                            )
                        )
                elif cat in unlettered and any(given):
                    findings.append(
                        GateFinding(
                            code="option_letters",
                            message=f"{sec_name} {cat} is unlettered but carries {given}",
                            severity=SEVERITY_ERROR,
                            sentinel=OPTION_BANK_BLOCK,
                            hint=_cite(source),
                        )
                    )
        return findings

    def _bodies(
        self,
        decoded: Mapping[str, Any],
        by_section: Mapping[str, Sequence[Mapping[str, Any]]],
        fields: Mapping[str, Any],
        phase: str,
    ) -> list[GateFinding]:
        findings: list[GateFinding] = []
        explore_sec, explore_source = self._sourced("explore_fields")
        explore_toggle = str(decoded.get("explore_toggle") or "").strip()
        if by_section.get("Apply It") and (
            not explore_toggle or "explore" not in explore_toggle.casefold()
        ):
            findings.append(
                GateFinding(
                    code="explore_toggle_missing",
                    message="Apply It is missing its single nested `Explore` toggle container",
                    severity=SEVERITY_ERROR,
                    sentinel=OPTION_BANK_BLOCK,
                    hint=_cite(explore_source),
                )
            )

        for sec_name in _CANONICAL_SECTIONS:
            opts = by_section.get(sec_name, ())
            activity_labels: list[tuple[str, str]] = []
            for opt in opts:
                where = f"{sec_name} option {opt.get('id', '?')!r}"
                body = str(opt.get(str(fields["body"])) or "")
                cat = _label(opt.get(str(fields["category"])))
                findings.extend(self._block_heading(where, body))
                findings.extend(self._no_recommendation(where, opt))
                findings.extend(self._forbidden_fields(where, body))
                findings.extend(self._no_block_quotes(where, body))
                findings.extend(self._homeschool(where, body))
                if cat == "EXPLORE":
                    findings.extend(self._explore(where, body, explore_sec, explore_source))
                elif cat == "LOOK FOR":
                    findings.extend(self._look_for(where, body))
                elif cat == "ACTIVITY":
                    found, more = self._activity(where, body, phase)
                    findings.extend(more)
                    activity_labels.append((where, found))

            _, act_source = self._sourced("activity_labels")
            if sec_name == "Review It" and phase == "1":
                pairs = [activity_labels[i : i + 2] for i in range(0, len(activity_labels), 2)]
            else:
                pairs = [activity_labels]
            for pair in pairs:
                seen: dict[str, str] = {}
                for where, found in pair:
                    if not found:
                        continue
                    if found in seen:
                        findings.append(
                            GateFinding(
                                code="activity_label_repeated",
                                message=(
                                    f"{where} and {seen[found]} both use {found}; "
                                    "an A/B Activity pair must use different format labels"
                                ),
                                severity=SEVERITY_ERROR,
                                sentinel=OPTION_BANK_BLOCK,
                                hint=_cite(act_source),
                            )
                        )
                    seen[found] = where
        return findings

    def _block_heading(self, where: str, body: str) -> list[GateFinding]:
        section, source = self._sourced("block_headings")
        raw_first = _first_line(body)
        inner = _strip_bold(raw_first)
        min_len = int(section["min_length"])
        max_len = int(section["max_length"])
        pattern = re.compile(str(section["valid_pattern"]))
        if not (min_len <= len(inner) <= max_len) or not pattern.match(inner):
            return [
                GateFinding(
                    code="invalid_block_heading",
                    message=(
                        f"{where} opens with {raw_first!r}, which violates `host-lms` "
                        "IsBlockTypeHeading (ALL-CAPS 2-40 chars, optional `(...)` qualifier "
                        "only, no em-dashes, hyphens, or colons)"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=OPTION_BANK_BLOCK,
                    hint=_cite(source),
                )
            ]
        return []

    def _no_recommendation(self, where: str, option: Mapping[str, Any]) -> list[GateFinding]:
        section, source = self._sourced("recommendation_markers")
        text = f"{json.dumps(option, ensure_ascii=False)}\n{_unescaped(option)}"
        findings: list[GateFinding] = []
        for pattern, meta in compile_patterns(
            section["patterns"], where="apply_it.yaml:recommendation_markers"
        ):
            match = pattern.search(text)
            if match:
                findings.append(
                    GateFinding(
                        code="recommendation_marker",
                        message=(
                            f"{where} carries {meta.get('says', 'a recommendation')}: "
                            f"{_quote(match.group(0))}"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=OPTION_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
        return findings

    def _forbidden_fields(self, where: str, body: str) -> list[GateFinding]:
        section, source = self._sourced("forbidden_fields")
        return [
            GateFinding(
                code="forbidden_field",
                message=f"{where} prints {field!r}, which Stage 3 never outputs",
                severity=SEVERITY_ERROR,
                sentinel=OPTION_BANK_BLOCK,
                hint=_cite(source),
            )
            for field in section["fields"]
            if _field_line(str(field)).search(body)
        ]

    def _no_block_quotes(self, where: str, body: str) -> list[GateFinding]:
        section, source = self._sourced("importable_lines")
        if re.search(str(section["block_quote_pattern"]), body):
            return [
                GateFinding(
                    code="block_quote",
                    message=f"{where} uses a block quote; every line must be a labeled field",
                    severity=SEVERITY_ERROR,
                    sentinel=OPTION_BANK_BLOCK,
                    hint=_cite(source),
                )
            ]
        return []

    def _homeschool(self, where: str, body: str) -> list[GateFinding]:
        section, source = self._sourced("homeschool_contexts")
        findings: list[GateFinding] = []
        for pattern, meta in compile_patterns(
            section["forbidden"], where="apply_it.yaml:homeschool_contexts"
        ):
            match = pattern.search(body)
            if match:
                findings.append(
                    GateFinding(
                        code="school_building_context",
                        message=(
                            f"{where} uses non-homeschool context "
                            f"({meta.get('says', match.group(0))})"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=OPTION_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
        return findings

    def _explore(
        self,
        where: str,
        body: str,
        section: Mapping[str, Any],
        source: SourceRef,
    ) -> list[GateFinding]:
        findings: list[GateFinding] = []
        heading = _strip_bold(_first_line(body))
        base_type = re.sub(r"\s*\([^)]*\)\s*$", "", heading).strip()
        allowed_types = [str(t) for t in section["allowed_block_types"]]
        if base_type not in allowed_types:
            findings.append(
                GateFinding(
                    code="explore_invalid_block_type",
                    message=(
                        f"{where} starts with {heading!r}; Explore items must start with "
                        f"one of {allowed_types}"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=OPTION_BANK_BLOCK,
                    hint=_cite(source),
                )
            )

        required_order = [str(f) for f in section["order"]]
        if base_type == "EXPLORE":
            required_order.extend(str(f) for f in section["two_link_extra_order"])

        places: list[tuple[int, str]] = []
        for field_name in required_order:
            match = _field_line(field_name).search(body)
            if match is None:
                findings.append(
                    GateFinding(
                        code="explore_field_missing",
                        message=f"{where} ({base_type}) is missing required field {field_name!r}",
                        severity=SEVERITY_ERROR,
                        sentinel=OPTION_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
            else:
                places.append((match.start(), field_name))

        if len(places) == len(required_order) and places != sorted(places):
            findings.append(
                GateFinding(
                    code="explore_field_order",
                    message=(
                        f"{where} orders Explore fields {[n for _, n in sorted(places)]}; "
                        f"expected {required_order}"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=OPTION_BANK_BLOCK,
                    hint=_cite(source),
                )
            )

        for rule in section.get("forbidden_fields") or ():
            fname = str(rule["field"])
            if _field_line(fname).search(body):
                findings.append(
                    GateFinding(
                        code="explore_forbidden_field",
                        message=f"{where} prints {rule.get('says', repr(fname))}",
                        severity=SEVERITY_ERROR,
                        sentinel=OPTION_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )

        for pattern, meta in compile_patterns(
            section["forbidden_patterns"], where="apply_it.yaml:explore_fields"
        ):
            match = pattern.search(body)
            if match:
                findings.append(
                    GateFinding(
                        code="explore_banned_domain",
                        message=f"{where} references {meta.get('says', match.group(0))}",
                        severity=SEVERITY_ERROR,
                        sentinel=OPTION_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
        return findings

    def _look_for(self, where: str, body: str) -> list[GateFinding]:
        section, source = self._sourced("look_for_fields")
        findings: list[GateFinding] = []
        places: list[tuple[int, str]] = []
        for fname in section["order"]:
            match = _field_line(str(fname)).search(body)
            if match is None:
                findings.append(
                    GateFinding(
                        code="look_for_field_missing",
                        message=f"{where} is missing {fname!r}",
                        severity=SEVERITY_ERROR,
                        sentinel=OPTION_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
            else:
                places.append((match.start(), str(fname)))
                val = _flat(match.group("val"))
                if fname == "Prompt" and val != str(section["prompt_value"]):
                    findings.append(
                        GateFinding(
                            code="look_for_prompt_invalid",
                            message=(
                                f"{where} has Prompt {val!r}; expected blank placeholder "
                                f"{section['prompt_value']!r}"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=OPTION_BANK_BLOCK,
                            hint=_cite(source),
                        )
                    )
                elif fname in ("Images", "Image Key") and val:
                    findings.append(
                        GateFinding(
                            code="look_for_non_empty_image",
                            message=f"{where} must leave `{fname}:` empty in Stage 3.1",
                            severity=SEVERITY_ERROR,
                            sentinel=OPTION_BANK_BLOCK,
                            hint=_cite(source),
                        )
                    )

        if len(places) == len(section["order"]) and places != sorted(places):
            findings.append(
                GateFinding(
                    code="look_for_field_order",
                    message=(
                        f"{where} orders Look For fields {[n for _, n in sorted(places)]}; "
                        f"expected {section['order']}"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=OPTION_BANK_BLOCK,
                    hint=_cite(source),
                )
            )

        for forbidden in section["forbidden_fields"]:
            if _field_line(str(forbidden)).search(body):
                findings.append(
                    GateFinding(
                        code="look_for_forbidden_field",
                        message=f"{where} carries forbidden Look For field {forbidden!r}",
                        severity=SEVERITY_ERROR,
                        sentinel=OPTION_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
        return findings

    def _activity(self, where: str, body: str, phase: str) -> tuple[str, list[GateFinding]]:
        section, source = self._sourced("activity_labels")
        canonical = [str(lbl) for lbl in section["canonical"]]
        allowed = [str(lbl) for lbl in (section.get("by_phase") or {}).get(phase, canonical)]
        title = _first_line(body)
        found = [m.group(0) for m in re.finditer(str(section["label_pattern"]), title)]
        if not found:
            return "", [
                GateFinding(
                    code="activity_label_missing",
                    message=f"{where} is an Activity option with no format label on its heading",
                    severity=SEVERITY_ERROR,
                    sentinel=OPTION_BANK_BLOCK,
                    hint=_cite(source),
                )
            ]
        label = found[0]
        findings: list[GateFinding] = []
        if label not in canonical:
            findings.append(
                GateFinding(
                    code="activity_label_invented",
                    message=f"{where} uses non-canonical format label {label}",
                    severity=SEVERITY_ERROR,
                    sentinel=OPTION_BANK_BLOCK,
                    hint=_cite(source),
                )
            )
        elif label not in allowed:
            findings.append(
                GateFinding(
                    code="activity_label_phase",
                    message=f"{where} uses {label}; Phase {phase} allows only {allowed}",
                    severity=SEVERITY_ERROR,
                    sentinel=OPTION_BANK_BLOCK,
                    hint=_cite(source),
                )
            )
        return label, findings

    def _review_it(
        self,
        ctx: GateContext,
        decoded: Mapping[str, Any],
        by_section: Mapping[str, Sequence[Mapping[str, Any]]],
        fields: Mapping[str, Any],
        phase: str,
    ) -> list[GateFinding]:
        section, source = self._sourced("review_it_rules")
        findings: list[GateFinding] = []
        whole_text = _unescaped(decoded)
        for pattern, meta in compile_patterns(
            section["forbidden_patterns"], where="apply_it.yaml:review_it_rules"
        ):
            if pattern.search(whole_text):
                findings.append(
                    GateFinding(
                        code="forbidden_quiz_preparation",
                        message=f"Review It carries {meta.get('says', 'Quiz Preparation')}",
                        severity=SEVERITY_ERROR,
                        sentinel=OPTION_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )

        rev_meta = decoded.get("review_it")
        if not isinstance(rev_meta, Mapping):
            return [
                *findings,
                GateFinding(
                    code="vocabulary_block_missing",
                    message="apply_it_option_bank is missing `review_it` (LEARNING OBJECTIVES + VOCABULARY)",
                    severity=SEVERITY_ERROR,
                    sentinel=OPTION_BANK_BLOCK,
                    hint=_cite(source),
                ),
            ]

        vocab = str(rev_meta.get("vocabulary") or "").strip()
        if not vocab or "VOCABULARY" not in vocab or "Vocabulary List" not in vocab:
            findings.append(
                GateFinding(
                    code="vocabulary_block_missing",
                    message="Review It is missing its `VOCABULARY` block with `Vocabulary List`",
                    severity=SEVERITY_ERROR,
                    sentinel=OPTION_BANK_BLOCK,
                    hint=_cite(source),
                )
            )

        rev_objs = _extract_numbered_objectives(str(rev_meta.get("learning_objectives") or ""))
        script_block = _accumulated(ctx).get(SCRIPT_BLOCK)
        intro_objs = (
            _extract_numbered_objectives(script_block.payload) if script_block is not None else []
        )
        if len(rev_objs) != 3 or (len(intro_objs) == 3 and rev_objs != intro_objs):
            findings.append(
                GateFinding(
                    code="learning_objectives_mismatch",
                    message=(
                        "Review It `LEARNING OBJECTIVES` does not repeat the three numbered "
                        "Introduction objectives word for word"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=OPTION_BANK_BLOCK,
                    hint=_cite(source),
                )
            )

        if phase == "1":
            rev_acts = [
                opt
                for opt in by_section.get("Review It", ())
                if _label(opt.get(str(fields["category"]))) == "ACTIVITY"
            ]
            tmpl = str(section["phase_1_objective_title_pattern"])
            for idx, opt in enumerate(rev_acts):
                obj_num = (idx // 2) + 1
                if obj_num > 3:
                    break
                body = str(opt.get(str(fields["body"])) or "")
                if not re.search(tmpl.format(obj=obj_num), body):
                    findings.append(
                        GateFinding(
                            code="review_it_objective_title",
                            message=(
                                f"Phase 1 Review It option {opt.get('id', '?')!r} must carry "
                                f"`Block Title: {obj_num}. <Keyword>`"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=OPTION_BANK_BLOCK,
                            hint=_cite(source),
                        )
                    )
        return findings

    def _project_shell(self, decoded: Mapping[str, Any]) -> list[GateFinding]:
        section, source = self._sourced("project_shell")
        shell = str(decoded.get("project_shell") or "").strip()
        findings: list[GateFinding] = []
        if not shell:
            return [
                GateFinding(
                    code="project_shell_field",
                    message="apply_it_option_bank is missing `project_shell`",
                    severity=SEVERITY_ERROR,
                    sentinel=OPTION_BANK_BLOCK,
                    hint=_cite(source),
                )
            ]
        for forbidden in section["forbidden_fields"]:
            if _field_line(str(forbidden)).search(shell):
                findings.append(
                    GateFinding(
                        code="project_shell_forbidden_field",
                        message=f"Project shell carries retired field {forbidden!r}; use `Workbook:`",
                        severity=SEVERITY_ERROR,
                        sentinel=OPTION_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
        places: list[tuple[int, str]] = []
        for fname in section["order"]:
            match = _field_line(str(fname)).search(shell)
            if match is None:
                findings.append(
                    GateFinding(
                        code="project_shell_field",
                        message=f"Project shell is missing required field {fname!r}",
                        severity=SEVERITY_ERROR,
                        sentinel=OPTION_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
            else:
                places.append((match.start(), str(fname)))
        if len(places) == len(section["order"]) and places != sorted(places):
            findings.append(
                GateFinding(
                    code="project_shell_field_order",
                    message=(
                        f"Project shell orders fields {[n for _, n in sorted(places)]}; "
                        f"expected {section['order']}"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=OPTION_BANK_BLOCK,
                    hint=_cite(source),
                )
            )
        return findings

    def _whole_bank(self, block: SentinelBlock) -> list[GateFinding]:
        section, source = self._sourced("prep_ownership")
        text = f"{block.payload}\n{_unescaped(_decoded(block))}"
        findings: list[GateFinding] = []
        for pattern, meta in compile_patterns(
            section["forbidden_headings"], where="apply_it.yaml:prep_ownership"
        ):
            if pattern.search(text):
                findings.append(
                    GateFinding(
                        code="prep_not_agent_3",
                        message=(
                            f"apply_it_option_bank carries {meta.get('says', 'a prep list')}; "
                            "Stage 3.1 writes no prep list"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=OPTION_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
        return findings

    def _vocabulary(
        self,
        ctx: GateContext,
        by_section: Mapping[str, Sequence[Mapping[str, Any]]],
        fields: Mapping[str, Any],
    ) -> list[GateFinding]:
        section, source = self._sourced("vocabulary_sequencing")
        script_block = _accumulated(ctx).get(SCRIPT_BLOCK)
        if script_block is None:
            return []
        script = script_block.payload
        marks = [m.start() for m in _BREAK.finditer(script)]
        findings: list[GateFinding] = []
        for sec_idx, sec_name in enumerate(_CANONICAL_SECTIONS, start=1):
            opts = by_section.get(sec_name, ())
            if not opts:
                continue
            if sec_name == "Review It":
                taught = script.lower()
            else:
                cut = self._break_position(script, marks, sec_idx, opts, fields)
                if cut is None:
                    continue
                taught = script[:cut].lower()
            for opt in opts:
                terms = opt.get(str(fields["vocabulary"])) or ()
                if isinstance(terms, (str, bytes)) or not isinstance(terms, Iterable):
                    continue
                for term in terms:
                    if str(term).strip().lower() in taught:
                        continue
                    findings.append(
                        GateFinding(
                            code="vocabulary_not_yet_taught",
                            message=(
                                f"{sec_name} option {opt.get('id', '?')!r} uses term "
                                f"{str(term)!r} before it is taught in Learn It "
                                f"(route to {section['route_to']}, defect {section['defect']!r})"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=OPTION_BANK_BLOCK,
                            hint=_cite(source),
                        )
                    )
        return findings

    @staticmethod
    def _break_position(
        script: str,
        marks: Sequence[int],
        sec_idx: int,
        options: Sequence[Mapping[str, Any]],
        fields: Mapping[str, Any],
    ) -> int | None:
        for opt in options:
            ident = str(opt.get(str(fields["break_id"])) or "").strip()
            if ident:
                pos = script.lower().find(ident.lower())
                if pos >= 0:
                    return pos
        if 1 <= sec_idx <= len(marks):
            return marks[sec_idx - 1]
        return None


# =========================================================================
# Stage 3.2: ApplyItCleanupGate
# =========================================================================
_ACTIVITY_BLOCK_HEADING = re.compile(r"(?m)^[ \t]*\*\*ACTIVITY(?:\s*\([^)]*\))?\*\*[ \t]*$")
_NEXT_STOP_LINE = re.compile(
    r"(?m)^(?:[ \t]*#{1,6}\s+\S|[ \t]*[-*]\s+\**(?:Check It|Apply It|Review It|Explore)\**\b|[ \t]*\*\*[A-Z][A-Z0-9 &/]{1,39}(?:\s*\([^)]*\))?\*\*[ \t]*$)"
)


class ApplyItCleanupGate(_ApplyItGate):
    """Stage 3.2 (`research_modules_final` + `materials_module`) deterministic gate."""

    gate_id = CLEANUP_GATE_ID

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        research = ctx.blocks.get(RESEARCH_MODULES_BLOCK)
        materials = ctx.blocks.get(MATERIALS_BLOCK)
        if research is None and materials is None:
            return GateVerdict.from_findings(
                self.gate_id,
                (),
                attempt=ctx.attempt,
                metadata={"stage": ctx.step_id, "checked": False, "reason": "no cleanup blocks here"},
            )

        phase = _norm_phase(resolve_phase(ctx))
        findings: list[GateFinding] = []
        for name, block in (
            (RESEARCH_MODULES_BLOCK, research),
            (MATERIALS_BLOCK, materials),
        ):
            if block is not None:
                findings.extend(self._stripped(name, block.payload))
                findings.extend(self._colon_prose_lines(name, block.payload))

        if research is not None:
            findings.extend(self._activity_pairs(research.payload))
            findings.extend(self._review_it_cleanup(ctx, research.payload, phase))
        if materials is not None:
            findings.extend(self._materials_toggle(ctx, materials.payload))

        return GateVerdict.from_findings(
            self.gate_id,
            findings,
            attempt=ctx.attempt,
            metadata={
                "stage": ctx.step_id,
                "checked": True,
                "phase": phase,
                "research_modules_final": research is not None,
                "materials_module": materials is not None,
            },
        )

    def _stripped(self, name: str, text: str) -> list[GateFinding]:
        section, source = self._sourced("cleanup")
        labels, label_source = self._sourced("activity_labels")
        findings: list[GateFinding] = []
        for pattern, meta in compile_patterns(
            section["option_identifier_patterns"], where="apply_it.yaml:cleanup"
        ):
            match = pattern.search(text)
            if match:
                findings.append(
                    GateFinding(
                        code="option_identifier_left",
                        message=(
                            f"{name} still carries {meta.get('says', 'an option identifier')}: "
                            f"{_quote(match.group(0))}"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=name,
                        hint=_cite(source),
                    )
                )
        for lbl in labels["canonical"]:
            if str(lbl) in text:
                findings.append(
                    GateFinding(
                        code="activity_label_left",
                        message=f"{name} still carries Activity format label {lbl}",
                        severity=SEVERITY_ERROR,
                        sentinel=name,
                        hint=_cite(label_source),
                    )
                )
        for wfield in section["working_fields"]:
            if _field_line(str(wfield)).search(text):
                findings.append(
                    GateFinding(
                        code="working_field_left",
                        message=f"{name} prints working-only field {wfield!r}",
                        severity=SEVERITY_ERROR,
                        sentinel=name,
                        hint=_cite(source),
                    )
                )
        if re.search(r"(?i)\bQuiz\s+Preparation\b", text):
            findings.append(
                GateFinding(
                    code="forbidden_quiz_preparation",
                    message=f"{name} carries retired `Quiz Preparation` content",
                    severity=SEVERITY_ERROR,
                    sentinel=name,
                    hint=_cite(source),
                )
            )
        return findings

    def _known_lms_labels(self) -> frozenset[str]:
        known: set[str] = set()
        labels_fields = self.config.section("labels", "fields")
        for lbl in labels_fields.get("known_labels") or ():
            known.add(re.sub(r"\s+", " ", str(lbl)).strip().casefold())
        catalog = self.config["catalog"]
        for d in catalog.get("directives") or ():
            known.add(re.sub(r"\s+", " ", str(d)).strip().casefold())
        disambig = (catalog.get("collisions") or {}).get("disambiguation") or {}
        if disambig.get("field_label"):
            known.add(re.sub(r"\s+", " ", str(disambig["field_label"])).strip().casefold())
        for cat_sec in ("modules", "sources"):
            for entry in (catalog.get(cat_sec) or {}).get("entries") or ():
                for f in entry.get("fields") or ():
                    known.add(re.sub(r"\s+", " ", str(f)).strip().casefold())
        return frozenset(known)

    def _colon_prose_lines(self, name: str, text: str) -> list[GateFinding]:
        section, source = self._sourced("colon_prose_trap")
        trap_re = re.compile(str(section["pattern"]))
        known_labels = self._known_lms_labels()
        findings: list[GateFinding] = []
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            m = trap_re.match(line)
            if m is None:
                continue
            label = re.sub(r"\s+", " ", m.group("label")).strip().casefold()
            if label not in known_labels:
                findings.append(
                    GateFinding(
                        code="colon_prefixed_prose_line",
                        message=(
                            f"{name} line {lineno} starts like an untyped label "
                            f"({_quote(stripped)}); `host-lms` splits field prose on colons"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=name,
                        hint=_cite(source),
                    )
                )
        return findings

    def _activity_pairs(self, text: str) -> list[GateFinding]:
        section, source = self._sourced("activity_pairs")
        online_rules = compile_patterns(
            section["online_patterns"], where="apply_it.yaml:activity_pairs"
        )
        findings: list[GateFinding] = []

        starts = [m.start() for m in _ACTIVITY_BLOCK_HEADING.finditer(text)]
        blocks: list[str] = []
        for start in starts:
            first_nl = text.find("\n", start)
            body_start = first_nl + 1 if first_nl >= 0 else len(text)
            next_stop = _NEXT_STOP_LINE.search(text, body_start)
            end = next_stop.start() if next_stop else len(text)
            blocks.append(text[start:end])

        # Audience: may only appear inside ACTIVITY blocks
        stripped_without_acts = text
        for blk in blocks:
            stripped_without_acts = stripped_without_acts.replace(blk, "", 1)
        if _field_line("Audience").search(stripped_without_acts):
            findings.append(
                GateFinding(
                    code="audience_outside_activity",
                    message="`Audience:` appears outside an ACTIVITY block in research_modules_final",
                    severity=SEVERITY_ERROR,
                    sentinel=RESEARCH_MODULES_BLOCK,
                    hint=_cite(source),
                )
            )

        if len(blocks) % 2 != 0:
            findings.append(
                GateFinding(
                    code="activity_pair_mismatch",
                    message=(
                        f"research_modules_final has {len(blocks)} ACTIVITY block(s); "
                        "every selected Activity must be a back-to-back Teacher + Student pair"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=RESEARCH_MODULES_BLOCK,
                    hint=_cite(source),
                )
            )

        for idx in range(0, len(blocks) - 1, 2):
            t_blk, s_blk = blocks[idx], blocks[idx + 1]
            t_aud = _field_line("Audience").search(t_blk)
            s_aud = _field_line("Audience").search(s_blk)
            t_role = _flat(t_aud.group("val")) if t_aud else ""
            s_role = _flat(s_aud.group("val")) if s_aud else ""
            t_title_m = _field_line("Title").search(t_blk)
            s_title_m = _field_line("Title").search(s_blk)
            t_title = _flat(t_title_m.group("val")) if t_title_m else ""
            s_title = _flat(s_title_m.group("val")) if s_title_m else ""

            if t_role.casefold() != "teacher" or s_role.casefold() != "student":
                findings.append(
                    GateFinding(
                        code="activity_pair_mismatch",
                        message=(
                            f"ACTIVITY pair #{idx // 2 + 1} has Audience ({t_role!r}, {s_role!r}); "
                            "expected `Audience: Teacher` followed by `Audience: Student`"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=RESEARCH_MODULES_BLOCK,
                        hint=_cite(source),
                    )
                )
            elif t_title != s_title or not t_title:
                findings.append(
                    GateFinding(
                        code="activity_pair_mismatch",
                        message=(
                            f"ACTIVITY pair #{idx // 2 + 1} has mismatched titles "
                            f"({t_title!r} vs {s_title!r})"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=RESEARCH_MODULES_BLOCK,
                        hint=_cite(source),
                    )
                )

            findings.extend(
                self._check_activity_fields(
                    f"Teacher ACTIVITY {t_title or idx + 1!r}",
                    t_blk,
                    expected_order=[str(f) for f in section["teacher_order"]],
                    required={"Title", "Instructions", "Online Accommodations"},
                    forbidden=(),
                    online_rules=online_rules,
                    source=source,
                )
            )
            findings.extend(
                self._check_activity_fields(
                    f"Student ACTIVITY {s_title or idx + 2!r}",
                    s_blk,
                    expected_order=[str(f) for f in section["student_order"]],
                    required={"Title", "Instructions"},
                    forbidden=[str(f) for f in section["student_forbidden_fields"]],
                    online_rules=online_rules,
                    source=source,
                )
            )
        return findings

    def _check_activity_fields(
        self,
        where: str,
        block_text: str,
        *,
        expected_order: Sequence[str],
        required: set[str],
        forbidden: Sequence[str],
        online_rules: Sequence[tuple[re.Pattern[str], dict[str, Any]]],
        source: SourceRef,
    ) -> list[GateFinding]:
        findings: list[GateFinding] = []
        for fname in forbidden:
            if _field_line(fname).search(block_text):
                findings.append(
                    GateFinding(
                        code="student_forbidden_field",
                        message=f"{where} carries teacher-only field {fname!r}",
                        severity=SEVERITY_ERROR,
                        sentinel=RESEARCH_MODULES_BLOCK,
                        hint=_cite(source),
                    )
                )

        places: list[tuple[int, str]] = []
        for fname in expected_order:
            m = _field_line(fname).search(block_text)
            if m is None:
                if fname in required:
                    findings.append(
                        GateFinding(
                            code="activity_field_order",
                            message=f"{where} is missing required field {fname!r}",
                            severity=SEVERITY_ERROR,
                            sentinel=RESEARCH_MODULES_BLOCK,
                            hint=_cite(source),
                        )
                    )
            else:
                places.append((m.start(), fname))

        if places != sorted(places):
            findings.append(
                GateFinding(
                    code="activity_field_order",
                    message=(
                        f"{where} orders fields {[n for _, n in sorted(places)]}; "
                        f"expected {list(expected_order)}"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=RESEARCH_MODULES_BLOCK,
                    hint=_cite(source),
                )
            )

        # Scan Instructions and Teacher Notes values for forbidden online/Zoom text
        for target_field in ("Instructions", "Teacher Notes"):
            field_body = self._extract_field_span(block_text, target_field)
            if not field_body:
                continue
            for pattern, meta in online_rules:
                hit = pattern.search(field_body)
                if hit:
                    findings.append(
                        GateFinding(
                            code="online_text_in_wrong_field",
                            message=(
                                f"{where} puts {meta.get('says', 'online text')} inside "
                                f"`{target_field}:` ({_quote(hit.group(0))}); online notes belong "
                                "only in `Online Accommodations:`"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=RESEARCH_MODULES_BLOCK,
                            hint=_cite(source),
                        )
                    )
        return findings

    @staticmethod
    def _extract_field_span(block_text: str, field_name: str) -> str:
        m = _field_line(field_name).search(block_text)
        if m is None:
            return ""
        rest = block_text[m.end() :]
        next_field = re.search(r"(?m)^[ \t]*\**[A-Z][A-Za-z0-9 &/-]{1,34}\**[ \t]*:(?!//)", rest)
        tail = rest[: next_field.start()] if next_field else rest
        return f"{m.group('val')}\n{tail}".strip()

    def _review_it_cleanup(
        self, ctx: GateContext, text: str, phase: str
    ) -> list[GateFinding]:
        _, source = self._sourced("review_it_rules")
        findings: list[GateFinding] = []
        if "VOCABULARY" not in text:
            findings.append(
                GateFinding(
                    code="vocabulary_block_missing",
                    message="research_modules_final Review It is missing `VOCABULARY`",
                    severity=SEVERITY_ERROR,
                    sentinel=RESEARCH_MODULES_BLOCK,
                    hint=_cite(source),
                )
            )
        rev_objs = _extract_numbered_objectives(text)
        script_block = _accumulated(ctx).get(SCRIPT_BLOCK)
        intro_objs = (
            _extract_numbered_objectives(script_block.payload) if script_block is not None else []
        )
        if len(rev_objs) != 3 or (len(intro_objs) == 3 and rev_objs != intro_objs):
            findings.append(
                GateFinding(
                    code="learning_objectives_mismatch",
                    message=(
                        "research_modules_final Review It `LEARNING OBJECTIVES` does not match "
                        "Introduction objectives 1-3 word for word"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=RESEARCH_MODULES_BLOCK,
                    hint=_cite(source),
                )
            )
        return findings

    def _materials_toggle(self, ctx: GateContext, text: str) -> list[GateFinding]:
        section, source = self._sourced("materials_toggle")
        findings: list[GateFinding] = []
        for req in section["required_fields"]:
            if not _field_line(str(req)).search(text):
                findings.append(
                    GateFinding(
                        code="materials_field_missing",
                        message=f"materials_module is missing required `{req}:` field",
                        severity=SEVERITY_ERROR,
                        sentinel=MATERIALS_BLOCK,
                        hint=_cite(source),
                    )
                )

        supplies_span = self._extract_field_span(text, "Apply It Supplies")
        supply_bullets = [
            ln.strip()[2:].strip()
            for ln in supplies_span.splitlines()
            if re.match(r"^[-*]\s+\S", ln.strip())
        ]
        stationery_rules = compile_patterns(
            section["basic_stationery_patterns"], where="apply_it.yaml:materials_toggle"
        )
        stage2_props = self._extract_stage2_props(_accumulated(ctx).get(PROPS_PAGE_BLOCK))

        for bullet in supply_bullets:
            if "—" not in bullet or not bullet.split("—", 1)[1].strip():
                findings.append(
                    GateFinding(
                        code="materials_supply_attribution",
                        message=(
                            f"Apply It supply `{_quote(bullet)}` must name its activity after "
                            "an em dash (`Supply — <Activity>`)"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=MATERIALS_BLOCK,
                        hint=_cite(source),
                    )
                )
            item_part = bullet.split("—", 1)[0].strip()
            for pattern, meta in stationery_rules:
                if pattern.search(item_part):
                    findings.append(
                        GateFinding(
                            code="materials_basic_stationery",
                            message=(
                                f"Apply It Supplies lists basic stationery "
                                f"({meta.get('says', item_part)}): `{_quote(bullet)}`"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=MATERIALS_BLOCK,
                            hint=_cite(source),
                        )
                    )
                    break
            item_norm = _flat(item_part).casefold()
            if any(prop in item_norm or item_norm in prop for prop in stage2_props):
                findings.append(
                    GateFinding(
                        code="materials_stage2_prop",
                        message=(
                            f"Apply It Supplies includes Stage 2 filming prop `{_quote(item_part)}`; "
                            "filming props stay on `props_page`"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=MATERIALS_BLOCK,
                        hint=_cite(source),
                    )
                )

        printables_span = self._extract_field_span(text, "Printables")
        printable_bullets = [
            ln.strip()
            for ln in printables_span.splitlines()
            if re.match(r"^[-*]\s+\S", ln.strip())
        ]
        max_printables = int(section["max_printables"])
        if len(printable_bullets) > max_printables:
            findings.append(
                GateFinding(
                    code="materials_printables_cap",
                    message=(
                        f"materials_module lists {len(printable_bullets)} printables; "
                        f"maximum is {max_printables} per lesson"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=MATERIALS_BLOCK,
                    hint=_cite(source),
                )
            )
        return findings

    @staticmethod
    def _extract_stage2_props(props_block: SentinelBlock | None) -> set[str]:
        if props_block is None:
            return set()
        props: set[str] = set()
        for line in props_block.payload.splitlines():
            s = line.strip()
            m = re.match(r"^[-*]\s+\**([^—:\n*]{4,50}?)\**(?:\s*[—:]|\s*\(|$)", s)
            if m:
                candidate = _flat(m.group(1)).casefold()
                if len(candidate.split()) >= 2:
                    props.add(candidate)
        return props
