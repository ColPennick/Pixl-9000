"""Starboard: Reaktionen zählen und Nachrichten ab der Schwelle hervorheben."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.core.errors import NotFoundError, PersistenceError, ValidationError
from pixl9000.domain.common.text import truncate
from pixl9000.domain.starboard.rules import (
    configure,
    count_stars,
    entry_for,
    is_excluded,
    record_post,
    toggle_excluded,
    update_stars,
)
from pixl9000.infrastructure.discord.embeds import make_embed
from pixl9000.infrastructure.discord.responses import respond, send_storage_error

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

FOOTER = "Pixl-9000 • Starboard"
DEFAULT_THRESHOLD = 3
DEFAULT_EMOJI = "⭐"#ToDo: Statt explizitem Emoji Gesamtemojis zählen und/oder mehrere Emojis unterstützen?
REACTOR_LIMIT = 500

log = logging.getLogger("pixl9000.starboard")


class StarboardCog(commands.Cog, name="Starboard"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot

    @property
    def _store(self):
        return self.bot.stores.starboard

    @property
    def _data(self) -> dict[str, Any]:
        return self._store.data

    @app_commands.command(name="starboard-einrichten", description="Richtet das Starboard ein.")
    @app_commands.describe(
        kanal="Kanal, in dem hervorgehobene Nachrichten erscheinen",
        schwelle="Anzahl der Reaktionen bis zur Hervorhebung (1 bis 50)",
        emoji="Emoji, das gezählt wird",
    )
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def starboard_setup(
        self,
        interaction: discord.Interaction,
        kanal: discord.TextChannel,
        schwelle: app_commands.Range[int, 1, 50] = DEFAULT_THRESHOLD,
        emoji: str = DEFAULT_EMOJI,
    ) -> None:
        try:
            with self._store.transaction() as data:
                configure(data, channel_id=kanal.id, emoji=emoji, threshold=schwelle)
        except ValidationError as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(
            interaction,
            f"Starboard in {kanal.mention} aktiv: ab {schwelle} {emoji} wird hervorgehoben.",
        )

    @app_commands.command(name="starboard-ausschliessen", description="Schließt einen Kanal vom Starboard aus oder ein.")
    @app_commands.describe(kanal="Kanal, dessen Reaktionen ignoriert werden sollen")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def starboard_exclude(self, interaction: discord.Interaction, kanal: discord.TextChannel) -> None:
        try:
            with self._store.transaction() as data:
                excluded = toggle_excluded(data, kanal.id)
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        state = "vom Starboard ausgeschlossen" if excluded else "wieder im Starboard berücksichtigt"
        await respond(interaction, f"{kanal.mention} ist jetzt {state}.")

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent) -> None:
        await self._evaluate(payload)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent) -> None:
        await self._evaluate(payload)

    async def _evaluate(self, payload: discord.RawReactionActionEvent) -> None:
        data = self._data
        starboard_channel_id = data.get("channel_id")

        if (
            payload.guild_id != self.bot.settings.discord_server_id
            or not starboard_channel_id
            or str(payload.emoji) != data.get("emoji", DEFAULT_EMOJI)
            or payload.channel_id == int(starboard_channel_id)
            or is_excluded(data, payload.channel_id)
        ):
            return

        source = await self._messageable(payload.channel_id)
        starboard = await self._messageable(int(starboard_channel_id))

        if source is None or starboard is None:
            return

        try:
            message = await source.fetch_message(payload.message_id)
        except discord.HTTPException:
            return

        stars = await self._count(message, data)
        threshold = int(data.get("threshold", DEFAULT_THRESHOLD))
        entry = entry_for(data, message.id)

        if entry is None:
            if stars >= threshold:
                await self._post(message, starboard, stars)
            return

        await self._update(message, starboard, entry, stars)

    async def _count(self, message: discord.Message, data: dict[str, Any]) -> int:
        emoji = data.get("emoji", DEFAULT_EMOJI)

        for reaction in message.reactions:
            if str(reaction.emoji) != emoji:
                continue

            reactors = [user async for user in reaction.users(limit=REACTOR_LIMIT)]
            return count_stars(
                [user.id for user in reactors],
                author_id=message.author.id,
                bot_ids={user.id for user in reactors if user.bot},
                ignore_self=bool(data.get("ignore_self", True)),
                ignore_bots=bool(data.get("ignore_bots", True)),
            )

        return 0

    async def _post(self, message: discord.Message, starboard: discord.abc.Messageable, stars: int) -> None:
        emoji = self._data.get("emoji", DEFAULT_EMOJI)

        try:
            sent = await starboard.send(
                content=self._content(message, emoji, stars),
                embed=self._embed(message),
                allowed_mentions=discord.AllowedMentions.none(),
            )
            with self._store.transaction() as data:
                record_post(
                    data,
                    message_id=message.id,
                    origin_channel_id=message.channel.id,
                    starboard_message_id=sent.id,
                    stars=stars,
                )
        except (discord.HTTPException, PersistenceError) as error:
            log.error("Starboard-Eintrag für %s fehlgeschlagen: %s", message.id, error)

    async def _update(
        self,
        message: discord.Message,
        starboard: discord.abc.Messageable,
        entry: dict[str, Any],
        stars: int,
    ) -> None:
        if int(entry.get("stars", 0)) == stars:
            return

        emoji = self._data.get("emoji", DEFAULT_EMOJI)

        try:
            starred = await starboard.fetch_message(int(entry["starboard_message_id"]))
            await starred.edit(content=self._content(message, emoji, stars))
            with self._store.transaction() as data:
                update_stars(data, message.id, stars)
        except (discord.HTTPException, NotFoundError, PersistenceError) as error:
            log.warning("Starboard-Eintrag für %s nicht aktualisiert: %s", message.id, error)

    def _content(self, message: discord.Message, emoji: str, stars: int) -> str:
        return f"{emoji} **{stars}** • {message.channel.mention}"

    def _embed(self, message: discord.Message) -> discord.Embed:
        embed = make_embed(
            truncate(message.author.display_name, 200),
            truncate(message.content or "*Kein Text*", 2000) + f"\n\n[Zur Nachricht]({message.jump_url})",
            "voice",
            footer=FOOTER,
        )

        for attachment in message.attachments:
            if attachment.content_type and attachment.content_type.startswith("image/"):
                embed.set_image(url=attachment.url)
                break

        return embed

    async def _messageable(self, channel_id: int) -> discord.abc.Messageable | None:
        channel = self.bot.get_channel(channel_id)

        if channel is None:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except discord.HTTPException:
                return None

        return channel if isinstance(channel, discord.abc.Messageable) else None


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(StarboardCog(bot))
