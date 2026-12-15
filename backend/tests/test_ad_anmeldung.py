"""0.25.0: Anmeldung über das Active Directory und Kopieren von Zuordnungen.

AUTH-004, AUTH-006, AUTH-007, MA-001, AT-03, offene Frage Nr. 46. Das AD wird nachgebildet;
die echte Verbindung prüft der Verbindungstest auf dem Server.
"""

import uuid
from dataclasses import dataclass
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.auth import directory as D
from app.erp.models import ErpGroupUser
from app.models import AuditEvent, AuthSource, Role, User, utcnow
from tests import factories as f

AD_PASSWORD = "Windows-Passwort-1!"  # noqa: S105 – nur im nachgebildeten Verzeichnis


@dataclass
class Person:
    login: str
    display_name: str
    email: str | None = None
    member: bool = True
    guid: str = ""
    password: str = AD_PASSWORD


class FakeDirectory:
    """Verhält sich wie das AD: nur aktive Mitglieder der Gruppe werden gefunden."""

    def __init__(self, *people: Person) -> None:
        self.people = {p.login: p for p in people}
        for p in people:
            p.guid = p.guid or str(uuid.uuid4())
        self.down = False
        self.binds = 0

    def _check(self) -> None:
        if self.down:
            raise D.DirectoryError("unreachable")

    def _user(self, p: Person) -> D.DirectoryUser:
        return D.DirectoryUser(p.guid, p.login, p.display_name, p.email, f"CN={p.login}")

    def find(self, login):  # noqa: ANN001, ANN201
        self._check()
        p = self.people.get(D.normalize_login(login))
        return self._user(p) if p and p.member else None

    def authenticate(self, login, password):  # noqa: ANN001, ANN201
        person = self.find(login)
        self.binds += 1
        if person is None or self.people[person.login].password != password:
            return None
        return person

    def lookup(self, guid):  # noqa: ANN001, ANN201
        self._check()
        for p in self.people.values():
            if p.guid == guid and p.member:
                return self._user(p)
        return None

    def members(self):  # noqa: ANN201
        self._check()
        return [self._user(p) for p in self.people.values() if p.member]

    def check(self):  # noqa: ANN201
        self._check()
        return {"group_dn": "CN=grp_vamireo_benutzer,DC=example,DC=local", "members": 2}


@pytest.fixture
def ad():
    fake = FakeDirectory(
        Person("mmeyer", "Monika Meyer", "monika.meyer@example.org"),
        Person("tschulz", "Tom Schulz"),
        Person("anna", "Anna aus dem AD"),
        Person("extern", "Nicht in der Gruppe", member=False),
    )
    D.set_directory(fake)
    yield fake
    D.set_directory(None)


def ad_login(http, login, password=AD_PASSWORD):  # noqa: ANN001, ANN201
    return http.post("/api/auth/login", json={"username": login, "password": password})


def test_first_login_creates_account_without_roles(ad, client, db):
    """Variante A: erste Anmeldung legt ein Konto ohne Rollen an; Name/E-Mail aus dem AD."""
    response = ad_login(client, "MMeyer@wfb-weddersleben.local")
    assert response.status_code == 200, response.text
    me = response.json()
    assert me["roles"] == [] and me["permissions"] == [] and me["auth_source"] == "ldap"
    assert me["username"] == "mmeyer" and me["display_name"] == "Monika Meyer"
    user = db.execute(select(User).where(User.username == "mmeyer")).scalar_one()
    assert user.auth_source == AuthSource.LDAP and user.password_hash is None
    assert (
        user.directory_id == ad.people["mmeyer"].guid and user.email == "monika.meyer@example.org"
    )
    # Ohne Rollen kein Zugriff auf Fachdaten
    client.headers["X-CSRF-Token"] = me["csrf_token"]
    assert client.get("/api/erp/v1/items").status_code == 403
    # Zweite Anmeldung (andere Schreibweise): dasselbe Konto, Name aus dem AD aktualisiert
    ad.people["mmeyer"].display_name = "Monika Meyer-Neu"
    again = ad_login(client, "WFB\\mmeyer").json()
    assert again["id"] == me["id"] and again["display_name"] == "Monika Meyer-Neu"
    assert db.execute(select(User).where(User.directory_id.is_not(None))).scalars().all()
    actions = list(db.execute(select(AuditEvent.action)).scalars())
    assert actions.count("user.created_from_directory") == 1


def test_refused_logins(ad, client, db):
    assert ad_login(client, "mmeyer", "falsch").status_code == 401
    assert ad_login(client, "extern").status_code == 401  # nicht in der Gruppe
    assert ad_login(client, "unbekannt").status_code == 401
    assert ad_login(client, "mmeyer*").status_code == 401
    assert not db.execute(select(User).where(User.username == "extern")).first()
    # Gesperrtes VAMIREO-Konto bleibt gesperrt, auch wenn das AD zustimmt
    ad_login(client, "tschulz")
    user = db.execute(select(User).where(User.username == "tschulz")).scalar_one()
    user.is_active = False
    db.commit()
    assert ad_login(client, "tschulz").status_code == 401


def test_local_accounts_keep_working_and_take_precedence(ad, client, db, make_client):
    """Lokales Konto „anna“: nur das lokale Passwort zählt; kein stilles Übernehmen durch das AD."""
    f.user(db, "anna", Role.ERP_STOREKEEPER)
    assert ad_login(client, "anna").status_code == 401
    f.login(make_client(), "anna")
    # AD nicht erreichbar: AD-Anmeldung 503, lokale Anmeldung geht weiter
    ad.down = True
    down = ad_login(client, "mmeyer")
    assert down.status_code == 503 and "Verzeichnis" in down.json()["detail"]
    f.login(make_client(), "anna")


def test_running_sessions_are_rechecked(ad, client, db):
    """AUTH-007: aus der Gruppe entfernt → Sitzung endet bei der nächsten Prüfung;
    AD-Ausfall → Sitzung bleibt, aber ohne neue Rechte."""
    f.login(client, "tschulz", AD_PASSWORD)
    assert client.get("/api/auth/me").status_code == 200
    user = db.execute(select(User).where(User.username == "tschulz")).scalar_one()

    def make_due() -> None:
        user.directory_checked_at = utcnow() - timedelta(hours=2)
        db.commit()

    make_due()
    ad.down = True
    assert client.get("/api/auth/me").status_code == 200
    ad.down = False
    make_due()
    ad.people["tschulz"].member = False
    assert client.get("/api/auth/me").status_code == 401
    assert "auth.directory_revoked" in set(db.execute(select(AuditEvent.action)).scalars())


def test_ad_switched_off_ends_ad_sessions(ad, client, db):
    f.login(client, "tschulz", AD_PASSWORD)
    D.set_directory(None)
    assert client.get("/api/auth/me").status_code == 401
    assert ad_login(client, "tschulz").status_code == 401


def test_ad_accounts_cannot_set_a_local_password(ad, client, db):
    f.login(client, "mmeyer", AD_PASSWORD)
    changed = client.post(
        "/api/me/password",
        json={"current_password": AD_PASSWORD, "new_password": "Neues-Passwort-2026!"},
    )
    assert changed.status_code in (400, 409, 422)


@pytest.fixture
def admins(db, make_client):
    http = {}
    for name, roles in {
        "sys": (Role.SYSTEM_ADMIN,),
        "dir": (Role.DIRECTORY_ADMIN,),
        "org": (Role.ERP_ADMIN,),
        "allin": (Role.SYSTEM_ADMIN, Role.ERP_ADMIN),
    }.items():
        f.user(db, name, *roles)
        http[name] = make_client()
        f.login(http[name], name)
    return http


def test_at03_only_directory_admin_sees_settings_and_tests(ad, admins, db):
    """AT-03: Ohne Verzeichnisadministration keine Einstellungen und kein Verbindungstest."""
    assert admins["sys"].get("/api/admin/directory").json() == {
        "enabled": True,
        **{
            k: None
            for k in (
                "host",
                "port",
                "security",
                "tls_name",
                "ca_file",
                "base_dn",
                "group",
                "bind_user",
                "recheck_minutes",
            )
        },
    }
    detail = admins["dir"].get("/api/admin/directory").json()
    assert detail["enabled"] is True and "password" not in str(detail).lower()
    for name in ("sys", "org"):
        assert admins[name].post("/api/admin/directory/test").status_code == 403
    assert admins["org"].get("/api/admin/directory").status_code == 403
    ok = admins["dir"].post("/api/admin/directory/test").json()
    assert ok["ok"] is True and ok["members"] == 2
    ad.down = True
    failed = admins["dir"].post("/api/admin/directory/test").json()
    assert failed["ok"] is False and "nicht erreichbar" in failed["message"]
    D.set_directory(None)
    assert admins["dir"].post("/api/admin/directory/test").status_code == 409
    assert admins["sys"].get("/api/admin/directory/members").status_code == 409


def test_import_members_with_roles_and_template(ad, admins, db):
    """Mitglieder übernehmen – mit Rollen und den Zuordnungen einer Vorlage."""
    sys_http = admins["allin"]
    group = f.group(db, "Tischlerei")
    template = f.user(db, "vorlage", Role.ERP_STOREKEEPER, Role.ERP_ADMIN)
    f.user_in_group(db, template, group)
    f.user(db, "anna", Role.ERP_STOREKEEPER)
    members = {m["login"]: m for m in sys_http.get("/api/admin/directory/members").json()}
    assert set(members) == {"mmeyer", "tschulz", "anna"}
    assert members["anna"]["local_user_id"] and members["anna"]["user_id"] is None
    rows = sys_http.post(
        "/api/admin/directory/import",
        json={
            "guids": [members["mmeyer"]["guid"], members["anna"]["guid"], str(uuid.uuid4())],
            "roles": [],
            "template_user_id": str(template.id),
        },
    ).json()
    assert [r["ok"] for r in rows] == [True, False, False]
    assert "umstellen" in rows[1]["message"]
    assert rows[2]["message"] == "Nicht (mehr) in der VAMIREO-Gruppe."
    created = rows[0]["user"]
    # Rollen der Vorlage ohne Administrationsrolle, Gruppe übernommen
    assert created["roles"] == ["erp_storekeeper"] and created["auth_source"] == "ldap"
    member = db.execute(
        select(ErpGroupUser).where(ErpGroupUser.user_id == uuid.UUID(created["id"]))
    ).scalar_one()
    assert member.group_id == group.id
    again = sys_http.post(
        "/api/admin/directory/import", json={"guids": [members["mmeyer"]["guid"]]}
    ).json()
    assert again[0]["message"] == "Bereits übernommen."
    # Verzeichnisadministration darf nur von deren Inhabern vergeben werden (AUTH-006)
    blocked = sys_http.post(
        "/api/admin/directory/import",
        json={"guids": [members["tschulz"]["guid"]], "roles": ["directory_admin"]},
    )
    assert blocked.status_code == 403
    assert (
        admins["org"]
        .post("/api/admin/directory/import", json={"guids": [members["tschulz"]["guid"]]})
        .status_code
        == 403
    )


def test_link_local_account_keeps_assignments(ad, admins, db, make_client):
    """Lokales Konto auf AD umstellen: Zuordnungen bleiben, Passwort wird gelöscht."""
    anna = f.user(db, "anna", Role.ERP_STOREKEEPER)
    group = f.group(db)
    f.user_in_group(db, anna, group)
    session = make_client()
    f.login(session, "anna")
    sys_http = admins["sys"]
    assert (
        sys_http.post(
            f"/api/admin/users/{anna.id}/directory-link", json={"login": "extern"}
        ).status_code
        == 422
    )
    linked = sys_http.post(f"/api/admin/users/{anna.id}/directory-link", json={"login": "anna"})
    assert linked.status_code == 200, linked.text
    assert linked.json()["auth_source"] == "ldap" and linked.json()["roles"] == ["erp_storekeeper"]
    db.refresh(anna)
    assert anna.password_hash is None and anna.directory_id == ad.people["anna"].guid
    assert session.get("/api/auth/me").status_code == 401  # alte Sitzung beendet
    assert ad_login(make_client(), "anna", f.PASSWORD).status_code == 401
    assert ad_login(make_client(), "anna").status_code == 200
    assert db.execute(select(ErpGroupUser).where(ErpGroupUser.user_id == anna.id)).scalar_one()
    sys_user = db.execute(select(User).where(User.username == "sys")).scalar_one()
    own = sys_http.post(f"/api/admin/users/{sys_user.id}/directory-link", json={"login": "mmeyer"})
    assert own.status_code == 409
    again = sys_http.post(f"/api/admin/users/{anna.id}/directory-link", json={"login": "anna"})
    assert again.status_code == 409


def test_copy_assignments_preview_and_apply(admins, db):
    """20 neue Lagerkräfte wie eine bestehende einrichten – Rollen, Lagergruppen und Lager."""
    source = f.user(db, "vorbild", Role.ERP_STOREKEEPER, Role.SYSTEM_ADMIN)
    g1, g2 = f.group(db, "Garten"), f.group(db, "Küche")
    f.user_in_group(db, source, g1)
    f.user_in_group(db, source, g2)
    targets = [f.user(db, f"neu{i:02d}") for i in range(20)]
    f.user_in_group(db, targets[0], g1)
    body = {
        "source_user_id": str(source.id),
        "target_user_ids": [str(t.id) for t in targets],
    }
    http = admins["allin"]
    preview = http.post("/api/admin/users/copy-assignments", json=body).json()
    assert preview["applied"] is False and len(preview["rows"]) == 20
    assert preview["rows"][0]["roles"] == ["erp_storekeeper"]  # keine Systemadministration
    assert preview["rows"][0]["erp_groups"] == 1 and preview["rows"][1]["erp_groups"] == 2
    assert preview["skipped_parts"] == []
    assert not db.execute(select(ErpGroupUser).where(ErpGroupUser.user_id == targets[1].id)).first()
    done = http.post("/api/admin/users/copy-assignments", json={**body, "dry_run": False}).json()
    assert done["applied"] is True
    for t in targets:
        db.refresh(t)
        assert t.role_names == {"erp_storekeeper"}
        groups = set(
            db.execute(select(ErpGroupUser.group_id).where(ErpGroupUser.user_id == t.id)).scalars()
        )
        assert groups == {g1.id, g2.id}
    # zweiter Lauf ergänzt nichts mehr
    second = http.post("/api/admin/users/copy-assignments", json={**body, "dry_run": False}).json()
    assert all(r["erp_groups"] == 0 and r["roles"] == [] for r in second["rows"])
    actions = list(db.execute(select(AuditEvent.action)).scalars())
    assert actions.count("user.assignments_copied") == 20
    # ERP-Administration allein darf nicht kopieren; unbekannter Bereich abgewiesen
    assert admins["org"].post("/api/admin/users/copy-assignments", json=body).status_code == 403
    bad = http.post("/api/admin/users/copy-assignments", json={**body, "parts": ["clients"]})
    assert bad.status_code == 422


def test_directory_helpers():
    raw = uuid.UUID("12345678-1234-5678-9abc-def012345678")
    assert D.guid_text(raw.bytes_le) == str(raw)
    assert D.guid_filter(str(raw)).startswith("\\78\\56\\34\\12")
    assert D.normalize_login(" WFB\\MMeyer ") == "mmeyer"
    assert D.normalize_login("mmeyer@wfb-weddersleben.local") == "mmeyer"
    assert D.DirectoryError("xyz").code == "ldap"
    assert "Zertifikat" in D.DirectoryError("tls_cert").reason
    assert D._classify(OSError("certificate verify failed")) == "tls_cert"


def test_copy_without_group_right_copies_roles_only(db, make_client):
    """AUTH-009: Systemadministration ohne Recht „Zuordnungen verwalten“ überträgt nur Rollen."""
    f.user(db, "chef", Role.SYSTEM_ADMIN)
    http = make_client()
    f.login(http, "chef")
    source = f.user(db, "vorbild", Role.ERP_LEAD)
    f.user_in_group(db, source, f.group(db, "Garten"))
    target = f.user(db, "lars")
    done = http.post(
        "/api/admin/users/copy-assignments",
        json={
            "source_user_id": str(source.id),
            "target_user_ids": [str(target.id)],
            "dry_run": False,
        },
    ).json()
    assert done["skipped_parts"] == ["erp"]
    row = done["rows"][0]
    assert (row["roles"], row["erp_groups"]) == (["erp_lead"], 0)
    assert not db.execute(select(ErpGroupUser).where(ErpGroupUser.user_id == target.id)).first()


def test_ldap_directory_filters_and_tls(tmp_path):
    """Echte Anbindung: nur aktive Mitglieder (auch verschachtelt), Zertifikat wird geprüft."""
    import ssl

    from app.core.config import Settings

    cert = tmp_path / "ad01.pem"
    cert.write_text("öffentliches Zertifikat (Platzhalter)")
    settings = Settings(
        ldap="ad",
        ldap_host="ad01.wfb-weddersleben.local",
        ldap_bind_user="vamireo@wfb-weddersleben.local",
        ldap_bind_password="nur-im-test",  # noqa: S106
        ldap_base_dn="DC=wfb-weddersleben,DC=local",
        ldap_group="CN=grp_vamireo_benutzer,OU=Gruppen,DC=wfb-weddersleben,DC=local",
        ldap_ca_file=str(cert),
    )
    real = D.LdapDirectory(settings)
    query = real._filter(None, "(sAMAccountName=mmeyer)")
    assert f"(memberOf:{D.IN_CHAIN}:=CN=grp_vamireo_benutzer,OU=Gruppen," in query
    assert f"(!(userAccountControl:{D.BIT_AND}:=2))" in query
    server = real._server()
    assert server.ssl is True and server.port == 636
    assert server.tls.validate == ssl.CERT_REQUIRED
    assert server.tls.ca_certs_file == str(cert)
    # Fehlende Datei: verständliche Meldung statt Serverfehler
    missing = D.LdapDirectory(settings.model_copy(update={"ldap_ca_file": "/fehlt.pem"}))
    with pytest.raises(D.DirectoryError) as err:
        missing.find("mmeyer")
    assert err.value.code == "ca_file"
    # Die Meldung nennt beide Ursachen und den Pfad im Container
    assert "nicht gefunden oder ist nicht lesbar" in D.REASONS["ca_file"]
    assert "/etc/vamireo/certs/" in D.REASONS["ca_file"]
    with pytest.raises(ValueError, match="LH_LDAP_GROUP"):
        Settings(
            ldap="ad",
            ldap_host="ad01",
            ldap_bind_user="x",
            ldap_bind_password="y",  # noqa: S106
            ldap_base_dn="DC=x",
        )


def test_sync_deactivates_after_30_days_outside_group(ad, admins, db):
    """Nr. 46: nicht mehr in der Gruppe → markiert; nach 30 Tagen gesperrt; Rückkehr hebt auf."""
    from datetime import timedelta

    from app.models import utcnow

    http = admins["sys"]
    for login in ("mmeyer", "tschulz"):
        assert ad_login(http.__class__(http.app), login).status_code == 200
    users = {
        u.username: u
        for u in db.execute(select(User).where(User.directory_id.is_not(None))).scalars()
    }
    ad.people["tschulz"].member = False
    first = http.post("/api/admin/directory/sync").json()
    assert (first["members"], first["marked"], first["deactivated"]) == (2, 1, 0)
    assert [m["username"] for m in first["missing"]] == ["tschulz"]
    assert first["inactive_days"] == 30
    db.refresh(users["tschulz"])
    assert users["tschulz"].is_active
    # 29 Tage: noch aktiv; 30 Tage: gesperrt, Sitzungen beendet
    users["tschulz"].directory_missing_since = utcnow() - timedelta(days=29)
    db.commit()
    assert http.post("/api/admin/directory/sync").json()["deactivated"] == 0
    users["tschulz"].directory_missing_since = utcnow() - timedelta(days=30, minutes=1)
    db.commit()
    done = http.post("/api/admin/directory/sync").json()
    assert done["deactivated"] == 1 and done["marked"] == 0
    db.refresh(users["tschulz"])
    assert users["tschulz"].is_active is False
    listed = {u["username"]: u for u in http.get("/api/admin/users").json()}
    assert listed["tschulz"]["directory_missing_since"] and not listed["tschulz"]["is_active"]
    # Zurück in der Gruppe: Markierung entfällt; entsperren bleibt Sache der Administration
    ad.people["tschulz"].member = True
    back = http.post("/api/admin/directory/sync").json()
    assert back["returned"] == 1 and back["missing"] == []
    db.refresh(users["tschulz"])
    assert users["tschulz"].is_active is False
    actions = list(db.execute(select(AuditEvent.action)).scalars())
    assert "user.directory_missing" in actions and "directory.synced" in actions
    assert any(
        e.details.get("via") == "directory_sync"
        for e in db.execute(
            select(AuditEvent).where(AuditEvent.action == "user.deactivated")
        ).scalars()
    )


def test_sync_changes_nothing_on_outage_or_empty_group(ad, admins, db, make_client):
    http = admins["sys"]
    ad_login(make_client(), "mmeyer")
    ad.down = True
    failed = http.post("/api/admin/directory/sync")
    assert failed.status_code == 502 and "nicht erreichbar" in failed.json()["detail"]
    ad.down = False
    for p in ad.people.values():
        p.member = False
    empty = http.post("/api/admin/directory/sync").json()
    assert empty["skipped"] == "empty_group" and empty["missing"] == []
    assert admins["org"].post("/api/admin/directory/sync").status_code == 403
    assert admins["dir"].get("/api/admin/directory/missing").status_code == 403


def test_session_recheck_marks_missing(ad, client, db):
    """Fällt die Person bei der Sitzungsprüfung auf, beginnt die Frist ebenfalls."""
    from datetime import timedelta

    from app.models import utcnow

    f.login(client, "tschulz", AD_PASSWORD)
    user = db.execute(select(User).where(User.username == "tschulz")).scalar_one()
    user.directory_checked_at = utcnow() - timedelta(hours=1)
    db.commit()
    ad.people["tschulz"].member = False
    assert client.get("/api/auth/me").status_code == 401
    db.refresh(user)
    assert user.directory_missing_since is not None


def test_falscher_basis_dn_zeigt_meldung_statt_serverfehler(ad, admins, monkeypatch):
    """0.2.1: Scheitert die Suche (z. B. Domänenname statt DN), antwortet die API mit Meldung."""
    from ldap3.core.exceptions import LDAPInvalidDnError

    from app.core.config import Settings

    class Verbindung:
        entries: list = []

        def search(self, *args, **kwargs):  # noqa: ANN002, ANN003, ANN201
            raise LDAPInvalidDnError("attribute type not present")

        def unbind(self) -> None:
            pass

    settings = Settings(
        ldap="ad",
        ldap_host="ad01.beispiel.local",
        ldap_bind_user="vamireo@beispiel.local",
        ldap_bind_password="nur-im-test",  # noqa: S106
        ldap_base_dn="DC=beispiel,DC=local",
        ldap_group="grp_vamireo_erp",
    )
    real = D.LdapDirectory(settings)
    monkeypatch.setattr(real, "_service", Verbindung)
    D.set_directory(real)
    for antwort in (
        admins["sys"].post("/api/admin/directory/sync"),
        admins["sys"].get("/api/admin/directory/members"),
    ):
        assert antwort.status_code == 502
        assert "Suche im Verzeichnis ist fehlgeschlagen" in antwort.json()["detail"]
    test = admins["dir"].post("/api/admin/directory/test").json()
    assert test["ok"] is False and "LH_LDAP_BASE_DN" in test["message"]
