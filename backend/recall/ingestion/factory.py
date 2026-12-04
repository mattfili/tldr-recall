"""IngestionSource factory — config-selected, mirroring ``embeddings/factory.py``.

The ``IngestionSource`` seam (``base.py``) says "no module imports a concrete backend."
This factory is how ``RECALL_INGEST_SOURCE`` finally gets *read*: callers ask for
``get_ingestion_source()`` instead of constructing a concrete class. Recall's permanent
source is your own Gmail inbox — the ``.eml`` folder that ``recall gmail-dump`` populates
from your subscribed TLDR newsletters (ADR-0004). Any other RFC822 provider (another mail
host, an archive) slots in as one new branch here; nothing downstream changes.

HTTPX ISOLATION: ``GmailExportSource`` is import-light (no network), so it is imported at
module top. If a future source pulls in httpx or another heavy dep, import it LAZILY inside
its branch — mirror the openai isolation in ``embeddings/factory.py``.
"""

from __future__ import annotations

from typing import Any

from recall.config import settings
from recall.ingestion.base import IngestionSource
from recall.ingestion.gmail_export import GmailExportSource

#: ``RECALL_INGEST_SOURCE`` values that resolve to the Gmail ``.eml``-folder source.
#: ``gmail_export`` is the explicit folder source; ``gmail`` is an alias — the dump job
#: fills the same folder, so both mean "your Gmail newsletters" today.
_GMAIL_KINDS = frozenset({"gmail_export", "gmail"})


def get_ingestion_source(kind: str | None = None, **kwargs: Any) -> IngestionSource:
    """Return the configured IngestionSource. ``kind`` overrides ``RECALL_INGEST_SOURCE``.

    Extra ``kwargs`` are forwarded to the concrete source constructor (e.g. ``export_dir``,
    ``exclude_editions``) so callers can tune the source without knowing its class.
    """
    kind = (kind or settings.recall_ingest_source or "").lower()

    if kind in _GMAIL_KINDS:
        return GmailExportSource(**kwargs)
    raise ValueError(
        f"unknown ingest source: {kind!r} (expected one of {sorted(_GMAIL_KINDS)})"
    )
