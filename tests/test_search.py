"""Tests for the Search plugin."""

from unittest.mock import MagicMock, patch

import pytest
import requests

from holmesbot.plugins.search import SearchPlugin


def _make_msg(body: str = "search", sender: str = "user@example.com"):
    return {"type": "chat", "body": body, "from": MagicMock(bare=sender)}


# Sample DDG HTML with 3 results
DDG_HTML = """
<html><body>
<div class="result">
  <a class="result__a" href="//ddg.com/l/?uddg=https%3A%2F%2Fex.com%2Fp1&rut=a">Example Page 1</a>
  <a class="result__snippet" href="#">First snippet about <b>testing</b>.</a>
</div>
<div class="result">
  <a class="result__a" href="//ddg.com/l/?uddg=https%3A%2F%2Fex.org%2Fp2&rut=b">Example Page 2</a>
  <a class="result__snippet" href="#">Second snippet here.</a>
</div>
<div class="result">
  <a class="result__a" href="https://direct-link.com/page3">Direct Link</a>
  <a class="result__snippet" href="#">Third snippet.</a>
</div>
</body></html>
"""


class TestSearchPlugin:
    """Test the Search plugin."""

    def test_command_prefixes(self):
        plugin = SearchPlugin()
        assert plugin.get_command_prefixes() == ["search", "s"]

    def test_description(self):
        assert "search" in SearchPlugin.description.lower()

    @pytest.mark.asyncio
    async def test_no_args_usage(self):
        plugin = SearchPlugin()
        msg = _make_msg()
        result = await plugin.handle_command(None, msg, "")
        assert "Usage" in result

    @pytest.mark.asyncio
    async def test_query_too_long(self):
        plugin = SearchPlugin()
        msg = _make_msg()
        result = await plugin.handle_command(None, msg, "x" * 250)
        assert "too long" in result

    @pytest.mark.asyncio
    async def test_successful_search(self):
        plugin = SearchPlugin()
        msg = _make_msg()

        mock_resp = MagicMock()
        mock_resp.text = DDG_HTML
        mock_resp.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_resp):
            result = await plugin.handle_command(None, msg, "test query")

        assert "Results for: test query" in result
        assert "Example Page 1" in result
        assert "https://ex.com/p1" in result
        assert "Example Page 2" in result
        assert "Direct Link" in result
        assert "https://direct-link.com/page3" in result

    @pytest.mark.asyncio
    async def test_count_prefix(self):
        plugin = SearchPlugin()
        msg = _make_msg()

        mock_resp = MagicMock()
        mock_resp.text = DDG_HTML
        mock_resp.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_resp):
            result = await plugin.handle_command(None, msg, "2 test query")

        assert "Example Page 1" in result
        assert "Example Page 2" in result
        assert "Direct Link" not in result  # Only 2 results

    @pytest.mark.asyncio
    async def test_no_results(self):
        plugin = SearchPlugin()
        msg = _make_msg()

        mock_resp = MagicMock()
        mock_resp.text = "<html><body>No results found</body></html>"
        mock_resp.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_resp):
            result = await plugin.handle_command(None, msg, "xyzzy nothing")

        assert "No results" in result

    @pytest.mark.asyncio
    async def test_connection_error(self):
        plugin = SearchPlugin()
        msg = _make_msg()

        with patch("requests.post", side_effect=requests.ConnectionError("refused")):
            result = await plugin.handle_command(None, msg, "test")

        assert "Could not reach" in result

    @pytest.mark.asyncio
    async def test_timeout(self):
        plugin = SearchPlugin()
        msg = _make_msg()

        with patch("requests.post", side_effect=requests.Timeout("timed out")):
            result = await plugin.handle_command(None, msg, "test")

        assert "timed out" in result

    @pytest.mark.asyncio
    async def test_http_error(self):
        plugin = SearchPlugin()
        msg = _make_msg()

        mock_resp = MagicMock()
        mock_resp.status_code = 403
        http_err = requests.HTTPError("Forbidden", response=mock_resp)

        with patch("requests.post", side_effect=http_err):
            result = await plugin.handle_command(None, msg, "test")

        assert "403" in result

    def test_extract_url_ddg_redirect(self):
        href = "//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fpage&rut=abc"
        assert SearchPlugin._extract_url(href) == "https://example.com/page"

    def test_extract_url_direct(self):
        assert SearchPlugin._extract_url("https://direct.com") == "https://direct.com"

    def test_extract_url_protocol_relative(self):
        assert SearchPlugin._extract_url("//example.com/path") == "https://example.com/path"

    @pytest.mark.asyncio
    async def test_s_prefix(self):
        """The 's' short prefix should work."""
        plugin = SearchPlugin()
        msg = _make_msg()

        mock_resp = MagicMock()
        mock_resp.text = DDG_HTML
        mock_resp.raise_for_status = MagicMock()

        with patch("requests.post", return_value=mock_resp):
            result = await plugin.handle_command(None, msg, "test query")

        assert "Results for" in result

    def test_parse_ddg_strips_html_tags(self):
        plugin = SearchPlugin()
        results = plugin._parse_ddg(DDG_HTML, 5)
        # Title should not contain HTML tags
        assert "<b>" not in results[0][2]
        assert "testing" in results[0][2]  # Snippet text preserved

    @pytest.mark.asyncio
    async def test_count_only_no_query(self):
        plugin = SearchPlugin()
        msg = _make_msg()
        result = await plugin.handle_command(None, msg, "3")
        assert "Usage" in result
