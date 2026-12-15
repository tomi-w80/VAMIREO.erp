"""Zwei-Faktor-Anmeldung und Passwortregeln (HL-401, TA-P02–P07)."""

import pyotp
import pytest
from sqlalchemy import select

from app.auth import mfa
from app.core import password_policy
from app.models import AuditEvent, AuthSession, Role, User
from tests import factories as f


def _login(http, username, password=f.PASSWORD):
    response = http.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    me = response.json()
    http.headers["X-CSRF-Token"] = me["csrf_token"]
    return me


def _actions(db) -> list[str]:
    return list(db.execute(select(AuditEvent.action).order_by(AuditEvent.id)).scalars())


@pytest.fixture(autouse=True)
def _reset_limiter():
    from app.auth.ratelimit import login_limiter

    login_limiter.reset()
    yield
    login_limiter.reset()


# ------------------------------------------------------------------ Pflicht bei Sys-Rechten


def test_admin_must_set_up_second_factor_before_anything_else(client, db):
    """TA-P03: Wer Sys-Rechte hat, richtet den zweiten Faktor ein, bevor er etwas anderes tut."""
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    me = _login(client, "sys")
    assert me["mfa"] == "setup" and me["mfa_required"] and not me["mfa_enabled"]
    blocked = client.get("/api/admin/users")
    assert blocked.status_code == 403 and blocked.headers["X-MFA-Required"] == "setup"
    assert client.get("/api/auth/me").status_code == 200  # Status abfragen geht

    setup = client.post("/api/auth/mfa/setup").json()
    assert setup["uri"].startswith("otpauth://totp/VAMIREO.erp:sys?")
    assert setup["qr_svg"].startswith("<svg") and "http://www.w3.org/2000/svg" in setup["qr_svg"]
    assert client.post("/api/auth/mfa/activate", json={"code": "000000"}).status_code == 400
    activated = client.post(
        "/api/auth/mfa/activate", json={"code": pyotp.TOTP(setup["secret"]).now()}
    )
    codes = activated.json()["recovery_codes"]
    assert len(codes) == 10 and len(set(codes)) == 10  # TA-P02
    assert client.get("/api/admin/users").status_code == 200
    assert client.get("/api/auth/me").json()["mfa"] == "ok"
    assert "user.mfa_enabled" in _actions(db)
    # Ein zweites Mal einrichten geht nicht – nur über Zurücksetzen (TA-P05)
    assert client.post("/api/auth/mfa/setup").status_code == 409


def test_secret_and_recovery_codes_are_not_stored_in_clear(client, db):
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    _login(client, "sys")
    codes = f.complete_mfa_setup(client, "sys")
    db.expire_all()
    user = db.execute(select(User).where(User.username == "sys")).scalar_one()
    secret = f.MFA["sys"]["secret"]
    assert secret.encode() not in user.mfa_secret_enc
    assert mfa.decrypt(user.mfa_secret_enc) == secret
    assert len(user.mfa_recovery_hashes) == 10
    assert not any(code in str(user.mfa_recovery_hashes) for code in codes)


def test_next_login_needs_code_and_hides_rights_until_then(client, db, make_client):
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.login(client, "sys")
    second = make_client()
    me = _login(second, "sys")
    assert me["mfa"] == "verify"
    assert me["roles"] == [] and me["permissions"] == []  # nichts preisgeben vor dem Code
    blocked = second.get("/api/admin/users")
    assert blocked.status_code == 403 and blocked.headers["X-MFA-Required"] == "verify"
    # Einrichten ist in diesem Zustand gesperrt
    assert second.post("/api/auth/mfa/setup").status_code == 403
    assert second.post("/api/auth/mfa/verify", json={"code": "123456"}).status_code == 400
    assert "auth.mfa_failed" in _actions(db)
    f.pass_mfa(second, "sys")
    assert second.get("/api/admin/users").status_code == 200
    assert second.get("/api/auth/me").json()["roles"] == ["system_admin"]


def test_code_is_valid_only_once(client, db, make_client):
    """TA-P02: Ein Code ist nur einmal gültig (kein Wiederholen eines abgefangenen Codes)."""
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.login(client, "sys")
    secret = f.MFA["sys"]["secret"]
    first, second = make_client(), make_client()
    _login(first, "sys")
    _login(second, "sys")
    # Der aktuelle Code ist schon bei der Einrichtung verbraucht; der nächste Zeitschritt geht
    totp = pyotp.TOTP(secret)
    import time

    code = totp.at(int(time.time()) + totp.interval)
    assert first.post("/api/auth/mfa/verify", json={"code": code}).status_code == 204
    assert second.post("/api/auth/mfa/verify", json={"code": code}).status_code == 400


def test_recovery_code_works_once(client, db, make_client):
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.login(client, "sys")
    code = f.MFA["sys"]["codes"][0]
    first, second = make_client(), make_client()
    _login(first, "sys")
    _login(second, "sys")
    assert first.post("/api/auth/mfa/verify", json={"code": code.upper()}).status_code == 204
    assert second.post("/api/auth/mfa/verify", json={"code": code}).status_code == 400
    event = db.execute(
        select(AuditEvent).where(AuditEvent.action == "auth.mfa_recovery_used")
    ).scalar_one()
    assert event.details == {"remaining": 9}


def test_wrong_codes_are_rate_limited(client, db, make_client):
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.login(client, "sys")
    other = make_client()
    _login(other, "sys")
    for _ in range(5):
        assert other.post("/api/auth/mfa/verify", json={"code": "111111"}).status_code == 400
    response = other.post("/api/auth/mfa/verify", json={"code": "111111"})
    assert response.status_code == 429
    assert "auth.mfa_blocked" in _actions(db)


def test_second_factor_cannot_be_switched_off_for_admins(client, db):
    """TA-P03: keine Einstellung, um den zweiten Faktor abzuschalten."""
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.login(client, "sys")
    code = pyotp.TOTP(f.MFA["sys"]["secret"]).now()
    response = client.post("/api/auth/mfa/disable", json={"code": code, "password": f.PASSWORD})
    assert response.status_code == 409


def test_role_granted_later_requires_setup_immediately(client, db, make_client):
    """Wer Sys-Rechte erhält, muss den zweiten Faktor einrichten, bevor er weiterarbeitet."""
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    target = f.user(db, "neu")
    f.login(client, "sys")
    other = make_client()
    assert _login(other, "neu")["mfa"] == "ok"
    client.put(f"/api/admin/users/{target.id}/roles", json={"roles": ["system_admin"]})
    blocked = other.get("/api/admin/users")
    assert blocked.status_code == 403 and blocked.headers["X-MFA-Required"] == "setup"


# --------------------------------------------------------------------- freiwillig (TA-P07)


def test_voluntary_second_factor_for_local_staff(client, db, make_client):
    f.user(db, "anna", Role.ERP_STOREKEEPER)
    me = _login(client, "anna")
    assert me["mfa"] == "ok" and not me["mfa_required"]
    f.complete_mfa_setup(client, "anna")
    other = make_client()
    assert _login(other, "anna")["mfa"] == "verify"
    assert other.get("/api/erp/v1/items").status_code == 403
    f.pass_mfa(other, "anna")
    assert other.get("/api/erp/v1/items").status_code == 200

    # Ausschalten nur mit Passwort und aktuellem Code
    secret = f.MFA["anna"]["secret"]
    assert (
        client.post(
            "/api/auth/mfa/disable", json={"code": "000000", "password": f.PASSWORD}
        ).status_code
        == 400
    )
    import time

    totp = pyotp.TOTP(secret)
    later = totp.at(int(time.time()) + totp.interval)
    wrong_pw = client.post("/api/auth/mfa/disable", json={"code": later, "password": "falsch"})
    assert wrong_pw.status_code == 400
    ok = client.post("/api/auth/mfa/disable", json={"code": later, "password": f.PASSWORD})
    assert ok.status_code == 204
    assert _login(make_client(), "anna")["mfa"] == "ok"
    assert "user.mfa_disabled" in _actions(db)


def test_directory_accounts_have_no_second_factor_here(client, db, monkeypatch):
    from app.auth import directory_login

    monkeypatch.setattr(directory_login, "enabled_for", lambda _user: True)
    monkeypatch.setattr(directory_login, "recheck_due", lambda _user: False)
    user = f.user(db, "winuser", Role.ERP_STOREKEEPER)
    f.login(client, "winuser")
    user.auth_source = "ldap"
    user.directory_id = "guid-1"
    user.password_hash = None
    db.commit()
    assert client.post("/api/auth/mfa/setup").status_code == 409


# ------------------------------------------------------------ Wiederherstellung und Reset


def test_renew_recovery_codes_needs_current_code(client, db):
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.login(client, "sys")
    old = list(f.MFA["sys"]["codes"])
    assert (
        client.post("/api/auth/mfa/recovery-codes", json={"code": old[0]}).status_code == 400
    )  # nur mit TOTP, nicht mit einem Wiederherstellungscode
    import time

    totp = pyotp.TOTP(f.MFA["sys"]["secret"])
    renewed = client.post(
        "/api/auth/mfa/recovery-codes",
        json={"code": totp.at(int(time.time()) + totp.interval)},
    )
    assert renewed.status_code == 200
    assert set(renewed.json()["recovery_codes"]).isdisjoint(old)


def test_reset_by_other_admin_only(client, db, make_client):
    """TA-P05: Zurücksetzen nur durch eine andere Person mit dem Recht, protokolliert."""
    admin = f.user(db, "sys", Role.SYSTEM_ADMIN)
    other_admin = f.user(db, "sys2", Role.SYSTEM_ADMIN)
    f.user(db, "anna", Role.ERP_STOREKEEPER)
    f.login(client, "sys")
    second = make_client()
    f.login(second, "sys2")
    anna = make_client()
    f.login(anna, "anna")

    assert anna.post(f"/api/admin/users/{other_admin.id}/mfa/reset").status_code == 403
    assert client.post(f"/api/admin/users/{admin.id}/mfa/reset").status_code == 403  # selbst
    response = client.post(f"/api/admin/users/{other_admin.id}/mfa/reset")
    assert response.status_code == 200 and not response.json()["mfa_enabled"]
    assert second.get("/api/auth/me").status_code == 401  # Sitzungen beendet
    assert _login(make_client(), "sys2")["mfa"] == "setup"
    assert "user.mfa_reset" in _actions(db)
    # Ohne eingerichteten zweiten Faktor gibt es nichts zurückzusetzen
    assert client.post(f"/api/admin/users/{other_admin.id}/mfa/reset").status_code == 409


def test_changed_secret_key_needs_reset(client, db, make_client, monkeypatch):
    """Anderer LH_SECRET_KEY: verständliche Meldung statt Fehler 500."""
    from app.core import crypto
    from app.core.config import get_settings

    f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.login(client, "sys")
    settings = get_settings()
    monkeypatch.setattr(settings, "secret_key", "ein-ganz-anderer-schluessel-1234567890")
    crypto._key.cache_clear()
    other = make_client()
    _login(other, "sys")
    response = other.post("/api/auth/mfa/verify", json={"code": "123456"})
    assert response.status_code == 409
    assert "zurückzusetzen" in response.json()["detail"]


def test_session_flag_is_per_session(client, db, make_client):
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.login(client, "sys")
    _login(make_client(), "sys")
    flags = sorted(db.execute(select(AuthSession.mfa_passed)).scalars())
    assert flags == [False, True]


# ------------------------------------------------------------------- Passwortregeln TA-P06


@pytest.mark.parametrize(
    ("password", "fragment"),
    [
        ("Kurz-123!", "mindestens 12"),
        ("qwertyuiop123", "verbreitet"),
        ("Passwort1234", "verbreitet"),
        ("aaaaaaaaaaaaaaab", "unterschiedliche"),
        (" Leerzeichen-vorne-1", "Leerzeichen"),
    ],
)
def test_password_policy_rejects(password, fragment):
    problems = password_policy.violations(password)
    assert problems and fragment in problems[0]


def test_password_policy_accepts_good_password_and_checks_username():
    assert password_policy.violations("Gruene-Wiese-am-Fluss-7") == []
    assert "Benutzernamen" in password_policy.violations("anna.beispiel-2026!", "anna.beispiel")[0]
    assert len(password_policy.common_passwords()) > 10000


def test_policy_applies_to_create_reset_and_own_change(client, db, make_client):
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    target = f.user(db, "anna", Role.ERP_STOREKEEPER)
    f.login(client, "sys")
    created = client.post(
        "/api/admin/users",
        json={
            "username": "bernd",
            "display_name": "Bernd Muster",
            "email": "bernd@example.org",
            "password": "qwertyuiop123",
            "roles": ["erp_storekeeper"],
            "send_welcome_mail": False,
        },
    )
    assert created.status_code == 422
    with_name = client.post(
        "/api/admin/users",
        json={
            "username": "bernd",
            "display_name": "Bernd Muster",
            "email": "bernd@example.org",
            "password": "bernd-und-sein-Garten-1",
            "roles": ["erp_storekeeper"],
            "send_welcome_mail": False,
        },
    )
    assert with_name.status_code == 422
    reset = client.post(
        f"/api/admin/users/{target.id}/password", json={"password": "anna-hat-Geburtstag-9"}
    )
    assert reset.status_code == 422  # enthält den Benutzernamen
    anna = make_client()
    f.login(anna, "anna")
    own = anna.post(
        "/api/me/password",
        json={"current_password": f.PASSWORD, "new_password": "password1234"},
    )
    assert own.status_code == 422
