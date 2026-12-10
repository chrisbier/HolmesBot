# HolmesBot a Slixmpp Bot based on example code from the Slixmpp project
This is a simple bot that will be expanded as I get time.

## Current Features
- Echo - responds to private chat messages
- MUC - joins a group chat room and responds to nick mentions
- OMEMO - end-to-end encrypted messaging (XEP-0384)
- Plugin system - extensible command architecture
- Weather - 5-day forecast via NWS API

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

## TODOs / Roadmap

### Phase 1: Core Architecture
- [x] Docker deployment
- [x] Plugin/command architecture (no raw shell access — only pre-built command functions)
- [ ] Admin access control (whitelist of JIDs allowed to run commands)
- [ ] Per-plugin permission restrictions by JID

### Phase 2: Integrations
- [ ] LLM plugin (Ollama on local network, no API key)
- [ ] HomeAssistant plugin (local network)
- [x] Weather plugin (NWS API)
- [ ] Calendar plugin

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
- Admin JID whitelist controls who can invoke commands
- Plugins can restrict which JIDs are allowed per command
