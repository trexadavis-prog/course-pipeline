"""Stage 5 LMS Record gates (`LmsRecordPageGate` & `LmsRecordModuleGate`).

Enforces the Dec 17 Lesson Template (`specs/lesson-template.md`), Stage 5
(`specs/skills/stage-5/skill-5/SKILL.md`), and `host-lms`
lesson parser HeaderState, section, video URL, transcript, Review Quiz,
and Record module rules via `registry/gate_config/lms_record.yaml`.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from ..sentinels import SentinelBlock
from .artifact import count_words
from .blockread import cite
from .blockread import decoded as _decoded
from .blockread import flattened as _flat
from .blockread import options as _options
from .configs import GateConfig, SourceRef, compile_patterns, load_gate_config
from .protocol import SEVERITY_ERROR, GateContext, GateFinding, GateVerdict, resolve_phase

CONFIG = "lms_record"

PAGE_GATE_ID = "lms_record_page"
MODULE_GATE_ID = "lms_record_modules"

PAGE_BLOCK = "lms_lesson_page"

_SECTION_LIKE_H1 = frozenset(
    {
        "introduction",
        "research",
        "reason & relate",
        "reason and relate",
        "record",
        "preparation",
        "project",
        "wrap-up",
        "wrap up",
        "other",
    }
)
_TOP_MODULE_LINE = re.compile(
    r"^(?:[-*]\s+\**(?P<btitle>[A-Za-z][A-Za-z0-9 &/-]{1,58}?)\**|\*\*(?P<stitle>[A-Za-z][A-Za-z0-9 &/-]{1,58}?)\*\*)\s*$"
)
_SQUARE_BRACKET_TOKEN = re.compile(r"\[([^\]\n]{1,120})\](?!\()")
_OBJECTIVE_LINE = re.compile(r"(?m)^\s*([123])\.\s+(.+?)\s*$")
_H3_LINE = re.compile(r"(?m)^\s*###\s+(.+?)\s*$")
_NUMBERED_ITEM = re.compile(r"(?m)^\s*\d+\.\s+\S")


def _key(text: str) -> str:
    return _flat(text).casefold()


def _norm_phase(phase: str) -> str:
    p = str(phase or "").strip()
    return p if p in ("1", "2", "3") else "2"


def _extract_objectives(text: str) -> list[str]:
    found: dict[str, str] = {}
    for m in _OBJECTIVE_LINE.finditer(text):
        num = m.group(1)
        if num not in found:
            found[num] = _flat(m.group(2))
        if len(found) == 3:
            break
    return [found[k] for k in ("1", "2", "3") if k in found]


@dataclass
class _Module:
    name: str
    line: int
    fields: dict[str, str] = field(default_factory=dict)
    field_order: list[str] = field(default_factory=list)
    body: list[str] = field(default_factory=list)

    def get(self, name: str) -> str | None:
        return self.fields.get(_key(name))

    def has(self, name: str) -> bool:
        return _key(name) in self.fields

    @property
    def text(self) -> str:
        return "\n".join(self.body)


@dataclass
class _Section:
    name: str
    line: int
    modules: list[_Module] = field(default_factory=list)
    loose: list[tuple[int, str]] = field(default_factory=list)

    def named(self, name: str) -> list[_Module]:
        return [m for m in self.modules if _key(m.name) == _key(name)]


class _Page:
    """`host-lms` lesson-parser-aligned markdown lesson page reader."""

    def __init__(self, text: str, shape: Mapping[str, Any]):
        self.text = text
        self.heading = re.compile(str(shape["heading_pattern"]), re.MULTILINE)
        self.field = re.compile(str(shape["field_pattern"]))
        self.module_names = {_key(n) for n in shape.get("names") or ()}
        self.lesson_title: str | None = None
        self.header_fields: dict[str, str] = {}
        self.lesson_description: str | None = None
        self.preamble: list[str] = []
        self.sections: list[_Section] = []
        self._parse(text)

    def _parse(self, text: str) -> None:
        section: _Section | None = None
        module: _Module | None = None
        in_desc = False
        desc_lines: list[str] = []

        for number, raw in enumerate(text.splitlines(), start=1):
            found = self.heading.match(raw)
            if found and len(found.group("hashes")) == 1:
                h1_title = _flat(found.group("title"))
                if (
                    section is None
                    and self.lesson_title is None
                    and not self.header_fields
                    and _key(h1_title) not in _SECTION_LIKE_H1
                ):
                    self.lesson_title = h1_title
                    self.preamble.append(raw)
                    continue
                if in_desc:
                    in_desc = False
                section = _Section(name=h1_title, line=number)
                self.sections.append(section)
                module = None
                continue

            if section is None:
                self.preamble.append(raw)
                if found and len(found.group("hashes")) == 3 and _key(found.group("title")) == "lesson description":
                    in_desc = True
                    continue
                if in_desc:
                    if raw.strip():
                        desc_lines.append(raw.strip())
                    continue
                pair = self.field.match(raw)
                if pair is not None:
                    self.header_fields[_key(pair.group("field"))] = _flat(pair.group("value"))
                continue

            top_mod = _TOP_MODULE_LINE.match(raw)
            if top_mod is not None:
                cand = _flat(top_mod.group("btitle") or top_mod.group("stitle") or "")
                if _key(cand) in self.module_names:
                    module = _Module(name=cand, line=number)
                    section.modules.append(module)
                    continue

            if module is not None:
                module.body.append(raw)
                # Top-level module fields sit at <= 2 spaces indent (nested toggles like
                # Review Quiz sit at 4+ spaces and carry their own fields).
                indent = len(raw) - len(raw.lstrip(" "))
                if indent <= 2:
                    pair = self.field.match(raw)
                    if pair is not None:
                        k = _key(pair.group("field"))
                        if k not in module.fields:
                            module.field_order.append(k)
                        module.fields[k] = _flat(pair.group("value"))
                continue

            if raw.strip():
                section.loose.append((number, raw.strip()))

        if desc_lines:
            self.lesson_description = " ".join(desc_lines)

    @property
    def header_text(self) -> str:
        return "\n".join(self.preamble)

    def section(self, name: str) -> _Section | None:
        for candidate in self.sections:
            if _key(candidate.name) == _key(name):
                return candidate
        return None

    def modules(self) -> Iterator[tuple[_Section, _Module]]:
        for sec in self.sections:
            for mod in sec.modules:
                yield sec, mod


class _LmsGate:
    gate_id = ""

    def __init__(self, *, config: GateConfig | None = None):
        self.config = config or load_gate_config()

    def _sourced(self, key: str) -> tuple[dict[str, Any], SourceRef]:
        return self.config.sourced(CONFIG, key)

    def _shape(self) -> dict[str, Any]:
        return self.config.section(CONFIG, "module_shape")

    def _page(self, ctx: GateContext) -> _Page | None:
        block = ctx.blocks.get(PAGE_BLOCK)
        if block is None or not block.payload.strip():
            return None
        return _Page(block.payload, self._shape())

    def _skipped(self, ctx: GateContext) -> GateVerdict:
        return GateVerdict.from_findings(
            self.gate_id,
            (),
            attempt=ctx.attempt,
            metadata={"stage": ctx.step_id, "checked": False, "reason": "no lesson page here"},
        )

    @staticmethod
    def _cite(source: SourceRef, quote: str | None = None) -> str:
        return cite(source, quote, flatten=True)

    @staticmethod
    def _prior(ctx: GateContext) -> dict[str, SentinelBlock]:
        available: dict[str, SentinelBlock] = {}
        for blocks in (ctx.prior_stages or {}).values():
            if isinstance(blocks, Mapping):
                available.update(blocks)
        return available


# =========================================================================
# Page shape & Header Zone (`host-lms` HeaderState)
# =========================================================================
class LmsRecordPageGate(_LmsGate):
    """Header zone, exact 4 `#` sections, module counts/order, bans, and video URLs."""

    gate_id = PAGE_GATE_ID

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        page = self._page(ctx)
        if page is None:
            return self._skipped(ctx)

        phase = _norm_phase(resolve_phase(ctx))
        lesson_number = getattr(getattr(ctx.job, "lesson", None), "lesson_number", None)
        findings: list[GateFinding] = []
        findings.extend(self._header_zone(page))
        findings.extend(self._sections(page))
        findings.extend(self._items_are_modules(page))
        findings.extend(self._matrix(page, phase, lesson_number))
        findings.extend(self._order(page))
        findings.extend(self._bans(page))
        findings.extend(self._video_links(ctx, page))

        return GateVerdict.from_findings(
            self.gate_id,
            findings,
            attempt=ctx.attempt,
            metadata={
                "stage": ctx.step_id,
                "checked": True,
                "phase": phase,
                "lesson_number": lesson_number,
                "sections": [s.name for s in page.sections],
                "modules": {s.name: [m.name for m in s.modules] for s in page.sections},
            },
        )

    def _header_zone(self, page: _Page) -> list[GateFinding]:
        section, source = self._sourced("header_zone")
        findings: list[GateFinding] = []
        header_text = page.header_text

        if not page.lesson_title:
            findings.append(
                GateFinding(
                    code="lms_header_title_missing",
                    message="Header Zone is missing its opening `# <Lesson Title>` Heading 1",
                    severity=SEVERITY_ERROR,
                    sentinel=PAGE_BLOCK,
                    hint=self._cite(source),
                )
            )

        for req in section["required_fields"]:
            val = page.header_fields.get(_key(str(req)), "")
            if not val:
                findings.append(
                    GateFinding(
                        code="lms_header_field_missing",
                        message=f"Header Zone is missing `{req}:`",
                        severity=SEVERITY_ERROR,
                        sentinel=PAGE_BLOCK,
                        hint=self._cite(source),
                    )
                )

        unit_m = re.search(str(section["unit_pattern"]), header_text)
        if unit_m is None or int(unit_m.group("num")) < 1:
            findings.append(
                GateFinding(
                    code="lms_header_unit_invalid",
                    message=(
                        "Header Zone must carry `Unit <N>: <Title>` with integer digits "
                        "(never `Unit #:`)"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=PAGE_BLOCK,
                    hint=self._cite(source),
                )
            )

        lesson_m = re.search(str(section["lesson_pattern"]), header_text)
        lmin, lmax = int(section["lesson_min"]), int(section["lesson_max"])
        if lesson_m is None or not (lmin <= int(lesson_m.group("num")) <= lmax):
            findings.append(
                GateFinding(
                    code="lms_header_lesson_invalid",
                    message=(
                        f"Header Zone must carry `Lesson <N>: <Title>` with integer {lmin}-{lmax}"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=PAGE_BLOCK,
                    hint=self._cite(source),
                )
            )

        subtitle = page.header_fields.get("subtitle", "")
        max_sub = int(section["subtitle_max_chars"])
        if subtitle and len(subtitle) > max_sub:
            findings.append(
                GateFinding(
                    code="lms_header_subtitle_length",
                    message=(
                        f"Header Zone `Subtitle:` is {len(subtitle)} chars; maximum is {max_sub}"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=PAGE_BLOCK,
                    hint=self._cite(source),
                )
            )

        max_desc_words = int(section["description_max_words"])
        if not page.lesson_description:
            findings.append(
                GateFinding(
                    code="lms_header_description_missing",
                    message="Header Zone is missing `### Lesson Description` and its paragraph",
                    severity=SEVERITY_ERROR,
                    sentinel=PAGE_BLOCK,
                    hint=self._cite(source),
                )
            )
        elif count_words(page.lesson_description) > max_desc_words:
            findings.append(
                GateFinding(
                    code="lms_header_description_length",
                    message=(
                        f"`### Lesson Description` is {count_words(page.lesson_description)} words; "
                        f"maximum is {max_desc_words}"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=PAGE_BLOCK,
                    hint=self._cite(source),
                )
            )

        allowed_brackets = {str(x) for x in section.get("allowed_square_brackets") or ()}
        for hit in _SQUARE_BRACKET_TOKEN.finditer(page.text):
            token = hit.group(0)
            if token in allowed_brackets:
                continue
            findings.append(
                GateFinding(
                    code="lms_unexpected_placeholder",
                    message=(
                        f"page carries unfilled square-bracket placeholder {token!r}; "
                        "`host-lms` treats `[...]` values as missing"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=PAGE_BLOCK,
                    hint=self._cite(source),
                )
            )
            break
        return findings

    def _sections(self, page: _Page) -> list[GateFinding]:
        section, source = self._sourced("sections")
        wanted = [str(name) for name in section["order"]]
        found = [s.name for s in page.sections]
        findings: list[GateFinding] = []

        for name in wanted:
            count = sum(1 for s in found if _key(s) == _key(name))
            if count == 0:
                findings.append(
                    GateFinding(
                        code="lms_section_missing",
                        message=f"the page has no `# {name}` section",
                        severity=SEVERITY_ERROR,
                        sentinel=PAGE_BLOCK,
                        hint=self._cite(source),
                    )
                )
            elif count > 1:
                findings.append(
                    GateFinding(
                        code="lms_section_duplicate",
                        message=f"the page has {count} `# {name}` sections; it takes exactly one",
                        severity=SEVERITY_ERROR,
                        sentinel=PAGE_BLOCK,
                        hint=self._cite(source),
                    )
                )

        for name in found:
            if not any(_key(name) == _key(w) for w in wanted):
                findings.append(
                    GateFinding(
                        code="lms_section_extra",
                        message=(
                            f"`# {name}` is not an allowed Heading 1 section; expected only "
                            f"{wanted}"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=PAGE_BLOCK,
                        hint=self._cite(source),
                    )
                )

        ordered = [s for s in found if any(_key(s) == _key(w) for w in wanted)]
        if len(ordered) == len(wanted) and [_key(s) for s in ordered] != [_key(w) for w in wanted]:
            findings.append(
                GateFinding(
                    code="lms_section_order",
                    message=f"sections run {ordered}; expected {wanted}",
                    severity=SEVERITY_ERROR,
                    sentinel=PAGE_BLOCK,
                    hint=self._cite(source),
                )
            )
        return findings

    def _items_are_modules(self, page: _Page) -> list[GateFinding]:
        section, source = self._sourced("sections")
        allow_repeat_cfg = section.get("allow_repeat_modules_in") or {}
        findings: list[GateFinding] = []
        for part in page.sections:
            for number, line in part.loose:
                findings.append(
                    GateFinding(
                        code="lms_item_not_a_module",
                        message=(
                            f"line {number} of `# {part.name}` is loose content: "
                            f"{_flat(line)[:70]!r}. Every item inside a section is a toggle module."
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=PAGE_BLOCK,
                        hint=self._cite(source),
                    )
                )
            repeatable = {
                _key(str(m))
                for sec_k, mods in allow_repeat_cfg.items()
                if _key(str(sec_k)) == _key(part.name)
                for m in (mods or ())
            }
            seen: dict[str, int] = {}
            for mod in part.modules:
                seen[_key(mod.name)] = seen.get(_key(mod.name), 0) + 1
            for name, count in seen.items():
                if count > 1 and name not in repeatable:
                    findings.append(
                        GateFinding(
                            code="lms_module_duplicate",
                            message=(
                                f"`# {part.name}` has {count} {name} modules; "
                                "no section carries a duplicate module"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=PAGE_BLOCK,
                            hint=self._cite(source),
                        )
                    )
        return findings

    def _matrix(self, page: _Page, phase: str, lesson_number: int | None) -> list[GateFinding]:
        section, source = self._sourced("matrix")
        findings: list[GateFinding] = []
        for row in section["rows"]:
            name = str(row["module"])
            part = page.section(str(row["section"]))
            found = len(part.named(name)) if part is not None else 0
            if row.get("lesson_4_or_8"):
                findings.extend(self._assignment_row(row, source, name, found, lesson_number))
                continue
            wanted = (row.get("counts") or {}).get(phase)
            if wanted is None:
                continue
            if found != int(wanted):
                findings.append(
                    GateFinding(
                        code="lms_module_count",
                        message=(
                            f"`# {row['section']}` carries {found} {name} module(s); "
                            f"Phase {phase} takes {wanted}"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=PAGE_BLOCK,
                        hint=self._cite(source, str(row["quote"])),
                    )
                )
        return findings

    def _assignment_row(
        self,
        row: Mapping[str, Any],
        source: SourceRef,
        name: str,
        found: int,
        lesson_number: int | None,
    ) -> list[GateFinding]:
        lessons = [int(n) for n in row.get("lessons") or ()]
        if lesson_number is None:
            return []
        unit_lesson = ((int(lesson_number) - 1) % 8) + 1
        wanted = 1 if unit_lesson in lessons else 0
        if found == wanted:
            return []
        if wanted:
            msg = (
                f"lesson {lesson_number} takes one {name} module, "
                f"and the page carries {found}"
            )
        else:
            msg = (
                f"the page carries {found} {name} module(s) on lesson {lesson_number}; "
                f"only lessons {lessons} take one"
            )
        return [
            GateFinding(
                code="lms_assignment_lesson",
                message=msg,
                severity=SEVERITY_ERROR,
                sentinel=PAGE_BLOCK,
                hint=self._cite(source, str(row["quote"])),
            )
        ]

    def _order(self, page: _Page) -> list[GateFinding]:
        section, source = self._sourced("order")
        findings: list[GateFinding] = []

        for sec_name, exact_wanted in (section.get("exact_sequences") or {}).items():
            part = page.section(str(sec_name))
            if part is None:
                continue
            actual = [_key(m.name) for m in part.modules]
            target = [_key(str(m)) for m in exact_wanted]
            if actual != target:
                findings.append(
                    GateFinding(
                        code="lms_module_order",
                        message=(
                            f"`# {sec_name}` runs {[m.name for m in part.modules]}; "
                            f"expected {list(exact_wanted)}"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=PAGE_BLOCK,
                        hint=self._cite(source),
                    )
                )

        for sec_name, sequences in (section.get("allowed_sequences") or {}).items():
            part = page.section(str(sec_name))
            if part is None:
                continue
            actual = [_key(m.name) for m in part.modules]
            targets = [[_key(str(m)) for m in seq] for seq in sequences]
            if actual not in targets:
                findings.append(
                    GateFinding(
                        code="lms_module_order",
                        message=(
                            f"`# {sec_name}` runs {[m.name for m in part.modules]}; "
                            f"expected one of {sequences}"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=PAGE_BLOCK,
                        hint=self._cite(source),
                    )
                )

        for sec_name, wanted in (section.get("sections") or {}).items():
            part = page.section(str(sec_name))
            if part is None:
                continue
            rank = {_key(str(m)): idx for idx, m in enumerate(wanted)}
            found = [m.name for m in part.modules if _key(m.name) in rank]
            ranks = [rank[_key(m)] for m in found]
            if ranks != sorted(ranks):
                findings.append(
                    GateFinding(
                        code="lms_module_order",
                        message=f"`# {sec_name}` runs {found}; expected order {list(wanted)}",
                        severity=SEVERITY_ERROR,
                        sentinel=PAGE_BLOCK,
                        hint=self._cite(source),
                    )
                )
        return findings

    def _bans(self, page: _Page) -> list[GateFinding]:
        section, source = self._sourced("page_bans")
        findings: list[GateFinding] = []
        for pattern, meta in compile_patterns(
            section["patterns"], where="lms_record.yaml:page_bans"
        ):
            hit = pattern.search(page.text)
            if hit is not None:
                findings.append(
                    GateFinding(
                        code="lms_page_ban",
                        message=(
                            f"lesson page carries {meta.get('says', 'a banned section')}: "
                            f"{_flat(hit.group(0))[:70]!r}"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=PAGE_BLOCK,
                        hint=self._cite(source),
                    )
                )
        return findings

    def _video_links(self, ctx: GateContext, page: _Page) -> list[GateFinding]:
        section, source = self._sourced("video_links")
        research_cfg, research_source = self._sourced("research_rules")
        url_patterns = [re.compile(str(p)) for p in research_cfg["video_url_patterns"]]
        findings: list[GateFinding] = []

        delivered = self._prior(ctx).get(str(section["block"]))
        decoded = _decoded(delivered)
        if isinstance(decoded, Mapping):
            url_field = str(section["url_field"])
            urls = [
                str(entry.get(url_field) or "").strip()
                for entry in decoded.get("links") or ()
                if isinstance(entry, Mapping) and str(entry.get(url_field) or "").strip()
            ]
            missing = [u for u in urls if u not in page.text]
            if missing:
                findings.append(
                    GateFinding(
                        code="lms_video_link_missing",
                        message=(
                            f"{len(missing)} production video link(s) were delivered but "
                            f"do not appear on the page: {missing[:3]}"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=PAGE_BLOCK,
                        hint=self._cite(source),
                    )
                )
            for u in urls:
                if not any(p.match(u) for p in url_patterns):
                    findings.append(
                        GateFinding(
                            code="lms_video_url_invalid",
                            message=(
                                f"video link {u!r} is rejected by `host-lms` `parseVideoUrl` "
                                "(must be YouTube/yout-ube.com, Vimeo, or direct .mp4/.m4v/.webm/.ogv/.ogg/.mov)"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=PAGE_BLOCK,
                            hint=self._cite(research_source),
                        )
                    )
                    break

        for sec, mod in page.modules():
            if _key(mod.name) != "learn it":
                continue
            link_val = (mod.get("Link") or "").strip()
            if not link_val or not any(p.match(link_val) for p in url_patterns):
                findings.append(
                    GateFinding(
                        code="lms_video_url_invalid",
                        message=(
                            f"`# {sec.name}` Learn It carries invalid `Link:` {link_val!r} "
                            "for `host-lms` `parseVideoUrl`"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=PAGE_BLOCK,
                        hint=self._cite(research_source),
                    )
                )
        return findings


# =========================================================================
# Inside each module (`LmsRecordModuleGate`)
# =========================================================================
class LmsRecordModuleGate(_LmsGate):
    """Module-level field, transcript, Review Quiz, Quiz, Game, Project, and Assignment rules."""

    gate_id = MODULE_GATE_ID

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        page = self._page(ctx)
        if page is None:
            return self._skipped(ctx)

        phase = _norm_phase(resolve_phase(ctx))
        findings: list[GateFinding] = []
        findings.extend(self._introduction(page))
        findings.extend(self._research(page, phase))
        findings.extend(self._lesson_quiz(ctx, page))
        findings.extend(self._lesson_game(ctx, page, phase))
        findings.extend(self._containers(page))
        findings.extend(self._project_container(page))
        findings.extend(self._assignment(ctx, page))

        return GateVerdict.from_findings(
            self.gate_id,
            findings,
            attempt=ctx.attempt,
            metadata={
                "stage": ctx.step_id,
                "checked": True,
                "phase": phase,
                "modules": [m.name for _, m in page.modules()],
            },
        )

    def _introduction(self, page: _Page) -> list[GateFinding]:
        _section, source = self._sourced("introduction_rules")
        intro = page.section("Introduction")
        if intro is None:
            return []
        findings: list[GateFinding] = []
        for mod in intro.named("Learning Objectives"):
            objs = _extract_objectives(mod.text)
            if len(objs) != 3 or not mod.has("Faith Connection"):
                findings.append(
                    GateFinding(
                        code="lms_intro_objectives_invalid",
                        message=(
                            "`# Introduction` Learning Objectives toggle must carry numbered "
                            "objectives 1, 2, 3 and `Faith Connection:`"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=PAGE_BLOCK,
                        hint=self._cite(source),
                    )
                )
        return findings

    def _research(self, page: _Page, phase: str) -> list[GateFinding]:
        section, source = self._sourced("research_rules")
        dirty_rules = compile_patterns(
            section["dirty_transcript_patterns"], where="lms_record.yaml:research_rules"
        )
        findings: list[GateFinding] = []

        for sec, mod in page.modules():
            if _key(mod.name) != "learn it":
                continue
            for pattern, meta in dirty_rules:
                hit = pattern.search(mod.text)
                if hit:
                    findings.append(
                        GateFinding(
                            code="lms_dirty_transcript",
                            message=(
                                f"`# {sec.name}` Learn It transcript contains "
                                f"{meta.get('says', 'working guidance')}: {_flat(hit.group(0))[:60]!r}"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=PAGE_BLOCK,
                            hint=self._cite(source),
                        )
                    )
                    break

        research = page.section("Research")
        intro = page.section("Introduction")
        if research is None:
            return findings

        intro_objs: list[str] = []
        if intro is not None and intro.named("Learning Objectives"):
            intro_objs = _extract_objectives(intro.named("Learning Objectives")[0].text)

        for rev in research.named("Review It"):
            rev_text = rev.text
            rev_objs = _extract_objectives(rev_text)
            if "LEARNING OBJECTIVES" not in rev_text or len(rev_objs) != 3 or (
                len(intro_objs) == 3 and rev_objs != intro_objs
            ):
                findings.append(
                    GateFinding(
                        code="lms_review_it_objectives_mismatch",
                        message=(
                            "`Review It` must open with `LEARNING OBJECTIVES` repeating "
                            "`# Introduction` objectives 1-3 word for word"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=PAGE_BLOCK,
                        hint=self._cite(source),
                    )
                )
            if "VOCABULARY" not in rev_text:
                findings.append(
                    GateFinding(
                        code="lms_review_it_vocabulary_missing",
                        message="`Review It` is missing its `VOCABULARY` block",
                        severity=SEVERITY_ERROR,
                        sentinel=PAGE_BLOCK,
                        hint=self._cite(source),
                    )
                )

            has_rev_quiz = bool(re.search(r"(?im)^\s*[-*]\s+\**Review Quiz\**\s*$", rev_text))
            if phase == "1":
                if has_rev_quiz or "Review Quiz" in rev_text:
                    findings.append(
                        GateFinding(
                            code="lms_phase1_review_quiz_forbidden",
                            message="Phase 1 `Review It` must have 0 `Review Quiz` toggles",
                            severity=SEVERITY_ERROR,
                            sentinel=PAGE_BLOCK,
                            hint=self._cite(source),
                        )
                    )
                act_count = len(re.findall(r"(?m)^\s*\*\*ACTIVITY\*\*\s*$", rev_text))
                if act_count != 6:
                    findings.append(
                        GateFinding(
                            code="lms_phase1_review_activities",
                            message=(
                                f"Phase 1 `Review It` carries {act_count} ACTIVITY block(s); "
                                "expected 3 Teacher + Student objective pairs (6 ACTIVITY blocks)"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=PAGE_BLOCK,
                            hint=self._cite(source),
                        )
                    )
            else:
                if not has_rev_quiz:
                    findings.append(
                        GateFinding(
                            code="lms_review_quiz_missing",
                            message=f"Phase {phase} `Review It` is missing its nested `Review Quiz` toggle",
                            severity=SEVERITY_ERROR,
                            sentinel=PAGE_BLOCK,
                            hint=self._cite(source),
                        )
                    )
                else:
                    rq_match = re.search(r"(?im)^\s*[-*]\s+\**Review Quiz\**\s*$", rev_text)
                    rq_body = rev_text[rq_match.end() :] if rq_match else rev_text
                    for fname, wanted in (section.get("review_quiz_fixed_fields") or {}).items():
                        fm = re.search(
                            rf"(?im)^\s*\**{re.escape(str(fname))}\**\s*:\s*(.+?)\s*$",
                            rq_body,
                        )
                        if fm is None or _key(fm.group(1)) != _key(str(wanted)):
                            findings.append(
                                GateFinding(
                                    code="lms_review_quiz_field",
                                    message=(
                                        f"`Review Quiz` must set `{fname}: {wanted}`"
                                    ),
                                    severity=SEVERITY_ERROR,
                                    sentinel=PAGE_BLOCK,
                                    hint=self._cite(source),
                                )
                            )
                    if not self._valid_review_quiz_items(page, rq_body):
                        findings.append(
                            GateFinding(
                                code="lms_review_quiz_items",
                                message=(
                                    "`Review Quiz` must carry `###` question-type subheaders and "
                                    "verbatim `OBJECTIVE 1 —`, `OBJECTIVE 2 —`, `OBJECTIVE 3 —` items "
                                    "(with `Answer:` + `Explanation:`) copied from `# Record` `Lesson Quiz`"
                                ),
                                severity=SEVERITY_ERROR,
                                sentinel=PAGE_BLOCK,
                                hint=self._cite(source),
                            )
                        )
        return findings

    @staticmethod
    def _valid_review_quiz_items(page: _Page, rq_body: str) -> bool:
        if not _H3_LINE.search(rq_body):
            return False
        stop_re = re.compile(
            r"(?m)^[ \t]*(?:###[ \t]+\S|\d+\.[ \t]+\S|\*\*[A-Z][A-Z0-9 &/-]{2,39}\*\*[ \t]*$)"
        )
        item_re = re.compile(
            r"(?m)^[ \t]*\d+\.[ \t]+OBJECTIVE[ \t]+([123])[ \t]*—[ \t]*(?P<stem>\S[^\n]*)$"
        )
        ans_re = re.compile(r"(?im)^[ \t]*\**Answer\**[ \t]*:[ \t]*\S")
        expl_re = re.compile(r"(?im)^[ \t]*\**Explanation\**[ \t]*:[ \t]*\S")

        rec_sec = page.section("Record")
        quiz_mods = rec_sec.named("Lesson Quiz") if rec_sec is not None else []
        norm_lesson_quiz = "\n".join(
            re.sub(r"^\d+\.\s+", "", ln.strip())
            for m in quiz_mods
            for ln in m.text.splitlines()
            if ln.strip()
        )

        by_obj: dict[int, list[str]] = {}
        for m in item_re.finditer(rq_body):
            obj_num = int(m.group(1))
            next_stop = stop_re.search(rq_body, m.end())
            end = next_stop.start() if next_stop else len(rq_body)
            span = rq_body[m.start() : end]
            if not ans_re.search(span) or not expl_re.search(span):
                return False
            tail_lines = [ln.strip() for ln in rq_body[m.end() : end].splitlines() if ln.strip()]
            stripped_body = "\n".join([m.group("stem").strip(), *tail_lines])
            if quiz_mods and stripped_body not in norm_lesson_quiz:
                return False
            by_obj.setdefault(obj_num, []).append(stripped_body)

        return set(by_obj) == {1, 2, 3} and all(len(v) == 1 for v in by_obj.values())

    def _banned(
        self,
        module: _Module,
        names: Sequence[Any],
        source: SourceRef,
        code: str,
    ) -> list[GateFinding]:
        return [
            GateFinding(
                code=code,
                message=f"the {module.name} module carries unsupported field {str(name)!r}",
                severity=SEVERITY_ERROR,
                sentinel=PAGE_BLOCK,
                hint=self._cite(source),
            )
            for name in names or ()
            if module.has(str(name))
        ]

    def _named(
        self,
        module: _Module,
        section: Mapping[str, Any],
        source: SourceRef,
        code: str,
    ) -> list[GateFinding]:
        return [
            GateFinding(
                code=code,
                message=f"the {module.name} module has no {name} field",
                severity=SEVERITY_ERROR,
                sentinel=PAGE_BLOCK,
                hint=self._cite(source),
            )
            for name in section.get("named_fields") or ()
            if not str(module.get(str(name)) or "").strip()
        ]

    def _fixed(
        self,
        module: _Module,
        section: Mapping[str, Any],
        source: SourceRef,
        code: str,
    ) -> list[GateFinding]:
        findings: list[GateFinding] = []
        for name, wanted in (section.get("fixed_fields") or {}).items():
            found = module.get(str(name))
            if found is not None and _key(found) == _key(str(wanted)):
                continue
            findings.append(
                GateFinding(
                    code=code,
                    message=(
                        f"the {module.name} module has {name} = "
                        f"{found if found is not None else '(absent)'!r}; expected {wanted!r}"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=PAGE_BLOCK,
                    hint=self._cite(source),
                )
            )
        return findings

    def _templated_fields(
        self,
        module: _Module,
        section: Mapping[str, Any],
        source: SourceRef,
        lesson: Any,
        code: str,
    ) -> list[GateFinding]:
        parts = {
            "title": getattr(lesson, "title", None),
            "phase": _norm_phase(str(getattr(lesson, "phase", "") or "2")),
        }
        findings: list[GateFinding] = []
        for name, template in (section.get("templated_fields") or {}).items():
            needed = [k for k in parts if "{" + k + "}" in str(template)]
            if any(not str(parts[k] or "").strip() for k in needed):
                continue
            found = module.get(str(name))
            wanted = str(template).format(**parts)
            if found is not None and _key(found) == _key(wanted):
                continue
            findings.append(
                GateFinding(
                    code=code,
                    message=(
                        f"the {module.name} module has {name} = "
                        f"{found if found is not None else '(absent)'!r}; expected {wanted!r}"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=PAGE_BLOCK,
                    hint=self._cite(source),
                )
            )
        return findings

    def _lesson_quiz(self, ctx: GateContext, page: _Page) -> list[GateFinding]:
        section, source = self._sourced("lesson_quiz")
        lesson = getattr(ctx.job, "lesson", None)
        findings: list[GateFinding] = []
        for part in page.sections:
            for mod in part.named("Lesson Quiz"):
                findings.extend(self._named(mod, section, source, "lms_quiz_field_missing"))
                findings.extend(self._fixed(mod, section, source, "lms_quiz_fixed_field"))
                findings.extend(
                    self._templated_fields(mod, section, source, lesson, "lms_quiz_fixed_field")
                )
                findings.extend(
                    self._banned(mod, section["banned_fields"], source, "lms_quiz_banned_field")
                )
                if not _H3_LINE.search(mod.text):
                    findings.append(
                        GateFinding(
                            code="lms_quiz_subheaders",
                            message="`Lesson Quiz` must use `###` Heading 3 question-type subheaders",
                            severity=SEVERITY_ERROR,
                            sentinel=PAGE_BLOCK,
                            hint=self._cite(source),
                        )
                    )
                findings.extend(
                    self._extra_prose(
                        page,
                        mod,
                        stop_at_h3=True,
                        code="lms_quiz_extra_content",
                        source=source,
                    )
                )
                findings.extend(self._quiz_bank(ctx, mod, section, source))
        return findings

    def _extra_prose(
        self,
        page: _Page,
        module: _Module,
        *,
        stop_at_h3: bool,
        code: str,
        source: SourceRef,
    ) -> list[GateFinding]:
        for raw in module.body:
            if stop_at_h3 and _H3_LINE.match(raw) is not None:
                break
            if not raw.strip():
                continue
            if page.field.match(raw) is not None:
                continue
            if not stop_at_h3 and (
                _H3_LINE.match(raw) is not None or _NUMBERED_ITEM.match(raw) is not None
            ):
                continue
            return [
                GateFinding(
                    code=code,
                    message=(
                        f"the {module.name} module carries unexpected non-field content: "
                        f"{_flat(raw)[:60]!r}"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=PAGE_BLOCK,
                    hint=self._cite(source),
                )
            ]
        return []

    def _quiz_bank(
        self,
        ctx: GateContext,
        module: _Module,
        section: Mapping[str, Any],
        source: SourceRef,
    ) -> list[GateFinding]:
        selected = self._prior(ctx).get(str(section["bank_block"]))
        items = _options(_decoded(selected))
        if not items:
            return []
        body_field = str(section["item_body_field"])
        page_text = _flat(module.text)
        lost = [
            str(item.get("id") or idx + 1)
            for idx, item in enumerate(items)
            if str(item.get(body_field) or "").strip()
            and _flat(str(item[body_field])) not in page_text
        ]
        if not lost:
            return []
        return [
            GateFinding(
                code="lms_quiz_bank_not_preserved",
                message=(
                    f"{len(lost)} approved quiz item(s) are missing or reworded on the "
                    f"page: {lost[:5]}"
                ),
                severity=SEVERITY_ERROR,
                sentinel=PAGE_BLOCK,
                hint=self._cite(source),
            )
        ]

    def _lesson_game(self, ctx: GateContext, page: _Page, phase: str) -> list[GateFinding]:
        section, source = self._sourced("lesson_game")
        bans_sec, bans_source = self._sourced("lesson_game_bans")
        lesson = getattr(ctx.job, "lesson", None)
        findings: list[GateFinding] = []
        for part in page.sections:
            for mod in part.named("Lesson Game"):
                findings.extend(self._named(mod, section, source, "lms_game_field_missing"))
                findings.extend(self._fixed(mod, section, source, "lms_game_fixed_field"))
                findings.extend(
                    self._templated_fields(mod, section, source, lesson, "lms_game_fixed_field")
                )
                findings.extend(
                    self._banned(mod, bans_sec["banned_fields"], bans_source, "lms_game_banned_field")
                )
                for pattern, meta in compile_patterns(
                    bans_sec["banned_patterns"], where="lms_record.yaml:lesson_game_bans"
                ):
                    hit = pattern.search(mod.text)
                    if hit is not None:
                        findings.append(
                            GateFinding(
                                code="lms_game_named",
                                message=(
                                    f"Lesson Game names {meta.get('says', 'banned text')}: "
                                    f"{_flat(hit.group(0))[:50]!r}"
                                ),
                                severity=SEVERITY_ERROR,
                                sentinel=PAGE_BLOCK,
                                hint=self._cite(bans_source),
                            )
                        )

                if phase == "1":
                    findings.extend(
                        self._extra_prose(
                            page,
                            mod,
                            stop_at_h3=True,
                            code="lms_game_extra_content",
                            source=bans_source,
                        )
                    )
                    findings.extend(self._phase1_game_questions(mod, section, source))
                else:
                    if _H3_LINE.search(mod.text) or _NUMBERED_ITEM.search(mod.text):
                        findings.append(
                            GateFinding(
                                code="lms_game_questions_forbidden",
                                message=(
                                    f"Phase {phase} `Lesson Game` pulls questions from `Lesson Quiz` "
                                    "and must carry 0 inline questions"
                                ),
                                severity=SEVERITY_ERROR,
                                sentinel=PAGE_BLOCK,
                                hint=self._cite(source),
                            )
                        )
                    findings.extend(
                        self._extra_prose(
                            page,
                            mod,
                            stop_at_h3=False,
                            code="lms_game_extra_content",
                            source=bans_source,
                        )
                    )
        return findings

    def _phase1_game_questions(
        self,
        module: _Module,
        section: Mapping[str, Any],
        source: SourceRef,
    ) -> list[GateFinding]:
        text = module.text
        h3s = list(_H3_LINE.finditer(text))
        counts_by_type: dict[str, int] = {}
        valid_answers = True
        for idx, m in enumerate(h3s):
            qtype = _flat(m.group(1))
            if qtype.casefold() == "research":
                continue
            end = h3s[idx + 1].start() if idx + 1 < len(h3s) else len(text)
            chunk = text[m.end() : end]
            q_starts = [qm.start() for qm in _NUMBERED_ITEM.finditer(chunk)]
            counts_by_type[qtype] = counts_by_type.get(qtype, 0) + len(q_starts)
            for q_idx, qs in enumerate(q_starts):
                q_end = q_starts[q_idx + 1] if q_idx + 1 < len(q_starts) else len(chunk)
                q_body = chunk[qs:q_end]
                if not re.search(r"(?im)^\s*\**Answer\**\s*:\s*\S", q_body) or not re.search(
                    r"(?im)^\s*\**Explanation\**\s*:\s*\S", q_body
                ):
                    valid_answers = False

        wanted = {str(k): int(v) for k, v in (section.get("phase_1_counts") or {}).items()}
        if counts_by_type != wanted or not valid_answers:
            return [
                GateFinding(
                    code="lms_phase1_game_questions",
                    message=(
                        f"Phase 1 `Lesson Game` must carry `### True / False` (2) and "
                        f"`### Multiple Choice` (2) questions with `Answer:` + `Explanation:` "
                        f"(found {counts_by_type})"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=PAGE_BLOCK,
                    hint=self._cite(source),
                )
            ]
        return []

    def _containers(self, page: _Page) -> list[GateFinding]:
        section, source = self._sourced("containers")
        findings: list[GateFinding] = []
        for part in page.sections:
            for name in section["modules"]:
                for mod in part.named(str(name)):
                    content = [ln for ln in mod.body if ln.strip()]
                    if content:
                        findings.append(
                            GateFinding(
                                code="lms_container_not_empty",
                                message=(
                                    f"legacy `{mod.name}` module carries {len(content)} line(s) "
                                    "of content"
                                ),
                                severity=SEVERITY_ERROR,
                                sentinel=PAGE_BLOCK,
                                hint=self._cite(source),
                            )
                        )
        return findings

    def _project_container(self, page: _Page) -> list[GateFinding]:
        section, source = self._sourced("project_container")
        expected_order = [_key(str(f)) for f in section["field_order"]]
        findings: list[GateFinding] = []
        for part in page.sections:
            for mod in part.named(str(section["module"])):
                findings.extend(
                    self._banned(mod, section["banned_fields"], source, "lms_project_banned_field")
                )
                missing = [
                    str(f) for f in section["field_order"] if not mod.has(str(f))
                ]
                if missing:
                    findings.append(
                        GateFinding(
                            code="lms_project_field",
                            message=(
                                f"`Project` module is missing required field(s) {missing} "
                                f"(expected {section['field_order']})"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=PAGE_BLOCK,
                            hint=self._cite(source),
                        )
                    )
                else:
                    present_order = [k for k in mod.field_order if k in expected_order]
                    if present_order != expected_order:
                        findings.append(
                            GateFinding(
                                code="lms_project_field",
                                message=(
                                    f"`Project` module orders fields {mod.field_order}; "
                                    f"expected {section['field_order']}"
                                ),
                                severity=SEVERITY_ERROR,
                                sentinel=PAGE_BLOCK,
                                hint=self._cite(source),
                            )
                        )
        return findings

    def _assignment(self, ctx: GateContext, page: _Page) -> list[GateFinding]:
        section, source = self._sourced("assignment")
        lesson = getattr(ctx.job, "lesson", None)
        findings: list[GateFinding] = []
        for part in page.sections:
            for mod in part.named("Assignment"):
                findings.extend(
                    self._named(mod, section, source, "lms_assignment_field_missing")
                )
                findings.extend(
                    self._fixed(mod, section, source, "lms_assignment_fixed_field")
                )
                findings.extend(
                    self._templated_fields(
                        mod, section, source, lesson, "lms_assignment_fixed_field"
                    )
                )
                findings.extend(
                    self._banned(
                        mod, section["banned_fields"], source, "lms_assignment_banned_field"
                    )
                )
                findings.extend(self._assignment_key(mod, section, source, lesson))
        return findings

    def _assignment_key(
        self,
        module: _Module,
        section: Mapping[str, Any],
        source: SourceRef,
        lesson: Any,
    ) -> list[GateFinding]:
        key_field = str(section["key_field"])
        found = module.get(key_field)
        if not found:
            return [
                GateFinding(
                    code="lms_assignment_key_missing",
                    message=f"the Assignment module has no {key_field} field",
                    severity=SEVERITY_ERROR,
                    sentinel=PAGE_BLOCK,
                    hint=self._cite(source),
                )
            ]
        raw_lesson_num = getattr(lesson, "lesson_number", None)
        unit_lesson = (((int(raw_lesson_num) - 1) % 8) + 1) if raw_lesson_num is not None else None
        parts = {
            "subject": getattr(lesson, "subject", None),
            "phase": _norm_phase(str(getattr(lesson, "phase", "") or "2")),
            "unit": getattr(lesson, "unit_number", None),
            "lesson": unit_lesson,
        }
        if any(value is None or not str(value).strip() for value in parts.values()):
            return []
        wanted = str(section["key_template"]).format(**parts)
        if _key(found) == _key(wanted):
            return []
        return [
            GateFinding(
                code="lms_assignment_key",
                message=(
                    f"the Assignment {key_field} is {found!r}; this lesson's key is {wanted!r}"
                ),
                severity=SEVERITY_ERROR,
                sentinel=PAGE_BLOCK,
                hint=self._cite(source),
            )
        ]
