"""Vorschläge mit Abstimmungs-Buttons, Statuspflege und Serverlog."""

from __future__ import annotations

import copy
import logging
from typing import TYPE_CHECKING, Any

import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.core.errors import NotFoundError, PersistenceError, ValidationError
from pixl9000.core.time import utc_now
from pixl9000.domain.common.text import truncate
from pixl9000.domain.suggestions.rules import (
    STATUS_LABELS,
    configure,
    create_suggestion,
    find_suggestion,
    open_suggestions,
    set_status,
    tally,
    vote,
)
from pixl9000.features.moderation.serverlog import send_serverlog
from pixl9000.infrastructure.discord.embeds import make_embed
from pixl9000.infrastructure.discord.responses import respond, send_storage_error

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

FOOTER = "Pixl-9000 • Vorschlag"
STATUS_COLORS = {"offen": "info", "in_pruefung": "warning", "angenommen": "success", "abgelehnt": "danger", "umgesetzt": "success"}
log = logging.getLogger("pixl9000.suggestions")


class SuggestionView(discord.ui.View):
    """Abstimmungs-Buttons. Die custom_ids enthalten die Vorschlags-ID und sind persistent."""

    def __init__(self, cog: SuggestionsCog, suggestion_id: int) -> None:
        super().__init__(timeout=None)
        self.cog = cog
        self.suggestion_id = suggestion_id

        up = discord.ui.Button(
            label="Dafür",
            emoji="👍",
            style=discord.ButtonStyle.success,
            custom_id=f"pixl-suggest:{suggestion_id}:up",
        )
        up.callback = self._up
        self.add_item(up)

        down = discord.ui.Button(
            label="Dagegen",
            emoji="👎",
            style=discord.ButtonStyle.danger,
            custom_id=f"pixl-suggest:{suggestion_id}:down",
        )
        down.callback = self._down
        self.add_item(down)

    async def _up(self, interaction: discord.Interaction) -> None:
        await self.cog.handle_vote(interaction, self.suggestion_id, up=True)

    async def _down(self, interaction: discord.Interaction) -> None:
        await self.cog.handle_vote(interaction, self.suggestion_id, up=False)


class SuggestionsCog(commands.Cog, name="Suggestions"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot

    async def cog_load(self) -> None:
        for record in open_suggestions(self._data):
            self.bot.add_view(
                SuggestionView(self, int(record["id"])),
                message_id=int(record["message_id"]),
            )

    @property
    def _store(self):
        return self.bot.stores.suggestions

    @property
    def _data(self) -> dict[str, Any]:
        return self._store.data

    @app_commands.command(name="vorschlag-einrichten", description="Legt den Kanal für Vorschläge fest.")
    @app_commands.describe(kanal="Kanal, in dem Vorschläge veröffentlicht werden")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def suggestion_setup(self, interaction: discord.Interaction, kanal: discord.TextChannel) -> None:
        try:
            with self._store.transaction() as data:
                configure(data, channel_id=kanal.id)
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(interaction, f"Vorschläge werden in {kanal.mention} veröffentlicht.")

    @app_commands.command(name="vorschlag", description="Reicht einen Vorschlag ein.")
    @app_commands.describe(text="Dein Vorschlag")
    async def suggestion_submit(self, interaction: discord.Interaction, text: str) -> None:
        channel_id = self._data.get("channel_id")

        if not channel_id:
            await respond(interaction, "Die Vorschläge sind noch nicht eingerichtet.")
            return

        channel = self.bot.get_channel(int(channel_id))

        if not isinstance(channel, discord.TextChannel):
            await respond(interaction, "Der Vorschlagskanal wurde nicht gefunden.")
            return

        try:
            with self._store.transaction() as data:
                record = create_suggestion(
                    data,
                    author_id=interaction.user.id,
                    text=text,
                    now=utc_now(),
                )
        except ValidationError as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        view = SuggestionView(self, int(record["id"]))

        try:
            message = await channel.send(
                embed=self._render(record, interaction.user),
                view=view,
                allowed_mentions=discord.AllowedMentions.none(),
            )
            with self._store.transaction() as data:
                find_suggestion(data, int(record["id"]))["message_id"] = message.id
        except (discord.HTTPException, PersistenceError) as error:
            log.error("Vorschlag #%s konnte nicht veröffentlicht werden: %s", record["id"], error)
            await respond(interaction, "Der Vorschlag konnte nicht veröffentlicht werden.")
            return

        self.bot.add_view(view, message_id=message.id)
        await respond(interaction, f"Dein Vorschlag #{record['id']} wurde eingereicht.")

    @app_commands.command(name="vorschlag-status", description="Setzt den Status eines Vorschlags.")
    @app_commands.describe(
        nummer="Nummer des Vorschlags",
        status="Neuer Status",
        begruendung="Optional. Begründung, die dem Autor mitgeteilt wird",
    )
    @app_commands.choices(
        status=[app_commands.Choice(name=label, value=value) for value, label in STATUS_LABELS.items()]
    )
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def suggestion_status(
        self,
        interaction: discord.Interaction,
        nummer: int,
        status: app_commands.Choice[str],
        begruendung: str | None = None,
    ) -> None:
        try:
            with self._store.transaction() as data:
                record = find_suggestion(data, nummer)
                set_status(
                    record,
                    status=status.value,
                    reason=begruendung,
                    staff_id=interaction.user.id,
                    now=utc_now(),
                )
                snapshot = copy.deepcopy(record)
        except (NotFoundError, ValidationError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await self._refresh_message(snapshot)
        await self._notify_author(snapshot)

        if interaction.guild is not None:
            embed = make_embed(
                f"Vorschlag #{nummer} wurde aktualisiert",
                truncate(snapshot["text"], 500),
                STATUS_COLORS.get(snapshot["status"], "info"),
                interaction.user,
                footer="Pixl-9000 • Serverlog",
            )
            embed.add_field(name="Status", value=STATUS_LABELS[snapshot["status"]])
            await send_serverlog(self.bot, interaction.guild, embed)

        await respond(interaction, f"Vorschlag #{nummer} ist jetzt: {STATUS_LABELS[snapshot['status']]}.")

    async def handle_vote(self, interaction: discord.Interaction, suggestion_id: int, *, up: bool) -> None:
        try:
            with self._store.transaction() as data:
                record = find_suggestion(data, suggestion_id)
                vote(record, interaction.user.id, up)
                snapshot = copy.deepcopy(record)
        except (NotFoundError, ValidationError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await interaction.response.edit_message(embed=self._render(snapshot))

    async def _refresh_message(self, record: dict[str, Any]) -> None:
        if not record.get("message_id"):
            return

        channel_id = self._data.get("channel_id")
        channel = self.bot.get_channel(int(channel_id)) if channel_id else None

        if not isinstance(channel, discord.TextChannel):
            return

        try:
            message = await channel.fetch_message(int(record["message_id"]))
            await message.edit(embed=self._render(record), view=None)
        except discord.HTTPException as error:
            log.warning("Vorschlag #%s konnte nicht aktualisiert werden: %s", record.get("id"), error)

    async def _notify_author(self, record: dict[str, Any]) -> None:
        try:
            user = self.bot.get_user(int(record["author_id"])) or await self.bot.fetch_user(int(record["author_id"]))
            text = f"Dein Vorschlag #{record['id']} hat jetzt den Status: {STATUS_LABELS[record['status']]}."

            if record.get("reason"):
                text += f"\nBegründung: {record['reason']}"

            await user.send(text)
        except discord.HTTPException:
            log.info("Autor von Vorschlag #%s konnte nicht benachrichtigt werden.", record.get("id"))

    def _render(self, record: dict[str, Any], author: discord.abc.User | None = None) -> discord.Embed:
        up, down = tally(record)
        embed = make_embed(
            f"Vorschlag #{record['id']}",
            truncate(record["text"], 4000),
            STATUS_COLORS.get(record.get("status", "offen"), "info"),
            footer=FOOTER,
        )
        embed.add_field(name="Status", value=STATUS_LABELS.get(record.get("status", "offen"), "Offen"))
        embed.add_field(name="Stimmen", value=f"👍 {up} • 👎 {down}")
        embed.add_field(name="Von", value=f"<@{record['author_id']}>" if author is None else author.mention)

        if record.get("reason"):
            embed.add_field(name="Begründung", value=truncate(record["reason"], 1000), inline=False)

        return embed


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(SuggestionsCog(bot))
