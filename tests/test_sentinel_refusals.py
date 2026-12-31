"""Sentinel-layer refusals: stamps, specs, and the empty-output case."""

from __future__ import annotations

import pytest

from lesson_engine.errors import SentinelError
from lesson_engine.sentinels import (
    ApprovalStamp,
    SentinelContract,
    SentinelSpec,
    parse_sentinel_blocks,
)


def test_an_approval_stamp_missing_a_field_is_refused():
    """A stamp is proof a human looked; a partial stamp proves nothing."""
    with pytest.raises(SentinelError, match="approval stamp is missing a field"):
        ApprovalStamp.from_dict(
            {"approved_at": "2026-09-15T10:00:00Z", "checkpoint": "script_review"}
        )


def test_a_sentinel_spec_rejects_keys_the_contract_does_not_know():
    with pytest.raises(SentinelError, match="unknown sentinel spec keys for 'learn_it_script'"):
        SentinelSpec.from_dict({"name": "learn_it_script", "type": "script", "optional": True})


def test_a_contract_returns_no_spec_for_a_name_it_does_not_declare():
    contract = SentinelContract.from_list([{"name": "learn_it_script", "type": "script"}])
    assert contract.spec_for("learn_it_script") is not None
    assert contract.spec_for("break_proposals") is None


def test_a_stage_that_produced_no_output_cannot_be_parsed():
    with pytest.raises(SentinelError, match="produced no output to parse"):
        parse_sentinel_blocks(None)  # type: ignore[arg-type]
