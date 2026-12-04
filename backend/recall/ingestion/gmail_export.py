"""``GmailExportSource`` — Recall's IngestionSource: a folder of ``.eml`` files (spec §6.2).

Reads ``GMAIL_EXPORT_DIR`` (populated by ``recall gmail-dump`` / ``recall mbox-split``,
§6.8), parses each ``*.eml`` through ``parse_eml`` (§6.3), and yields ``RawIssue``s.
No DB, no network — byte acquisition and persistence both live elsewhere.

Tolerant by contract: ONE unparseable file logs a warning and is skipped; it never kills
the run. The ``since`` filter drops issues published before the window
(``published_at >= since``); ``since=None`` keeps everything. Edition selection
(``include_editions`` / ``exclude_editions``, matched on ``edition_key``) lets a
self-hoster pick which of their subscribed TLDR editions land in the Library — the
downstream pipeline stays source-agnostic (this is a pure source-level filter).
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Iterator
from datetime import date
from pathlib import Path

from recall.ingestion.base import RawIssue
from recall.ingestion.parser import parse_eml
from recall.jobs.gmail_dump import default_export_dir

logger = logging.getLogger(__name__)


class GmailExportSource:
    """IngestionSource over a folder of raw RFC822 ``.eml`` files."""

    #: Recorded on the ingest_runs row (and on every RawIssue this source emits).
    source_kind = "gmail"

    def __init__(
        self,
        export_dir: Path | None = None,
        *,
        include_editions: Iterable[str] | None = None,
        exclude_editions: Iterable[str] | None = None,
    ) -> None:
        self.export_dir = Path(export_dir) if export_dir is not None else default_export_dir()
        #: None = keep every edition; otherwise an allow-list of edition keys.
        self.include_editions = (
            {e.lower() for e in include_editions} if include_editions else None
        )
        #: Edition keys to drop (takes precedence over the allow-list).
        self.exclude_editions = {e.lower() for e in exclude_editions} if exclude_editions else set()

    def _wanted(self, edition_key: str) -> bool:
        key = edition_key.lower()
        if key in self.exclude_editions:
            return False
        if self.include_editions is not None and key not in self.include_editions:
            return False
        return True

    def fetch(self, since: date | None) -> Iterator[RawIssue]:
        if not self.export_dir.is_dir():
            logger.warning("export dir %s does not exist; nothing to ingest", self.export_dir)
            return
        for path in sorted(self.export_dir.glob("*.eml")):
            try:
                issue = parse_eml(path)
            except Exception as exc:  # one bad file never kills the run
                logger.warning("skipping unparseable %s: %s", path.name, exc)
                continue
            if since is not None and issue.published_at < since:
                continue
            if not self._wanted(issue.edition_key):
                continue
            yield issue
