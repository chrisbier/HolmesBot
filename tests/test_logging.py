"""Tests for structured logging configuration."""

import json
import logging
from io import StringIO


class TestJsonFormatter:
    """Test the JSON log formatter."""

    def _get_formatter(self):
        from holmesbot.holmesbot import _JsonFormatter

        return _JsonFormatter()

    def test_basic_format(self):
        formatter = self._get_formatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="",
            lineno=1,
            msg="Hello world",
            args=(),
            exc_info=None,
        )
        output = formatter.format(record)
        data = json.loads(output)
        assert data["level"] == "INFO"
        assert data["logger"] == "test"
        assert data["msg"] == "Hello world"
        assert "ts" in data

    def test_error_level(self):
        formatter = self._get_formatter()
        record = logging.LogRecord(
            name="test",
            level=logging.ERROR,
            pathname="",
            lineno=1,
            msg="Something failed",
            args=(),
            exc_info=None,
        )
        output = formatter.format(record)
        data = json.loads(output)
        assert data["level"] == "ERROR"

    def test_formatted_message(self):
        formatter = self._get_formatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="",
            lineno=1,
            msg="Value is %d",
            args=(42,),
            exc_info=None,
        )
        output = formatter.format(record)
        data = json.loads(output)
        assert data["msg"] == "Value is 42"

    def test_exception_included(self):
        formatter = self._get_formatter()
        try:
            raise ValueError("test error")
        except ValueError:
            import sys

            exc_info = sys.exc_info()
        record = logging.LogRecord(
            name="test",
            level=logging.ERROR,
            pathname="",
            lineno=1,
            msg="Failed",
            args=(),
            exc_info=exc_info,
        )
        output = formatter.format(record)
        data = json.loads(output)
        assert "exc" in data
        assert "ValueError" in data["exc"]

    def test_no_exception_key(self):
        formatter = self._get_formatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="",
            lineno=1,
            msg="ok",
            args=(),
            exc_info=None,
        )
        output = formatter.format(record)
        data = json.loads(output)
        assert "exc" not in data

    def test_timestamp_format(self):
        formatter = self._get_formatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="",
            lineno=1,
            msg="test",
            args=(),
            exc_info=None,
        )
        output = formatter.format(record)
        data = json.loads(output)
        # Should be ISO-like: 2026-12-14T12:00:00
        assert "T" in data["ts"]


class TestConfigureLogging:
    """Test the _configure_logging function."""

    def test_default_text_format(self, monkeypatch):
        monkeypatch.setenv("LOG_LEVEL", "DEBUG")
        monkeypatch.delenv("LOG_FORMAT", raising=False)

        from holmesbot.holmesbot import _configure_logging

        _configure_logging()
        root = logging.getLogger()
        # Should have a handler with text format
        assert len(root.handlers) > 0

    def test_json_format(self, monkeypatch):
        monkeypatch.setenv("LOG_LEVEL", "INFO")
        monkeypatch.setenv("LOG_FORMAT", "json")

        # Clear existing handlers
        root = logging.getLogger()
        root.handlers.clear()

        from holmesbot.holmesbot import _configure_logging

        _configure_logging()
        # Verify the handler uses JSON formatter
        handler = root.handlers[-1]
        from holmesbot.holmesbot import _JsonFormatter

        assert isinstance(handler.formatter, _JsonFormatter)

    def test_log_level_debug(self, monkeypatch):
        monkeypatch.setenv("LOG_LEVEL", "DEBUG")
        monkeypatch.delenv("LOG_FORMAT", raising=False)

        root = logging.getLogger()
        root.handlers.clear()

        from holmesbot.holmesbot import _configure_logging

        _configure_logging()
        assert logging.getLogger().level == logging.DEBUG

    def test_log_level_warning(self, monkeypatch):
        monkeypatch.setenv("LOG_LEVEL", "WARNING")
        monkeypatch.delenv("LOG_FORMAT", raising=False)

        root = logging.getLogger()
        root.handlers.clear()

        from holmesbot.holmesbot import _configure_logging

        _configure_logging()
        assert logging.getLogger().level == logging.WARNING

    def test_invalid_level_defaults_to_info(self, monkeypatch):
        monkeypatch.setenv("LOG_LEVEL", "NOT_A_LEVEL")
        monkeypatch.delenv("LOG_FORMAT", raising=False)

        root = logging.getLogger()
        root.handlers.clear()

        from holmesbot.holmesbot import _configure_logging

        _configure_logging()
        assert logging.getLogger().level == logging.INFO

    def test_json_output_parseable(self, monkeypatch):
        """End-to-end: log a message and verify JSON output."""
        monkeypatch.setenv("LOG_LEVEL", "INFO")
        monkeypatch.setenv("LOG_FORMAT", "json")

        root = logging.getLogger()
        root.handlers.clear()

        from holmesbot.holmesbot import _JsonFormatter

        buffer = StringIO()
        handler = logging.StreamHandler(buffer)
        handler.setFormatter(_JsonFormatter())
        root.handlers = [handler]
        root.level = logging.INFO

        logging.getLogger("test").info("hello json")

        output = buffer.getvalue().strip()
        data = json.loads(output)
        assert data["msg"] == "hello json"
        assert data["level"] == "INFO"
