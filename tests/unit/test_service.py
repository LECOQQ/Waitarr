import errno
import logging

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
