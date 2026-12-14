"""0.25.1: ungenutzte Konten löschen, AD-Zuordnung lösen, keine Doppelkonten (Nr. 47)."""

from sqlalchemy import select

from app.auth import directory as D
from app.erp.models import ErpGroupUser
from app.models import AuditEvent, Role, User
from tests import factories as f
from tests.test_ad_anmeldung import AD_PASSWORD, FakeDirectory, Person, ad_login


def admin_client(db, make_client):  # noqa: ANN001, ANN201
    f.user(db, "chef", Role.SYSTEM_ADMIN)
    http = make_client()
    f.login(http, "chef")
    return http


def test_unused_account_can_be_deleted(db, make_client):
    """Nur Anmeldungen, Rollen und Gruppen – keine Arbeit: löschbar; Protokoll bleibt."""
    http = admin_client(db, make_client)
    spare = f.user(db, "versehen", Role.ERP_STOREKEEPER)
    spare_id = spare.id
    f.user_in_group(db, spare, f.group(db))
    f.login(make_client(), "versehen")  # erzeugt Protokolleinträge mit dem Konto als Akteur
    check = http.get(f"/api/admin/users/{spare_id}/deletion-check").json()
    assert check == {"deletable": True, "reasons": {}, "message": None}
    assert http.delete(f"/api/admin/users/{spare_id}").status_code == 204
    db.expire_all()
    assert db.get(User, spare_id) is None
    assert not db.execute(select(ErpGroupUser).where(ErpGroupUser.user_id == spare_id)).first()
    # Protokoll vollständig erhalten, inkl. Anmeldung des gelöschten Kontos
    events = db.execute(select(AuditEvent).where(AuditEvent.actor_id == spare_id)).scalars().all()
    assert any(e.action == "auth.login" for e in events)
    deleted = db.execute(select(AuditEvent).where(AuditEvent.action == "user.deleted")).scalar_one()
    assert deleted.entity_id == str(spare_id) and "versehen" not in str(deleted.details)


def test_used_account_cannot_be_deleted(db, make_client):
    http = admin_client(db, make_client)
    worker = f.user(db, "fleissig", Role.ERP_STOREKEEPER)
    other = f.user(db, "kollegin", Role.ERP_STOREKEEPER)
    group = f.group(db)
    db.add(ErpGroupUser(group_id=group.id, user_id=other.id, created_by=worker.id))
    db.commit()
    check = http.get(f"/api/admin/users/{worker.id}/deletion-check").json()
    assert check["deletable"] is False
    assert check["reasons"] == {"für andere angelegte Zuordnungen": 1}
    refused = http.delete(f"/api/admin/users/{worker.id}")
    assert refused.status_code == 409
    assert refused.json()["detail"]["reasons"] == {"für andere angelegte Zuordnungen": 1}
    assert db.get(User, worker.id) is not None


def test_granting_roles_to_others_counts_as_use(db, make_client):
    http = admin_client(db, make_client)
    granter = f.user(db, "vergeber", Role.SYSTEM_ADMIN)
    other = f.user(db, "andere")
    from app.models import UserRole

    other.roles = [UserRole(role="erp_storekeeper", granted_by=granter.id)]
    db.commit()
    reasons = http.get(f"/api/admin/users/{granter.id}/deletion-check").json()["reasons"]
    assert reasons == {"an andere vergebene Rollen": 1}


def test_delete_rights_and_self(db, make_client):
    http = admin_client(db, make_client)
    chef = db.execute(select(User).where(User.username == "chef")).scalar_one()
    own = http.get(f"/api/admin/users/{chef.id}/deletion-check").json()
    assert own["deletable"] is False and "eigene" in own["message"]
    assert http.delete(f"/api/admin/users/{chef.id}").status_code == 409
    f.user(db, "org", Role.ERP_ADMIN)
    org = make_client()
    f.login(org, "org")
    spare = f.user(db, "x1")
    assert org.delete(f"/api/admin/users/{spare.id}").status_code == 403
    assert org.get(f"/api/admin/users/{spare.id}/deletion-check").status_code == 403


def test_no_duplicate_on_first_ad_login_and_unlink(db, make_client):
    """Doppelkonto verhindern (gleiche E-Mail) und versehentliches AD-Konto lösen."""
    fake = FakeDirectory(
        Person("menzel", "Menzel, Peggy", "P.Menzel@example.org"),
        Person("twarnecke", "Warnecke, Thomas", "t.warnecke@example.org"),
    )
    D.set_directory(fake)
    try:
        http = admin_client(db, make_client)
        local = f.user(db, "p.menzel", Role.ERP_STOREKEEPER)
        local.email = "p.menzel@example.org"
        db.commit()
        conflict = ad_login(make_client(), "menzel")
        assert (
            conflict.status_code == 409 and "bereits ein VAMIREO-Konto" in conflict.json()["detail"]
        )
        assert not db.execute(select(User).where(User.username == "menzel")).first()
        members = {m["login"]: m for m in http.get("/api/admin/directory/members").json()}
        assert members["menzel"]["local_user_id"] == str(local.id)
        # Fall aus dem Pilot: AD-Konto entstand trotzdem (vor 0.25.1) → lösen, dann umstellen
        assert ad_login(make_client(), "twarnecke").status_code == 200
        wrong = db.execute(select(User).where(User.username == "twarnecke")).scalar_one()
        old_local = f.user(db, "t.warnecke", Role.ERP_LEAD)
        blocked = http.post(
            f"/api/admin/users/{old_local.id}/directory-link", json={"login": "twarnecke"}
        )
        assert blocked.status_code == 409
        unlinked = http.post(f"/api/admin/users/{wrong.id}/directory-unlink").json()
        assert unlinked["username"] == "twarnecke.alt" and unlinked["auth_source"] == "local"
        assert unlinked["is_active"] is False
        linked = http.post(
            f"/api/admin/users/{old_local.id}/directory-link", json={"login": "twarnecke"}
        ).json()
        assert linked["auth_source"] == "ldap" and linked["username"] == "twarnecke"
        assert ad_login(make_client(), "twarnecke", AD_PASSWORD).json()["id"] == str(old_local.id)
        # das gelöste Konto war ungenutzt → löschbar
        assert http.delete(f"/api/admin/users/{wrong.id}").status_code == 204
        # lokale Konten lassen sich nicht „lösen“
        assert http.post(f"/api/admin/users/{local.id}/directory-unlink").status_code == 409
    finally:
        D.set_directory(None)
