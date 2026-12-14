"""Plugin system for HolmesBot command extensions."""

from abc import ABC, abstractmethod
from typing import Any


class Plugin(ABC):
    """Base class for HolmesBot plugins.

    Plugins register themselves with the bot and handle command dispatch.
    """

    @abstractmethod
    def get_command_prefixes(self) -> list[str]:
        """Return list of prefixes this plugin handles.

        Examples: ['weather', 'w']
        """

    @abstractmethod
    async def handle_command(self, bot: "Any", msg: dict[str, "Any"], args: str) -> str | None:
        """Handle a matched command.

        Args:
            bot: The HolmesBot instance.
            msg: The message dict with keys like 'body', 'type', 'from'.
            args: The string after the command prefix.

        Returns:
            Response text to send, or None to skip sending.
        """
