"""LLM plugin using Ollama for chat completions with multi-turn context."""

import asyncio
import html
import json
import logging
import os
import re
import time
import urllib.parse
from typing import Any

import requests

from holmesbot.plugins import Plugin

log = logging.getLogger(__name__)

# Tool the model can call to read a web page's current content. Without it the
# model has no web access and will falsely claim it can check a site (#16).
_FETCH_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "fetch_url",
        "description": (
            "Fetch a web page and return its text content. Use it to read a "
            "website's current content when asked to check, look at, or "
            "summarize a URL."
        ),
        "parameters": {
            "type": "object",
            "properties": {"url": {"type": "string", "description": "The http(s) URL to fetch."}},
            "required": ["url"],
        },
    },
}


class Conversation:
    """Per-user conversation state."""

    def __init__(self, max_messages: int = 10, idle_timeout: int = 1800) -> None:
        self._messages: list[dict[str, str]] = []
        self._max_messages = max_messages
        self._idle_timeout = idle_timeout
        self._last_active: float = time.time()

    @property
    def messages(self) -> list[dict[str, str]]:
        return list(self._messages)

    @property
    def is_expired(self) -> bool:
        return (time.time() - self._last_active) > self._idle_timeout

    def add_user(self, content: str) -> None:
        self._messages.append({"role": "user", "content": content})
        self._trim()
        self._last_active = time.time()

    def add_assistant(self, content: str) -> None:
        self._messages.append({"role": "assistant", "content": content})
        self._trim()
        self._last_active = time.time()

    def clear(self) -> None:
        self._messages = []
        self._last_active = time.time()

    def _trim(self) -> None:
        if len(self._messages) > self._max_messages:
            self._messages = self._messages[-self._max_messages :]


class LLMPlugin(Plugin):
    """Chat with a local LLM via Ollama.

    Supports multi-turn conversations with per-user context.

    Commands:
        chat <question>   — send a message (continues existing conversation)
        chat reset        — clear the conversation and start fresh

    Configuration (environment variables):
        OLLAMA_URL: Base URL (default: http://localhost:11434)
        OLLAMA_MODEL: Default model (default: llama3.1)
        OLLAMA_SYSTEM_PROMPT: Optional system prompt
        OLLAMA_MAX_MESSAGES: Max history messages (default: 10)
        OLLAMA_IDLE_TIMEOUT: Seconds before auto-reset (default: 1800)
    """

    description = "Chat with a local Ollama LLM (multi-turn; 'chat reset' clears context)"

    def __init__(
        self,
        url: str | None = None,
        model: str | None = None,
        system_prompt: str | None = None,
        max_messages: int | None = None,
        idle_timeout: int | None = None,
        max_tool_iters: int | None = None,
    ) -> None:
        self._url = (url or os.environ.get("OLLAMA_URL", "http://localhost:11434")).rstrip("/")
        self._model = model or os.environ.get("OLLAMA_MODEL", "llama3.1")
        self._system_prompt = system_prompt or os.environ.get("OLLAMA_SYSTEM_PROMPT", "")
        self._max_messages = max_messages or int(os.environ.get("OLLAMA_MAX_MESSAGES", "10"))
        self._idle_timeout = idle_timeout or int(os.environ.get("OLLAMA_IDLE_TIMEOUT", "1800"))
        # URL fetcher (tool calling) so the model can actually read a website.
        self._tools: list[dict[str, Any]] = [_FETCH_TOOL]
        self._max_tool_iters = max_tool_iters or int(os.environ.get("OLLAMA_MAX_TOOL_ITERS", "3"))
        self._max_fetch_chars = int(os.environ.get("OLLAMA_MAX_FETCH_CHARS", "8000"))
        self._fetch_timeout = int(os.environ.get("OLLAMA_FETCH_TIMEOUT", "20"))
        self._user_agent = "HolmesBot/1.0 (XMPP chatbot)"
        self._conversations: dict[str, Conversation] = {}
        # Strong references so background reply tasks are not garbage-collected.
        self._tasks: set[asyncio.Task[None]] = set()

    def get_command_prefixes(self) -> list[str]:
        return ["chat"]

    def _get_conversation(self, jid: str) -> tuple[Conversation, bool]:
        """Get or create a conversation for a user.

        Returns (conversation, restarted), where restarted is True when a
        fresh conversation replaced one that had expired from inactivity —
        i.e., a new context started without the user asking for it.
        """
        jid_lower = jid.lower()
        conv = self._conversations.get(jid_lower)
        restarted = conv is not None and conv.is_expired
        if conv is None or conv.is_expired:
            conv = Conversation(self._max_messages, self._idle_timeout)
            self._conversations[jid_lower] = conv
        return conv, restarted

    @staticmethod
    def _new_context_note(restarted: bool) -> str:
        """A short prefix shown when a context silently restarted from idle."""
        if not restarted:
            return ""
        return "(New context started — the previous conversation expired after inactivity.)\n\n"

    async def handle_command(self, bot: Any, msg: dict[str, object], args: str) -> str | None:
        """Handle a chat command with multi-turn context.

        When a bot is available the model call runs in the background, so the
        event loop keeps serving other messages. The immediate return value is
        an acknowledgement, and the model's answer is sent to the sender when
        it is ready. Without a bot (tests, direct calls) the answer is returned
        directly.
        """
        if not args:
            return (
                "Usage:\n"
                f"  chat <your question>  — continue the conversation (model: {self._model})\n"
                "  chat reset  — clear the conversation and start fresh"
            )

        jid = self._sender_jid(msg)
        conv, restarted = self._get_conversation(jid)

        # Handle reset command
        if args.strip().lower() == "reset":
            conv.clear()
            self._cleanup_expired()
            return "Conversation reset. Start a new one!"

        conv.add_user(args)
        note = self._new_context_note(restarted)

        if bot is None:
            result = await self._answer(conv, args)
            return f"{note}{result}"

        task = asyncio.create_task(self._reply_later(bot, msg, conv, args, note))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return "Thinking... I'll reply when the model is done."

    async def _reply_later(
        self,
        bot: Any,
        msg: dict[str, object],
        conv: Conversation,
        args: str,
        note: str = "",
    ) -> None:
        """Run the model call and send the answer back to the sender.

        Sends an XEP-0085 "composing" chat state so the client shows a live
        "typing…" indicator while the model works, then clears it with
        "active" once the reply is out (in a finally, so it always clears even
        if sending the reply fails).
        """
        # Build the reply JID from the sender's own JID type so this module
        # does not import slixmpp. Groupchat senders are reduced to the room.
        sender: Any = msg["from"]
        target = type(sender)(sender.bare)
        mtype = msg["type"]

        bot.set_typing(target, mtype, "composing")
        try:
            try:
                result = await self._answer(conv, args)
            except Exception:  # pylint: disable=broad-exception-caught
                # _answer handles expected errors itself; this guards the task
                # so a bug is logged instead of silently dropping the reply.
                log.exception("Chat reply task failed")
                result = "Ollama request failed."
            await bot.send_reply(target, mtype, f"{note}{result}")
        finally:
            bot.set_typing(target, mtype, "active")

    async def _answer(self, conv: Conversation, args: str) -> str:
        """Call Ollama (with the URL-fetcher tool) and return the reply text.

        The model may call ``fetch_url`` to read a web page; ``_chat_with_tools``
        executes those calls and feeds the content back until the model produces
        a final answer.
        """
        messages: list[dict[str, Any]] = []
        if self._system_prompt:
            messages.append({"role": "system", "content": self._system_prompt})
        messages.extend(conv.messages)

        log.info(
            "LLM request: model=%s history=%d prompt=%.80s",
            self._model,
            len(conv.messages),
            args,
        )
        try:
            result = await self._chat_with_tools(messages)
            log.info("LLM response: %.80s", result)
            if result:
                conv.add_assistant(result)
            self._cleanup_expired()
            return result or "No response from model."
        except requests.ConnectionError:
            log.error("Cannot reach Ollama at %s", self._url)
            conv.add_user("")  # Remove the pending user message
            return "Could not reach Ollama server."
        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else "?"
            log.error("Ollama HTTP error: %s", status)
            return f"Ollama error: {status}"
        except Exception:
            log.exception("Ollama request failed")
            return "Ollama request failed."

    async def _chat_with_tools(self, messages: list[dict[str, Any]]) -> str:
        """Run the model, executing fetch_url tool calls until a final answer.

        Stops when the model returns text with no tool calls, or after
        ``_max_tool_iters`` lookups (to bound the work and the latency).
        """
        working: list[dict[str, Any]] = list(messages)
        for _ in range(self._max_tool_iters):
            data = await asyncio.to_thread(self._call_ollama, working)
            message = data["message"]
            if not isinstance(message, dict):
                return ""
            tool_calls = message.get("tool_calls")
            if not isinstance(tool_calls, list) or not tool_calls:
                return str(message.get("content", "")).strip()
            # Feed the assistant's tool-call message and each result back.
            working.append(message)
            for tool_call in tool_calls:
                if not isinstance(tool_call, dict):
                    continue
                result = await self._run_tool(tool_call)
                working.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.get("id"),
                        "content": result,
                    }
                )
        return "(Stopped: reached the limit of web lookups — ask me to read one page.)"

    def _call_ollama(self, messages: list[dict[str, Any]]) -> dict[str, Any]:
        """Single Ollama chat completion (the caller runs it in a worker thread).

        No client-side timeout: slow local models may take minutes to respond,
        and cutting them off wastes the whole request. Connection and HTTP
        errors are handled by the caller.
        """
        response = requests.post(
            f"{self._url}/api/chat",
            json={
                "model": self._model,
                "messages": messages,
                "stream": False,
                "tools": self._tools,
            },
        )
        response.raise_for_status()
        data: dict[str, Any] = response.json()
        return data

    async def _run_tool(self, tool_call: dict[str, Any]) -> str:
        """Execute a single tool call and return its string result."""
        raw_fn = tool_call.get("function")
        if not isinstance(raw_fn, dict):
            return "Malformed tool call."
        name = str(raw_fn.get("name", ""))
        if name != "fetch_url":
            return f"Unknown tool: {name}"
        raw_args = raw_fn.get("arguments")
        if isinstance(raw_args, str):
            try:
                raw_args = json.loads(raw_args)
            except json.JSONDecodeError:
                raw_args = {}
        url = str(raw_args.get("url", "")) if isinstance(raw_args, dict) else ""
        return await self._fetch_url(url)

    async def _fetch_url(self, url: str) -> str:
        """Fetch a web page and return its text content, truncated.

        Never raises: failures are returned as a short message so the model can
        see what happened and respond appropriately.
        """
        if not url:
            return "No URL provided."
        scheme = urllib.parse.urlparse(url).scheme
        if scheme not in ("http", "https"):
            return f"Only http/https URLs can be fetched (got: {scheme or 'no scheme'})."

        def _do_fetch() -> str:
            resp = requests.get(
                url,
                headers={"User-Agent": self._user_agent},
                timeout=self._fetch_timeout,
            )
            resp.raise_for_status()
            return self._html_to_text(resp.text)[: self._max_fetch_chars]

        try:
            return await asyncio.to_thread(_do_fetch)
        except requests.ConnectionError:
            return f"Could not reach {url}."
        except requests.Timeout:
            return f"Timed out fetching {url}."
        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else "?"
            return f"Fetch failed: HTTP {status} for {url}."
        except Exception:
            log.exception("Fetch failed for %s", url)
            return f"Failed to fetch {url}."

    @staticmethod
    def _html_to_text(raw_html: str) -> str:
        """Convert HTML to readable plain text (best-effort, stdlib only)."""
        text = re.sub(r"(?is)<(script|style|noscript|template).*?>.*?</\1>", " ", raw_html)
        text = re.sub(
            r"(?i)</?(p|div|li|ul|ol|table|tr|h[1-6]|section|article|header|footer|br|blockquote|pre)[^>]*>",
            "\n",
            text,
        )
        text = re.sub(r"(?s)<[^>]+>", " ", text)
        text = html.unescape(text)
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r" ?\n ?", "\n", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    def _sender_jid(self, msg: dict[str, object]) -> str:
        from_obj = msg["from"]
        return str(getattr(from_obj, "bare"))

    def _cleanup_expired(self) -> None:
        """Remove expired conversations to prevent memory leaks."""
        expired = [jid for jid, conv in self._conversations.items() if conv.is_expired]
        for jid in expired:
            del self._conversations[jid]
        if expired:
            log.info("Cleaned up %d expired conversations", len(expired))
