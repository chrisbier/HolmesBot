"""Tests for MUC identity resolution (TODO #2 and #3 in Known Issues).

In a MUC, msg["from"] is the room JID (room@muc/nick), so access control
must resolve the occupant's real JID from presence. Unknown occupants are
treated as non-admin (fail-closed), and rate limiting is per real JID.
"""

from unittest.mock import MagicMock

import pytest
from slixmpp import JID
from test_admin_access import MockStanza, _make_bot
from test_public_commands import _add_plugin

ROOM = "room@muc.test"


def _make_muc_msg(body: str, nick: str, room: str = ROOM) -> MockStanza:
    """A groupchat message from a room occupant (real slixmpp JID)."""
    return MockStanza(
        {
            "type": "groupchat",
            "body": body,
            "from": JID(f"{room}/{nick}"),
            "mucnick": nick,
        }
    )


class _MucElement:
    """Mimics presence['muc'] item access (nick, room, jid)."""

    def __init__(self, nick: str, room: str, jid: JID):
        self._v = {"nick": nick, "room": room, "jid": jid}

    def __getitem__(self, key: str):
        return self._v[key]


class _FakePresence:
    """Mimics a MUC presence stanza (presence['muc'])."""

    def __init__(self, nick: str, room: str, jid: JID):
        self._muc = _MucElement(nick, room, jid)

    def __getitem__(self, key: str):
        if key == "muc":
            return self._muc
        raise KeyError(key)


def _bot_with_occupants(occupants: dict[str, str]):
    """Bot with ADMIN_JIDS set and a pre-populated occupants map."""
    bot = _make_bot(admin_jids=frozenset({"admin@example.com"}))
    bot._muc_occupants = {ROOM.lower(): {n.lower(): j for n, j in occupants.items()}}
    return bot


class TestResolveSenderBare:
    """Unit tests for the JID resolver."""

    def test_dm_returns_user_bare(self):
        bot = _make_bot(admin_jids=None)
        msg = MockStanza({"type": "chat", "body": "hi", "from": "user@Example.com"})
        assert bot._resolve_sender_bare(msg) == "user@example.com"

    def test_muc_known_occupant_returns_real_jid(self):
        bot = _bot_with_occupants({"chris": "admin@example.com"})
        msg = _make_muc_msg("@TestBot help", "chris")
        assert bot._resolve_sender_bare(msg) == "admin@example.com"

    def test_muc_unknown_occupant_falls_back_to_room(self):
        bot = _bot_with_occupants({})
        msg = _make_muc_msg("@TestBot help", "ghost")
        assert bot._resolve_sender_bare(msg) == ROOM.lower()

    def test_muc_nick_case_insensitive(self):
        bot = _bot_with_occupants({"chris": "admin@example.com"})
        msg = _make_muc_msg("@TestBot help", "Chris")
        assert bot._resolve_sender_bare(msg) == "admin@example.com"

    def test_muc_without_mucnick_uses_resource(self):
        bot = _bot_with_occupants({"chris": "admin@example.com"})
        msg = MockStanza(
            {"type": "groupchat", "body": "@TestBot help", "from": JID(f"{ROOM}/chris")}
        )
        assert bot._resolve_sender_bare(msg) == "admin@example.com"


class TestPresenceTracking:
    """Presence handlers maintain the occupants map."""

    def test_presence_adds_occupant(self):
        bot = _make_bot(admin_jids=None)
        bot.muc_presence(_FakePresence("alice", ROOM, JID("alice@example.com")))
        assert bot._muc_occupants[ROOM.lower()] == {"alice": "alice@example.com"}

    def test_presence_hidden_jid_keeps_no_mapping(self):
        bot = _make_bot(admin_jids=None)
        bot.muc_presence(_FakePresence("alice", ROOM, JID("")))
        assert ROOM.lower() not in bot._muc_occupants or not bot._muc_occupants[ROOM.lower()]

    def test_presence_hidden_jid_drops_stale_mapping(self):
        bot = _make_bot(admin_jids=None)
        bot.muc_presence(_FakePresence("alice", ROOM, JID("alice@example.com")))
        bot.muc_presence(_FakePresence("alice", ROOM, JID("")))
        assert bot._muc_occupants.get(ROOM.lower(), {}) == {}

    def test_offline_removes_occupant(self):
        bot = _make_bot(admin_jids=None)
        bot.muc_presence(_FakePresence("alice", ROOM, JID("alice@example.com")))
        bot.muc_offline(_FakePresence("alice", ROOM, JID("alice@example.com")))
        assert bot._muc_occupants.get(ROOM.lower(), {}) == {}

    def test_presence_without_muc_element_is_ignored(self):
        bot = _make_bot(admin_jids=None)
        bot.muc_presence(MagicMock(spec=["get"]))  # no ['muc'] support
        assert bot._muc_occupants == {}


class TestMucDispatch:
    """The actual bug: admin commands in MUC must check the user, not the room."""

    @pytest.mark.asyncio
    async def test_admin_in_muc_can_run_admin_only_command(self):
        bot = _bot_with_occupants({"chris": "admin@example.com"})
        plugin = _add_plugin(bot, public=False, prefixes=("forgejo",))
        msg = _make_muc_msg("@TestBot forgejo prs", "chris")
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_called_once()

    @pytest.mark.asyncio
    async def test_non_admin_in_muc_is_rejected(self):
        bot = _bot_with_occupants({"alice": "alice@example.com"})
        plugin = _add_plugin(bot, public=False, prefixes=("forgejo",))
        msg = _make_muc_msg("@TestBot forgejo prs", "alice")
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_not_called()
        assert bot.send_reply.call_args[0][2] == "Not authorized."

    @pytest.mark.asyncio
    async def test_unknown_occupant_is_rejected_fail_closed(self):
        """No presence seen (or JID hidden): treated as non-admin."""
        bot = _bot_with_occupants({})
        plugin = _add_plugin(bot, public=False, prefixes=("forgejo",))
        msg = _make_muc_msg("@TestBot forgejo prs", "ghost")
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_not_called()
        assert bot.send_reply.call_args[0][2] == "Not authorized."

    @pytest.mark.asyncio
    async def test_public_command_in_muc_needs_no_presence(self):
        bot = _bot_with_occupants({})
        plugin = _add_plugin(bot, public=True)
        msg = _make_muc_msg("@TestBot help", "anyone")
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_called_once()

    @pytest.mark.asyncio
    async def test_rate_limit_is_per_real_jid_not_per_room(self, monkeypatch):
        """TODO #2: occupants in the same room have independent buckets."""
        monkeypatch.setenv("RATE_LIMIT_MAX", "2")
        bot = _bot_with_occupants({"alice": "alice@example.com", "bob": "bob@example.com"})
        plugin = _add_plugin(bot, public=True)

        for _ in range(2):
            msg = _make_muc_msg("@TestBot help", "alice")
            assert await bot._dispatch_plugins(msg) is True

        # Alice is now limited...
        plugin.handle_command.reset_mock()
        msg = _make_muc_msg("@TestBot help", "alice")
        await bot._dispatch_plugins(msg)
        plugin.handle_command.assert_not_called()
        assert "Slow down" in bot.send_reply.call_args[0][2]

        # ...but bob (different real JID, same room) is unaffected.
        plugin.handle_command.reset_mock()
        msg = _make_muc_msg("@TestBot help", "bob")
        assert await bot._dispatch_plugins(msg) is True
        plugin.handle_command.assert_called_once()
