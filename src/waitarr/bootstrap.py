"""Wire a configuration to concrete adapters. The only module that knows
both the core and every adapter. A new source, target, task host or
policy strategy is one entry in `SOURCE_FACTORIES`, `TARGET_FACTORIES`,
`TASK_HOST_FACTORIES` or `POLICY_FACTORIES`."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from qbit_core import QbitConfig

from waitarr.adapters.http import HttpSurface, status_document
from waitarr.adapters.jellyfin import JellyfinSource, JellyfinTasks
from waitarr.adapters.notify import (
    FanOutNotifier,
    HealthchecksHeartbeat,
    NoHeartbeat,
    NtfyNotifier,
    WebhookNotifier,
)
from waitarr.adapters.qbittorrent import QbittorrentTarget
from waitarr.adapters.state_file import JsonStateFile
from waitarr.config import AppConfig, Mode, SourceConfig, TargetConfig
from waitarr.core.engine import Engine, TargetBinding, TaskBinding, utc_now
from waitarr.core.policy import GlobalHysteresisPolicy, ThrottlePolicy
from waitarr.core.ports import (
    ActivitySource,
    Heartbeat,
    Notifier,
    TaskHost,
    ThrottleTarget,
)
from waitarr.service import HealthSurface

__all__ = [
    "POLICY_FACTORIES",
    "SOURCE_FACTORIES",
    "TARGET_FACTORIES",
    "TASK_HOST_FACTORIES",
    "build_engine",
    "build_surface",
]

# The second argument: the playback filter names libraries.
SOURCE_FACTORIES: dict[str, Callable[[SourceConfig, bool], ActivitySource]] = {
    "jellyfin": lambda c, require_libraries: JellyfinSource(
        c.name,
        c.url,
        c.api_key,
        timeout=c.timeout,
        require_libraries=require_libraries,
    ),
}

TARGET_FACTORIES: dict[str, Callable[[TargetConfig, bool], ThrottleTarget]] = {
    "qbittorrent": lambda c, read_only: QbittorrentTarget(
        c.name,
        QbitConfig(host=c.url, username=c.username, password=c.password),
        read_only=read_only,
        timeout=c.timeout,
    ),
}


# A source type that also hosts scheduled tasks. Built read-only in
# observation mode, like a target.
TASK_HOST_FACTORIES: dict[str, Callable[[SourceConfig, bool], TaskHost]] = {
    "jellyfin": lambda c, read_only: JellyfinTasks(
        c.name, c.url, c.api_key, read_only=read_only, timeout=c.timeout
    ),
}


POLICY_FACTORIES: dict[str, Callable[[AppConfig], ThrottlePolicy]] = {
    "global": lambda c: GlobalHysteresisPolicy(
        release_after=c.policy.release_after,
        playback_filter=c.policy.playback_filter,
    ),
}


def build_policy(config: AppConfig) -> ThrottlePolicy:
    return POLICY_FACTORIES[config.policy.strategy](config)


def build_notifier(config: AppConfig) -> Notifier:
    notifiers: list[Notifier] = []
    if config.notify.webhook_url:
        notifiers.append(WebhookNotifier(config.notify.webhook_url))
    if config.notify.ntfy_url:
        notifiers.append(
            NtfyNotifier(config.notify.ntfy_url, token=config.notify.ntfy_token)
        )
    return FanOutNotifier(notifiers)


def build_heartbeat(config: AppConfig) -> Heartbeat:
    if not config.notify.healthchecks_url:
        return NoHeartbeat()
    return HealthchecksHeartbeat(
        config.notify.healthchecks_url,
        interval=config.notify.healthchecks_interval.total_seconds(),
    )


def build_engine(
    config: AppConfig,
    *,
    simulate: bool | None = None,
    clock: Callable[[], datetime] = utc_now,
) -> Engine:
    """Build the engine. In observation mode every target and task host
    is built read-only, so no code path below can reach a write. `clock`
    lets a test drive the wired engine."""
    observe = config.mode is Mode.OBSERVE if simulate is None else simulate
    return Engine(
        sources=[
            SOURCE_FACTORIES[s.type](
                s, bool(config.policy.playback_filter.libraries)
            )
            for s in config.sources
        ],
        targets=[
            TargetBinding(TARGET_FACTORIES[t.type](t, observe), t.throttle)
            for t in config.targets
        ],
        task_hosts=[
            TaskBinding(
                TASK_HOST_FACTORIES[s.type](s, observe),
                s.tasks,
                s.suspend_tasks,
            )
            for s in config.sources
            if s.type in TASK_HOST_FACTORIES
        ],
        policy=build_policy(config),
        store=JsonStateFile(config.state_file),
        notifier=build_notifier(config),
        heartbeat=build_heartbeat(config),
        simulate=observe,
        failure_threshold=config.notify.failure_threshold,
        clock=clock,
        tick_budget=config.poll_interval.total_seconds(),
    )


def build_surface(
    config: AppConfig, engine: Engine
) -> Callable[[Callable[[], None]], HealthSurface] | None:
    """The HTTP surface of `engine`, as a function of the service's
    `wake`; None when `[http] listen` is empty."""
    port = config.http.port
    if port is None:
        return None
    return lambda wake: HttpSurface(
        host=config.http.host,
        port=port,
        status=lambda: status_document(
            engine.status(),
            now=utc_now(),
            stale_after=config.poll_interval * 3,
        ),
        wake=wake,
        webhook_enabled=config.http.webhook,
        webhook_token=config.http.webhook_token,
    )
