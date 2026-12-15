"""Forgejo plugin: query PRs and CI runs via the Forgejo/Gitea REST API."""

import asyncio
import logging
import os

import requests

from holmesbot.plugins import Plugin

log = logging.getLogger(__name__)

DEFAULT_URL = "http://192.168.0.81:3000"
DEFAULT_REPO = "chris.bier/HolmesBot"
TIMEOUT = 15


class ForgejoPlugin(Plugin):
    """Plugin for querying Forgejo PRs and CI runs.

    Commands:
        forgejo prs [--closed]
            List open (or closed) pull requests.

        forgejo pr <number>
            Show details for a specific pull request.

        forgejo ci
            List recent CI (Gitea Actions) runs.

        forgejo ci <run_id>
            Show details for a specific CI run.
    """

    description = "Forgejo PR and CI queries"

    def __init__(self, url: str | None = None, token: str | None = None, repo: str | None = None):
        self._url = (url or os.environ.get("FORGEJO_URL", DEFAULT_URL)).rstrip("/")
        self._token = token or os.environ.get("FORGEJO_TOKEN", "")
        self._repo = repo or os.environ.get("FORGEJO_REPO", DEFAULT_REPO)

    def get_command_prefixes(self) -> list[str]:
        return ["forgejo", "gj"]

    async def handle_command(self, bot: "object", msg: dict[str, object], args: str) -> str | None:
        if not self._token:
            return "Error: FORGEJO_TOKEN is not set."

        args = args.strip()
        if not args:
            return (
                "Usage:\n"
                "  forgejo prs [--closed]\n"
                "  forgejo pr <number>\n"
                "  forgejo ci\n"
                "  forgejo ci <run_id>"
            )

        parts = args.split(None, 2)
        sub = parts[0].lower()

        if sub == "prs":
            return await self._list_prs(parts[1:] if len(parts) > 1 else [])
        if sub == "pr":
            return await self._get_pr(parts[1] if len(parts) > 1 else "")
        if sub == "ci":
            return await self._list_ci(parts[1] if len(parts) > 1 else "")
        return (
            f"Unknown forgejo command: {sub}. Try 'forgejo prs', 'forgejo pr <n>', or 'forgejo ci'."
        )

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"token {self._token}"}

    async def _api_get(self, path: str) -> dict[str, object]:
        """Make a GET request to the Forgejo API."""
        url = f"{self._url}/api/v1{path}"
        resp = await asyncio.to_thread(requests.get, url, headers=self._headers(), timeout=TIMEOUT)
        resp.raise_for_status()
        return resp.json()  # type: ignore[no-any-return]

    async def _list_prs(self, extra: list[str]) -> str:
        state = "closed" if "--closed" in extra else "open"
        try:
            data = await self._api_get(f"/repos/{self._repo}/pulls?state={state}&limit=10")
        except requests.HTTPError as e:
            return f"Forgejo error: {e.response.status_code if e.response is not None else '?'}"
        except requests.RequestException as e:
            return f"Could not reach Forgejo: {e}"
        except Exception as e:
            log.exception("Forgejo PR list failed")
            return f"Error: {e}"

        if not isinstance(data, list) or not data:
            return f"No {state} pull requests."

        if state == "open":
            lines = [f"Open PRs ({self._repo}):"]
        else:
            lines = [f"Closed PRs ({self._repo}):"]
        for pr in data[:10]:
            num = pr.get("number", "?")
            title = pr.get("title", "(no title)")
            user = pr.get("user", {}).get("login", "?")
            status = "✅" if pr.get("mergeable") else "❌"
            lines.append(f"  #{num} {status} {title} — @{user}")

        return "\n".join(lines)

    async def _get_pr(self, pr_num: str) -> str:
        if not pr_num.isdigit():
            return "Usage: forgejo pr <number>"
        try:
            data = await self._api_get(f"/repos/{self._repo}/pulls/{pr_num}")
        except requests.HTTPError as e:
            code = e.response.status_code if e.response is not None else "?"
            if code == 404:
                return f"PR #{pr_num} not found."
            return f"Forgejo error: {code}"
        except requests.RequestException as e:
            return f"Could not reach Forgejo: {e}"
        except Exception as e:
            log.exception("Forgejo PR detail failed")
            return f"Error: {e}"

        title = data.get("title", "(no title)")
        user_obj = data.get("user", {})
        user = user_obj.get("login", "?") if isinstance(user_obj, dict) else "?"
        state = data.get("state", "?")
        body_raw = data.get("body") or ""
        body = body_raw.strip() if isinstance(body_raw, str) else ""
        body_preview = body[:200] + ("…" if len(body) > 200 else "")

        lines = [
            f"PR #{pr_num}: {title}",
            f"  State: {state} | Author: @{user}",
        ]
        if body_preview:
            lines.append(f"  {body_preview}")
        return "\n".join(lines)

    async def _list_ci(self, run_id: str) -> str:
        if run_id:
            if not run_id.isdigit():
                return "Usage: forgejo ci <run_id>"
            return await self._get_ci_run(run_id)

        try:
            data = await self._api_get(f"/repos/{self._repo}/actions?limit=5")
        except requests.HTTPError as e:
            code = e.response.status_code if e.response is not None else "?"
            if code == 404:
                return "No CI runs found (or Gitea Actions not enabled)."
            return f"Forgejo error: {code}"
        except requests.RequestException as e:
            return f"Could not reach Forgejo: {e}"
        except Exception as e:
            log.exception("Forgejo CI list failed")
            return f"Error: {e}"

        if not isinstance(data, list) or not data:
            return "No recent CI runs."

        lines = [f"Recent CI runs ({self._repo}):"]
        for run in data[:5]:
            rid = run.get("id", "?")
            status = run.get("status", "?")
            concl = run.get("conclusion", "")
            branch = run.get("branch", "?")
            event = run.get("event", "?")
            icon = {"success": "✅", "failure": "❌", "cancelled": "⚠️"}.get(concl, "⏳")
            lines.append(f"  {icon} Run #{rid} [{concl or status}] {event} on {branch}")

        return "\n".join(lines)

    async def _get_ci_run(self, run_id: str) -> str:
        try:
            data = await self._api_get(f"/repos/{self._repo}/actions/{run_id}")
        except requests.HTTPError as e:
            code = e.response.status_code if e.response is not None else "?"
            if code == 404:
                return f"CI run #{run_id} not found."
            return f"Forgejo error: {code}"
        except requests.RequestException as e:
            return f"Could not reach Forgejo: {e}"
        except Exception as e:
            log.exception("Forgejo CI detail failed")
            return f"Error: {e}"

        status = data.get("status", "?")
        concl_raw = data.get("conclusion", "")
        concl = str(concl_raw) if concl_raw else ""
        branch = data.get("branch", "?")
        event = data.get("event", "?")
        title = data.get("name", "")

        icon = {"success": "✅", "failure": "❌", "cancelled": "⚠️"}.get(concl, "⏳")
        lines = [
            f"{icon} CI Run #{run_id}: {title or event}",
            f"  Status: {concl or status} | Branch: {branch} | Event: {event}",
        ]
        return "\n".join(lines)
