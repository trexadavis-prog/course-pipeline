"""Typed source-bundle loading: pointer in, verified content out.

A job's ``source_bundle`` is a pointer -- a kind and a location. Before this
module existed the pointer text itself was what reached the stage agent, so
"the engine supports curriculum maps" would have meant "the engine tells the
agent where a map is". That is not support. :class:`SourceBundleLoader`
turns the pointer into :class:`LoadedSourceBundle`: the actual documents,
each with its sha256, plus one bundle hash a run records and a resume
re-checks.

Only deliberately approved sources load:

``inline``
    The ``location`` field *is* the content (a topic plus standards is the
    typical case). ``reference_docs`` is not allowed: an inline bundle has
    nothing to point at.
``path``
    Repository-relative only. The location is a text file or a directory of
    text files under the loader's root; ``reference_docs`` are further
    repository-relative files. Absolute paths, ``..`` segments, and anything
    that resolves outside the root are rejected -- the agent runtime's
    filesystem is not a source of lesson material.
``gcs``
    ``gs://bucket/object`` plus optional ``reference_docs`` naming further
    objects (full ``gs://`` URIs or names in the same bucket). Read through an
    injected reader so the loader itself never imports Google libraries; with
    no reader configured a ``gcs`` bundle is an error, not a silent skip.

Every kind is bounded (``max_bytes`` across the bundle) and the text it
carries is UTF-8 only. A ``sha256`` declared on the bundle must match the
loaded content exactly, and a mismatch is a
:class:`~lesson_engine.errors.SourceBundleError` before any model call.
Whatever the kind, the loaded bundle is what the agent receives.

Real candidate material also names non-text evidence -- a PDF of primary
sources, an image key. Those load as :class:`LoadedAttachment`: recorded by
name, size, and sha256, bound into the bundle hash, and listed to the agent as
present-but-unread. They are never decoded and never enter a prompt as text, so
a corrupt *text* document is still a hard stop while an attached PDF is not.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path, PurePosixPath
from typing import Any

from .errors import SourceBundleError
from .job import SourceBundle

#: A callable that returns the bytes of one Cloud Storage object.
GCSObjectReaderFn = Callable[[str, str], bytes]
#: What one kind's loader returns: text documents, then non-text attachments.
_LoadedPair = tuple[list["LoadedDocument"], list["LoadedAttachment"]]

DEFAULT_MAX_BYTES = 4 * 1024 * 1024
#: Suffixes that make a file lesson *source text*. A ``path`` directory bundle
#: picks up only these. A document named explicitly in ``reference_docs`` and
#: not matching one of these loads as an attachment instead -- identity
#: without text.
TEXT_SUFFIXES: frozenset[str] = frozenset(
    {".md", ".markdown", ".txt", ".json", ".yaml", ".yml", ".csv"}
)
INLINE_DOCUMENT_NAME = "inline"
GCS_SCHEME = "gs://"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _normalize_newlines(text: str) -> str:
    """CRLF and CR to LF, so a document reads the same on every platform."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _identity(data: bytes) -> bytes:
    """Already-read bytes as a reader, so `_attachment` has one signature."""
    return data


def _is_text_name(name: str) -> bool:
    """Whether a document name is lesson source text, by suffix alone."""
    return PurePosixPath(name).suffix.lower() in TEXT_SUFFIXES


@dataclass(frozen=True)
class LoadedDocument:
    """One text document of the bundle, named by where it came from."""

    name: str
    sha256: str
    text: str

    @property
    def size(self) -> int:
        return len(self.text.encode("utf-8"))

    def to_record(self) -> dict[str, Any]:
        return {"name": self.name, "sha256": self.sha256, "bytes": self.size}


@dataclass(frozen=True)
class LoadedAttachment:
    """One explicitly named non-text document: identity and size, no content.

    It exists so a named PDF or image is *recorded* rather than either silently
    dropped or mistaken for a corrupt text file. Replacing the file changes
    ``sha256``, which changes the bundle hash the run pinned.
    """

    name: str
    sha256: str
    size: int

    def to_record(self) -> dict[str, Any]:
        return {"name": self.name, "sha256": self.sha256, "bytes": self.size}


@dataclass(frozen=True)
class LoadedSourceBundle:
    """The bundle's documents plus the identity a run records.

    ``sha256`` is the hash of the ordered ``(name, sha256)`` pairs -- documents
    first, then attachments -- so it changes when any document's content, name,
    or order changes, and stays identical across kinds that deliver the same
    documents. A bundle with no attachments hashes exactly as it did before
    attachments existed.
    """

    kind: str
    location: str
    documents: tuple[LoadedDocument, ...]
    sha256: str
    attachments: tuple[LoadedAttachment, ...] = ()
    version: str | None = None
    declared_sha256: str | None = None
    notes: str | None = None
    reference_docs: tuple[str, ...] = field(default_factory=tuple)

    @staticmethod
    def bundle_hash(
        documents: Iterable[LoadedDocument],
        attachments: Iterable[LoadedAttachment] = (),
    ) -> str:
        parts = [f"{doc.name}\n{doc.sha256}" for doc in documents]
        parts += [f"{att.name}\n{att.sha256}" for att in attachments]
        return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()

    def to_record(self) -> dict[str, Any]:
        """Identity only -- never the text -- for ``run.json`` and manifests."""
        return {
            "kind": self.kind,
            "location": self.location,
            "reference_docs": list(self.reference_docs),
            "version": self.version,
            "declared_sha256": self.declared_sha256,
            "sha256": self.sha256,
            "documents": [doc.to_record() for doc in self.documents],
            "attachments": [att.to_record() for att in self.attachments],
            "notes": self.notes,
        }

    def render_for_agent(self) -> str:
        """The loaded content as the stage agent receives it."""
        head = [f"Source bundle: kind={self.kind} location={self.location} sha256={self.sha256}"]
        if self.version:
            head.append(f"Source bundle version: {self.version}")
        if self.notes:
            head.append(f"Source notes: {self.notes}")
        body: list[str] = []
        for doc in self.documents:
            body.append(f"--- BEGIN SOURCE {doc.name} (sha256={doc.sha256}) ---")
            body.append(doc.text.rstrip("\n"))
            body.append(f"--- END SOURCE {doc.name} ---")
        if self.attachments:
            body.append(
                "--- SOURCE ATTACHMENTS: recorded by identity, never read as text. "
                "Their contents are unknown to this run; do not describe them. ---"
            )
            body += [
                f"{att.name} (sha256={att.sha256} bytes={att.size})" for att in self.attachments
            ]
        return "\n".join(head + body)


class SourceBundleLoader:
    """Load approved source-bundle kinds beneath one repository root."""

    def __init__(
        self,
        root: str | Path,
        *,
        gcs_reader: GCSObjectReaderFn | None = None,
        max_bytes: int = DEFAULT_MAX_BYTES,
    ):
        self.root = Path(root).resolve()
        self.gcs_reader = gcs_reader
        self.max_bytes = max_bytes

    # ---- entry point ------------------------------------------------------
    def load(self, bundle: SourceBundle) -> LoadedSourceBundle:
        if bundle.kind == "inline":
            documents, attachments = self._load_inline(bundle)
        elif bundle.kind == "path":
            documents, attachments = self._load_path(bundle)
        elif bundle.kind == "gcs":
            documents, attachments = self._load_gcs(bundle)
        else:  # pragma: no cover - JobFile validation refuses other kinds first
            raise SourceBundleError(f"unsupported source_bundle.kind {bundle.kind!r}")

        if not documents:
            raise SourceBundleError(
                f"source bundle {bundle.kind}:{bundle.location} contains no text documents"
            )
        # Only text counts against the budget, because text is the prompt
        # payload. An attachment is bounded on its own in ``_attachment``.
        total = sum(doc.size for doc in documents)
        if total > self.max_bytes:
            raise SourceBundleError(
                f"source bundle is {total} bytes; the limit is {self.max_bytes} bytes"
            )
        digest = LoadedSourceBundle.bundle_hash(documents, attachments)
        if bundle.sha256 is not None and bundle.sha256 != digest:
            raise SourceBundleError(
                "source bundle content does not match its declared sha256 "
                f"(declared {bundle.sha256}, loaded {digest})"
            )
        return LoadedSourceBundle(
            kind=bundle.kind,
            location=bundle.location,
            documents=tuple(documents),
            sha256=digest,
            attachments=tuple(attachments),
            version=bundle.version,
            declared_sha256=bundle.sha256,
            notes=bundle.notes,
            reference_docs=tuple(bundle.reference_docs),
        )

    # ---- kinds ------------------------------------------------------------
    def _load_inline(self, bundle: SourceBundle) -> _LoadedPair:
        if bundle.reference_docs:
            raise SourceBundleError(
                "an inline source bundle carries its content in `location`; "
                "reference_docs is not allowed"
            )
        return [self._document(INLINE_DOCUMENT_NAME, bundle.location.encode("utf-8"))], []

    def _load_path(self, bundle: SourceBundle) -> _LoadedPair:
        target = self._safe_path(bundle.location, where="source_bundle.location")
        documents: list[LoadedDocument] = []
        attachments: list[LoadedAttachment] = []
        seen: set[str] = set()

        def add(path: Path, *, may_attach: bool = False) -> None:
            name = path.relative_to(self.root).as_posix()
            if name in seen:
                return
            seen.add(name)
            if may_attach and not _is_text_name(name):
                attachments.append(self._attachment(name, path.stat().st_size, path.read_bytes))
                return
            documents.append(self._document(name, path.read_bytes()))

        if target.is_dir():
            for path in sorted(p for p in target.rglob("*") if p.is_file()):
                if _is_text_name(path.name):
                    add(path)
        elif target.is_file():
            add(target)
        else:
            raise SourceBundleError(f"source_bundle.location {bundle.location!r} does not exist")

        for index, ref in enumerate(bundle.reference_docs):
            path = self._safe_path(ref, where=f"source_bundle.reference_docs[{index}]")
            if not path.is_file():
                raise SourceBundleError(
                    f"source_bundle.reference_docs[{index}] {ref!r} is not a file"
                )
            add(path, may_attach=True)
        return documents, attachments

    def _load_gcs(self, bundle: SourceBundle) -> _LoadedPair:
        reader = self.gcs_reader
        if reader is None:
            raise SourceBundleError(
                "source_bundle.kind gcs needs a configured Cloud Storage reader; "
                "none is available in this environment"
            )
        bucket, name = _split_gcs_uri(bundle.location, where="source_bundle.location")
        documents = [self._document(f"gs://{bucket}/{name}", self._read_gcs(reader, bucket, name))]
        attachments: list[LoadedAttachment] = []
        seen = {documents[0].name}
        for index, ref in enumerate(bundle.reference_docs):
            where = f"source_bundle.reference_docs[{index}]"
            if ref.startswith(GCS_SCHEME):
                ref_bucket, ref_name = _split_gcs_uri(ref, where=where)
            else:
                ref_bucket, ref_name = bucket, _safe_object_name(ref, where=where)
            full = f"gs://{ref_bucket}/{ref_name}"
            if full in seen:
                continue
            seen.add(full)
            data = self._read_gcs(reader, ref_bucket, ref_name)
            if _is_text_name(ref_name):
                documents.append(self._document(full, data))
            else:
                attachments.append(self._attachment(full, len(data), partial(_identity, data)))
        return documents, attachments

    @staticmethod
    def _read_gcs(reader: GCSObjectReaderFn, bucket: str, name: str) -> bytes:
        try:
            return reader(bucket, name)
        except SourceBundleError:
            raise
        except Exception as exc:
            raise SourceBundleError(f"could not read gs://{bucket}/{name}: {exc}") from exc

    # ---- helpers ----------------------------------------------------------
    def _document(self, name: str, data: bytes) -> LoadedDocument:
        if len(data) > self.max_bytes:
            raise SourceBundleError(f"source document {name!r} exceeds {self.max_bytes} bytes")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise SourceBundleError(f"source document {name!r} is not UTF-8 text") from exc
        text = _normalize_newlines(text)
        # Hash the normalized text, not the raw bytes: the same source document
        # checked out on Windows and on Linux is the same material, and a
        # checkout's line-ending policy must not change the bundle hash a run
        # pins, the prompt an agent receives, or -- through the request
        # fingerprint -- anything downstream of it. Specs get this for free by
        # reading text; a bundle reads bytes so non-UTF-8 material is an error
        # rather than mojibake, and so normalizes on its own.
        return LoadedDocument(name=name, sha256=sha256_bytes(text.encode("utf-8")), text=text)

    def _attachment(self, name: str, size: int, read: Callable[[], bytes]) -> LoadedAttachment:
        """Hash a non-text document without ever holding it as lesson text.

        ``size`` is checked before ``read`` runs, so an oversized attachment is
        an error rather than a large allocation.
        """
        if size > self.max_bytes:
            raise SourceBundleError(f"source attachment {name!r} exceeds {self.max_bytes} bytes")
        return LoadedAttachment(name=name, sha256=sha256_bytes(read()), size=size)

    def _safe_path(self, raw: str, *, where: str) -> Path:
        """A repository-relative path that stays beneath the root, or an error."""
        candidate = raw.strip().replace("\\", "/")
        if not candidate:
            raise SourceBundleError(f"{where} must not be empty")
        posix = PurePosixPath(candidate)
        if (
            posix.is_absolute()
            or Path(candidate).is_absolute()
            or (len(candidate) > 1 and candidate[1] == ":")
        ):
            raise SourceBundleError(f"{where} {raw!r} must be repository-relative, not absolute")
        if any(part == ".." for part in posix.parts):
            raise SourceBundleError(f"{where} {raw!r} must not contain '..'")
        resolved = (self.root / candidate).resolve()
        try:
            resolved.relative_to(self.root)
        except ValueError:
            raise SourceBundleError(
                f"{where} {raw!r} resolves outside the repository root"
            ) from None
        return resolved


def _split_gcs_uri(uri: str, *, where: str) -> tuple[str, str]:
    if not uri.startswith(GCS_SCHEME):
        raise SourceBundleError(f"{where} must be a gs://bucket/object URI (got {uri!r})")
    rest = uri[len(GCS_SCHEME) :]
    bucket, _, name = rest.partition("/")
    if not bucket or "/" in bucket:
        raise SourceBundleError(f"{where} {uri!r} has no bucket")
    return bucket, _safe_object_name(name, where=where)


def _safe_object_name(name: str, *, where: str) -> str:
    segments = name.split("/")
    if not name or any(segment in {"", ".", ".."} for segment in segments):
        raise SourceBundleError(f"{where} names an unsafe or empty object path: {name!r}")
    return name
