"""Serverlog-Listener und Erkennung externer Moderationsaktionen."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import discord
from discord.ext import commands

from pixl9000.domain.common.text import truncate
from pixl9000.features.moderation.serverlog import get_serverlog_channel, send_serverlog
from pixl9000.features.moderation.support import record_case_quietly
from pixl9000.features.welcome.messages import send_goodbye
from pixl9000.infrastructure.discord.audit import find_recent_audit_entry
from pixl9000.infrastructure.discord.embeds import make_embed
from pixl9000.infrastructure.discord.formatting import format_permissions, format_roles
from pixl9000.infrastructure.discord.modlog import make_modlog_embed

if TYPE_CHECKING:
    from pixl9000.application import PixlBot


class ModerationEventsCog(commands.Cog, name="ModerationEvents"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot

    async def _report_external_case(
        self,
        *,
        guild: discord.Guild,
        action: str,
        title: str,
        color: str,
        user: discord.abc.User,
        moderator: discord.abc.User | None,
        reason: str | None,
    ) -> None:
        case = record_case_quietly(
            self.bot.moderation_store,
            action=action,
            target_id=user.id,
            target_name=str(user),
            moderator_id=moderator.id if moderator else None,
            moderator_name=str(moderator) if moderator else None,
            reason=reason,
        )

        if case is None:
            return

        embed = make_modlog_embed(case, title, color, target=user, moderator=moderator)

        await send_serverlog(self.bot, guild, embed)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        embed = make_embed("📥 Mitglied beigetreten", member.mention, "success", member)

        embed.add_field(name="Benutzer", value=f"{member}\n`{member.id}`", inline=False)
        embed.add_field(
            name="Konto erstellt",
            value=discord.utils.format_dt(member.created_at, style="F"),
            inline=False,
        )
        embed.set_thumbnail(url=member.display_avatar.url)

        await send_serverlog(self.bot, member.guild, embed)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        await asyncio.sleep(1)

        kick_entry = await find_recent_audit_entry(
            member.guild,
            discord.AuditLogAction.kick,
            member.id,
        )

        if kick_entry is not None:
            if self.bot.internal_actions.was_recent("kick", member.id):
                return

            await self._report_external_case(
                guild=member.guild,
                action="Externer Kick",
                title="👢 Mitglied entfernt",
                color="danger",
                user=member,
                moderator=kick_entry.user,
                reason=kick_entry.reason,
            )
            return

        ban_entry = await find_recent_audit_entry(
            member.guild,
            discord.AuditLogAction.ban,
            member.id,
        )

        if ban_entry is not None:
            if self.bot.internal_actions.was_recent("ban", member.id):
                return

            await self._report_external_case(
                guild=member.guild,
                action="Externer Ban",
                title="🔨 Mitglied gebannt",
                color="danger",
                user=member,
                moderator=ban_entry.user,
                reason=ban_entry.reason,
            )
            return

        await send_goodbye(self.bot, member)

        embed = make_embed("📤 Mitglied verlassen", member.mention, "danger", member)

        embed.add_field(name="Benutzer", value=f"{member}\n`{member.id}`", inline=False)
        embed.add_field(name="Rollen", value=truncate(format_roles(member.roles)), inline=False)
        embed.set_thumbnail(url=member.display_avatar.url)

        await send_serverlog(self.bot, member.guild, embed)

    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, user: discord.User) -> None:
        if self.bot.internal_actions.was_recent("unban", user.id):
            return

        await asyncio.sleep(1)

        entry = await find_recent_audit_entry(
            guild,
            discord.AuditLogAction.unban,
            user.id,
        )

        await self._report_external_case(
            guild=guild,
            action="Externer Unban",
            title="✅ Ban aufgehoben",
            color="success",
            user=user,
            moderator=entry.user if entry else None,
            reason=entry.reason if entry else None,
        )

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        if before.nick != after.nick:
            embed = make_embed("✏️ Nickname geändert", after.mention, "warning", after)

            embed.add_field(name="Vorher", value=before.nick or before.name)
            embed.add_field(name="Nachher", value=after.nick or after.name)

            await send_serverlog(self.bot, after.guild, embed)

        before_roles = set(before.roles)
        after_roles = set(after.roles)

        added_roles = [role for role in after_roles - before_roles if not role.is_default()]
        removed_roles = [role for role in before_roles - after_roles if not role.is_default()]

        if (added_roles or removed_roles) and not self.bot.internal_actions.was_recent(
            "member_role", after.id
        ):
            embed = make_embed("🛡️ Rollen geändert", after.mention, "warning", after)

            if added_roles:
                embed.add_field(name="➕ Hinzugefügt", value=format_roles(added_roles), inline=False)

            if removed_roles:
                embed.add_field(name="➖ Entfernt", value=format_roles(removed_roles), inline=False)

            await send_serverlog(self.bot, after.guild, embed)

        if before.timed_out_until != after.timed_out_until:
            internal_action = self.bot.internal_actions.was_recent(
                "timeout", after.id
            ) or self.bot.internal_actions.was_recent("untimeout", after.id)

            if not internal_action:
                embed = make_embed(
                    "⏳ Timeout gesetzt" if after.timed_out_until else "✅ Timeout aufgehoben",
                    after.mention,
                    "danger" if after.timed_out_until else "success",
                    after,
                )

                if after.timed_out_until:
                    embed.add_field(
                        name="Bis",
                        value=discord.utils.format_dt(after.timed_out_until, style="F"),
                    )

                await send_serverlog(self.bot, after.guild, embed)

    async def _find_voice_actor(
        self,
        member: discord.Member,
        action: discord.AuditLogAction,
    ) -> discord.abc.User | None:
        await asyncio.sleep(1)

        entry = await find_recent_audit_entry(member.guild, action, member.id)

        return entry.user if entry else None

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        if before.channel == after.channel:
            changes: list[str] = []

            properties = {
                "self_mute": "Selbst stumm",
                "self_deaf": "Selbst taub",
                "mute": "Server-stumm",
                "deaf": "Server-taub",
                "self_stream": "Stream",
                "self_video": "Kamera",
                "suppress": "Zuhörer (Bühne)",
            }

            for attribute, label in properties.items():
                if getattr(before, attribute) != getattr(after, attribute):
                    state = "aktiviert" if getattr(after, attribute) else "deaktiviert"
                    changes.append(f"**{label}:** {state}")

            if before.requested_to_speak_at != after.requested_to_speak_at:
                state = "gestellt" if after.requested_to_speak_at else "zurückgezogen"
                changes.append(f"**Sprechanfrage:** {state}")

            if changes and after.channel:
                embed = make_embed("🎙️ Voice-Status geändert", "\n".join(changes), "voice", member)
                embed.add_field(name="Kanal", value=after.channel.mention)

                await send_serverlog(self.bot, member.guild, embed)

            return

        if before.channel is None and after.channel is not None:
            embed = make_embed(
                "📥 Voice-Kanal betreten",
                f"{member.mention} ist {after.channel.mention} beigetreten.",
                "success",
                member,
            )

        elif after.channel is None and before.channel is not None:
            embed = make_embed(
                "📤 Voice-Kanal verlassen",
                f"{member.mention} hat {before.channel.mention} verlassen.",
                "danger",
                member,
            )

            actor = await self._find_voice_actor(member, discord.AuditLogAction.member_disconnect)

            if actor is not None:
                embed.add_field(name="Durch", value=str(actor), inline=False)

        elif before.channel is not None and after.channel is not None:
            embed = make_embed("🔀 Voice-Kanal gewechselt", member.mention, "voice", member)
            embed.add_field(name="Von", value=before.channel.mention)
            embed.add_field(name="Nach", value=after.channel.mention)

            actor = await self._find_voice_actor(member, discord.AuditLogAction.member_move)

            if actor is not None:
                embed.add_field(name="Durch", value=str(actor), inline=False)

        else:
            return

        await send_serverlog(self.bot, member.guild, embed)

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message) -> None:
        if before.author.bot or before.guild is None or before.content == after.content:
            return

        if get_serverlog_channel(self.bot, before.guild) == before.channel:
            return

        embed = make_embed(
            "✏️ Nachricht bearbeitet",
            f"{after.jump_url} in {after.channel.mention}",
            "warning",
            after.author,
        )

        embed.add_field(name="Vorher", value=truncate(before.content), inline=False)
        embed.add_field(name="Nachher", value=truncate(after.content), inline=False)

        await send_serverlog(self.bot, after.guild, embed)

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message) -> None:
        if message.id in self.bot.bulk_delete_message_ids:
            self.bot.bulk_delete_message_ids.discard(message.id)
            return

        if message.guild is None or message.author.bot:
            return

        if get_serverlog_channel(self.bot, message.guild) == message.channel:
            return

        embed = make_embed(
            "🗑️ Nachricht gelöscht",
            f"Nachricht in {message.channel.mention} wurde gelöscht.",
            "danger",
            message.author,
        )

        embed.add_field(name="Inhalt", value=truncate(message.content), inline=False)

        if message.attachments:
            filenames = "\n".join(attachment.filename for attachment in message.attachments)
            embed.add_field(name="Anhänge", value=truncate(filenames), inline=False)

        embed.add_field(name="Autor", value=f"{message.author.mention}\n`{message.author.id}`")

        await send_serverlog(self.bot, message.guild, embed)

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel) -> None:
        embed = make_embed("➕ Kanal erstellt", f"{channel.mention} wurde erstellt.", "success")
        embed.add_field(name="Typ", value=str(channel.type))

        await send_serverlog(self.bot, channel.guild, embed)

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        embed = make_embed("🗑️ Kanal gelöscht", f"**{channel.name}** wurde gelöscht.", "danger")
        embed.add_field(name="Typ", value=str(channel.type))

        await send_serverlog(self.bot, channel.guild, embed)

    @commands.Cog.listener()
    async def on_guild_channel_update(
        self,
        before: discord.abc.GuildChannel,
        after: discord.abc.GuildChannel,
    ) -> None:
        if self.bot.internal_actions.was_recent("channel_update", after.id):
            return

        changes: list[str] = []

        if before.name != after.name:
            changes.append(f"**Name:** `{before.name}` → `{after.name}`")

        if getattr(before, "topic", None) != getattr(after, "topic", None):
            changes.append("**Thema wurde geändert.**")

        if getattr(before, "slowmode_delay", None) != getattr(after, "slowmode_delay", None):
            changes.append(
                f"**Slowmode:** {getattr(before, 'slowmode_delay', 0)} s "
                f"→ {getattr(after, 'slowmode_delay', 0)} s"
            )

        if before.overwrites != after.overwrites:
            changes.append("**Kanalberechtigungen wurden geändert.**")

        if not changes:
            return

        embed = make_embed("🛠️ Kanal geändert", "\n".join(changes), "warning")
        embed.add_field(name="Kanal", value=after.mention)

        await send_serverlog(self.bot, after.guild, embed)

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role) -> None:
        embed = make_embed("➕ Rolle erstellt", role.mention, "success")
        embed.add_field(
            name="Berechtigungen",
            value=truncate(format_permissions(role.permissions)),
            inline=False,
        )

        await send_serverlog(self.bot, role.guild, embed)

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role) -> None:
        embed = make_embed("🗑️ Rolle gelöscht", f"**{role.name}**", "danger")

        await send_serverlog(self.bot, role.guild, embed)

    @commands.Cog.listener()
    async def on_guild_role_update(self, before: discord.Role, after: discord.Role) -> None:
        changes: list[str] = []

        if before.name != after.name:
            changes.append(f"**Name:** `{before.name}` → `{after.name}`")

        if before.color != after.color:
            changes.append(f"**Farbe:** `{before.color}` → `{after.color}`")

        if before.permissions != after.permissions:
            changes.append("**Berechtigungen wurden geändert.**")

        if not changes:
            return

        embed = make_embed("🛡️ Rolle geändert", "\n".join(changes), "warning")
        embed.add_field(name="Rolle", value=after.mention)

        await send_serverlog(self.bot, after.guild, embed)


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(ModerationEventsCog(bot))
