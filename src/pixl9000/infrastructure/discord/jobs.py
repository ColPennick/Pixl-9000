"""Verwaltete Hintergrundjobs: genau einmal gestartet, Fehler beenden den Job nicht."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable

log = logging.getLogger("pixl9000.jobs")


class BackgroundJob:
    def __init__(
        self,
        name: str,
        interval_seconds: float,
        action: Callable[[], Awaitable[None]],
        ready: Callable[[], Awaitable[None]],
    ) -> None:
        self.name = name
        self.interval_seconds = interval_seconds
        self._action = action
        self._ready = ready
        self._task: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(self) -> None:
        if not self.running:
            self._task = asyncio.create_task(self._run(), name=f"job:{self.name}")
            log.info("Hintergrundjob gestartet: %s", self.name)

    def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            self._task = None
            log.info("Hintergrundjob beendet: %s", self.name)

    async def _run(self) -> None:
        await self._ready()

        while True:
            try:
                await self._action()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Hintergrundjob '%s' ist fehlgeschlagen.", self.name)

            await asyncio.sleep(self.interval_seconds)
