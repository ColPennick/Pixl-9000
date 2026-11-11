"""Moderationsdaten: Dokumentspeicher mit Reparatur der Warnungsstruktur beim Laden."""

from __future__ import annotations

from pixl9000.domain.moderation.warnings import repair_warning_data
from pixl9000.infrastructure.persistence.document_store import (
    DocumentRepository,
    DocumentStore,
)

__all__ = ["DocumentRepository", "ModerationStore"]


class ModerationStore(DocumentStore):
    def __init__(self, repository: DocumentRepository) -> None:
        super().__init__(repository)

        if repair_warning_data(self.data):
            repository.save(self.data)
