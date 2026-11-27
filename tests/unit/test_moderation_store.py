import pytest

from pixl9000.core.errors import PersistenceError
from pixl9000.infrastructure.persistence.moderation_store import ModerationStore
from pixl9000.infrastructure.persistence.repositories import moderation_repository
from pixl9000.infrastructure.persistence.sqlite_store import database_path


class _FailingRepository:
    def __init__(self, data):
        self.data = data
        self.saves = 0

    def load(self):
        return self.data

    def save(self, data):
        self.saves += 1
        raise PersistenceError("Speichern fehlgeschlagen")


def test_load_does_not_create_file_when_nothing_to_repair(tmp_path):
    store = ModerationStore(moderation_repository(tmp_path))

    assert store.data["next_case_id"] == 1
    assert not database_path(tmp_path).exists()


def test_transaction_commits_to_disk(tmp_path):
    store = ModerationStore(moderation_repository(tmp_path))

    with store.transaction() as data:
        data["next_case_id"] = 5

    reloaded = ModerationStore(moderation_repository(tmp_path))
    assert reloaded.data["next_case_id"] == 5


def test_transaction_restores_state_when_body_fails(tmp_path):
    store = ModerationStore(moderation_repository(tmp_path))

    with pytest.raises(RuntimeError), store.transaction() as data:
        data["cases"].append({"id": 1})
        raise RuntimeError("boom")

    assert store.data["cases"] == []
    assert not database_path(tmp_path).exists()


def test_transaction_restores_state_when_save_fails():
    repository = _FailingRepository({"next_case_id": 1, "cases": [], "warnings": {}, "temporary_bans": []})
    store = ModerationStore(repository)

    with pytest.raises(PersistenceError), store.transaction() as data:
        data["next_case_id"] = 2

    assert store.data["next_case_id"] == 1
    assert repository.saves == 1
