"""Begrüßungs- und Abschiedsnachrichten des Welcome-Systems."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import discord

from pixl9000.infrastructure.discord.embeds import make_embed
from pixl9000.infrastructure.discord.templates import render_message

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

log = logging.getLogger("pixl9000.welcome")


def configured_welcome_channel(bot: PixlBot, guild: discord.Guild) -> discord.TextChannel | None:
    channel_id = bot.bot_data_store.data["welcome"].get("channel_id")

    if not channel_id:
        return None

    try:
        channel_id = int(channel_id)
    except (TypeError, ValueError):
        return None

    channel = guild.get_channel(channel_id)

    return channel if isinstance(channel, discord.TextChannel) else None


async def send_greeting(bot: PixlBot, member: discord.Member) -> None:
    settings = bot.bot_data_store.data["welcome"]

    if not settings.get("enabled"):
        return

    channel = configured_welcome_channel(bot, member.guild)

    if channel is None:
        return

    text = render_message(settings.get("message", ""), member, channel, member.guild)

    embed = make_embed("👋 Willkommen!", text, "success", member, footer="Pixl-9000 • Willkommen")
    embed.set_thumbnail(url=member.display_avatar.url)

    try:
        await channel.send(
            embed=embed,
            allowed_mentions=discord.AllowedMentions(users=True, roles=False, everyone=False),
        )
    except discord.HTTPException as error:
        log.warning("Begrüßung konnte nicht gesendet werden: %s", error)


async def send_goodbye(bot: PixlBot, member: discord.Member) -> None:
    settings = bot.bot_data_store.data["welcome"]

    if not settings.get("goodbye_enabled"):
        return

    channel = configured_welcome_channel(bot, member.guild)

    if channel is None:
        return

    text = render_message(settings.get("goodbye_message", ""), member, channel, member.guild)

    embed = make_embed("👋 Mitglied verlassen", text, "neutral", member, footer="Pixl-9000 • Verabschiedung")
    embed.set_thumbnail(url=member.display_avatar.url)

    try:
        await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
    except discord.HTTPException as error:
        log.warning("Verabschiedung konnte nicht gesendet werden: %s", error)
