"""Calendar plugin using a CALDAV server (Radicale).

Usage:
    - DM: "calendar" or "calendar 3"
    - MUC: "@HolmesBot calendar" or "@HolmesBot calendar 3"
    - "calendar" shows today's events
    - "calendar N" shows events for today through today+N-1 (N days total)

Configuration (environment variables):
    CALDAV_URL  — CALDAV server URL, e.g. http://localhost:5232/calendars/
    CALDAV_USER — CALDAV username
    CALDAV_PASS — CALDAV password
"""

import asyncio
import logging
import os
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any

from caldav.davclient import DAVClient

from . import Plugin

log = logging.getLogger(__name__)

MAX_DAYS = 30


class CalendarPlugin(Plugin):
    """Calendar plugin that reads events from a CALDAV server."""

    description = "CALDAV calendar events (today or next N days)"

    def __init__(
        self,
        url: str | None = None,
        username: str | None = None,
        password: str | None = None,
    ) -> None:
        self._url = url or os.environ.get("CALDAV_URL")
        self._username = username or os.environ.get("CALDAV_USER")
        self._password = password or os.environ.get("CALDAV_PASS")
        self._client: DAVClient | None = None

    def get_command_prefixes(self) -> list[str]:
        return ["calendar"]

    async def handle_command(self, bot: "Any", msg: dict[str, Any], args: str) -> str | None:
        if not self._url or not self._username or not self._password:
            return "Calendar is not configured. Set CALDAV_URL, CALDAV_USER, and CALDAV_PASS."

        days = 1
        if args.strip():
            try:
                days = int(args.strip())
                if days < 1 or days > MAX_DAYS:
                    return f"Please specify a number of days between 1 and {MAX_DAYS}."
            except ValueError:
                return "Please specify a number of days (e.g. 'calendar 3')."

        try:
            return await asyncio.to_thread(self._get_events, days)
        except Exception as exc:
            log.exception("Calendar plugin error")
            return f"Calendar lookup failed: {exc}"

    def _get_client(self) -> DAVClient:
        """Create or reuse the CALDAV client."""
        if self._client is None:
            self._client = DAVClient(
                self._url,
                username=self._username,
                password=self._password,
                require_tls=False,
            )
        return self._client

    def _get_events(self, days: int) -> str:
        """Fetch and format events for the given number of days (synchronous)."""
        client = self._get_client()
        principal = client.principal(self._username)  # type: ignore[no-untyped-call]
        calendars = principal.calendars()

        if not calendars:
            return "No calendars found on the CALDAV server."

        # Collect events from all calendars
        start = datetime.combine(date.today(), datetime.min.time())
        end = start + timedelta(days=days)

        all_events = []
        for cal in calendars:
            events = client.get_events(cal, start=start, end=end)
            all_events.extend(events)

        if not all_events:
            if days == 1:
                return "No events scheduled for today."
            return f"No events scheduled for the next {days} days."

        return self._format_events(all_events, days)

    @staticmethod
    def _format_events(events: list[Any], days: int) -> str:
        """Format events grouped by day, sorted by time."""
        today = date.today()
        by_day: dict[date, list[str]] = defaultdict(list)

        for event in events:
            comp = event.icalendar_component
            if comp is None:
                continue

            dtstart_prop = comp.get("DTSTART")
            if dtstart_prop is None:
                continue

            start_val = dtstart_prop.dt
            # Normalise to a date for grouping
            if isinstance(start_val, datetime):
                event_date = start_val.date()
            else:
                event_date = start_val  # already a date (all-day event)

            if not (today <= event_date < today + timedelta(days=days)):
                continue

            summary_prop = comp.get("SUMMARY")
            summary = str(summary_prop) if summary_prop else "(no title)"

            dtend_prop = comp.get("DTEND")

            # Build the time label
            if isinstance(start_val, datetime):
                time_str = start_val.strftime("%H:%M")
                if dtend_prop is not None:
                    end_val = dtend_prop.dt
                    if isinstance(end_val, datetime):
                        time_str += " - " + end_val.strftime("%H:%M")
            else:
                time_str = "All day"

            by_day[event_date].append(f"{time_str} {summary}")

        if not by_day:
            if days == 1:
                return "No events scheduled for today."
            return f"No events scheduled for the next {days} days."

        header = "Today's schedule:" if days == 1 else f"Schedule for next {days} days:"
        lines = [header]
        for day in sorted(by_day):
            day_label = "Today" if day == today else day.strftime("%a %b %d")
            lines.append(f"\n{day_label}:")
            for item in sorted(by_day[day]):
                lines.append(f"  {item}")

        return "\n".join(lines)
