"""SQLite-Speicher: je Datendatei eine Zeile mit dem JSON-Inhalt, Schreiben in Transaktionen."""

from __future__ import annotations

import json
import logging
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from pixl9000.core.errors import PersistenceError
from pixl9000.infrastructure.persistence.json_store import read_json

log = logging.getLogger("pixl9000")

DATABASE_FILE_NAME = "pixl9000.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    name TEXT PRIMARY KEY,
    data TEXT NOT NULL,
    updated_at TEXT NOT NULL
)
"""

_UPSERT = """
INSERT INTO documents (name, data, updated_at)
VALUES (?, ?, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
ON CONFLICT(name) DO UPDATE SET
    data = excluded.data,
    updated_at = excluded.updated_at
"""


def database_path(data_dir: Path) -> Path:
    return data_dir / DATABASE_FILE_NAME


@contextmanager
def _database(path: Path) -> Iterator[sqlite3.Connection]:
    try:
        connection = sqlite3.connect(path, timeout=10)
    except sqlite3.Error as error:
        raise PersistenceError(f"{path.name} konnte nicht geöffnet werden:\n{error}") from error

    try:
        with connection:
            connection.execute(_SCHEMA)
            yield connection
    except sqlite3.Error as error:
        raise PersistenceError(f"{path.name} konnte nicht verarbeitet werden:\n{error}") from error
    finally:
        connection.close()


def has_document(path: Path, name: str) -> bool:
    if not path.exists():
        return False

    with _database(path) as connection:
        row = connection.execute("SELECT 1 FROM documents WHERE name = ?", (name,)).fetchone()

    return row is not None


def read_document(path: Path, name: str) -> dict[str, Any] | None:
    if not path.exists():
        return None

    with _database(path) as connection:
        row = connection.execute("SELECT data FROM documents WHERE name = ?", (name,)).fetchone()

    if row is None:
        return None

    try:
        data = json.loads(row[0])
    except json.JSONDecodeError as error:
        raise PersistenceError(f"{name} in {path.name} enthält ungültiges JSON:\n{error}") from error

    return data if isinstance(data, dict) else None


def write_document(path: Path, name: str, data: dict[str, Any]) -> None:
    payload = json.dumps(data, ensure_ascii=False)

    with _database(path) as connection:
        connection.execute(_UPSERT, (name, payload))


def import_json_documents(data_dir: Path) -> None:
    """Übernimmt vorhandene *_data.json-Dateien, sofern die Datenbank dafür noch keinen Eintrag hat.
    
    ToDo/ Prüfung auf feature: Implementiere selektives speichern und importieren einzelner
    Speicherkategorien mittels JSON-Dateien in die Datenbank oder entferne JSON Legacay handling.
    """
    path = database_path(data_dir)

    for json_file in sorted(data_dir.glob("*_data.json")):
        if has_document(path, json_file.name):
            continue

        data = read_json(json_file, None)

        if not isinstance(data, dict):
            log.warning("%s hat keinen Objektinhalt und wurde nicht übernommen.", json_file.name)
            continue

        write_document(path, json_file.name, data)
        log.info("%s in %s übernommen. Die JSON-Datei bleibt als Sicherung erhalten.", json_file.name, path.name)


class SqliteDocumentRepository:
    """Ein Dokument in der gemeinsamen Datenbank; laden erzeugt keine Datenbank."""

    def __init__(
        self,
        path: Path,
        name: str,
        defaults: Callable[[], dict[str, Any]],
        normalize: Callable[[dict[str, Any]], dict[str, Any]],
    ) -> None:
        self.path = path
        self.name = name
        self._defaults = defaults
        self._normalize = normalize

    def load(self) -> dict[str, Any]:
        data = read_document(self.path, self.name)

        if data is None:
            data = self._defaults()

        return self._normalize(data)

    def save(self, data: dict[str, Any]) -> None:
        write_document(self.path, self.name, data)
