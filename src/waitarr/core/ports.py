"""The ports the core drives. Adapters implement them; the core never
imports an adapter.

Every port method may raise `ServiceUnavailable`: the core treats it as
"this service's state is unknown this tick" and changes nothing that
depends on it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, runtime_checkable

from waitarr.core.model import (
    Diagnostic,
    Playback,
    ScheduledTask,
    ServiceVersion,
    TargetState,
)

__all__ = [
    "ActivitySource",
    "Heartbeat",
    "LibraryReader",
    "Notification",
    "Notifier",
    "ServiceUnavailable",
    "Severity",
    "StateStore",
    "TaskHost",
    "ThrottleTarget",
    "WebhookPluginReader",
    "WriteRefused",
]


class ServiceUnavailable(Exception):
    """A service could not be reached, or answered something unusable.

    The message is safe to log: adapters never put a credential in it.
    """


class WriteRefused(RuntimeError):
    """A read-only target was asked to write. Always a bug: the service
    stops rather than carry on in a mode it cannot honour."""


class ActivitySource(Protocol):
    """Answers "who is playing what, right now"."""

    @property
    def name(self) -> str: ...

    def version(self) -> ServiceVersion: ...

    def playbacks(self) -> Sequence[Playback]:
        """Return every session currently playing something, paused or not."""
        ...


@runtime_checkable
class LibraryReader(Protocol):
    """An `ActivitySource` that also reads library folders, and says when
    the last read failed (the health document marks it)."""

    @property
    def libraries_unreadable(self) -> bool: ...


@runtime_checkable
class WebhookPluginReader(Protocol):
    """An `ActivitySource` that can say whether the server's webhook
    plugin is installed and active."""

    @property
    def name(self) -> str: ...

    def webhook_plugin_active(self) -> bool: ...


class ThrottleTarget(Protocol):
    """Something that can be throttled, released and read back."""

    @property
    def name(self) -> str: ...

    def version(self) -> ServiceVersion: ...

    def read(self) -> TargetState: ...

    def diagnose(self) -> Sequence[Diagnostic]:
        """Return the settings that defeat or weaken throttling (a
        scheduler flipping the switch, traffic outside the limits)."""
        ...

    def apply(self, state: TargetState) -> None:
        """Make the target's state equal to `state`.

        Must be idempotent: the core retries a write it cannot prove
        landed by calling `apply` again with the same state.

        Must write the limits first, then the switch: the core retries
        a write found half-way only when it left the old switch with the
        new limits, and treats any other state as a human's.
        """
        ...


class TaskHost(Protocol):
    """Something that runs scheduled tasks Waitarr can stop and start
    again. It has no `version()`: its source of activity already reports
    the service's."""

    @property
    def name(self) -> str: ...

    def tasks(self) -> Sequence[ScheduledTask]:
        """Return every scheduled task the host lists."""
        ...

    def stop(self, task_id: str) -> None:
        """Ask a running task to stop; no effect if it is not running.

        The task keeps `Cancelling` for a few seconds before it is idle.
        Raises `WriteRefused` when built read-only.
        """
        ...

    def start(self, task_id: str) -> None:
        """Start a task from zero; no effect if it is already running.

        Raises `WriteRefused` when built read-only.
        """
        ...


class StateStore(Protocol):
    """Persists what Waitarr owns, so a restart can give it back."""

    def load(self) -> dict[str, object]: ...

    def save(self, document: dict[str, object]) -> None:
        """Replace the stored document atomically."""
        ...


class Severity(StrEnum):
    FAILURE = "failure"
    RECOVERY = "recovery"


@dataclass(frozen=True)
class Notification:
    severity: Severity
    title: str
    message: str


class Notifier(Protocol):
    def notify(self, notification: Notification) -> None:
        """Deliver `notification`; never raises."""
        ...


class Heartbeat(Protocol):
    """Tells an external dead-man's switch that Waitarr is alive."""

    def beat(self, *, healthy: bool, message: str) -> None:
        """Report one completed tick; never raises."""
        ...
