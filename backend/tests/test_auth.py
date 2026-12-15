"""Anmeldung und Sitzungen (AUTH-005, AUTH-007, AUTH-008, AT-04)."""

import logging
from datetime import timedelta

from sqlalchemy import select, update

from app.models import AuditEvent, AuthSession, Role
from tests import factories as f


def test_login_success_sets_secure_cookie_flags(client, db):
    f.user(db, "anna", Role.ERP_STOREKEEPER)
    response = client.post("/api/auth/login", json={"username": "Anna", "password": f.PASSWORD})
    assert response.status_code == 200
    body = response.json()
    assert body["username"] == "anna"
    assert body["roles"] == ["erp_storekeeper"]
    cookies = response.headers.get_list("set-cookie")
    session_cookie = next(c for c in cookies if c.startswith("lh_session="))
    assert "HttpOnly" in session_cookie
    assert "samesite=strict" in session_cookie.lower()
    assert "Path=/api" in session_cookie


def test_session_token_is_stored_only_as_hash(client, db):
    f.user(db, "anna", Role.ERP_STOREKEEPER)
    client.post("/api/auth/login", json={"username": "anna", "password": f.PASSWORD})
    token = client.cookies.get("lh_session")
    stored = db.execute(select(AuthSession.token_hash)).scalar_one()
    assert token and stored != token and len(stored) == 64


def test_wrong_password_and_unknown_user_give_same_answer(client, db):
    f.user(db, "anna", Role.ERP_STOREKEEPER)
    wrong = client.post("/api/auth/login", json={"username": "anna", "password": "falsch-falsch"})
    unknown = client.post("/api/auth/login", json={"username": "gibtsnicht", "password": "x"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_deactivated_user_cannot_login(client, db):
    """AT-04"""
    f.user(db, "alt", Role.ERP_STOREKEEPER, active=False)
    response = client.post("/api/auth/login", json={"username": "alt", "password": f.PASSWORD})
    assert response.status_code == 401


def test_deactivation_ends_running_session(client, db, make_client):
    """AUTH-007: Sperre wirkt sofort, auch auf bestehende Sitzungen."""
    admin = f.user(db, "admin", Role.SYSTEM_ADMIN)
    anna = f.user(db, "anna", Role.ERP_STOREKEEPER)
    f.login(client, "anna")
    assert client.get("/api/auth/me").status_code == 200

    admin_http = make_client()
    f.login(admin_http, admin.username)
    assert admin_http.post(f"/api/admin/users/{anna.id}/deactivate").status_code == 200

    assert client.get("/api/auth/me").status_code == 401


def test_rate_limit_blocks_after_repeated_failures(client, db):
    f.user(db, "anna", Role.ERP_STOREKEEPER)
    for _ in range(5):
        client.post("/api/auth/login", json={"username": "anna", "password": "falsch-falsch"})
    blocked = client.post("/api/auth/login", json={"username": "anna", "password": f.PASSWORD})
    assert blocked.status_code == 429


def test_me_requires_login(client):
    assert client.get("/api/auth/me").status_code == 401


def test_forged_session_cookie_is_rejected(client):
    client.cookies.set("lh_session", "erfunden", path="/api")
    assert client.get("/api/auth/me").status_code == 401


def test_logout_requires_csrf_and_invalidates_session(client, db):
    f.user(db, "anna", Role.ERP_STOREKEEPER)
    f.login(client, "anna")
    csrf = client.headers.pop("X-CSRF-Token")
    assert client.post("/api/auth/logout").status_code == 403  # ohne CSRF-Header

    client.headers["X-CSRF-Token"] = csrf
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_idle_session_expires(client, db):
    f.user(db, "anna", Role.ERP_STOREKEEPER)
    f.login(client, "anna")
    stmt = select(AuthSession.last_seen_at)
    old = db.execute(stmt).scalar_one() - timedelta(hours=2)
    db.execute(update(AuthSession).values(last_seen_at=old))
    db.commit()
    assert client.get("/api/auth/me").status_code == 401


def test_audit_written_without_password(client, db, caplog):
    """AT-16 / SEC-003: Anmeldung erzeugt Audit-Eintrag; Passwort taucht nirgends auf."""
    f.user(db, "anna", Role.ERP_STOREKEEPER)
    with caplog.at_level(logging.DEBUG):
        f.login(client, "anna")
        client.post("/api/auth/login", json={"username": "anna", "password": "Geheim-Falsch-9"})
    actions = db.execute(select(AuditEvent.action, AuditEvent.details)).all()
    assert {"auth.login", "auth.login_failed"} <= {a for a, _ in actions}
    assert f.PASSWORD not in caplog.text and "Geheim-Falsch-9" not in caplog.text
    assert all(f.PASSWORD not in str(d) for _, d in actions)
