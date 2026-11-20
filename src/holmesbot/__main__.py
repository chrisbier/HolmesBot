"""Entry point: ``python -m holmesbot`` (or the ``holmesbot`` console script)."""

import asyncio
import logging
import signal
import sys

from holmesbot.bot import HolmesBot
from holmesbot.config import ConfigError, Settings
from holmesbot.plugins.base import Plugin
from holmesbot.plugins.echo import EchoPlugin
from holmesbot.plugins.greeter import GreeterPlugin

log = logging.getLogger("holmesbot")

_SHUTDOWN_TIMEOUT = 5.0


def build_plugins(settings: Settings) -> list[Plugin]:
    """Return the enabled plugins. Register new plugins here."""
    return [EchoPlugin(), GreeterPlugin(settings.nick)]


async def run(settings: Settings) -> None:
    """Connect the bot and run until SIGINT/SIGTERM, then disconnect cleanly."""
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    bot = HolmesBot(settings, build_plugins(settings))
    bot.connect()
    await stop.wait()

    log.info("Shutting down")
    try:
        await asyncio.wait_for(bot.disconnect(), timeout=_SHUTDOWN_TIMEOUT)
    except TimeoutError:
        log.warning("Timed out waiting for the server to close the connection")


def main() -> int:
    """Load configuration, run the bot, and return a process exit code."""
    logging.basicConfig(format="%(levelname)-8s %(message)s", level=logging.INFO)
    try:
        settings = Settings.from_env()
    except ConfigError as exc:
        log.error("%s", exc)
        return 1

    logging.getLogger().setLevel(settings.log_level)
    asyncio.run(run(settings))
    return 0


if __name__ == "__main__":
    sys.exit(main())
