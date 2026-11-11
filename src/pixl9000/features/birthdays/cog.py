"""Geburtstage: Eingabe, Ankündigung im Kanal und optionale Geburtstagsrolle."""

from __future__ import annotations

import logging
from datetime import date
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.core.errors import NotFoundError, PersistenceError, ValidationError
from pixl9000.core.time import utc_now
from pixl9000.domain.birthdays.rules import (
    age_on,
    configure,
    due_announcements,
    mark_announced,
    mark_role_granted,
    mark_role_revoked,
    parse_birthday,
    remove_birthday,
    roles_to_grant,
    roles_to_revoke,
    set_birthday,
    upcoming,
)
from pixl9000.infrastructure.discord.embeds import make_embed
from pixl9000.infrastructure.discord.jobs import BackgroundJob
from pixl9000.infrastructure.discord.responses import respond, send_storage_error

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

JOB_INTERVAL_SECONDS = 600
FOOTER = "Pixl-9000 • Geburtstage"

log = logging.getLogger("pixl9000.birthdays")


class BirthdaysCog(commands.Cog, name="Birthdays"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot
        self._job = BackgroundJob(
            "birthdays",
            JOB_INTERVAL_SECONDS,
            self._tick,
            self.bot.wait_until_ready,
        )

    async def cog_load(self) -> None:
        self._job.start()

    def cog_unload(self) -> None:
        self._job.stop()

    @property
    def _store(self):
        return self.bot.stores.birthdays

    @property
    def _data(self) -> dict[str, Any]:
        return self._store.data

    def _today(self) -> date:
        return utc_now().astimezone(ZoneInfo(self.bot.settings.timezone_name)).date()

    @app_commands.command(name="geburtstag-setzen", description="Speichert deinen Geburtstag.")
    @app_commands.describe(
        tag="Tag (1 bis 31)",
        monat="Monat (1 bis 12)",
        jahr="Optional. Geburtsjahr, damit das Alter angezeigt wird",
    )
    async def birthday_set(
        self,
        interaction: discord.Interaction,
        tag: app_commands.Range[int, 1, 31],
        monat: app_commands.Range[int, 1, 12],
        jahr: app_commands.Range[int, 1900, 2100] | None = None,
    ) -> None:
        today = self._today()

        try:
            day, month, year = parse_birthday(tag, monat, jahr, today)

            with self._store.transaction() as data:
                set_birthday(data, interaction.user.id, day=day, month=month, year=year)
        except ValidationError as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(interaction, f"Dein Geburtstag ist jetzt am {day:02d}.{month:02d} gespeichert.")

    @app_commands.command(name="geburtstag-entfernen", description="Entfernt einen gespeicherten Geburtstag.")
    @app_commands.describe(nutzer="Optional. Nur für Moderatoren, um den Eintrag eines anderen Nutzers zu entfernen")
    async def birthday_remove(
        self,
        interaction: discord.Interaction,
        nutzer: discord.Member | None = None,
    ) -> None:
        target = nutzer or interaction.user

        if nutzer is not None and nutzer.id != interaction.user.id:
            permissions = getattr(interaction.user, "guild_permissions", None)

            if not (permissions and permissions.manage_guild):
                await respond(interaction, "Nur Moderatoren können Einträge anderer Nutzer entfernen.")
                return

        try:
            with self._store.transaction() as data:
                remove_birthday(data, target.id)
        except NotFoundError as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(interaction, f"Der Geburtstag von {target.display_name} wurde entfernt.")

    @app_commands.command(name="geburtstag-liste", description="Zeigt die nächsten Geburtstage.")
    async def birthday_list(self, interaction: discord.Interaction) -> None:
        today = self._today()
        items = upcoming(self._data, today)

        embed = make_embed(
            "🎂 Nächste Geburtstage",
            None if items else "Es sind noch keine Geburtstage gespeichert.",
            "info",
            interaction.user,
            footer=FOOTER,
        )

        for key, entry, when in items:
            age = age_on(entry, when)
            age_text = f" • wird {age}" if age is not None else ""
            embed.add_field(
                name=f"{when.strftime('%d.%m.')}{age_text}",
                value=f"<@{key}>",
                inline=False,
            )

        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="geburtstag-einrichten", description="Legt Ankündigungskanal und Geburtstagsrolle fest.")
    @app_commands.describe(
        kanal="Kanal für die Glückwünsche",
        rolle="Optional. Rolle, die am Geburtstag vergeben und danach entfernt wird",
    )
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def birthday_setup(
        self,
        interaction: discord.Interaction,
        kanal: discord.TextChannel,
        rolle: discord.Role | None = None,
    ) -> None:
        try:
            with self._store.transaction() as data:
                configure(data, channel_id=kanal.id, role_id=rolle.id if rolle else None)
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        role_text = f" Geburtstagsrolle: {rolle.mention}." if rolle else " Ohne Geburtstagsrolle."
        await respond(interaction, f"Ankündigungen erfolgen in {kanal.mention}.{role_text}")

    async def _tick(self) -> None:
        today = self._today()
        data = self._data

        if not due_announcements(data, today) and not roles_to_grant(data, today) and not roles_to_revoke(data, today):
            return

        with self._store.transaction() as data:
            announcements = due_announcements(data, today)

            for _, entry in announcements:
                mark_announced(entry, today)

            grants = roles_to_grant(data, today)
            revokes = roles_to_revoke(data, today)
            channel_id = data.get("channel_id")
            role_id = data.get("role_id")

        await self._announce(announcements, channel_id, today)
        await self._update_roles(grants, revokes, role_id, today)

    async def _announce(
        self,
        announcements: list[tuple[int, dict[str, Any]]],
        channel_id: int | None,
        today: date,
    ) -> None:
        if not announcements or not channel_id:
            return

        channel = self.bot.get_channel(int(channel_id))

        if not isinstance(channel, discord.abc.Messageable):
            log.warning("Geburtstagskanal %s nicht gefunden.", channel_id)
            return

        for user_id, entry in announcements:
            age = age_on(entry, today)
            text = f"🎂 Herzlichen Glückwunsch, <@{user_id}>!"

            if age is not None:
                text += f" Heute wirst du {age} Jahre alt."

            try:
                await channel.send(text, allowed_mentions=discord.AllowedMentions(users=True, roles=False, everyone=False))
            except discord.HTTPException as error:
                log.warning("Geburtstagsankündigung fehlgeschlagen: %s", error)

    async def _update_roles(
        self,
        grants: list[int],
        revokes: list[int],
        role_id: int | None,
        today: date,
    ) -> None:
        if not role_id:
            return

        guild = self.bot.get_guild(self.bot.settings.discord_server_id)
        role = guild.get_role(int(role_id)) if guild else None

        if guild is None or role is None:
            log.warning("Geburtstagsrolle %s nicht gefunden.", role_id)
            return

        for user_id in grants:
            member = await self._member(guild, user_id)

            if member is None:
                with self._store.transaction() as data:
                    mark_role_granted(data, user_id, today)
                continue

            try:
                await member.add_roles(role, reason="Geburtstag")
            except discord.HTTPException as error:
                log.warning("Geburtstagsrolle konnte nicht vergeben werden: %s", error)
                continue

            with self._store.transaction() as data:
                mark_role_granted(data, user_id, today)

        for user_id in revokes:
            member = await self._member(guild, user_id)

            if member is not None and role in member.roles:
                try:
                    await member.remove_roles(role, reason="Geburtstag vorbei")
                except discord.HTTPException as error:
                    log.warning("Geburtstagsrolle konnte nicht entfernt werden: %s", error)
                    continue

            with self._store.transaction() as data:
                mark_role_revoked(data, user_id)

    async def _member(self, guild: discord.Guild, user_id: int) -> discord.Member | None:
        member = guild.get_member(user_id)

        if member is not None:
            return member

        try:
            return await guild.fetch_member(user_id)
        except discord.HTTPException:
            return None


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(BirthdaysCog(bot))
