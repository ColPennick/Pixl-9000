"""Auto-Clean: entfernt alte Nachrichten in konfigurierten Kanälen, unter Beachtung der Schutzregeln."""

from __future__ import annotations

import asyncio
import copy
import logging
from datetime import datetime
from typing import TYPE_CHECKING, Any

import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.core.errors import NotFoundError, PersistenceError, ValidationError
from pixl9000.core.time import utc_now
from pixl9000.domain.autoclean.rules import (
    create_rule,
    cutoff,
    is_protected,
    remove_rule,
)
from pixl9000.features.moderation.serverlog import send_serverlog
from pixl9000.infrastructure.discord.embeds import make_embed
from pixl9000.infrastructure.discord.jobs import BackgroundJob
from pixl9000.infrastructure.discord.responses import respond, send_storage_error

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

JOB_INTERVAL_SECONDS = 600
PURGE_LIMIT = 500
MARK_FORGET_SECONDS = 60
log = logging.getLogger("pixl9000.autoclean")


class AutoCleanCog(commands.Cog, name="AutoClean"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot
        self._job = BackgroundJob(
            "autoclean",
            JOB_INTERVAL_SECONDS,
            self._run_rules,
            self.bot.wait_until_ready,
        )

    async def cog_load(self) -> None:
        self._job.start()

    def cog_unload(self) -> None:
        self._job.stop()

    @property
    def _store(self):
        return self.bot.stores.autoclean

    @property
    def _data(self) -> dict[str, Any]:
        return self._store.data

    @app_commands.command(name="autoclean-regel", description="Legt fest, dass alte Nachrichten in einem Kanal gelöscht werden.")
    @app_commands.describe(
        kanal="Kanal, der bereinigt wird",
        alter_stunden="Nachrichten, die älter sind als diese Stundenzahl (1 bis 720)",
        bots_einbeziehen="Ob Nachrichten von Bots ebenfalls gelöscht werden",
    )
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def autoclean_create(
        self,
        interaction: discord.Interaction,
        kanal: discord.TextChannel,
        alter_stunden: app_commands.Range[int, 1, 720],
        bots_einbeziehen: bool = False,
    ) -> None:
        try:
            with self._store.transaction() as data:
                record = create_rule(
                    data,
                    channel_id=kanal.id,
                    age_hours=alter_stunden,
                    include_bots=bots_einbeziehen,
                    created_by=interaction.user.id,
                    now=utc_now(),
                )
        except ValidationError as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(
            interaction,
            f"Regel #{record['id']} aktiv: Nachrichten in {kanal.mention} werden nach {alter_stunden} Stunden entfernt. "
            "Angepinnte Nachrichten und Team-Nachrichten bleiben erhalten.",
        )

    @app_commands.command(name="autoclean-entfernen", description="Entfernt eine Auto-Clean-Regel.")
    @app_commands.describe(nummer="Nummer der Regel aus /autoclean-liste")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def autoclean_remove(self, interaction: discord.Interaction, nummer: int) -> None:
        try:
            with self._store.transaction() as data:
                remove_rule(data, nummer)
        except NotFoundError as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(interaction, f"Regel #{nummer} wurde entfernt.")

    @app_commands.command(name="autoclean-liste", description="Zeigt alle Auto-Clean-Regeln.")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def autoclean_list(self, interaction: discord.Interaction) -> None:
        rules = self._data.get("rules", [])

        if not rules:
            await respond(interaction, "Es gibt keine Auto-Clean-Regeln.")
            return

        lines = [
            f"#{rule['id']}: <#{rule['channel_id']}> nach {rule['age_hours']} Stunden"
            + (" (Bots eingeschlossen)" if rule.get("include_bots") else "")
            for rule in rules
        ]
        await respond(interaction, "\n".join(lines))

    async def _run_rules(self) -> None:
        now = utc_now()

        for rule in [copy.deepcopy(rule) for rule in self._data.get("rules", [])]:
            channel = self.bot.get_channel(int(rule["channel_id"]))

            if not isinstance(channel, discord.TextChannel):
                continue

            await self._clean(channel, rule, now)

    async def _clean(self, channel: discord.TextChannel, rule: dict[str, Any], now: datetime) -> None:
        marked: set[int] = set()

        def check(message: discord.Message) -> bool:
            protected = is_protected(
                pinned=message.pinned,
                author_is_bot=message.author.bot,
                author_is_staff=self._is_staff(message),
                rule=rule,
            )

            if not protected:
                # Vor dem Löschen markieren, damit der Moderations-Log die Nachricht nicht doppelt meldet.
                marked.add(message.id)
                self.bot.bulk_delete_message_ids.add(message.id)

            return not protected

        try:
            deleted = await channel.purge(
                before=cutoff(rule, now),
                limit=PURGE_LIMIT,
                check=check,
                reason=f"Auto-Clean-Regel #{rule['id']}",
            )
        except discord.HTTPException as error:
            log.warning("Auto-Clean in %s fehlgeschlagen: %s", channel.id, error)
            return
        finally:
            asyncio.create_task(self._forget_marked(marked))

        if deleted:
            await self._report(channel, rule, len(deleted))

    async def _forget_marked(self, ids: set[int]) -> None:
        await asyncio.sleep(MARK_FORGET_SECONDS)
        self.bot.bulk_delete_message_ids.difference_update(ids)

    def _is_staff(self, message: discord.Message) -> bool:
        author = message.author

        return isinstance(author, discord.Member) and author.guild_permissions.manage_messages

    async def _report(self, channel: discord.TextChannel, rule: dict[str, Any], count: int) -> None:
        guild = channel.guild
        embed = make_embed(
            "🧹 Auto-Clean",
            f"In {channel.mention} wurden **{count}** Nachrichten entfernt (Regel #{rule['id']}).",
            "warning",
            footer="Pixl-9000 • Serverlog",
        )
        await send_serverlog(self.bot, guild, embed)


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(AutoCleanCog(bot))
