"""Repositories für die bestehenden Datendateien mit Standardwerten."""

from __future__ import annotations

import logging
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pixl9000.core.errors import PersistenceError
from pixl9000.infrastructure.persistence.json_store import read_json, write_json_atomic

log = logging.getLogger("pixl9000")

WELCOME_DEFAULTS: dict[str, Any] = {
    "enabled": False,
    "channel_id": None,
    "message": (
        "Willkommen {mention} auf **{server}**! "
        "Du bist Mitglied Nummer **{member_count}**."
    ),
    "goodbye_enabled": False,
    "goodbye_message": "**{user}** hat den Server verlassen.",
    "auto_role_id": None,
}


def moderation_defaults() -> dict[str, Any]:
    return {"next_case_id": 1, "cases": [], "warnings": {}, "temporary_bans": []}


def normalize_moderation(data: dict[str, Any]) -> dict[str, Any]:
    for key, value in moderation_defaults().items():
        data.setdefault(key, value)
    return data


def bot_data_defaults() -> dict[str, Any]:
    return {
        "next_reminder_id": 1,
        "custom_commands": {},
        "reminders": [],
        "welcome": dict(WELCOME_DEFAULTS),
    }


def normalize_bot_data(data: dict[str, Any]) -> dict[str, Any]:
    data.setdefault("next_reminder_id", 1)
    data.setdefault("custom_commands", {})
    data.setdefault("reminders", [])

    welcome = data.setdefault("welcome", {})
    for key, value in WELCOME_DEFAULTS.items():
        welcome.setdefault(key, value)

    return data


class JsonDocumentRepository:
    """Kapselt eine JSON-Datei; laden erzeugt keine Datei, speichern ist atomar."""

    def __init__(
        self,
        path: Path,
        defaults: Callable[[], dict[str, Any]],
        normalize: Callable[[dict[str, Any]], dict[str, Any]],
    ) -> None:
        self.path = path
        self._defaults = defaults
        self._normalize = normalize

    def load(self) -> dict[str, Any]:
        data = read_json(self.path, self._defaults())

        if not isinstance(data, dict):
            data = self._defaults()

        return self._normalize(data)

    def save(self, data: dict[str, Any]) -> None:
        write_json_atomic(self.path, data)


def moderation_repository(data_dir: Path) -> JsonDocumentRepository:
    return JsonDocumentRepository(
        data_dir / "moderation_data.json",
        moderation_defaults,
        normalize_moderation,
    )


def bot_data_repository(data_dir: Path) -> JsonDocumentRepository:
    return JsonDocumentRepository(
        data_dir / "bot_data.json",
        bot_data_defaults,
        normalize_bot_data,
    )


TEXT_RESOURCE_FILES = (
    "system_prompt.txt",
    "offline_replies.txt",
    "empty_prompt_replies.txt",
    "bot_guide.txt",
)


def read_text_file(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def seed_text_resources(data_dir: Path, defaults_dir: Path) -> None:
    for name in TEXT_RESOURCE_FILES:
        target = data_dir / name
        source = defaults_dir / name

        if target.exists() or not source.is_file():
            continue

        try:
            shutil.copyfile(source, target)
        except OSError as error:
            log.warning("Standarddatei %s konnte nicht angelegt werden: %s", name, error)


def text_with_default(name: str, data_dir: Path, defaults_dir: Path) -> str:
    text = read_text_file(data_dir / name)

    if text:
        return text

    log.warning("%s fehlt oder ist leer, der eingebettete Standardtext wird verwendet.", name)
    text = read_text_file(defaults_dir / name)

    if not text:
        raise PersistenceError(f"Kein Standardtext für {name} vorhanden.")

    return text


def reply_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


@dataclass(frozen=True)
class TextResources:
    system_prompt: str
    offline_replies: list[str]
    empty_prompt_replies: list[str]
    bot_guide: str


def load_text_resources(data_dir: Path, defaults_dir: Path) -> TextResources:
    """Lädt die Textdateien; fehlende oder leere Dateien ersetzen die eingebetteten Standardwerte."""
    seed_text_resources(data_dir, defaults_dir)

    def load(name: str) -> str:
        return text_with_default(name, data_dir, defaults_dir)

    return TextResources(
        system_prompt=load("system_prompt.txt"),
        offline_replies=reply_lines(load("offline_replies.txt")),
        empty_prompt_replies=reply_lines(load("empty_prompt_replies.txt")),
        bot_guide=load("bot_guide.txt"),
    )
