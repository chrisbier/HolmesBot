"""Plugin system for HolmesBot command extensions."""

from abc import ABC, abstractmethod
from typing import Any


class Plugin(ABC):
    """Base class for HolmesBot plugins.

    Plugins register themselves with the bot and handle command dispatch.

    Attributes:
        allowed_jids: Optional per-plugin JID whitelist. If set, only these
            bare JIDs (lowercase) can use this plugin's commands. The
            ADMIN_JIDS check (for non-public plugins) still applies first. If
            None, no per-plugin restriction.
        dm_only: If True, this plugin's commands only work in private chat
            (DM). In MUC (groupchat), the bot replies with a notice.
        public: If True, this plugin's commands are usable by any JID, even
            when ADMIN_JIDS restricts the bot to a whitelist. Default False:
            with ADMIN_JIDS set, only whitelisted JIDs can use the plugin.
            Plugins can also be exposed via the PUBLIC_COMMANDS env var
            (comma-separated command prefixes).
        description: One-line summary shown in the `help` command.
    """

    allowed_jids: frozenset[str] | None = None
    dm_only: bool = False
    public: bool = False
    description: str = ""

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
