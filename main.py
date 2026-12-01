"""
=============================================================================
PROJEKT:        51st | Onyx Radar — Arma 3 Server Status Bot
DATEI:          main.py
BESCHREIBUNG:   Einstiegspunkt des Discord-Bots für die 51st Onyx Legion.
                - Überwacht den Arma 3 Server via A2S_INFO (Online/Offline & Spielerzahl)
                - Aktualisiert Bot-Presence, Live-Status-Nachricht & optionalen Voice-Zähler
                - Bietet Slash-Commands: /status, /status-setup, /status-remove

SERVER:         51st Onyx Legion Est.2026
TEAM:           51st Onyx Tech-Corps
ENTWICKLER:     Imperator Keksi (Discord-ID: 660922908427812885)
=============================================================================
"""

from __future__ import annotations

import logging
import sys
import time
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands, tasks

from a2s_client import ArmaServerStatus, query_arma_server
from config import PLACEHOLDER_TOKEN, BotConfig, load_config
from embed_builder import (
    StatusRefreshView,
    build_github_embed,
    build_github_view,
    build_status_embed,
)
from state import StatusPanelState, load_state, save_state

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("onyx_radar")


class OnyxRadarBot(commands.Bot):
    """Schlanker Single-Purpose-Bot für den Arma 3 Server-Status der 51st Onyx Legion."""

    VOICE_RENAME_COOLDOWN_SECONDS = 360.0

    def __init__(self, cfg: BotConfig) -> None:
        intents = discord.Intents.default()
        super().__init__(command_prefix="!", intents=intents, help_command=None)

        self.cfg = cfg
        self.panel_state: StatusPanelState = load_state(cfg.state_file)
        self.last_status: Optional[ArmaServerStatus] = None
        self.refresh_view: Optional[StatusRefreshView] = None
        self._last_voice_rename_ts: float = 0.0
        self._last_voice_name: str = ""

        self.status_loop.change_interval(seconds=self.cfg.update_interval_seconds)

    async def query_status(self) -> ArmaServerStatus:
        """Fragt den konfigurierten Arma 3 Server ab und merkt sich das Ergebnis."""
        status = await query_arma_server(
            host=self.cfg.arma_host,
            game_port=self.cfg.arma_game_port,
            query_port=self.cfg.arma_query_port,
            timeout=self.cfg.query_timeout_seconds,
        )
        self.last_status = status
        return status

    async def apply_presence(self, status: ArmaServerStatus) -> None:
        """Setzt die Discord-Präsenz des Bots anhand des Arma 3 Status."""
        if status.online:
            discord_status = discord.Status.online
            activity_text = f"🟢 Arma: {status.players}/{status.max_players} Spieler"
        else:
            discord_status = discord.Status.dnd
            activity_text = "🔴 Arma Server Offline"

        try:
            await self.change_presence(
                status=discord_status,
                activity=discord.Activity(
                    type=discord.ActivityType.watching,
                    name=activity_text,
                ),
            )
        except discord.HTTPException as exc:
            logger.warning("Konnte Bot-Präsenz nicht aktualisieren: %s", exc)

    async def _update_status_panel(self, status: ArmaServerStatus) -> None:
        """Aktualisiert die gespeicherte Live-Status-Nachricht (oder erstellt sie im Zielkanal)."""
        target_channel_id = self.panel_state.channel_id or self.cfg.status_channel_id
        if not target_channel_id:
            return

        channel = self.get_channel(target_channel_id)
        if channel is None:
            try:
                channel = await self.fetch_channel(target_channel_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
                logger.warning("Status-Kanal %s nicht erreichbar: %s", target_channel_id, exc)
                return

        if not isinstance(channel, discord.abc.Messageable):
            return

        embed = build_status_embed(status, self.cfg)
        view = self.refresh_view

        if self.panel_state.message_id and self.panel_state.channel_id == target_channel_id:
            try:
                msg = await channel.fetch_message(self.panel_state.message_id)
                await msg.edit(embed=embed, view=view)
                return
            except discord.NotFound:
                logger.info("Gespeicherte Status-Nachricht nicht mehr vorhanden, erstelle neue.")
            except discord.Forbidden:
                logger.warning("Keine Berechtigung zum Bearbeiten in Kanal %s.", target_channel_id)
                return
            except discord.HTTPException as exc:
                logger.warning("Fehler beim Aktualisieren der Status-Nachricht: %s", exc)
                return

        try:
            new_msg = await channel.send(embed=embed, view=view)
            self.panel_state = StatusPanelState(
                channel_id=target_channel_id,
                message_id=new_msg.id,
            )
            save_state(self.cfg.state_file, self.panel_state)
        except discord.Forbidden:
            logger.warning("Keine Schreibrechte im Status-Kanal %s.", target_channel_id)
        except discord.HTTPException as exc:
            logger.warning("Konnte Status-Nachricht nicht senden: %s", exc)

    async def _update_voice_counter(self, status: ArmaServerStatus) -> None:
        """Aktualisiert optional einen Voice-Kanal-Namen mit Rate-Limit-Schutz."""
        voice_id = self.cfg.status_voice_channel_id
        if not voice_id:
            return

        desired_name = (
            f"🟢 Arma: {status.players}/{status.max_players}"
            if status.online
            else "🔴 Arma: Offline"
        )
        if desired_name == self._last_voice_name:
            return

        now = time.monotonic()
        if (now - self._last_voice_rename_ts) < self.VOICE_RENAME_COOLDOWN_SECONDS:
            return

        channel = self.get_channel(voice_id)
        if channel is None:
            try:
                channel = await self.fetch_channel(voice_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
                logger.warning("Voice-Zählerkanal %s nicht gefunden: %s", voice_id, exc)
                return

        if not isinstance(channel, discord.abc.GuildChannel):
            return
        if channel.name == desired_name:
            self._last_voice_name = desired_name
            return

        try:
            await channel.edit(
                name=desired_name,
                reason="51st | Onyx Radar: Arma 3 Server-Status",
            )
            self._last_voice_name = desired_name
            self._last_voice_rename_ts = now
        except discord.Forbidden:
            logger.warning("Keine Berechtigung zum Umbenennen von Kanal %s.", voice_id)
        except discord.HTTPException as exc:
            logger.warning("Voice-Kanal-Umbenennung fehlgeschlagen: %s", exc)

    async def refresh_and_update(self) -> ArmaServerStatus:
        """Führt einen kompletten Prüf- und Update-Zyklus aus."""
        status = await self.query_status()
        await self.apply_presence(status)
        await self._update_status_panel(status)
        await self._update_voice_counter(status)
        return status

    async def setup_hook(self) -> None:
        self.refresh_view = StatusRefreshView(self)
        self.add_view(self.refresh_view)
        self._register_commands()

        if self.cfg.guild_id:
            guild_obj = discord.Object(id=self.cfg.guild_id)
            self.tree.copy_global_to(guild=guild_obj)
            await self.tree.sync(guild=guild_obj)
            logger.info("Slash-Commands für Guild %s synchronisiert.", self.cfg.guild_id)
        else:
            await self.tree.sync()
            logger.info("Globale Slash-Commands synchronisiert.")

    async def _send_github_info(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        avatar_url = (
            self.user.display_avatar.url
            if self.user and self.user.display_avatar
            else None
        )
        embed = build_github_embed(self.cfg, bot_avatar_url=avatar_url)
        view = build_github_view(self.cfg)
        await interaction.followup.send(embed=embed, view=view)

    def _register_commands(self) -> None:
        @self.tree.command(
            name="github",
            description="Zeigt den Open-Source Quellcode und das GitHub-Repository des Bots",
        )
        async def github_command(interaction: discord.Interaction) -> None:
            await self._send_github_info(interaction)

        @self.tree.command(
            name="source",
            description="Alias für /github – Quellcode-Link",
        )
        async def source_command(interaction: discord.Interaction) -> None:
            await self._send_github_info(interaction)

        @self.tree.command(
            name="status",
            description="Zeigt sofort an, ob der Arma 3 Server online ist & wie viele Spieler drauf sind.",
        )
        async def status_command(interaction: discord.Interaction) -> None:
            await interaction.response.defer()
            status = await self.query_status()
            await self.apply_presence(status)
            embed = build_status_embed(status, self.cfg)
            await interaction.followup.send(embed=embed)

        @self.tree.command(
            name="status-setup",
            description="Richtet das automatisch aktualisierte Live-Status-Panel in einem Kanal ein.",
        )
        @app_commands.describe(
            kanal="Zielkanal für das Live-Status-Panel (Standard: aktueller Kanal)"
        )
        @app_commands.default_permissions(manage_guild=True)
        async def status_setup_command(
            interaction: discord.Interaction,
            kanal: Optional[discord.TextChannel] = None,
        ) -> None:
            target = kanal or interaction.channel
            if target is None or not isinstance(target, discord.abc.Messageable):
                await interaction.response.send_message(
                    "❌ Dieser Kanal unterstützt keine Status-Nachrichten.",
                    ephemeral=True,
                )
                return

            await interaction.response.defer(ephemeral=True)
            status = await self.query_status()
            await self.apply_presence(status)
            embed = build_status_embed(status, self.cfg)

            try:
                msg = await target.send(embed=embed, view=self.refresh_view)
            except discord.Forbidden:
                await interaction.followup.send(
                    f"❌ Ich habe keine Schreibrechte in <#{target.id}>.",
                    ephemeral=True,
                )
                return
            except discord.HTTPException as exc:
                await interaction.followup.send(
                    f"❌ Fehler beim Senden der Status-Nachricht: `{exc}`",
                    ephemeral=True,
                )
                return

            self.panel_state = StatusPanelState(channel_id=target.id, message_id=msg.id)
            save_state(self.cfg.state_file, self.panel_state)

            await interaction.followup.send(
                f"✅ Live-Status-Panel wurde in <#{target.id}> eingerichtet und aktualisiert sich alle **{self.cfg.update_interval_seconds}s**.",
                ephemeral=True,
            )

        @self.tree.command(
            name="status-remove",
            description="Entfernt das automatische Live-Status-Panel.",
        )
        @app_commands.default_permissions(manage_guild=True)
        async def status_remove_command(interaction: discord.Interaction) -> None:
            await interaction.response.defer(ephemeral=True)
            old_channel_id = self.panel_state.channel_id
            old_message_id = self.panel_state.message_id

            self.panel_state = StatusPanelState()
            save_state(self.cfg.state_file, self.panel_state)

            deleted = False
            if old_channel_id and old_message_id:
                try:
                    channel = self.get_channel(old_channel_id) or await self.fetch_channel(
                        old_channel_id
                    )
                    if isinstance(channel, discord.abc.Messageable):
                        msg = await channel.fetch_message(old_message_id)
                        await msg.delete()
                        deleted = True
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    pass

            if deleted:
                await interaction.followup.send(
                    "🗑️ Das Live-Status-Panel wurde gestoppt und die Nachricht gelöscht.",
                    ephemeral=True,
                )
            else:
                await interaction.followup.send(
                    "🗑️ Das automatische Live-Status-Panel wurde deaktiviert.",
                    ephemeral=True,
                )

    @tasks.loop(seconds=60)
    async def status_loop(self) -> None:
        try:
            status = await self.refresh_and_update()
            logger.info(
                "Arma-Check: %s | Spieler: %d/%d | Ping: %s ms",
                "ONLINE" if status.online else "OFFLINE",
                status.players,
                status.max_players,
                status.ping_ms if status.ping_ms is not None else "-",
            )
        except Exception:
            logger.exception("Unerwarteter Fehler in status_loop")

    @status_loop.before_loop
    async def before_status_loop(self) -> None:
        await self.wait_until_ready()

    async def on_ready(self) -> None:
        logger.info(
            "Bot eingeloggt als %s (ID: %s) auf %d Server(n).",
            self.user,
            self.user.id if self.user else "?",
            len(self.guilds),
        )
        if not self.status_loop.is_running():
            self.status_loop.start()


def main() -> None:
    cfg = load_config()
    if not cfg.discord_token or cfg.discord_token == PLACEHOLDER_TOKEN:
        print("=" * 68)
        print("  51st | Onyx Radar — Einrichtung erforderlich")
        print("=" * 68)
        print("Es wurde noch kein gültiger DISCORD_TOKEN in .env eingetragen.")
        print("So richtest du den Bot ein:")
        print("  1. Im Discord Developer Portal Team '51st Onyx Tech-Corps' erstellen")
        print("  2. Neue Application '51st | Onyx Radar' anlegen & Bot-Token kopieren")
        print("  3. Token in .env bei DISCORD_TOKEN=... eintragen")
        print("  4. Bot mit 'python main.py' starten (siehe README.md)")
        print("=" * 68)
        return

    bot = OnyxRadarBot(cfg)
    bot.run(cfg.discord_token, log_handler=None)


if __name__ == "__main__":
    main()
