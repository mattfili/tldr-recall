"""MCP tool bodies as plain functions — importable WITHOUT the ``mcp`` / ``crawl`` groups.

Kept separate from ``server.py`` (which imports FastMCP) so the logic is unit-testable in the
default env. Everything here is READ-ONLY (ADR-0005 scope: no writes, no sync trigger — that
lives behind the admin API) and goes through the same services the HTTP API uses:

* ``search_library``  — hybrid search (``search.service``) with the UI's explicit filters.
* ``browse_library``  — the filtered Library, newest first (``library.service``).
* ``get_articles``    — specific Content by id (what a "copy for agent" paste carries).
* ``open_recall_url`` — resolve a Recall web URL through the shared grammar
  (``recall.urlquery``): the address bar, the paste, and this tool speak one language.
* ``list_filters``    — the valid type / edition / category values.
* ``crawl_markdown`` / ``fetch_full_text`` — an article's full text via crawl4AI (lazy import;
  local stdio server only — the heavy headless browser never runs on the API host).

Every listing returns ``{items, total, limit, offset, recall_url}`` where ``recall_url`` is the
equivalent web-app URL, so an agent can hand the human a link to exactly what it looked at.
"""

from __future__ import annotations

import asyncio
import uuid
from typing import Any

from recall.auth.stub import STUB_USER
from recall.config import settings
from recall.db import SessionLocal
from recall.library import service as library_service
from recall.models.enums import ContentType
from recall.repositories import CategoryRepository, EditionRepository
from recall.schemas import Content, SearchFilters, SearchRequest
from recall.search import service as search_service
from recall.urlquery import MAX_IDS, RecallQuery, build_recall_url, parse_recall_url

MAX_LIMIT = 100


def _user_id() -> uuid.UUID:
    return uuid.UUID(STUB_USER.id)


def _clamp(limit: int) -> int:
    return max(1, min(int(limit), MAX_LIMIT))


def _compact(item: Content, score: float | None = None) -> dict[str, Any]:
    """The agent-facing shape: what you need to cite, rank and read — no UI plumbing."""
    out: dict[str, Any] = {
        "id": str(item.id),
        "title": item.title,
        "summary": item.summary,
        "url": item.url,
        "domain": item.domain,
        "content_type": item.content_type,
        "read_minutes": item.read_minutes,
        "tags": item.tags,
        "edition": item.edition.name,
        "editions": sorted({a.edition.key for a in item.appearances}),
        "category": item.category.label if item.category else None,
        "published_at": item.issue.published_at.isoformat(),
        "starred": item.starred,
    }
    if score is not None:
        out["score"] = score
    return out


def _envelope(
    items: list[dict[str, Any]], *, total: int, limit: int, offset: int, query: RecallQuery
) -> dict[str, Any]:
    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
        "recall_url": build_recall_url(settings.recall_public_web_url, query),
    }


def search_library(
    query: str,
    limit: int = 10,
    offset: int = 0,
    types: list[str] | None = None,
    editions: list[str] | None = None,
    categories: list[str] | None = None,
    starred: bool = False,
) -> dict[str, Any]:
    """Hybrid (lexical + semantic) search over the whole Library, with optional filters.

    ``query`` is natural language; type cues ("github repos about…") and negations are parsed
    like the app's search box, and the explicit filters AND with them. Lexical-only where
    embeddings are absent (ADR-0003).
    """
    limit = _clamp(limit)
    filters = SearchFilters(
        types=types or [], editions=editions or [], categories=categories or [], starred=starred
    )
    session = SessionLocal()
    try:
        response = search_service.search(
            session,
            user_id=_user_id(),
            request=SearchRequest(query=query, limit=limit, offset=offset, filters=filters),
        )
    finally:
        session.close()
    return _envelope(
        [_compact(hit, hit.score) for hit in response.items],
        total=response.total,
        limit=limit,
        offset=offset,
        query=RecallQuery(
            view="search",
            q=query,
            types=filters.types,
            editions=filters.editions,
            categories=filters.categories,
            starred=starred,
        ),
    )


def browse_library(
    limit: int = 20,
    offset: int = 0,
    types: list[str] | None = None,
    editions: list[str] | None = None,
    categories: list[str] | None = None,
    starred: bool = False,
) -> dict[str, Any]:
    """The Library newest-first, filtered. Dimensions AND; values within a dimension OR."""
    limit = _clamp(limit)
    session = SessionLocal()
    try:
        page = library_service.browse(
            session,
            user_id=_user_id(),
            types=types or None,
            editions=editions or None,
            categories=categories or None,
            starred=starred,
            limit=limit,
            offset=offset,
        )
    finally:
        session.close()
    return _envelope(
        [_compact(item) for item in page.items],
        total=page.total,
        limit=limit,
        offset=offset,
        query=RecallQuery(
            view="library",
            types=types or [],
            editions=editions or [],
            categories=categories or [],
            starred=starred,
        ),
    )


def get_articles(ids: list[str]) -> dict[str, Any]:
    """Specific Content by id, returned in the order asked. Unknown ids land in ``missing``."""
    if len(ids) > MAX_IDS:
        raise ValueError(f"too many ids ({len(ids)}; max {MAX_IDS})")
    try:
        wanted = [uuid.UUID(str(i)) for i in ids]
    except ValueError as exc:
        raise ValueError(f"invalid Content id: {exc}") from exc
    if not wanted:
        return {**_envelope([], total=0, limit=0, offset=0, query=RecallQuery()), "missing": []}

    session = SessionLocal()
    try:
        page = library_service.browse(
            session, user_id=_user_id(), ids=wanted, limit=MAX_LIMIT, offset=0
        )
    finally:
        session.close()
    by_id = {item.id: item for item in page.items}
    found = [_compact(by_id[i]) for i in wanted if i in by_id]
    return {
        **_envelope(
            found,
            total=len(found),
            limit=len(wanted),
            offset=0,
            query=RecallQuery(view="library", ids=[i for i in wanted if i in by_id]),
        ),
        "missing": [str(i) for i in wanted if i not in by_id],
    }


def open_recall_url(url: str, limit: int = 20) -> dict[str, Any]:
    """Resolve a Recall web URL (or bare query string) to the Content it shows.

    ``ids=`` → exactly those articles; ``q=`` → that search with the URL's filters; otherwise
    the filtered Library. Adds ``interpreted_as`` so the agent can see how the URL was read.
    """
    parsed = parse_recall_url(url)
    if parsed.ids:
        result = get_articles([str(i) for i in parsed.ids])
        mode = "selection"
    elif parsed.q:
        result = search_library(
            parsed.q,
            limit=limit,
            types=parsed.types,
            editions=parsed.editions,
            categories=parsed.categories,
            starred=parsed.starred,
        )
        mode = "search"
    else:
        result = browse_library(
            limit=limit,
            types=parsed.types,
            editions=parsed.editions,
            categories=parsed.categories,
            starred=parsed.starred,
        )
        mode = "library"
    return {**result, "interpreted_as": mode}


def list_filters() -> dict[str, Any]:
    """The valid filter values: content types, edition keys, category slugs."""
    session = SessionLocal()
    try:
        editions = [{"key": e.key, "name": e.name} for e in EditionRepository(session).list_all()]
        categories = [
            {"slug": c.slug, "label": c.label} for c in CategoryRepository(session).list_all()
        ]
    finally:
        session.close()
    return {
        "types": [t.value for t in ContentType],
        "editions": editions,
        "categories": categories,
    }


async def crawl_markdown(
    url: str, max_chars: int = 20000, *, crawler: Any = None
) -> dict[str, Any]:
    """Fetch an article's clean full text as markdown via crawl4AI (async core).

    ``crawler`` is injectable for tests; in production it defaults to a fresh
    ``AsyncWebCrawler`` (headless Chromium — needs ``uv sync --group crawl`` +
    ``crawl4ai-setup``). Returns ``{url, success, markdown, truncated}``.
    """
    if crawler is None:
        try:
            from crawl4ai import AsyncWebCrawler
        except ImportError as exc:  # pragma: no cover - exercised only without the group
            raise RuntimeError(
                "crawl4ai is not installed. Run: uv sync --group crawl && uv run crawl4ai-setup"
            ) from exc
        crawler = AsyncWebCrawler()

    async with crawler as cr:
        result = await cr.arun(url)

    markdown = getattr(result, "markdown", "") or ""
    if not isinstance(markdown, str):  # crawl4AI may return a MarkdownGenerationResult
        markdown = getattr(markdown, "raw_markdown", "") or str(markdown)
    return {
        "url": url,
        "success": bool(getattr(result, "success", True)),
        "markdown": markdown[:max_chars],
        "truncated": len(markdown) > max_chars,
    }


def fetch_full_text(url: str, max_chars: int = 20000) -> dict[str, Any]:
    """Sync wrapper around ``crawl_markdown`` for the CLI (``recall crawl``)."""
    return asyncio.run(crawl_markdown(url, max_chars))
