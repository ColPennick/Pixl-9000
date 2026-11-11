"""Regeln für das Ticketsystem ohne Discord-Abhängigkeit."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pixl9000.core.errors import ConflictError, NotFoundError, ValidationError

STATUS_OPEN = "open"
STATUS_CLOSED = "closed"
MAX_REASON_LENGTH = 200


def configure(data: dict[str, Any], *, panel_channel_id: int | None, category_id: int | None) -> None:
    data["panel_channel_id"] = panel_channel_id
    data["category_id"] = category_id


def add_support_role(data: dict[str, Any], role_id: int) -> None:
    if role_id not in data["support_role_ids"]:
        data["support_role_ids"].append(role_id)


def remove_support_role(data: dict[str, Any], role_id: int) -> None:
    if role_id not in data["support_role_ids"]:
        raise NotFoundError("Diese Rolle ist keine Support-Rolle.")

    data["support_role_ids"].remove(role_id)


def open_for_owner(data: dict[str, Any], owner_id: int) -> dict[str, Any] | None:
    for record in data["tickets"]:
        if record["status"] == STATUS_OPEN and int(record["owner_id"]) == owner_id:
            return record

    return None


def open_ticket(
    data: dict[str, Any],
    *,
    owner_id: int,
    reason: str,
    now: str,
) -> dict[str, Any]:
    if open_for_owner(data, owner_id) is not None:
        raise ValidationError("Du hast bereits ein offenes Ticket.")

    cleaned = reason.strip()
    if len(cleaned) > MAX_REASON_LENGTH:
        raise ValidationError(f"Der Grund darf höchstens {MAX_REASON_LENGTH} Zeichen lang sein.")

    number = int(data["next_number"])
    data["next_number"] = number + 1

    record = {
        "number": number,
        "owner_id": owner_id,
        "reason": cleaned,
        "status": STATUS_OPEN,
        "channel_id": None,
        "claimed_by": None,
        "members": [],
        "created_at": now,
        "closed_at": None,
        "closed_by": None,
        "delete_at": None,
    }
    data["tickets"].append(record)

    return record


def attach_channel_id(data: dict[str, Any], number: int, channel_id: int) -> None:
    find_ticket(data, number)["channel_id"] = channel_id


def discard_ticket(data: dict[str, Any], number: int) -> None:
    data["tickets"] = [record for record in data["tickets"] if record["number"] != number]


def find_ticket(data: dict[str, Any], number: int) -> dict[str, Any]:
    for record in data["tickets"]:
        if record["number"] == number:
            return record

    raise NotFoundError(f"Ticket #{number} wurde nicht gefunden.")


def find_by_channel(data: dict[str, Any], channel_id: int) -> dict[str, Any] | None:
    for record in data["tickets"]:
        if record["channel_id"] is not None and int(record["channel_id"]) == channel_id:
            return record

    return None


def require_open(record: dict[str, Any]) -> None:
    if record["status"] != STATUS_OPEN:
        raise ValidationError("Dieses Ticket ist bereits geschlossen.")


def toggle_claim(record: dict[str, Any], moderator_id: int) -> bool:
    """Übernimmt das Ticket oder gibt es frei; liefert True bei Übernahme."""
    require_open(record)
    claimed_by = record["claimed_by"]

    if claimed_by is None:
        record["claimed_by"] = moderator_id
        return True

    if int(claimed_by) == moderator_id:
        record["claimed_by"] = None
        return False

    raise ConflictError("Das Ticket wird bereits von einem anderen Teammitglied bearbeitet.")


def assign_claim(record: dict[str, Any], moderator_id: int) -> None:
    require_open(record)
    record["claimed_by"] = moderator_id


def add_member(record: dict[str, Any], user_id: int) -> None:
    require_open(record)
    if user_id not in record["members"]:
        record["members"].append(user_id)


def remove_member(record: dict[str, Any], user_id: int) -> None:
    require_open(record)

    if int(record["owner_id"]) == user_id:
        raise ValidationError("Der Ticketbesitzer kann nicht entfernt werden.")

    if user_id not in record["members"]:
        raise NotFoundError("Dieses Mitglied ist nicht zum Ticket hinzugefügt.")

    record["members"].remove(user_id)


def close(
    record: dict[str, Any],
    *,
    closed_by: int,
    now: datetime,
    delete_at: datetime,
) -> None:
    require_open(record)
    record["status"] = STATUS_CLOSED
    record["closed_at"] = now.isoformat()
    record["closed_by"] = closed_by
    record["delete_at"] = delete_at.isoformat()


def due_for_deletion(data: dict[str, Any], now: datetime) -> list[dict[str, Any]]:
    return [
        record
        for record in data["tickets"]
        if record["status"] == STATUS_CLOSED
        and record["delete_at"] is not None
        and datetime.fromisoformat(record["delete_at"]) <= now
    ]


def forget(data: dict[str, Any], number: int) -> None:
    data["tickets"] = [record for record in data["tickets"] if record["number"] != number]
