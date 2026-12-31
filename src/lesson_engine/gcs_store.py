"""Google Cloud Storage seam for persistent run directory storage.

Allows uploading, syncing, and archiving run directories, stage outputs, and
emit manifests to Cloud Storage (gs://<bucket>/runs/<run-id>/) while
preserving local disk semantics for offline development and testing.
"""

from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
from typing import Any, Protocol

from .errors import RunStoreError
from .runstore import RunArtifactMirror


class _MirrorConfig(Protocol):
    @property
    def runs_bucket(self) -> str | None: ...

    def get(self, key: str, default: Any = None) -> Any: ...


def build_run_mirror(config: _MirrorConfig) -> RunArtifactMirror | None:
    """Return the configured durable run mirror, or ``None`` for local-only runs.

    Only ``LESSON_ENGINE_RUNS_BUCKET`` enables mirroring. No other bucket the
    deployment owns is reused implicitly; the GCS client is imported lazily on
    first upload, so an unset bucket costs nothing.
    """
    bucket = config.runs_bucket
    if bucket is None:
        return None
    return GCSRunArtifactMirror.from_bucket(bucket, project=config.get("gcp_project"))


class GCSStorageClient:
    """Wrapper around Google Cloud Storage client with lazy initialization."""

    def __init__(self, bucket_name: str, *, project: str | None = None, client: Any = None):
        self.bucket_name = bucket_name.removeprefix("gs://").split("/")[0]
        self.project = project
        self._client = client

    @property
    def client(self) -> Any:
        if self._client is None:
            try:
                import google.cloud.storage as storage

                self._client = storage.Client(project=self.project)
            except ImportError:
                raise RunStoreError(
                    "Install GCS support with: uv add google-cloud-storage"
                ) from None
        return self._client

    def upload_file(self, local_path: str | Path, remote_blob_name: str) -> str:
        """Upload a local file to GCS."""
        local = Path(local_path)
        if not local.exists():
            raise RunStoreError(f"Local file does not exist: {local}")
        bucket = self.client.bucket(self.bucket_name)
        blob = bucket.blob(remote_blob_name)
        blob.upload_from_filename(str(local))
        return f"gs://{self.bucket_name}/{remote_blob_name}"

    def upload_json(self, data: Any, remote_blob_name: str) -> str:
        """Upload serialized JSON data directly to GCS."""
        bucket = self.client.bucket(self.bucket_name)
        blob = bucket.blob(remote_blob_name)
        blob.upload_from_string(
            json.dumps(data, indent=2, ensure_ascii=False),
            content_type="application/json",
        )
        return f"gs://{self.bucket_name}/{remote_blob_name}"

    def download_json(self, remote_blob_name: str) -> Any:
        """Download and parse JSON data from GCS."""
        bucket = self.client.bucket(self.bucket_name)
        blob = bucket.blob(remote_blob_name)
        content = blob.download_as_text()
        return json.loads(content)

    def sync_run_directory(self, local_run_dir: str | Path, remote_prefix: str) -> list[str]:
        """Recursively sync all files in a local run directory to GCS."""
        root = Path(local_run_dir)
        if not root.is_dir():
            raise RunStoreError(f"Local run directory does not exist: {root}")

        uploaded = []
        for file_path in root.rglob("*"):
            if file_path.is_file():
                rel = file_path.relative_to(root).as_posix()
                blob_name = f"{remote_prefix.rstrip('/')}/{rel}"
                uri = self.upload_file(file_path, blob_name)
                uploaded.append(uri)
        return uploaded


class GCSRunArtifactMirror:
    """:class:`~lesson_engine.runstore.RunArtifactMirror` backed by Cloud Storage.

    Every run-relative file lands at ``<prefix>/<run_id>/<relpath>``. ``restore``
    pulls the whole run back beneath ``<root>/<run_id>`` so a replacement
    container can resume from where the previous one stopped. Upload and download
    failures propagate: a mirror that silently drops writes would leave the
    durable copy behind the local one with nothing to say so.
    """

    def __init__(self, storage: GCSStorageClient, *, prefix: str = "runs"):
        self.storage = storage
        self.prefix = prefix.strip("/")

    @classmethod
    def from_bucket(
        cls, bucket: str, *, prefix: str = "runs", project: str | None = None
    ) -> GCSRunArtifactMirror:
        return cls(GCSStorageClient(bucket, project=project), prefix=prefix)

    @property
    def bucket_name(self) -> str:
        return self.storage.bucket_name

    def _run_prefix(self, run_id: str) -> str:
        if not run_id or "/" in run_id or run_id in {".", ".."}:
            raise RunStoreError(f"unsafe run id for mirroring: {run_id!r}")
        return f"{self.prefix}/{run_id}/" if self.prefix else f"{run_id}/"

    @staticmethod
    def _safe_relpath(relpath: str) -> PurePosixPath:
        normalized = relpath.replace("\\", "/")
        rel = PurePosixPath(normalized)
        segments = normalized.split("/")
        if (
            not relpath
            or rel.is_absolute()
            or any(segment in {"", ".", ".."} for segment in segments)
            or any(part in {".", ".."} for part in rel.parts)
        ):
            raise RunStoreError(f"unsafe run-relative artifact path: {relpath!r}")
        return rel

    def write(self, run_id: str, relpath: str, local_path: Path) -> None:
        rel = self._safe_relpath(relpath)
        self.storage.upload_file(local_path, f"{self._run_prefix(run_id)}{rel.as_posix()}")

    def uri(self, run_id: str, relpath: str) -> str:
        """The ``gs://`` address :meth:`write` puts ``relpath`` at. No network."""
        rel = self._safe_relpath(relpath)
        return f"gs://{self.storage.bucket_name}/{self._run_prefix(run_id)}{rel.as_posix()}"

    def restore(self, run_id: str, root: Path) -> Path | None:
        run_prefix = self._run_prefix(run_id)
        blobs = list(self.storage.client.list_blobs(self.storage.bucket_name, prefix=run_prefix))
        if not blobs:
            return None
        target = Path(root) / run_id
        target_resolved = target.resolve()
        for blob in blobs:
            name: str = blob.name
            if not name.startswith(run_prefix):
                raise RunStoreError(f"remote artifact {name!r} is outside {run_prefix!r}")
            rel = self._safe_relpath(name[len(run_prefix) :])
            destination = target / Path(*rel.parts)
            if target_resolved not in destination.resolve().parents:
                raise RunStoreError(f"remote artifact {name!r} escapes the run directory")
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(blob.download_as_bytes())
        return target


class GCSObjectReader:
    """Read one Cloud Storage object's bytes; the ``gcs`` source-bundle reader.

    Matches :data:`lesson_engine.source_bundle.GCSObjectReaderFn`. The client
    is created on first use so constructing the reader never imports Google
    libraries or needs credentials -- a local run with no ``gcs`` bundle pays
    nothing for having it wired.
    """

    def __init__(self, *, project: str | None = None, client: Any = None):
        self.project = project
        self._client = client

    def __call__(self, bucket: str, name: str) -> bytes:
        storage = GCSStorageClient(bucket, project=self.project, client=self._client)
        self._client = storage.client
        blob = self._client.bucket(storage.bucket_name).blob(name)
        data = blob.download_as_bytes()
        return bytes(data)
