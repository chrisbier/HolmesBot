"""Stats plugin: show command usage statistics."""

from typing import Any

from holmesbot.plugins import Plugin
from holmesbot.stats import StatsStore


class StatsPlugin(Plugin):
    """Plugin that shows command usage statistics.

    Commands:
        stats — show command usage counts
    """

    description = "Command usage statistics"

    def __init__(self, store: StatsStore | None = None):
        self._store = store or StatsStore()

    def get_command_prefixes(self) -> list[str]:
        return ["stats"]

    async def handle_command(self, bot: Any, msg: dict[str, object], args: str) -> str | None:
        top = self._store.top(10)
        total = self._store.total()

        if not top:
            return "No command usage recorded yet."

        lines = [f"Command usage ({total} total):"]
        for cmd, count in top:
            lines.append(f"  {cmd}: {count}")
        return "\n".join(lines)
