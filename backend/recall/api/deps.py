"""FastAPI dependencies for the read endpoints (#3).

Provides the request-scoped DB session and resolves the current reader's user id. Auth is the
stub provider (spec §11): a single fixed user whose id matches the seeded ``users`` row, so
``starred`` resolves against real ``user_content_state`` rows and per-Issue ``read_state``
against ``user_issue_state`` (ADR-0002).

Dependencies are exported as ``Annotated`` aliases (``Db`` / ``CurrentUserId``) so routes declare
``db: Db`` rather than ``db = Depends(...)`` — this keeps the ``Depends()`` call out of argument
defaults (ruff B008) while staying idiomatic FastAPI.
"""

from __future__ import annotations

import secrets
import uuid
from typing import Annotated

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from recall.auth.stub import STUB_USER
from recall.config import settings
from recall.db import get_db

__all__ = ["AdminAuth", "CurrentUserId", "Db", "current_user_id", "get_db", "require_admin"]


def current_user_id() -> uuid.UUID:
    """The current reader's user id (stub auth: the single seeded user)."""
    return uuid.UUID(STUB_USER.id)


def require_admin(x_admin_token: Annotated[str | None, Header()] = None) -> None:
    """Guard the /admin surface with ``RECALL_ADMIN_TOKEN`` (ADR-0005).

    503 if no admin token is configured (the surface is off), 401 on a missing/wrong token.
    Constant-time compare so the check doesn't leak the secret via timing.
    """
    expected = settings.recall_admin_token
    if not expected:
        raise HTTPException(
            status_code=503, detail="admin surface disabled: RECALL_ADMIN_TOKEN not set"
        )
    if not x_admin_token or not secrets.compare_digest(x_admin_token, expected):
        raise HTTPException(status_code=401, detail="invalid or missing X-Admin-Token")


# Annotated dependency aliases used in route signatures.
Db = Annotated[Session, Depends(get_db)]
CurrentUserId = Annotated[uuid.UUID, Depends(current_user_id)]
AdminAuth = Annotated[None, Depends(require_admin)]
