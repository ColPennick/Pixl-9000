"""Regeln für Statistik-Zähler auf einem in-memory Datenbestand."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from pixl9000.core.errors import NotFoundError, ValidationError

MAX_COUNTERS = 10

KINDS: dict[str, str] = {
    "members": "Mitglieder",
    "humans": "Menschen",
    "bots": "Bots",
    "online": "Online",
}


def count_members(bot_flags: Iterable[bool], total: int | None = None, online: int = 0) -> dict[str, int]:
    """Zählt Mitglieder, Menschen und Bots aus den Bot-Flags der Mitglieder."""
    flags = list(bot_flags)
    bots = sum(1 for flag in flags if flag)
    humans = len(flags) - bots
    members = total if total is not None else len(flags)

    return {"members": members, "humans": humans, "bots": bots, "online": online}


def counter_label(kind: str, count: int) -> str:
    return f"{KINDS[kind]}: {count}"


def validate_kind(kind: str) -> None:
    if kind not in KINDS:
        raise ValidationError("Unbekannte Statistik-Art.")


def add_counter(
    data: dict[str, Any],
    *,
    kind: str,
    channel_id: int,
    guild_id: int,
) -> dict[str, Any]:
    validate_kind(kind)

    channels = data.setdefault("channels", [])

    if len(channels) >= MAX_COUNTERS:
        raise ValidationError(f"Es können höchstens {MAX_COUNTERS} Statistik-Kanäle bestehen.")

    counter_id = int(data.get("next_id", 1))
    data["next_id"] = counter_id + 1

    record = {
        "id": counter_id,
        "kind": kind,
        "channel_id": channel_id,
        "guild_id": guild_id,
    }
    channels.append(record)

    return record


def remove_counter(data: dict[str, Any], counter_id: int) -> dict[str, Any]:
    channels = data.get("channels", [])

    for index, record in enumerate(channels):
        if int(record.get("id", 0)) == counter_id:
            return channels.pop(index)

    raise NotFoundError("Dieser Statistik-Kanal wurde nicht gefunden.")
