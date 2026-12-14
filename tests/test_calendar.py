"""Tests for the calendar plugin."""

from datetime import date, datetime, timedelta
from unittest.mock import MagicMock, patch

from holmesbot.plugins.calendar import MAX_DAYS, CalendarPlugin


class TestCalendarPluginConfig:
    """Test configuration and argument parsing."""

    async def test_not_configured(self) -> None:
        plugin = CalendarPlugin()
        response = await plugin.handle_command(None, {"type": "chat"}, "")
        assert response is not None
        assert "not configured" in response

    async def test_invalid_days(self) -> None:
        url = "http://test"
        user = "user"
        pw = "pass"
        plugin = CalendarPlugin(url=url, username=user, password=pw)
        with patch("holmesbot.plugins.calendar.CalendarPlugin._get_events"):
            for bad_arg in ["abc", "0", "31", "-1"]:
                response = await plugin.handle_command(None, {"type": "chat"}, bad_arg)
                assert response is not None
                assert "number of days" in response

    async def test_valid_days(self) -> None:
        url = "http://test"
        user = "user"
        pw = "pass"
        plugin = CalendarPlugin(url=url, username=user, password=pw)
        with patch("holmesbot.plugins.calendar.CalendarPlugin._get_events", return_value="ok"):
            for good_arg in ["1", "3", "7", "30"]:
                response = await plugin.handle_command(None, {"type": "chat"}, good_arg)
                assert response == "ok"


class TestFormatEvents:
    """Test the _format_events static method."""

    @staticmethod
    def _make_event(dtstart: object, summary: object, dtend: object = None) -> MagicMock:
        """Create a mock caldav Event."""
        event = MagicMock()
        comp = MagicMock()
        event.icalendar_component = comp

        start_prop = MagicMock()
        start_prop.dt = dtstart

        def get_side_effect(key: str) -> object:
            if key == "DTSTART":
                return start_prop
            if key == "SUMMARY":
                return summary
            if key == "DTEND":
                if dtend is None:
                    return None
                end_prop = MagicMock()
                end_prop.dt = dtend
                return end_prop
            return None

        comp.get.side_effect = get_side_effect
        return event

    def test_no_events(self) -> None:
        result = CalendarPlugin._format_events([], 1)
        assert "No events scheduled for today" in result

    def test_no_events_multi_day(self) -> None:
        result = CalendarPlugin._format_events([], 3)
        assert "No events scheduled for the next 3 days" in result

    def test_single_event_today(self) -> None:
        now = datetime.now()
        event = self._make_event(now, "Standup")
        result = CalendarPlugin._format_events([event], 1)
        assert "Today's schedule:" in result
        assert "Standup" in result

    def test_event_outside_range(self) -> None:
        future = datetime.now() + timedelta(days=10)
        event = self._make_event(future, "Far Future")
        result = CalendarPlugin._format_events([event], 1)
        assert "No events scheduled" in result

    def test_all_day_event(self) -> None:
        today = date.today()
        event = self._make_event(today, "All Day Thing")
        result = CalendarPlugin._format_events([event], 1)
        assert "All day" in result
        assert "All Day Thing" in result

    def test_event_with_end_time(self) -> None:
        now = datetime.now().replace(minute=0, second=0, microsecond=0)
        end = now + timedelta(hours=1)
        event = self._make_event(now, "Meeting", dtend=end)
        result = CalendarPlugin._format_events([event], 1)
        assert "Meeting" in result
        assert now.strftime("%H:%M") in result
        assert end.strftime("%H:%M") in result

    def test_multi_day_header(self) -> None:
        now = datetime.now()
        event = self._make_event(now, "Event")
        result = CalendarPlugin._format_events([event], 3)
        assert "Schedule for next 3 days:" in result

    def test_no_summary(self) -> None:
        now = datetime.now()
        event = self._make_event(now, None)
        result = CalendarPlugin._format_events([event], 1)
        assert "(no title)" in result

    def test_max_days_constant(self) -> None:
        assert MAX_DAYS == 30


class TestCommandPrefixes:
    """Test command prefix registration."""

    def test_prefixes(self) -> None:
        plugin = CalendarPlugin()
        assert plugin.get_command_prefixes() == ["calendar"]
