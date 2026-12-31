"""Render docs/gate-reconciliation.md from registry/gate_config/gate_map.yaml.

The YAML is the record of decision; the Markdown is its readable form. Run
this after editing the map:

    python scripts/render_gate_reconciliation.py

tests/test_gate_map.py fails when the document and the map disagree, so a
disposition can change only by changing the map and re-rendering.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
MAP = ROOT / "registry" / "gate_config" / "gate_map.yaml"
DOC = ROOT / "docs" / "gate-reconciliation.md"

DISPOSITION_LABEL = {
    "implemented_directly": "Already implemented directly",
    "implemented_under_broader_gate": "Implemented under a broader Python gate",
    "eval_gate_owned": "Judgment / eval-gate-owned",
    "post_write": "Post-write gate",
    "missing": "Missing implementation",
    "not_applicable": "Not applicable",
    "blocked_lms": "Blocked by unavailable LMS functionality",
}
DISPOSITION_ORDER = list(DISPOSITION_LABEL)

GROUP_LABEL = {
    "universal": "Universal (every stage)",
    "outline": "Outline",
    "draft": "Draft",
    "adapt": "Adapt",
    "extract": "Extract",
    "lesson_assessment": "Assess — lesson quiz",
    "unit_assessment": "Assess — unit test",
    "projects": "Projects",
    "prep": "Prep",
    "combine": "Combine",
    "package": "Package",
    "alignment": "Alignment",
    "critic": "Critic (retired 18 Sep 2026)",
}

HEADER = """\
# Gate reconciliation — Notion Gate Registry → Python gate suite

<!-- GENERATED FILE. DO NOT HAND-EDIT. -->
<!-- Source: registry/gate_config/gate_map.yaml. Regenerate with
     `python scripts/render_gate_reconciliation.py`. tests/test_gate_map.py
     fails when this file and the map disagree. -->

**Authority:** the Notion *Gate Registry* page, snapshotted at
`sources/spec-snapshot/pages/c7ee313c-bd8a-4b06-b217-4318205664fb.json`.
Notion wins on *what* a gate requires; this document records *where* each
requirement lives on the Python side, or why it does not yet.

**Rule:** every uppercase gate ID on the Notion page has exactly one row below
with an explicit disposition. `tests/test_gate_map.py` fails the build if the
snapshot gains or loses an ID that the map does not account for, if a mapped
gate or finding code does not exist in the engine, or if a harness reference
does not resolve. No gate disappears silently, and no Notion ID was renamed:
the Python suite keeps its own `snake_case` gate IDs and this map joins the two
vocabularies.

## Dispositions

| Disposition | Meaning | Count |
| --- | --- | --- |
"""

DISPOSITION_MEANING = {
    "implemented_directly": "A dedicated deterministic check exists for this condition. `partial` rows enforce less than the Notion wording; the gap column says what is left.",
    "implemented_under_broader_gate": "A wider Python gate or harness check covers the condition as a side effect of what it already checks.",
    "eval_gate_owned": "Needs a model judgment. A judgment criterion of Eval Gate ALL (ADR 0007, merged there by ADR 0008); `no criterion yet` means the migrated rule set does not carry it and the gap is visible rather than implied.",
    "post_write": "Can only be checked after the emitter writes. Listed so the post-write phase has a checklist; `implemented` says whether the check exists.",
    "missing": "Deterministic, spec-backed, and not built. Every row carries a priority; `blocked_on` names what has to land first.",
    "not_applicable": "Cannot occur in this engine. The row records the applicability predicate, as the Notion page requires.",
    "blocked_lms": "Needs LMS functionality that does not exist yet (CLAUDE.md blockers 1–3).",
}

BUILT_THIS_ROUND = """\
## What this reconciliation added

The map was built against the engine as it stood; the gaps it exposed at
`priority: high` with no `blocked_on` were then closed. Each gate ships with
positive fixtures (a compliant artifact passes) and one negative fixture per
finding code. The stage-shaped gates written against the retired stage set
(completeness, assessment, alignment, adapt, outline, prep, extract and
unit-assessment structure, and the migrated rule gate) were removed with the
Step 0-5 pivot; the 35 Notion IDs they backed were held `missing` and
`blocked_on: step_workflow_snapshot` until the Step 0-5 pages were snapshotted
(21 Sep 2026, #49). All 35 have since been re-read against those pages and
given a final disposition — some already covered by existing gates
(`implemented_directly`/`implemented_under_broader_gate`), some structurally
`not_applicable` under the new pipeline, some `eval_gate_owned` by a real
Eval Gate 2 criterion, some retagged to a narrower `blocked_on`
(`extract_output_contract` or `unit_scope_registry_rows`) matching their
already-tagged siblings, and the rest left `missing` with no `blocked_on`
because they are deterministic, spec-backed, and buildable now (see note 9).

| Python gate / harness | Notion IDs it now backs | Config | Fixtures |
| --- | --- | --- | --- |
| `preflight_spec` + `options.spec_pins` | SPEC_CHAIN_HASH_MATCH, ADAPT_ROUTE_VERIFIED | job file | `tests/test_spec_pins.py` |
| `lesson_engine.fanin.check_roster` | INPUT_VERSION_MATCH, UT_FAN_IN_EXACT, PROJECT_FAN_IN_EXACT, PREP_FAN_IN_EXACT, ALIGN_FAN_IN_EXACT | fan-in coordinator | `tests/test_fanin_roster.py` |
| `expiring_links` | PACKAGE_NO_EXPIRING_LINKS (partial) | `registry/gate_config/links.yaml` | `tests/test_links_gate.py` |

The map itself is `registry/gate_config/gate_map.yaml`; `tests/test_gate_map.py`
is the guard.

"""

JUDGMENT_CALLS = """\
## Judgment calls recorded in the map

These are decisions, not facts. Each is reversible by editing the map and the
gate config it names; none was made silently.

1. **Quiz blueprint = the QUESTION COUNTS BY SCENARIO tables.** The assess specs
   also carry per-section prose (Phase 2 says "no Matching in Section 2"). Where
   prose and tables disagree, the tables win, because they are the only form
   that yields a countable rule. The phase/scenario tables live in
   `assessment.yaml`.
2. **Both quiz output shapes are accepted.** The older shape (sectioned quiz plus a
   separate ANSWER KEY block) and the 18 Aug LMS-ready shape (inline
   `**Answer:**` per item) both pass; a key that disagrees with an inline
   answer is a conflict. Phase registry rows mark `answer_key` as `allow_empty`
   so the retired block is not a failure.
3. **Matching is counted per set, not per pair.** A "Matching" question is one
   item with 4–5 pairs; the blueprint counts items.
4. **Unit-test counts are phase-aware.** Notion's literal 40 applies to Phase 3;
   the phase specs require 20/28/40. Phase 2 was corrected at the source to
   require 8 Matching questions, so its listed type counts now total 28.
5. **`Recommended: Yes` carries forward.** The adapt spec removes the Option A/B
   headers and keeps the recommendation line, so only the headers are an
   unresolved selection.
6. **Capstone lessons are exempt from the teacher-selection rule** (they keep both
   options in REVIEW TALK). There is still no capstone registry row, so the
   exemption is config-only until one exists.
7. **`alignment_report` is contract type `text`, not `json`,** on the phase rows,
   because the Step 9 source describes a Markdown document with fifteen H2
   sections.
8. **Template-token detection is a warning-only regex over bracketed slots** (`[Lesson Title]`,
   `[#]`, `[...]`). Markdown links, checkboxes, footnote markers and sentinel
   markers are excluded; legitimate prose that uses square brackets for a
   title-cased phrase may be a false positive. These findings stay warnings
   until real outline, prep and package runs establish a safe narrower pattern.
9. **The stage-shaped gates were removed, not carried; the 35 IDs they backed
   have now been re-triaged against the snapshotted Step 0-5 pages.**
   `completeness`, `assessment_structure`, `alignment_structure`,
   `adapt_structure`, `outline_skeleton`, `prep_dedup`, `prep_quantities`,
   `extract_integrity`, `unit_assessment_structure`, `copy_exact_skeleton` and
   `migrated_gate_rules` were written against the retired stage set (outline …
   final_sweep). Keeping them unwired would have preserved code that no row
   could run and no Notion page still describes. The 35 Notion IDs they backed
   held `missing` with `blocked_on: step_workflow_snapshot` until the Step 0-5
   pages were snapshotted (21 Sep 2026, #49); each has now been re-read
   against the page that owns its artifact and given a disposition under that
   page's own wording:
   - `OUTLINE_PHASE_SKELETON`, `OUTLINE_LOCKED_IDENTITY_COMPLETE`,
     `DRAFT_RECOMMENDED_ONE_PER_APPLY_IT`, `ADAPT_MEDIA_RANGES_PRESENT`,
     `LQ_SPIRAL_DISTINCT` → `not_applicable`: no Agent 0-5 step still produces
     the artifact or field the retired gate checked.
   - `LQ_PHASE_COUNTS`, `LQ_AUTOGRADABLE`, `LQ_SECTION_BOUNDARIES`,
     `LQ_ANSWER_KEY_SYNC` → `implemented_directly`, already covered by the
     registered `lesson_quiz_distribution`/`lesson_quiz_format` gates built
     against `lesson_quiz.yaml` (itself sourced from `assessment.md`).
   - `LQ_DISTRACTORS_DISTINCT` → `eval_gate_owned` via `eval_gate_2` criterion
     `EG2-C4`, which judges distractor quality by name.
   - `COMBINE_NO_DROPPED_DUPLICATED_BLOCKS` → `implemented_under_broader_gate`
     (partial), covered at the final Agent 5 LMS-write surface by
     `lms_record_page`.
   - `EXTRACT_SEGMENT_CARDINALITY`, `EXTRACT_SOURCE_OUTPUT_SHA_EQUAL` →
     retagged `blocked_on: extract_output_contract`, matching their
     already-tagged extract-group siblings (no extracted-scripts payload
     exists yet).
   - `UT_MATRIX_40_ROWS`, `UT_TYPE_COUNTS`, `UT_ANSWER_KEY_40`,
     `ALIGN_REQUIRED_SECTIONS_15`, `ALIGN_TABLE_ROWS_ORDERED`,
     `ALIGN_KSA_COMPLETE`, `ALIGN_GOAL_SPANS_VALID` → retagged
     `blocked_on: unit_scope_registry_rows`, matching their already-tagged
     unit-assessment/alignment siblings (`registry/steps/base.json`'s
     `_not_built_yet` names "unit-scope tests for Agent 4" directly).
   - The remaining IDs (`DRAFT_EXACT_SKELETON`, `DRAFT_MODULE_CARDINALITY`,
     `DRAFT_SOURCE_LINKS_VERIFIED`, `ADAPT_PLACEHOLDERS_EXACTLY_ONCE`,
     `ADAPT_TEACHER_SELECTION_FINAL`, `ADAPT_INTRO_FIELDS_VALID`,
     `ADAPT_INDEPENDENT_RR_LENGTH`, `ADAPT_PROTECTED_DRAFT_UNCHANGED`,
     `PREP_SOURCE_BIJECTION`, `PREP_QUANTITIES_EXACT`,
     `PREP_WITHIN_LESSON_DEDUP`, `PREP_NO_CROSS_LESSON_DEDUP`,
     `TARGET_SCOPE_PHASE_MATCH`, `REQUIRED_FIELDS_COMPLETE`,
     `NO_COMPLETED_PLACEHOLDERS`) stay `missing` with no `blocked_on`: each
     is deterministic, spec-backed against a named Step 0-5 page section, and
     buildable now. Genuine gate code for them is follow-up work, not part of
     this triage pass.
10. **`spec_pins` are optional for dry runs and required for live emits.** A dry
    run records SHAs for development. The preflight gate refuses a live run
    unless every loaded spec is pinned to its reviewed SHA.
11. **The Step 1 Check pages keep only their judgment half.** That half is
    now the `EGJ-` criteria of `registry/eval_gates/eval_gate_all.yaml`, sourced
    from `specs/skills/critic/P*.md` (ADR 0007 retired the critic that used to
    run them); the deterministic half (`specs/gates/p*.yaml`) went with the
    migrated rule gate. Rule ids of the form P1-G02 in those files name that
    retired half.
12. **MANIFEST_SCHEMA_VALID is `not_applicable`** with a recorded predicate: the
    run manifest is written from typed dataclasses, so there is no free-form
    document to validate. It becomes `missing` if a JSON manifest contract is
    adopted.
13. **Two Notion gates have no locatable spec source**: PROJECT_STEP_TIME_MAX_20
    (no step-time cap appears in the projects specs) and
    COMBINE_MODEL_FIELDS_EXACTLY_THREE (the three fields are not named). Both
    stay `missing` at medium priority with the gap recorded; they need a Notion
    answer, not code.
14. **The map file is `gate_map.yaml`, not `notion_gate_map.yaml`.** The emitter
    guard test forbids the word "notion" anywhere in `src/` outside the
    emitters, and the config loader lives in `src/`.
15. **The outline skeleton counts lettered H2 headings only** (`## A. …` through
    `## F. …`). The scaffold the outline stage writes below the Lesson Summary
    block carries its own headings and those are ignored, so the gate cannot
    see a scaffold defect. Section E names the phase, so a Phase 3 heading on
    a Phase 2 lesson is both a missing and an extra section.
16. **Prep dedup is within-lesson only, and category subsections do not reset
    it.** "Timer" under *Handouts* and "Timer" under *Props* in the same lesson
    is a duplicate; the same item in Lesson 1 and Lesson 2 is not, and the gate
    reports how many such repeats it saw (`cross_lesson_repeats`). That count is
    why PREP_NO_CROSS_LESSON_DEDUP is `implemented_under_broader_gate` and
    `partial`: the behaviour exists, but no unit-scope prep row runs it yet.
17. **Expiring-link detection is a set of URL heuristics** sourced from
    CLAUDE.md's non-negotiable, because no package spec states the rule. AWS
    pre-signed, expiry-token, Azure SAS and workspace file-proxy shapes are
    caught; a time-limited URL with no marker passes. Separately, the Notion
    emitter hard-stops a live import more than 60 minutes after source read.
18. **PREP_QUANTITIES_EXACT uses typed manifests rather than checklist text.**
    Extract emits `prop_manifest`; prep consumes it and emits `prep_manifest`.
    The gate joins records by stable `source_pointer` and compares the string
    `quantity` byte-for-byte, preserving distinctions such as `1 set` vs `1`.
    That same unique-pointer join implements PREP_SOURCE_BIJECTION in both
    directions without trying to infer identity from normalized display text.
19. **`completeness` on the new outline, prep and package rows reports
    legitimate bracketed prose as a warning, not a failure** (see 8). The first
    real run on each stage should be used to narrow the pattern before promoting
    bracketed-token findings back to errors.

"""


def _python_side(entry: dict[str, Any]) -> str:
    via = entry.get("via") or {}
    kind = via.get("kind", "none")
    if kind == "gate":
        codes = via.get("codes") or []
        if codes:
            return f"`{via['gate']}` → " + ", ".join(f"`{c}`" for c in codes)
        return f"`{via['gate']}`"
    if kind in {"harness", "ledger", "parser"}:
        return f"{kind}: `{via.get('ref', '?')}`"
    if kind == "quality_check":
        criteria = via.get("criteria") or []
        if not criteria:
            return "*no criterion yet*"
        gate = via.get("gate", "quality_check_all")
        return f"quality check `{gate}` → " + ", ".join(f"`{c}`" for c in criteria)
    return "—"


def _notes(entry: dict[str, Any]) -> str:
    parts: list[str] = []
    if entry.get("partial"):
        parts.append("**partial**")
    if entry.get("priority"):
        parts.append(f"priority **{entry['priority']}**")
    if entry.get("blocked_on"):
        parts.append(f"blocked on: {entry['blocked_on']}")
    if entry.get("implemented") is not None and entry["disposition"] == "post_write":
        parts.append("implemented" if entry["implemented"] else "not implemented")
    if entry.get("deterministic_support"):
        parts.append(f"deterministic support: {entry['deterministic_support']}")
    for key in ("why", "gap", "predicate", "needs"):
        value = entry.get(key)
        if value and value != "no_criterion":
            parts.append(str(value))
    return " ".join(p.strip() for p in parts).replace("\n", " ").replace("|", "\\|")


def render(mapping: dict[str, Any]) -> str:
    gates = list(mapping["gates"])
    counts = Counter(g["disposition"] for g in gates)
    out = [HEADER]
    for disposition in DISPOSITION_ORDER:
        out.append(f"| `{disposition}` | {DISPOSITION_MEANING[disposition]} | {counts.get(disposition, 0)} |")
    out.append(f"| **Total** | | **{len(gates)}** |")
    out.append("")
    out.append(BUILT_THIS_ROUND)

    out.append("## Missing gates by priority")
    out.append("")
    out.append("Every `missing` row is deterministic and spec-backed. Unblocked high-priority rows are the next build; blocked rows name what must land first.")
    out.append("")
    out.append("| Priority | Gate | Blocked on | Why it is missing |")
    out.append("| --- | --- | --- | --- |")
    rank = {"high": 0, "medium": 1, "low": 2}
    missing = sorted((g for g in gates if g["disposition"] == "missing"), key=lambda g: (rank.get(g.get("priority"), 9), bool(g.get("blocked_on")), g["id"]))
    for g in missing:
        blocked = str(g.get("blocked_on") or "—").replace("|", "\\|")
        why = " ".join(str(g.get("gap") or g.get("why") or "").split()).replace("|", "\\|")
        out.append(f"| {g.get('priority')} | `{g['id']}` | {blocked} | {why} |")
    out.append("")
    out.append(JUDGMENT_CALLS)

    out.append("## Full mapping")
    out.append("")
    out.append("One row per Notion gate ID, grouped as the Gate Registry page groups them. *Python side* names the registered gate and the finding codes it emits, or the harness reference that enforces the condition.")
    out.append("")
    for group, label in GROUP_LABEL.items():
        rows = [g for g in gates if g["group"] == group]
        if not rows:
            continue
        out.append(f"### {label}")
        out.append("")
        out.append("| Notion gate | Disposition | Python side | Notes |")
        out.append("| --- | --- | --- | --- |")
        for g in rows:
            out.append(f"| `{g['id']}` | `{g['disposition']}` | {_python_side(g)} | {_notes(g)} |")
        out.append("")
    unknown = sorted({g["group"] for g in gates} - set(GROUP_LABEL))
    if unknown:
        raise SystemExit(f"gate_map.yaml uses groups the renderer does not know: {unknown}")
    return "\n".join(out).rstrip() + "\n"


def main(argv: list[str]) -> int:
    mapping = yaml.safe_load(MAP.read_text(encoding="utf-8"))
    text = render(mapping)
    if "--check" in argv:
        current = DOC.read_text(encoding="utf-8") if DOC.exists() else ""
        if current != text:
            print(f"{DOC} is out of date; run python scripts/render_gate_reconciliation.py", file=sys.stderr)
            return 1
        return 0
    DOC.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {DOC} ({len(mapping['gates'])} gates)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
