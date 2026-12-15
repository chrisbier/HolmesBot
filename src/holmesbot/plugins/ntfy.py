"""ntfy notification plugin: push notifications to your phone."""

import asyncio
import logging
import os
from typing import Any

import requests

from holmesbot.plugins import Plugin

log = logging.getLogger(__name__)

DEFAULT_URL = "https://ntfy.sh"
TIMEOUT = 10


class NtfyPlugin(Plugin):
    """Plugin for sending push notifications via ntfy.

    Commands:
        notify <message>   — send a push notification to your phone
        notify             — send a default "ping" notification

    Configuration (environment variables):
        NTFY_URL: ntfy server URL (default: https://ntfy.sh)
        NTFY_TOPIC: Topic name (required)
        NTFY_AUTH: Optional auth token for private topics
        NTFY_PRIORITY: Notification priority 1-5 (default: 3)
    """

    description = "Push notifications via ntfy"

    def __init__(
        self,
        url: str | None = None,
        topic: str | None = None,
        auth: str | None = None,
        priority: int | None = None,
    ) -> None:
        self._url = (url or os.environ.get("NTFY_URL", DEFAULT_URL)).rstrip("/")
        self._topic = topic or os.environ.get("NTFY_TOPIC", "")
        self._auth = auth or os.environ.get("NTFY_AUTH", "")
        self._priority = priority or int(os.environ.get("NTFY_PRIORITY", "3"))

    def get_command_prefixes(self) -> list[str]:
        return ["notify"]

    async def handle_command(self, bot: Any, msg: dict[str, object], args: str) -> str | None:
        if not self._topic:
            return "Error: NTFY_TOPIC is not set."

        message = args.strip() or "🤖 HolmesBot ping"

        if len(message) > 200:
            message = message[:197] + "..."

        def _send() -> None:
            headers = {
                "Title": "HolmesBot",
                "Priority": str(self._priority),
                "Tags": "robot",
            }
            if self._auth:
                headers["Authorization"] = f"Bearer {self._auth}"

            resp = requests.post(
                f"{self._url}/{self._topic}",
                data=message.encode(),
                headers=headers,
                timeout=TIMEOUT,
            )
            resp.raise_for_status()

        try:
            await asyncio.to_thread(_send)
            log.info("ntfy notification sent: %.50s", message)
            return f"📱 Notified: {message}"
        except requests.ConnectionError:
            log.error("Cannot reach ntfy at %s", self._url)
            return "Could not reach ntfy server."
        except requests.Timeout:
            return "ntfy request timed out."
        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else "?"
            return f"ntfy error: {status}"
        except Exception:
            log.exception("ntfy notification failed")
            return "Notification failed."
