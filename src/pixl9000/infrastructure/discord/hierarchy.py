"""Rollenprüfung für Moderationsbefehle gegen Ziel-Mitglieder."""

from __future__ import annotations

import discord


def check_target_hierarchy(interaction: discord.Interaction, target: discord.Member) -> str | None:
    """Gibt eine Fehlermeldung zurück oder None, wenn die Aktion erlaubt ist."""
    if interaction.guild is None:
        return "Der Befehl funktioniert nur auf einem Server."

    if not isinstance(interaction.user, discord.Member):
        return "Deine Serverrolle konnte nicht geprüft werden."

    bot_member = interaction.guild.me

    if bot_member is None:
        return "Meine Serverrolle konnte nicht geprüft werden."

    if target.id == interaction.user.id:
        return "Du kannst diesen Befehl nicht gegen dich selbst verwenden."

    if target.id == interaction.guild.owner_id:
        return "Der Serverbesitzer kann damit nicht moderiert werden."

    if interaction.user.id != interaction.guild.owner_id and target.top_role >= interaction.user.top_role:
        return (
            "Die höchste Rolle des Mitglieds ist "
            "gleich hoch oder höher als deine Rolle."
        )

    if target.top_role >= bot_member.top_role:
        return "Meine höchste Rolle muss über der Rolle des Mitglieds stehen."

    return None


def check_role_hierarchy(interaction: discord.Interaction, role: discord.Role) -> str | None:
    if interaction.guild is None:
        return "Der Befehl funktioniert nur auf einem Server."

    bot_member = interaction.guild.me

    if bot_member is None:
        return "Meine Serverrolle konnte nicht geprüft werden."

    if role.is_default():
        return "Die Standardrolle @everyone kann nicht vergeben werden."

    if role.managed:
        return "Diese Rolle wird von Discord oder einer Integration verwaltet."

    if (
        isinstance(interaction.user, discord.Member)
        and interaction.user.id != interaction.guild.owner_id
        and role >= interaction.user.top_role
    ):
        return "Die Rolle ist gleich hoch oder höher als deine höchste Rolle."

    if role >= bot_member.top_role:
        return "Meine Rolle muss über der Zielrolle stehen."

    return None
