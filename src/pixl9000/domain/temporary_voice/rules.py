"""Regeln für temporäre Voice-Kanäle auf einem in-memory Datenbestand."""

from __future__ import annotations

from typing import Any

from pixl9000.core.errors import NotFoundError, ValidationError

MAX_NAME_LENGTH = 100
MIN_LIMIT = 0
MAX_LIMIT = 99


def configure(
    data: dict[str, Any],
    *,
    creator_channel_id: int | None,
    category_id: int | None,
    default_limit: int,
) -> None:
    validate_limit(default_limit)
    data["creator_channel_id"] = creator_channel_id
    data["category_id"] = category_id
    data["default_limit"] = default_limit


def validate_name(name: str) -> str:
    stripped = (name or "").strip()

    if not stripped:
        raise ValidationError("Der Name darf nicht leer sein.")

    if len(stripped) > MAX_NAME_LENGTH:
        raise ValidationError(f"Der Name darf höchstens {MAX_NAME_LENGTH} Zeichen lang sein.")

    return stripped


def validate_limit(limit: int) -> int:
    if not MIN_LIMIT <= limit <= MAX_LIMIT:
        raise ValidationError(f"Das Limit muss zwischen {MIN_LIMIT} und {MAX_LIMIT} liegen.")

    return limit


def owned_channel(data: dict[str, Any], owner_id: int) -> dict[str, Any] | None:
    for record in data["channels"]:
        if int(record["owner_id"]) == owner_id:
            return record

    return None


def find_channel(data: dict[str, Any], channel_id: int) -> dict[str, Any] | None:
    for record in data["channels"]:
        if int(record["channel_id"]) == channel_id:
            return record

    return None


def register_channel(
    data: dict[str, Any],
    *,
    channel_id: int,
    owner_id: int,
    created_at: str,
) -> dict[str, Any]:
    if owned_channel(data, owner_id) is not None:
        raise ValidationError("Du hast bereits einen eigenen Voice-Kanal.")

    record = {"channel_id": channel_id, "owner_id": owner_id, "created_at": created_at}
    data["channels"].append(record)

    return record


def forget_channel(data: dict[str, Any], channel_id: int) -> dict[str, Any] | None:
    for index, record in enumerate(data["channels"]):
        if int(record["channel_id"]) == channel_id:
            return data["channels"].pop(index)

    return None


def transfer_owner(data: dict[str, Any], channel_id: int, new_owner_id: int) -> dict[str, Any]:
    record = find_channel(data, channel_id)

    if record is None:
        raise NotFoundError("Dieser Kanal ist kein temporärer Voice-Kanal.")

    if int(record["owner_id"]) == new_owner_id:
        raise ValidationError("Dieses Mitglied ist bereits Eigentümer des Kanals.")

    if owned_channel(data, new_owner_id) is not None:
        raise ValidationError("Dieses Mitglied besitzt bereits einen eigenen Voice-Kanal.")

    record["owner_id"] = new_owner_id
    return record


def stale_channel_ids(data: dict[str, Any], existing_ids: set[int]) -> list[int]:
    """IDs gespeicherter Kanäle, die auf dem Server nicht mehr existieren."""
    return [
        int(record["channel_id"])
        for record in data["channels"]
        if int(record["channel_id"]) not in existing_ids
    ]
