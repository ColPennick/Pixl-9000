from pixl9000.domain.chat.rules import (
    build_payload,
    build_prompt,
    extract_answer,
    guide_query,
    should_answer,
    system_prompt_for,
)

GUIDE = (
    "Intro\n\n"
    "WARNEN\n[Stichworte: warn*]\nWarn-Befehl\n\n"
    "BANNEN\n[Stichworte: ban, bann*]\nBann-Befehl"
)


def test_answers_on_command_prefix_or_mention():
    assert should_answer("!ai hi", "!ai", mentioned=False) is True
    assert should_answer("hi", "!ai", mentioned=True) is True
    assert should_answer("hi", "!ai", mentioned=False) is False


def test_command_prefix_is_case_insensitive_and_removed():
    assert build_prompt("!AI  Wie spät?", command="!ai", bot_id=None, mentioned=False) == "Wie spät?"


def test_mention_is_removed_from_prompt():
    prompt = build_prompt("<@42> hallo", command="!ai", bot_id=42, mentioned=True)

    assert prompt == "hallo"


def test_build_payload_contains_system_and_user_message():
    payload = build_payload(
        model="modell",
        system_prompt="System",
        prompt="Frage",
        temperature=0.7,
        top_p=0.9,
        max_tokens=700,
        repeat_penalty=1.1,
    )

    assert payload["messages"] == [
        {"role": "system", "content": "System"},
        {"role": "user", "content": "Frage"},
    ]
    assert payload["model"] == "modell"
    assert payload["max_tokens"] == 700


def test_extract_answer_strips_content():
    result = {"choices": [{"message": {"content": "  Hallo  "}}]}

    assert extract_answer(result) == "Hallo"


def test_extract_answer_returns_empty_string_without_choices():
    assert extract_answer({"choices": []}) == ""


def test_guide_sections_are_added_only_when_their_tags_match():
    assert system_prompt_for("Wie spät ist es?", "System", GUIDE) == "System"
    assert system_prompt_for("Wie warne ich jemanden?", "System", GUIDE) == (
        "System\n\nIntro\n\nWARNEN\nWarn-Befehl"
    )


def test_partial_word_does_not_trigger_section():
    assert system_prompt_for("Ich mag Banane", "System", GUIDE) == "System"


def test_no_guide_without_guide_text():
    assert system_prompt_for("Wie warne ich?", "System", "") == "System"


def test_guide_query_adds_last_user_message_for_follow_ups():
    history = [
        {"role": "user", "content": "Wie bannt man jemanden?"},
        {"role": "assistant", "content": "Mit /ban."},
    ]

    assert guide_query("Und wie hebe ich das auf?", history) == "Wie bannt man jemanden? Und wie hebe ich das auf?"
    assert guide_query("Hallo", []) == "Hallo"


def test_follow_up_without_keyword_still_gets_guide():
    query = guide_query("Und wie geht das?", [{"role": "user", "content": "Wie warne ich?"}])

    assert system_prompt_for(query, "System", GUIDE) == "System\n\nIntro\n\nWARNEN\nWarn-Befehl"
