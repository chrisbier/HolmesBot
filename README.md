# HolmesBot

An XMPP chatbot built on [slixmpp](https://slixmpp.readthedocs.io/). Joins a MUC
(group chat) room, answers private messages, and provides extensible commands
through a plugin architecture. Supports OMEMO end-to-end encryption.

## Features

| Feature | Description |
|---------|-------------|
| DM echo | Responds to private chat messages |
| MUC participation | Joins a group chat room, responds to `@nick` mentions |
| OMEMO encryption | End-to-end encrypted messaging (XEP-0384) |
| Plugin system | Extensible command architecture — add features without touching core |
| Admin access control | `ADMIN_JIDS` whitelist restricts who can run commands |
| Per-plugin permissions | `allowed_jids` on each plugin for fine-grained access |
| MUC history filter | Ignores XEP-0203 delayed-delivery history on join |
| Forgejo integration | Query PRs and CI runs from the Forgejo/Gitea instance |
| Reminders | Set persistent reminders with relative or absolute times |

## Commands / Plugins

| Command | Plugin | Description |
|---------|--------|-------------|
| `weather`, `w` | Weather | 5-day forecast from NWS. `weather [city, state]` |
| `calendar` | Calendar | CALDAV events. `calendar` = today, `calendar N` = next N days |
| `chat` | LLM (Ollama) | Send a prompt to a local LLM. `chat <question>` |
| `ha` | Home Assistant | Query state or call services. `ha <entity>` or `ha call <domain>.<service> <entity>`. **DM only.** |
| `forgejo`, `gj` | Forgejo | Query PRs and CI runs. `forgejo prs`, `forgejo pr <n>`, `forgejo ci`, `forgejo ci <id>` |
| `remind`, `reminders` | Reminders | Set/list/clear reminders. `remind 5m stuff`, `reminders`, `reminders clear` |
| `help`, `?` | Help | List all commands or show usage for one. `help`, `help <command>` |
| `ping`, `status` | Status | Bot health: `ping` = liveness, `status` = uptime, plugins, memory |
| `stats` | Stats | Command usage counts (top 10) |
| `search`, `s` | Search | Web search via DuckDuckGo. `search <query>` or `search 3 <query>` |
| `notify` | ntfy | Push notification to your phone. `notify <message>` |
| `kick` | MUC Mod | Kick a user from the room. `kick <nick> [reason]` |
| `ban` | MUC Mod | Ban a user from the room. `ban <nick> [reason]` |
| `topic` | MUC Mod | Set the room topic. `topic <text>` |

All commands work in DM directly. In MUC, prefix with a nick mention:
`@HolmesBot <command>`.

## Quick Start (Docker)

```bash
# 1. Configure environment
cp .env.example .docker-envvars
# Edit .docker-envvars with your XMPP credentials and plugin settings

# 2. Build and run
docker compose up -d --build

# 3. Check logs
docker compose logs -f
```

The bot connects to your XMPP server, joins the MUC room, and starts
responding to messages. OMEMO keys persist in a Docker volume.

## Development

### Prerequisites

- Python 3.13+
- [uv](https://docs.astral.sh/uv/) package manager

### Setup

```bash
# Clone and install dependencies
git clone <repo-url>
cd HolmesBot
uv sync
```

### Run Locally

```bash
# Set required env vars (or use a .env file)
export XMPP_JID="bot@example.com"
export XMPP_PASS="password"
export XMPP_ROOM="room@muc.example.com"
export XMPP_NICK="HolmesBot"

# Run the bot
uv run python -m holmesbot.holmesbot
```

### Testing & Linting

```bash
# Run all checks (ruff lint, ruff format, mypy, pytest)
bash scripts/check.sh

# Auto-fix lint and formatting issues
bash scripts/check.sh --fix

# Run individual checks
uv run ruff check .          # lint
uv run ruff format --check . # formatting
uv run mypy                  # type checking (strict mode)
uv run pytest                # unit tests
uv run pytest tests/test_llm.py -v  # a single test file
```

### Docker Build (local)

```bash
docker build -t holmesbot:dev .
docker run --env-file .docker-envvars --rm holmesbot:dev
```

## Configuration

All configuration is via environment variables:

| Variable | Required | Description |
|----------|----------|-------------|
| `XMPP_JID` | Yes | Bot's JID (e.g. `bot@example.com`) |
| `XMPP_PASS` | Yes | Bot's XMPP password |
| `XMPP_ROOM` | Yes | MUC room JID (e.g. `room@muc.example.com`) |
| `XMPP_NICK` | Yes | Nickname to use in the MUC room |
| `OMEMO_DATA_PATH` | No | Path to OMEMO keys JSON file. Unset = no encryption |
| `CALDAV_URL` | No | CALDAV server URL (calendar plugin) |
| `CALDAV_USER` | No | CALDAV username |
| `CALDAV_PASS` | No | CALDAV password |
| `ADMIN_JIDS` | No | Comma-separated JIDs allowed to run commands |
| `OLLAMA_URL` | No | Ollama server URL. Default: `http://localhost:11434` |
| `OLLAMA_MODEL` | No | Default LLM model. Default: `llama3.1` |
| `OLLAMA_SYSTEM_PROMPT` | No | System prompt for LLM conversations |
| `OLLAMA_MAX_MESSAGES` | No | Max conversation history messages. Default: `10` |
| `OLLAMA_IDLE_TIMEOUT` | No | Seconds before conversation auto-resets. Default: `1800` |
| `HA_URL` | No | Home Assistant URL. Default: `http://homeassistant.local:8123` |
| `HA_TOKEN` | No | Home Assistant long-lived access token |
| `FORGEJO_URL` | No | Forgejo instance URL. Default: `http://192.168.0.81:3000` |
| `FORGEJO_TOKEN` | No | Forgejo API token (required for forgejo commands) |
| `FORGEJO_REPO` | No | Repo to query. Default: `chris.bier/HolmesBot` |
| `REMINDERS_FILE` | No | Path to reminders JSON file. Default: `reminders.json` |
| `HEARTBEAT_FILE` | No | Path to heartbeat file for Docker HEALTHCHECK. Default: `heartbeat` |
| `RATE_LIMIT_MAX` | No | Max commands per user per window. Default: `5` |
| `RATE_LIMIT_WINDOW` | No | Rate limit window in seconds. Default: `10` |
| `STATS_FILE` | No | Path to command stats JSON file. Default: `stats.json` |
| `SEARXNG_URL` | No | SearXNG instance URL (uses DuckDuckGo if not set) |
| `NTFY_URL` | No | ntfy server URL. Default: `https://ntfy.sh` |
| `NTFY_TOPIC` | No | ntfy topic name (required for notify) |
| `NTFY_AUTH` | No | ntfy auth token for private topics |
| `NTFY_PRIORITY` | No | Notification priority 1-5. Default: `3` |
| `LOG_LEVEL` | No | Logging level. Default: `INFO` |
| `LOG_FORMAT` | No | Log format: `text` or `json`. Default: `text` |

## Adding a Plugin

1. Create `src/holmesbot/plugins/<name>.py` with a class subclassing `Plugin`.
2. Override `get_command_prefixes()` (return a list of trigger words).
3. Override `handle_command(bot, msg, args)` (async; return a reply string or `None`).
4. Register it in `holmesbot.py` → `_register_plugins()`.
5. Add tests in `tests/test_<name>.py`.
6. Run `bash scripts/check.sh` to verify everything passes.

Optionally set `allowed_jids: frozenset[str]` on the plugin class to restrict
which JIDs can use it (in addition to the global `ADMIN_JIDS` check).

## Architecture

```
src/holmesbot/
  holmesbot.py     HolmesBot(slixmpp.ClientXMPP) — the ONLY module importing slixmpp
  omemo.py         Custom OMEMO (XEP-0384) implementation with JSON key storage
  plugins/
    __init__.py    Plugin base class (ABC: get_command_prefixes, handle_command)
    weather.py     NWS weather forecast
    calendar.py    CALDAV calendar event lookup
    llm.py         Ollama LLM chat
    homeassistant.py  Home Assistant state/service calls
tests/             pytest suite (67 tests)
scripts/check.sh   Single "is it good?" command
examples/          Unmodified slixmpp sample code (reference only)
```

## Roadmap

### Phase 1: Core Architecture
- [x] Docker deployment
- [x] Plugin/command architecture (no raw shell access — only pre-built command functions)
- [x] Admin access control (whitelist of JIDs allowed to run commands)
- [x] Per-plugin permission restrictions by JID

### Phase 2: Integrations
- [x] LLM plugin (Ollama on local network, no API key)
- [x] HomeAssistant plugin (local network)
- [x] Weather plugin (NWS API)
- [x] Calendar plugin (CALDAV/Radicale)

### Phase 3: Hardening & UX
- [x] Response size handling (split long replies into multiple messages)
- [x] Private chat commands (dm_only flag, HA plugin is DM-only)
- [x] Expand unit test coverage (127 tests across all plugins + dispatch)

### Phase 4: Automation
- [x] Forgejo plugin (PR queries, CI status via Forgejo API)
- [x] Scheduled tasks / cron (reminders with persistent storage)

### Phase 5: UX & Operations
- [x] Help command (`help`, `help <command>`)
- [x] Docker HEALTHCHECK (liveness probe)
- [x] Rate limiting (per-user cooldown)
- [x] Command usage stats (`stats`)
- [x] Bot status command (`ping`, `status` — uptime, plugins, memory)
- [x] Multi-turn LLM conversations (per-user context)
- [x] Web search plugin (`search <query>`, DuckDuckGo/SearXNG)
- [x] ntfy notification integration (`notify <message>`)
- [x] MUC moderation commands (kick, ban, topic)
- [x] Structured logging (JSON output via `LOG_FORMAT=json`)
- [x] Forgejo Actions CI (run check.sh on PRs)
- [ ] Typing indicators (XEP-0085)
- [ ] Media support (send/receive images, files)
- [ ] RSS/news monitoring
- [ ] Local network checks (ping, service status)
- [ ] Plugin hot-reload
- [ ] Config file (YAML/TOML alongside env vars)

## Security Notes

- All commands are indirect: the bot calls pre-built functions, never runs raw
  user input as shell commands.
- `ADMIN_JIDS` (global) controls who can invoke any command.
- Per-plugin `allowed_jids` restricts specific plugins to specific JIDs.
- Blocked per-plugin commands get a "Not authorized." reply.
- OMEMO keys are stored in a Docker volume, never in the image.
- Credentials are never logged.
