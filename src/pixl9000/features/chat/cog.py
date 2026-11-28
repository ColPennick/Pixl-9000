"""KI-Chat über den lokalen LM-Studio-Server."""

from __future__ import annotations

import asyncio
import logging
import random
from datetime import datetime
from typing import TYPE_CHECKING

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.core.errors import NotFoundError, PersistenceError, ValidationError
from pixl9000.core.time import utc_now
from pixl9000.domain.chat.rules import (
    build_payload,
    build_prompt,
    extract_answer,
    guide_query,
    should_answer,
    system_prompt_for,
)
from pixl9000.domain.common.text import split_message
from pixl9000.domain.conversations.rules import (
    active_session,
    end_session,
    record_turn,
    start_session,
    sweep_expired,
)
from pixl9000.domain.conversations.rules import history as conversation_history
from pixl9000.domain.custom_commands.triggers import find_trigger
from pixl9000.infrastructure.discord.responses import respond, send_storage_error
from pixl9000.infrastructure.llm.lm_studio import LlmHttpError, request_completion

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

log = logging.getLogger("pixl9000.chat")


class ChatCog(commands.Cog, name="Chat"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot

    def _offline_reply(self) -> str:
        return random.choice(self.bot.text_resources.offline_replies)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or self.bot.user is None:
            return

        # Custom-Command-Aufrufe in Servern gehören dem CustomCommandsCog.
        if message.guild is not None and find_trigger(
            message.content, self.bot.bot_data_store.data["custom_commands"]
        ):
            return

        settings = self.bot.settings
        mentioned = self.bot.user in message.mentions
        session = active_session(
            self.bot.stores.conversations.data,
            message.channel.id,
            message.author.id,
            utc_now(),
        )

        if session is None and not should_answer(message.content, settings.command, mentioned=mentioned):
            return

        prompt = build_prompt(
            message.content,
            command=settings.command,
            bot_id=self.bot.user.id,
            mentioned=mentioned,
        )

        if not prompt:
            if session is None:
                await message.reply(random.choice(self.bot.text_resources.empty_prompt_replies))
            return

        history = conversation_history(session) if session is not None else []

        payload = build_payload(
            model=settings.model,
            system_prompt=system_prompt_for(
                guide_query(prompt, history),
                self.bot.text_resources.system_prompt,
                self.bot.text_resources.bot_guide,
            ),
            prompt=prompt,
            temperature=settings.temperature,
            top_p=settings.top_p,
            max_tokens=settings.max_tokens,
            repeat_penalty=settings.repeat_penalty,
            history=history,
        )

        try:
            async with message.channel.typing(), self.bot.ai_presence.request():
                result = await request_completion(
                    settings.lm_studio_url,
                    payload,
                    settings.request_timeout,
                )

            answer = extract_answer(result)

            if not answer:
                await message.reply(self._offline_reply())
                return

            await self._send_answer(message, answer)

            if session is not None:
                self._remember(message, prompt, answer)

        except LlmHttpError as error:
            log.error("LM-Studio-Fehler: %s", error)
            await message.reply(self._offline_reply())

        except aiohttp.ClientConnectorError as error:
            log.error("LLM-Server nicht erreichbar: %s", error)
            await message.reply(self._offline_reply())

        except (asyncio.TimeoutError, TimeoutError) as error:
            log.error("Zeitüberschreitung beim LLM-Server: %s", error)
            await message.reply(self._offline_reply())

        except aiohttp.ContentTypeError as error:
            log.error("Ungültige Antwort des LLM-Servers: %s", error)
            await message.reply(self._offline_reply())

        except aiohttp.ClientError as error:
            log.error("HTTP-/Netzwerkfehler: %s: %s", type(error).__name__, error)
            await message.reply(self._offline_reply())

        except discord.HTTPException as error:
            log.error("Discord-Fehler: %s: %s", type(error).__name__, error)

        except Exception:
            log.exception("Interner Fehler bei der Chat-Antwort")

            try:
                await message.reply(self._offline_reply())
            except discord.HTTPException:
                pass

    async def _send_answer(self, message: discord.Message, answer: str) -> None:
        for index, part in enumerate(split_message(answer, self.bot.settings.message_chunk_size)):
            if index == 0:
                await message.reply(part)
            else:
                await message.channel.send(part)

    def _remember(self, message: discord.Message, prompt: str, answer: str) -> None:
        try:
            with self.bot.stores.conversations.transaction() as data:
                record_turn(
                    data,
                    channel_id=message.channel.id,
                    user_id=message.author.id,
                    user_text=prompt,
                    answer=answer,
                    now=utc_now(),
                )
        except (NotFoundError, PersistenceError) as error:
            log.warning("Gesprächsverlauf nicht gespeichert: %s", error)

    @app_commands.command(name="gespraech-starten", description="Startet ein Gespräch in diesem Kanal ohne Auslöser.")
    async def conversation_start(self, interaction: discord.Interaction) -> None:
        if interaction.channel_id is None:
            await respond(interaction, "Hier kann kein Gespräch gestartet werden.")
            return

        try:
            with self.bot.stores.conversations.transaction() as data:
                sweep_expired(data, utc_now())
                start_session(
                    data,
                    channel_id=interaction.channel_id,
                    user_id=interaction.user.id,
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
            "Gespräch gestartet. Schreib in diesem Kanal einfach weiter. Mit /gespraech-beenden endest du es.",
        )

    @app_commands.command(name="gespraech-beenden", description="Beendet dein Gespräch in diesem Kanal.")
    async def conversation_end(self, interaction: discord.Interaction) -> None:
        if interaction.channel_id is None:
            await respond(interaction, "Hier läuft kein Gespräch.")
            return

        try:
            with self.bot.stores.conversations.transaction() as data:
                ended = end_session(data, interaction.channel_id, interaction.user.id)
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        text = "Gespräch beendet. Der Verlauf wurde gelöscht." if ended else "In diesem Kanal läuft kein Gespräch."
        await respond(interaction, text)

    @app_commands.command(name="gespraech-status", description="Zeigt den Stand deines Gesprächs in diesem Kanal.")
    async def conversation_status(self, interaction: discord.Interaction) -> None:
        if interaction.channel_id is None:
            await respond(interaction, "Hier läuft kein Gespräch.")
            return

        session = active_session(
            self.bot.stores.conversations.data,
            interaction.channel_id,
            interaction.user.id,
            utc_now(),
        )

        if session is None:
            await respond(interaction, "In diesem Kanal läuft kein Gespräch.")
            return

        started = datetime.fromisoformat(session["started_at"])
        turns = len(session["messages"]) // 2
        await respond(
            interaction,
            f"Gespräch aktiv seit <t:{int(started.timestamp())}:R>. Bisher {turns} Antworten im Verlauf.",
        )


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(ChatCog(bot))
