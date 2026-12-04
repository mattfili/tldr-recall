"""Admin surface (ADR-0005): X-Admin-Token gating + /admin/status shape.

No real sync ever runs — ``run_sync_guarded`` is monkeypatched — so these stay offline and
fast. Auth is asserted from the outside via ``X-Admin-Token``. ``settings.recall_admin_token``
is patched per test (it's the module singleton ``require_admin`` reads at call time).
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from recall.main import app

client = TestClient(app)

_TOKEN_ATTR = "recall.api.deps.settings.recall_admin_token"


def test_sync_503_when_admin_token_unset(monkeypatch) -> None:
    monkeypatch.setattr(_TOKEN_ATTR, None, raising=False)
    assert client.post("/admin/sync").status_code == 503


def test_sync_401_without_header(monkeypatch) -> None:
    monkeypatch.setattr(_TOKEN_ATTR, "s3cret", raising=False)
    assert client.post("/admin/sync").status_code == 401


def test_sync_401_wrong_token(monkeypatch) -> None:
    monkeypatch.setattr(_TOKEN_ATTR, "s3cret", raising=False)
    assert client.post("/admin/sync", headers={"X-Admin-Token": "nope"}).status_code == 401


def test_sync_200_returns_counts(monkeypatch) -> None:
    monkeypatch.setattr(_TOKEN_ATTR, "s3cret", raising=False)
    fake = {"dump": {"written": 1}, "ingest": {"issues_created": 2}, "embed": {"embedded": 3}}
    monkeypatch.setattr("recall.jobs.scheduler.run_sync_guarded", lambda **kw: fake)
    resp = client.post("/admin/sync", headers={"X-Admin-Token": "s3cret"})
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "counts": fake}


def test_sync_409_when_a_run_is_in_progress(monkeypatch) -> None:
    monkeypatch.setattr(_TOKEN_ATTR, "s3cret", raising=False)
    monkeypatch.setattr("recall.jobs.scheduler.run_sync_guarded", lambda **kw: None)
    resp = client.post("/admin/sync", headers={"X-Admin-Token": "s3cret"})
    assert resp.status_code == 409


def test_status_requires_admin(monkeypatch) -> None:
    monkeypatch.setattr(_TOKEN_ATTR, "s3cret", raising=False)
    assert client.get("/admin/status").status_code == 401


def test_status_shape_with_token(monkeypatch) -> None:
    monkeypatch.setattr(_TOKEN_ATTR, "s3cret", raising=False)
    resp = client.get("/admin/status", headers={"X-Admin-Token": "s3cret"})
    assert resp.status_code == 200
    body = resp.json()
    assert {"scheduler_enabled", "sync_interval", "sync_lookback", "total_runs", "last_run"} <= set(
        body
    )
