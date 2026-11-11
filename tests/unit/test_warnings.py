from pixl9000.domain.moderation.warnings import repair_warning_data


def _warning_case(case_id, target_id=42):
    return {
        "id": case_id,
        "action": "Verwarnung",
        "target_id": target_id,
        "reason": "Spam",
    }


def _removal_case(case_id, removed_case_id, target_id=42):
    return {
        "id": case_id,
        "action": "Verwarnung entfernt",
        "target_id": target_id,
        "details": {"removed_warning_case": removed_case_id},
    }


def test_removed_warning_stays_inactive_after_repair():
    data = {"cases": [_warning_case(5), _removal_case(6, 5)], "warnings": {}}

    changed = repair_warning_data(data)

    assert data["warnings"] == {}
    assert changed is False


def test_missing_active_warning_is_restored():
    data = {"cases": [_warning_case(7)], "warnings": {}}

    changed = repair_warning_data(data)

    assert changed is True
    assert data["warnings"]["42"][0]["case_id"] == 7


def test_warning_with_removal_case_is_dropped_from_active_list():
    data = {
        "cases": [_warning_case(5), _removal_case(6, 5)],
        "warnings": {"42": [{"case_id": 5, "reason": "Spam"}]},
    }

    changed = repair_warning_data(data)

    assert data["warnings"] == {}
    assert changed is True


def test_existing_active_warning_is_not_duplicated():
    data = {
        "cases": [_warning_case(7)],
        "warnings": {"42": [{"case_id": 7, "reason": "Spam"}]},
    }

    changed = repair_warning_data(data)

    assert changed is False
    assert len(data["warnings"]["42"]) == 1
