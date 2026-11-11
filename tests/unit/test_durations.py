from datetime import timedelta

import pytest

from pixl9000.core.errors import ValidationError
from pixl9000.domain.common.durations import format_duration, parse_duration


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("10m", timedelta(minutes=10)),
        ("5min", timedelta(minutes=5)),
        ("2h", timedelta(hours=2)),
        ("3d", timedelta(days=3)),
        ("1w", timedelta(weeks=1)),
        (" 2H ", timedelta(hours=2)),
    ],
)
def test_parse_duration_accepts_known_units(text, expected):
    assert parse_duration(text) == expected


@pytest.mark.parametrize("text", ["", "m", "10", "0m", "10x", "1m2h", "-5m"])
def test_parse_duration_rejects_invalid_input(text):
    with pytest.raises(ValidationError):
        parse_duration(text)


@pytest.mark.parametrize(
    ("delta", "expected"),
    [
        (timedelta(weeks=2), "2 Woche(n)"),
        (timedelta(days=3), "3 Tag(e)"),
        (timedelta(hours=5), "5 Stunde(n)"),
        (timedelta(minutes=90), "90 Minute(n)"),
        (timedelta(seconds=61), "61 Sekunde(n)"),
    ],
)
def test_format_duration(delta, expected):
    assert format_duration(delta) == expected
