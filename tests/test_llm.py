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
        # The reset subcommand is discoverable from the usage line (#14).
        assert "chat reset" in result

    def test_description_surfaces_reset(self):
        # Shown in the top-level 'help' list, so users discover chat reset (#14).
        assert "reset" in LLMPlugin.description.lower()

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


class TestMultiTurn:
    """Test multi-turn conversation behavior."""

    def _mock_response(self, content: str = "Hi!"):
        mock = MagicMock()
        mock.json.return_value = {"message": {"content": content}}
        mock.raise_for_status = MagicMock()
        return mock

    @pytest.mark.asyncio
    async def test_second_message_includes_history(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        msg = _make_msg("chat")

        with patch("requests.post", return_value=self._mock_response("Hello!")):
            await plugin.handle_command(None, msg, "hello")

        mock2 = self._mock_response("Yes, that's right.")
        with patch("requests.post", return_value=mock2) as mock_post:
            await plugin.handle_command(None, msg, "what did I just say?")

        messages = mock_post.call_args[1]["json"]["messages"]
        assert messages == [
            {"role": "user", "content": "hello"},
            {"role": "assistant", "content": "Hello!"},
            {"role": "user", "content": "what did I just say?"},
        ]

    @pytest.mark.asyncio
    async def test_system_prompt_with_history(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model", system_prompt="Be brief.")
        msg = _make_msg("chat")

        with patch("requests.post", return_value=self._mock_response("Hi")):
            await plugin.handle_command(None, msg, "hello")

        with patch("requests.post", return_value=self._mock_response("Yep")) as mock_post:
            await plugin.handle_command(None, msg, "again?")

        messages = mock_post.call_args[1]["json"]["messages"]
        assert messages[0] == {"role": "system", "content": "Be brief."}
        assert messages[1] == {"role": "user", "content": "hello"}
        assert messages[2] == {"role": "assistant", "content": "Hi"}
        assert messages[3] == {"role": "user", "content": "again?"}

    @pytest.mark.asyncio
    async def test_different_users_separate_conversations(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        msg_a = _make_msg("chat", sender="a@example.com")
        msg_b = _make_msg("chat", sender="b@example.com")

        with patch("requests.post", return_value=self._mock_response("A response")):
            await plugin.handle_command(None, msg_a, "hi from A")

        with patch("requests.post", return_value=self._mock_response("B response")) as mock_post:
            await plugin.handle_command(None, msg_b, "hi from B")

        # User B's conversation should NOT include user A's messages
        messages = mock_post.call_args[1]["json"]["messages"]
        assert messages == [{"role": "user", "content": "hi from B"}]

    @pytest.mark.asyncio
    async def test_reset_clears_conversation(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        msg = _make_msg("chat")

        with patch("requests.post", return_value=self._mock_response("Hello!")):
            await plugin.handle_command(None, msg, "hello")

        # Reset
        result = await plugin.handle_command(None, msg, "reset")
        assert "reset" in result.lower()

        # Next message should be fresh (no history)
        with patch("requests.post", return_value=self._mock_response("Hi again")) as mock_post:
            await plugin.handle_command(None, msg, "hi again")

        messages = mock_post.call_args[1]["json"]["messages"]
        assert messages == [{"role": "user", "content": "hi again"}]

    @pytest.mark.asyncio
    async def test_max_messages_trimming(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model", max_messages=4)
        msg = _make_msg("chat")

        # Send 3 messages (creates 6 messages in history: 3 user + 3 assistant)
        for i in range(3):
            with patch("requests.post", return_value=self._mock_response(f"Reply {i}")):
                await plugin.handle_command(None, msg, f"Message {i}")

        # Now history has 6 messages, but max is 4
        # After the 4th message, history should be trimmed to last 4
        with patch("requests.post", return_value=self._mock_response("Reply 3")) as mock_post:
            await plugin.handle_command(None, msg, "Message 3")

        messages = mock_post.call_args[1]["json"]["messages"]
        # Should have at most 4 messages (trimmed)
        assert len(messages) <= 4

    @pytest.mark.asyncio
    async def test_idle_timeout_resets_conversation(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model", idle_timeout=1)
        msg = _make_msg("chat")

        with patch("requests.post", return_value=self._mock_response("Hello!")):
            await plugin.handle_command(None, msg, "hello")

        # Simulate idle timeout by manipulating last_active
        conv = plugin._conversations["user@example.com"]
        import time

        conv._last_active = time.time() - 100  # Expired

        # Next message should start fresh
        with patch("requests.post", return_value=self._mock_response("Hi")) as mock_post:
            await plugin.handle_command(None, msg, "are you still there?")

        messages = mock_post.call_args[1]["json"]["messages"]
        assert messages == [{"role": "user", "content": "are you still there?"}]

    @pytest.mark.asyncio
    async def test_connection_error_does_not_corrupt_history(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        msg = _make_msg("chat")

        # First message succeeds
        with patch("requests.post", return_value=self._mock_response("Hello!")):
            await plugin.handle_command(None, msg, "hello")

        # Second message fails with connection error
        with patch("requests.post", side_effect=requests.ConnectionError("refused")):
            result = await plugin.handle_command(None, msg, "still there?")
        assert "Could not reach" in result

        # Third message should still have the first exchange in history
        with patch("requests.post", return_value=self._mock_response("I'm here!")) as mock_post:
            await plugin.handle_command(None, msg, "are you there?")

        messages = mock_post.call_args[1]["json"]["messages"]
        # Should include the first successful exchange
        assert {"role": "user", "content": "hello"} in messages
        assert {"role": "assistant", "content": "Hello!"} in messages
        assert {"role": "user", "content": "are you there?"} in messages

    @pytest.mark.asyncio
    async def test_reset_case_insensitive(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        msg = _make_msg("chat")

        result = await plugin.handle_command(None, msg, "RESET")
        assert "reset" in result.lower()
