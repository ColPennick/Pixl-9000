"""Systemstatus und Befehlsübersicht."""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.core.time import utc_now
from pixl9000.domain.common.uptime import format_uptime
from pixl9000.features.moderation.serverlog import get_serverlog_channel
from pixl9000.infrastructure.discord.embeds import make_embed
from pixl9000.infrastructure.discord.responses import respond

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

GUILD_ONLY_MESSAGE = "Dieser Befehl funktioniert nur auf einem Server."


class StatusCog(commands.Cog, name="Status"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot

    @app_commands.command(name="bot-status", description="Zeigt den Status von Pixl-9000.")
    async def status_command(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild

        if guild is None:
            await respond(interaction, GUILD_ONLY_MESSAGE)
            return

        latency_ms = round(self.bot.latency * 1000)
        log_channel = get_serverlog_channel(self.bot, guild)
        uptime = format_uptime(utc_now() - self.bot.started_at)

        embed = make_embed(
            "🤖 Pixl-9000 Status",
            color="success",
            actor=self.bot.user,
            footer="Pixl-9000 • Systemstatus",
        )
        embed.add_field(name="Discord", value="Verbunden", inline=True)
        embed.add_field(name="Latenz", value=f"{latency_ms} ms", inline=True)
        embed.add_field(name="Laufzeit", value=uptime, inline=False)
        embed.add_field(name="LLM-Modell", value=self.bot.settings.model, inline=False)
        embed.add_field(
            name="Serverlog",
            value=log_channel.mention if log_channel else "Nicht eingerichtet",
            inline=True,
        )
        embed.add_field(
            name="Moderationsfälle",
            value=str(len(self.bot.moderation_store.data["cases"])),
            inline=True,
        )
        embed.add_field(
            name="Custom Commands",
            value=str(len(self.bot.bot_data_store.data["custom_commands"])),
            inline=True,
        )
        embed.add_field(
            name="Offene Erinnerungen",
            value=str(len(self.bot.bot_data_store.data["reminders"])),
            inline=True,
        )

        await interaction.response.send_message(embed=embed, ephemeral=True)

async def setup(bot: PixlBot) -> None:
    await bot.add_cog(StatusCog(bot))
