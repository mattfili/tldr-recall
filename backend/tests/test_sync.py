"""``recall sync`` — lookback/query helpers, edition filter, orchestration (Phase B).

Fully offline: no Gmail, no network, no DB. The pull/ingest/embed stages are monkeypatched
so we prove orchestration (ordering, that lookback→since and excludes are threaded through)
without touching Postgres — the real ingest is covered by test_ingest_pipeline.py.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest

from recall.ingestion.base import RawIssue
from recall.jobs.sync import build_gmail_query, lookback_to_since, sync

# ─────────────────────────── lookback helpers ───────────────────────────


def test_lookback_all_is_none() -> None:
    assert lookback_to_since("all") is None


def test_lookback_windows() -> None:
    assert lookback_to_since("1y") == date.today() - timedelta(days=365)
    assert lookback_to_since("3m") == date.today() - timedelta(days=90)
    assert lookback_to_since("ALL") is None  # case-insensitive


def test_lookback_invalid_raises() -> None:
    with pytest.raises(ValueError, match="invalid lookback"):
        lookback_to_since("2w")


# ─────────────────────────── gmail query builder ───────────────────────────


def test_query_uses_newer_than_for_lookback() -> None:
    q = build_gmail_query(lookback="1y")
    assert "from:" in q
    assert "newer_than:1y" in q


def test_query_all_has_no_time_bound() -> None:
    q = build_gmail_query(lookback="all")
    assert "newer_than" not in q and "after:" not in q


def test_query_since_overrides_lookback() -> None:
    q = build_gmail_query(lookback="1y", since=date(2025, 1, 2))
    assert "after:2025/01/02" in q
    assert "newer_than" not in q


# ─────────────────────────── edition filter (source-level) ───────────────────────────


def _issue(edition_key: str) -> RawIssue:
    return RawIssue(
        edition_key=edition_key,
        published_at=date(2026, 1, 1),
        subject=f"{edition_key} issue",
        source_kind="gmail",
        source_ref=f"ref-{edition_key}",
        sections=[],
    )


def _seed_export_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, editions: list[str]) -> None:
    """Create one dummy .eml per edition and map parse_eml by filename stem."""
    from recall.ingestion import gmail_export

    stem_to_edition = {ek: ek for ek in editions}
    for ek in editions:
        (tmp_path / f"{ek}.eml").write_text("x")
    monkeypatch.setattr(gmail_export, "parse_eml", lambda p: _issue(stem_to_edition[p.stem]))


def test_exclude_editions_drops_them(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from recall.ingestion.gmail_export import GmailExportSource

    _seed_export_dir(tmp_path, monkeypatch, ["tldr", "ai", "founders"])
    src = GmailExportSource(tmp_path, exclude_editions=["founders"])
    assert sorted(i.edition_key for i in src.fetch(None)) == ["ai", "tldr"]


def test_include_editions_is_an_allowlist(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from recall.ingestion.gmail_export import GmailExportSource

    _seed_export_dir(tmp_path, monkeypatch, ["tldr", "ai", "founders"])
    src = GmailExportSource(tmp_path, include_editions=["ai"])
    assert [i.edition_key for i in src.fetch(None)] == ["ai"]


def test_exclude_wins_over_include(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from recall.ingestion.gmail_export import GmailExportSource

    _seed_export_dir(tmp_path, monkeypatch, ["ai"])
    src = GmailExportSource(tmp_path, include_editions=["ai"], exclude_editions=["ai"])
    assert list(src.fetch(None)) == []


# ─────────────────────────── sync orchestration ───────────────────────────


@pytest.fixture
def captured(monkeypatch: pytest.MonkeyPatch) -> dict:
    """Patch all three stages; record what sync threaded into each."""
    calls: dict = {}

    import recall.ingestion.pipeline as pipeline
    import recall.jobs.embed_backfill as embed_mod
    import recall.jobs.gmail_dump as dump

    def fake_dump(dest, query):  # noqa: ANN001
        calls["dump_query"] = query
        return {"written": 1, "skipped_existing": 0}

    def fake_ingest(*, since, replace, source):  # noqa: ANN001
        calls["since"] = since
        calls["replace"] = replace
        calls["exclude"] = set(source.exclude_editions)
        return {"issues_created": 2}

    def fake_embed(*, backend):  # noqa: ANN001
        calls["embed_backend"] = backend
        return {"embedded": 3}

    monkeypatch.setattr(dump, "gmail_dump", fake_dump)
    monkeypatch.setattr(pipeline, "ingest", fake_ingest)
    monkeypatch.setattr(embed_mod, "embed_backfill", fake_embed)
    return calls


def test_sync_runs_all_three_stages(captured: dict) -> None:
    results = sync(lookback="1y", exclude_editions=["founders"])
    assert set(results) == {"dump", "ingest", "embed"}
    assert "newer_than:1y" in captured["dump_query"]
    assert captured["since"] == lookback_to_since("1y")
    assert captured["exclude"] == {"founders"}
    assert captured["embed_backend"] == "cloud"


def test_sync_no_pull_skips_dump(captured: dict) -> None:
    results = sync(lookback="all", pull=False, embed=False)
    assert set(results) == {"ingest"}
    assert captured["since"] is None  # 'all' lookback


def test_sync_since_overrides_lookback(captured: dict) -> None:
    sync(since=date(2025, 6, 1), lookback="1y")
    assert captured["since"] == date(2025, 6, 1)
    assert "after:2025/06/01" in captured["dump_query"]
