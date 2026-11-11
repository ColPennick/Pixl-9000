"""Namensvalidierung und Platzhalterersetzung für Custom Commands."""

import re
from collections.abc import Mapping

from pixl9000.core.errors import ValidationError

_NAME_PATTERN = re.compile(r"[a-z0-9_-]{1,32}")


def normalize_custom_name(name: str) -> str:
    normalized = str(name).strip().lower().lstrip("!/")

    if not _NAME_PATTERN.fullmatch(normalized):
        raise ValidationError(
            "Der Name darf nur Kleinbuchstaben, Zahlen, _ und - enthalten "
            "und höchstens 32 Zeichen lang sein."
        )

    return normalized


def render_template(text: str, variables: Mapping[str, str]) -> str:
    """Ersetzt Platzhalter wie {user} durch ihre Werte; Schlüssel enthalten die geschweiften Klammern."""
    result = str(text)

    for placeholder, value in variables.items():
        result = result.replace(placeholder, value)

    return result
