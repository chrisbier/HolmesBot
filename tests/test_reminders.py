"""Tests for the reminder system (storage, time parsing, plugin)."""

import asyncio
from datetime import datetime, timedelta
from unittest.mock import MagicMock

import pytest

from holmesbot.plugins.remind import RemindPlugin
from holmesbot.reminders import ReminderStore, parse_when, run_reminder_checker


def _make_msg(body: str = "test", sender: str = "user@example.com"):
    return {"type": "chat", "body": body, "from": MagicMock(bare=sender)}


class TestParseWhen:
    """Test time expression parsing."""

    def test_relative_minutes(self):
        now = datetime(2026, 12, 14, 12, 0, 0)
        result = parse_when("5m", now=now)
        assert result == now + timedelta(minutes=5)

    def test_relative_minutes_word(self):
        now = datetime(2026, 12, 14, 12, 0, 0)
        result = parse_when("10 minutes", now=now)
        assert result == now + timedelta(minutes=10)

    def test_relative_hours(self):
        now = datetime(2026, 12, 14, 12, 0, 0)
        result = parse_when("2h", now=now)
        assert result == now + timedelta(hours=2)

    def test_relative_hours_word(self):
        now = datetime(2026, 12, 14, 12, 0, 0)
        result = parse_when("3 hours", now=now)
        assert result == now + timedelta(hours=3)

    def test_relative_days(self):
        now = datetime(2026, 12, 14, 12, 0, 0)
        result = parse_when("1d", now=now)
        assert result == now + timedelta(days=1)

    def test_relative_days_word(self):
        now = datetime(2026, 12, 14, 12, 0, 0)
        result = parse_when("2 days", now=now)
        assert result == now + timedelta(days=2)

    def test_time_today_future(self):
        now = datetime(2026, 12, 14, 9, 0, 0)
        result = parse_when("14:30", now=now)
        assert result == datetime(2026, 12, 14, 14, 30, 0)

    def test_time_today_past(self):
        now = datetime(2026, 12, 14, 15, 0, 0)
        result = parse_when("14:30", now=now)
        assert result == datetime(2026, 12, 15, 14, 30, 0)

    def test_time_midnight(self):
        now = datetime(2026, 12, 14, 12, 0, 0)
        result = parse_when("00:30", now=now)
        assert result == datetime(2026, 12, 15, 0, 30, 0)

    def test_time_invalid_hour(self):
        assert parse_when("25:00") is None

    def test_time_invalid_minute(self):
        assert parse_when("14:60") is None

    def test_absolute_datetime(self):
        result = parse_when("2026-12-20 09:00")
        assert result == datetime(2026, 12, 20, 9, 0, 0)

    def test_absolute_datetime_invalid_date(self):
        assert parse_when("2026-13-45 09:00") is None

    def test_unparseable(self):
        assert parse_when("hello") is None
        assert parse_when("") is None
        assert parse_when("someday") is None

    def test_case_insensitive_units(self):
        now = datetime(2026, 12, 14, 12, 0, 0)
        assert parse_when("5M", now=now) == now + timedelta(minutes=5)
        assert parse_when("2H", now=now) == now + timedelta(hours=2)
        assert parse_when("1D", now=now) == now + timedelta(days=1)


class TestReminderStore:
    """Test the ReminderStore."""

    def test_empty_store(self, tmp_path):
        store = ReminderStore(path=str(tmp_path / "rem.json"))
        assert store.reminders == []

    def test_add_and_list(self, tmp_path):
        store = ReminderStore(path=str(tmp_path / "rem.json"))
        due = datetime(2026, 12, 14, 18, 0, 0)
        rem = store.add("user@example.com", "test msg", due)
        assert rem.jid == "user@example.com"
        assert rem.message == "test msg"
        assert rem.due == due
        assert len(store.reminders) == 1

    def test_persistence(self, tmp_path):
        path = tmp_path / "rem.json"
        store1 = ReminderStore(path=str(path))
        store1.add("user@example.com", "persisted", datetime(2026, 12, 15, 9, 0))

        store2 = ReminderStore(path=str(path))
        assert len(store2.reminders) == 1
        assert store2.reminders[0].message == "persisted"

    def test_remove(self, tmp_path):
        store = ReminderStore(path=str(tmp_path / "rem.json"))
        rem = store.add("user@example.com", "to remove", datetime(2026, 12, 15, 9, 0))
        assert store.remove(rem.id) is True
        assert len(store.reminders) == 0
        assert store.remove("nonexistent") is False

    def test_clear(self, tmp_path):
        store = ReminderStore(path=str(tmp_path / "rem.json"))
        store.add("a@x.com", "msg1", datetime(2026, 12, 15, 9, 0))
        store.add("b@x.com", "msg2", datetime(2026, 12, 15, 10, 0))
        count = store.clear()
        assert count == 2
        assert len(store.reminders) == 0

    def test_due(self, tmp_path):
        store = ReminderStore(path=str(tmp_path / "rem.json"))
        now = datetime(2026, 12, 14, 12, 0, 0)
        store.add("a@x.com", "due now", now - timedelta(seconds=1))
        store.add("b@x.com", "not yet", now + timedelta(hours=1))

        due_rems = store.due(now=now)
        assert len(due_rems) == 1
        assert due_rems[0].message == "due now"
        assert len(store.reminders) == 1

    def test_for_jid_case_insensitive(self, tmp_path):
        store = ReminderStore(path=str(tmp_path / "rem.json"))
        store.add("User@Example.com", "msg", datetime(2026, 12, 15, 9, 0))
        rems = store.for_jid("user@example.com")
        assert len(rems) == 1

    def test_corrupt_file(self, tmp_path):
        path = tmp_path / "rem.json"
        path.write_text("not json{{{")
        store = ReminderStore(path=str(path))
        assert store.reminders == []


class TestRemindPlugin:
    """Test the RemindPlugin."""

    def test_command_prefixes(self, tmp_path):
        plugin = RemindPlugin(store=ReminderStore(path=str(tmp_path / "rem.json")))
        assert plugin.get_command_prefixes() == ["remind", "reminders"]

    @pytest.mark.asyncio
    async def test_empty_args_shows_list(self, tmp_path):
        plugin = RemindPlugin(store=ReminderStore(path=str(tmp_path / "rem.json")))
        msg = _make_msg()
        result = await plugin.handle_command(None, msg, "")
        assert "No pending reminders" in result

    @pytest.mark.asyncio
    async def test_set_reminder_relative(self, tmp_path):
        plugin = RemindPlugin(store=ReminderStore(path=str(tmp_path / "rem.json")))
        msg = _make_msg()
        result = await plugin.handle_command(None, msg, "5m do the dishes")
        assert "Reminder set" in result
        assert "do the dishes" in result
        assert len(plugin._store.reminders) == 1

    @pytest.mark.asyncio
    async def test_set_reminder_time(self, tmp_path):
        plugin = RemindPlugin(store=ReminderStore(path=str(tmp_path / "rem.json")))
        msg = _make_msg()
        result = await plugin.handle_command(None, msg, "14:30 call mom")
        assert "Reminder set" in result
        assert "14:30" in result

    @pytest.mark.asyncio
    async def test_set_reminder_absolute(self, tmp_path):
        plugin = RemindPlugin(store=ReminderStore(path=str(tmp_path / "rem.json")))
        msg = _make_msg()
        result = await plugin.handle_command(None, msg, "2026-12-20 09:00 dentist")
        assert "Reminder set" in result
        assert "dentist" in result

    @pytest.mark.asyncio
    async def test_set_reminder_invalid_time(self, tmp_path):
        plugin = RemindPlugin(store=ReminderStore(path=str(tmp_path / "rem.json")))
        msg = _make_msg()
        result = await plugin.handle_command(None, msg, "someday do stuff")
        assert "Could not parse time" in result

    @pytest.mark.asyncio
    async def test_set_reminder_no_message(self, tmp_path):
        plugin = RemindPlugin(store=ReminderStore(path=str(tmp_path / "rem.json")))
        msg = _make_msg()
        result = await plugin.handle_command(None, msg, "5m")
        assert "Usage" in result

    @pytest.mark.asyncio
    async def test_list_with_reminders(self, tmp_path):
        plugin = RemindPlugin(store=ReminderStore(path=str(tmp_path / "rem.json")))
        msg = _make_msg()
        await plugin.handle_command(None, msg, "5m test reminder")
        result = await plugin.handle_command(None, msg, "")
        assert "Your reminders" in result
        assert "test reminder" in result

    @pytest.mark.asyncio
    async def test_clear_reminders(self, tmp_path):
        plugin = RemindPlugin(store=ReminderStore(path=str(tmp_path / "rem.json")))
        msg = _make_msg()
        await plugin.handle_command(None, msg, "5m to clear")
        result = await plugin.handle_command(None, msg, "clear")
        assert "Cleared 1" in result
        assert len(plugin._store.reminders) == 0

    @pytest.mark.asyncio
    async def test_clear_no_reminders(self, tmp_path):
        plugin = RemindPlugin(store=ReminderStore(path=str(tmp_path / "rem.json")))
        msg = _make_msg()
        result = await plugin.handle_command(None, msg, "clear")
        assert "No pending" in result

    @pytest.mark.asyncio
    async def test_reminder_per_user(self, tmp_path):
        """Each user only sees their own reminders."""
        plugin = RemindPlugin(store=ReminderStore(path=str(tmp_path / "rem.json")))
        msg_a = _make_msg(sender="a@example.com")
        msg_b = _make_msg(sender="b@example.com")
        await plugin.handle_command(None, msg_a, "5m a's reminder")
        await plugin.handle_command(None, msg_b, "5m b's reminder")

        list_a = await plugin.handle_command(None, msg_a, "")
        list_b = await plugin.handle_command(None, msg_b, "")
        assert "a's reminder" in list_a
        assert "b's reminder" not in list_a
        assert "b's reminder" in list_b
        assert "a's reminder" not in list_b


class TestReminderChecker:
    """Test the background reminder checker."""

    @pytest.mark.asyncio
    async def test_sends_due_reminders(self, tmp_path):
        store = ReminderStore(path=str(tmp_path / "rem.json"))
        now = datetime.now()
        store.add("user@example.com", "test due", now - timedelta(seconds=1))
        store.add("other@example.com", "not due", now + timedelta(hours=1))

        sent = []

        async def send_fn(jid: str, message: str) -> None:
            sent.append((jid, message))

        stop = asyncio.Event()
        task = asyncio.create_task(run_reminder_checker(store, send_fn, stop))
        await asyncio.sleep(0.1)
        stop.set()
        await asyncio.sleep(0.1)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

        assert len(sent) == 1
        assert sent[0][0] == "user@example.com"
        assert "test due" in sent[0][1]

    @pytest.mark.asyncio
    async def test_no_due_reminders(self, tmp_path):
        store = ReminderStore(path=str(tmp_path / "rem.json"))
        store.add("user@example.com", "future", datetime.now() + timedelta(hours=1))

        sent = []

        async def send_fn(jid: str, message: str) -> None:
            sent.append((jid, message))

        stop = asyncio.Event()
        task = asyncio.create_task(run_reminder_checker(store, send_fn, stop))
        await asyncio.sleep(0.1)
        stop.set()
        await asyncio.sleep(0.1)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

        assert sent == []
