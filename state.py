"""
=============================================================================
PROJEKT:        51st | Onyx Radar — Arma 3 Server Status Bot
DATEI:          state.py
BESCHREIBUNG:   Persistente JSON-Speicherung für Kanal- & Nachrichten-ID des
                automatisch aktualisierten Live-Status-Panels sowie der
                Top-of-Server Stats-Kanäle.

SERVER:         51st Onyx Legion Est.2026
TEAM:           51st Onyx Tech-Corps
ENTWICKLER:     Imperator Keksi (Discord-ID: 660922908427812885)
=============================================================================
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional


def _opt_int(val: Any) -> Optional[int]:
    if val is None:
        return None
    try:
        return int(val)
    except (ValueError, TypeError):
        return None


@dataclass
class StatusPanelState:
    """Speichert, welche Discord-Nachricht und Stats-Kanäle automatisch aktualisiert werden."""

    channel_id: Optional[int] = None
    message_id: Optional[int] = None
    stats_guild_id: Optional[int] = None
    stats_category_id: Optional[int] = None
    stats_status_channel_id: Optional[int] = None
    stats_players_channel_id: Optional[int] = None
    stats_members_channel_id: Optional[int] = None
    stats_boosts_channel_id: Optional[int] = None
    stats_disabled: bool = False


def load_state(path: Path) -> StatusPanelState:
    """Lädt den Panel- & Stats-Zustand aus JSON; gibt leeren Zustand bei Fehler/Fehlen zurück."""
    if not path.exists():
        return StatusPanelState()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return StatusPanelState(
            channel_id=_opt_int(raw.get("channel_id")),
            message_id=_opt_int(raw.get("message_id")),
            stats_guild_id=_opt_int(raw.get("stats_guild_id")),
            stats_category_id=_opt_int(raw.get("stats_category_id")),
            stats_status_channel_id=_opt_int(raw.get("stats_status_channel_id")),
            stats_players_channel_id=_opt_int(raw.get("stats_players_channel_id")),
            stats_members_channel_id=_opt_int(raw.get("stats_members_channel_id")),
            stats_boosts_channel_id=_opt_int(raw.get("stats_boosts_channel_id")),
            stats_disabled=bool(raw.get("stats_disabled", False)),
        )
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return StatusPanelState()


def save_state(path: Path, state: StatusPanelState) -> None:
    """Speichert den Panel- & Stats-Zustand atomar via Temporärdatei."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    payload = {
        "channel_id": state.channel_id,
        "message_id": state.message_id,
        "stats_guild_id": state.stats_guild_id,
        "stats_category_id": state.stats_category_id,
        "stats_status_channel_id": state.stats_status_channel_id,
        "stats_players_channel_id": state.stats_players_channel_id,
        "stats_members_channel_id": state.stats_members_channel_id,
        "stats_boosts_channel_id": state.stats_boosts_channel_id,
        "stats_disabled": state.stats_disabled,
    }
    tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(tmp_path, path)
