# HolmesBot: instructions for contributors and AI agents

Write quality code that is free of bugs and well documented. Always follow best
practices and fix bugs before giving code output.

HolmesBot is a small XMPP bot built on [slixmpp](https://slixmpp.readthedocs.io/).
It joins one MUC (group chat) room, answers private messages, and is extended
through plugin modules. Implemented plugins: weather, calendar, LLM (Ollama).
Planned plugins: Home Assistant.

## Commands

Tooling is managed with [uv](https://docs.astral.sh/uv/). Python 3.13+.

| Task | Command |
| --- | --- |
| Install / sync the environment | `uv sync` |
| **Run every check (do this before finishing)** | `scripts/check.sh` |
| Auto-format and fix lint, then check | `scripts/check.sh --fix` |
| Tests only | `uv run pytest` |
| One test file / test | `uv run pytest tests/test_greeter.py -k mention` |
| Type check only | `uv run mypy` |
| Lint only | `uv run ruff check .` |
| Run the bot | `uv run python -m holmesbot` (needs the env vars below) |
| Install the git pre-commit hook (once per clone) | `uv run pre-commit install` |

Remote CI (Forgejo Actions) runs `scripts/check.sh` on push to `main` and on
every pull request. Locally, the pre-commit hook runs the same `scripts/check.sh`
on every commit, so a commit only succeeds if lint, `mypy --strict` and the tests
pass. Never bypass it with `--no-verify`.

## Configuration

Read from environment variables by `holmesbot.config.Settings.from_env()`:

- `XMPP_JID`, `XMPP_PASS`, `XMPP_ROOM`, `XMPP_NICK`: required
- `OMEMO_DATA_PATH`: optional, default `/app/omemo_keys/keys.json`
- `CALDAV_URL`, `CALDAV_USER`, `CALDAV_PASS`: optional, for the calendar plugin
- `ADMIN_JIDS`: optional, comma-separated bare JIDs allowed to run commands
- `OLLAMA_URL`, `OLLAMA_MODEL`, `OLLAMA_SYSTEM_PROMPT`: optional, for the LLM plugin
- `HA_URL`, `HA_TOKEN`: for the Home Assistant plugin
- `LOG_LEVEL`: optional, default `INFO`

Docker uses `.docker-envvars` (copy `.env.example`; see `docker-compose.yml`).
The image is a multi-stage uv build from `uv.lock` and runs the `holmesbot`
console script as a non-root user. **That file holds the
bot password. It is gitignored: never commit it, print it, or paste its
contents anywhere.**

## Architecture

```
src/holmesbot/
  holmesbot.py     HolmesBot(slixmpp.ClientXMPP): the ONLY module importing slixmpp
  omemo.py         Custom OMEMO (XEP-0384) implementation with JSON key storage
  plugins/
    __init__.py    Plugin base class (get_command_prefixes, handle_command, allowed_jids)
    weather.py     NWS weather forecast
    calendar.py    CALDAV calendar event lookup (Radicale)
    llm.py         Ollama LLM chat
  tests/             pytest; mirrors the source layout
  scripts/check.sh   the single "is it good?" command
examples/          unmodified slixmpp sample code, for reference only
```

The entry point is the `if __name__ == "__main__"` block in `holmesbot.py`,
which reads env vars, instantiates the bot, registers plugins, and connects.

Data flow: slixmpp event -> `holmesbot.py` decrypts OMEMO (if present) and
forwards the stanza to plugin dispatch -> each plugin's `handle_command`
returns a reply string -> `holmesbot.py` sends it (OMEMO-encrypted when
possible).

**Key rule: only `holmesbot.py` may import slixmpp.** Plugins use plain data
only. This keeps plugins unit-testable without a network or mocks.

## Adding a plugin

1. Create `src/holmesbot/plugins/<name>.py` with a class subclassing `Plugin`.
   Override `get_command_prefixes` (return command prefixes) and
   `handle_command` (async; return a reply string or `None`). Pass any config
   (such as the bot's nick) via `__init__`.
2. Register an instance in `_register_plugins()` in `src/holmesbot/holmesbot.py`.
3. Create `tests/test_<name>.py`. Build message dicts and assert on the
   returned reply string.
4. Add the feature (and any new env var) to `README.md`.
5. Run `scripts/check.sh`.

Plugins must not block the event loop: use async libraries (e.g. `httpx`) for
network I/O, or wrap blocking calls with `asyncio.to_thread()`. Never use
`time.sleep`. If a plugin raises, `holmesbot.py` logs it and carries on, but
plugins should still handle expected errors.

## Conventions

- Use conventional commits, and explain why in the commit message.
- Create branches for each new feature.
- Full type hints; `mypy --strict` must pass. Avoid `Any` and `type: ignore`
  (explain any that you must add).
- Google-style docstrings on public modules, classes and functions (enforced by
  ruff). Comments explain *why*, not *what*.
- Use `logging` (`log = logging.getLogger(__name__)`), never `print`.
  Never log credentials.
- Use dataclasses (`frozen=True, slots=True`) for plain data.
- Add dependencies with `uv add <pkg>` (or `uv add --dev <pkg>`) so `uv.lock`
  stays in sync. Do not create `requirements.txt`. Commit `uv.lock` with
  dependency changes.
- Branch naming: `topic/<Area>/<Description>` (e.g. `topic/Calendar/Initial`,
  `topic/Omemo/Initial02`). One branch per feature or fix area.
- Every issue gets its own branch (or at least its own commit), and that
  branch/commit names the issue number: `Refs #N` or `Closes #N` in the commit
  message and `Closes #N` in the PR body, so work is traceable to its issue.
- Tests are `async def test_...` where needed (pytest-asyncio auto mode).
  Test behavior, including edge cases and failure paths; do not make network
  connections.

## Definition of done

- [ ] `scripts/check.sh` passes (ruff, `mypy --strict`, pytest).
- [ ] New or changed behavior has tests.
- [ ] `README.md` and this file are updated if features, env vars, commands or
      architecture changed.
- [ ] No secrets in the diff.

## Boundaries

- Do not commit, push, or open PRs unless asked.
- Do not edit `uv.lock` by hand, and do not modify `examples/`.
- Do not read or print `.docker-envvars` / `.env`.
- Ask before adding heavy dependencies or changing the plugin interface in
  `plugins/base.py`, since every plugin depends on it.

## Known gaps

- `holmesbot.py` event handlers have little test coverage.
- Not yet implemented: LLM and Home Assistant plugins.
