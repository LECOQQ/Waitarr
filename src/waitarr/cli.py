"""Command line: `run`, `check`, `status`, `restore`."""

from __future__ import annotations

import json
import logging
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Annotated

import typer

from waitarr import __version__
from waitarr.compatibility import Verdict, assess
from waitarr.config import (
    DEFAULT_HTTP_PORT,
    AppConfig,
    ConfigError,
    Mode,
    load_config,
)
from waitarr.core.engine import TaskBinding
from waitarr.core.model import DiagnosticSeverity
from waitarr.core.ports import ServiceUnavailable
from waitarr.core.reconcile import TargetRecord, reconcile
from waitarr.core.records import StateDocumentError
from waitarr.core.units import format_limits

__all__ = ["LIBRARY_LEVELS", "app", "main"]

EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_CONFIG = 2

# Library retry chatter would repeat every tick while a service is down;
# Waitarr reports outages itself, once, through its own logger. The one
# line qbittorrent-api must still show is its warning when it falls back
# from https to plain http.
LIBRARY_LEVELS = {
    "urllib3": logging.ERROR,
    "requests": logging.ERROR,
    "qbittorrentapi": logging.WARNING,
}

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help=(
        "Throttle qBittorrent while something plays on Jellyfin, without "
        "pausing a single torrent, then give the speed back."
    ),
)

ConfigOption = Annotated[
    Path | None,
    typer.Option(
        "--config",
        "-c",
        help="Config file (default: $WAITARR_CONFIG, then ./waitarr.toml).",
    ),
]


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"waitarr {__version__}")
        raise typer.Exit()


@app.callback()
def _root(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_version_callback,
            is_eager=True,
            help="Show the version and exit.",
        ),
    ] = False,
) -> None:
    return None


def _setup_logging(level: str) -> None:
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
        force=True,
    )
    for name, library_level in LIBRARY_LEVELS.items():
        logging.getLogger(name).setLevel(library_level)


def _load(config_path: Path | None) -> AppConfig:
    try:
        return load_config(config_path)
    except ConfigError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(EXIT_CONFIG) from error


@app.command()
def run(
    config_path: ConfigOption = None,
    mode: Annotated[
        Mode | None,
        typer.Option(help="Override the configured mode for this run."),
    ] = None,
) -> None:
    """Run the service until stopped (SIGTERM or Ctrl-C)."""
    from waitarr.bootstrap import build_engine, build_surface
    from waitarr.service import Service

    config = _load(config_path)
    _setup_logging(config.log_level)
    chosen = mode or config.mode
    engine = build_engine(config, simulate=chosen is Mode.OBSERVE)
    try:
        code = Service(config, engine, build_surface(config, engine)).run()
    except StateDocumentError as error:
        logging.getLogger("waitarr").error(
            "Refusing to start: the state file cannot be trusted (%s).", error
        )
        raise typer.Exit(EXIT_FAILURE) from error
    raise typer.Exit(code)


@app.command()
def check(config_path: ConfigOption = None) -> None:
    """Validate the config and read every service once. Never writes."""
    from waitarr.bootstrap import build_engine

    config = _load(config_path)
    _setup_logging("WARNING")
    engine = build_engine(config, simulate=True)
    typer.echo(f"Config: {config.path} (mode: {config.mode.value})")
    ok = True
    versions = engine.check_versions()
    kinds = config.service_kinds()
    for name, version in versions.items():
        assessment = assess(kinds[name], version)
        mark = {
            Verdict.TESTED: "OK  ",
            Verdict.SAME_SERIES: "OK  ",
            Verdict.ASSUMED: "WARN",
            Verdict.UNSUPPORTED: "WARN",
            Verdict.UNKNOWN: "FAIL",
        }[assessment.verdict]
        ok = ok and assessment.verdict is not Verdict.UNKNOWN
        typer.echo(f"[{mark}] {name}: {assessment.message}")
    for source in engine.sources:
        try:
            sessions = source.playbacks()
        except ServiceUnavailable as error:
            ok = False
            typer.echo(f"[FAIL] {source.name}: {error}")
            continue
        typer.echo(f"[OK  ] {source.name}: {len(sessions)} session(s) playing")
        for playback in sessions:
            paused = " [paused]" if playback.paused else ""
            typer.echo(f"         {playback.describe()}{paused}")
    for binding in engine.bindings:
        try:
            state = binding.target.read()
        except ServiceUnavailable as error:
            ok = False
            typer.echo(f"[FAIL] {binding.target.name}: {error}")
            continue
        step = reconcile(
            TargetRecord(),
            state,
            throttle=True,
            throttle_limits=binding.throttle_limits,
            simulate=True,
        )
        outcome = (
            f"would throttle to {format_limits(step.write.limits)}"
            if step.write is not None
            else f"would not write ({step.action})"
        )
        typer.echo(
            f"[OK  ] {binding.target.name}: alternative mode "
            f"{'on' if state.throttled else 'off'}, own alternative limits "
            f"{format_limits(state.limits)}; if demand started: {outcome}"
        )
    for binding in engine.task_bindings:
        _echo_tasks(binding)
    for diagnostic in engine.diagnose():
        warning = diagnostic.severity is DiagnosticSeverity.WARNING
        mark = "WARN" if warning else "NOTE"
        typer.echo(f"[{mark}] {diagnostic.message}")
    raise typer.Exit(EXIT_OK if ok else EXIT_FAILURE)


def _echo_tasks(binding: TaskBinding) -> None:
    """List the followed tasks the host knows. A host that cannot be read,
    or a key it does not list, is reported by the diagnostics, as a
    warning."""
    name = binding.host.name
    try:
        listed = {task.key: task for task in binding.host.tasks()}
    except ServiceUnavailable:
        return
    followed = [listed[key] for key in binding.keys if key in listed]
    role = (
        "held while something plays"
        if binding.suspend
        else "only reported (suspend_tasks is off)"
    )
    typer.echo(f"[OK  ] {name}: {len(followed)} scheduled task(s) {role}")
    for task in followed:
        last = f", last run {task.last.status}" if task.last else ""
        typer.echo(
            f"         {task.key} ({task.name}): {task.state.value}{last}"
        )


@app.command()
def status(
    url: Annotated[
        str,
        typer.Option(
            envvar="WAITARR_STATUS_URL", help="Base URL of a running Waitarr."
        ),
    ] = f"http://127.0.0.1:{DEFAULT_HTTP_PORT}",
    token: Annotated[
        str | None,
        typer.Option(
            envvar="WAITARR_WEBHOOK_TOKEN",
            help="Webhook token: unlocks who watches what and the URLs. "
            "Set it in the environment.",
        ),
    ] = None,
    quiet: Annotated[
        bool, typer.Option("--quiet", "-q", help="Exit code only.")
    ] = False,
) -> None:
    """Query a running Waitarr's /healthz (exit 0 when healthy)."""
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        raise typer.BadParameter(
            "must start with http:// or https://.", param_hint="--url"
        )
    request = urllib.request.Request(  # noqa: S310 -- the operator's own --url
        f"{url.rstrip('/')}/healthz",
        headers={"X-Waitarr-Token": token} if token else {},
    )
    try:
        # The scheme was checked above: only http and https reach urlopen.
        # nosemgrep: dynamic-urllib-use-detected
        with urllib.request.urlopen(request, timeout=5) as r:
            code, body = r.status, r.read()
    except urllib.error.HTTPError as error:
        code, body = error.code, error.read()
    except (urllib.error.URLError, OSError) as error:
        if not quiet:
            typer.echo(f"Waitarr is not answering at {url}: {error}", err=True)
        raise typer.Exit(EXIT_FAILURE) from error
    if not quiet:
        try:
            typer.echo(json.dumps(json.loads(body), indent=2))
        except ValueError:
            typer.echo(body.decode("utf-8", "replace"))
    raise typer.Exit(EXIT_OK if code == 200 else EXIT_FAILURE)


@app.command()
def restore(
    config_path: ConfigOption = None,
    yes: Annotated[
        bool,
        typer.Option(
            "--yes",
            help="Confirm: this writes to the targets and the task hosts.",
        ),
    ] = False,
) -> None:
    """Give back every target and scheduled task a previous active run
    still owns."""
    if not yes:
        typer.echo(
            "restore writes to qBittorrent (the speed limits) and to "
            "Jellyfin (it starts again the tasks Waitarr stopped): re-run "
            "with --yes to confirm.",
            err=True,
        )
        raise typer.Exit(EXIT_FAILURE)
    from waitarr.bootstrap import build_engine

    config = _load(config_path)
    _setup_logging(config.log_level)
    engine = build_engine(config, simulate=False)
    try:
        engine.load()
    except StateDocumentError as error:
        typer.echo(f"The state file cannot be trusted: {error}", err=True)
        raise typer.Exit(EXIT_FAILURE) from error
    raise typer.Exit(EXIT_OK if engine.restore_all() else EXIT_FAILURE)


def main() -> None:
    app()
