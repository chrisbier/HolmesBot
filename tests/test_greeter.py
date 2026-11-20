from holmesbot.models import IncomingMessage, JoinEvent, MessageKind, Reply
from holmesbot.plugins.greeter import GreeterPlugin

ROOM = "room@muc.example.com"


def group(body: str, nick: str) -> IncomingMessage:
    return IncomingMessage(MessageKind.GROUPCHAT, ROOM, body, nick)


async def test_replies_when_mentioned() -> None:
    replies = await GreeterPlugin("Holmes").on_message(group("hi holmes!", "bob"))
    assert replies == [Reply(ROOM, "I heard that, bob.", MessageKind.GROUPCHAT)]


async def test_ignores_messages_without_mention() -> None:
    assert await GreeterPlugin("Holmes").on_message(group("hello all", "bob")) == []


async def test_ignores_partial_word_mention() -> None:
    assert await GreeterPlugin("bot").on_message(group("what a robot", "bob")) == []


async def test_ignores_own_messages() -> None:
    assert (
        await GreeterPlugin("Holmes").on_message(group("Holmes here", "Holmes")) == []
    )


async def test_ignores_private_chat() -> None:
    msg = IncomingMessage(MessageKind.CHAT, "bob@example.com/r", "Holmes?")
    assert await GreeterPlugin("Holmes").on_message(msg) == []


async def test_greets_new_participant() -> None:
    replies = await GreeterPlugin("Holmes").on_join(JoinEvent(ROOM, "bob", "member"))
    assert replies == [Reply(ROOM, "Hello, member bob", MessageKind.GROUPCHAT)]


async def test_does_not_greet_itself() -> None:
    assert (
        await GreeterPlugin("Holmes").on_join(JoinEvent(ROOM, "Holmes", "member")) == []
    )
