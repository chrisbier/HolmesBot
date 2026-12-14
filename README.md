# HolmesBot a Slixmpp Bot based on example code from the Slixmpp project
This is a simple bot that will be expanded as I get time.

## Current Features
- Echo - responds to private chat messages
- MUC - joins a group chat room and responds to nick mentions
- OMEMO - end-to-end encrypted messaging (XEP-0384)
- Plugin system - extensible command architecture
- Weather - 5-day forecast via NWS API
- Calendar - event lookup via CALDAV (Radicale)

## Environment Variables
- XMPP_JID
  - Your bot's JID
- XMPP_PASS
  - Your bot's password
- XMPP_ROOM
  - The MUC room to join
- XMPP_NICK
  - The MUC room nick to use
- OMEMO_DATA_PATH (optional)
  - Path to JSON file storing OMEMO keys. Leave unset to disable encryption.
- CALDAV_URL (optional)
  - CALDAV server URL, e.g. `http://localhost:5232/calendars/`
- CALDAV_USER (optional)
  - CALDAV username. Required for the calendar plugin.
- CALDAV_PASS (optional)
  - CALDAV password. Required for the calendar plugin.
- ADMIN_JIDS (optional)
  - Comma-separated list of bare JIDs allowed to run commands.
    If unset, all JIDs are allowed. Example: `cymor@cymor.snikket.chat,other@example.com`
- OLLAMA_URL (optional)
  - Ollama server URL. Default: `http://localhost:11434`
- OLLAMA_MODEL (optional)
  - Default Ollama model. Default: `llama3.1`
- OLLAMA_SYSTEM_PROMPT (optional)
  - System prompt prepended to LLM conversations.
- HA_URL (optional)
  - Home Assistant base URL. Default: `http://homeassistant.local:8123`
- HA_TOKEN (required for HA plugin)
  - Long-lived access token for Home Assistant.

## Commands

### Weather (`weather`, `w`)
Returns a 5-day forecast from the National Weather Service.

**DM:**
```
weather
weather Kansas City
```

**MUC (nick mention required):**
```
@HolmesBot weather
@HolmesBot weather Tulsa
```

Default location is Gladstone, MO.

### Calendar (`calendar`)
Shows events from a CALDAV calendar.

**DM:**
```
calendar
calendar 3
```

**MUC (nick mention required):**
```
@HolmesBot calendar
@HolmesBot calendar 7
```

`calendar` shows today's events. `calendar N` shows the next N days (max 30).
Requires `CALDAV_URL`, `CALDAV_USER`, and `CALDAV_PASS` env vars.

### Chat / LLM (`chat`)
Sends a prompt to a local LLM via Ollama and returns the response.

**DM:**
```
chat what is XMPP?
chat explain quantum computing in one sentence
```

**MUC (nick mention required):**
```
@HolmesBot chat what is XMPP?
```

Requires an Ollama server. Configure via `OLLAMA_URL`, `OLLAMA_MODEL`, and optionally
`OLLAMA_SYSTEM_PROMPT` env vars.

### Home Assistant (`ha`)
Query entity states or call services on your Home Assistant instance.

**DM:**
```
ha light.kitchen
ha call light.turn_on light.kitchen
ha call light.turn_off light.kitchen
ha call climate.set_temperature climate.living_room
```

**MUC (nick mention required):**
```
@HolmesBot ha light.kitchen
@HolmesBot ha call light.turn_on light.kitchen
```

`ha <entity_id>` shows the current state. `ha call <domain>.<service> <entity_id>`
calls a service. Requires `HA_URL` and `HA_TOKEN` env vars.

## TODOs / Roadmap

### Phase 1: Core Architecture
- [x] Docker deployment
- [x] Plugin/command architecture (no raw shell access — only pre-built command functions)
- [x] Admin access control (whitelist of JIDs allowed to run commands)
- [x] Per-plugin permission restrictions by JID

### Phase 2: Integrations
- [x] LLM plugin (Ollama on local network, no API key)
- [x] HomeAssistant plugin (local network)
- [x] Weather plugin (NWS API)
- [x] Calendar plugin

### Phase 3: Hardening & UX
- [ ] Response size handling (truncation for large output, offer to save as file)
- [ ] Private chat commands (distinct from MUC behavior)
- [x] Nick mention dispatch (`@HolmesBot <command>`)
- [ ] Unit tests

### Phase 4: Automation
- [ ] Forgejo-runner integration for CI/CD bot commands
- [ ] Scheduled tasks / cron

### Security Notes
- All commands are indirect: the bot calls pre-built functions, never runs raw user input as shell
- Admin JID whitelist (`ADMIN_JIDS`) controls who can invoke commands
- Per-plugin `allowed_jids` attribute restricts specific plugins to specific JIDs
- Blocked per-plugin commands get a "Not authorized." reply
