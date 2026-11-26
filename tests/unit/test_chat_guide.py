from pixl9000.domain.chat.guide import parse_guide, select_guide

GUIDE = (
    "Intro ohne Stichworte\n\n"
    "BANNEN\n[Stichworte: ban, bann*]\nBann-Befehl\n\n"
    "FEHLER\n[Stichworte: geht nicht, fehler*]\nFehlerhilfe"
)


def test_parse_splits_on_blank_lines_and_removes_tag_lines():
    sections = parse_guide(GUIDE)

    assert [section.text for section in sections] == [
        "Intro ohne Stichworte",
        "BANNEN\nBann-Befehl",
        "FEHLER\nFehlerhilfe",
    ]
    assert sections[0].pattern is None
    assert sections[1].pattern is not None


def test_untagged_intro_is_always_included_when_a_section_matches():
    assert select_guide(GUIDE, "Wie bannt man jemanden?") == "Intro ohne Stichworte\n\nBANNEN\nBann-Befehl"


def test_whole_word_tag_does_not_match_longer_words():
    assert select_guide(GUIDE, "Ich mag Banane") == ""


def test_prefix_tag_matches_word_start():
    assert select_guide(GUIDE, "Ich bannte ihn") == "Intro ohne Stichworte\n\nBANNEN\nBann-Befehl"


def test_phrase_tag_matches_exact_phrase_case_insensitive():
    assert select_guide(GUIDE, "Der Befehl GEHT NICHT") == "Intro ohne Stichworte\n\nFEHLER\nFehlerhilfe"


def test_no_tagged_match_returns_empty_string():
    assert select_guide(GUIDE, "Wie spät ist es?") == ""


def test_empty_guide_returns_empty_string():
    assert select_guide("", "ban") == ""
