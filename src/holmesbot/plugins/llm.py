"""LLM plugin using Ollama for chat completions."""

import asyncio
import logging
import os

import requests

from holmesbot.plugins import Plugin

log = logging.getLogger(__name__)


class LLMPlugin(Plugin):
    """Chat with a local LLM via Ollama.

    Trigger: chat <question>

    Configuration (environment variables):
        OLLAMA_URL: Base URL (default: http://localhost:11434)
        OLLAMA_MODEL: Default model (default: llama3.1)
        OLLAMA_SYSTEM_PROMPT: Optional system prompt prepended to conversations
    """

    description = "Chat with a local Ollama LLM"

    def __init__(
        self,
        url: str | None = None,
        model: str | None = None,
        system_prompt: str | None = None,
    ) -> None:
        self._url = (url or os.environ.get("OLLAMA_URL", "http://localhost:11434")).rstrip("/")
        self._model = model or os.environ.get("OLLAMA_MODEL", "llama3.1")
        self._system_prompt = system_prompt or os.environ.get("OLLAMA_SYSTEM_PROMPT", "")

    def get_command_prefixes(self) -> list[str]:
        return ["chat"]

    async def handle_command(self, bot: object, msg: dict[str, object], args: str) -> str | None:
        """Send a prompt to Ollama and return the response."""
        if not args:
            return f"Usage: chat <your question> (model: {self._model})"

        def _call_ollama() -> str:
            messages = []
            if self._system_prompt:
                messages.append({"role": "system", "content": self._system_prompt})
            messages.append({"role": "user", "content": args})

            response = requests.post(
                f"{self._url}/api/chat",
                json={
                    "model": self._model,
                    "messages": messages,
                    "stream": False,
                },
                timeout=120,
            )
            response.raise_for_status()
            data: dict[str, object] = response.json()
            message: dict[str, str] = data["message"]  # type: ignore[assignment]
            return message["content"].strip()

        log.info("LLM request: model=%s prompt=%.80s", self._model, args)
        try:
            result = await asyncio.to_thread(_call_ollama)
            log.info("LLM response: %.80s", result)
            return result or "No response from model."
        except requests.ConnectionError:
            log.error("Cannot reach Ollama at %s", self._url)
            return "Could not reach Ollama server."
        except requests.Timeout:
            log.error("Ollama request timed out")
            return "Ollama request timed out (120s)."
        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else "?"
            log.error("Ollama HTTP error: %s", status)
            return f"Ollama error: {status}"
        except Exception:
            log.exception("Ollama request failed")
            return "Ollama request failed."
