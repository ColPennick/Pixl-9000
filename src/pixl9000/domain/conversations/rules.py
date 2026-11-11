"""Regeln für Gesprächssitzungen mit Verlaufsbegrenzung."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from pixl9000.core.errors import NotFoundError, ValidationError

DEFAULT_MAX_MESSAGES = 12
DEFAULT_TOKEN_BUDGET = 3000
DEFAULT_IDLE_MINUTES = 30


def _limits(data: dict[str, Any]) -> tuple[int, int, timedelta]:
    max_messages = int(data.get("max_messages", DEFAULT_MAX_MESSAGES))
    token_budget = int(data.get("token_budget", DEFAULT_TOKEN_BUDGET))
    idle = timedelta(minutes=int(data.get("idle_minutes", DEFAULT_IDLE_MINUTES)))
    return max_messages, token_budget, idle


def _key(channel_id: int, user_id: int) -> str:
    return f"{channel_id}:{user_id}"


def _parse(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)


def estimate_tokens(text: str) -> int:
    """Grobe Schätzung: etwa vier Zeichen pro Token."""
    return max(1, len(text) // 4)


def trim_history(
    messages: list[dict[str, str]],
    *,
    max_messages: int,
    token_budget: int,
) -> list[dict[str, str]]:
    trimmed = list(messages)[-max_messages:] if max_messages > 0 else []

    while trimmed and sum(estimate_tokens(item["content"]) for item in trimmed) > token_budget:
        trimmed.pop(0)

    # Der Verlauf soll immer mit einer Nutzernachricht beginnen.
    while trimmed and trimmed[0]["role"] != "user":
        trimmed.pop(0)

    return trimmed


def active_session(
    data: dict[str, Any],
    channel_id: int,
    user_id: int,
    now: datetime,
) -> dict[str, Any] | None:
    """Gibt die laufende Sitzung zurück. Abgelaufene Sitzungen gelten als beendet."""
    record = data.get("sessions", {}).get(_key(channel_id, user_id))

    if record is None:
        return None

    _, _, idle = _limits(data)

    if _parse(record["last_at"]) + idle <= now:
        return None

    return record


def start_session(
    data: dict[str, Any],
    *,
    channel_id: int,
    user_id: int,
    now: datetime,
) -> dict[str, Any]:
    if active_session(data, channel_id, user_id, now) is not None:
        raise ValidationError("In diesem Kanal läuft bereits ein Gespräch mit dir.")

    sessions = data.setdefault("sessions", {})
    record = {
        "channel_id": channel_id,
        "user_id": user_id,
        "started_at": now.isoformat(),
        "last_at": now.isoformat(),
        "messages": [],
    }
    sessions[_key(channel_id, user_id)] = record

    return record


def end_session(data: dict[str, Any], channel_id: int, user_id: int) -> bool:
    return data.get("sessions", {}).pop(_key(channel_id, user_id), None) is not None


def record_turn(
    data: dict[str, Any],
    *,
    channel_id: int,
    user_id: int,
    user_text: str,
    answer: str,
    now: datetime,
) -> dict[str, Any]:
    record = data.get("sessions", {}).get(_key(channel_id, user_id))

    if record is None:
        raise NotFoundError("Das Gespräch ist nicht mehr aktiv.")

    max_messages, token_budget, _ = _limits(data)
    messages = [*record["messages"], {"role": "user", "content": user_text}, {"role": "assistant", "content": answer}]

    record["messages"] = trim_history(messages, max_messages=max_messages, token_budget=token_budget)
    record["last_at"] = now.isoformat()

    return record


def history(record: dict[str, Any]) -> list[dict[str, str]]:
    return [{"role": item["role"], "content": item["content"]} for item in record.get("messages", [])]


def sweep_expired(data: dict[str, Any], now: datetime) -> int:
    sessions = data.get("sessions", {})
    _, _, idle = _limits(data)
    expired = [key for key, record in sessions.items() if _parse(record["last_at"]) + idle <= now]

    for key in expired:
        sessions.pop(key, None)

    return len(expired)
