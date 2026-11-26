"""Befehlsreferenz in Abschnitte teilen und nur die passenden Abschnitte auswählen."""

from __future__ import annotations

import re
from dataclasses import dataclass

_TAG_PATTERN = re.compile(r"^\[Stichworte:\s*(.*)\]$", re.IGNORECASE)


@dataclass(frozen=True)
class GuideSection:
    text: str
    pattern: re.Pattern[str] | None  # None bedeutet: Abschnitt wird immer mitgegeben.


def _keyword_regex(keyword: str) -> str:
    # "bann*" trifft Wortanfänge, "ban" nur das ganze Wort (z. B. nicht "Banane").
    if keyword.endswith("*"):
        return rf"\b{re.escape(keyword[:-1])}\w*"

    return rf"\b{re.escape(keyword)}\b"


def _build_pattern(keywords: list[str]) -> re.Pattern[str]:
    return re.compile("|".join(_keyword_regex(keyword) for keyword in keywords), re.IGNORECASE)


def parse_guide(text: str) -> list[GuideSection]:
    """Teilt die Referenz an Leerzeilen. Eine Zeile [Stichworte: ...] markiert den Abschnitt."""
    sections: list[GuideSection] = []

    for block in re.split(r"\n\s*\n", text.strip()):
        keywords: list[str] | None = None
        body: list[str] = []

        for line in block.splitlines():
            match = _TAG_PATTERN.match(line.strip())

            if match:
                keywords = [word.strip().lower() for word in match.group(1).split(",") if word.strip()]
            else:
                body.append(line)

        content = "\n".join(body).strip()

        if not content:
            continue

        pattern = _build_pattern(keywords) if keywords else None
        sections.append(GuideSection(text=content, pattern=pattern))

    return sections


def select_guide(text: str, query: str) -> str:
    """Gibt die Abschnitte zurück, deren Stichworte in der Anfrage vorkommen.

    Ohne Treffer ist das Ergebnis leer. Abschnitte ohne Stichworte werden dann zusammen mit den Treffern mitgegeben.
    """
    sections = parse_guide(text)
    matched = [section for section in sections if section.pattern is not None and section.pattern.search(query)]

    if not matched:
        return ""

    return "\n\n".join(
        section.text for section in sections if section.pattern is None or section.pattern.search(query)
    )
