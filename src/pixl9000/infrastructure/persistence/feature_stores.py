"""Feature-Dokumente in der SQLite-Datenbank."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pixl9000.infrastructure.persistence.document_store import DocumentStore
from pixl9000.infrastructure.persistence.sqlite_store import (
    SqliteDocumentRepository,
    database_path,
)


def _defaults(values: dict[str, Any]) -> Callable[[], dict[str, Any]]:
    def build() -> dict[str, Any]:
        return {key: _copy(value) for key, value in values.items()}

    return build


def _copy(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _copy(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_copy(item) for item in value]
    return value


def _normalize(defaults: Callable[[], dict[str, Any]]) -> Callable[[dict[str, Any]], dict[str, Any]]:
    def apply(data: dict[str, Any]) -> dict[str, Any]:
        for key, value in defaults().items():
            data.setdefault(key, value)
        return data

    return apply


def _repository(data_dir: Path, filename: str, values: dict[str, Any]) -> SqliteDocumentRepository:
    defaults = _defaults(values)
    return SqliteDocumentRepository(database_path(data_dir), filename, defaults, _normalize(defaults))


@dataclass(frozen=True)
class FeatureStores:
    role_menus: DocumentStore
    temp_voice: DocumentStore
    polls: DocumentStore
    scheduled_messages: DocumentStore
    tickets: DocumentStore
    birthdays: DocumentStore
    suggestions: DocumentStore
    starboard: DocumentStore
    giveaways: DocumentStore
    autoclean: DocumentStore
    statistics: DocumentStore
    conversations: DocumentStore


def load_feature_stores(data_dir: Path) -> FeatureStores:
    return FeatureStores(
        role_menus=DocumentStore(
            _repository(data_dir, "role_menus_data.json", {"next_id": 1, "menus": []})
        ),
        temp_voice=DocumentStore(
            _repository(
                data_dir,
                "temp_voice_data.json",
                {"creator_channel_id": None, "category_id": None, "default_limit": 0, "channels": []},
            )
        ),
        polls=DocumentStore(_repository(data_dir, "polls_data.json", {"next_id": 1, "polls": []})),
        scheduled_messages=DocumentStore(
            _repository(data_dir, "scheduled_messages_data.json", {"next_id": 1, "messages": []})
        ),
        tickets=DocumentStore(
            _repository(
                data_dir,
                "tickets_data.json",
                {
                    "panel_channel_id": None,
                    "category_id": None,
                    "support_role_ids": [],
                    "next_number": 1,
                    "tickets": [],
                },
            )
        ),
        birthdays=DocumentStore(
            _repository(
                data_dir,
                "birthdays_data.json",
                {"channel_id": None, "role_id": None, "entries": {}},
            )
        ),
        suggestions=DocumentStore(
            _repository(
                data_dir,
                "suggestions_data.json",
                {"channel_id": None, "next_id": 1, "suggestions": []},
            )
        ),
        starboard=DocumentStore(
            _repository(
                data_dir,
                "starboard_data.json",
                {
                    "channel_id": None,
                    "emoji": "⭐",
                    "threshold": 3,
                    "ignore_self": True,
                    "ignore_bots": True,
                    "excluded_channel_ids": [],
                    "entries": {},
                },
            )
        ),
        giveaways=DocumentStore(
            _repository(data_dir, "giveaways_data.json", {"next_id": 1, "giveaways": []})
        ),
        autoclean=DocumentStore(
            _repository(data_dir, "autoclean_data.json", {"next_id": 1, "rules": []})
        ),
        statistics=DocumentStore(
            _repository(data_dir, "statistics_data.json", {"next_id": 1, "channels": []})
        ),
        conversations=DocumentStore(
            _repository(
                data_dir,
                "conversations_data.json",
                {
                    "max_messages": 10,
                    "token_budget": 1500,
                    "idle_minutes": 30,
                    "sessions": {},
                },
            )
        ),
    )
