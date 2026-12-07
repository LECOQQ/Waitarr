import contextlib
import dataclasses
import errno
import logging
import threading
import time
from datetime import timedelta

import pytest

from tests.fakes import (
    THROTTLE,
    UNTHROTTLED,
    FakeSource,
    FakeTarget,
    MemoryStore,
    make_engine,
    playback,
)
from tests.unit.test_config import MINIMAL, load
from waitarr.bootstrap import build_surface
from waitarr.core.engine import TargetBinding
from waitarr.core.model import Diagnostic, DiagnosticSeverity
from waitarr.core.ports import WriteRefused
from waitarr.service import Service

LAN = Diagnostic(
    "main", DiagnosticSeverity.NOTICE, "main: LAN peers are not rate-limited"
)
UTP = Diagnostic(
    "main",
    DiagnosticSeverity.WARNING,
    "main: µTP traffic is not rate-limited",
)


class DiagnosingEngine:
    def __init__(self) -> None:
        self.found: list[Diagnostic] = []

    def diagnose(self) -> list[Diagnostic]:
        return list(self.found)


def _service(tmp_path) -> tuple[Service, DiagnosingEngine]:
    engine = DiagnosingEngine()
    config = load(tmp_path, MINIMAL + '\n[http]\nlisten = ""\n')
    return Service(config, engine), engine  # type: ignore[arg-type]


def test_healthz_marks_the_jellyfin_source_whose_libraries_are_unreadable(
    tmp_path,
):
    import requests

    from tests.fakes import THROTTLE, FakeTarget, make_engine
    from waitarr.adapters.jellyfin import JellyfinSource
    from waitarr.core.engine import TargetBinding

    reader = JellyfinSource("jellyfin", "http://127.0.0.1:1", "key")
    engine = make_engine(
        sources=[reader],
        targets=[TargetBinding(FakeTarget("main"), THROTTLE)],
    )
    config = load(tmp_path, MINIMAL + '\n[http]\nlisten = "127.0.0.1:0"\n')
    service = Service(config, engine, build_surface(config, engine))
    surface = service._http
    assert surface is not None
    surface.start()
    try:
        url = f"http://127.0.0.1:{surface.port}/healthz"
        assert requests.get(url, timeout=3).json()["libraries_unreadable"] == []
        reader._libraries_unreadable = True
        marked = requests.get(url, timeout=3).json()
        assert marked["libraries_unreadable"] == ["jellyfin"]
    finally:
        surface.stop()


def _messages(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records]


def test_a_diagnostic_is_logged_once_not_at_every_check(tmp_path, caplog):
    service, engine = _service(tmp_path)
    engine.found = [LAN]
    with caplog.at_level(logging.INFO, logger="waitarr"):
        service._diagnose()
        service._diagnose()
        service._diagnose()
    assert _messages(caplog).count(LAN.message) == 1


def test_a_new_diagnostic_is_logged_when_it_appears(tmp_path, caplog):
    service, engine = _service(tmp_path)
    engine.found = [LAN]
    service._diagnose()
    engine.found = [LAN, UTP]
    with caplog.at_level(logging.INFO, logger="waitarr"):
        service._diagnose()
    assert _messages(caplog) == [UTP.message]


def test_a_diagnostic_that_disappears_is_logged_as_resolved(tmp_path, caplog):
    service, engine = _service(tmp_path)
    engine.found = [LAN]
    service._diagnose()
    engine.found = []
    with caplog.at_level(logging.INFO, logger="waitarr"):
        service._diagnose()
        service._diagnose()
    assert _messages(caplog) == [f"No longer the case: {LAN.message}"]


class FailingDiagnosisEngine:
    simulate = False

    def __init__(self, error: Exception, stop_after: int = 2) -> None:
        self.error = error
        self.stop_after = stop_after
        self.ticks = 0
        self.restored = False
        self.interrupted = False
        self.budget: float | None = None
        self.service: Service | None = None

    def load(self) -> None:
        pass

    def check_versions(self) -> dict:
        return {}

    def diagnose(self) -> list[Diagnostic]:
        raise self.error

    def tick(self) -> None:
        self.ticks += 1
        if self.ticks >= self.stop_after and self.service is not None:
            self.service.stop()

    def interrupt(self) -> None:
        self.interrupted = True

    def restore_all(self, *, budget: float | None = None) -> bool:
        self.restored = True
        self.budget = budget
        return True


def test_stop_interrupts_the_engine_and_bounds_the_restore(tmp_path):
    engine = FailingDiagnosisEngine(RuntimeError("diagnosis bug"), 1)
    config = load(tmp_path, MINIMAL + '\n[http]\nlisten = ""\n')
    service = Service(config, engine)  # type: ignore[arg-type]
    engine.service = service
    assert service.run() == 0
    assert engine.interrupted
    assert engine.budget is not None
    assert 0 <= engine.budget <= 25


def test_a_target_the_stop_had_no_time_to_restore_stays_in_the_state_file(
    tmp_path, monkeypatch
):
    from tests.fakes import (
        THROTTLE,
        UNTHROTTLED,
        FakeSource,
        FakeTarget,
        MemoryStore,
        make_engine,
        playback,
    )
    from waitarr.core.engine import TargetBinding

    source = FakeSource()
    source.sessions = [playback()]
    target = FakeTarget("main")
    store = MemoryStore()
    engine = make_engine(
        sources=[source],
        targets=[TargetBinding(target, THROTTLE)],
        store=store,
    )
    config = load(tmp_path, MINIMAL + '\n[http]\nlisten = ""\n')
    service = Service(config, engine)
    run_tick = engine.tick

    def tick_then_stop() -> None:
        run_tick()
        service.stop()

    engine.tick = tick_then_stop  # type: ignore[method-assign]
    monkeypatch.setattr("waitarr.service._STOP_BUDGET", 0.0)
    assert service.run() == 1
    assert target.state != UNTHROTTLED
    assert "main" in str(store.document)


def test_a_failing_diagnosis_does_not_end_the_loop(tmp_path, caplog):
    engine = FailingDiagnosisEngine(RuntimeError("diagnosis bug"))
    config = load(tmp_path, MINIMAL + '\n[http]\nlisten = ""\n')
    service = Service(config, engine)  # type: ignore[arg-type]
    engine.service = service
    with caplog.at_level(logging.INFO, logger="waitarr"):
        assert service.run() == 0
    assert engine.ticks == 2
    assert engine.restored
    assert "Diagnosis failed; retrying at the next check." in _messages(caplog)


def test_a_refused_write_in_diagnosis_still_stops_the_daemon(tmp_path):
    engine = FailingDiagnosisEngine(WriteRefused("read-only"))
    config = load(tmp_path, MINIMAL + '\n[http]\nlisten = ""\n')
    service = Service(config, engine)  # type: ignore[arg-type]
    with pytest.raises(WriteRefused):
        service.run()
    assert engine.restored


class StubSurface:
    port = 0

    def __init__(self) -> None:
        self.stopped = False

    def start(self) -> None:
        pass

    def stop(self) -> None:
        self.stopped = True


def test_a_failing_save_at_shutdown_leaves_targets_held_and_stops_http(
    tmp_path, caplog
):
    source = FakeSource()
    source.sessions = [playback()]
    targets = [FakeTarget("main")]
    store = MemoryStore()
    engine = make_engine(
        sources=[source],
        targets=[TargetBinding(t, THROTTLE) for t in targets],
        store=store,
    )
    surface = StubSurface()
    config = load(tmp_path, MINIMAL + '\n[http]\nlisten = ""\n')
    service = Service(config, engine, lambda _wake: surface)
    run_tick = engine.tick

    def tick_then_fill_the_disk() -> None:
        run_tick()

        def full(_document: dict[str, object]) -> None:
            raise OSError(errno.ENOSPC, "No space left on device")

        store.save = full  # type: ignore[method-assign]
        service.stop()

    engine.tick = tick_then_fill_the_disk  # type: ignore[method-assign]
    with caplog.at_level(logging.INFO, logger="waitarr"):
        assert service.run() == 1
    assert surface.stopped
    assert all(t.state != UNTHROTTLED for t in targets)
    assert store.document["targets"]["main"]["ownership"] == "engaged"  # type: ignore[index]
    errors = [r.getMessage() for r in caplog.records if r.levelname == "ERROR"]
    assert sum("No space left on device" in m for m in errors) == 2


# -- a target that accepts the connection and never answers ------------------

_MUTE_TIMEOUT = 1.0


@pytest.fixture
def mute_target_url():
    import socket
    import threading

    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(16)
    port = server.getsockname()[1]
    held: list[socket.socket] = []
    closing = threading.Event()

    def accept() -> None:
        while not closing.is_set():
            try:
                held.append(server.accept()[0])
            except OSError:
                return

    thread = threading.Thread(target=accept, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}"
    # close() does not wake a blocked accept(): connect once to release it.
    closing.set()
    try:
        socket.create_connection(("127.0.0.1", port), timeout=2).close()
    except OSError:
        pass
    thread.join(5)
    server.close()
    for connection in held:
        connection.close()


def _frozen_engine(url: str):
    from qbit_core import QbitConfig

    from tests.fakes import THROTTLE, FakeSource, make_engine
    from waitarr.adapters.qbittorrent import QbittorrentTarget
    from waitarr.core.engine import TargetBinding

    target = QbittorrentTarget(
        "main",
        QbitConfig(host=url, username="admin", password="x"),
        read_only=False,
        timeout=_MUTE_TIMEOUT,
    )
    return make_engine(
        sources=[FakeSource()], targets=[TargetBinding(target, THROTTLE)]
    )


def test_a_tick_on_a_silent_target_lasts_about_its_timeout(mute_target_url):
    import time

    engine = _frozen_engine(mute_target_url)
    engine.load()
    started = time.monotonic()
    engine.tick()
    assert time.monotonic() - started < _MUTE_TIMEOUT * 4


def test_a_silent_target_delays_neither_healthz_nor_the_exit(
    tmp_path, mute_target_url
):
    import threading
    import time

    import requests

    engine = _frozen_engine(mute_target_url)
    config = load(tmp_path, MINIMAL + '\n[http]\nlisten = "127.0.0.1:0"\n')
    service = Service(config, engine, build_surface(config, engine))
    assert service._http is not None
    url = f"http://127.0.0.1:{service._http.port}/healthz"
    result: list[int] = []
    runner = threading.Thread(target=lambda: result.append(service.run()))
    started = time.monotonic()
    runner.start()
    try:
        served = None
        while served is None and time.monotonic() - started < 30:
            try:
                requests.get(url, timeout=1)
                served = time.monotonic() - started
            except requests.RequestException:
                time.sleep(0.02)
        assert served is not None
        assert served < _MUTE_TIMEOUT * 2
        time.sleep(_MUTE_TIMEOUT / 2)  # a read of the target is under way
        stopped = time.monotonic()
        service.stop()
        runner.join(_MUTE_TIMEOUT * 10)
        assert not runner.is_alive()
        assert time.monotonic() - stopped < _MUTE_TIMEOUT * 4
    finally:
        service.stop()
        runner.join(_MUTE_TIMEOUT * 10)
    assert result == [0]


def test_healthz_is_served_before_the_versions_are_checked(tmp_path):
    import requests

    from tests.fakes import THROTTLE, FakeSource, FakeTarget, make_engine
    from waitarr.core.engine import TargetBinding

    engine = make_engine(
        sources=[FakeSource()],
        targets=[TargetBinding(FakeTarget("main"), THROTTLE)],
    )
    config = load(tmp_path, MINIMAL + '\n[http]\nlisten = "127.0.0.1:0"\n')
    service = Service(config, engine, build_surface(config, engine))
    assert service._http is not None
    url = f"http://127.0.0.1:{service._http.port}/healthz"
    seen: list[object] = []
    check_versions = engine.check_versions

    def probe_then_check() -> dict:
        # The version checks may wait on a target: /healthz must answer now.
        try:
            # 503 is fine: no tick has run yet; only an answer counts.
            seen.append(requests.get(url, timeout=3).status_code)
        except requests.RequestException as error:
            seen.append(error)
        service.stop()
        return check_versions()

    engine.check_versions = probe_then_check  # type: ignore[method-assign]
    assert service.run() == 0
    assert seen in ([200], [503])


# -- a webhook that never arrives ---------------------------------------------

WEBHOOK = MINIMAL + '\n[http]\nlisten = "127.0.0.1:0"\nwebhook = true\n'
NO_HOOK = "Playback found by polling, no webhook received"


def _watched(tmp_path, text=WEBHOOK, environ=None):
    source = FakeSource()
    engine = make_engine(
        sources=[source], targets=[TargetBinding(FakeTarget("main"), THROTTLE)]
    )
    return Service(load(tmp_path, text, environ), engine), source, engine


def _look(service, engine, now):
    engine.tick()
    service._watch_webhook(now)


def _hook_warnings(caplog):
    return [m for m in _messages(caplog) if NO_HOOK in m]


def test_a_playback_found_by_polling_with_no_webhook_is_warned_once(
    tmp_path, caplog
):
    service, source, engine = _watched(tmp_path)
    _look(service, engine, 0.0)
    source.sessions = [playback()]
    with caplog.at_level(logging.WARNING, logger="waitarr"):
        _look(service, engine, 15.0)
        assert _hook_warnings(caplog) == []
        _look(service, engine, 45.0)
        source.sessions = [playback(), playback(session_id="s2")]
        _look(service, engine, 60.0)
        _look(service, engine, 90.0)
    assert len(_hook_warnings(caplog)) == 1


def test_a_playback_already_there_when_the_source_first_answers_is_no_warning(
    tmp_path, caplog
):
    service, source, engine = _watched(tmp_path)
    source.down = True
    _look(service, engine, 0.0)
    source.down = False
    source.sessions = [playback()]
    with caplog.at_level(logging.WARNING, logger="waitarr"):
        _look(service, engine, 15.0)
        _look(service, engine, 60.0)
    assert _hook_warnings(caplog) == []


def test_a_webhook_that_came_with_the_playback_is_no_warning(tmp_path, caplog):
    service, source, engine = _watched(tmp_path)
    _look(service, engine, 0.0)
    service._last_hook = 14.9
    source.sessions = [playback()]
    with caplog.at_level(logging.WARNING, logger="waitarr"):
        _look(service, engine, 15.0)
        _look(service, engine, 60.0)
    assert _hook_warnings(caplog) == []


def test_a_webhook_late_within_the_grace_window_is_no_warning(tmp_path, caplog):
    service, source, engine = _watched(tmp_path)
    _look(service, engine, 0.0)
    source.sessions = [playback()]
    with caplog.at_level(logging.WARNING, logger="waitarr"):
        _look(service, engine, 15.0)
        service._last_hook = 25.0
        _look(service, engine, 60.0)
    assert _hook_warnings(caplog) == []


def test_a_playback_already_there_at_startup_is_no_warning(tmp_path, caplog):
    service, source, engine = _watched(tmp_path)
    source.sessions = [playback()]
    with caplog.at_level(logging.WARNING, logger="waitarr"):
        _look(service, engine, 0.0)
        _look(service, engine, 60.0)
    assert _hook_warnings(caplog) == []


def test_nothing_is_said_about_the_webhook_when_it_is_off(tmp_path, caplog):
    service, source, engine = _watched(
        tmp_path, MINIMAL + '\n[http]\nlisten = ""\n'
    )
    _look(service, engine, 0.0)
    source.sessions = [playback()]
    with caplog.at_level(logging.WARNING, logger="waitarr"):
        _look(service, engine, 15.0)
        _look(service, engine, 60.0)
    assert _hook_warnings(caplog) == []


def test_the_warning_names_neither_the_token_nor_the_url(tmp_path, caplog):
    service, source, engine = _watched(
        tmp_path, environ={"WAITARR_WEBHOOK_TOKEN": "UNMISTAKABLE-TOKEN"}
    )
    _look(service, engine, 0.0)
    source.sessions = [playback()]
    with caplog.at_level(logging.DEBUG, logger="waitarr"):
        _look(service, engine, 15.0)
        _look(service, engine, 60.0)
    (message,) = _hook_warnings(caplog)
    assert "UNMISTAKABLE" not in "".join(_messages(caplog))
    assert "://" not in message
    assert "/hooks/" not in message


class PluginSource:
    name = "jellyfin"

    def __init__(self, active=True, error=None):
        self.active = active
        self.error = error

    def webhook_plugin_active(self):
        if self.error:
            raise self.error
        return self.active


def _plugin_check(tmp_path, source, caplog, text=WEBHOOK):
    engine = make_engine(
        sources=[source],
        targets=[TargetBinding(FakeTarget("main"), THROTTLE)],
    )
    service = Service(load(tmp_path, text), engine)
    with caplog.at_level(logging.INFO, logger="waitarr"):
        service._check_webhook_plugin()
    return [(r.levelname, r.getMessage()) for r in caplog.records]


def test_a_missing_webhook_plugin_is_warned_about(tmp_path, caplog):
    records = _plugin_check(tmp_path, PluginSource(active=False), caplog)
    assert [level for level, _ in records] == ["WARNING"]
    assert "Webhook plugin" in records[0][1]


def test_an_active_webhook_plugin_is_not_mentioned(tmp_path, caplog):
    assert _plugin_check(tmp_path, PluginSource(), caplog) == []


def test_an_unreadable_plugin_list_is_a_notice_not_a_warning(tmp_path, caplog):
    from waitarr.core.ports import ServiceUnavailable

    records = _plugin_check(
        tmp_path, PluginSource(error=ServiceUnavailable("cannot reach")), caplog
    )
    assert [level for level, _ in records] == ["INFO"]


def test_the_plugin_is_not_looked_for_when_the_webhook_is_off(tmp_path, caplog):
    records = _plugin_check(
        tmp_path,
        PluginSource(active=False),
        caplog,
        MINIMAL + '\n[http]\nlisten = ""\n',
    )
    assert records == []


# -- the same, through the loop ------------------------------------------------


class PluginFake(FakeSource):
    def __init__(self, active=False, error=None):
        super().__init__()
        self.active = active
        self.error = error

    def webhook_plugin_active(self):
        if self.error:
            raise self.error
        return self.active


@contextlib.contextmanager
def _looping(tmp_path, source, monkeypatch):
    monkeypatch.setattr("waitarr.service._HOOK_GRACE", 0.3)
    engine = make_engine(
        sources=[source], targets=[TargetBinding(FakeTarget("main"), THROTTLE)]
    )
    config = dataclasses.replace(
        load(tmp_path, WEBHOOK), poll_interval=timedelta(milliseconds=50)
    )
    service = Service(config, engine)
    outcome: list[object] = []

    def run() -> None:
        try:
            outcome.append(service.run())
        except BaseException as error:
            outcome.append(error)

    runner = threading.Thread(target=run)
    runner.start()
    try:
        yield service, engine
    finally:
        service.stop()
        runner.join(10)
    assert outcome == [0]


def _until(condition, timeout=3.0):
    end = time.monotonic() + timeout
    while not condition() and time.monotonic() < end:
        time.sleep(0.02)


def test_the_loop_warns_of_a_missing_plugin_and_a_webhook_that_never_comes(
    tmp_path, caplog, monkeypatch
):
    caplog.set_level(logging.INFO, logger="waitarr")
    source = PluginFake(active=False)
    with _looping(tmp_path, source, monkeypatch) as (service, _):
        _until(lambda: service._seen is not None)
        source.sessions = [playback()]
        _until(lambda: _hook_warnings(caplog))
    assert len(_hook_warnings(caplog)) == 1
    assert any("no active Webhook plugin" in m for m in _messages(caplog))


def test_the_loop_notes_a_webhook_that_wakes_it(tmp_path, caplog, monkeypatch):
    caplog.set_level(logging.INFO, logger="waitarr")
    source = PluginFake(active=True)
    with _looping(tmp_path, source, monkeypatch) as (service, engine):
        _until(lambda: service._seen is not None)
        source.sessions = [playback()]
        service.wake()
        _until(lambda: engine.status().playbacks)
        time.sleep(1.0)  # three times the grace window
        assert engine.status().playbacks
    assert _hook_warnings(caplog) == []


def test_a_plugin_check_that_breaks_does_not_end_the_loop(
    tmp_path, caplog, monkeypatch
):
    caplog.set_level(logging.INFO, logger="waitarr")
    source = PluginFake(error=RecursionError())
    with _looping(tmp_path, source, monkeypatch) as (_, engine):
        _until(lambda: engine.status().last_tick_at is not None)
        assert engine.status().last_tick_at is not None
