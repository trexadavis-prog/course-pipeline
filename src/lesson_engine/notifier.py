"""The notification seam: one Protocol, two adapters.

Escalation, approvals, corrections, and ladder logic all need somewhere to
send a message when a human has to get involved -- but none of them own that
somewhere. This module does. Every caller depends on :class:`Notifier`, never
on a concrete implementation: :class:`StubNotifier` is the safe, no-network
default that records instead of paging, and :class:`TeamsNotifier` is the
external adapter. Both implement the same ``escalate(reason, subject, detail)``
call, so gate failures, correction-path refusals and the review page a
halted human node writes all land in the same place through the same
interface regardless of which one is wired in.

``TeamsNotifier`` posts only when given a transport. Without one it records,
exactly like the stub, so the whole ladder stays testable with zero outbound
traffic -- posting is not something a test should have to opt out of. The
engine's builder is the one place that injects the real transport,
:func:`post_webhook`, and even then nothing leaves the process until
``TEAMS_WEBHOOK_URL`` is configured.

New notifier implementations belong alongside this boundary unless their own
complexity later justifies a package.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    from .escalation import EscalationPayload

#: config key -> env var, declared the way an emitter declares its own.
CONFIG_KEYS = {"teams_webhook_url": "TEAMS_WEBHOOK_URL"}

#: Values that intentionally suppress outbound webhook delivery while still
#: declaring the notification seam configured (e.g. in development, or when
#: runs are tracked entirely via API / Cloud Storage rather than Teams).
SUPPRESSED_DESTINATIONS = frozenset({"disabled", "none", "off", "false"})


def is_suppressed_destination(url: str | None) -> bool:
    """True when an explicit non-destination suppresses outbound posting."""
    return bool(url and url.strip().lower() in SUPPRESSED_DESTINATIONS)


#: Seconds an escalation post may take before it is treated as failed. A hung
#: webhook must not hold a halted run open indefinitely.
WEBHOOK_TIMEOUT_SECONDS = 15


def post_webhook(url: str, card: Mapping[str, Any]) -> None:
    """The production transport: one JSON POST, bounded, failing loudly.

    ``requests`` is imported lazily so a test process never loads it through
    this path. The URL is a credential and is never echoed into the error: a
    failed post reports the status code only.
    """
    import requests

    response = requests.post(url, json=dict(card), timeout=WEBHOOK_TIMEOUT_SECONDS)
    if not 200 <= response.status_code < 300:
        raise RuntimeError(f"Teams webhook refused the escalation with HTTP {response.status_code}")


def _utcnow() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


@runtime_checkable
class Notifier(Protocol):
    """The escalation hook. Consumers depend on this, never on an adapter."""

    name: str

    def escalate(
        self, *, reason: str, subject: str, detail: Mapping[str, Any] | None = None
    ) -> dict[str, Any]: ...


class StubNotifier:
    """Escalation sink. A real implementation pages a human; this records."""

    name = "stub-notifier"

    def __init__(self) -> None:
        self.messages: list[dict[str, Any]] = []

    def escalate(
        self, *, reason: str, subject: str, detail: Mapping[str, Any] | None = None
    ) -> dict[str, Any]:
        message = {
            "at": _utcnow(),
            "reason": reason,
            "subject": subject,
            "detail": dict(detail or {}),
        }
        self.messages.append(message)
        return message


class TeamsNotifier:
    """Escalation sink for Microsoft Teams.

    ``transport`` is injected. With none, the notifier records and returns --
    which is the default, and is what keeps the whole ladder testable with zero
    outbound traffic. Posting is not something a test should have to opt out of.
    """

    name = "teams"

    def __init__(
        self,
        *,
        webhook_url: str | None = None,
        transport: Callable[[str, Mapping[str, Any]], Any] | None = None,
    ):
        self.webhook_url = webhook_url
        self.transport = transport
        self.messages: list[dict[str, Any]] = []

    @classmethod
    def from_config(cls, config: Any, **kwargs: Any) -> TeamsNotifier:
        resolved = config.with_keys(CONFIG_KEYS) if hasattr(config, "with_keys") else config
        return cls(webhook_url=resolved.get("teams_webhook_url"), **kwargs)

    @property
    def is_suppressed(self) -> bool:
        return is_suppressed_destination(self.webhook_url)

    def escalate(
        self, *, reason: str, subject: str, detail: Mapping[str, Any] | None = None
    ) -> dict[str, Any]:
        message = {
            "at": _utcnow(),
            "reason": reason,
            "subject": subject,
            "detail": dict(detail or {}),
            "delivered": False,
            "channel": "teams",
        }
        if self.is_suppressed:
            message["delivered"] = True
            message["note"] = "outbound notification intentionally suppressed"
        elif self.transport is not None and self.webhook_url:
            self.transport(self.webhook_url, self._card(subject, detail or {}))
            message["delivered"] = True
        elif self.webhook_url and self.transport is None:
            message["note"] = "no transport injected; recorded, not posted"
        else:
            message["note"] = "no teams_webhook_url configured; recorded, not posted"
        self.messages.append(message)
        return message

    def send(self, payload: EscalationPayload) -> dict[str, Any]:
        """Validate, then escalate. Terminal for the run by contract."""
        payload.validate()
        return self.escalate(
            reason=payload.reason,
            subject=payload.subject(),
            detail=payload.to_dict(),
        )

    @staticmethod
    def _card(subject: str, detail: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "@type": "MessageCard",
            "@context": "https://schema.org/extensions",
            "summary": subject,
            "title": subject,
            "text": detail.get("markdown") or subject,
        }


def notifier_destination_configured(config: Any) -> bool:
    """Whether a real escalation has anywhere to go.

    Asked by the Agent Runtime adapter before it starts a non-mock run. The
    key name stays here rather than at the call site, for the same reason
    ``CONFIG_KEYS`` does: nothing above this module should have to know what
    the notification destination's credential is called.

    Without a destination :meth:`TeamsNotifier.escalate` still records, and
    records ``delivered: False``. That is the right behaviour for a local
    mocked run and the wrong one for a deployment, where the recording lands
    in a run directory nobody is watching.
    """
    return bool(TeamsNotifier.from_config(config).webhook_url)
