"""Spec loading with SHA stamping, so any run can be reproduced exactly.

Two sources ship today:

* ``github:owner/repo@tag`` -- the production source. The tag is resolved to a
  commit SHA once per run; every file additionally carries its own content SHA.
* ``local:./specs`` -- the dev fallback. The real spec docs do not exist in
  GitHub yet (a later migration prompt produces them), but local runs are still
  stamped: the "commit" is a deterministic digest over the whole spec tree.

Either way, run metadata records enough to answer "which spec text produced
this lesson?".
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from .errors import SpecSourceError

SPEC_SUFFIXES = (".md", ".markdown", ".txt", ".yaml", ".yml", ".json")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class SpecDoc:
    """One spec document plus the SHA that pins its content."""

    path: str
    sha256: str
    content: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "sha256": self.sha256,
            "bytes": len(self.content.encode("utf-8")),
        }


@dataclass(frozen=True)
class SpecStamp:
    """The reproducibility record written into run metadata."""

    source: str
    ref: str | None
    commit_sha: str
    files: Mapping[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "ref": self.ref,
            "commit_sha": self.commit_sha,
            "files": dict(self.files),
        }


@runtime_checkable
class SpecSource(Protocol):
    """Where spec docs come from."""

    @property
    def describe(self) -> str: ...

    def resolve_commit_sha(self) -> str: ...

    def load(self, relpath: str) -> SpecDoc: ...

    def exists(self, relpath: str) -> bool: ...

    def list_dir(self, relpath: str) -> tuple[str, ...]: ...


class LocalSpecSource:
    """Dev fallback: read specs from a directory, stamp a tree digest."""

    def __init__(self, root: str | Path):
        self.root = Path(root)
        if not self.root.is_dir():
            raise SpecSourceError(f"local spec directory not found: {self.root}")
        self._commit: str | None = None

    @property
    def describe(self) -> str:
        return f"local:{self.root.as_posix()}"

    def resolve_commit_sha(self) -> str:
        """A deterministic digest over every spec file, standing in for a commit."""
        if self._commit is None:
            digest = hashlib.sha256()
            for path in sorted(
                p for p in self.root.rglob("*") if p.suffix.lower() in SPEC_SUFFIXES
            ):
                rel = path.relative_to(self.root).as_posix()
                digest.update(rel.encode("utf-8"))
                digest.update(sha256_text(path.read_text(encoding="utf-8")).encode("utf-8"))
            self._commit = f"localtree-{digest.hexdigest()}"
        return self._commit

    def load(self, relpath: str) -> SpecDoc:
        path = self.root / relpath
        if not path.is_file():
            raise SpecSourceError(f"spec doc {relpath!r} not found under {self.root}")
        content = path.read_text(encoding="utf-8")
        return SpecDoc(path=relpath, sha256=sha256_text(content), content=content)

    def exists(self, relpath: str) -> bool:
        return (self.root / relpath).is_file()

    def list_dir(self, relpath: str) -> tuple[str, ...]:
        """Relpaths of the spec files directly under a directory, sorted."""
        directory = self.root / relpath
        if not directory.is_dir():
            return ()
        return tuple(
            sorted(
                f"{relpath.rstrip('/')}/{p.name}"
                for p in directory.iterdir()
                if p.is_file() and p.suffix.lower() in SPEC_SUFFIXES
            )
        )


class GitHubSpecSource:
    """Production source: spec docs pinned to a tag or release.

    Network access happens only here, and only for ``model=real`` style runs --
    tests never construct this class.
    """

    API = "https://api.github.com"

    def __init__(self, repo: str, ref: str, *, token: str | None = None, subdir: str = ""):
        if "/" not in repo:
            raise SpecSourceError("github spec repo must be given as 'owner/name'")
        self.repo = repo
        self.ref = ref
        self.token = token
        self.subdir = subdir.strip("/")
        self._commit: str | None = None

    @property
    def describe(self) -> str:
        return f"github:{self.repo}@{self.ref}"

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/vnd.github+json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def resolve_commit_sha(self) -> str:
        if self._commit is None:
            import requests

            url = f"{self.API}/repos/{self.repo}/commits/{self.ref}"
            response = requests.get(url, headers=self._headers(), timeout=30)
            if response.status_code != 200:
                raise SpecSourceError(
                    f"could not resolve {self.describe}: HTTP {response.status_code} {response.text[:200]}"
                )
            self._commit = response.json()["sha"]
        return self._commit

    def load(self, relpath: str) -> SpecDoc:
        import requests

        commit = self.resolve_commit_sha()
        full = f"{self.subdir}/{relpath}" if self.subdir else relpath
        url = f"https://raw.githubusercontent.com/{self.repo}/{commit}/{full}"
        response = requests.get(url, headers=self._headers(), timeout=30)
        if response.status_code != 200:
            raise SpecSourceError(
                f"spec doc {full!r} not found in {self.repo}@{commit}: HTTP {response.status_code}"
            )
        content = response.text
        return SpecDoc(path=relpath, sha256=sha256_text(content), content=content)

    def exists(self, relpath: str) -> bool:  # pragma: no cover - network
        import requests

        commit = self.resolve_commit_sha()
        full = f"{self.subdir}/{relpath}" if self.subdir else relpath
        url = f"https://raw.githubusercontent.com/{self.repo}/{commit}/{full}"
        return requests.head(url, headers=self._headers(), timeout=30).status_code == 200

    def list_dir(self, relpath: str) -> tuple[str, ...]:  # pragma: no cover - network
        import requests

        commit = self.resolve_commit_sha()
        full = f"{self.subdir}/{relpath}" if self.subdir else relpath
        url = f"{self.API}/repos/{self.repo}/contents/{full}?ref={commit}"
        response = requests.get(url, headers=self._headers(), timeout=30)
        if response.status_code == 404:
            return ()
        if response.status_code != 200:
            raise SpecSourceError(
                f"could not list {full!r} in {self.repo}@{commit}: HTTP {response.status_code}"
            )
        prefix = f"{self.subdir}/" if self.subdir else ""
        return tuple(
            sorted(
                entry["path"][len(prefix) :]
                if prefix and entry["path"].startswith(prefix)
                else entry["path"]
                for entry in response.json()
                if entry.get("type") == "file"
                and Path(entry.get("name", "")).suffix.lower() in SPEC_SUFFIXES
            )
        )


class SpecLoader:
    """Caches loaded docs for a run and accumulates the SHA stamp."""

    def __init__(self, source: SpecSource):
        self.source = source
        self._cache: dict[str, SpecDoc] = {}

    def load_many(self, relpaths: tuple[str, ...] | list[str]) -> list[SpecDoc]:
        docs = []
        for relpath in relpaths:
            if relpath not in self._cache:
                self._cache[relpath] = self.source.load(relpath)
            docs.append(self._cache[relpath])
        return docs

    def stamp(self) -> SpecStamp:
        describe = self.source.describe
        ref = describe.split("@", 1)[1] if "@" in describe else None
        return SpecStamp(
            source=describe,
            ref=ref,
            commit_sha=self.source.resolve_commit_sha(),
            files={path: doc.sha256 for path, doc in sorted(self._cache.items())},
        )


def parse_spec_source(
    spec: str,
    *,
    token: str | None = None,
    cwd: Path | None = None,
) -> SpecSource:
    """Build a spec source from a CLI/job-file string.

    Accepted forms::

        local:./specs
        ./specs                  (bare paths are treated as local)
        github:owner/repo@v0.1
    """
    spec = (spec or "").strip()
    if not spec:
        raise SpecSourceError("spec source is empty")

    if spec.startswith("github:"):
        remainder = spec[len("github:") :]
        if "@" not in remainder:
            raise SpecSourceError("github spec source must be pinned: github:owner/repo@tag")
        repo, ref = remainder.rsplit("@", 1)
        subdir = ""
        if repo.count("/") > 1:
            owner, name, subdir = repo.split("/", 2)
            repo = f"{owner}/{name}"
        return GitHubSpecSource(repo=repo, ref=ref, token=token, subdir=subdir)

    path = spec[len("local:") :] if spec.startswith("local:") else spec
    root = Path(path)
    if not root.is_absolute() and cwd is not None:
        root = cwd / root
    return LocalSpecSource(root)
