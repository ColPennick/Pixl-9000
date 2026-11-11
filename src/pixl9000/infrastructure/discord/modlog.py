"""Modlog-Embeds für Moderationsfälle."""

from __future__ import annotations

from typing import Any

import discord

from pixl9000.domain.common.text import truncate
from pixl9000.domain.moderation.cases import format_case_id
from pixl9000.infrastructure.discord.embeds import make_embed


def make_modlog_embed(
    case: dict[str, Any],
    title: str,
    color: str,
    *,
    target: discord.abc.User | None = None,
    moderator: discord.abc.User | None = None,
) -> discord.Embed:
    embed = make_embed(
        title,
        color=color,
        actor=target,
        footer=f"Pixl-9000 • Modlog • Fall {format_case_id(case['id'])}",
    )

    if target is not None:
        target_value = f"{target.mention}\n`{target.id}`"
    else:
        target_value = f"{case['target_name']}\n`{case['target_id']}`"

    if moderator is not None:
        moderator_value = f"{moderator.mention}\n`{moderator.id}`"
    else:
        moderator_value = f"{case['moderator_name']}\n`{case['moderator_id'] or 'Unbekannt'}`"

    embed.add_field(name="Betroffener Benutzer", value=target_value, inline=True)
    embed.add_field(name="Moderator", value=moderator_value, inline=True)
    embed.add_field(name="Grund", value=truncate(case["reason"]), inline=False)

    return embed
