"""Suche nach aktuellen Einträgen im Audit-Log des Servers."""

from __future__ import annotations

import discord

from pixl9000.core.time import utc_now

DEFAULT_MAXIMUM_AGE_SECONDS = 15.0
AUDIT_LOG_LOOKUP_LIMIT = 8


async def find_recent_audit_entry(
    guild: discord.Guild,
    action: discord.AuditLogAction,
    target_id: int | None = None,
    maximum_age: float = DEFAULT_MAXIMUM_AGE_SECONDS,
) -> discord.AuditLogEntry | None:
    try:
        async for entry in guild.audit_logs(limit=AUDIT_LOG_LOOKUP_LIMIT, action=action):
            age = (utc_now() - entry.created_at).total_seconds()

            if age > maximum_age:
                continue

            if target_id is not None:
                entry_target_id = getattr(entry.target, "id", None)

                if entry_target_id is not None and int(entry_target_id) != int(target_id):
                    continue

            return entry

    except (discord.Forbidden, discord.HTTPException):
        return None

    return None
