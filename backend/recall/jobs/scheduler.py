"""Server-side ingest scheduler (ADR-0005) — opt-in, off by default.

When ``RECALL_SCHEDULER_ENABLED`` is true, a ``BackgroundScheduler`` runs ``sync`` every
``RECALL_SYNC_INTERVAL`` in its own thread. The sync is blocking (Gmail pull + DB ingest +
embeddings), so running it off the event loop keeps FastAPI responsive.

A process-wide lock serializes scheduled runs with manual ``POST /admin/sync`` kicks —
overlapping syncs would double-resolve links and thrash the DB. APScheduler is imported
lazily (only when the scheduler is actually built) so a keyless CI/dev process never needs
it at import time.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

from recall.config import settings

logger = logging.getLogger(__name__)

#: ``RECALL_SYNC_INTERVAL`` token → seconds between runs.
_INTERVAL_SECONDS: dict[str, int] = {
    "24h": 24 * 3600,
    "48h": 48 * 3600,
    "1w": 7 * 24 * 3600,
}
VALID_INTERVALS: tuple[str, ...] = tuple(_INTERVAL_SECONDS)

#: Serializes the scheduled run and any manual /admin/sync kick.
_sync_lock = threading.Lock()


def interval_to_seconds(interval: str) -> int:
    seconds = _INTERVAL_SECONDS.get(interval.lower())
    if seconds is None:
        raise ValueError(
            f"invalid sync interval {interval!r} (expected one of {VALID_INTERVALS})"
        )
    return seconds


def run_sync_guarded(**kwargs: Any) -> dict | None:
    """Run ``sync(**kwargs)`` unless one is already in flight.

    Returns the per-stage counts, or ``None`` if another sync holds the lock (the caller
    turns that into a 409 / a skipped scheduled tick).
    """
    if not _sync_lock.acquire(blocking=False):
        logger.warning("sync already in progress; skipping")
        return None
    try:
        from recall.jobs.sync import sync

        return sync(**kwargs)
    finally:
        _sync_lock.release()


def _scheduled_sync() -> None:
    """The job body — never let an exception kill the scheduler thread."""
    try:
        counts = run_sync_guarded(
            lookback=settings.recall_sync_lookback,
            exclude_editions=settings.sync_exclude_editions,
        )
        if counts is None:
            logger.info("scheduled sync skipped (another run in progress)")
        else:
            logger.info("scheduled sync complete: %s", counts)
    except Exception:  # noqa: BLE001 - the scheduler thread must survive a bad run
        logger.exception("scheduled sync failed")


def create_scheduler():
    """Build (do not start) a ``BackgroundScheduler`` with the configured interval job."""
    from apscheduler.schedulers.background import BackgroundScheduler

    scheduler = BackgroundScheduler()
    scheduler.add_job(
        _scheduled_sync,
        trigger="interval",
        seconds=interval_to_seconds(settings.recall_sync_interval),
        id="recall-sync",
        max_instances=1,
        coalesce=True,
    )
    return scheduler
