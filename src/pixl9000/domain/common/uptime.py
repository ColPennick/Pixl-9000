"""Formatiert die Laufzeit des Bots."""

from __future__ import annotations

from datetime import timedelta

SECONDS_PER_DAY = 86400
SECONDS_PER_HOUR = 3600
SECONDS_PER_MINUTE = 60


def format_uptime(delta: timedelta) -> str:
    total_seconds = max(0, int(delta.total_seconds()))

    days, remainder = divmod(total_seconds, SECONDS_PER_DAY)
    hours, remainder = divmod(remainder, SECONDS_PER_HOUR)
    minutes, seconds = divmod(remainder, SECONDS_PER_MINUTE)

    parts: list[str] = []

    if days:
        parts.append(f"{days} Tag(e)")

    if hours:
        parts.append(f"{hours} Stunde(n)")

    if minutes:
        parts.append(f"{minutes} Minute(n)")

    parts.append(f"{seconds} Sekunde(n)")

    return ", ".join(parts)
