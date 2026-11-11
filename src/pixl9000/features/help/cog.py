"""Hilfe-Befehl, der die registrierten Befehle aus dem Command-Tree liest."""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.domain.common.text import split_message
from pixl9000.infrastructure.discord.embeds import make_embed

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

DEFAULT_GROUP = "Allgemein"
PAGE_CHARS = 3800


class HelpCog(commands.Cog, name="Help"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot

    @app_commands.command(name="help", description="Zeigt alle verfügbaren Befehle, nach Bereichen gruppiert.")
    async def help_command(self, interaction: discord.Interaction) -> None:
        groups: dict[str, list[str]] = {}

        for command in self.bot.tree.get_commands(guild=self.bot.server):
            if not isinstance(command, app_commands.Command):
                continue

            group = getattr(command.binding, "qualified_name", DEFAULT_GROUP) if command.binding else DEFAULT_GROUP
            groups.setdefault(group, []).append(f"`/{command.qualified_name}` \u2013 {command.description}")

        if not groups:
            await interaction.response.send_message("Es sind keine Befehle verfügbar.", ephemeral=True)
            return

        lines: list[str] = []

        for group in sorted(groups):
            lines.append(f"**{group}**")
            lines.extend(sorted(groups[group]))
            lines.append("")

        pages = split_message("\n".join(lines).strip(), PAGE_CHARS)

        await interaction.response.send_message(
            embed=make_embed("📖 Befehle", pages[0], "info", footer="Pixl-9000 • Hilfe"),
            ephemeral=True,
        )

        for page in pages[1:]:
            await interaction.followup.send(
                embed=make_embed("📖 Befehle (Fortsetzung)", page, "info", footer="Pixl-9000 • Hilfe"),
                ephemeral=True,
            )


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(HelpCog(bot))
