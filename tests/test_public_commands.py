"""Tests for public vs. admin-only command access (issue #25).

With ADMIN_JIDS set, non-public plugins are restricted to whitelisted JIDs
while public plugins (or those exposed via PUBLIC_COMMANDS) stay usable by
everyone.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
from test_admin_access import MockStanza, _make_bot, _make_msg

from holmesbot.holmesbot import HolmesBot
from holmesbot.plugins import Plugin


def _add_plugin(bot, public: bool, prefixes=("help",)):
    """Register a mock plugin and return it for assertions."""
    plugin = MagicMock()
    plugin.public = public
    plugin.dm_only = False
    plugin.allowed_jids = None
    plugin.get_command_prefixes.return_value = list(prefixes)
    plugin.handle_command = AsyncMock(return_value="ok")
    bot._plugins = [plugin]
    return plugin


class TestPublicCommandAccess:
    """Public commands work for everyone; admin-only commands don't."""

    @pytest.mark.asyncio
    async def test_stranger_public_command_executes(self):
        """The exact #25 repro: a stranger's `help` must execute."""
        bot = _make_bot(admin_jids=frozenset({"admin@example.com"}))
        plugin = _add_plugin(bot, public=True)
        msg = _make_msg("help", sender="stranger@example.com")
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_called_once()

    @pytest.mark.asyncio
    async def test_stranger_admin_only_command_rejected(self):
        bot = _make_bot(admin_jids=frozenset({"admin@example.com"}))
        plugin = _add_plugin(bot, public=False, prefixes=("forgejo",))
        msg = _make_msg("forgejo prs", sender="stranger@example.com")
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_not_called()
        assert bot.send_reply.call_args[0][2] == "Not authorized."

    @pytest.mark.asyncio
    async def test_admin_admin_only_command_executes(self):
        bot = _make_bot(admin_jids=frozenset({"admin@example.com"}))
        plugin = _add_plugin(bot, public=False, prefixes=("forgejo",))
        msg = _make_msg("forgejo prs", sender="admin@example.com")
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_called_once()

    @pytest.mark.asyncio
    async def test_no_admin_list_admin_only_executes_for_all(self):
        """Without ADMIN_JIDS, admin-only plugins are usable by anyone."""
        bot = _make_bot(admin_jids=None)
        plugin = _add_plugin(bot, public=False, prefixes=("forgejo",))
        msg = _make_msg("forgejo prs", sender="stranger@example.com")
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_called_once()

    @pytest.mark.asyncio
    async def test_stranger_non_command_text_falls_through(self):
        """Non-command text returns False so the DM fallback reply is sent."""
        bot = _make_bot(admin_jids=frozenset({"admin@example.com"}))
        plugin = _add_plugin(bot, public=True)
        msg = _make_msg("hello there", sender="stranger@example.com")
        result = await bot._dispatch_plugins(msg)
        assert result is False
        plugin.handle_command.assert_not_called()
        bot.send_reply.assert_not_called()

    @pytest.mark.asyncio
    async def test_admin_only_path_case_insensitive(self):
        bot = _make_bot(admin_jids=frozenset({"admin@example.com"}))
        plugin = _add_plugin(bot, public=False, prefixes=("forgejo",))
        msg = _make_msg("forgejo prs", sender="ADMIN@Example.COM")
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_called_once()


class TestPublicCommandsEnv:
    """PUBLIC_COMMANDS exposes admin-only commands to everyone."""

    @pytest.mark.asyncio
    async def test_env_exposes_admin_only_command(self):
        bot = _make_bot(
            admin_jids=frozenset({"admin@example.com"}),
            public_commands=frozenset({"chat", "remind", "stats"}),
        )
        plugin = _add_plugin(bot, public=False, prefixes=("chat",))
        msg = _make_msg("chat hello", sender="stranger@example.com")
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_called_once()

    @pytest.mark.asyncio
    async def test_env_prefix_match_is_case_insensitive(self):
        """_public_commands holds lowercased prefixes (parser output); a
        plugin prefix differing in case still matches."""
        bot = _make_bot(
            admin_jids=frozenset({"admin@example.com"}),
            public_commands=frozenset({"chat"}),
        )
        plugin = _add_plugin(bot, public=False, prefixes=("Chat",))
        msg = _make_msg("Chat hello", sender="stranger@example.com")
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_called_once()

    @pytest.mark.asyncio
    async def test_env_does_not_override_plugin_public_flag(self):
        """A non-listed admin-only prefix is still blocked."""
        bot = _make_bot(
            admin_jids=frozenset({"admin@example.com"}),
            public_commands=frozenset({"chat"}),
        )
        plugin = _add_plugin(bot, public=False, prefixes=("forgejo",))
        msg = _make_msg("forgejo prs", sender="stranger@example.com")
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_not_called()
        assert bot.send_reply.call_args[0][2] == "Not authorized."

    def test_parse_public_commands(self, monkeypatch):
        monkeypatch.setenv("PUBLIC_COMMANDS", "chat, remind ,stats")
        assert HolmesBot._parse_public_commands() == frozenset({"chat", "remind", "stats"})

    def test_parse_public_commands_empty(self, monkeypatch):
        monkeypatch.delenv("PUBLIC_COMMANDS", raising=False)
        assert HolmesBot._parse_public_commands() == frozenset()

    def test_parse_public_commands_whitespace_only(self, monkeypatch):
        monkeypatch.setenv("PUBLIC_COMMANDS", " , , ")
        assert HolmesBot._parse_public_commands() == frozenset()


class TestDefaultAndRealPlugins:
    """Secure-by-default and the concrete plugin classification."""

    @pytest.mark.asyncio
    async def test_default_plugin_is_admin_gated(self):
        """A plugin without public=True is admin-only when ADMIN_JIDS is set."""

        class BarePlugin(Plugin):
            def get_command_prefixes(self) -> list[str]:
                return ["bare"]

            async def handle_command(self, bot, msg, args) -> str | None:
                return "ok"

        bot = _make_bot(admin_jids=frozenset({"admin@example.com"}))
        bot._plugins = [BarePlugin()]
        msg = _make_msg("bare", sender="stranger@example.com")
        result = await bot._dispatch_plugins(msg)
        assert result is True
        bot.send_reply.assert_called_once()
        assert bot.send_reply.call_args[0][2] == "Not authorized."

    def test_real_plugin_classification(self):
        """Public set is exactly help, status, weather, search."""
        from holmesbot.plugins.calendar import CalendarPlugin
        from holmesbot.plugins.forgejo import ForgejoPlugin
        from holmesbot.plugins.help import HelpPlugin
        from holmesbot.plugins.homeassistant import HomeAssistantPlugin
        from holmesbot.plugins.llm import LLMPlugin
        from holmesbot.plugins.mucmod import MucModerationPlugin
        from holmesbot.plugins.ntfy import NtfyPlugin
        from holmesbot.plugins.remind import RemindPlugin
        from holmesbot.plugins.search import SearchPlugin
        from holmesbot.plugins.stats import StatsPlugin
        from holmesbot.plugins.status import StatusPlugin
        from holmesbot.plugins.weather import WeatherPlugin
        from holmesbot.reminders import ReminderStore
        from holmesbot.stats import StatsStore

        plugins = [
            CalendarPlugin(),
            ForgejoPlugin(),
            HelpPlugin(),
            HomeAssistantPlugin(),
            LLMPlugin(),
            MucModerationPlugin(),
            NtfyPlugin(),
            RemindPlugin(store=ReminderStore(path="/dev/null")),
            SearchPlugin(),
            StatsPlugin(store=StatsStore(path="/dev/null")),
            StatusPlugin(),
            WeatherPlugin(),
        ]
        public = {type(p).__name__ for p in plugins if p.public}
        assert public == {"HelpPlugin", "StatusPlugin", "WeatherPlugin", "SearchPlugin"}


class TestMucAccess:
    """Dispatch is shared with MUC: public commands work for anyone there too."""

    @pytest.mark.asyncio
    async def test_muc_public_command_stranger(self):
        bot = _make_bot(admin_jids=frozenset({"admin@example.com"}))
        plugin = _add_plugin(bot, public=True)
        msg = MockStanza(
            {"type": "groupchat", "body": "@TestBot help", "from": "stranger@example.com"}
        )
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_called_once()

    @pytest.mark.asyncio
    async def test_muc_admin_only_command_stranger(self):
        """In MUC the sender bare JID is the room, so admin-only commands
        reject occupants until the MUC identity fix lands (known TODO)."""
        bot = _make_bot(admin_jids=frozenset({"admin@example.com"}))
        plugin = _add_plugin(bot, public=False, prefixes=("forgejo",))
        msg = MockStanza(
            {"type": "groupchat", "body": "@TestBot forgejo", "from": "stranger@example.com"}
        )
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_not_called()
        assert bot.send_reply.call_args[0][2] == "Not authorized."


class TestStrangerRateLimit:
    """Non-admins are rate-limited on public commands too."""

    @pytest.mark.asyncio
    async def test_stranger_rate_limited_on_public_commands(self, monkeypatch):
        monkeypatch.setenv("RATE_LIMIT_MAX", "2")
        bot = _make_bot(admin_jids=frozenset({"admin@example.com"}))
        plugin = _add_plugin(bot, public=True)
        for _ in range(2):
            msg = _make_msg("help", sender="stranger@example.com")
            assert await bot._dispatch_plugins(msg) is True
        plugin.handle_command.reset_mock()
        msg = _make_msg("help", sender="stranger@example.com")
        result = await bot._dispatch_plugins(msg)
        assert result is True
        plugin.handle_command.assert_not_called()
        assert "Slow down" in bot.send_reply.call_args[0][2]
