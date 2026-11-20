from holmesbot.models import IncomingMessage, MessageKind, Reply
from holmesbot.plugins.echo import EchoPlugin


async def test_echoes_private_message() -> None:
    msg = IncomingMessage(MessageKind.CHAT, "user@example.com/res", "hi")
    assert await EchoPlugin().on_message(msg) == [
        Reply("user@example.com/res", "Thanks for sending\nhi", MessageKind.CHAT)
    ]


async def test_ignores_group_chat() -> None:
    msg = IncomingMessage(MessageKind.GROUPCHAT, "room@muc.example.com", "hi", "bob")
    assert await EchoPlugin().on_message(msg) == []
