import pytest

from pixl9000.core.errors import ValidationError
from pixl9000.domain.common.colors import DEFAULT_COLOR, parse_hex_color


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, DEFAULT_COLOR),
        ("", DEFAULT_COLOR),
        ("   ", DEFAULT_COLOR),
        ("rot", 0xED4245),
        ("grün", 0x2ECC71),
        ("gruen", 0x2ECC71),
        ("weiß", 0xFFFFFF),
        ("#5865F2", 0x5865F2),
        ("0x00ff00", 0x00FF00),
        ("000000", 0x000000),
    ],
)
def test_accepts_names_and_hex_values(value, expected):
    assert parse_hex_color(value) == expected


@pytest.mark.parametrize("value", ["nope", "#12345", "#GGGGGG", "1234567"])
def test_rejects_invalid_colors(value):
    with pytest.raises(ValidationError):
        parse_hex_color(value)
