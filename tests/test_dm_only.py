"""Tests for DM-only plugin restriction."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from holmesbot.plugins import Plugin


class DummyDmOnlyPlugin(Plugin):
    """A test plugin that is DM-only."""

    dm_only = True

    def get_command_prefixes(self) -> list[str]:
        return ["secret"]

    async def handle_command(self, bot: object, msg: dict, args: str) -> str | None:
        return f"secret result: {args}"


class DummyOpenPlugin(Plugin):
    """A test plugin that works everywhere."""

    def get_command_prefixes(self) -> list[str]:
        return ["hello"]

    async def handle_command(self, bot: object, msg: dict, args: str) -> str | None:
        return f"hello result: {args}"


def _make_msg(body: str, msg_type: str = "chat", sender: str = "user@example.com"):
    """Create a mock message."""
    msg = {
        "type": msg_type,
        "body": body,
        "from": MagicMock(bare=sender),
    }
    return msg


def _make_bot():
    """Create a minimal mock bot for dispatch testing."""
    bot = MagicMock()
    bot._admin_jids = None
    bot._plugins = []
    bot.nick = "TestBot"
    bot.send_reply = AsyncMock()
    bot._muc_occupants = {}

    def strip_nick(body: str, nick: str) -> str | None:
        prefix = f"@{nick}"
        if body.lower().startswith(prefix.lower()):
            return body[len(prefix) :].strip()
        return None

    bot._strip_nick = MagicMock(side_effect=strip_nick)

    from holmesbot.holmesbot import HolmesBot

    bot._resolve_sender_bare = lambda msg: HolmesBot._resolve_sender_bare(bot, msg)
    return bot


def _dispatch(bot, msg):
    """Call the real _dispatch_plugins method with the mock bot as self."""
    from holmesbot.holmesbot import HolmesBot

    return HolmesBot._dispatch_plugins(bot, msg)


class TestDmOnlyPlugin:
    """Test the dm_only plugin restriction."""

    def test_plugin_base_dm_only_default_false(self):
        assert Plugin.dm_only is False

    def test_dm_only_plugin_has_flag(self):
        assert DummyDmOnlyPlugin.dm_only is True

    def test_open_plugin_has_flag(self):
        assert DummyOpenPlugin.dm_only is False

    @pytest.mark.asyncio
    async def test_dm_only_blocked_in_muc(self):
        """DM-only plugin should be rejected in groupchat."""
        bot = _make_bot()
        bot._plugins = [DummyDmOnlyPlugin()]
        msg = _make_msg("@TestBot secret stuff", msg_type="groupchat")

        result = await _dispatch(bot, msg)

        assert result is True
        bot.send_reply.assert_called_once()
        call_args = bot.send_reply.call_args
        assert "private chat" in call_args[0][2]

    @pytest.mark.asyncio
    async def test_dm_only_allowed_in_dm(self):
        """DM-only plugin should work in private chat."""
        bot = _make_bot()
        bot._plugins = [DummyDmOnlyPlugin()]
        msg = _make_msg("secret stuff", msg_type="chat")

        result = await _dispatch(bot, msg)

        assert result is True
        bot.send_reply.assert_called_once()
        call_args = bot.send_reply.call_args
        assert "secret result" in call_args[0][2]

    @pytest.mark.asyncio
    async def test_open_plugin_works_in_muc(self):
        """Non-DM-only plugin should work in groupchat."""
        bot = _make_bot()
        bot._plugins = [DummyOpenPlugin()]
        msg = _make_msg("@TestBot hello world", msg_type="groupchat")

        result = await _dispatch(bot, msg)

        assert result is True
        bot.send_reply.assert_called_once()
        call_args = bot.send_reply.call_args
        assert "hello result" in call_args[0][2]

    @pytest.mark.asyncio
    async def test_open_plugin_works_in_dm(self):
        """Non-DM-only plugin should work in DM."""
        bot = _make_bot()
        bot._plugins = [DummyOpenPlugin()]
        msg = _make_msg("hello world", msg_type="chat")

        result = await _dispatch(bot, msg)

        assert result is True
        bot.send_reply.assert_called_once()
        call_args = bot.send_reply.call_args
        assert "hello result" in call_args[0][2]

    @pytest.mark.asyncio
    async def test_dm_only_check_before_allowed_jids(self):
        """DM-only check should happen before per-plugin JID check."""
        bot = _make_bot()
        plugin = DummyDmOnlyPlugin()
        plugin.allowed_jids = frozenset({"other@example.com"})
        bot._plugins = [plugin]
        msg = _make_msg("@TestBot secret stuff", msg_type="groupchat", sender="user@example.com")

        result = await _dispatch(bot, msg)

        assert result is True
        # Should get "private chat" message, not "Not authorized"
        call_args = bot.send_reply.call_args
        assert "private chat" in call_args[0][2]

    def test_homeassistant_plugin_is_dm_only(self):
        """HomeAssistantPlugin should have dm_only=True."""
        from holmesbot.plugins.homeassistant import HomeAssistantPlugin

        assert HomeAssistantPlugin.dm_only is True

    def test_weather_plugin_not_dm_only(self):
        """WeatherPlugin should not be DM-only."""
        from holmesbot.plugins.weather import WeatherPlugin

        assert WeatherPlugin.dm_only is False

    def test_llm_plugin_not_dm_only(self):
        """LLMPlugin should not be DM-only."""
        from holmesbot.plugins.llm import LLMPlugin

        assert LLMPlugin.dm_only is False

    def test_calendar_plugin_not_dm_only(self):
        """CalendarPlugin should not be DM-only."""
        from holmesbot.plugins.calendar import CalendarPlugin

        assert CalendarPlugin.dm_only is False
