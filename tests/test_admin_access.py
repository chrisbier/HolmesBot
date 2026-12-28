"""Tests for admin JID access control."""

from unittest.mock import AsyncMock, MagicMock

import pytest


class MockStanza(dict):
    """Dict-based mock for slixmpp stanzas."""

    def __init__(self, data: dict):
        super().__init__(data)
        if "from" in self and isinstance(self["from"], str):
            from_mock = MagicMock()
            from_mock.bare = self["from"]
            self["from"] = from_mock


def _make_bot(
    admin_jids: frozenset[str] | None,
    public_commands: frozenset[str] = frozenset(),
):
    """Create a minimal bot instance with real _dispatch_plugins."""
    from holmesbot.holmesbot import HolmesBot

    bot = object.__new__(HolmesBot)
    # object.__new__ bypasses XMLStream.__init__ (which normally sets
    # _run_out_filters); without it, XMLStream.__del__ raises AttributeError
    # when the object is garbage-collected.
    bot._run_out_filters = None
    bot.nick = "TestBot"
    bot._omemo_data_path = None
    bot._admin_jids = admin_jids
    bot._public_commands = public_commands
    bot._plugins = []
    bot._rate_limits = {}
    bot._muc_occupants = {}
    from holmesbot.stats import StatsStore

    bot._stats_store = StatsStore(path="/dev/null")
    bot.send_reply = AsyncMock()
    # Bind the real _dispatch_plugins method
    bot._dispatch_plugins = HolmesBot._dispatch_plugins.__get__(bot, HolmesBot)
    return bot


def _make_msg(body: str, sender: str = "user@example.com"):
    """Create a mock DM message."""
    return MockStanza({"type": "chat", "body": body, "from": sender})


class TestAdminAccessControl:
    """Test admin JID access control for non-public (admin-only) commands."""

    @pytest.mark.asyncio
    async def test_no_whitelist_allows_all(self):
        """With no admin_jids set, commands work for everyone."""
        bot = _make_bot(admin_jids=None)
        plugin = MagicMock()
        plugin.allowed_jids = None
        plugin.public = True
        plugin.get_command_prefixes.return_value = ["test"]
        plugin.handle_command = AsyncMock(return_value="ok")
        bot._plugins = [plugin]

        msg = _make_msg("test hello", sender="anyone@example.com")
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_called_once()

    @pytest.mark.asyncio
    async def test_whitelisted_jid_allowed(self):
        """A JID in the whitelist can run admin-only commands."""
        bot = _make_bot(admin_jids=frozenset({"admin@example.com"}))
        plugin = MagicMock()
        plugin.allowed_jids = None
        plugin.public = False
        plugin.get_command_prefixes.return_value = ["test"]
        plugin.handle_command = AsyncMock(return_value="ok")
        bot._plugins = [plugin]

        msg = _make_msg("test hello", sender="admin@example.com")
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_called_once()

    @pytest.mark.asyncio
    async def test_non_whitelisted_jid_blocked(self):
        """A JID not in the whitelist cannot run admin-only commands."""
        bot = _make_bot(admin_jids=frozenset({"admin@example.com"}))
        plugin = MagicMock()
        plugin.allowed_jids = None
        plugin.public = False
        plugin.get_command_prefixes.return_value = ["test"]
        plugin.handle_command = AsyncMock(return_value="ok")
        bot._plugins = [plugin]

        msg = _make_msg("test hello", sender="stranger@example.com")
        result = await bot._dispatch_plugins(msg)
        # "Handled" with a rejection reply (no longer an echo fallback)
        assert result is True
        plugin.handle_command.assert_not_called()
        bot.send_reply.assert_called_once()
        assert bot.send_reply.call_args[0][2] == "Not authorized."

    @pytest.mark.asyncio
    async def test_jid_case_insensitive(self):
        """JID matching is case-insensitive."""
        bot = _make_bot(admin_jids=frozenset({"admin@example.com"}))
        plugin = MagicMock()
        plugin.allowed_jids = None
        plugin.public = False
        plugin.get_command_prefixes.return_value = ["test"]
        plugin.handle_command = AsyncMock(return_value="ok")
        bot._plugins = [plugin]

        msg = _make_msg("test hello", sender="ADMIN@example.COM")
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_called_once()

    @pytest.mark.asyncio
    async def test_multiple_admin_jids(self):
        """Multiple JIDs in whitelist all work; others are blocked."""
        bot = _make_bot(admin_jids=frozenset({"a@example.com", "b@example.com"}))
        plugin = MagicMock()
        plugin.allowed_jids = None
        plugin.public = False
        plugin.get_command_prefixes.return_value = ["test"]
        plugin.handle_command = AsyncMock(return_value="ok")
        bot._plugins = [plugin]

        for sender in ["a@example.com", "b@example.com"]:
            plugin.handle_command.reset_mock()
            msg = _make_msg("test hello", sender=sender)
            result = await bot._dispatch_plugins(msg)
            assert result is True
            plugin.handle_command.assert_called_once()

        plugin.handle_command.reset_mock()
        msg = _make_msg("test hello", sender="c@example.com")
        result = await bot._dispatch_plugins(msg)
        assert result is True  # "Not authorized." rejection
        plugin.handle_command.assert_not_called()

    @pytest.mark.asyncio
    async def test_non_command_text_still_falls_to_fallback(self):
        """Non-command text returns False so the DM fallback reply still works."""
        bot = _make_bot(admin_jids=frozenset({"admin@example.com"}))
        plugin = MagicMock()
        plugin.allowed_jids = None
        plugin.public = True
        plugin.get_command_prefixes.return_value = ["test"]
        plugin.handle_command = AsyncMock(return_value="ok")
        bot._plugins = [plugin]

        msg = _make_msg("hello there", sender="stranger@example.com")
        result = await bot._dispatch_plugins(msg)
        # No prefix match -> False (caller sends the help hint)
        assert result is False
        plugin.handle_command.assert_not_called()
        bot.send_reply.assert_not_called()


class TestAdminJidParsing:
    """Test the ADMIN_JIDS env var parsing logic."""

    def test_comma_separated(self):
        raw = "a@example.com, b@example.com ,c@example.com"
        result = frozenset(j.strip().lower() for j in raw.split(",") if j.strip()) or None
        assert result == frozenset({"a@example.com", "b@example.com", "c@example.com"})

    def test_empty_gives_none(self):
        raw = ""
        result = frozenset(j.strip().lower() for j in raw.split(",") if j.strip()) or None
        assert result is None

    def test_whitespace_only_entries_filtered(self):
        raw = "  , , a@example.com ,"
        result = frozenset(j.strip().lower() for j in raw.split(",") if j.strip()) or None
        assert result == frozenset({"a@example.com"})

    def test_single_jid(self):
        raw = "admin@example.com"
        result = frozenset(j.strip().lower() for j in raw.split(",") if j.strip()) or None
        assert result == frozenset({"admin@example.com"})

    def test_uppercase_normalized(self):
        raw = "Admin@Example.COM"
        result = frozenset(j.strip().lower() for j in raw.split(",") if j.strip()) or None
        assert result == frozenset({"admin@example.com"})


class TestPluginPermissions:
    """Test per-plugin allowed_jids restrictions."""

    @pytest.mark.asyncio
    async def test_plugin_no_restriction_allows_all(self):
        """Plugin with allowed_jids=None allows everyone."""
        bot = _make_bot(admin_jids=None)
        plugin = MagicMock()
        plugin.allowed_jids = None
        plugin.public = True
        plugin.get_command_prefixes.return_value = ["test"]
        plugin.handle_command = AsyncMock(return_value="ok")
        bot._plugins = [plugin]

        msg = _make_msg("test hello", sender="anyone@example.com")
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_called_once()

    @pytest.mark.asyncio
    async def test_plugin_restricted_allowed_jid(self):
        """A JID in the plugin's allowed_jids can use the plugin."""
        bot = _make_bot(admin_jids=None)
        plugin = MagicMock()
        plugin.allowed_jids = frozenset({"admin@example.com"})
        plugin.get_command_prefixes.return_value = ["test"]
        plugin.handle_command = AsyncMock(return_value="ok")
        bot._plugins = [plugin]

        msg = _make_msg("test hello", sender="admin@example.com")
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_called_once()

    @pytest.mark.asyncio
    async def test_plugin_restricted_blocked_jid(self):
        """A JID not in the plugin's allowed_jids gets 'Not authorized.'"""
        bot = _make_bot(admin_jids=None)
        plugin = MagicMock()
        plugin.allowed_jids = frozenset({"admin@example.com"})
        plugin.get_command_prefixes.return_value = ["test"]
        plugin.handle_command = AsyncMock(return_value="ok")
        bot._plugins = [plugin]
        bot.send_reply = AsyncMock()

        msg = _make_msg("test hello", sender="stranger@example.com")
        result = await bot._dispatch_plugins(msg)
        assert result is True  # "handled" — replied with Not authorized
        plugin.handle_command.assert_not_called()
        bot.send_reply.assert_called_once()
        # Verify the reply text
        call_args = bot.send_reply.call_args
        assert call_args[0][2] == "Not authorized."

    @pytest.mark.asyncio
    async def test_plugin_restricted_case_insensitive(self):
        """Plugin JID matching is case-insensitive."""
        bot = _make_bot(admin_jids=None)
        plugin = MagicMock()
        plugin.allowed_jids = frozenset({"admin@example.com"})
        plugin.get_command_prefixes.return_value = ["test"]
        plugin.handle_command = AsyncMock(return_value="ok")
        bot._plugins = [plugin]

        msg = _make_msg("test hello", sender="ADMIN@Example.COM")
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_called_once()

    @pytest.mark.asyncio
    async def test_global_and_plugin_restrictions_combined(self):
        """Both ADMIN_JIDS and plugin allowed_jids must pass."""
        bot = _make_bot(admin_jids=frozenset({"admin@example.com", "user@example.com"}))
        plugin = MagicMock()
        # Plugin is more restrictive than the admin list
        plugin.allowed_jids = frozenset({"admin@example.com"})
        plugin.public = False
        plugin.get_command_prefixes.return_value = ["test"]
        plugin.handle_command = AsyncMock(return_value="ok")
        bot._plugins = [plugin]
        bot.send_reply = AsyncMock()

        # admin passes both
        msg = _make_msg("test hello", sender="admin@example.com")
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_called_once()

        # user passes global but fails plugin restriction
        plugin.handle_command.reset_mock()
        msg = _make_msg("test hello", sender="user@example.com")
        result = await bot._dispatch_plugins(msg)
        assert result is True  # "Not authorized" reply
        plugin.handle_command.assert_not_called()
