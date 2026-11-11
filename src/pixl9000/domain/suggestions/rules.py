"""Regeln für Vorschläge: Erstellen, Abstimmen und Status."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pixl9000.core.errors import NotFoundError, ValidationError

MIN_TEXT_LENGTH = 10
MAX_TEXT_LENGTH = 1000
MAX_REASON_LENGTH = 500

STATUS_LABELS: dict[str, str] = {
    "offen": "Offen",
    "in_pruefung": "In Prüfung",
    "angenommen": "Angenommen",
    "abgelehnt": "Abgelehnt",
    "umgesetzt": "Umgesetzt",
}
FINAL_STATUSES = frozenset({"abgelehnt", "umgesetzt"})


def configure(data: dict[str, Any], *, channel_id: int | None) -> None:
    data["channel_id"] = channel_id


def create_suggestion(
    data: dict[str, Any],
    *,
    author_id: int,
    text: str,
    now: datetime,
) -> dict[str, Any]:
    cleaned = text.strip()

    if len(cleaned) < MIN_TEXT_LENGTH:
        raise ValidationError(f"Ein Vorschlag braucht mindestens {MIN_TEXT_LENGTH} Zeichen.")

    if len(cleaned) > MAX_TEXT_LENGTH:
        raise ValidationError(f"Ein Vorschlag darf höchstens {MAX_TEXT_LENGTH} Zeichen lang sein.")

    suggestion_id = int(data.get("next_id", 1))
    data["next_id"] = suggestion_id + 1

    record: dict[str, Any] = {
        "id": suggestion_id,
        "author_id": author_id,
        "text": cleaned,
        "message_id": None,
        "status": "offen",
        "reason": None,
        "votes": {},
        "created_at": now.isoformat(),
        "decided_by": None,
        "decided_at": None,
    }

    data["suggestions"].append(record)

    return record


def find_suggestion(data: dict[str, Any], suggestion_id: int) -> dict[str, Any]:
    for record in data["suggestions"]:
        if int(record.get("id", 0) or 0) == suggestion_id:
            return record

    raise NotFoundError("Dieser Vorschlag wurde nicht gefunden.")


def is_final(record: dict[str, Any]) -> bool:
    return record.get("status") in FINAL_STATUSES


def vote(record: dict[str, Any], user_id: int, up: bool) -> None:
    """Stimmt ab. Eine erneute gleiche Stimme hebt sie auf, eine andere ersetzt sie."""
    if is_final(record):
        raise ValidationError("Über diesen Vorschlag wird nicht mehr abgestimmt.")

    key = str(user_id)
    current = record["votes"].get(key)
    wanted = 1 if up else -1

    if current == wanted:
        record["votes"].pop(key, None)
    else:
        record["votes"][key] = wanted


def tally(record: dict[str, Any]) -> tuple[int, int]:
    values = list(record.get("votes", {}).values())
    return values.count(1), values.count(-1)


def set_status(
    record: dict[str, Any],
    *,
    status: str,
    reason: str | None,
    staff_id: int,
    now: datetime,
) -> None:
    if status not in STATUS_LABELS:
        raise ValidationError("Dieser Status existiert nicht.")

    if reason is not None and len(reason) > MAX_REASON_LENGTH:
        raise ValidationError(f"Die Begründung darf höchstens {MAX_REASON_LENGTH} Zeichen lang sein.")

    record["status"] = status
    record["reason"] = reason.strip() if reason and reason.strip() else None
    record["decided_by"] = staff_id
    record["decided_at"] = now.isoformat()


def open_suggestions(data: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        record
        for record in data["suggestions"]
        if record.get("message_id") and not is_final(record)
    ]
