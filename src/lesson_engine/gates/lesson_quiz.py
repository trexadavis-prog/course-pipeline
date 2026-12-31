"""The Lesson Quiz gates -- Stage 4's bank, checked against the Dec 17 spec and ``host-lms`` parser.

Both gates read ``registry/gate_config/lesson_quiz.yaml``, which quotes the
verbatim skill page (``specs/skills/stage-4/skill-4/SKILL.md``) for every rule,
the distribution table's rows included.

* **Phase 1 refusal:** Phase 1 has no Lesson Quiz. If either Stage 4 gate is
  invoked with ``phase == "1"``, it refuses immediately with
  ``phase_1_has_no_quiz``.
* :class:`LessonQuizDistributionGate` enforces the exact Dec 17 counts --
  **Phase 2 = 10 items** (2 True / False, 3 Multiple Choice with >=1 scenario,
  3 Matching, 2 Sequencing) and **Phase 3 = 16 items** (4 True / False,
  4 Multiple Choice with >=2 scenario, 4 Matching, 4 Sequencing) -- forbids
  Fill in the Blank with ``forbidden_question_type``, checks the single
  ``Research`` band, and enforces continuous numbering grouped by type in the
  phase order.
* :class:`LessonQuizFormatGate` enforces the ``host-lms``
  ``QuizAuthoringParser`` / LMS lesson parser rules: ``### <Question Type>``
  Heading 3 subheaders (rejecting plain/bold paragraph or wrong-level
  subheaders as ``unheaded_question_section``), ``->`` ASCII arrow syntax for
  Matching prompts/answers and Sequencing keys, standalone ``Explanation:``
  directly beneath ``Answer:`` (forbidding em-dash appended explanations onto
  ``Answer:``), no ``Fill in the Blank`` sections/items, no Heading 4, no
  ``Question:`` prefix, no toggles, and no generation metadata.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from .blockread import cite as _cite
from .blockread import decoded as _decoded
from .blockread import flattened as _flat
from .blockread import options as _options
from .blockread import quoted
from .configs import GateConfig, SourceRef, compile_patterns, load_gate_config
from .protocol import SEVERITY_ERROR, GateContext, GateFinding, GateVerdict, resolve_phase

#: The config file both gates read.
CONFIG = "lesson_quiz"

GATE_ID = "lesson_quiz_distribution"
FORMAT_GATE_ID = "lesson_quiz_format"

#: Stage 4's step id and accepted output block names.
STAGE_4_STEP_ID = "stage-4-skill-4"
QUIZ_BANK_BLOCK = "lesson_quiz_bank"
QUIZ_BANK_BLOCKS = ("lesson_quiz_bank", "lesson_quiz_options")

#: The four active formats `lesson_quiz.yaml` declares.
TRUE_FALSE = "True / False"
MULTIPLE_CHOICE = "Multiple Choice"
MATCHING = "Matching"
SEQUENCING = "Sequencing"

_H3_HEADING_RE = re.compile(r"^[ \t]*###[ \t]+(?P<title>.+?)[ \t]*$")
_NUMBERED_ITEM_RE = re.compile(r"^[ \t]*\d+[.)][ \t]+\S")
_QUIZ_PAGE_MARKER_RE = re.compile(r"(?m)^[ \t]*(?:##[ \t]+Lesson Quiz\b|###[ \t]+Research\b)")


def _type(value: Any) -> str:
    """A type name normalised for comparison: case and spacing only."""
    return re.sub(r"\s+", " ", str(value or "")).strip().lower()


def _type_loose(value: Any) -> str:
    """Normalised with hyphens folded to spaces for forbidden-type checks."""
    return re.sub(r"[\s\-_]+", " ", str(value or "")).strip().lower()


def _quote(text: str, limit: int = 90) -> str:
    """Evidence for a finding. 90 characters is this gate's limit, not a shared one."""
    return quoted(text, limit, flatten=True)


class _QuizGate:
    """Shared config access, Phase 1 refusal, and bank reading for Stage 4 gates."""

    gate_id = ""

    def __init__(self, *, config: GateConfig | None = None):
        self.config = config or load_gate_config()

    def _sourced(self, key: str) -> tuple[dict[str, Any], SourceRef]:
        return self.config.sourced(CONFIG, key)

    def _fields(self) -> dict[str, Any]:
        return self.config.section(CONFIG, "item_fields")

    def _is_forbidden_type(self, value: Any) -> bool:
        section, _ = self._sourced("forbidden_question_types")
        banned = {_type_loose(name) for name in section["types"]}
        return _type_loose(value) in banned

    @staticmethod
    def _find_quiz_block(
        blocks: Mapping[str, Any],
    ) -> tuple[str, Any | None]:
        for name in QUIZ_BANK_BLOCKS:
            if name in blocks:
                return name, blocks[name]
        return QUIZ_BANK_BLOCK, None

    def _phase_one_refusal(
        self, ctx: GateContext, phase: str, sentinel_name: str = QUIZ_BANK_BLOCK
    ) -> GateVerdict | None:
        section, source = self._sourced("phase_1_refusal")
        if phase != str(section["phase"]):
            return None
        return GateVerdict.from_findings(
            self.gate_id,
            [
                GateFinding(
                    code="phase_1_has_no_quiz",
                    message="Phase 1 has no Lesson Quiz; Stage 4 is skipped for Phase 1",
                    severity=SEVERITY_ERROR,
                    sentinel=sentinel_name,
                    hint=_cite(source),
                )
            ],
            attempt=ctx.attempt,
            metadata={"stage": ctx.step_id, "checked": True, "phase": phase, "items": 0},
        )

    def _skipped(self, ctx: GateContext, reason: str) -> GateVerdict:
        return GateVerdict.from_findings(
            self.gate_id,
            (),
            attempt=ctx.attempt,
            metadata={"stage": ctx.step_id, "checked": False, "reason": reason},
        )

    def _unreadable(
        self, ctx: GateContext, sentinel_name: str = QUIZ_BANK_BLOCK
    ) -> GateVerdict:
        return GateVerdict.from_findings(
            self.gate_id,
            [
                GateFinding(
                    code="quiz_bank_unreadable",
                    message=(
                        f"{sentinel_name!r} is not an option bank: expected "
                        '{"version": 1, "options": [...]} with one object per quiz item'
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=sentinel_name,
                    hint="the ID selects items from this bank, so each item must be addressable by id",
                )
            ],
            attempt=ctx.attempt,
            metadata={"stage": ctx.step_id, "checked": True, "items": 0},
        )


class LessonQuizDistributionGate(_QuizGate):
    """The bank holds exactly the items the Dec 17 phase table calls for."""

    gate_id = GATE_ID

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        sentinel_name, block = self._find_quiz_block(ctx.blocks)
        if block is None and ctx.step_id != STAGE_4_STEP_ID:
            return self._skipped(ctx, "no quiz bank here")

        phase = resolve_phase(ctx)
        refusal = self._phase_one_refusal(ctx, phase, sentinel_name)
        if refusal is not None:
            return refusal

        if block is None:
            return self._skipped(ctx, "no quiz bank here")
        items = _options(_decoded(block))
        if not items:
            return self._unreadable(ctx, sentinel_name)

        fields = self._fields()
        findings: list[GateFinding] = []
        findings.extend(self._counts(items, fields, phase))
        findings.extend(self._scenarios(items, fields, phase))
        findings.extend(self._band(items, fields))
        findings.extend(self._numbering(items, fields))

        return GateVerdict.from_findings(
            self.gate_id,
            findings,
            attempt=ctx.attempt,
            metadata={
                "stage": ctx.step_id,
                "checked": True,
                "phase": phase,
                "items": len(items),
            },
        )

    def _counts(
        self, items: Sequence[Mapping[str, Any]], fields: Mapping[str, Any], phase: str
    ) -> list[GateFinding]:
        section, source = self._sourced("distribution")
        _, forbidden_source = self._sourced("forbidden_question_types")
        rows = {_type(row["type"]): row for row in section["rows"]}
        counted: dict[str, int] = {}
        findings: list[GateFinding] = []
        for item in items:
            raw_kind = item.get(str(fields["type"]))
            kind = _type(raw_kind)
            if self._is_forbidden_type(raw_kind):
                findings.append(
                    GateFinding(
                        code="forbidden_question_type",
                        message=(
                            f"item {item.get('id', '?')!r} uses retired question type "
                            f"{raw_kind!r}; Fill in the Blank is forbidden in all phases"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=QUIZ_BANK_BLOCK,
                        hint=_cite(forbidden_source),
                    )
                )
                continue
            if kind not in rows:
                findings.append(
                    GateFinding(
                        code="quiz_type_unknown",
                        message=(
                            f"item {item.get('id', '?')!r} is a "
                            f"{raw_kind or '(none)'!r} question; the phase "
                            f"table has only {', '.join(section['type_order'])}"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=QUIZ_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
                continue
            counted[kind] = counted.get(kind, 0) + 1

        if not phase:
            return findings
        for row in section["rows"]:
            wanted = (row["counts"] or {}).get(phase)
            if wanted is None:
                continue
            found = counted.get(_type(row["type"]), 0)
            if found != int(wanted):
                findings.append(
                    GateFinding(
                        code="quiz_type_count",
                        message=(
                            f"the bank has {found} {row['type']} item(s); Phase {phase} takes "
                            f"{wanted}"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=QUIZ_BANK_BLOCK,
                        hint=f'{source.cite()} says: "{row["quote"]}"',
                    )
                )
        totals = section["totals"]
        wanted_total = (totals["counts"] or {}).get(phase)
        if wanted_total is not None and len(items) != int(wanted_total):
            findings.append(
                GateFinding(
                    code="quiz_total",
                    message=f"the bank has {len(items)} items; Phase {phase} takes {wanted_total}",
                    severity=SEVERITY_ERROR,
                    sentinel=QUIZ_BANK_BLOCK,
                    hint=f'{source.cite()} says: "{totals["quote"]}"',
                )
            )
        return findings

    def _scenarios(
        self, items: Sequence[Mapping[str, Any]], fields: Mapping[str, Any], phase: str
    ) -> list[GateFinding]:
        section, source = self._sourced("scenario_items")
        minimum = (section.get("minimum") or {}).get(phase)
        if minimum is None:
            return []
        wanted_type = _type(section["applies_to_type"])
        found = sum(
            1
            for item in items
            if item.get(str(fields["scenario"]))
            and _type(item.get(str(fields["type"]))) == wanted_type
        )
        if found < int(minimum):
            return [
                GateFinding(
                    code="scenario_items_missing",
                    message=(
                        f"the bank has {found} scenario-based {section['applies_to_type']} "
                        f"item(s); Phase {phase} needs at least {minimum}"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=QUIZ_BANK_BLOCK,
                    hint=_cite(source),
                )
            ]
        return []

    def _band(
        self, items: Sequence[Mapping[str, Any]], fields: Mapping[str, Any]
    ) -> list[GateFinding]:
        section, source = self._sourced("band")
        wanted = str(section["label"])
        findings: list[GateFinding] = []
        for item in items:
            band = str(item.get(str(fields["band"])) or "").strip()
            if band != wanted:
                findings.append(
                    GateFinding(
                        code="quiz_band",
                        message=(
                            f"item {item.get('id', '?')!r} is in band {band or '(none)'!r}; "
                            f"the quiz has one band only, labelled {wanted!r}"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=QUIZ_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
        return findings

    def _numbering(
        self, items: Sequence[Mapping[str, Any]], fields: Mapping[str, Any]
    ) -> list[GateFinding]:
        _, source = self._sourced("numbering")
        order = [_type(name) for name in self.config.section(CONFIG, "distribution")["type_order"]]
        findings: list[GateFinding] = []

        numbers = []
        for item in items:
            try:
                numbers.append(int(str(item.get(str(fields["number"])))))
            except (TypeError, ValueError):
                findings.append(
                    GateFinding(
                        code="quiz_number_missing",
                        message=f"item {item.get('id', '?')!r} carries no question number",
                        severity=SEVERITY_ERROR,
                        sentinel=QUIZ_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
        if numbers and numbers != list(range(1, len(numbers) + 1)):
            findings.append(
                GateFinding(
                    code="quiz_numbering",
                    message=(
                        f"the bank numbers its items {numbers[:8]}{'…' if len(numbers) > 8 else ''}; "
                        f"numbering is continuous from 1 to {len(numbers)}"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=QUIZ_BANK_BLOCK,
                    hint=_cite(source),
                )
            )

        highest = -1
        highest_name = ""
        for item in items:
            kind = _type(item.get(str(fields["type"])))
            if kind not in order:
                continue
            place = order.index(kind)
            if place < highest:
                findings.append(
                    GateFinding(
                        code="quiz_grouping",
                        message=(
                            f"item {item.get('id', '?')!r} is a {item.get(str(fields['type']))} "
                            f"question listed after a {highest_name} one; items are grouped by "
                            "type in the phase order"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=QUIZ_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
                break
            highest, highest_name = place, str(item.get(str(fields["type"])))
        return findings


class LessonQuizFormatGate(_QuizGate):
    """The format rules that fail the ``host-lms`` LMS import, per item and per bank."""

    gate_id = FORMAT_GATE_ID

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        sentinel_name, block = self._find_quiz_block(ctx.blocks)
        if block is None and ctx.step_id != STAGE_4_STEP_ID:
            return self._skipped(ctx, "no quiz bank here")

        phase = resolve_phase(ctx)
        refusal = self._phase_one_refusal(ctx, phase, sentinel_name)
        if refusal is not None:
            return refusal

        if block is None:
            return self._skipped(ctx, "no quiz bank here")
        decoded_bank = _decoded(block)
        items = _options(decoded_bank)
        if not items:
            return self._unreadable(ctx, sentinel_name)

        fields = self._fields()
        findings: list[GateFinding] = []
        answer_letters: list[str] = []
        forbidden_reported = False

        for item in items:
            where = f"item {item.get('id', '?')!r}"
            body = str(item.get(str(fields["body"])) or "")
            raw_kind = item.get(str(fields["type"]))
            kind = _type(raw_kind)

            if self._is_forbidden_type(raw_kind):
                _, forbidden_source = self._sourced("forbidden_question_types")
                forbidden_reported = True
                findings.append(
                    GateFinding(
                        code="forbidden_question_type",
                        message=(
                            f"{where} uses retired question type {raw_kind!r}; "
                            "Fill in the Blank is forbidden in all phases"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=QUIZ_BANK_BLOCK,
                        hint=_cite(forbidden_source),
                    )
                )

            answer, explanation, more = self._answer_block(where, body, kind)
            findings.extend(more)
            findings.extend(self._headings(where, body))
            findings.extend(self._item_text(where, body))
            findings.extend(self._patterned(where, body, "toggles", "toggle"))
            findings.extend(self._patterned(where, body, "generation_metadata", "metadata"))
            findings.extend(self._explanation(where, answer, explanation))
            if kind == _type(MULTIPLE_CHOICE):
                letter, more = self._multiple_choice(where, body, answer)
                findings.extend(more)
                if letter:
                    answer_letters.append(letter)
            elif kind == _type(MATCHING):
                findings.extend(self._matching(where, body, answer))
            elif kind == _type(SEQUENCING):
                findings.extend(self._sequencing(where, body, answer))

        if not forbidden_reported:
            findings.extend(self._forbidden_sections(ctx, decoded_bank))
        findings.extend(self._randomised(answer_letters))
        findings.extend(self._section_headings(ctx, decoded_bank, items, fields))
        findings.extend(self._page_headings(ctx))

        return GateVerdict.from_findings(
            self.gate_id,
            findings,
            attempt=ctx.attempt,
            metadata={
                "stage": ctx.step_id,
                "checked": True,
                "phase": phase,
                "items": len(items),
            },
        )

    # ---- rules that apply to every item ----------------------------------
    def _answer_block(
        self, where: str, body: str, kind: str
    ) -> tuple[str, str, list[GateFinding]]:
        section, source = self._sourced("answer_and_explanation")
        answer = re.search(str(section["answer"]), body)
        explanation = re.search(str(section["explanation"]), body)
        findings: list[GateFinding] = []
        if answer is None:
            findings.append(
                GateFinding(
                    code="answer_line_missing",
                    message=f"{where} has no bold `Answer:` line",
                    severity=SEVERITY_ERROR,
                    sentinel=QUIZ_BANK_BLOCK,
                    hint=_cite(source),
                )
            )
        if explanation is None:
            findings.append(
                GateFinding(
                    code="explanation_line_missing",
                    message=(
                        f"{where} has no bold `Explanation:` line, which is required on every item"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=QUIZ_BANK_BLOCK,
                    hint=_cite(source),
                )
            )
        answer_val = answer.group(1).strip() if answer else ""
        if answer_val and self._has_appended_explanation(body, answer_val, kind, section):
            findings.append(
                GateFinding(
                    code="answer_appended_explanation",
                    message=(
                        f"{where} appends an explanation onto its `Answer:` line "
                        f"({_quote(answer_val)}); `Explanation:` must be a standalone line "
                        "directly beneath `Answer:`"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=QUIZ_BANK_BLOCK,
                    hint=_cite(source),
                )
            )

        if answer is not None and explanation is not None:
            if explanation.start() < answer.start():
                findings.append(
                    GateFinding(
                        code="answer_explanation_order",
                        message=f"{where} puts its Explanation before its Answer",
                        severity=SEVERITY_ERROR,
                        sentinel=QUIZ_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
            else:
                between = body[answer.end() : explanation.start()]
                allowed_re = re.compile(str(section["allowed_between_pattern"]))
                if any(not allowed_re.match(line) for line in between.splitlines()):
                    findings.append(
                        GateFinding(
                            code="explanation_not_direct",
                            message=(
                                f"{where} places extra content between `Answer:` and "
                                "`Explanation:`; `Explanation:` must follow directly after `Answer:`"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=QUIZ_BANK_BLOCK,
                            hint=_cite(source),
                        )
                    )

        return (
            answer_val,
            explanation.group(1).strip() if explanation else "",
            findings,
        )

    def _has_appended_explanation(
        self, body: str, answer_val: str, kind: str, section: Mapping[str, Any]
    ) -> bool:
        if kind == _type(MULTIPLE_CHOICE):
            mc_section = self.config.section(CONFIG, "multiple_choice")
            options = {
                match.group(1): match.group(2).strip()
                for match in re.finditer(str(mc_section["option"]), body)
            }
            for letter, text in options.items():
                if _flat(answer_val) == _flat(f"{letter}) {text}"):
                    return False
        elif kind == _type(MATCHING):
            match_section = self.config.section(CONFIG, "matching")
            choices_line = re.search(str(match_section["choices"]), body)
            if choices_line is not None:
                choices = {
                    _flat(choice)
                    for choice in choices_line.group(1).split(
                        str(match_section["choice_separator"])
                    )
                    if _flat(choice)
                }
                pair_sep = str(match_section["pair_separator"])
                arrow = str(match_section["pair"])
                pairs = [p.strip() for p in answer_val.split(pair_sep) if p.strip()]
                if pairs and all(
                    arrow in p and _flat(p.split(arrow, 1)[1]) in choices for p in pairs
                ):
                    return False
        elif kind == _type(SEQUENCING):
            seq_section = self.config.section(CONFIG, "sequencing")
            shown = {_flat(step) for step in re.findall(str(seq_section["step"]), body) if _flat(step)}
            sep = str(seq_section["key_separator"])
            if shown and sep in answer_val:
                raw_keyed = [_flat(step) for step in answer_val.split(sep) if _flat(step)]
                if len(raw_keyed) == len(shown) and set(raw_keyed) == shown:
                    return False
        return bool(re.search(str(section["appended_explanation_pattern"]), answer_val))

    def _headings(self, where: str, body: str) -> list[GateFinding]:
        section, source = self._sourced("headings")
        if re.search(str(section["forbidden_pattern"]), body):
            return [
                GateFinding(
                    code="heading_too_deep",
                    message=f"{where} uses {section['says']}; labels are Heading 3 at the deepest",
                    severity=SEVERITY_ERROR,
                    sentinel=QUIZ_BANK_BLOCK,
                    hint=_cite(source),
                )
            ]
        return []

    def _item_text(self, where: str, body: str) -> list[GateFinding]:
        section, source = self._sourced("item_text")
        if re.search(str(section["forbidden_prefix"]), body):
            return [
                GateFinding(
                    code="question_prefix",
                    message=(
                        f"{where} prefixes its question with `Question:`; "
                        "the question text is the item"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=QUIZ_BANK_BLOCK,
                    hint=_cite(source),
                )
            ]
        return []

    def _patterned(self, where: str, body: str, key: str, code: str) -> list[GateFinding]:
        section, source = self._sourced(key)
        findings: list[GateFinding] = []
        for pattern, meta in compile_patterns(section["patterns"], where=f"lesson_quiz.yaml:{key}"):
            match = pattern.search(body)
            if match:
                findings.append(
                    GateFinding(
                        code=f"quiz_{code}",
                        message=(
                            f"{where} carries {meta.get('says', 'forbidden output')}: "
                            f"{_quote(match.group(0))}"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=QUIZ_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
        return findings

    def _explanation(self, where: str, answer: str, explanation: str) -> list[GateFinding]:
        section, source = self._sourced("explanations")
        if not explanation:
            return []
        findings: list[GateFinding] = []
        for pattern, meta in compile_patterns(
            section["generic"], where="lesson_quiz.yaml:explanations"
        ):
            if pattern.search(explanation):
                findings.append(
                    GateFinding(
                        code="explanation_generic",
                        message=(
                            f"{where} explains with generic validation language "
                            f"({meta.get('says', 'a named phrase')}) instead of reteaching the concept"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=QUIZ_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
        if section.get("forbid_answer_echo") and answer and _flat(explanation) == _flat(answer):
            findings.append(
                GateFinding(
                    code="explanation_repeats_answer",
                    message=f"{where} explains by repeating its answer: {_quote(explanation)}",
                    severity=SEVERITY_ERROR,
                    sentinel=QUIZ_BANK_BLOCK,
                    hint=_cite(source),
                )
            )
        return findings

    # ---- per-type shapes -------------------------------------------------
    def _multiple_choice(self, where: str, body: str, answer: str) -> tuple[str, list[GateFinding]]:
        section, source = self._sourced("multiple_choice")
        letters = [str(letter) for letter in section["letters"]]
        options = {
            match.group(1): match.group(2).strip()
            for match in re.finditer(str(section["option"]), body)
        }
        findings: list[GateFinding] = []
        for pattern, meta in compile_patterns(
            section["forbidden"], where="lesson_quiz.yaml:multiple_choice"
        ):
            match = pattern.search(body)
            if match:
                findings.append(
                    GateFinding(
                        code="mc_option_style",
                        message=(
                            f"{where} writes its options with {meta.get('says', 'the wrong style')}: "
                            f"{_quote(match.group(0))}"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=QUIZ_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
        if sorted(options) != letters:
            findings.append(
                GateFinding(
                    code="mc_option_count",
                    message=(
                        f"{where} offers options {sorted(options) or '(none)'}; Multiple Choice "
                        f"takes exactly {letters}"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=QUIZ_BANK_BLOCK,
                    hint=_cite(source),
                )
            )
            return "", findings
        if not answer:
            return "", findings
        chosen = ""
        for letter, text in options.items():
            if _flat(answer).startswith(f"{letter})") or _flat(answer).startswith(f"{letter} )"):
                chosen = letter
                if _flat(text) not in _flat(answer):
                    findings.append(
                        GateFinding(
                            code="mc_answer_text",
                            message=(
                                f"{where} answers {letter}) but does not repeat that option's "
                                f"exact text ({_quote(text)})"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=QUIZ_BANK_BLOCK,
                            hint=_cite(source),
                        )
                    )
                break
        if not chosen:
            findings.append(
                GateFinding(
                    code="mc_answer_letter",
                    message=(
                        f"{where} does not open its Answer with the option letter: {_quote(answer)}"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=QUIZ_BANK_BLOCK,
                    hint=_cite(source),
                )
            )
        return chosen, findings

    def _randomised(self, letters: Sequence[str]) -> list[GateFinding]:
        """Every Multiple Choice answer on the same letter is not randomised."""
        section, source = self._sourced("multiple_choice")
        min_items = int(section.get("min_items_for_variety", 3))
        if len(letters) >= min_items and len(set(letters)) == 1:
            return [
                GateFinding(
                    code="mc_answer_position",
                    message=(
                        f"all {len(letters)} Multiple Choice answers are option "
                        f"{letters[0]}); the correct answer's position is randomised"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=QUIZ_BANK_BLOCK,
                    hint=_cite(source),
                )
            ]
        return []

    def _matching(self, where: str, body: str, answer: str) -> list[GateFinding]:
        section, source = self._sourced("matching")
        prompts = re.findall(str(section["prompt"]), body)
        choices_line = re.search(str(section["choices"]), body)
        findings: list[GateFinding] = []
        if not int(section["pairs_min"]) <= len(prompts) <= int(section["pairs_max"]):
            findings.append(
                GateFinding(
                    code="matching_prompts",
                    message=(
                        f"{where} lists {len(prompts)} prompt(s) ending in "
                        f"'{section['pair']} ?'; Matching takes "
                        f"{section['pairs_min']}-{section['pairs_max']} pairs"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=QUIZ_BANK_BLOCK,
                    hint=_cite(source),
                )
            )
        if choices_line is None:
            findings.append(
                GateFinding(
                    code="matching_choices_missing",
                    message=f"{where} has no bold `Choices:` line",
                    severity=SEVERITY_ERROR,
                    sentinel=QUIZ_BANK_BLOCK,
                    hint=_cite(source),
                )
            )
            return findings
        choices = [
            _flat(choice)
            for choice in choices_line.group(1).split(str(section["choice_separator"]))
            if _flat(choice)
        ]
        for pair in str(answer).split(str(section["pair_separator"])):
            if not pair.strip():
                continue
            if str(section["pair"]) not in pair:
                findings.append(
                    GateFinding(
                        code="matching_pair",
                        message=(
                            f"{where} answers {_quote(pair)} without pairing it with "
                            f"'{section['pair']}'"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=QUIZ_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
                continue
            rhs = pair.split(str(section["pair"]), 1)[1]
            exact_value = _flat(rhs)
            if exact_value in choices:
                continue
            # Strip any appended em-dash text so `answer_appended_explanation` is
            # reported cleanly without manufacturing a second choice mismatch.
            value = _flat(re.split(r"[ \t]*[—–][ \t]+|[ \t]+--[ \t]+", rhs, maxsplit=1)[0])
            if value not in choices:
                findings.append(
                    GateFinding(
                        code="matching_answer_not_offered",
                        message=(
                            f"{where} answers with {exact_value!r}, which does not appear "
                            f"exactly in its Choices line ({choices})"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=QUIZ_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
        return findings

    def _sequencing(self, where: str, body: str, answer: str) -> list[GateFinding]:
        section, source = self._sourced("sequencing")
        shown = [_flat(step) for step in re.findall(str(section["step"]), body) if _flat(step)]
        sep = str(section["key_separator"])
        findings: list[GateFinding] = []
        if not int(section["steps_min"]) <= len(shown) <= int(section["steps_max"]):
            findings.append(
                GateFinding(
                    code="sequencing_steps",
                    message=(
                        f"{where} shows {len(shown)} step(s); Sequencing takes "
                        f"{section['steps_min']}-{section['steps_max']}"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=QUIZ_BANK_BLOCK,
                    hint=_cite(source),
                )
            )
        if not answer:
            return findings
        raw_steps = [_flat(step) for step in str(answer).split(sep) if _flat(step)]
        if sep in str(answer) and shown and set(raw_steps) == set(shown):
            keyed = raw_steps
        else:
            clean_answer = re.split(r"[ \t]*[—–][ \t]+|[ \t]+--[ \t]+", str(answer), maxsplit=1)[0]
            if sep not in clean_answer:
                findings.append(
                    GateFinding(
                        code="sequencing_arrow",
                        message=(
                            f"{where} does not join its Sequencing Answer steps with `{sep}`: "
                            f"{_quote(answer)}"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=QUIZ_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
                return findings
            keyed = [_flat(step) for step in clean_answer.split(sep) if _flat(step)]
        if shown and keyed and shown == keyed:
            findings.append(
                GateFinding(
                    code="sequencing_not_scrambled",
                    message=(
                        f"{where} displays its steps in the keyed order, so there is nothing to "
                        "sequence"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=QUIZ_BANK_BLOCK,
                    hint=_cite(source),
                )
            )
        return findings

    def _forbidden_sections(self, ctx: GateContext, decoded_bank: Any) -> list[GateFinding]:
        section, source = self._sourced("forbidden_question_types")
        patterns = compile_patterns(
            section["section_patterns"], where="lesson_quiz.yaml:forbidden_question_types"
        )
        candidates: list[str] = [ctx.raw_output]
        if isinstance(decoded_bank, Mapping):
            headings = decoded_bank.get("section_headings")
            if isinstance(headings, list):
                candidates.extend(str(h) for h in headings)
        for text in candidates:
            for pattern, meta in patterns:
                found = pattern.search(text)
                if found is not None:
                    return [
                        GateFinding(
                            code="forbidden_question_type",
                            message=(
                                f"quiz carries {meta.get('says', 'Fill in the Blank')}: "
                                f"{_quote(found.group(0))}; Fill in the Blank is forbidden"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=QUIZ_BANK_BLOCK,
                            hint=_cite(source),
                        )
                    ]
        return []

    def _section_headings(
        self,
        ctx: GateContext,
        decoded_bank: Any,
        items: Sequence[Mapping[str, Any]],
        fields: Mapping[str, Any],
    ) -> list[GateFinding]:
        """Enforce ``### <Question Type>`` Heading 3 subheaders (`QuizAuthoringParser`)."""
        section, source = self._sourced("headings")
        allowed_types = [
            str(name) for name in self.config.section(CONFIG, "distribution")["type_order"]
        ]
        known_labels = {_type(name): name for name in allowed_types}
        band_label = str(self.config.section(CONFIG, "band")["label"])
        known_with_band = {**known_labels, _type(band_label): band_label}

        present_types: list[str] = []
        for item in items:
            kind = _type(item.get(str(fields["type"])))
            if kind in known_labels and kind not in present_types:
                present_types.append(kind)

        findings: list[GateFinding] = []
        bank_h3_types: set[str] = set()

        # 1. Check item bodies (and optional per-item `section_heading`) for H3 subheaders
        #    and unheaded plain/bold/wrong-level section labels.
        for item in items:
            where = f"item {item.get('id', '?')!r}"
            body = str(item.get(str(fields["body"])) or "")
            item_heading = item.get("section_heading")
            if item_heading is not None:
                h3_item = _H3_HEADING_RE.match(str(item_heading))
                if h3_item is None or "*" in h3_item.group("title"):
                    findings.append(
                        GateFinding(
                            code="unheaded_question_section",
                            message=(
                                f"{where} carries non-H3 `section_heading` {item_heading!r}; "
                                "use `### <Question Type>`"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=QUIZ_BANK_BLOCK,
                            hint=_cite(source),
                        )
                    )
                else:
                    norm_item_h3 = _type(h3_item.group("title"))
                    if norm_item_h3 in known_labels:
                        bank_h3_types.add(norm_item_h3)
            for line in body.splitlines():
                h3_body = _H3_HEADING_RE.match(line)
                if h3_body is not None:
                    if "*" in h3_body.group("title"):
                        findings.append(
                            GateFinding(
                                code="unheaded_question_section",
                                message=(
                                    f"{where} wraps its Heading 3 section label in emphasis "
                                    f"({line.strip()!r}); write plain `### <Question Type>`"
                                ),
                                severity=SEVERITY_ERROR,
                                sentinel=QUIZ_BANK_BLOCK,
                                hint=_cite(source),
                            )
                        )
                    else:
                        norm_body_h3 = _type(h3_body.group("title"))
                        if norm_body_h3 in known_labels:
                            bank_h3_types.add(norm_body_h3)
                    continue
                bad = self._unheaded_label_line(line, known_with_band)
                if bad is not None:
                    findings.append(
                        GateFinding(
                            code="unheaded_question_section",
                            message=(
                                f"{where} writes section label {line.strip()!r} instead of "
                                f"`### {bad}`; LMS quiz parser requires Heading 3 subheaders"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=QUIZ_BANK_BLOCK,
                            hint=_cite(source),
                        )
                    )

        # 2. Check rendered markdown quiz page when present in raw_output
        rendered_h3_types: set[str] = set()
        if _QUIZ_PAGE_MARKER_RE.search(ctx.raw_output):
            seen_type_h3 = False
            for line in ctx.raw_output.splitlines():
                h3 = _H3_HEADING_RE.match(line)
                if h3 is not None:
                    clean_title = h3.group("title").strip("*").strip()
                    norm_title = _type(clean_title)
                    if "*" in h3.group("title"):
                        findings.append(
                            GateFinding(
                                code="unheaded_question_section",
                                message=(
                                    f"section heading {line.strip()!r} wraps the Heading 3 title "
                                    "in emphasis; write plain `### <Question Type>`"
                                ),
                                severity=SEVERITY_ERROR,
                                sentinel=QUIZ_BANK_BLOCK,
                                hint=_cite(source),
                            )
                        )
                    elif norm_title in known_labels:
                        seen_type_h3 = True
                        rendered_h3_types.add(norm_title)
                    continue

                bad = self._unheaded_label_line(line, known_with_band)
                if bad is not None:
                    findings.append(
                        GateFinding(
                            code="unheaded_question_section",
                            message=(
                                f"quiz writes {line.strip()!r} instead of `### {bad}`; "
                                "LMS quiz parser requires `### <Question Type>` Heading 3 subheaders"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=QUIZ_BANK_BLOCK,
                            hint=_cite(source),
                        )
                    )
                    continue

                if _NUMBERED_ITEM_RE.match(line) and not seen_type_h3:
                    findings.append(
                        GateFinding(
                            code="unheaded_question_section",
                            message=(
                                f"question {_quote(line)} appears with no preceding "
                                "`### <Question Type>` Heading 3 subheader"
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=QUIZ_BANK_BLOCK,
                            hint=_cite(source),
                        )
                    )
                    break

        # 3. Check JSON bank's declared `section_headings` (or fallback to body / rendered H3s)
        field_name = str(section["section_headings_field"])
        if isinstance(decoded_bank, Mapping) and field_name in decoded_bank:
            raw_headings = decoded_bank.get(field_name)
            if not isinstance(raw_headings, list):
                findings.append(
                    GateFinding(
                        code="unheaded_question_section",
                        message=(
                            f"`{field_name}` must be a list of `### <Question Type>` Heading 3 "
                            "subheaders"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=QUIZ_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )
            else:
                for entry in raw_headings:
                    text = str(entry or "")
                    h3 = _H3_HEADING_RE.match(text)
                    if h3 is None or "*" in h3.group("title"):
                        findings.append(
                            GateFinding(
                                code="unheaded_question_section",
                                message=(
                                    f"quiz section subheader {text!r} is not a `### <Question Type>` "
                                    "Heading 3; plain or bold paragraph subheaders break LMS quiz import"
                                ),
                                severity=SEVERITY_ERROR,
                                sentinel=QUIZ_BANK_BLOCK,
                                hint=_cite(source),
                            )
                        )
                        continue
                    norm_title = _type(h3.group("title"))
                    if norm_title in known_labels:
                        bank_h3_types.add(norm_title)

            band_h3 = decoded_bank.get("band_heading")
            if band_h3 is not None and str(band_h3).strip() != str(section["band_heading"]):
                findings.append(
                    GateFinding(
                        code="unheaded_question_section",
                        message=(
                            f"quiz band subheader {band_h3!r} must be `{section['band_heading']}` "
                            "(Heading 3)"
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=QUIZ_BANK_BLOCK,
                        hint=_cite(source),
                    )
                )

        covered = bank_h3_types | rendered_h3_types
        missing_types = [known_labels[k] for k in present_types if k not in covered]
        if missing_types and not any(f.code == "unheaded_question_section" for f in findings):
            findings.append(
                GateFinding(
                    code="unheaded_question_section",
                    message=(
                        f"quiz is missing `### <Question Type>` Heading 3 subheader(s) for "
                        f"{missing_types}; declare them in top-level `{field_name}` "
                        '(e.g. `["### True / False", ...]`) or include `### <Question Type>` '
                        "Heading 3 lines inside item `body`"
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=QUIZ_BANK_BLOCK,
                    hint=_cite(source),
                )
            )

        return findings

    @staticmethod
    def _unheaded_label_line(line: str, known: Mapping[str, str]) -> str | None:
        stripped = line.strip()
        if not stripped or _H3_HEADING_RE.match(line):
            return None
        unwrapped = re.sub(r"^(?:#{1,2}|#{4,6})\s+", "", stripped)
        unwrapped = unwrapped.strip("*_ ").strip()
        norm = _type(unwrapped)
        return known.get(norm)

    # ---- the assembled page, when this stage wrote one -------------------
    def _page_headings(self, ctx: GateContext) -> list[GateFinding]:
        """The quiz page's own headings, checked only if this output renders one."""
        section, source = self._sourced("headings")
        text = ctx.raw_output
        heading = str(section["quiz_heading"])
        if heading not in text:
            return []
        lines = [line.strip() for line in text.splitlines()]
        for index, line in enumerate(lines):
            if line.startswith(heading):
                following = [row for row in lines[index + 1 :] if row]
                if following and following[0].replace("*", "").startswith(
                    str(section["blueprint"])
                ):
                    return []
        return [
            GateFinding(
                code="quiz_blueprint_line",
                message=(
                    f"the `{heading}` heading is not followed directly by a "
                    f"`{section['blueprint']} [2|3]` line"
                ),
                severity=SEVERITY_ERROR,
                sentinel=QUIZ_BANK_BLOCK,
                hint=_cite(source),
            )
        ]
