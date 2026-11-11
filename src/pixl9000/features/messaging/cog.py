"""Nachrichten und Embeds als Pixl-9000 senden."""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.core.errors import ValidationError
from pixl9000.core.time import utc_now
from pixl9000.domain.common.colors import parse_hex_color
from pixl9000.domain.common.text import truncate
from pixl9000.infrastructure.discord.responses import respond

if TYPE_CHECKING:
    from pixl9000.application import PixlBot


class MessagingCog(commands.Cog, name="Messaging"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot

    @app_commands.command(name="say", description="Sendet eine Nachricht als Pixl-9000.")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    async def say(
        self,
        interaction: discord.Interaction,
        text: str,
        kanal: discord.TextChannel | None = None,
    ) -> None:
        target = kanal or interaction.channel

        if not isinstance(target, discord.TextChannel):
            await respond(interaction, "Wähle einen Textkanal aus.")
            return

        await target.send(text, allowed_mentions=discord.AllowedMentions.none())
        await respond(interaction, f"Nachricht wurde in {target.mention} gesendet.")

    @app_commands.command(name="embed-send", description="Sendet ein formatiertes Embed.")
    @app_commands.describe(
        titel="Überschrift",
        text="Inhalt",
        farbe="Hexwert oder Farbname",
        kanal="Zielkanal",
        bild="Optionale Bild-URL",
        thumbnail="Optionale Thumbnail-URL",
    )
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    async def embed_send(
        self,
        interaction: discord.Interaction,
        titel: str,
        text: str,
        farbe: str = "blau",
        kanal: discord.TextChannel | None = None,
        bild: str | None = None,
        thumbnail: str | None = None,
    ) -> None:
        try:
            color_value = parse_hex_color(farbe)
        except ValidationError as error:
            await respond(interaction, str(error))
            return

        target = kanal or interaction.channel

        if not isinstance(target, discord.TextChannel):
            await respond(interaction, "Wähle einen Textkanal aus.")
            return

        embed = discord.Embed(
            title=truncate(titel, 256),
            description=truncate(text, 4000),
            color=color_value,
            timestamp=utc_now(),
        )
        embed.set_footer(text="Pixl-9000")

        if bild:
            embed.set_image(url=bild)

        if thumbnail:
            embed.set_thumbnail(url=thumbnail)

        try:
            await target.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException as error:
            await respond(
                interaction,
                "Das Embed konnte nicht gesendet werden. Prüfe insbesondere die Bild-URLs.\n"
                f"`{type(error).__name__}: {error}`",
            )
            return

        await respond(interaction, f"Embed wurde in {target.mention} gesendet.")


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(MessagingCog(bot))
