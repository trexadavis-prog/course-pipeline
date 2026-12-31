"""Test doubles. These deliberately do NOT ship inside ``lesson_engine``.

The package holds the :class:`~lesson_engine.emitters.Emitter` interface and one
concrete implementation (Notion). Anything that only exists to make a test cheap
lives here instead, so ``build_emitter`` cannot resolve it and a deployment
cannot accidentally select it.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, ClassVar

from lesson_engine.emitters import (
    STATUS_DRY_RUN,
    STATUS_EMITTED,
    EmitRequest,
    EmitResult,
)
from lesson_engine.errors import ConfigError


class FakeEmitter:
    """Records requests, never touches a network. Satisfies ``Emitter``."""

    name: ClassVar[str] = "fake"

    #: needs no credential at all, which is a legitimate declaration
    config_keys: ClassVar[Mapping[str, str]] = {}

    @classmethod
    def from_config(cls, config: Any, *, dry_run: bool = True) -> FakeEmitter:
        return cls()

    def __init__(self, *, target_ref: str = "fake://lesson"):
        self.target_ref = target_ref
        self.requests: list[EmitRequest] = []

    def emit_lesson(self, request: EmitRequest) -> EmitResult:
        self.requests.append(request)
        return EmitResult(
            emitter=self.name,
            status=STATUS_DRY_RUN if request.dry_run else STATUS_EMITTED,
            target_ref=self.target_ref,
            payload={"sentinels": sorted(request.blocks)},
        )


class SharePointEmitter:
    """A second destination, standing in for the SharePoint or LMS emitter.

    It exists to prove one thing: a new destination declares the credentials it
    needs *here*, and nothing in :mod:`lesson_engine.config` is touched to make
    them resolve. The day this class needs a line in ``ENV_KEYS``, the seam has
    regressed.
    """

    name: ClassVar[str] = "sharepoint"

    config_keys: ClassVar[Mapping[str, str]] = {
        "sharepoint_site_url": "SHAREPOINT_SITE_URL",
        "sharepoint_client_secret": "SHAREPOINT_CLIENT_SECRET",
    }

    @classmethod
    def from_config(cls, config: Any, *, dry_run: bool = True) -> SharePointEmitter:
        return cls(
            site_url=config.get("sharepoint_site_url"),
            client_secret=config.get("sharepoint_client_secret"),
            dry_run=dry_run,
        )

    def __init__(
        self,
        *,
        site_url: str | None = None,
        client_secret: str | None = None,
        dry_run: bool = True,
    ):
        self.site_url = site_url
        self.client_secret = client_secret
        self.dry_run = dry_run

    def emit_lesson(self, request: EmitRequest) -> EmitResult:
        if not self.dry_run and not (self.site_url and self.client_secret):
            raise ConfigError("a live SharePoint emit needs SHAREPOINT_SITE_URL and a secret")
        return EmitResult(
            emitter=self.name,
            status=STATUS_DRY_RUN if (request.dry_run or self.dry_run) else STATUS_EMITTED,
            target_ref=f"{self.site_url}/{request.run_id}" if self.site_url else None,
            payload={"sentinels": sorted(request.blocks)},
        )
