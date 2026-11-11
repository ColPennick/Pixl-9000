from pixl9000.domain.moderation.cases import (
    add_warning,
    create_case,
    find_case,
    format_case_id,
    has_warning,
    remove_warning,
)


def _data():
    return {"next_case_id": 1, "cases": [], "warnings": {}, "temporary_bans": []}


def _warn(data, target_id=10, reason="Spam"):
    case = create_case(
        data,
        action="Verwarnung",
        target_id=target_id,
        target_name="User#1",
        moderator_id=99,
        moderator_name="Mod#1",
        reason=reason,
    )
    add_warning(data, case)
    return case


def test_format_case_id_pads_to_four_digits():
    assert format_case_id(7) == "#0007"


def test_create_case_increments_id_and_defaults_reason():
    data = _data()

    first = create_case(
        data,
        action="Test",
        target_id=1,
        target_name="A",
        moderator_id=None,
        moderator_name="",
        reason="",
    )
    second = create_case(
        data,
        action="Test",
        target_id=2,
        target_name="B",
        moderator_id=5,
        moderator_name="M",
        reason="x",
    )

    assert first["id"] == 1
    assert second["id"] == 2
    assert data["next_case_id"] == 3
    assert first["reason"] == "Kein Grund angegeben"
    assert first["moderator_name"] == "Unbekannt"
    assert first["moderator_id"] is None
    assert len(data["cases"]) == 2


def test_find_case_returns_none_for_unknown_id():
    data = _data()
    case = _warn(data)

    assert find_case(data, case["id"]) is case
    assert find_case(data, 999) is None


def test_add_warning_groups_by_target_user():
    data = _data()
    _warn(data, target_id=10)
    _warn(data, target_id=10)

    assert [w["case_id"] for w in data["warnings"]["10"]] == [1, 2]


def test_has_warning_reports_existing_warning():
    data = _data()
    case = _warn(data)

    assert has_warning(data, case["id"])
    assert not has_warning(data, 42)


def test_remove_warning_drops_empty_user_entry():
    data = _data()
    case = _warn(data)

    removed = remove_warning(data, case["id"])

    assert removed["case_id"] == case["id"]
    assert "10" not in data["warnings"]


def test_remove_warning_keeps_other_warnings_of_same_user():
    data = _data()
    first = _warn(data)
    _warn(data)

    remove_warning(data, first["id"])

    assert [w["case_id"] for w in data["warnings"]["10"]] == [2]


def test_remove_warning_returns_none_when_missing():
    assert remove_warning(_data(), 1) is None
