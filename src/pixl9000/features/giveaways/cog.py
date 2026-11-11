"""Verlosungen mit Teilnahme-Button, automatischer Ziehung und Neuziehung."""

from __future__ import annotations

import copy
import logging
from datetime import datetime
from typing import TYPE_CHECKING, Any

import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.core.errors import NotFoundError, PersistenceError, ValidationError
from pixl9000.core.time import utc_now
from pixl9000.domain.common.durations import parse_duration
from pixl9000.domain.giveaways.rules import (
    create_giveaway,
    draw,
    due_giveaways,
    find_giveaway,
    open_giveaways,
    reroll,
    toggle_entry,
)
from pixl9000.infrastructure.discord.embeds import make_embed
from pixl9000.infrastructure.discord.jobs import BackgroundJob
from pixl9000.infrastructure.discord.responses import respond, send_storage_error

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

JOB_INTERVAL_SECONDS = 30
FOOTER = "Pixl-9000 • Verlosung"

log = logging.getLogger("pixl9000.giveaways")


class GiveawayView(discord.ui.View):
    """Teilnahme-Button. Die custom_id enthält die Verlosungs-ID und ist persistent."""

    def __init__(self, cog: GiveawaysCog, giveaway_id: int) -> None:
        super().__init__(timeout=None)
        self.cog = cog
        self.giveaway_id = giveaway_id

        join = discord.ui.Button(
            label="Teilnehmen / austragen",
            emoji="🎉",
            style=discord.ButtonStyle.primary,
            custom_id=f"pixl-giveaway:{giveaway_id}:join",
        )
        join.callback = self._join
        self.add_item(join)

    async def _join(self, interaction: discord.Interaction) -> None:
        await self.cog.handle_join(interaction, self.giveaway_id)


class GiveawaysCog(commands.Cog, name="Giveaways"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot
        self._job = BackgroundJob(
            "giveaways",
            JOB_INTERVAL_SECONDS,
            self._draw_due,
            self.bot.wait_until_ready,
        )

    async def cog_load(self) -> None:
        for record in open_giveaways(self._data):
            self.bot.add_view(
                GiveawayView(self, int(record["id"])),
                message_id=int(record["message_id"]),
            )

        self._job.start()

    def cog_unload(self) -> None:
        self._job.stop()

    @property
    def _store(self):
        return self.bot.stores.giveaways

    @property
    def _data(self) -> dict[str, Any]:
        return self._store.data

    @app_commands.command(name="verlosung-erstellen", description="Startet eine Verlosung mit Teilnahme-Button.")
    @app_commands.describe(
        preis="Was verlost wird",
        gewinner="Anzahl der Gewinner (1 bis 20)",
        dauer="Laufzeit, z. B. 1h oder 3d",
        kanal="Optional. Kanal für die Verlosung, Standard ist dieser Kanal",
    )
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def giveaway_create(
        self,
        interaction: discord.Interaction,
        preis: str,
        gewinner: app_commands.Range[int, 1, 20],
        dauer: str,
        kanal: discord.TextChannel | None = None,
    ) -> None:
        target = kanal or interaction.channel

        if not isinstance(target, discord.TextChannel):
            await respond(interaction, "Verlosungen können nur in Textkanälen gestartet werden.")
            return

        now = utc_now()

        try:
            duration = parse_duration(dauer)

            with self._store.transaction() as data:
                record = create_giveaway(
                    data,
                    channel_id=target.id,
                    host_id=interaction.user.id,
                    prize=preis,
                    winners=gewinner,
                    duration=duration,
                    now=now,
                )
        except ValidationError as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        view = GiveawayView(self, int(record["id"]))

        try:
            message = await target.send(embed=self._render(record), view=view)
            with self._store.transaction() as data:
                find_giveaway(data, int(record["id"]))["message_id"] = message.id
        except (discord.HTTPException, PersistenceError) as error:
            log.error("Verlosung #%s konnte nicht veröffentlicht werden: %s", record["id"], error)
            await respond(interaction, "Die Verlosung konnte nicht veröffentlicht werden.")
            return

        self.bot.add_view(view, message_id=message.id)
        await respond(interaction, f"Verlosung #{record['id']} läuft in {target.mention}.")

    @app_commands.command(name="verlosung-beenden", description="Beendet eine Verlosung sofort und zieht die Gewinner.")
    @app_commands.describe(nummer="Nummer der Verlosung")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def giveaway_end(self, interaction: discord.Interaction, nummer: int) -> None:
        try:
            with self._store.transaction() as data:
                record = find_giveaway(data, nummer)

                if record.get("ended"):
                    raise ValidationError("Diese Verlosung ist bereits beendet.")

                draw(record)
                snapshot = copy.deepcopy(record)
        except (NotFoundError, ValidationError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await self._publish_result(snapshot, rerolled=False)
        await respond(interaction, f"Verlosung #{nummer} wurde beendet.")

    @app_commands.command(name="verlosung-neu-ziehen", description="Zieht neue Gewinner einer beendeten Verlosung.")
    @app_commands.describe(nummer="Nummer der Verlosung")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def giveaway_reroll(self, interaction: discord.Interaction, nummer: int) -> None:
        try:
            with self._store.transaction() as data:
                record = find_giveaway(data, nummer)
                reroll(record)
                snapshot = copy.deepcopy(record)
        except (NotFoundError, ValidationError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await self._publish_result(snapshot, rerolled=True)
        await respond(interaction, f"Neue Gewinner für Verlosung #{nummer} wurden gezogen.")

    async def handle_join(self, interaction: discord.Interaction, giveaway_id: int) -> None:
        try:
            with self._store.transaction() as data:
                record = find_giveaway(data, giveaway_id)
                joined = toggle_entry(record, interaction.user.id)
                snapshot = copy.deepcopy(record)
        except (NotFoundError, ValidationError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        text = "Du nimmst jetzt teil." if joined else "Du bist nicht mehr dabei."
        await respond(interaction, text)

        await self._refresh(snapshot)

    async def _draw_due(self) -> None:
        now = utc_now()

        if not due_giveaways(self._data, now):
            return

        with self._store.transaction() as data:
            snapshots: list[dict[str, Any]] = []

            for record in due_giveaways(data, now):
                draw(record)
                snapshots.append(copy.deepcopy(record))

        for snapshot in snapshots:
            await self._publish_result(snapshot, rerolled=False)

    async def _refresh(self, record: dict[str, Any]) -> None:
        channel = self.bot.get_channel(int(record["channel_id"]))

        if not isinstance(channel, discord.TextChannel) or not record.get("message_id"):
            return

        try:
            message = await channel.fetch_message(int(record["message_id"]))
            await message.edit(embed=self._render(record))
        except discord.HTTPException as error:
            log.warning("Verlosung #%s konnte nicht aktualisiert werden: %s", record.get("id"), error)

    async def _publish_result(self, record: dict[str, Any], *, rerolled: bool) -> None:
        channel = self.bot.get_channel(int(record["channel_id"]))

        if not isinstance(channel, discord.TextChannel):
            return

        winners = [int(value) for value in record.get("winner_ids", [])]
        mentions = " ".join(f"<@{user_id}>" for user_id in winners)
        prefix = "Neue Gewinner" if rerolled else "Gewinner"

        if winners:
            text = f"🎉 {prefix} der Verlosung #{record['id']} ({record['prize']}): {mentions}"
        else:
            text = f"Für Verlosung #{record['id']} ({record['prize']}) gab es keine Teilnehmer."

        try:
            if record.get("message_id"):
                message = await channel.fetch_message(int(record["message_id"]))
                await message.edit(embed=self._render(record), view=None)
            await channel.send(text, allowed_mentions=discord.AllowedMentions(users=True, roles=False, everyone=False))
        except discord.HTTPException as error:
            log.warning("Verlosungsergebnis #%s konnte nicht gesendet werden: %s", record.get("id"), error)

    def _render(self, record: dict[str, Any]) -> discord.Embed:
        ended = bool(record.get("ended"))
        ends_at = datetime.fromisoformat(record["ends_at"])
        embed = make_embed(
            f"🎉 Verlosung #{record['id']}: {record['prize']}",
            None,
            "neutral" if ended else "voice",
            footer=FOOTER,
        )
        embed.add_field(name="Gewinner", value=str(record["winners"]))
        embed.add_field(name="Teilnehmer", value=str(len(record.get("entrants", []))))

        if ended:
            winners = record.get("winner_ids", [])
            embed.add_field(
                name="Ergebnis",
                value=" ".join(f"<@{value}>" for value in winners) or "Keine Teilnehmer",
                inline=False,
            )
        else:
            embed.add_field(name="Endet", value=discord.utils.format_dt(ends_at, style="R"))

        return embed


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(GiveawaysCog(bot))
