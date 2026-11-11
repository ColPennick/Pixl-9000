import pytest

from pixl9000.core.errors import ValidationError
from pixl9000.domain.usertools.choices import choose_option, parse_choice_options


class _LastChooser:
    def choice(self, seq):
        return seq[-1]


def test_parse_trims_and_drops_empty_options():
    assert parse_choice_options(" Pizza | |Pasta ||Sushi ") == ["Pizza", "Pasta", "Sushi"]


def test_choose_option_uses_given_chooser():
    assert choose_option(["a", "b", "c"], _LastChooser()) == "c"


def test_choose_option_rejects_empty_list():
    with pytest.raises(ValidationError):
        choose_option([])
