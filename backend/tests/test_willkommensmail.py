"""Neue Benutzer: E-Mail-Pflicht, Zugangsdaten per E-Mail, Passwortänderung bei erster
Anmeldung (Nr. 39, AUTH-001, AUTH-009, SEC-003)."""

import logging
import smtplib

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.mail import smtp
from app.models import AuditEvent, Role, User
from tests import factories as f

PASSWORD = "Start-Passwort-2026"
NEW = {
    "username": "neu.kollegin",
    "display_name": "Erika Neumann",
    "email": "Erika.Neumann@Example.org",
    "password": PASSWORD,
    "roles": ["erp_storekeeper", "erp_lead"],
}


class FakeSMTP:
    sent: list = []
    fail: Exception | None = None

    def __init__(self, host, port, timeout=None, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, context=None):
        pass

    def login(self, user, password):
        pass

    def send_message(self, message):
        if FakeSMTP.fail:
            raise FakeSMTP.fail
        FakeSMTP.sent.append(message)


@pytest.fixture
def mailer(monkeypatch):
    FakeSMTP.sent, FakeSMTP.fail = [], None
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    for name, value in {
        "LH_MAIL": "smtp",
        "LH_SMTP_HOST": "mail.example.org",
        "LH_MAIL_FROM": "VAMIREO <vamireo@example.org>",
        "LH_PUBLIC_URL": "https://vamireo.example.org",
    }.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    yield FakeSMTP
    monkeypatch.undo()
    get_settings.cache_clear()


@pytest.fixture
def sys(client, db):
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.login(client, "sys")
    return client


# ------------------------------------------------------------------ Anlegen


def test_email_is_required_and_validated(sys):
    without = {k: v for k, v in NEW.items() if k != "email"}
    assert sys.post("/api/admin/users", json=without).status_code == 422
    for bad in ("", "keine-adresse", "a@b"):
        assert sys.post("/api/admin/users", json={**NEW, "email": bad}).status_code == 422


def test_new_user_gets_credentials_by_mail(sys, db, mailer):
    response = sys.post("/api/admin/users", json=NEW)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["email"] == "erika.neumann@example.org"
    assert body["must_change_password"] is True
    assert body["mail_status"] == "sent" and "verschickt" in body["mail_message"]
    assert PASSWORD not in response.text  # die Antwort wiederholt das Passwort nicht

    assert len(mailer.sent) == 1
    mail = mailer.sent[0]
    assert mail["To"] == "erika.neumann@example.org"
    assert mail["Subject"] == "Ihr Zugang zu VAMIREO.erp"
    text = mail.get_content()
    assert "Guten Tag Erika Neumann," in text
    assert "https://vamireo.example.org" in text
    assert "neu.kollegin" in text and PASSWORD in text
    assert "Lager" in text and "Lagerleitung" in text
    assert "ändern" in text


def test_admin_can_skip_the_mail(sys, mailer):
    response = sys.post("/api/admin/users", json={**NEW, "send_welcome_mail": False})
    assert response.status_code == 201
    assert response.json()["mail_status"] is None
    assert mailer.sent == []


def test_account_is_created_even_if_mail_is_off_or_fails(sys, db, mailer, monkeypatch):
    mailer.fail = smtplib.SMTPAuthenticationError(535, b"denied")
    failed = sys.post("/api/admin/users", json=NEW).json()
    assert failed["mail_status"] == "auth"
    assert "Anmeldung" in failed["mail_message"] and "persönlich" in failed["mail_message"]
    assert db.execute(select(User).where(User.username == "neu.kollegin")).scalar_one()

    monkeypatch.setenv("LH_MAIL", "disabled")
    get_settings.cache_clear()
    off = sys.post("/api/admin/users", json={**NEW, "username": "zweite"}).json()
    assert off["mail_status"] == "disabled" and "nicht eingerichtet" in off["mail_message"]


def test_no_password_or_address_in_audit_and_logs(sys, db, mailer, caplog):
    with caplog.at_level(logging.DEBUG):
        sys.post("/api/admin/users", json=NEW)
    events = db.execute(select(AuditEvent)).scalars().all()
    mailed = [e for e in events if e.action == "user.credentials_mailed"]
    assert mailed and mailed[0].details == {"status": "sent", "reset": False}
    for secret in (PASSWORD, "erika.neumann@example.org"):
        assert all(secret not in str(e.details) for e in events)
        assert secret not in caplog.text


def test_only_system_admin_creates_users(client, make_client, db, mailer):
    for name, role in (
        ("org", Role.ERP_ADMIN),
        ("lead", Role.ERP_LEAD),
        ("anna", Role.ERP_STOREKEEPER),
    ):
        f.user(db, name, role)
        http = make_client()
        f.login(http, name)
        assert http.post("/api/admin/users", json=NEW).status_code == 403
    assert make_client().post("/api/admin/users", json=NEW).status_code in (401, 403)
    assert mailer.sent == []


# --------------------------------------------- Passwortänderung bei Erstanmeldung


def test_first_login_requires_password_change(sys, make_client, db):
    sys.post("/api/admin/users", json=NEW)

    http = make_client()
    f.login(http, "neu.kollegin", PASSWORD)
    me = http.get("/api/auth/me").json()
    assert me["must_change_password"] is True
    # Alles andere ist serverseitig gesperrt – nicht nur in der Oberfläche
    for path in (
        "/api/erp/v1/items",
        "/api/erp/v1/partners",
        "/api/me/profile",
    ):
        blocked = http.get(path)
        assert blocked.status_code == 403, path
        assert blocked.headers.get("X-Password-Change-Required") == "1"

    wrong = http.post(
        "/api/me/password", json={"current_password": "falsch-falsch-1", "new_password": "x" * 12}
    )
    assert wrong.status_code == 422
    same = http.post(
        "/api/me/password", json={"current_password": PASSWORD, "new_password": PASSWORD}
    )
    assert same.status_code == 422
    changed = http.post(
        "/api/me/password",
        json={"current_password": PASSWORD, "new_password": "Mein-eigenes-Passwort-1"},
    )
    assert changed.status_code == 204
    assert http.get("/api/auth/me").json()["must_change_password"] is False
    assert http.get("/api/erp/v1/items").status_code == 200


def test_existing_accounts_are_not_affected(client, db):
    f.user(db, "anna", Role.ERP_STOREKEEPER)
    f.login(client, "anna")
    assert client.get("/api/auth/me").json()["must_change_password"] is False
    assert client.get("/api/me/profile").status_code == 200


def test_logout_works_while_change_is_pending(sys, make_client):
    sys.post("/api/admin/users", json=NEW)
    http = make_client()
    f.login(http, "neu.kollegin", PASSWORD)
    assert http.post("/api/auth/logout").status_code == 204
    assert http.get("/api/auth/me").status_code == 401


# ---------------------------------------------------- Passwort neu vergeben


def test_reset_with_mail_sends_new_password_and_forces_change(sys, db, mailer, make_client):
    anna = f.user(db, "anna", Role.ERP_STOREKEEPER)
    anna.email = "anna@example.org"
    db.commit()
    response = sys.post(
        f"/api/admin/users/{anna.id}/password",
        json={"password": "Neues-Start-Passwort-1", "send_mail": True},
    )
    assert response.status_code == 200
    assert response.json()["mail_status"] == "sent"
    assert response.json()["must_change_password"] is True
    mail = mailer.sent[-1]
    assert mail["Subject"] == "VAMIREO.erp: Ihr neues Passwort"
    assert "Neues-Start-Passwort-1" in mail.get_content()

    http = make_client()
    f.login(http, "anna", "Neues-Start-Passwort-1")
    assert http.get("/api/auth/me").json()["must_change_password"] is True


def test_reset_without_mail_and_without_address(sys, db, mailer):
    bernd = f.user(db, "bernd", Role.ERP_STOREKEEPER)
    url = f"/api/admin/users/{bernd.id}/password"
    with_mail = sys.post(url, json={"password": "Neues-Start-Passwort-1", "send_mail": True})
    assert with_mail.status_code == 409
    plain = sys.post(url, json={"password": "Neues-Start-Passwort-1"})
    assert plain.status_code == 200 and plain.json()["mail_status"] is None
    assert mailer.sent == []


def test_admin_resetting_own_password_is_not_locked_out(sys, db):
    me = db.execute(select(User).where(User.username == "sys")).scalar_one()
    response = sys.post(f"/api/admin/users/{me.id}/password", json={"password": "Neu-Admin-2026-x"})
    assert response.json()["must_change_password"] is False


def test_mail_text_without_public_url(db, monkeypatch):
    from app.mail import welcome

    monkeypatch.setenv("LH_PUBLIC_URL", "")
    get_settings.cache_clear()
    user = f.user(db, "neu", Role.ERP_STOREKEEPER)
    _, text = welcome.compose(db, user, "x")
    assert "erhalten Sie von Ihrer Administration" in text
    get_settings.cache_clear()
    assert smtp.reason("auth")
