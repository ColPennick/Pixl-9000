"""Discord-Eingang für das Welcome-System."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.core.errors import PersistenceError
from pixl9000.domain.common.text import truncate
from pixl9000.features.welcome.messages import configured_welcome_channel, send_greeting
from pixl9000.infrastructure.discord.embeds import make_embed
from pixl9000.infrastructure.discord.hierarchy import check_role_hierarchy
from pixl9000.infrastructure.discord.responses import respond, send_storage_error
from pixl9000.infrastructure.discord.templates import render_message

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

AUTO_ROLE_REASON = "Automatische Rolle durch Pixl-9000"

log = logging.getLogger("pixl9000.welcome")

WELCOME_ACTIONS = [
    app_commands.Choice(name="Begrüßung aktivieren", value="on"),
    app_commands.Choice(name="Begrüßung deaktivieren", value="off"),
    app_commands.Choice(name="Begrüßungstext setzen", value="message"),
    app_commands.Choice(name="Abschied aktivieren", value="goodbye-on"),
    app_commands.Choice(name="Abschied deaktivieren", value="goodbye-off"),
    app_commands.Choice(name="Abschiedstext setzen", value="goodbye-message"),
    app_commands.Choice(name="Automatische Rolle setzen", value="role"),
    app_commands.Choice(name="Automatische Rolle entfernen", value="role-off"),
    app_commands.Choice(name="Status anzeigen", value="status"),
    app_commands.Choice(name="Begrüßung testen", value="test"),
]


class WelcomeCog(commands.Cog, name="Welcome"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot

    @property
    def _settings(self) -> dict[str, Any]:
        return self.bot.bot_data_store.data["welcome"]

    @app_commands.command(name="welcome", description="Konfiguriert Begrüßung, Abschied und Auto-Rolle.")
    @app_commands.describe(
        aktion="Was soll geändert werden?",
        kanal="Kanal für Begrüßungen und Abschiede",
        text="Nachrichtentext (Platzhalter: {mention}, {user}, {server}, {member_count} u. a.)",
        rolle="Rolle, die neuen Mitgliedern automatisch gegeben wird",
    )
    @app_commands.choices(aktion=WELCOME_ACTIONS)
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def welcome(
        self,
        interaction: discord.Interaction,
        aktion: app_commands.Choice[str],
        kanal: discord.TextChannel | None = None,
        text: str | None = None,
        rolle: discord.Role | None = None,
    ) -> None:
        guild = interaction.guild

        if guild is None:
            await respond(interaction, "Dieser Befehl funktioniert nur auf einem Server.")
            return

        match aktion.value:
            case "on":
                target = kanal or configured_welcome_channel(self.bot, guild)
                if target is None:
                    await respond(interaction, "Wähle einen Textkanal aus.")
                    return
                await self._save(
                    interaction,
                    {"enabled": True, "channel_id": target.id},
                    f"Begrüßung wurde in {target.mention} aktiviert.",
                )

            case "off":
                await self._save(interaction, {"enabled": False}, "Begrüßung wurde ausgeschaltet.")

            case "message":
                if not text:
                    await respond(interaction, "Gib zusätzlich einen Nachrichtentext an.")
                    return
                await self._save(interaction, {"message": text}, "Begrüßungstext wurde gespeichert.")

            case "goodbye-on":
                target = kanal or configured_welcome_channel(self.bot, guild)
                if target is None:
                    await respond(interaction, "Wähle einen Textkanal aus.")
                    return
                await self._save(
                    interaction,
                    {"goodbye_enabled": True, "channel_id": target.id},
                    f"Abschiedsnachrichten wurden in {target.mention} aktiviert.",
                )

            case "goodbye-off":
                await self._save(
                    interaction,
                    {"goodbye_enabled": False},
                    "Abschiedsnachrichten wurden ausgeschaltet.",
                )

            case "goodbye-message":
                if not text:
                    await respond(interaction, "Gib zusätzlich einen Nachrichtentext an.")
                    return
                await self._save(
                    interaction,
                    {"goodbye_message": text},
                    "Abschiedstext wurde gespeichert.",
                )

            case "role":
                if rolle is None:
                    await respond(interaction, "Wähle zusätzlich eine Rolle aus.")
                    return
                hierarchy_error = check_role_hierarchy(interaction, rolle)
                if hierarchy_error:
                    await respond(interaction, hierarchy_error)
                    return
                await self._save(
                    interaction,
                    {"auto_role_id": rolle.id},
                    f"{rolle.mention} wird neuen Mitgliedern automatisch gegeben.",
                )

            case "role-off":
                await self._save(
                    interaction,
                    {"auto_role_id": None},
                    "Automatische Rolle wurde entfernt.",
                )

            case "status":
                await self._send_status(interaction, guild)

            case "test":
                await self._send_test(interaction, guild)

    async def _save(self, interaction: discord.Interaction, changes: dict[str, Any], message: str) -> None:
        try:
            with self.bot.bot_data_store.transaction() as data:
                data["welcome"].update(changes)
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(interaction, message)

    async def _send_status(self, interaction: discord.Interaction, guild: discord.Guild) -> None:
        settings = self._settings
        channel = configured_welcome_channel(self.bot, guild)
        role_id = settings.get("auto_role_id")
        role = guild.get_role(int(role_id)) if role_id else None

        embed = make_embed("👋 Welcome-System", color="info", footer="Pixl-9000 • Welcome")
        embed.add_field(name="Begrüßung", value="Aktiv" if settings.get("enabled") else "Aus", inline=True)
        embed.add_field(
            name="Abschied",
            value="Aktiv" if settings.get("goodbye_enabled") else "Aus",
            inline=True,
        )
        embed.add_field(name="Kanal", value=channel.mention if channel else "Nicht gesetzt", inline=False)
        embed.add_field(
            name="Automatische Rolle",
            value=role.mention if role else "Nicht gesetzt",
            inline=False,
        )
        embed.add_field(name="Begrüßungstext", value=truncate(settings.get("message"), 1000), inline=False)
        embed.add_field(
            name="Abschiedstext",
            value=truncate(settings.get("goodbye_message"), 1000),
            inline=False,
        )
        embed.add_field(
            name="Variablen",
            value=(
                "`{mention}` `{user}` `{display_name}` `{user_id}` `{channel}` "
                "`{channel_name}` `{server}` `{server_id}` `{member_count}`"
            ),
            inline=False,
        )

        await interaction.response.send_message(embed=embed, ephemeral=True)

    async def _send_test(self, interaction: discord.Interaction, guild: discord.Guild) -> None:
        channel = configured_welcome_channel(self.bot, guild)

        if channel is None:
            await respond(interaction, "Es ist noch kein Welcome-Kanal eingerichtet.")
            return

        text = render_message(self._settings.get("message", ""), interaction.user, channel, guild)

        embed = make_embed("👋 Willkommen!", text, "success", interaction.user, footer="Pixl-9000 • Welcome-Test")
        embed.set_thumbnail(url=interaction.user.display_avatar.url)

        try:
            await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException as error:
            await respond(interaction, f"Der Test konnte nicht gesendet werden.\n`{type(error).__name__}: {error}`")
            return

        await respond(interaction, f"Welcome-Test wurde in {channel.mention} gesendet.")

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        role_id = self._settings.get("auto_role_id")

        if role_id:
            role = member.guild.get_role(int(role_id))

            if role is not None:
                self.bot.internal_actions.remember("member_role", member.id)
                try:
                    await member.add_roles(role, reason=AUTO_ROLE_REASON)
                except discord.HTTPException as error:
                    log.warning("Automatische Rolle konnte nicht vergeben werden: %s", error)

        await send_greeting(self.bot, member)


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(WelcomeCog(bot))
