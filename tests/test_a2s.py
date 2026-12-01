"""
=============================================================================
PROJEKT:        51st | Onyx Radar — Arma 3 Server Status Bot
DATEI:          tests/test_a2s.py
BESCHREIBUNG:   Unit-Tests für A2S_INFO-Paketparsing, Challenge-Handshake,
                Timeout-Behandlung und Discord-Status-Embed-Erzeugung.
=============================================================================
"""

from __future__ import annotations

import asyncio
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from a2s_client import ArmaServerStatus, parse_a2s_info, query_arma_server
from config import COLOR_OFFLINE, COLOR_ONLINE, COLOR_PRIMARY, BotConfig
from embed_builder import (
    STATS_CATEGORY_NAME,
    build_github_embed,
    build_github_view,
    build_player_bar,
    build_status_embed,
    format_stats_channel_names,
)
from state import StatusPanelState, load_state, save_state


def _make_test_config() -> BotConfig:
    return BotConfig(
        discord_token="test-token",
        guild_id=None,
        arma_host="209.102.254.251",
        arma_game_port=2302,
        arma_query_port=2303,
        arma_password="51st",
        ts3_address="213.202.243.103:9992",
        status_channel_id=None,
        status_voice_channel_id=None,
        update_interval_seconds=60,
        query_timeout_seconds=1.5,
        embed_title="🛰️ 51st Onyx Legion • Arma 3 Server-Status",
        github_url="https://github.com/ImperatorKeksi/onyx-arma-status-bot",
        state_file=Path("data/test_state.json"),
    )


class TestA2SClient(unittest.IsolatedAsyncioTestCase):
    def test_parse_live_waiting_packet(self) -> None:
        # Echtes erfasstes Arma-3-Antwortpaket von 209.102.254.251:2303
        raw = (
            b"\xff\xff\xff\xffI\x11"
            b"51st Onyx Legion\x00"
            b"\x00"
            b"Arma3\x00"
            b"Waiting\x00"
            b"\x00\x00"
            b"\x00$\x00"
            b"dl\x01\x00"
            b"2.22.154089\x00"
        )
        status = parse_a2s_info(raw, "209.102.254.251", 2302, 2303, ping_ms=24)

        self.assertTrue(status.online)
        self.assertEqual(status.server_name, "51st Onyx Legion")
        self.assertEqual(status.map_name, "")
        self.assertEqual(status.game_folder, "Arma3")
        self.assertEqual(status.mission_name, "Waiting")
        self.assertEqual(status.players, 0)
        self.assertEqual(status.max_players, 36)
        self.assertEqual(status.bots, 0)
        self.assertTrue(status.password_protected)
        self.assertEqual(status.version, "2.22.154089")
        self.assertEqual(status.ping_ms, 24)

    def test_parse_populated_active_server(self) -> None:
        raw = (
            b"\xff\xff\xff\xffI\x11"
            b"51st Onyx Legion\x00"
            b"Altis\x00"
            b"Arma3\x00"
            b"Operation Onyx\x00"
            b"\x9a\xa3"
            b"\x0e$\x00"
            b"dl\x01\x00"
            b"2.22.154089\x00"
        )
        status = parse_a2s_info(raw, "209.102.254.251", 2302, 2303, ping_ms=31)

        self.assertTrue(status.online)
        self.assertEqual(status.map_name, "Altis")
        self.assertEqual(status.mission_name, "Operation Onyx")
        self.assertEqual(status.players, 14)
        self.assertEqual(status.max_players, 36)
        self.assertTrue(status.password_protected)

    async def test_challenge_handshake_flow(self) -> None:
        challenge_packet = b"\xff\xff\xff\xffA\x12\x34\x56\x78"
        info_packet = (
            b"\xff\xff\xff\xffI\x11"
            b"51st Onyx Legion\x00"
            b"Stratis\x00"
            b"Arma3\x00"
            b"Training\x00"
            b"\x00\x00"
            b"\x05$\x00"
            b"dl\x01\x00"
            b"2.22.154089\x00"
        )

        class FakeSocket:
            def __init__(self) -> None:
                self.sent: list[bytes] = []
                self.responses = [challenge_packet, info_packet]
                self.closed = False

            def settimeout(self, t: float) -> None:
                pass

            def sendto(self, payload: bytes, addr: tuple[str, int]) -> None:
                self.sent.append(payload)

            def recvfrom(self, bufsize: int) -> tuple[bytes, tuple[str, int]]:
                return self.responses.pop(0), ("209.102.254.251", 2303)

            def close(self) -> None:
                self.closed = True

        fake_sock = FakeSocket()
        fake_socket_mod = type(
            "FakeSocketModule",
            (),
            {"AF_INET": 2, "SOCK_DGRAM": 2, "socket": staticmethod(lambda *a, **kw: fake_sock)},
        )
        with patch("a2s_client.socket", fake_socket_mod):
            status = await query_arma_server("209.102.254.251", 2302, 2303, timeout=1.0, retries=1)

        self.assertTrue(fake_sock.closed)
        self.assertEqual(len(fake_sock.sent), 2)
        self.assertTrue(fake_sock.sent[1].endswith(b"\x12\x34\x56\x78"))
        self.assertTrue(status.online)
        self.assertEqual(status.players, 5)
        self.assertEqual(status.max_players, 36)
        self.assertEqual(status.map_name, "Stratis")

    async def test_timeout_returns_offline_after_retries(self) -> None:
        class TimeoutSocket:
            calls = 0

            def settimeout(self, t: float) -> None:
                pass

            def sendto(self, payload: bytes, addr: tuple[str, int]) -> None:
                TimeoutSocket.calls += 1

            def recvfrom(self, bufsize: int) -> tuple[bytes, tuple[str, int]]:
                raise TimeoutError("timed out")

            def close(self) -> None:
                pass

        fake_socket_mod = type(
            "FakeSocketModule",
            (),
            {"AF_INET": 2, "SOCK_DGRAM": 2, "socket": staticmethod(lambda *a, **kw: TimeoutSocket())},
        )
        with patch("a2s_client.socket", fake_socket_mod):
            with patch("a2s_client.asyncio.sleep", return_value=None):
                status = await query_arma_server(
                    "209.102.254.251", 2302, 2303, timeout=0.2, retries=2
                )

        self.assertEqual(TimeoutSocket.calls, 2)
        self.assertFalse(status.online)
        self.assertEqual(status.players, 0)
        self.assertIn("timed out", status.error or "")


class TestEmbedAndState(unittest.TestCase):
    def test_embed_online_and_offline(self) -> None:
        cfg = _make_test_config()
        now = datetime(2026, 12, 1, 17, 0, tzinfo=timezone.utc)

        online_status = ArmaServerStatus(
            online=True,
            host="209.102.254.251",
            game_port=2302,
            query_port=2303,
            server_name="51st Onyx Legion",
            map_name="Altis",
            mission_name="Operation Onyx",
            players=12,
            max_players=36,
            ping_ms=28,
            checked_at=now,
        )
        embed_on = build_status_embed(online_status, cfg)
        self.assertEqual(embed_on.color.value, COLOR_ONLINE)
        field_map_on = {f.name: f.value for f in embed_on.fields}
        self.assertIn("ONLINE", field_map_on["📡 Status"])
        self.assertIn("12 / 36", field_map_on["👥 Spieler"])
        self.assertIn("Operation Onyx • Altis", field_map_on["🗺️ Mission / Karte"])
        self.assertIn("209.102.254.251:2302", field_map_on["🔌 Server-Verbindung"])

        offline_status = ArmaServerStatus(
            online=False,
            host="209.102.254.251",
            game_port=2302,
            query_port=2303,
            checked_at=now,
        )
        embed_off = build_status_embed(offline_status, cfg)
        self.assertEqual(embed_off.color.value, COLOR_OFFLINE)
        field_map_off = {f.name: f.value for f in embed_off.fields}
        self.assertIn("OFFLINE", field_map_off["📡 Status"])
        self.assertEqual(field_map_off["👥 Spieler"], "**0 / 0**")
        self.assertNotIn("🗺️ Mission / Karte", field_map_off)

    def test_player_bar(self) -> None:
        self.assertEqual(build_player_bar(0, 36), "▱▱▱▱▱▱▱▱▱▱ (0%)")
        self.assertEqual(build_player_bar(18, 36), "▰▰▰▰▰▱▱▱▱▱ (50%)")
        self.assertEqual(build_player_bar(36, 36), "▰▰▰▰▰▰▰▰▰▰ (100%)")

    def test_state_roundtrip(self) -> None:
        tmp_dir = Path(__file__).resolve().parent / "_tmp_state"
        state_path = tmp_dir / "state.json"
        try:
            save_state(
                state_path,
                StatusPanelState(
                    channel_id=12345,
                    message_id=67890,
                    stats_guild_id=111,
                    stats_category_id=222,
                    stats_status_channel_id=333,
                    stats_players_channel_id=444,
                    stats_members_channel_id=555,
                    stats_boosts_channel_id=666,
                    stats_disabled=True,
                ),
            )
            loaded = load_state(state_path)
            self.assertEqual(loaded.channel_id, 12345)
            self.assertEqual(loaded.message_id, 67890)
            self.assertEqual(loaded.stats_guild_id, 111)
            self.assertEqual(loaded.stats_category_id, 222)
            self.assertEqual(loaded.stats_status_channel_id, 333)
            self.assertEqual(loaded.stats_players_channel_id, 444)
            self.assertEqual(loaded.stats_members_channel_id, 555)
            self.assertEqual(loaded.stats_boosts_channel_id, 666)
            self.assertTrue(loaded.stats_disabled)

            # Abwärtskompatibilität für alte 2-Feld state.json
            state_path.write_text('{"channel_id": 10, "message_id": 20}', encoding="utf-8")
            legacy = load_state(state_path)
            self.assertEqual(legacy.channel_id, 10)
            self.assertEqual(legacy.message_id, 20)
            self.assertIsNone(legacy.stats_guild_id)
            self.assertFalse(legacy.stats_disabled)
        finally:
            if state_path.exists():
                state_path.unlink()
            if tmp_dir.exists():
                tmp_dir.rmdir()

    def test_format_stats_channel_names(self) -> None:
        self.assertEqual(STATS_CATEGORY_NAME, "📊 SERVER · STATS")

        online_status = ArmaServerStatus(
            online=True,
            host="209.102.254.251",
            game_port=2302,
            query_port=2303,
            players=12,
            max_players=36,
        )
        names_on = format_stats_channel_names(online_status, member_count=42, boost_count=7, boost_tier=2)
        self.assertEqual(names_on["status"], "📡 | Status: 🟢 Online")
        self.assertEqual(names_on["players"], "🎮 | Spieler: 12 / 36")
        self.assertEqual(names_on["members"], "👥 | Mitglieder: 42")
        self.assertEqual(names_on["boosts"], "💎 | Boosts: 7 (Stufe 2)")

        offline_status = ArmaServerStatus(
            online=False,
            host="209.102.254.251",
            game_port=2302,
            query_port=2303,
        )
        names_off = format_stats_channel_names(offline_status, member_count=42, boost_count=0, boost_tier=0)
        self.assertEqual(names_off["status"], "📡 | Status: 🔴 Offline")
        self.assertEqual(names_off["players"], "🎮 | Spieler: 0 / 0")
        self.assertEqual(names_off["members"], "👥 | Mitglieder: 42")
        self.assertEqual(names_off["boosts"], "💎 | Boosts: 0 (Stufe 0)")

    def test_github_embed_and_view(self) -> None:
        cfg = _make_test_config()
        embed = build_github_embed(cfg, bot_avatar_url="https://example.com/avatar.png")
        self.assertEqual(embed.color.value, COLOR_PRIMARY)
        self.assertIn("GitHub Repository", embed.title or "")
        self.assertIn("660922908427812885", embed.description or "")
        self.assertIn("https://github.com/ImperatorKeksi/onyx-arma-status-bot", embed.description or "")
        self.assertEqual(embed.thumbnail.url, "https://example.com/avatar.png")

        async def _build_view():
            return build_github_view(cfg)

        view = asyncio.run(_build_view())
        buttons = view.children
        self.assertEqual(len(buttons), 2)
        self.assertEqual(buttons[0].url, "https://github.com/ImperatorKeksi/onyx-arma-status-bot")
        self.assertEqual(buttons[1].url, "https://guns.lol/imperatorkeksi")


if __name__ == "__main__":
    unittest.main()
