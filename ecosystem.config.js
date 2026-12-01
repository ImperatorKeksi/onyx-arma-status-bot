/**
 * =============================================================================
 * PROJEKT:        51st | Onyx Radar — Arma 3 Server Status Bot
 * DATEI:          ecosystem.config.js
 * BESCHREIBUNG:   PM2 Process Manager Konfigurationsdatei für Proxmox VE (LXC 111).
 *                 - Autostart, Crash-Recovery und 5-Sekunden Neustartverzögerung
 *                 - Memory Watchdog (Automatischer Restart bei > 200MB RAM)
 *
 * SERVER:         51st Onyx Legion Est.2026
 * TEAM:           51st Onyx Tech-Corps
 * ENTWICKLER:     Imperator Keksi (Discord-ID: 660922908427812885)
 * =============================================================================
 */

module.exports = {
  apps: [
    {
      name: "onyx-arma-status-bot",
      script: "main.py",
      interpreter: "/opt/bots/python-env/bin/python",
      cwd: "/opt/bots/onyx-arma-status-bot",
      autorestart: true,
      restart_delay: 5000,
      max_memory_restart: "200M",
      watch: false,
      env: {
        PYTHONUNBUFFERED: "1"
      }
    }
  ]
};
