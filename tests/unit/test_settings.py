import json

import pytest

from pixl9000.core.errors import ConfigError
from pixl9000.core.settings import load_settings


def _write_config(tmp_path, **overrides):
    config = {
        "discord_token": "abc",
        "lm_studio_url": "http://127.0.0.1:1234/v1/chat/completions",
        "model": "modell",
        **overrides,
    }
    (tmp_path / "config.json").write_text(json.dumps(config), encoding="utf-8")


@pytest.fixture(autouse=True)
def _no_env_token(monkeypatch):
    monkeypatch.delenv("DISCORD_TOKEN", raising=False)


def test_loads_values_and_defaults(tmp_path):
    _write_config(tmp_path)

    settings = load_settings(tmp_path)

    assert settings.discord_token == "abc"
    assert settings.max_tokens == 700
    assert settings.command == "!ai"


def test_environment_token_overrides_config(tmp_path, monkeypatch):
    monkeypatch.setenv("DISCORD_TOKEN", "aus-umgebung")
    _write_config(tmp_path)

    assert load_settings(tmp_path).discord_token == "aus-umgebung"


def test_token_is_read_from_dotenv(tmp_path):
    _write_config(tmp_path, discord_token="")
    (tmp_path / ".env").write_text('# Kommentar\nDISCORD_TOKEN="aus-dotenv"\n', encoding="utf-8")

    assert load_settings(tmp_path).discord_token == "aus-dotenv"


def test_environment_token_overrides_dotenv(tmp_path, monkeypatch):
    monkeypatch.setenv("DISCORD_TOKEN", "aus-umgebung")
    _write_config(tmp_path, discord_token="")
    (tmp_path / ".env").write_text("DISCORD_TOKEN=aus-dotenv\n", encoding="utf-8")

    assert load_settings(tmp_path).discord_token == "aus-umgebung"


def test_missing_token_points_to_dotenv(tmp_path):
    _write_config(tmp_path, discord_token="")

    with pytest.raises(ConfigError, match=r"\.env"):
        load_settings(tmp_path)


def test_missing_required_setting_is_reported(tmp_path):
    _write_config(tmp_path, model="")

    with pytest.raises(ConfigError, match="model"):
        load_settings(tmp_path)


def test_out_of_range_value_is_reported(tmp_path):
    _write_config(tmp_path, top_p=1.5)

    with pytest.raises(ConfigError, match="top_p"):
        load_settings(tmp_path)


def test_invalid_json_is_reported(tmp_path):
    (tmp_path / "config.json").write_text("{", encoding="utf-8")

    with pytest.raises(ConfigError, match="config.json"):
        load_settings(tmp_path)
