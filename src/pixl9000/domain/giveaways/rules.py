"""Regeln für Verlosungen auf einem in-memory Datenbestand."""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from typing import Any

from pixl9000.core.errors import NotFoundError, ValidationError

MAX_PRIZE_LENGTH = 200
MIN_WINNERS = 1
MAX_WINNERS = 20
MIN_DURATION = timedelta(minutes=1)
MAX_DURATION = timedelta(days=30)


def create_giveaway(
    data: dict[str, Any],
    *,
    channel_id: int,
    host_id: int,
    prize: str,
    winners: int,
    duration: timedelta,
    now: datetime,
) -> dict[str, Any]:
    cleaned = prize.strip()

    if not cleaned or len(cleaned) > MAX_PRIZE_LENGTH:
        raise ValidationError(f"Der Preis braucht 1 bis {MAX_PRIZE_LENGTH} Zeichen.")

    if not MIN_WINNERS <= winners <= MAX_WINNERS:
        raise ValidationError(f"Es können {MIN_WINNERS} bis {MAX_WINNERS} Gewinner gezogen werden.")

    if not MIN_DURATION <= duration <= MAX_DURATION:
        raise ValidationError("Die Laufzeit muss zwischen 1 Minute und 30 Tagen liegen.")

    giveaway_id = int(data.get("next_id", 1))
    data["next_id"] = giveaway_id + 1

    record: dict[str, Any] = {
        "id": giveaway_id,
        "channel_id": channel_id,
        "message_id": None,
        "host_id": host_id,
        "prize": cleaned,
        "winners": winners,
        "ends_at": (now + duration).isoformat(),
        "entrants": [],
        "winner_ids": [],
        "ended": False,
        "created_at": now.isoformat(),
    }

    data["giveaways"].append(record)

    return record


def find_giveaway(data: dict[str, Any], giveaway_id: int) -> dict[str, Any]:
    for record in data["giveaways"]:
        if int(record.get("id", 0) or 0) == giveaway_id:
            return record

    raise NotFoundError("Diese Verlosung wurde nicht gefunden.")


def toggle_entry(record: dict[str, Any], user_id: int) -> bool:
    """Nimmt teil oder zieht die Teilnahme zurück. Gibt True zurück, wenn der Nutzer jetzt teilnimmt."""
    if record.get("ended"):
        raise ValidationError("Diese Verlosung ist bereits beendet.")

    entrants = [int(value) for value in record["entrants"]]

    if user_id in entrants:
        entrants.remove(user_id)
        record["entrants"] = entrants
        return False

    entrants.append(user_id)
    record["entrants"] = entrants
    return True


def draw(record: dict[str, Any], rng: random.Random | None = None) -> list[int]:
    """Zieht die Gewinner und beendet die Verlosung."""
    picker = rng or random.Random()
    entrants = [int(value) for value in record["entrants"]]
    count = min(int(record["winners"]), len(entrants))
    winners = picker.sample(entrants, count) if count else []

    record["winner_ids"] = winners
    record["ended"] = True

    return winners


def reroll(record: dict[str, Any], rng: random.Random | None = None) -> list[int]:
    """Zieht neue Gewinner aus den Teilnehmern, die noch nicht gewonnen haben."""
    if not record.get("ended"):
        raise ValidationError("Die Verlosung läuft noch. Beende sie zuerst.")

    picker = rng or random.Random()
    previous = {int(value) for value in record.get("winner_ids", [])}
    candidates = [int(value) for value in record["entrants"] if int(value) not in previous]

    if not candidates:
        raise ValidationError("Es gibt keine weiteren Teilnehmer für eine Neuziehung.")

    count = min(int(record["winners"]), len(candidates))
    winners = picker.sample(candidates, count)
    record["winner_ids"] = winners

    return winners


def due_giveaways(data: dict[str, Any], now: datetime) -> list[dict[str, Any]]:
    due: list[dict[str, Any]] = []

    for record in data["giveaways"]:
        ends_at = _parse(record.get("ends_at"))

        if not record.get("ended") and ends_at is not None and ends_at <= now:
            due.append(record)

    return due


def open_giveaways(data: dict[str, Any]) -> list[dict[str, Any]]:
    return [record for record in data["giveaways"] if not record.get("ended") and record.get("message_id")]


def _parse(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None

    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None

    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)
