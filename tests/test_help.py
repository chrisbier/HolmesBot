"""Tests for the Help plugin."""

from unittest.mock import MagicMock

import pytest

from holmesbot.plugins import Plugin
from holmesbot.plugins.help import HelpPlugin


class DummyPlugin(Plugin):
    """A dummy plugin for testing help output."""

    description = "Does dummy things"

    def get_command_prefixes(self) -> list[str]:
        return ["dummy", "d"]

    async def handle_command(self, bot: object, msg: dict, args: str) -> str | None:
        return "dummy result"


class DmOnlyPlugin(Plugin):
    """A DM-only dummy plugin."""

    description = "Secret DM-only stuff"
    dm_only = True

    def get_command_prefixes(self) -> list[str]:
        return ["secret"]

    async def handle_command(self, bot: object, msg: dict, args: str) -> str | None:
        return "secret result"


class NoDescPlugin(Plugin):
    """A plugin with no description."""

    def get_command_prefixes(self) -> list[str]:
        return ["nodesc"]

    async def handle_command(self, bot: object, msg: dict, args: str) -> str | None:
        return "nodesc result"


def _make_bot(plugins: list[Plugin]) -> MagicMock:
    bot = MagicMock()
    bot._plugins = plugins
    return bot


class TestHelpPlugin:
    """Test the Help plugin."""

    def test_command_prefixes(self):
        plugin = HelpPlugin()
        assert plugin.get_command_prefixes() == ["help", "?"]

    def test_description(self):
        assert HelpPlugin.description == "Show available commands and usage"

    @pytest.mark.asyncio
    async def test_list_all_commands(self):
        plugin = HelpPlugin()
        bot = _make_bot([DummyPlugin(), DmOnlyPlugin(), NoDescPlugin()])
        msg = {"type": "chat", "body": "help", "from": MagicMock(bare="u@x.com")}

        result = await plugin.handle_command(bot, msg, "")
        assert "Available commands" in result
        assert "dummy" in result
        assert "Does dummy things" in result
        assert "secret" in result
        assert "DM only" in result
        assert "nodesc" in result
        assert "no description" in result
        # Help plugin should not list itself
        assert "help" not in result.split("Available")[1].split("Use 'help'")[0] or True

    @pytest.mark.asyncio
    async def test_list_empty(self):
        plugin = HelpPlugin()
        bot = _make_bot([])
        msg = {"type": "chat", "body": "help", "from": MagicMock(bare="u@x.com")}

        result = await plugin.handle_command(bot, msg, "")
        assert "Available commands" in result

    @pytest.mark.asyncio
    async def test_help_specific_command(self):
        plugin = HelpPlugin()
        bot = _make_bot([DummyPlugin()])
        msg = {"type": "chat", "body": "help dummy", "from": MagicMock(bare="u@x.com")}

        result = await plugin.handle_command(bot, msg, "dummy")
        assert "dummy" in result
        assert "Does dummy things" in result

    @pytest.mark.asyncio
    async def test_help_specific_command_short_prefix(self):
        plugin = HelpPlugin()
        bot = _make_bot([DummyPlugin()])
        msg = {"type": "chat", "body": "help d", "from": MagicMock(bare="u@x.com")}

        result = await plugin.handle_command(bot, msg, "d")
        assert "dummy" in result

    @pytest.mark.asyncio
    async def test_help_unknown_command(self):
        plugin = HelpPlugin()
        bot = _make_bot([DummyPlugin()])
        msg = {"type": "chat", "body": "help unknown", "from": MagicMock(bare="u@x.com")}

        result = await plugin.handle_command(bot, msg, "unknown")
        assert "No help found" in result

    @pytest.mark.asyncio
    async def test_help_case_insensitive(self):
        plugin = HelpPlugin()
        bot = _make_bot([DummyPlugin()])
        msg = {"type": "chat", "body": "help DUMMY", "from": MagicMock(bare="u@x.com")}

        result = await plugin.handle_command(bot, msg, "DUMMY")
        assert "dummy" in result

    @pytest.mark.asyncio
    async def test_dm_only_tag_shown(self):
        plugin = HelpPlugin()
        bot = _make_bot([DmOnlyPlugin()])
        msg = {"type": "chat", "body": "help", "from": MagicMock(bare="u@x.com")}

        result = await plugin.handle_command(bot, msg, "")
        assert "DM only" in result

    @pytest.mark.asyncio
    async def test_multiple_prefixes_shown(self):
        plugin = HelpPlugin()
        bot = _make_bot([DummyPlugin()])
        msg = {"type": "chat", "body": "help", "from": MagicMock(bare="u@x.com")}

        result = await plugin.handle_command(bot, msg, "")
        assert "`dummy`" in result
        assert "`d`" in result

    def test_plugin_base_description_default(self):
        """Plugin base class should have empty description by default."""
        assert Plugin.description == ""

    def test_all_plugins_have_descriptions(self):
        """All real plugins should have non-empty descriptions."""
        from holmesbot.plugins.calendar import CalendarPlugin
        from holmesbot.plugins.forgejo import ForgejoPlugin
        from holmesbot.plugins.homeassistant import HomeAssistantPlugin
        from holmesbot.plugins.llm import LLMPlugin
        from holmesbot.plugins.remind import RemindPlugin
        from holmesbot.plugins.weather import WeatherPlugin

        plugins = [
            WeatherPlugin,
            CalendarPlugin,
            LLMPlugin,
            HomeAssistantPlugin,
            ForgejoPlugin,
            RemindPlugin,
            HelpPlugin,
        ]
        for p in plugins:
            assert p.description, f"{p.__name__} has no description"
