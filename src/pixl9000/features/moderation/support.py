"""Gemeinsame Helfer für die Moderations-Cogs."""

from __future__ import annotations

import logging
from typing import Any

import discord

from pixl9000.core.errors import PersistenceError
from pixl9000.domain.moderation.cases import create_case
from pixl9000.infrastructure.discord.responses import respond, send_storage_error
from pixl9000.infrastructure.persistence.moderation_store import ModerationStore

__all__ = [
    "record_case_or_report",
    "record_case_quietly",
    "respond",
    "send_storage_error",
]

log = logging.getLogger("pixl9000.moderation")


async def record_case_or_report(
    interaction: discord.Interaction,
    store: ModerationStore,
    **fields: Any,
) -> dict[str, Any] | None:
    try:
        with store.transaction() as data:
            return create_case(data, **fields)
    except PersistenceError as error:
        await send_storage_error(interaction, error)
        return None


def record_case_quietly(store: ModerationStore, **fields: Any) -> dict[str, Any] | None:
    """Speichert einen Fall ohne Interaktion, z. B. für externe Audit-Log-Ereignisse."""
    try:
        with store.transaction() as data:
            return create_case(data, **fields)
    except PersistenceError as error:
        log.error("Moderationsfall konnte nicht gespeichert werden: %s", error)
        return None
