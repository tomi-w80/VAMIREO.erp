"""E-Mail über den eigenen Mailserver und Hinweis auf neue Versionen (ADR 0008, Nr. 36)."""

import logging
import smtplib
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app import __version__
from app.changelog import parse, releases, releases_between
from app.core.config import Settings, get_settings
from app.db.session import get_sessionmaker
from app.files import organization as ORG
from app.mail import config as mail_config
from app.mail import outbox, smtp
from app.mail import version_notice as notice
from app.models import AppSetting, AuditEvent, MailJob, Role, UserRole
from tests import factories as f

PASSWORD = "smtp-geheim-4711"


class FakeSMTP:
    """Nachgebauter Mailserver: merkt sich, was VAMIREO ihm übergibt."""

    sent: list = []
    calls: list = []
    fail: Exception | None = None
    refuse: set[str] = set()

    def __init__(self, host, port, timeout=None, **kwargs):
        FakeSMTP.calls.append(("connect", host, port, timeout))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, context=None):
        FakeSMTP.calls.append(("starttls",))

    def login(self, user, password):
        FakeSMTP.calls.append(("login", user, password))

    def send_message(self, message):
        if FakeSMTP.fail:
            raise FakeSMTP.fail
        if message["To"] in FakeSMTP.refuse:
            raise smtplib.SMTPRecipientsRefused({message["To"]: (550, b"unknown")})
        FakeSMTP.sent.append(message)


@pytest.fixture
def mailer(monkeypatch):
    FakeSMTP.sent, FakeSMTP.calls, FakeSMTP.fail, FakeSMTP.refuse = [], [], None, set()
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(
        smtp, "_SMTPSSL", lambda host, port, timeout, context, name: FakeSMTP(host, port, timeout)
    )
    monkeypatch.setenv("LH_MAIL", "smtp")
    monkeypatch.setenv("LH_SMTP_HOST", "mail.example.org")
    monkeypatch.setenv("LH_SMTP_USER", "vamireo")
    monkeypatch.setenv("LH_SMTP_PASSWORD", PASSWORD)
    monkeypatch.setenv("LH_MAIL_FROM", "VAMIREO <vamireo@example.org>")
    monkeypatch.setenv("LH_PUBLIC_URL", "https://vamireo.example.org")
    get_settings.cache_clear()
    yield FakeSMTP
    monkeypatch.undo()
    get_settings.cache_clear()


def person(db, username, role, email=None, *, active=True, name=None):
    u = f.user(db, username, role, active=active)
    u.email, u.display_name = email, name or username
    db.commit()
    return u


@pytest.fixture
def staff(db):
    return {
        "lead": person(db, "carla", Role.ERP_LEAD, "carla@example.org", name="Carla Leitung"),
        "org": person(db, "olaf", Role.ERP_ADMIN, "olaf@example.org"),
        "sys": person(db, "sven", Role.SYSTEM_ADMIN, "sven@example.org"),
        "staff": person(db, "anna", Role.ERP_STOREKEEPER, "anna@example.org"),
        "auditor": person(db, "paula", Role.ERP_AUDITOR, "paula@example.org"),
        "inactive": person(db, "ines", Role.ERP_LEAD, "ines@example.org", active=False),
        "no_mail": person(db, "nora", Role.ERP_LEAD),
    }


def announced(db) -> str | None:
    db.expire_all()
    return ORG.get(db, notice.SETTING)


def set_announced(db, version: str) -> None:
    db.add(AppSetting(key=notice.SETTING, value=version))
    db.commit()


# ------------------------------------------------------------ Versionshinweis


def soon() -> datetime:
    """Gleich – Aufträge sind ab ihrer Anlage fällig."""
    return datetime.now(UTC) + timedelta(seconds=1)


def deliver(now: datetime | None = None):
    """Ein Lauf des Worker-Dienstes (E-Mail-Warteschlange, HL-103)."""
    return outbox.run_once(get_sessionmaker(), now or soon())


def jobs(db) -> list[MailJob]:
    db.expire_all()
    return list(db.execute(select(MailJob).order_by(MailJob.created_at)).scalars())


def test_new_version_is_mailed_to_lead_and_above_only(db, staff, mailer):
    set_announced(db, "0.0.9")
    ORG.put(db, ORG.ORG_NAME, "Musterhilfe gGmbH", staff["org"].id)
    db.commit()

    result = notice.announce(db)

    assert result == {"announced": True, "previous": "0.0.9", "queued": 3}
    assert mailer.sent == []  # erst der Worker verschickt
    assert deliver().done == {"sent": 3}
    assert sorted(m["To"] for m in mailer.sent) == [
        "carla@example.org",
        "olaf@example.org",
        "sven@example.org",
    ]  # nicht: Betreuungskraft, Prüfer, deaktiviertes Konto, Konto ohne Adresse
    mail = next(m for m in mailer.sent if m["To"] == "carla@example.org")
    assert mail["Subject"] == f"VAMIREO.erp wurde auf Version {__version__} aktualisiert"
    assert mail["From"] == "VAMIREO <vamireo@example.org>"
    assert mail["Auto-Submitted"] == "auto-generated"
    assert mail["Message-ID"].startswith("<vamireo-erp-")
    body = mail.get_content()
    assert "Guten Tag Carla Leitung," in body
    assert "Musterhilfe gGmbH" in body and "(bisher 0.0.9)" in body
    top = releases()[0]
    assert top.title in body and top.changes[0] in body
    assert "https://vamireo.example.org" in body
    assert announced(db) == __version__
    assert ("login", "vamireo", PASSWORD) in mailer.calls and ("starttls",) in mailer.calls
    assert {j.status for j in jobs(db)} == {"sent"}
    assert deliver().done == {}  # nichts doppelt


def test_each_version_is_announced_only_once(db, staff, mailer):
    set_announced(db, "0.0.9")
    assert notice.announce(db)["announced"] is True
    assert notice.announce(db) == {"announced": False, "reason": "unchanged"}
    assert len(jobs(db)) == 3


def test_first_start_without_stored_version(db, staff, mailer):
    """Erster Start: Hinweis ohne „bisher“."""
    assert notice.announce(db)["queued"] == 3
    deliver()
    assert "(bisher" not in mailer.sent[0].get_content()
    assert announced(db) == __version__


def test_disabled_mail_queues_nothing_but_remembers_version(db, staff, monkeypatch):
    """TECH-006: ohne Einrichtung keine Verbindung – und kein Nachholen alter Hinweise."""

    def boom(*args, **kwargs):
        raise AssertionError("keine Verbindung erlaubt")

    monkeypatch.setattr(smtplib, "SMTP", boom)
    set_announced(db, "0.0.9")
    assert notice.announce(db) == {"announced": True, "previous": "0.0.9", "queued": 0}
    assert deliver().done == {}
    assert announced(db) == __version__ and jobs(db) == []


def test_refused_recipient_fails_without_stopping_others(db, staff, mailer):
    mailer.refuse = {"olaf@example.org"}
    set_announced(db, "0.0.9")
    notice.announce(db)
    assert deliver().done == {"sent": 2, "failed": 1}
    failed = next(j for j in jobs(db) if j.status == "failed")
    assert failed.attempts == 1 and failed.last_error_category
    assert notice.announce(db)["announced"] is False


def test_unreachable_server_is_retried_with_backoff(db, staff, mailer):
    mailer.fail = OSError("connection refused")
    set_announced(db, "0.0.9")
    notice.announce(db)
    assert deliver().done == {"pending": 3}
    job = jobs(db)[0]
    assert job.attempts == 1 and job.last_error_category in smtp.TRANSIENT
    assert deliver().done == {}  # noch nicht fällig
    mailer.fail = None
    assert deliver(soon() + outbox.BACKOFF[0]).done == {"sent": 3}
    assert len(mailer.sent) == 3


def test_retries_end_after_max_attempts(db, staff, mailer):
    mailer.fail = OSError("connection refused")
    person(db, "sven2", Role.SYSTEM_ADMIN)  # ohne Adresse: kein Auftrag
    set_announced(db, "0.0.9")
    notice.announce(db)
    now = soon()
    for wait in (*outbox.BACKOFF, outbox.BACKOFF[-1]):
        deliver(now)
        now += wait
    assert {j.status for j in jobs(db)} == {"failed"}
    assert {j.attempts for j in jobs(db)} == {outbox.MAX_ATTEMPTS}
    assert mailer.sent == []


def test_job_is_suppressed_when_recipient_lost_role_or_access(db, staff, mailer):
    set_announced(db, "0.0.9")
    notice.announce(db)
    carla = db.get(type(staff["lead"]), staff["lead"].id)
    carla.is_active = False
    olaf = db.get(type(staff["org"]), staff["org"].id)
    db.execute(UserRole.__table__.delete().where(UserRole.user_id == olaf.id))
    db.commit()
    assert deliver().done == {"suppressed": 2, "sent": 1}
    reasons = {j.recipient_id: j.reason for j in jobs(db) if j.status == "suppressed"}
    assert reasons == {carla.id: "no_access", olaf.id: "not_recipient"}
    assert [m["To"] for m in mailer.sent] == ["sven@example.org"]


def test_stuck_sending_goes_to_review_not_resent(db, staff, mailer):
    set_announced(db, "0.0.9")
    notice.announce(db)
    job = jobs(db)[0]
    job.status, job.claimed_until = "sending", datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    result = deliver()
    assert result.to_review == 1 and result.done == {"sent": 2}
    db.expire_all()
    assert db.get(MailJob, job.id).status == "review"


def test_queue_rejects_unknown_kind_and_duplicates(db, staff):
    with pytest.raises(ValueError):
        outbox.queue(db, "unbekannt", staff["lead"].id, "x:1")
    assert outbox.queue(db, notice.KIND, staff["lead"].id, "x:1") is True
    assert outbox.queue(db, notice.KIND, staff["lead"].id, "x:1") is False
    db.commit()
    assert len(jobs(db)) == 1


def test_unreachable_server_never_breaks_start(db, staff, mailer, caplog):
    mailer.fail = OSError("connection refused")
    set_announced(db, "0.0.9")
    with caplog.at_level(logging.INFO):
        notice.announce_in_background()
    assert announced(db) == __version__
    assert "auftraege=3" in caplog.text


def test_second_process_does_not_queue_again(db, staff, mailer):
    """Zwei API-Prozesse starten gleichzeitig: nur einer meldet."""
    set_announced(db, "0.0.9")
    assert notice._claim(db, "0.0.9") is True
    assert notice._claim(db, "0.0.9") is False
    assert jobs(db) == []


def test_audit_jobs_and_logs_hold_no_addresses_or_names(db, staff, mailer, caplog):
    """SEC-003: nur Zahlen und IDs – keine Adressen, Namen, Zugangsdaten."""
    mailer.refuse = {"olaf@example.org"}
    set_announced(db, "0.0.9")
    with caplog.at_level(logging.DEBUG):
        notice.announce_in_background()
        deliver()
    event = db.execute(
        select(AuditEvent).where(AuditEvent.action == "version.announced")
    ).scalar_one()
    assert event.details == {
        "version": __version__,
        "previous": "0.0.9",
        "mail": True,
        "notice": True,
        "queued": 3,
    }
    stored = " ".join(f"{j.meta} {j.dedupe_key} {j.reason}" for j in jobs(db))
    for secret in ("example.org", "Carla", "olaf", PASSWORD):
        assert secret not in caplog.text and secret not in stored


# --------------------------------------------- Verwaltung der Warteschlange


def test_mail_jobs_overview_retry_and_discard(client, make_client, db, staff, mailer):
    mailer.refuse = {"olaf@example.org"}
    set_announced(db, "0.0.9")
    notice.announce(db)
    deliver()
    f.login(client, "sven")
    overview = client.get("/api/admin/mail/jobs").json()
    failed = [j for j in overview["items"] if j["status"] == "failed"]
    # Versandprotokoll nach TA-M06: Empfänger ja, Inhalt nein
    assert len(failed) == 1 and failed[0]["recipient_email"].endswith("@example.org")
    assert failed[0]["kind_label"] == "Hinweis auf neue Version"
    assert "subject" not in failed[0] and "body" not in failed[0]
    job_id = failed[0]["id"]

    mailer.refuse = set()
    assert client.post(f"/api/admin/mail/jobs/{job_id}/retry").status_code == 200
    assert deliver().done == {"sent": 1}
    assert client.post(f"/api/admin/mail/jobs/{job_id}/retry").status_code == 409  # versendet

    other = next(j for j in jobs(db) if j.status == "sent")
    assert client.post(f"/api/admin/mail/jobs/{other.id}/discard").status_code == 409
    actions = set(db.execute(select(AuditEvent.action)).scalars())
    assert "mail_job.retried" in actions

    for name in ("carla", "olaf", "anna"):
        other_client = make_client()
        f.login(other_client, name)
        assert other_client.get("/api/admin/mail/jobs").status_code == 403
        assert other_client.post(f"/api/admin/mail/jobs/{job_id}/retry").status_code == 403
    assert make_client().get("/api/admin/mail/jobs").status_code == 401


def test_discard_review_job(client, db, staff, mailer):
    set_announced(db, "0.0.9")
    notice.announce(db)
    job = jobs(db)[0]
    job.status = "review"
    db.commit()
    f.login(client, "sven")
    assert client.post(f"/api/admin/mail/jobs/{job.id}/discard").status_code == 200
    db.expire_all()
    assert db.get(MailJob, job.id).status == "discarded"
    assert client.post(f"/api/admin/mail/jobs/{uuid.uuid4()}/discard").status_code == 404


# ------------------------------------------------------------------ Changelog


def test_version_file_and_changelog_agree():
    """HL-003: VERSION und CHANGELOG.md sind die einzige Quelle – Frontend liest dieselben."""
    root = Path(__file__).resolve().parents[2]
    assert (root / "VERSION").read_text("utf-8").strip() == __version__
    assert releases()[0].version == __version__
    assert releases()[0].title and releases()[0].changes
    vite = (root / "frontend" / "vite.config.ts").read_text("utf-8")
    assert "VERSION" in vite and "CHANGELOG.md" in vite


def test_changelog_parser_rejects_broken_headings():
    text = "# Changelog\n\n## [0.2.0] - 2026-12-01 – Zwei\n\n### Hinzugefügt\n\n- A\n\n"
    text += "## [0.1.0] - 2026-11-01 – Eins\n\n### Geändert\n\n- B\n"
    parsed = parse(text)
    assert [r.version for r in parsed] == ["0.2.0", "0.1.0"]
    assert parsed[0].changes == ("A",) and parsed[1].sections == (("Geändert", ("B",)),)
    with pytest.raises(ValueError):
        parse("# Changelog\n\n## 0.1.0 ohne Klammern\n")
    assert parse("# Changelog\n\n## [Unreleased]\n\n- offen\n") == ()


def test_releases_between():
    assert [r.version for r in releases_between("0.0.9", "0.1.0")] == ["0.1.0"]
    assert releases_between("0.1.0", "0.1.0") == []
    assert releases_between("0.9.1", "0.1.0") == []  # 0.9 > 0.1: Zahlen-, kein Textvergleich
    assert [r.version for r in releases_between("unbekannt", "0.1.0")][0] == "0.1.0"


# -------------------------------------------------------------- Einstellungen


def test_smtp_settings_are_validated():
    ok = {"mail": "smtp", "smtp_host": "mail.example.org", "mail_from": "vamireo@example.org"}
    assert Settings(**ok).smtp_port == 587
    assert Settings().mail == "disabled"  # Standard: aus
    for bad in (
        {**ok, "smtp_host": ""},
        {**ok, "mail_from": "kein-absender"},
        {**ok, "smtp_security": "none", "smtp_user": "vamireo", "smtp_password": "x"},
        {"public_url": "vamireo.example.org"},
    ):
        with pytest.raises(ValidationError):
            Settings(**bad)


def _send():
    """Versand mit der Konfiguration aus der Umgebung (wie vor den Sys-Einstellungen)."""
    smtp.send("carla@example.org", "Test", "Text", config=mail_config.from_env())


def test_send_refuses_when_disabled():
    with pytest.raises(smtp.MailError) as error:
        _send()
    assert error.value.code == "disabled"


def test_ssl_mode_and_no_login_without_user(mailer, monkeypatch):
    monkeypatch.setenv("LH_SMTP_SECURITY", "ssl")
    monkeypatch.setenv("LH_SMTP_PORT", "465")
    monkeypatch.setenv("LH_SMTP_USER", "")
    get_settings.cache_clear()
    _send()
    assert mailer.calls == [("connect", "mail.example.org", 465, 15)]


# ------------------------------------------------- Verwaltung (nur Systemadmin)


def test_status_and_test_mail_for_system_admin_only(client, make_client, db, staff, mailer):
    f.login(client, "sven")
    assert client.get("/api/admin/mail").json() == {
        "enabled": True,
        "source": "env",
        "version": __version__,
        "announced_version": None,
        "version_notice": True,
        "recipients": 3,
        "without_address": 1,
        "own_address": True,
    }
    assert client.post("/api/admin/mail/test").status_code == 204
    assert [m["To"] for m in mailer.sent] == ["sven@example.org"]

    mailer.fail = smtplib.SMTPAuthenticationError(535, b"denied")
    failed = client.post("/api/admin/mail/test")
    assert failed.status_code == 502 and "Anmeldung" in failed.json()["detail"]
    assert PASSWORD not in failed.text

    anonymous = make_client()
    assert anonymous.get("/api/admin/mail").status_code == 401
    for name in ("carla", "olaf", "anna"):
        other = make_client()
        f.login(other, name)
        assert other.get("/api/admin/mail").status_code == 403
        assert other.post("/api/admin/mail/test").status_code == 403
    assert len(mailer.sent) == 1


def test_test_mail_needs_setup_and_own_address(client, db, staff, mailer, monkeypatch):
    staff["sys"].email = None
    db.commit()
    f.login(client, "sven")
    assert client.post("/api/admin/mail/test").status_code == 409
    monkeypatch.setenv("LH_MAIL", "disabled")
    get_settings.cache_clear()
    assert client.get("/api/admin/mail").json()["enabled"] is False
    assert client.post("/api/admin/mail/test").status_code == 409
    assert mailer.sent == []


def test_system_admin_maintains_address_of_users(client, make_client, db, staff):
    f.login(client, "sven")
    nora = staff["no_mail"]
    url = f"/api/admin/users/{nora.id}"
    assert (
        client.patch(url, json={"email": "Nora@Example.org"}).json()["email"] == "nora@example.org"
    )
    assert (
        client.patch(url, json={"display_name": "Nora Neu"}).json()["email"] == "nora@example.org"
    )
    assert client.patch(url, json={"email": "keine-adresse"}).status_code == 422
    assert client.patch(url, json={"email": ""}).json()["email"] is None
    events = db.execute(select(AuditEvent).where(AuditEvent.action == "user.updated")).scalars()
    assert all("example.org" not in str(e.details) for e in events)  # nur Feldnamen

    lead = make_client()
    f.login(lead, "carla")
    assert lead.patch(url, json={"email": "x@example.org"}).status_code == 403
    assert lead.get("/api/admin/users").status_code == 403


# ------------------------------------------- echte TLS-Verbindung (Zertifikatsprüfung)


@pytest.fixture(scope="module")
def certificate(tmp_path_factory):
    """Selbst ausgestelltes Zertifikat für den Namen mail.example.test (nur für Tests)."""
    import shutil
    import subprocess

    if not shutil.which("openssl"):
        pytest.skip("openssl nicht vorhanden")
    folder = tmp_path_factory.mktemp("tls")
    key, cert = folder / "key.pem", folder / "cert.pem"
    subprocess.run(  # noqa: S603 – feste Argumente, nur im Test
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2"]
        + ["-keyout", str(key), "-out", str(cert), "-subj", "/CN=mail.example.test"]
        + ["-addext", "subjectAltName=DNS:mail.example.test"],
        check=True,
        capture_output=True,
    )
    return str(cert), str(key)


class TlsMailServer:
    """Kleiner SMTP-Server mit STARTTLS bzw. SSL auf 127.0.0.1 – nimmt eine Nachricht an."""

    def __init__(self, cert, key, implicit_tls=False, reject_sender=False):
        import socket
        import ssl
        import threading

        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(cert, key)
        self.implicit_tls, self.reject_sender = implicit_tls, reject_sender
        self.received: list[bytes] = []
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(1)
        self.sock.settimeout(5)
        self.port = self.sock.getsockname()[1]
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        try:
            conn, _ = self.sock.accept()
            conn.settimeout(5)
            if self.implicit_tls:
                conn = self.context.wrap_socket(conn, server_side=True)
            stream = conn.makefile("rwb")

            def say(line):
                stream.write(line + b"\r\n")
                stream.flush()

            say(b"220 test")
            in_data, body = False, []
            while True:
                line = stream.readline()
                if not line:
                    break
                if in_data:
                    if line == b".\r\n":
                        in_data = False
                        self.received.append(b"".join(body))
                        say(b"250 ok")
                    else:
                        body.append(line)
                    continue
                command = line[:4].upper()
                if command == b"EHLO":
                    stream.write(b"250-test\r\n")
                    say(b"250 AUTH PLAIN" if self.implicit_tls else b"250 STARTTLS")
                elif command == b"STAR":
                    say(b"220 go")
                    conn = self.context.wrap_socket(conn, server_side=True)
                    stream = conn.makefile("rwb")
                elif command == b"MAIL" and self.reject_sender:
                    say(b"553 sender not allowed")
                elif command == b"DATA":
                    in_data = True
                    say(b"354 go")
                elif command == b"QUIT":
                    say(b"221 bye")
                    break
                else:
                    say(b"250 ok")
            conn.close()
        except OSError:
            pass  # abgebrochener Handshake: genau das prüfen die Negativtests
        finally:
            self.sock.close()


def tls_settings(monkeypatch, port, **extra):
    values = {
        "LH_MAIL": "smtp",
        "LH_SMTP_HOST": "127.0.0.1",
        "LH_SMTP_PORT": str(port),
        "LH_MAIL_FROM": "VAMIREO <vamireo@example.org>",
        **extra,
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()


@pytest.fixture
def trusted(monkeypatch, certificate):
    """Das Testzertifikat gilt als vertrauenswürdige Stelle – der Name wird echt geprüft."""
    import ssl

    def context(verify: bool, ca_pem: str = ""):
        ctx = ssl.create_default_context(cafile=certificate[0])
        if not verify:
            ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        return ctx

    monkeypatch.setattr(smtp, "_tls_context", context)
    yield
    monkeypatch.undo()
    get_settings.cache_clear()


def test_ip_address_as_host_fails_certificate_check_with_clear_code(
    monkeypatch, certificate, trusted
):
    """Mailserver per IP-Adresse: Zertifikat passt nicht – das ist nicht „unerreichbar“."""
    server = TlsMailServer(*certificate)
    tls_settings(monkeypatch, server.port)
    with pytest.raises(smtp.MailError) as error:
        _send()
    assert error.value.code == "tls_cert"
    assert "Zertifikatsnamen" in smtp.reason("tls_cert")
    assert server.received == []


@pytest.mark.parametrize("security", ["starttls", "ssl"])
def test_tls_name_checks_certificate_against_that_name(monkeypatch, certificate, trusted, security):
    server = TlsMailServer(*certificate, implicit_tls=security == "ssl")
    tls_settings(
        monkeypatch,
        server.port,
        LH_SMTP_SECURITY=security,
        LH_SMTP_TLS_NAME="mail.example.test",
    )
    _send()
    server.thread.join(5)
    assert len(server.received) == 1


def test_wrong_tls_name_is_still_rejected(monkeypatch, certificate, trusted):
    server = TlsMailServer(*certificate)
    tls_settings(monkeypatch, server.port, LH_SMTP_TLS_NAME="anderer.example.test")
    with pytest.raises(smtp.MailError) as error:
        _send()
    assert error.value.code == "tls_cert"


def test_untrusted_certificate_needs_explicit_opt_out(monkeypatch, certificate):
    """Selbst ausgestelltes Zertifikat: nur mit LH_SMTP_TLS_VERIFY=false."""
    server = TlsMailServer(*certificate)
    tls_settings(monkeypatch, server.port, LH_SMTP_TLS_NAME="mail.example.test")
    with pytest.raises(smtp.MailError) as error:
        _send()
    assert error.value.code == "tls_cert"

    server = TlsMailServer(*certificate)
    tls_settings(monkeypatch, server.port, LH_SMTP_TLS_VERIFY="false")
    _send()
    server.thread.join(5)
    assert len(server.received) == 1
    monkeypatch.undo()
    get_settings.cache_clear()


def test_error_codes_tell_causes_apart(monkeypatch, certificate):
    import socket

    free = socket.socket()
    free.bind(("127.0.0.1", 0))
    port = free.getsockname()[1]
    free.close()
    tls_settings(monkeypatch, port, LH_SMTP_SECURITY="none")
    with pytest.raises(smtp.MailError) as error:
        _send()
    assert error.value.code == "refused"

    tls_settings(monkeypatch, port, LH_SMTP_HOST="gibt-es-nicht.invalid", LH_SMTP_SECURITY="none")
    with pytest.raises(smtp.MailError) as error:
        _send()
    assert error.value.code == "dns"

    server = TlsMailServer(*certificate, reject_sender=True)
    tls_settings(monkeypatch, server.port, LH_SMTP_HOST="127.0.0.1", LH_SMTP_TLS_VERIFY="false")
    with pytest.raises(smtp.MailError) as error:
        _send()
    assert error.value.code == "sender_refused"
    assert "Absenderadresse" in smtp.reason("sender_refused")
    for code in smtp.REASONS:
        assert smtp.reason(code) and "example" not in smtp.reason(code)
    monkeypatch.undo()
    get_settings.cache_clear()
