"""Erkennung von Custom-Command-Aufrufen im Nachrichtentext."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

_TRIGGER_PATTERN = re.compile(r"^!([a-zA-Z0-9_-]+)(?:\s+(.*))?$", re.DOTALL)


@dataclass(frozen=True)
class CommandTrigger:
    name: str
    arguments: str


def parse_trigger(content: str) -> CommandTrigger | None:
    match = _TRIGGER_PATTERN.match(content.strip())

    if match is None:
        return None

    return CommandTrigger(
        name=match.group(1).lower(),
        arguments=(match.group(2) or "").strip(),
    )


def find_trigger(content: str, commands: Mapping[str, Any]) -> CommandTrigger | None:
    trigger = parse_trigger(content)

    if trigger is None or trigger.name not in commands:
        return None

    return trigger
