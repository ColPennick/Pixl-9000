"""Textformatierung für Rollen und Berechtigungen in Embeds."""

from __future__ import annotations

from collections.abc import Iterable

import discord

EMPTY_VALUE = "–"


def format_roles(roles: Iterable[discord.Role]) -> str:
    mentions = [role.mention for role in roles if not role.is_default()]
    return ", ".join(mentions) if mentions else EMPTY_VALUE


def format_permissions(permissions: Iterable[tuple[str, bool]]) -> str:
    names = [name.replace("_", " ") for name, value in permissions if value]
    return ", ".join(names) if names else EMPTY_VALUE
