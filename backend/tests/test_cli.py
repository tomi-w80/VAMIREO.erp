from app import cli
from app.core.config import Settings
from app.models import Role
from tests import factories as f


def test_seed_demo_refused_in_production(monkeypatch):
    prod = Settings(
        environment="production",
        secret_key="Xk3v9QzP2mL7tR8wY4nB6cJ1hF5dG0sA",
        cookie_secure=True,
        malware_scan="clamav",
    )
    monkeypatch.setattr(cli, "get_settings", lambda: prod)
    assert cli.main(["seed-demo"]) == 1


def test_seed_demo_permissions(client, make_client):
    assert cli.main(["seed-demo"]) == 0
    assert cli.main(["seed-demo"]) == 0  # zweimal ausführen ist harmlos

    for username in ("erik.erp", "leo.leitung", "lisa.lager", "sven.verkauf", "rita.revision"):
        http = make_client()
        f.login(http, username, cli.DEMO_PASSWORD)
        assert http.get("/api/erp/v1/items").status_code == 200, username
    lisa = make_client()
    f.login(lisa, "lisa.lager", cli.DEMO_PASSWORD)
    assert lisa.post("/api/admin/departments", json={"name": "X"}).status_code == 403
    # Getrennte Konten (HL-402): die Systemadministration hat keinen ERP-Zugang
    admin = make_client()
    f.login(admin, "demo.admin", cli.DEMO_PASSWORD)
    me = admin.get("/api/auth/me").json()
    assert me["roles"] == ["system_admin"] and me["mfa_enabled"]
    assert admin.get("/api/erp/v1/items").status_code == 403


def _created_password(capsys) -> str:
    out = capsys.readouterr().out
    line = next(x for x in out.splitlines() if x.startswith("Startpasswort"))
    return line.rsplit(" ", 1)[1]


def test_create_admin(client, capsys):
    """TA-P04: Startpasswort nur einmal angezeigt; Passwortwechsel und Zwei-Faktor erzwungen."""
    assert cli.main(["create-admin", "Chef", "--name", "Chef Admin"]) == 0
    password = _created_password(capsys)
    assert cli.main(["create-admin", "chef"]) == 1  # existiert schon
    response = client.post("/api/auth/login", json={"username": "chef", "password": password})
    me = response.json()
    assert me["roles"] == ["system_admin"]  # keine fachliche Rolle mehr (HL-402)
    assert me["must_change_password"] and me["mfa"] == "setup" and me["mfa_required"]
    client.headers["X-CSRF-Token"] = me["csrf_token"]
    # Erst Passwort, dann Zwei-Faktor – vorher nichts anderes
    assert client.get("/api/admin/users").status_code == 403
    assert client.post("/api/auth/mfa/setup").status_code == 403
    changed = client.post(
        "/api/me/password",
        json={"current_password": password, "new_password": "Neues-Admin-Kennwort-42"},
    )
    assert changed.status_code == 204
    blocked = client.get("/api/admin/users")
    assert blocked.status_code == 403 and blocked.headers["X-MFA-Required"] == "setup"
    f.complete_mfa_setup(client, "chef")
    assert client.get("/api/admin/users").status_code == 200


def test_create_admin_rejects_invalid_username():
    assert cli.main(["create-admin", "x"]) == 1
    assert cli.main(["create-admin", "ä-admin"]) == 1


def test_start_password_follows_policy():
    from app.core import password_policy

    for _ in range(20):
        assert password_policy.violations(cli._start_password()) == []


def test_grant_directory_admin(client, db, capsys):
    """AUTH-006: die erste Verzeichnisadministration wird auf dem Server vergeben."""
    assert cli.main(["create-admin", "chef"]) == 0
    password = _created_password(capsys)
    assert cli.main(["grant-directory-admin", "Chef"]) == 0
    assert cli.main(["grant-directory-admin", "chef"]) == 0  # zweimal ist harmlos
    assert cli.main(["grant-directory-admin", "unbekannt"]) == 1
    # Nie an ein Konto mit fachlicher Rolle (HL-402)
    f.user(db, "anna", Role.ERP_STOREKEEPER)
    assert cli.main(["grant-directory-admin", "anna"]) == 1
    response = client.post("/api/auth/login", json={"username": "chef", "password": password})
    assert "directory_admin" in response.json()["roles"]


def test_reset_2fa(client, db):
    """TA-P05: Notfallweg auf dem Server."""
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.login(client, "sys")
    assert client.get("/api/auth/me").json()["mfa_enabled"]
    assert cli.main(["reset-2fa", "sys"]) == 0
    assert cli.main(["reset-2fa", "unbekannt"]) == 1
    assert client.get("/api/auth/me").status_code == 401  # Sitzungen beendet
    me = client.post("/api/auth/login", json={"username": "sys", "password": f.PASSWORD}).json()
    assert me["mfa"] == "setup" and not me["mfa_enabled"]
