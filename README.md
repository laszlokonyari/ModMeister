# ModMeister Discord Bot

<div align="center">

![Python](https://img.shields.io/badge/python-3.10+-3670A0?style=for-the-badge&logo=python&logoColor=ffdd54)
![Discord.py](https://img.shields.io/badge/discord.py-5865F2?style=for-the-badge&logo=discord&logoColor=white)
![Docker](https://img.shields.io/badge/docker-%230db7ed.svg?style=for-the-badge&logo=docker&logoColor=white)
![SQLite](https://img.shields.io/badge/sqlite-%2307405e.svg?style=for-the-badge&logo=sqlite&logoColor=white)
![OpenAI](https://img.shields.io/badge/ChatGPT-74aa9c?style=for-the-badge&logo=openai&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini-8E75B2?style=for-the-badge&logo=googlegemini&logoColor=white)
![Spotify](https://img.shields.io/badge/Spotify-1ED760?style=for-the-badge&logo=spotify&logoColor=white)
![SoundCloud](https://img.shields.io/badge/SoundCloud-FF3300?style=for-the-badge&logo=soundcloud&logoColor=white)

</div>

A comprehensive Discord bot for server moderation, management, music playback, and utility features with AI integration.

## Overview

ModMeister is a modular Discord bot that provides moderation and server management tools, member lifecycle events, SoundCloud and Spotify music playback, utility commands, and direct ChatGPT and Google Gemini integration.

**Website**: https://modmeister.app [OFFLINE]

## Features

- **Moderation Tools**: Kick, ban, unban, timeout, unmute, and warn members with full warning history and configurable auto-punishment escalation
- **Server Management**: Create, delete, and organize channels, categories, roles, welcome messages, and slash command syncing via structured `/admin` subgroups
- **Music Playback**: Play SoundCloud URLs, search queries, and Spotify tracks/playlists in voice channels with bundled cross-platform FFmpeg support and automatic temp file cleanup
- **Utility Commands**: Random number generators, user avatar/role lookup, detailed server info, message echoing, and invite link creation
- **AI Integration**: Query ChatGPT and Google Gemini directly from Discord without blocking the bot event loop
- **Centralized Persistence**: Single SQLite3 database layer (`database.py`) for admins, members, warnings, punishment tiers, and server settings
- **Process Management**: Fully Dockerized with automatic updates via Watchtower
- **Environment Configuration**: Secure configuration via `.env` and `.env.example`

## Tech Stack

- **Discord Integration**: `discord.py[voice]` (≥ 2.7.1) — Python Discord API wrapper with voice support
- **Voice Encryption**: `davey` (≥ 0.1.0, < 0.2.0) and `PyNaCl` — DAVE E2EE and Discord voice transport encryption
- **Audio Engine**: `imageio-ffmpeg` — Bundled FFmpeg binary for Windows and Linux without manual installation
- **Music Extraction**: `yt-dlp` — Audio metadata and temporary local downloads from SoundCloud
- **Spotify**: `spotipy` — Spotify API client for track and playlist resolution
- **AI Model Access**:
  - `openai` — OpenAI API client for ChatGPT prompting
  - `google-genai` — Google Gemini API client for prompting
- **Database**: SQLite3 — Lightweight relational database
- **Containerization**: Docker & Docker Compose
- **Environment**: `python-dotenv` — Environment variable management
- **Runtime**: Python 3.10+

## Requirements

### Docker Deployment
- Docker and Docker Compose

### Manual / Local Deployment
- Python 3.10+
- On Ubuntu/Debian servers, install the Opus shared library for voice support:

```bash
sudo apt update && sudo apt install -y libopus0
```

## Installation

### Quick Setup with Docker (Plug & Play)

ModMeister uses Watchtower for automatic updates. Run these commands on your VPS, configure `.env`, then start the container:

```bash
mkdir ModMeister && cd ModMeister
wget [https://raw.githubusercontent.com/laszlokonyari/ModMeister/master/docker-compose.yml](https://raw.githubusercontent.com/laszlokonyari/ModMeister/master/docker-compose.yml)
touch .env botdatabase.db
nano .env
docker compose up -d
```

### Local Development Setup

```bash
git clone [https://github.com/laszlokonyari/ModMeister.git](https://github.com/laszlokonyari/ModMeister.git)
cd ModMeister
python -m venv .venv
pip install -r requirements.txt
cp .env.example .env
python src/main.py
```

## Configuration

Copy `.env.example` to `.env` in the project root and fill in your values:

```env
TOKEN=your_discord_bot_token_here
GUILD=
GPT_KEY=your_openai_api_key_here
GEMINI_API_KEY=your_google_gemini_api_key_here
SPOTIFY_CLIENT_ID=your_spotify_client_id_here
SPOTIFY_CLIENT_SECRET=your_spotify_client_secret_here
```

- `TOKEN` is required.
- `GUILD` is optional. Leave it blank to sync commands globally (stale guild-specific commands are cleaned up automatically on startup).
- `SPOTIFY_CLIENT_ID` and `SPOTIFY_CLIENT_SECRET` are optional and only needed for Spotify track/playlist links.

### Getting Tokens & API Keys

- **Discord Token**: Create an app at [Discord Developer Portal](https://discord.com/developers/applications)
- **OpenAI API Key**: Get it from [OpenAI API Keys](https://platform.openai.com/api-keys)
- **Google Gemini API Key**: Get it from [Google AI Studio](https://aistudio.google.com/)
- **Spotify Credentials**: Create an app at [Spotify for Developers](https://developer.spotify.com/dashboard) — select **Web API** only, set redirect URI to `http://localhost:8888/callback`

## Project Structure

```text
ModMeister/
├── src/
│   ├── main.py
│   ├── database.py
│   ├── embeds.py
│   └── cogs/
│       ├── core.py
│       ├── user.py
│       ├── admin.py
│       └── music.py
├── requirements.txt
├── .env.example
├── .env
├── docker-compose.yml
├── .gitignore
└── README.md
```

- `src/main.py` — Bot entry point, extension loader, command sync, and global slash command error handler
- `src/database.py` — Centralized SQLite3 connection, schema initialization, and typed data access helpers
- `src/embeds.py` — Shared color palette and reusable embed builders
- `src/cogs/core.py` — Core commands (`/ping`, `/echo`, `/help`) and member join/leave event listeners
- `src/cogs/user.py` — User utilities, server info, invite creation, and AI prompt commands
- `src/cogs/admin.py` — Moderation, warnings, punishments, role/channel/server administration
- `src/cogs/music.py` — Voice connection management, queue handling, and SoundCloud/Spotify playback

## Commands

### Core Commands

| Command | Description | Permission |
|---|---|---|
| `/ping` | Check if the bot is alive and show latency | Everyone |
| `/echo <text>` | Echo back a message | Everyone |
| `/help` | Display all bot commands | Everyone |

---

### User Commands

| Command | Description | Permission |
|---|---|---|
| `/roll <x> <y>` | Random integer between a range | Everyone |
| `/roll_f` | Random float between 0 and 1 | Everyone |
| `/avatar [user]` | Display a user's avatar | Everyone |
| `/roles [user]` | Display a user's roles | Everyone (Server only) |
| `/serverinfo` | Display detailed server information | Everyone (Server only) |
| `/gpt <prompt>` | Ask ChatGPT | Everyone |
| `/gemini <prompt>` | Ask Gemini | Everyone |
| `/invite [duration]` | Create a server invite link | Everyone (Server only) |

---

### Music Commands

> All playback control commands require the user to be in the same voice channel as the bot.

| Command | Description | Permission |
|---|---|---|
| `/play <link>` | Play a SoundCloud URL, search query, or Spotify track/playlist | Voice channel |
| `/pause` | Pause the current track | Same voice channel |
| `/resume` | Resume the paused track | Same voice channel |
| `/skip` | Skip the current track | Same voice channel |
| `/stop` | Stop playback, clear the queue, and disconnect | Same voice channel |
| `/queue` | Show the current queue | Everyone |
| `/nowplaying` | Show what is currently playing | Everyone |
| `/loop` | Toggle looping the current track | Same voice channel |
| `/volume <0-100>` | Set playback volume | Same voice channel |

**Supported sources:**
- SoundCloud direct URLs and search queries
- Spotify track links (`open.spotify.com/track/...`)
- Spotify playlist links (`open.spotify.com/playlist/...`) — up to 25 tracks

> **Note**: Spotify tracks are resolved to artist and title, then downloaded temporarily from SoundCloud for reliable local FFmpeg playback and deleted automatically once finished.

---

### Admin Commands

> All `/admin` commands are server-only and require Bot Admin status or Server Owner unless noted otherwise.

#### Moderation & Warnings

| Command | Description |
|---|---|
| `/admin kick <user> <reason>` | Kick a member |
| `/admin ban <user> <reason>` | Ban a user |
| `/admin unban <user>` | Unban a user |
| `/admin mute <user> <minutes> <reason>` | Timeout a member (1–40320 minutes) |
| `/admin unmute <user>` | Remove a timeout |
| `/admin warn <user> <reason>` | Issue a warning to a member |
| `/admin warnings <user>` | View warnings for a member (up to 25 most recent) |
| `/admin clear_warnings <user> [warning_id]` | Clear all warnings or a specific warning by ID |

#### Punishment System

| Command | Description | Permission |
|---|---|---|
| `/admin punishment view` | View current punishment thresholds for the server | Admin |
| `/admin punishment set <mute_warnings> <mute_minutes> <kick_warnings> <ban_warnings>` | Configure ascending warning thresholds and mute duration | Server Owner only |

**Punishment Escalation System:**
- Default thresholds: 3 warnings → 30 min mute, 6 warnings → kick, 8 warnings → ban
- Thresholds must be positive and strictly ascending (`mute < kick < ban`), with mute duration between 1 and 40320 minutes
- Users receive a DM notification before auto-punishments are executed

**Example Configuration:**

```text
/admin punishment set 3 30 6 8
```

#### Admin Management

| Command | Description | Permission |
|---|---|---|
| `/admin add <user>` | Grant admin to a user and assign the Admin role | Server Owner only |
| `/admin remove <user>` | Revoke admin from a user and remove the Admin role | Server Owner only |
| `/admin userinfo <user>` | Full profile, permissions, roles, and warning history of a user | Admin |

#### Roles

| Command | Description |
|---|---|
| `/admin role give <role> [user]` | Give a role to a user or everyone |
| `/admin role take <role> [user]` | Remove a role from a user or everyone |
| `/admin role clear` | Delete all deletable, non-managed roles below the bot's top role |

#### Channels & Categories

| Command | Description |
|---|---|
| `/admin channel new_text <ch_name> <ch_cat>` | Create a text channel |
| `/admin channel del_text <channel>` | Delete a text channel |
| `/admin channel new_voice <ch_name> <ch_cat>` | Create a voice channel |
| `/admin channel del_voice <channel>` | Delete a voice channel |
| `/admin channel new_category <name>` | Create a category |
| `/admin channel del_category <category>` | Delete a category |
| `/admin channel new_private_category <name>` | Create an admin-only private category |

#### Server

| Command | Description | Permission |
|---|---|---|
| `/admin server setup` | Wipe and rebuild a basic server layout | Admin |
| `/admin server wipe` | Delete all channels and categories | Admin |
| `/admin server set_welcome <channel>` | Set the channel for member welcome messages | Admin |
| `/admin server sync` | Manually sync slash commands with Discord | Server Owner only |

> **Warning**: `/admin server setup` and `/admin server wipe` are destructive and cannot be undone.

---

## Database

ModMeister uses SQLite3 (`botdatabase.db`) managed via `src/database.py` with the following tables:

### `admins`
| Column | Type | Description |
|---|---|---|
| `guild_id` | INTEGER | Discord server ID (`UNIQUE(guild_id, user_id)`) |
| `user_id` | INTEGER | Discord user ID |

### `members`
| Column | Type | Description |
|---|---|---|
| `guild_id` | INTEGER | Discord server ID (`UNIQUE(guild_id, user_id)`) |
| `user_id` | INTEGER | Discord user ID |

### `warnings`
| Column | Type | Description |
|---|---|---|
| `id` | INTEGER | Primary key, auto-incrementing warning ID |
| `guild_id` | INTEGER | Discord server ID |
| `user_id` | INTEGER | Warned user ID |
| `reason` | VARCHAR(50) | Warning reason |
| `warned_by` | INTEGER | Issuing admin user ID |
| `timestamp` | DATETIME | When the warning was issued |

### `guild_punishments`
| Column | Type | Description |
|---|---|---|
| `guild_id` | INTEGER | Discord server ID (primary key) |
| `mute_threshold` | INTEGER | Warning count to trigger mute (default: 3) |
| `mute_minutes` | INTEGER | Duration of mute in minutes (default: 30) |
| `kick_threshold` | INTEGER | Warning count to trigger kick (default: 6) |
| `ban_threshold` | INTEGER | Warning count to trigger ban (default: 8) |

### `guild_settings`
| Column | Type | Description |
|---|---|---|
| `guild_id` | INTEGER | Discord server ID (primary key) |
| `welcome_channel_id` | INTEGER | Channel ID for welcome messages |

---

## Docker & Automatic Updates

ModMeister is fully containerized and uses **Watchtower** for seamless, zero-downtime updates.

When deployed with `docker-compose.yml`, it pulls the latest pre-built image from the GitHub Container Registry (`ghcr.io`). Watchtower checks the registry every 5 minutes and automatically downloads new images, restarts the container with your existing `.env` and `botdatabase.db`, and cleans up unused images.

**Useful Docker Commands:**
- View live console logs: `docker compose logs -f`
- Manually restart the bot: `docker compose restart`
- Stop the bot and Watchtower: `docker compose down`
- Start the bot in the background: `docker compose up -d`

---

## Recent Improvements (December 2026)

### Architecture & Codebase Overhaul
- Centralized all SQLite3 queries and schema setup into `src/database.py` with typed dataclasses and unique constraints
- Consolidated shared embed builders and color constants into `src/embeds.py`
- Added a global slash command error handler and automatic cleanup of stale guild-scoped commands in `src/main.py`
- Offloaded blocking OpenAI, Gemini, `yt-dlp`, and `spotipy` calls to worker threads via `asyncio.to_thread`
- Added `.env.example` and streamlined `requirements.txt` for both Windows and Ubuntu deployments

### Command Restructuring & Moderation Fixes
- Grouped `/admin` commands into subgroups (`channel`, `role`, `punishment`, `server`) to stay within Discord's 25-subcommand limit per group
- Fixed `/admin ban` for non-member `discord.User` targets, `/admin channel del_text` on the invoking channel, and `/admin channel new_private_category` when no `Admin` role exists
- Updated `/admin warn` to deliver DMs prior to auto-kick/ban actions and enforced Discord timeout duration and embed field limits
- Synced `/help` to match every registered command and subgroup

### Music & Voice Playback Fixes
- Bundled FFmpeg via `imageio-ffmpeg` so audio works out of the box on both Windows and Ubuntu Linux
- Switched from direct HLS (`m3u8`) streaming to temporary local downloads via `yt-dlp` with automatic cleanup
- Pinned `davey>=0.1.0,<0.2.0` and added DAVE E2EE session readiness checks to fix silent voice playback on `discord.py 2.7.1`
- Fixed `/skip` behavior while looping, preserved volume across tracks, and improved paused-state handling

---

## Troubleshooting

### Bot Won't Start
- Ensure `.env` exists and has `TOKEN` configured
- Check Python version with `python3 --version` (must be 3.10+)

### Outdated or Missing Slash Commands
- Reload your Discord client (`Ctrl+R`) to refresh the command cache
- Run `/admin server sync` as the server owner to clear stale server commands and re-sync

### Bot Joins Voice With Green Ring But Produces No Audio
- Verify `davey` is on the compatible `0.1.x` series:

```bash
pip install "davey>=0.1.0,<0.2.0"
```

- On Ubuntu/Debian, ensure `libopus0` is installed (`sudo apt install -y libopus0`)
- Confirm the bot is not muted in the voice channel and has the **Speak** permission

### SoundCloud Tracks Return No Results
- Some tracks may be region-restricted or removed
- Try using direct SoundCloud URLs instead of search queries
- Spotify playlists are limited to 25 tracks

---

## Known Issues & Limitations

- `/admin server setup` and `/admin server wipe` are destructive and cannot be undone
- `/admin channel new_private_category` grants explicit view access to the `Admin` role when it exists on the server
- Spotify playback depends on SoundCloud availability of the track
- Spotify playlists are capped at 25 tracks to prevent spam
- Bulk role commands and server wipes may be throttled by Discord API rate limits

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## Support

For issues or suggestions, open an [Issue](https://github.com/laszlokonyari/ModMeister/issues) on GitHub and include the command used, the error received, and relevant server configuration details.

## License

This project is currently unlicensed. For licensing information, please contact the repository owner.

## Acknowledgments

- Built with [discord.py](https://discordpy.readthedocs.io/)
- Music extraction via [yt-dlp](https://github.com/yt-dlp/yt-dlp) and bundled FFmpeg via [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg)
- Spotify integration via [spotipy](https://spotipy.readthedocs.io/)
- AI integration with [OpenAI API](https://openai.com/api/) and [Google Gemini](https://ai.google.dev/)

---

**Last Updated**: December 3, 2026  
**Repository**: [laszlokonyari/ModMeister](https://github.com/laszlokonyari/ModMeister)  
**Author**: [@laszlokonyari](https://github.com/laszlokonyari)