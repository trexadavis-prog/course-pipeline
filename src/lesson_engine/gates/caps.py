"""Hard caps, enforced in code.

    "Hard caps enforced in code: word budgets, signature-phrase counts,
     singular address in recorded scripts, no 'welcome back' in a unit's first
     lesson."  -- CLAUDE.md, non-negotiables

All four are here, plus the three the ID feedback corpus states in the same
register (the ~25-word Academic Concept / Faith Connection cap, the banned
phrase scan, and the BC/AD convention).

Every finding quotes the offending text AND the exact cap, because the
ladder feeds failure messages back verbatim into a repair retry. A message
that says "over the word budget" gives a repair nothing to act on; one that
says "video #2 is 1,043 words, cap 1,000, cut 43" gives it the whole job.

Two caps need an input the artifact alone does not carry, and neither is
guessed at:

* **The word budget** is per phase, and the phase comes from the lesson.
* **"No welcome back in a unit's first lesson"** needs to know whether this
  lesson is first. The job file does not record lesson position (see the PR
  description -- that is a gap in A's schema, not something this gate invents
  a field for), so the question is answered from the ledger, which IS the
  unit's system of record: a unit with no committed rows from any other
  lesson has no earlier lesson. When the ledger cannot answer, the gate says
  so as an error rather than assuming the cap does not apply.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from typing import Any, ClassVar

from .artifact import LessonArtifact, count_words
from .blockread import quoted
from .configs import GateConfig, SourceRef, load_gate_config
from .protocol import SEVERITY_ERROR, SEVERITY_WARNING, GateContext, GateFinding, GateVerdict

GATE_ID = "hard_caps"


def _quote(text: str, limit: int = 120) -> str:
    """Evidence for a finding. 120 characters is this gate's limit, not a shared one."""
    return quoted(text, limit)


def _word_boundary(term: str) -> re.Pattern[str]:
    """A case-insensitive whole-phrase matcher.

    Whole-phrase, not substring: banning "class" must not fire on "classic",
    and banning "CE" must not fire on every word containing those letters.
    """
    escaped = r"\s+".join(re.escape(part) for part in term.split())
    return re.compile(rf"(?<!\w){escaped}(?!\w)", re.IGNORECASE)


# Punctuation that sets a noun phrase off from the sentence around it. A
# vocative is bounded by one of these (or the line edge) on BOTH sides.
_SET_OFF_BEFORE = r",;:\u2014\u2013"
_SET_OFF_AFTER = r",.;:!?\u2014\u2013"


def _vocative_boundary(term: str) -> re.Pattern[str]:
    """A matcher for a term used to ADDRESS someone, not to name one.

    Some caps ban a word only as a term of address. "Never address the viewer
    as 'friend'" is not a ban on the noun: "Have you ever stuck up for a
    friend?" is the sentence the rule wants, and :func:`_word_boundary` would
    reject it. The difference in English is punctuation -- a vocative is set
    off from its sentence ("Right, friend?", "Friend, look at this") while the
    noun is not ("your friend", "a friend").

    So the term must sit between a separator or the line edge on each side.
    This under-matches an unpunctuated vocative ("hello my friend"); a cap
    that needs those bans the whole phrase as a plain term instead.
    """
    escaped = r"\s+".join(re.escape(part) for part in term.split())
    return re.compile(
        rf"(?:^|[{_SET_OFF_BEFORE}])\s*{escaped}(?!\w)\s*(?=$|[{_SET_OFF_AFTER}])",
        re.IGNORECASE,
    )


class HardCapGate:
    """Every hard cap, in one gate.

    One gate id rather than seven: the caps share an artifact traversal, they
    are all sourced from the same config file, and a registry row that wants
    one of them wants all of them -- there is no lesson where the word budget
    applies but the banned-phrase scan does not.
    """

    gate_id = GATE_ID

    def __init__(self, *, config: GateConfig | None = None):
        self.config = config or load_gate_config()

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        from .protocol import resolve_phase

        phase = resolve_phase(ctx)
        artifact = LessonArtifact(ctx.blocks, config=self.config, raw_output=ctx.raw_output)
        findings: list[GateFinding] = []
        metadata: dict[str, Any] = {"phase": phase}

        findings.extend(self._word_budget(artifact, phase, metadata))
        findings.extend(self._field_caps(artifact))
        findings.extend(self._banned_phrases(artifact))
        findings.extend(self._singular_address(artifact, phase))
        findings.extend(self._signature_phrases(artifact))
        findings.extend(self._first_lesson_opener(ctx, artifact, metadata))
        findings.extend(self._era_convention(artifact))
        findings.extend(self._reason_relate_ending(artifact))
        findings.extend(self._overhead_camera(artifact))

        return GateVerdict.from_findings(
            self.gate_id, findings, attempt=ctx.attempt, metadata=metadata
        )

    # ---- helpers ---------------------------------------------------------
    def _sourced(self, key: str) -> tuple[dict[str, Any], SourceRef]:
        return self.config.sourced("hard_caps", key)

    def _role_lines(self, artifact: LessonArtifact, roles: Iterable[str]) -> list[tuple[str, str]]:
        """(role, line) pairs for the roles a cap applies to.

        A cap declares its roles rather than scanning everything: the singular
        address rule governs recorded scripts, where the teacher speaks to one
        viewer. Teacher modules address a teacher and legitimately say "your
        students". Applying the cap there would manufacture violations the
        source does not state.
        """
        pairs: list[tuple[str, str]] = []
        for role in roles:
            for line in artifact.role_text(role).splitlines():
                if line.strip():
                    pairs.append((role, line))
        return pairs

    def _scan(
        self,
        artifact: LessonArtifact,
        section: Mapping[str, Any],
        source: SourceRef,
        terms: Iterable[str],
        *,
        code: str,
        label: str,
        severity: str = SEVERITY_ERROR,
        matcher: Callable[[str], re.Pattern[str]] = _word_boundary,
    ) -> list[GateFinding]:
        roles = section.get("applies_to_blocks") or []
        findings: list[GateFinding] = []
        for term in terms:
            pattern = matcher(str(term))
            for role, line in self._role_lines(artifact, roles):
                if pattern.search(line):
                    findings.append(
                        GateFinding(
                            code=code,
                            message=(f"{label} {str(term)!r} appears in {role}: {_quote(line)}"),
                            severity=severity,
                            hint=f'{source.cite()} says: "{source.quote}"',
                        )
                    )
        return findings

    # ---- the caps --------------------------------------------------------
    def _word_budget(
        self, artifact: LessonArtifact, phase: str, metadata: dict[str, Any]
    ) -> list[GateFinding]:
        section, source = self._sourced("word_budgets")
        phases = section.get("phases") or {}
        budget = phases.get(phase)
        if not isinstance(budget, Mapping):
            metadata["word_budget"] = {"phase": phase, "declared": False}
            return [
                GateFinding(
                    code="no_word_budget_for_phase",
                    message=(
                        f"no Learn It word budget is declared for phase {phase!r}; "
                        f"hard_caps.yaml declares {sorted(phases)}. The script "
                        "cannot ship against a budget that does not exist."
                    ),
                    hint=f'{source.cite()} says: "{source.quote}"',
                )
            ]

        videos = artifact.videos()
        total = sum(v.counted_words for v in videos)
        low, high = int(budget["min_words"]), int(budget["max_words"])
        hard_max = budget.get("hard_max")
        metadata["word_budget"] = {
            "phase": phase,
            "total": total,
            "band": [low, high],
            "hard_max": hard_max,
            "per_video": {v.number or "?": v.counted_words for v in videos},
            "excluded_lines": sum(len(v.excluded_lines) for v in videos),
        }
        if not videos:
            return []

        ceiling = int(hard_max) if hard_max is not None else high
        if total > ceiling:
            return [
                GateFinding(
                    code="word_budget_exceeded",
                    message=(
                        f"Learn It scripts total {total} words against the phase "
                        f"{phase} cap of {ceiling} -- {total - ceiling} words over. "
                        f"Target band is {low}-{high}. Per video: "
                        f"{metadata['word_budget']['per_video']}. "
                        "Prop-prep lines, camera notes, and visitor suggestions "
                        "are excluded from this count, as the spec requires."
                    ),
                    hint=f'{source.cite()} says: "{budget.get("quote", source.quote)}"',
                )
            ]
        if total < low:
            return [
                GateFinding(
                    code="word_budget_under",
                    message=(
                        f"Learn It scripts total {total} words, {low - total} under "
                        f"the phase {phase} band of {low}-{high}. Per video: "
                        f"{metadata['word_budget']['per_video']}."
                    ),
                    hint=f'{source.cite()} says: "{budget.get("quote", source.quote)}"',
                )
            ]
        return []

    def _field_caps(self, artifact: LessonArtifact) -> list[GateFinding]:
        section, source = self._sourced("field_word_caps")
        findings: list[GateFinding] = []
        for entry in section.get("fields") or ():
            label = str(entry.get("field"))
            cap = int(entry.get("max_words"))
            for value in artifact.field_values(label):
                if not value:
                    continue
                words = count_words(value)
                if words > cap:
                    findings.append(
                        GateFinding(
                            code="field_word_cap_exceeded",
                            message=(
                                f"{label} is {words} words against a hard cap of "
                                f"{cap} -- {words - cap} over: {_quote(value)}"
                            ),
                            hint=f'{source.cite()} says: "{source.quote}"',
                        )
                    )
        return findings

    def _banned_phrases(self, artifact: LessonArtifact) -> list[GateFinding]:
        section, source = self._sourced("banned_phrases")
        return self._scan(
            artifact,
            section,
            source,
            section.get("phrases") or (),
            code="banned_phrase",
            label="banned phrase",
        )

    def _singular_address(self, artifact: LessonArtifact, phase: str) -> list[GateFinding]:
        """Two scans, because the config states two different bans.

        ``forbidden_terms`` are banned outright -- "you guys" is wrong wherever
        it lands. ``vocative_terms`` are banned only as a term of address: the
        Phase 3 quote is "never ADDRESS the viewer as 'my friend' or 'friend'",
        and scanning the bare noun rejected "Have you ever stuck up for a
        friend?" in an approved script. See
        docs/followup-good-script-fails-hard-caps.md.
        """
        section, source = self._sourced("singular_address")
        terms = list(section.get("forbidden_terms") or ())
        vocatives: list[str] = []
        extra = (section.get("phase_additional") or {}).get(phase)
        if isinstance(extra, Mapping):
            terms.extend(str(t) for t in extra.get("terms") or ())
            vocatives.extend(str(t) for t in extra.get("vocative_terms") or ())
        findings = self._scan(
            artifact,
            section,
            source,
            terms,
            code="plural_address",
            label="plural-audience term",
        )
        findings.extend(
            self._scan(
                artifact,
                section,
                source,
                vocatives,
                code="plural_address",
                label="term of address",
                matcher=_vocative_boundary,
            )
        )
        return findings

    def _signature_phrases(self, artifact: LessonArtifact) -> list[GateFinding]:
        """A cap on repetition, not on presence.

        The cleanup spec's repair for these lines is to VARY them, so a single
        use is fine and the cap is on how many times one lesson may reuse the
        same ritual phrasing.
        """
        section, source = self._sourced("signature_phrases")
        cap = int(section.get("max_occurrences_per_lesson", 1))
        roles = section.get("applies_to_blocks") or []
        text = "\n".join(artifact.role_text(role) for role in roles)

        findings: list[GateFinding] = []
        for phrase in section.get("phrases") or ():
            pattern = _word_boundary(str(phrase))
            hits = pattern.findall(text)
            if len(hits) > cap:
                lines = [line.strip() for line in text.splitlines() if pattern.search(line)]
                findings.append(
                    GateFinding(
                        code="signature_phrase_overused",
                        message=(
                            f"signature phrase {str(phrase)!r} is used {len(hits)} "
                            f"times against a cap of {cap} per lesson; first two: "
                            f"{_quote(lines[0]) if lines else ''}"
                            + (f", {_quote(lines[1])}" if len(lines) > 1 else "")
                        ),
                        hint=f'{source.cite()} says: "{source.quote}"',
                    )
                )
        return findings

    def _first_lesson_opener(
        self, ctx: GateContext, artifact: LessonArtifact, metadata: dict[str, Any]
    ) -> list[GateFinding]:
        section, source = self._sourced("first_lesson_opener")
        lesson = getattr(ctx.job, "lesson", None)
        unit = str(getattr(lesson, "unit", "") or "")
        lesson_id = str(getattr(lesson, "lesson_id", "") or "")

        if ctx.ledger is None:
            metadata["first_in_unit"] = "unknown: no ledger"
            return [
                GateFinding(
                    code="first_lesson_undetermined",
                    message=(
                        "whether this is the unit's first lesson cannot be "
                        "determined: no ledger is available to this gate, and the "
                        "job file records no lesson position. The cap is not "
                        "silently skipped."
                    ),
                    hint=(
                        "run this gate with a ledger reader, or add lesson "
                        "position to the job schema"
                    ),
                )
            ]

        try:
            rows = ctx.ledger.search(unit)
        except Exception as exc:  # pragma: no cover - defensive
            metadata["first_in_unit"] = f"unknown: {exc}"
            return [
                GateFinding(
                    code="first_lesson_undetermined",
                    message=f"the unit ledger could not be read: {exc}",
                )
            ]

        earlier = {row.lesson_id for row in rows if row.lesson_id and row.lesson_id != lesson_id}
        first = not earlier
        metadata["first_in_unit"] = {
            "value": first,
            "derived_from": "unit ledger",
            "other_lessons_seen": sorted(earlier),
        }
        if not first:
            return []
        return self._scan(
            artifact,
            section,
            source,
            section.get("forbidden_openers") or (),
            code="first_lesson_welcome_back",
            label=f"opener banned in a unit's first lesson ({unit!r})",
        )

    def _era_convention(self, artifact: LessonArtifact) -> list[GateFinding]:
        section, source = self._sourced("era_convention")
        replacements = section.get("replacements") or {}
        findings: list[GateFinding] = []
        for token in section.get("forbidden_tokens") or ():
            # Case-sensitive: "CE" is an era marker, "ce" inside a word is not,
            # and _word_boundary alone would still match a lowercase run.
            pattern = re.compile(rf"(?<!\w){re.escape(str(token))}(?!\w)")
            for line in artifact.all_text().splitlines():
                if pattern.search(line):
                    findings.append(
                        GateFinding(
                            code="era_convention",
                            message=(
                                f"{str(token)!r} appears in {_quote(line)}; the unit "
                                f"convention writes {replacements.get(str(token), '')!r}"
                            ),
                            hint=f'{source.cite()} says: "{source.quote}"',
                        )
                    )
        return findings

    #: What a hand-off finding calls each scanned close, and what that close
    #: owes instead. ID-22 is written about Reason & Relate; the ID extended
    #: the ban to the last recorded Learn It video on 21 Sep 2026, and a
    #: Learn It hit must not be reported as a Reason & Relate one.
    _ENDING_ROLES: ClassVar[dict[str, tuple[str, str]]] = {
        "become_reason_and_relate": (
            "the Reason & Relate close",
            "The final beat must land on the faith connection.",
        ),
        "learn_it_scripts": (
            "the last recorded Learn It video",
            "The recorded script may not hand the moment off to upcoming academic content.",
        ),
    }

    def _reason_relate_ending(self, artifact: LessonArtifact) -> list[GateFinding]:
        section, source = self._sourced("reason_and_relate_ending")
        tail = int(section.get("forbidden_in_final_lines", 3))
        findings: list[GateFinding] = []
        for role in section.get("applies_to_blocks") or ():
            label, requirement = self._ENDING_ROLES.get(str(role), (f"the {role} close", ""))
            lines = [line for line in artifact.role_text(role).splitlines() if line.strip()]
            for line in lines[-tail:]:
                for phrase in section.get("forbidden_phrases") or ():
                    if _word_boundary(str(phrase)).search(line):
                        findings.append(
                            GateFinding(
                                code="reason_relate_hands_off",
                                message=(
                                    f"{label} mentions "
                                    f"{str(phrase)!r} in its final {tail} lines: "
                                    f"{_quote(line)}. {requirement}".rstrip()
                                ),
                                hint=f'{source.cite()} says: "{source.quote}"',
                            )
                        )
        return findings

    def _overhead_camera(self, artifact: LessonArtifact) -> list[GateFinding]:
        """Reported, not enforced.

        The Step 1 docs permit the camera note "only when no substitute
        exists", which is a judgment this gate cannot make. So it surfaces the
        note for the ID and does not fail the run over it -- `on_fail: report`
        in the config, matching how C treats the same shape of rule.
        """
        section, source = self._sourced("overhead_camera_note")
        findings: list[GateFinding] = []
        roles = section.get("applies_to_blocks") or []
        for marker in section.get("markers") or ():
            for role, line in self._role_lines(artifact, roles):
                if str(marker).lower() in line.lower():
                    findings.append(
                        GateFinding(
                            code="overhead_camera_note",
                            message=(
                                f"overhead camera note in {role}: {_quote(line)}. "
                                "The studio has no overhead rig; restage the "
                                "demonstration vertically or confirm no "
                                "substitute exists."
                            ),
                            severity=SEVERITY_WARNING,
                            hint=f'{source.cite()} says: "{source.quote}"',
                        )
                    )
        return findings
