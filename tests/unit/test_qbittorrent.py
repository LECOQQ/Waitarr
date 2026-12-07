import sys
import typing

import pytest
import qbittorrentapi
from qbit_core import QbitConfig, QbitConnectionError
from qbittorrentapi.definitions import ClientCache

from waitarr.adapters import qbittorrent as adapter
from waitarr.adapters.qbittorrent import (
    READ_METHODS,
    QbittorrentTarget,
    ReadOnlyClient,
    WriteForbidden,
    diagnose_preferences,
)
from waitarr.core.model import Limits, TargetState
from waitarr.core.ports import ServiceUnavailable

CONFIG = QbitConfig(host="http://qbit:8080", username="admin", password="pw")

# Every client method that changes qBittorrent. A read-only Waitarr must
# refuse each of them; none may ever appear in READ_METHODS.
WRITE_METHODS = (
    "app_set_preferences",
    "transfer_set_speed_limits_mode",
    "transfer_toggle_speed_limits_mode",
    "transfer_set_download_limit",
    "transfer_set_upload_limit",
    "torrents_pause",
    "torrents_stop",
    "torrents_resume",
    "torrents_start",
    "torrents_delete",
    "torrents_add",
    "torrents_set_download_limit",
    "torrents_set_upload_limit",
    "torrents_recheck",
    "app_shutdown",
    "auth_log_out",
)


class FakeQbit:
    """Stands in for a qbittorrent-api client; records every call."""

    def __init__(self, *, mode=False, alt_dl=0, alt_up=0, scheduler=False):
        self.mode = mode
        self.preferences = {
            "dl_limit": 0,
            "up_limit": 0,
            "alt_dl_limit": alt_dl,
            "alt_up_limit": alt_up,
            "scheduler_enabled": scheduler,
        }
        self.calls: list[str] = []
        self.error: Exception | None = None

    def _enter(self, name):
        self.calls.append(name)
        if self.error is not None:
            raise self.error

    def app_version(self):
        self._enter("app_version")
        return "v5.1.4"

    def app_web_api_version(self):
        self._enter("app_web_api_version")
        return "2.11.4"

    def app_preferences(self):
        self._enter("app_preferences")
        return dict(self.preferences)

    def transfer_speed_limits_mode(self):
        self._enter("transfer_speed_limits_mode")
        return "1" if self.mode else "0"

    def transfer_set_speed_limits_mode(self, intended_state=None):
        self._enter("transfer_set_speed_limits_mode")
        self.mode = bool(intended_state)

    def app_set_preferences(self, prefs=None):
        self._enter("app_set_preferences")
        self.preferences.update(prefs or {})

    @property
    def writes(self):
        return [c for c in self.calls if c in WRITE_METHODS]


def target(fake, *, read_only=False):
    return QbittorrentTarget(
        "main", CONFIG, read_only=read_only, connect=lambda c, t: fake
    )


HELD = TargetState(True, Limits(1024, 2048))


def test_read_only_client_forwards_every_read_method():
    fake = FakeQbit()
    client = ReadOnlyClient(fake)
    for name in sorted(READ_METHODS):
        if hasattr(fake, name):
            assert getattr(client, name) == getattr(fake, name)


def test_every_read_method_exists_on_the_real_client():
    for name in READ_METHODS:
        assert callable(getattr(qbittorrentapi.Client, name)), name


def test_no_known_write_method_is_in_the_read_list():
    assert READ_METHODS.isdisjoint(WRITE_METHODS)


def _classes_in(tp, module, seen=None):
    """Every class a return type is made of: its arguments, and the
    arguments of its generic bases (`TorrentInfoList` holds its items
    only there)."""
    seen = set() if seen is None else seen
    if isinstance(tp, str | typing.ForwardRef):
        name = tp if isinstance(tp, str) else tp.__forward_arg__
        tp = getattr(sys.modules[module], name, None)
    if tp is None or tp in seen:
        return seen
    seen.add(tp)
    origin = typing.get_origin(tp) or tp
    for arg in typing.get_args(tp):
        _classes_in(arg, module, seen)
    for base in getattr(origin, "__orig_bases__", ()):
        _classes_in(base, origin.__module__, seen)
    return seen


def _returns_a_client_keeper(function):
    returned = typing.get_type_hints(function)["return"]
    return any(
        isinstance(c, type) and issubclass(c, ClientCache)
        for c in _classes_in(returned, function.__module__)
    )


def _keeps_a_client(method):
    return _returns_a_client_keeper(getattr(qbittorrentapi.Client, method))


def _own_public_methods():
    return [
        name
        for name, member in vars(ReadOnlyClient).items()
        if not name.startswith("_") and callable(member)
    ]


def test_no_read_method_returns_an_object_that_keeps_the_client():
    # An item that keeps the client exposes stop() and delete(): it would
    # carry a write past the allow-list. Torrents are read as snapshots.
    assert not [m for m in sorted(READ_METHODS) if _keeps_a_client(m)]


def test_no_own_method_of_the_guard_returns_an_object_keeping_the_client():
    own = _own_public_methods()
    assert own
    assert not [
        m for m in own if _returns_a_client_keeper(getattr(ReadOnlyClient, m))
    ]


def test_the_client_keeping_check_sees_a_torrent_list():
    assert _keeps_a_client("torrents_info")


def test_torrents_are_read_as_frozen_snapshots_through_the_guard():
    class FakeWithTorrents(FakeQbit):
        def torrents_info(self, **kwargs):
            return [{"hash": "abc", "name": "n", "state": "uploading"}]

    fake = FakeWithTorrents()
    client = ReadOnlyClient(fake)
    (snapshot,) = client.torrent_snapshots()
    assert (snapshot.hash, snapshot.state) == ("abc", "uploading")
    with pytest.raises(WriteForbidden):
        _ = client.torrents_info


@pytest.mark.parametrize("method", WRITE_METHODS)
def test_read_only_client_refuses_every_write_method(method):
    fake = FakeQbit()
    client = ReadOnlyClient(fake)
    with pytest.raises(WriteForbidden):
        getattr(client, method)
    assert fake.calls == []


def test_read_only_client_refuses_a_method_it_has_never_heard_of():
    with pytest.raises(WriteForbidden):
        _ = ReadOnlyClient(FakeQbit()).brand_new_write_method


def test_read_only_client_refuses_every_real_method_outside_the_read_list():
    # A method qbittorrent-api adds tomorrow is refused until listed.
    real = [
        name
        for name in dir(qbittorrentapi.Client)
        if not name.startswith("_")
        and callable(getattr(qbittorrentapi.Client, name, None))
        and name not in READ_METHODS
    ]
    assert real
    client = ReadOnlyClient(object())
    for name in real:
        with pytest.raises(WriteForbidden):
            getattr(client, name)


def test_a_read_only_target_reads_without_any_write():
    fake = FakeQbit(mode=True, alt_dl=500 * 1024, alt_up=600 * 1024)
    state = target(fake, read_only=True).read()
    assert state == TargetState(True, Limits(500 * 1024, 600 * 1024))
    assert set(fake.calls) <= READ_METHODS


def test_a_read_only_target_reports_its_version_and_diagnostics():
    fake = FakeQbit(scheduler=True)
    qbit = target(fake, read_only=True)
    version = qbit.version()
    assert (version.version, version.api_version) == ("v5.1.4", "2.11.4")
    assert any("scheduler" in d.message for d in qbit.diagnose())
    assert set(fake.calls) <= READ_METHODS


def test_apply_in_read_only_mode_raises_write_forbidden_before_any_call():
    fake = FakeQbit()
    with pytest.raises(WriteForbidden):
        target(fake, read_only=True).apply(HELD)
    assert fake.calls == []


def test_apply_writes_limits_and_mode_when_both_differ():
    fake = FakeQbit()
    target(fake).apply(HELD)
    assert fake.mode is True
    assert (
        fake.preferences["alt_dl_limit"],
        fake.preferences["alt_up_limit"],
    ) == (
        1024,
        2048,
    )


def test_apply_writes_the_limits_before_the_switch():
    # The port's contract (`ThrottleTarget.apply`): the core retries a write
    # found half-way only when it left the old switch with the new limits.
    fake = FakeQbit()
    target(fake).apply(HELD)
    assert fake.writes == [
        "app_set_preferences",
        "transfer_set_speed_limits_mode",
    ]


def test_apply_leaves_the_limits_alone_when_they_already_match():
    fake = FakeQbit(alt_dl=1024, alt_up=2048)
    target(fake).apply(HELD)
    assert fake.mode is True
    assert "app_set_preferences" not in fake.calls


def test_apply_writes_nothing_when_the_target_is_already_in_that_state():
    fake = FakeQbit(mode=True, alt_dl=1024, alt_up=2048)
    target(fake).apply(HELD)
    assert fake.writes == []


def test_apply_changes_only_the_mode_to_restore_the_state_found_before():
    fake = FakeQbit(mode=True, alt_dl=500 * 1024, alt_up=500 * 1024)
    target(fake).apply(TargetState(False, Limits(500 * 1024, 500 * 1024)))
    assert fake.mode is False
    assert fake.writes == ["transfer_set_speed_limits_mode"]


def test_a_qbittorrent_api_error_becomes_service_unavailable():
    fake = FakeQbit()
    fake.error = qbittorrentapi.APIConnectionError("connection refused")
    with pytest.raises(ServiceUnavailable) as caught:
        target(fake).read()
    assert "APIConnectionError" in str(caught.value)


def test_a_published_error_names_the_target_and_never_its_address(caplog):
    fake = FakeQbit()
    fake.error = qbittorrentapi.APIConnectionError(
        "HTTPConnectionPool(host='qbit.example', port=9091): Max retries"
    )
    with caplog.at_level("DEBUG", logger="waitarr"):
        with pytest.raises(ServiceUnavailable) as caught:
            target(fake).read()
    message = str(caught.value)
    assert "main" in message
    assert "APIConnectionError" in message
    assert "qbit.example" not in message
    assert "9091" not in message
    assert "qbit:8080" not in message
    assert "qbit.example" in caplog.text


def test_an_api_error_forces_a_reconnect_on_the_next_call():
    connections = []

    def connect(config, timeout):
        connections.append(1)
        return fake

    fake = FakeQbit()
    qbit = QbittorrentTarget("main", CONFIG, read_only=False, connect=connect)
    qbit.read()
    fake.error = qbittorrentapi.Forbidden403Error("session expired")
    with pytest.raises(ServiceUnavailable):
        qbit.read()
    fake.error = None
    qbit.read()
    assert len(connections) == 2


def test_a_failed_connection_is_service_unavailable():
    def connect(config, timeout):
        raise QbitConnectionError("Unable to connect to qBittorrent")

    qbit = QbittorrentTarget("main", CONFIG, read_only=False, connect=connect)
    with pytest.raises(ServiceUnavailable):
        qbit.read()


def test_an_unrelated_bug_is_not_swallowed():
    fake = FakeQbit()
    fake.error = KeyError("bug")
    with pytest.raises(KeyError):
        target(fake).read()


def test_the_default_connection_uses_qbit_core(monkeypatch):
    seen = {}

    def create(config, *, request_timeout):
        seen["args"] = (config, request_timeout)
        return FakeQbit()

    monkeypatch.setattr(adapter, "create_qbit_client", create)
    QbittorrentTarget("main", CONFIG, read_only=True, timeout=3.0).read()
    assert seen["args"] == (CONFIG, 3.0)


SAFE = {
    "bittorrent_protocol": 0,
    "limit_utp_rate": True,
    "limit_lan_peers": True,
}


def test_safe_rate_limit_settings_raise_nothing():
    assert diagnose_preferences("main", SAFE) == []


@pytest.mark.parametrize("protocol", [0, 2])
def test_unlimited_utp_is_a_warning_when_utp_is_in_use(protocol):
    found = diagnose_preferences(
        "main",
        {**SAFE, "bittorrent_protocol": protocol, "limit_utp_rate": False},
    )
    assert [(d.severity, d.target) for d in found] == [("warning", "main")]
    assert "µTP traffic is not rate-limited" in found[0].message
    assert "Apply rate limit to µTP protocol" in found[0].message


def test_unlimited_utp_does_not_matter_over_tcp_only():
    found = diagnose_preferences(
        "main", {**SAFE, "bittorrent_protocol": 1, "limit_utp_rate": False}
    )
    assert found == []


def test_unlimited_lan_peers_is_a_notice():
    found = diagnose_preferences("main", {**SAFE, "limit_lan_peers": False})
    assert [d.severity for d in found] == ["notice"]
    assert "Apply rate limit to peers on LAN" in found[0].message


def test_diagnosis_goes_through_the_read_only_client():
    fake = FakeQbit()
    fake.preferences.update({"bittorrent_protocol": 0, "limit_utp_rate": False})
    found = target(fake, read_only=True).diagnose()
    assert any("µTP" in d.message for d in found)
    assert set(fake.calls) <= READ_METHODS


def test_a_call_that_never_returns_is_given_up_and_the_next_one_refused():
    import threading
    import time

    release = threading.Event()
    connects: list[int] = []

    def hang(_config, _timeout):
        connects.append(1)
        release.wait(10)
        return FakeQbit()

    qbit = QbittorrentTarget(
        "main", CONFIG, read_only=False, timeout=0.2, connect=hang
    )
    try:
        started = time.monotonic()
        with pytest.raises(ServiceUnavailable, match="no answer within"):
            qbit.read()
        with pytest.raises(ServiceUnavailable, match="earlier call"):
            qbit.read()
        assert time.monotonic() - started < 3
        assert len(connects) == 1
    finally:
        release.set()
    assert qbit._worker is not None
    qbit._worker.join(5)
    assert qbit.read() == TargetState(False, Limits(0, 0))
