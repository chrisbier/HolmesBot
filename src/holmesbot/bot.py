"""The slixmpp adapter. This is the only module that talks to slixmpp.

It converts stanzas into the plain types from ``holmesbot.models``, hands
them to the plugins, and sends whatever replies come back.
"""

import logging
from collections.abc import Sequence

import slixmpp
from slixmpp import JID
from slixmpp.exceptions import IqError, IqTimeout
from slixmpp.stanza import Message, Presence

from holmesbot.config import Settings
from holmesbot.models import IncomingMessage, JoinEvent, MessageKind, Reply
from holmesbot.plugins.base import Plugin

log = logging.getLogger(__name__)


class HolmesBot(slixmpp.ClientXMPP):
    """An XMPP client that joins one MUC room and dispatches events to plugins.

    Args:
        settings: Validated runtime configuration.
        plugins: Feature plugins, called in order for every event.
    """

    def __init__(self, settings: Settings, plugins: Sequence[Plugin]) -> None:
        super().__init__(settings.jid, settings.password)
        self.room = settings.room
        self.nick = settings.nick
        self._plugins = tuple(plugins)

        self.register_plugin("xep_0030")  # Service Discovery
        self.register_plugin("xep_0045")  # Multi-User Chat
        self.register_plugin("xep_0199")  # XMPP Ping

        self.add_event_handler("session_start", self._on_session_start)
        self.add_event_handler("message", self._on_message)
        self.add_event_handler("groupchat_message", self._on_groupchat_message)
        # Limit join events to our room; the event name embeds the room JID.
        self.add_event_handler(f"muc::{self.room}::got_online", self._on_muc_online)

    # -- slixmpp event handlers: stanza -> model --------------------------

    async def _on_session_start(self, event: object) -> None:
        self.send_presence()
        try:
            await self.get_roster()
        except (IqError, IqTimeout):
            # The roster is not needed to chat; carry on and join the room.
            log.exception("Could not fetch roster")
        self.plugin["xep_0045"].join_muc(JID(self.room), self.nick)

    async def _on_message(self, msg: Message) -> None:
        """Handle one-to-one messages (MUC messages arrive separately)."""
        if msg["type"] not in ("chat", "normal") or not msg["body"]:
            return  # e.g. chat-state notifications carry no body
        await self.dispatch_message(
            IncomingMessage(MessageKind.CHAT, str(msg["from"]), msg["body"])
        )

    async def _on_groupchat_message(self, msg: Message) -> None:
        # Never react to our own messages, or we could reply to ourselves forever.
        if msg["mucnick"] == self.nick or not msg["body"]:
            return
        await self.dispatch_message(
            IncomingMessage(
                MessageKind.GROUPCHAT,
                msg["from"].bare,
                msg["body"],
                nick=msg["mucnick"],
            )
        )

    async def _on_muc_online(self, presence: Presence) -> None:
        nick = presence["muc"]["nick"]
        if nick == self.nick:
            return
        await self.dispatch_join(
            JoinEvent(presence["from"].bare, nick, presence["muc"]["role"])
        )

    # -- dispatch: model -> plugins -> replies -----------------------------

    async def dispatch_message(self, msg: IncomingMessage) -> None:
        """Offer ``msg`` to every plugin and send the replies."""
        for plugin in self._plugins:
            try:
                replies = await plugin.on_message(msg)
            except Exception:
                # One broken plugin must not take the others (or the bot) down.
                log.exception("Plugin %s failed in on_message", type(plugin).__name__)
                continue
            self._send_all(replies)

    async def dispatch_join(self, event: JoinEvent) -> None:
        """Offer ``event`` to every plugin and send the replies."""
        for plugin in self._plugins:
            try:
                replies = await plugin.on_join(event)
            except Exception:
                log.exception("Plugin %s failed in on_join", type(plugin).__name__)
                continue
            self._send_all(replies)

    def _send_all(self, replies: Sequence[Reply]) -> None:
        for reply in replies:
            self.send_message(
                mto=JID(reply.to), mbody=reply.body, mtype=reply.kind.value
            )
