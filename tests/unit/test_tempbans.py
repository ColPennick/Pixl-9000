from datetime import datetime, timedelta, timezone

from pixl9000.domain.moderation.tempbans import (
    TIMEOUT_LIMIT,
    add_temporary_ban,
    parse_expires_at,
    read_temporary_ban,
    remove_temporary_ban,
    remove_temporary_bans_for_user,
    timeout_within_limit,
)

EXPIRES = datetime(2030, 1, 1, 12, 0, tzinfo=timezone.utc)


def _data():
    return {"temporary_bans": []}


def test_timeout_limit_is_28_days():
    assert TIMEOUT_LIMIT == timedelta(days=28)
    assert timeout_within_limit(timedelta(days=28))
    assert not timeout_within_limit(timedelta(days=28, seconds=1))


def test_parse_expires_at_assumes_utc_for_naive_values():
    parsed = parse_expires_at("2030-01-01T12:00:00")

    assert parsed == datetime(2030, 1, 1, 12, 0, tzinfo=timezone.utc)


def test_parse_expires_at_rejects_invalid_values():
    assert parse_expires_at(None) is None
    assert parse_expires_at(42) is None
    assert parse_expires_at("kaputt") is None


def test_read_temporary_ban_returns_user_and_expiry():
    entry = {"user_id": "7", "expires_at": EXPIRES.isoformat()}

    assert read_temporary_ban(entry) == (7, EXPIRES)


def test_read_temporary_ban_rejects_incomplete_entries():
    assert read_temporary_ban({"expires_at": EXPIRES.isoformat()}) is None
    assert read_temporary_ban({"user_id": "x", "expires_at": EXPIRES.isoformat()}) is None
    assert read_temporary_ban({"user_id": 1, "expires_at": "kaputt"}) is None


def test_add_temporary_ban_stores_serializable_entry():
    data = _data()

    add_temporary_ban(data, user_id=3, user_name="A#1", expires_at=EXPIRES, case_id=9)

    assert data["temporary_bans"] == [
        {
            "user_id": 3,
            "user_name": "A#1",
            "expires_at": EXPIRES.isoformat(),
            "case_id": 9,
        }
    ]


def test_remove_temporary_ban_removes_matching_entry_only():
    data = _data()
    add_temporary_ban(data, user_id=3, user_name="A", expires_at=EXPIRES, case_id=1)
    add_temporary_ban(data, user_id=4, user_name="B", expires_at=EXPIRES, case_id=2)
    entry = data["temporary_bans"][0]

    remove_temporary_ban(data, entry)

    assert [e["user_id"] for e in data["temporary_bans"]] == [4]


def test_remove_temporary_bans_for_user_handles_string_and_int_ids():
    data = _data()
    add_temporary_ban(data, user_id=3, user_name="A", expires_at=EXPIRES, case_id=1)
    data["temporary_bans"].append({"user_id": "3", "expires_at": EXPIRES.isoformat()})
    add_temporary_ban(data, user_id=4, user_name="B", expires_at=EXPIRES, case_id=2)

    remove_temporary_bans_for_user(data, 3)

    assert [e["user_id"] for e in data["temporary_bans"]] == [4]
