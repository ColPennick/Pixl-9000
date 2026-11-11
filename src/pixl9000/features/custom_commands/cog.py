"""Discord-Eingang und Auslöser für Custom Commands."""

from __future__ import annotations

import logging
import random
import time
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.core.errors import (
    ConflictError,
    NotFoundError,
    PersistenceError,
    ValidationError,
)
from pixl9000.core.time import utc_now
from pixl9000.domain.common.text import split_message, truncate
from pixl9000.domain.custom_commands.registry import (
    action_of,
    cooldown_of,
    create_command,
    delete_command,
    list_commands,
    record_use,
    set_action,
    set_cooldown,
    update_command,
)
from pixl9000.domain.custom_commands.rules import normalize_custom_name
from pixl9000.domain.custom_commands.triggers import find_trigger
from pixl9000.infrastructure.discord.embeds import make_embed
from pixl9000.infrastructure.discord.hierarchy import check_role_hierarchy
from pixl9000.infrastructure.discord.responses import respond, send_storage_error
from pixl9000.infrastructure.discord.templates import render_message

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

log = logging.getLogger("pixl9000.custom_commands")

VARIABLES_HELP = (
    "`{mention}` `{user}` `{display_name}`\n"
    "`{channel}` `{server}` `{member_count}` `{args}` `{arg1}` `{arg2}`"
)
EMBED_COLORS = ("info", "success", "warning", "danger", "neutral", "voice", "moderation")


class CustomCommandsCog(commands.Cog, name="CustomCommands"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot
        self._cooldowns: dict[tuple[str, int], float] = {}

    @property
    def _commands(self) -> dict[str, dict]:
        return self.bot.bot_data_store.data["custom_commands"]

    @app_commands.command(name="custom-add", description="Erstellt einen eigenen Textbefehl.")
    @app_commands.describe(name="Befehlsname ohne !", antwort="Antwort des Bots")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def custom_add(self, interaction: discord.Interaction, name: str, antwort: str) -> None:
        try:
            with self.bot.bot_data_store.transaction() as data:
                command_name = create_command(
                    data,
                    name,
                    antwort,
                    user_id=interaction.user.id,
                    user_name=str(interaction.user),
                    now=utc_now(),
                    reserved=self._reserved_names(),
                )
        except (ValidationError, ConflictError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(interaction, f"Custom Command `!{command_name}` wurde erstellt.")

    @app_commands.command(name="custom-edit", description="Bearbeitet einen eigenen Textbefehl.")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def custom_edit(self, interaction: discord.Interaction, name: str, antwort: str) -> None:
        try:
            with self.bot.bot_data_store.transaction() as data:
                command_name = update_command(
                    data,
                    name,
                    antwort,
                    user_id=interaction.user.id,
                    user_name=str(interaction.user),
                    now=utc_now(),
                )
        except (ValidationError, NotFoundError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(interaction, f"Custom Command `!{command_name}` wurde aktualisiert.")

    @app_commands.command(name="custom-delete", description="Löscht einen eigenen Textbefehl.")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def custom_delete(self, interaction: discord.Interaction, name: str) -> None:
        try:
            with self.bot.bot_data_store.transaction() as data:
                command_name = delete_command(data, name)
        except (ValidationError, NotFoundError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(interaction, f"Custom Command `!{command_name}` wurde gelöscht.")

    @app_commands.command(name="custom-aktion", description="Legt fest, was ein Custom Command tut.")
    @app_commands.describe(
        name="Befehlsname ohne !",
        art="Art der Aktion",
        text="Antwort, Embed-Beschreibung oder Auswahl, getrennt durch |",
        titel="Titel für Embed-Aktionen",
        farbe="Farbe für Embed-Aktionen",
        rolle="Rolle für Rollen-Aktionen",
    )
    @app_commands.choices(
        art=[
            app_commands.Choice(name="Text", value="text"),
            app_commands.Choice(name="Embed", value="embed"),
            app_commands.Choice(name="Zufall", value="random"),
            app_commands.Choice(name="Rolle geben", value="role_add"),
            app_commands.Choice(name="Rolle entfernen", value="role_remove"),
        ],
        farbe=[app_commands.Choice(name=color, value=color) for color in EMBED_COLORS],
    )
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def custom_action(
        self,
        interaction: discord.Interaction,
        name: str,
        art: str,
        text: str = "",
        titel: str = "",
        farbe: str = "info",
        rolle: discord.Role | None = None,
    ) -> None:
        if rolle is not None:
            error = check_role_hierarchy(interaction, rolle)

            if error is not None:
                await respond(interaction, error)
                return

        try:
            with self.bot.bot_data_store.transaction() as data:
                command_name = set_action(
                    data,
                    name,
                    art,
                    text=text,
                    title=titel,
                    color=farbe,
                    role_id=rolle.id if rolle is not None else None,
                    now=utc_now(),
                )
        except (ValidationError, NotFoundError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(interaction, f"Die Aktion von `!{command_name}` wurde gespeichert.")

    @app_commands.command(name="custom-abklingzeit", description="Setzt die Abklingzeit eines Custom Commands pro Nutzer.")
    @app_commands.describe(name="Befehlsname ohne !", sekunden="0 bis 3600; 0 deaktiviert die Abklingzeit")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    async def custom_cooldown(
        self,
        interaction: discord.Interaction,
        name: str,
        sekunden: app_commands.Range[int, 0, 3600],
    ) -> None:
        try:
            with self.bot.bot_data_store.transaction() as data:
                command_name = set_cooldown(data, name, sekunden)
        except (ValidationError, NotFoundError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(interaction, f"Die Abklingzeit von `!{command_name}` beträgt jetzt {sekunden} Sekunden.")

    @app_commands.command(name="custom-list", description="Zeigt alle eigenen Textbefehle.")
    async def custom_list(self, interaction: discord.Interaction) -> None:
        entries = list_commands(self.bot.bot_data_store.data)

        if not entries:
            description = "Es sind noch keine Custom Commands vorhanden."
        else:
            lines = [f"`!{name}` • {data.get('uses', 0)} Nutzung(en)" for name, data in entries]
            description = truncate("\n".join(lines), 4000)

        embed = make_embed(
            "⚙️ Custom Commands",
            description,
            "info",
            footer="Pixl-9000 • Custom Commands",
        )
        embed.add_field(name="Variablen", value=VARIABLES_HELP, inline=False)

        await interaction.response.send_message(embed=embed, ephemeral=True)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None or self.bot.user is None:
            return

        trigger = find_trigger(message.content, self._commands)

        if trigger is None:
            return

        entry = self._commands[trigger.name]

        if self._on_cooldown(message.author.id, trigger.name, cooldown_of(entry)):
            return

        action = action_of(entry)
        kind = action["type"]
        text = str(entry.get("response", ""))

        if kind == "random":
            text = random.choice(action.get("choices") or [text])

        rendered = render_message(
            text,
            message.author,
            message.channel,
            message.guild,
            trigger.arguments,
        )

        try:
            with self.bot.bot_data_store.transaction() as data:
                record_use(data, trigger.name)
        except PersistenceError as error:
            log.error("Nutzung von !%s konnte nicht gespeichert werden: %s", trigger.name, error)

        if kind in ("role_add", "role_remove"):
            await self._change_role(message, kind, action, trigger.name)

        if kind == "embed":
            await self._send_embed(message, action, trigger.name, rendered)
        elif rendered:
            await self._send_text(message, rendered, trigger.name)

    def _reserved_names(self) -> frozenset[str]:
        return frozenset({normalize_custom_name(self.bot.settings.command)})

    def _on_cooldown(self, user_id: int, name: str, seconds: int) -> bool:
        if seconds <= 0:
            return False

        key = (name, user_id)
        now = time.monotonic()
        last = self._cooldowns.get(key)

        if last is not None and now - last < seconds:
            return True

        self._cooldowns[key] = now
        return False

    async def _change_role(self, message: discord.Message, kind: str, action: dict, name: str) -> None:
        member = message.author
        guild = message.guild

        if not isinstance(member, discord.Member) or guild is None:
            return

        role = guild.get_role(int(action.get("role_id", 0)))

        if role is None:
            log.warning("Die Rolle von !%s existiert nicht mehr.", name)
            return

        reason = f"Custom Command !{name}"

        try:
            if kind == "role_add":
                await member.add_roles(role, reason=reason)
            else:
                await member.remove_roles(role, reason=reason)
        except discord.HTTPException as error:
            log.warning("Rollenaktion von !%s fehlgeschlagen: %s", name, error)

    async def _send_embed(self, message: discord.Message, action: dict, name: str, description: str) -> None:
        embed = make_embed(
            str(action.get("title") or name),
            truncate(description, 4000) or None,
            str(action.get("color", "info")),
            footer="Pixl-9000 • Custom Commands",
        )

        try:
            await message.channel.send(
                embed=embed,
                allowed_mentions=discord.AllowedMentions(users=True, roles=False, everyone=False),
            )
        except discord.HTTPException as error:
            log.warning("Custom Command !%s konnte nicht gesendet werden: %s", name, error)

    async def _send_text(self, message: discord.Message, text: str, name: str) -> None:
        try:
            for part in split_message(text, self.bot.settings.message_chunk_size):
                await message.channel.send(
                    part,
                    allowed_mentions=discord.AllowedMentions(users=True, roles=False, everyone=False),
                )
        except discord.HTTPException as error:
            log.warning("Custom Command !%s konnte nicht gesendet werden: %s", name, error)


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(CustomCommandsCog(bot))
