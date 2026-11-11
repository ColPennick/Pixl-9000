"""Temporäre Bans und Timeout-Grenzen als reine Logik."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

TIMEOUT_LIMIT = timedelta(days=28)


def timeout_within_limit(duration: timedelta) -> bool:
    return duration <= TIMEOUT_LIMIT


def parse_expires_at(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None

    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)

    return parsed


def read_temporary_ban(entry: dict[str, Any]) -> tuple[int, datetime] | None:
    try:
        user_id = int(entry["user_id"])
    except (KeyError, TypeError, ValueError):
        return None

    expires_at = parse_expires_at(entry.get("expires_at"))

    if expires_at is None:
        return None

    return user_id, expires_at


def add_temporary_ban(
    data: dict[str, Any],
    *,
    user_id: int,
    user_name: str,
    expires_at: datetime,
    case_id: int,
) -> None:
    data["temporary_bans"].append(
        {
            "user_id": user_id,
            "user_name": user_name,
            "expires_at": expires_at.isoformat(),
            "case_id": case_id,
        }
    )


def remove_temporary_ban(data: dict[str, Any], entry: dict[str, Any]) -> None:
    if entry in data["temporary_bans"]:
        data["temporary_bans"].remove(entry)


def remove_temporary_bans_for_user(data: dict[str, Any], user_id: int) -> None:
    data["temporary_bans"] = [
        entry
        for entry in data["temporary_bans"]
        if str(entry.get("user_id")) != str(user_id)
    ]
