import pytest

from pixl9000.core.errors import ValidationError
from pixl9000.domain.custom_commands.rules import normalize_custom_name, render_template


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Sag", "sag"),
        ("!hallo", "hallo"),
        ("/Welt_1-x", "welt_1-x"),
        ("a" * 32, "a" * 32),
    ],
)
def test_normalizes_valid_names(raw, expected):
    assert normalize_custom_name(raw) == expected


@pytest.mark.parametrize("raw", ["", "!", "a b", "ä", "x" * 33])
def test_rejects_invalid_names(raw):
    with pytest.raises(ValidationError):
        normalize_custom_name(raw)


def test_args_contain_full_rest_text():
    variables = {"{mention}": "@Max", "{args}": "Pizza ist fertig"}

    assert render_template("{mention} sagt: {args}", variables) == (
        "@Max sagt: Pizza ist fertig"
    )


def test_unknown_placeholders_stay_untouched():
    assert render_template("{unbekannt} {user}", {"{user}": "Max"}) == (
        "{unbekannt} Max"
    )
