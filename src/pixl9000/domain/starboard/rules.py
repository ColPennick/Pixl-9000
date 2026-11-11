"""Regeln für das Starboard auf einem in-memory Datenbestand."""

from __future__ import annotations

from typing import Any

from pixl9000.core.errors import NotFoundError, ValidationError

MIN_THRESHOLD = 1
MAX_THRESHOLD = 50
MAX_EMOJI_LENGTH = 32


def configure(
    data: dict[str, Any],
    *,
    channel_id: int,
    emoji: str,
    threshold: int,
) -> None:
    if not MIN_THRESHOLD <= threshold <= MAX_THRESHOLD:
        raise ValidationError(f"Die Schwelle muss zwischen {MIN_THRESHOLD} und {MAX_THRESHOLD} liegen.")

    cleaned = emoji.strip()

    if not cleaned or len(cleaned) > MAX_EMOJI_LENGTH:
        raise ValidationError("Das Emoji ist ungültig.")

    data["channel_id"] = channel_id
    data["emoji"] = cleaned
    data["threshold"] = threshold


def toggle_excluded(data: dict[str, Any], channel_id: int) -> bool:
    """Schaltet einen Kanal aus oder ein. Gibt True zurück, wenn er jetzt ausgeschlossen ist."""
    excluded = [int(value) for value in data.get("excluded_channel_ids", [])]

    if channel_id in excluded:
        excluded.remove(channel_id)
        data["excluded_channel_ids"] = excluded
        return False

    excluded.append(channel_id)
    data["excluded_channel_ids"] = excluded
    return True


def is_excluded(data: dict[str, Any], channel_id: int) -> bool:
    return channel_id in [int(value) for value in data.get("excluded_channel_ids", [])]


def count_stars(
    user_ids: list[int],
    *,
    author_id: int,
    bot_ids: set[int],
    ignore_self: bool,
    ignore_bots: bool,
) -> int:
    count = 0

    for user_id in user_ids:
        if ignore_self and user_id == author_id:
            continue

        if ignore_bots and user_id in bot_ids:
            continue

        count += 1

    return count


def entry_for(data: dict[str, Any], message_id: int) -> dict[str, Any] | None:
    return data.get("entries", {}).get(str(message_id))


def record_post(
    data: dict[str, Any],
    *,
    message_id: int,
    origin_channel_id: int,
    starboard_message_id: int,
    stars: int,
) -> dict[str, Any]:
    entry = {
        "origin_channel_id": origin_channel_id,
        "starboard_message_id": starboard_message_id,
        "stars": stars,
    }
    data.setdefault("entries", {})[str(message_id)] = entry

    return entry


def update_stars(data: dict[str, Any], message_id: int, stars: int) -> dict[str, Any]:
    entry = entry_for(data, message_id)

    if entry is None:
        raise NotFoundError("Für diese Nachricht gibt es keinen Starboard-Eintrag.")

    entry["stars"] = stars
    return entry
