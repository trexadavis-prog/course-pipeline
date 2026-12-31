"""Today's emitter: write the finished lesson into Notion.

Everything Notion-shaped is confined to this module. The engine core never sees
a block object, a page id, or an API version -- it only sees
:class:`~lesson_engine.emitters.EmitRequest` and
:class:`~lesson_engine.emitters.EmitResult`.

A dry-run emit builds the full Notion payload and returns it without any network
call, which is what mocked runs and the test suite use.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any, ClassVar

from ..errors import ConfigError, EmitError
from ..sentinels import SentinelBlock
from . import STATUS_DRY_RUN, STATUS_EMITTED, EmitRequest, EmitResult

NOTION_API = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"

#: Notion rejects rich-text runs longer than this.
MAX_TEXT_CHARS = 2000

# Image URLs copied from a source page expire after roughly one hour. Keep the
# policy beside the destination that owns that behaviour.
MAX_SOURCE_AGE_SECONDS = 60 * 60


def _rich_text(text: str) -> list[dict[str, Any]]:
    return [{"type": "text", "text": {"content": text[:MAX_TEXT_CHARS]}}]


def _paragraph(text: str) -> dict[str, Any]:
    return {"object": "block", "type": "paragraph", "paragraph": {"rich_text": _rich_text(text)}}


def _heading(text: str) -> dict[str, Any]:
    return {"object": "block", "type": "heading_2", "heading_2": {"rich_text": _rich_text(text)}}


def _divider() -> dict[str, Any]:
    return {"object": "block", "type": "divider", "divider": {}}


def _blocks_for_sentinel(block: SentinelBlock) -> list[dict[str, Any]]:
    heading = block.name.replace("_", " ").title()
    if block.durable_block_id:
        heading = f"{heading}  [{block.durable_block_id}]"
    children = [_heading(heading)]
    for paragraph in [p for p in block.payload.split("\n\n") if p.strip()]:
        children.append(_paragraph(paragraph.strip()))
    return children


class NotionEmitter:
    """Emit a lesson as a Notion page under a configured parent page."""

    name: ClassVar[str] = "notion"

    #: What this destination needs, declared here rather than in the shared
    #: config table: ``config key -> environment variable``.
    config_keys: ClassVar[Mapping[str, str]] = {
        "notion_token": "NOTION_API_TOKEN",
        "notion_parent_page_id": "NOTION_PARENT_PAGE_ID",
    }

    @classmethod
    def from_config(cls, config: Any, *, dry_run: bool = True) -> NotionEmitter:
        """Build from a config view that already resolved :attr:`config_keys`."""
        return cls(
            token=config.get("notion_token"),
            parent_page_id=config.get("notion_parent_page_id"),
            dry_run=dry_run,
        )

    def __init__(
        self,
        *,
        token: str | None = None,
        parent_page_id: str | None = None,
        dry_run: bool = True,
        timeout: int = 30,
        clock: Callable[[], datetime] | None = None,
    ):
        self.token = token
        self.parent_page_id = parent_page_id
        self.dry_run = dry_run
        self.timeout = timeout
        self._clock = clock or (lambda: datetime.now(UTC))

    def _require_fresh_source(self, request: EmitRequest) -> None:
        value = request.metadata.get("source_read_at")
        if not isinstance(value, str) or not value.strip():
            raise EmitError(
                "live Notion emit requires metadata.source_read_at so the 60-minute "
                "image-link timeout can be enforced"
            )
        try:
            read_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise EmitError("metadata.source_read_at must be an ISO-8601 timestamp") from exc
        if read_at.tzinfo is None:
            raise EmitError("metadata.source_read_at must include a timezone")
        age = (self._clock().astimezone(UTC) - read_at.astimezone(UTC)).total_seconds()
        if age > MAX_SOURCE_AGE_SECONDS:
            raise EmitError(
                f"Notion source was read {int(age // 60)} minutes ago; live import "
                "must occur within 60 minutes because image links may have expired"
            )

    # ---- payload -------------------------------------------------------
    def build_payload(self, request: EmitRequest) -> dict[str, Any]:
        lesson = request.lesson
        children: list[dict[str, Any]] = [
            _paragraph(
                "Unit {unit} | phase {phase} | type {lesson_type} | run {run}".format(
                    unit=lesson.get("unit"),
                    phase=lesson.get("phase"),
                    lesson_type=lesson.get("lesson_type"),
                    run=request.run_id,
                )
            ),
            _divider(),
        ]
        for name in sorted(request.blocks):
            children.extend(_blocks_for_sentinel(request.blocks[name]))

        payload: dict[str, Any] = {
            "properties": {"title": {"title": _rich_text(request.title)}},
            "children": children,
        }
        if self.parent_page_id:
            payload["parent"] = {"type": "page_id", "page_id": self.parent_page_id}
        return payload

    # ---- emit ----------------------------------------------------------
    def emit_lesson(self, request: EmitRequest) -> EmitResult:
        payload = self.build_payload(request)
        warnings: list[str] = []

        if request.dry_run or self.dry_run:
            if not self.token:
                warnings.append("no Notion token configured; dry run only")
            if not self.parent_page_id:
                warnings.append("no Notion parent page configured; dry run only")
            return EmitResult(
                emitter=self.name,
                status=STATUS_DRY_RUN,
                target_ref=None,
                payload=payload,
                warnings=tuple(warnings),
            )

        if not self.token:
            raise ConfigError("a live Notion emit needs NOTION_API_TOKEN")
        if not self.parent_page_id:
            raise ConfigError("a live Notion emit needs NOTION_PARENT_PAGE_ID")
        self._require_fresh_source(request)

        import requests

        response = requests.post(
            f"{NOTION_API}/pages",
            headers={
                "Authorization": f"Bearer {self.token}",
                "Notion-Version": NOTION_VERSION,
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=self.timeout,
        )
        if response.status_code >= 300:
            raise EmitError(
                f"Notion rejected the page: HTTP {response.status_code} {response.text[:300]}"
            )

        body: Mapping[str, Any] = response.json()
        return EmitResult(
            emitter=self.name,
            status=STATUS_EMITTED,
            target_ref=body.get("url") or body.get("id"),
            payload={"page_id": body.get("id"), "url": body.get("url")},
            warnings=tuple(warnings),
        )
