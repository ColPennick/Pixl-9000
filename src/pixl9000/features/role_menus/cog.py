"""Discord-Eingang für Rollenmenüs mit persistenten Auswahlmenüs."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.core.errors import NotFoundError, PersistenceError, ValidationError
from pixl9000.domain.common.text import truncate
from pixl9000.domain.role_menus.rules import (
    create_menu,
    delete_menu,
    find_menu,
    remove_menu_role,
    require_roles_for_publish,
    selection_changes,
    set_menu_role,
)
from pixl9000.infrastructure.discord.embeds import make_embed
from pixl9000.infrastructure.discord.hierarchy import check_role_hierarchy
from pixl9000.infrastructure.discord.responses import respond, send_storage_error

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

log = logging.getLogger("pixl9000.role_menus")

MODE_CHOICES = [
    app_commands.Choice(name="Einzelauswahl", value="single"),
    app_commands.Choice(name="Mehrfachauswahl", value="multi"),
]


class RoleMenuView(discord.ui.View):
    """Persistente Ansicht; die Menü-ID steckt in der custom_id und überlebt Neustarts."""

    def __init__(self, cog: RoleMenuCog, menu: dict[str, Any]) -> None:
        super().__init__(timeout=None)
        self.cog = cog
        self.menu_id = int(menu["id"])

        options = [
            discord.SelectOption(
                label=entry["label"],
                value=str(entry["role_id"]),
                description=entry.get("description"),
                emoji=entry.get("emoji"),
            )
            for entry in menu["roles"]
        ]

        select = discord.ui.Select(
            custom_id=f"rolemenu:{self.menu_id}",
            placeholder="Rollen auswählen",
            min_values=0,
            max_values=1 if menu["mode"] == "single" else max(1, len(options)),
            options=options or [discord.SelectOption(label="Keine Rollen", value="0")],
        )
        select.callback = self._on_select
        self.add_item(select)

    async def _on_select(self, interaction: discord.Interaction) -> None:
        values = (interaction.data or {}).get("values", [])
        selected = {int(value) for value in values if str(value).isdigit()}
        await self.cog.handle_selection(interaction, self.menu_id, selected)


class RoleMenuCog(commands.Cog, name="RoleMenus"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot

    async def cog_load(self) -> None:
        for menu in self.bot.stores.role_menus.data["menus"]:
            if menu.get("message_id") and menu.get("roles"):
                self.bot.add_view(RoleMenuView(self, menu), message_id=int(menu["message_id"]))

    @app_commands.command(name="rolemenu-create", description="Legt ein Rollenmenü an.")
    @app_commands.describe(
        titel="Titel des Menüs",
        beschreibung="Erklärung für Mitglieder",
        kanal="Kanal, in dem das Menü veröffentlicht wird",
        modus="Einzel- oder Mehrfachauswahl",
    )
    @app_commands.choices(modus=MODE_CHOICES)
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.checks.has_permissions(manage_roles=True)
    async def rolemenu_create(
        self,
        interaction: discord.Interaction,
        titel: str,
        beschreibung: str,
        kanal: discord.TextChannel,
        modus: app_commands.Choice[str] | None = None,
    ) -> None:
        try:
            with self.bot.stores.role_menus.transaction() as data:
                menu = create_menu(
                    data,
                    title=titel,
                    description=beschreibung,
                    channel_id=kanal.id,
                    mode=modus.value if modus else "single",
                )
        except ValidationError as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(
            interaction,
            f"Rollenmenü `#{menu['id']}` wurde angelegt. "
            "Füge Rollen mit `/rolemenu-role-set` hinzu und veröffentliche es danach.",
        )

    @app_commands.command(name="rolemenu-role-set", description="Fügt eine Rolle zu einem Menü hinzu oder ändert sie.")
    @app_commands.describe(
        menu="Nummer des Rollenmenüs",
        rolle="Rolle, die vergeben werden kann",
        bezeichnung="Anzeigename der Option",
        beschreibung="Optionaler Kurztext",
        emoji="Optionales Emoji",
    )
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.checks.has_permissions(manage_roles=True)
    async def rolemenu_role_set(
        self,
        interaction: discord.Interaction,
        menu: int,
        rolle: discord.Role,
        bezeichnung: str,
        beschreibung: str | None = None,
        emoji: str | None = None,
    ) -> None:
        hierarchy_error = check_role_hierarchy(interaction, rolle)

        if hierarchy_error:
            await respond(interaction, hierarchy_error)
            return

        try:
            with self.bot.stores.role_menus.transaction() as data:
                current = find_menu(data, menu)
                created = set_menu_role(
                    current,
                    role_id=rolle.id,
                    label=bezeichnung,
                    description=beschreibung,
                    emoji=emoji,
                )
        except (NotFoundError, ValidationError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await self._refresh_published(current)

        action = "hinzugefügt" if created else "aktualisiert"
        await respond(interaction, f"{rolle.mention} wurde in Menü `#{menu}` {action}.")

    @app_commands.command(name="rolemenu-role-remove", description="Entfernt eine Rolle aus einem Menü.")
    @app_commands.describe(menu="Nummer des Rollenmenüs", rolle="Zu entfernende Rolle")
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.checks.has_permissions(manage_roles=True)
    async def rolemenu_role_remove(
        self,
        interaction: discord.Interaction,
        menu: int,
        rolle: discord.Role,
    ) -> None:
        try:
            with self.bot.stores.role_menus.transaction() as data:
                current = find_menu(data, menu)
                remove_menu_role(current, rolle.id)
        except (NotFoundError, ValidationError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await self._refresh_published(current)
        await respond(interaction, f"{rolle.mention} wurde aus Menü `#{menu}` entfernt.")

    @app_commands.command(name="rolemenu-publish", description="Veröffentlicht oder aktualisiert ein Rollenmenü.")
    @app_commands.describe(menu="Nummer des Rollenmenüs")
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.checks.has_permissions(manage_roles=True)
    async def rolemenu_publish(self, interaction: discord.Interaction, menu: int) -> None:
        await interaction.response.defer(ephemeral=True)

        try:
            current = find_menu(self.bot.stores.role_menus.data, menu)
            require_roles_for_publish(current)
        except (NotFoundError, ValidationError) as error:
            await respond(interaction, str(error))
            return

        channel = self.bot.get_channel(int(current["channel_id"]))

        if not isinstance(channel, discord.TextChannel):
            await respond(interaction, "Der Zielkanal des Menüs wurde nicht gefunden.")
            return

        message = await self._render(current, channel)

        if message is None:
            await respond(interaction, "Das Menü konnte nicht veröffentlicht werden. Prüfe die Berechtigungen und Emojis.")
            return

        try:
            with self.bot.stores.role_menus.transaction() as data:
                find_menu(data, menu)["message_id"] = message.id
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(interaction, f"Rollenmenü `#{menu}` wurde in {channel.mention} veröffentlicht.")

    @app_commands.command(name="rolemenu-list", description="Listet alle Rollenmenüs auf.")
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.checks.has_permissions(manage_roles=True)
    async def rolemenu_list(self, interaction: discord.Interaction) -> None:
        menus = self.bot.stores.role_menus.data["menus"]
        embed = make_embed(
            "🎭 Rollenmenüs",
            None if menus else "Es sind noch keine Rollenmenüs angelegt.",
            "info",
            interaction.user,
            footer="Pixl-9000 • Rollenmenüs",
        )

        for menu in menus[:25]:
            state = "veröffentlicht" if menu.get("message_id") else "nicht veröffentlicht"
            embed.add_field(
                name=f"#{menu['id']} · {truncate(menu['title'], 100)}",
                value=f"{len(menu['roles'])} Rollen · {menu['mode']} · {state}",
                inline=False,
            )

        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="rolemenu-delete", description="Löscht ein Rollenmenü.")
    @app_commands.describe(
        menu="Nummer des Rollenmenüs",
        nachricht_loeschen="Veröffentlichte Nachricht ebenfalls löschen",
    )
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.checks.has_permissions(manage_roles=True)
    async def rolemenu_delete(
        self,
        interaction: discord.Interaction,
        menu: int,
        nachricht_loeschen: bool = False,
    ) -> None:
        try:
            with self.bot.stores.role_menus.transaction() as data:
                removed = delete_menu(data, menu)
        except NotFoundError as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        if nachricht_loeschen and removed.get("message_id"):
            channel = self.bot.get_channel(int(removed["channel_id"]))

            if isinstance(channel, discord.TextChannel):
                try:
                    await channel.get_partial_message(int(removed["message_id"])).delete()
                except discord.HTTPException as error:
                    log.warning("Rollenmenü-Nachricht konnte nicht gelöscht werden: %s", error)

        await respond(interaction, f"Rollenmenü `#{menu}` wurde gelöscht.")

    async def handle_selection(
        self,
        interaction: discord.Interaction,
        menu_id: int,
        selected: set[int],
    ) -> None:
        guild = interaction.guild
        member = interaction.user

        await interaction.response.defer(ephemeral=True)

        if guild is None or not isinstance(member, discord.Member):
            await respond(interaction, "Dieses Menü funktioniert nur auf einem Server.")
            return

        try:
            menu = find_menu(self.bot.stores.role_menus.data, menu_id)
            to_add, to_remove = selection_changes(
                menu,
                selected_role_ids=selected,
                current_role_ids={role.id for role in member.roles},
            )
        except (NotFoundError, ValidationError) as error:
            await respond(interaction, str(error))
            return

        add_roles, add_refused = _resolvable_roles(interaction, guild, to_add)
        remove_roles, remove_refused = _resolvable_roles(interaction, guild, to_remove)
        refused = add_refused + remove_refused

        try:
            if add_roles:
                await member.add_roles(*add_roles, reason=f"Rollenmenü #{menu_id}")
            if remove_roles:
                await member.remove_roles(*remove_roles, reason=f"Rollenmenü #{menu_id}")
        except discord.HTTPException as error:
            log.warning("Rollen aus Rollenmenü konnten nicht geändert werden: %s", error)
            await respond(interaction, "Die Rollen konnten nicht geändert werden.")
            return

        lines = []
        if add_roles:
            lines.append("**Hinzugefügt:** " + ", ".join(role.mention for role in add_roles))
        if remove_roles:
            lines.append("**Entfernt:** " + ", ".join(role.mention for role in remove_roles))
        if refused:
            lines.append("**Nicht möglich:** " + "; ".join(refused))
        if not lines:
            lines.append("Keine Änderung an deinen Rollen.")

        await respond(interaction, "\n".join(lines))

    async def _refresh_published(self, menu: dict[str, Any]) -> None:
        if not menu.get("message_id"):
            return

        channel = self.bot.get_channel(int(menu["channel_id"]))

        if isinstance(channel, discord.TextChannel):
            await self._render(menu, channel)

    async def _render(
        self,
        menu: dict[str, Any],
        channel: discord.TextChannel,
    ) -> discord.Message | None:
        embed = make_embed(
            menu["title"],
            menu["description"],
            "info",
            footer="Pixl-9000 • Rollenmenü",
        )

        for entry in menu["roles"]:
            details = entry.get("description") or ""
            prefix = f"{entry['emoji']} " if entry.get("emoji") else ""
            embed.add_field(
                name=f"{prefix}{entry['label']}",
                value=truncate(details, 200) or "\u200b",
                inline=False,
            )

        view = RoleMenuView(self, menu)

        try:
            if menu.get("message_id"):
                message = await channel.get_partial_message(int(menu["message_id"])).edit(
                    embed=embed,
                    view=view,
                )
            else:
                message = await channel.send(
                    embed=embed,
                    view=view,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
        except discord.HTTPException as error:
            log.warning("Rollenmenü konnte nicht gerendert werden: %s", error)
            return None

        self.bot.add_view(RoleMenuView(self, menu), message_id=message.id)
        return message


def _resolvable_roles(
    interaction: discord.Interaction,
    guild: discord.Guild,
    role_ids: set[int],
) -> tuple[list[discord.Role], list[str]]:
    roles: list[discord.Role] = []
    refused: list[str] = []

    for role_id in sorted(role_ids):
        role = guild.get_role(role_id)

        if role is None:
            refused.append(f"Rolle `{role_id}` existiert nicht mehr")
            continue

        hierarchy_error = check_role_hierarchy(interaction, role)

        if hierarchy_error:
            refused.append(f"{role.name}: {hierarchy_error}")
            continue

        roles.append(role)

    return roles, refused


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(RoleMenuCog(bot))
