from datetime import datetime, timedelta, timezone

import pytest

from pixl9000.core.errors import ValidationError
from pixl9000.domain.reminders.rules import (
    claim_due_reminders,
    complete_reminder,
    create_reminder,
    has_due_reminders,
    user_reminders,
)

NOW = datetime(2024, 1, 1, 12, 0, tzinfo=timezone.utc)


def _data():
    return {"next_reminder_id": 1, "reminders": []}


def _make(data, minutes=10, user_id=1):
    return create_reminder(
        data,
        user_id=user_id,
        user_name="Max",
        channel_id=5,
        guild_id=9,
        text="Test",
        duration=timedelta(minutes=minutes),
        now=NOW,
    )


def test_create_increments_id_and_sets_remind_at():
    data = _data()

    reminder = _make(data)

    assert reminder["id"] == 1
    assert data["next_reminder_id"] == 2
    assert data["reminders"] == [reminder]
    assert reminder["remind_at"] == (NOW + timedelta(minutes=10)).isoformat()


def test_rejects_duration_above_one_year():
    with pytest.raises(ValidationError):
        _make(_data(), minutes=366 * 24 * 60)


def test_claim_due_returns_only_due_and_keeps_future_reminders():
    data = _data()
    _make(data, minutes=1)
    later = _make(data, minutes=60)
    now = NOW + timedelta(minutes=5)

    due = claim_due_reminders(data, now, timedelta(minutes=2))

    assert len(due) == 1
    assert len(data["reminders"]) == 2

    complete_reminder(data, due[0]["id"], now)

    assert data["reminders"] == [later]


def test_invalid_entries_are_detected_and_dropped():
    data = _data()
    data["reminders"].append({"id": 9, "remind_at": "kaputt"})

    assert has_due_reminders(data, NOW) is True
    assert claim_due_reminders(data, NOW, timedelta(minutes=2)) == []
    assert data["reminders"] == []


def test_has_due_reminders_does_not_modify_data():
    data = _data()
    _make(data, minutes=1)

    assert has_due_reminders(data, NOW + timedelta(minutes=2)) is True
    assert len(data["reminders"]) == 1


def test_user_reminders_filters_by_user_and_sorts_by_time():
    data = _data()
    late = _make(data, minutes=30, user_id=1)
    early = _make(data, minutes=5, user_id=1)
    _make(data, minutes=1, user_id=2)

    assert user_reminders(data, 1) == [early, late]
