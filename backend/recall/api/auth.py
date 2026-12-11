"""Reader accounts — email + password, bearer-token sessions (``auth/accounts.py``).

* ``GET  /auth/me``     — who this request is (null user = the guest) + whether sign-up
  needs an invite code. Side-effect free.
* ``POST /auth/signup`` — create an account, returns ``{token, user}``.
* ``POST /auth/login``  — returns ``{token, user}``.
* ``POST /auth/logout`` — revoke the presented token (idempotent).

The client keeps the token and sends ``Authorization: Bearer <token>``; every per-reader
route resolves it through ``deps.current_user_id``.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from recall.api.deps import BearerToken, Db
from recall.auth import accounts
from recall.schemas.auth import AuthSession, AuthState, AuthUser, LoginRequest, SignupRequest

router = APIRouter(prefix="/auth", tags=["auth"])


def _user(user) -> AuthUser:  # noqa: ANN001 - ORM row, read here only via attributes
    return AuthUser(id=user.id, email=user.email, display_name=user.display_name)


@router.get("/me", response_model=AuthState)
def me(db: Db, token: BearerToken) -> AuthState:
    user = accounts.user_for_token(db, token) if token else None
    if token and user is None:
        raise HTTPException(status_code=401, detail="session expired — sign in again")
    return AuthState(
        user=_user(user) if user else None, invite_required=accounts.invite_required()
    )


@router.post("/signup", response_model=AuthSession)
def signup(body: SignupRequest, db: Db) -> AuthSession:
    try:
        user, token = accounts.sign_up(
            db,
            email=body.email,
            password=body.password,
            display_name=body.display_name,
            invite_code=body.invite_code,
        )
    except accounts.AccountError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.message) from exc
    db.commit()
    return AuthSession(token=token, user=_user(user))


@router.post("/login", response_model=AuthSession)
def login(body: LoginRequest, db: Db) -> AuthSession:
    try:
        user, token = accounts.sign_in(db, email=body.email, password=body.password)
    except accounts.AccountError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.message) from exc
    db.commit()
    return AuthSession(token=token, user=_user(user))


@router.post("/logout")
def logout(db: Db, token: BearerToken) -> dict[str, bool]:
    if token:
        accounts.sign_out(db, token)
        db.commit()
    return {"ok": True}
