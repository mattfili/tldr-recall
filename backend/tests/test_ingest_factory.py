"""IngestionSource factory selection (ADR-0004). Pure/offline — no DB, no network.

Mirrors the embeddings factory tests: assert each ``RECALL_INGEST_SOURCE`` value resolves
to the right concrete source, that unknown values raise, and that kwargs forward to the
source constructor. This is the seam the reframe finally *wires* — before, both call sites
hardcoded ``GmailExportSource()`` and the config value was never read.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from recall.ingestion.factory import get_ingestion_source
from recall.ingestion.gmail_export import GmailExportSource


@pytest.mark.parametrize("kind", ["gmail_export", "gmail", "GMAIL_EXPORT", "Gmail"])
def test_gmail_kinds_resolve_to_gmail_export_source(kind: str) -> None:
    source = get_ingestion_source(kind)
    assert isinstance(source, GmailExportSource)


def test_default_reads_config(monkeypatch: pytest.MonkeyPatch) -> None:
    """kind=None falls back to settings.recall_ingest_source."""
    from recall.ingestion import factory

    monkeypatch.setattr(factory.settings, "recall_ingest_source", "gmail", raising=False)
    assert isinstance(get_ingestion_source(), GmailExportSource)


def test_unknown_source_raises() -> None:
    with pytest.raises(ValueError, match="unknown ingest source"):
        get_ingestion_source("tldr_rest")


def test_kwargs_forward_to_source(tmp_path: Path) -> None:
    """Extra kwargs reach the concrete constructor (e.g. export_dir)."""
    source = get_ingestion_source("gmail_export", export_dir=tmp_path)
    assert isinstance(source, GmailExportSource)
    assert source.export_dir == tmp_path
