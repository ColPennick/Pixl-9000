"""Zustand der KI für den Discord-Status: Erreichbarkeit, Modellladung und laufende Anfragen."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from typing import Any
from urllib.parse import urlsplit, urlunsplit


class AiState(StrEnum):
    READY = "ready"
    LOADING = "loading"
    STANDBY = "standby"
    OFFLINE = "offline"


PRESENCE_TEXT: Mapping[AiState, str] = {
    AiState.READY: "🟢 KI bereit",
    AiState.LOADING: "🟠 KI wird geladen …",
    AiState.STANDBY: "🟡 KI Standby",
    AiState.OFFLINE: "🔴 KI offline",
}


def models_url(chat_url: str) -> str:
    """Leitet die Modellliste der LM-Studio-REST-API aus der Chat-URL ab."""
    parts = urlsplit(chat_url)
    return urlunsplit((parts.scheme, parts.netloc, "/api/v1/models", "", ""))


def model_loaded(data: Mapping[str, Any], model: str) -> bool:
    """Prüft, ob das konfigurierte Modell mindestens eine geladene Instanz hat."""
    for entry in data.get("models", []):
        names = {entry.get("key"), *(instance.get("id") for instance in entry.get("loaded_instances", []))}
        if model in names or any(str(name).endswith(f"/{model}") for name in names if name):
            return bool(entry.get("loaded_instances"))

    return False


def classify(*, reachable: bool, loaded: bool, busy: bool) -> AiState:
    if not reachable:
        return AiState.OFFLINE
    if loaded:
        return AiState.READY
    if busy:
        return AiState.LOADING
    return AiState.STANDBY
