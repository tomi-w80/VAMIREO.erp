"""0.5.0: Windows-Anmeldung über Kerberos (HL-403, TA-SSO19 bis TA-SSO26).

Echte Tickets stellt ein lokaler MIT-KDC aus (tests/kdc.py); das Active Directory wird wie in
test_ad_anmeldung nachgebildet. Alle Namen sind synthetisch.
"""

import base64
import os
import struct

import pytest
from sqlalchemy import select

from app.auth import directory as D
from app.auth import kerberos as K
from app.auth.ratelimit import login_limiter
from app.core.config import get_settings
from app.models import AuditEvent, AuthSource, KerberosReplay, Role, User, UserRole
from tests import factories as f
from tests import kdc as KDC
from tests.test_ad_anmeldung import FakeDirectory, Person

LOGIN = {"X-VAMIREO-Login": "1"}


def keytab_bytes(*entries: tuple[str, int, int]) -> bytes:
    """MIT-Keytab 0x0502 mit (Prinzipal, kvno, enctype); Schlüssel = 16 Bytes Füllwert."""
    out = b"\x05\x02"
    for principal, kvno, enctype in entries:
        name, realm = principal.rsplit("@", 1)
        comps = name.split("/")
        rec = struct.pack(">HH", len(comps), len(realm)) + realm.encode()
        for c in comps:
            rec += struct.pack(">H", len(c)) + c.encode()
        key = b"\xaa" * 16
        rec += struct.pack(">IIBHH", 1, 0, kvno, enctype, len(key)) + key
        out += struct.pack(">i", len(rec)) + rec
    return out


def negotiate(token: bytes) -> dict[str, str]:
    return {**LOGIN, "Authorization": "Negotiate " + base64.b64encode(token).decode()}


def events(db, action):  # noqa: ANN001, ANN201
    db.expire_all()
    return db.execute(select(AuditEvent).where(AuditEvent.action == action)).scalars().all()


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


@pytest.fixture
def keytab(tmp_path, monkeypatch):
    """Keytab-Pfad über LH_KERBEROS_KEYTAB; Inhalt schreibt der Test."""
    path = tmp_path / "kerberos.keytab"
    monkeypatch.setenv("LH_KERBEROS_KEYTAB", str(path))
    get_settings.cache_clear()
    yield path
    monkeypatch.undo()
    get_settings.cache_clear()


def configure(db, realm="VAMIREO.TEST", *, enabled=True, auto_login=True):  # noqa: ANN001, ANN201
    cfg = K.save_config(
        db, K.KerberosSettings(enabled, realm, auto_login, K.get_config(db).version), None
    )
    db.commit()
    return cfg


@pytest.fixture(scope="session")
def kdc(tmp_path_factory):
    if not KDC.available():
        if os.environ.get("LH_TEST_KDC") == "required":
            pytest.fail("krb5kdc fehlt, ist in der CI aber Pflicht (LH_TEST_KDC=required)")
        pytest.skip("krb5kdc nicht installiert")
    pytest.importorskip("gssapi")
    server = KDC.start(tmp_path_factory.mktemp("kdc"))
    saved = {k: os.environ.get(k) for k in ("KRB5_CONFIG", "KRB5RCACHEDIR")}
    os.environ["KRB5_CONFIG"] = server.env["KRB5_CONFIG"]
    os.environ["KRB5RCACHEDIR"] = server.env["KRB5RCACHEDIR"]
    yield server
    server.stop()
    for k, v in saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


@pytest.fixture
def windows(kdc, ad, db, monkeypatch):  # noqa: ANN001, ANN201
    """Eingerichtete Windows-Anmeldung mit der Keytab des Test-KDC."""
    monkeypatch.setenv("LH_KERBEROS_KEYTAB", str(kdc.keytab))
    monkeypatch.setenv("LH_KERBEROS_SERVICE_PRINCIPAL", KDC.SERVICE)
    get_settings.cache_clear()
    configure(db)
    yield kdc
    monkeypatch.undo()
    get_settings.cache_clear()


# ------------------------------------------------------------------ Keytab und Hinweise


def test_read_keytab_lists_entries_without_keys(keytab):
    keytab.write_bytes(
        keytab_bytes(("HTTP/doku.test@VAMIREO.TEST", 3, 18), ("HTTP/doku.test@VAMIREO.TEST", 3, 23))
    )
    info = K.read_keytab(keytab)
    assert info.present and info.error is None
    assert [(e.principal, e.kvno, e.enctype_name, e.strong) for e in info.entries] == [
        ("HTTP/doku.test@VAMIREO.TEST", 3, "aes256-cts-hmac-sha1-96", True),
        ("HTTP/doku.test@VAMIREO.TEST", 3, "arcfour-hmac (RC4)", False),
    ]
    assert "aaaa" not in repr(info).lower()  # Schlüssel werden nicht gelesen


@pytest.mark.parametrize(
    ("content", "present", "error"),
    [
        (None, False, None),
        (b"", False, None),
        (b"\x05\x01abc", True, "Unbekanntes Keytab-Format"),
        (b"\x05\x02\x00\x00\x00\x40\x00\x01", True, "beschädigt"),
    ],
)
def test_read_keytab_missing_or_broken(keytab, content, present, error):
    if content is not None:
        keytab.write_bytes(content)
    info = K.read_keytab(keytab)
    assert info.present is present and info.entries == []
    assert (info.error is None) if error is None else (error in info.error)


def test_problems_explain_what_is_missing(db, keytab, ad):
    cfg = K.KerberosSettings(enabled=True, realm="")
    found = K.problems(cfg, K.read_keytab(keytab))
    assert any("Realm" in p for p in found) and any("keine Keytab" in p for p in found)
    keytab.write_bytes(keytab_bytes(("HTTP/doku.test@VAMIREO.TEST", 2, 23)))
    cfg = K.KerberosSettings(enabled=True, realm="VAMIREO.TEST")
    info = K.read_keytab(keytab)
    assert any("nur RC4" in p for p in K.problems(cfg, info))
    assert K.blocking(cfg, info)  # RC4 allein: nicht nutzbar (TA-SSO20)
    keytab.write_bytes(
        keytab_bytes(("HTTP/doku.test@VAMIREO.TEST", 2, 18), ("HTTP/doku.test@VAMIREO.TEST", 2, 23))
    )
    info = K.read_keytab(keytab)
    assert any("auch RC4" in p for p in K.problems(cfg, info)) and not K.blocking(cfg, info)
    other = K.KerberosSettings(enabled=True, realm="ANDERS.TEST")
    assert any("passt nicht" in p for p in K.problems(other, info))
    keytab.write_bytes(keytab_bytes(("host/doku.test@VAMIREO.TEST", 2, 18)))
    assert any("HTTP/" in p for p in K.problems(cfg, K.read_keytab(keytab)))


def test_problems_without_directory(db, keytab):
    keytab.write_bytes(keytab_bytes(("HTTP/doku.test@VAMIREO.TEST", 2, 18)))
    cfg = K.KerberosSettings(enabled=True, realm="VAMIREO.TEST")
    info = K.read_keytab(keytab)
    assert any("Active Directory" in p for p in K.problems(cfg, info))
    assert K.blocking(cfg, info)


def test_ntlm_is_recognised():
    assert K.is_ntlm(b"NTLMSSP\x00\x01\x00\x00\x00")
    assert K.is_ntlm(b"\x60\x28\x06\x06+\x06\x01\x05\x05\x02" + b"NTLMSSP\x00rest")
    assert not K.is_ntlm(b"\x60\x82\x02\x00kerberos")
    with pytest.raises(K.KerberosRejected) as exc:
        K.accept(b"NTLMSSP\x00\x01", K.keytab_path(), "", "VAMIREO.TEST")
    assert exc.value.code == "ntlm_not_allowed"
    with pytest.raises(K.KerberosRejected) as exc:
        K.accept(b"", K.keytab_path(), "", "VAMIREO.TEST")
    assert exc.value.code == "empty_token"


# ------------------------------------------------------------------ Endpunkt ohne Tickets


def test_hidden_and_404_when_not_set_up(client, db):
    """Ohne Einrichtung unsichtbar, Endpunkt 404 (TA-SSO24)."""
    assert client.get("/api/auth/kerberos").json() == {"available": False, "auto_login": False}
    assert client.post("/api/auth/kerberos", headers=LOGIN).status_code == 404


def test_requires_own_header(client, db, keytab, ad):
    """Ohne X-VAMIREO-Login 400 – fremde Seiten lösen keine Anmeldung aus (TA-SSO26)."""
    keytab.write_bytes(keytab_bytes(("HTTP/doku.test@VAMIREO.TEST", 2, 18)))
    configure(db)
    response = client.post("/api/auth/kerberos", headers={"Authorization": "Negotiate YWJj"})
    assert response.status_code == 400
    assert client.post("/api/auth/kerberos", headers={"X-VAMIREO-Login": "0"}).status_code == 400


def test_disabled_or_unusable_is_404(client, db, keytab, ad):
    keytab.write_bytes(keytab_bytes(("HTTP/doku.test@VAMIREO.TEST", 2, 18)))
    configure(db, enabled=False)
    assert client.post("/api/auth/kerberos", headers=LOGIN).status_code == 404
    keytab.write_bytes(keytab_bytes(("HTTP/doku.test@VAMIREO.TEST", 2, 23)))  # nur RC4
    configure(db)
    assert client.post("/api/auth/kerberos", headers=LOGIN).status_code == 404
    assert client.get("/api/auth/kerberos").json()["available"] is False


def test_without_ticket_asks_for_negotiate(client, db, keytab, ad):
    keytab.write_bytes(keytab_bytes(("HTTP/doku.test@VAMIREO.TEST", 2, 18)))
    configure(db, auto_login=False)
    assert client.get("/api/auth/kerberos").json() == {"available": True, "auto_login": False}
    response = client.post("/api/auth/kerberos", headers=LOGIN)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Negotiate"
    assert response.json()["code"] == "negotiate"


def test_ntlm_and_garbage_are_rejected_and_logged(client, db, keytab, ad):
    keytab.write_bytes(keytab_bytes(("HTTP/doku.test@VAMIREO.TEST", 2, 18)))
    configure(db)
    response = client.post("/api/auth/kerberos", headers=negotiate(b"NTLMSSP\x00\x01\x00\x00\x00"))
    assert response.status_code == 401 and "Windows-Anmeldung" in response.json()["detail"]
    bad = {**LOGIN, "Authorization": "Negotiate %%%kein-base64"}
    assert client.post("/api/auth/kerberos", headers=bad).status_code == 401
    reasons = [e.details for e in events(db, "auth.login_failed")]
    assert {"method": "kerberos", "reason": "ntlm_not_allowed"} in reasons
    assert {"method": "kerberos", "reason": "empty_token"} in reasons
    assert "auth_session" not in client.cookies and client.get("/api/auth/me").status_code == 401


def test_rate_limit(client, db, keytab, ad, monkeypatch):
    """Anmeldebremse gilt auch hier (TA-SSO26). Fehlversuche ohne bekannten Absender zählen je
    Adresse mit eigener, höherer Grenze (0.5.4)."""
    keytab.write_bytes(keytab_bytes(("HTTP/doku.test@VAMIREO.TEST", 2, 18)))
    configure(db)
    # Die Grenze je Person sperrt die Adresse nicht – am Terminalserver teilen sich alle eine
    for i in range(get_settings().login_max_failures + 1):
        token = b"NTLMSSP\x00" + bytes([i])
        assert client.post("/api/auth/kerberos", headers=negotiate(token)).status_code == 401
    assert events(db, "auth.login_blocked") == []

    login_limiter.reset()
    monkeypatch.setenv("LH_KERBEROS_ADDRESS_MAX_FAILURES", "3")
    get_settings.cache_clear()
    for i in range(3):
        token = b"NTLMSSP\x00" + bytes([i])
        assert client.post("/api/auth/kerberos", headers=negotiate(token)).status_code == 401
    response = client.post("/api/auth/kerberos", headers=negotiate(b"NTLMSSP\x00x"))
    assert response.status_code == 429
    blocked = events(db, "auth.login_blocked")
    assert blocked[0].details == {"method": "kerberos", "reason": "rate_limit", "scope": "address"}
    monkeypatch.delenv("LH_KERBEROS_ADDRESS_MAX_FAILURES")
    get_settings.cache_clear()


# ------------------------------------------------------------------ mit echten Tickets


def test_windows_login_creates_account_without_roles(windows, client, db, ad):
    """Erste Windows-Anmeldung: Konto aus dem AD ohne Rollen, Anmeldeart im Audit (TA-SSO21)."""
    response = client.post("/api/auth/kerberos", headers=negotiate(windows.ticket("mmeyer")))
    assert response.status_code == 200, response.text
    me = response.json()
    assert me["username"] == "mmeyer" and me["display_name"] == "Monika Meyer"
    assert me["auth_source"] == "ldap" and me["roles"] == [] and me["mfa_required"] is False
    user = db.execute(select(User).where(User.username == "mmeyer")).scalar_one()
    assert user.auth_source == AuthSource.LDAP and user.directory_id == ad.people["mmeyer"].guid
    login = events(db, "auth.login")
    assert [(e.actor_id, e.details) for e in login] == [(user.id, {"method": "kerberos"})]
    created = events(db, "user.created_from_directory")
    assert created[0].details == {"trigger": "windows_login"}
    # Sitzung funktioniert wie nach der Passwortanmeldung
    client.headers["X-CSRF-Token"] = me["csrf_token"]
    assert client.get("/api/auth/me").json()["username"] == "mmeyer"
    # Nur der Hash des Tickets ist gespeichert
    stored = db.execute(select(KerberosReplay)).scalars().all()
    assert len(stored) == 1 and len(stored[0].token_hash) == 64


def test_plain_kerberos_token_also_works(windows, client, db):
    token = windows.ticket("tschulz", spnego=False)
    assert client.post("/api/auth/kerberos", headers=negotiate(token)).status_code == 200


def test_ticket_only_once(windows, client, make_client, db):
    """Wiederverwendetes Ticket wird abgewiesen (TA-SSO22)."""
    token = windows.ticket("mmeyer")
    assert client.post("/api/auth/kerberos", headers=negotiate(token)).status_code == 200
    again = make_client().post("/api/auth/kerberos", headers=negotiate(token))
    assert again.status_code == 401
    assert events(db, "auth.login_failed")[-1].details == {
        "method": "kerberos",
        "reason": "replayed_ticket",
    }


def test_foreign_realm_rejected(windows, client, db):
    configure(db, realm="ANDERE.TEST")
    response = client.post("/api/auth/kerberos", headers=negotiate(windows.ticket("anna")))
    assert response.status_code == 401
    assert events(db, "auth.login_failed")[-1].details["reason"] == "foreign_realm"


def test_not_in_group_and_blocked_account(windows, client, make_client, db, ad):
    """Gleiche Regeln wie bei der Anmeldung mit AD-Passwort (TA-SSO21)."""
    response = client.post("/api/auth/kerberos", headers=negotiate(windows.ticket("extern")))
    assert response.status_code == 401
    assert events(db, "auth.login_failed")[-1].details["reason"] == "not_in_group"
    assert db.execute(select(User).where(User.username == "extern")).first() is None

    assert (
        make_client()
        .post("/api/auth/kerberos", headers=negotiate(windows.ticket("anna")))
        .status_code
        == 200
    )
    user = db.execute(select(User).where(User.username == "anna")).scalar_one()
    user.is_active = False
    db.commit()
    response = make_client().post("/api/auth/kerberos", headers=negotiate(windows.ticket("anna")))
    assert response.status_code == 401
    failed = events(db, "auth.login_failed")[-1]
    assert failed.details["reason"] == "account_blocked" and failed.entity_id == str(user.id)


def test_rate_limit_per_person(windows, client, make_client, db, ad):
    """0.5.4: Fehlversuche eines Benutzers sperren nur ihn – nicht die anderen Benutzer am
    selben Terminalserver (gleiche Adresse)."""
    limit = get_settings().login_max_failures
    for _ in range(limit):
        response = client.post("/api/auth/kerberos", headers=negotiate(windows.ticket("extern")))
        assert response.status_code == 401
    response = client.post("/api/auth/kerberos", headers=negotiate(windows.ticket("extern")))
    assert response.status_code == 429
    blocked = events(db, "auth.login_blocked")
    assert [e.details["scope"] for e in blocked] == ["user"]
    assert all("extern" not in str(e.details) for e in blocked)
    # Andere Person, gleiche Adresse: Anmeldung klappt
    other = make_client().post("/api/auth/kerberos", headers=negotiate(windows.ticket("mmeyer")))
    assert other.status_code == 200, other.text


def test_success_resets_person_counter(windows, client, make_client, db, ad):
    limit = get_settings().login_max_failures
    configure(db, realm="ANDERE.TEST")
    for _ in range(limit - 1):
        response = client.post("/api/auth/kerberos", headers=negotiate(windows.ticket("anna")))
        assert response.status_code == 401
    configure(db)
    ok = make_client().post("/api/auth/kerberos", headers=negotiate(windows.ticket("anna")))
    assert ok.status_code == 200
    configure(db, realm="ANDERE.TEST")
    for _ in range(limit - 1):
        response = client.post("/api/auth/kerberos", headers=negotiate(windows.ticket("anna")))
        assert response.status_code == 401
    assert events(db, "auth.login_blocked") == []


def test_invalid_ticket_logs_cause_only(windows, client, db, monkeypatch, tmp_path):
    """0.5.4: Bei unlesbarem Ticket steht ein Kürzel der Ursache im Protokoll – kein Fehlertext
    der Bibliothek und kein Inhalt des Tickets (SEC-003)."""
    wrong = tmp_path / "falsch.keytab"
    wrong.write_bytes(keytab_bytes((KDC.SERVICE, 7, 17)))
    monkeypatch.setenv("LH_KERBEROS_KEYTAB", str(wrong))
    get_settings.cache_clear()
    response = client.post("/api/auth/kerberos", headers=negotiate(windows.ticket("mmeyer")))
    assert response.status_code == 401
    details = events(db, "auth.login_failed")[-1].details
    assert details["reason"] == "invalid_ticket"
    assert details["cause"] in K.CAUSE_TEXT and details["cause"] != "other"
    assert set(details) == {"method", "reason", "cause"}
    assert "mmeyer" not in str(details)


@pytest.mark.parametrize(
    ("text", "cause"),
    [
        ("Clock skew too great", "clock_skew"),
        ("Key version number for principal in key table is incorrect", "wrong_kvno"),
        (
            "Request ticket server HTTP/x@Y kvno 4 not found in keytab; keytab is out of date",
            "wrong_kvno",
        ),
        (
            "Request ticket server HTTP/x@Y not found in keytab (ticket kvno 4)",
            "no_matching_key",
        ),
        (
            "Request ticket server HTTP/x@Y kvno 4 found in keytab but not with enctype rc4-hmac",
            "wrong_enctype",
        ),
        ("Decrypt integrity check failed", "wrong_key"),
        ("Preauthentication failed", "wrong_key"),
        ("Cannot contact any KDC for realm 'X'", "kdc_unreachable"),
        ("Etwas ganz anderes", "other"),
    ],
)
def test_cause_of(text, cause):
    assert K.cause_of(RuntimeError(text)) == cause


def test_self_test_ok_and_wrong_keytab(windows, monkeypatch, tmp_path, capsys):
    """0.5.4: python -m app.cli kerberos-test holt mit der Keytab ein Ticket und prüft es."""
    from app import cli

    kdc_addr = f"127.0.0.1:{windows.port}"
    assert cli.main(["kerberos-test", "--kdc", kdc_addr]) == 0
    out = capsys.readouterr().out
    assert "Ticket vom Domänencontroller erhalten" in out and "Ergebnis: in Ordnung" in out
    assert "FEHLER" not in out

    wrong = tmp_path / "falsch.keytab"
    wrong.write_bytes(keytab_bytes((KDC.SERVICE, 7, 17)))
    monkeypatch.setenv("LH_KERBEROS_KEYTAB", str(wrong))
    get_settings.cache_clear()
    assert cli.main(["kerberos-test", "--kdc", kdc_addr]) == 1
    out = capsys.readouterr().out
    assert "Kein Ticket vom Domänencontroller" in out and "nicht in Ordnung" in out
    # Konfiguration und Zwischenspeicher sind wieder weg, Umgebung unverändert
    assert os.environ["KRB5_CONFIG"] == windows.env["KRB5_CONFIG"]
    assert not list(tmp_path.glob("vamireo-krb5-*"))


def test_self_test_without_keytab(keytab, capsys):
    from app import cli

    assert cli.main(["kerberos-test", "--kdc", "127.0.0.1:1"]) == 1
    assert "Keine Keytab" in capsys.readouterr().out


def test_directory_down_and_local_conflict(windows, client, db, ad):
    ad.down = True
    response = client.post("/api/auth/kerberos", headers=negotiate(windows.ticket("mmeyer")))
    assert response.status_code == 503
    ad.down = False
    f.user(db, "tschulz", Role.ERP_STOREKEEPER)  # lokales Konto mit gleichem Namen
    response = client.post("/api/auth/kerberos", headers=negotiate(windows.ticket("tschulz")))
    assert response.status_code == 409 and "umzustellen" in response.json()["detail"]


def test_no_sys_rights_via_windows_login(windows, client, db, ad):
    """AD-Konten mit Sys-Rolle erhalten über die Windows-Anmeldung keine Sys-Rechte (TA-SSO23)."""
    client.post("/api/auth/kerberos", headers=negotiate(windows.ticket("mmeyer")))
    user = db.execute(select(User).where(User.username == "mmeyer")).scalar_one()
    db.add(UserRole(user_id=user.id, role=Role.SYSTEM_ADMIN.value))
    db.commit()
    me = client.post("/api/auth/kerberos", headers=negotiate(windows.ticket("mmeyer"))).json()
    assert Role.SYSTEM_ADMIN.value not in me["roles"]
    client.headers["X-CSRF-Token"] = me["csrf_token"]
    assert client.get("/api/admin/users").status_code == 403


def test_password_login_logs_method(client, db):
    f.user(db, "pflege", Role.ERP_STOREKEEPER)
    f.login(client, "pflege")
    assert events(db, "auth.login")[-1].details == {"method": "password"}


# ------------------------------------------------------------------ Einrichtung in Sys


def test_admin_settings(client, db, keytab, ad):
    """Nur die Verzeichnisadministration richtet ein; Keytab ohne Schlüssel (TA-SSO24)."""
    keytab.write_bytes(keytab_bytes(("HTTP/doku.test@VAMIREO.TEST", 4, 18)))
    f.user(db, "verzeichnis", Role.DIRECTORY_ADMIN)
    f.login(client, "verzeichnis")
    shown = client.get("/api/admin/kerberos").json()
    assert shown["enabled"] is False and shown["active"] is False and shown["version"] == 0
    assert shown["keytab_entries"] == [
        {
            "principal": "HTTP/doku.test@VAMIREO.TEST",
            "kvno": 4,
            "enctype": "aes256-cts-hmac-sha1-96",
            "strong": True,
        }
    ]
    assert any("Realm" in p for p in shown["problems"])

    body = {"enabled": True, "realm": "", "auto_login": True, "version": 0}
    assert client.put("/api/admin/kerberos", json=body).status_code == 422
    body["realm"] = "vamireo test!"
    assert client.put("/api/admin/kerberos", json=body).status_code == 422
    body["realm"] = "vamireo.test"
    saved = client.put("/api/admin/kerberos", json=body).json()
    assert saved["realm"] == "VAMIREO.TEST" and saved["active"] is True and saved["version"] == 1
    assert saved["problems"] == []
    # veralteter Stand
    assert client.put("/api/admin/kerberos", json=body).status_code == 409
    event = events(db, "config.kerberos.updated")[0]
    assert event.details == {"changed": ["enabled", "realm"], "enabled": True}
    assert client.get("/api/auth/kerberos").json() == {"available": True, "auto_login": True}


def test_admin_settings_forbidden_for_others(client, make_client, db):
    f.user(db, "system", Role.SYSTEM_ADMIN)
    f.login(client, "system")
    assert client.get("/api/admin/kerberos").status_code == 403
    body = {"enabled": False, "realm": "", "auto_login": True, "version": 0}
    assert client.put("/api/admin/kerberos", json=body).status_code == 403
    other = make_client()
    f.user(db, "pflege", Role.ERP_STOREKEEPER)
    f.login(other, "pflege")
    assert other.get("/api/admin/kerberos").status_code == 403


def test_installation_describes_kerberos_setup():
    """HL-506: SPN, nur lesbar eingebundene Keytab und A-Record stehen in der Anleitung."""
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    with open(os.path.join(root, "docs", "INSTALLATION.md"), encoding="utf-8") as fh:
        text = fh.read()
    section = text[text.index("Windows-Anmeldung über Kerberos einrichten") :]
    assert "setspn -S HTTP/<ADRESSE> <DIENSTKONTO>" in section
    # 0.5.4: Platzhalter erklärt, Neu-Erzeugen nach Keytab-Tausch, Selbsttest, Rolle
    assert "Nie wörtlich übernehmen" in section and "%USERDNSDOMAIN%" in section
    assert "--force-recreate api worker" in section and "nach **jedem** Tausch" in section
    assert "python -m app.cli kerberos-test" in section and "Verzeichnisadministration" in section
    assert "no_matching_key" in section and "je Person" in section
    assert "/crypto AES256-SHA1" in section
    assert "secrets/kerberos.keytab" in section and "nur lesbar" in section
    assert "A-Record" in section and "kein CNAME" in section
    with open(os.path.join(root, "compose.yaml"), encoding="utf-8") as fh:
        compose = fh.read()
    assert "target: kerberos.keytab" in compose
