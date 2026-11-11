"""Discord-Eingang für Mitglieder-Moderation: Timeout, Kick, Ban, Tempban, Unban und Rollen."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.core.errors import PersistenceError, ValidationError
from pixl9000.core.time import utc_now
from pixl9000.domain.common.durations import format_duration, parse_duration
from pixl9000.domain.moderation.cases import create_case, format_case_id
from pixl9000.domain.moderation.tempbans import (
    add_temporary_ban,
    read_temporary_ban,
    remove_temporary_ban,
    remove_temporary_bans_for_user,
    timeout_within_limit,
)
from pixl9000.features.moderation.serverlog import send_serverlog
from pixl9000.features.moderation.support import (
    record_case_or_report,
    respond,
    send_storage_error,
)
from pixl9000.infrastructure.discord.hierarchy import (
    check_role_hierarchy,
    check_target_hierarchy,
)
from pixl9000.infrastructure.discord.modlog import make_modlog_embed

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

EXPIRY_INTERVAL_SECONDS = 30

log = logging.getLogger("pixl9000.moderation")


class ModerationActionsCog(commands.Cog, name="ModerationActions"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot
        self._expiry_task: asyncio.Task[None] | None = None

    async def cog_load(self) -> None:
        self._expiry_task = asyncio.create_task(self._expiry_loop())

    def cog_unload(self) -> None:
        if self._expiry_task is not None:
            self._expiry_task.cancel()

    @app_commands.command(name="timeout", description="Gibt einem Mitglied einen Timeout.")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    async def timeout(
        self,
        interaction: discord.Interaction,
        mitglied: discord.Member,
        dauer: str,
        grund: str,
    ) -> None:
        hierarchy_error = check_target_hierarchy(interaction, mitglied)

        if hierarchy_error:
            await respond(interaction, hierarchy_error)
            return

        try:
            duration = parse_duration(dauer)
        except ValidationError as error:
            await respond(interaction, str(error))
            return

        if not timeout_within_limit(duration):
            await respond(interaction, "Ein Discord-Timeout darf höchstens 28 Tage dauern.")
            return

        until = utc_now() + duration
        self.bot.internal_actions.remember("timeout", mitglied.id)

        try:
            await mitglied.timeout(until, reason=f"{grund} | Moderator: {interaction.user}")
        except discord.Forbidden:
            await respond(interaction, "Ich darf diesem Mitglied keinen Timeout geben.")
            return

        case = await record_case_or_report(
            interaction,
            self.bot.moderation_store,
            action="Timeout",
            target_id=mitglied.id,
            target_name=str(mitglied),
            moderator_id=interaction.user.id,
            moderator_name=str(interaction.user),
            reason=grund,
            details={"until": until.isoformat(), "duration": dauer},
        )

        if case is None:
            return

        await respond(
            interaction,
            f"{mitglied.mention} hat für {format_duration(duration)} einen Timeout.",
        )

        embed = make_modlog_embed(
            case,
            "⏳ Timeout gesetzt",
            "danger",
            target=mitglied,
            moderator=interaction.user,
        )
        embed.add_field(name="Dauer", value=format_duration(duration))
        embed.add_field(name="Bis", value=discord.utils.format_dt(until, style="F"))

        await send_serverlog(self.bot, interaction.guild, embed)

    @app_commands.command(name="untimeout", description="Hebt den Timeout eines Mitglieds auf.")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    async def untimeout(
        self,
        interaction: discord.Interaction,
        mitglied: discord.Member,
        grund: str = "Timeout aufgehoben",
    ) -> None:
        hierarchy_error = check_target_hierarchy(interaction, mitglied)

        if hierarchy_error:
            await respond(interaction, hierarchy_error)
            return

        self.bot.internal_actions.remember("untimeout", mitglied.id)

        try:
            await mitglied.timeout(None, reason=f"{grund} | Moderator: {interaction.user}")
        except discord.Forbidden:
            await respond(interaction, "Ich darf den Timeout nicht aufheben.")
            return

        case = await record_case_or_report(
            interaction,
            self.bot.moderation_store,
            action="Timeout aufgehoben",
            target_id=mitglied.id,
            target_name=str(mitglied),
            moderator_id=interaction.user.id,
            moderator_name=str(interaction.user),
            reason=grund,
        )

        if case is None:
            return

        await respond(interaction, f"Timeout für {mitglied.mention} wurde aufgehoben.")

        embed = make_modlog_embed(
            case,
            "✅ Timeout aufgehoben",
            "success",
            target=mitglied,
            moderator=interaction.user,
        )

        await send_serverlog(self.bot, interaction.guild, embed)

    @app_commands.command(name="kick", description="Entfernt ein Mitglied vom Server.")
    @app_commands.default_permissions(kick_members=True)
    @app_commands.checks.has_permissions(kick_members=True)
    async def kick(
        self,
        interaction: discord.Interaction,
        mitglied: discord.Member,
        grund: str,
    ) -> None:
        hierarchy_error = check_target_hierarchy(interaction, mitglied)

        if hierarchy_error:
            await respond(interaction, hierarchy_error)
            return

        self.bot.internal_actions.remember("kick", mitglied.id)

        try:
            await mitglied.kick(reason=f"{grund} | Moderator: {interaction.user}")
        except discord.Forbidden:
            await respond(interaction, "Ich darf dieses Mitglied nicht entfernen.")
            return

        case = await record_case_or_report(
            interaction,
            self.bot.moderation_store,
            action="Kick",
            target_id=mitglied.id,
            target_name=str(mitglied),
            moderator_id=interaction.user.id,
            moderator_name=str(interaction.user),
            reason=grund,
        )

        if case is None:
            return

        await respond(
            interaction,
            f"{mitglied} wurde entfernt. Fall {format_case_id(case['id'])}.",
        )

        embed = make_modlog_embed(
            case,
            "👢 Mitglied entfernt",
            "danger",
            target=mitglied,
            moderator=interaction.user,
        )

        await send_serverlog(self.bot, interaction.guild, embed)

    @app_commands.command(name="ban", description="Bannt ein Mitglied.")
    @app_commands.default_permissions(ban_members=True)
    @app_commands.checks.has_permissions(ban_members=True)
    async def ban(
        self,
        interaction: discord.Interaction,
        mitglied: discord.Member,
        grund: str,
        nachrichten_loeschen: app_commands.Range[int, 0, 7] = 0,
    ) -> None:
        hierarchy_error = check_target_hierarchy(interaction, mitglied)

        if hierarchy_error:
            await respond(interaction, hierarchy_error)
            return

        self.bot.internal_actions.remember("ban", mitglied.id)

        try:
            await interaction.guild.ban(
                mitglied,
                reason=f"{grund} | Moderator: {interaction.user}",
                delete_message_seconds=nachrichten_loeschen * 86400,
            )
        except discord.Forbidden:
            await respond(interaction, "Ich darf dieses Mitglied nicht bannen.")
            return

        case = await record_case_or_report(
            interaction,
            self.bot.moderation_store,
            action="Ban",
            target_id=mitglied.id,
            target_name=str(mitglied),
            moderator_id=interaction.user.id,
            moderator_name=str(interaction.user),
            reason=grund,
        )

        if case is None:
            return

        await respond(
            interaction,
            f"{mitglied} wurde gebannt. Fall {format_case_id(case['id'])}.",
        )

        embed = make_modlog_embed(
            case,
            "🔨 Mitglied gebannt",
            "danger",
            target=mitglied,
            moderator=interaction.user,
        )

        await send_serverlog(self.bot, interaction.guild, embed)

    @app_commands.command(name="tempban", description="Bannt ein Mitglied vorübergehend.")
    @app_commands.default_permissions(ban_members=True)
    @app_commands.checks.has_permissions(ban_members=True)
    async def tempban(
        self,
        interaction: discord.Interaction,
        mitglied: discord.Member,
        dauer: str,
        grund: str,
    ) -> None:
        hierarchy_error = check_target_hierarchy(interaction, mitglied)

        if hierarchy_error:
            await respond(interaction, hierarchy_error)
            return

        try:
            duration = parse_duration(dauer)
        except ValidationError as error:
            await respond(interaction, str(error))
            return

        expires_at = utc_now() + duration
        self.bot.internal_actions.remember("ban", mitglied.id)

        try:
            await interaction.guild.ban(
                mitglied,
                reason=f"{grund} | Temporärer Ban | Moderator: {interaction.user}",
            )
        except discord.Forbidden:
            await respond(interaction, "Ich darf dieses Mitglied nicht bannen.")
            return

        try:
            with self.bot.moderation_store.transaction() as data:
                case = create_case(
                    data,
                    action="Temporärer Ban",
                    target_id=mitglied.id,
                    target_name=str(mitglied),
                    moderator_id=interaction.user.id,
                    moderator_name=str(interaction.user),
                    reason=grund,
                    details={"expires_at": expires_at.isoformat(), "duration": dauer},
                )
                add_temporary_ban(
                    data,
                    user_id=mitglied.id,
                    user_name=str(mitglied),
                    expires_at=expires_at,
                    case_id=case["id"],
                )
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(
            interaction,
            f"{mitglied} wurde für {format_duration(duration)} gebannt.",
        )

        embed = make_modlog_embed(
            case,
            "⏱️ Temporärer Ban",
            "danger",
            target=mitglied,
            moderator=interaction.user,
        )
        embed.add_field(name="Endet", value=discord.utils.format_dt(expires_at, style="F"))

        await send_serverlog(self.bot, interaction.guild, embed)

    @app_commands.command(name="unban", description="Hebt einen Ban anhand der Benutzer-ID auf.")
    @app_commands.default_permissions(ban_members=True)
    @app_commands.checks.has_permissions(ban_members=True)
    async def unban(
        self,
        interaction: discord.Interaction,
        benutzer_id: str,
        grund: str = "Ban aufgehoben",
    ) -> None:
        try:
            user_id = int(benutzer_id)
        except ValueError:
            await respond(interaction, "Die Benutzer-ID ist ungültig.")
            return

        try:
            ban_entry = await interaction.guild.fetch_ban(discord.Object(id=user_id))
            self.bot.internal_actions.remember("unban", user_id)
            await interaction.guild.unban(
                ban_entry.user,
                reason=f"{grund} | Moderator: {interaction.user}",
            )
        except discord.NotFound:
            await respond(interaction, "Dieser Benutzer ist nicht gebannt.")
            return
        except discord.Forbidden:
            await respond(interaction, "Ich darf diesen Ban nicht aufheben.")
            return

        try:
            with self.bot.moderation_store.transaction() as data:
                remove_temporary_bans_for_user(data, user_id)
                case = create_case(
                    data,
                    action="Unban",
                    target_id=user_id,
                    target_name=str(ban_entry.user),
                    moderator_id=interaction.user.id,
                    moderator_name=str(interaction.user),
                    reason=grund,
                )
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(interaction, f"Ban von {ban_entry.user} wurde aufgehoben.")

        embed = make_modlog_embed(
            case,
            "✅ Ban aufgehoben",
            "success",
            moderator=interaction.user,
        )

        await send_serverlog(self.bot, interaction.guild, embed)

    @app_commands.command(name="role-add", description="Gibt einem Mitglied eine Rolle.")
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.checks.has_permissions(manage_roles=True)
    async def role_add(
        self,
        interaction: discord.Interaction,
        mitglied: discord.Member,
        rolle: discord.Role,
        grund: str = "Rolle vergeben",
    ) -> None:
        await self._modify_role(interaction, mitglied, rolle, True, grund)

    @app_commands.command(name="role-remove", description="Entfernt einem Mitglied eine Rolle.")
    @app_commands.default_permissions(manage_roles=True)
    @app_commands.checks.has_permissions(manage_roles=True)
    async def role_remove(
        self,
        interaction: discord.Interaction,
        mitglied: discord.Member,
        rolle: discord.Role,
        grund: str = "Rolle entfernt",
    ) -> None:
        await self._modify_role(interaction, mitglied, rolle, False, grund)

    async def _modify_role(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        role: discord.Role,
        add: bool,
        reason: str,
    ) -> None:
        hierarchy_error = check_target_hierarchy(interaction, member)

        if hierarchy_error:
            await respond(interaction, hierarchy_error)
            return

        role_error = check_role_hierarchy(interaction, role)

        if role_error:
            await respond(interaction, role_error)
            return

        if add and role in member.roles:
            await respond(interaction, "Das Mitglied hat diese Rolle bereits.")
            return

        if not add and role not in member.roles:
            await respond(interaction, "Das Mitglied hat diese Rolle nicht.")
            return

        self.bot.internal_actions.remember("member_role", member.id)
        audit_reason = f"{reason} | Moderator: {interaction.user}"

        try:
            if add:
                await member.add_roles(role, reason=audit_reason)
            else:
                await member.remove_roles(role, reason=audit_reason)
        except discord.Forbidden:
            await respond(interaction, "Ich darf diese Rolle nicht bearbeiten.")
            return

        case = await record_case_or_report(
            interaction,
            self.bot.moderation_store,
            action="Rolle vergeben" if add else "Rolle entfernt",
            target_id=member.id,
            target_name=str(member),
            moderator_id=interaction.user.id,
            moderator_name=str(interaction.user),
            reason=reason,
            details={"role_id": role.id, "role_name": role.name},
        )

        if case is None:
            return

        verb = "gegeben" if add else "entfernt"
        await respond(interaction, f"{role.mention} wurde {member.mention} {verb}.")

        embed = make_modlog_embed(
            case,
            "➕ Rolle vergeben" if add else "➖ Rolle entfernt",
            "success" if add else "warning",
            target=member,
            moderator=interaction.user,
        )
        embed.add_field(name="Rolle", value=role.mention, inline=False)

        await send_serverlog(self.bot, interaction.guild, embed)

    async def _expiry_loop(self) -> None:
        await self.bot.wait_until_ready()

        while not self.bot.is_closed():
            try:
                await self._expire_temporary_bans()
            except Exception:
                log.exception("Prüfung der temporären Bans ist fehlgeschlagen.")

            await asyncio.sleep(EXPIRY_INTERVAL_SECONDS)

    async def _expire_temporary_bans(self) -> None:
        guild = self.bot.get_guild(self.bot.settings.discord_server_id)

        if guild is None:
            return

        now = utc_now()

        for entry in list(self.bot.moderation_store.data["temporary_bans"]):
            parsed = read_temporary_ban(entry)

            if parsed is None:
                self._drop_temporary_ban(entry)
                continue

            user_id, expires_at = parsed

            if expires_at > now:
                continue

            self.bot.internal_actions.remember("unban", user_id)

            try:
                await guild.unban(
                    discord.Object(id=user_id),
                    reason="Temporärer Ban automatisch abgelaufen",
                )
            except discord.NotFound:
                self._drop_temporary_ban(entry)
                continue
            except (discord.Forbidden, discord.HTTPException) as error:
                log.warning("Temporärer Ban von %s konnte nicht aufgehoben werden: %s", user_id, error)
                continue

            bot_user = self.bot.user

            try:
                with self.bot.moderation_store.transaction() as data:
                    case = create_case(
                        data,
                        action="Automatisches Unban",
                        target_id=user_id,
                        target_name=str(entry.get("user_name", user_id)),
                        moderator_id=bot_user.id if bot_user else None,
                        moderator_name=str(bot_user) if bot_user else "Pixl-9000",
                        reason="Temporärer Ban automatisch abgelaufen",
                    )
                    remove_temporary_ban(data, entry)
            except PersistenceError as error:
                log.error("Automatisches Unban konnte nicht gespeichert werden: %s", error)
                continue

            embed = make_modlog_embed(case, "✅ Temporärer Ban abgelaufen", "success")

            await send_serverlog(self.bot, guild, embed)

    def _drop_temporary_ban(self, entry: dict) -> None:
        try:
            with self.bot.moderation_store.transaction() as data:
                remove_temporary_ban(data, entry)
        except PersistenceError as error:
            log.error("Temporärer Ban-Eintrag konnte nicht entfernt werden: %s", error)


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(ModerationActionsCog(bot))
