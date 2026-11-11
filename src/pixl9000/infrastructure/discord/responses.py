"""Ephemere Antworten auf Interaktionen."""

from __future__ import annotations

import discord

from pixl9000.core.errors import PersistenceError


async def respond(interaction: discord.Interaction, message: str) -> None:
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


async def send_storage_error(interaction: discord.Interaction, error: PersistenceError) -> None:
    await respond(interaction, f"Die Änderung konnte nicht gespeichert werden:\n{error}")
