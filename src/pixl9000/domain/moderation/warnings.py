"""Reparatur des Verwarnungsbestands: entfernte Verwarnungen bleiben inaktiv."""

from typing import Any

from pixl9000.core.time import utc_now

REMOVED_WARNING_ACTION = "Verwarnung entfernt"
WARNING_ACTION = "Verwarnung"


def repair_warning_data(data: dict[str, Any]) -> bool:
    """Bereinigt data['warnings'] in place und liefert True bei einer Änderung."""
    warnings = data.setdefault("warnings", {})
    removed_warning_ids = _removed_warning_ids(data.get("cases", []))
    changed = False

    for user_id, user_warnings in list(warnings.items()):
        filtered_warnings = []

        for warning in user_warnings:
            try:
                case_id = int(warning.get("case_id", 0))
            except (TypeError, ValueError):
                changed = True
                continue

            if case_id in removed_warning_ids:
                changed = True
                continue

            filtered_warnings.append(warning)

        if filtered_warnings:
            warnings[user_id] = filtered_warnings
        else:
            warnings.pop(user_id, None)

    existing_warning_ids = {
        int(warning.get("case_id", 0))
        for user_warnings in warnings.values()
        for warning in user_warnings
        if str(warning.get("case_id", "")).isdigit()
    }

    now = utc_now().isoformat()

    for case in data.get("cases", []):
        if case.get("action") != WARNING_ACTION:
            continue

        try:
            case_id = int(case["id"])
            target_id = str(int(case["target_id"]))
        except (KeyError, TypeError, ValueError):
            continue

        if case_id in removed_warning_ids or case_id in existing_warning_ids:
            continue

        warnings.setdefault(target_id, []).append(
            {
                "case_id": case_id,
                "reason": case.get("reason", "Kein Grund angegeben"),
                "moderator_id": case.get("moderator_id"),
                "moderator_name": case.get("moderator_name", "Unbekannt"),
                "created_at": case.get("created_at", now),
            }
        )
        existing_warning_ids.add(case_id)
        changed = True

    return changed


def _removed_warning_ids(cases: list[dict[str, Any]]) -> set[int]:
    removed_ids: set[int] = set()

    for case in cases:
        if case.get("action") != REMOVED_WARNING_ACTION:
            continue

        details = case.get("details", {})

        try:
            removed_ids.add(int(details.get("removed_warning_case", 0)))
        except (TypeError, ValueError):
            continue

    return removed_ids
