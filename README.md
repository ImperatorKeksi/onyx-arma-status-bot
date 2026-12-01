# 🛰️ 51st | Onyx Radar — Arma 3 Server Status Bot

![51st | Onyx Radar Banner](assets/bot_banner.jpg)

[![Entwickler](https://img.shields.io/badge/Programmiert%20von-Imperator%20Keksi-blue?style=for-the-badge)](https://guns.lol/imperatorkeksi)
[![Website](https://img.shields.io/badge/Website-guns.lol%2Fimperatorkeksi-black?style=for-the-badge&logo=link)](https://guns.lol/imperatorkeksi)
[![Discord](https://img.shields.io/badge/Discord-@imperatorkeksi-5865F2?style=for-the-badge&logo=discord&logoColor=white)](https://discord.com/users/660922908427812885)
[![Server](https://img.shields.io/badge/Server-51st%20Onyx%20Legion%20Est.2026-orange?style=for-the-badge)](https://github.com/ImperatorKeksi/onyx-arma-status-bot)
[![Repository](https://img.shields.io/badge/Repository-ImperatorKeksi%2Fonyx--arma--status--bot-green?style=for-the-badge)](https://github.com/ImperatorKeksi/onyx-arma-status-bot)
[![Lizenz](https://img.shields.io/badge/Lizenz-MIT-yellow?style=for-the-badge)](LICENSE)

Der offizielle Single-Purpose Arma-3-Status-Monitor für die **51st Onyx Legion Est.2026**.  
Entwickelt von **Imperator Keksi (Nico)** in **Python (discord.py)** mit nativer **Valve Source `A2S_INFO`-UDP-Abfrage**, optimiert für den stabilen 24/7-Betrieb auf Proxmox VE (LXC-Container `111 - discord-bots`).

> 👋 **Nico | IT-Systemelektroniker**  
> 💻 **Entwickler & Gamer**  
> 🌍 **Open Source | Wissen wächst, wenn man es teilt. 🍪**  
> 🔗 **Portfolio:** [guns.lol/imperatorkeksi](https://guns.lol/imperatorkeksi)

---

## 🎯 Naming & Branding (Discord Developer Portal)

* **Team-Name (Developer Portal → Teams):** `51st Onyx Tech-Corps`
* **Bot- / App-Name:** `51st | Onyx Radar`
* **Bot-Bio:**  
  `🛰️ Taktischer Arma-3-Status-Monitor der 51st Onyx Legion • Zeigt live an, ob der Arma 3 Server online ist & wie viele Spieler aktuell drauf sind.`
* **Projekt- & PM2-Prozessname:** `onyx-arma-status-bot`
* **Bot-Assets:** [`assets/bot_avatar.jpg`](assets/bot_avatar.jpg) & [`assets/bot_banner.jpg`](assets/bot_banner.jpg)

---

## ⚙️ Features & Slash-Commands

| Befehl | Beschreibung | Berechtigung |
| :--- | :--- | :--- |
| `/status` | Fragt sofort ab, ob der Arma-3-Server online/offline ist & wie viele Spieler drauf sind | Alle |
| `/status-setup [kanal]` | Postet das automatisch aktualisierte Live-Status-Panel (mit `🔄 Jetzt aktualisieren`-Button) | Server verwalten |
| `/status-remove` | Stoppt und entfernt das automatische Live-Status-Panel | Server verwalten |
| `/stats-setup` | Erstellt ganz oben die Kategorie `📊 SERVER · STATS` (Status, Spieler, Mitglieder, Boosts) | Server verwalten |
| `/stats-remove` | Entfernt die Kategorie `📊 SERVER · STATS` samt Zähler-Kanälen | Server verwalten |
| `/github` | Zeigt das Open-Source-Repository, den Tech-Stack und Entwickler-Infos | Alle |
| `/source` | Alias für `/github` | Alle |

Weitere automatische Funktionen:
* **Top-of-Server Stats (`/stats-setup`):** Gesperrte Voice-Kanäle ganz oben im Server:
  * `📡 | Status: 🟢 Online` / `🔴 Offline`
  * `🎮 | Spieler: X / 36`
  * `👥 | Mitglieder: X`
  * `💎 | Boosts: X (Stufe X)`
* **Bot-Präsenz:** `🟢 Arma: X/36 Spieler` (Online) bzw. `🔴 Arma Server Offline` (DND).
* **Keine Privileged Intents nötig:** Läuft komplett mit `discord.Intents.default()`. *(Hinweis: Für `/stats-setup` braucht der Bot die Berechtigung **Kanäle verwalten** / `Manage Channels`.)*

---

## 🚀 Einrichtung im Discord Developer Portal

1. Öffne das [Discord Developer Portal](https://discord.com/developers/applications).
2. Gehe links auf **Teams** → **Ein Team erstellen** und nenne es **`51st Onyx Tech-Corps`**.
3. Gehe auf **Applications** → **New Application**:
   * **Name:** `51st | Onyx Radar`
   * **Team:** `51st Onyx Tech-Corps` auswählen.
4. Lade unter **General Information** als Icon `assets/bot_avatar.jpg` hoch und unter **Bot** als Profilbild & Banner `assets/bot_avatar.jpg` / `assets/bot_banner.jpg`.
5. Unter **Bot**:
   * **Username:** `51st | Onyx Radar`
   * Klicke auf **Reset Token**, kopiere den Token und trage ihn in `.env` bei `DISCORD_TOKEN=...` ein.
   * **Privileged Gateway Intents** können komplett **AUS** bleiben.
6. Unter **OAuth2 → URL Generator**:
   * **Scopes:** `bot`, `applications.commands`
   * **Bot Permissions:** `View Channels`, `Send Messages`, `Embed Links`, `Manage Channels` *(nur falls du den optionalen Voice-Zähler nutzt)*
7. Öffne den Invite-Link und lade den Bot auf den Server **`51st Onyx Legion Est.2026`** ein.

---

## 💻 Lokal starten & testen

```powershell
# Abhängigkeiten prüfen / installieren
pip install -r requirements.txt

# A2S-Verbindungstest ohne Discord-Token
python a2s_client.py

# Unit-Tests ausführen
python -m unittest discover -s tests -v

# Bot starten (nachdem DISCORD_TOKEN in .env eingetragen wurde)
python main.py
```

Im Discord anschließend im gewünschten Kanal (z. B. `#serverinfo`) ausführen:

```text
/status-setup
```

---

## 🖥️ Deployment auf Proxmox VE (LXC 111 mit PM2)

```bash
# Repository klonen oder nach /opt/bots/onyx-arma-status-bot kopieren
cd /opt/bots/onyx-arma-status-bot
/opt/bots/python-env/bin/pip install -r requirements.txt
cp .env.example .env  # und DISCORD_TOKEN eintragen
pm2 start ecosystem.config.js
pm2 save
```

---

## 🛡️ Open-Source & Credits

Dieses Projekt steht unter der **MIT-Lizenz** ([LICENSE](LICENSE)).  
Programmiert von **Imperator Keksi (Nico)** — bei Weiterverwendung des Codes bitte entsprechende Credits angeben.
