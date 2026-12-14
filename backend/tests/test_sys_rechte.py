"""Sys-Rechte nur für lokale Konten, getrennt von fachlichen Rollen (HL-402, TA-A04, TA-P01)."""

from app import accounts
from app.models import Role, User
from tests import factories as f


def _ldap(db, user: User, guid: str = "guid-1") -> User:
    user.auth_source = "ldap"
    user.directory_id = guid
    user.password_hash = None
    db.commit()
    return user


def test_sys_roles_only_for_local_accounts(client, db):
    # Verzeichnisadministration vergibt nur, wer sie hat (AUTH-006)
    f.user(db, "sys", Role.SYSTEM_ADMIN, Role.DIRECTORY_ADMIN)
    target = _ldap(db, f.user(db, "win"))
    f.login(client, "sys")
    for role in ("system_admin", "directory_admin"):
        response = client.put(f"/api/admin/users/{target.id}/roles", json={"roles": [role]})
        assert response.status_code == 409, role
        assert "lokale Konten" in response.json()["detail"]
    # Fachliche Rollen an AD-Konten bleiben selbstverständlich möglich
    ok = client.put(f"/api/admin/users/{target.id}/roles", json={"roles": ["erp_storekeeper"]})
    assert ok.status_code == 200


def test_sys_and_erp_roles_not_on_one_account(client, db):
    """TA-P01a: Wer fachlich arbeitet und administriert, hat zwei Konten."""
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    target = f.user(db, "t", Role.ERP_STOREKEEPER)
    f.login(client, "sys")
    mixed = client.put(
        f"/api/admin/users/{target.id}/roles", json={"roles": ["erp_storekeeper", "system_admin"]}
    )
    assert mixed.status_code == 409 and "getrennte Konten" in mixed.json()["detail"]
    created = client.post(
        "/api/admin/users",
        json={
            "username": "doppelt",
            "display_name": "Doppelte Rolle",
            "email": "doppelt@example.org",
            "password": "Gruene-Wiese-am-Fluss-7",
            "roles": ["system_admin", "erp_admin"],
            "send_welcome_mail": False,
        },
    )
    assert created.status_code == 409
    sys_only = client.put(f"/api/admin/users/{target.id}/roles", json={"roles": ["system_admin"]})
    assert sys_only.status_code == 200


def test_admin_cannot_give_themselves_roles(client, db):
    """TA-A04: Die Systemadministration kann sich selbst keine Rollen geben."""
    sys = f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.login(client, "sys")
    response = client.put(
        f"/api/admin/users/{sys.id}/roles", json={"roles": ["system_admin", "directory_admin"]}
    )
    assert response.status_code == 403
    assert db.get(User, sys.id).assigned_role_names == {"system_admin"}


def test_sys_role_on_directory_account_has_no_effect(client, db, make_client, monkeypatch):
    """Bestand vor 0.3.0: Eine Sys-Rolle an einem AD-Konto wirkt nicht mehr (TA-P01)."""
    from app.auth import directory_login

    monkeypatch.setattr(directory_login, "enabled_for", lambda _user: True)
    monkeypatch.setattr(directory_login, "recheck_due", lambda _user: False)
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    win = f.user(db, "win", Role.SYSTEM_ADMIN)
    other = make_client()
    f.login(other, "win")
    _ldap(db, win)
    assert win.role_names == set() and win.assigned_role_names == {"system_admin"}
    assert other.get("/api/admin/users").status_code == 403
    assert other.get("/api/auth/me").json()["roles"] == []

    f.login(client, "sys")
    listed = {u["username"]: u for u in client.get("/api/admin/users").json()}
    assert listed["win"]["roles"] == ["system_admin"]  # eingetragen, aber …
    assert "unwirksam" in listed["win"]["role_warning"]  # … deutlich markiert
    assert listed["sys"]["role_warning"] is None


def test_mixed_accounts_from_before_are_marked(client, db):
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.user(db, "alt", Role.SYSTEM_ADMIN, Role.ERP_ADMIN)
    f.login(client, "sys")
    listed = {u["username"]: u for u in client.get("/api/admin/users").json()}
    assert "trennen" in listed["alt"]["role_warning"]
    assert listed["alt"]["mfa_required"]


def test_account_with_sys_role_is_not_linked_to_directory(client, db, monkeypatch):
    """TA-P01: Ein Konto mit Sys-Rechten kann nicht auf AD umgestellt werden."""
    from app.api import directory as directory_api

    monkeypatch.setattr(directory_api, "_directory", lambda: object())
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    other = f.user(db, "admin.zwei", Role.SYSTEM_ADMIN)
    f.login(client, "sys")
    response = client.post(f"/api/admin/users/{other.id}/directory-link", json={"login": "zwei"})
    assert response.status_code == 409
    assert "lokale Konten" in response.json()["detail"]


def test_copying_roles_never_gives_admins_erp_roles(db):
    actor = f.user(db, "sys", Role.SYSTEM_ADMIN)
    source = f.user(db, "anna", Role.ERP_STOREKEEPER)
    target = f.user(db, "admin.anna", Role.SYSTEM_ADMIN)
    result = accounts.copy_assignments(db, actor, source, target, {"roles"}, apply=True)
    assert result.roles == []
    assert target.assigned_role_names == {"system_admin"}


def test_rights_matrix_and_organization_are_sys_points(client, db, make_client):
    """Nr. 26 geändert: Rechte und Organisation pflegt die Systemadministration (HL-404)."""
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.user(db, "erik", Role.ERP_ADMIN)
    f.login(client, "sys")
    erik = make_client()
    f.login(erik, "erik")
    assert client.get("/api/admin/permissions").status_code == 200
    assert client.put("/api/admin/organization", json={"name": "Lebenshilfe"}).status_code == 200
    assert erik.get("/api/admin/permissions").status_code == 403
    assert erik.put("/api/admin/organization", json={"name": "X"}).status_code == 403
    # Fachliches bleibt bei der ERP-Administration
    assert erik.get("/api/admin/departments").status_code == 200
    assert client.get("/api/admin/departments").status_code == 403
