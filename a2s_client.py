"""
=============================================================================
PROJEKT:        51st | Onyx Radar — Arma 3 Server Status Bot
DATEI:          a2s_client.py
BESCHREIBUNG:   Asynchroner Source-Engine (Valve A2S_INFO) UDP-Query-Client
                für den Arma 3 Server der 51st Onyx Legion.

SERVER:         51st Onyx Legion Est.2026
TEAM:           51st Onyx Tech-Corps
ENTWICKLER:     Imperator Keksi (Discord-ID: 660922908427812885)
=============================================================================
"""

from __future__ import annotations

import asyncio
import socket
import struct
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

A2S_INFO_REQUEST = b"\xff\xff\xff\xffTSource Engine Query\x00"
A2S_CHALLENGE_HEADER = b"\xff\xff\xff\xffA"
A2S_INFO_HEADER = b"\xff\xff\xff\xffI"


@dataclass
class ArmaServerStatus:
    """Strukturierter Zustand eines abgefragten Arma-3-Servers."""

    online: bool
    host: str
    game_port: int
    query_port: int
    server_name: str = ""
    map_name: str = ""
    game_folder: str = ""
    mission_name: str = ""
    players: int = 0
    max_players: int = 0
    bots: int = 0
    password_protected: bool = False
    version: str = ""
    ping_ms: Optional[int] = None
    error: Optional[str] = None
    checked_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


def _read_cstring(data: bytes, offset: int) -> tuple[str, int]:
    """Liest einen null-terminierten UTF-8-String sicher ab Offset."""
    if offset >= len(data):
        return "", offset
    end = data.find(b"\x00", offset)
    if end == -1:
        return data[offset:].decode("utf-8", errors="replace"), len(data)
    return data[offset:end].decode("utf-8", errors="replace"), end + 1


def parse_a2s_info(
    data: bytes,
    host: str,
    game_port: int,
    query_port: int,
    ping_ms: int,
) -> ArmaServerStatus:
    """Parst ein Valve A2S_INFO-Antwortpaket in ArmaServerStatus."""
    if len(data) < 6 or not data.startswith(A2S_INFO_HEADER):
        raise ValueError(f"Ungültiges A2S_INFO-Antwortpaket (Header: {data[:5]!r})")

    # 5 Bytes Header überspringen + 1 Byte Protocol-Version
    offset = 6
    server_name, offset = _read_cstring(data, offset)
    map_name, offset = _read_cstring(data, offset)
    game_folder, offset = _read_cstring(data, offset)
    mission_name, offset = _read_cstring(data, offset)

    # 2 Bytes Steam App ID überspringen
    if offset + 2 > len(data):
        raise ValueError("A2S_INFO-Paket unerwartet vor Steam-App-ID beendet")
    offset += 2

    players = 0
    max_players = 0
    bots = 0
    password_protected = False
    version = ""

    if offset + 3 <= len(data):
        players, max_players, bots = struct.unpack_from("<BBB", data, offset)
        offset += 3

    # server_type (1B), environment (1B), visibility (1B), vac (1B)
    if offset + 4 <= len(data):
        visibility = data[offset + 2]
        password_protected = visibility == 1
        offset += 4

    if offset < len(data):
        version, _ = _read_cstring(data, offset)

    return ArmaServerStatus(
        online=True,
        host=host,
        game_port=game_port,
        query_port=query_port,
        server_name=server_name.strip(),
        map_name=map_name.strip(),
        game_folder=game_folder.strip(),
        mission_name=mission_name.strip(),
        players=players,
        max_players=max_players,
        bots=bots,
        password_protected=password_protected,
        version=version.strip(),
        ping_ms=ping_ms,
    )


def _query_a2s_sync(
    host: str,
    game_port: int,
    query_port: int,
    timeout: float,
) -> ArmaServerStatus:
    """Führt eine einzelne blockierende A2S_INFO-UDP-Abfrage inklusive Challenge-Handshake aus."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        start = time.perf_counter()
        sock.sendto(A2S_INFO_REQUEST, (host, query_port))
        data, _ = sock.recvfrom(4096)

        if data.startswith(A2S_CHALLENGE_HEADER) and len(data) >= 9:
            challenge = data[5:9]
            start = time.perf_counter()
            sock.sendto(A2S_INFO_REQUEST + challenge, (host, query_port))
            data, _ = sock.recvfrom(4096)

        ping_ms = max(1, round((time.perf_counter() - start) * 1000))
        return parse_a2s_info(data, host, game_port, query_port, ping_ms)
    finally:
        sock.close()


async def query_arma_server(
    host: str,
    game_port: int = 2302,
    query_port: int = 2303,
    timeout: float = 3.0,
    retries: int = 2,
) -> ArmaServerStatus:
    """Fragt den Arma 3 Server asynchron per A2S_INFO ab (mit Retry-Schutz gegen UDP-Paketverlust)."""
    attempts = max(1, retries)
    last_exc: Optional[Exception] = None

    for attempt in range(attempts):
        try:
            return await asyncio.to_thread(
                _query_a2s_sync, host, game_port, query_port, timeout
            )
        except Exception as exc:
            last_exc = exc
            if attempt < attempts - 1:
                await asyncio.sleep(0.5)

    return ArmaServerStatus(
        online=False,
        host=host,
        game_port=game_port,
        query_port=query_port,
        error=str(last_exc) if last_exc else "Keine Antwort vom Server",
    )


if __name__ == "__main__":
    from config import load_config

    cfg = load_config()
    result = asyncio.run(
        query_arma_server(
            host=cfg.arma_host,
            game_port=cfg.arma_game_port,
            query_port=cfg.arma_query_port,
            timeout=cfg.query_timeout_seconds,
        )
    )
    if result.online:
        print(
            f"[ONLINE] {result.server_name or result.host} | "
            f"Spieler: {result.players}/{result.max_players} | "
            f"Mission/Status: {result.mission_name or '-'} | "
            f"Karte: {result.map_name or '-'} | "
            f"Ping: {result.ping_ms} ms | Version: {result.version or '-'}"
        )
    else:
        print(
            f"[OFFLINE] {result.host}:{result.query_port} nicht erreichbar "
            f"(Fehler: {result.error})"
        )
