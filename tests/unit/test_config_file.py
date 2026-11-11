import json

import pytest

from pixl9000.core.errors import PersistenceError
from pixl9000.infrastructure.persistence.config_file import (
    read_config_value,
    write_config_value,
)


def test_write_sets_key_and_keeps_other_settings(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"discord_token": "abc", "model": "m"}), encoding="utf-8")

    write_config_value(path, "serverlog_channel_id", 123)

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data == {"discord_token": "abc", "model": "m", "serverlog_channel_id": 123}
    assert read_config_value(path, "serverlog_channel_id") == 123


def test_write_none_removes_key(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"serverlog_channel_id": 1, "model": "m"}), encoding="utf-8")

    write_config_value(path, "serverlog_channel_id", None)

    assert json.loads(path.read_text(encoding="utf-8")) == {"model": "m"}


def test_write_creates_backup_before_changing(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"model": "m"}), encoding="utf-8")

    write_config_value(path, "serverlog_channel_id", 5)

    backups = list(tmp_path.glob("config.backup-*.json"))
    assert len(backups) == 1
    assert json.loads(backups[0].read_text(encoding="utf-8")) == {"model": "m"}


def test_read_missing_file_returns_none(tmp_path):
    assert read_config_value(tmp_path / "config.json", "serverlog_channel_id") is None


def test_non_object_config_is_rejected(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("[1, 2]", encoding="utf-8")

    with pytest.raises(PersistenceError):
        read_config_value(path, "x")
