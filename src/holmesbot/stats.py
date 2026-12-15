"""Command usage stats tracking."""

import json
import logging
import os
import time
from pathlib import Path

log = logging.getLogger(__name__)

STATS_FILE = os.environ.get("STATS_FILE", "stats.json")


class StatsStore:
    """Track command usage counts in a JSON file."""

    def __init__(self, path: str | None = None):
        self._path = Path(path or STATS_FILE)
        self._counts: dict[str, int] = {}
        self._last_used: dict[str, float] = {}
        self._load()

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            raw = json.loads(self._path.read_text())
            if isinstance(raw, dict):
                self._counts = raw.get("counts", {})
                self._last_used = {k: float(v) for k, v in raw.get("last_used", {}).items()}
        except (json.JSONDecodeError, ValueError, TypeError) as e:
            log.warning("Failed to load stats file: %s", e)

    def save(self) -> None:
        data = {"counts": self._counts, "last_used": self._last_used}
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(data, indent=2))

    def record(self, command: str) -> None:
        """Record a command invocation."""
        self._counts[command] = self._counts.get(command, 0) + 1
        self._last_used[command] = time.time()
        self.save()

    @property
    def counts(self) -> dict[str, int]:
        return dict(self._counts)

    @property
    def last_used(self) -> dict[str, float]:
        return dict(self._last_used)

    def top(self, n: int = 10) -> list[tuple[str, int]]:
        """Return the top N most-used commands."""
        sorted_cmds = sorted(self._counts.items(), key=lambda x: x[1], reverse=True)
        return sorted_cmds[:n]

    def total(self) -> int:
        """Return total command invocations."""
        return sum(self._counts.values())
