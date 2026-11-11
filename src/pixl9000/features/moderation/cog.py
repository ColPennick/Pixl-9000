"""Discord-Eingang für Verwarnungen und den Serverlog."""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.core.errors import PersistenceError
from pixl9000.domain.common.text import truncate
from pixl9000.domain.moderation.cases import (
    add_warning,
    create_case,
    find_case,
    format_case_id,
    has_warning,
    remove_warning,
)
from pixl9000.domain.moderation.warnings import REMOVED_WARNING_ACTION, WARNING_ACTION
from pixl9000.features.moderation.serverlog import (
    SERVERLOG_CONFIG_KEY,
    config_path,
    get_serverlog_channel,
    send_serverlog,
)
from pixl9000.features.moderation.support import send_storage_error
from pixl9000.infrastructure.discord.embeds import make_embed
from pixl9000.infrastructure.discord.hierarchy import check_target_hierarchy
from pixl9000.infrastructure.discord.modlog import make_modlog_embed
from pixl9000.infrastructure.persistence.config_file import write_config_value

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

REMOVE_WARNING_DEFAULT = "Verwarnung aufgehoben"


class ModerationCog(commands.Cog, name="Moderation"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot
        self.store = bot.moderation_store

    @app_commands.command(name="warn", description="Verwarnt ein Mitglied.")
    @app_commands.describe(
        mitglied="Zu verwarnendes Mitglied",
        grund="Grund der Verwarnung",
    )
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    async def warn(
        self,
        interaction: discord.Interaction,
        mitglied: discord.Member,
        grund: str,
    ) -> None:
        hierarchy_error = check_target_hierarchy(interaction, mitglied)

        if hierarchy_error:
            await interaction.response.send_message(hierarchy_error, ephemeral=True)
            return

        try:
            with self.store.transaction() as data:
                case = create_case(
                    data,
                    action=WARNING_ACTION,
                    target_id=mitglied.id,
                    target_name=str(mitglied),
                    moderator_id=interaction.user.id,
                    moderator_name=str(interaction.user),
                    reason=grund,
                )
                add_warning(data, case)
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await interaction.response.send_message(
            f"{mitglied.mention} wurde verwarnt. Fall {format_case_id(case['id'])}.",
            ephemeral=True,
        )

        await send_serverlog(
            self.bot,
            interaction.guild,
            make_modlog_embed(
                case,
                "⚠️ Mitglied verwarnt",
                "warning",
                target=mitglied,
                moderator=interaction.user,
            ),
        )

        try:
            await mitglied.send(
                f"Du wurdest auf **{interaction.guild.name}** verwarnt.\n"
                f"Grund: **{grund}**\n"
                f"Fall: {format_case_id(case['id'])}"
            )
        except discord.HTTPException:
            pass

    @app_commands.command(
        name="warnings",
        description="Zeigt die Verwarnungen eines Mitglieds.",
    )
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    async def warnings(self, interaction: discord.Interaction, mitglied: discord.Member) -> None:
        warnings = self.store.data["warnings"].get(str(mitglied.id), [])

        embed = make_embed(
            f"⚠️ Verwarnungen von {mitglied.display_name}",
            color="warning",
            actor=mitglied,
            footer="Pixl-9000 • Moderationshistorie",
        )

        if not warnings:
            embed.description = "Für dieses Mitglied sind keine Verwarnungen gespeichert."
        else:
            for warning in warnings[-10:]:
                embed.add_field(
                    name=f"Fall {format_case_id(warning['case_id'])}",
                    value=(
                        f"**Grund:** {truncate(warning['reason'], 500)}\n"
                        f"**Moderator:** {warning['moderator_name']}"
                    ),
                    inline=False,
                )

        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(
        name="warn-remove",
        description="Entfernt eine Verwarnung anhand der Fallnummer.",
    )
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    async def warn_remove(
        self,
        interaction: discord.Interaction,
        fallnummer: int,
        grund: str = REMOVE_WARNING_DEFAULT,
    ) -> None:
        if not has_warning(self.store.data, fallnummer):
            await interaction.response.send_message(
                "Zu dieser Fallnummer wurde keine Verwarnung gefunden.",
                ephemeral=True,
            )
            return

        try:
            with self.store.transaction() as data:
                old_case = find_case(data, fallnummer)
                remove_warning(data, fallnummer)
                case = create_case(
                    data,
                    action=REMOVED_WARNING_ACTION,
                    target_id=old_case["target_id"] if old_case else 0,
                    target_name=old_case["target_name"] if old_case else "Unbekannt",
                    moderator_id=interaction.user.id,
                    moderator_name=str(interaction.user),
                    reason=grund,
                    details={"removed_warning_case": fallnummer},
                )
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await interaction.response.send_message(
            f"Verwarnung {format_case_id(fallnummer)} wurde entfernt.",
            ephemeral=True,
        )

        await send_serverlog(
            self.bot,
            interaction.guild,
            make_modlog_embed(
                case,
                "✅ Verwarnung entfernt",
                "success",
                moderator=interaction.user,
            ),
        )

    @app_commands.command(
        name="serverlog",
        description="Richtet den Serverlog ein oder zeigt seinen Status.",
    )
    @app_commands.describe(
        aktion="Einrichten, Status, Test oder Ausschalten",
        kanal="Zielkanal für den Serverlog",
    )
    @app_commands.choices(
        aktion=[
            app_commands.Choice(name="Einrichten", value="set"),
            app_commands.Choice(name="Status", value="status"),
            app_commands.Choice(name="Test", value="test"),
            app_commands.Choice(name="Ausschalten", value="off"),
        ]
    )
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def serverlog(
        self,
        interaction: discord.Interaction,
        aktion: app_commands.Choice[str],
        kanal: discord.TextChannel | None = None,
    ) -> None:
        if aktion.value == "set":
            await self._serverlog_set(interaction, kanal)
        elif aktion.value == "status":
            await self._serverlog_status(interaction)
        elif aktion.value == "test":
            await self._serverlog_test(interaction)
        else:
            await self._serverlog_off(interaction)

    async def _serverlog_set(
        self,
        interaction: discord.Interaction,
        kanal: discord.TextChannel | None,
    ) -> None:
        if kanal is None:
            await interaction.response.send_message(
                "Wähle zusätzlich einen Textkanal aus.",
                ephemeral=True,
            )
            return

        try:
            write_config_value(config_path(self.bot), SERVERLOG_CONFIG_KEY, kanal.id)
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await interaction.response.send_message(
            f"Serverlog wurde in {kanal.mention} aktiviert.",
            ephemeral=True,
        )

        embed = make_embed(
            "✅ Serverlog aktiviert",
            f"Ereignisse werden ab jetzt in {kanal.mention} protokolliert.",
            "success",
            interaction.user,
        )
        embed.add_field(name="Eingerichtet von", value=interaction.user.mention, inline=False)

        await send_serverlog(self.bot, interaction.guild, embed)

    async def _serverlog_status(self, interaction: discord.Interaction) -> None:
        configured_channel = get_serverlog_channel(self.bot, interaction.guild)

        embed = make_embed("📋 Serverlog-Status", color="info")
        embed.add_field(
            name="Kanal",
            value=configured_channel.mention if configured_channel else "Nicht eingerichtet",
            inline=False,
        )
        embed.add_field(
            name="Aktive Ereignisse",
            value=(
                "Mitglieder, Voice, Rollen, Nicknames, "
                "Timeouts, Nachrichten, Kanäle, Bans, "
                "Kicks und Moderationsfälle"
            ),
            inline=False,
        )

        await interaction.response.send_message(embed=embed, ephemeral=True)

    async def _serverlog_test(self, interaction: discord.Interaction) -> None:
        configured_channel = get_serverlog_channel(self.bot, interaction.guild)

        if configured_channel is None:
            await interaction.response.send_message(
                "Der Serverlog ist noch nicht eingerichtet.",
                ephemeral=True,
            )
            return

        embed = make_embed(
            "🧪 Serverlog-Test",
            "Wenn du diesen Eintrag siehst, funktioniert der Serverlog.",
            "info",
            interaction.user,
        )

        await send_serverlog(self.bot, interaction.guild, embed)

        await interaction.response.send_message(
            f"Test wurde an {configured_channel.mention} gesendet.",
            ephemeral=True,
        )

    async def _serverlog_off(self, interaction: discord.Interaction) -> None:
        old_channel = get_serverlog_channel(self.bot, interaction.guild)

        try:
            write_config_value(config_path(self.bot), SERVERLOG_CONFIG_KEY, None)
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await interaction.response.send_message(
            "Serverlog wurde ausgeschaltet.",
            ephemeral=True,
        )

        if old_channel is None:
            return

        embed = make_embed(
            "⛔ Serverlog ausgeschaltet",
            f"Ausgeschaltet von {interaction.user.mention}.",
            "danger",
            interaction.user,
        )

        try:
            await old_channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException:
            pass


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(ModerationCog(bot))
