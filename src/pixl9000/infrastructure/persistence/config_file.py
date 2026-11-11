"""Einzelne Schlüssel in config.json lesen und ändern, ohne andere Einstellungen zu verlieren."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pixl9000.core.errors import PersistenceError
from pixl9000.infrastructure.persistence.json_store import (
    backup_file,
    read_json,
    write_json_atomic,
)


def read_config_value(path: Path, key: str) -> Any:
    return _read_object(path).get(key)


def write_config_value(path: Path, key: str, value: Any) -> None:
    """Setzt key auf value; None entfernt den Schlüssel. Vorher wird ein Backup angelegt."""
    data = _read_object(path)

    if value is None:
        data.pop(key, None)
    else:
        data[key] = value

    try:
        backup_file(path)
    except OSError as error:
        raise PersistenceError(
            f"Backup von {path.name} konnte nicht erstellt werden:\n{error}"
        ) from error

    write_json_atomic(path, data)


def _read_object(path: Path) -> dict[str, Any]:
    data = read_json(path, {})

    if not isinstance(data, dict):
        raise PersistenceError(f"{path.name} muss ein JSON-Objekt enthalten.")

    return data
