"""Composition Root: baut Bot, lädt Features und startet die Anwendung."""

from __future__ import annotations

import logging
import sys
from datetime import datetime

import discord
from discord import app_commands
from discord.ext import commands

from pixl9000.core.errors import ConfigError, PersistenceError
from pixl9000.core.logging import setup_logging
from pixl9000.core.paths import base_dir, bundled_dir
from pixl9000.core.settings import CONFIG_FILE_NAME, Settings, load_settings
from pixl9000.core.time import utc_now
from pixl9000.infrastructure.discord.internal_actions import InternalActionTracker
from pixl9000.infrastructure.discord.presence import AiPresence
from pixl9000.infrastructure.discord.responses import respond
from pixl9000.infrastructure.persistence.config_file import (
    read_config_value,
    write_config_value,
)
from pixl9000.infrastructure.persistence.document_store import DocumentStore
from pixl9000.infrastructure.persistence.feature_stores import (
    FeatureStores,
    load_feature_stores,
)
from pixl9000.infrastructure.persistence.moderation_store import ModerationStore
from pixl9000.infrastructure.persistence.repositories import (
    TextResources,
    bot_data_repository,
    load_text_resources,
    moderation_repository,
)
from pixl9000.infrastructure.persistence.sqlite_store import import_json_documents

log = logging.getLogger("pixl9000")

FEATURE_EXTENSIONS = (
    "pixl9000.features.usertools.cog",
    "pixl9000.features.moderation.cog",
    "pixl9000.features.moderation.actions",
    "pixl9000.features.moderation.channels",
    "pixl9000.features.moderation.events",
    "pixl9000.features.welcome.cog",
    "pixl9000.features.reminders.cog",
    "pixl9000.features.custom_commands.cog",
    "pixl9000.features.chat.cog",
    "pixl9000.features.messaging.cog",
    "pixl9000.features.status.cog",
    "pixl9000.features.role_menus.cog",
    "pixl9000.features.temporary_voice.cog",
    "pixl9000.features.tickets.cog",
    "pixl9000.features.scheduled_messages.cog",
    "pixl9000.features.polls.cog",
    "pixl9000.features.birthdays.cog",
    "pixl9000.features.suggestions.cog",
    "pixl9000.features.starboard.cog",
    "pixl9000.features.giveaways.cog",
    "pixl9000.features.statistics.cog",
    "pixl9000.features.autoclean.cog",
    "pixl9000.features.help.cog",
)


class PixlBot(commands.Bot):
    def __init__(self, settings: Settings) -> None:
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        intents.presences = True
        intents.moderation = True
        intents.voice_states = True

        super().__init__(command_prefix=commands.when_mentioned, intents=intents)

        self.settings = settings
        self.started_at: datetime = utc_now()
        self.server = discord.Object(id=settings.discord_server_id)
        self.moderation_store = ModerationStore(moderation_repository(settings.data_dir))
        self.bot_data_store = DocumentStore(bot_data_repository(settings.data_dir))
        self.stores: FeatureStores = load_feature_stores(settings.data_dir)
        self.text_resources: TextResources = load_text_resources(settings.data_dir, bundled_dir())
        self.internal_actions = InternalActionTracker()
        self.ai_presence = AiPresence(self)
        self.bulk_delete_message_ids: set[int] = set()
        self.tree.error(self._on_app_command_error)

    async def setup_hook(self) -> None:
        for extension in FEATURE_EXTENSIONS:
            await self.load_extension(extension)
            log.info("Extension geladen: %s", extension)

        self.tree.copy_global_to(guild=self.server)

        try:
            synced = await self.tree.sync(guild=self.server)
        except discord.HTTPException as error:
            log.error("Slash-Commands konnten nicht synchronisiert werden: %s", error)
        else:
            log.info("Server-Slash-Commands synchronisiert: %d", len(synced))

    async def on_ready(self) -> None:
        log.info("Pixl-9000 ist online als %s", self.user)
        log.info("Modell: %s | Endpunkt: %s", self.settings.model, self.settings.lm_studio_url)

    async def close(self) -> None:
        log.info("Pixl-9000 wird beendet.")
        await super().close()

    async def on_app_command_completion(
        self,
        interaction: discord.Interaction,
        command: app_commands.Command | app_commands.ContextMenu,
    ) -> None:
        channel = getattr(interaction.channel, "name", None) or interaction.channel_id
        options = dict(vars(interaction.namespace))
        log.info(
            "Befehl /%s von %s in #%s: %s",
            command.qualified_name,
            interaction.user,
            channel,
            options or "ohne Optionen",
        )

    async def _on_app_command_error(
        self,
        interaction: discord.Interaction,
        error: app_commands.AppCommandError,
    ) -> None:
        if isinstance(error, app_commands.MissingPermissions):
            missing = ", ".join(error.missing_permissions)
            message = f"Dir fehlen die erforderlichen Berechtigungen: {missing}"
        else:
            original = getattr(error, "original", error)
            log.error("Slash-Command-Fehler: %s: %s", type(original).__name__, original)
            message = "Der Befehl konnte nicht ausgeführt werden."

        try:
            await respond(interaction, message)
        except discord.HTTPException:
            pass


def _is_server_id(value: object) -> bool:
    text = str(value or "").strip()
    return text.isdigit() and int(text) > 0


def ensure_discord_server_id() -> None:
    path = base_dir() / CONFIG_FILE_NAME

    if not path.is_file() or not sys.stdin or not sys.stdin.isatty():
        return

    if _is_server_id(read_config_value(path, "discord_server_id")):
        return

    print("Die Server-ID fehlt in config.json.")
    print("Discord: Entwicklermodus aktivieren, dann Rechtsklick auf den Server > Server-ID kopieren.")

    while True:
        answer = input("Server-ID eingeben: ").strip()
        if _is_server_id(answer):
            break
        print("Bitte nur die Zahl eingeben.")

    write_config_value(path, "discord_server_id", int(answer))
    print("Server-ID gespeichert.")


def run() -> None:
    try:
        ensure_discord_server_id()
        settings = load_settings()
    except (ConfigError, PersistenceError) as error:
        sys.exit(f"Konfigurationsfehler:\n{error}")

    setup_logging(getattr(logging, settings.log_level))

    try:
        import_json_documents(settings.data_dir)
        bot = PixlBot(settings)
    except (ConfigError, PersistenceError) as error:
        sys.exit(f"Daten oder Textdateien konnten nicht geladen werden:\n{error}")

    try:
        bot.run(settings.discord_token, log_handler=None)
    except discord.LoginFailure:
        sys.exit("Discord-Anmeldung fehlgeschlagen. Prüfe den Token in .env, config.json oder DISCORD_TOKEN.")
