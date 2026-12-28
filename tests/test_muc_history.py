"""Tests for MUC history (XEP-0203 delay element) filtering."""

from unittest.mock import AsyncMock, MagicMock

import lxml.etree as etree
import pytest


class MockStanza(dict):
    """Dict-based mock that supports both msg["key"] and msg.get("key")."""

    def __init__(self, data: dict, xml_element: etree._Element | None = None):
        super().__init__(data)
        self.xml = xml_element if xml_element is not None else etree.Element("message")
        # Support msg["from"].bare pattern
        if "from" in self and isinstance(self["from"], str):
            from_mock = MagicMock()
            from_mock.bare = self["from"]
            self["from"] = from_mock
        # Support msg["muc"] pattern for presence


def _make_groupchat_msg(body: str, with_delay: bool = False, mucnick: str = "OtherUser"):
    """Create a mock slixmpp Message for groupchat."""
    root = etree.Element("message")
    if with_delay:
        delay = etree.SubElement(root, "{urn:xmpp:delay}delay")
        delay.set("stamp", "2026-12-14T10:00:00Z")
    return MockStanza(
        {
            "type": "groupchat",
            "body": body,
            "from": "room@groups.server",
            "mucnick": mucnick,
        },
        xml_element=root,
    )


def _make_dm_msg(body: str):
    """Create a mock slixmpp Message for DM."""
    return MockStanza(
        {
            "type": "chat",
            "body": body,
            "from": "user@example.com",
        }
    )


class TestMucHistoryFilter:
    """Test that MUC history messages are ignored."""

    @staticmethod
    def _make_bot():
        """Create a minimal bot instance without calling __init__."""
        from holmesbot.holmesbot import HolmesBot

        bot = object.__new__(HolmesBot)
        # object.__new__ bypasses XMLStream.__init__ (which normally sets
        # _run_out_filters); without it, XMLStream.__del__ raises AttributeError
        # when the object is garbage-collected.
        bot._run_out_filters = None
        bot.nick = "TestBot"
        bot._omemo_data_path = None
        bot._plugins = []
        bot._rate_limits = {}
        from holmesbot.stats import StatsStore

        bot._stats_store = StatsStore(path="/dev/null")
        bot.get = MagicMock(return_value=None)
        bot.send_reply = AsyncMock()
        bot._dispatch_plugins = AsyncMock(return_value=False)
        bot.muc_message = AsyncMock()
        return bot

    @pytest.mark.asyncio
    async def test_history_message_ignored(self):
        """Groupchat message with <delay> element should be ignored."""
        bot = self._make_bot()
        msg = _make_groupchat_msg("weather Kansas City", with_delay=True)

        await bot.message(msg)

        # Plugin dispatch should NOT have been called
        bot._dispatch_plugins.assert_not_called()
        bot.send_reply.assert_not_called()

    @pytest.mark.asyncio
    async def test_normal_message_processed(self):
        """Groupchat message without <delay> should be processed."""
        bot = self._make_bot()
        msg = _make_groupchat_msg("weather Kansas City", with_delay=False)

        await bot.message(msg)

        # Plugin dispatch SHOULD have been called
        bot._dispatch_plugins.assert_called_once()

    @pytest.mark.asyncio
    async def test_dm_not_affected(self):
        """DM messages should not be affected by the delay check."""
        bot = self._make_bot()
        msg = _make_dm_msg("hello")

        await bot.message(msg)

        # Plugin dispatch should have been called for DM
        bot._dispatch_plugins.assert_called_once()

    @pytest.mark.asyncio
    async def test_self_message_still_ignored(self):
        """Self-reply loop protection still works."""
        bot = self._make_bot()
        msg = _make_groupchat_msg("test", with_delay=False, mucnick="TestBot")

        await bot.message(msg)

        # Should be ignored (self-message)
        bot._dispatch_plugins.assert_not_called()

    def test_delay_element_detection(self):
        """Verify the XML find correctly detects delay elements."""
        msg_with = _make_groupchat_msg("test", with_delay=True)
        assert msg_with.xml.find("{urn:xmpp:delay}delay") is not None

        msg_without = _make_groupchat_msg("test", with_delay=False)
        assert msg_without.xml.find("{urn:xmpp:delay}delay") is None
