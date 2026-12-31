"""The readers four Agent-lane gates share for reading a block and quoting it.

These used to be byte-identical private copies in `apply_it`, `lesson_quiz`,
`lms_record` and `break_markers`. A drifted copy would not fail a gate test; it
would change the evidence a finding carries, which is the thing a person acts
on at the review node. So the behaviour is pinned here once.
"""

from __future__ import annotations

import pytest

from lesson_engine.gates.blockread import cite, decoded, flattened, options, quoted
from lesson_engine.gates.configs import SourceRef
from lesson_engine.sentinels import SentinelBlock


def _block(payload: str) -> SentinelBlock:
    return SentinelBlock(name="bank", type="json", payload=payload)


class TestDecoded:
    def test_a_json_payload_comes_back_decoded(self) -> None:
        assert decoded(_block('{"options": []}')) == {"options": []}

    def test_a_missing_block_is_not_an_error(self) -> None:
        assert decoded(None) is None

    def test_a_text_block_is_not_a_malformed_payload(self) -> None:
        """A gate reads the blocks it understands; prose is simply not one."""
        assert decoded(_block("Module 1: the hook")) is None


class TestOptions:
    def test_an_option_bank_yields_its_options(self) -> None:
        assert options({"options": [{"id": "A"}, {"id": "B"}]}) == [{"id": "A"}, {"id": "B"}]

    def test_non_mapping_entries_are_dropped(self) -> None:
        assert options({"options": [{"id": "A"}, "B", 3]}) == [{"id": "A"}]

    @pytest.mark.parametrize("value", [None, "text", {"items": []}, {"options": "A, B"}])
    def test_anything_that_is_not_an_option_bank_is_empty(self, value: object) -> None:
        assert options(value) == []


class TestFlattened:
    def test_emphasis_and_whitespace_fold_away(self) -> None:
        assert flattened("  **Prop  List**:\n `x` ") == "Prop List: x"


class TestQuoted:
    def test_a_short_line_is_quoted_whole(self) -> None:
        assert quoted("welcome back", 90) == "'welcome back'"

    def test_a_long_line_is_cut_at_the_limit(self) -> None:
        assert quoted("abcdefghij", 5) == "'abcd…'"

    def test_the_limit_is_the_caller_s(self) -> None:
        """Each gate sets its own; the reader never picks one for it."""
        assert quoted("abcdefghij", 8) == "'abcdefg…'"

    def test_by_default_the_source_s_own_emphasis_survives(self) -> None:
        assert quoted("**bold**  line", 90) == "'**bold** line'"

    def test_flatten_drops_it_for_a_gate_reading_json(self) -> None:
        assert quoted("**bold**  line", 90, flatten=True) == "'bold line'"


class TestCite:
    def _source(self) -> SourceRef:
        return SourceRef(file="P1.md", quote="Record comes first.", page="Step 1")

    def test_the_rule_is_quoted_back_with_where_it_came_from(self) -> None:
        assert cite(self._source()) == 'P1.md (Step 1) says: "Record comes first."'

    def test_a_caller_may_quote_a_narrower_line(self) -> None:
        assert cite(self._source(), "Other comes second.") == (
            'P1.md (Step 1) says: "Other comes second."'
        )

    def test_an_empty_override_falls_back_to_the_source_s_own_wording(self) -> None:
        assert cite(self._source(), "") == 'P1.md (Step 1) says: "Record comes first."'

    def test_flatten_folds_a_multi_line_rule_onto_one_line(self) -> None:
        source = SourceRef(file="P1.md", quote="Exactly two sections:\n  **# Record** then")
        assert cite(source, flatten=True) == 'P1.md says: "Exactly two sections: # Record then"'
