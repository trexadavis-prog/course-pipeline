"""Fixtures for the two link gates.

`expiring_links` is PACKAGE_NO_EXPIRING_LINKS: an address that resolves now
and stops resolving later. `link_wellformed` is the other half (#62): an
address that never resolved, caught from the text alone so the judge is not
spent on a question the characters already answer.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from gate_helpers import codes, context

from lesson_engine.gates.configs import load_gate_config
from lesson_engine.gates.links import ExpiringLinkGate, MalformedLinkGate
from lesson_engine.sentinels import SentinelBlock

REPO = Path(__file__).resolve().parents[1]

OUTPUT = [{"name": "packaged_lesson", "type": "lesson"}]
LABELS = [p["label"] for p in load_gate_config()["links"]["expiring"]["patterns"]]

EXPIRING = {
    "AWS pre-signed URL": "https://bucket.s3.us-west-2.amazonaws.com/img.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Expires=3600&X-Amz-Signature=abc",
    "URL with an expiry token": "https://cdn.example.org/asset.png?expirationTimestamp=1725400000000",
    "workspace file store (pre-signed)": "https://prod-files-secure.s3.us-west-2.amazonaws.com/abc/def/photo.jpg",
    "workspace file proxy (time-limited)": "https://file.notion.so/f/f/abc/def/photo.jpg?table=block&id=123",
    "legacy workspace attachment store": "https://s3.us-west-2.amazonaws.com/secure.notion-static.com/abc/photo.jpg",
    "Azure SAS token (se= expiry)": "https://tenant.blob.core.windows.net/media/clip.mp4?sv=2022-11-02&se=2026-09-03T10%3A00Z&sig=xyz",
}


def _context(text: str, name: str, extra: dict[str, str] | None):
    blocks = {name: SentinelBlock(name=name, type="lesson", payload=text)}
    for other, payload in (extra or {}).items():
        blocks[other] = SentinelBlock(name=other, type="text", payload=payload)
    return context(blocks, step_id="package", output=OUTPUT)


def run(text: str, *, name: str = "packaged_lesson", extra: dict[str, str] | None = None):
    return ExpiringLinkGate().evaluate(_context(text, name, extra))


def shape(text: str, *, name: str = "packaged_lesson", extra: dict[str, str] | None = None):
    return MalformedLinkGate().evaluate(_context(text, name, extra))


def test_every_configured_pattern_has_a_fixture():
    assert sorted(LABELS) == sorted(EXPIRING)


def test_durable_links_pass():
    text = "\n".join(
        [
            "**Link:** https://vimeo.com/123456789",
            "Read more at https://www.nps.gov/yell/index.htm.",
            "![Map](https://org.sharepoint.com/sites/Curriculum/Shared%20Documents/map.png)",
        ]
    )
    verdict = run(text)
    assert verdict.passed, verdict.findings
    assert verdict.metadata == {"links_checked": 3, "expiring": 0}


@pytest.mark.parametrize("label", LABELS)
def test_each_expiring_shape_is_caught(label):
    verdict = run(f"See ![photo]({EXPIRING[label]}) for the prop.")
    assert codes(verdict) == ["expiring_link"]
    finding = verdict.findings[0]
    assert label in finding.message
    assert finding.sentinel == "packaged_lesson"
    assert "line 1" in finding.message


def test_no_links_at_all_passes_with_zero_checked():
    verdict = run("A page with no links.\n\nJust prose.")
    assert verdict.passed
    assert verdict.metadata == {"links_checked": 0, "expiring": 0}


def test_findings_name_the_block_and_line():
    good = "https://vimeo.com/1"
    bad = EXPIRING["AWS pre-signed URL"]
    verdict = run(
        f"{good}\n\n{bad}", extra={"handout": f"intro\n{EXPIRING['Azure SAS token (se= expiry)']}"}
    )
    assert codes(verdict) == ["expiring_link", "expiring_link"]
    assert {f.sentinel for f in verdict.findings} == {"packaged_lesson", "handout"}
    by_block = {f.sentinel: f.message for f in verdict.findings}
    assert "line 3" in by_block["packaged_lesson"]
    assert "line 2" in by_block["handout"]
    assert verdict.metadata == {"links_checked": 3, "expiring": 2}


def test_long_urls_are_truncated_in_the_message():
    url = EXPIRING["AWS pre-signed URL"] + "&X-Amz-Credential=" + "A" * 120
    verdict = run(url)
    assert codes(verdict) == ["expiring_link"]
    assert "…" in verdict.findings[0].message
    assert len(verdict.findings[0].message) < 200


# ==========================================================================
# link_wellformed -- the address that never resolved
# ==========================================================================

FIXTURE = REPO / "fixtures/quality_checks/quality_check_all/gateall-broken-media-link-bad.example.json"


def test_the_two_gates_agree_on_where_a_url_starts_and_ends():
    """Two gates reading the same line cannot disagree about what a URL is.

    The well-formedness gate exists *because* the pattern stops at whitespace.
    If the expiring gate's pattern were ever loosened to swallow spaces, this
    gate's whole premise would be wrong and nothing else would say so.
    """
    links = load_gate_config()["links"]
    assert links["wellformed"]["url_pattern"] == links["expiring"]["url_pattern"]


def test_the_rule_quotes_the_page_it_cites():
    """The loader refuses an unsourced section but cannot tell a real quote
    from an invented one, and an invented source is the one thing
    `docs/followup-production-feedback-script-quality.md` §7 forbids outright.
    """
    source = load_gate_config()["links"]["wellformed"]["source"]
    text = " ".join((REPO / source["file"]).read_text(encoding="utf-8").split())
    assert " ".join(source["quote"].split()) in text


def test_the_real_draft_broken_media_link_is_caught():
    """The defect this gate was written for, from the excerpt that found it.

    `History P3 L1 Before Edits`, the ID's pre-edit draft: a B-ROLL address
    carrying three literal spaces. It shows no expiry marker, so
    `expiring_links` passes it, and it reached the judge with only EGJ-C18
    behind it (`gateall-broken-media-link-bad`).
    """
    excerpt = json.loads(FIXTURE.read_text(encoding="utf-8"))["inputExcerpt"]

    assert run(excerpt).passed, "the expiry gate is not the one that owns this"

    verdict = shape(excerpt)
    assert codes(verdict) == ["malformed_link"]
    finding = verdict.findings[0]
    assert "unencoded space" in finding.message
    assert "line 2" in finding.message
    assert "The Archduke and His Family-jf.pdf" in finding.message
    assert "%20" in (finding.hint or "")


def test_the_whole_address_is_quoted_back_not_the_half_that_matched():
    """A repair prompt showing only `...-The` would ask for the wrong fix."""
    verdict = shape("https://cdn.example.org/files/6-H-03 The Archduke-jf.pdf")
    assert verdict.findings[0].message.endswith(
        "https://cdn.example.org/files/6-H-03 The Archduke-jf.pdf"
    )


@pytest.mark.parametrize(
    ("url", "reason"),
    [
        ("https:///files/photo.png", "no host after the scheme"),
        ("https://intranet/files/photo.png", "has no domain"),
        ("https://cdn.example.org/a%2photo.png", "two-digit escape"),
        ("https://cdn.example.org:80a/photo.png", "is not a hostname"),
    ],
)
def test_an_address_that_cannot_resolve_is_reported(url, reason):
    verdict = shape(f"See {url} for the prop.")
    assert codes(verdict) == ["malformed_link"]
    assert reason in verdict.findings[0].message


def test_well_formed_addresses_pass():
    text = "\n".join(
        [
            "**Link:** https://vimeo.com/123456789",
            "Read more at https://www.nps.gov/yell/index.htm.",
            "![Map](https://org.sharepoint.com/sites/Curriculum/Shared%20Documents/map.png)",
            "See https://cdn.example.org/files/archduke.pdf and then discuss it.",
            "[B-ROLL: portrait] https://cdn.example.org/files/6-H-03-01-02-jf.jpg",
        ]
    )
    verdict = shape(text)
    assert verdict.passed, verdict.findings
    assert verdict.metadata == {"links_checked": 5, "malformed": 0}


def test_a_staging_host_is_not_reported_as_broken():
    """`localhost` has no dot either; the allowlist is why a draft survives."""
    assert shape("http://localhost:8000/preview/photo.png").passed


def test_prose_after_a_link_is_not_read_as_the_rest_of_it():
    """The signal is a filename, not merely a space.

    A sentence that follows a bare URL is the shape this could get wrong, so
    each of these pins one reason it does not: punctuation, length, and a
    final word that is not a filename at all.
    """
    for line in (
        "https://cdn.example.org/a — then open the archduke.pdf handout.",
        "https://cdn.example.org/a and after the break we will all open notes.pdf",
        "https://cdn.example.org/a then read the chapter",
    ):
        assert shape(line).passed, line


def test_an_address_that_already_ends_in_a_filename_is_left_alone():
    """`.../archduke.pdf Discuss.pdf` is prose that happens to rhyme."""
    assert shape("https://cdn.example.org/archduke.pdf handout.pdf").passed


def test_malformed_findings_name_the_block_and_line():
    verdict = shape(
        "https://vimeo.com/1\n\nhttps://cdn.example.org/6-H The Archduke-jf.pdf",
        extra={"handout": "intro\nhttps://intranet/photo.png"},
    )
    assert codes(verdict) == ["malformed_link", "malformed_link"]
    by_block = {f.sentinel: f.message for f in verdict.findings}
    assert "line 3" in by_block["packaged_lesson"]
    assert "line 2" in by_block["handout"]
    # Three matches, not four: the address cut in two by a space is one link
    # counted once, which is what the second finding is about.
    assert verdict.metadata == {"links_checked": 3, "malformed": 2}


def test_a_page_with_no_links_is_not_a_malformed_one():
    verdict = shape("A page with no links.\n\nJust prose.")
    assert verdict.passed
    assert verdict.metadata == {"links_checked": 0, "malformed": 0}
