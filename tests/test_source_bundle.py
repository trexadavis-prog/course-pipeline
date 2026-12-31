"""Source bundles are loaded content, not pointer text.

Only approved kinds load (inline, repository-relative path, Cloud Storage via
an injected reader); every document is hashed; the bundle hash is recorded on
the run and re-checked on resume. A named non-text document loads as an
attachment: hashed and listed, never decoded into the prompt.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lesson_engine.approvals import StubOversightHook
from lesson_engine.errors import JobFileError, SourceBundleError
from lesson_engine.gcs_store import GCSObjectReader
from lesson_engine.job import JobFile, SourceBundle
from lesson_engine.source_bundle import (
    DEFAULT_MAX_BYTES,
    LoadedSourceBundle,
    SourceBundleLoader,
    sha256_bytes,
)


def bundle(kind="inline", location="topic: rivers", **kw) -> SourceBundle:
    return SourceBundle(kind=kind, location=location, **kw)


def write(path: Path, text: str) -> None:
    """Byte-exact fixture files: hashes must not depend on the host's newline."""
    path.write_bytes(text.encode("utf-8"))


@pytest.fixture
def root(tmp_path):
    repo = tmp_path / "repo"
    (repo / "material" / "nested").mkdir(parents=True)
    write(repo / "material" / "b.md", "second\n")
    write(repo / "material" / "a.md", "first\n")
    (repo / "material" / "image.png").write_bytes(bytes([0x89]) + b"PNG")
    write(repo / "material" / "nested" / "c.txt", "third\n")
    write(repo / "ref.md", "reference\n")
    write(tmp_path / "outside.md", "outside\n")
    return repo


# --- the job side ---------------------------------------------------------


def test_only_approved_kinds_are_accepted(job_dict):
    job_dict["source_bundle"] = {"kind": "url", "location": "https://example.invalid/x"}
    with pytest.raises(JobFileError, match="kind"):
        JobFile.from_dict(job_dict)


def test_a_bundle_carries_an_optional_version_and_hash(job_dict):
    digest = "f" * 64
    job_dict["source_bundle"].update({"version": "2026-09", "sha256": digest.upper()})
    job = JobFile.from_dict(job_dict)
    assert job.source_bundle.version == "2026-09"
    assert job.source_bundle.sha256 == digest
    assert job.to_dict()["source_bundle"]["sha256"] == digest
    job_dict["source_bundle"]["sha256"] = "short"
    with pytest.raises(JobFileError, match="sha256"):
        JobFile.from_dict(job_dict)


# --- inline ---------------------------------------------------------------


def test_inline_content_is_the_document(root):
    loaded = SourceBundleLoader(root).load(bundle(notes="pilot", version="v1"))
    assert [doc.name for doc in loaded.documents] == ["inline"]
    assert loaded.documents[0].text == "topic: rivers"
    assert loaded.documents[0].sha256 == sha256_bytes(b"topic: rivers")
    assert loaded.sha256 == LoadedSourceBundle.bundle_hash(loaded.documents)
    record = loaded.to_record()
    assert record["documents"] == [
        {"name": "inline", "sha256": loaded.documents[0].sha256, "bytes": 13}
    ]
    assert "text" not in json.dumps(record)
    rendered = loaded.render_for_agent()
    assert "Source bundle version: v1" in rendered
    assert "Source notes: pilot" in rendered
    assert "--- BEGIN SOURCE inline" in rendered
    assert "topic: rivers" in rendered


def test_inline_bundles_cannot_point_at_reference_docs(root):
    with pytest.raises(SourceBundleError, match="reference_docs"):
        SourceBundleLoader(root).load(bundle(reference_docs=("ref.md",)))


# --- path -----------------------------------------------------------------


def test_a_directory_loads_its_text_files_sorted_and_skips_binaries(root):
    loaded = SourceBundleLoader(root).load(bundle("path", "material"))
    assert [doc.name for doc in loaded.documents] == [
        "material/a.md",
        "material/b.md",
        "material/nested/c.txt",
    ]
    assert loaded.documents[0].text == "first\n"


def test_a_single_file_and_reference_docs_load_once_each(root):
    loaded = SourceBundleLoader(root).load(
        bundle("path", "material/a.md", reference_docs=("ref.md", "material/a.md"))
    )
    assert [doc.name for doc in loaded.documents] == ["material/a.md", "ref.md"]


def test_a_named_non_text_reference_doc_is_recorded_not_decoded(root):
    """Real candidate material names PDFs and images; those are not text.

    Refusing the whole bundle would make an ordinary evidence PDF a hard stop,
    and dropping it silently would let a run claim material it never bound. So
    it is recorded by identity and listed to the agent as unread.
    """
    loaded = SourceBundleLoader(root).load(
        bundle("path", "material/a.md", reference_docs=("material/image.png",))
    )
    assert [doc.name for doc in loaded.documents] == ["material/a.md"]
    assert [att.name for att in loaded.attachments] == ["material/image.png"]
    attachment = loaded.attachments[0]
    assert attachment.sha256 == sha256_bytes(bytes([0x89]) + b"PNG")
    assert attachment.size == 4
    assert loaded.to_record()["attachments"] == [
        {"name": "material/image.png", "sha256": attachment.sha256, "bytes": 4}
    ]

    rendered = loaded.render_for_agent()
    assert "--- BEGIN SOURCE material/image.png" not in rendered
    assert "never read as text" in rendered
    assert f"material/image.png (sha256={attachment.sha256} bytes=4)" in rendered


def test_an_attachment_binds_the_bundle_hash_and_a_text_document_still_must_decode(root):
    text_only = SourceBundleLoader(root).load(bundle("path", "material/a.md"))
    with_attachment = SourceBundleLoader(root).load(
        bundle("path", "material/a.md", reference_docs=("material/image.png",))
    )
    assert with_attachment.sha256 != text_only.sha256
    assert with_attachment.sha256 == LoadedSourceBundle.bundle_hash(
        with_attachment.documents, with_attachment.attachments
    )
    # No attachments hashes exactly as it did before attachments existed.
    assert text_only.sha256 == LoadedSourceBundle.bundle_hash(text_only.documents)

    # A .md file that does not decode is still corrupt source text, not an
    # attachment: the suffix says it was meant to be read.
    (root / "broken.md").write_bytes(b"caf" + bytes([0xE9]))
    with pytest.raises(SourceBundleError, match="not UTF-8"):
        SourceBundleLoader(root).load(
            bundle("path", "material/a.md", reference_docs=("broken.md",))
        )


def test_an_oversized_attachment_is_refused_by_size_before_it_is_read(root):
    (root / "big.pdf").write_bytes(b"%PDF" + b"x" * 100)
    with pytest.raises(SourceBundleError, match=r"attachment 'big.pdf' exceeds 50 bytes"):
        SourceBundleLoader(root, max_bytes=50).load(
            bundle("path", "material/a.md", reference_docs=("big.pdf",))
        )


def test_a_documents_identity_does_not_depend_on_its_line_endings(root):
    """A checkout's newline policy is not part of a document's content.

    One committed file arrives as CRLF on a Windows clone and LF on a Linux
    one. If that reached the hash, a bundle pinned on one machine would look
    tampered with on the other -- and because the loaded text is part of the
    agent request fingerprint, the same job would generate different lessons
    on different machines.
    """
    (root / "material" / "crlf.md").write_bytes(b"line one\r\nline two\r\n")
    with_crlf = SourceBundleLoader(root).load(bundle("path", "material/crlf.md"))
    (root / "material" / "crlf.md").write_bytes(b"line one\nline two\n")
    with_lf = SourceBundleLoader(root).load(bundle("path", "material/crlf.md"))

    assert with_crlf.sha256 == with_lf.sha256
    assert with_crlf.documents[0].sha256 == with_lf.documents[0].sha256
    assert with_crlf.documents[0].text == "line one\nline two\n"
    assert "\r" not in with_crlf.render_for_agent()


def test_the_document_hash_is_the_content_hash_whatever_the_kind(root):
    by_path = SourceBundleLoader(root).load(bundle("path", "ref.md"))

    def reader(bucket, name):
        return b"reference\n"

    by_gcs = SourceBundleLoader(root, gcs_reader=reader).load(bundle("gcs", "gs://b/ref.md"))
    assert by_path.documents[0].sha256 == by_gcs.documents[0].sha256
    # Names differ (they say where the text came from), so the bundle hash differs.
    assert by_path.sha256 != by_gcs.sha256


@pytest.mark.parametrize(
    "location, match",
    [
        ("", "must not be empty"),
        ("/etc/passwd", "absolute"),
        ("C:/Windows/win.ini", "absolute"),
        ("../outside.md", r"\.\."),
        ("material/../../outside.md", r"\.\."),
        ("material/missing.md", "does not exist"),
    ],
)
def test_paths_that_leave_the_repository_or_do_not_exist_are_refused(root, location, match):
    with pytest.raises(SourceBundleError, match=match):
        SourceBundleLoader(root).load(bundle("path", location))


def test_a_symlink_escaping_the_root_is_refused(root, tmp_path):
    link = root / "escape"
    try:
        link.symlink_to(tmp_path / "outside.md")
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable here")
    with pytest.raises(SourceBundleError, match="outside the repository root"):
        SourceBundleLoader(root).load(bundle("path", "escape"))


def test_a_reference_doc_must_be_a_file(root):
    with pytest.raises(SourceBundleError, match=r"reference_docs\[0\]"):
        SourceBundleLoader(root).load(bundle("path", "ref.md", reference_docs=("material",)))


def test_an_empty_directory_is_not_a_bundle(root):
    (root / "empty").mkdir()
    with pytest.raises(SourceBundleError, match="no text documents"):
        SourceBundleLoader(root).load(bundle("path", "empty"))


# --- integrity ------------------------------------------------------------


def test_a_declared_hash_must_match_the_loaded_content(root):
    loader = SourceBundleLoader(root)
    loaded = loader.load(bundle("path", "material"))
    pinned = loader.load(bundle("path", "material", sha256=loaded.sha256))
    assert pinned.sha256 == loaded.sha256
    assert pinned.declared_sha256 == loaded.sha256
    with pytest.raises(SourceBundleError, match="does not match its declared sha256"):
        loader.load(bundle("path", "material", sha256="0" * 64))


def test_oversized_and_non_utf8_material_is_refused(root):
    (root / "big.md").write_text("x" * 100, encoding="utf-8")
    with pytest.raises(SourceBundleError, match="exceeds 50 bytes"):
        SourceBundleLoader(root, max_bytes=50).load(bundle("path", "big.md"))
    with pytest.raises(SourceBundleError, match="the limit is 8 bytes"):
        SourceBundleLoader(root, max_bytes=8).load(bundle("path", "material"))
    (root / "latin.md").write_bytes(b"caf" + bytes([0xE9]))
    with pytest.raises(SourceBundleError, match="not UTF-8"):
        SourceBundleLoader(root).load(bundle("path", "latin.md"))
    assert DEFAULT_MAX_BYTES == 4 * 1024 * 1024


# --- gcs ------------------------------------------------------------------


class FakeObjects:
    def __init__(self, objects):
        self.objects = objects
        self.calls = []

    def __call__(self, bucket, name):
        self.calls.append((bucket, name))
        try:
            return self.objects[(bucket, name)]
        except KeyError:
            raise FileNotFoundError(f"{bucket}/{name}") from None


def test_gcs_bundles_read_through_the_injected_reader(root):
    reader = FakeObjects(
        {
            ("b", "maps/geo.md"): b"map\n",
            ("b", "maps/extra.md"): b"extra\n",
            ("other", "x.md"): b"other\n",
        }
    )
    loaded = SourceBundleLoader(root, gcs_reader=reader).load(
        bundle(
            "gcs",
            "gs://b/maps/geo.md",
            reference_docs=("maps/extra.md", "gs://other/x.md", "gs://b/maps/geo.md"),
        )
    )
    assert [doc.name for doc in loaded.documents] == [
        "gs://b/maps/geo.md",
        "gs://b/maps/extra.md",
        "gs://other/x.md",
    ]
    assert reader.calls == [("b", "maps/geo.md"), ("b", "maps/extra.md"), ("other", "x.md")]


def test_a_non_text_gcs_reference_doc_is_hashed_as_an_attachment(root):
    """Cloud Storage holds the deployed candidate material, binaries included.

    The rule the local loader follows has to hold there too: a named non-text
    object is recorded by identity and size, and its bytes are never decoded
    into the prompt.
    """
    evidence = b"%PDF-1.7 not text\xff\xfe"
    reader = FakeObjects({("b", "maps/geo.md"): b"map\n", ("b", "maps/evidence.pdf"): evidence})
    loaded = SourceBundleLoader(root, gcs_reader=reader).load(
        bundle("gcs", "gs://b/maps/geo.md", reference_docs=("maps/evidence.pdf",))
    )

    assert [doc.name for doc in loaded.documents] == ["gs://b/maps/geo.md"]
    attachment = loaded.attachments[0]
    assert attachment.name == "gs://b/maps/evidence.pdf"
    assert attachment.sha256 == sha256_bytes(evidence)
    assert attachment.size == len(evidence)

    # the object is announced, never quoted.
    prompt = loaded.render_for_agent()
    before_attachments = prompt.split("SOURCE ATTACHMENTS")[0]
    assert "evidence.pdf" not in before_attachments
    assert "%PDF" not in prompt


def test_a_gcs_bundle_without_a_reader_is_an_error_not_a_skip(root):
    with pytest.raises(SourceBundleError, match="needs a configured Cloud Storage reader"):
        SourceBundleLoader(root).load(bundle("gcs", "gs://b/x.md"))


@pytest.mark.parametrize(
    "location, match",
    [
        ("s3://b/x.md", "gs://bucket/object"),
        ("gs:///x.md", "no bucket"),
        ("gs://b", "unsafe or empty object"),
        ("gs://b/../x.md", "unsafe or empty object"),
        ("gs://b/a//b.md", "unsafe or empty object"),
    ],
)
def test_bad_gcs_uris_are_refused(root, location, match):
    reader = FakeObjects({})
    with pytest.raises(SourceBundleError, match=match):
        SourceBundleLoader(root, gcs_reader=reader).load(bundle("gcs", location))


def test_a_reader_failure_is_reported_as_a_bundle_error(root):
    loader = SourceBundleLoader(root, gcs_reader=FakeObjects({}))
    with pytest.raises(SourceBundleError, match=r"could not read gs://b/missing\.md"):
        loader.load(bundle("gcs", "gs://b/missing.md"))


def test_the_object_reader_uses_one_client_for_every_bucket():
    class FakeBlob:
        def __init__(self, name):
            self.name = name

        def download_as_bytes(self):
            return bytearray(f"data:{self.name}".encode())

    class FakeBucket:
        def __init__(self, name):
            self.name = name

        def blob(self, name):
            return FakeBlob(f"{self.name}/{name}")

    class FakeClient:
        def __init__(self):
            self.buckets = []

        def bucket(self, name):
            self.buckets.append(name)
            return FakeBucket(name)

    client = FakeClient()
    reader = GCSObjectReader(project="proj", client=client)
    assert reader("b1", "x.md") == b"data:b1/x.md"
    assert reader("gs://b2/ignored", "y.md") == b"data:b2/y.md"
    assert client.buckets == ["b1", "b2"]


# --- what a run records ---------------------------------------------------


def test_a_run_records_the_bundle_identity_and_never_its_text(job, engine_factory):
    engine = engine_factory(job)
    result = engine.start(job, run_id="run-bundle")

    run_dir = Path(result.run_dir)
    record = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    on_disk = json.loads((run_dir / "source_bundle.json").read_text(encoding="utf-8"))
    assert record["source_bundle"] == on_disk
    assert on_disk["kind"] == "path"
    assert on_disk["location"] == "examples/source_bundle"
    assert len(on_disk["sha256"]) == 64
    assert on_disk["documents"]
    assert all(set(doc) == {"name", "sha256", "bytes"} for doc in on_disk["documents"])
    # The agent received the material itself, not a pointer to it.
    request = (run_dir / "stages" / "stage-1-skill-1" / "generation_request.json").read_text(
        encoding="utf-8"
    )
    assert "--- BEGIN SOURCE examples/source_bundle/" in request


def test_a_rejected_bundle_fails_the_run_before_any_stage(job_dict, engine_factory):
    job_dict["source_bundle"] = {"kind": "path", "location": "examples/does-not-exist"}
    job = JobFile.from_dict(job_dict)
    engine = engine_factory(job)
    result = engine.start(job, run_id="run-rejected")

    assert result.status == "failed"
    assert "source bundle rejected" in result.message
    run_dir = Path(result.run_dir)
    record = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert record["source_bundle"] is None
    assert any(note["event"] == "source_bundle_rejected" for note in record["history"])
    stages = run_dir / "stages"
    assert not stages.exists() or not any(stages.rglob("*"))


def test_a_resume_whose_material_changed_is_refused(job_dict, engine_factory, tmp_path):
    repo = tmp_path / "repo"
    material = repo / "material"
    material.mkdir(parents=True)
    (material / "a.md").write_text("first draft of the material\n", encoding="utf-8")
    job_dict["source_bundle"] = {"kind": "path", "location": "material"}
    job = JobFile.from_dict(job_dict)

    engine = engine_factory(job, source_bundle_loader=SourceBundleLoader(repo))
    engine.oversight = StubOversightHook(pause_before={"stage-1-skill-1.2"})
    halted = engine.start(job, run_id="run-changed")
    assert halted.status == "halted", halted.message

    (material / "a.md").write_text("someone edited the material\n", encoding="utf-8")
    replacement = engine_factory(job, source_bundle_loader=SourceBundleLoader(repo))
    resumed = replacement.resume("run-changed")
    assert resumed.status == "failed"
    assert "source bundle content changed" in resumed.message
    record = json.loads((Path(halted.run_dir) / "run.json").read_text(encoding="utf-8"))
    assert any(note["event"] == "source_bundle_changed" for note in record["history"])
