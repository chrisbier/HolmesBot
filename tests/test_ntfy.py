"""Tests for the ntfy notification plugin."""

from unittest.mock import MagicMock, patch

import pytest
import requests

from holmesbot.plugins.ntfy import NtfyPlugin


def _make_msg(body: str = "notify", sender: str = "user@example.com"):
    return {"type": "chat", "body": body, "from": MagicMock(bare=sender)}


class TestNtfyPlugin:
    """Test the NtfyPlugin."""

    def test_command_prefixes(self):
        plugin = NtfyPlugin(topic="test")
        assert plugin.get_command_prefixes() == ["notify"]

    def test_description(self):
        assert "ntfy" in NtfyPlugin.description.lower()

    def test_default_url(self):
        plugin = NtfyPlugin(topic="test")
        assert plugin._url == "https://ntfy.sh"

    def test_custom_url(self):
        plugin = NtfyPlugin(url="http://ntfy.local", topic="test")
        assert plugin._url == "http://ntfy.local"

    def test_url_trailing_slash_stripped(self):
        plugin = NtfyPlugin(url="http://ntfy.local/", topic="test")
        assert plugin._url == "http://ntfy.local"

    def test_custom_priority(self):
        plugin = NtfyPlugin(topic="test", priority=5)
        assert plugin._priority == 5

    @pytest.mark.asyncio
    async def test_no_topic_error(self):
        plugin = NtfyPlugin()
        msg = _make_msg()
        result = await plugin.handle_command(None, msg, "test")
        assert "NTFY_TOPIC" in result

    @pytest.mark.asyncio
    async def test_successful_notification(self):
        plugin = NtfyPlugin(url="http://ntfy.local", topic="mytopic")
        msg = _make_msg()

        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_resp) as mock_post:
            result = await plugin.handle_command(None, msg, "Hello phone!")

        assert "Notified" in result
        assert "Hello phone!" in result
        mock_post.assert_called_once()
        assert mock_post.call_args[0][0] == "http://ntfy.local/mytopic"
        assert mock_post.call_args[1]["data"] == b"Hello phone!"

    @pytest.mark.asyncio
    async def test_empty_message_sends_default(self):
        plugin = NtfyPlugin(url="http://ntfy.local", topic="mytopic")
        msg = _make_msg()

        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_resp) as mock_post:
            result = await plugin.handle_command(None, msg, "")

        assert "Notified" in result
        assert "ping" in result
        assert b"HolmesBot ping" in mock_post.call_args[1]["data"]

    @pytest.mark.asyncio
    async def test_long_message_truncated(self):
        plugin = NtfyPlugin(url="http://ntfy.local", topic="mytopic")
        msg = _make_msg()
        long_msg = "x" * 300

        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_resp) as mock_post:
            await plugin.handle_command(None, msg, long_msg)

        sent = mock_post.call_args[1]["data"]
        assert len(sent) <= 200

    @pytest.mark.asyncio
    async def test_connection_error(self):
        plugin = NtfyPlugin(url="http://unreachable", topic="test")
        msg = _make_msg()

        with patch("requests.post", side_effect=requests.ConnectionError("refused")):
            result = await plugin.handle_command(None, msg, "test")

        assert "Could not reach" in result

    @pytest.mark.asyncio
    async def test_timeout(self):
        plugin = NtfyPlugin(url="http://ntfy.local", topic="test")
        msg = _make_msg()

        with patch("requests.post", side_effect=requests.Timeout("timed out")):
            result = await plugin.handle_command(None, msg, "test")

        assert "timed out" in result

    @pytest.mark.asyncio
    async def test_http_error(self):
        plugin = NtfyPlugin(url="http://ntfy.local", topic="test")
        msg = _make_msg()

        mock_resp = MagicMock()
        mock_resp.status_code = 401
        http_err = requests.HTTPError("Unauthorized", response=mock_resp)

        with patch("requests.post", side_effect=http_err):
            result = await plugin.handle_command(None, msg, "test")

        assert "401" in result

    @pytest.mark.asyncio
    async def test_auth_header(self):
        plugin = NtfyPlugin(url="http://ntfy.local", topic="private", auth="mytoken")
        msg = _make_msg()

        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_resp) as mock_post:
            await plugin.handle_command(None, msg, "secret")

        headers = mock_post.call_args[1]["headers"]
        assert headers["Authorization"] == "Bearer mytoken"

    @pytest.mark.asyncio
    async def test_priority_header(self):
        plugin = NtfyPlugin(url="http://ntfy.local", topic="test", priority=5)
        msg = _make_msg()

        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_resp) as mock_post:
            await plugin.handle_command(None, msg, "urgent")

        headers = mock_post.call_args[1]["headers"]
        assert headers["Priority"] == "5"

    @pytest.mark.asyncio
    async def test_title_header(self):
        plugin = NtfyPlugin(url="http://ntfy.local", topic="test")
        msg = _make_msg()

        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_resp) as mock_post:
            await plugin.handle_command(None, msg, "test")

        headers = mock_post.call_args[1]["headers"]
        assert headers["Title"] == "HolmesBot"
