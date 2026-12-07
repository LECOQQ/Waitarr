import logging

import pytest

from tests.unit.test_config import MINIMAL, load
from waitarr.bootstrap import build_surface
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

    def restore_all(self) -> bool:
        self.restored = True
        return True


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
