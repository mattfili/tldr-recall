"""Reader-account schemas (mirrored in ``frontend/src/types.ts``)."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field


class AuthUser(BaseModel):
    id: UUID
    email: str
    display_name: str | None = None


class AuthState(BaseModel):
    """``GET /auth/me``: the signed-in reader (null = browsing as the guest)."""

    user: AuthUser | None
    invite_required: bool


class SignupRequest(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=1024)
    display_name: str | None = Field(default=None, max_length=120)
    invite_code: str | None = Field(default=None, max_length=256)


class LoginRequest(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=1024)


class AuthSession(BaseModel):
    """A fresh sign-in: the bearer token to keep, and who it belongs to."""

    token: str
    user: AuthUser


__all__ = ["AuthSession", "AuthState", "AuthUser", "LoginRequest", "SignupRequest"]
