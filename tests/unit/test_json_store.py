import pytest

from pixl9000.core.errors import PersistenceError
from pixl9000.infrastructure.persistence.json_store import (
    backup_file,
    read_json,
    write_json_atomic,
)
from pixl9000.infrastructure.persistence.repositories import moderation_repository


def test_roundtrip_keeps_umlauts(tmp_path):
    path = tmp_path / "data.json"

    write_json_atomic(path, {"name": "Grüße ✓"})

    assert read_json(path, None) == {"name": "Grüße ✓"}
    assert "Grüße" in path.read_text(encoding="utf-8")


def test_no_temp_files_remain(tmp_path):
    write_json_atomic(tmp_path / "data.json", {"a": 1})

    assert [path.name for path in tmp_path.iterdir()] == ["data.json"]


def test_invalid_json_is_reported_with_file_name(tmp_path):
    path = tmp_path / "bot_data.json"
    path.write_text("{kaputt", encoding="utf-8")

    with pytest.raises(PersistenceError, match="bot_data.json"):
        read_json(path, {})


def test_missing_file_returns_default(tmp_path):
    assert read_json(tmp_path / "fehlt.json", {"x": 1}) == {"x": 1}


def test_repository_load_does_not_create_missing_file(tmp_path):
    repo = moderation_repository(tmp_path)

    data = repo.load()

    assert data["next_case_id"] == 1
    assert not repo.path.exists()


def test_repository_save_and_reload(tmp_path):
    repo = moderation_repository(tmp_path)
    data = repo.load()
    data["next_case_id"] = 9

    repo.save(data)

    assert repo.load()["next_case_id"] == 9


def test_backup_copies_file_before_migration(tmp_path):
    path = tmp_path / "moderation_data.json"
    path.write_text('{"a": 1}', encoding="utf-8")

    backup = backup_file(path)

    assert backup is not None
    assert backup.name.startswith("moderation_data.backup-")
    assert backup.read_text(encoding="utf-8") == '{"a": 1}'


def test_backup_of_missing_file_returns_none(tmp_path):
    assert backup_file(tmp_path / "x.json") is None
