"""Tests for rate limiting in the dispatch logic."""

import time
from unittest.mock import AsyncMock, MagicMock

import pytest

from holmesbot.plugins import Plugin


class EchoPlugin(Plugin):
    """Simple echo plugin for rate limit tests."""

    def get_command_prefixes(self) -> list[str]:
        return ["echo"]

    async def handle_command(self, bot: object, msg: dict, args: str) -> str | None:
        return f"echoed: {args}"


def _make_bot(plugins: list[Plugin]) -> MagicMock:
    bot = MagicMock()
    bot._admin_jids = None
    bot._plugins = plugins
    bot.nick = "TestBot"
    bot.send_reply = AsyncMock()
    bot._rate_limits = {}
    bot._muc_occupants = {}

    def strip_nick(body: str, nick: str) -> str | None:
        prefix = f"@{nick}"
        if body.lower().startswith(prefix.lower()):
            return body[len(prefix) :].strip()
        return None

    bot._strip_nick = MagicMock(side_effect=strip_nick)

    # Bind the real rate limit method to the mock
    from holmesbot.holmesbot import HolmesBot

    bot._check_rate_limit = lambda jid: HolmesBot._check_rate_limit(bot, jid)
    bot._resolve_sender_bare = lambda msg: HolmesBot._resolve_sender_bare(bot, msg)
    return bot


def _make_msg(body: str, sender: str = "user@example.com"):
    return {"type": "chat", "body": body, "from": MagicMock(bare=sender)}


def _dispatch(bot, msg):
    from holmesbot.holmesbot import HolmesBot

    return HolmesBot._dispatch_plugins(bot, msg)


def _check_rate_limit(bot, jid: str) -> bool:
    from holmesbot.holmesbot import HolmesBot

    return HolmesBot._check_rate_limit(bot, jid)


class TestRateLimit:
    """Test the rate limiting logic."""

    def test_allows_under_limit(self):
        bot = _make_bot([EchoPlugin()])
        for _ in range(5):
            assert _check_rate_limit(bot, "user@example.com") is True

    def test_blocks_over_limit(self):
        bot = _make_bot([EchoPlugin()])
        for _ in range(5):
            _check_rate_limit(bot, "user@example.com")
        # 6th should be blocked
        assert _check_rate_limit(bot, "user@example.com") is False

    def test_different_users_independent(self):
        bot = _make_bot([EchoPlugin()])
        for _ in range(5):
            _check_rate_limit(bot, "a@example.com")
        # Different user should still be allowed
        assert _check_rate_limit(bot, "b@example.com") is True

    def test_case_insensitive_jid(self):
        bot = _make_bot([EchoPlugin()])
        for _ in range(5):
            _check_rate_limit(bot, "User@Example.com")
        assert _check_rate_limit(bot, "user@example.com") is False

    def test_window_expires(self):
        bot = _make_bot([EchoPlugin()])
        # Fill the limit
        for _ in range(5):
            _check_rate_limit(bot, "user@example.com")
        assert _check_rate_limit(bot, "user@example.com") is False

        # Simulate time passing (manipulate timestamps)
        bot._rate_limits["user@example.com"] = [
            time.time() - 100  # Old timestamps (outside 10s window)
        ] * 5
        # Should be allowed again
        assert _check_rate_limit(bot, "user@example.com") is True

    def test_custom_max(self, monkeypatch):
        monkeypatch.setenv("RATE_LIMIT_MAX", "2")
        bot = _make_bot([EchoPlugin()])
        assert _check_rate_limit(bot, "user@example.com") is True
        assert _check_rate_limit(bot, "user@example.com") is True
        assert _check_rate_limit(bot, "user@example.com") is False

    def test_custom_window(self, monkeypatch):
        monkeypatch.setenv("RATE_LIMIT_WINDOW", "60")
        bot = _make_bot([EchoPlugin()])
        for _ in range(5):
            _check_rate_limit(bot, "user@example.com")
        # With 60s window, old timestamps within 60s still count
        assert _check_rate_limit(bot, "user@example.com") is False


class TestRateLimitDispatch:
    """Test rate limiting in the full dispatch flow."""

    @pytest.mark.asyncio
    async def test_dispatch_blocks_when_limited(self):
        bot = _make_bot([EchoPlugin()])
        # Fill the rate limit
        for _ in range(5):
            _check_rate_limit(bot, "user@example.com")

        msg = _make_msg("echo hello")
        result = await _dispatch(bot, msg)

        assert result is True
        # Should get the rate limit message, not the echo
        call_args = bot.send_reply.call_args
        assert "Slow down" in call_args[0][2]

    @pytest.mark.asyncio
    async def test_dispatch_allows_under_limit(self):
        bot = _make_bot([EchoPlugin()])
        msg = _make_msg("echo hello")
        result = await _dispatch(bot, msg)

        assert result is True
        call_args = bot.send_reply.call_args
        assert "echoed: hello" in call_args[0][2]

    @pytest.mark.asyncio
    async def test_rate_limit_not_counted_for_non_commands(self):
        """Messages that don't match any prefix shouldn't count against rate limit."""
        bot = _make_bot([EchoPlugin()])
        # Send a non-command message (no prefix match)
        msg = _make_msg("hello world")
        result = await _dispatch(bot, msg)

        assert result is False  # No plugin matched
        # Rate limit should be empty (no commands were sent)
        assert bot._rate_limits.get("user@example.com", []) == []
