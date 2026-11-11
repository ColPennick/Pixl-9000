"""Dokumentspeicher mit Transaktion: scheitert das Speichern, wird der Stand zurückgesetzt."""

from __future__ import annotations

import copy
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Protocol


class DocumentRepository(Protocol):
    def load(self) -> dict[str, Any]: ...

    def save(self, data: dict[str, Any]) -> None: ...


class DocumentStore:
    def __init__(self, repository: DocumentRepository) -> None:
        self._repository = repository
        self.data = repository.load()

    @contextmanager
    def transaction(self) -> Iterator[dict[str, Any]]:
        snapshot = copy.deepcopy(self.data)

        try:
            yield self.data
            self._repository.save(self.data)
        except BaseException:
            self.data = snapshot
            raise
