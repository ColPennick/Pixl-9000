from pixl9000.domain.common.text import truncate


def test_truncate_empty_value_returns_dash():
    assert truncate(None) == "–"
    assert truncate("   ") == "–"


def test_truncate_keeps_short_text():
    assert truncate(" Hallo ") == "Hallo"


def test_truncate_limits_length_with_ellipsis():
    result = truncate("a" * 50, 10)

    assert len(result) == 10
    assert result.endswith("…")
