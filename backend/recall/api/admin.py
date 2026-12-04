"""Admin surface (ADR-0005) — guarded by ``RECALL_ADMIN_TOKEN`` via the ``X-Admin-Token`` header.

* ``POST /admin/sync``   — kick a Gmail → ingest → embed run on demand; returns per-stage
  counts. Intended for *incremental* kicks (the pull/ingest/embed all skip what already
  exists). Do the first large import via ``recall sync`` on the CLI, not this endpoint.
* ``GET  /admin/status`` — the last ingest run + scheduler config, so a self-hoster can
  confirm the Library is live (reads ``ingest_runs`` via the repository — no ORM here).

Both run through the request threadpool (sync ``def`` handlers), so the blocking sync never
blocks the event loop. ``run_sync_guarded`` serializes a manual kick against the scheduler's
run — overlapping syncs would double-resolve links and thrash the DB (409 if one is busy).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from recall.api.deps import AdminAuth, Db
from recall.config import settings
from recall.repositories import IngestRunRepository

router = APIRouter(prefix="/admin")


@router.post("/sync")
def trigger_sync(_admin: AdminAuth) -> dict[str, Any]:
    from recall.jobs.scheduler import run_sync_guarded

    counts = run_sync_guarded(
        lookback=settings.recall_sync_lookback,
        exclude_editions=settings.sync_exclude_editions,
    )
    if counts is None:
        raise HTTPException(status_code=409, detail="a sync is already in progress")
    return {"status": "ok", "counts": counts}


@router.get("/status")
def sync_status(_admin: AdminAuth, db: Db) -> dict[str, Any]:
    repo = IngestRunRepository(db)
    run = repo.latest()
    base: dict[str, Any] = {
        "scheduler_enabled": settings.recall_scheduler_enabled,
        "sync_interval": settings.recall_sync_interval,
        "sync_lookback": settings.recall_sync_lookback,
        "total_runs": repo.count(),
    }
    if run is None:
        base["last_run"] = None
        return base
    base["last_run"] = {
        "source_kind": run.source_kind,
        "status": run.status,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "since": run.since.isoformat() if run.since else None,
        "issues_created": run.issues_created,
        "content_created": run.content_created,
        "appearances_created": run.appearances_created,
        "error": run.error,
    }
    return base
