from dataclasses import replace
from datetime import timedelta

from tests.fakes import FakeClock, playback
from waitarr.core.policy import GlobalHysteresisPolicy, PlaybackFilter


def _policy(**filters):
    return GlobalHysteresisPolicy(
        release_after=timedelta(minutes=3),
        playback_filter=PlaybackFilter.build(**filters),
    )


def test_any_playback_throttles_every_target():
    clock = FakeClock()
    result = _policy().decide([playback()], ["a", "b"], clock(), {})
    assert all(d.throttle for d in result.demands.values())
    assert result.memory == {"a": clock(), "b": clock()}


def test_hold_lasts_release_after_then_lets_go():
    clock = FakeClock()
    policy = _policy()
    memory = policy.decide([playback()], ["a"], clock(), {}).memory
    clock.advance(179)
    held = policy.decide([], ["a"], clock(), memory)
    assert held.demands["a"].throttle
    clock.advance(1)
    released = policy.decide([], ["a"], clock(), held.memory)
    assert not released.demands["a"].throttle
    assert released.memory == {}


def test_a_memory_in_the_future_is_clamped_to_now_and_expires():
    clock = FakeClock()
    policy = _policy()
    future = clock() + timedelta(hours=2)
    held = policy.decide([], ["a"], clock(), {"a": future})
    assert held.demands["a"].throttle
    assert held.memory == {"a": clock()}
    clock.advance(180)
    released = policy.decide([], ["a"], clock(), held.memory)
    assert not released.demands["a"].throttle


def test_paused_sessions_do_not_count_by_default():
    clock = FakeClock()
    paused = [playback(paused=True)]
    assert (
        not _policy().decide(paused, ["a"], clock(), {}).demands["a"].throttle
    )
    counted = _policy(count_paused=True).decide(paused, ["a"], clock(), {})
    assert counted.demands["a"].throttle


def test_a_paused_session_never_seen_playing_counts_during_its_start_window():
    clock = FakeClock()
    new = playback(paused=True)
    new = replace(new, first_seen=clock() - timedelta(seconds=179))
    f = PlaybackFilter.build()
    assert f.matches(new, clock())
    clock.advance(1)
    assert not f.matches(new, clock())
    played = replace(new, first_seen=clock(), played=True)
    assert not f.matches(played, clock())
    assert not PlaybackFilter.build(start_window=timedelta(0)).matches(
        replace(new, first_seen=clock()), clock()
    )


def test_a_clock_set_back_does_not_reopen_a_disabled_start_window():
    clock = FakeClock()
    new = replace(
        playback(paused=True), first_seen=clock() + timedelta(seconds=30)
    )
    assert PlaybackFilter.build().matches(new, clock())
    assert not PlaybackFilter.build(start_window=timedelta(0)).matches(
        new, clock()
    )


def test_a_stream_being_prepared_counts_only_during_its_start_window():
    clock = FakeClock()
    prep = replace(
        playback(title=None, preparing=True),
        first_seen=clock() - timedelta(seconds=179),
    )
    f = PlaybackFilter.build()
    assert f.matches(prep, clock())
    clock.advance(1)
    assert not f.matches(prep, clock())


def test_filters_are_case_insensitive():
    f = PlaybackFilter.build(
        users=["Alice", "Bob"],
        ignore_devices=["device-2"],
        media_types=["movie", "Episode"],
    )
    assert f.matches(playback("alice"))
    assert not f.matches(playback("carol"))
    assert not f.matches(playback("bob", device="Device-2"))
    assert not f.matches(playback("bob", media_type="Audio"))


def test_ignore_lists_never_exclude_an_unknown_value():
    f = PlaybackFilter.build(ignore_users=["guest"], ignore_clients=["DLNA"])
    assert f.matches(playback(user="", client=None))
    assert not PlaybackFilter.build(users=["alice"]).matches(playback(user=""))


def test_libraries_filter_by_name_case_insensitively():
    music_ignored = PlaybackFilter.build(ignore_libraries=["Library-3"])
    assert not music_ignored.matches(playback(libraries=("library-3",)))
    assert music_ignored.matches(playback(libraries=("library-1",)))
    assert music_ignored.matches(playback(libraries=()))
    library_only = PlaybackFilter.build(libraries=["library-1"])
    assert library_only.matches(playback(libraries=("LIBRARY-1",)))
    assert not library_only.matches(playback(libraries=("library-3",)))
    assert not library_only.matches(playback(libraries=()))


def test_an_item_in_several_libraries_is_ignored_if_any_is_ignored():
    item = playback(libraries=("library-2", "Library-4"))
    ignoring = PlaybackFilter.build(ignore_libraries=["library-4"])
    assert not ignoring.matches(item)
    assert PlaybackFilter.build(libraries=["Library-4"]).matches(item)
    both = PlaybackFilter.build(
        libraries=["library-2"], ignore_libraries=["library-4"]
    )
    assert not both.matches(item)


def test_a_stream_being_prepared_counts_without_an_allow_list_on_the_item():
    prep = playback(media_type=None, title=None, preparing=True)
    assert PlaybackFilter.build().matches(prep)
    assert PlaybackFilter.build(ignore_libraries=["Music"]).matches(prep)
    assert PlaybackFilter.build(users=["alice"]).matches(prep)
    assert not PlaybackFilter.build(users=["bob"]).matches(prep)
    assert not PlaybackFilter.build(ignore_devices=["device-1"]).matches(prep)


def test_a_stream_being_prepared_waits_for_the_item_when_it_is_allow_listed():
    prep = playback(media_type=None, title=None, preparing=True)
    assert not PlaybackFilter.build(libraries=["library-1"]).matches(prep)
    assert not PlaybackFilter.build(media_types=["Movie"]).matches(prep)


def test_a_stream_being_prepared_is_described_as_such():
    prep = playback(
        "alice", device="tv", client=None, title=None, preparing=True
    )
    assert prep.describe() == "alice: stream being prepared (tv)"
