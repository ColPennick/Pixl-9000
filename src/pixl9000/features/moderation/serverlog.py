"""Serverlog-Kanal aus config.json lesen und Einträge senden."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

import discord

from pixl9000.core.errors import PersistenceError
from pixl9000.core.settings import CONFIG_FILE_NAME
from pixl9000.infrastructure.persistence.config_file import read_config_value

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

SERVERLOG_CONFIG_KEY = "serverlog_channel_id"

log = logging.getLogger("pixl9000.serverlog")


def config_path(bot: PixlBot) -> Path:
    return bot.settings.data_dir / CONFIG_FILE_NAME


def get_serverlog_channel(bot: PixlBot, guild: discord.Guild) -> discord.TextChannel | None:
    try:
        channel_id = read_config_value(config_path(bot), SERVERLOG_CONFIG_KEY)
    except PersistenceError as error:
        log.error("Serverlog-Einstellung konnte nicht gelesen werden: %s", error)
        return None

    if not channel_id:
        return None

    try:
        channel_id = int(channel_id)
    except (TypeError, ValueError):
        return None

    channel = guild.get_channel(channel_id)

    return channel if isinstance(channel, discord.TextChannel) else None


async def send_serverlog(bot: PixlBot, guild: discord.Guild, embed: discord.Embed) -> None:
    if guild.id != bot.settings.discord_server_id:
        log.warning(
            "Serverlog-Eintrag verworfen: Server %s ist nicht die konfigurierte Server-ID %s.",
            guild.id,
            bot.settings.discord_server_id,
        )
        return

    channel = get_serverlog_channel(bot, guild)

    if channel is None:
        log.warning("Serverlog-Eintrag verworfen: kein gültiger Serverlog-Kanal konfiguriert.")
        return

    try:
        await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
    except discord.HTTPException as error:
        log.warning("Serverlog konnte nicht gesendet werden: %s", error)
        return

    log.info("Serverlog: %s", _embed_summary(embed))


def _embed_summary(embed: discord.Embed) -> str:
    parts = [embed.title or "", embed.description or ""]
    parts += [f"{field.name}: {field.value}" for field in embed.fields]
    return " | ".join(part.replace("\n", " ") for part in parts if part)
