"""Discord-Eingang für Tickets: Panel, Ticketkanäle und Schaltflächen."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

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
from pixl9000.domain.tickets.rules import (
    MAX_REASON_LENGTH,
    STATUS_OPEN,
    add_member,
    add_support_role,
    assign_claim,
    attach_channel_id,
    close,
    configure,
    discard_ticket,
    due_for_deletion,
    find_by_channel,
    forget,
    open_for_owner,
    open_ticket,
    remove_member,
    remove_support_role,
    toggle_claim,
)
from pixl9000.domain.tickets.transcript import format_transcript
from pixl9000.features.moderation.serverlog import send_serverlog
from pixl9000.infrastructure.discord.embeds import make_embed
from pixl9000.infrastructure.discord.jobs import BackgroundJob
from pixl9000.infrastructure.discord.responses import respond, send_storage_error

if TYPE_CHECKING:
    from pixl9000.application import PixlBot

log = logging.getLogger("pixl9000.tickets")

CLEANUP_INTERVAL_SECONDS = 60
DELETE_DELAY = timedelta(seconds=30)
TRANSCRIPT_DIR = "tickets_transcripts"
FOOTER = "Pixl-9000 • Tickets"


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


class TicketReasonModal(discord.ui.Modal, title="Ticket erstellen"):
    reason = discord.ui.TextInput(
        label="Worum geht es?",
        style=discord.TextStyle.paragraph,
        required=False,
        max_length=MAX_REASON_LENGTH,
    )

    def __init__(self, cog: TicketCog) -> None:
        super().__init__()
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog.create_ticket(interaction, str(self.reason.value or ""))


class ConfirmCloseView(discord.ui.View):
    def __init__(self, cog: TicketCog) -> None:
        super().__init__(timeout=60)
        self.cog = cog

    @discord.ui.button(label="Ja, schließen", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        self.stop()
        await self.cog.close_confirmed(interaction)

    @discord.ui.button(label="Abbrechen", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        self.stop()
        await interaction.response.edit_message(content="Abgebrochen.", view=None)


class TicketPanelView(discord.ui.View):
    """Persistente Panel-Schaltfläche; wird beim Start über `add_view` registriert."""

    def __init__(self, cog: TicketCog) -> None:
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(
        label="Ticket erstellen",
        style=discord.ButtonStyle.primary,
        custom_id="ticket:open",
    )
    async def open_ticket_button(
        self, interaction: discord.Interaction, _button: discord.ui.Button
    ) -> None:
        await self.cog.open_requested(interaction)


class TicketControlView(discord.ui.View):
    """Persistente Schaltflächen im Ticketkanal."""

    def __init__(self, cog: TicketCog) -> None:
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(
        label="Übernehmen",
        style=discord.ButtonStyle.secondary,
        custom_id="ticket:claim",
    )
    async def claim_button(
        self, interaction: discord.Interaction, _button: discord.ui.Button
    ) -> None:
        await self.cog.claim_requested(interaction)

    @discord.ui.button(
        label="Schließen",
        style=discord.ButtonStyle.danger,
        custom_id="ticket:close",
    )
    async def close_button(
        self, interaction: discord.Interaction, _button: discord.ui.Button
    ) -> None:
        await self.cog.close_requested(interaction)


class TicketCog(commands.Cog, name="Tickets"):
    def __init__(self, bot: PixlBot) -> None:
        self.bot = bot
        self._lock = asyncio.Lock()
        self._cleanup = BackgroundJob(
            "tickets-cleanup",
            CLEANUP_INTERVAL_SECONDS,
            self._cleanup_once,
            bot.wait_until_ready,
        )

    async def cog_load(self) -> None:
        self.bot.add_view(TicketPanelView(self))
        self.bot.add_view(TicketControlView(self))
        self._cleanup.start()

    def cog_unload(self) -> None:
        self._cleanup.stop()

    @property
    def _data(self) -> dict[str, Any]:
        return self.bot.stores.tickets.data

    def _is_staff(self, member: Any) -> bool:
        if not isinstance(member, discord.Member):
            return False

        if member.guild_permissions.manage_channels:
            return True

        support = set(self._data["support_role_ids"])
        return any(role.id in support for role in member.roles)

    async def _staff_ticket_channel(
        self, interaction: discord.Interaction
    ) -> discord.TextChannel | None:
        channel = interaction.channel

        if not isinstance(channel, discord.TextChannel):
            await respond(interaction, "Dieser Befehl funktioniert nur in einem Ticketkanal.")
            return None

        record = find_by_channel(self._data, channel.id)
        if record is None or record["status"] != STATUS_OPEN:
            await respond(interaction, "Dieser Befehl funktioniert nur in einem offenen Ticketkanal.")
            return None

        if not self._is_staff(interaction.user):
            await respond(interaction, "Nur Teammitglieder dürfen das.")
            return None

        return channel

    def _overwrites(
        self,
        guild: discord.Guild,
        owner: discord.Member,
        support_role_ids: list[int],
    ) -> dict[Any, discord.PermissionOverwrite]:
        overwrites: dict[Any, discord.PermissionOverwrite] = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            owner: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                attach_files=True,
                embed_links=True,
            ),
        }

        if guild.me is not None:
            overwrites[guild.me] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                manage_channels=True,
                manage_messages=True,
                read_message_history=True,
            )

        for role_id in support_role_ids:
            role = guild.get_role(int(role_id))
            if role is not None:
                overwrites[role] = discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True,
                    read_message_history=True,
                    manage_messages=True,
                )

        return overwrites

    async def _log(self, guild: discord.Guild, embed: discord.Embed) -> None:
        await send_serverlog(self.bot, guild, embed)

    # Schaltflächen und Modal

    async def open_requested(self, interaction: discord.Interaction) -> None:
        if open_for_owner(self._data, interaction.user.id) is not None:
            await respond(interaction, "Du hast bereits ein offenes Ticket.")
            return

        await interaction.response.send_modal(TicketReasonModal(self))

    async def create_ticket(self, interaction: discord.Interaction, reason: str) -> None:
        guild = interaction.guild
        member = interaction.user

        if guild is None or not isinstance(member, discord.Member):
            return

        category_id = self._data["category_id"]
        category = guild.get_channel(int(category_id)) if category_id else None

        if not isinstance(category, discord.CategoryChannel):
            await respond(interaction, "Das Ticketsystem ist noch nicht eingerichtet.")
            return

        async with self._lock:
            try:
                with self.bot.stores.tickets.transaction() as data:
                    record = open_ticket(
                        data,
                        owner_id=member.id,
                        reason=reason,
                        now=utc_now().isoformat(),
                    )
                    number = int(record["number"])
                    support_role_ids = list(data["support_role_ids"])
            except ValidationError as error:
                await respond(interaction, str(error))
                return
            except PersistenceError as error:
                await send_storage_error(interaction, error)
                return

            try:
                channel = await guild.create_text_channel(
                    f"ticket-{number:04d}",
                    category=category,
                    overwrites=self._overwrites(guild, member, support_role_ids),
                    reason=f"Ticket #{number} von {member}",
                )
            except discord.HTTPException as error:
                log.warning("Ticketkanal konnte nicht erstellt werden: %s", error)
                with self.bot.stores.tickets.transaction() as data:
                    discard_ticket(data, number)
                await respond(interaction, "Das Ticket konnte nicht erstellt werden.")
                return

            with self.bot.stores.tickets.transaction() as data:
                attach_channel_id(data, number, channel.id)

        reason_text = reason.strip() or "–"
        embed = make_embed(
            f"Ticket #{number:04d}",
            f"**Eröffnet von:** {member.mention}\n**Grund:** {reason_text}",
            color="info",
            actor=member,
            footer=FOOTER,
        )
        role_mentions = " ".join(
            role.mention
            for role in (guild.get_role(int(role_id)) for role_id in support_role_ids)
            if role is not None
        )
        await channel.send(
            content=role_mentions or None,
            embed=embed,
            view=TicketControlView(self),
            allowed_mentions=discord.AllowedMentions(roles=True, users=False, everyone=False),
        )
        await respond(interaction, f"Dein Ticket wurde erstellt: {channel.mention}")
        await self._log(
            guild,
            make_embed(
                "Ticket eröffnet",
                f"Ticket #{number:04d} in {channel.mention}",
                color="success",
                actor=member,
            ),
        )

    async def claim_requested(self, interaction: discord.Interaction) -> None:
        channel = interaction.channel
        guild = interaction.guild

        if not isinstance(channel, discord.TextChannel) or guild is None:
            return

        if not self._is_staff(interaction.user):
            await respond(interaction, "Nur Teammitglieder können Tickets übernehmen.")
            return

        try:
            with self.bot.stores.tickets.transaction() as data:
                record = find_by_channel(data, channel.id)
                if record is None:
                    raise NotFoundError("Dieses Ticket wurde nicht gefunden.")
                claimed = toggle_claim(record, interaction.user.id)
                number = int(record["number"])
        except (NotFoundError, ValidationError, ConflictError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        status = "übernommen" if claimed else "freigegeben"
        await interaction.response.send_message(
            f"Ticket #{number:04d} wurde von {interaction.user.mention} {status}.",
            allowed_mentions=discord.AllowedMentions.none(),
        )

    async def close_requested(self, interaction: discord.Interaction) -> None:
        channel = interaction.channel

        if not isinstance(channel, discord.TextChannel):
            return

        record = find_by_channel(self._data, channel.id)
        if record is None or record["status"] != STATUS_OPEN:
            await respond(interaction, "Dieses Ticket ist nicht mehr offen.")
            return

        is_owner = int(record["owner_id"]) == interaction.user.id
        if not is_owner and not self._is_staff(interaction.user):
            await respond(interaction, "Nur der Ticketbesitzer und Teammitglieder können schließen.")
            return

        await interaction.response.send_message(
            "Ticket wirklich schließen? Das Transkript wird gespeichert und der Kanal danach gelöscht.",
            view=ConfirmCloseView(self),
            ephemeral=True,
        )

    async def close_confirmed(self, interaction: discord.Interaction) -> None:
        channel = interaction.channel
        guild = interaction.guild

        if not isinstance(channel, discord.TextChannel) or guild is None:
            return

        await interaction.response.edit_message(content="Ticket wird geschlossen.", view=None)

        record = find_by_channel(self._data, channel.id)
        if record is None:
            await interaction.followup.send("Dieses Ticket wurde nicht gefunden.", ephemeral=True)
            return

        number = int(record["number"])

        try:
            transcript_path = await self._save_transcript(channel, number)
        except (OSError, discord.HTTPException) as error:
            log.error("Transkript für Ticket #%s fehlgeschlagen: %s", number, error)
            await interaction.followup.send(
                "Das Transkript konnte nicht gespeichert werden. Das Ticket bleibt offen.",
                ephemeral=True,
            )
            return

        now = utc_now()
        try:
            with self.bot.stores.tickets.transaction() as data:
                record = find_by_channel(data, channel.id)
                if record is None:
                    raise NotFoundError("Dieses Ticket wurde nicht gefunden.")
                close(
                    record,
                    closed_by=interaction.user.id,
                    now=now,
                    delete_at=now + DELETE_DELAY,
                )
        except (NotFoundError, ValidationError) as error:
            await interaction.followup.send(str(error), ephemeral=True)
            return
        except PersistenceError as error:
            await interaction.followup.send(f"Speichern fehlgeschlagen: {error}", ephemeral=True)
            return

        seconds = int(DELETE_DELAY.total_seconds())
        try:
            await channel.send(
                content=f"Ticket geschlossen. Der Kanal wird in {seconds} Sekunden gelöscht.",
                file=discord.File(transcript_path),
            )
        except discord.HTTPException as error:
            log.warning("Transkript konnte nicht angehängt werden: %s", error)

        embed = make_embed(
            "Ticket geschlossen",
            f"Ticket #{number:04d} wurde geschlossen.",
            color="neutral",
            actor=interaction.user,
            footer=FOOTER,
        )
        embed.add_field(name="Besitzer", value=f"<@{record['owner_id']}>", inline=True)
        embed.add_field(name="Transkript", value=str(transcript_path.name), inline=True)
        await self._log(guild, embed)

    async def _save_transcript(self, channel: discord.TextChannel, number: int) -> Path:
        entries: list[tuple[Any, str, str]] = []

        async for message in channel.history(limit=None, oldest_first=True):
            content = message.content or ""
            if message.attachments:
                links = " ".join(attachment.url for attachment in message.attachments)
                content = f"{content} {links}".strip()
            entries.append((message.created_at, message.author.display_name, content))

        text = format_transcript(entries)
        path = self.bot.settings.data_dir / TRANSCRIPT_DIR / f"ticket-{number:04d}.txt"
        await asyncio.to_thread(_write_text, path, text)

        return path

    # Befehle

    @app_commands.command(name="ticket-setup", description="Richtet das Ticketsystem ein.")
    @app_commands.describe(
        panelkanal="Kanal, in dem das Ticket-Panel erscheint",
        kategorie="Kategorie, in der Ticketkanäle angelegt werden",
    )
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.checks.has_permissions(manage_channels=True)
    async def ticket_setup(
        self,
        interaction: discord.Interaction,
        panelkanal: discord.TextChannel,
        kategorie: discord.CategoryChannel,
    ) -> None:
        try:
            with self.bot.stores.tickets.transaction() as data:
                configure(data, panel_channel_id=panelkanal.id, category_id=kategorie.id)
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(
            interaction,
            f"Ticketsystem eingerichtet: Panel in {panelkanal.mention}, Kanäle in {kategorie.name}.",
        )

    @app_commands.command(name="ticket-panel", description="Veröffentlicht das Ticket-Panel.")
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.checks.has_permissions(manage_channels=True)
    async def ticket_panel(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        panel_id = self._data["panel_channel_id"]
        channel = guild.get_channel(int(panel_id)) if guild and panel_id else None

        if not isinstance(channel, discord.TextChannel):
            await respond(interaction, "Bitte zuerst /ticket-setup ausführen.")
            return

        embed = make_embed(
            "Support-Tickets",
            "Klicke auf den Button, um ein privates Ticket mit dem Team zu eröffnen.",
            color="info",
            footer=FOOTER,
        )
        try:
            await channel.send(embed=embed, view=TicketPanelView(self))
        except discord.HTTPException as error:
            log.warning("Ticket-Panel konnte nicht gesendet werden: %s", error)
            await respond(interaction, "Das Panel konnte nicht gesendet werden.")
            return

        await respond(interaction, f"Das Panel wurde in {channel.mention} veröffentlicht.")

    @app_commands.command(
        name="ticket-rolle-hinzufuegen", description="Fügt eine Support-Rolle für Tickets hinzu."
    )
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.checks.has_permissions(manage_channels=True)
    async def ticket_role_add(self, interaction: discord.Interaction, rolle: discord.Role) -> None:
        try:
            with self.bot.stores.tickets.transaction() as data:
                add_support_role(data, rolle.id)
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(interaction, f"{rolle.name} ist jetzt Support-Rolle.")

    @app_commands.command(
        name="ticket-rolle-entfernen", description="Entfernt eine Support-Rolle für Tickets."
    )
    @app_commands.default_permissions(manage_channels=True)
    @app_commands.checks.has_permissions(manage_channels=True)
    async def ticket_role_remove(self, interaction: discord.Interaction, rolle: discord.Role) -> None:
        try:
            with self.bot.stores.tickets.transaction() as data:
                remove_support_role(data, rolle.id)
        except NotFoundError as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await respond(interaction, f"{rolle.name} ist keine Support-Rolle mehr.")

    @app_commands.command(
        name="ticket-hinzufuegen", description="Fügt ein Mitglied dem aktuellen Ticket hinzu."
    )
    async def ticket_add(self, interaction: discord.Interaction, mitglied: discord.Member) -> None:
        channel = await self._staff_ticket_channel(interaction)
        if channel is None:
            return

        try:
            with self.bot.stores.tickets.transaction() as data:
                record = find_by_channel(data, channel.id)
                if record is None:
                    raise NotFoundError("Dieses Ticket wurde nicht gefunden.")
                add_member(record, mitglied.id)
        except (NotFoundError, ValidationError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await channel.set_permissions(
            mitglied,
            view_channel=True,
            send_messages=True,
            read_message_history=True,
            attach_files=True,
            embed_links=True,
        )
        await respond(interaction, f"{mitglied.mention} wurde zum Ticket hinzugefügt.")

    @app_commands.command(
        name="ticket-entfernen", description="Entfernt ein Mitglied aus dem aktuellen Ticket."
    )
    async def ticket_remove(self, interaction: discord.Interaction, mitglied: discord.Member) -> None:
        channel = await self._staff_ticket_channel(interaction)
        if channel is None:
            return

        try:
            with self.bot.stores.tickets.transaction() as data:
                record = find_by_channel(data, channel.id)
                if record is None:
                    raise NotFoundError("Dieses Ticket wurde nicht gefunden.")
                remove_member(record, mitglied.id)
        except (NotFoundError, ValidationError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await channel.set_permissions(mitglied, overwrite=None)
        await respond(interaction, f"{mitglied.mention} wurde aus dem Ticket entfernt.")

    @app_commands.command(
        name="ticket-uebergeben", description="Übergibt die Bearbeitung des Tickets an ein Teammitglied."
    )
    async def ticket_transfer(
        self, interaction: discord.Interaction, teammitglied: discord.Member
    ) -> None:
        channel = await self._staff_ticket_channel(interaction)
        if channel is None:
            return

        if not self._is_staff(teammitglied):
            await respond(interaction, "Die Übergabe ist nur an Teammitglieder möglich.")
            return

        try:
            with self.bot.stores.tickets.transaction() as data:
                record = find_by_channel(data, channel.id)
                if record is None:
                    raise NotFoundError("Dieses Ticket wurde nicht gefunden.")
                assign_claim(record, teammitglied.id)
        except (NotFoundError, ValidationError) as error:
            await respond(interaction, str(error))
            return
        except PersistenceError as error:
            await send_storage_error(interaction, error)
            return

        await interaction.response.send_message(
            f"Die Bearbeitung wurde an {teammitglied.mention} übergeben.",
            allowed_mentions=discord.AllowedMentions.none(),
        )

    # Hintergrundjob

    async def _cleanup_once(self) -> None:
        guild = self.bot.get_guild(self.bot.settings.discord_server_id)
        if guild is None:
            return

        due = [
            (int(record["number"]), record["channel_id"])
            for record in due_for_deletion(self._data, utc_now())
        ]

        for number, channel_id in due:
            if channel_id is not None:
                channel = guild.get_channel(int(channel_id))
                if channel is not None:
                    try:
                        await channel.delete(reason=f"Ticket #{number} geschlossen")
                    except discord.NotFound:
                        pass
                    except discord.HTTPException as error:
                        log.warning("Ticketkanal #%s konnte nicht gelöscht werden: %s", number, error)
                        continue

            with self.bot.stores.tickets.transaction() as data:
                forget(data, number)


async def setup(bot: PixlBot) -> None:
    await bot.add_cog(TicketCog(bot))
