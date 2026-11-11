"""Parsen und Formatieren von Dauerangaben wie 10m, 2h, 3d, 1w."""

from datetime import timedelta

from pixl9000.core.errors import ValidationError

_SUFFIX_SECONDS = {
    "m": 60,
    "min": 60,
    "h": 3600,
    "d": 86400,
    "w": 604800,
}


def parse_duration(value: str) -> timedelta:
    text = str(value).strip().lower()

    number_text = ""
    suffix = ""

    for character in text:
        if character.isdigit():
            if suffix:
                raise ValidationError("Ungültiges Dauerformat.")
            number_text += character
        else:
            suffix += character

    suffix = suffix.strip()

    if not number_text or suffix not in _SUFFIX_SECONDS:
        raise ValidationError("Nutze beispielsweise 10m, 2h, 3d oder 1w.")

    amount = int(number_text)

    if amount <= 0:
        raise ValidationError("Die Dauer muss größer als 0 sein.")

    return timedelta(seconds=amount * _SUFFIX_SECONDS[suffix])


def format_duration(delta: timedelta) -> str:
    total_seconds = int(delta.total_seconds())

    if total_seconds % 604800 == 0:
        return f"{total_seconds // 604800} Woche(n)"
    if total_seconds % 86400 == 0:
        return f"{total_seconds // 86400} Tag(e)"
    if total_seconds % 3600 == 0:
        return f"{total_seconds // 3600} Stunde(n)"
    if total_seconds % 60 == 0:
        return f"{total_seconds // 60} Minute(n)"

    return f"{total_seconds} Sekunde(n)"
