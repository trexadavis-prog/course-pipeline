"""The reference gate: structural sentinel presence.

Written first to prove the gate protocol end to end -- findings are
structured, a repair can act on them, and the gate re-runs afterwards. The
rest of the deterministic suite now registers alongside it (see
``SUITE_FACTORIES`` in :mod:`lesson_engine.gates`). Judgment concerns
(pedagogy, alignment, reading level, ...) are deliberately NOT deterministic
gates -- they are the criteria of the eval gates, not deterministic code.
"""

from __future__ import annotations

from .protocol import (
    SEVERITY_ERROR,
    SEVERITY_WARNING,
    GateContext,
    GateFinding,
    GateVerdict,
)

GATE_ID = "structural_sentinels"


class StructuralSentinelGate:
    """Checks the stage output against its declared OUTPUT sentinel contract."""

    gate_id = GATE_ID

    def evaluate(self, ctx: GateContext) -> GateVerdict:
        contract = ctx.step.output_contract
        findings: list[GateFinding] = []

        if not ctx.raw_output.strip():
            findings.append(
                GateFinding(
                    code="empty_output",
                    message=f"stage {ctx.step_id!r} produced no output at all",
                    severity=SEVERITY_ERROR,
                )
            )

        for violation in contract.check(ctx.blocks):
            spec = contract.spec_for(violation.sentinel)
            hint = (
                f'emit a <<<LESSON_SENTINEL name="{violation.sentinel}" '
                f'type="{spec.type if spec else "text"}">>> block'
            )
            if violation.code == "missing_durable_block_id":
                hint = (
                    f'emit a <<<LESSON_SENTINEL name="{violation.sentinel}" '
                    f'type="{spec.type if spec else "text"}" '
                    f'durable_block_id="blk-{ctx.step_id}-{violation.sentinel}">>> block'
                )
            findings.append(
                GateFinding(
                    code=violation.code,
                    message=violation.message,
                    severity=SEVERITY_ERROR,
                    sentinel=violation.sentinel,
                    hint=hint,
                )
            )

        declared = set(contract.names)
        for name in sorted(set(ctx.blocks) - declared):
            findings.append(
                GateFinding(
                    code="undeclared_sentinel",
                    message=(
                        f"sentinel {name!r} is not in the output contract for "
                        f"{ctx.step_id!r}; downstream stages will not read it"
                    ),
                    severity=SEVERITY_WARNING,
                    sentinel=name,
                )
            )

        return GateVerdict.from_findings(
            self.gate_id,
            findings,
            attempt=ctx.attempt,
            metadata={
                "expected": list(contract.names),
                "found": sorted(ctx.blocks),
            },
        )
