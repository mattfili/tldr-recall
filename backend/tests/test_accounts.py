"""Reader accounts: sign-up / sign-in / sign-out, and per-reader saved libraries.

Runs against the seeded pytest DB through the app. Every account a test creates is removed
again (the DB is reused across sessions), and the guest's seeded state is never touched.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from recall.auth.passwords import hash_password, verify_password
from recall.db import engine, ping
from recall.main import app

client = TestClient(app)


def _seeded() -> bool:
    try:
        ping()
        return len(client.get("/editions").json()) >= 3
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _seeded(), reason="seeded DB unreachable")

_DOMAIN = "accounts-test.invalid"
PASSWORD = "correct horse battery"


@pytest.fixture(autouse=True)
def _cleanup():
    yield
    with engine.begin() as conn:
        ids = "(SELECT id FROM users WHERE email LIKE :pat)"
        params = {"pat": f"%@{_DOMAIN}"}
        conn.execute(text(f"DELETE FROM user_issue_state WHERE user_id IN {ids}"), params)
        conn.execute(text(f"DELETE FROM user_content_state WHERE user_id IN {ids}"), params)
        conn.execute(text("DELETE FROM users WHERE email LIKE :pat"), params)


def _email() -> str:
    return f"reader-{uuid.uuid4().hex[:10]}@{_DOMAIN}"


def _signup(email: str | None = None, **extra) -> dict:
    resp = client.post(
        "/auth/signup", json={"email": email or _email(), "password": PASSWORD, **extra}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _auth(session: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {session['token']}"}


def test_password_hash_round_trip() -> None:
    stored = hash_password(PASSWORD)
    assert PASSWORD not in stored
    assert verify_password(PASSWORD, stored)
    assert not verify_password("wrong", stored)
    assert not verify_password(PASSWORD, None) and not verify_password(PASSWORD, "garbage")


def test_guest_is_the_default() -> None:
    assert client.get("/auth/me").json() == {"user": None, "invite_required": False}


def test_signup_login_me_logout() -> None:
    email = _email()
    session = _signup(email.upper(), display_name="  Ada  ")
    assert session["user"]["email"] == email  # normalised
    assert session["user"]["display_name"] == "Ada"
    assert client.get("/auth/me", headers=_auth(session)).json()["user"]["email"] == email

    again = client.post("/auth/login", json={"email": email, "password": PASSWORD}).json()
    assert again["token"] != session["token"] and again["user"]["id"] == session["user"]["id"]

    assert client.post("/auth/logout", headers=_auth(again)).json() == {"ok": True}
    assert client.get("/auth/me", headers=_auth(again)).status_code == 401
    assert client.get("/library", headers=_auth(again)).status_code == 401
    assert client.get("/auth/me", headers=_auth(session)).status_code == 200  # other session lives


def test_signup_and_login_rejections() -> None:
    email = _email()
    _signup(email)
    post = client.post
    assert post("/auth/signup", json={"email": email, "password": PASSWORD}).status_code == 409
    assert post("/auth/signup", json={"email": "nope", "password": PASSWORD}).status_code == 400
    assert post("/auth/signup", json={"email": _email(), "password": "short"}).status_code == 400
    wrong = post("/auth/login", json={"email": email, "password": "not the password"})
    unknown = post("/auth/login", json={"email": _email(), "password": PASSWORD})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()  # no hint about which half was wrong


def test_invite_code_gates_signup_only(monkeypatch) -> None:
    email = _email()
    _signup(email)
    monkeypatch.setattr("recall.config.settings.recall_signup_code", "let-me-in")
    assert client.get("/auth/me").json()["invite_required"] is True
    body = {"email": _email(), "password": PASSWORD}
    assert client.post("/auth/signup", json=body).status_code == 403
    assert client.post("/auth/signup", json={**body, "invite_code": "nope"}).status_code == 403
    assert client.post("/auth/signup", json={**body, "invite_code": "let-me-in"}).status_code == 200
    # an existing account signs in without it
    login = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200


def test_each_reader_has_their_own_saved_library() -> None:
    ada, bob = _signup(), _signup()
    guest_starred = client.get("/library?starred=true").json()["total"]
    assert client.get("/library?starred=true", headers=_auth(ada)).json()["total"] == 0

    content_id = client.get("/library?limit=1").json()["items"][0]["id"]
    assert client.put(f"/saves/{content_id}", headers=_auth(ada)).status_code == 200

    mine = client.get("/library?starred=true", headers=_auth(ada)).json()
    assert mine["total"] == 1 and mine["items"][0]["id"] == content_id
    assert client.get("/library?starred=true", headers=_auth(bob)).json()["total"] == 0
    assert client.get("/library?starred=true").json()["total"] == guest_starred


def test_read_state_is_per_reader() -> None:
    ada = _signup()
    issue = client.get("/issues?limit=1", headers=_auth(ada)).json()["items"][0]
    assert issue["read_state"] == "unread"  # a new reader has read nothing
    assert client.put(f"/issues/{issue['id']}/read", headers=_auth(ada)).status_code == 200
    mine = client.get("/issues?limit=1", headers=_auth(ada)).json()["items"][0]
    assert mine["read_state"] == "read"
    bob = _signup()
    theirs = client.get("/issues?limit=1", headers=_auth(bob)).json()["items"][0]
    assert theirs["read_state"] == "unread"
