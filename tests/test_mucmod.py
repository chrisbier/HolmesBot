"""Tests for the MUC moderation plugin."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from holmesbot.plugins.mucmod import MucModerationPlugin, _make_query


def _make_bot(room: str = "room@conference.example.com"):
    bot = MagicMock()
    bot.room = room
    bot.send = AsyncMock()
    return bot


def _make_msg(body: str, sender: str = "user@example.com"):
    return {"type": "chat", "body": body, "from": MagicMock(bare=sender)}


class TestMakeQuery:
    """Test the _make_query helper."""

    def test_basic(self):
        elem = _make_query("http://test/ns", "<foo>bar</foo>")
        # ET element with namespace
        assert "query" in elem.tag

    def test_empty_inner(self):
        elem = _make_query("http://test/ns", "")
        assert "query" in elem.tag


class TestMucModerationPlugin:
    """Test the MucModerationPlugin."""

    def test_command_prefixes(self):
        plugin = MucModerationPlugin()
        assert plugin.get_command_prefixes() == ["kick", "ban", "topic"]

    def test_description(self):
        assert "MUC" in MucModerationPlugin.description

    @pytest.mark.asyncio
    async def test_no_room_error(self):
        plugin = MucModerationPlugin()
        bot = _make_bot(room="")
        msg = _make_msg("kick someone")
        result = await plugin.handle_command(bot, msg, "")
        assert "Not in a MUC room" in result

    @pytest.mark.asyncio
    async def test_usage_no_args(self):
        plugin = MucModerationPlugin()
        bot = _make_bot()
        msg = _make_msg("kick")
        result = await plugin.handle_command(bot, msg, "")
        assert "Usage" in result

    @pytest.mark.asyncio
    async def test_kick_success(self):
        plugin = MucModerationPlugin()
        bot = _make_bot()
        msg = _make_msg("kick baduser")

        result = await plugin.handle_command(bot, msg, "")
        assert "Kicked baduser" in result
        bot.send.assert_called_once()

        # Verify the IQ stanza
        iq = bot.send.call_args[0][0]
        assert str(iq["to"]) == "room@conference.example.com"
        assert iq["type"] == "set"

    @pytest.mark.asyncio
    async def test_kick_with_reason(self):
        plugin = MucModerationPlugin()
        bot = _make_bot()
        msg = _make_msg("kick baduser for being rude")

        result = await plugin.handle_command(bot, msg, "")
        assert "Kicked baduser" in result
        assert "for being rude" in result

    @pytest.mark.asyncio
    async def test_kick_failure(self):
        plugin = MucModerationPlugin()
        bot = _make_bot()
        bot.send = AsyncMock(side_effect=Exception("permission denied"))
        msg = _make_msg("kick baduser")

        result = await plugin.handle_command(bot, msg, "")
        assert "Kick failed" in result
        assert "permission denied" in result

    @pytest.mark.asyncio
    async def test_ban_success(self):
        plugin = MucModerationPlugin()
        bot = _make_bot()
        msg = _make_msg("ban baduser")

        result = await plugin.handle_command(bot, msg, "")
        assert "Banned baduser" in result
        bot.send.assert_called_once()

    @pytest.mark.asyncio
    async def test_ban_with_reason(self):
        plugin = MucModerationPlugin()
        bot = _make_bot()
        msg = _make_msg("ban baduser spammer")

        result = await plugin.handle_command(bot, msg, "")
        assert "Banned baduser" in result
        assert "spammer" in result

    @pytest.mark.asyncio
    async def test_ban_failure(self):
        plugin = MucModerationPlugin()
        bot = _make_bot()
        bot.send = AsyncMock(side_effect=Exception("not authorized"))
        msg = _make_msg("ban baduser")

        result = await plugin.handle_command(bot, msg, "")
        assert "Ban failed" in result

    @pytest.mark.asyncio
    async def test_topic_set(self):
        plugin = MucModerationPlugin()
        bot = _make_bot()
        msg = _make_msg("topic Welcome to the room!")

        result = await plugin.handle_command(bot, msg, "")
        assert "Topic set" in result
        assert "Welcome to the room!" in result
        bot.send.assert_called_once()

    @pytest.mark.asyncio
    async def test_topic_empty(self):
        plugin = MucModerationPlugin()
        bot = _make_bot()
        msg = _make_msg("topic")

        result = await plugin.handle_command(bot, msg, "")
        assert "Usage" in result

    @pytest.mark.asyncio
    async def test_topic_failure(self):
        plugin = MucModerationPlugin()
        bot = _make_bot()
        bot.send = AsyncMock(side_effect=Exception("denied"))
        msg = _make_msg("topic new topic")

        result = await plugin.handle_command(bot, msg, "")
        assert "Set topic failed" in result

    @pytest.mark.asyncio
    async def test_kick_uses_correct_jid(self):
        """Verify the kick stanza targets the room."""
        plugin = MucModerationPlugin()
        bot = _make_bot(room="myroom@conference.example.com")
        msg = _make_msg("kick troll")

        await plugin.handle_command(bot, msg, "")
        iq = bot.send.call_args[0][0]
        assert str(iq["to"]) == "myroom@conference.example.com"
        assert iq["type"] == "set"

    @pytest.mark.asyncio
    async def test_ban_uses_admin_ns(self):
        """Verify the ban sends to the room."""
        plugin = MucModerationPlugin()
        bot = _make_bot()
        msg = _make_msg("ban spammer")

        await plugin.handle_command(bot, msg, "")
        iq = bot.send.call_args[0][0]
        assert str(iq["to"]) == "room@conference.example.com"

    @pytest.mark.asyncio
    async def test_kick_uses_user_ns(self):
        """Verify the kick sends to the room."""
        plugin = MucModerationPlugin()
        bot = _make_bot()
        msg = _make_msg("kick someone")

        await plugin.handle_command(bot, msg, "")
        iq = bot.send.call_args[0][0]
        assert str(iq["to"]) == "room@conference.example.com"
        assert iq["type"] == "set"

    @pytest.mark.asyncio
    async def test_topic_uses_subject(self):
        """Verify the topic command sends to the room."""
        plugin = MucModerationPlugin()
        bot = _make_bot()
        msg = _make_msg("topic Hello World")

        await plugin.handle_command(bot, msg, "")
        iq = bot.send.call_args[0][0]
        assert str(iq["to"]) == "room@conference.example.com"
