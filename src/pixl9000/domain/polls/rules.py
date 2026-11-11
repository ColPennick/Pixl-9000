"""Regeln für Umfragen mit Buttons auf einem in-memory Datenbestand."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from pixl9000.core.errors import NotFoundError, ValidationError

MIN_OPTIONS = 2
MAX_OPTIONS = 4
MAX_QUESTION_LENGTH = 200
MAX_OPTION_LENGTH = 80
MAX_DURATION = timedelta(days=14)


def validate_poll_input(question: str, options: list[str], duration: timedelta | None) -> None:
    if not question.strip():
        raise ValidationError("Die Frage darf nicht leer sein.")

    if len(question) > MAX_QUESTION_LENGTH:
        raise ValidationError(f"Die Frage darf höchstens {MAX_QUESTION_LENGTH} Zeichen lang sein.")

    if not MIN_OPTIONS <= len(options) <= MAX_OPTIONS:
        raise ValidationError(f"Eine Umfrage braucht {MIN_OPTIONS} bis {MAX_OPTIONS} Optionen.")

    if any(len(option) > MAX_OPTION_LENGTH for option in options):
        raise ValidationError(f"Optionen dürfen höchstens {MAX_OPTION_LENGTH} Zeichen lang sein.")

    if len({option.lower() for option in options}) != len(options):
        raise ValidationError("Die Optionen müssen sich unterscheiden.")

    if duration is not None and not timedelta(0) < duration <= MAX_DURATION:
        raise ValidationError("Die Laufzeit muss zwischen 1 Minute und 14 Tagen liegen.")


def create_poll(
    data: dict[str, Any],
    *,
    channel_id: int,
    owner_id: int,
    question: str,
    options: list[str],
    multi: bool,
    duration: timedelta | None,
    now: datetime,
) -> dict[str, Any]:
    validate_poll_input(question, options, duration)

    poll_id = int(data.get("next_id", 1))
    data["next_id"] = poll_id + 1

    poll: dict[str, Any] = {
        "id": poll_id,
        "channel_id": channel_id,
        "message_id": None,
        "owner_id": owner_id,
        "question": question.strip(),
        "options": [option.strip() for option in options],
        "multi": multi,
        "votes": {},
        "ends_at": (now + duration).isoformat() if duration else None,
        "closed": False,
        "created_at": now.isoformat(),
    }

    data["polls"].append(poll)

    return poll


def find_poll(data: dict[str, Any], poll_id: int) -> dict[str, Any]:
    for poll in data["polls"]:
        if int(poll.get("id", 0) or 0) == poll_id:
            return poll

    raise NotFoundError("Diese Umfrage wurde nicht gefunden.")


def require_open(poll: dict[str, Any]) -> None:
    if poll.get("closed"):
        raise ValidationError("Diese Umfrage ist bereits geschlossen.")


def vote(poll: dict[str, Any], user_id: int, index: int) -> None:
    """Stimmt für eine Option. Bei Einzelauswahl wird die vorherige Stimme ersetzt."""
    require_open(poll)

    options = poll.get("options", [])

    if not 0 <= index < len(options):
        raise ValidationError("Diese Option existiert nicht.")

    key = str(user_id)
    current = [int(value) for value in poll["votes"].get(key, [])]

    if poll.get("multi"):
        if index in current:
            current.remove(index)
        else:
            current.append(index)
    else:
        current = [index]

    if current:
        poll["votes"][key] = sorted(current)
    else:
        poll["votes"].pop(key, None)


def counts(poll: dict[str, Any]) -> list[int]:
    totals = [0] * len(poll.get("options", []))

    for choices in poll.get("votes", {}).values():
        for index in choices:
            if 0 <= int(index) < len(totals):
                totals[int(index)] += 1

    return totals


def voter_count(poll: dict[str, Any]) -> int:
    return len(poll.get("votes", {}))


def can_close(poll: dict[str, Any], user_id: int, *, is_staff: bool) -> bool:
    return is_staff or int(poll.get("owner_id", 0) or 0) == user_id


def close_poll(poll: dict[str, Any], now: datetime) -> None:
    require_open(poll)
    poll["closed"] = True
    poll["closed_at"] = now.isoformat()


def due_polls(data: dict[str, Any], now: datetime) -> list[dict[str, Any]]:
    due: list[dict[str, Any]] = []

    for poll in data["polls"]:
        ends_at = _parse(poll.get("ends_at"))

        if not poll.get("closed") and ends_at is not None and ends_at <= now:
            due.append(poll)

    return due


def open_polls(data: dict[str, Any]) -> list[dict[str, Any]]:
    return [poll for poll in data["polls"] if not poll.get("closed") and poll.get("message_id")]


def _parse(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None

    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None

    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)
