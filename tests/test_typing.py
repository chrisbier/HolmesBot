"""Tests for the XEP-0085 chat-state ("typing…") indicator on HolmesBot."""

import xml.etree.ElementTree as ET
from unittest.mock import patch

from slixmpp.jid import JID

from holmesbot.holmesbot import CHATSTATES_NS, HolmesBot


def _bot_with_capture() -> tuple[HolmesBot, dict]:
    """Build a bot and capture the stanza set_typing would send (no network)."""
    bot = HolmesBot("bot@example.com", "pw", "room@example.com", "holmes")
    captured: dict = {}
    orig = bot.make_message

    def fake_make_message(mto, mtype, **kwargs):
        m = orig(mto=mto, mtype=mtype)
        m.send = lambda *a, **k: captured.__setitem__("msg", m)
        return m

    patch.object(bot, "make_message", fake_make_message).start()
    patch.object(bot, "boundjid", JID("bot@example.com")).start()
    return bot, captured


def test_set_typing_composing_builds_chat_state_stanza():
    bot, captured = _bot_with_capture()
    try:
        bot.set_typing(JID("user@example.com"), "chat", "composing")
    finally:
        patch.stopall()

    assert "msg" in captured
    msg = captured["msg"]
    assert msg["to"] == "user@example.com"
    assert msg["type"] == "chat"
    assert str(msg["from"]) == "bot@example.com"
    # Exactly one <composing/> in the chatstates namespace, no body.
    composing = msg.xml.findall(f"{{{CHATSTATES_NS}}}composing")
    assert len(composing) == 1
    assert msg.get("body") is None
    # Serialize and confirm the element is present and correctly namespaced.
    # (ElementTree prefixes the namespace, e.g. <ns1:composing/>.)
    xml_text = ET.tostring(msg.xml, encoding="unicode")
    assert "composing" in xml_text
    assert "urn:xmpp:chatstates" in xml_text


def test_set_typing_active_builds_active_stanza():
    bot, captured = _bot_with_capture()
    try:
        bot.set_typing(JID("user@example.com"), "groupchat", "active")
    finally:
        patch.stopall()

    msg = captured["msg"]
    assert msg["type"] == "groupchat"
    assert len(msg.xml.findall(f"{{{CHATSTATES_NS}}}active")) == 1


def test_set_typing_rejects_unknown_state():
    bot, captured = _bot_with_capture()
    try:
        bot.set_typing(JID("user@example.com"), "chat", "not-a-state")
    finally:
        patch.stopall()

    # No stanza should be captured for an invalid state.
    assert "msg" not in captured
