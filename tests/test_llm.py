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

    @pytest.mark.asyncio
    async def test_idle_expiry_prefixes_new_context_note(self):
        import time

        plugin = LLMPlugin(url="http://test:11434", model="test-model", idle_timeout=1)
        msg = _make_msg("chat")

        with patch("requests.post", return_value=self._mock_response("First!")):
            await plugin.handle_command(None, msg, "hello")

        # Let the conversation expire from inactivity.
        conv = plugin._conversations["user@example.com"]
        conv._last_active = time.time() - 100

        with patch("requests.post", return_value=self._mock_response("Second")):
            result = await plugin.handle_command(None, msg, "again?")

        assert "New context started" in result
        assert result.endswith("Second")

    @pytest.mark.asyncio
    async def test_no_note_on_continuation(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        msg = _make_msg("chat")

        with patch("requests.post", return_value=self._mock_response("Hi!")):
            await plugin.handle_command(None, msg, "hello")
        with patch("requests.post", return_value=self._mock_response("Still here")):
            result = await plugin.handle_command(None, msg, "again?")

        assert "New context started" not in result
        assert result == "Still here"

    @pytest.mark.asyncio
    async def test_no_note_on_first_message(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        msg = _make_msg("chat")

        with patch("requests.post", return_value=self._mock_response("Hi!")):
            result = await plugin.handle_command(None, msg, "hello")

        # No prior context, so no "new context" note.
        assert "New context started" not in result
        assert result == "Hi!"

    @pytest.mark.asyncio
    async def test_new_context_note_not_stored_in_history(self):
        import time

        plugin = LLMPlugin(url="http://test:11434", model="test-model", idle_timeout=1)
        msg = _make_msg("chat")

        with patch("requests.post", return_value=self._mock_response("First!")):
            await plugin.handle_command(None, msg, "hello")

        conv = plugin._conversations["user@example.com"]
        conv._last_active = time.time() - 100

        with patch("requests.post", return_value=self._mock_response("Second")) as post:
            await plugin.handle_command(None, msg, "again?")

        # The note is user-facing only; it must not leak into the model history.
        for m in post.call_args[1]["json"]["messages"]:
            assert "New context started" not in m["content"]


class _FakeJID:
    """Stand-in for slixmpp's JID: only the parts the plugin touches."""

    def __init__(self, bare: str) -> None:
        self.bare = bare


class _FakeBot:
    """Records replies sent through send_reply and typing states set."""

    def __init__(self) -> None:
        self.sent: list[tuple[object, str, str]] = []
        self.typing: list[str] = []

    async def send_reply(self, mto: object, mtype: str, body: str) -> None:
        self.sent.append((mto, mtype, body))

    def set_typing(self, mto: object, mtype: str, state: str) -> None:
        self.typing.append(state)


def _bg_msg(body: str, sender: str = "user@example.com") -> dict[str, object]:
    return {"type": "chat", "body": body, "from": _FakeJID(sender)}


class TestLLMBackground:
    """The chat command must not hold the caller while the model is thinking."""

    @pytest.mark.asyncio
    async def test_returns_ack_and_sends_reply_later(self):
        import asyncio

        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        bot = _FakeBot()
        gate = asyncio.Event()

        def slow_post(*args: object, **kwargs: object) -> MagicMock:
            # Block the worker thread until the test has seen the ack.
            import threading

            done = threading.Event()
            while not done.wait(0.01):
                if gate.is_set():
                    break
            resp = MagicMock()
            resp.json.return_value = {"message": {"content": " Hi there "}}
            return resp

        with patch("requests.post", side_effect=slow_post):
            ack = await plugin.handle_command(bot, _bg_msg("chat hi"), "hello")
            assert ack == "Thinking... I'll reply when the model is done."
            assert bot.sent == []

            gate.set()
            for _ in range(200):
                if bot.sent:
                    break
                await asyncio.sleep(0.01)

        assert len(bot.sent) == 1
        target, mtype, body = bot.sent[0]
        assert isinstance(target, _FakeJID) and target.bare == "user@example.com"
        assert mtype == "chat"
        assert body == "Hi there"
        # Typing indicator was shown while working, then cleared.
        assert bot.typing == ["composing", "active"]

    @pytest.mark.asyncio
    async def test_background_connection_error_is_reported(self):
        import asyncio

        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        bot = _FakeBot()
        with patch("requests.post", side_effect=requests.ConnectionError("down")):
            await plugin.handle_command(bot, _bg_msg("chat hi"), "hello")
            for _ in range(200):
                if bot.sent:
                    break
                await asyncio.sleep(0.01)
        assert [b for _, _, b in bot.sent] == ["Could not reach Ollama server."]
        # Typing indicator is cleared even when the call fails.
        assert bot.typing == ["composing", "active"]

    @pytest.mark.asyncio
    async def test_background_unexpected_error_is_reported(self):
        import asyncio

        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        bot = _FakeBot()
        with patch("requests.post", side_effect=ValueError("boom")):
            await plugin.handle_command(bot, _bg_msg("chat hi"), "hello")
            for _ in range(200):
                if bot.sent:
                    break
                await asyncio.sleep(0.01)
        assert [b for _, _, b in bot.sent] == ["Ollama request failed."]

    @pytest.mark.asyncio
    async def test_without_bot_answer_is_returned_directly(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        with patch("requests.post") as post:
            post.return_value.json.return_value = {"message": {"content": "Direct"}}
            result = await plugin.handle_command(None, _bg_msg("chat x"), "x")
        assert result == "Direct"

    @pytest.mark.asyncio
    async def test_background_expiry_prefixes_note(self):
        import asyncio
        import time

        plugin = LLMPlugin(url="http://test:11434", model="test-model", idle_timeout=1)
        bot = _FakeBot()

        def resp(content: str) -> MagicMock:
            r = MagicMock()
            r.json.return_value = {"message": {"content": content}}
            return r

        # First message establishes the conversation.
        with patch("requests.post", return_value=resp("First!")):
            await plugin.handle_command(bot, _bg_msg("chat hi"), "hello")
            for _ in range(200):
                if bot.sent:
                    break
                await asyncio.sleep(0.01)

        # Expire it from inactivity.
        conv = plugin._conversations["user@example.com"]
        conv._last_active = time.time() - 100

        # Second message's reply should carry the new-context note.
        with patch("requests.post", return_value=resp("Second")):
            await plugin.handle_command(bot, _bg_msg("chat hi"), "again?")
            for _ in range(200):
                if len(bot.sent) >= 2:
                    break
                await asyncio.sleep(0.01)

        assert len(bot.sent) == 2
        assert bot.sent[1][2].startswith("(New context started")
        assert bot.sent[1][2].endswith("Second")


def _tool_call_response(url: str = "https://kclug.org", call_id: str = "c1") -> MagicMock:
    """A model response that asks to call fetch_url."""
    resp = MagicMock()
    resp.raise_for_status = MagicMock()
    resp.json.return_value = {
        "message": {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": call_id,
                    "function": {"name": "fetch_url", "arguments": {"url": url}},
                }
            ],
        }
    }
    return resp


def _fetch_response(text: str) -> MagicMock:
    resp = MagicMock()
    resp.text = text
    resp.headers = {"Content-Type": "text/html"}
    resp.raise_for_status = MagicMock()
    return resp


class TestLLMUrlFetcher:
    """The chat model can read a web page via the fetch_url tool (#16)."""

    @pytest.mark.asyncio
    async def test_fetch_tool_offered_to_model(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        msg = _make_msg("chat")
        resp = MagicMock()
        resp.json.return_value = {"message": {"content": "Hi"}}
        resp.raise_for_status = MagicMock()
        with patch("requests.post", return_value=resp) as post:
            await plugin.handle_command(None, msg, "hello")
        tools = post.call_args[1]["json"]["tools"]
        assert any(t["function"]["name"] == "fetch_url" for t in tools)

    @pytest.mark.asyncio
    async def test_tool_loop_fetches_and_answers(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        msg = _make_msg("chat")
        final = MagicMock()
        final.json.return_value = {"message": {"content": "KCLUG is a Linux user group."}}
        final.raise_for_status = MagicMock()
        fetch_html = "<h1>Kansas City Linux User Group</h1>"

        with (
            patch("requests.post", side_effect=[_tool_call_response(), final]) as post,
            patch("requests.get", return_value=_fetch_response(fetch_html)) as get,
        ):
            result = await plugin.handle_command(None, msg, "check https://kclug.org")

        assert result == "KCLUG is a Linux user group."
        # The bot fetched the URL the model requested.
        get.assert_called_once()
        assert get.call_args[0][0] == "https://kclug.org"
        # The fetched content was fed back to the model as a tool message.
        second_messages = post.call_args_list[1][1]["json"]["messages"]
        tool_msgs = [m for m in second_messages if m.get("role") == "tool"]
        assert len(tool_msgs) == 1
        assert "Kansas City Linux User Group" in tool_msgs[0]["content"]

    @pytest.mark.asyncio
    async def test_fetch_error_is_reported_to_model(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        msg = _make_msg("chat")
        final = MagicMock()
        final.json.return_value = {"message": {"content": "That site is down."}}
        final.raise_for_status = MagicMock()

        with (
            patch(
                "requests.post",
                side_effect=[_tool_call_response("https://down.example"), final],
            ) as post,
            patch("requests.get", side_effect=requests.ConnectionError("nope")),
        ):
            result = await plugin.handle_command(None, msg, "check https://down.example")

        assert result == "That site is down."
        second_messages = post.call_args_list[1][1]["json"]["messages"]
        tool_msgs = [m for m in second_messages if m.get("role") == "tool"]
        assert tool_msgs and "down.example" in tool_msgs[0]["content"]

    @pytest.mark.asyncio
    async def test_stops_after_max_tool_iterations(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model", max_tool_iters=2)
        msg = _make_msg("chat")
        with (
            patch("requests.post", return_value=_tool_call_response("https://x.example")) as post,
            patch("requests.get", return_value=_fetch_response("<p>ok</p>")),
        ):
            result = await plugin.handle_command(None, msg, "check https://x.example")
        assert "limit" in result.lower() or "stopped" in result.lower()
        # Bounded by max_tool_iters model calls.
        assert post.call_count == 2

    @pytest.mark.asyncio
    async def test_fetch_url_rejects_non_http(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        result = await plugin._fetch_url("file:///etc/passwd")
        assert "http" in result.lower() or "supported" in result.lower()

    @pytest.mark.asyncio
    async def test_fetch_url_empty(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        result = await plugin._fetch_url("")
        assert "No URL" in result

    @pytest.mark.asyncio
    async def test_fetch_url_truncates(self):
        plugin = LLMPlugin(url="http://test:11434", model="test-model")
        plugin._max_fetch_chars = 10
        with patch("requests.get", return_value=_fetch_response("<p>" + "a" * 500 + "</p>")):
            result = await plugin._fetch_url("https://x.example")
        assert len(result) <= 10

    def test_html_to_text_strips_tags_and_scripts(self):
        raw = (
            "<html><head><style>.x{}</style></head>"
            "<body><h1>Title</h1><p>First para</p><script>evil()</script>"
            "<p>Second para</p></body></html>"
        )
        text = LLMPlugin._html_to_text(raw)
        assert "Title" in text and "First para" in text and "Second para" in text
        assert "<" not in text
        assert "evil()" not in text  # script removed
        assert ".x{}" not in text  # style removed
