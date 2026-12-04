"""MCP tool bodies — tested WITHOUT the mcp/crawl groups installed.

The listing tools run against the seeded test DB through the same services the HTTP API
uses; the crawl path uses an injected fake crawler (no headless browser, no network).
``server.py`` (which imports FastMCP) is only exercised when the ``mcp`` group is installed
(``importorskip``) — CI's default env skips that one test.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from recall.mcp.tools import (
    browse_library,
    crawl_markdown,
    fetch_full_text,
    get_articles,
    list_filters,
    open_recall_url,
    search_library,
)

# ─────────────────────────── search_library (seeded DB) ───────────────────────────


def test_search_library_returns_ranked_compact_items() -> None:
    result = search_library("agents", limit=5)
    assert 0 < len(result["items"]) <= 5  # 'agents' matches seed content
    assert result["total"] >= len(result["items"])
    first = result["items"][0]
    assert {"id", "title", "summary", "url", "edition", "published_at", "score"} <= set(first)
    # UI plumbing / hidden provenance must never leak to an agent
    assert "match_explanation" not in first and "appearances" not in first


def test_search_library_respects_limit_and_clamps() -> None:
    assert len(search_library("agents", limit=1)["items"]) <= 1
    assert search_library("agents", limit=10_000)["limit"] == 100


def test_search_library_applies_explicit_filters() -> None:
    result = search_library("agents", limit=20, types=["repo"])
    assert all(item["content_type"] == "repo" for item in result["items"])
    assert "type=repo" in result["recall_url"] and "q=agents" in result["recall_url"]


# ─────────────────────────── browse / get / open / filters ───────────────────────────


def test_browse_library_filters_and_links_back() -> None:
    everything = browse_library(limit=5)
    assert everything["total"] > 0 and "score" not in everything["items"][0]
    edition = everything["items"][0]["editions"][0]
    filtered = browse_library(limit=50, editions=[edition])
    assert 0 < filtered["total"] <= everything["total"]
    assert all(edition in item["editions"] for item in filtered["items"])
    assert f"edition={edition}" in filtered["recall_url"]


def test_get_articles_preserves_order_and_reports_missing() -> None:
    pool = [item["id"] for item in browse_library(limit=3)["items"]]
    ghost = "00000000-0000-0000-0000-00000000dead"
    result = get_articles([pool[2], ghost, pool[0]])
    assert [item["id"] for item in result["items"]] == [pool[2], pool[0]]
    assert result["missing"] == [ghost]
    assert ghost not in result["recall_url"]


def test_get_articles_rejects_malformed_ids() -> None:
    with pytest.raises(ValueError, match="invalid Content id"):
        get_articles(["nope"])


def test_open_recall_url_round_trips_every_mode() -> None:
    # selection: the "copy for agent" paste
    ids = [item["id"] for item in browse_library(limit=2)["items"]]
    selection = open_recall_url(get_articles(ids)["recall_url"])
    assert selection["interpreted_as"] == "selection"
    assert [item["id"] for item in selection["items"]] == ids

    # search: the address bar after a search
    searched = search_library("agents", limit=5, types=["repo"])
    reopened = open_recall_url(searched["recall_url"], limit=5)
    assert reopened["interpreted_as"] == "search"
    assert [i["id"] for i in reopened["items"]] == [i["id"] for i in searched["items"]]

    # library: filters only, bare query string accepted
    assert open_recall_url("?type=repo", limit=5)["interpreted_as"] == "library"


def test_list_filters_matches_the_library() -> None:
    filters = list_filters()
    assert "repo" in filters["types"]
    assert {e["key"] for e in filters["editions"]} >= {"tldr", "ai"}
    assert all({"slug", "label"} <= set(c) for c in filters["categories"])


def test_fastmcp_server_exposes_the_tools() -> None:
    pytest.importorskip("fastmcp")
    from fastmcp import Client

    from recall.mcp.server import build_server

    async def run() -> tuple[set[str], set[str], dict[str, Any]]:
        async with Client(build_server(include_full_text=True)) as local:
            local_names = {t.name for t in await local.list_tools()}
        async with Client(build_server(include_full_text=False)) as hosted:
            hosted_names = {t.name for t in await hosted.list_tools()}
            data = (await hosted.call_tool("open_recall_url", {"url": "?q=agents"})).data
        return local_names, hosted_names, data

    local_names, hosted_names, data = asyncio.run(run())
    listing = {"search_library", "browse_library", "get_articles", "open_recall_url"}
    assert listing | {"list_filters"} == hosted_names
    # the crawl tool is local-only: the API host never fetches arbitrary URLs
    assert local_names - hosted_names == {"fetch_full_text"}
    assert data["interpreted_as"] == "search" and data["items"]


def test_http_mount_answers_bare_mcp_path_without_redirect(monkeypatch) -> None:
    """``/mcp`` must not 307 to ``/mcp/`` — behind a TLS proxy that redirect downgrades to
    http:// and MCP clients refuse it."""
    pytest.importorskip("fastmcp")
    from fastapi.testclient import TestClient

    from recall.config import settings
    from recall.main import create_app

    monkeypatch.setattr(settings, "recall_mcp_enabled", True)
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    headers = {"accept": "application/json, text/event-stream"}
    with TestClient(create_app(), follow_redirects=False) as client:
        for path in ("/mcp", "/mcp/"):
            resp = client.post(path, json=body, headers=headers)
            assert resp.status_code == 200, (path, resp.status_code)
            names = {t["name"] for t in resp.json()["result"]["tools"]}
            assert "open_recall_url" in names and "fetch_full_text" not in names
        assert client.get("/health").status_code == 200  # the rest of the API is untouched


# ─────────────────────────── crawl (injected fake crawler) ───────────────────────────


class _FakeResult:
    def __init__(self, markdown: Any, success: bool = True) -> None:
        self.markdown = markdown
        self.success = success


class _FakeCrawler:
    """Async context manager mimicking crawl4AI's AsyncWebCrawler."""

    def __init__(self, markdown: Any = "# Title\n\nBody.", success: bool = True) -> None:
        self._result = _FakeResult(markdown, success)

    async def __aenter__(self) -> _FakeCrawler:
        return self

    async def __aexit__(self, *_exc: object) -> bool:
        return False

    async def arun(self, url: str) -> _FakeResult:
        return self._result


def test_crawl_markdown_returns_clean_markdown() -> None:
    out = asyncio.run(crawl_markdown("https://x.test", crawler=_FakeCrawler("# Hi\n\nbody")))
    assert out["url"] == "https://x.test"
    assert out["success"] is True
    assert "Hi" in out["markdown"]
    assert out["truncated"] is False


def test_crawl_markdown_truncates() -> None:
    out = asyncio.run(
        crawl_markdown("https://x.test", max_chars=10, crawler=_FakeCrawler("x" * 100))
    )
    assert len(out["markdown"]) == 10
    assert out["truncated"] is True


def test_crawl_markdown_handles_markdown_object() -> None:
    """crawl4AI may return a MarkdownGenerationResult (has .raw_markdown), not a str."""

    class _MdObj:
        raw_markdown = "from raw_markdown"

    out = asyncio.run(crawl_markdown("u", crawler=_FakeCrawler(_MdObj())))
    assert out["markdown"] == "from raw_markdown"


def test_fetch_full_text_sync_wrapper(monkeypatch) -> None:
    async def _fake(url: str, max_chars: int = 20000) -> dict[str, Any]:
        return {"url": url, "success": True, "markdown": "hi", "truncated": False}

    monkeypatch.setattr("recall.mcp.tools.crawl_markdown", _fake)
    assert fetch_full_text("https://x.test")["markdown"] == "hi"
