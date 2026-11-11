"""Discord-Eingang für Kanal-Moderation: Slowmode, Sperren und Nachrichten löschen."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.features.moderation.serverlog import send_serverlog
from pixl9000.features.moderation.support import record_case_or_report, respond
from pixl9000.infrastructure.discord.modlog import make_modlog_embed

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

BULK_DELETE_FORGET_SECONDS = 5


class ModerationChannelsCog(commands.Cog, name="ModerationChannels"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot

    @app_commands.command(name="slowmode", description="Ändert den Slowmode des aktuellen Kanals.")
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.checks.has_permissions(manage_channels=True)
    async def slowmode(
        self,
        interaction: discord.Interaction,
        sekunden: app_commands.Range[int, 0, 21600],
        grund: str = "Slowmode geändert",
    ) -> None:
        channel = interaction.channel

        if not isinstance(channel, discord.TextChannel):
            await respond(interaction, "Der Befehl funktioniert nur in Textkanälen.")
            return

        old_delay = channel.slowmode_delay
        self.bot.internal_actions.remember("channel_update", channel.id)

        try:
            await channel.edit(
                slowmode_delay=sekunden,
                reason=f"{grund} | Moderator: {interaction.user}",
            )
        except discord.Forbidden:
            await respond(interaction, "Ich darf den Slowmode nicht ändern.")
            return

        case = await record_case_or_report(
            interaction,
            self.bot.moderation_store,
            action="Slowmode geändert",
            target_id=channel.id,
            target_name=f"#{channel.name}",
            moderator_id=interaction.user.id,
            moderator_name=str(interaction.user),
            reason=grund,
            details={"before": old_delay, "after": sekunden},
        )

        if case is None:
            return

        await respond(
            interaction,
            f"Slowmode in {channel.mention}: **{sekunden} Sekunden**.",
        )

        embed = make_modlog_embed(
            case,
            "🐌 Slowmode geändert",
            "warning",
            moderator=interaction.user,
        )
        embed.description = channel.mention

        await send_serverlog(self.bot, interaction.guild, embed)

    @app_commands.command(name="lock", description="Sperrt den aktuellen Textkanal.")
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.checks.has_permissions(manage_channels=True)
    async def lock(self, interaction: discord.Interaction, grund: str = "Kanal gesperrt") -> None:
        await self._set_lock(interaction, True, grund)

    @app_commands.command(name="unlock", description="Entsperrt den aktuellen Textkanal.")
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.checks.has_permissions(manage_channels=True)
    async def unlock(
        self,
        interaction: discord.Interaction,
        grund: str = "Kanal entsperrt",
    ) -> None:
        await self._set_lock(interaction, False, grund)

    async def _set_lock(self, interaction: discord.Interaction, locked: bool, reason: str) -> None:
        channel = interaction.channel

        if not isinstance(channel, discord.TextChannel):
            await respond(interaction, "Der Befehl funktioniert nur in Textkanälen.")
            return

        default_role = interaction.guild.default_role
        overwrite = channel.overwrites_for(default_role)
        overwrite.send_messages = False if locked else None

        self.bot.internal_actions.remember("channel_update", channel.id)

        try:
            await channel.set_permissions(
                default_role,
                overwrite=overwrite,
                reason=f"{reason} | Moderator: {interaction.user}",
            )
        except discord.Forbidden:
            await respond(interaction, "Ich darf die Kanalberechtigungen nicht ändern.")
            return

        case = await record_case_or_report(
            interaction,
            self.bot.moderation_store,
            action="Kanal gesperrt" if locked else "Kanal entsperrt",
            target_id=channel.id,
            target_name=f"#{channel.name}",
            moderator_id=interaction.user.id,
            moderator_name=str(interaction.user),
            reason=reason,
        )

        if case is None:
            return

        verb = "gesperrt" if locked else "entsperrt"
        await respond(interaction, f"{channel.mention} wurde {verb}.")

        embed = make_modlog_embed(
            case,
            "🔒 Kanal gesperrt" if locked else "🔓 Kanal entsperrt",
            "danger" if locked else "success",
            moderator=interaction.user,
        )
        embed.description = channel.mention

        await send_serverlog(self.bot, interaction.guild, embed)

    @app_commands.command(name="clear", description="Löscht Nachrichten im aktuellen Kanal.")
    @app_commands.describe(anzahl="Anzahl der zu löschenden Nachrichten")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    async def clear(self, interaction: discord.Interaction, anzahl: int) -> None:
        if interaction.guild is None:
            await respond(interaction, "Der Befehl funktioniert nur auf einem Server.")
            return

        if anzahl < 1 or anzahl > 100:
            await respond(interaction, "Die Anzahl muss zwischen 1 und 100 liegen.")
            return

        channel = interaction.channel

        if channel is None or not hasattr(channel, "purge"):
            await respond(interaction, "In diesem Kanal können keine Nachrichten gelöscht werden.")
            return

        await interaction.response.defer(ephemeral=True)

        recent_messages = [message async for message in channel.history(limit=anzahl)]
        self.bot.bulk_delete_message_ids.update(message.id for message in recent_messages)

        try:
            deleted_messages = await channel.purge(limit=anzahl)
        except discord.Forbidden:
            await respond(interaction, "Discord verweigert mir das Löschen.")
            return
        finally:
            asyncio.create_task(self._forget_bulk_delete_ids(recent_messages))

        count = len(deleted_messages)

        case = await record_case_or_report(
            interaction,
            self.bot.moderation_store,
            action="Nachrichten gelöscht",
            target_id=channel.id,
            target_name=f"#{channel.name}",
            moderator_id=interaction.user.id,
            moderator_name=str(interaction.user),
            reason=f"{count} Nachrichten bereinigt",
            details={"count": count, "channel_id": channel.id},
        )

        if case is None:
            return

        await respond(interaction, f"{count} Nachrichten gelöscht.")

        embed = make_modlog_embed(
            case,
            "🧹 Nachrichten bereinigt",
            "warning",
            moderator=interaction.user,
        )
        embed.description = f"In {channel.mention} wurden **{count}** Nachrichten gelöscht."

        await send_serverlog(self.bot, interaction.guild, embed)

    async def _forget_bulk_delete_ids(self, messages: list[discord.Message]) -> None:
        await asyncio.sleep(BULK_DELETE_FORGET_SECONDS)

        for message in messages:
            self.bot.bulk_delete_message_ids.discard(message.id)


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(ModerationChannelsCog(bot))
