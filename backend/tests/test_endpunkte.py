"""Default deny für jeden Endpunkt (HL-411, TA-T02, AUTH-001, AUTH-010).

Die Liste der Endpunkte kommt aus der laufenden Anwendung (OpenAPI-Schema). Ein neuer Endpunkt
ist damit automatisch geprüft: Ohne Anmeldung muss er 401 liefern, für ein angemeldetes Konto ohne
Rolle 403 – es sei denn, er steht ausdrücklich in einer der beiden Ausnahmelisten unten.
Objektbezogene Rechte (z. B. nur sichtbare Lager) prüfen die fachlichen Tests je Bereich.
"""

import re
import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.models import Role
from tests import factories as f

#: Ohne Anmeldung erreichbar – jeweils mit Begründung
PUBLIC = {
    ("GET", "/api/health"),  # Betrieb: Lebenszeichen ohne Inhalte
    ("GET", "/api/health/ready"),  # Betrieb: Datenbank erreichbar
    ("POST", "/api/auth/login"),  # Anmeldung selbst
    # Windows-Anmeldung (HL-403): Kerberos-Ticket statt Passwort; 404, solange nicht eingerichtet
    ("POST", "/api/auth/kerberos"),
    ("GET", "/api/auth/kerberos"),  # nur „verfügbar ja/nein“ für die Anmeldeseite
    ("GET", "/api/public/imprint"),  # Impressum (vor der Anmeldung sichtbar)
    ("GET", "/api/public/privacy"),  # Datenschutzhinweise (vor der Anmeldung sichtbar)
}

#: Für jedes angemeldete Konto, auch ohne Rolle – nur eigene Daten bzw. Anmeldung
ANY_USER = {
    ("POST", "/api/auth/logout"),
    ("GET", "/api/auth/me"),
    ("POST", "/api/auth/mfa/setup"),
    ("POST", "/api/auth/mfa/activate"),
    ("POST", "/api/auth/mfa/verify"),
    ("POST", "/api/auth/mfa/recovery-codes"),
    ("POST", "/api/auth/mfa/disable"),
    ("GET", "/api/me/profile"),
    ("PATCH", "/api/me/profile"),
    ("POST", "/api/me/password"),
    ("GET", "/api/me/avatar"),
    ("PUT", "/api/me/avatar"),
    ("DELETE", "/api/me/avatar"),
    ("GET", "/api/settings/apps"),  # Links zu VAMIREO-Anwendungen (HL-405)
    ("GET", "/api/info"),  # Software-Info
}

#: Bereiche, die der Systemadministration vorbehalten sind (HL-402); alles andere ist fachlich
SYS_PREFIXES = (
    "/api/admin/users",
    "/api/admin/organization",
    "/api/admin/directory",
    "/api/admin/kerberos",
    "/api/admin/mail",
    "/api/admin/permissions",
    "/api/admin/settings",
    "/api/admin/audit",
)


def _endpoints() -> list[tuple[str, str]]:
    schema = create_app().openapi()
    return sorted(
        (method.upper(), path)
        for path, operations in schema["paths"].items()
        for method in operations
    )


ENDPOINTS = _endpoints()


def _url(path: str) -> str:
    """Pfadparameter mit gültigen, aber unbekannten Werten füllen."""
    return re.sub(r"\{[^}]+\}", lambda m: str(uuid.uuid4()) if "id" in m.group() else "x", path)


def _protected() -> list[tuple[str, str]]:
    return [e for e in ENDPOINTS if e not in PUBLIC]


def test_endpoint_list_is_complete_and_exception_lists_are_current():
    assert len(ENDPOINTS) > 150
    # Jede Ausnahme muss es noch geben – sonst ist die Liste veraltet
    assert set(ENDPOINTS) >= PUBLIC, PUBLIC - set(ENDPOINTS)
    assert set(ENDPOINTS) >= ANY_USER, ANY_USER - set(ENDPOINTS)
    assert not PUBLIC & ANY_USER


@pytest.mark.parametrize(("method", "path"), _protected(), ids=lambda v: v)
def test_without_login_every_endpoint_is_rejected(client: TestClient, method, path):
    response = client.request(method, _url(path))
    assert response.status_code == 401, response.text


def test_account_without_role_gets_403_everywhere_except_own_data(db, client: TestClient):
    f.user(db, "ohne.rolle")
    f.login(client, "ohne.rolle", mfa=False)
    wrong = {}
    for method, path in _protected():
        if (method, path) in ANY_USER or (method, path) == ("POST", "/api/auth/logout"):
            continue
        code = client.request(method, _url(path)).status_code
        if code != 403:
            wrong[f"{method} {path}"] = code
    assert not wrong, wrong


def test_any_user_endpoints_work_without_role(db, client: TestClient):
    f.user(db, "ohne.rolle")
    f.login(client, "ohne.rolle", mfa=False)
    for path in ("/api/auth/me", "/api/me/profile", "/api/settings/apps", "/api/info"):
        assert client.get(path).status_code == 200, path


def test_system_admin_has_no_business_rights(db, client: TestClient):
    """TA-T02 „Admin ohne fachliche Rechte“: außerhalb von Sys überall 403."""
    f.user(db, "nur.sys", Role.SYSTEM_ADMIN)
    f.login(client, "nur.sys")
    wrong = {}
    for method, path in _protected():
        if (method, path) in ANY_USER or path.startswith(SYS_PREFIXES):
            continue
        code = client.request(method, _url(path)).status_code
        if code != 403:
            wrong[f"{method} {path}"] = code
    assert not wrong, wrong


def test_business_role_gets_403_in_sys(db, client: TestClient):
    """Gegenprobe: Eine fachliche Leitung erreicht keinen Sys-Bereich."""
    f.user(db, "leitung", Role.ERP_LEAD)
    f.login(client, "leitung")
    wrong = {}
    for method, path in _protected():
        if not path.startswith(SYS_PREFIXES):
            continue
        code = client.request(method, _url(path)).status_code
        if code != 403:
            wrong[f"{method} {path}"] = code
    assert not wrong, wrong


def test_erp_needs_an_erp_role(db, client: TestClient, make_client):
    """Der ERP-Bereich nur mit ERP-Rolle; mit Rolle „Lager“ ist er lesbar."""
    f.user(db, "ohne.rolle")
    f.login(client, "ohne.rolle", mfa=False)
    assert client.get("/api/erp/v1/items").status_code == 403
    staff = make_client()
    f.user(db, "lager", Role.ERP_STOREKEEPER)
    f.login(staff, "lager")
    assert staff.get("/api/erp/v1/items").status_code == 200
