"""Loading the gate configs that live in the repo.

Config is code: every number, phrase list, and label pattern the gate suite
enforces is a file under ``registry/gate_config/``, and changing one is a
reviewed PR. Nothing here reads an environment variable or a runtime service.

Two properties this module is responsible for:

* **A cap with no source is rejected.** Each config section carries a
  ``source`` naming the spec file and quoting its wording. A section without
  one raises, because an unsourced cap is an invented rule wearing a config
  file's clothes -- exactly what C's migration refused to let into the rule
  set, applied here to the half of the suite C's split does not cover.
* **A missing config is an error, never a default.** A gate whose config is
  absent must fail loudly. Silently falling back to a built-in default would
  let a deleted config file turn a hard cap into no cap at all.
"""

from __future__ import annotations

import functools
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..errors import EngineError

#: Where the configs live, relative to the repo root.
GATE_CONFIG_DIR = Path("registry/gate_config")

CONFIG_FILES = {
    "hard_caps": "hard_caps.yaml",
    "catalog": "lms_block_catalog.yaml",
    "labels": "artifact_labels.yaml",
    "id_feedback": "id_feedback.yaml",
    "gate_map": "gate_map.yaml",
    "links": "links.yaml",
    "apply_it": "apply_it.yaml",
    "lesson_quiz": "lesson_quiz.yaml",
    "lms_record": "lms_record.yaml",
    "reason_relate": "reason_relate.yaml",
    "stage_entry": "stage_entry.yaml",
}


class GateConfigError(EngineError):
    """A gate config is absent, malformed, or unsourced."""


@dataclass(frozen=True)
class SourceRef:
    """Where a config value comes from, and the wording behind it.

    Carried into gate findings so a failure message can cite the rule rather
    than assert it. The failure text is fed back verbatim in repair retries,
    and a repair prompt that quotes the spec is worth more than one that just
    states a number.
    """

    file: str
    quote: str
    section: str | None = None
    page: str | None = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None, *, where: str) -> SourceRef:
        if not isinstance(data, Mapping):
            raise GateConfigError(
                f"{where}: no `source` block. Every gate config section must "
                "name the spec file it comes from and quote its wording -- an "
                "unsourced cap is an invented rule."
            )
        file = str(data.get("file") or "").strip()
        quote = str(data.get("quote") or "").strip()
        if not file:
            raise GateConfigError(f"{where}: `source.file` is empty")
        if not quote:
            raise GateConfigError(
                f"{where}: `source.quote` is empty. Quote the spec's own words; "
                "a source that names a file but not a rule cannot be checked."
            )
        return cls(
            file=file,
            quote=" ".join(quote.split()),
            section=data.get("section"),
            page=data.get("page"),
        )

    def cite(self) -> str:
        """A one-line citation for a gate finding."""
        where = self.page or self.section
        return f"{self.file}" + (f" ({where})" if where else "")

    def to_dict(self) -> dict[str, Any]:
        return {
            "file": self.file,
            "section": self.section,
            "page": self.page,
            "quote": self.quote,
        }


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise GateConfigError(
            f"gate config {path} is missing. A gate whose config is absent "
            "fails loudly rather than falling back to a default -- a deleted "
            "config must not silently turn a hard cap into no cap."
        )
    import yaml

    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, Mapping):
        raise GateConfigError(f"gate config {path} must contain a mapping")
    if data.get("version") != 1:
        raise GateConfigError(
            f"gate config {path} declares version {data.get('version')!r}; "
            "this build understands version 1"
        )
    return dict(data)


class GateConfig:
    """Every gate config, loaded once from one directory."""

    def __init__(self, root: str | Path = GATE_CONFIG_DIR):
        self.root = Path(root)
        self._cache: dict[str, dict[str, Any]] = {}

    def __getitem__(self, name: str) -> dict[str, Any]:
        if name not in CONFIG_FILES:
            raise GateConfigError(f"unknown gate config {name!r}; known: {sorted(CONFIG_FILES)}")
        if name not in self._cache:
            self._cache[name] = _load_yaml(self.root / CONFIG_FILES[name])
        return self._cache[name]

    def section(self, config_name: str, key: str) -> dict[str, Any]:
        """One sourced section of one config."""
        data = self[config_name]
        value = data.get(key)
        if not isinstance(value, Mapping):
            raise GateConfigError(f"{CONFIG_FILES[config_name]}: section {key!r} is missing")
        return dict(value)

    def sourced(self, config_name: str, key: str) -> tuple[dict[str, Any], SourceRef]:
        """One section plus its :class:`SourceRef`, which must be present."""
        value = self.section(config_name, key)
        return value, SourceRef.from_dict(
            value.get("source"), where=f"{CONFIG_FILES[config_name]}:{key}"
        )

    def to_dict(self) -> dict[str, Any]:
        """Everything loaded so far, for the run directory."""
        return {name: dict(data) for name, data in self._cache.items()}


@functools.lru_cache(maxsize=8)
def _cached(root: str) -> GateConfig:
    return GateConfig(root)


def load_gate_config(root: str | Path | None = None) -> GateConfig:
    """The shared gate config, cached per directory."""
    return _cached(str(Path(root) if root is not None else GATE_CONFIG_DIR))


# ---- pattern helpers ----------------------------------------------------
def compile_patterns(
    entries: Iterable[Mapping[str, Any]] | Iterable[str], *, where: str
) -> list[tuple[re.Pattern[str], dict[str, Any]]]:
    """Compile config-declared regexes, keeping each entry's own metadata.

    Patterns come from config rather than from code so that a label convention
    change is a reviewed config diff -- the corpus retired one set of segment
    labels in Aug 2026 and will do it again.
    """
    compiled: list[tuple[re.Pattern[str], dict[str, Any]]] = []
    for entry in entries or ():
        if isinstance(entry, str):
            pattern, meta = entry, {}
        elif isinstance(entry, Mapping):
            pattern = str(entry.get("pattern") or "")
            meta = {k: v for k, v in entry.items() if k != "pattern"}
        else:
            raise GateConfigError(f"{where}: pattern entry must be a string or mapping")
        if not pattern:
            raise GateConfigError(f"{where}: pattern entry has no `pattern`")
        try:
            compiled.append((re.compile(pattern), meta))
        except re.error as exc:
            raise GateConfigError(f"{where}: bad regex {pattern!r}: {exc}") from exc
    return compiled
