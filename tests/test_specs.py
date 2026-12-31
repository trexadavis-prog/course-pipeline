"""Spec loading and SHA stamping, for both sources.

No live network: the GitHub source runs against a recorded HTTP layer, so the
real resolve/fetch/stamp code executes while ``requests`` never leaves the
process.
"""

from __future__ import annotations

import pytest

from lesson_engine.errors import SpecSourceError
from lesson_engine.specs import (
    GitHubSpecSource,
    LocalSpecSource,
    SpecLoader,
    parse_spec_source,
    sha256_text,
)

# ---- recorded GitHub responses ---------------------------------------------

GITHUB_REPO = "acme/curriculum-specs"
GITHUB_TAG = "v0.1"
#: what the tag resolves to; deliberately unlike any file digest
GITHUB_COMMIT = "3f1c9d2b7a04e65d8c1b4a9f0e2d7c6b5a483920"

HOUSE_STYLE = "# house style\nBe concrete. Name the standard.\n"
DRAFT_SPEC = "# draft\nWrite the lesson body, then the key terms.\n"

COMMITS_URL = f"https://api.github.com/repos/{GITHUB_REPO}/commits/{GITHUB_TAG}"
RAW = f"https://raw.githubusercontent.com/{GITHUB_REPO}/{GITHUB_COMMIT}"

RECORDED: dict[str, object] = {
    COMMITS_URL: {"sha": GITHUB_COMMIT, "commit": {"message": "pin specs"}},
    f"{RAW}/global/house_style.md": HOUSE_STYLE,
    f"{RAW}/stages/draft.md": DRAFT_SPEC,
}


class _RecordedResponse:
    """Just enough of a requests.Response for the spec source to consume."""

    def __init__(self, status_code: int, *, payload=None, text: str = ""):
        self.status_code = status_code
        self.text = text
        self._payload = payload

    def json(self):
        if self._payload is None:
            raise AssertionError("this recorded response has no JSON body")
        return self._payload


@pytest.fixture
def github(monkeypatch):
    """Replay recorded responses and hand back the calls the code actually made."""
    import requests

    calls: list[tuple[str, dict]] = []

    def _get(url, headers=None, timeout=None):
        calls.append((url, dict(headers or {})))
        body = RECORDED.get(url)
        if body is None:
            return _RecordedResponse(404, text=f"no recording for {url}")
        if isinstance(body, dict):
            return _RecordedResponse(200, payload=body)
        return _RecordedResponse(200, text=body)

    monkeypatch.setattr(requests, "get", _get)
    # anything the spec source does NOT route through requests.get is a real call
    for name in ("post", "put", "patch", "delete", "request"):
        monkeypatch.setattr(
            requests,
            name,
            lambda *a, **k: (_ for _ in ()).throw(AssertionError("unexpected live call")),
        )
    return calls


@pytest.fixture
def spec_dir(tmp_path):
    (tmp_path / "global").mkdir()
    (tmp_path / "stages").mkdir()
    (tmp_path / "global" / "house_style.md").write_text("# style\nbe clear\n", encoding="utf-8")
    (tmp_path / "stages" / "draft.md").write_text("# draft spec\nwrite it\n", encoding="utf-8")
    return tmp_path


def test_loads_and_stamps_per_file_sha(spec_dir):
    loader = SpecLoader(LocalSpecSource(spec_dir))
    docs = loader.load_many(["global/house_style.md", "stages/draft.md"])

    assert [d.path for d in docs] == ["global/house_style.md", "stages/draft.md"]
    assert docs[0].sha256 == sha256_text("# style\nbe clear\n")

    stamp = loader.stamp().to_dict()
    assert stamp["source"].startswith("local:")
    assert stamp["files"]["stages/draft.md"] == docs[1].sha256
    assert stamp["commit_sha"].startswith("localtree-")


def test_stamp_only_records_files_the_run_actually_read(spec_dir):
    loader = SpecLoader(LocalSpecSource(spec_dir))
    loader.load_many(["stages/draft.md"])
    assert list(loader.stamp().files) == ["stages/draft.md"]


def test_tree_digest_is_stable_and_content_sensitive(spec_dir):
    source = LocalSpecSource(spec_dir)
    first = source.resolve_commit_sha()
    assert first == LocalSpecSource(spec_dir).resolve_commit_sha()

    (spec_dir / "stages" / "draft.md").write_text(
        "# draft spec\nwrite it better\n", encoding="utf-8"
    )
    assert LocalSpecSource(spec_dir).resolve_commit_sha() != first


def test_docs_are_cached_per_run(spec_dir):
    loader = SpecLoader(LocalSpecSource(spec_dir))
    first = loader.load_many(["stages/draft.md"])[0]
    (spec_dir / "stages" / "draft.md").write_text("changed mid-run\n", encoding="utf-8")
    second = loader.load_many(["stages/draft.md"])[0]
    assert second is first  # one run reads one version of a spec


def test_missing_spec_doc_is_reported(spec_dir):
    with pytest.raises(SpecSourceError, match="not found"):
        LocalSpecSource(spec_dir).load("stages/nope.md")


def test_missing_spec_dir_is_reported(tmp_path):
    with pytest.raises(SpecSourceError, match="not found"):
        LocalSpecSource(tmp_path / "nope")


def test_parse_local_forms(spec_dir):
    for spec in (f"local:{spec_dir.as_posix()}", str(spec_dir)):
        source = parse_spec_source(spec)
        assert isinstance(source, LocalSpecSource)


def test_parse_github_form_requires_a_pin():
    source = parse_spec_source("github:acme/curriculum-specs@v0.1")
    assert isinstance(source, GitHubSpecSource)
    assert source.repo == "acme/curriculum-specs"
    assert source.ref == "v0.1"
    assert source.describe == "github:acme/curriculum-specs@v0.1"

    with pytest.raises(SpecSourceError, match="pinned"):
        parse_spec_source("github:acme/curriculum-specs")


def test_parse_github_form_accepts_a_subdir():
    source = parse_spec_source("github:acme/repo/specs@v1.2")
    assert source.repo == "acme/repo"
    assert source.subdir == "specs"


def test_empty_spec_source_is_reported():
    with pytest.raises(SpecSourceError, match="empty"):
        parse_spec_source("")


def test_repo_dev_specs_cover_every_stage(repo_root, registry):
    """The shipped tree must satisfy every stage the pipeline runs.

    Every row routes through a skill folder now, so this resolves the chain
    the way the runner does and loads every file in it.
    """
    from lesson_engine.skillchain import resolve_spec_chain

    source = LocalSpecSource(repo_root / "specs")
    loader = SpecLoader(source)
    for slug in registry.pipeline.step_ids:
        step = registry.lookup(slug, "core", "concept")
        chain = resolve_spec_chain(step, source, phase="core", lesson_type="concept")
        assert chain, slug
        loader.load_many(list(chain))
    assert loader.stamp().files


# ---- the GitHub source, against the recording -------------------------------


def test_github_source_resolves_the_tag_and_stamps_every_sha(github):
    """The production path: tag -> commit SHA, plus a content SHA per file."""
    loader = SpecLoader(parse_spec_source(f"github:{GITHUB_REPO}@{GITHUB_TAG}"))
    docs = loader.load_many(["global/house_style.md", "stages/draft.md"])

    assert github, "the fetch code never ran"

    # the documents really came back over the (recorded) wire
    assert [d.path for d in docs] == ["global/house_style.md", "stages/draft.md"]
    assert docs[0].content == HOUSE_STYLE
    assert docs[1].content == DRAFT_SPEC

    stamp = loader.stamp().to_dict()

    # the tag was resolved to a commit, and the commit is what got stamped
    assert stamp["source"] == f"github:{GITHUB_REPO}@{GITHUB_TAG}"
    assert stamp["ref"] == GITHUB_TAG
    assert stamp["commit_sha"] == GITHUB_COMMIT

    # per-file SHAs are content digests -- not the commit, not each other
    assert stamp["files"] == {
        "global/house_style.md": sha256_text(HOUSE_STYLE),
        "stages/draft.md": sha256_text(DRAFT_SPEC),
    }
    assert GITHUB_COMMIT not in stamp["files"].values()
    assert docs[0].sha256 != docs[1].sha256

    # files are fetched from the pinned commit, never from the movable tag
    raw_calls = [url for url, _ in github if "raw.githubusercontent.com" in url]
    assert len(raw_calls) == 2
    assert all(GITHUB_COMMIT in url for url in raw_calls)
    assert not any(f"/{GITHUB_TAG}/" in url for url in raw_calls)


def test_github_file_shas_track_content(github):
    """Change a byte and the file SHA moves; the commit SHA does not."""
    loader = SpecLoader(parse_spec_source(f"github:{GITHUB_REPO}@{GITHUB_TAG}"))
    before = loader.load_many(["stages/draft.md"])[0].sha256

    RECORDED[f"{RAW}/stages/draft.md"] = DRAFT_SPEC + "One more rule.\n"
    try:
        after = SpecLoader(parse_spec_source(f"github:{GITHUB_REPO}@{GITHUB_TAG}"))
        doc = after.load_many(["stages/draft.md"])[0]
        assert doc.sha256 != before
        assert doc.sha256 == sha256_text(doc.content)
        assert after.stamp().commit_sha == GITHUB_COMMIT
    finally:
        RECORDED[f"{RAW}/stages/draft.md"] = DRAFT_SPEC


def test_github_source_resolves_the_commit_once_per_run(github):
    loader = SpecLoader(parse_spec_source(f"github:{GITHUB_REPO}@{GITHUB_TAG}"))
    loader.load_many(["global/house_style.md"])
    loader.load_many(["stages/draft.md"])
    loader.stamp()

    assert [url for url, _ in github].count(COMMITS_URL) == 1


def test_github_source_sends_the_token_in_a_header_only(github):
    source = GitHubSpecSource(repo=GITHUB_REPO, ref=GITHUB_TAG, token="ghp-secret")
    SpecLoader(source).load_many(["stages/draft.md"])

    assert all(headers["Authorization"] == "Bearer ghp-secret" for _, headers in github)
    # a credential must never ride in a URL
    assert not any("ghp-secret" in url for url, _ in github)


def test_github_source_without_a_token_sends_no_authorization(github):
    SpecLoader(GitHubSpecSource(repo=GITHUB_REPO, ref=GITHUB_TAG)).load_many(["stages/draft.md"])
    assert all("Authorization" not in headers for _, headers in github)


def test_github_unresolvable_ref_is_reported(github):
    source = GitHubSpecSource(repo=GITHUB_REPO, ref="v9.9")
    with pytest.raises(SpecSourceError, match="could not resolve"):
        source.resolve_commit_sha()


def test_github_missing_spec_doc_is_reported(github):
    source = GitHubSpecSource(repo=GITHUB_REPO, ref=GITHUB_TAG)
    with pytest.raises(SpecSourceError, match="not found"):
        source.load("stages/nope.md")


def test_github_subdir_is_prefixed_onto_the_fetch(github):
    source = GitHubSpecSource(repo=GITHUB_REPO, ref=GITHUB_TAG, subdir="curriculum")
    with pytest.raises(SpecSourceError):
        source.load("stages/draft.md")

    fetched = [url for url, _ in github if "raw.githubusercontent.com" in url]
    assert fetched == [f"{RAW}/curriculum/stages/draft.md"]
