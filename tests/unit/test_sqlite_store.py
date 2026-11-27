import pytest

from pixl9000.core.errors import PersistenceError
from pixl9000.infrastructure.persistence.sqlite_store import (
    database_path,
    import_json_documents,
    read_document,
    write_document,
)


def test_roundtrip_keeps_umlauts(tmp_path):
    path = database_path(tmp_path)

    write_document(path, "polls_data.json", {"name": "Grüße ✓"})

    assert read_document(path, "polls_data.json") == {"name": "Grüße ✓"}


def test_missing_database_returns_none_without_creating_it(tmp_path):
    path = database_path(tmp_path)

    assert read_document(path, "polls_data.json") is None
    assert not path.exists()


def test_existing_json_is_imported_once_and_kept(tmp_path):
    (tmp_path / "polls_data.json").write_text('{"next_id": 4}', encoding="utf-8")
    path = database_path(tmp_path)

    import_json_documents(tmp_path)
    write_document(path, "polls_data.json", {"next_id": 9})
    import_json_documents(tmp_path)

    assert read_document(path, "polls_data.json") == {"next_id": 9}
    assert (tmp_path / "polls_data.json").read_text(encoding="utf-8") == '{"next_id": 4}'


def test_invalid_json_import_is_reported_with_file_name(tmp_path):
    (tmp_path / "tickets_data.json").write_text("{kaputt", encoding="utf-8")

    with pytest.raises(PersistenceError, match="tickets_data.json"):
        import_json_documents(tmp_path)
