"""``recall doctor`` — preflight for a self-hoster. Read-only; never mutates.

Checks the things that make a fresh setup fail *silently*: DB reachable, pgvector present,
migrations current, embedder configured, Gmail token available. Prints a report and the CLI
exits nonzero if anything is a hard FAIL (warnings don't fail — e.g. no embedder key just
means FTS-only per ADR-0003). Called by the ``setup-recall`` skill.

No secrets are printed — only whether a key/token is present and which backend/model is set.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

OK = "ok"
WARN = "warn"
FAIL = "fail"

#: backend/ — this file is backend/recall/jobs/doctor.py, so parents[2] is backend/.
_BACKEND_DIR = Path(__file__).resolve().parents[2]


@dataclass
class Check:
    name: str
    status: str
    detail: str


def _check_database() -> Check:
    from recall.db import ping

    try:
        ping()
        return Check("database", OK, "SELECT 1 succeeded")
    except Exception as exc:  # noqa: BLE001 - report any connection failure
        return Check("database", FAIL, f"cannot connect via DATABASE_URL: {exc}")


def _check_pgvector() -> Check:
    from sqlalchemy import text

    from recall.db import engine

    try:
        with engine.connect() as conn:
            installed = conn.execute(
                text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
            ).first()
            if installed:
                return Check("pgvector", OK, "extension installed")
            available = conn.execute(
                text("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'")
            ).first()
        if available:
            return Check(
                "pgvector", WARN, "available but not created yet (runs on `alembic upgrade head`)"
            )
        return Check("pgvector", FAIL, "not available — this Postgres lacks the pgvector extension")
    except Exception as exc:  # noqa: BLE001
        return Check("pgvector", FAIL, f"check failed: {exc}")


def _check_migrations() -> Check:
    try:
        from alembic.config import Config
        from alembic.runtime.migration import MigrationContext
        from alembic.script import ScriptDirectory

        from recall.db import engine

        cfg = Config()
        cfg.set_main_option("script_location", str(_BACKEND_DIR / "alembic"))
        head = ScriptDirectory.from_config(cfg).get_current_head()
        with engine.connect() as conn:
            current = MigrationContext.configure(conn).get_current_revision()
        if current == head:
            return Check("migrations", OK, f"at head ({head})")
        return Check(
            "migrations", FAIL, f"DB at {current}, head is {head} — run `alembic upgrade head`"
        )
    except Exception as exc:  # noqa: BLE001 - best-effort; don't hard-fail on introspection issues
        return Check("migrations", WARN, f"could not determine revision: {exc}")


def _check_embedder() -> Check:
    from recall.config import settings

    backend = (settings.recall_embed_backend or "").lower()
    if backend in ("", "none"):
        return Check("embedder", WARN, "no embed backend set — search runs FTS-only (ADR-0003)")
    if backend == "cloud" and not settings.embedding_api_key:
        return Check(
            "embedder", WARN, "EMBEDDING_API_KEY not set — FTS-only until it is (ADR-0003)"
        )
    return Check("embedder", OK, f"backend={backend}, model={settings.recall_embed_model}")


def _check_gmail() -> Check:
    from recall.config import settings
    from recall.jobs.gmail_dump import DEFAULT_TOKEN_PATH

    if settings.gmail_token_json:
        return Check("gmail", OK, "GMAIL_TOKEN_JSON set (server-side scheduler ready)")
    if DEFAULT_TOKEN_PATH.exists():
        return Check("gmail", OK, f"local read-only token present ({DEFAULT_TOKEN_PATH})")
    return Check(
        "gmail",
        WARN,
        "no Gmail token yet — run `recall gmail-dump` to mint one (skip if using mbox-split)",
    )


def run_doctor() -> list[Check]:
    """Run every preflight check and return the results (order = display order)."""
    return [
        _check_database(),
        _check_pgvector(),
        _check_migrations(),
        _check_embedder(),
        _check_gmail(),
    ]
