from datetime import timedelta

from pixl9000.domain.common.uptime import format_uptime


def test_zero_uptime_shows_seconds():
    assert format_uptime(timedelta(0)) == "0 Sekunde(n)"


def test_full_uptime_contains_all_units():
    delta = timedelta(days=1, hours=2, minutes=3, seconds=4)

    assert format_uptime(delta) == "1 Tag(e), 2 Stunde(n), 3 Minute(n), 4 Sekunde(n)"


def test_negative_uptime_is_clamped_to_zero():
    assert format_uptime(timedelta(seconds=-30)) == "0 Sekunde(n)"
