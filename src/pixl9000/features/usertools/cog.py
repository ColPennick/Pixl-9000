"""Discord-Eingang für die Usertools."""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.domain.common.text import truncate
from pixl9000.domain.usertools.choices import choose_option, parse_choice_options
from pixl9000.infrastructure.discord.embeds import make_embed
from pixl9000.infrastructure.discord.formatting import format_permissions
from pixl9000.infrastructure.discord.responses import respond

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

POLL_EMOJIS = ("1️⃣", "2️⃣", "3️⃣", "4️⃣")
GUILD_ONLY_MESSAGE = "Dieser Befehl funktioniert nur auf einem Server."


class UsertoolsCog(commands.Cog, name="Usertools"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot

    @app_commands.command(
        name="avatar",
        description="Zeigt den Avatar eines Mitglieds.",
    )
    async def avatar(
        self,
        interaction: discord.Interaction,
        mitglied: discord.Member | None = None,
    ) -> None:
        target = mitglied or interaction.user

        embed = make_embed(
            f"🖼️ Avatar von {target.display_name}",
            color="info",
            actor=target,
            footer="Pixl-9000 • Usertools",
        )
        embed.set_image(url=target.display_avatar.url)

        await interaction.response.send_message(embed=embed)

    @app_commands.command(
        name="choose",
        description="Wählt zufällig eine der angegebenen Optionen.",
    )
    async def choose(self, interaction: discord.Interaction, optionen: str) -> None:
        choices = parse_choice_options(optionen)

        if len(choices) < 2:
            await interaction.response.send_message(
                "Gib mindestens zwei mit | getrennte Optionen an.",
                ephemeral=True,
            )
            return

        embed = make_embed(
            "🎲 Zufällige Auswahl",
            f"Ich wähle: **{choose_option(choices)}**",
            "info",
            interaction.user,
            footer="Pixl-9000 • Usertools",
        )
        embed.add_field(
            name="Optionen",
            value=truncate(" | ".join(choices), limit=1024),
            inline=False,
        )

        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="userinfo", description="Zeigt Informationen über ein Mitglied.")
    async def userinfo(
        self,
        interaction: discord.Interaction,
        mitglied: discord.Member | None = None,
    ) -> None:
        target = mitglied or interaction.user
        warnings = self.bot.moderation_store.data["warnings"].get(str(target.id), [])

        embed = make_embed(
            f"👤 Benutzerinformation: {target.display_name}",
            color="info",
            actor=target,
            footer="Pixl-9000 • Usertools",
        )
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="Benutzername", value=str(target), inline=True)
        embed.add_field(name="Anzeigename", value=target.display_name, inline=True)
        embed.add_field(name="Benutzer-ID", value=f"`{target.id}`", inline=False)
        embed.add_field(
            name="Konto erstellt",
            value=discord.utils.format_dt(target.created_at, style="F"),
            inline=False,
        )

        if isinstance(target, discord.Member):
            if target.joined_at is not None:
                embed.add_field(
                    name="Server beigetreten",
                    value=discord.utils.format_dt(target.joined_at, style="F"),
                    inline=False,
                )
            embed.add_field(name="Höchste Rolle", value=target.top_role.mention, inline=True)
            embed.add_field(
                name="Rollen",
                value=str(len([role for role in target.roles if not role.is_default()])),
                inline=True,
            )

        embed.add_field(name="Verwarnungen", value=str(len(warnings)), inline=True)

        if isinstance(target, discord.Member) and target.timed_out_until is not None:
            embed.add_field(
                name="Timeout bis",
                value=discord.utils.format_dt(target.timed_out_until, style="F"),
                inline=False,
            )

        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="serverinfo", description="Zeigt Informationen über den Server.")
    async def serverinfo(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild

        if guild is None:
            await respond(interaction, GUILD_ONLY_MESSAGE)
            return

        embed = make_embed(
            f"🏠 Serverinformation: {guild.name}",
            color="info",
            footer="Pixl-9000 • Usertools",
        )

        if guild.icon is not None:
            embed.set_thumbnail(url=guild.icon.url)

        human_count = len([member for member in guild.members if not member.bot])
        bot_count = len([member for member in guild.members if member.bot])

        embed.add_field(name="Server-ID", value=f"`{guild.id}`", inline=False)
        embed.add_field(
            name="Besitzer",
            value=guild.owner.mention if guild.owner else f"`{guild.owner_id}`",
            inline=False,
        )
        embed.add_field(
            name="Erstellt",
            value=discord.utils.format_dt(guild.created_at, style="F"),
            inline=False,
        )
        embed.add_field(
            name="Mitglieder",
            value=str(guild.member_count or len(guild.members)),
            inline=True,
        )
        embed.add_field(name="Menschen", value=str(human_count), inline=True)
        embed.add_field(name="Bots", value=str(bot_count), inline=True)
        embed.add_field(name="Textkanäle", value=str(len(guild.text_channels)), inline=True)
        embed.add_field(name="Sprachkanäle", value=str(len(guild.voice_channels)), inline=True)
        embed.add_field(name="Rollen", value=str(len(guild.roles)), inline=True)

        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="roleinfo", description="Zeigt Informationen über eine Rolle.")
    async def roleinfo(self, interaction: discord.Interaction, rolle: discord.Role) -> None:
        guild = interaction.guild

        if guild is None:
            await respond(interaction, GUILD_ONLY_MESSAGE)
            return

        member_count = len([member for member in guild.members if rolle in member.roles])

        embed = make_embed(
            f"🛡️ Rolleninformation: {rolle.name}",
            color="info",
            footer="Pixl-9000 • Usertools",
        )
        embed.add_field(name="Rollen-ID", value=f"`{rolle.id}`", inline=False)
        embed.add_field(name="Mitglieder", value=str(member_count), inline=True)
        embed.add_field(name="Position", value=str(rolle.position), inline=True)
        embed.add_field(name="Farbe", value=str(rolle.color), inline=True)
        embed.add_field(
            name="Berechtigungen",
            value=truncate(format_permissions(rolle.permissions)),
            inline=False,
        )

        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="channelinfo", description="Zeigt Informationen über einen Kanal.")
    async def channelinfo(
        self,
        interaction: discord.Interaction,
        kanal: discord.TextChannel | None = None,
    ) -> None:
        target = kanal or interaction.channel

        if not isinstance(target, discord.TextChannel):
            await respond(interaction, "Wähle einen Textkanal aus.")
            return

        embed = make_embed(
            f"💬 Kanalinformation: #{target.name}",
            color="info",
            footer="Pixl-9000 • Usertools",
        )
        embed.add_field(name="Kanal-ID", value=f"`{target.id}`", inline=False)
        embed.add_field(
            name="Kategorie",
            value=target.category.name if target.category else "Keine",
            inline=True,
        )
        embed.add_field(
            name="Slowmode",
            value=f"{target.slowmode_delay} Sekunden",
            inline=True,
        )
        embed.add_field(name="Thema", value=truncate(target.topic), inline=False)

        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="poll", description="Erstellt eine einfache Umfrage.")
    async def poll(
        self,
        interaction: discord.Interaction,
        frage: str,
        option_1: str,
        option_2: str,
        option_3: str | None = None,
        option_4: str | None = None,
    ) -> None:
        options = [
            option.strip()
            for option in (option_1, option_2, option_3, option_4)
            if option and option.strip()
        ]

        # Deviation: legacy created a poll with fewer than two options; now rejected explicitly.
        if len(options) < 2:
            await respond(interaction, "Eine Umfrage braucht mindestens zwei Optionen.")
            return

        channel = interaction.channel

        if not isinstance(channel, discord.abc.Messageable):
            await respond(interaction, "In diesem Kanal kann keine Umfrage erstellt werden.")
            return

        description = "\n\n".join(
            f"{POLL_EMOJIS[index]} {option}" for index, option in enumerate(options)
        )

        embed = make_embed(
            f"📊 {frage}",
            description,
            "info",
            interaction.user,
            footer="Pixl-9000 • Umfrage",
        )

        await interaction.response.send_message("Umfrage wird erstellt.", ephemeral=True)

        message = await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())

        for index in range(len(options)):
            await message.add_reaction(POLL_EMOJIS[index])


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(UsertoolsCog(bot))
