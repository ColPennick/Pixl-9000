"""Textformat für Ticket-Transkripte."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timezone


def format_transcript(entries: Iterable[tuple[datetime, str, str]]) -> str:
    lines = [
        f"[{created.astimezone(timezone.utc):%Y-%m-%d %H:%M:%S} UTC] {author}: {content}"
        for created, author, content in entries
    ]
    return "\n".join(lines) + "\n"
