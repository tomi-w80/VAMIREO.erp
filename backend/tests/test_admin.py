"""Verwaltung: Rollentrennung (AUTH-006, AUTH-009), Konten, Kundennummern (AT-03/04/05)."""

import pytest
from sqlalchemy import select

from app.models import AuditEvent, Role, User
from tests import factories as f
from tests.conftest import IS_POSTGRES

ADMIN_ENDPOINTS = [
    ("get", "/api/admin/users", None),
    (
        "post",
        "/api/admin/users",
        {"username": "x", "display_name": "X", "email": "x@example.org", "password": "x" * 12},
    ),
    ("post", "/api/admin/departments", {"name": "Rösterei"}),
]


@pytest.mark.parametrize(("method", "path", "body"), ADMIN_ENDPOINTS)
def test_staff_cannot_use_admin_endpoints(client, db, method, path, body):
    f.user(db, "anna", Role.ERP_STOREKEEPER, Role.ERP_LEAD)
    f.login(client, "anna")
    response = getattr(client, method)(path, **({"json": body} if body else {}))
    assert response.status_code == 403


def test_erp_admin_cannot_manage_users_and_system_admin_not_departments(client, db, make_client):
    """AUTH-009: organisatorische und technische Rechte sind getrennt."""
    f.user(db, "org", Role.ERP_ADMIN)
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.login(client, "org")
    assert client.get("/api/admin/users").status_code == 403
    sys_http = make_client()
    f.login(sys_http, "sys")
    assert (
        sys_http.post(
            "/api/admin/departments",
            json={"name": "Rösterei"},
        ).status_code
        == 403
    )


def test_at04_create_local_user_and_login(client, db, make_client):
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.login(client, "sys")
    response = client.post(
        "/api/admin/users",
        json={
            "username": "Neu.Kollegin",
            "display_name": "Neue Kollegin",
            "email": "neu.kollegin@example.org",
            "password": "Ein-langes-Passwort-1",
            "roles": ["erp_storekeeper"],
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["username"] == "neu.kollegin"

    new_http = make_client()
    f.login(new_http, "neu.kollegin", "Ein-langes-Passwort-1")


def test_weak_password_rejected(client, db):
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.login(client, "sys")
    for pw in ("kurz", "aaaaaaaaaaaaaaaa"):
        response = client.post(
            "/api/admin/users",
            json={"username": "x1", "display_name": "X", "email": "x@example.org", "password": pw},
        )
        assert response.status_code == 422


def test_at03_system_admin_cannot_grant_directory_admin(client, db):
    """AUTH-006: Verzeichnis-Administration nur durch deren Inhaber."""
    f.user(db, "sys", Role.SYSTEM_ADMIN, Role.ERP_ADMIN, Role.ERP_LEAD)
    target = f.user(db, "t", Role.ERP_STOREKEEPER)
    f.login(client, "sys")
    assert (
        client.put(
            f"/api/admin/users/{target.id}/roles",
            json={"roles": ["erp_storekeeper", "directory_admin"]},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/admin/users",
            json={
                "username": "dir2",
                "display_name": "D",
                "email": "d@example.org",
                "password": "Ein-langes-Passwort-1",
                "roles": ["directory_admin"],
            },
        ).status_code
        == 403
    )


def test_directory_admin_can_grant_directory_admin(client, db):
    f.user(db, "dir", Role.SYSTEM_ADMIN, Role.DIRECTORY_ADMIN)
    target = f.user(db, "t")
    f.login(client, "dir")
    response = client.put(
        f"/api/admin/users/{target.id}/roles", json={"roles": ["directory_admin"]}
    )
    assert response.status_code == 200
    assert response.json()["roles"] == ["directory_admin"]
    # HL-402: nicht zusammen mit einer fachlichen Rolle
    mixed = client.put(
        f"/api/admin/users/{target.id}/roles",
        json={"roles": ["erp_storekeeper", "directory_admin"]},
    )
    assert mixed.status_code == 409


def test_role_change_is_audited(client, db):
    """AUTH-009: wer, wann, was."""
    sys = f.user(db, "sys", Role.SYSTEM_ADMIN)
    target = f.user(db, "t", Role.ERP_STOREKEEPER)
    f.login(client, "sys")
    client.put(f"/api/admin/users/{target.id}/roles", json={"roles": ["erp_lead"]})
    event = db.execute(
        select(AuditEvent).where(AuditEvent.action == "user.roles_changed")
    ).scalar_one()
    assert event.actor_id == sys.id
    assert event.entity_id == str(target.id)
    assert event.details == {"added": ["erp_lead"], "removed": ["erp_storekeeper"]}


def test_admin_cannot_lock_themselves_out(client, db):
    sys = f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.login(client, "sys")
    assert client.put(f"/api/admin/users/{sys.id}/roles", json={"roles": []}).status_code == 409
    assert client.post(f"/api/admin/users/{sys.id}/deactivate").status_code == 409


def test_admin_post_requires_csrf(client, db):
    f.user(db, "org", Role.ERP_ADMIN)
    f.login(client, "org")
    del client.headers["X-CSRF-Token"]
    assert (
        client.post(
            "/api/admin/departments",
            json={"name": "Rösterei"},
        ).status_code
        == 403
    )


def test_at05_customer_number_keeps_leading_zeros(client, db):
    """Partner- bzw. Kundennummern sind Text: führende Nullen bleiben (CSV-002, DB-001)."""
    f.user(db, "erik", Role.ERP_ADMIN)
    f.login(client, "erik")
    url = "/api/erp/v1/partners"
    response = client.post(
        url, json={"partner_number": "00815", "name": "Monika Meyer", "is_customer": True}
    )
    assert response.status_code == 201, response.text
    assert response.json()["partner_number"] == "00815"
    assert (
        client.post(
            url, json={"partner_number": "00815", "name": "X", "is_customer": True}
        ).status_code
        == 409
    )
    # "0815" ist ein anderer Schlüssel als "00815"
    assert (
        client.post(
            url, json={"partner_number": "0815", "name": "X", "is_customer": True}
        ).status_code
        == 201
    )


@pytest.mark.skipif(not IS_POSTGRES, reason="Trigger existiert nur in PostgreSQL")
def test_audit_log_is_append_only(db):
    """DB-001: Audit-Historie kann nicht verändert oder gelöscht werden."""
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    user = f.user(db, "x", Role.ERP_STOREKEEPER)
    db.add(AuditEvent(action="test", actor_id=user.id))
    db.commit()
    with pytest.raises(DBAPIError):
        db.execute(text("UPDATE audit_events SET action = 'manipuliert'"))
    db.rollback()
    with pytest.raises(DBAPIError):
        db.execute(text("DELETE FROM audit_events"))
    db.rollback()
    assert db.execute(select(User).where(User.username == "x")).scalar_one()


def test_system_admin_edits_user_name_and_login(client, db, make_client):
    """Nachträgliche Änderung von Konten (Anzeigename, Benutzername, Passwort, Rollen)."""
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    target = f.user(db, "anna", Role.ERP_STOREKEEPER)
    f.user(db, "bernd", Role.ERP_STOREKEEPER)
    f.login(client, "sys")
    url = f"/api/admin/users/{target.id}"

    assert client.patch(url, json={"username": "Bernd"}).status_code == 409
    response = client.patch(url, json={"display_name": "Anna Neuname", "username": "anna.neu"})
    assert response.status_code == 200
    assert response.json()["display_name"] == "Anna Neuname"
    assert response.json()["username"] == "anna.neu"
    event = db.execute(select(AuditEvent).where(AuditEvent.action == "user.updated")).scalar_one()
    assert event.details == {"fields": ["display_name", "username"]}

    # Passwort zurücksetzen: alte Sitzung endet, neues Passwort funktioniert
    anna = make_client()
    f.login(anna, "anna.neu")
    assert (
        client.post(f"{url}/password", json={"password": "Neues-Passwort-2026"}).status_code == 200
    )
    assert anna.get("/api/auth/me").status_code == 401
    f.login(make_client(), "anna.neu", "Neues-Passwort-2026")


def test_user_edit_rejected_for_others(client, db):
    target = f.user(db, "anna", Role.ERP_STOREKEEPER)
    f.user(db, "org", Role.ERP_ADMIN)
    f.login(client, "org")
    assert (
        client.patch(f"/api/admin/users/{target.id}", json={"display_name": "X"}).status_code == 403
    )
