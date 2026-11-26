"""Ermittlung des Datenordners."""

import os
import sys
from pathlib import Path

BASE_DIR_ENV_VAR = "PIXL_BASE_DIR"


def base_dir() -> Path:
    """Liefert den Ordner mit config.json und den Daten."""
    override = os.environ.get(BASE_DIR_ENV_VAR, "").strip()

    if override:
        return Path(override).expanduser().resolve()

    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent

    return Path(__file__).resolve().parents[3]


def bundled_dir() -> Path:
    """Liefert den Ordner mit den in die EXE eingebetteten Standardwerten."""
    meipass = getattr(sys, "_MEIPASS", None)

    if meipass:
        return Path(meipass)

    return Path(__file__).resolve().parents[3]
