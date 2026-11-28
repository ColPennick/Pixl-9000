import asyncio

import pytest

from pixl9000.domain.chat.ai_status import PRESENCE_TEXT, AiState
from pixl9000.infrastructure.discord.presence import AiPresence


class FakeBot:
    def __init__(self) -> None:
        self.names: list[str] = []

    async def change_presence(self, *, activity) -> None:
        self.names.append(activity.name)


def test_request_on_standby_shows_loading_then_ready():
    bot = FakeBot()
    presence = AiPresence(bot)

    async def scenario() -> None:
        await presence.set_state(AiState.STANDBY)
        async with presence.request():
            assert presence.state is AiState.LOADING
            assert presence.busy
        assert presence.state is AiState.READY
        assert not presence.busy

    asyncio.run(scenario())

    assert bot.names == [
        PRESENCE_TEXT[AiState.STANDBY],
        PRESENCE_TEXT[AiState.LOADING],
        PRESENCE_TEXT[AiState.READY],
    ]


def test_failed_request_on_standby_returns_to_standby():
    presence = AiPresence(FakeBot())

    async def scenario() -> None:
        await presence.set_state(AiState.STANDBY)
        with pytest.raises(RuntimeError):
            async with presence.request():
                raise RuntimeError("LM Studio nicht erreichbar")

    asyncio.run(scenario())

    assert presence.state is AiState.STANDBY
    assert not presence.busy


def test_request_on_ready_sends_no_update():
    bot = FakeBot()
    presence = AiPresence(bot)

    async def scenario() -> None:
        await presence.set_state(AiState.READY)
        async with presence.request():
            pass

    asyncio.run(scenario())

    assert bot.names == [PRESENCE_TEXT[AiState.READY]]
