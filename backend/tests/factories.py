"""Synthetische Testdaten – niemals echte Personen (CLAUDE.md)."""

from itertools import count

import pyotp
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import AuthSource, Role, User, UserRole

PASSWORD = "Test-Passwort-123!"  # noqa: S105
_seq = count(1)

# Hashing einmal vorab – Argon2 ist absichtlich langsam.
_PASSWORD_HASH = hash_password(PASSWORD)


def user(db: Session, username: str | None = None, *roles: Role, active: bool = True) -> User:
    u = User(
        username=username or f"user{next(_seq)}",
        display_name="Test Person",
        auth_source=AuthSource.LOCAL,
        password_hash=_PASSWORD_HASH,
        is_active=active,
        roles=[UserRole(role=r) for r in roles],
    )
    db.add(u)
    db.commit()
    return u


def department(db: Session, name: str = "Werkstatt", active: bool = True):
    from sqlalchemy import select

    from app.models import Department

    existing = db.execute(select(Department).where(Department.name == name)).scalar_one_or_none()
    if existing:
        return existing
    d = Department(name=name, is_active=active)
    db.add(d)
    db.commit()
    return d


#: Zwei-Faktor der Testkonten: Geheimnis und noch unbenutzte Wiederherstellungscodes
MFA: dict[str, dict] = {}


def login(http: TestClient, username: str, password: str = PASSWORD, *, mfa: bool = True) -> str:
    """Meldet an und setzt den CSRF-Header für Folgeanfragen. Gibt das CSRF-Token zurück.

    Konten mit Sys-Rechten brauchen den zweiten Faktor (HL-401): Mit ``mfa`` wird er wie in
    der Authenticator-App eingerichtet bzw. bestätigt, damit Tests direkt weiterarbeiten können.
    """
    response = http.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    me = response.json()
    csrf = me["csrf_token"]
    http.headers["X-CSRF-Token"] = csrf
    if mfa and me["mfa"] == "setup" and not me["must_change_password"]:
        complete_mfa_setup(http, username)
    elif mfa and me["mfa"] == "verify":
        pass_mfa(http, username)
    return csrf


def complete_mfa_setup(http: TestClient, username: str) -> list[str]:
    secret = http.post("/api/auth/mfa/setup").json()["secret"]
    response = http.post("/api/auth/mfa/activate", json={"code": pyotp.TOTP(secret).now()})
    assert response.status_code == 200, response.text
    codes = response.json()["recovery_codes"]
    MFA[username] = {"secret": secret, "codes": list(codes)}
    return codes


def pass_mfa(http: TestClient, username: str) -> None:
    """Aktueller Code; ist er in diesem Zeitschritt schon benutzt, ein Wiederherstellungscode."""
    info = MFA[username]
    response = http.post("/api/auth/mfa/verify", json={"code": pyotp.TOTP(info["secret"]).now()})
    if response.status_code == 400:
        response = http.post("/api/auth/mfa/verify", json={"code": info["codes"].pop()})
    assert response.status_code == 204, response.text


def group(db: Session, name: str | None = None):
    """Lagergruppe (VAMIREO.erp) – Gegenstück zur früheren Betreuungsgruppe."""
    from app.erp.models import ErpWarehouseGroup

    g = ErpWarehouseGroup(name=name or f"Lagergruppe {next(_seq)}")
    db.add(g)
    db.commit()
    return g


def user_in_group(db: Session, u: User, g) -> None:
    from app.erp.models import ErpGroupUser

    db.add(ErpGroupUser(group_id=g.id, user_id=u.id))
    db.commit()
