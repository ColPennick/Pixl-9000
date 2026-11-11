"""Regeln für KI-Antworten: Auslöser, Prompt-Bereinigung und Anfrage-Nutzlast."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


def should_answer(content: str, command: str, *, mentioned: bool) -> bool:
    return mentioned or content.lower().startswith(command.lower())


def remove_mention(content: str, bot_id: int | None) -> str:
    if bot_id is None:
        return content.strip()

    return content.replace(f"<@{bot_id}>", "").replace(f"<@!{bot_id}>", "").strip()


def build_prompt(content: str, *, command: str, bot_id: int | None, mentioned: bool) -> str:
    prompt = content

    if content.lower().startswith(command.lower()):
        prompt = content[len(command) :].strip()

    if mentioned:
        prompt = remove_mention(prompt, bot_id)

    return prompt


def build_payload(
    *,
    model: str,
    system_prompt: str,
    prompt: str,
    temperature: float,
    top_p: float,
    max_tokens: int,
    repeat_penalty: float,
    history: Sequence[Mapping[str, str]] = (),
) -> dict[str, Any]:
    return {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            *[{"role": item["role"], "content": item["content"]} for item in history],
            {"role": "user", "content": prompt},
        ],
        "temperature": temperature,
        "top_p": top_p,
        "max_tokens": max_tokens,
        "repeat_penalty": repeat_penalty,
    }


def extract_answer(result: Mapping[str, Any]) -> str:
    choices = result.get("choices", [])

    if not choices:
        return ""

    content = choices[0].get("message", {}).get("content") or ""

    return str(content).strip()
