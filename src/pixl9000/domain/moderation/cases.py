"""Moderationsfälle und Verwarnungen auf einem in-memory Datenbestand."""

from __future__ import annotations

from typing import Any

from pixl9000.core.time import utc_now

DEFAULT_REASON = "Kein Grund angegeben"
UNKNOWN_MODERATOR = "Unbekannt"


def format_case_id(case_id: int) -> str:
    return f"#{case_id:04d}"


def create_case(
    data: dict[str, Any],
    *,
    action: str,
    target_id: int,
    target_name: str,
    moderator_id: int | None,
    moderator_name: str | None,
    reason: str | None,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    case_id = int(data.get("next_case_id", 1))

    case: dict[str, Any] = {
        "id": case_id,
        "action": action,
        "target_id": int(target_id),
        "target_name": str(target_name),
        "moderator_id": int(moderator_id) if moderator_id is not None else None,
        "moderator_name": str(moderator_name or UNKNOWN_MODERATOR),
        "reason": str(reason or DEFAULT_REASON),
        "details": details or {},
        "created_at": utc_now().isoformat(),
    }

    data["next_case_id"] = case_id + 1
    data["cases"].append(case)

    return case


def find_case(data: dict[str, Any], case_id: int) -> dict[str, Any] | None:
    for case in data["cases"]:
        if int(case.get("id", 0)) == int(case_id):
            return case

    return None


def add_warning(data: dict[str, Any], case: dict[str, Any]) -> None:
    data["warnings"].setdefault(str(case["target_id"]), []).append(
        {
            "case_id": case["id"],
            "reason": case["reason"],
            "moderator_id": case["moderator_id"],
            "moderator_name": case["moderator_name"],
            "created_at": case["created_at"],
        }
    )


def has_warning(data: dict[str, Any], case_id: int) -> bool:
    return any(
        int(warning.get("case_id", 0)) == int(case_id)
        for warnings in data["warnings"].values()
        for warning in warnings
    )


def remove_warning(data: dict[str, Any], case_id: int) -> dict[str, Any] | None:
    for user_id, warnings in list(data["warnings"].items()):
        for warning in list(warnings):
            if int(warning.get("case_id", 0)) == int(case_id):
                warnings.remove(warning)

                if not warnings:
                    data["warnings"].pop(user_id, None)

                return warning

    return None
