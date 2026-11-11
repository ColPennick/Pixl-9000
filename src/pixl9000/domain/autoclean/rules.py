"""Regeln für Auto-Clean auf einem in-memory Datenbestand."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from pixl9000.core.errors import NotFoundError, ValidationError

MIN_AGE_HOURS = 1
MAX_AGE_HOURS = 24 * 30
MAX_RULES = 20


def create_rule(
    data: dict[str, Any],
    *,
    channel_id: int,
    age_hours: int,
    include_bots: bool,
    created_by: int,
    now: datetime,
) -> dict[str, Any]:
    if not MIN_AGE_HOURS <= age_hours <= MAX_AGE_HOURS:
        raise ValidationError(f"Das Alter muss zwischen {MIN_AGE_HOURS} und {MAX_AGE_HOURS} Stunden liegen.")

    rules = data.setdefault("rules", [])

    if len(rules) >= MAX_RULES:
        raise ValidationError(f"Es können höchstens {MAX_RULES} Auto-Clean-Regeln bestehen.")

    if any(int(rule["channel_id"]) == channel_id for rule in rules):
        raise ValidationError("Für diesen Kanal gibt es bereits eine Regel.")

    rule_id = int(data.get("next_id", 1))
    data["next_id"] = rule_id + 1

    record = {
        "id": rule_id,
        "channel_id": channel_id,
        "age_hours": age_hours,
        "include_bots": include_bots,
        "enabled": True,
        "created_by": created_by,
        "created_at": now.isoformat(),
    }
    rules.append(record)

    return record


def remove_rule(data: dict[str, Any], rule_id: int) -> dict[str, Any]:
    rules = data.get("rules", [])

    for index, rule in enumerate(rules):
        if int(rule.get("id", 0)) == rule_id:
            return rules.pop(index)

    raise NotFoundError("Diese Auto-Clean-Regel wurde nicht gefunden.")


def cutoff(rule: dict[str, Any], now: datetime) -> datetime:
    return now - timedelta(hours=int(rule["age_hours"]))


def is_protected(
    *,
    pinned: bool,
    author_is_bot: bool,
    author_is_staff: bool,
    rule: dict[str, Any],
) -> bool:
    """Schutzregeln: angepinnte Nachrichten, Team und Bots bleiben immer, außer Bots sind ausdrücklich einbezogen."""
    if pinned or author_is_staff:
        return True

    return author_is_bot and not rule.get("include_bots", False)
