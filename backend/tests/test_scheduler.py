"""Server-side scheduler (ADR-0005): interval parsing, guarded run, lifespan gating.

Offline: the sync itself is monkeypatched and ``create_scheduler`` is faked, so no APScheduler
thread and no Gmail/DB access. Proves the scheduler starts ONLY when enabled (CI/tests never
spin a timer) and that concurrent runs are serialized.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from recall.jobs import scheduler as sched
from recall.jobs.scheduler import interval_to_seconds, run_sync_guarded


def test_interval_valid() -> None:
    assert interval_to_seconds("24h") == 86400
    assert interval_to_seconds("48h") == 172800
    assert interval_to_seconds("1w") == 604800
    assert interval_to_seconds("1W") == 604800  # case-insensitive


def test_interval_invalid_raises() -> None:
    with pytest.raises(ValueError, match="invalid sync interval"):
        interval_to_seconds("12h")


def test_run_sync_guarded_runs_and_threads_kwargs(monkeypatch) -> None:
    monkeypatch.setattr("recall.jobs.sync.sync", lambda **kw: {"ok": kw})
    out = run_sync_guarded(lookback="1y", exclude_editions=["ai"])
    assert out == {"ok": {"lookback": "1y", "exclude_editions": ["ai"]}}


def test_run_sync_guarded_skips_when_locked(monkeypatch) -> None:
    monkeypatch.setattr("recall.jobs.sync.sync", lambda **kw: {"ran": True})
    assert sched._sync_lock.acquire(blocking=False)
    try:
        assert run_sync_guarded() is None  # busy → None (endpoint turns this into 409)
    finally:
        sched._sync_lock.release()


def test_lifespan_starts_scheduler_only_when_enabled(monkeypatch) -> None:
    started = {"n": 0}

    class _FakeScheduler:
        def start(self) -> None:
            started["n"] += 1

        def shutdown(self, wait: bool = False) -> None:
            pass

    monkeypatch.setattr(sched, "create_scheduler", lambda: _FakeScheduler())
    from recall.main import app

    monkeypatch.setattr("recall.main.settings.recall_scheduler_enabled", False, raising=False)
    with TestClient(app):
        pass
    assert started["n"] == 0

    monkeypatch.setattr("recall.main.settings.recall_scheduler_enabled", True, raising=False)
    with TestClient(app):
        pass
    assert started["n"] == 1
