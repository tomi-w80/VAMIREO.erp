"""Sys → System: VAMIREO-Anwendungen (HL-405, TA-Q01–Q04) und Audit-Protokoll (HL-404)."""

import uuid
from datetime import timedelta

import pytest

from app import audit
from app.core.config import get_settings
from app.models import AuditEvent, Role, utcnow
from tests import factories as f

APPS = "/api/admin/settings/apps"


def test_apps_defaults_hidden_until_address_set(client, db):
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.user(db, "anna", Role.ERP_STOREKEEPER)
    f.login(client, "sys")
    names = [a["name"] for a in client.get(APPS).json()["apps"]]
    assert names == ["VAMIREO.doku", "VAMIREO.project", "VAMIREO.recruiting"]
    # Kein Link der Anwendung auf sich selbst
    assert "VAMIREO.erp" not in names
    f.login(client, "anna")
    # Ohne Adresse erscheint kein Link (TA-Q03)
    assert client.get("/api/settings/apps").json() == {"apps": []}


def test_apps_save_order_and_audit(client, db):
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.user(db, "anna", Role.ERP_STOREKEEPER)
    f.login(client, "sys")
    body = {
        "apps": [
            {"name": "VAMIREO.recruiting", "url": "https://recruiting.example"},
            {"name": "VAMIREO.doku", "url": "https://doku.example/start"},
            {"name": "VAMIREO.project", "url": ""},
        ]
    }
    assert client.put(APPS, json=body).status_code == 200
    events = db.query(AuditEvent).filter_by(action="settings.apps_changed").all()
    assert len(events) == 1
    assert events[0].details["before"][0]["name"] == "VAMIREO.doku"
    assert events[0].details["after"][0]["url"] == "https://recruiting.example"
    # Unveränderte Liste erzeugt keinen weiteren Eintrag
    client.put(APPS, json=body)
    assert db.query(AuditEvent).filter_by(action="settings.apps_changed").count() == 1

    f.login(client, "anna")
    visible = client.get("/api/settings/apps").json()["apps"]
    assert [a["name"] for a in visible] == ["VAMIREO.recruiting", "VAMIREO.doku"]


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("http://erp.example", "https://"),
        ("ftp://erp.example", "https://"),
        ("javascript:alert(1)", "vollständige Adresse"),
        ("https://", "vollständige Adresse"),
        ("https://user:geheim@erp.example", "Anmeldedaten"),
        ("https://erp.example/" + "x" * 500, "500"),
    ],
)
def test_apps_reject_unsafe_addresses(client, db, url, message):
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.login(client, "sys")
    response = client.put(APPS, json={"apps": [{"name": "VAMIREO.erp", "url": url}]})
    assert response.status_code == 422
    assert message in str(response.json())


def test_apps_localhost_only_outside_production(client, db, monkeypatch):
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.login(client, "sys")
    local = {"apps": [{"name": "VAMIREO.erp", "url": "http://localhost:8080"}]}
    assert client.put(APPS, json=local).status_code == 200
    monkeypatch.setattr(get_settings(), "environment", "production")
    assert client.put(APPS, json=local).status_code == 422


def test_apps_reject_duplicates_and_too_many(client, db):
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.login(client, "sys")
    twice = {"apps": [{"name": "VAMIREO.erp"}, {"name": "vamireo.ERP"}]}
    assert client.put(APPS, json=twice).status_code == 422
    many = {"apps": [{"name": f"App {i}"} for i in range(21)]}
    assert client.put(APPS, json=many).status_code == 422
    assert client.put(APPS, json={"apps": [{"name": "  "}]}).status_code == 422


@pytest.mark.parametrize("role", [Role.ERP_ADMIN, Role.ERP_STOREKEEPER, Role.DIRECTORY_ADMIN])
def test_apps_and_audit_only_for_system_admin(client, db, role):
    f.user(db, "x", role)
    f.login(client, "x")
    assert client.get(APPS).status_code == 403
    assert client.put(APPS, json={"apps": []}).status_code == 403
    assert client.get("/api/admin/audit").status_code == 403


def test_apps_and_audit_require_login(client):
    assert client.get("/api/settings/apps").status_code == 401
    assert client.get(APPS).status_code == 401
    assert client.get("/api/admin/audit").status_code == 401


def test_audit_log_lists_filters_and_pages(client, db):
    sys = f.user(db, "sys", Role.SYSTEM_ADMIN)
    gone = f.user(db, "gone", Role.ERP_STOREKEEPER)
    audit.record(db, "user.created", actor_id=sys.id, entity="user", entity_id=gone.id)
    audit.record(db, "backup.created")
    db.commit()
    f.login(client, "sys")

    page = client.get("/api/admin/audit", params={"limit": 200}).json()
    assert page["total"] == len(page["entries"]) >= 4  # dazu Anmeldung und Zwei-Faktor
    assert {"user.created", "backup.created", "auth.login"} <= set(page["actions"])
    times = [e["occurred_at"] for e in page["entries"]]
    assert times == sorted(times, reverse=True)
    by_action = {e["action"]: e for e in page["entries"]}
    assert by_action["user.created"]["actor_name"] == sys.display_name
    assert by_action["backup.created"]["actor_name"] == "System"

    only = client.get("/api/admin/audit", params={"action": "user.created"}).json()
    assert only["total"] == 1 and only["entries"][0]["entity_id"] == str(gone.id)
    prefix = client.get("/api/admin/audit", params={"action": "auth."}).json()
    assert prefix["total"] >= 1
    assert all(e["action"].startswith("auth.") for e in prefix["entries"])
    mine = client.get("/api/admin/audit", params={"actor_id": str(sys.id)}).json()
    assert all(e["actor_id"] == str(sys.id) for e in mine["entries"])
    entity = client.get("/api/admin/audit", params={"entity": "user"}).json()
    assert {e["entity"] for e in entity["entries"]} == {"user"}

    first = client.get("/api/admin/audit", params={"limit": 1}).json()
    second = client.get("/api/admin/audit", params={"limit": 1, "offset": 1}).json()
    assert first["total"] == second["total"] == page["total"]
    assert first["entries"][0]["id"] != second["entries"][0]["id"]


def test_audit_log_date_filter_and_deleted_actor(client, db):
    sys = f.user(db, "sys", Role.SYSTEM_ADMIN)
    old = AuditEvent(action="user.created", occurred_at=utcnow() - timedelta(days=10))
    db.add(old)
    # Konto inzwischen gelöscht: Kennung bleibt, Name nicht mehr auflösbar
    db.add(AuditEvent(action="user.deleted", actor_id=uuid.uuid4()))
    db.commit()
    f.login(client, "sys")
    today = utcnow().date().isoformat()
    recent = client.get("/api/admin/audit", params={"date_from": today}).json()
    assert str(old.id) not in {e["id"] for e in recent["entries"]}
    assert any(e["actor_name"] == "gelöschtes Konto" for e in recent["entries"])
    early = (utcnow() - timedelta(days=9)).date().isoformat()
    before = client.get("/api/admin/audit", params={"date_to": early}).json()
    assert [e["action"] for e in before["entries"]] == ["user.created"]
    assert client.get("/api/admin/audit", params={"limit": 500}).status_code == 422
    assert sys  # Anmeldung erfolgt
