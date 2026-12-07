import ast
import inspect
from datetime import timedelta

import pytest

from tests.fake_jellyfin import FakeJellyfin, session
from tests.fakes import (
    THROTTLE,
    UNTHROTTLED,
    FakeClock,
    FakeSource,
    FakeTarget,
    MemoryStore,
    RecordingHeartbeat,
    RecordingNotifier,
    make_engine,
    playback,
)
from waitarr.adapters.jellyfin import JellyfinSource
from waitarr.core import engine as engine_module
from waitarr.core.engine import UNREACHABLE_REMINDER, TargetBinding
from waitarr.core.model import DiagnosticSeverity, Limits, TargetState
from waitarr.core.policy import GlobalHysteresisPolicy, PlaybackFilter
from waitarr.core.ports import ServiceUnavailable, Severity
from waitarr.core.reconcile import Ownership, TargetPhase
from waitarr.core.records import StateDocumentError

HELD = TargetState(True, THROTTLE)


class World:
    def __init__(
        self,
        *,
        simulate=False,
        store=None,
        targets=None,
        clock=None,
        failure_threshold=2,
    ):
        self.clock = clock or FakeClock()
        self.source = FakeSource()
        self.targets = targets or [FakeTarget("main")]
        self.store = store or MemoryStore()
        self.notifier = RecordingNotifier()
        self.heartbeat = RecordingHeartbeat()
        self.engine = make_engine(
            sources=[self.source],
            targets=[TargetBinding(t, THROTTLE) for t in self.targets],
            store=self.store,
            notifier=self.notifier,
            heartbeat=self.heartbeat,
            simulate=simulate,
            failure_threshold=failure_threshold,
            clock=self.clock,
        )
        self.engine.load()

    @property
    def target(self):
        return self.targets[0]

    def tick(self, seconds=15):
        self.clock.advance(seconds)
        self.engine.tick()


def test_playback_throttles_and_stopping_restores_after_the_delay():
    w = World()
    w.tick()
    assert w.target.writes == []
    w.source.sessions = [playback()]
    w.tick()
    assert w.target.state == HELD
    w.source.sessions = []
    w.tick(60)
    assert w.target.state == HELD
    w.tick(121)
    assert w.target.state == UNTHROTTLED
    assert w.target.writes == [HELD, UNTHROTTLED]


def test_a_pause_shorter_than_the_delay_does_not_switch_back_and_forth():
    w = World()
    w.source.sessions = [playback()]
    w.tick()
    w.source.sessions = [playback(paused=True)]
    for _ in range(8):
        w.tick()
    w.source.sessions = [playback()]
    w.tick()
    assert w.target.writes == [HELD]


def test_every_target_is_throttled():
    w = World(targets=[FakeTarget("main"), FakeTarget("second")])
    w.source.sessions = [playback()]
    w.tick()
    assert [t.state for t in w.targets] == [HELD, HELD]


def test_a_throttle_already_on_is_never_touched():
    human = TargetState(True, Limits(50_000, 50_000))
    w = World(targets=[FakeTarget("main", human)])
    w.source.sessions = [playback()]
    w.tick()
    w.source.sessions = []
    w.tick(600)
    assert w.target.writes == []
    assert w.target.state == human


def test_a_human_change_during_playback_is_respected_until_it_ends():
    w = World()
    w.source.sessions = [playback()]
    w.tick()
    w.target.state = UNTHROTTLED  # someone clicks the turtle off
    w.tick()
    w.tick()
    assert w.target.writes == [HELD]
    w.source.sessions = []
    w.tick(600)
    assert w.target.writes == [HELD]
    w.source.sessions = [playback()]
    w.tick()
    assert w.target.writes == [HELD, HELD]


def test_restart_after_a_crash_gives_the_state_back():
    store = MemoryStore()
    clock = FakeClock()
    target = FakeTarget("main")
    first = World(store=store, targets=[target], clock=clock)
    first.source.sessions = [playback()]
    first.tick()
    assert target.state == HELD
    # Crash: no shutdown. A new process starts later, nothing playing.
    clock.advance(600)
    second = World(store=store, targets=[target], clock=clock)
    second.tick()
    assert target.state == UNTHROTTLED


def test_restart_during_playback_keeps_ownership():
    store = MemoryStore()
    clock = FakeClock()
    target = FakeTarget("main")
    first = World(store=store, targets=[target], clock=clock)
    first.source.sessions = [playback()]
    first.tick()
    second = World(store=store, targets=[target], clock=clock)
    second.source.sessions = [playback()]
    second.tick()
    second.source.sessions = []
    second.tick(600)
    assert target.writes == [HELD, UNTHROTTLED]


def test_shutdown_restores_what_waitarr_owns():
    w = World()
    w.source.sessions = [playback()]
    w.tick()
    assert w.engine.restore_all()
    assert w.target.state == UNTHROTTLED


def test_a_crash_mid_write_is_undone_at_the_next_start():
    store = MemoryStore()
    target = FakeTarget("main")
    target.fail_writes = True
    first = World(store=store, targets=[target])
    first.source.sessions = [playback()]
    first.tick()
    assert target.state == UNTHROTTLED
    target.fail_writes = False
    second = World(store=store, targets=[target])
    assert second.engine.restore_all()
    assert target.state == UNTHROTTLED
    assert target.writes == []
    assert second.engine.status().targets["main"].ownership is Ownership.IDLE


def test_limits_a_human_left_after_switching_off_are_given_back():
    w = World()
    w.source.sessions = [playback()]
    w.tick()
    w.target.state = TargetState(False, THROTTLE)  # turtle clicked off
    w.tick()
    w.source.sessions = []
    w.tick(600)
    assert w.target.state == UNTHROTTLED
    assert w.target.writes == [HELD, UNTHROTTLED]


def test_a_state_file_owning_an_unconfigured_target_refuses_to_start():
    store = MemoryStore()
    first = World(store=store, targets=[FakeTarget("main")])
    first.source.sessions = [playback()]
    first.tick()
    with pytest.raises(StateDocumentError, match="main"):
        World(store=store, targets=[FakeTarget("primary")])


def test_unreachable_source_changes_nothing_and_notifies_once():
    w = World()
    w.source.sessions = [playback()]
    w.tick()
    w.source.down = True
    for _ in range(5):
        w.tick(600)
    assert w.target.state == HELD
    assert [n.severity for n in w.notifier.sent] == [Severity.FAILURE]
    assert not w.engine.status().healthy
    w.source.down = False
    w.source.sessions = []
    w.tick()
    assert [n.severity for n in w.notifier.sent] == [
        Severity.FAILURE,
        Severity.RECOVERY,
    ]


def _outage_lines(caplog, name):
    return [m for m in _messages(caplog) if m.startswith(f"{name}:")]


def test_an_outage_over_many_ticks_is_logged_once(caplog):
    caplog.set_level("INFO", logger="waitarr")
    w = World()
    w.source.down = True
    for _ in range(20):
        w.tick(15)
    assert len(_outage_lines(caplog, w.source.name)) == 1


def test_a_long_outage_is_reminded_after_the_delay(caplog):
    caplog.set_level("INFO", logger="waitarr")
    w = World()
    w.target.down = True
    w.tick(15)
    w.tick(int(UNREACHABLE_REMINDER.total_seconds()) - 60)
    assert len(_outage_lines(caplog, w.target.name)) == 1
    w.tick(120)
    lines = _outage_lines(caplog, w.target.name)
    assert len(lines) == 2
    assert "still unreachable" in lines[1]
    w.tick(15)
    assert len(_outage_lines(caplog, w.target.name)) == 2


def test_recovery_is_logged_once(caplog):
    caplog.set_level("INFO", logger="waitarr")
    w = World()
    w.source.down = True
    w.tick()
    w.source.down = False
    w.tick()
    w.tick()
    lines = _outage_lines(caplog, w.source.name)
    assert len(lines) == 2
    assert "reachable again" in lines[1]


def test_unreachable_target_is_left_alone():
    w = World()
    w.target.down = True
    w.source.sessions = [playback()]
    w.tick()
    w.tick()
    assert w.target.writes == []
    assert w.heartbeat.beats[-1][0] is False
    w.target.down = False
    w.tick()
    assert w.target.state == HELD


def test_a_failed_write_is_retried():
    w = World()
    w.target.fail_writes = True
    w.source.sessions = [playback()]
    w.tick()
    assert w.target.state == UNTHROTTLED
    w.target.fail_writes = False
    w.tick()
    assert w.target.state == HELD


def test_a_refused_write_keeps_the_target_down_from_its_first_failure():
    seen_mid_tick = []

    class Watching(FakeTarget):
        def apply(self, state):
            seen_mid_tick.append(w.engine.status().services["main"])
            super().apply(state)

    w = World(failure_threshold=1, targets=[Watching("main")])
    w.target.fail_writes = True
    w.source.sessions = [playback()]
    w.tick()
    first = w.engine.status().services["main"].since
    for _ in range(3):
        w.tick()
        status = w.engine.status()
        health = status.services["main"]
        assert health.reachable is False
        assert health.since == first
        assert health.error is not None
        assert status.healthy is False
    assert [h.reachable for h in seen_mid_tick[1:]] == [False] * 3
    w.target.fail_writes = False
    w.tick()
    health = w.engine.status().services["main"]
    assert health.reachable is True
    assert health.error is None
    assert w.engine.status().healthy is True


def test_a_target_is_up_again_once_no_write_is_attempted_after_a_refusal():
    w = World(failure_threshold=1)
    w.target.fail_writes = True
    w.source.sessions = [playback()]
    w.tick()
    w.tick()
    assert w.engine.status().services["main"].reachable is False
    w.target.fail_writes = False
    w.target.state = TargetState(True, Limits(50_000, 50_000))
    w.tick()
    w.source.sessions = []
    w.tick()
    status = w.engine.status()
    assert status.services["main"].reachable is True
    assert status.services["main"].error is None
    assert status.healthy is True


def test_a_refused_target_stays_down_through_a_tick_that_does_not_read_it():
    w = World(failure_threshold=1)
    w.target.fail_writes = True
    w.source.sessions = [playback()]
    w.tick()
    w.tick()
    refused = w.engine.status().services["main"]
    assert refused.reachable is False
    w.source.down = True
    w.tick()
    health = w.engine.status().services["main"]
    assert health.reachable is False
    assert health.since == refused.since
    w.source.down = False
    w.target.fail_writes = False
    w.target.state = TargetState(True, Limits(50_000, 50_000))
    w.tick()
    w.source.sessions = []
    w.tick()
    assert w.engine.status().services["main"].reachable is True


def test_a_target_that_reads_but_refuses_writes_notifies_once():
    w = World(failure_threshold=1)
    w.target.fail_writes = True
    w.source.sessions = [playback()]
    for _ in range(4):
        w.tick()
    assert [n.severity for n in w.notifier.sent] == [Severity.FAILURE]
    w.target.fail_writes = False
    w.tick()
    assert w.target.state == HELD
    assert [n.severity for n in w.notifier.sent] == [
        Severity.FAILURE,
        Severity.RECOVERY,
    ]


def test_observation_mode_never_writes_and_never_persists():
    w = World(simulate=True)
    w.source.sessions = [playback()]
    w.tick()
    w.target.state = HELD  # a human acts meanwhile
    w.tick()
    w.source.sessions = []
    w.tick(600)
    assert w.engine.restore_all()
    assert w.target.writes == []
    assert w.store.saves == 0


def test_a_confirmed_release_leaves_no_pending_origin_in_the_file():
    w = World()
    w.source.sessions = [playback()]
    w.tick()
    w.source.sessions = []
    w.tick(200)
    assert w.target.state == UNTHROTTLED
    persisted = w.store.document["targets"]["main"]  # type: ignore[index]
    assert persisted["pending"] is None
    assert persisted["pending_from"] is None


def test_a_release_that_did_not_land_is_shown_as_releasing():
    w = World()
    w.source.sessions = [playback()]
    w.tick()
    w.target.fail_writes = True
    w.source.sessions = []
    w.tick(200)
    status = w.engine.status().targets["main"]
    assert status.ownership is Ownership.IDLE
    assert status.phase is TargetPhase.RELEASING
    assert w.heartbeat.beats[-1][1].count("main=releasing") == 1
    with pytest.raises(StateDocumentError, match="still owns main"):
        make_engine(
            sources=[w.source],
            targets=[TargetBinding(FakeTarget("other"), THROTTLE)],
            store=w.store,
            notifier=w.notifier,
            heartbeat=w.heartbeat,
            clock=w.clock,
        ).load()


def test_an_idle_tick_writes_no_state_file_and_a_transition_does():
    w = World()
    w.tick()  # the first tick records the idle target, once
    saved = w.store.saves
    for _ in range(5):
        w.tick()
    assert w.store.saves == saved
    w.source.sessions = [playback()]
    w.tick()
    assert w.store.saves > saved
    saved = w.store.saves
    w.source.sessions = []
    w.tick(600)
    assert w.store.saves > saved


def test_observation_mode_reports_what_it_would_do(caplog):
    caplog.set_level("INFO", logger="waitarr")
    w = World(simulate=True)
    w.source.sessions = [playback()]
    w.tick()
    w.source.sessions = []
    w.tick(600)
    messages = [r.getMessage() for r in caplog.records]
    assert any("main: [observe] would throttle" in m for m in messages)
    assert any("main: [observe] would release" in m for m in messages)


def test_the_observation_marker_follows_the_name_in_every_line(caplog):
    caplog.set_level("INFO", logger="waitarr")
    w = World(simulate=True)
    w.source.sessions = [playback()]
    w.tick()
    w.engine.restore_all()
    marked = [m for m in _messages(caplog) if "[observe]" in m]
    assert any("would restore" in m for m in marked)
    assert all(m.startswith("main: [observe] ") for m in marked)


def test_a_corrupt_state_file_refuses_to_start():
    store = MemoryStore({"schema_version": 99, "targets": {}})
    with pytest.raises(StateDocumentError):
        World(store=store)


def test_engaged_record_is_persisted_before_the_write():
    store = MemoryStore()
    target = FakeTarget("main")
    saved_before_write: list[object] = []

    original_apply = target.apply

    def spying_apply(state):
        targets = store.document["targets"]
        assert isinstance(targets, dict)
        saved_before_write.append(targets["main"]["ownership"])
        original_apply(state)

    target.apply = spying_apply  # type: ignore[method-assign]
    w = World(store=store, targets=[target])
    w.source.sessions = [playback()]
    w.tick()
    assert saved_before_write == [Ownership.ENGAGED.value]


def _messages(caplog):
    return [r.getMessage() for r in caplog.records]


def test_a_throttle_is_logged_in_the_grammar_of_the_check_command(caplog):
    caplog.set_level("INFO", logger="waitarr")
    w = World(simulate=True)
    w.source.sessions = [playback()]
    w.tick()
    (line,) = [m for m in _messages(caplog) if "would throttle" in m]
    assert "on: 1 KiB/s down / 1 KiB/s up)" in line


def test_each_session_change_is_logged_just_before_the_decision(caplog):
    caplog.set_level("INFO", logger="waitarr")
    w = World(simulate=True)
    w.source.sessions = [playback(paused=True)]
    w.tick()
    w.source.sessions = [playback()]
    w.tick()
    w.source.sessions = [playback(paused=True)]
    w.tick()
    w.source.sessions = []
    w.tick(600)
    lines = _messages(caplog)
    started = lines.index(
        'Session: alice started, paused, "A film" (device-1 on Jellyfin Web).'
    )
    resumed = lines.index(
        'Session: alice resumed "A film" (device-1 on Jellyfin Web).'
    )
    throttle = next(
        i for i, m in enumerate(lines) if "[observe] would throttle" in m
    )
    paused = lines.index(
        'Session: alice paused "A film" (device-1 on Jellyfin Web).'
    )
    stopped = lines.index(
        'Session: alice stopped "A film" (device-1 on Jellyfin Web).'
    )
    release = next(
        i for i, m in enumerate(lines) if "[observe] would release" in m
    )
    assert started == throttle - 1 < resumed
    assert resumed < paused < stopped < release
    assert lines[release - 1] == "No session is playing anything."
    assert lines[release].endswith("-- no counted playback for 10m15s.")


def test_an_unchanged_session_is_not_logged_again(caplog):
    caplog.set_level("INFO", logger="waitarr")
    w = World(simulate=True)
    w.source.sessions = [playback()]
    for _ in range(5):
        w.tick()
    assert sum(m.startswith("Session:") for m in _messages(caplog)) == 1


def test_the_next_episode_is_logged(caplog):
    caplog.set_level("INFO", logger="waitarr")
    w = World(simulate=True)
    w.source.sessions = [playback(title="Episode 1")]
    w.tick()
    w.source.sessions = [playback(title="Episode 2")]
    w.tick()
    assert (
        'Session: alice now plays "Episode 2" (device-1 on Jellyfin Web).'
        in _messages(caplog)
    )


def test_a_stream_being_prepared_is_logged_as_such_then_as_its_item(caplog):
    caplog.set_level("INFO", logger="waitarr")
    w = World(simulate=True)
    w.source.sessions = [playback(title=None, preparing=True, client=None)]
    w.tick()
    w.source.sessions = [playback(client=None)]
    w.tick()
    lines = _messages(caplog)
    assert "Session: alice started a stream being prepared (device-1)." in lines
    assert 'Session: alice now plays "A film" (device-1).' in lines


def test_diagnostics_are_kept_for_the_status():
    from waitarr.core.model import Diagnostic

    w = World()
    leak = Diagnostic(
        "main",
        DiagnosticSeverity.WARNING,
        "main: µTP traffic is not rate-limited",
    )
    w.target.diagnostics = [leak]
    assert w.engine.diagnose() == [leak]
    assert w.engine.status().diagnostics == (leak,)
    w.target.diagnostics = []
    w.engine.diagnose()
    assert w.engine.status().diagnostics == ()


def test_the_engine_asks_the_record_instead_of_combining_its_fields():
    tree = ast.parse(inspect.getsource(engine_module))
    combined = [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.BoolOp)
        and isinstance(node.op, ast.Or)
        and any(
            isinstance(n, ast.Attribute) and n.attr == "ownership"
            for v in node.values
            for n in ast.walk(v)
        )
        and any(
            isinstance(n, ast.Attribute) and n.attr == "pending"
            for v in node.values
            for n in ast.walk(v)
        )
    ]
    assert combined == []


def test_unreadable_library_folders_with_libraries_keep_a_held_target():
    policy = GlobalHysteresisPolicy(
        release_after=timedelta(minutes=3),
        playback_filter=PlaybackFilter.build(libraries=["library-3"]),
    )
    clock, store, target = FakeClock(), MemoryStore(), FakeTarget("main")

    def run(source):
        engine = make_engine(
            sources=[source],
            targets=[TargetBinding(target, THROTTLE)],
            policy=policy,
            store=store,
            clock=clock,
        )
        engine.load()
        return engine

    with FakeJellyfin("key") as fake:
        fake.libraries = {"library-3": ["/media/library-3"]}
        fake.sessions = [session(path="/media/library-3/a.flac")]

        def make():
            return JellyfinSource(
                "jellyfin", fake.url, "key", timeout=2, require_libraries=True
            )

        run(make()).tick()
        assert target.state == HELD
        # A restart: the folders cannot be read, the session still plays.
        restarted = make()
        original = restarted._get

        def folders_down(path):
            if path == "/Library/VirtualFolders":
                raise ServiceUnavailable("down")
            return original(path)

        restarted._get = folders_down
        engine = run(restarted)
        for _ in range(3):
            clock.advance(180)
            engine.tick()
        assert target.state == HELD
        assert not engine.status().healthy


class SlowTarget(FakeTarget):
    def __init__(self, name):
        super().__init__(name)
        self.reads = 0

    def read(self):
        import time

        self.reads += 1
        time.sleep(0.15)
        return super().read()


def _slow_world(**kwargs):
    source = FakeSource()
    source.sessions = [playback()]
    targets = [SlowTarget("main"), SlowTarget("second")]
    engine = make_engine(
        sources=[source],
        targets=[TargetBinding(t, THROTTLE) for t in targets],
        **kwargs,
    )
    engine.load()
    return engine, targets


def test_a_tick_out_of_time_leaves_the_last_targets_to_the_next_one():
    engine, (first, second) = _slow_world(tick_budget=0.05)
    engine.tick()
    assert (first.reads, second.reads) == (2, 0)
    assert second.state == UNTHROTTLED


def test_an_interrupted_tick_reaches_no_target():
    engine, targets = _slow_world()
    engine.interrupt()
    engine.tick()
    assert [t.reads for t in targets] == [0, 0]


def test_a_restore_out_of_time_keeps_the_last_targets_for_the_next_start():
    engine, (first, second) = _slow_world()
    engine.tick()
    assert (first.state, second.state) == (HELD, HELD)
    assert not engine.restore_all(budget=0.05)
    assert (first.state, second.state) == (UNTHROTTLED, HELD)
    assert engine.restore_all()
    assert second.state == UNTHROTTLED


def test_a_session_that_starts_paused_counts_until_the_start_window_ends():
    w = World()
    w.source.sessions = [playback(paused=True)]
    w.tick()
    assert w.target.state == HELD
    w.tick(120)
    assert w.target.writes == [HELD]
    w.tick(60)
    w.tick(180)
    assert w.target.state == UNTHROTTLED


def test_a_stream_being_prepared_stops_counting_when_it_never_plays():
    w = World()
    w.source.sessions = [playback(title=None, preparing=True)]
    w.tick()
    assert w.target.state == HELD
    w.tick(120)
    w.tick(60)
    w.tick(200)
    assert w.target.state == UNTHROTTLED
    w.source.sessions = [playback(title=None, preparing=True, session_id="s2")]
    w.tick()
    assert w.target.state == HELD


def test_a_session_that_played_then_paused_follows_count_paused():
    w = World()
    w.source.sessions = [playback()]
    w.tick()
    w.source.sessions = [playback(paused=True)]
    w.tick(30)  # paused inside its start window, yet it had played
    w.tick(60)
    w.tick(150)  # past the window, and more than release_after since
    assert w.target.state == UNTHROTTLED  # the last time it counted
    w.source.sessions = [playback(paused=True, session_id="s2")]
    w.tick()
    assert w.target.state == HELD
