"""Platzhalter für Begrüßungen, Abschiede und Custom Commands."""

from __future__ import annotations

import discord

from pixl9000.domain.custom_commands.rules import render_template


def template_variables(
    user: discord.abc.User,
    channel: discord.abc.GuildChannel | discord.Thread,
    guild: discord.Guild,
    arguments: str = "",
) -> dict[str, str]:
    words = arguments.split()
    first = words[0] if words else ""
    second = words[1] if len(words) > 1 else ""

    return {
        "{user}": str(user),
        "{display_name}": getattr(user, "display_name", str(user)),
        "{mention}": user.mention,
        "{user_id}": str(user.id),
        "{channel}": channel.mention,
        "{channel_name}": channel.name,
        "{server}": guild.name,
        "{server_id}": str(guild.id),
        "{member_count}": str(guild.member_count or len(guild.members)),
        "{args}": arguments,
        "{arg1}": first,
        "{arg2}": second,
    }


def render_message(
    text: str,
    user: discord.abc.User,
    channel: discord.abc.GuildChannel | discord.Thread,
    guild: discord.Guild,
    arguments: str = "",
) -> str:
    return render_template(text, template_variables(user, channel, guild, arguments))
