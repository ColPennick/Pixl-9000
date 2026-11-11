from pixl9000.domain.common.text import split_message


def test_splits_at_spaces_within_limit():
    assert split_message("hallo welt foo", 6) == ["hallo", "welt", "foo"]


def test_hard_splits_text_without_spaces():
    assert split_message("abcdefghij", 4) == ["abcd", "efgh", "ij"]


def test_empty_text_yields_no_parts():
    assert split_message("   ", 10) == []


def test_short_text_is_returned_unchanged():
    assert split_message("kurz", 1900) == ["kurz"]
