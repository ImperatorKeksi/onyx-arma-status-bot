"""
=============================================================================
PROJEKT:        51st | Onyx Radar — Arma 3 Server Status Bot
DATEI:          config.py
BESCHREIBUNG:   Lädt alle Umgebungsvariablen aus .env und stellt eine
                typsichere BotConfig bereit.

SERVER:         51st Onyx Legion Est.2026
TEAM:           51st Onyx Tech-Corps
ENTWICKLER:     Imperator Keksi (Discord-ID: 660922908427812885)
=============================================================================
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

COLOR_ONLINE = 0x2ECC71
COLOR_OFFLINE = 0xE74C3C
COLOR_PRIMARY = 0x5865F2

PLACEHOLDER_TOKEN = "DEIN_BOT_TOKEN_HIER"

# Entwickler & Branding (Imperator Keksi)
DEV_NAME = "Imperator Keksi"
DEV_REAL_NAME = "Nico"
DEV_ROLE = "IT-Systemelektroniker | Entwickler & Gamer"
DEV_MOTTO = "Wissen wächst, wenn man es teilt. 🍪"
DEV_WEBSITE = "https://guns.lol/imperatorkeksi"
DEV_DISCORD_ID = "660922908427812885"
DEV_MENTION = f"<@{DEV_DISCORD_ID}>"
DEV_GITHUB_USER = "ImperatorKeksi"
DEFAULT_GITHUB_URL = f"https://github.com/{DEV_GITHUB_USER}/onyx-arma-status-bot"
DEV_FOOTER = f"Programmiert von @{DEV_NAME}"


def _parse_optional_int(value: Optional[str]) -> Optional[int]:
    """Konvertiert einen optionalen String sicher in int, sonst None."""
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    try:
        return int(cleaned)
    except ValueError:
        return None


def _parse_int(value: Optional[str], default: int) -> int:
    """Konvertiert einen String mit Fallback sicher in int."""
    parsed = _parse_optional_int(value)
    return parsed if parsed is not None else default


def _parse_float(value: Optional[str], default: float) -> float:
    """Konvertiert einen String mit Fallback sicher in float."""
    if value is None:
        return default
    cleaned = value.strip()
    if not cleaned:
        return default
    try:
        return float(cleaned)
    except ValueError:
        return default


@dataclass(frozen=True)
class BotConfig:
    """Zentrale Konfiguration für 51st | Onyx Radar."""

    discord_token: str
    guild_id: Optional[int]
    arma_host: str
    arma_game_port: int
    arma_query_port: int
    arma_password: str
    ts3_address: str
    status_channel_id: Optional[int]
    status_voice_channel_id: Optional[int]
    update_interval_seconds: int
    query_timeout_seconds: float
    embed_title: str
    github_url: str
    state_file: Path


def load_config(env_path: Optional[Path] = None) -> BotConfig:
    """Lädt .env und gibt die konfigurierte BotConfig zurück."""
    base_dir = Path(__file__).resolve().parent
    load_dotenv(dotenv_path=env_path or (base_dir / ".env"), override=False)

    interval = _parse_int(os.getenv("UPDATE_INTERVAL_SECONDS"), 60)
    if interval < 15:
        interval = 15

    timeout = _parse_float(os.getenv("QUERY_TIMEOUT_SECONDS"), 3.0)
    if timeout < 1.0:
        timeout = 1.0

    return BotConfig(
        discord_token=os.getenv("DISCORD_TOKEN", "").strip(),
        guild_id=_parse_optional_int(os.getenv("GUILD_ID")),
        arma_host=os.getenv("ARMA_HOST", "209.102.254.251").strip() or "209.102.254.251",
        arma_game_port=_parse_int(os.getenv("ARMA_GAME_PORT"), 2302),
        arma_query_port=_parse_int(os.getenv("ARMA_QUERY_PORT"), 2303),
        arma_password=os.getenv("ARMA_PASSWORD", "51st").strip(),
        ts3_address=os.getenv("TS3_ADDRESS", "213.202.243.103:9992").strip(),
        status_channel_id=_parse_optional_int(os.getenv("STATUS_CHANNEL_ID")),
        status_voice_channel_id=_parse_optional_int(os.getenv("STATUS_VOICE_CHANNEL_ID")),
        update_interval_seconds=interval,
        query_timeout_seconds=timeout,
        embed_title=(
            os.getenv("EMBED_TITLE", "🛰️ 51st Onyx Legion • Arma 3 Server-Status").strip()
            or "🛰️ 51st Onyx Legion • Arma 3 Server-Status"
        ),
        github_url=(
            os.getenv("GITHUB_URL", DEFAULT_GITHUB_URL).strip() or DEFAULT_GITHUB_URL
        ),
        state_file=base_dir / "data" / "state.json",
    )
