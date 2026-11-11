"""Optionen für den Befehl /choose."""

import random
from collections.abc import Sequence
from typing import Protocol

from pixl9000.core.errors import ValidationError


class _Chooser(Protocol):
    def choice(self, seq: Sequence[str]) -> str: ...


def parse_choice_options(text: str) -> list[str]:
    return [item.strip() for item in text.split("|") if item.strip()]


def choose_option(options: Sequence[str], chooser: _Chooser | None = None) -> str:
    if not options:
        raise ValidationError("Es gibt keine Optionen zur Auswahl.")

    return (chooser if chooser is not None else random).choice(options)
