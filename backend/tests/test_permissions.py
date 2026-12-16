"""Rollen und Rechte: konfigurierbare Rechte je ERP-Rolle (Entscheidung Nr. 26, AUTH-001, AUTH-009).

Die Systemadministration vergibt die Rechte (Sys-Punkt, TA-A04); sie selbst bekommt dadurch
keine fachlichen Rechte."""

import importlib.util
from pathlib import Path

import pytest

from app.models import Role
from app.permissions import BY_KEY, PERMISSIONS, default_grants, require_permission
from tests import factories as f

URL = "/api/admin/permissions"
API = "/api/erp/v1"


@pytest.fixture
def setup(db, client, make_client):
    http = {}
    for name, role in {
        "erik": Role.ERP_ADMIN,
        "lisa": Role.ERP_STOREKEEPER,
        "leo": Role.ERP_LEAD,
        "sys": Role.SYSTEM_ADMIN,
    }.items():
        f.user(db, name, role)
        http[name] = client if name == "sys" else make_client()
        f.login(http[name], name)
    return {"http": http}


def grants(http) -> dict[str, list[str]]:
    return http.get(URL).json()["grants"]


def test_only_system_admin_manages_permissions(setup):
    http = setup["http"]
    body = http["sys"].get(URL).json()
    assert [r["key"] for r in body["roles"]] == [
        "erp_storekeeper",
        "erp_lead",
        "erp_admin",
        "erp_auditor",
        "erp_sales",
    ]
    assert {p["key"] for p in body["permissions"]} == set(BY_KEY)
    assert "organization.manage" not in {p["key"] for p in body["permissions"]}  # Sys-Punkt
    for name in ("lisa", "leo", "erik"):
        assert http[name].get(URL).status_code == 403
        assert http[name].put(URL, json={"grants": {"erp_lead": []}}).status_code == 403
        assert http[name].post(f"{URL}/reset").status_code == 403


def test_defaults(setup):
    g = grants(setup["http"]["sys"])
    assert "erp.items.read" in g["erp_storekeeper"] and "erp.items.edit" not in g["erp_storekeeper"]
    assert "erp.items.edit" in g["erp_lead"] and "erp.items.edit" in g["erp_admin"]
    assert "departments.manage" in g["erp_admin"] and "departments.manage" not in g["erp_lead"]
    assert not any(k.endswith((".edit", ".manage", ".post")) for k in g["erp_auditor"])


def test_migrations_seed_same_defaults_as_code():
    """Grundmigration plus spätere Rechte-Migrationen (``NEW_GRANTS``) legen genau den Katalog
    im Code als Startwerte an."""
    versions = Path(__file__).parents[1] / "migrations" / "versions"
    seeded: set[tuple[str, str]] = set()
    for path in sorted(versions.glob("*_00*.py")):
        spec = importlib.util.spec_from_file_location(path.stem, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for name in ("DEFAULTS", "NEW_GRANTS"):
            for k, roles in getattr(module, name, {}).items():
                seeded |= {(r, k) for r in roles}
    assert seeded == default_grants()


def test_granting_and_revoking_changes_server_checks(setup):
    """Häkchen setzen/entfernen wirkt sofort serverseitig – nicht nur in der Oberfläche."""
    http = setup["http"]
    lisa, sys = http["lisa"], http["sys"]
    assert lisa.get(f"{API}/items").status_code == 200
    store = [p for p in grants(sys)["erp_storekeeper"] if p != "erp.items.read"]
    assert sys.put(URL, json={"grants": {"erp_storekeeper": store}}).status_code == 200
    assert "erp.items.read" not in lisa.get("/api/auth/me").json()["permissions"]
    assert lisa.get(f"{API}/items").status_code == 403
    assert http["leo"].get(f"{API}/items").status_code == 200
    restored = sys.put(URL, json={"grants": {"erp_storekeeper": [*store, "erp.items.read"]}})
    assert restored.status_code == 200
    assert lisa.get(f"{API}/items").status_code == 200


def test_partial_update_keeps_other_roles(setup):
    sys = setup["http"]["sys"]
    before = grants(sys)
    sys.put(URL, json={"grants": {"erp_lead": [*before["erp_lead"], "departments.manage"]}})
    after = grants(sys)
    assert after["erp_storekeeper"] == before["erp_storekeeper"]
    assert after["erp_admin"] == before["erp_admin"]
    assert "departments.manage" in after["erp_lead"]


def test_invalid_changes_rejected(setup):
    sys = setup["http"]["sys"]
    before = grants(sys)
    assert sys.put(URL, json={"grants": {"erp_lead": ["gibt.es.nicht"]}}).status_code == 422
    for role in ("system_admin", "directory_admin", "staff"):
        assert sys.put(URL, json={"grants": {role: []}}).status_code == 422, role
    assert grants(sys) == before


def test_history_and_reset(setup):
    sys = setup["http"]["sys"]
    before = grants(sys)
    extra = [*before["erp_lead"], "departments.manage"]
    sys.put(URL, json={"grants": {"erp_lead": extra}})
    sys.put(URL, json={"grants": {"erp_lead": before["erp_lead"]}})
    sys.put(URL, json={"grants": {"erp_lead": before["erp_lead"]}})  # unverändert: kein Eintrag
    history = sys.get(f"{URL}/history").json()
    assert len(history) == 2
    assert history[0]["removed"] == ["erp_lead:departments.manage"]
    assert history[1]["added"] == ["erp_lead:departments.manage"]
    assert history[1]["actor_name"]

    sys.put(URL, json={"grants": {"erp_lead": []}})
    assert grants(sys)["erp_lead"] == []
    reset = sys.post(f"{URL}/reset").json()
    assert reset["grants"] == before
    assert sys.get(f"{URL}/history").json()[0]["reset"] is True


def test_assignable_roles_are_subset_and_defaults_assignable():
    for p in PERMISSIONS:
        assert p.defaults <= p.assignable, p.key


def test_unknown_permission_in_code_fails_fast():
    with pytest.raises(ValueError):
        require_permission("tippfehler")
