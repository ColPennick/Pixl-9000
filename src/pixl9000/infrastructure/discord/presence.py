"""KI-Status im Discord-Profil: setzt den Status nur bei echten Zustandswechseln."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import discord

from pixl9000.domain.chat.ai_status import PRESENCE_TEXT, AiState

if TYPE_CHECKING:
    from pixl9000.application import PixlBot


class AiPresence:
    def __init__(self, bot: PixlBot) -> None:
        self._bot = bot
        self._active = 0
        self.state: AiState | None = None

    @property
    def busy(self) -> bool:
        return self._active > 0

    @asynccontextmanager
    async def request(self) -> AsyncIterator[None]:
        self._active += 1

        if self.state is AiState.STANDBY:
            await self.set_state(AiState.LOADING)

        succeeded = False
        try:
            yield
            succeeded = True
        finally:
            self._active -= 1

            if succeeded:
                await self.set_state(AiState.READY)
            elif self._active == 0 and self.state is AiState.LOADING:
                await self.set_state(AiState.STANDBY)

    async def set_state(self, state: AiState) -> None:
        if state is self.state:
            return

        await self._bot.change_presence(activity=discord.CustomActivity(name=PRESENCE_TEXT[state]))
        self.state = state
