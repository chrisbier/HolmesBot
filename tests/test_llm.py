"""Tests for the Ollama LLM plugin."""

from unittest.mock import MagicMock, patch

import pytest
import requests

from holmesbot.plugins.llm import LLMPlugin


def _make_msg(body: str, sender: str = "user@example.com"):
    """Create a mock DM message."""
    from unittest.mock import MagicMock

    msg = {"type": "chat", "body": body, "from": MagicMock(bare=sender)}
    return msg


class TestLLMPlugin:
    """Test the Ollama LLM plugin."""

    def test_command_prefixes(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        assert plugin.get_command_prefixes() == ["chat"]

    def test_defaults_from_env(self):
        with patch.dict(
            "os.environ", {"OLLAMA_URL": "http://env:11434", "OLLAMA_MODEL": "env-model"}
        ):
            plugin = LLMPlugin()
            assert plugin._url == "http://env:11434"
            assert plugin._model == "env-model"

    def test_explicit_params_override_env(self):
        with patch.dict(
            "os.environ", {"OLLAMA_URL": "http://env:11434", "OLLAMA_MODEL": "env-model"}
        ):
            plugin = LLMPlugin(url="http://explicit:11434", model="explicit-model")
            assert plugin._url == "http://explicit:11434"
            assert plugin._model == "explicit-model"

    def test_url_trailing_slash_stripped(self):
        plugin = LLMPlugin(url="http://test:11434/")
        assert plugin._url == "http://test:11434"

    def test_system_prompt_from_env(self):
        with patch.dict("os.environ", {"OLLAMA_SYSTEM_PROMPT": "You are helpful."}):
            plugin = LLMPlugin()
            assert plugin._system_prompt == "You are helpful."

    def test_system_prompt_explicit(self):
        plugin = LLMPlugin(system_prompt="Custom prompt")
        assert plugin._system_prompt == "Custom prompt"

    @pytest.mark.asyncio
    async def test_no_args_returns_usage(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        msg = _make_msg("chat")
        result = await plugin.handle_command(None, msg, "")
        assert "Usage:" in result
        assert "test-model" in result

    @pytest.mark.asyncio
    async def test_successful_response(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        msg = _make_msg("chat hello")

        mock_response = MagicMock()
        mock_response.json.return_value = {"message": {"content": "Hello there!"}}
        mock_response.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_response) as mock_post:
            result = await plugin.handle_command(None, msg, "hello")

        assert result == "Hello there!"
        mock_post.assert_called_once()
        call_args = mock_post.call_args
        assert call_args[0][0] == "http://test:11434/api/chat"
        assert call_args[1]["json"]["model"] == "test-model"
        assert call_args[1]["json"]["messages"] == [{"role": "user", "content": "hello"}]
        assert call_args[1]["json"]["stream"] is False

    @pytest.mark.asyncio
    async def test_system_prompt_included(self):
        plugin = LLMPlugin(
            url="http://test:11434",
            model="test-model",
            system_prompt="You are a bot.",
        )
        msg = _make_msg("chat hello")

        mock_response = MagicMock()
        mock_response.json.return_value = {"message": {"content": "Hi"}}
        mock_response.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_response) as mock_post:
            await plugin.handle_command(None, msg, "hello")

        messages = mock_post.call_args[1]["json"]["messages"]
        assert messages[0] == {"role": "system", "content": "You are a bot."}
        assert messages[1] == {"role": "user", "content": "hello"}

    @pytest.mark.asyncio
    async def test_no_system_prompt_no_system_message(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        msg = _make_msg("chat hello")

        mock_response = MagicMock()
        mock_response.json.return_value = {"message": {"content": "Hi"}}
        mock_response.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_response) as mock_post:
            await plugin.handle_command(None, msg, "hello")

        messages = mock_post.call_args[1]["json"]["messages"]
        assert len(messages) == 1
        assert messages[0]["role"] == "user"

    @pytest.mark.asyncio
    async def test_connection_error(self):
        plugin = LLMPlugin(url="http://unreachable:11434", model="test-model")
        msg = _make_msg("chat hello")

        with patch("requests.post", side_effect=requests.ConnectionError("refused")):
            result = await plugin.handle_command(None, msg, "hello")

        assert result == "Could not reach Ollama server."

    @pytest.mark.asyncio
    async def test_timeout(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        msg = _make_msg("chat hello")

        with patch("requests.post", side_effect=requests.Timeout("timed out")):
            result = await plugin.handle_command(None, msg, "hello")

        assert "timed out" in result

    @pytest.mark.asyncio
    async def test_http_error(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        msg = _make_msg("chat hello")

        mock_response = MagicMock()
        mock_response.status_code = 404
        http_error = requests.HTTPError("Not Found", response=mock_response)
        mock_response.raise_for_status.side_effect = http_error

        with patch("requests.post", return_value=mock_response):
            result = await plugin.handle_command(None, msg, "hello")

        assert "404" in result

    @pytest.mark.asyncio
    async def test_empty_response(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        msg = _make_msg("chat hello")

        mock_response = MagicMock()
        mock_response.json.return_value = {"message": {"content": "   "}}
        mock_response.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_response):
            result = await plugin.handle_command(None, msg, "hello")

        assert result == "No response from model."

    @pytest.mark.asyncio
    async def test_generic_exception(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        msg = _make_msg("chat hello")

        with patch("requests.post", side_effect=Exception("something broke")):
            result = await plugin.handle_command(None, msg, "hello")

        assert result == "Ollama request failed."
