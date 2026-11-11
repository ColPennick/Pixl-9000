"""Discord-Eingang und Versand für geplante Nachrichten."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.core.errors import NotFoundError, PersistenceError, ValidationError
from pixl9000.core.time import utc_now
from pixl9000.domain.common.durations import parse_duration
from pixl9000.domain.common.text import split_message, truncate
from pixl9000.domain.scheduling.rules import (
    create_message,
    delete_message,
    due_messages,
    edit_message,
    find_message,
    mark_finished,
    mark_started,
    parse_local_time,
    parse_run_at,
    set_enabled,
)
from pixl9000.infrastructure.discord.embeds import make_embed
from pixl9000.infrastructure.discord.jobs import BackgroundJob
from pixl9000.infrastructure.discord.responses import respond, send_storage_error

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

JOB_INTERVAL_SECONDS = 15
LIST_FIELD_LIMIT = 20
PLAIN_CHUNK_SIZE = 1900
FOOTER = "Pixl-9000 • Geplante Nachricht"

log = logging.getLogger("pixl9000.scheduled")


INTERVAL_UNITS = ((604800, "Woche", "Wochen"), (86400, "Tag", "Tage"), (3600, "Stunde", "Stunden"), (60, "Minute", "Minuten"))


def _interval_label(seconds: int) -> str:
    for unit_seconds, singular, plural in INTERVAL_UNITS:
        if seconds % unit_seconds == 0:
            count = seconds // unit_seconds
            return f"alle {count} {singular if count == 1 else plural}"

    return f"alle {seconds} Sekunden"


class ScheduledMessagesCog(commands.Cog, name="ScheduledMessages"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot
        self._job = BackgroundJob(
            "scheduled-messages",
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
        return self.bot.stores.scheduled_messages

    @property
    def _zone(self) -> ZoneInfo:
        return ZoneInfo(self.bot.settings.timezone_name)

    def _local(self, value: datetime | None) -> str:
        if value is None:
            return "–"

        return value.astimezone(self._zone).strftime("%d.%m.%Y %H:%M")

    def _describe_time(self, record: dict[str, Any]) -> str:
        run_at = parse_run_at(record)

        if run_at is None:
            return "kein weiterer Lauf"

        return f"{self._local(run_at)} ({discord.utils.format_dt(run_at, style='R')})"

    @app_commands.command(name="geplant-erstellen", description="Plant eine einmalige oder wiederkehrende Nachricht.")
    @app_commands.describe(
        kanal="Zielkanal",
        zeitpunkt="Lokale Zeit, z. B. 24.12.2026 18:00",
        text="Nachrichtentext",
        intervall="Optional, z. B. 1d oder 1w. Leer lassen für eine einmalige Nachricht",
        titel="Optionaler Titel für ein Embed",
        als_embed="Nachricht als Embed senden",
    )
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    async def scheduled_create(
        self,
        interaction: discord.Interaction,
        kanal: discord.TextChannel,
        zeitpunkt: str,
        text: str,
        intervall: str | None = None,
        titel: str | None = None,
        als_embed: bool = False,
    ) -> None:
        now = utc_now()

        try:
            run_at = parse_local_time(zeitpunkt, self.bot.settings.timezone_name, now)
            interval = parse_duration(intervall) if intervall else None

            with self._store.transaction() as data:
                record = create_message(
                    data,
                    channel_id=kanal.id,
                    guild_id=interaction.guild_id or self.bot.settings.discord_server_id,
                    text=text,
                    title=titel,
                    as_embed=als_embed,
                    run_at=run_at,
                    interval=interval,
                    user_id=interaction.user.id,
                    now=now,
                )
        except ValidationError as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(
            interaction,
            (
                f"Geplante Nachricht `#{record['id']}` wurde erstellt.\n"
                f"Nächster Lauf: {self._describe_time(record)}"
            ),
        )

    @app_commands.command(name="geplant-liste", description="Zeigt alle geplanten Nachrichten.")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    async def scheduled_list(self, interaction: discord.Interaction) -> None:
        items = self._store.data["messages"]

        embed = make_embed(
            "🗓️ Geplante Nachrichten",
            None if items else "Es sind keine geplanten Nachrichten vorhanden.",
            "info",
            interaction.user,
            footer=FOOTER,
        )

        for record in items[:LIST_FIELD_LIMIT]:
            kind = (
                f"wiederkehrend {_interval_label(int(record['interval_seconds']))}"
                if record.get("interval_seconds")
                else "einmalig"
            )
            status = "aktiv" if record.get("enabled") else "pausiert"
            lines = [
                f"Kanal: <#{record.get('channel_id')}> • {kind} • {status}",
                f"Nächster Lauf: {self._describe_time(record)}",
                f"Letzter Lauf: {self._local(_parse_iso(record.get('last_run')))}",
            ]

            if record.get("last_error"):
                lines.append(f"Fehler: {truncate(record['last_error'], 150)}")

            embed.add_field(
                name=f"#{record.get('id')} {truncate(record.get('text'), 60)}",
                value=truncate("\n".join(lines), 1000),
                inline=False,
            )

        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="geplant-bearbeiten", description="Ändert eine geplante Nachricht.")
    @app_commands.describe(
        nummer="Nummer der geplanten Nachricht",
        text="Neuer Text",
        zeitpunkt="Neuer Zeitpunkt in lokaler Zeit, TT.MM.JJJJ HH:MM",
        intervall="Neues Intervall, z. B. 1d. Mit 0 wird die Wiederholung entfernt",
        titel="Neuer Embed-Titel",
        als_embed="Als Embed senden oder nicht",
    )
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    async def scheduled_edit(
        self,
        interaction: discord.Interaction,
        nummer: int,
        text: str | None = None,
        zeitpunkt: str | None = None,
        intervall: str | None = None,
        titel: str | None = None,
        als_embed: bool | None = None,
    ) -> None:
        now = utc_now()

        try:
            run_at = parse_local_time(zeitpunkt, self.bot.settings.timezone_name, now) if zeitpunkt else None
            clear_interval = intervall is not None and intervall.strip() == "0"
            interval = parse_duration(intervall) if intervall and not clear_interval else None

            with self._store.transaction() as data:
                record = find_message(data, nummer)
                edit_message(
                    record,
                    text=text,
                    title=titel,
                    as_embed=als_embed,
                    run_at=run_at,
                    interval=interval,
                    clear_interval=clear_interval,
                )
        except (NotFoundError, ValidationError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(interaction, f"Geplante Nachricht `#{nummer}` wurde aktualisiert.")

    @app_commands.command(name="geplant-aktivieren", description="Aktiviert eine pausierte Nachricht.")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    async def scheduled_resume(self, interaction: discord.Interaction, nummer: int) -> None:
        await self._toggle(interaction, nummer, True)

    @app_commands.command(name="geplant-pausieren", description="Pausiert eine geplante Nachricht.")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    async def scheduled_pause(self, interaction: discord.Interaction, nummer: int) -> None:
        await self._toggle(interaction, nummer, False)

    async def _toggle(self, interaction: discord.Interaction, number: int, enabled: bool) -> None:
        try:
            with self._store.transaction() as data:
                record = find_message(data, number)
                set_enabled(record, enabled)
        except (NotFoundError, ValidationError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        state = "aktiv" if enabled else "pausiert"
        await respond(interaction, f"Geplante Nachricht `#{number}` ist jetzt {state}.")

    @app_commands.command(name="geplant-loeschen", description="Löscht eine geplante Nachricht.")
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    async def scheduled_delete(self, interaction: discord.Interaction, nummer: int) -> None:
        try:
            with self._store.transaction() as data:
                delete_message(data, nummer)
        except NotFoundError as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(interaction, f"Geplante Nachricht `#{nummer}` wurde gelöscht.")

    async def _tick(self) -> None:
        now = utc_now()

        if not due_messages(self._store.data, now):
            return

        # Der nächste Lauf wird vor dem Versand gespeichert: ein Neustart
        # danach führt die Nachricht nicht erneut aus.
        with self._store.transaction() as data:
            due = due_messages(data, now)
            snapshots = [dict(record) for record in due]

            for record in due:
                mark_started(record, now)

        for snapshot in snapshots:
            await self._send(snapshot)

    async def _send(self, snapshot: dict[str, Any]) -> None:
        message_id = int(snapshot["id"])
        error: str | None = None

        try:
            channel = self.bot.get_channel(int(snapshot.get("channel_id") or 0))
            messageable = channel if isinstance(channel, discord.abc.Messageable) else None

            if messageable is None:
                raise LookupError("Der Zielkanal wurde nicht gefunden.")

            if snapshot.get("embed"):
                embed = make_embed(
                    snapshot.get("title") or "Mitteilung",
                    truncate(snapshot.get("text"), 4000),
                    "info",
                    footer=FOOTER,
                )
                await messageable.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
            else:
                for part in split_message(str(snapshot.get("text", "")), PLAIN_CHUNK_SIZE):
                    await messageable.send(part, allowed_mentions=discord.AllowedMentions.none())
        except LookupError as exc:
            error = str(exc)
        except discord.HTTPException as exc:
            error = f"{type(exc).__name__}: {exc}"
        except Exception as exc:
            log.exception("Geplante Nachricht #%s fehlgeschlagen.", message_id)
            error = f"{type(exc).__name__}: {exc}"

        if error:
            log.warning("Geplante Nachricht #%s nicht gesendet: %s", message_id, error)

        try:
            with self._store.transaction() as data:
                mark_finished(data, message_id, error)
        except PersistenceError as exc:
            log.error("Status der geplanten Nachricht #%s nicht gespeichert: %s", message_id, exc)


def _parse_iso(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None

    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None

    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(ScheduledMessagesCog(bot))
