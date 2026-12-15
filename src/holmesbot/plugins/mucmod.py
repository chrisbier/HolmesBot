"""MUC moderation plugin: kick, ban, and topic commands for chat rooms."""

import logging
import uuid
from typing import Any

from slixmpp import JID, Iq
from slixmpp.xmlstream import ET

from holmesbot.plugins import Plugin

log = logging.getLogger(__name__)

MUC_USER_NS = "http://jabber.org/protocol/muc#user"
MUC_ADMIN_NS = "http://jabber.org/protocol/muc#admin"


def _make_query(ns: str, inner: str) -> ET.Element:
    """Build a query element from namespace and inner XML."""
    return ET.fromstring(f'<query xmlns="{ns}">{inner}</query>')


class MucModerationPlugin(Plugin):
    """Plugin for MUC moderation (kick, ban, topic).

    The bot must have moderator or admin role in the room.

    Commands:
        kick <nickname> [reason]   — kick a user from the room
        ban <nickname> [reason]   — ban a user from the room
        topic <new topic>          — set the room topic
    """

    description = "MUC moderation: kick, ban, set topic"

    def get_command_prefixes(self) -> list[str]:
        return ["kick", "ban", "topic"]

    async def handle_command(self, bot: Any, msg: dict[str, object], args: str) -> str | None:
        body = str(msg.get("body", "")).strip()
        parts = body.split(None, 1)

        if len(parts) < 2:
            return self._usage(parts[0] if parts else "mod")

        command = parts[0].lower()
        target_args = parts[1].strip()

        if not bot.room:
            return "Error: Not in a MUC room."

        nick_parts = target_args.split(None, 1)
        target_nick = nick_parts[0].strip()
        reason = nick_parts[1].strip() if len(nick_parts) > 1 else ""

        if not target_nick and command != "topic":
            return self._usage(command)

        if command == "kick":
            return await self._kick(bot, target_nick, reason)
        elif command == "ban":
            return await self._ban(bot, target_nick, reason)
        elif command == "topic":
            return await self._set_topic(bot, target_args)
        return self._usage(command)

    def _usage(self, cmd: str) -> str:
        return (
            f"Usage: {cmd} <nickname> [reason]\n"
            "  kick <nick> [reason]  — kick from room\n"
            "  ban <nick> [reason]   — ban from room\n"
            "  topic <text>          — set room topic"
        )

    async def _kick(self, bot: Any, nick: str, reason: str) -> str:
        """Kick a user from the MUC room."""
        occupant_jid = f"{nick}@{bot.room}"
        inner = f'<kick jid="{occupant_jid}">'
        if reason:
            inner += f"<reason>{reason}</reason>"
        inner += "</kick>"

        iq = Iq()  # type: ignore[no-untyped-call]
        iq["to"] = JID(bot.room)
        iq["type"] = "set"
        iq["id"] = f"kick-{uuid.uuid4().hex[:8]}"
        iq["query"] = _make_query(MUC_USER_NS, inner)

        try:
            await bot.send(iq)
            log.info("Kicked %s from %s", nick, bot.room)
            msg = f"Kicked {nick}"
            if reason:
                msg += f" ({reason})"
            return msg
        except Exception as e:
            log.exception("Kick failed")
            return f"Kick failed: {e}"

    async def _ban(self, bot: Any, nick: str, reason: str) -> str:
        """Ban a user from the MUC room."""
        inner = f'<ban jid="{nick}">'
        if reason:
            inner += f"<reason>{reason}</reason>"
        inner += "</ban>"

        iq = Iq()  # type: ignore[no-untyped-call]
        iq["to"] = JID(bot.room)
        iq["type"] = "set"
        iq["id"] = f"ban-{uuid.uuid4().hex[:8]}"
        iq["query"] = _make_query(MUC_ADMIN_NS, inner)

        try:
            await bot.send(iq)
            log.info("Banned %s from %s", nick, bot.room)
            msg = f"Banned {nick}"
            if reason:
                msg += f" ({reason})"
            return msg
        except Exception as e:
            log.exception("Ban failed")
            return f"Ban failed: {e}"

    async def _set_topic(self, bot: Any, topic: str) -> str:
        """Set the MUC room topic."""
        if not topic:
            return "Usage: topic <new topic text>"

        inner = f"<subject>{topic}</subject>"

        iq = Iq()  # type: ignore[no-untyped-call]
        iq["to"] = JID(bot.room)
        iq["type"] = "set"
        iq["id"] = f"topic-{uuid.uuid4().hex[:8]}"
        iq["query"] = _make_query(MUC_USER_NS, inner)

        try:
            await bot.send(iq)
            log.info("Set topic in %s: %.50s", bot.room, topic)
            return f"Topic set: {topic}"
        except Exception as e:
            log.exception("Set topic failed")
            return f"Set topic failed: {e}"
