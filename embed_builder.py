"""
=============================================================================
PROJEKT:        51st | Onyx Radar — Arma 3 Server Status Bot
DATEI:          embed_builder.py
BESCHREIBUNG:   Erstellt das Discord-Status-Embed sowie die persistente
                Refresh-Button-View für das Live-Status-Panel.

SERVER:         51st Onyx Legion Est.2026
TEAM:           51st Onyx Tech-Corps
ENTWICKLER:     Imperator Keksi (Discord-ID: 660922908427812885)
=============================================================================
"""

from __future__ import annotations

from datetime import datetime, timezone
import time
from typing import TYPE_CHECKING, Optional

import discord

from a2s_client import ArmaServerStatus
from config import (
    COLOR_OFFLINE,
    COLOR_ONLINE,
    COLOR_PRIMARY,
    DEFAULT_GITHUB_URL,
    DEV_FOOTER,
    DEV_MENTION,
    DEV_MOTTO,
    DEV_WEBSITE,
    BotConfig,
)

if TYPE_CHECKING:
    from main import OnyxRadarBot


STATS_CATEGORY_NAME = "📊 SERVER · STATS"


def format_stats_channel_names(
    status: ArmaServerStatus,
    member_count: int,
    boost_count: int,
    boost_tier: int,
) -> dict[str, str]:
    """Formatiert die 4 gesperrten Voice-Kanalnamen für die 📊 SERVER · STATS-Kategorie."""
    status_text = "📡 | Status: 🟢 Online" if status.online else "📡 | Status: 🔴 Offline"
    players_text = (
        f"🎮 | Spieler: {status.players} / {status.max_players}"
        if status.online
        else "🎮 | Spieler: 0 / 0"
    )
    return {
        "status": status_text,
        "players": players_text,
        "members": f"👥 | Mitglieder: {member_count}",
        "boosts": f"💎 | Boosts: {boost_count} (Stufe {boost_tier})",
    }


def build_player_bar(players: int, max_players: int, slots: int = 10) -> str:
    """Erzeugt eine kompakte Auslastungsleiste für die Spielerzahl."""
    if max_players <= 0:
        return f"{'▱' * slots} (0%)"
    ratio = max(0.0, min(1.0, players / max_players))
    filled = round(ratio * slots)
    percent = round(ratio * 100)
    return f"{'▰' * filled}{'▱' * (slots - filled)} ({percent}%)"


def build_status_embed(status: ArmaServerStatus, cfg: BotConfig) -> discord.Embed:
    """Erstellt ein übersichtliches deutsches Status-Embed für Arma 3."""
    if status.online:
        server_label = status.server_name or "51st Onyx Legion"
        description = f"Der Arma 3 Server **{server_label}** ist aktuell **erreichbar**."
        color = COLOR_ONLINE
        status_value = "🟢 **ONLINE**"
        if status.ping_ms is not None:
            status_value += f" • {status.ping_ms} ms"
        players_value = (
            f"**{status.players} / {status.max_players}**\n"
            f"{build_player_bar(status.players, status.max_players)}"
        )
    else:
        description = "Der Arma 3 Server ist aktuell **offline** oder nicht erreichbar."
        color = COLOR_OFFLINE
        status_value = "🔴 **OFFLINE**"
        players_value = "**0 / 0**"

    embed = discord.Embed(
        title=cfg.embed_title,
        description=description,
        color=color,
        timestamp=status.checked_at,
    )

    embed.add_field(name="📡 Status", value=status_value, inline=True)
    embed.add_field(name="👥 Spieler", value=players_value, inline=True)

    if status.online and (status.mission_name or status.map_name):
        if status.mission_name and status.map_name:
            mission_value = f"{status.mission_name} • {status.map_name}"
        else:
            mission_value = status.mission_name or status.map_name
        embed.add_field(name="🗺️ Mission / Karte", value=mission_value, inline=True)

    conn_line = f"IP: `{status.host}:{status.game_port}`"
    if cfg.arma_password:
        conn_line += f" | Passwort: `{cfg.arma_password}`"
    if cfg.ts3_address:
        conn_line += f"\n🎧 TS3: `{cfg.ts3_address}`"
    embed.add_field(name="🔌 Server-Verbindung", value=conn_line, inline=False)

    unix_ts = int(status.checked_at.timestamp())
    embed.add_field(
        name="🕒 Letzte Prüfung",
        value=f"<t:{unix_ts}:R> (<t:{unix_ts}:T>)",
        inline=False,
    )

    embed.set_footer(
        text=f"51st | Onyx Radar • Auto-Update alle {cfg.update_interval_seconds}s • {DEV_FOOTER}"
    )
    return embed


def build_github_embed(
    cfg: BotConfig, bot_avatar_url: Optional[str] = None
) -> discord.Embed:
    """Erstellt das Open-Source-/GitHub-Info-Embed analog zum ROA Community Bot."""
    repo_url = cfg.github_url or DEFAULT_GITHUB_URL
    clean_repo_name = repo_url.replace("https://github.com/", "")
    clean_web_name = DEV_WEBSITE.replace("https://", "")

    embed = discord.Embed(
        title="📦 Open-Source Quellcode & GitHub Repository",
        description=(
            "Der offizielle Arma-3-Status-Bot **51st | Onyx Radar** für die **51st Onyx Legion Est.2026** ist 100% transparent und quelloffen!\n"
            "Der vollständige Quellcode inkl. Valve-A2S-Abfrage und Discord-Integration steht für die Community auf GitHub bereit.\n\n"
            f"🛠️ **Entwicklung:** Programmiert von {DEV_MENTION}\n"
            f"📦 **Repository:** [{clean_repo_name}]({repo_url})\n"
            f"🌐 **Website:** [{clean_web_name}]({DEV_WEBSITE})\n\n"
            f"> *„{DEV_MOTTO}“*"
        ),
        color=COLOR_PRIMARY,
        timestamp=datetime.now(timezone.utc),
    )
    embed.add_field(
        name="⚙️ Tech-Stack",
        value="• Python 3.11\n• discord.py 2.x\n• Valve A2S_INFO (UDP)",
        inline=True,
    )
    embed.add_field(
        name="📜 Lizenz & Server",
        value="• Open-Source (MIT)\n• Proxmox VE (LXC 111)\n• PM2",
        inline=True,
    )
    embed.set_footer(text=f"51st | Onyx Radar Open Source • {DEV_FOOTER}")
    if bot_avatar_url:
        embed.set_thumbnail(url=bot_avatar_url)
    return embed


def build_github_view(cfg: BotConfig) -> discord.ui.View:
    """Erstellt die Link-Buttons für das /github- und /source-Embed."""
    repo_url = cfg.github_url or DEFAULT_GITHUB_URL
    view = discord.ui.View()
    view.add_item(
        discord.ui.Button(
            label="GitHub Repository",
            url=repo_url,
            style=discord.ButtonStyle.link,
            emoji="📦",
        )
    )
    view.add_item(
        discord.ui.Button(
            label="Entwickler-Website",
            url=DEV_WEBSITE,
            style=discord.ButtonStyle.link,
            emoji="🌐",
        )
    )
    return view


class StatusRefreshView(discord.ui.View):
    """Persistente Button-View zur sofortigen manuellen Status-Aktualisierung."""

    COOLDOWN_SECONDS = 15.0

    def __init__(self, bot: "OnyxRadarBot") -> None:
        super().__init__(timeout=None)
        self.bot = bot
        self._last_click_ts: float = 0.0

    @discord.ui.button(
        label="Jetzt aktualisieren",
        emoji="🔄",
        style=discord.ButtonStyle.secondary,
        custom_id="onyx_radar:refresh",
    )
    async def refresh_button(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        now = time.monotonic()
        remaining = self.COOLDOWN_SECONDS - (now - self._last_click_ts)
        if remaining > 0:
            await interaction.response.send_message(
                f"⏳ Bitte warte noch **{int(remaining) + 1}s** bis zur nächsten manuellen Abfrage.",
                ephemeral=True,
            )
            return

        self._last_click_ts = now
        await interaction.response.defer()

        status = await self.bot.query_status()
        await self.bot.apply_presence(status)
        embed = build_status_embed(status, self.bot.cfg)

        try:
            await interaction.edit_original_response(embed=embed, view=self)
        except discord.HTTPException:
            pass
