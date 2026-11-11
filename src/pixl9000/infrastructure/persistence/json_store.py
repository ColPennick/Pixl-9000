"""Atomares Lesen und Schreiben von JSON-Dateien."""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from pixl9000.core.errors import PersistenceError

_REPLACE_ATTEMPTS = 8


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise PersistenceError(
            f"{path.name} enthält ungültiges JSON:\n{error}"
        ) from error
    except OSError as error:
        raise PersistenceError(
            f"{path.name} konnte nicht gelesen werden:\n{error}"
        ) from error


def write_json_atomic(path: Path, data: Any) -> None:
    """Schreibt in eine Temp-Datei im selben Ordner und ersetzt danach das Ziel."""
    temp_path = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")

    try:
        with temp_path.open("w", encoding="utf-8", newline="\n") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.flush()
            os.fsync(file.fileno())

        _replace_with_retry(temp_path, path)

    except OSError as error:
        raise PersistenceError(
            f"{path.name} konnte nicht gespeichert werden:\n{error}"
        ) from error

    finally:
        with contextlib.suppress(OSError):
            temp_path.unlink(missing_ok=True)


def backup_file(path: Path) -> Path | None:
    """Kopiert eine Datei vor einer Migration neben das Original."""
    if not path.exists():
        return None

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = path.with_name(f"{path.stem}.backup-{stamp}{path.suffix}")
    shutil.copy2(path, backup)

    return backup


def _replace_with_retry(source: Path, target: Path) -> None:
    # Windows-Dateisperren (Virtenscanner, OneDrive) lösen sich oft nach kurzer Zeit.
    for attempt in range(_REPLACE_ATTEMPTS):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt == _REPLACE_ATTEMPTS - 1:
                raise
            time.sleep(0.15 * (attempt + 1))
