"""Plain data types shared between the XMPP adapter and plugins.

Nothing in this module (or in ``holmesbot.plugins``) may import slixmpp.
Keeping plugins free of XMPP library types is what makes them trivially
unit-testable: tests just build these dataclasses and inspect the replies.
"""

import re
from dataclasses import dataclass
from enum import Enum


class MessageKind(Enum):
    """The kind of conversation a message belongs to.

    The enum values are the XMPP ``type`` attribute used when sending.
    """

    CHAT = "chat"
    GROUPCHAT = "groupchat"


@dataclass(frozen=True, slots=True)
class IncomingMessage:
    """A message received by the bot.

    Attributes:
        kind: Whether this is a one-to-one chat or a MUC (group chat) message.
        sender: Address to reply to. For ``CHAT`` this is the sender's full
            JID; for ``GROUPCHAT`` it is the room's bare JID.
        body: The message text (never empty; the adapter drops empty bodies).
        nick: Sender's nickname in the room. Only set for ``GROUPCHAT``.
    """

    kind: MessageKind
    sender: str
    body: str
    nick: str | None = None


@dataclass(frozen=True, slots=True)
class JoinEvent:
    """Someone came online in a MUC room the bot has joined.

    Attributes:
        room: Bare JID of the room.
        nick: The nickname of the participant that joined.
        role: The participant's MUC role (e.g. ``"participant"``).
    """

    room: str
    nick: str
    role: str


@dataclass(frozen=True, slots=True)
class Reply:
    """A message the bot wants to send.

    Attributes:
        to: Destination address (full JID for chat, room bare JID for MUC).
        body: Message text.
        kind: Whether to send as a one-to-one chat or a group chat message.
    """

    to: str
    body: str
    kind: MessageKind


def mentions(nick: str, body: str) -> bool:
    """Return True if ``body`` mentions ``nick`` as a whole word.

    The match is case-insensitive and does not fire on partial words, so the
    nick ``bot`` matches "hey Bot!" but not "robot".
    """
    pattern = rf"(?<!\w){re.escape(nick)}(?!\w)"
    return re.search(pattern, body, flags=re.IGNORECASE) is not None
