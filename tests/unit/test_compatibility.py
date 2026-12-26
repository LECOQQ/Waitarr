import pytest

from waitarr.compatibility import MATRIX, Support, Verdict, assess
from waitarr.core.model import ServiceVersion


def verdict(kind, version, api=None):
    return assess(kind, ServiceVersion("x", version, api)).verdict


def test_a_tested_version_is_tested():
    assert verdict("qbittorrent", "5.1.4") is Verdict.TESTED
    assert verdict("qbittorrent", "5.1.0") is Verdict.TESTED
    assert verdict("jellyfin", "12.2.0") is Verdict.TESTED
    assert verdict("jellyfin", "12.4.0") is Verdict.TESTED


@pytest.fixture
def gap(monkeypatch):
    """A service tested on the 5.1 and 5.3 series, never on 5.2."""
    monkeypatch.setitem(
        MATRIX, "gap", Support("Gap", "5.1.0", ("5.1.4", "5.3.0", "5.3.1"))
    )


def test_a_patch_of_a_tested_series_is_not_one_to_warn_about(gap):
    assert verdict("gap", "5.3.2") is Verdict.SAME_SERIES
    assert verdict("gap", "5.1.0") is Verdict.SAME_SERIES
    message = assess("gap", ServiceVersion("x", "5.3.2")).message
    assert message == "Gap 5.3.2: same series as 5.3.1, tested"


def test_a_prerelease_of_a_tested_series_is_assumed(gap):
    assert verdict("gap", "5.3.2rc1") is Verdict.ASSUMED


def test_a_series_never_tested_is_assumed(gap):
    assert verdict("gap", "5.2.0") is Verdict.ASSUMED
    assert verdict("gap", "5.4.0") is Verdict.ASSUMED
    assert verdict("gap", "6.3.1") is Verdict.ASSUMED


def test_only_a_version_above_the_last_tested_one_is_called_newer(gap):
    def message(version):
        return assess("gap", ServiceVersion("x", version)).message

    assert "newer than every tested version" in message("5.4.0")
    between = message("5.2.0")
    assert "newer than every tested version" not in between
    assert "not one of the tested versions" in between


def test_a_version_below_the_minimum_is_unsupported():
    assert verdict("qbittorrent", "4.6.7") is Verdict.UNSUPPORTED
    assert verdict("jellyfin", "10.9.0") is Verdict.UNSUPPORTED


def test_a_leading_v_is_ignored():
    assert verdict("qbittorrent", "v5.1.4") is Verdict.TESTED
    assert verdict("qbittorrent", "v4.6.0") is Verdict.UNSUPPORTED


@pytest.mark.parametrize("version", [None, "", "banana"])
def test_a_missing_or_unreadable_version_is_unknown(version):
    assert verdict("jellyfin", version) is Verdict.UNKNOWN


def test_no_reported_version_at_all_is_unknown():
    assert assess("jellyfin", None).verdict is Verdict.UNKNOWN


def test_the_api_version_is_shown_when_known():
    assert (
        "2.11.4"
        in assess(
            "qbittorrent", ServiceVersion("qBittorrent", "5.1.4", "2.11.4")
        ).message
    )


def test_every_tested_version_is_at_or_above_the_minimum():
    for kind in MATRIX:
        assert verdict(kind, MATRIX[kind].minimum) is not Verdict.UNSUPPORTED
        for tested in MATRIX[kind].tested:
            assert verdict(kind, tested) is Verdict.TESTED
