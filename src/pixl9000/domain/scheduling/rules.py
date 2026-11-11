"""Regeln für geplante Nachrichten auf einem in-memory Datenbestand.

Intern wird ausschließlich UTC gespeichert. Eingaben erfolgen in der
konfigurierten Zeitzone und werden hier umgerechnet.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from pixl9000.core.errors import NotFoundError, ValidationError

MAX_MESSAGES = 50
MIN_INTERVAL = timedelta(minutes=5)
MAX_INTERVAL = timedelta(days=365)
MAX_TEXT_LENGTH = 4000
MAX_ERROR_LENGTH = 300
LOCAL_TIME_FORMATS = ("%d.%m.%Y %H:%M", "%Y-%m-%d %H:%M")
TIME_HINT = "Der Zeitpunkt muss als TT.MM.JJJJ HH:MM in lokaler Zeit angegeben werden."


def parse_local_time(text: str, zone_name: str, now: datetime) -> datetime:
    """Wandelt eine lokale Zeitangabe in UTC um und lehnt Vergangenheit ab."""
    zone = ZoneInfo(zone_name)

    for pattern in LOCAL_TIME_FORMATS:
        try:
            naive = datetime.strptime(text.strip(), pattern)
        except ValueError:
            continue

        run_at = naive.replace(tzinfo=zone).astimezone(timezone.utc)

        if run_at <= now:
            raise ValidationError("Der Zeitpunkt liegt in der Vergangenheit.")

        return run_at

    raise ValidationError(TIME_HINT)


def parse_run_at(record: dict[str, Any]) -> datetime | None:
    value = record.get("next_run")

    if not isinstance(value, str):
        return None

    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None

    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)


def validate_text(text: str) -> None:
    if not text.strip():
        raise ValidationError("Der Nachrichtentext darf nicht leer sein.")

    if len(text) > MAX_TEXT_LENGTH:
        raise ValidationError(f"Der Text darf höchstens {MAX_TEXT_LENGTH} Zeichen lang sein.")


def validate_interval(interval: timedelta | None) -> None:
    if interval is not None and not MIN_INTERVAL <= interval <= MAX_INTERVAL:
        raise ValidationError("Das Intervall muss zwischen 5 Minuten und 365 Tagen liegen.")


def create_message(
    data: dict[str, Any],
    *,
    channel_id: int,
    guild_id: int,
    text: str,
    title: str | None,
    as_embed: bool,
    run_at: datetime,
    interval: timedelta | None,
    user_id: int,
    now: datetime,
) -> dict[str, Any]:
    if len(data["messages"]) >= MAX_MESSAGES:
        raise ValidationError(f"Es können höchstens {MAX_MESSAGES} geplante Nachrichten bestehen.")

    validate_text(text)
    validate_interval(interval)

    message_id = int(data.get("next_id", 1))
    data["next_id"] = message_id + 1

    record: dict[str, Any] = {
        "id": message_id,
        "channel_id": channel_id,
        "guild_id": guild_id,
        "text": text,
        "title": title or None,
        "embed": as_embed,
        "interval_seconds": int(interval.total_seconds()) if interval else None,
        "next_run": run_at.isoformat(),
        "last_run": None,
        "enabled": True,
        "last_error": None,
        "created_by": user_id,
        "created_at": now.isoformat(),
    }

    data["messages"].append(record)

    return record


def find_message(data: dict[str, Any], message_id: int) -> dict[str, Any]:
    for record in data["messages"]:
        if int(record.get("id", 0) or 0) == message_id:
            return record

    raise NotFoundError("Diese geplante Nachricht wurde nicht gefunden.")


def due_messages(data: dict[str, Any], now: datetime) -> list[dict[str, Any]]:
    due: list[dict[str, Any]] = []

    for record in data["messages"]:
        run_at = parse_run_at(record)

        if record.get("enabled") and run_at is not None and run_at <= now:
            due.append(record)

    return due


def mark_started(record: dict[str, Any], now: datetime) -> None:
    """Plant den nächsten Lauf vor dem Versand.

    Wird vor dem Senden persistiert, damit ein Neustart nach dem Versand
    nicht erneut sendet. Verpasste Läufe nach einem Ausfall werden übersprungen.
    """
    record["last_run"] = now.isoformat()
    interval = record.get("interval_seconds")

    if not interval:
        record["enabled"] = False
        record["next_run"] = None
        return

    step = timedelta(seconds=int(interval))
    next_run = (parse_run_at(record) or now) + step

    while next_run <= now:
        next_run += step

    record["next_run"] = next_run.isoformat()


def mark_finished(data: dict[str, Any], message_id: int, error: str | None) -> None:
    try:
        record = find_message(data, message_id)
    except NotFoundError:
        return

    record["last_error"] = error[:MAX_ERROR_LENGTH] if error else None


def edit_message(
    record: dict[str, Any],
    *,
    text: str | None = None,
    title: str | None = None,
    as_embed: bool | None = None,
    run_at: datetime | None = None,
    interval: timedelta | None = None,
    clear_interval: bool = False,
) -> None:
    if text is not None:
        validate_text(text)
        record["text"] = text

    if title is not None:
        record["title"] = title or None

    if as_embed is not None:
        record["embed"] = as_embed

    if run_at is not None:
        record["next_run"] = run_at.isoformat()
        record["enabled"] = True
        record["last_error"] = None

    if clear_interval:
        record["interval_seconds"] = None
    elif interval is not None:
        validate_interval(interval)
        record["interval_seconds"] = int(interval.total_seconds())


def set_enabled(record: dict[str, Any], enabled: bool) -> None:
    if enabled and parse_run_at(record) is None:
        raise ValidationError(
            "Ohne neuen Zeitpunkt kann diese Nachricht nicht aktiviert werden. "
            "Bearbeite sie zuerst mit einem Zeitpunkt."
        )

    record["enabled"] = enabled


def delete_message(data: dict[str, Any], message_id: int) -> dict[str, Any]:
    record = find_message(data, message_id)
    data["messages"].remove(record)
    return record
