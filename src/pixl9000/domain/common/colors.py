"""Auflösung von Farbangaben aus Namen oder Hexwerten."""

import re

from pixl9000.core.errors import ValidationError

DEFAULT_COLOR = 0x5865F2

NAMED_COLORS: dict[str, int] = {
    "blau": 0x5865F2,
    "gruen": 0x2ECC71,
    "grün": 0x2ECC71,
    "rot": 0xED4245,
    "gelb": 0xF1C40F,
    "orange": 0xE67E22,
    "lila": 0x9B59B6,
    "pink": 0xE91E63,
    "grau": 0x95A5A6,
    "schwarz": 0x000000,
    "weiss": 0xFFFFFF,
    "weiß": 0xFFFFFF,
}

_HEX_PATTERN = re.compile(r"[0-9a-f]{6}")


def parse_hex_color(value: str | None) -> int:
    if value is None:
        return DEFAULT_COLOR

    text = str(value).strip().lower()

    if not text:
        return DEFAULT_COLOR

    if text in NAMED_COLORS:
        return NAMED_COLORS[text]

    text = text.replace("#", "").replace("0x", "")

    if not _HEX_PATTERN.fullmatch(text):
        raise ValidationError(
            "Farbe als Hexwert wie #5865F2 oder als Name wie blau, rot oder grün angeben."
        )

    return int(text, 16)
