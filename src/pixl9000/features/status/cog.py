"""Systemstatus und Befehlsübersicht."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.core.time import utc_now
from pixl9000.domain.chat.ai_status import (
    AiState,
    classify,
    model_loaded,
    models_url,
)
from pixl9000.domain.common.uptime import format_uptime
from pixl9000.features.moderation.serverlog import get_serverlog_channel
from pixl9000.infrastructure.discord.embeds import make_embed
from pixl9000.infrastructure.discord.jobs import BackgroundJob
from pixl9000.infrastructure.discord.responses import respond
from pixl9000.infrastructure.llm.lm_studio import LlmHttpError, fetch_models

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

GUILD_ONLY_MESSAGE = "Dieser Befehl funktioniert nur auf einem Server."
PRESENCE_INTERVAL_SECONDS = 60
PRESENCE_TIMEOUT_SECONDS = 5
log = logging.getLogger("pixl9000.status")


class StatusCog(commands.Cog, name="Status"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot
        self._presence_job = BackgroundJob(
            "ai-presence",
            PRESENCE_INTERVAL_SECONDS,
            self._update_presence,
            self.bot.wait_until_ready,
        )

    async def cog_load(self) -> None:
        self._presence_job.start()

    def cog_unload(self) -> None:
        self._presence_job.stop()

    async def _current_ai_state(self) -> AiState:
        settings = self.bot.settings
        busy = self.bot.ai_presence.busy

        try:
            data = await fetch_models(models_url(settings.lm_studio_url), PRESENCE_TIMEOUT_SECONDS)
        except (aiohttp.ClientError, LlmHttpError, TimeoutError, ValueError) as error:
            log.debug("LM Studio ist für den Status nicht erreichbar: %s", error)
            return classify(reachable=False, loaded=False, busy=busy)

        return classify(reachable=True, loaded=model_loaded(data, settings.model), busy=busy)

    async def _update_presence(self) -> None:
        await self.bot.ai_presence.set_state(await self._current_ai_state())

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
