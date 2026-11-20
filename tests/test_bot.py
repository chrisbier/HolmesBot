"""Tests for the slixmpp adapter's dispatch logic (no network involved)."""

from typing import Any

import pytest

from holmesbot.bot import HolmesBot
from holmesbot.config import Settings
from holmesbot.models import IncomingMessage, JoinEvent, MessageKind, Reply
from holmesbot.plugins.base import Plugin

ROOM = "room@muc.example.com"


class Recorder(Plugin):
    """Records events and replies with a fixed list."""

    def __init__(self, replies: list[Reply] | None = None) -> None:
        self.replies = replies or []
        self.messages: list[IncomingMessage] = []
        self.joins: list[JoinEvent] = []

    async def on_message(self, msg: IncomingMessage) -> list[Reply]:
        self.messages.append(msg)
        return self.replies

    async def on_join(self, event: JoinEvent) -> list[Reply]:
        self.joins.append(event)
        return self.replies


class Exploder(Plugin):
    async def on_message(self, msg: IncomingMessage) -> list[Reply]:
        raise RuntimeError("boom")

    async def on_join(self, event: JoinEvent) -> list[Reply]:
        raise RuntimeError("boom")


def make_bot(plugins: list[Plugin], sent: list[dict[str, Any]]) -> HolmesBot:
    settings = Settings("bot@example.com", "pw", ROOM, "Holmes")
    bot = HolmesBot(settings, plugins)
    # Capture outgoing messages instead of touching the network.
    bot.send_message = lambda **kw: sent.append(kw)  # type: ignore[method-assign]
    return bot


async def test_replies_are_sent_with_correct_type() -> None:
    sent: list[dict[str, Any]] = []
    reply = Reply(ROOM, "hello", MessageKind.GROUPCHAT)
    bot = make_bot([Recorder([reply])], sent)

    await bot.dispatch_message(IncomingMessage(MessageKind.GROUPCHAT, ROOM, "x", "bob"))

    assert sent == [{"mto": ROOM, "mbody": "hello", "mtype": "groupchat"}]


async def test_failing_plugin_does_not_stop_others(
    caplog: pytest.LogCaptureFixture,
) -> None:
    sent: list[dict[str, Any]] = []
    good = Recorder([Reply("u@example.com/r", "ok", MessageKind.CHAT)])
    bot = make_bot([Exploder(), good], sent)

    await bot.dispatch_message(
        IncomingMessage(MessageKind.CHAT, "u@example.com/r", "x")
    )
    await bot.dispatch_join(JoinEvent(ROOM, "bob", "member"))

    assert len(good.messages) == 1
    assert len(good.joins) == 1
    assert len(sent) == 2
    assert "boom" in caplog.text
