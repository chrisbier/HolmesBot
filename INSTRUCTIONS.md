# HolmesBot: instructions for contributors and AI agents

Write quality code that is free of bugs and well documented. Always follow best
practices and fix bugs before giving code output.

HolmesBot is a small XMPP bot built on [slixmpp](https://slixmpp.readthedocs.io/).
It joins one MUC (group chat) room, answers private messages, and is extended
through plugin modules. Planned plugins: weather, calendar, LLM, Home Assistant.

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

There is no remote CI. The pre-commit hook runs `scripts/check.sh` on every
commit, so a commit only succeeds if lint, `mypy --strict` and the tests pass.
Never bypass it with `--no-verify`.

## Configuration

Read from environment variables by `holmesbot.config.Settings.from_env()`:

- `XMPP_JID`, `XMPP_PASS`, `XMPP_ROOM`, `XMPP_NICK`: required
- `LOG_LEVEL`: optional, default `INFO`

Docker uses `.docker-envvars` (copy `.env.example`; see `docker-compose.yml`).
The image is a multi-stage uv build from `uv.lock` and runs the `holmesbot`
console script as a non-root user. **That file holds the
bot password. It is gitignored: never commit it, print it, or paste its
contents anywhere.**

## Architecture

```
src/holmesbot/
  __main__.py      entry point; build_plugins() lists the enabled plugins
  config.py        Settings dataclass, ConfigError
  models.py        IncomingMessage, JoinEvent, Reply, MessageKind, mentions()
  bot.py           HolmesBot(slixmpp.ClientXMPP): the ONLY module importing slixmpp
  plugins/
    base.py        Plugin base class (async on_message / on_join hooks)
    echo.py        echoes private messages
    greeter.py     welcomes joiners, replies when mentioned in the room
tests/             pytest; mirrors the source layout
scripts/check.sh   the single "is it good?" command
examples/          unmodified slixmpp sample code, for reference only
```

Data flow: slixmpp event -> `bot.py` converts the stanza to a plain dataclass ->
each plugin's hook returns `list[Reply]` -> `bot.py` sends them.

**Key rule: only `bot.py` may import slixmpp.** Plugins and models use plain
data only. This keeps plugins unit-testable without a network or mocks.

## Adding a plugin

1. Create `src/holmesbot/plugins/<name>.py` with a class subclassing `Plugin`.
   Override `on_message` and/or `on_join` (both `async`; return `[]` for "no
   reply"). Pass any config (such as the bot's nick) via `__init__`.
2. Register an instance in `build_plugins()` in `src/holmesbot/__main__.py`.
3. Create `tests/test_<name>.py`. Build `IncomingMessage` / `JoinEvent` objects
   and assert on the returned `Reply` list. See `tests/test_greeter.py`.
4. Add the feature (and any new env var) to `README.md`.
5. Run `scripts/check.sh`.

Plugins must not block the event loop: use async libraries (e.g. `httpx`) for
network I/O, never `requests` or `time.sleep`. If a plugin raises, `bot.py`
logs it and carries on, but plugins should still handle expected errors.

## Conventions

- Full type hints; `mypy --strict` must pass. Avoid `Any` and `type: ignore`
  (explain any that you must add).
- Google-style docstrings on public modules, classes and functions (enforced by
  ruff). Comments explain *why*, not *what*.
- Use `logging` (`log = logging.getLogger(__name__)`), never `print`.
  Never log credentials.
- Use dataclasses (`frozen=True, slots=True`) for plain data.
- Add dependencies with `uv add <pkg>` (or `uv add --dev <pkg>`) so `uv.lock`
  stays in sync. Do not create `requirements.txt`.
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

- MUC history replayed on join is treated as new messages (it should be
  ignored).
- `bot.py` event handlers and `__main__.py` have little test coverage.
- Not yet implemented: OMEMO, weather, calendar, LLM and Home Assistant plugins.
