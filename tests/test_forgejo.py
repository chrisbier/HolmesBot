"""Tests for the Forgejo plugin."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import requests

from holmesbot.plugins.forgejo import ForgejoPlugin


def _make_msg(body: str, sender: str = "user@example.com"):
    return {"type": "chat", "body": body, "from": MagicMock(bare=sender)}


# --- Mock API responses ---

PR_LIST = [
    {
        "number": 1,
        "title": "Add feature X",
        "user": {"login": "chris"},
        "mergeable": True,
    },
    {
        "number": 2,
        "title": "Fix bug Y",
        "user": {"login": "other"},
        "mergeable": False,
    },
]

PR_DETAIL = {
    "number": 1,
    "title": "Add feature X",
    "state": "open",
    "user": {"login": "chris"},
    "body": "This adds feature X to the bot.\n\nIt includes tests.",
}

CI_LIST = [
    {
        "id": 100,
        "status": "completed",
        "conclusion": "success",
        "branch": "main",
        "event": "push",
    },
    {
        "id": 99,
        "status": "completed",
        "conclusion": "failure",
        "branch": "feature/x",
        "event": "pull_request",
    },
    {
        "id": 98,
        "status": "in_progress",
        "conclusion": "",
        "branch": "main",
        "event": "push",
    },
]

CI_DETAIL = {
    "id": 100,
    "status": "completed",
    "conclusion": "success",
    "branch": "main",
    "event": "push",
    "name": "CI",
}


class TestForgejoPlugin:
    """Test the Forgejo plugin."""

    def test_command_prefixes(self):
        plugin = ForgejoPlugin(token="tok")
        assert plugin.get_command_prefixes() == ["forgejo", "gj"]

    def test_default_url(self):
        plugin = ForgejoPlugin(token="tok")
        assert plugin._url == "http://192.168.0.81:3000"

    def test_default_repo(self):
        plugin = ForgejoPlugin(token="tok")
        assert plugin._repo == "chris.bier/HolmesBot"

    def test_custom_params(self):
        plugin = ForgejoPlugin(url="http://example.com", token="mytoken", repo="owner/repo")
        assert plugin._url == "http://example.com"
        assert plugin._token == "mytoken"
        assert plugin._repo == "owner/repo"

    def test_url_trailing_slash_stripped(self):
        plugin = ForgejoPlugin(url="http://example.com/", token="tok")
        assert plugin._url == "http://example.com"

    def test_no_token_required(self, monkeypatch):
        """Token is not required at construction, but at command time."""
        monkeypatch.delenv("FORGEJO_TOKEN", raising=False)
        plugin = ForgejoPlugin()
        assert plugin._token == ""

    @pytest.mark.asyncio
    async def test_no_token_error(self, monkeypatch):
        monkeypatch.delenv("FORGEJO_TOKEN", raising=False)
        plugin = ForgejoPlugin()
        msg = _make_msg("forgejo prs")
        result = await plugin.handle_command(None, msg, "prs")
        assert "FORGEJO_TOKEN" in result

    @pytest.mark.asyncio
    async def test_no_args_usage(self):
        plugin = ForgejoPlugin(token="tok")
        msg = _make_msg("forgejo")
        result = await plugin.handle_command(None, msg, "")
        assert "Usage" in result
        assert "forgejo prs" in result

    @pytest.mark.asyncio
    async def test_unknown_subcommand(self):
        plugin = ForgejoPlugin(token="tok")
        msg = _make_msg("forgejo")
        result = await plugin.handle_command(None, msg, "invalid")
        assert "Unknown forgejo command" in result

    @pytest.mark.asyncio
    async def test_list_prs_open(self):
        plugin = ForgejoPlugin(token="tok")
        msg = _make_msg("forgejo")

        with patch.object(plugin, "_api_get", new_callable=AsyncMock) as mock_api:
            mock_api.return_value = PR_LIST
            result = await plugin.handle_command(None, msg, "prs")

        mock_api.assert_called_once_with("/repos/chris.bier/HolmesBot/pulls?state=open&limit=10")
        assert "Open PRs" in result
        assert "#1" in result
        assert "Add feature X" in result
        assert "@chris" in result
        assert "#2" in result
        assert "Fix bug Y" in result

    @pytest.mark.asyncio
    async def test_list_prs_closed(self):
        plugin = ForgejoPlugin(token="tok")
        msg = _make_msg("forgejo")

        with patch.object(plugin, "_api_get", new_callable=AsyncMock) as mock_api:
            mock_api.return_value = PR_LIST
            result = await plugin.handle_command(None, msg, "prs --closed")

        mock_api.assert_called_once_with("/repos/chris.bier/HolmesBot/pulls?state=closed&limit=10")
        assert "Closed PRs" in result

    @pytest.mark.asyncio
    async def test_list_prs_empty(self):
        plugin = ForgejoPlugin(token="tok")
        msg = _make_msg("forgejo")

        with patch.object(plugin, "_api_get", new_callable=AsyncMock) as mock_api:
            mock_api.return_value = []
            result = await plugin.handle_command(None, msg, "prs")

        assert "No open pull requests" in result

    @pytest.mark.asyncio
    async def test_pr_detail(self):
        plugin = ForgejoPlugin(token="tok")
        msg = _make_msg("forgejo")

        with patch.object(plugin, "_api_get", new_callable=AsyncMock) as mock_api:
            mock_api.return_value = PR_DETAIL
            result = await plugin.handle_command(None, msg, "pr 1")

        mock_api.assert_called_once_with("/repos/chris.bier/HolmesBot/pulls/1")
        assert "PR #1" in result
        assert "Add feature X" in result
        assert "State: open" in result
        assert "@chris" in result

    @pytest.mark.asyncio
    async def test_pr_detail_body_truncated(self):
        """Long PR body should be truncated to 200 chars."""
        long_body = "x" * 500
        detail = {
            "number": 1,
            "title": "Test",
            "state": "open",
            "user": {"login": "chris"},
            "body": long_body,
        }
        plugin = ForgejoPlugin(token="tok")
        msg = _make_msg("forgejo")

        with patch.object(plugin, "_api_get", new_callable=AsyncMock) as mock_api:
            mock_api.return_value = detail
            result = await plugin.handle_command(None, msg, "pr 1")

        assert "…" in result
        assert len(result) < 300

    @pytest.mark.asyncio
    async def test_pr_not_found(self):
        plugin = ForgejoPlugin(token="tok")
        msg = _make_msg("forgejo")

        http_err = requests.HTTPError(response=MagicMock(status_code=404))
        with patch.object(plugin, "_api_get", new_callable=AsyncMock, side_effect=http_err):
            result = await plugin.handle_command(None, msg, "pr 999")

        assert "not found" in result

    @pytest.mark.asyncio
    async def test_pr_invalid_number(self):
        plugin = ForgejoPlugin(token="tok")
        msg = _make_msg("forgejo")
        result = await plugin.handle_command(None, msg, "pr abc")
        assert "Usage" in result

    @pytest.mark.asyncio
    async def test_ci_list(self):
        plugin = ForgejoPlugin(token="tok")
        msg = _make_msg("forgejo")

        with patch.object(plugin, "_api_get", new_callable=AsyncMock) as mock_api:
            mock_api.return_value = CI_LIST
            result = await plugin.handle_command(None, msg, "ci")

        mock_api.assert_called_once_with("/repos/chris.bier/HolmesBot/actions?limit=5")
        assert "Recent CI runs" in result
        assert "Run #100" in result
        assert "✅" in result
        assert "❌" in result
        assert "⏳" in result
        assert "main" in result
        assert "push" in result

    @pytest.mark.asyncio
    async def test_ci_list_empty(self):
        plugin = ForgejoPlugin(token="tok")
        msg = _make_msg("forgejo")

        with patch.object(plugin, "_api_get", new_callable=AsyncMock) as mock_api:
            mock_api.return_value = []
            result = await plugin.handle_command(None, msg, "ci")

        assert "No recent CI runs" in result

    @pytest.mark.asyncio
    async def test_ci_detail(self):
        plugin = ForgejoPlugin(token="tok")
        msg = _make_msg("forgejo")

        with patch.object(plugin, "_api_get", new_callable=AsyncMock) as mock_api:
            mock_api.return_value = CI_DETAIL
            result = await plugin.handle_command(None, msg, "ci 100")

        mock_api.assert_called_once_with("/repos/chris.bier/HolmesBot/actions/100")
        assert "CI Run #100" in result
        assert "✅" in result
        assert "success" in result
        assert "main" in result

    @pytest.mark.asyncio
    async def test_ci_detail_not_found(self):
        plugin = ForgejoPlugin(token="tok")
        msg = _make_msg("forgejo")

        http_err = requests.HTTPError(response=MagicMock(status_code=404))
        with patch.object(plugin, "_api_get", new_callable=AsyncMock, side_effect=http_err):
            result = await plugin.handle_command(None, msg, "ci 999")

        assert "not found" in result

    @pytest.mark.asyncio
    async def test_ci_invalid_id(self):
        plugin = ForgejoPlugin(token="tok")
        msg = _make_msg("forgejo")
        result = await plugin.handle_command(None, msg, "ci abc")
        assert "Usage" in result

    @pytest.mark.asyncio
    async def test_connection_error(self):
        plugin = ForgejoPlugin(token="tok")
        msg = _make_msg("forgejo")

        with patch.object(
            plugin,
            "_api_get",
            new_callable=AsyncMock,
            side_effect=requests.ConnectionError("refused"),
        ):
            result = await plugin.handle_command(None, msg, "prs")

        assert "Could not reach Forgejo" in result

    @pytest.mark.asyncio
    async def test_generic_error(self):
        plugin = ForgejoPlugin(token="tok")
        msg = _make_msg("forgejo")

        with patch.object(
            plugin, "_api_get", new_callable=AsyncMock, side_effect=Exception("boom")
        ):
            result = await plugin.handle_command(None, msg, "prs")

        assert "Error: boom" in result

    @pytest.mark.asyncio
    async def test_gj_prefix(self):
        """The 'gj' short prefix should work."""
        plugin = ForgejoPlugin(token="tok")
        msg = _make_msg("gj")

        with patch.object(plugin, "_api_get", new_callable=AsyncMock) as mock_api:
            mock_api.return_value = PR_LIST
            result = await plugin.handle_command(None, msg, "prs")

        assert "Open PRs" in result

    def test_headers_include_token(self):
        plugin = ForgejoPlugin(token="mytoken")
        headers = plugin._headers()
        assert headers["Authorization"] == "token mytoken"

    def test_custom_repo(self):
        plugin = ForgejoPlugin(token="tok", repo="other/repo")
        assert plugin._repo == "other/repo"
