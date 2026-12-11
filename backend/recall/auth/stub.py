"""The guest reader (spec §11).

A single fixed user whose id matches the seeded ``users`` row. Requests that carry no
session token act as this user (``api/deps.current_user_id``); signed-in readers are real
``users`` rows (``auth/accounts.py``). It has no password hash, so nobody can sign in as it.
"""

from __future__ import annotations

from recall.auth.base import AuthProvider, User

STUB_USER = User(
    id="00000000-0000-0000-0000-000000000001",
    email=None,
    display_name="Local User",
)


class StubAuthProvider(AuthProvider):
    def current_user(self, request) -> User:  # noqa: ANN001 - Starlette Request, kept loose for now
        return STUB_USER
