"""Merkt sich Moderationsaktionen des Bots, damit Serverlog-Listener sie nicht doppelt melden."""

from __future__ import annotations

import time
from collections.abc import Callable


class InternalActionTracker:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._actions: dict[tuple[str, int], float] = {}

    def remember(self, action: str, target_id: int) -> None:
        self._actions[(action, int(target_id))] = self._clock()

    def was_recent(self, action: str, target_id: int, maximum_age: float = 10) -> bool:
        timestamp = self._actions.pop((action, int(target_id)), None)

        if timestamp is None:
            return False

        return self._clock() - timestamp <= maximum_age
