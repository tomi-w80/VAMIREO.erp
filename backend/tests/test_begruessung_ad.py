"""0.25.2: Begrüßung für AD-Konten und „Begrüßung noch einmal senden“ (Nr. 48)."""

import pytest
from sqlalchemy import select

from app.auth import directory as D
from app.models import AuditEvent, Role, User
from tests import factories as f
from tests.test_ad_anmeldung import FakeDirectory, Person
from tests.test_willkommensmail import FakeSMTP, mailer  # noqa: F401


@pytest.fixture
def ad():
    fake = FakeDirectory(
        Person("mmeyer", "Monika Meyer", "monika.meyer@example.org"),
        Person("ohnemail", "Ohne Adresse"),
        Person("anna", "Anna Beispiel", "anna.ad@example.org"),
    )
    D.set_directory(fake)
    yield fake
    D.set_directory(None)


@pytest.fixture
def admin(db, make_client):
    f.user(db, "chef", Role.SYSTEM_ADMIN, Role.ERP_ADMIN)
    http = make_client()
    f.login(http, "chef")
    return http


def guids(http):  # noqa: ANN001, ANN201
    return {m["login"]: m["guid"] for m in http.get("/api/admin/directory/members").json()}


def test_import_sends_welcome_without_password(ad, admin, db, mailer):  # noqa: F811
    """URL, Anmeldename und Rollen – kein Passwort."""
    template = f.user(db, "vorlage", Role.ERP_STOREKEEPER)
    f.user_in_group(db, template, f.group(db, "Tischlerei"))
    ids = guids(admin)
    rows = admin.post(
        "/api/admin/directory/import",
        json={"guids": [ids["mmeyer"], ids["ohnemail"]], "template_user_id": str(template.id)},
    ).json()
    assert [r["user"]["mail_status"] for r in rows] == ["sent", "no_address"]
    assert "keine E-Mail-Adresse" in rows[1]["user"]["mail_message"]
    assert len(FakeSMTP.sent) == 1
    mail = FakeSMTP.sent[0]
    assert mail["To"] == "monika.meyer@example.org"
    text = mail.get_content()
    for expected in (
        "https://vamireo.example.org",
        "Anmeldename:   mmeyer",
        "Windows-Passwort",
        "Lager",
    ):
        assert expected in text, expected
    assert "Passwort:      Start" not in text
    events = db.execute(select(AuditEvent).where(AuditEvent.action == "user.welcome_mailed"))
    details = [e.details for e in events.scalars()]
    assert {"status": "sent", "kind": "new"} in details
    assert "monika" not in str(details).lower()


def test_import_without_mail_and_link_sends_notice(ad, admin, db, mailer):  # noqa: F811
    ids = guids(admin)
    rows = admin.post(
        "/api/admin/directory/import",
        json={"guids": [ids["mmeyer"]], "send_welcome_mail": False},
    ).json()
    assert rows[0]["ok"] and rows[0]["user"]["mail_status"] is None
    assert FakeSMTP.sent == []
    local = f.user(db, "anna.lokal", Role.ERP_STOREKEEPER)
    local.email = "anna.ad@example.org"
    db.commit()
    linked = admin.post(
        f"/api/admin/users/{local.id}/directory-link", json={"login": "anna"}
    ).json()
    assert linked["mail_status"] == "sent"
    assert FakeSMTP.sent[0]["Subject"] == "VAMIREO.erp: Anmeldung jetzt mit Ihrem Windows-Konto"


def test_resend_welcome(ad, admin, db, mailer):  # noqa: F811
    """Für AD- und lokale Konten – nie mit Passwort."""
    local = f.user(db, "lokal", Role.ERP_LEAD)
    local.email = "lokal@example.org"
    db.commit()
    out = admin.post(f"/api/admin/users/{local.id}/welcome").json()
    assert out["mail_status"] == "sent"
    text = FakeSMTP.sent[-1].get_content()
    assert "Ihr bisheriges Passwort für VAMIREO.erp" in text and "Lagerleitung" in text
    assert "hier noch einmal" in text
    ids = guids(admin)
    admin.post(
        "/api/admin/directory/import", json={"guids": [ids["mmeyer"]], "send_welcome_mail": False}
    )
    meyer = db.execute(select(User).where(User.username == "mmeyer")).scalar_one()
    again = admin.post(f"/api/admin/users/{meyer.id}/welcome").json()
    assert again["mail_status"] == "sent"
    no_roles = FakeSMTP.sent[-1].get_content()
    assert "noch keine Rollen vergeben" in no_roles and "Windows-Passwort" in no_roles
    # ohne Adresse, gesperrt, ohne Recht
    nomail = f.user(db, "ohne")
    assert admin.post(f"/api/admin/users/{nomail.id}/welcome").status_code == 409
    local.is_active = False
    db.commit()
    assert admin.post(f"/api/admin/users/{local.id}/welcome").status_code == 409


def test_resend_rights_and_disabled_mail(ad, db, make_client):
    f.user(db, "org", Role.ERP_ADMIN)
    org = make_client()
    f.login(org, "org")
    target = f.user(db, "ziel")
    assert org.post(f"/api/admin/users/{target.id}/welcome").status_code == 403
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    sys_http = make_client()
    f.login(sys_http, "sys")
    target.email = "ziel@example.org"
    db.commit()
    off = sys_http.post(f"/api/admin/users/{target.id}/welcome").json()
    assert off["mail_status"] == "disabled" and "nicht eingerichtet" in off["mail_message"]
