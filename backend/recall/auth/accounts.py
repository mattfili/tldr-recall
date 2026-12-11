"""Reader accounts: sign up, sign in, sign out, and resolve a bearer token to a user.

"Simple" on purpose — email + password, opaque bearer tokens kept in ``user_sessions``.
No email verification, no password-reset mail (an operator resets one with
``recall set-password``), no rate limiting beyond scrypt's cost.

A request with NO token is the guest: the seeded stub reader (``auth/stub.py``), exactly
the pre-accounts behaviour, so a public deployment stays browsable without an account.

All ORM access goes through the repositories; callers own the commit.
"""

from __future__ import annotations

import hashlib
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from recall.auth.passwords import hash_password, verify_password
from recall.config import settings
from recall.repositories import UserRepository, UserSessionRepository

MIN_PASSWORD_LENGTH = 8
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AccountError(Exception):
    """A sign-up / sign-in failure with a reader-facing message and an HTTP status."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


def normalize_email(email: str) -> str:
    return email.strip().lower()


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _open_session(db: Session, user_id: uuid.UUID) -> str:
    token = secrets.token_urlsafe(32)
    UserSessionRepository(db).create(
        user_id=user_id,
        token_hash=_hash_token(token),
        expires_at=datetime.now(UTC) + timedelta(days=settings.recall_session_days),
    )
    return token


def _check_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise AccountError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")


def invite_required() -> bool:
    return bool(settings.recall_signup_code)


def sign_up(
    db: Session,
    *,
    email: str,
    password: str,
    display_name: str | None = None,
    invite_code: str | None = None,
):
    """Create an account and its first session. Returns ``(user, token)``."""
    expected = settings.recall_signup_code
    if expected and not secrets.compare_digest((invite_code or "").encode(), expected.encode()):
        raise AccountError("That invite code isn’t right.", 403)
    email = normalize_email(email)
    if not _EMAIL_RE.match(email):
        raise AccountError("Enter a valid email address.")
    _check_password(password)
    users = UserRepository(db)
    if users.get_by_email(email) is not None:
        raise AccountError("An account with that email already exists.", 409)
    user = users.create(
        email=email,
        display_name=(display_name or "").strip() or None,
        password_hash=hash_password(password),
    )
    return user, _open_session(db, user.id)


def sign_in(db: Session, *, email: str, password: str):
    """Returns ``(user, token)``; one generic error for unknown email / wrong password."""
    user = UserRepository(db).get_by_email(normalize_email(email))
    # Verify even when the user is missing so the two cases cost the same.
    ok = verify_password(password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not ok:
        raise AccountError("Wrong email or password.", 401)
    return user, _open_session(db, user.id)


def sign_out(db: Session, token: str) -> None:
    UserSessionRepository(db).delete_by_token_hash(_hash_token(token))


def user_for_token(db: Session, token: str):
    """The signed-in user for a bearer token, or None if it is unknown or expired."""
    row = UserSessionRepository(db).get_by_token_hash(_hash_token(token))
    if row is None or row.expires_at <= datetime.now(UTC):
        return None
    return UserRepository(db).get(row.user_id)


def set_password(db: Session, *, email: str, password: str) -> bool:
    """Operator reset (``recall set-password``). False when no such account exists."""
    _check_password(password)
    user = UserRepository(db).get_by_email(normalize_email(email))
    if user is None:
        return False
    UserRepository(db).set_password_hash(user.id, hash_password(password))
    return True


_DUMMY_HASH = hash_password("not-a-real-password")
