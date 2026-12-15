"""Tests for the Status plugin."""

import os
import time
from unittest.mock import MagicMock

import pytest

from holmesbot.plugins.status import StatusPlugin


def _make_msg(body: str, sender: str = "user@example.com"):
    return {"type": "chat", "body": body, "from": MagicMock(bare=sender)}


def _make_bot(plugins: list = None) -> MagicMock:
    bot = MagicMock()
    bot._plugins = plugins or []
    return bot


class TestStatusPlugin:
    """Test the Status plugin."""

    def test_command_prefixes(self):
        plugin = StatusPlugin()
        assert plugin.get_command_prefixes() == ["ping", "status"]

    def test_description(self):
        assert "ping" in StatusPlugin.description.lower()

    @pytest.mark.asyncio
    async def test_ping_returns_pong(self):
        plugin = StatusPlugin()
        bot = _make_bot()
        msg = _make_msg("ping")
        result = await plugin.handle_command(bot, msg, "")
        assert result == "pong"

    @pytest.mark.asyncio
    async def test_ping_case_insensitive(self):
        plugin = StatusPlugin()
        bot = _make_bot()
        msg = _make_msg("PING")
        result = await plugin.handle_command(bot, msg, "")
        assert result == "pong"

    @pytest.mark.asyncio
    async def test_status_detailed(self):
        plugin = StatusPlugin()
        bot = _make_bot(plugins=["a", "b", "c"])
        msg = _make_msg("status")
        result = await plugin.handle_command(bot, msg, "")
        assert "Bot status" in result
        assert "Uptime" in result
        assert "Plugins: 3" in result
        assert "Memory" in result
        assert "PID" in result

    @pytest.mark.asyncio
    async def test_status_uptime_format_seconds(self):
        plugin = StatusPlugin()
        plugin._start_time = time.time() - 5
        bot = _make_bot()
        msg = _make_msg("status")
        result = await plugin.handle_command(bot, msg, "")
        assert "s" in result.split("Uptime:")[1].split("\n")[0]

    @pytest.mark.asyncio
    async def test_status_uptime_format_minutes(self):
        plugin = StatusPlugin()
        plugin._start_time = time.time() - 120  # 2 minutes
        bot = _make_bot()
        msg = _make_msg("status")
        result = await plugin.handle_command(bot, msg, "")
        assert "m" in result.split("Uptime:")[1].split("\n")[0]

    @pytest.mark.asyncio
    async def test_status_uptime_format_hours(self):
        plugin = StatusPlugin()
        plugin._start_time = time.time() - 7200  # 2 hours
        bot = _make_bot()
        msg = _make_msg("status")
        result = await plugin.handle_command(bot, msg, "")
        assert "h" in result.split("Uptime:")[1].split("\n")[0]

    @pytest.mark.asyncio
    async def test_status_uptime_format_days(self):
        plugin = StatusPlugin()
        plugin._start_time = time.time() - 90000  # ~2.5 days
        bot = _make_bot()
        msg = _make_msg("status")
        result = await plugin.handle_command(bot, msg, "")
        assert "d" in result.split("Uptime:")[1].split("\n")[0]

    @pytest.mark.asyncio
    async def test_status_no_plugins(self):
        plugin = StatusPlugin()
        bot = _make_bot(plugins=[])
        msg = _make_msg("status")
        result = await plugin.handle_command(bot, msg, "")
        assert "Plugins: 0" in result
        assert "Loaded:" not in result

    @pytest.mark.asyncio
    async def test_status_lists_plugin_names(self):
        plugin = StatusPlugin()
        bot = MagicMock()
        bot._plugins = [StatusPlugin(), MagicMock(__class__=MagicMock())]
        # Use a real plugin and a mock
        bot._plugins = [StatusPlugin()]
        msg = _make_msg("status")
        result = await plugin.handle_command(bot, msg, "")
        assert "StatusPlugin" in result

    @pytest.mark.asyncio
    async def test_ping_with_extra_args(self):
        """'ping something' should still return pong."""
        plugin = StatusPlugin()
        bot = _make_bot()
        msg = _make_msg("ping something")
        result = await plugin.handle_command(bot, msg, "something")
        assert result == "pong"

    @pytest.mark.asyncio
    async def test_status_pid_matches(self):
        plugin = StatusPlugin()
        bot = _make_bot()
        msg = _make_msg("status")
        result = await plugin.handle_command(bot, msg, "")
        assert str(os.getpid()) in result
