"""Greeter plugin: welcomes people to the room and acknowledges mentions."""

from holmesbot.models import (
    IncomingMessage,
    JoinEvent,
    MessageKind,
    Reply,
    mentions,
)
from holmesbot.plugins.base import Plugin


class GreeterPlugin(Plugin):
    """Greets new room participants and responds when the bot is mentioned.

    Args:
        nick: The bot's own nickname in the room.
    """

    def __init__(self, nick: str) -> None:
        self._nick = nick

    async def on_message(self, msg: IncomingMessage) -> list[Reply]:
        """Reply to group messages that mention the bot (but not its own)."""
        if msg.kind is not MessageKind.GROUPCHAT:
            return []
        if msg.nick == self._nick or not mentions(self._nick, msg.body):
            return []
        return [Reply(msg.sender, f"I heard that, {msg.nick}.", MessageKind.GROUPCHAT)]

    async def on_join(self, event: JoinEvent) -> list[Reply]:
        """Welcome a participant who joined the room."""
        if event.nick == self._nick:
            return []
        return [
            Reply(
                event.room,
                f"Hello, {event.role} {event.nick}",
                MessageKind.GROUPCHAT,
            )
        ]
