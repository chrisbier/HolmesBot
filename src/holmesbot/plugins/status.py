"""Status plugin: report bot health (uptime, plugins, memory)."""

import os
import time
from typing import Any

from holmesbot.plugins import Plugin


class StatusPlugin(Plugin):
    """Plugin that reports bot status.

    Commands:
        ping    — quick liveness check
        status  — detailed status (uptime, plugins, memory)
    """

    description = "Bot health: ping, uptime, plugin count, memory"
    public = True

    def __init__(self) -> None:
        self._start_time = time.time()

    def get_command_prefixes(self) -> list[str]:
        return ["ping", "status"]

    async def handle_command(self, bot: Any, msg: dict[str, object], args: str) -> str | None:
        # Determine which prefix matched based on the original body
        body = str(msg.get("body", ""))
        if body.strip().lower().startswith("ping"):
            return "pong"
        return self._detailed_status(bot)

    def _detailed_status(self, bot: Any) -> str:
        uptime = time.time() - self._start_time
        plugins: list[Any] = getattr(bot, "_plugins", [])

        # Format uptime
        if uptime < 60:
            uptime_str = f"{int(uptime)}s"
        elif uptime < 3600:
            uptime_str = f"{int(uptime // 60)}m {int(uptime % 60)}s"
        elif uptime < 86400:
            uptime_str = f"{int(uptime // 3600)}h {int((uptime % 3600) // 60)}m"
        else:
            uptime_str = f"{int(uptime // 86400)}d {int((uptime % 86400) // 3600)}h"

        # Memory usage
        mem_str = "unknown"
        try:
            pid = os.getpid()
            with open(f"/proc/{pid}/status") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        mem_str = line.split()[1] + " " + line.split()[2]
                        break
        except (OSError, IndexError):
            pass

        lines = [
            "Bot status:",
            f"  Uptime: {uptime_str}",
            f"  Plugins: {len(plugins)}",
            f"  Memory: {mem_str}",
            f"  PID: {os.getpid()}",
        ]

        # List plugin names
        if plugins:
            names = [p.__class__.__name__ for p in plugins]
            lines.append(f"  Loaded: {', '.join(names)}")

        return "\n".join(lines)
