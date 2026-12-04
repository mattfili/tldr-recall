"""``recall doctor`` preflight (Phase F). DB checks run against the seeded test DB (conftest);
embedder/gmail states are monkeypatched so they're deterministic regardless of the local .env.
"""

from __future__ import annotations

from recall.jobs import doctor
from recall.jobs.doctor import FAIL, OK, WARN, run_doctor


def test_all_checks_present_with_valid_status() -> None:
    checks = run_doctor()
    assert {c.name for c in checks} == {"database", "pgvector", "migrations", "embedder", "gmail"}
    assert all(c.status in {OK, WARN, FAIL} for c in checks)


def test_db_pgvector_migrations_ok_against_test_db() -> None:
    by_name = {c.name: c for c in run_doctor()}
    assert by_name["database"].status == OK
    assert by_name["pgvector"].status == OK
    assert by_name["migrations"].status == OK


def test_embedder_warns_without_key(monkeypatch) -> None:
    monkeypatch.setattr("recall.config.settings.recall_embed_backend", "cloud", raising=False)
    monkeypatch.setattr("recall.config.settings.embedding_api_key", None, raising=False)
    assert doctor._check_embedder().status == WARN


def test_embedder_ok_with_key(monkeypatch) -> None:
    monkeypatch.setattr("recall.config.settings.recall_embed_backend", "cloud", raising=False)
    monkeypatch.setattr("recall.config.settings.embedding_api_key", "sk-test", raising=False)
    assert doctor._check_embedder().status == OK


def test_gmail_ok_with_token_json(monkeypatch) -> None:
    monkeypatch.setattr(
        "recall.config.settings.gmail_token_json", '{"refresh_token": "x"}', raising=False
    )
    assert doctor._check_gmail().status == OK
