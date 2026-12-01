"""
=============================================================================
PROJEKT:        51st | Onyx Radar — Arma 3 Server Status Bot
DATEI:          main.py
BESCHREIBUNG:   Einstiegspunkt des Discord-Bots für die 51st Onyx Legion.
                - Überwacht den Arma 3 Server via A2S_INFO (Online/Offline & Spielerzahl)
                - Aktualisiert Bot-Presence, Live-Status-Nachricht & Top-Server-Stats-Kanäle
                - Bietet Slash-Commands: /status, /status-setup, /status-remove,
                  /stats-setup, /stats-remove, /github, /source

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
    STATS_CATEGORY_NAME,
    StatusRefreshView,
    build_github_embed,
    build_github_view,
    build_status_embed,
    format_stats_channel_names,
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

    CHANNEL_RENAME_COOLDOWN_SECONDS = 310.0
    GUILD_COUNTS_CACHE_SECONDS = 300.0

    def __init__(self, cfg: BotConfig) -> None:
        intents = discord.Intents.default()
        super().__init__(command_prefix="!", intents=intents, help_command=None)

        self.cfg = cfg
        self.panel_state: StatusPanelState = load_state(cfg.state_file)
        self.last_status: Optional[ArmaServerStatus] = None
        self.refresh_view: Optional[StatusRefreshView] = None
        self._channel_rename_ts: dict[int, float] = {}
        self._channel_last_name: dict[int, str] = {}
        self._guild_counts_cache: dict[int, tuple[float, int, int, int]] = {}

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
            self.panel_state.channel_id = target_channel_id
            self.panel_state.message_id = new_msg.id
            save_state(self.cfg.state_file, self.panel_state)
        except discord.Forbidden:
            logger.warning("Keine Schreibrechte im Status-Kanal %s.", target_channel_id)
        except discord.HTTPException as exc:
            logger.warning("Konnte Status-Nachricht nicht senden: %s", exc)

    async def _get_guild_counts(
        self, guild_id: int, force: bool = False
    ) -> tuple[int, int, int]:
        """Liefert (Mitglieder, Boosts, Boost-Stufe) via fetch_guild-Cache ohne Privileged Intents."""
        now = time.monotonic()
        cached = self._guild_counts_cache.get(guild_id)
        if not force and cached and (now - cached[0]) < self.GUILD_COUNTS_CACHE_SECONDS:
            return cached[1], cached[2], cached[3]

        guild: Optional[discord.Guild] = None
        try:
            guild = await self.fetch_guild(guild_id, with_counts=True)
        except discord.HTTPException as exc:
            logger.warning("Konnte Guild-Daten %s nicht abrufen: %s", guild_id, exc)
            guild = self.get_guild(guild_id)

        if guild is None:
            return (cached[1], cached[2], cached[3]) if cached else (0, 0, 0)

        members = guild.approximate_member_count or guild.member_count or 0
        boosts = guild.premium_subscription_count or 0
        tier = guild.premium_tier or 0
        self._guild_counts_cache[guild_id] = (now, members, boosts, tier)
        return members, boosts, tier

    async def _rename_channel_if_needed(
        self, channel_id: Optional[int], desired_name: str, force: bool = False
    ) -> None:
        """Benennt einen Kanal mit Discord-Rate-Limit-Schutz (max. alle 310s) um."""
        if not channel_id:
            return

        if self._channel_last_name.get(channel_id) == desired_name:
            return

        now = time.monotonic()
        last_ts = self._channel_rename_ts.get(channel_id, 0.0)
        if not force and (now - last_ts) < self.CHANNEL_RENAME_COOLDOWN_SECONDS:
            return

        channel = self.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.fetch_channel(channel_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException) as exc:
                logger.warning("Stats-Kanal %s nicht erreichbar: %s", channel_id, exc)
                return

        if not isinstance(channel, discord.abc.GuildChannel):
            return
        if channel.name == desired_name:
            self._channel_last_name[channel_id] = desired_name
            return

        try:
            await channel.edit(
                name=desired_name,
                reason="51st | Onyx Radar: Live Server-Stats",
            )
            self._channel_last_name[channel_id] = desired_name
            self._channel_rename_ts[channel_id] = now
        except discord.Forbidden:
            logger.warning("Keine Berechtigung zum Umbenennen von Kanal %s.", channel_id)
        except discord.HTTPException as exc:
            logger.warning("Kanal-Umbenennung (%s) fehlgeschlagen: %s", channel_id, exc)

    async def _update_voice_counter(self, status: ArmaServerStatus) -> None:
        """Aktualisiert optional einen einzelnen konfigurierten Voice-Kanal-Namen."""
        voice_id = self.cfg.status_voice_channel_id
        if not voice_id:
            return
        desired_name = (
            f"🟢 Arma: {status.players}/{status.max_players}"
            if status.online
            else "🔴 Arma: Offline"
        )
        await self._rename_channel_if_needed(voice_id, desired_name)

    async def _update_stats_channels(self, status: ArmaServerStatus) -> None:
        """Aktualisiert die 4 gesperrten Voice-Kanäle in der Kategorie 📊 SERVER · STATS."""
        guild_id = self.panel_state.stats_guild_id
        if not guild_id:
            return

        members, boosts, tier = await self._get_guild_counts(guild_id)
        names = format_stats_channel_names(status, members, boosts, tier)

        await self._rename_channel_if_needed(
            self.panel_state.stats_status_channel_id, names["status"]
        )
        await self._rename_channel_if_needed(
            self.panel_state.stats_players_channel_id, names["players"]
        )
        await self._rename_channel_if_needed(
            self.panel_state.stats_members_channel_id, names["members"]
        )
        await self._rename_channel_if_needed(
            self.panel_state.stats_boosts_channel_id, names["boosts"]
        )

    async def refresh_and_update(self) -> ArmaServerStatus:
        """Führt einen kompletten Prüf- und Update-Zyklus aus."""
        status = await self.query_status()
        await self.apply_presence(status)
        await self._update_status_panel(status)
        await self._update_voice_counter(status)
        await self._update_stats_channels(status)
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

            self.panel_state.channel_id = target.id
            self.panel_state.message_id = msg.id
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

            self.panel_state.channel_id = None
            self.panel_state.message_id = None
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

        @self.tree.command(
            name="stats-setup",
            description="Erstellt ganz oben die Kategorie 📊 SERVER · STATS mit gesperrten Zähler-Kanälen.",
        )
        @app_commands.default_permissions(manage_guild=True)
        async def stats_setup_command(interaction: discord.Interaction) -> None:
            guild = interaction.guild
            if guild is None:
                await interaction.response.send_message(
                    "❌ Dieser Befehl funktioniert nur auf einem Discord-Server.",
                    ephemeral=True,
                )
                return

            await interaction.response.defer(ephemeral=True)
            ok, message = await self.ensure_stats_channels(guild)
            await interaction.followup.send(message, ephemeral=True)

        @self.tree.command(
            name="stats-remove",
            description="Entfernt die Kategorie 📊 SERVER · STATS samt Zähler-Kanälen.",
        )
        @app_commands.default_permissions(manage_guild=True)
        async def stats_remove_command(interaction: discord.Interaction) -> None:
            await interaction.response.defer(ephemeral=True)
            channel_ids = [
                self.panel_state.stats_status_channel_id,
                self.panel_state.stats_players_channel_id,
                self.panel_state.stats_members_channel_id,
                self.panel_state.stats_boosts_channel_id,
                self.panel_state.stats_category_id,
            ]

            self.panel_state.stats_guild_id = None
            self.panel_state.stats_category_id = None
            self.panel_state.stats_status_channel_id = None
            self.panel_state.stats_players_channel_id = None
            self.panel_state.stats_members_channel_id = None
            self.panel_state.stats_boosts_channel_id = None
            self.panel_state.stats_disabled = True
            save_state(self.cfg.state_file, self.panel_state)

            guild = interaction.guild
            for cid in channel_ids:
                if not cid:
                    continue
                try:
                    ch = (
                        guild.get_channel(cid) if guild else None
                    ) or await self.fetch_channel(cid)
                    await ch.delete(reason="51st | Onyx Radar: /stats-remove")
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    pass

            await interaction.followup.send(
                "🗑️ Kategorie **📊 SERVER · STATS** und alle zugehörigen Zähler-Kanäle wurden entfernt.",
                ephemeral=True,
            )

    async def ensure_stats_channels(self, guild: discord.Guild) -> tuple[bool, str]:
        """Erstellt oder aktualisiert die Kategorie 📊 SERVER · STATS samt 4 gesperrten Voice-Kanälen."""
        if not guild.me.guild_permissions.manage_channels:
            return (
                False,
                "❌ Mir fehlt die Berechtigung **Kanäle verwalten** (`Manage Channels`), um die Stats-Kategorie ganz oben anzulegen.",
            )

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(
                view_channel=True, connect=False
            ),
            guild.me: discord.PermissionOverwrite(
                view_channel=True, connect=True, manage_channels=True
            ),
        }

        category: Optional[discord.CategoryChannel] = None
        if (
            self.panel_state.stats_guild_id == guild.id
            and self.panel_state.stats_category_id
        ):
            existing_cat = guild.get_channel(self.panel_state.stats_category_id)
            if isinstance(existing_cat, discord.CategoryChannel):
                category = existing_cat

        if category is None:
            named_cat = discord.utils.get(guild.categories, name=STATS_CATEGORY_NAME)
            if isinstance(named_cat, discord.CategoryChannel):
                category = named_cat

        if category is None:
            category = await guild.create_category(
                name=STATS_CATEGORY_NAME,
                overwrites=overwrites,
                position=0,
                reason="51st | Onyx Radar: SERVER · STATS eingerichtet",
            )
        if category.position != 0:
            try:
                await category.edit(
                    position=0,
                    overwrites=overwrites,
                    reason="51st | Onyx Radar: Kategorie nach ganz oben setzen",
                )
            except discord.HTTPException:
                pass

        status = await self.query_status()
        await self.apply_presence(status)
        members, boosts, tier = await self._get_guild_counts(guild.id, force=True)
        names = format_stats_channel_names(status, members, boosts, tier)

        async def ensure_voice(existing_id: Optional[int], desired_name: str) -> int:
            ch = guild.get_channel(existing_id) if existing_id else None
            if isinstance(ch, discord.VoiceChannel):
                if ch.category_id != category.id or ch.name != desired_name:
                    try:
                        await ch.edit(
                            name=desired_name,
                            category=category,
                            overwrites=overwrites,
                            reason="51st | Onyx Radar: SERVER · STATS aktualisieren",
                        )
                        self._channel_last_name[ch.id] = desired_name
                        self._channel_rename_ts[ch.id] = time.monotonic()
                    except discord.HTTPException:
                        pass
                return ch.id
            created = await guild.create_voice_channel(
                name=desired_name,
                category=category,
                overwrites=overwrites,
                reason="51st | Onyx Radar: SERVER · STATS Kanal",
            )
            self._channel_last_name[created.id] = desired_name
            self._channel_rename_ts[created.id] = time.monotonic()
            return created.id

        use_existing = self.panel_state.stats_guild_id == guild.id
        status_cid = await ensure_voice(
            self.panel_state.stats_status_channel_id if use_existing else None,
            names["status"],
        )
        players_cid = await ensure_voice(
            self.panel_state.stats_players_channel_id if use_existing else None,
            names["players"],
        )
        members_cid = await ensure_voice(
            self.panel_state.stats_members_channel_id if use_existing else None,
            names["members"],
        )
        boosts_cid = await ensure_voice(
            self.panel_state.stats_boosts_channel_id if use_existing else None,
            names["boosts"],
        )

        self.panel_state.stats_guild_id = guild.id
        self.panel_state.stats_category_id = category.id
        self.panel_state.stats_status_channel_id = status_cid
        self.panel_state.stats_players_channel_id = players_cid
        self.panel_state.stats_members_channel_id = members_cid
        self.panel_state.stats_boosts_channel_id = boosts_cid
        self.panel_state.stats_disabled = False
        save_state(self.cfg.state_file, self.panel_state)

        return (
            True,
            "✅ Kategorie **📊 SERVER · STATS** wurde ganz oben eingerichtet und aktualisiert sich automatisch:\n"
            f"• `{names['status']}`\n"
            f"• `{names['players']}`\n"
            f"• `{names['members']}`\n"
            f"• `{names['boosts']}`",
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
        if (
            self.panel_state.stats_guild_id is None
            and not self.panel_state.stats_disabled
            and self.guilds
        ):
            target_guild = (
                self.get_guild(self.cfg.guild_id)
                if self.cfg.guild_id
                else None
            ) or self.guilds[0]
            try:
                ok, detail = await self.ensure_stats_channels(target_guild)
                if ok:
                    logger.info(
                        "SERVER · STATS automatisch erstellt für %s (Kategorie: %s, Kanäle: %s/%s/%s/%s).",
                        target_guild.name,
                        self.panel_state.stats_category_id,
                        self.panel_state.stats_status_channel_id,
                        self.panel_state.stats_players_channel_id,
                        self.panel_state.stats_members_channel_id,
                        self.panel_state.stats_boosts_channel_id,
                    )
                else:
                    logger.warning(
                        "SERVER · STATS Auto-Setup für %s fehlgeschlagen: %s",
                        target_guild.name,
                        detail,
                    )
            except Exception as exc:
                logger.warning(
                    "SERVER · STATS Auto-Setup fehlgeschlagen: %s", exc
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
