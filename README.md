# HolmesBot a Slixmpp Bot based on example code from the Slixmpp project
This is a simple bot that will be expanded as I get time.

## Current Features
- Echo - repeats back private messages sent to it
- Greeter - welcomes people joining the room and replies when mentioned

## Environment Variables
- XMPP_JID
  - Your bot's JID
- XMPP_PASS
  - Your bot's password
- XMPP_ROOM
  - The MUC room to join
- XMPP_NICK
  - The MUC room nick to use
- LOG_LEVEL (optional)
  - Logging level, e.g. DEBUG or INFO (default INFO)

## Docker
Copy `.env.example` to `.docker-envvars`, fill it in, then:

    docker build -t chrisbier/holmesbot:v0.1.0 .
    docker compose up -d

## Development
Requires [uv](https://docs.astral.sh/uv/).

    uv sync                       # create the virtualenv
    uv run pre-commit install     # run checks automatically on commit
    scripts/check.sh              # ruff, mypy --strict, pytest
    uv run python -m holmesbot    # run the bot (needs the env vars above)

See [INSTRUCTIONS.md](INSTRUCTIONS.md) for architecture and how to write a plugin.

## TODOs
- OMEMO support
- Weather Plugin
- Calendar Plugin
- LLM Plugin
- HomeAssistant Plugin
