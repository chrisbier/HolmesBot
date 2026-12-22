import asyncio
import logging
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Literal

# from slixmpp.clientxmpp import ClientXMPP
# from slixmpp.jid import JID  # pylint: disable=no-name-in-module
# from slixmpp.plugins import register_plugin  # type: ignore[attr-defined]
# from slixmpp.plugins.xep_0045 import XEP_0045  # type: ignore[attr-defined]
# from slixmpp.stanza import Message
# from slixmpp.xmlstream.handler import CoroutineCallback
# from slixmpp.xmlstream.matcher import MatchXPath
import slixmpp
from slixmpp.jid import JID  # pylint: disable=no-name-in-module

# Legacy OMEMO (eu.siacs.conversations.axolotl) namespace, per XEP-0384.
# slixmpp_omemo currently only produces legacy OMEMO elements for outgoing
# messages (no XEP-0420 SCE support yet), so EME metadata is set for it.
OMEMO_LEGACY_NS = "eu.siacs.conversations.axolotl"

# Chat state notifications (XEP-0085) namespace. Used for the "typing…"
# indicator shown while the bot is composing a reply.
CHATSTATES_NS = "urn:xmpp:chatstates"

# Valid XEP-0085 chat states.
_CHAT_STATES = ("composing", "paused", "active", "gone", "closed", "inactive")

# OMEMO plugin must be imported before session_start so XEP_0384Impl is registered
import holmesbot.omemo  # noqa: F401, E402

# Load command plugins
from holmesbot.plugins.calendar import CalendarPlugin  # noqa: E402
from holmesbot.plugins.forgejo import ForgejoPlugin  # noqa: E402
from holmesbot.plugins.help import HelpPlugin  # noqa: E402
from holmesbot.plugins.homeassistant import HomeAssistantPlugin  # noqa: E402
from holmesbot.plugins.llm import LLMPlugin  # noqa: E402
from holmesbot.plugins.mucmod import MucModerationPlugin  # noqa: E402
from holmesbot.plugins.ntfy import NtfyPlugin  # noqa: E402
from holmesbot.plugins.remind import RemindPlugin  # noqa: E402
from holmesbot.plugins.search import SearchPlugin  # noqa: E402
from holmesbot.plugins.stats import StatsPlugin  # noqa: E402
from holmesbot.plugins.status import StatusPlugin  # noqa: E402
from holmesbot.plugins.weather import WeatherPlugin  # noqa: E402
from holmesbot.reminders import ReminderStore, run_reminder_checker  # noqa: E402
from holmesbot.stats import StatsStore  # noqa: E402

log = logging.getLogger(__name__)


class HolmesBot(slixmpp.ClientXMPP):
    def __init__(
        self,
        jid: str,
        password: str,
        room: str,
        nick: str,
        omemo_data_path: str | None = None,
        admin_jids: frozenset[str] | None = None,
    ) -> None:
        slixmpp.ClientXMPP.__init__(self, jid, password)

        self.room = room
        self.nick = nick
        self._omemo_data_path = omemo_data_path
        self._admin_jids = admin_jids  # None = no restriction
        self._plugins: list[Any] = []
        self._rate_limits: dict[str, list[float]] = {}

        self._register_plugins()
        self._public_commands = self._parse_public_commands()
        # MUC occupant map for identity resolution: room bare JID (lowercase)
        # -> {nick (lowercase) -> real bare JID (lowercase)}. Populated from
        # MUC presence so access control can act on the user, not the room.
        self._muc_occupants: dict[str, dict[str, str]] = {}

        self.add_event_handler("session_start", self.session_start)
        self.add_event_handler("message", self.message)

        # MUC messages are handled in the 'message' event handler (see message());
        # registering a separate 'groupchat_message' handler as well would process
        # MUC messages twice and cause double replies.

        # The groupchat_presence event is triggered whenever a
        # presence stanza is received from any chat room, including
        # any presences you send yourself. To limit event handling
        # to a single room, use the events muc::room@server::presence,
        # muc::room@server::got_online, or muc::room@server::got_offline.
        self.add_event_handler(f"muc::{self.room}::got_online", self.muc_online)
        # Presence tracking: map occupants to their real JIDs so MUC access
        # control checks the user, not the room.
        self.add_event_handler(f"muc::{self.room}::presence", self.muc_presence)
        self.add_event_handler(f"muc::{self.room}::got_offline", self.muc_offline)

        # Here's how to access plugins once you've registered them:
        # self['xep_0030'].add_feature('echo_demo')

        # If you are working with an OpenFire server, you will
        # need to use a different SSL version:
        # import ssl
        # self.ssl_version = ssl.PROTOCOL_SSLv3

    def session_start(self, event: Any) -> None:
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
            JID(self.room),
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

        # Start reminder checker background task
        self._reminder_stop = asyncio.Event()

        async def _send_reminder(jid: str, message: str) -> None:
            await self.send_reply(JID(jid), "chat", message)

        asyncio.create_task(
            run_reminder_checker(self._reminder_store, _send_reminder, self._reminder_stop)
        )
        log.info("Reminder checker started")

    async def send_reply(
        self, mto: JID, mtype: Literal["chat", "normal", "groupchat"], body: str
    ) -> None:
        """Send a reply, OMEMO-encrypted when possible, plaintext otherwise.

        For groupchat (MUC) messages the reply is encrypted for every occupant
        of the room; occupants without OMEMO get the plaintext fallback body
        inside the same stanza.

        Messages longer than 2000 characters are split into multiple messages
        at paragraph, then newline, then word boundaries.
        """
        for chunk in self._split_message(body):
            await self._send_single(mto, mtype, chunk)

    def set_typing(
        self,
        mto: JID,
        mtype: Literal["chat", "normal", "groupchat"],
        state: str,
    ) -> None:
        """Send an XEP-0085 chat-state notification (the "typing…" indicator).

        Clients show a live "is typing…" status while the state is
        ``composing``, and clear it when ``active`` (or when they receive a
        regular message from the bot). Chat states carry no body, so they are
        never OMEMO-encrypted; they are sent as a plain message stanza.

        This is what lets a user tell that the bot is still working on a slow
        reply instead of looking hung. Unknown states are ignored.
        """
        if state not in _CHAT_STATES:
            log.warning("Ignoring invalid chat state: %r", state)
            return
        msg = self.make_message(mto=mto, mtype=mtype)
        msg.set_from(self.boundjid)
        msg.appendxml(ET.Element(f"{{{CHATSTATES_NS}}}{state}"))
        msg.send()

    async def _send_single(
        self, mto: JID, mtype: Literal["chat", "normal", "groupchat"], body: str
    ) -> None:
        """Send a single message chunk (already within size limit)."""
        xep_0384 = self.get("xep_0384")
        if xep_0384 is not None:
            try:
                reply = self.make_message(mto=mto, mtype=mtype)
                reply["body"] = body
                reply.set_from(self.boundjid)

                encrypt_for: set[JID] = {mto}
                if mtype == "groupchat":
                    xep_0045 = self.get("xep_0045")
                    if xep_0045 is not None:
                        occupants: set[JID] = set()
                        for nick in xep_0045.get_roster(mto):
                            real = xep_0045.get_jid_property(mto, nick, "jid")
                            if real:
                                occupants.add(JID(real))
                        if occupants:
                            encrypt_for = occupants

                encrypted, errors = await xep_0384.encrypt_message(reply, encrypt_for)
                if encrypted is None:
                    log.warning("OMEMO produced nothing to send; falling back to plaintext")
                    self.send_message(mto=mto, mbody=body, mtype=mtype)
                    return
                if errors:
                    log.info(f"OMEMO encryption warnings: {errors}")
                # Only send as encrypted if an OMEMO payload was actually
                # produced (e.g. no recipient with OMEMO => plaintext fallback)
                if encrypted.xml.findall(f"{{{OMEMO_LEGACY_NS}}}encrypted"):
                    xep_0380 = self.get("xep_0380")
                    if xep_0380 is not None:
                        encrypted["eme"]["namespace"] = OMEMO_LEGACY_NS
                        encrypted["eme"]["name"] = xep_0380.mechanisms.get(OMEMO_LEGACY_NS, "OMEMO")
                    log.info(f"Sending OMEMO-encrypted {mtype} message to {mto}")
                    encrypted.send()
                    return
                log.warning("No OMEMO payload produced; sending plaintext")
            except Exception:  # pylint: disable=broad-exception-caught
                log.exception("OMEMO encryption failed; falling back to plaintext")
        self.send_message(mto=mto, mbody=body, mtype=mtype)

    async def message(self, msg: Any) -> None:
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

        # Ignore the bot's own messages (MUC reflections). Without this, the
        # bot re-processes its own replies: a forecast answer starts with
        # "Weather ...", matches the weather command prefix again, and the
        # resulting failure replies re-trigger forever (self-reply loop).
        if msg["type"] == "groupchat" and msg.get("mucnick") == self.nick:
            return

        # Ignore MUC history messages (XEP-0203 delayed delivery). When the
        # bot joins a room, the server replays recent history with a <delay>
        # element. Processing these as new messages would cause the bot to
        # respond to old messages or trigger commands from history.
        if msg["type"] == "groupchat":
            if msg.xml.find("{urn:xmpp:delay}delay") is not None:
                log.debug("Ignoring MUC history message from %s", msg["from"])
                return

        if msg["type"] in ("chat", "normal"):
            if not msg.get("body"):
                return
            log.info(f"Received DM from {msg['from']}: {msg['body']}")
            # Try plugin dispatch first; if nothing matched, point the sender
            # at the help command.
            handled = await self._dispatch_plugins(msg)
            if not handled:
                await self.send_reply(
                    JID(msg["from"].bare),
                    "chat",
                    "I'm a command bot — try `help` to see what I can do.",
                )

        elif msg["type"] == "groupchat":
            if not msg.get("body"):
                return
            # Try plugin dispatch first (handles nick-mention commands)
            handled = await self._dispatch_plugins(msg)
            if handled:
                return
            # Fall back to old behavior: respond to nick mentions
            if self.nick in msg["body"]:
                await self.muc_message(msg)

    async def muc_message(self, msg: Any) -> None:
        """
        Process incoming message stanzas from a chat room and respond to
        nick mentions.

        IMPORTANT: Always check that a message is not from yourself,
                    otherwise you will create an infinite loop responding
                    to your own messages.

        Arguments:
            msg -- The received message stanza.
        """
        if msg["mucnick"] != self.nick and self.nick in msg["body"]:
            await self.send_reply(
                JID(msg["from"].bare),
                "groupchat",
                f"I heard that, {msg['mucnick']}.",
            )

    def muc_online(self, presence: Any) -> None:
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
            asyncio.create_task(
                self.send_reply(
                    JID(presence["from"].bare),
                    "groupchat",
                    f"Hello, {presence['muc']['role']} {presence['muc']['nick']}",
                )
            )

    def muc_presence(self, presence: Any) -> None:
        """Track an MUC occupant's real JID from a presence stanza.

        MUC messages are addressed from the room JID (room@muc/nick), so
        access control resolves the occupant's real JID from presence. The
        MUC includes it in the presence <item> element when it shares real
        JIDs (most servers do); when it doesn't, no mapping is kept and the
        occupant is treated as unknown (see _resolve_sender_bare).
        """
        try:
            nick = presence["muc"]["nick"]
            room = presence["muc"]["room"]
            real_jid = presence["muc"]["jid"]
        except (KeyError, TypeError, AttributeError):
            return
        if not nick or not room:
            return
        occupants = self._muc_occupants.setdefault(str(room).lower(), {})
        nick_key = str(nick).lower()
        bare = getattr(real_jid, "bare", None)
        if bare:
            occupants[nick_key] = str(bare).lower()
        else:
            # Real JID hidden by the MUC: drop any stale mapping.
            occupants.pop(nick_key, None)

    def muc_offline(self, presence: Any) -> None:
        """Forget an occupant when they leave the room."""
        try:
            nick = presence["muc"]["nick"]
            room = presence["muc"]["room"]
        except (KeyError, TypeError, AttributeError):
            return
        if nick and room:
            self._muc_occupants.get(str(room).lower(), {}).pop(str(nick).lower(), None)

    def _register_plugins(self) -> None:
        """Instantiate and register all command plugins."""
        self._plugins.append(WeatherPlugin())
        self._plugins.append(CalendarPlugin())
        self._plugins.append(LLMPlugin())
        self._plugins.append(HomeAssistantPlugin())
        self._plugins.append(ForgejoPlugin())
        self._reminder_store = ReminderStore()
        self._plugins.append(RemindPlugin(store=self._reminder_store))
        self._plugins.append(HelpPlugin())
        self._plugins.append(StatusPlugin())
        self._plugins.append(SearchPlugin())
        self._plugins.append(NtfyPlugin())
        self._plugins.append(MucModerationPlugin())
        self._stats_store = StatsStore()
        self._plugins.append(StatsPlugin(store=self._stats_store))

    def _check_rate_limit(self, jid: str) -> bool:
        """Check if a user is within the rate limit. Returns False if exceeded."""
        import time as _time

        max_cmds = int(os.environ.get("RATE_LIMIT_MAX", "5"))
        window = int(os.environ.get("RATE_LIMIT_WINDOW", "10"))

        now = _time.time()
        jid_lower = jid.lower()
        timestamps = self._rate_limits.get(jid_lower, [])
        # Remove timestamps outside the window
        self._rate_limits[jid_lower] = [t for t in timestamps if now - t < window]
        if len(self._rate_limits[jid_lower]) >= max_cmds:
            log.warning("Rate limit exceeded for %s", jid_lower)
            return False
        self._rate_limits[jid_lower].append(now)
        return True

    @staticmethod
    def _strip_nick(body: str, nick: str) -> str | None:
        """Check if body starts with @nick and return the rest.

        Returns None if the nick was not found.
        """
        prefix = f"@{nick}"
        if body.lower().startswith(prefix.lower()):
            return body[len(prefix) :].strip()
        return None

    @staticmethod
    def _split_message(body: str, max_len: int = 2000) -> list[str]:
        """Split a message into chunks of at most max_len characters.

        Prefers breaking at paragraph boundaries (\\n\\n), then newlines,
        then word boundaries. Short messages return a single-element list.
        """
        if not body:
            return []
        if len(body) <= max_len:
            return [body]

        chunks: list[str] = []
        remaining = body

        while len(remaining) > max_len:
            # Try paragraph break first
            cut = remaining.find("\n\n", max_len // 2, max_len)
            if cut != -1:
                chunks.append(remaining[:cut].rstrip())
                remaining = remaining[cut + 2 :].lstrip()
                continue
            # Try single newline
            cut = remaining.find("\n", max_len // 2, max_len)
            if cut != -1:
                chunks.append(remaining[:cut].rstrip())
                remaining = remaining[cut + 1 :].lstrip()
                continue
            # Try word boundary
            cut = remaining.rfind(" ", max_len // 2, max_len)
            if cut != -1:
                chunks.append(remaining[:cut].rstrip())
                remaining = remaining[cut + 1 :].lstrip()
                continue
            # Hard cut (no good boundary found)
            chunks.append(remaining[:max_len])
            remaining = remaining[max_len:]

        if remaining:
            chunks.append(remaining)

        return [c for c in chunks if c]

    @staticmethod
    def _parse_public_commands() -> frozenset[str]:
        """Parse PUBLIC_COMMANDS: comma-separated command prefixes to expose publicly.

        Commands with these prefixes stay usable by any JID even when
        ADMIN_JIDS is set (e.g. ``PUBLIC_COMMANDS=chat,remind,stats``).
        """
        raw = os.environ.get("PUBLIC_COMMANDS", "")
        return frozenset(p.strip().lower() for p in raw.split(",") if p.strip())

    def _plugin_is_public(self, plugin: Any) -> bool:
        """Whether a plugin's commands are usable by non-admin senders.

        True if the plugin sets ``public = True``, or if any of its command
        prefixes is listed in PUBLIC_COMMANDS.
        """
        if plugin.public:
            return True
        return any(p.lower() in self._public_commands for p in plugin.get_command_prefixes())

    def _resolve_sender_bare(self, msg: Any) -> str:
        """Resolve the sender's real bare JID (lowercase).

        In DMs, msg["from"] is the user's JID. In MUC, msg["from"] is the
        room (room@muc/nick); the occupant's real JID is looked up from the
        presence-tracked occupants map. Falls back to the room's bare JID
        when the occupant is unknown (presence not seen yet, or the MUC
        does not share real JIDs), which keeps access checks fail-closed.
        """
        if msg.get("type") != "groupchat":
            return str(msg["from"].bare).lower()
        room = str(msg["from"].bare).lower()
        nick = msg.get("mucnick")
        if not nick:
            resource = msg["from"].resource
            nick = resource if isinstance(resource, str) and resource else None
        if nick:
            return self._muc_occupants.get(room, {}).get(str(nick).lower(), room)
        return room

    async def _dispatch_plugins(self, msg: dict[str, Any]) -> bool:
        """Try to match message body against registered plugins.

        Returns True if a plugin handled the message.
        """
        body = msg["body"]
        # Resolve the sender's real JID: in MUC this maps the room occupant
        # to their user JID (access control must check the user, not the room)
        sender_bare = self._resolve_sender_bare(msg)
        # For MUC, try to strip nick mention first
        if msg["type"] == "groupchat":
            stripped = self._strip_nick(body, self.nick)
            if stripped is not None:
                body = stripped

        for plugin in self._plugins:
            for prefix in plugin.get_command_prefixes():
                p = prefix.lower()
                # Require a word boundary after the prefix so that e.g. "w"
                # only matches "w <args>" or "w" alone, not "weather" or "what"
                if body.lower().startswith(p) and (len(body) == len(p) or body[len(p)] in " \t\n"):
                    args = body[len(prefix) :].strip()

                    # Rate limiting: per-user command cooldown
                    if not self._check_rate_limit(sender_bare):
                        await self.send_reply(
                            JID(msg["from"].bare),
                            msg["type"],
                            "Slow down. Please wait a moment between commands.",
                        )
                        return True

                    # DM-only plugin check: reject in MUC
                    if plugin.dm_only and msg["type"] == "groupchat":
                        log.info(
                            "Plugin '%s' is DM-only; rejected in MUC",
                            plugin.__class__.__name__,
                        )
                        await self.send_reply(
                            JID(msg["from"].bare),
                            msg["type"],
                            "This command can only be used in private chat.",
                        )
                        return True

                    # Admin access control: non-public plugins are restricted
                    # to ADMIN_JIDS members. If no whitelist is configured,
                    # allow everyone.
                    if self._admin_jids:
                        is_public = self._plugin_is_public(plugin)
                        if sender_bare not in self._admin_jids and not is_public:
                            log.warning(
                                "Plugin '%s' rejected: %s not in ADMIN_JIDS",
                                plugin.__class__.__name__,
                                sender_bare,
                            )
                            await self.send_reply(
                                JID(msg["from"].bare), msg["type"], "Not authorized."
                            )
                            return True

                    # Per-plugin access control
                    if plugin.allowed_jids:
                        if sender_bare not in plugin.allowed_jids:
                            log.warning(
                                "Plugin '%s' rejected: %s not in plugin allowed_jids",
                                plugin.__class__.__name__,
                                sender_bare,
                            )
                            await self.send_reply(
                                JID(msg["from"].bare), msg["type"], "Not authorized."
                            )
                            return True

                    log.info(
                        "Plugin '%s' matched command '%s' with args '%s'",
                        plugin.__class__.__name__,
                        prefix,
                        args,
                    )
                    # Record usage stat
                    self._stats_store.record(prefix)
                    try:
                        result = await plugin.handle_command(self, msg, args)
                    except Exception:  # pylint: disable=broad-exception-caught
                        log.exception("Plugin %s raised exception", plugin.__class__.__name__)
                        result = "The plugin encountered an error."
                    if result:
                        await self.send_reply(JID(msg["from"].bare), msg["type"], result)
                    return True
        return False


class _JsonFormatter(logging.Formatter):
    """Format log records as JSON lines."""

    def format(self, record: logging.LogRecord) -> str:
        import json

        entry: dict[str, object] = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if record.exc_info:
            entry["exc"] = self.formatException(record.exc_info)
        return json.dumps(entry)


def _configure_logging() -> None:
    """Configure logging based on LOG_LEVEL and LOG_FORMAT env vars."""
    level_name = os.environ.get("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    log_format = os.environ.get("LOG_FORMAT", "text").lower()

    if log_format == "json":
        handler = logging.StreamHandler()
        handler.setFormatter(_JsonFormatter())
        logging.basicConfig(level=level, handlers=[handler])
    else:
        logging.basicConfig(level=level, format="%(levelname)-8s %(message)s")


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

    # Parse admin JID whitelist (comma-separated bare JIDs)
    admin_jids_raw = os.environ.get("ADMIN_JIDS", "")
    admin_jids = (
        frozenset(jid.strip().lower() for jid in admin_jids_raw.split(",") if jid.strip()) or None
    )
    if admin_jids:
        logging.info("Admin JID whitelist active: %s", ", ".join(sorted(admin_jids)))

    _configure_logging()

    xmpp = HolmesBot(
        jid,
        password,
        room,
        nick,
        omemo_data_path=omemo_data_path,
        admin_jids=admin_jids,
    )
    xmpp.register_plugin("xep_0030")  # Service Discovery
    xmpp.register_plugin("xep_0045")  # Multi-User Chat
    xmpp.register_plugin("xep_0199")  # XMPP Ping

    xmpp.connect()
    asyncio.get_event_loop().run_forever()
