"""Regeln für persönliche Erinnerungen auf einem in-memory Datenbestand."""

from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from typing import Any

from pixl9000.core.errors import NotFoundError, PermissionDeniedError, ValidationError

MAX_REMINDER_DURATION = timedelta(days=365)
MIN_REPEAT_INTERVAL = timedelta(minutes=5)
LIST_LIMIT = 10
MAX_DELIVERY_ATTEMPTS = 3
RETRY_DELAY = timedelta(minutes=5)

STATUS_ACTIVE = "active"
STATUS_PAUSED = "paused"
STATUS_FAILED = "failed"
STATUS_LABELS = {
    STATUS_ACTIVE: "aktiv",
    STATUS_PAUSED: "pausiert",
    STATUS_FAILED: "fehlgeschlagen",
}


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None

    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)

    return parsed


def parse_remind_at(reminder: dict[str, Any]) -> datetime | None:
    return _parse_time(reminder.get("remind_at"))


def reminder_status(reminder: dict[str, Any]) -> str:
    status = reminder.get("status", STATUS_ACTIVE)

    return status if status in STATUS_LABELS else STATUS_ACTIVE


def create_reminder(
    data: dict[str, Any],
    *,
    user_id: int,
    user_name: str,
    channel_id: int | None,
    guild_id: int | None,
    text: str,
    duration: timedelta,
    now: datetime,
    repeat: timedelta | None = None,
) -> dict[str, Any]:
    if duration > MAX_REMINDER_DURATION:
        raise ValidationError("Eine Erinnerung darf höchstens ein Jahr entfernt sein.")

    if repeat is not None and not MIN_REPEAT_INTERVAL <= repeat <= MAX_REMINDER_DURATION:
        raise ValidationError("Wiederholungen brauchen mindestens 5 Minuten und dürfen höchstens ein Jahr betragen.")

    reminder_id = int(data.get("next_reminder_id", 1))

    reminder: dict[str, Any] = {
        "id": reminder_id,
        "user_id": user_id,
        "user_name": user_name,
        "channel_id": channel_id,
        "guild_id": guild_id,
        "text": text,
        "created_at": now.isoformat(),
        "remind_at": (now + duration).isoformat(),
        "repeat_seconds": int(repeat.total_seconds()) if repeat is not None else 0,
        "status": STATUS_ACTIVE,
        "attempts": 0,
        "claimed_until": None,
    }

    data["next_reminder_id"] = reminder_id + 1
    data["reminders"].append(reminder)

    return reminder


def _is_invalid(reminder: dict[str, Any]) -> bool:
    return reminder_status(reminder) == STATUS_ACTIVE and parse_remind_at(reminder) is None


def _is_due(reminder: dict[str, Any], now: datetime) -> bool:
    if reminder_status(reminder) != STATUS_ACTIVE:
        return False

    lease_end = _parse_time(reminder.get("claimed_until"))

    if lease_end is not None and lease_end > now:
        return False

    remind_at = parse_remind_at(reminder)

    return remind_at is not None and remind_at <= now


def has_due_reminders(data: dict[str, Any], now: datetime) -> bool:
    """Prüft ohne Änderung, ob Erinnerungen zugestellt werden müssen oder ungültig sind."""
    return any(_is_invalid(reminder) or _is_due(reminder, now) for reminder in data["reminders"])


def claim_due_reminders(data: dict[str, Any], now: datetime, lease: timedelta) -> list[dict[str, Any]]:
    """Entfernt ungültige Erinnerungen, markiert fällige als beansprucht und gibt Kopien davon zurück.

    Die Erinnerungen bleiben bis zur Bestätigung gespeichert, damit nichts verloren geht.
    """
    data["reminders"][:] = [reminder for reminder in data["reminders"] if not _is_invalid(reminder)]
    due: list[dict[str, Any]] = []

    for reminder in data["reminders"]:
        if _is_due(reminder, now):
            reminder["claimed_until"] = (now + lease).isoformat()
            due.append(copy.deepcopy(reminder))

    return due


def user_reminders(data: dict[str, Any], user_id: int) -> list[dict[str, Any]]:
    items = [
        reminder
        for reminder in data["reminders"]
        if int(reminder.get("user_id", 0) or 0) == user_id and parse_remind_at(reminder) is not None
    ]

    return sorted(items, key=lambda reminder: str(reminder.get("remind_at", "")))


def delete_reminder(
    data: dict[str, Any],
    reminder_id: int,
    *,
    user_id: int,
    is_admin: bool,
) -> dict[str, Any]:
    for index, reminder in enumerate(data["reminders"]):
        if int(reminder.get("id", 0) or 0) == reminder_id:
            break
    else:
        raise NotFoundError("Diese Erinnerung wurde nicht gefunden.")

    owner_id = int(reminder.get("user_id", 0) or 0)

    if owner_id != user_id and not is_admin:
        raise PermissionDeniedError("Du kannst nur deine eigenen Erinnerungen löschen.")

    return data["reminders"].pop(index)


def _find_index(data: dict[str, Any], reminder_id: int) -> int | None:
    for index, reminder in enumerate(data["reminders"]):
        if int(reminder.get("id", 0) or 0) == reminder_id:
            return index

    return None


def _require_index(data: dict[str, Any], reminder_id: int, *, user_id: int, is_admin: bool) -> dict[str, Any]:
    index = _find_index(data, reminder_id)

    if index is None:
        raise NotFoundError("Diese Erinnerung wurde nicht gefunden.")

    reminder = data["reminders"][index]
    owner_id = int(reminder.get("user_id", 0) or 0)

    if owner_id != user_id and not is_admin:
        raise PermissionDeniedError("Du kannst nur deine eigenen Erinnerungen ändern.")

    return reminder


def _reset_delivery(reminder: dict[str, Any]) -> None:
    reminder.update(attempts=0, claimed_until=None)

    if reminder_status(reminder) == STATUS_FAILED:
        reminder["status"] = STATUS_ACTIVE


def update_reminder(
    data: dict[str, Any],
    reminder_id: int,
    *,
    user_id: int,
    is_admin: bool,
    text: str | None,
    duration: timedelta | None,
    now: datetime,
) -> dict[str, Any]:
    reminder = _require_index(data, reminder_id, user_id=user_id, is_admin=is_admin)

    if text is None and duration is None:
        raise ValidationError("Gib einen neuen Text oder eine neue Dauer an.")

    if text is not None:
        cleaned = text.strip()

        if not cleaned:
            raise ValidationError("Der Text darf nicht leer sein.")

        reminder["text"] = cleaned

    if duration is not None:
        if duration > MAX_REMINDER_DURATION:
            raise ValidationError("Eine Erinnerung darf höchstens ein Jahr entfernt sein.")

        reminder["remind_at"] = (now + duration).isoformat()
        _reset_delivery(reminder)

    return reminder


def set_status(
    data: dict[str, Any],
    reminder_id: int,
    *,
    user_id: int,
    is_admin: bool,
    status: str,
) -> dict[str, Any]:
    reminder = _require_index(data, reminder_id, user_id=user_id, is_admin=is_admin)

    if status not in STATUS_LABELS:
        raise ValidationError("Unbekannter Status.")

    reminder["status"] = status

    if status == STATUS_ACTIVE:
        _reset_delivery(reminder)

    return reminder


def complete_reminder(data: dict[str, Any], reminder_id: int, now: datetime) -> None:
    """Nach erfolgreicher Zustellung: einmalige Erinnerungen entfernen, wiederkehrende neu planen."""
    index = _find_index(data, reminder_id)

    if index is None:
        return

    reminder = data["reminders"][index]
    repeat = int(reminder.get("repeat_seconds", 0) or 0)

    if repeat <= 0:
        data["reminders"].pop(index)
        return

    step = timedelta(seconds=repeat)
    remind_at = parse_remind_at(reminder) or now

    if remind_at <= now:
        remind_at += step * ((now - remind_at) // step + 1)

    reminder.update(remind_at=remind_at.isoformat(), claimed_until=None, attempts=0)


def fail_reminder(data: dict[str, Any], reminder_id: int, now: datetime) -> None:
    """Nach fehlgeschlagener Zustellung: erneut versuchen, nach mehreren Fehlschlägen als fehlgeschlagen markieren."""
    index = _find_index(data, reminder_id)

    if index is None:
        return

    reminder = data["reminders"][index]
    attempts = int(reminder.get("attempts", 0) or 0) + 1
    reminder.update(
        attempts=attempts,
        claimed_until=None,
        remind_at=(now + RETRY_DELAY).isoformat(),
    )

    if attempts >= MAX_DELIVERY_ATTEMPTS:
        reminder["status"] = STATUS_FAILED
