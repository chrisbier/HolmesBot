"""Remind plugin: set, list, and clear reminders."""

import logging
from typing import Any

from holmesbot.plugins import Plugin
from holmesbot.reminders import ReminderStore, parse_when

log = logging.getLogger(__name__)


class RemindPlugin(Plugin):
    """Plugin for setting and managing reminders.

    Commands:
        remind <time> <message>   — set a reminder
        reminders                 — list your pending reminders
        reminders clear           — clear all your reminders

    Time formats: 5m, 2h, 1d, 14:30, 2026-12-20 09:00
    """

    description = "Set, list, and clear reminders"

    def __init__(self, store: ReminderStore | None = None):
        self._store = store or ReminderStore()

    def get_command_prefixes(self) -> list[str]:
        return ["remind", "reminders"]

    async def handle_command(self, bot: Any, msg: dict[str, object], args: str) -> str | None:
        """Dispatch based on args content.

        - Empty args → show list (or "No pending reminders")
        - 'clear' → clear this user's reminders
        - Otherwise → try to set a reminder
        """
        if not args:
            return self._handle_list(msg)

        if args == "clear" or args.startswith("clear "):
            return self._handle_clear(msg)

        return self._handle_set_reminder(args, msg)

    def _sender_jid(self, msg: dict[str, object]) -> str:
        from_obj = msg["from"]
        return str(getattr(from_obj, "bare"))

    def _handle_set_reminder(self, args: str, msg: dict[str, object]) -> str | None:
        if len(args.split(None, 2)) < 2:
            return (
                "Usage: remind <time> <message>\n"
                "  Time: 5m, 2h, 1d, 14:30, 2026-12-20 09:00\n"
                "  Examples:\n"
                "    remind 5m do the dishes\n"
                "    remind 14:30 call mom\n"
                "    remind 2h check the oven"
            )

        parts = args.split(None, 2)
        when_expr = parts[0]

        # Try parsing as a single token first
        due = parse_when(when_expr)
        if due is not None:
            message = " ".join(parts[1:])
        else:
            # Try combining first two tokens (e.g., "2026-12-20 09:00")
            if len(parts) >= 2:
                combined = f"{parts[0]} {parts[1]}"
                due = parse_when(combined)
                if due is not None:
                    message = parts[2] if len(parts) > 2 else ""
                else:
                    return (
                        f"Could not parse time: '{when_expr}'.\n"
                        "Try: 5m, 2h, 1d, 14:30, or 2026-12-20 09:00"
                    )
            else:
                return (
                    f"Could not parse time: '{when_expr}'.\n"
                    "Try: 5m, 2h, 1d, 14:30, or 2026-12-20 09:00"
                )

        if not message:
            return "No message provided. Usage: remind <time> <message>"

        jid = self._sender_jid(msg)
        self._store.add(jid, message, due)
        return f"\u23f0 Reminder set for {due.strftime('%Y-%m-%d %H:%M')}: {message}"

    def _handle_list(self, msg: dict[str, object]) -> str:
        jid = self._sender_jid(msg)
        rems = self._store.for_jid(jid)
        if not rems:
            return "No pending reminders."

        lines = ["Your reminders:"]
        for rem in sorted(rems, key=lambda r: r.due):
            lines.append(f"  \u23f0 {rem.due.strftime('%Y-%m-%d %H:%M')} \u2014 {rem.message}")
        return "\n".join(lines)

    def _handle_clear(self, msg: dict[str, object]) -> str:
        jid = self._sender_jid(msg)
        rems = self._store.for_jid(jid)
        if not rems:
            return "No pending reminders to clear."
        count = len(rems)
        for rem in rems:
            self._store.remove(rem.id)
        return f"Cleared {count} reminder(s)."
