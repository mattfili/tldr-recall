"""FastAPI application factory.

create_app() builds the app, wires CORS from config, and mounts the routers. The module-level
``app`` is what uvicorn serves (``recall.main:app``). #3 adds the read endpoints: editions,
issues (list/latest/detail), and content. #5 (M2) adds the writes: saves (PUT/DELETE) and the
client-fired PUT /issues/{id}/read (mounted on the issues router).
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send

from recall.api.admin import router as admin_router
from recall.api.auth import router as auth_router
from recall.api.categories import router as categories_router
from recall.api.collections import router as collections_router
from recall.api.content import router as content_router
from recall.api.editions import router as editions_router
from recall.api.health import router as health_router
from recall.api.issues import router as issues_router
from recall.api.library import router as library_router
from recall.api.saves import router as saves_router
from recall.api.search import router as search_router
from recall.config import settings

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Start the opt-in pieces: the mounted MCP server and the ingest scheduler (ADR-0005).

    Both are off by default — CI/tests never spin up a timer, and a keyless dev process
    stays inert.
    """
    async with AsyncExitStack() as stack:
        # The mounted MCP app (if any) owns a session manager that must run for the app's life.
        mcp_app = getattr(_app.state, "mcp_app", None)
        if mcp_app is not None:
            await stack.enter_async_context(mcp_app.lifespan(mcp_app))
        async with _scheduler_lifespan():
            yield


@asynccontextmanager
async def _scheduler_lifespan() -> AsyncIterator[None]:
    scheduler = None
    if settings.recall_scheduler_enabled:
        from recall.jobs.scheduler import create_scheduler

        scheduler = create_scheduler()
        scheduler.start()
        logger.info("ingest scheduler started (interval=%s)", settings.recall_sync_interval)
    try:
        yield
    finally:
        if scheduler is not None:
            scheduler.shutdown(wait=False)
            logger.info("ingest scheduler stopped")


class _McpBarePath:
    """Serve the MCP endpoint at ``/mcp`` as well as ``/mcp/`` — with NO redirect.

    A mount only matches ``/mcp/…``, so Starlette answers a bare ``/mcp`` with a 307 to
    ``/mcp/``. Behind a TLS-terminating proxy that redirect is built with the internal
    ``http://`` scheme, and MCP clients (rightly) refuse to follow an HTTPS→HTTP downgrade.
    Rewriting the path in-process sidesteps the redirect entirely.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] == "/mcp":
            scope = {**scope, "path": "/mcp/", "raw_path": b"/mcp/"}
        await self.app(scope, receive, send)


def create_app() -> FastAPI:
    app = FastAPI(title="Recall API", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        # Optional pattern for origins that can't be enumerated — the Expo dev
        # server's LAN-IP origin for the mobile shell (set via env on Railway).
        allow_origin_regex=settings.cors_allow_origin_regex,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(editions_router)
    app.include_router(issues_router)
    app.include_router(content_router)
    app.include_router(library_router)
    app.include_router(categories_router)
    app.include_router(saves_router)
    app.include_router(search_router)
    app.include_router(collections_router)
    app.include_router(admin_router)

    if settings.recall_mcp_enabled:
        # Opt-in: the read-only FastMCP server over streamable HTTP at /mcp (needs the `mcp`
        # dependency group). Lazy import so the default env never needs FastMCP.
        from recall.mcp.server import http_app as mcp_http_app

        app.state.mcp_app = mcp_http_app()
        app.mount("/mcp", app.state.mcp_app)
        app.add_middleware(_McpBarePath)
        logger.info("MCP server mounted at /mcp")

    return app


app = create_app()
