"""Web search plugin using DuckDuckGo (no API key required)."""

import asyncio
import logging
import os
import re
import urllib.parse
from typing import Any

import requests

from holmesbot.plugins import Plugin

log = logging.getLogger(__name__)

DDG_URL = "https://html.duckduckgo.com/html/"
TIMEOUT = 15


class SearchPlugin(Plugin):
    """Plugin for web search via DuckDuckGo.

    Commands:
        search <query>   — search the web, returns top 5 results
        search 3 <query> — return top 3 results (optional count prefix)

    Configuration:
        SEARXNG_URL: Optional SearXNG instance URL (uses DuckDuckGo if not set)
    """

    description = "Web search via DuckDuckGo (top 5 results)"
    public = True

    def __init__(self, searxng_url: str | None = None) -> None:
        self._searxng_url = (searxng_url or os.environ.get("SEARXNG_URL", "")).rstrip("/")

    def get_command_prefixes(self) -> list[str]:
        return ["search", "s"]

    async def handle_command(self, bot: Any, msg: dict[str, object], args: str) -> str | None:
        args = args.strip()
        if not args:
            return "Usage: search <query>"

        # Optional count prefix: "search 3 <query>"
        count = 5
        parts = args.split(None, 1)
        if parts[0].isdigit() and 1 <= int(parts[0]) <= 10:
            count = int(parts[0])
            args = parts[1] if len(parts) > 1 else ""
            if not args:
                return "Usage: search <query>"

        if len(args) > 200:
            return "Query too long (max 200 chars)."

        if self._searxng_url:
            return await self._search_searxng(args, count)
        return await self._search_ddg(args, count)

    async def _search_ddg(self, query: str, count: int) -> str:
        def _fetch() -> str:
            resp = requests.post(
                DDG_URL,
                data={"q": query},
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=TIMEOUT,
            )
            resp.raise_for_status()
            return resp.text

        try:
            html = await asyncio.to_thread(_fetch)
        except requests.ConnectionError:
            return "Could not reach DuckDuckGo."
        except requests.Timeout:
            return "Search timed out."
        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else "?"
            return f"Search error: {status}"
        except Exception:
            log.exception("Search failed")
            return "Search failed."

        results = self._parse_ddg(html, count)
        if not results:
            return f"No results for: {query}"

        lines = [f"Results for: {query}", ""]
        for i, (title, url, snippet) in enumerate(results, 1):
            lines.append(f"{i}. {title}")
            lines.append(f"   {url}")
            if snippet:
                lines.append(f"   {snippet}")
            lines.append("")
        return "\n".join(lines).rstrip()

    def _parse_ddg(self, html: str, count: int) -> list[tuple[str, str, str]]:
        """Parse DuckDuckGo HTML results."""
        results = []
        # Find all result blocks
        result_blocks = re.findall(
            r'<a[^>]*class="result__a"[^>]*href="([^"]*)"[^>]*>(.*?)</a>',
            html,
            re.DOTALL,
        )
        snippets = re.findall(
            r'<a[^>]*class="result__snippet"[^>]*>(.*?)</a>',
            html,
            re.DOTALL,
        )

        for i, (href, title_html) in enumerate(result_blocks[:count]):
            # Extract actual URL from DDG redirect
            url = self._extract_url(href)
            # Strip HTML tags from title
            title = re.sub(r"<[^>]+>", "", title_html).strip()
            # Get snippet if available
            snippet = ""
            if i < len(snippets):
                snippet = re.sub(r"<[^>]+>", "", snippets[i]).strip()[:200]
            if title:
                results.append((title, url, snippet))

        return results

    @staticmethod
    def _extract_url(href: str) -> str:
        """Extract the real URL from a DuckDuckGo redirect link."""
        if href.startswith("//"):
            href = "https:" + href
        if "uddg=" in href:
            parsed = urllib.parse.urlparse(href)
            params = urllib.parse.parse_qs(parsed.query)
            if "uddg" in params:
                return params["uddg"][0]
        return href

    async def _search_searxng(self, query: str, count: int) -> str:
        def _fetch() -> str:
            url = f"{self._searxng_url}/search"
            resp = requests.get(
                url,
                params={"q": query, "format": "json"},
                timeout=TIMEOUT,
            )
            resp.raise_for_status()
            return resp.text

        try:
            import json

            text = await asyncio.to_thread(_fetch)
            data = json.loads(text)
        except requests.ConnectionError:
            return "Could not reach SearXNG."
        except requests.Timeout:
            return "Search timed out."
        except Exception:
            log.exception("SearXNG search failed")
            return "Search failed."

        results_data = data.get("results", [])[:count]
        if not results_data:
            return f"No results for: {query}"

        lines = [f"Results for: {query}", ""]
        for i, r in enumerate(results_data, 1):
            title = r.get("title", "")
            url = r.get("url", "")
            content = r.get("content", "")[:200]
            lines.append(f"{i}. {title}")
            lines.append(f"   {url}")
            if content:
                lines.append(f"   {content}")
            lines.append("")
        return "\n".join(lines).rstrip()
