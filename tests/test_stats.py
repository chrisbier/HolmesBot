"""Tests for the Stats plugin and StatsStore."""

from unittest.mock import MagicMock

import pytest

from holmesbot.plugins.stats import StatsPlugin
from holmesbot.stats import StatsStore


def _make_msg(body: str = "stats", sender: str = "user@example.com"):
    return {"type": "chat", "body": body, "from": MagicMock(bare=sender)}


def _make_bot(plugins: list = None) -> MagicMock:
    bot = MagicMock()
    bot._plugins = plugins or []
    return bot


class TestStatsStore:
    """Test the StatsStore."""

    def test_empty_store(self, tmp_path):
        store = StatsStore(path=str(tmp_path / "stats.json"))
        assert store.counts == {}
        assert store.total() == 0

    def test_record_and_count(self, tmp_path):
        store = StatsStore(path=str(tmp_path / "stats.json"))
        store.record("weather")
        store.record("weather")
        store.record("calendar")
        assert store.counts == {"weather": 2, "calendar": 1}
        assert store.total() == 3

    def test_persistence(self, tmp_path):
        path = tmp_path / "stats.json"
        store1 = StatsStore(path=str(path))
        store1.record("weather")
        store1.record("chat")

        store2 = StatsStore(path=str(path))
        assert store2.counts == {"weather": 1, "chat": 1}

    def test_top(self, tmp_path):
        store = StatsStore(path=str(tmp_path / "stats.json"))
        store.record("a")
        store.record("a")
        store.record("a")
        store.record("b")
        store.record("c")
        store.record("c")

        top = store.top(2)
        assert top == [("a", 3), ("c", 2)]

    def test_top_limited(self, tmp_path):
        store = StatsStore(path=str(tmp_path / "stats.json"))
        for i in range(15):
            store.record(f"cmd{i}")
        top = store.top(5)
        assert len(top) == 5

    def test_last_used(self, tmp_path):
        store = StatsStore(path=str(tmp_path / "stats.json"))
        store.record("weather")
        assert "weather" in store.last_used
        assert store.last_used["weather"] > 0

    def test_corrupt_file(self, tmp_path):
        path = tmp_path / "stats.json"
        path.write_text("not json{{{")
        store = StatsStore(path=str(path))
        assert store.counts == {}


class TestStatsPlugin:
    """Test the StatsPlugin."""

    def test_command_prefixes(self, tmp_path):
        plugin = StatsPlugin(store=StatsStore(path=str(tmp_path / "s.json")))
        assert plugin.get_command_prefixes() == ["stats"]

    def test_description(self):
        assert "statistics" in StatsPlugin.description.lower()

    @pytest.mark.asyncio
    async def test_empty_stats(self, tmp_path):
        plugin = StatsPlugin(store=StatsStore(path=str(tmp_path / "s.json")))
        bot = _make_bot()
        msg = _make_msg()
        result = await plugin.handle_command(bot, msg, "")
        assert "No command usage" in result

    @pytest.mark.asyncio
    async def test_stats_with_data(self, tmp_path):
        store = StatsStore(path=str(tmp_path / "s.json"))
        store.record("weather")
        store.record("weather")
        store.record("chat")
        plugin = StatsPlugin(store=store)
        bot = _make_bot()
        msg = _make_msg()
        result = await plugin.handle_command(bot, msg, "")
        assert "Command usage" in result
        assert "3 total" in result
        assert "weather: 2" in result
        assert "chat: 1" in result

    @pytest.mark.asyncio
    async def test_stats_sorted_by_count(self, tmp_path):
        store = StatsStore(path=str(tmp_path / "s.json"))
        store.record("a")
        store.record("b")
        store.record("b")
        store.record("b")
        plugin = StatsPlugin(store=store)
        bot = _make_bot()
        msg = _make_msg()
        result = await plugin.handle_command(bot, msg, "")
        # b should appear before a (higher count)
        assert result.index("b: 3") < result.index("a: 1")

    @pytest.mark.asyncio
    async def test_stats_max_10(self, tmp_path):
        store = StatsStore(path=str(tmp_path / "s.json"))
        for i in range(15):
            store.record(f"cmd{i}")
        plugin = StatsPlugin(store=store)
        bot = _make_bot()
        msg = _make_msg()
        result = await plugin.handle_command(bot, msg, "")
        # Should show at most 10 commands
        lines = [line for line in result.split("\n") if line.strip().startswith("cmd")]
        assert len(lines) == 10
