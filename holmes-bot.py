#!/usr/bin/env python3
#
"""
Original source Slixmpp Boiler Plate EchoBot + MUC example

https://pypi.org/project/slixmpp/#description
"""

import asyncio
import logging
import os

from slixmpp import ClientXMPP
from slixmpp.exceptions import IqError, IqTimeout


class HolmesBot(ClientXMPP):
    def __init__(self, jid, password, room, nick):
        ClientXMPP.__init__(self, jid, password)

        self.room = room
        self.nick = nick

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
        self.add_event_handler("muc::%s::got_online" % self.room,

        # If you wanted more functionality, here's how to register plugins:
        # self.register_plugin('xep_0030') # Service Discovery
        self.register_plugin("xep_0199")  # XMPP Ping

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

    def message(self, msg):
        if msg["type"] in ("chat", "normal"):
            msg.reply("Thanks for sending\n%(body)s" % msg).send()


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

    logging.basicConfig(level=logging.INFO, format="%(levelname)-8s %(message)s")

    xmpp = HolmesBot(jid, password, room, nick)
    xmpp.connect()
    asyncio.get_event_loop().run_forever()
