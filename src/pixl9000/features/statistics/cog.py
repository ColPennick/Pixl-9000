"""Statistik-Kanäle mit Mitgliederzahlen, die regelmäßig aktualisiert werden."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.core.errors import NotFoundError, PersistenceError, ValidationError
from pixl9000.domain.statistics.rules import (
    KINDS,
    add_counter,
    count_members,
    counter_label,
    remove_counter,
)
from pixl9000.infrastructure.discord.jobs import BackgroundJob
from pixl9000.infrastructure.discord.responses import respond, send_storage_error

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

UPDATE_INTERVAL_SECONDS = 600
log = logging.getLogger("pixl9000.statistics")


class StatisticsCog(commands.Cog, name="Statistics"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot
        self._job = BackgroundJob(
            "statistics",
            UPDATE_INTERVAL_SECONDS,
            self._update_all,
            self.bot.wait_until_ready,
        )

    async def cog_load(self) -> None:
        self._job.start()

    def cog_unload(self) -> None:
        self._job.stop()

    @property
    def _store(self):
        return self.bot.stores.statistics

    @property
    def _data(self) -> dict[str, Any]:
        return self._store.data

    @app_commands.command(name="statistik-erstellen", description="Erstellt einen Statistik-Sprachkanal.")
    @app_commands.describe(art="Welche Zahl angezeigt werden soll")
    @app_commands.choices(
        art=[app_commands.Choice(name=label, value=kind) for kind, label in KINDS.items()]
    )
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def statistic_create(self, interaction: discord.Interaction, art: app_commands.Choice[str]) -> None:
        guild = self.bot.get_guild(self.bot.settings.discord_server_id)

        if guild is None:
            await respond(interaction, "Der Server ist nicht verfügbar.")
            return

        counts = self._counts(guild)
        label = counter_label(art.value, counts[art.value])

        try:
            with self._store.transaction() as data:
                record = add_counter(
                    data,
                    kind=art.value,
                    channel_id=0,
                    guild_id=guild.id,
                )
        except ValidationError as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        try:
            channel = await guild.create_voice_channel(
                label,
                overwrites={
                    guild.default_role: discord.PermissionOverwrite(view_channel=True, connect=False),
                },
                reason=f"Statistik-Kanal angelegt von {interaction.user}",
            )
            with self._store.transaction() as data:
                for entry in data["channels"]:
                    if int(entry["id"]) == int(record["id"]):
                        entry["channel_id"] = channel.id
        except (discord.HTTPException, PersistenceError) as error:
            log.error("Statistik-Kanal konnte nicht erstellt werden: %s", error)
            with self._store.transaction() as data:
                remove_counter(data, int(record["id"]))
            await respond(interaction, "Der Statistik-Kanal konnte nicht erstellt werden.")
            return

        await respond(interaction, f"Statistik-Kanal {channel.mention} wurde erstellt (#{record['id']}).")

    @app_commands.command(name="statistik-entfernen", description="Entfernt einen Statistik-Kanal.")
    @app_commands.describe(nummer="Nummer des Statistik-Kanals aus /statistik-anzeigen")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def statistic_remove(self, interaction: discord.Interaction, nummer: int) -> None:
        try:
            with self._store.transaction() as data:
                record = remove_counter(data, nummer)
        except NotFoundError as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        channel = self.bot.get_channel(int(record["channel_id"]))

        if channel is not None:
            try:
                await channel.delete(reason=f"Statistik-Kanal entfernt von {interaction.user}")
            except discord.HTTPException as error:
                log.warning("Statistik-Kanal %s konnte nicht gelöscht werden: %s", record["channel_id"], error)

        await respond(interaction, f"Statistik-Kanal #{nummer} wurde entfernt.")

    @app_commands.command(name="statistik-anzeigen", description="Zeigt alle Statistik-Kanäle und ihre Werte.")
    async def statistic_show(self, interaction: discord.Interaction) -> None:
        guild = self.bot.get_guild(self.bot.settings.discord_server_id)
        channels = self._data.get("channels", [])

        if not channels:
            await respond(interaction, "Es gibt keine Statistik-Kanäle.")
            return

        counts = self._counts(guild) if guild is not None else {}
        lines = []

        for record in channels:
            kind = record["kind"]
            value = counts.get(kind, "?")
            lines.append(f"#{record['id']}: {KINDS.get(kind, kind)} = {value} (<#{record['channel_id']}>)")

        await respond(interaction, "\n".join(lines))

    async def _update_all(self) -> None:
        guild = self.bot.get_guild(self.bot.settings.discord_server_id)

        if guild is None:
            return

        counts = self._counts(guild)

        for record in self._data.get("channels", []):
            channel = self.bot.get_channel(int(record["channel_id"]))

            if not isinstance(channel, discord.VoiceChannel):
                continue

            label = counter_label(record["kind"], counts[record["kind"]])

            if channel.name == label:
                continue

            try:
                await channel.edit(name=label, reason="Statistik aktualisiert")
            except discord.HTTPException as error:
                log.warning("Statistik-Kanal %s konnte nicht aktualisiert werden: %s", channel.id, error)

    def _counts(self, guild: discord.Guild) -> dict[str, int]:
        flags = [member.bot for member in guild.members]
        online = sum(
            1 for member in guild.members if not member.bot and member.status is not discord.Status.offline
        )
        return count_members(flags, guild.member_count, online)


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(StatisticsCog(bot))
