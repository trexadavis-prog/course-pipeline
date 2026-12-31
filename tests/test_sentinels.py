"""Sentinel parsing: happy path, plus missing and duplicate required sentinels."""

from __future__ import annotations

import pytest

from lesson_engine.errors import SentinelContractError, SentinelError
from lesson_engine.sentinels import (
    SentinelBlock,
    SentinelContract,
    blocks_from_dict,
    blocks_to_dict,
    parse_sentinel_blocks,
    parse_with_contract,
    render_sentinel_block,
)


def block(
    name: str, type_: str = "text", payload: str = "content", durable: str | None = None
) -> str:
    return render_sentinel_block(
        SentinelBlock(name=name, type=type_, payload=payload, durable_block_id=durable)
    )


CONTRACT = SentinelContract.from_list(
    [
        {"name": "lesson_draft", "type": "lesson", "durable": True},
        {"name": "key_terms", "type": "list"},
        {"name": "notes", "type": "text", "required": False},
    ]
)


def test_parses_named_blocks_and_ignores_prose():
    raw = (
        "Here is my thinking, which is not a hand-off.\n\n"
        + block("lesson_draft", "lesson", "The lesson body.", "blk-1")
        + "\n\nSome commentary between blocks.\n\n"
        + block("key_terms", "list", "xylem\nphloem")
    )

    blocks = parse_sentinel_blocks(raw)

    assert set(blocks) == {"lesson_draft", "key_terms"}
    assert blocks["lesson_draft"].payload == "The lesson body."
    assert blocks["lesson_draft"].type == "lesson"
    assert blocks["lesson_draft"].durable_block_id == "blk-1"
    assert blocks["key_terms"].lines() == ["xylem", "phloem"]


def test_extraction_is_by_name_not_position():
    forward = parse_sentinel_blocks(block("a") + "\n" + block("b"))
    reversed_ = parse_sentinel_blocks(block("b") + "\n" + block("a"))
    assert forward["a"].payload == reversed_["a"].payload
    assert list(forward) != list(reversed_)  # order differs, resolution does not


def test_duplicate_sentinel_is_an_error():
    raw = block("key_terms", "list", "one") + "\n" + block("key_terms", "list", "two")
    with pytest.raises(SentinelError, match="duplicate sentinel"):
        parse_sentinel_blocks(raw)


def test_missing_required_sentinel_raises_via_contract():
    raw = block("lesson_draft", "lesson", "body", "blk-1")
    with pytest.raises(SentinelContractError, match="key_terms"):
        parse_with_contract(raw, CONTRACT)


def test_optional_sentinel_may_be_absent():
    raw = (
        block("lesson_draft", "lesson", "body", "blk-1")
        + "\n"
        + block("key_terms", "list", "xylem")
    )
    extracted = parse_with_contract(raw, CONTRACT)
    assert set(extracted) == {"lesson_draft", "key_terms"}


def test_empty_payload_violates_the_contract():
    raw = (
        block("lesson_draft", "lesson", "   ", "blk-1") + "\n" + block("key_terms", "list", "xylem")
    )
    violations = CONTRACT.check(parse_sentinel_blocks(raw))
    assert [v.code for v in violations] == ["empty_sentinel"]


def test_wrong_type_violates_the_contract():
    raw = (
        block("lesson_draft", "text", "body", "blk-1") + "\n" + block("key_terms", "list", "xylem")
    )
    codes = {v.code for v in CONTRACT.check(parse_sentinel_blocks(raw))}
    assert "wrong_type" in codes


def test_durable_sentinel_needs_a_block_id():
    raw = block("lesson_draft", "lesson", "body") + "\n" + block("key_terms", "list", "xylem")
    codes = {v.code for v in CONTRACT.check(parse_sentinel_blocks(raw))}
    assert "missing_durable_block_id" in codes


def test_unclosed_block_is_an_error():
    raw = '<<<LESSON_SENTINEL name="lesson_draft" type="lesson">>>\nbody\n'
    with pytest.raises(SentinelError, match="not closed"):
        parse_sentinel_blocks(raw)


def test_mismatched_close_tag_is_an_error():
    raw = '<<<LESSON_SENTINEL name="a" type="text">>>\nbody\n<<<END_LESSON_SENTINEL name="b">>>'
    with pytest.raises(SentinelError, match="does not match"):
        parse_sentinel_blocks(raw)


def test_nested_open_tag_is_an_error():
    raw = (
        '<<<LESSON_SENTINEL name="a" type="text">>>\n'
        '<<<LESSON_SENTINEL name="b" type="text">>>\nbody\n'
        '<<<END_LESSON_SENTINEL name="b">>>'
    )
    with pytest.raises(SentinelError, match="never closed"):
        parse_sentinel_blocks(raw)


def test_stray_close_tag_is_an_error():
    with pytest.raises(SentinelError, match="no matching open tag"):
        parse_sentinel_blocks('<<<END_LESSON_SENTINEL name="a">>>')


def test_tag_without_a_name_is_an_error():
    raw = '<<<LESSON_SENTINEL type="text">>>\nbody\n<<<END_LESSON_SENTINEL name="a">>>'
    with pytest.raises(SentinelError, match="missing a name"):
        parse_sentinel_blocks(raw)


def test_contract_rejects_duplicate_declared_names():
    with pytest.raises(SentinelError, match="duplicate sentinel names"):
        SentinelContract.from_list([{"name": "a"}, {"name": "a"}])


def test_render_round_trips():
    original = SentinelBlock(name="a", type="json", payload='{"x": 1}', durable_block_id="blk-9")
    parsed = parse_sentinel_blocks(render_sentinel_block(original))["a"]
    assert parsed == original
    assert parsed.as_json() == {"x": 1}


def test_serialisation_round_trips():
    blocks = parse_sentinel_blocks(block("a", "text", "payload", "blk-1"))
    assert blocks_from_dict(blocks_to_dict(blocks)) == blocks
