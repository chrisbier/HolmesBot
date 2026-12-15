"""Reminder storage and scheduling for HolmesBot.

Reminders are stored in a JSON file and checked by a background
asyncio task that fires DMs when they come due.
"""

import asyncio
import json
import logging
import os
import re
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

DEFAULT_FILE = os.environ.get("REMINDERS_FILE", "reminders.json")
CHECK_INTERVAL = 30  # seconds between due-checks
HEARTBEAT_FILE = os.environ.get("HEARTBEAT_FILE", "heartbeat")


@dataclass
class Reminder:
    """A single scheduled reminder."""

    id: str
    jid: str
    message: str
    due: datetime
    created: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> dict[str, str]:
        return {
            "id": self.id,
            "jid": self.jid,
            "message": self.message,
            "due": self.due.isoformat(),
            "created": self.created.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, str]) -> "Reminder":
        return cls(
            id=data["id"],
            jid=data["jid"],
            message=data["message"],
            due=datetime.fromisoformat(data["due"]),
            created=datetime.fromisoformat(data["created"]),
        )


class ReminderStore:
    """Load/save reminders to a JSON file."""

    def __init__(self, path: str | None = None):
        self._path = Path(path or DEFAULT_FILE)
        self._reminders: list[Reminder] = []
        self._load()

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            raw = json.loads(self._path.read_text())
            if isinstance(raw, list):
                self._reminders = [
                    Reminder.from_dict(item) for item in raw if isinstance(item, dict)
                ]
        except (json.JSONDecodeError, KeyError, ValueError) as e:
            log.warning("Failed to load reminders file: %s", e)
            self._reminders = []

    def save(self) -> None:
        data = [r.to_dict() for r in self._reminders]
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(data, indent=2))

    @property
    def reminders(self) -> list[Reminder]:
        return list(self._reminders)

    def add(self, jid: str, message: str, due: datetime) -> Reminder:
        rem = Reminder(
            id=uuid.uuid4().hex[:8],
            jid=jid,
            message=message,
            due=due,
        )
        self._reminders.append(rem)
        self.save()
        return rem

    def remove(self, rem_id: str) -> bool:
        before = len(self._reminders)
        self._reminders = [r for r in self._reminders if r.id != rem_id]
        removed = len(self._reminders) < before
        if removed:
            self.save()
        return removed

    def clear(self) -> int:
        count = len(self._reminders)
        self._reminders = []
        self.save()
        return count

    def due(self, now: datetime | None = None) -> list[Reminder]:
        """Return reminders that are due (and remove them)."""
        now = now or datetime.now()
        due_rems = [r for r in self._reminders if r.due <= now]
        if due_rems:
            due_ids = {r.id for r in due_rems}
            self._reminders = [r for r in self._reminders if r.id not in due_ids]
            self.save()
        return due_rems

    def for_jid(self, jid: str) -> list[Reminder]:
        """Return pending reminders for a specific JID (case-insensitive)."""
        jid_lower = jid.lower()
        return [r for r in self._reminders if r.jid.lower() == jid_lower]


# --- Time parsing ---

_RELATIVE_RE = re.compile(
    r"^(\d+)\s*(m|min|mins|minute|minutes|h|hr|hrs|hour|hours|d|day|days)$",
    re.IGNORECASE,
)
_TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})$")
_DATETIME_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\s+(\d{1,2}):(\d{2})$")


def parse_when(expr: str, now: datetime | None = None) -> datetime | None:
    """Parse a time expression into a datetime.

    Supports:
      - Relative: 5m, 2h, 1d (minutes, hours, days from now)
      - Time today/tomorrow: 14:30
      - Absolute: 2026-12-20 09:00

    Returns None if the expression cannot be parsed.
    """
    now = now or datetime.now()
    expr = expr.strip()

    # Relative: 5m, 2h, 1d
    m = _RELATIVE_RE.match(expr)
    if m:
        amount = int(m.group(1))
        unit = m.group(2).lower()
        if unit.startswith("m"):
            return now + timedelta(minutes=amount)
        if unit.startswith("h"):
            return now + timedelta(hours=amount)
        if unit.startswith("d"):
            return now + timedelta(days=amount)
        return None

    # Time: 14:30 (today, or tomorrow if already past)
    m = _TIME_RE.match(expr)
    if m:
        hour, minute = int(m.group(1)), int(m.group(2))
        if hour > 23 or minute > 59:
            return None
        candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate <= now:
            candidate += timedelta(days=1)
        return candidate

    # Absolute datetime: 2026-12-20 09:00
    m = _DATETIME_RE.match(expr)
    if m:
        try:
            return datetime(
                int(m.group(1)[:4]),
                int(m.group(1)[5:7]),
                int(m.group(1)[8:10]),
                int(m.group(2)),
                int(m.group(3)),
            )
        except ValueError:
            return None

    return None


# --- Background checker ---


async def run_reminder_checker(
    store: ReminderStore,
    send_fn: Any,
    stop_event: asyncio.Event | None = None,
) -> None:
    """Background task that checks for due reminders and sends DMs.

    Args:
        store: The ReminderStore to check.
        send_fn: An async callable (jid: str, message: str) -> None.
        stop_event: Optional event to stop the checker.
    """
    while True:
        if stop_event and stop_event.is_set():
            break
        due_rems = store.due()
        for rem in due_rems:
            try:
                await send_fn(rem.jid, f"\u23f0 Reminder: {rem.message}")
                log.info("Sent reminder %s to %s", rem.id, rem.jid)
            except Exception:
                log.exception("Failed to send reminder %s", rem.id)
        # Write heartbeat file (used by Docker HEALTHCHECK)
        try:
            await asyncio.to_thread(Path(HEARTBEAT_FILE).write_text, str(time.time()))
        except OSError:
            pass
        await asyncio.sleep(CHECK_INTERVAL)
