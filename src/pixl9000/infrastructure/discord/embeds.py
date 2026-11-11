"""Zentrale Erstellung einheitlicher Embeds."""

from typing import Any

import discord

from pixl9000.core.time import utc_now

COLORS = {
    "success": 0x2ECC71,
    "info": 0x5865F2,
    "warning": 0xF1C40F,
    "danger": 0xED4245,
    "neutral": 0x95A5A6,
    "voice": 0x9B59B6,
    "moderation": 0xE67E22,
}


def make_embed(
    title: str,
    description: str | None = None,
    color: str = "info",
    actor: Any = None,
    footer: str = "Pixl-9000 • Serverlog",
) -> discord.Embed:
    embed = discord.Embed(
        title=title,
        description=description,
        color=COLORS.get(color, COLORS["info"]),
        timestamp=utc_now(),
    )

    if actor is not None:
        display_avatar = getattr(actor, "display_avatar", None)
        embed.set_author(
            name=getattr(actor, "display_name", str(actor)),
            icon_url=getattr(display_avatar, "url", None),
        )

    embed.set_footer(text=footer)

    return embed
