"""Regeln für Geburtstage auf einem in-memory Datenbestand.

Einträge werden unter der Nutzer-ID als Schlüssel gespeichert. Ein Eintrag
hält Tag, Monat, optional das Jahr und den Zustand der Ankündigung und
der Geburtstagsrolle.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pixl9000.core.errors import NotFoundError, ValidationError

MIN_YEAR = 1900
REFERENCE_LEAP_YEAR = 2000
LIST_LIMIT = 10


def parse_birthday(day: int, month: int, year: int | None, today: date) -> tuple[int, int, int | None]:
    try:
        datetime(REFERENCE_LEAP_YEAR, month, day)
    except ValueError as error:
        raise ValidationError("Dieses Datum gibt es nicht.") from error

    if year is not None:
        if not MIN_YEAR <= year <= today.year:
            raise ValidationError(f"Das Geburtsjahr muss zwischen {MIN_YEAR} und {today.year} liegen.")

        try:
            date(year, month, day)
        except ValueError as error:
            raise ValidationError("Dieses Datum gibt es in diesem Jahr nicht.") from error

    return day, month, year


def configure(data: dict[str, Any], *, channel_id: int | None, role_id: int | None) -> None:
    data["channel_id"] = channel_id
    data["role_id"] = role_id


def set_birthday(
    data: dict[str, Any],
    user_id: int,
    *,
    day: int,
    month: int,
    year: int | None,
) -> dict[str, Any]:
    key = str(user_id)
    previous = data["entries"].get(key, {})

    entry: dict[str, Any] = {
        "day": day,
        "month": month,
        "year": year,
        "announced_on": previous.get("announced_on"),
        "role_granted_on": previous.get("role_granted_on"),
    }

    data["entries"][key] = entry

    return entry


def remove_birthday(data: dict[str, Any], user_id: int) -> dict[str, Any]:
    entry = data["entries"].pop(str(user_id), None)

    if entry is None:
        raise NotFoundError("Für diesen Nutzer ist kein Geburtstag gespeichert.")

    return entry


def age_on(entry: dict[str, Any], today: date) -> int | None:
    year = entry.get("year")

    if year is None:
        return None

    had_birthday = (today.month, today.day) >= (int(entry["month"]), int(entry["day"]))

    return today.year - int(year) - (0 if had_birthday else 1)


def is_today(entry: dict[str, Any], today: date) -> bool:
    return int(entry["day"]) == today.day and int(entry["month"]) == today.month


def due_announcements(data: dict[str, Any], today: date) -> list[tuple[int, dict[str, Any]]]:
    due: list[tuple[int, dict[str, Any]]] = []
    iso = today.isoformat()

    for key, entry in data["entries"].items():
        if is_today(entry, today) and entry.get("announced_on") != iso:
            due.append((int(key), entry))

    return due


def mark_announced(entry: dict[str, Any], today: date) -> None:
    entry["announced_on"] = today.isoformat()


def roles_to_grant(data: dict[str, Any], today: date) -> list[int]:
    if not data.get("role_id"):
        return []

    iso = today.isoformat()

    return [
        int(key)
        for key, entry in data["entries"].items()
        if is_today(entry, today) and entry.get("role_granted_on") != iso
    ]


def roles_to_revoke(data: dict[str, Any], today: date) -> list[int]:
    iso = today.isoformat()

    return [
        int(key)
        for key, entry in data["entries"].items()
        if entry.get("role_granted_on") and entry.get("role_granted_on") != iso
    ]


def mark_role_granted(data: dict[str, Any], user_id: int, today: date) -> None:
    entry = data["entries"].get(str(user_id))

    if entry is not None:
        entry["role_granted_on"] = today.isoformat()


def mark_role_revoked(data: dict[str, Any], user_id: int) -> None:
    entry = data["entries"].get(str(user_id))

    if entry is not None:
        entry["role_granted_on"] = None


def next_occurrence(entry: dict[str, Any], today: date) -> date:
    month, day = int(entry["month"]), int(entry["day"])

    for year in (today.year, today.year + 1):
        try:
            candidate = date(year, month, day)
        except ValueError:
            # Nur der 29. Februar fehlt in Nicht-Schaltjahren; dann zählt der 28.
            candidate = date(year, 2, 28)

        if candidate >= today:
            return candidate

    return today


def upcoming(data: dict[str, Any], today: date) -> list[tuple[int, dict[str, Any], date]]:
    items = [
        (int(key), entry, next_occurrence(entry, today))
        for key, entry in data["entries"].items()
    ]

    items.sort(key=lambda item: item[2])

    return items[:LIST_LIMIT]
