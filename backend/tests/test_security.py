"""Security tests: authentication, CSRF, lockout, rate limits, session handling, headers."""

from datetime import UTC

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.db import AuditEvent, AuthSession, User, get_engine
from app.main import app
from app.security import hash_password, password_problem, verify_password

PASSWORD = "correct horse battery"


def _register(client, email="a@example.com", password=PASSWORD):
    return client.post("/api/auth/register", json={"email": email, "name": "A", "password": password})


def test_passwords_are_hashed_with_argon2id():
    h = hash_password(PASSWORD)
    assert h.startswith("$argon2id$") and PASSWORD not in h
    assert verify_password(h, PASSWORD) and not verify_password(h, "wrong password!")


def test_password_policy():
    assert password_problem("short") is not None
    assert password_problem("password123") is not None
    assert password_problem("aaaaaaaaaaaa") is not None
    assert password_problem("asha.kumar2025", "asha.kumar@example.com") is not None
    assert password_problem(PASSWORD) is None


def test_register_sets_httponly_cookie_and_stores_only_token_hash():
    client = TestClient(app)
    res = _register(client)
    assert res.status_code == 201
    cookies = res.headers.get_list("set-cookie")
    session_cookie = next(c for c in cookies if c.startswith("augus_session="))
    assert "HttpOnly" in session_cookie and "SameSite=lax" in session_cookie
    token = client.cookies.get("augus_session")
    with Session(get_engine()) as db:
        stored = db.exec(select(AuthSession)).one()
        assert stored.token_hash != token and len(stored.token_hash) == 64


def test_first_user_is_admin_and_duplicates_rejected():
    client = TestClient(app)
    assert _register(client).json()["user"]["role"] == "admin"
    assert _register(TestClient(app), "b@example.com").json()["user"]["role"] == "learner"
    assert _register(TestClient(app)).status_code == 409


def test_csrf_token_required_for_state_changes():
    client = TestClient(app)
    csrf = _register(client).json()["csrf_token"]
    assert client.post("/api/sessions", json={"kind": "daily"}).status_code == 403
    assert client.post("/api/sessions", json={"kind": "daily"}, headers={"X-CSRF-Token": "forged"}).status_code == 403
    assert client.post("/api/sessions", json={"kind": "daily"}, headers={"X-CSRF-Token": csrf}).status_code == 201
    assert client.get("/api/attempts").status_code == 200  # safe methods need no token


def test_login_logout_and_generic_errors():
    client = TestClient(app)
    _register(client)
    fresh = TestClient(app)
    wrong = fresh.post("/api/auth/login", json={"email": "a@example.com", "password": "wrong password!"})
    unknown = fresh.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong password!"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["detail"] == unknown.json()["detail"]  # no account enumeration
    ok = fresh.post("/api/auth/login", json={"email": "A@Example.com", "password": PASSWORD})
    assert ok.status_code == 200
    fresh.headers["X-CSRF-Token"] = ok.json()["csrf_token"]
    assert fresh.get("/api/auth/me").json()["user"]["email"] == "a@example.com"
    assert fresh.post("/api/auth/logout").status_code == 204
    assert fresh.get("/api/attempts").status_code == 401


def test_account_lockout_after_repeated_failures():
    client = TestClient(app)
    _register(client)
    attacker = TestClient(app)
    for _ in range(5):
        attacker.post("/api/auth/login", json={"email": "a@example.com", "password": "wrong password!"})
    locked = attacker.post("/api/auth/login", json={"email": "a@example.com", "password": PASSWORD})
    assert locked.status_code == 429
    with Session(get_engine()) as db:
        events = [e.event for e in db.exec(select(AuditEvent)).all()]
    assert events.count("login_failed") == 5 and "login_locked" in events


def test_login_rate_limit_per_ip():
    client = TestClient(app)
    codes = [client.post("/api/auth/login", json={"email": f"x{i}@example.com", "password": "whatever123"}).status_code for i in range(12)]
    assert codes[:10] == [401] * 10 and codes[10] == 429


def test_password_change_signs_out_other_sessions():
    a = TestClient(app)
    a.headers["X-CSRF-Token"] = _register(a).json()["csrf_token"]
    b = TestClient(app)
    b.post("/api/auth/login", json={"email": "a@example.com", "password": PASSWORD})
    assert b.get("/api/attempts").status_code == 200
    res = a.post("/api/auth/password", json={"current_password": PASSWORD, "new_password": "a brand new passphrase"})
    assert res.status_code == 204
    assert b.get("/api/attempts").status_code == 401
    assert a.get("/api/attempts").status_code == 200


def test_delete_account_requires_password_and_removes_user():
    client = TestClient(app)
    client.headers["X-CSRF-Token"] = _register(client).json()["csrf_token"]
    assert client.request("DELETE", "/api/me", json={"password": "nope nope nope"}).status_code == 400
    assert client.request("DELETE", "/api/me", json={"password": PASSWORD}).status_code == 204
    with Session(get_engine()) as db:
        assert db.exec(select(User)).all() == []


def test_admin_stats_requires_admin():
    admin = TestClient(app)
    _register(admin)
    learner = TestClient(app)
    _register(learner, "b@example.com")
    assert admin.get("/api/admin/stats").status_code == 200
    assert learner.get("/api/admin/stats").status_code == 403


def test_expired_session_is_rejected():
    from datetime import datetime, timedelta

    client = TestClient(app)
    _register(client)
    with Session(get_engine()) as db:
        row = db.exec(select(AuthSession)).one()
        row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        db.add(row)
        db.commit()
    assert client.get("/api/attempts").status_code == 401


def test_metrics_endpoint_exposes_prometheus_format():
    client = TestClient(app)
    client.get("/api/health")
    body = client.get("/metrics").text
    assert "augus_http_requests_total" in body
