import asyncio
import json
import logging
import os
import sys
from argparse import ArgumentParser
from getpass import getpass
from pathlib import Path
from typing import Any, Dict, FrozenSet, Literal, NamedTuple, Optional, Set, Union

# from slixmpp.clientxmpp import ClientXMPP
# from slixmpp.jid import JID  # pylint: disable=no-name-in-module
# from slixmpp.plugins import register_plugin  # type: ignore[attr-defined]
# from slixmpp.plugins.xep_0045 import XEP_0045  # type: ignore[attr-defined]
# from slixmpp.stanza import Message
# from slixmpp.xmlstream.handler import CoroutineCallback
# from slixmpp.xmlstream.matcher import MatchXPath
import slixmpp

# OMEMO plugin must be imported before session_start so XEP_0384Impl is registered
import holmesbot.omemo  # noqa: F401

log = logging.getLogger(__name__)


class HolmesBot(slixmpp.ClientXMPP):
    def __init__(self, jid, password, room, nick, omemo_data_path=None):
        slixmpp.ClientXMPP.__init__(self, jid, password)

        self.room = room
        self.nick = nick
        self._omemo_data_path = omemo_data_path

        self.add_event_handler("session_start", self.session_start)
        self.add_event_handler("message", self.message)

        # The groupchat_message event is triggered whenever a message
        # stanza is received from any chat room. If you also also
        # register a handler for the 'message' event, MUC messages
        # will be processed by both handlers.
        self.add_event_handler("groupchat_message", self.muc_message)

        # The groupchat_presence event is triggered whenever a
        # presence stanza is received from any chat room, including
        # any presences you send yourself. To limit event handling
        # to a single room, use the events muc::room@server::presence,
        # muc::room@server::got_online, or muc::room@server::got_offline.
        self.add_event_handler("muc::%s::got_online" % self.room, self.muc_online)

        # Here's how to access plugins once you've registered them:
        # self['xep_0030'].add_feature('echo_demo')

        # If you are working with an OpenFire server, you will
        # need to use a different SSL version:
        # import ssl
        # self.ssl_version = ssl.PROTOCOL_SSLv3

    def session_start(self, event):
        self.send_presence()
        self.get_roster()

        # Most get_*/set_* methods from plugins use Iq stanzas, which
        # can generate IqError and IqTimeout exceptions
        #
        # try:
        #     self.get_roster()
        # except IqError as err:
        #     logging.error('There was an error getting the roster')
        #     logging.error(err.iq['error']['condition'])
        #     self.disconnect()
        # except IqTimeout:
        #     logging.error('Server is taking too long to respond')
        #     self.disconnect()
        self.plugin["xep_0045"].join_muc(
            self.room,
            self.nick,
            # If a room password is needed, use:
            # password=the_room_password,
        )

        # Register OMEMO after session start to avoid blocking plugin_init
        if self._omemo_data_path:
            log.info("Registering OMEMO plugin after session start")
            self.register_plugin("xep_0380")  # Explicit Message Encryption
            self.register_plugin(
                "xep_0384",
                {"json_file_path": self._omemo_data_path},
                module=sys.modules["holmesbot.omemo"],
            )  # OMEMO

    async def message(self, msg):
        """Handle all incoming messages, decrypting OMEMO if needed."""
        xep_0384 = self.get("xep_0384")

        # Try to decrypt OMEMO-encrypted messages
        decrypted_msg = msg
        if xep_0384 is not None:
            namespace = xep_0384.is_encrypted(msg)
            if namespace is not None:
                try:
                    decrypted_msg, _devinfo = await xep_0384.decrypt_message(msg)
                    log.info(f"Decrypted OMEMO message from {msg['from']}: {decrypted_msg['body']}")
                except Exception as e:  # pylint: disable=broad-exception-caught
                    log.warning(f"Failed to decrypt OMEMO message: {e}")
                    return

        msg = decrypted_msg

        if msg["type"] in ("chat", "normal"):
            if not msg.get("body"):
                return
            log.info(f"Received DM from {msg['from']}: {msg['body']}")
            msg.reply("Thanks for sending\n%(body)s" % msg).send()
        elif msg["type"] == "groupchat":
            if not msg.get("body"):
                return
            self.muc_message(msg)

    def muc_message(self, msg):
        """
        Process incoming message stanzas from any chat room. Be aware
        that if you also have any handlers for the 'message' event,
        message stanzas may be processed by both handlers, so check
        the 'type' attribute when using a 'message' event handler.

        Whenever the bot's nickname is mentioned, respond to
        the message.

        IMPORTANT: Always check that a message is not from yourself,
                    otherwise you will create an infinite loop responding
                    to your own messages.

        This handler will reply to messages that mention
        the bot's nickname.

        Arguments:
            msg -- The received message stanza. See the documentation
                    for stanza objects and the Message stanza to see
                    how it may be used.
        """
        if msg["mucnick"] != self.nick and self.nick in msg["body"]:
            self.send_message(
                mto=msg["from"].bare,
                mbody="I heard that, %s." % msg["mucnick"],
                mtype="groupchat",
            )

    def muc_online(self, presence):
        """
        Process a presence stanza from a chat room. In this case,
        presences from users that have just come online are
        handled by sending a welcome message that includes
        the user's nickname and role in the room.

        Arguments:
            presence -- The received presence stanza. See the
                        documentation for the Presence stanza
                        to see how else it may be used.
        """
        if presence["muc"]["nick"] != self.nick:
            self.send_message(
                mto=presence["from"].bare,
                mbody="Hello, %s %s"
                % (presence["muc"]["role"], presence["muc"]["nick"]),
                mtype="groupchat",
            )


if __name__ == "__main__":
    # Read JID and password from environment variables
    jid = os.environ.get("XMPP_JID")
    password = os.environ.get("XMPP_PASS")
    room = os.environ.get("XMPP_ROOM")
    nick = os.environ.get("XMPP_NICK")

    # Check if environment variables are set
    if not jid or not password:
        logging.error("XMPP_JID and XMPP_PASS environment variables must be set")
        exit(1)

    if not room or not nick:
        logging.error("XMPP_NICK and XMPP_ROOM environment variables must be set")
        exit(1)

    omemo_data_path = os.environ.get("OMEMO_DATA_PATH", "/app/omemo_keys/keys.json")
    if omemo_data_path:
        omemo_path = Path(omemo_data_path)
        omemo_path.parent.mkdir(parents=True, exist_ok=True)

    logging.basicConfig(level=logging.DEBUG, format="%(levelname)-8s %(message)s")

    xmpp = HolmesBot(jid, password, room, nick, omemo_data_path=omemo_data_path)
    xmpp.register_plugin("xep_0030")  # Service Discovery
    xmpp.register_plugin("xep_0045")  # Multi-User Chat
    xmpp.register_plugin("xep_0199")  # XMPP Ping

    xmpp.connect()
    asyncio.get_event_loop().run_forever()
