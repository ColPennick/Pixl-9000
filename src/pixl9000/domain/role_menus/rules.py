"""Regeln für Rollenmenüs auf einem in-memory Datenbestand."""

from __future__ import annotations

from typing import Any

from pixl9000.core.errors import NotFoundError, ValidationError

MAX_OPTIONS = 25
MODES = ("single", "multi")
MAX_TITLE_LENGTH = 100
MAX_DESCRIPTION_LENGTH = 1000
MAX_LABEL_LENGTH = 100
MAX_ROLE_DESCRIPTION_LENGTH = 100


def create_menu(
    data: dict[str, Any],
    *,
    title: str,
    description: str,
    channel_id: int,
    mode: str,
) -> dict[str, Any]:
    _validate_text("Titel", title, MAX_TITLE_LENGTH)
    _validate_text("Beschreibung", description, MAX_DESCRIPTION_LENGTH)

    if mode not in MODES:
        raise ValidationError("Der Modus muss 'single' oder 'multi' sein.")

    menu_id = int(data.get("next_id", 1))
    menu: dict[str, Any] = {
        "id": menu_id,
        "title": title.strip(),
        "description": description.strip(),
        "channel_id": channel_id,
        "mode": mode,
        "message_id": None,
        "roles": [],
    }

    data["next_id"] = menu_id + 1
    data["menus"].append(menu)

    return menu


def find_menu(data: dict[str, Any], menu_id: int) -> dict[str, Any]:
    for menu in data["menus"]:
        if int(menu.get("id", 0) or 0) == menu_id:
            return menu

    raise NotFoundError(f"Das Rollenmenü `#{menu_id}` wurde nicht gefunden.")


def set_menu_role(
    menu: dict[str, Any],
    *,
    role_id: int,
    label: str,
    description: str | None,
    emoji: str | None,
) -> bool:
    """Fügt eine Rolle hinzu oder aktualisiert sie; gibt True zurück, wenn neu."""
    _validate_text("Bezeichnung", label, MAX_LABEL_LENGTH)

    if description and len(description) > MAX_ROLE_DESCRIPTION_LENGTH:
        raise ValidationError(
            f"Die Beschreibung darf höchstens {MAX_ROLE_DESCRIPTION_LENGTH} Zeichen lang sein."
        )

    entry = {
        "role_id": role_id,
        "label": label.strip(),
        "description": (description or "").strip() or None,
        "emoji": (emoji or "").strip() or None,
    }

    for index, existing in enumerate(menu["roles"]):
        if int(existing["role_id"]) == role_id:
            menu["roles"][index] = entry
            return False

    if len(menu["roles"]) >= MAX_OPTIONS:
        raise ValidationError(f"Ein Rollenmenü darf höchstens {MAX_OPTIONS} Rollen enthalten.")

    menu["roles"].append(entry)
    return True


def remove_menu_role(menu: dict[str, Any], role_id: int) -> None:
    before = len(menu["roles"])
    menu["roles"][:] = [entry for entry in menu["roles"] if int(entry["role_id"]) != role_id]

    if len(menu["roles"]) == before:
        raise NotFoundError("Diese Rolle ist in dem Rollenmenü nicht enthalten.")


def require_roles_for_publish(menu: dict[str, Any]) -> None:
    if not menu["roles"]:
        raise ValidationError("Füge vor dem Veröffentlichen mindestens eine Rolle hinzu.")


def selection_changes(
    menu: dict[str, Any],
    *,
    selected_role_ids: set[int],
    current_role_ids: set[int],
) -> tuple[set[int], set[int]]:
    """Berechnet Rollen, die hinzukommen und entfallen, aus der neuen Auswahl."""
    menu_role_ids = {int(entry["role_id"]) for entry in menu["roles"]}
    chosen = selected_role_ids & menu_role_ids

    if menu["mode"] == "single" and len(chosen) > 1:
        raise ValidationError("In diesem Menü kann nur eine Rolle gewählt werden.")

    to_add = chosen - current_role_ids
    to_remove = (menu_role_ids - chosen) & current_role_ids

    return to_add, to_remove


def delete_menu(data: dict[str, Any], menu_id: int) -> dict[str, Any]:
    for index, menu in enumerate(data["menus"]):
        if int(menu.get("id", 0) or 0) == menu_id:
            return data["menus"].pop(index)

    raise NotFoundError(f"Das Rollenmenü `#{menu_id}` wurde nicht gefunden.")


def _validate_text(label: str, value: str, limit: int) -> None:
    stripped = (value or "").strip()

    if not stripped:
        raise ValidationError(f"{label} darf nicht leer sein.")

    if len(stripped) > limit:
        raise ValidationError(f"{label} darf höchstens {limit} Zeichen lang sein.")
