import pytest

from pixl9000.core.errors import PersistenceError
from pixl9000.infrastructure.persistence.repositories import load_text_resources

TEXTS = {
    "system_prompt.txt": "System",
    "offline_replies.txt": "Offline",
    "empty_prompt_replies.txt": "Leer",
    "bot_guide.txt": "Befehle",
}


def _write(directory, texts=TEXTS):
    directory.mkdir(parents=True, exist_ok=True)
    for name, text in texts.items():
        (directory / name).write_text(text, encoding="utf-8")


def test_existing_files_are_loaded(tmp_path):
    _write(tmp_path)

    resources = load_text_resources(tmp_path, tmp_path)

    assert resources.system_prompt == "System"
    assert resources.offline_replies == ["Offline"]
    assert resources.bot_guide == "Befehle"


def test_missing_files_are_seeded_from_defaults(tmp_path):
    data_dir = tmp_path / "data"
    defaults = tmp_path / "defaults"
    _write(defaults)
    data_dir.mkdir()

    resources = load_text_resources(data_dir, defaults)

    assert resources.bot_guide == "Befehle"
    assert (data_dir / "bot_guide.txt").read_text(encoding="utf-8") == "Befehle"


def test_existing_custom_file_is_not_overwritten(tmp_path):
    data_dir = tmp_path / "data"
    defaults = tmp_path / "defaults"
    _write(defaults)
    _write(data_dir, {"system_prompt.txt": "Eigener Prompt"})

    resources = load_text_resources(data_dir, defaults)

    assert resources.system_prompt == "Eigener Prompt"
    assert (data_dir / "system_prompt.txt").read_text(encoding="utf-8") == "Eigener Prompt"


def test_empty_file_falls_back_to_default(tmp_path):
    data_dir = tmp_path / "data"
    defaults = tmp_path / "defaults"
    _write(defaults)
    _write(data_dir, {"bot_guide.txt": "  \n"})

    resources = load_text_resources(data_dir, defaults)

    assert resources.bot_guide == "Befehle"


def test_missing_default_aborts_startup(tmp_path):
    with pytest.raises(PersistenceError):
        load_text_resources(tmp_path, tmp_path)
