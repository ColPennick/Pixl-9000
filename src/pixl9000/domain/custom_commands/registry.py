"""Verwaltung der Custom Commands auf einem in-memory Datenbestand."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pixl9000.core.errors import ConflictError, NotFoundError, ValidationError
from pixl9000.domain.custom_commands.rules import normalize_custom_name

MISSING_COMMAND_MESSAGE = "Dieser Custom Command existiert nicht."
ACTION_TYPES = ("text", "embed", "random", "role_add", "role_remove")
MAX_COOLDOWN_SECONDS = 3600
MAX_RANDOM_CHOICES = 20


def create_command(
    data: dict[str, Any],
    name: str,
    response: str,
    *,
    user_id: int,
    user_name: str,
    now: datetime,
    reserved: frozenset[str] = frozenset(),
) -> str:
    command_name = normalize_custom_name(name)
    commands = data["custom_commands"]

    if command_name in reserved:
        raise ConflictError(f"`!{command_name}` ist für den Chat reserviert.")

    if command_name in commands:
        raise ConflictError(f"`!{command_name}` existiert bereits. Nutze `/custom-edit`.")

    timestamp = now.isoformat()

    commands[command_name] = {
        "response": response,
        "creator_id": user_id,
        "creator_name": user_name,
        "created_at": timestamp,
        "updated_at": timestamp,
        "uses": 0,
        "action": {"type": "text"},
        "cooldown_seconds": 0,
    }

    return command_name


def update_command(
    data: dict[str, Any],
    name: str,
    response: str,
    *,
    user_id: int,
    user_name: str,
    now: datetime,
) -> str:
    command_name = normalize_custom_name(name)
    entry = data["custom_commands"].get(command_name)

    if entry is None:
        raise NotFoundError(MISSING_COMMAND_MESSAGE)

    entry.update(
        response=response,
        updated_at=now.isoformat(),
        updated_by_id=user_id,
        updated_by_name=user_name,
    )

    return command_name


def delete_command(data: dict[str, Any], name: str) -> str:
    command_name = normalize_custom_name(name)

    if data["custom_commands"].pop(command_name, None) is None:
        raise NotFoundError(MISSING_COMMAND_MESSAGE)

    return command_name


def record_use(data: dict[str, Any], command_name: str) -> None:
    entry = data["custom_commands"].get(command_name)

    if entry is not None:
        entry["uses"] = int(entry.get("uses", 0)) + 1


def list_commands(data: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    return sorted(data["custom_commands"].items(), key=lambda item: item[0])


def action_of(entry: dict[str, Any]) -> dict[str, Any]:
    """Liefert die Aktion eines Befehls; ältere Einträge ohne Aktion gelten als Text."""
    action = entry.get("action")

    if not isinstance(action, dict) or action.get("type") not in ACTION_TYPES:
        return {"type": "text"}

    return action


def cooldown_of(entry: dict[str, Any]) -> int:
    return int(entry.get("cooldown_seconds", 0) or 0)


def set_action(
    data: dict[str, Any],
    name: str,
    action_type: str,
    *,
    text: str = "",
    title: str = "",
    color: str = "info",
    role_id: int | None = None,
    now: datetime,
) -> str:
    command_name = normalize_custom_name(name)
    entry = data["custom_commands"].get(command_name)

    if entry is None:
        raise NotFoundError(MISSING_COMMAND_MESSAGE)

    if action_type not in ACTION_TYPES:
        raise ValidationError("Unbekannter Aktionstyp.")

    action: dict[str, Any] = {"type": action_type}

    if action_type == "text":
        if not text.strip():
            raise ValidationError("Für eine Textaktion wird ein Text benötigt.")
        entry["response"] = text

    elif action_type == "embed":
        if not text.strip():
            raise ValidationError("Für eine Embed-Aktion wird eine Beschreibung benötigt.")
        entry["response"] = text
        action.update(title=title.strip() or command_name, color=color)

    elif action_type == "random":
        choices = [part.strip() for part in text.split("|") if part.strip()]

        if not choices:
            raise ValidationError("Für Zufallsantworten werden Antworten benötigt, getrennt durch |.")
        if len(choices) > MAX_RANDOM_CHOICES:
            raise ValidationError(f"Es sind höchstens {MAX_RANDOM_CHOICES} Antworten erlaubt.")

        action["choices"] = choices

    else:
        if role_id is None:
            raise ValidationError("Für diese Aktion wird eine Rolle benötigt.")

        action["role_id"] = int(role_id)
        entry["response"] = text

    entry["action"] = action
    entry["updated_at"] = now.isoformat()

    return command_name


def set_cooldown(data: dict[str, Any], name: str, seconds: int) -> str:
    command_name = normalize_custom_name(name)
    entry = data["custom_commands"].get(command_name)

    if entry is None:
        raise NotFoundError(MISSING_COMMAND_MESSAGE)

    if not 0 <= seconds <= MAX_COOLDOWN_SECONDS:
        raise ValidationError(f"Die Abklingzeit muss zwischen 0 und {MAX_COOLDOWN_SECONDS} Sekunden liegen.")

    entry["cooldown_seconds"] = seconds

    return command_name
