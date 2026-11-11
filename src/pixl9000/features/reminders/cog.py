"""Discord-Eingang und Zustellung für persönliche Erinnerungen."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import TYPE_CHECKING, Any

import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.core.errors import (
    NotFoundError,
    PermissionDeniedError,
    PersistenceError,
    ValidationError,
)
from pixl9000.core.time import utc_now
from pixl9000.domain.common.durations import parse_duration
from pixl9000.domain.common.text import truncate
from pixl9000.domain.reminders.rules import (
    LIST_LIMIT,
    STATUS_ACTIVE,
    STATUS_LABELS,
    STATUS_PAUSED,
    claim_due_reminders,
    complete_reminder,
    create_reminder,
    delete_reminder,
    fail_reminder,
    has_due_reminders,
    parse_remind_at,
    reminder_status,
    set_status,
    update_reminder,
    user_reminders,
)
from pixl9000.infrastructure.discord.embeds import make_embed
from pixl9000.infrastructure.discord.responses import respond, send_storage_error

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

WORKER_INTERVAL_SECONDS = 15
CLAIM_SECONDS = 120

log = logging.getLogger("pixl9000.reminders")


class RemindersCog(commands.Cog, name="Reminders"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot
        self._worker: asyncio.Task[None] | None = None

    async def cog_load(self) -> None:
        self._worker = asyncio.create_task(self._reminder_worker())

    async def cog_unload(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
            self._worker = None

    @app_commands.command(name="remind", description="Erstellt eine Erinnerung.")
    @app_commands.describe(
        dauer="Zeitspanne, z. B. 10m, 2h, 3d oder 1w",
        text="Inhalt der Erinnerung",
        wiederholen="Erinnerung wiederholt sich in derselben Zeitspanne",
    )
    async def remind(
        self,
        interaction: discord.Interaction,
        dauer: str,
        text: str,
        wiederholen: bool = False,
    ) -> None:
        try:
            duration: timedelta = parse_duration(dauer)
        except ValidationError as error:
            await respond(interaction, str(error))
            return

        now = utc_now()

        try:
            with self.bot.bot_data_store.transaction() as data:
                reminder = create_reminder(
                    data,
                    user_id=interaction.user.id,
                    user_name=str(interaction.user),
                    channel_id=interaction.channel_id,
                    guild_id=interaction.guild_id,
                    text=text,
                    duration=duration,
                    now=now,
                    repeat=duration if wiederholen else None,
                )
        except ValidationError as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        remind_at = now + duration

        await respond(
            interaction,
            (
                f"Erinnerung `#{reminder['id']}` wurde erstellt.\n"
                f"Fällig: {discord.utils.format_dt(remind_at, style='F')} "
                f"({discord.utils.format_dt(remind_at, style='R')})"
            ),
        )

    @app_commands.command(name="reminders", description="Zeigt deine offenen Erinnerungen.")
    async def reminders(self, interaction: discord.Interaction) -> None:
        items = user_reminders(self.bot.bot_data_store.data, interaction.user.id)

        embed = make_embed(
            "⏰ Deine Erinnerungen",
            "Du hast keine offenen Erinnerungen." if not items else None,
            "info",
            interaction.user,
            footer="Pixl-9000 • Erinnerungen",
        )

        for reminder in items[:LIST_LIMIT]:
            remind_at = parse_remind_at(reminder)

            if remind_at is None:
                continue

            status = STATUS_LABELS.get(reminder_status(reminder), STATUS_LABELS[STATUS_ACTIVE])
            repeat = " • wiederkehrend" if int(reminder.get("repeat_seconds", 0) or 0) > 0 else ""

            embed.add_field(
                name=f"Erinnerung #{reminder.get('id', '?')}",
                value=(
                    f"{truncate(reminder.get('text'), 500)}\n"
                    f"{discord.utils.format_dt(remind_at, style='F')} "
                    f"({discord.utils.format_dt(remind_at, style='R')})\n"
                    f"Status: {status}{repeat}"
                ),
                inline=False,
            )

        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="reminder-delete", description="Löscht eine eigene Erinnerung.")
    @app_commands.describe(nummer="Nummer der Erinnerung")
    async def reminder_delete(self, interaction: discord.Interaction, nummer: int) -> None:
        is_admin = isinstance(interaction.user, discord.Member) and interaction.user.guild_permissions.administrator

        try:
            with self.bot.bot_data_store.transaction() as data:
                delete_reminder(data, nummer, user_id=interaction.user.id, is_admin=bool(is_admin))
        except (NotFoundError, PermissionDeniedError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(interaction, f"Erinnerung `#{nummer}` wurde gelöscht.")

    @app_commands.command(name="remind-bearbeiten", description="Ändert Text oder Zeitpunkt einer Erinnerung.")
    @app_commands.describe(
        nummer="Nummer der Erinnerung",
        text="Neuer Text",
        dauer="Neue Zeitspanne ab jetzt, z. B. 2h",
    )
    async def reminder_edit(
        self,
        interaction: discord.Interaction,
        nummer: int,
        text: str | None = None,
        dauer: str | None = None,
    ) -> None:
        duration: timedelta | None = None

        if dauer is not None:
            try:
                duration = parse_duration(dauer)
            except ValidationError as error:
                await respond(interaction, str(error))
                return

        try:
            with self.bot.bot_data_store.transaction() as data:
                update_reminder(
                    data,
                    nummer,
                    user_id=interaction.user.id,
                    is_admin=self._is_admin(interaction),
                    text=text,
                    duration=duration,
                    now=utc_now(),
                )
        except (ValidationError, NotFoundError, PermissionDeniedError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(interaction, f"Erinnerung `#{nummer}` wurde aktualisiert.")

    @app_commands.command(name="remind-pause", description="Pausiert eine Erinnerung, bis sie fortgesetzt wird.")
    @app_commands.describe(nummer="Nummer der Erinnerung")
    async def reminder_pause(self, interaction: discord.Interaction, nummer: int) -> None:
        await self._set_status(interaction, nummer, STATUS_PAUSED, "pausiert")

    @app_commands.command(name="remind-fortsetzen", description="Setzt eine pausierte oder fehlgeschlagene Erinnerung fort.")
    @app_commands.describe(nummer="Nummer der Erinnerung")
    async def reminder_resume(self, interaction: discord.Interaction, nummer: int) -> None:
        await self._set_status(interaction, nummer, STATUS_ACTIVE, "fortgesetzt")

    async def _set_status(self, interaction: discord.Interaction, nummer: int, status: str, label: str) -> None:
        try:
            with self.bot.bot_data_store.transaction() as data:
                set_status(
                    data,
                    nummer,
                    user_id=interaction.user.id,
                    is_admin=self._is_admin(interaction),
                    status=status,
                )
        except (NotFoundError, PermissionDeniedError, ValidationError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(interaction, f"Erinnerung `#{nummer}` wurde {label}.")

    def _is_admin(self, interaction: discord.Interaction) -> bool:
        return isinstance(interaction.user, discord.Member) and interaction.user.guild_permissions.administrator

    async def _reminder_worker(self) -> None:
        await self.bot.wait_until_ready()

        while not self.bot.is_closed():
            try:
                await self._deliver_due_reminders()
            except Exception:
                log.exception("Erinnerungen konnten nicht verarbeitet werden.")

            await asyncio.sleep(WORKER_INTERVAL_SECONDS)

    async def _deliver_due_reminders(self) -> None:
        store = self.bot.bot_data_store
        now = utc_now()

        if not has_due_reminders(store.data, now):
            return

        try:
            with store.transaction() as data:
                due = claim_due_reminders(data, now, timedelta(seconds=CLAIM_SECONDS))
        except PersistenceError as error:
            log.error("Fällige Erinnerungen konnten nicht markiert werden: %s", error)
            return

        for reminder in due:
            delivered = await self._deliver(reminder)
            reminder_id = int(reminder.get("id", 0) or 0)

            try:
                with store.transaction() as data:
                    if delivered:
                        complete_reminder(data, reminder_id, utc_now())
                    else:
                        fail_reminder(data, reminder_id, utc_now())
            except PersistenceError as error:
                log.error("Status der Erinnerung #%s konnte nicht gespeichert werden: %s", reminder_id, error)

    async def _deliver(self, reminder: dict[str, Any]) -> bool:
        channel = await self._reminder_channel(int(reminder.get("channel_id") or 0))

        if channel is None:
            return False

        user_id = int(reminder.get("user_id") or 0)
        text = reminder.get("text") or "Erinnerung"

        embed = make_embed(
            "⏰ Erinnerung",
            truncate(text, 4000),
            "info",
            footer=f"Pixl-9000 • Erinnerung #{reminder.get('id', '?')}",
        )
        embed.add_field(name="Für", value=f"<@{user_id}>", inline=False)

        try:
            await channel.send(
                content=f"<@{user_id}>",
                embed=embed,
                allowed_mentions=discord.AllowedMentions(users=True, roles=False, everyone=False),
            )
        except discord.HTTPException as error:
            log.warning("Erinnerung konnte nicht gesendet werden: %s", error)
            return False

        return True

    async def _reminder_channel(self, channel_id: int) -> discord.abc.Messageable | None:
        if not channel_id:
            return None

        channel = self.bot.get_channel(channel_id)

        if channel is None:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except discord.HTTPException:
                return None

        return channel if isinstance(channel, discord.abc.Messageable) else None


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(RemindersCog(bot))
