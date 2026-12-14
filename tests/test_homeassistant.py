"""Tests for the Home Assistant plugin."""

from unittest.mock import MagicMock, patch

import pytest
import requests

from holmesbot.plugins.homeassistant import HomeAssistantPlugin


def _make_msg(body: str, sender: str = "user@example.com"):
    """Create a mock DM message."""
    msg = {"type": "chat", "body": body, "from": MagicMock(bare=sender)}
    return msg


class TestHomeAssistantPlugin:
    """Test the Home Assistant plugin."""

    def test_command_prefixes(self):
        plugin = HomeAssistantPlugin(url="http://test:8123", token="test-token")
        assert plugin.get_command_prefixes() == ["ha"]

    def test_defaults_from_env(self):
        with patch.dict("os.environ", {"HA_URL": "http://env:8123", "HA_TOKEN": "env-token"}):
            plugin = HomeAssistantPlugin()
            assert plugin._url == "http://env:8123"
            assert plugin._token == "env-token"

    def test_explicit_params_override_env(self):
        with patch.dict("os.environ", {"HA_URL": "http://env:8123", "HA_TOKEN": "env-token"}):
            plugin = HomeAssistantPlugin(url="http://explicit:8123", token="explicit-token")
            assert plugin._url == "http://explicit:8123"
            assert plugin._token == "explicit-token"

    def test_url_trailing_slash_stripped(self):
        plugin = HomeAssistantPlugin(url="http://test:8123/")
        assert plugin._url == "http://test:8123"

    def test_no_token_warns(self, caplog):
        with patch.dict("os.environ", {}, clear=True):
            plugin = HomeAssistantPlugin()
            assert plugin._token == ""

    @pytest.mark.asyncio
    async def test_no_args_returns_usage(self):
        plugin = HomeAssistantPlugin(url="http://test:8123", token="test-token")
        msg = _make_msg("ha")
        result = await plugin.handle_command(None, msg, "")
        assert "Usage:" in result

    @pytest.mark.asyncio
    async def test_get_state_success(self):
        plugin = HomeAssistantPlugin(url="http://test:8123", token="test-token")
        msg = _make_msg("ha light.kitchen")

        mock_response = MagicMock()
        mock_response.json.return_value = {
            "state": "on",
            "attributes": {"friendly_name": "Kitchen Light"},
        }
        mock_response.raise_for_status = MagicMock()

        with patch("requests.get", return_value=mock_response) as mock_get:
            result = await plugin.handle_command(None, msg, "light.kitchen")

        assert result == "Kitchen Light: on"
        mock_get.assert_called_once()
        assert mock_get.call_args[0][0] == "http://test:8123/api/states/light.kitchen"
        assert mock_get.call_args[1]["headers"]["Authorization"] == "Bearer test-token"

    @pytest.mark.asyncio
    async def test_get_state_not_found(self):
        plugin = HomeAssistantPlugin(url="http://test:8123", token="test-token")
        msg = _make_msg("ha light.nonexistent")

        mock_response = MagicMock()
        mock_response.status_code = 404
        mock_response.raise_for_status.side_effect = requests.HTTPError(
            "Not Found", response=mock_response
        )

        with patch("requests.get", return_value=mock_response):
            result = await plugin.handle_command(None, msg, "light.nonexistent")

        assert "not found" in result

    @pytest.mark.asyncio
    async def test_get_state_auth_failed(self):
        plugin = HomeAssistantPlugin(url="http://test:8123", token="bad-token")
        msg = _make_msg("ha light.kitchen")

        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_response.raise_for_status.side_effect = requests.HTTPError(
            "Unauthorized", response=mock_response
        )

        with patch("requests.get", return_value=mock_response):
            result = await plugin.handle_command(None, msg, "light.kitchen")

        assert "authentication failed" in result

    @pytest.mark.asyncio
    async def test_get_state_connection_error(self):
        plugin = HomeAssistantPlugin(url="http://unreachable:8123", token="test-token")
        msg = _make_msg("ha light.kitchen")

        with patch("requests.get", side_effect=requests.ConnectionError("refused")):
            result = await plugin.handle_command(None, msg, "light.kitchen")

        assert "Could not reach" in result

    @pytest.mark.asyncio
    async def test_get_state_timeout(self):
        plugin = HomeAssistantPlugin(url="http://test:8123", token="test-token")
        msg = _make_msg("ha light.kitchen")

        with patch("requests.get", side_effect=requests.Timeout("timed out")):
            result = await plugin.handle_command(None, msg, "light.kitchen")

        assert "timed out" in result

    @pytest.mark.asyncio
    async def test_get_state_no_token(self):
        plugin = HomeAssistantPlugin(url="http://test:8123", token="")
        msg = _make_msg("ha light.kitchen")

        result = await plugin.handle_command(None, msg, "light.kitchen")
        assert "HA_TOKEN missing" in result

    @pytest.mark.asyncio
    async def test_call_service_success(self):
        plugin = HomeAssistantPlugin(url="http://test:8123", token="test-token")
        msg = _make_msg("ha call light.turn_on light.kitchen")

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_response) as mock_post:
            result = await plugin.handle_command(None, msg, "call light.turn_on light.kitchen")

        assert "light.turn_on" in result
        assert "light.kitchen" in result
        mock_post.assert_called_once()
        assert mock_post.call_args[0][0] == "http://test:8123/api/services/light/turn_on"
        assert mock_post.call_args[1]["json"] == {"entity_id": "light.kitchen"}
        assert mock_post.call_args[1]["headers"]["Authorization"] == "Bearer test-token"

    @pytest.mark.asyncio
    async def test_call_service_missing_args(self):
        plugin = HomeAssistantPlugin(url="http://test:8123", token="test-token")
        msg = _make_msg("ha call light.turn_on")

        result = await plugin.handle_command(None, msg, "call light.turn_on")
        assert "Usage:" in result

    @pytest.mark.asyncio
    async def test_call_service_bad_format(self):
        plugin = HomeAssistantPlugin(url="http://test:8123", token="test-token")
        msg = _make_msg("ha call badformat light.kitchen")

        result = await plugin.handle_command(None, msg, "call badformat light.kitchen")
        assert "domain.service" in result

    @pytest.mark.asyncio
    async def test_call_service_http_error(self):
        plugin = HomeAssistantPlugin(url="http://test:8123", token="test-token")
        msg = _make_msg("ha call light.turn_on light.kitchen")

        mock_response = MagicMock()
        mock_response.status_code = 500
        err = requests.HTTPError("Server Error", response=mock_response)
        mock_response.raise_for_status.side_effect = err

        with patch("requests.post", return_value=mock_response):
            result = await plugin.handle_command(None, msg, "call light.turn_on light.kitchen")

        assert "500" in result

    @pytest.mark.asyncio
    async def test_call_service_connection_error(self):
        plugin = HomeAssistantPlugin(url="http://unreachable:8123", token="test-token")
        msg = _make_msg("ha call light.turn_on light.kitchen")

        with patch("requests.post", side_effect=requests.ConnectionError("refused")):
            result = await plugin.handle_command(None, msg, "call light.turn_on light.kitchen")

        assert "Could not reach" in result

    @pytest.mark.asyncio
    async def test_call_service_no_token(self):
        plugin = HomeAssistantPlugin(url="http://test:8123", token="")
        msg = _make_msg("ha call light.turn_on light.kitchen")

        result = await plugin.handle_command(None, msg, "call light.turn_on light.kitchen")
        assert "HA_TOKEN missing" in result
