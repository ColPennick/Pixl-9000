"""Discord-Eingang für temporäre Voice-Kanäle."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.core.errors import NotFoundError, PersistenceError, ValidationError
from pixl9000.core.time import utc_now
from pixl9000.domain.temporary_voice.rules import (
    configure,
    find_channel,
    forget_channel,
    owned_channel,
    register_channel,
    stale_channel_ids,
    transfer_owner,
    validate_limit,
    validate_name,
)
from pixl9000.infrastructure.discord.jobs import BackgroundJob
from pixl9000.infrastructure.discord.responses import respond, send_storage_error

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

CLEANUP_INTERVAL_SECONDS = 60
log = logging.getLogger("pixl9000.temp_voice")


class TempVoiceCog(commands.Cog, name="TempVoice"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot
        self._create_lock = asyncio.Lock()
        self._cleanup = BackgroundJob(
            "temp-voice-cleanup",
            CLEANUP_INTERVAL_SECONDS,
            self._cleanup_once,
            self.bot.wait_until_ready,
        )

    async def cog_load(self) -> None:
        self._cleanup.start()

    def cog_unload(self) -> None:
        self._cleanup.stop()

    @property
    def _data(self) -> dict:
        return self.bot.stores.temp_voice.data

    @app_commands.command(name="tempvoice-setup", description="Richtet die Erstellung temporärer Voice-Kanäle ein.")
    @app_commands.describe(
        erstellkanal="Voice-Kanal, den Mitglieder betreten, um einen eigenen Kanal zu erhalten",
        kategorie="Kategorie für neue Kanäle",
        standard_limit="Standard-Nutzerlimit (0 = unbegrenzt)",
    )
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.checks.has_permissions(manage_channels=True)
    async def tempvoice_setup(
        self,
        interaction: discord.Interaction,
        erstellkanal: discord.VoiceChannel,
        kategorie: discord.CategoryChannel | None = None,
        standard_limit: int = 0,
    ) -> None:
        try:
            validate_limit(standard_limit)
            with self.bot.stores.temp_voice.transaction() as data:
                configure(
                    data,
                    creator_channel_id=erstellkanal.id,
                    category_id=kategorie.id if kategorie else None,
                    default_limit=standard_limit,
                )
        except ValidationError as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(interaction, f"Mitglieder können jetzt über {erstellkanal.mention} eigene Kanäle erhalten.")

    @app_commands.command(name="tempvoice-off", description="Schaltet die Erstellung temporärer Voice-Kanäle aus.")
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.checks.has_permissions(manage_channels=True)
    async def tempvoice_off(self, interaction: discord.Interaction) -> None:
        try:
            with self.bot.stores.temp_voice.transaction() as data:
                configure(
                    data,
                    creator_channel_id=None,
                    category_id=data["category_id"],
                    default_limit=data["default_limit"],
                )
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(interaction, "Die Erstellung temporärer Voice-Kanäle ist ausgeschaltet. Bestehende Kanäle bleiben erhalten.")

    @app_commands.command(name="voice-name", description="Benennt deinen temporären Voice-Kanal um.")
    @app_commands.describe(name="Neuer Name")
    async def voice_name(self, interaction: discord.Interaction, name: str) -> None:
        await self._owner_edit(interaction, lambda channel: channel.edit(name=validate_name(name)), "Der Kanal wurde umbenannt.")

    @app_commands.command(name="voice-limit", description="Setzt das Nutzerlimit deines Kanals.")
    @app_commands.describe(limit="Anzahl (0 = unbegrenzt)")
    async def voice_limit(self, interaction: discord.Interaction, limit: int) -> None:
        await self._owner_edit(
            interaction,
            lambda channel: channel.edit(user_limit=validate_limit(limit)),
            f"Das Nutzerlimit wurde auf {limit or 'unbegrenzt'} gesetzt.",
        )

    @app_commands.command(name="voice-lock", description="Sperrt deinen Kanal für neue Mitglieder.")
    async def voice_lock(self, interaction: discord.Interaction) -> None:
        await self._owner_edit(
            interaction,
            lambda channel: channel.set_permissions(channel.guild.default_role, connect=False),
            "Der Kanal ist gesperrt.",
        )

    @app_commands.command(name="voice-unlock", description="Entsperrt deinen Kanal.")
    async def voice_unlock(self, interaction: discord.Interaction) -> None:
        await self._owner_edit(
            interaction,
            lambda channel: channel.set_permissions(channel.guild.default_role, connect=None),
            "Der Kanal ist wieder offen.",
        )

    @app_commands.command(name="voice-hide", description="Macht deinen Kanal unsichtbar.")
    async def voice_hide(self, interaction: discord.Interaction) -> None:
        await self._owner_edit(
            interaction,
            lambda channel: channel.set_permissions(channel.guild.default_role, view_channel=False),
            "Der Kanal ist jetzt versteckt.",
        )

    @app_commands.command(name="voice-show", description="Macht deinen Kanal wieder sichtbar.")
    async def voice_show(self, interaction: discord.Interaction) -> None:
        await self._owner_edit(
            interaction,
            lambda channel: channel.set_permissions(channel.guild.default_role, view_channel=None),
            "Der Kanal ist wieder sichtbar.",
        )

    @app_commands.command(name="voice-kick", description="Wirft ein Mitglied aus deinem Kanal.")
    @app_commands.describe(mitglied="Mitglied, das den Kanal verlassen muss")
    async def voice_kick(self, interaction: discord.Interaction, mitglied: discord.Member) -> None:
        current = await self._owned_channel_for(interaction)

        if current is None:
            return

        if mitglied.voice is None or mitglied.voice.channel != current:
            await respond(interaction, "Dieses Mitglied ist nicht in deinem Kanal.")
            return

        try:
            await mitglied.move_to(None, reason=f"Voice-Kanal: Entfernt durch {interaction.user}")
        except discord.HTTPException as error:
            log.warning("Mitglied konnte nicht entfernt werden: %s", error)
            await respond(interaction, "Discord hat die Aktion abgelehnt. Versuche es später erneut.")
            return

        await respond(interaction, f"{mitglied.mention} wurde aus dem Kanal entfernt.")

    @app_commands.command(name="voice-transfer", description="Überträgt den Besitz deines Kanals.")
    @app_commands.describe(mitglied="Neuer Eigentümer, der im Kanal sein muss")
    async def voice_transfer(self, interaction: discord.Interaction, mitglied: discord.Member) -> None:
        guild = interaction.guild
        current = _current_voice_channel(interaction)

        if guild is None or current is None:
            await respond(interaction, "Du musst in deinem temporären Kanal sein.")
            return

        if mitglied.voice is None or mitglied.voice.channel != current:
            await respond(interaction, "Das neue Mitglied muss sich im selben Kanal befinden.")
            return

        try:
            with self.bot.stores.temp_voice.transaction() as data:
                record = find_channel(data, current.id)
                if record is None or int(record["owner_id"]) != interaction.user.id:
                    raise NotFoundError("Nur der Eigentümer kann den Besitz übertragen.")
                transfer_owner(data, current.id, mitglied.id)
        except (NotFoundError, ValidationError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await current.set_permissions(interaction.user, overwrite=None)
        await current.set_permissions(mitglied, manage_channels=True, reason="Voice-Eigentum übertragen")
        await respond(interaction, f"{mitglied.mention} ist jetzt Eigentümer des Kanals.")

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        if after.channel is not None and after.channel.id == self._data["creator_channel_id"]:
            await self._create_for(member, after.channel)

        if before.channel is not None and before.channel != after.channel:
            await self._delete_if_empty(before.channel)

    async def _create_for(self, member: discord.Member, creator: discord.VoiceChannel) -> None:
        async with self._create_lock:
            existing = owned_channel(self._data, member.id)

            if existing is not None:
                channel = member.guild.get_channel(int(existing["channel_id"]))
                if isinstance(channel, discord.VoiceChannel):
                    await _move(member, channel)
                    return

            category = creator.guild.get_channel(self._data["category_id"]) if self._data["category_id"] else None
            limit = int(self._data["default_limit"])

            try:
                channel = await member.guild.create_voice_channel(
                    name=f"{member.display_name[:80]}s Kanal",
                    category=category if isinstance(category, discord.CategoryChannel) else creator.category,
                    user_limit=limit or None,
                    overwrites={
                        member: discord.PermissionOverwrite(manage_channels=True, move_members=True),
                    },
                    reason=f"Temporärer Voice-Kanal für {member}",
                )
            except discord.HTTPException as error:
                log.warning("Temporärer Voice-Kanal konnte nicht erstellt werden: %s", error)
                return

            try:
                with self.bot.stores.temp_voice.transaction() as data:
                    register_channel(
                        data,
                        channel_id=channel.id,
                        owner_id=member.id,
                        created_at=utc_now().isoformat(),
                    )
            except (ValidationError, PersistenceError) as error:
                log.error("Voice-Kanal konnte nicht gespeichert werden: %s", error)
                await channel.delete(reason="Speichern fehlgeschlagen")
                return

        await _move(member, channel)

    async def _delete_if_empty(self, channel: discord.VoiceChannel) -> None:
        if find_channel(self._data, channel.id) is None or channel.members:
            return

        await self._remove_channel(channel)

    async def _remove_channel(self, channel: discord.VoiceChannel) -> None:
        try:
            with self.bot.stores.temp_voice.transaction() as data:
                forget_channel(data, channel.id)
        except PersistenceError as error:
            log.error("Voice-Kanal konnte nicht aus dem Speicher entfernt werden: %s", error)
            return

        try:
            await channel.delete(reason="Temporärer Voice-Kanal ist leer")
        except discord.HTTPException as error:
            log.warning("Temporärer Voice-Kanal konnte nicht gelöscht werden: %s", error)

    async def _cleanup_once(self) -> None:
        guild = self.bot.get_guild(self.bot.settings.discord_server_id)

        if guild is None:
            return

        records = self._data["channels"]
        existing = {channel.id for channel in guild.voice_channels}

        stale = stale_channel_ids(self._data, existing)

        if stale:
            with self.bot.stores.temp_voice.transaction() as data:
                for channel_id in stale:
                    forget_channel(data, channel_id)

        for record in list(records):
            channel = guild.get_channel(int(record["channel_id"]))
            if isinstance(channel, discord.VoiceChannel) and not channel.members:
                await self._remove_channel(channel)

    async def _owned_channel_for(self, interaction: discord.Interaction) -> discord.VoiceChannel | None:
        current = _current_voice_channel(interaction)

        if current is None:
            await respond(interaction, "Du musst in deinem temporären Voice-Kanal sein.")
            return None

        record = find_channel(self._data, current.id)

        if record is None or int(record["owner_id"]) != interaction.user.id:
            await respond(interaction, "Nur der Eigentümer dieses Kanals kann das ändern.")
            return None

        return current

    async def _owner_edit(
        self,
        interaction: discord.Interaction,
        action: Callable[[discord.VoiceChannel], Awaitable[object]],
        success: str,
    ) -> None:
        current = await self._owned_channel_for(interaction)

        if current is None:
            return

        try:
            await action(current)
        except ValidationError as error:
            await respond(interaction, str(error))
            return
        except discord.HTTPException as error:
            log.warning("Voice-Kanal konnte nicht geändert werden: %s", error)
            await respond(interaction, "Discord hat die Änderung abgelehnt. Versuche es später erneut.")
            return

        await respond(interaction, success)


def _current_voice_channel(interaction: discord.Interaction) -> discord.VoiceChannel | None:
    member = interaction.user

    if not isinstance(member, discord.Member) or member.voice is None:
        return None

    channel = member.voice.channel
    return channel if isinstance(channel, discord.VoiceChannel) else None


async def _move(member: discord.Member, channel: discord.VoiceChannel) -> None:
    try:
        await member.move_to(channel, reason="Temporärer Voice-Kanal")
    except discord.HTTPException as error:
        log.warning("Mitglied konnte nicht verschoben werden: %s", error)


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(TempVoiceCog(bot))
