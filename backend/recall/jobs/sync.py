"""``recall sync`` — the whole live pipeline in one call (ADR-0004).

Composes the three already-idempotent, self-transacting jobs — pull new Gmail
(``gmail_dump``) → ingest (``pipeline.ingest``) → embed (``embed_backfill``) — so a single
call keeps your Library current. Shared by the CLI (``recall sync``) and the opt-in
server-side scheduler (ADR-0005), so "live" means exactly what a manual run means.

Everything here is rerun-safe: the dump skips already-fetched messages, ingest dedupes
globally on ``content_hash`` and resolves each tracking link at most once EVER
(``url_resolutions``), and embed-backfill only embeds the un-embedded. Only the very first
large import touches TLDR's link tracker.

LOOKBACK vs the old 3-month cap: ``gmail_dump.DEFAULT_QUERY`` capped the pull at
``newer_than:3m`` out of etiquette. ``sync`` builds its own query from ``lookback`` (default
``1y``, ``all`` supported) — deliberately raising that cap for a self-hoster pulling their
own history with their own credentials (the one-hit-per-link cache keeps reruns polite).

Imports are LAZY (google/httpx/openai only load on the paths that need them), mirroring the
cli.py convention, so importing this module stays cheap for the scheduler's happy path.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

logger = logging.getLogger(__name__)

#: ``lookback`` token → days back from today. ``all`` → ``None`` (no lower bound).
_LOOKBACK_DAYS: dict[str, int] = {"3m": 90, "1y": 365}
VALID_LOOKBACKS: tuple[str, ...] = ("3m", "1y", "all")


def lookback_to_since(lookback: str) -> date | None:
    """``'3m' | '1y' | 'all'`` → a ``since`` date (or ``None`` for all-time)."""
    token = lookback.lower()
    if token == "all":
        return None
    days = _LOOKBACK_DAYS.get(token)
    if days is None:
        raise ValueError(f"invalid lookback {lookback!r} (expected one of {VALID_LOOKBACKS})")
    return date.today() - timedelta(days=days)


def build_gmail_query(
    *, lookback: str = "1y", since: date | None = None, sender: str | None = None
) -> str:
    """Gmail search query for the pull. ``since`` (explicit date) wins over ``lookback``.

    ``since`` → ``after:YYYY/MM/DD``; ``lookback`` → ``newer_than:<token>`` (nothing for
    ``all``). Always scoped to the TLDR sender.
    """
    from recall.jobs.gmail_dump import TLDR_SENDER

    clauses = [f"from:{sender or TLDR_SENDER}"]
    if since is not None:
        clauses.append(f"after:{since.strftime('%Y/%m/%d')}")
    elif lookback.lower() != "all":
        if lookback.lower() not in _LOOKBACK_DAYS:
            raise ValueError(f"invalid lookback {lookback!r} (expected one of {VALID_LOOKBACKS})")
        clauses.append(f"newer_than:{lookback.lower()}")
    return " ".join(clauses)


def sync(
    *,
    lookback: str = "1y",
    since: date | None = None,
    exclude_editions: list[str] | None = None,
    include_editions: list[str] | None = None,
    replace: bool = False,
    embed: bool = True,
    pull: bool = True,
    embed_backend: str = "cloud",
) -> dict[str, dict[str, int]]:
    """Run pull → ingest → embed and return per-stage counts.

    * ``pull``  — fetch new ``.eml`` from Gmail (needs the ``gmail`` dependency group +
      credentials; set ``pull=False`` to re-ingest an existing folder, e.g. in tests).
    * ``since`` overrides ``lookback`` for both the Gmail query and the ingest window.
    * ``exclude_editions`` / ``include_editions`` filter which editions are ingested.
    * ``replace`` wipes prior Content first (editions/categories/url_resolutions kept).
    * ``embed`` — run embed-backfill afterwards (default on; ``embed_backend='cloud'``).
    """
    results: dict[str, dict[str, int]] = {}
    since_date = since if since is not None else lookback_to_since(lookback)

    if pull:
        from recall.jobs import gmail_dump as dump

        query = build_gmail_query(lookback=lookback, since=since)
        logger.info("sync: pulling Gmail (query=%r)", query)
        results["dump"] = dump.gmail_dump(dump.default_export_dir(), query=query)

    from recall.ingestion.factory import get_ingestion_source
    from recall.ingestion.pipeline import ingest

    source = get_ingestion_source(
        include_editions=include_editions, exclude_editions=exclude_editions
    )
    logger.info("sync: ingesting (since=%s, replace=%s)", since_date, replace)
    results["ingest"] = ingest(since=since_date, replace=replace, source=source)

    if embed:
        from recall.jobs.embed_backfill import embed_backfill

        logger.info("sync: embedding (backend=%s)", embed_backend)
        results["embed"] = embed_backfill(backend=embed_backend)

    return results
