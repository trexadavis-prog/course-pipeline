"""Configuration and secrets seam.

Nothing in here is required for mocked runs: every accessor returns ``None``
rather than raising until a component actually needs the credential. That keeps
tests credential-free and network-free.

Resolution order for any key:
  1. explicit override passed to :func:`load_config`
  2. environment variable
  3. a JSON or YAML config file (``$LESSON_ENGINE_CONFIG`` or ``./engine.config.yaml``)

Destination credentials are NOT listed here. An emitter declares the keys it
needs (``Emitter.config_keys``) and :meth:`EngineConfig.with_keys` resolves them
for whichever emitter the job selected, by the same three-step order. That is
what lets a new destination land without editing this module.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import ConfigError

DEFAULT_CONFIG_FILENAMES = ("engine.config.yaml", "engine.config.yml", "engine.config.json")

# Sentinel ledger path: keep the SQLite file inside the run's own directory, so a
# dev rerun starts from an empty ledger and is thrown away with the run dir.
RUN_LOCAL_LEDGER = ":run:"

# key -> environment variable, for the keys the engine itself resolves. No
# destination's credentials belong here: see the module docstring.
ENV_KEYS = {
    "gcp_project": "GOOGLE_CLOUD_PROJECT",
    "gcp_region": "GOOGLE_CLOUD_LOCATION",
    "gemini_model": "LESSON_ENGINE_GEMINI_MODEL",
    "gemini_thinking_level": "LESSON_ENGINE_GEMINI_THINKING_LEVEL",
    "gemini_max_calls": "LESSON_ENGINE_GEMINI_MAX_CALLS",
    "gemini_max_tokens": "LESSON_ENGINE_GEMINI_MAX_TOKENS",
    "github_token": "GITHUB_TOKEN",
    "github_spec_repo": "SPEC_REPO",
    "github_spec_tag": "SPEC_TAG",
    "structure_schema": "LESSON_ENGINE_STRUCTURE_SCHEMA",
    "default_emitter": "LESSON_ENGINE_EMITTER",
    "ledger_path": "LESSON_ENGINE_LEDGER_PATH",
    "runs_root": "LESSON_ENGINE_RUNS_ROOT",
    "runs_bucket": "LESSON_ENGINE_RUNS_BUCKET",
    "ledger_backend": "LESSON_ENGINE_LEDGER_BACKEND",
    "firestore_project": "LESSON_ENGINE_FIRESTORE_PROJECT",
    "firestore_collection": "LESSON_ENGINE_FIRESTORE_COLLECTION",
    "call_cap": "LESSON_ENGINE_CALL_CAP",
}


LEDGER_BACKEND_SQLITE = "sqlite"
LEDGER_BACKEND_FIRESTORE = "firestore"
LEDGER_BACKENDS = frozenset({LEDGER_BACKEND_SQLITE, LEDGER_BACKEND_FIRESTORE})


def _read_config_file(path: Path) -> Mapping[str, Any]:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        return json.loads(text) or {}
    import yaml  # local import: only needed when a YAML config exists

    return yaml.safe_load(text) or {}


def _discover_config_file(cwd: Path, env: Mapping[str, str]) -> Path | None:
    explicit = env.get("LESSON_ENGINE_CONFIG")
    if explicit:
        path = Path(explicit)
        if not path.is_file():
            raise ConfigError(f"LESSON_ENGINE_CONFIG points at a missing file: {path}")
        return path
    for name in DEFAULT_CONFIG_FILENAMES:
        candidate = cwd / name
        if candidate.is_file():
            return candidate
    return None


@dataclass(frozen=True)
class EngineConfig:
    """Read-only view over resolved settings."""

    values: Mapping[str, Any] = field(default_factory=dict)
    #: ``config key -> env var`` this view knows. Starts as the engine's own
    #: keys and grows when an emitter declares its own.
    keys: Mapping[str, str] = field(default_factory=lambda: dict(ENV_KEYS))
    #: The environment, and which keys arrived as explicit overrides, are kept
    #: so a key declared *after* load resolves by the same precedence as one
    #: known at load time.
    env: Mapping[str, str] = field(default_factory=dict)
    overridden: frozenset[str] = frozenset()

    def get(self, key: str, default: Any = None) -> Any:
        value = self.values.get(key)
        return default if value in (None, "") else value

    def require(self, key: str, *, why: str) -> Any:
        value = self.get(key)
        if value is None:
            env = self.keys.get(key, key.upper())
            raise ConfigError(
                f"{why}: set `{env}` in the environment or `{key}` in engine.config.yaml"
            )
        return value

    def with_keys(self, keys: Mapping[str, str]) -> EngineConfig:
        """Resolve further ``config key -> env var`` declarations.

        The caller owns the key names -- an emitter passes its own
        ``config_keys`` -- so this module never learns what any destination's
        credentials are called. Precedence is unchanged: an explicit override
        outranks the environment, which outranks the config file.
        """
        values = dict(self.values)
        for key, env_name in keys.items():
            if key in self.overridden:
                continue
            value = self.env.get(env_name)
            if value:
                values[key] = value
        return EngineConfig(
            values=values,
            keys={**self.keys, **keys},
            env=self.env,
            overridden=self.overridden,
        )

    # Convenience accessors keep call sites free of string literals.
    @property
    def ledger_path(self) -> Path:
        return Path(self.get("ledger_path", ".engine/ledger.sqlite3"))

    @property
    def ledger_is_run_local(self) -> bool:
        """True when the ledger belongs to one run and cannot be opened up front."""
        # ``get`` is deliberately ``Any`` -- config values are untyped by nature --
        # so the comparison is narrowed here rather than widening the accessor.
        return bool(self.get("ledger_path") == RUN_LOCAL_LEDGER)

    @property
    def ledger_backend(self) -> str:
        """``sqlite`` unless Firestore is selected explicitly. Never inferred."""
        backend = str(self.get("ledger_backend", LEDGER_BACKEND_SQLITE)).strip().lower()
        if backend not in LEDGER_BACKENDS:
            env = self.keys.get("ledger_backend", "LESSON_ENGINE_LEDGER_BACKEND")
            raise ConfigError(
                f"unknown ledger backend {backend!r}: set `{env}` to one of "
                + ", ".join(sorted(LEDGER_BACKENDS))
            )
        return backend

    @property
    def firestore_project(self) -> str | None:
        """Project holding the Firestore ledger; falls back to the GCP project."""
        value = self.get("firestore_project") or self.get("gcp_project")
        return None if value is None else str(value)

    @property
    def firestore_collection(self) -> str:
        return str(self.get("firestore_collection", "lesson_commitments"))

    @property
    def runs_root(self) -> Path:
        return Path(self.get("runs_root", "runs"))

    @property
    def runs_bucket(self) -> str | None:
        """Durable run-artifact bucket, or ``None`` for local-only run directories.

        The mirror is deliberately opt-in: an unset value never falls back to
        another bucket the deployment happens to own.
        """
        value = self.get("runs_bucket")
        return None if value is None else str(value)

    @property
    def call_cap(self) -> int | None:
        """How many model calls one lesson may spend before the run stops.

        ``None`` -- the default -- means uncapped, which is the honest state
        for an engine nobody has chosen a number for yet. Reaching the cap
        escalates rather than degrading to a cheaper path, so setting it too
        low stops a lesson; it never quietly ships a worse one.
        """
        value = self.get("call_cap")
        if value is None:
            return None
        try:
            cap = int(value)
        except (TypeError, ValueError):
            env = self.keys.get("call_cap", "LESSON_ENGINE_CALL_CAP")
            raise ConfigError(
                f"per-lesson call cap must be a whole number of calls, got {value!r}: "
                f"set `{env}` or `call_cap` in engine.config.yaml"
            ) from None
        if cap < 1:
            env = self.keys.get("call_cap", "LESSON_ENGINE_CALL_CAP")
            raise ConfigError(
                f"per-lesson call cap must be at least 1, got {cap}; unset `{env}` "
                "to run uncapped rather than setting it to zero"
            )
        return cap

    @property
    def default_emitter(self) -> str:
        """Today's destination. Configuration, not an engine-core assumption."""
        return str(self.get("default_emitter", "notion"))


def load_config(
    overrides: Mapping[str, Any] | None = None,
    *,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> EngineConfig:
    cwd = cwd or Path.cwd()
    env = env if env is not None else os.environ

    values: dict[str, Any] = {}

    config_file = _discover_config_file(cwd, env)
    if config_file is not None:
        file_values = _read_config_file(config_file)
        if not isinstance(file_values, Mapping):
            raise ConfigError(f"config file {config_file} must contain a mapping")
        values.update(file_values)
        values["_config_file"] = str(config_file)

    for key, env_name in ENV_KEYS.items():
        if env.get(env_name):
            values[key] = env[env_name]

    supplied = {k: v for k, v in (overrides or {}).items() if v is not None}
    values.update(supplied)

    return EngineConfig(
        values=values,
        keys=dict(ENV_KEYS),
        env=dict(env),
        overridden=frozenset(supplied),
    )
