import pytest

from pixl9000.core.errors import NotFoundError, ValidationError
from pixl9000.domain.temporary_voice.rules import (
    configure,
    find_channel,
    forget_channel,
    owned_channel,
    register_channel,
    stale_channel_ids,
    transfer_owner,
    validate_limit,
    validate_name,
)


def _data():
    return {
        "creator_channel_id": None,
        "category_id": None,
        "default_limit": 0,
        "channels": [],
    }


def test_configure_stores_values_and_rejects_bad_limit():
    data = _data()

    configure(data, creator_channel_id=1, category_id=2, default_limit=5)

    assert data["creator_channel_id"] == 1
    assert data["category_id"] == 2
    assert data["default_limit"] == 5
    with pytest.raises(ValidationError):
        configure(data, creator_channel_id=1, category_id=None, default_limit=100)


def test_validate_name_strips_and_limits_length():
    assert validate_name("  Lounge  ") == "Lounge"
    with pytest.raises(ValidationError):
        validate_name("   ")
    with pytest.raises(ValidationError):
        validate_name("x" * 101)


def test_validate_limit_bounds():
    assert validate_limit(0) == 0
    assert validate_limit(99) == 99
    with pytest.raises(ValidationError):
        validate_limit(-1)


def test_one_channel_per_owner():
    data = _data()
    register_channel(data, channel_id=10, owner_id=1, created_at="now")

    with pytest.raises(ValidationError):
        register_channel(data, channel_id=11, owner_id=1, created_at="now")

    assert owned_channel(data, 1)["channel_id"] == 10


def test_forget_channel_returns_record_once():
    data = _data()
    register_channel(data, channel_id=10, owner_id=1, created_at="now")

    assert forget_channel(data, 10)["owner_id"] == 1
    assert forget_channel(data, 10) is None
    assert find_channel(data, 10) is None


def test_transfer_owner_moves_ownership():
    data = _data()
    register_channel(data, channel_id=10, owner_id=1, created_at="now")

    transfer_owner(data, 10, 2)

    assert owned_channel(data, 2) is not None
    assert owned_channel(data, 1) is None


def test_transfer_rejects_unknown_channel_and_existing_owner():
    data = _data()
    register_channel(data, channel_id=10, owner_id=1, created_at="now")
    register_channel(data, channel_id=11, owner_id=2, created_at="now")

    with pytest.raises(NotFoundError):
        transfer_owner(data, 99, 3)
    with pytest.raises(ValidationError):
        transfer_owner(data, 10, 2)


def test_stale_channel_ids_lists_missing_channels():
    data = _data()
    register_channel(data, channel_id=10, owner_id=1, created_at="now")
    register_channel(data, channel_id=11, owner_id=2, created_at="now")

    assert stale_channel_ids(data, {10}) == [11]
