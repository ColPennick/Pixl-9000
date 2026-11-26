import asyncio

from pixl9000.application import FEATURE_EXTENSIONS, PixlBot
from pixl9000.core.settings import Settings


def _write_text_resources(tmp_path):
    (tmp_path / "system_prompt.txt").write_text("Du bist Pixl-9000.", encoding="utf-8")
    (tmp_path / "offline_replies.txt").write_text("Ich bin gerade offline.\n", encoding="utf-8")
    (tmp_path / "empty_prompt_replies.txt").write_text("Was soll ich sagen?\n", encoding="utf-8")
    (tmp_path / "bot_guide.txt").write_text("PIXL-9000 BEFEHLE\n", encoding="utf-8")


def _settings(tmp_path):
    _write_text_resources(tmp_path)
    return Settings(
        data_dir=tmp_path,
        discord_token="test",
        discord_server_id=1,
        lm_studio_url="http://127.0.0.1:1234/v1/chat/completions",
        model="modell",
        command="!ai",
        temperature=0.7,
        top_p=0.9,
        max_tokens=700,
        repeat_penalty=1.1,
        request_timeout=180,
        message_chunk_size=1900,
    )


async def _block_until_cancelled() -> None:
    # Ohne Login ist der Client nicht bereit; die Hintergrundschleifen sollen
    # bis zum Entladen der Cogs blockieren, statt sofort zu scheitern.
    await asyncio.Event().wait()


def test_feature_extensions_register_commands(tmp_path, monkeypatch):
    bot = PixlBot(_settings(tmp_path))
    monkeypatch.setattr(bot, "wait_until_ready", _block_until_cancelled)

    async def load_features():
        for extension in FEATURE_EXTENSIONS:
            await bot.load_extension(extension)

        names = {command.name for command in bot.tree.get_commands()}

        for extension in FEATURE_EXTENSIONS:
            await bot.unload_extension(extension)

        return names

    names = asyncio.run(load_features())

    assert {
        # Moderation
        "warn",
        "warnings",
        "warn-remove",
        "serverlog",
        "timeout",
        "untimeout",
        "kick",
        "ban",
        "tempban",
        "unban",
        "role-add",
        "role-remove",
        "slowmode",
        "lock",
        "unlock",
        "clear",
        # Usertools
        "avatar",
        "choose",
        "userinfo",
        "serverinfo",
        "roleinfo",
        "channelinfo",
        "poll",
        # Welcome, reminders, custom commands
        "welcome",
        "remind",
        "reminders",
        "reminder-delete",
        "custom-add",
        "custom-edit",
        "custom-delete",
        "custom-list",
        # Messaging, status
        "say",
        "embed-send",
        "bot-status",
        "help",
    } <= names
    assert not (tmp_path / "moderation_data.json").exists()
    assert not (tmp_path / "bot_data.json").exists()
