"""The plugin interface.

To add a feature, subclass :class:`Plugin`, override the hooks you care about,
and add an instance to ``build_plugins`` in ``holmesbot.__main__``. Plugins
receive plain data (see ``holmesbot.models``) and return :class:`Reply`
objects; they never talk to slixmpp directly. Hooks are async so plugins can
do network I/O (weather, LLM, Home Assistant, ...) without blocking the bot.
"""

from holmesbot.models import IncomingMessage, JoinEvent, Reply


class Plugin:
    """Base class for bot plugins. All hooks default to doing nothing."""

    async def on_message(self, msg: IncomingMessage) -> list[Reply]:
        """Handle a chat or group chat message addressed to / seen by the bot.

        Messages sent by the bot itself are filtered out before this is called.
        """
        return []

    async def on_join(self, event: JoinEvent) -> list[Reply]:
        """Handle a participant coming online in the bot's MUC room.

        The bot's own presence is filtered out before this is called.
        """
        return []
