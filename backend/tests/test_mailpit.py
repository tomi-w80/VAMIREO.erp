"""Versand gegen einen echten SMTP-Testserver (Mailpit) – TA-M09, HL-407.

Mailpit ist eine **Simulation** eines Mailservers: Er nimmt Nachrichten an, stellt sie aber
nicht zu. Der Test läuft nur, wenn ``LH_TEST_SMTP_HOST`` gesetzt ist (in der CI als Dienst),
sonst wird er übersprungen. Es werden nur synthetische Adressen verwendet.
"""

import os
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select

from app.db.session import get_sessionmaker
from app.mail import outbox, templates
from app.mail import version_notice as notice
from app.models import MailJob, Role, utcnow
from tests import factories as f

HOST = os.environ.get("LH_TEST_SMTP_HOST", "")
SMTP_PORT = int(os.environ.get("LH_TEST_SMTP_PORT", "1025"))
API = f"http://{HOST}:{os.environ.get('LH_TEST_SMTP_API_PORT', '8025')}/api/v1"

pytestmark = pytest.mark.skipif(not HOST, reason="LH_TEST_SMTP_HOST nicht gesetzt (Mailpit)")


@pytest.fixture
def mailpit():
    httpx.delete(f"{API}/messages", timeout=10).raise_for_status()
    yield
    httpx.delete(f"{API}/messages", timeout=10)


def received() -> list[dict]:
    listing = httpx.get(f"{API}/messages", timeout=10).json()["messages"]
    return [httpx.get(f"{API}/message/{m['ID']}", timeout=10).json() for m in listing]


def configure(client) -> None:
    response = client.put(
        "/api/admin/mail/settings",
        json={
            "active": True,
            "host": HOST,
            "port": SMTP_PORT,
            "security": "none",
            "user": "",
            "from_address": "doku@example.org",
            "from_name": "VAMIREO.erp",
            "reply_to": "verwaltung@example.org",
        },
    )
    assert response.status_code == 200, response.text


def test_test_mail_reaches_smtp_server(client, db, mailpit):
    admin = f.user(db, "sven", Role.SYSTEM_ADMIN)
    admin.email = "sven@example.org"
    db.commit()
    f.login(client, "sven")
    configure(client)

    assert client.post("/api/admin/mail/test", json={"to": "probe@example.org"}).status_code == 204
    (message,) = received()
    assert message["To"][0]["Address"] == "probe@example.org"
    assert message["From"] == {"Name": "VAMIREO.erp", "Address": "doku@example.org"}
    assert message["ReplyTo"][0]["Address"] == "verwaltung@example.org"
    assert message["Subject"] == templates.TEMPLATES["test"].subject
    assert "Guten Tag" in message["Text"] and "funktioniert" in message["Text"]


def test_queued_version_notice_reaches_smtp_server(client, db, mailpit):
    admin = f.user(db, "sven", Role.SYSTEM_ADMIN)
    lead = f.user(db, "carla", Role.ERP_LEAD)
    admin.email, lead.email = "sven@example.org", "carla@example.org"
    db.commit()
    f.login(client, "sven")
    configure(client)

    notice.announce(db)
    db.commit()
    result = outbox.run_once(get_sessionmaker(), utcnow() + timedelta(minutes=5))
    assert result.done.get("sent", 0) >= 2
    addresses = {m["To"][0]["Address"] for m in received()}
    assert {"sven@example.org", "carla@example.org"} <= addresses
    db.expire_all()
    statuses = {j.status for j in db.execute(select(MailJob)).scalars()}
    assert statuses == {"sent"}
    headers = httpx.get(f"{API}/message/{received()[0]['ID']}/headers", timeout=10).json()
    assert headers["Auto-Submitted"] == ["auto-generated"]


def test_unreachable_port_is_reported_not_sent(client, db, mailpit):
    admin = f.user(db, "sven", Role.SYSTEM_ADMIN)
    admin.email = "sven@example.org"
    db.commit()
    f.login(client, "sven")
    response = client.put(
        "/api/admin/mail/settings",
        json={
            "active": True,
            "host": HOST,
            "port": 9,  # discard – dort lauscht kein Mailserver
            "security": "none",
            "from_address": "doku@example.org",
            "timeout_s": 3,
        },
    )
    assert response.status_code == 200
    failed = client.post("/api/admin/mail/test")
    assert failed.status_code == 502
    assert received() == []
