"""Runtime configuration, loaded from environment variables."""

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass, field

_REQUIRED_VARS = ("XMPP_JID", "XMPP_PASS", "XMPP_ROOM", "XMPP_NICK")
DEFAULT_LOG_LEVEL = "INFO"


class ConfigError(ValueError):
    """Raised when the environment does not describe a valid configuration."""


@dataclass(frozen=True, slots=True)
class Settings:
    """Validated bot settings.

    Attributes:
        jid: The bot's JID.
        password: The bot's password (hidden from ``repr`` to keep it out of logs).
        room: Bare JID of the MUC room to join.
        nick: Nickname to use in the MUC room.
        log_level: A standard logging level name, e.g. ``"INFO"``.
    """

    jid: str
    password: str = field(repr=False)
    room: str
    nick: str
    log_level: str = DEFAULT_LOG_LEVEL

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "Settings":
        """Build settings from environment variables.

        Variables: ``XMPP_JID``, ``XMPP_PASS``, ``XMPP_ROOM``, ``XMPP_NICK``
        (all required, blank counts as missing) and ``LOG_LEVEL`` (optional,
        defaults to ``INFO``).

        Args:
            environ: Mapping to read from; defaults to ``os.environ``.

        Raises:
            ConfigError: If required variables are missing or ``LOG_LEVEL``
                is not a valid logging level. All problems are reported at once.
        """
        env = os.environ if environ is None else environ
        values = {name: env.get(name, "").strip() for name in _REQUIRED_VARS}

        missing = [name for name, value in values.items() if not value]
        if missing:
            raise ConfigError(
                "Missing required environment variable(s): " + ", ".join(missing)
            )

        log_level = env.get("LOG_LEVEL", "").strip().upper() or DEFAULT_LOG_LEVEL
        if log_level not in logging.getLevelNamesMapping():
            raise ConfigError(f"Invalid LOG_LEVEL: {log_level!r}")

        return cls(
            jid=values["XMPP_JID"],
            password=values["XMPP_PASS"],
            room=values["XMPP_ROOM"],
            nick=values["XMPP_NICK"],
            log_level=log_level,
        )
