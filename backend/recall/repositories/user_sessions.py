"""Sign-in session repository (migration 0006). Stores token hashes, never tokens."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import delete, select

from recall.models import UserSession
from recall.repositories.base import Repository


class UserSessionRepository(Repository):
    def create(self, *, user_id: uuid.UUID, token_hash: str, expires_at: datetime) -> UserSession:
        row = UserSession(user_id=user_id, token_hash=token_hash, expires_at=expires_at)
        self.session.add(row)
        self.session.flush()
        return row

    def get_by_token_hash(self, token_hash: str) -> UserSession | None:
        return self.session.scalar(select(UserSession).where(UserSession.token_hash == token_hash))

    def delete_by_token_hash(self, token_hash: str) -> None:
        self.session.execute(delete(UserSession).where(UserSession.token_hash == token_hash))
        self.session.flush()
