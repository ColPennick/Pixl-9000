from pixl9000.domain.custom_commands.triggers import (
    CommandTrigger,
    find_trigger,
    parse_trigger,
)


def test_parse_trigger_lowercases_name_and_keeps_arguments():
    assert parse_trigger("!Hallo  Welt") == CommandTrigger(name="hallo", arguments="Welt")


def test_parse_trigger_without_arguments():
    assert parse_trigger("!gibt") == CommandTrigger(name="gibt", arguments="")


def test_text_without_prefix_is_not_a_trigger():
    assert parse_trigger("hallo") is None


def test_find_trigger_only_matches_known_commands():
    assert find_trigger("!gibt", {"gibt": {}}) is not None
    assert find_trigger("!gibt", {}) is None
