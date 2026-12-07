"""The long-running service: poll, tick, serve health, restore on exit."""

from __future__ import annotations

import logging
import signal
import threading
import time
from collections.abc import Callable, Mapping
from types import FrameType
from typing import Protocol

from waitarr import __version__
from waitarr.banner import compatibility_warnings, mode_label, startup_block
from waitarr.config import AppConfig
from waitarr.core.engine import Engine
from waitarr.core.model import Diagnostic, DiagnosticSeverity, ServiceVersion
from waitarr.core.ports import (
    ServiceUnavailable,
    WebhookPluginReader,
    WriteRefused,
)

__all__ = ["HealthSurface", "Service", "SurfaceFactory"]

logger = logging.getLogger("waitarr")

# Settings can be fixed while Waitarr runs: look again every hour, and
# log only what changed since the last look.
_DIAGNOSE_EVERY = 3600.0

# From the stop signal to the exit, in seconds: under the 30 s a container
# is given before it is killed, with the restore still to be written.
_STOP_BUDGET = 25.0

# How long a webhook may trail the session it announces before its absence
# is worth a warning, in seconds.
_HOOK_GRACE = 30


class HealthSurface(Protocol):
    """What the service needs of the HTTP surface the wiring builds."""

    @property
    def port(self) -> int: ...

    def start(self) -> None: ...

    def stop(self) -> None: ...


# Given the service's `wake`, builds the surface; None when HTTP is off.
SurfaceFactory = Callable[[Callable[[], None]], HealthSurface]


class Service:
    def __init__(
        self,
        config: AppConfig,
        engine: Engine,
        surface: SurfaceFactory | None = None,
    ) -> None:
        self._config = config
        self._engine = engine
        self._stop = threading.Event()
        self._last_diagnosis = 0.0
        self._diagnostics: frozenset[Diagnostic] = frozenset()
        self._wake = threading.Event()
        self._stopped_at: float | None = None
        # Webhook watch: last webhook, sessions seen (None until a read
        # succeeds), wait since a new one, warning given.
        self._last_hook: float | None = None
        self._seen: frozenset[tuple[str, str]] | None = None
        self._unconfirmed_since: float | None = None
        self._hook_warned = False
        self._http = surface(self.wake) if surface is not None else None

    def wake(self) -> None:
        """A webhook came: note it, and poll now."""
        self._last_hook = time.monotonic()
        self._wake.set()

    def stop(self, *_: object) -> None:
        if self._stopped_at is None:
            self._stopped_at = time.monotonic()
        self._engine.interrupt()
        self._stop.set()
        self._wake.set()

    def run(self) -> int:
        self._install_signal_handlers()
        try:
            self._engine.load()
        except Exception:
            # Without the block, a bug report would not say which version.
            logger.error(
                "Waitarr %s could not start (%s mode).",
                __version__,
                mode_label(self._engine.simulate),
            )
            raise
        # Served first: a supervisor must find the service up while a
        # target that does not answer is still being waited for.
        if self._http is not None:
            self._http.start()
        versions = self._engine.check_versions()
        self._announce(versions)
        try:
            self._diagnose()
            self._check_webhook_plugin()
            while not self._stop.is_set():
                try:
                    self._engine.tick()
                    self._watch_webhook(time.monotonic())
                except WriteRefused:
                    logger.critical(
                        "A read-only target was asked to write: stopping."
                    )
                    raise
                except Exception:
                    # A bug must not end the loop silently with a target held.
                    logger.exception("Tick failed; retrying at the next one.")
                if time.monotonic() - self._last_diagnosis >= _DIAGNOSE_EVERY:
                    self._diagnose()
                self._wake.wait(self._config.poll_interval.total_seconds())
                self._wake.clear()
        finally:
            restored = True
            if self._config.restore_on_exit:
                logger.info("Stopping: giving back what Waitarr owns.")
                spent = (
                    0.0
                    if self._stopped_at is None
                    else time.monotonic() - self._stopped_at
                )
                restored = self._engine.restore_all(
                    budget=max(_STOP_BUDGET - spent, 0.0)
                )
            if self._http is not None:
                self._http.stop()
            logger.info("Stopped.")
        return 0 if restored else 1

    def _announce(self, versions: Mapping[str, ServiceVersion | None]) -> None:
        """Log the startup block, then a warning per untested version."""
        port = self._http.port if self._http is not None else None
        for line in startup_block(
            self._config,
            versions,
            simulate=self._engine.simulate,
            http_port=port,
        ):
            logger.info("%s", line)
        for line in compatibility_warnings(self._config, versions):
            logger.warning("%s", line)

    def _check_webhook_plugin(self) -> None:
        if not self._config.http.webhook:
            return
        for source in self._engine.sources:
            if not isinstance(source, WebhookPluginReader):
                continue
            try:
                active = source.webhook_plugin_active()
            except ServiceUnavailable as error:
                logger.info(
                    "%s: cannot tell whether its Webhook plugin is active "
                    "(%s).",
                    source.name,
                    error,
                )
                continue
            except WriteRefused:
                raise
            except Exception:
                # Same net as the tick: a bug must not end the loop.
                logger.exception(
                    "%s: Webhook plugin check failed.", source.name
                )
                continue
            if not active:
                logger.warning(
                    "%s: [http] webhook is on, but the server has no active "
                    "Webhook plugin; install it, or Waitarr keeps polling.",
                    source.name,
                )

    def _watch_webhook(self, now: float) -> None:
        if not self._config.http.webhook or self._hook_warned:
            return
        status = self._engine.status()
        keys = frozenset((p.source, p.session_id) for p in status.playbacks)
        if self._seen is None:
            # Sessions already playing when the sources are first read were
            # never a missed webhook: that read is the base.
            if all(
                (health := status.services.get(s.name)) and health.reachable
                for s in self._engine.sources
            ):
                self._seen = keys
            return
        fresh = keys - self._seen
        self._seen = keys
        if fresh and self._unconfirmed_since is None:
            self._unconfirmed_since = now
        since = self._unconfirmed_since
        if since is None:
            return
        if (
            self._last_hook is not None
            and self._last_hook >= since - _HOOK_GRACE
        ):
            self._unconfirmed_since = None
        elif now - since >= _HOOK_GRACE:
            self._unconfirmed_since = None
            self._hook_warned = True
            logger.warning(
                "Playback found by polling, no webhook received within "
                "%d s: check the Webhook plugin's destination on the "
                "server (events, URL, token header).",
                _HOOK_GRACE,
            )

    def _diagnose(self) -> None:
        self._last_diagnosis = time.monotonic()
        try:
            found = self._engine.diagnose()
        except WriteRefused:
            logger.critical("A read-only target was asked to write: stopping.")
            raise
        except Exception:
            # Same net as the tick: a bug must not end the loop.
            logger.exception("Diagnosis failed; retrying at the next check.")
            return
        for diagnostic in found:
            if diagnostic in self._diagnostics:
                continue
            log = (
                logger.warning
                if diagnostic.severity is DiagnosticSeverity.WARNING
                else (logger.info)
            )
            log("%s", diagnostic.message)
        for diagnostic in self._diagnostics - set(found):
            logger.info("No longer the case: %s", diagnostic.message)
        self._diagnostics = frozenset(found)

    def _install_signal_handlers(self) -> None:
        if threading.current_thread() is not threading.main_thread():
            return

        def handler(signum: int, _frame: FrameType | None) -> None:
            logger.info("Received %s.", signal.Signals(signum).name)
            self.stop()

        signal.signal(signal.SIGTERM, handler)
        signal.signal(signal.SIGINT, handler)
