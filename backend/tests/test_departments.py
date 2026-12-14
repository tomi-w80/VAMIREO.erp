"""Fachbereiche als zentrale Stammdaten und Auswahl am ERP-Standort (Nr. 78)."""

import pytest

from app.models import Role
from tests import factories as f

SITES = "/api/erp/v1/sites"


@pytest.fixture
def erik(client, db):
    f.user(db, "erik", Role.ERP_ADMIN)
    f.login(client, "erik")
    return client


def test_create_list_rename_and_deactivate(erik):
    created = erik.post("/api/admin/departments", json={"name": "Rösterei"})
    assert created.status_code == 201
    dep = created.json()
    assert dep["is_active"] and dep["site_count"] == 0
    assert erik.post("/api/admin/departments", json={"name": "Rösterei"}).status_code == 409

    renamed = erik.patch(f"/api/admin/departments/{dep['id']}", json={"name": "Kaffeerösterei"})
    assert renamed.json()["name"] == "Kaffeerösterei"
    off = erik.post(f"/api/admin/departments/{dep['id']}/deactivate").json()
    assert off["is_active"] is False
    assert [d["name"] for d in erik.get("/api/admin/departments").json()] == ["Kaffeerösterei"]


def test_sites_count_per_department(erik, db):
    """Standorte verweisen auf einen Fachbereich; die Liste zählt sie."""
    werkstatt = f.department(db, "Werkstatt")
    f.department(db, "Verpackung")
    site = erik.post(SITES, json={"name": "Hauptwerk", "department_id": str(werkstatt.id)})
    assert site.status_code == 201, site.text
    assert site.json()["department"] == "Werkstatt"
    counted = {d["name"]: d["site_count"] for d in erik.get("/api/admin/departments").json()}
    assert counted == {"Verpackung": 0, "Werkstatt": 1}
    unknown = "00000000-0000-0000-0000-000000000001"
    assert erik.post(SITES, json={"name": "X", "department_id": unknown}).status_code == 404


def test_departments_need_erp_right(client, db, make_client):
    """Systemadministration hat keine fachlichen Rechte (HL-402); Lager sieht nur die Liste."""
    f.user(db, "sys", Role.SYSTEM_ADMIN)
    f.login(client, "sys")
    assert client.get("/api/admin/departments").status_code == 403
    assert client.post("/api/admin/departments", json={"name": "X"}).status_code == 403
    f.user(db, "lisa", Role.ERP_STOREKEEPER)
    lisa = make_client()
    f.login(lisa, "lisa")
    assert lisa.post("/api/admin/departments", json={"name": "X"}).status_code == 403
