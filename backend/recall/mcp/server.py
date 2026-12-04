"""Recall MCP server (FastMCP) — read-only access to your Library for agents.

Two ways to reach the same tools:

* **stdio** — ``recall-mcp`` for Claude Desktop / Claude Code, pointed at ``DATABASE_URL``.
  Includes ``fetch_full_text`` (crawl4AI's headless browser stays on YOUR machine)::

      {"mcpServers": {"recall": {"command": "uv",
        "args": ["run", "--project", "<repo>/backend", "--group", "mcp", "recall-mcp"],
        "env": {"DATABASE_URL": "postgresql+psycopg://..."}}}}

* **HTTP** — mounted at ``/mcp`` on the API when ``RECALL_MCP_ENABLED=true`` (streamable
  HTTP, stateless), so any agent can connect by URL: ``https://<api-host>/mcp``. No
  ``fetch_full_text`` here: the API host never fetches arbitrary URLs or runs a browser.

Tools (all read-only — ADR-0005 scope: no writes, no sync trigger): ``search_library``,
``browse_library``, ``get_articles``, ``open_recall_url``, ``list_filters``. Results carry a
``recall_url`` in the web app's own query-param grammar (``recall.urlquery``), and
``open_recall_url`` accepts that same grammar back — including the ``?ids=…`` link the web
UI's "Copy for agent" produces.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastmcp import FastMCP
from pydantic import Field

from recall.mcp import tools

INSTRUCTIONS = """\
Recall is a searchable archive of the TLDR newsletters (TLDR, TLDR AI, TLDR Dev, …). Each item
is one story: title, TLDR's summary, tags, source URL, edition, category and publish date.

- A Recall link or "ids=" paste from the user → call open_recall_url with it, verbatim.
- A topic or question → search_library (natural language works; add filters to narrow).
- "Latest / everything in X" → browse_library (newest first).
- Call list_filters once if you need valid type / edition / category values.
Summaries are TLDR's own and usually enough to answer; cite items by title + url. Every
result includes recall_url — give it to the user so they can open the same view.
"""

_READ_ONLY = {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False}

Types = Annotated[
    list[str] | None,
    Field(description="Content types to include: article, repo, website, substack, paper."),
]
Editions = Annotated[
    list[str] | None,
    Field(description="Edition keys, e.g. ['ai', 'dev']. See list_filters."),
]
Categories = Annotated[
    list[str] | None,
    Field(description="Category slugs, e.g. ['tools', 'deep']. See list_filters."),
]
Starred = Annotated[bool, Field(description="Only items the reader has starred.")]
Limit = Annotated[int, Field(ge=1, le=100, description="Max items to return.")]
Offset = Annotated[int, Field(ge=0, description="Items to skip (pagination).")]


def build_server(*, include_full_text: bool) -> FastMCP:
    """Build the server. ``include_full_text`` adds the crawl tool (local stdio only)."""
    mcp: FastMCP = FastMCP("Recall", instructions=INSTRUCTIONS)

    @mcp.tool(annotations=_READ_ONLY)
    def search_library(
        query: Annotated[str, Field(description="Natural-language search query.")],
        limit: Limit = 10,
        offset: Offset = 0,
        types: Types = None,
        editions: Editions = None,
        categories: Categories = None,
        starred: Starred = False,
    ) -> dict[str, Any]:
        """Search the Recall Library by meaning and keywords (hybrid), best match first.

        Returns {items, total, limit, offset, recall_url}. Each item: id, title, summary, url,
        domain, content_type, tags, edition, category, published_at, starred, score.
        """
        return tools.search_library(
            query,
            limit=limit,
            offset=offset,
            types=types,
            editions=editions,
            categories=categories,
            starred=starred,
        )

    @mcp.tool(annotations=_READ_ONLY)
    def browse_library(
        limit: Limit = 20,
        offset: Offset = 0,
        types: Types = None,
        editions: Editions = None,
        categories: Categories = None,
        starred: Starred = False,
    ) -> dict[str, Any]:
        """List the Library newest-first with optional filters (no query needed).

        Filters AND across dimensions and OR within one. Same result shape as search_library
        (without score).
        """
        return tools.browse_library(
            limit=limit,
            offset=offset,
            types=types,
            editions=editions,
            categories=categories,
            starred=starred,
        )

    @mcp.tool(annotations=_READ_ONLY)
    def get_articles(
        ids: Annotated[list[str], Field(description="Content ids (UUIDs), up to 100.")],
    ) -> dict[str, Any]:
        """Fetch specific items by id, in the order given. Unknown ids come back in `missing`."""
        return tools.get_articles(ids)

    @mcp.tool(annotations=_READ_ONLY)
    def open_recall_url(
        url: Annotated[
            str,
            Field(
                description=(
                    "A Recall web URL or bare query string, e.g. "
                    "'https://…/?ids=<uuid>,<uuid>' or '?view=search&q=agents&type=repo'."
                )
            ),
        ],
        limit: Limit = 20,
    ) -> dict[str, Any]:
        """Resolve a Recall link to the items it shows — use this for anything the user pastes.

        ids= → exactly those items; q= → that search with the link's filters; otherwise the
        filtered Library. `interpreted_as` says which.
        """
        return tools.open_recall_url(url, limit=limit)

    @mcp.tool(annotations=_READ_ONLY)
    def list_filters() -> dict[str, Any]:
        """Valid filter values: content types, editions (key + name), categories (slug + label)."""
        return tools.list_filters()

    if include_full_text:

        @mcp.tool(annotations={"readOnlyHint": True, "openWorldHint": True})
        async def fetch_full_text(
            url: Annotated[str, Field(description="The article's source url (an item's `url`).")],
            max_chars: Annotated[int, Field(ge=500, le=200_000)] = 20000,
        ) -> dict[str, Any]:
            """Fetch an article's full text as markdown — read past the TLDR summary."""
            return await tools.crawl_markdown(url, max_chars)

    return mcp


def http_app():
    """The ASGI app mounted at ``/mcp`` by ``recall.main`` (served at the mount root).

    Stateless + JSON responses: every tool is a pure read, so there is no session to keep and
    any replica (or a restarted container) can answer any request.
    """
    return build_server(include_full_text=False).http_app(
        path="/", stateless_http=True, json_response=True
    )


def main() -> None:
    """Console entry point (``recall-mcp``) — serve over stdio."""
    build_server(include_full_text=True).run(transport="stdio", show_banner=False)


if __name__ == "__main__":  # pragma: no cover
    main()
