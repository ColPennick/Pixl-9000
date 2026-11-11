from pixl9000.domain.chat.rules import (
    build_payload,
    build_prompt,
    extract_answer,
    should_answer,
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
