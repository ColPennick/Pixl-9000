"""Typisierte Einstellungen aus config.json und .env."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pixl9000.core.errors import ConfigError
from pixl9000.core.paths import base_dir

CONFIG_FILE_NAME = "config.json"
ENV_FILE_NAME = ".env"
TOKEN_KEY = "DISCORD_TOKEN"
DEFAULT_TIMEZONE = "Europe/Berlin"
REQUIRED_SETTINGS = ("discord_token", "lm_studio_url", "model")
DEFAULT_LOG_LEVEL = "INFO"
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    discord_token: str
    discord_server_id: int
    lm_studio_url: str
    model: str
    command: str
    temperature: float
    top_p: float
    max_tokens: int
    repeat_penalty: float
    request_timeout: int
    message_chunk_size: int
    timezone_name: str = DEFAULT_TIMEZONE
    log_level: str = DEFAULT_LOG_LEVEL


def load_settings(data_dir: Path | None = None) -> Settings:
    directory = data_dir or base_dir()
    config = _read_config(directory / CONFIG_FILE_NAME)

    values = {name: str(config.get(name, "")).strip() for name in REQUIRED_SETTINGS}

    dotenv = _read_dotenv(directory / ENV_FILE_NAME)
    token = dotenv.get(TOKEN_KEY, "").strip()
    if token:
        values["discord_token"] = token

    missing = [name for name in REQUIRED_SETTINGS if not values[name]]
    if missing:
        hint = ""
        if "discord_token" in missing:
            hint = f"\nDen Token trage in die Datei {ENV_FILE_NAME} im selben Ordner ein: {TOKEN_KEY}=..."
        raise ConfigError("Folgende Einstellungen fehlen in config.json: " + ", ".join(missing) + hint)

    settings = Settings(
        data_dir=directory,
        discord_token=values["discord_token"],
        discord_server_id=_int(config, "discord_server_id", 0),
        lm_studio_url=values["lm_studio_url"],
        model=values["model"],
        command=str(config.get("command", "!ai")).strip(),
        temperature=_float(config, "temperature", 0.7),
        top_p=_float(config, "top_p", 0.9),
        max_tokens=_int(config, "max_tokens", 700),
        repeat_penalty=_float(config, "repeat_penalty", 1.1),
        request_timeout=_int(config, "request_timeout", 180),
        message_chunk_size=_int(config, "message_chunk_size", 1900),
        timezone_name=str(config.get("timezone", DEFAULT_TIMEZONE)).strip() or DEFAULT_TIMEZONE,
        log_level=str(config.get("log_level", DEFAULT_LOG_LEVEL)).strip().upper() or DEFAULT_LOG_LEVEL,
    )

    _validate(settings)
    return settings


def _read_config(path: Path) -> dict:
    if not path.exists():
        raise ConfigError(f"Konfigurationsdatei nicht gefunden:\n{path}")

    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ConfigError(f"{path.name} enthält ungültiges JSON:\n{error}") from error
    except OSError as error:
        raise ConfigError(f"{path.name} konnte nicht gelesen werden:\n{error}") from error

    if not isinstance(config, dict):
        raise ConfigError(f"{path.name} muss ein JSON-Objekt enthalten.")

    return config


def _read_dotenv(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}

    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        raise ConfigError(f"{path.name} konnte nicht gelesen werden:\n{error}") from error

    values: dict[str, str] = {}
    for line in lines:
        key, separator, value = line.strip().partition("=")
        key = key.strip()
        if separator and key and not key.startswith("#"):
            values[key] = value.strip().strip("\"'")
    return values


def _float(config: dict, name: str, default: float) -> float:
    value = config.get(name, default)

    try:
        return float(value)
    except (TypeError, ValueError) as error:
        raise ConfigError(f"Ungültiger Zahlenwert für '{name}': {value}") from error


def _int(config: dict, name: str, default: int) -> int:
    value = config.get(name, default)

    try:
        return int(value)
    except (TypeError, ValueError) as error:
        raise ConfigError(f"Ungültiger Ganzzahlenwert für '{name}': {value}") from error


def _validate(settings: Settings) -> None:
    if settings.discord_server_id <= 0:
        raise ConfigError("'discord_server_id' fehlt in config.json oder ist ungültig.")
    if not settings.command:
        raise ConfigError("Die Einstellung 'command' darf nicht leer sein.")
    if settings.temperature < 0:
        raise ConfigError("'temperature' darf nicht kleiner als 0 sein.")
    if not 0 < settings.top_p <= 1:
        raise ConfigError("'top_p' muss größer als 0 und höchstens 1 sein.")
    if settings.max_tokens <= 0:
        raise ConfigError("'max_tokens' muss größer als 0 sein.")
    if settings.repeat_penalty <= 0:
        raise ConfigError("'repeat_penalty' muss größer als 0 sein.")
    if settings.request_timeout <= 0:
        raise ConfigError("'request_timeout' muss größer als 0 sein.")
    if not 1 <= settings.message_chunk_size <= 2000:
        raise ConfigError("'message_chunk_size' muss zwischen 1 und 2000 liegen.")
    if settings.log_level not in LOG_LEVELS:
        raise ConfigError("'log_level' muss DEBUG, INFO, WARNING oder ERROR sein.")
    try:
        ZoneInfo(settings.timezone_name)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise ConfigError(f"Unbekannte Zeitzone: {settings.timezone_name}") from error
