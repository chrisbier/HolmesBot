# HolmesBot

An XMPP chatbot built on [slixmpp](https://slixmpp.readthedocs.io/). Joins a MUC
(group chat) room, answers private messages, and provides extensible commands
through a plugin architecture. Supports OMEMO end-to-end encryption.

## Features

| Feature | Description |
|---------|-------------|
| DM fallback | Replies to unmatched private chat messages with a help hint |
| MUC participation | Joins a group chat room, responds to `@nick` mentions |
| OMEMO encryption | End-to-end encrypted messaging (XEP-0384) |
| Plugin system | Extensible command architecture — add features without touching core |
| Admin access control | `ADMIN_JIDS` restricts non-public commands; `PUBLIC_COMMANDS` opts prefixes back in |
| Per-plugin permissions | `public` / `allowed_jids` on each plugin for fine-grained access |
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
| `ADMIN_JIDS` | No | Comma-separated admin JIDs. When set, non-public plugins are restricted to these JIDs; public plugins (help, status, weather, search) stay usable by everyone |
| `PUBLIC_COMMANDS` | No | Comma-separated command prefixes kept usable by everyone even when `ADMIN_JIDS` is set (e.g. `chat,remind,stats`) |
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
which JIDs can use it (checked after the `ADMIN_JIDS` public/admin tier).

Set `public = True` on the plugin class to allow its commands from any JID
even when `ADMIN_JIDS` is set (or list a command prefix in `PUBLIC_COMMANDS`).
By default a new plugin is admin-only when `ADMIN_JIDS` is configured.

## Access Control

Commands are gated in this order — a message must pass each check that
applies to it:

1. **Match** — the message must start with a plugin's command prefix
   (word-bounded). Unmatched DM text skips all access checks and gets the
   fallback reply pointing at `help`.
2. **Rate limit** — per-sender `RATE_LIMIT_MAX` commands per
   `RATE_LIMIT_WINDOW` seconds; applies to public and admin commands alike.
3. **DM-only** — `dm_only` plugins (e.g. `ha`) are rejected in MUC with a
   "private chat only" notice, regardless of the sender.
4. **Admin tier** — see below.
5. **Per-plugin `allowed_jids`** — an optional finer whitelist checked last;
   the sender must be in it to use that plugin.

### The admin tier (step 4)

- `ADMIN_JIDS` **unset** — every command is usable by everyone.
- `ADMIN_JIDS` **set** (comma-separated bare JIDs, case-insensitive):
  - *Public plugins* (`public = True` on the class) stay usable by anyone.
    Currently: `help`/`?`, `ping`/`status`, `weather`/`w`, `search`/`s`.
  - All other plugins are admin-only; non-whitelisted senders get a
    "Not authorized." reply.
  - `PUBLIC_COMMANDS` (comma-separated command prefixes, e.g.
    `chat,remind,stats`) keeps specific admin-only commands usable by
    everyone even with `ADMIN_JIDS` set.
  - *In MUC*, the sender's real JID is resolved from occupant presence
    (nick → real JID), so `ADMIN_JIDS` works in rooms just like in DMs.
    Occupants whose real JID is unknown (presence not seen yet, or the MUC
    does not share real JIDs) are treated as non-admin.

New plugins default to admin-only; set `public = True` (or list a prefix in
`PUBLIC_COMMANDS`) to open them up.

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

## Known Issues & TODOs

Concrete bugs found during code review, ordered by impact. Line references are
against the current `main` branch; re-check before fixing. Each item is a good
self-contained task (fix → green gate → branch + PR).

### High priority

- [ ] **Weather plugin blocks the event loop** — `src/holmesbot/plugins/weather.py:71,85,99`.
  `get_forecast` / `_geocode` / `_get_grid` are `async` but call blocking
  `requests.get()` directly (no `asyncio.to_thread`). A weather command stalls the
  *entire* bot (all plugins, incoming messages) for up to ~30s (three sequential
  10s calls). Every other plugin already uses `asyncio.to_thread`.
  Fix: wrap each call in `asyncio.to_thread`.
- [x] **MUC rate limit is keyed on the room, not the user** — fixed: rate
  limiting now uses the occupant's presence-resolved real JID, so occupants
  in the same room have independent buckets.
- [x] **MUC admin access control checks the room JID** — fixed: occupants
  are mapped to their real JID via MUC presence (xep_0045) and checked
  against `ADMIN_JIDS` / per-plugin `allowed_jids`. Occupants with unknown
  real JIDs are treated as non-admin. (Related: issue #14.)
- [ ] **A reminder is lost if its delivery fails** — `src/holmesbot/reminders.py:209` +
  `due()` at `:111-119`. `store.due()` removes the reminders and persists the removal
  *before* `send_fn` runs; if the XMPP send raises (transient, or not connected), the
  reminder is permanently dropped with no retry.
  Fix: remove only after successful delivery, or re-queue on failure.

### Low priority / robustness

- [ ] **Home Assistant `entity_id` is not validated** — `src/holmesbot/plugins/homeassistant.py:79`.
  `entity_id` is interpolated into the URL unvalidated and unencoded.
  Fix: validate the `domain.name` shape and `urllib.parse.quote` it.
- [ ] **ntfy priority env var can crash startup** — `src/holmesbot/plugins/ntfy.py:44`.
  `int(os.environ.get("NTFY_PRIORITY", "3"))` raises if the value is non-numeric.
  Fix: wrap in try/except and fall back to the default.
- [ ] **Unretained `asyncio.create_task` results** — `src/holmesbot/holmesbot.py:135,312`.
  Best practice is to hold a reference to the task to avoid GC edge cases.
- [ ] **Deprecated `asyncio.get_event_loop()`** — `src/holmesbot/holmesbot.py:567`.
  `asyncio.get_event_loop().run_forever()` is the deprecated pattern; prefer
  `asyncio.run` (future-compat; works for now).

### Housekeeping (not bugs)

- [ ] slixmpp 1.18.0 emits 12 internal `DeprecationWarning`s (element truth-value)
  triggered via the MUC/access paths. Dependency-internal — upgrade slixmpp or add a
  targeted warning filter.
- [ ] NWS calls in `weather.py` send no `User-Agent` header (only Nominatim does). NWS
  currently accepts it (verified `200`), but their API policy asks for a UA or API key —
  send `_HEADERS` on the NWS calls for hygiene.

### CI / Security

- [ ] **Add security checks to the Forgejo Actions CI** (`.forgejo/workflows/ci.yml`,
  `scripts/check.sh`). Current CI runs only ruff + mypy + pytest — there is no security
  step. Candidate checks (add as new CI jobs/steps):
  - `pip-audit` — scan the locked deps (`uv.lock`) against the PyPI/OSV advisory database.
  - `bandit` — static analysis for common Python security issues (`eval`, weak crypto,
    hardcoded secrets, insecure defaults).
  - Secret scanning — `gitleaks` or `trufflehog` over the repo and history. This repo
    handles a Forgejo token, HA token, ntfy auth, and XMPP creds, so a secret leaked into
    git history is a real risk (see the recently revoked Forgejo token).

## Security Notes

- All commands are indirect: the bot calls pre-built functions, never runs raw
  user input as shell commands.
- Access control: with `ADMIN_JIDS` set, non-public plugins are restricted to
  whitelisted JIDs; `PUBLIC_COMMANDS` and per-plugin `public`/`allowed_jids`
  refine that (see Access Control).
- Per-plugin `allowed_jids` restricts specific plugins to specific JIDs.
- Blocked per-plugin commands get a "Not authorized." reply.
- OMEMO keys are stored in a Docker volume, never in the image.
- Credentials are never logged.
