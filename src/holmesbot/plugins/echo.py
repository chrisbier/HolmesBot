"""Echo plugin: repeats back private (one-to-one) messages."""

from holmesbot.models import IncomingMessage, MessageKind, Reply
from holmesbot.plugins.base import Plugin


class EchoPlugin(Plugin):
    """Replies to every one-to-one chat message with what was said."""

    async def on_message(self, msg: IncomingMessage) -> list[Reply]:
        """Echo back one-to-one messages; ignore group chat."""
        if msg.kind is not MessageKind.CHAT:
            return []
        return [Reply(msg.sender, f"Thanks for sending\n{msg.body}", MessageKind.CHAT)]
