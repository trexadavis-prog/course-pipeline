"""Pre-flight gates: everything checkable before a model call is spent.

    "Pre-flight gates: spec non-empty, input contracts met, ledger reachable.
     A pre-flight failure is a HARD STOP with the reason reported -- zero
     model spend."  -- CLAUDE.md, anatomy of one step

These conform to A's :class:`~lesson_engine.gates.protocol.Gate` protocol
unchanged. A gate evaluated before generation simply has nothing generated to
look at, so it runs against a :class:`GateContext` whose ``raw_output`` is
empty and whose ``blocks`` are empty -- which is exactly how A's own
``CheckpointGate`` is already invoked from ``engine.py``. No protocol change
is needed to run a gate early; what was missing was a place in the runner to
run it, and that is :mod:`lesson_engine.ladder`.

The distinction that matters here: a pre-flight failure is not a repair
candidate. There is nothing to repair -- the stage has produced nothing. It is
a hard stop, and the ladder treats it as one.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any

from ..sentinels import SentinelBlock
from .configs import GateConfig, GateConfigError, SourceRef, load_gate_config
from .protocol import SEVERITY_ERROR, GateContext, GateFinding, GateVerdict

SPEC_GATE_ID = "preflight_spec"
CONTRACT_GATE_ID = "preflight_input_contract"
LEDGER_GATE_ID = "preflight_ledger"
ENTRY_GATE_ID = "preflight_stage_entry"

#: The config naming, per step, what has to be true before that step may run.
ENTRY_CONFIG = "stage_entry"

#: The ids the ladder runs before every model call, in this order. Cheapest
#: and most-likely-to-fail first: a missing spec is both. The per-step entry
#: table runs last because it is the only one that is not universal -- most
#: steps have no table and it returns immediately.
PREFLIGHT_GATE_IDS = (SPEC_GATE_ID, CONTRACT_GATE_ID, LEDGER_GATE_ID, ENTRY_GATE_ID)


class SpecPresenceGate:
    """The stage's spec chain loaded, and none of it empty.

        "Load the real spec in full, every run. Never a summary, memory, or
         paraphrase. If it cannot be loaded, stop -- do not generate."

    A stage generating against an empty spec produces something that looks
    like output and is governed by nothing. That is worse than no output, so
    it is a hard stop rather than a warning.
    """

    gate_id = SPEC_GATE_ID

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        declared = tuple(getattr(ctx, "spec_chain", ()) or getattr(ctx.step, "spec_docs", ()) or ())
        loaded = tuple(ctx.spec_docs or ())
        findings: list[GateFinding] = []

        skill = getattr(ctx.step, "skill", None)
        if skill and not declared:
            findings.append(
                GateFinding(
                    code="skill_chain_empty",
                    message=(
                        f"stage {ctx.step_id!r} routes to skill folder {skill!r}, "
                        "but the folder resolved to an EMPTY spec chain. A stage "
                        "with no law would generate governed by nothing; stop."
                    ),
                )
            )

        if declared and not loaded:
            findings.append(
                GateFinding(
                    code="spec_not_loaded",
                    message=(
                        f"stage {ctx.step_id!r} declares spec docs {list(declared)} "
                        "but none was loaded. Generating without the spec is banned."
                    ),
                )
            )

        loaded_paths = []
        for doc in loaded:
            path = str(getattr(doc, "path", "") or "")
            loaded_paths.append(path)
            text = getattr(doc, "text", None)
            if text is None:
                text = getattr(doc, "content", "")
            if not str(text).strip():
                findings.append(
                    GateFinding(
                        code="spec_empty",
                        message=(
                            f"spec document {path!r} loaded but is empty. An empty "
                            "spec is not a spec; stop rather than generate."
                        ),
                    )
                )

        # SPEC_CHAIN_HASH_MATCH: a pinned spec must load with exactly the pinned
        # digest. Dry runs may leave specs unpinned for development; a live emit
        # is the production boundary and must pin every loaded document.
        pins = dict(
            getattr(ctx.job, "spec_pins", None)
            or getattr(getattr(ctx.job, "options", None), "spec_pins", None)
            or {}
        )
        live_emit = not bool(getattr(getattr(ctx.job, "options", None), "dry_run_emit", True))
        pinned: dict[str, str] = {}
        unpinned: list[str] = []
        for doc in loaded:
            path = str(getattr(doc, "path", "") or "")
            expected = pins.get(path)
            if expected is None:
                unpinned.append(path)
                if live_emit:
                    findings.append(
                        GateFinding(
                            code="spec_pin_missing",
                            message=(
                                f"live emit requires spec document {path!r} to be pinned "
                                "to its reviewed sha256; refusing an unpinned production run"
                            ),
                            hint="add every loaded spec path and reviewed sha256 to options.spec_pins",
                        )
                    )
                continue
            actual = str(getattr(doc, "sha256", "") or "").lower()
            pinned[path] = actual
            if actual != expected.lower():
                findings.append(
                    GateFinding(
                        code="spec_hash_mismatch",
                        message=(
                            f"spec document {path!r} is pinned to sha256 {expected[:12]}... "
                            f"but loaded as {actual[:12] or '?'}...; the run would be "
                            "governed by a different spec than the one it claims. Stop."
                        ),
                        hint="re-pin options.spec_pins to the reviewed digest, or restore the spec",
                    )
                )

        missing = [d for d in declared if d not in loaded_paths]
        if missing and loaded:
            findings.append(
                GateFinding(
                    code="spec_missing",
                    message=(
                        f"stage {ctx.step_id!r} declares spec docs {missing} that "
                        f"were not loaded; loaded {loaded_paths}"
                    ),
                )
            )

        return GateVerdict.from_findings(
            self.gate_id,
            findings,
            attempt=ctx.attempt,
            metadata={
                "declared": list(declared),
                "loaded": loaded_paths,
                "shas": {str(getattr(d, "path", "")): getattr(d, "sha256", None) for d in loaded},
                "pinned": pinned,
                "unpinned": unpinned,
                "pins_required": live_emit,
            },
        )


class InputContractGate:
    """Every sentinel this stage consumes is present, by NAME, from a prior stage.

    A. already enforces this at hand-off time by raising
    :class:`SentinelContractError` from ``SentinelContract.extract``. Raising is
    the wrong shape here: an exception aborts before the reason can be reported
    as a structured finding with zero spend recorded. So the same contract is
    evaluated non-raisingly via ``contract.check`` and reported as findings.
    """

    gate_id = CONTRACT_GATE_ID

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        contract = getattr(ctx.step, "input_contract", None)
        if contract is None or not len(contract):
            return GateVerdict.from_findings(
                self.gate_id, [], attempt=ctx.attempt, metadata={"required": []}
            )

        available: dict[str, SentinelBlock] = {}
        for blocks in (ctx.prior_stages or {}).values():
            available.update(blocks)

        phase = str(getattr(getattr(ctx.job, "lesson", None), "phase", "") or "").strip() or None
        findings = [
            GateFinding(
                code=violation.code,
                message=(
                    f"stage {ctx.step_id!r} cannot start: {violation.message}. "
                    f"Available from prior stages: {sorted(available)}"
                ),
                severity=SEVERITY_ERROR,
                sentinel=violation.sentinel,
                hint=(
                    "the producing stage must emit this sentinel before this one "
                    "runs; inputs are matched by name, never by position"
                ),
            )
            for violation in contract.check(available, phase=phase)
        ]

        return GateVerdict.from_findings(
            self.gate_id,
            findings,
            attempt=ctx.attempt,
            metadata={
                "required": list(contract.required_names_for_phase(phase)),
                "available": sorted(available),
            },
        )


class LedgerReachableGate:
    """The commitment ledger answers a read before the stage commits to anything.

    Checked before generation rather than at write time because the failure
    mode it prevents is spending a model call on a stage whose commitments
    cannot be recorded. The read is a real query against the run's unit -- not
    a ``is not None`` check, which would pass a reader whose database has gone
    away.
    """

    gate_id = LEDGER_GATE_ID

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        if ctx.ledger is None:
            return GateVerdict.from_findings(
                self.gate_id,
                [
                    GateFinding(
                        code="ledger_absent",
                        message=(
                            f"stage {ctx.step_id!r} has no ledger reader. Ledger "
                            "writes are the only path to a commitment, so a stage "
                            "that cannot reach it must not generate."
                        ),
                    )
                ],
                attempt=ctx.attempt,
            )

        unit = str(getattr(getattr(ctx.job, "lesson", None), "unit", "") or "")
        try:
            snapshot: Mapping[str, Any] = ctx.ledger.snapshot(unit)
        except Exception as exc:
            return GateVerdict.from_findings(
                self.gate_id,
                [
                    GateFinding(
                        code="ledger_unreachable",
                        message=(
                            f"the commitment ledger for unit {unit!r} could not be read: {exc}"
                        ),
                    )
                ],
                attempt=ctx.attempt,
                metadata={"unit": unit},
            )

        return GateVerdict.from_findings(
            self.gate_id,
            [],
            attempt=ctx.attempt,
            metadata={
                "unit": unit,
                "committed_types": sorted(snapshot.get("by_type") or {}),
            },
        )


def entry_table(config: GateConfig, step_id: str) -> tuple[dict[str, Any], SourceRef] | None:
    """The entry table for ``step_id``, or ``None`` if the step has none.

    Most steps have none, and that is the correct default: an entry table is
    a claim that somebody worked out what a step needs before it may spend a
    model call. Writing one for a step nobody has studied would be inventing
    the claim.
    """
    tables = config[ENTRY_CONFIG].get("entry_tables")
    if not isinstance(tables, list):
        raise GateConfigError("stage_entry.yaml: `entry_tables` must be a list of per-step tables")
    for raw in tables:
        if not isinstance(raw, Mapping):
            raise GateConfigError("stage_entry.yaml: each entry table must be a mapping")
        if str(raw.get("step_id") or "") != step_id:
            continue
        table = dict(raw)
        source = SourceRef.from_dict(table.get("source"), where=f"stage_entry.yaml:{step_id}")
        return table, source
    return None


def _entry_rows(table: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows = table.get("blocks")
    if not isinstance(rows, list) or not rows:
        raise GateConfigError(
            f"stage_entry.yaml: entry table {table.get('step_id')!r} declares no `blocks`"
        )
    parsed: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, Mapping) or not str(row.get("name") or "").strip():
            raise GateConfigError(
                f"stage_entry.yaml: entry table {table.get('step_id')!r} has a block "
                "row with no `name`"
            )
        if not str(row.get("owner") or "").strip():
            raise GateConfigError(
                f"stage_entry.yaml: block {row.get('name')!r} names no `owner`. The "
                "entry gate exists to name the owning step when an input is "
                "missing; a row that cannot name one is not worth checking."
            )
        raw_opt = row.get("optional_in_phases")
        opt_phases: tuple[str, ...] = ()
        if raw_opt is not None:
            if (
                isinstance(raw_opt, (str, bytes))
                or not isinstance(raw_opt, Sequence)
                or not all(isinstance(p, str) and p.strip() for p in raw_opt)
            ):
                raise GateConfigError(
                    f"stage_entry.yaml: block {row.get('name')!r} `optional_in_phases` "
                    "must be a list of non-empty phase strings"
                )
            opt_phases = tuple(str(p).strip() for p in raw_opt)
        item = dict(row)
        item["optional_in_phases"] = opt_phases
        parsed.append(item)
    return parsed


def _non_empty_list(payload: str, key: str) -> bool:
    """Does this JSON payload carry a non-empty list under ``key``?"""
    try:
        decoded = json.loads(payload)
    except ValueError:
        return False
    if not isinstance(decoded, Mapping):
        return False
    value = decoded.get(key)
    return isinstance(value, list) and bool(value)


class StageEntryGate:
    """The per-step entry table: what this step needs before it may generate.

        "If an approval or input is missing, stop and name the owning step.
         Never infer requirements from rejected options."
        -- specs/skills/stage-5/skill-5/SKILL.md, entry gate

    :class:`InputContractGate` already refuses a step whose declared input is
    absent, and ``stage_attempt`` already refuses one whose input no person
    approved. Neither can say WHOSE input it was, because ``prior_stages``
    reaches a gate as one accumulated map with the producing step erased from
    it. A run that stops without naming an owner sends a person looking, so
    the owner comes from a table in config, checked against the pipeline by
    ``tests/test_agent5_lane.py`` so it cannot drift from the registry.

    The other thing this adds is emptiness. A selection block that arrived
    with no options in it satisfies both of the gates above and still means
    nobody selected anything -- and the assembly step reading it would have to
    invent a quiz. The row says which blocks are selections and the gate
    refuses an empty one.

    "Never infer requirements from rejected options" needs no check of its
    own. The table may only name blocks the step's own input contract
    declares, and Agent 5's contract names the ID-selected block, not the
    bank it was selected from. The unselected options are not reachable.
    """

    gate_id = ENTRY_GATE_ID

    def __init__(self, *, config: GateConfig | None = None):
        self.config = config or load_gate_config()

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        found = entry_table(self.config, ctx.step_id)
        if found is None:
            return GateVerdict.from_findings(
                self.gate_id,
                (),
                attempt=ctx.attempt,
                metadata={"stage": ctx.step_id, "checked": False},
            )
        table, source = found
        rows = _entry_rows(table)
        cite = f"{source.file}" + (f" ({source.section})" if source.section else "")

        available: dict[str, SentinelBlock] = {}
        for blocks in (ctx.prior_stages or {}).values():
            available.update(blocks)

        phase = str(getattr(getattr(ctx.job, "lesson", None), "phase", "") or "").strip() or None
        findings: list[GateFinding] = []
        findings.extend(self._matches_contract(ctx, rows, cite, phase=phase))
        findings.extend(self._identity(ctx, table, cite))
        findings.extend(self._blocks(rows, available, cite, phase=phase))

        return GateVerdict.from_findings(
            self.gate_id,
            findings,
            attempt=ctx.attempt,
            metadata={
                "stage": ctx.step_id,
                "checked": True,
                "required": [
                    str(row["name"])
                    for row in rows
                    if not (phase and phase in row["optional_in_phases"])
                ],
                "owners": {str(row["name"]): str(row["owner"]) for row in rows},
            },
        )

    # ---- the table cannot describe a different step than the registry does
    def _matches_contract(
        self,
        ctx: GateContext,
        rows: Sequence[Mapping[str, Any]],
        cite: str,
        *,
        phase: str | None = None,
    ) -> list[GateFinding]:
        """The table names the blocks the registry row consumes."""
        contract = getattr(ctx.step, "input_contract", None)
        if contract is None:
            return []
        required_declared = set(contract.required_names_for_phase(phase))
        all_declared = set(contract.names)
        all_tabled = {str(row["name"]) for row in rows}
        required_tabled = {
            str(row["name"])
            for row in rows
            if not (phase and phase in (row.get("optional_in_phases") or ()))
        }
        findings: list[GateFinding] = []
        unread = (all_tabled - all_declared) | (required_tabled - required_declared)
        for name in sorted(unread):
            findings.append(
                GateFinding(
                    code="entry_table_unread",
                    message=(
                        f"the entry table for {ctx.step_id!r} requires {name!r}, which "
                        "the registry row does not consume. A required input the step "
                        "never reads is a rule about nothing."
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=name,
                    hint=cite,
                )
            )
        for name in sorted(required_declared - all_tabled):
            findings.append(
                GateFinding(
                    code="entry_table_incomplete",
                    message=(
                        f"{ctx.step_id!r} consumes {name!r}, but the entry table has no "
                        "row for it, so a run missing it could not name the owning step."
                    ),
                    severity=SEVERITY_ERROR,
                    sentinel=name,
                    hint=cite,
                )
            )
        return findings

    # ---- identity ------------------------------------------------------
    def _identity(self, ctx: GateContext, table: Mapping[str, Any], cite: str) -> list[GateFinding]:
        """Every identity field the step writes with is on the job.

        Agent 5 keys the Assignment module ``[subj]_P[#]_U[#]_L4`` and writes
        the Blueprint from the phase. A run that does not know its own lesson
        number stops here rather than writing lesson 1's key onto lesson 4.
        """
        identity = table.get("identity")
        if not isinstance(identity, Mapping):
            return []
        lesson = getattr(ctx.job, "lesson", None)
        findings: list[GateFinding] = []
        for field in identity.get("fields") or ():
            value = getattr(lesson, str(field), None)
            if value is None or not str(value).strip():
                findings.append(
                    GateFinding(
                        code="entry_identity_missing",
                        message=(
                            f"{ctx.step_id!r} cannot start: the run does not know its "
                            f"{field!r}. Identity is what the page's keys are built "
                            "from, so it is stated in the job, never assumed."
                        ),
                        severity=SEVERITY_ERROR,
                        hint=cite,
                    )
                )
        return findings

    # ---- the blocks ----------------------------------------------------
    def _blocks(
        self,
        rows: Sequence[Mapping[str, Any]],
        available: Mapping[str, SentinelBlock],
        cite: str,
        *,
        phase: str | None = None,
    ) -> list[GateFinding]:
        findings: list[GateFinding] = []
        for row in rows:
            name = str(row["name"])
            owner = str(row["owner"])
            optional_phases = tuple(row.get("optional_in_phases") or ())
            block = available.get(name)
            if block is None:
                if phase is not None and phase in optional_phases:
                    continue
                findings.append(
                    GateFinding(
                        code="entry_input_missing",
                        message=(
                            f"{name!r} has not arrived. It is produced by {owner!r}, "
                            "which is the step to go to."
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=name,
                        hint=cite,
                    )
                )
                continue
            if not block.is_approved:
                findings.append(
                    GateFinding(
                        code="entry_approval_missing",
                        message=(
                            f"{name!r} is present but no person has approved it. "
                            f"The approval belongs to the review node after {owner!r}."
                        ),
                        severity=SEVERITY_ERROR,
                        sentinel=name,
                        hint=cite,
                    )
                )
            for key, says in (("options_non_empty", "options"), ("links_non_empty", "links")):
                if row.get(key) and not _non_empty_list(block.payload, says):
                    findings.append(
                        GateFinding(
                            code="entry_input_empty",
                            message=(
                                f"{name!r} arrived from {owner!r} carrying no {says}. An "
                                f"empty {says} list is not a selection; it is a missing "
                                "one wearing an approved block's name."
                            ),
                            severity=SEVERITY_ERROR,
                            sentinel=name,
                            hint=cite,
                        )
                    )
        return findings
