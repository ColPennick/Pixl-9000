"""Textaufteilung für Discord-Nachrichten mit Längenlimit."""


def split_message(text: str, chunk_size: int) -> list[str]:
    parts: list[str] = []
    remaining = text.strip()

    while remaining:
        if len(remaining) <= chunk_size:
            parts.append(remaining)
            break

        split_position = remaining.rfind("\n", 0, chunk_size)

        if split_position < chunk_size // 2:
            split_position = remaining.rfind(" ", 0, chunk_size)

        if split_position < chunk_size // 2:
            split_position = chunk_size

        part = remaining[:split_position].strip()

        if part:
            parts.append(part)

        remaining = remaining[split_position:].strip()

    return parts


def truncate(text: object, limit: int = 1000) -> str:
    cleaned = str(text or "").strip()

    if not cleaned:
        return "–"

    if len(cleaned) <= limit:
        return cleaned

    return cleaned[: limit - 1] + "…"
