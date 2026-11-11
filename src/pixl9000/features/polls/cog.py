"""Umfragen mit Buttons, persistent über Neustarts, mit automatischem Schließen."""

from __future__ import annotations

import copy
import logging
from datetime import datetime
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
from pixl9000.domain.polls.rules import (
    can_close,
    close_poll,
    counts,
    create_poll,
    due_polls,
    find_poll,
    open_polls,
    vote,
    voter_count,
)
from pixl9000.infrastructure.discord.embeds import make_embed
from pixl9000.infrastructure.discord.jobs import BackgroundJob
from pixl9000.infrastructure.discord.responses import respond, send_storage_error

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

JOB_INTERVAL_SECONDS = 30
BAR_LENGTH = 10
FOOTER = "Pixl-9000 • Umfrage"

log = logging.getLogger("pixl9000.polls")


def _parse_iso(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None

    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


class PollView(discord.ui.View):
    """Buttons für eine Umfrage. Die custom_ids enthalten die Umfrage-ID und sind persistent."""

    def __init__(self, cog: PollsCog, poll_id: int, options: list[str]) -> None:
        super().__init__(timeout=None)
        self.cog = cog
        self.poll_id = poll_id

        for index, label in enumerate(options):
            button = discord.ui.Button(
                label=truncate(label, 80),
                style=discord.ButtonStyle.primary,
                custom_id=f"pixl-poll:{poll_id}:vote:{index}",
            )
            button.callback = self._vote_callback(index)
            self.add_item(button)

        close = discord.ui.Button(
            label="Schließen",
            style=discord.ButtonStyle.secondary,
            custom_id=f"pixl-poll:{poll_id}:close",
        )
        close.callback = self._close_callback
        self.add_item(close)

    def _vote_callback(self, index: int):
        async def callback(interaction: discord.Interaction) -> None:
            await self.cog.handle_vote(interaction, self.poll_id, index)

        return callback

    async def _close_callback(self, interaction: discord.Interaction) -> None:
        await self.cog.handle_close(interaction, self.poll_id)


class PollsCog(commands.Cog, name="Polls"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot
        self._job = BackgroundJob(
            "polls-autoclose",
            JOB_INTERVAL_SECONDS,
            self._close_due,
            self.bot.wait_until_ready,
        )

    async def cog_load(self) -> None:
        for poll in open_polls(self._data):
            self.bot.add_view(
                PollView(self, int(poll["id"]), list(poll["options"])),
                message_id=int(poll["message_id"]),
            )

        self._job.start()

    def cog_unload(self) -> None:
        self._job.stop()

    @property
    def _store(self):
        return self.bot.stores.polls

    @property
    def _data(self) -> dict[str, Any]:
        return self._store.data

    @app_commands.command(name="umfrage-erstellen", description="Erstellt eine Umfrage mit Buttons.")
    @app_commands.describe(
        frage="Die Frage der Umfrage",
        optionen="2 bis 4 Optionen, getrennt durch |, z. B. Ja | Nein | Vielleicht",
        mehrfach="Mehrfachauswahl erlauben",
        dauer="Optional, z. B. 1h oder 2d. Die Umfrage schließt danach automatisch",
    )
    @app_commands.default_permissions(manage_messages=True)
    @app_commands.checks.has_permissions(manage_messages=True)
    async def poll_create(
        self,
        interaction: discord.Interaction,
        frage: str,
        optionen: str,
        mehrfach: bool = False,
        dauer: str | None = None,
    ) -> None:
        options = [part.strip() for part in optionen.split("|") if part.strip()]
        now = utc_now()

        try:
            duration = parse_duration(dauer) if dauer else None

            with self._store.transaction() as data:
                poll = create_poll(
                    data,
                    channel_id=interaction.channel_id or 0,
                    owner_id=interaction.user.id,
                    question=frage,
                    options=options,
                    multi=mehrfach,
                    duration=duration,
                    now=now,
                )
        except ValidationError as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        view = PollView(self, int(poll["id"]), list(poll["options"]))
        await interaction.response.send_message(embed=self._render(poll), view=view)

        try:
            message = await interaction.original_response()
            with self._store.transaction() as data:
                find_poll(data, int(poll["id"]))["message_id"] = message.id
        except (discord.HTTPException, NotFoundError, PersistenceError) as error:
            log.error("Umfrage #%s konnte nicht vollständig gespeichert werden: %s", poll["id"], error)
            return

        self.bot.add_view(view, message_id=message.id)

    async def handle_vote(self, interaction: discord.Interaction, poll_id: int, index: int) -> None:
        try:
            with self._store.transaction() as data:
                poll = find_poll(data, poll_id)
                vote(poll, interaction.user.id, index)
                snapshot = copy.deepcopy(poll)
        except (NotFoundError, ValidationError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await interaction.response.edit_message(embed=self._render(snapshot))

    async def handle_close(self, interaction: discord.Interaction, poll_id: int) -> None:
        permissions = getattr(interaction.user, "guild_permissions", None)
        is_staff = bool(permissions and permissions.manage_messages)

        try:
            with self._store.transaction() as data:
                poll = find_poll(data, poll_id)

                if not can_close(poll, interaction.user.id, is_staff=is_staff):
                    raise PermissionDeniedError(
                        "Nur der Ersteller oder Moderatoren können diese Umfrage schließen."
                    )

                close_poll(poll, utc_now())
                snapshot = copy.deepcopy(poll)
        except (NotFoundError, ValidationError, PermissionDeniedError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await interaction.response.edit_message(embed=self._render(snapshot), view=None)

    async def _close_due(self) -> None:
        now = utc_now()

        if not due_polls(self._data, now):
            return

        with self._store.transaction() as data:
            closed: list[dict[str, Any]] = []

            for poll in due_polls(data, now):
                close_poll(poll, now)
                closed.append(copy.deepcopy(poll))

        for snapshot in closed:
            await self._refresh_message(snapshot)

    async def _refresh_message(self, poll: dict[str, Any]) -> None:
        if not poll.get("message_id"):
            return

        channel = self.bot.get_channel(int(poll.get("channel_id") or 0))

        if not isinstance(channel, discord.TextChannel):
            return

        try:
            message = await channel.fetch_message(int(poll["message_id"]))
            await message.edit(embed=self._render(poll), view=None)
        except discord.HTTPException as error:
            log.warning("Umfrage #%s konnte nicht aktualisiert werden: %s", poll.get("id"), error)

    def _render(self, poll: dict[str, Any]) -> discord.Embed:
        totals = counts(poll)
        total = sum(totals)
        lines: list[str] = []

        for index, label in enumerate(poll["options"]):
            share = round(totals[index] * 100 / total) if total else 0
            filled = share * BAR_LENGTH // 100
            bar = "█" * filled + "░" * (BAR_LENGTH - filled)
            lines.append(f"**{label}**\n{bar} {totals[index]} ({share} %)")

        closed = bool(poll.get("closed"))
        embed = make_embed(
            truncate(poll["question"], 256),
            "\n\n".join(lines),
            "neutral" if closed else "info",
            footer=FOOTER,
        )
        embed.add_field(name="Teilnehmer", value=str(voter_count(poll)))

        if closed:
            embed.add_field(name="Status", value="Geschlossen")
        else:
            ends_at = _parse_iso(poll.get("ends_at"))

            if ends_at is not None:
                embed.add_field(name="Endet", value=discord.utils.format_dt(ends_at, style="R"))

        return embed


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(PollsCog(bot))
