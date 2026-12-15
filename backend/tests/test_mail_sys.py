"""E-Mail nach TA §8 in Sys: Mailserver, Testmail, Vorlagen, Protokoll (HL-407, ADR 0018)."""

# ruff: noqa: F811 – Fixtures mailer/staff kommen aus test_mail

import json
from datetime import datetime, timedelta
from email.utils import parseaddr
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.core.config import get_settings
from app.files import organization as ORG
from app.mail import config as mail_config
from app.mail import templates
from app.mail import version_notice as notice
from app.models import AppSetting, AuditEvent, MailJob, utcnow
from tests import factories as f
from tests.test_mail import PASSWORD, mailer, staff  # noqa: F401 – Fixtures

SETTINGS = {
    "active": True,
    "host": "smtp.example.org",
    "port": 465,
    "security": "ssl",
    "tls_name": "",
    "tls_verify": True,
    "ca_pem": "",
    "user": "postfach",
    "password": "neues-geheimnis-0815",
    "timeout_s": 20,
    "from_address": "doku@example.org",
    "from_name": "VAMIREO.erp",
    "reply_to": "",
}


def sys_client(make_client):
    client = make_client()
    f.login(client, "sven")
    return client


# ------------------------------------------------------------ Mailserver (TA-M01)


def test_settings_start_from_environment_and_keep_password(make_client, db, staff, mailer):
    client = sys_client(make_client)
    shown = client.get("/api/admin/mail/settings").json()
    assert shown["source"] == "env" and shown["host"] == "mail.example.org"
    assert shown["has_password"] is True
    assert PASSWORD not in json.dumps(shown) and "password" not in shown

    # Ohne neues Passwort: das bisherige (aus der Umgebung) wird übernommen
    saved = client.put(
        "/api/admin/mail/settings",
        json={**SETTINGS, "password": None, "user": "vamireo", "host": "mail.example.org"},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["source"] == "sys" and saved.json()["has_password"] is True
    config = mail_config.load(db)
    assert config.source == "sys" and config.password == PASSWORD

    # Gespeichert nur verschlüsselt
    raw = db.get(AppSetting, mail_config.SETTING).value
    assert PASSWORD not in raw and "password_enc" in raw


def test_settings_are_used_for_sending(make_client, db, staff, mailer):
    client = sys_client(make_client)
    assert client.put("/api/admin/mail/settings", json=SETTINGS).status_code == 200
    assert client.post("/api/admin/mail/test", json={"to": "pruefung@example.org"}).status_code == (
        204
    )
    assert mailer.calls[0] == ("connect", "smtp.example.org", 465, 20)
    assert ("login", "postfach", "neues-geheimnis-0815") in mailer.calls
    message = mailer.sent[-1]
    assert message["To"] == "pruefung@example.org"
    assert parseaddr(message["From"]) == ("VAMIREO.erp", "doku@example.org")
    assert message["Subject"] == templates.TEMPLATES["test"].subject


def test_settings_reject_incomplete_or_unsafe_values(make_client, db, staff, mailer):
    client = sys_client(make_client)
    for bad in (
        {"host": ""},
        {"from_address": ""},
        {"from_address": "keine-adresse"},
        {"security": "none"},  # Anmeldung ohne Verschlüsselung
        {"security": "irgendwas"},
        {"port": 0},
        {"ca_pem": "kein Zertifikat"},
        {"host": "mail.example.org\nX-Evil: 1"},
        {"reply_to": "nicht gültig"},
    ):
        response = client.put("/api/admin/mail/settings", json={**SETTINGS, **bad})
        assert response.status_code == 422, bad
    assert db.get(AppSetting, mail_config.SETTING) is None


def test_switching_off_and_clearing_password(make_client, db, staff, mailer):
    client = sys_client(make_client)
    client.put("/api/admin/mail/settings", json=SETTINGS)
    off = client.put(
        "/api/admin/mail/settings",
        json={**SETTINGS, "active": False, "password": None, "clear_password": True},
    )
    assert off.json()["active"] is False and off.json()["has_password"] is False
    assert client.get("/api/admin/mail").json()["enabled"] is False
    assert client.post("/api/admin/mail/test").status_code == 409
    assert "password_enc" not in db.get(AppSetting, mail_config.SETTING).value


def test_settings_change_is_audited_without_values(make_client, db, staff, mailer):
    client = sys_client(make_client)
    client.put("/api/admin/mail/settings", json=SETTINGS)
    event = db.execute(
        select(AuditEvent).where(AuditEvent.action == "mail.settings_changed")
    ).scalar_one()
    assert "host" in event.details["fields"] and "password" in event.details["fields"]
    text = json.dumps(event.details)
    assert "neues-geheimnis" not in text and "smtp.example.org" not in text


def test_unreadable_password_is_reported(make_client, db, staff, mailer, monkeypatch):
    client = sys_client(make_client)
    client.put("/api/admin/mail/settings", json=SETTINGS)
    data = json.loads(db.get(AppSetting, mail_config.SETTING).value)
    data["password_enc"] = "AAAA"
    ORG.put(db, mail_config.SETTING, json.dumps(data), None)
    db.commit()
    shown = client.get("/api/admin/mail/settings").json()
    assert shown["password_unreadable"] is True
    failed = client.post("/api/admin/mail/test")
    assert failed.status_code == 502 and "Passwort" in failed.json()["detail"]


def test_mail_settings_for_system_admin_only(make_client, db, staff, mailer):
    for name in ("carla", "olaf", "anna", "paula"):
        other = make_client()
        f.login(other, name)
        assert other.get("/api/admin/mail/settings").status_code == 403
        assert other.put("/api/admin/mail/settings", json=SETTINGS).status_code == 403
        assert other.get("/api/admin/mail/templates").status_code == 403
        assert other.put("/api/admin/mail/version-notice", json={"enabled": False}).status_code == (
            403
        )
    assert make_client().get("/api/admin/mail/settings").status_code == 401


# ------------------------------------------------------------ Testmail (TA-M02)


def test_test_mail_rejects_invalid_address(make_client, db, staff, mailer):
    client = sys_client(make_client)
    assert client.post("/api/admin/mail/test", json={"to": "kein@"}).status_code == 422
    assert client.post("/api/admin/mail/test", json={"to": "a@b.c\nBcc: x@y.z"}).status_code == 422
    assert mailer.sent == []


# ------------------------------------------------------------ Vorlagen (TA-M05)


def test_templates_listed_with_defaults_and_placeholders(make_client, db, staff, mailer):
    client = sys_client(make_client)
    listed = {t["key"]: t for t in client.get("/api/admin/mail/templates").json()}
    assert set(listed) == set(templates.TEMPLATES)
    welcome = listed["welcome"]
    assert welcome["customized"] is False and welcome["subject"] == welcome["default_subject"]
    required = {p["name"] for p in welcome["placeholders"] if p["required"]}
    assert {"benutzername", "passwort"} <= required


def test_template_change_is_used_and_can_be_reset(make_client, db, staff, mailer):
    client = sys_client(make_client)
    changed = client.put(
        "/api/admin/mail/templates/test",
        json={"subject": "Probe für {{ name }}", "body": "Hallo {{name}},\n\ndas ist eine Probe."},
    )
    assert changed.status_code == 200 and changed.json()["customized"] is True
    client.post("/api/admin/mail/test")
    assert mailer.sent[-1]["Subject"] == "Probe für sven"
    assert "das ist eine Probe" in mailer.sent[-1].get_content()

    reset = client.delete("/api/admin/mail/templates/test")
    assert reset.json()["customized"] is False
    client.post("/api/admin/mail/test")
    assert mailer.sent[-1]["Subject"] == templates.TEMPLATES["test"].subject
    actions = {
        e.action
        for e in db.execute(select(AuditEvent).where(AuditEvent.action.like("mail.template%")))
        .scalars()
        .all()
    }
    assert actions == {"mail.template_changed", "mail.template_reset"}


def test_template_validation(make_client, db, staff, mailer):
    client = sys_client(make_client)
    url = "/api/admin/mail/templates/welcome"
    ok = templates.TEMPLATES["welcome"]
    for subject, body in (
        (ok.subject, "Ohne Zugangsdaten"),  # Pflichtplatzhalter fehlen
        (ok.subject, ok.body + "{{ unbekannt }}"),
        ("Zwei\nZeilen", ok.body),
        ("", ok.body),
    ):
        assert client.put(url, json={"subject": subject, "body": body}).status_code == 422
    assert client.put(url, json={"subject": "x" * 201, "body": ok.body}).status_code == 422
    assert (
        client.put(
            "/api/admin/mail/templates/gibt-es-nicht", json={"subject": "a", "body": "b"}
        ).status_code
        == 404
    )
    assert (
        db.execute(select(AppSetting).where(AppSetting.key.like("mail_template:%"))).first() is None
    )


def test_template_preview_uses_sample_values_and_sends_nothing(make_client, db, staff, mailer):
    client = sys_client(make_client)
    preview = client.post(
        "/api/admin/mail/templates/welcome/preview",
        json={"subject": "Willkommen {{name}}", "body": "{{benutzername}} / {{passwort}}"},
    )
    assert preview.status_code == 200
    body = preview.json()
    assert "{{" not in body["subject"] + body["body"]
    assert mailer.sent == []
    bad = client.post(
        "/api/admin/mail/templates/welcome/preview", json={"subject": "a", "body": "ohne"}
    )
    assert bad.status_code == 422


def test_placeholder_values_cannot_inject_headers_or_placeholders():
    subject, body = templates.fill(
        "Hallo {{name}}",
        "{{name}} {{passwort}}",
        {"name": "Monika\r\nBcc: x@example.org {{passwort}}", "passwort": "geheim"},
    )
    assert "\n" not in subject and "\r" not in subject
    assert body.count("geheim") == 1  # Platzhalter im Wert wird nicht erneut ersetzt


# ------------------------------------------------------------ Protokoll (TA-M06)


def test_protocol_filters_by_kind_and_date(make_client, db, staff, mailer):
    client = sys_client(make_client)
    now = utcnow()
    for kind, age in (("version_notice", 0), ("version_notice", 1), ("version_notice", 3)):
        db.add(
            MailJob(
                kind=kind,
                recipient_id=staff["lead"].id,
                dedupe_key=f"{kind}-{age}",
                status="sent",
                created_at=now - timedelta(days=age),
                next_attempt_at=now,
            )
        )
    db.commit()
    everything = client.get("/api/admin/mail/jobs").json()["items"]
    assert len(everything) == 3
    assert {j["recipient_name"] for j in everything} == {"Carla Leitung"}
    assert client.get("/api/admin/mail/jobs", params={"kind": "welcome"}).json()["items"] == []
    by_kind = client.get("/api/admin/mail/jobs", params={"kind": "version_notice"}).json()
    assert len(by_kind["items"]) == 3
    zone = ZoneInfo(get_settings().timezone_display)
    today = datetime.now(zone).date().isoformat()
    recent = client.get(
        "/api/admin/mail/jobs", params={"kind": "version_notice", "date_from": today}
    ).json()["items"]
    assert len(recent) == 1
    old = client.get(
        "/api/admin/mail/jobs",
        params={"date_to": (datetime.now(zone) - timedelta(days=2)).date().isoformat()},
    ).json()["items"]
    assert len(old) == 1
    assert client.get("/api/admin/mail/jobs", params={"date_from": "kein-datum"}).status_code == 422


# ------------------------------------------------------------ Update-Mitteilung (TA-M07)


def test_version_notice_can_be_switched_off(make_client, db, staff, mailer):
    client = sys_client(make_client)
    off = client.put("/api/admin/mail/version-notice", json={"enabled": False})
    assert off.status_code == 200 and off.json()["version_notice"] is False
    assert notice.notices_enabled(db) is False
    notice.announce_in_background()
    db.expire_all()
    assert db.execute(select(MailJob).where(MailJob.kind == "version_notice")).first() is None
    event = db.execute(
        select(AuditEvent).where(AuditEvent.action == "version.announced")
    ).scalar_one()
    assert event.details["notice"] is False

    on = client.put("/api/admin/mail/version-notice", json={"enabled": True})
    assert on.json()["version_notice"] is True and notice.notices_enabled(db) is True
