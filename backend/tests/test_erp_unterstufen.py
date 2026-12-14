# ruff: noqa: F811 – Fixtures werden aus anderen Testmodulen übernommen
"""VAMIREO.erp 0.32.0: Fertigungsauftrag als PDF und verknüpfte Unterstufen.

Zwei Stufen wie in der Rösterei: Stufe 1 Röstkaffee RK-100 aus Rohkaffee (test_erp_fertigung),
Stufe 2 Kaffee 250 g KT-250 (Fertigungsteil, Stück) aus 0,25 kg Röstkaffee und 1 Beutel.
Nur synthetische Daten.
"""

import pytest
from sqlalchemy import select

from app.erp.models import ErpUnit
from tests.test_erp_buchungen import API, lager  # noqa: F401
from tests.test_erp_chargen import DAY, batch, patch_item
from tests.test_erp_fertigung import FA, comp, fertigung, report  # noqa: F401
from tests.test_erp_stuecklisten import pdf_text


@pytest.fixture
def stufen(fertigung, db):
    leo = fertigung["http"]["leo"]
    stk = db.execute(select(ErpUnit).where(ErpUnit.code == "Stk")).scalar_one()
    end = leo.post(
        f"{API}/items",
        json={
            "item_number": "KT-250",
            "name1": "Kaffee 250 g",
            "item_type": "manufactured",
            "unit_id": str(stk.id),
        },
    ).json()
    bom = leo.post(
        f"{API}/boms",
        json={
            "item_id": end["id"],
            "base_quantity": "1",
            "lines": [
                {"component_id": fertigung["head"]["id"], "quantity": "0.25"},
                {"component_id": fertigung["beutel"]["id"], "quantity": "1"},
            ],
        },
    ).json()
    assert leo.post(f"{API}/boms/{bom['id']}/release").status_code == 200
    return {**fertigung, "end": end}


def end_order(d, quantity="100"):
    response = d["http"]["leo"].post(
        FA,
        json={
            "item_id": d["end"]["id"],
            "quantity": quantity,
            "target_bin_id": d["target"],
            "start_date": "2026-12-10",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_unterstufen_anlegen_und_verknuepfen(stufen):
    d = stufen
    leo = d["http"]["leo"]
    patch_item(leo, d["head"], min_lot="30")
    order = end_order(d)
    assert order["can_create_children"] is True
    # Lager darf keine Unterstufen anlegen
    path = f"{FA}/{order['id']}/children"
    assert d["http"]["lisa"].post(path, json={"version": order["version"]}).status_code == 403
    created = leo.post(path, json={"version": order["version"]})
    assert created.status_code == 200, created.text
    parent = created.json()
    assert len(parent["created_children"]) == 1
    child_link = parent["children"][0]
    # 100 × 0,25 kg = 25 kg Röstkaffee fehlen → Mindestlos 30
    assert (child_link["item_number"], child_link["quantity"]) == ("RK-100", "30")
    assert comp(parent, "RK-100")["supplied_by"][0]["order_number"] == child_link["order_number"]
    child = leo.get(f"{FA}/{child_link['id']}").json()
    assert child["status"] == "planned" and child["due_date"] == "2026-12-09"
    assert child["parent"]["order_number"] == parent["order_number"]
    assert child["origin"][0]["label"] == parent["order_number"]
    assert child["can_create_children"] is False  # Rohkaffee ist ein Einkaufsteil
    # zweimal: nichts Neues – die Unterstufe deckt den Bedarf
    again = leo.post(path, json={"version": parent["version"]})
    assert again.status_code == 200 and again.json()["created_children"] == []
    # Die Unterstufe zählt als „in Fertigung“: kein Fertigungsvorschlag für Röstkaffee
    proposals = leo.get(f"{API}/production-proposals").json()
    assert not [p for p in proposals if p["item_number"] == "RK-100"]


def test_rueckmeldung_der_unterstufe_reserviert_fuer_den_uebergeordneten_auftrag(stufen):
    d = stufen
    leo, lisa = d["http"]["leo"], d["http"]["lisa"]
    order = end_order(d)
    leo.post(f"{FA}/{order['id']}/children", json={"version": order["version"]})
    parent = leo.get(f"{FA}/{order['id']}").json()
    released = leo.post(
        f"{FA}/{order['id']}/release", json={"version": parent["version"], "allow_shortage": True}
    )
    assert released.status_code == 200, released.text
    assert comp(released.json(), "RK-100")["reserved"] == "0"
    child = leo.get(f"{FA}/{parent['children'][0]['id']}").json()
    child = leo.post(f"{FA}/{child['id']}/release", json={"version": child["version"]}).json()
    done = report(lisa, child, "25", finish=True)
    assert done.status_code == 201, done.text
    roast = done.json()["reports"][0]
    after = leo.get(f"{FA}/{order['id']}").json()
    rk = comp(after, "RK-100")
    assert rk["reserved"] == "25"
    assert rk["reservations"][0]["batch_number"] == roast["batch_number"] == f"FE-{DAY}-0001"
    # die reservierte Röstcharge lässt sich nicht anderweitig auslagern
    assert batch(lisa, roast["batch_id"])["reserved"] == "25"


def test_fertigungsauftrag_als_pdf(stufen):
    d = stufen
    h = d["http"]
    order = end_order(d)
    order = h["leo"].post(f"{FA}/{order['id']}/children", json={"version": order["version"]}).json()
    draft = h["rita"].get(f"{FA}/{order['id']}/pdf")
    assert draft.status_code == 200 and draft.headers["content-type"] == "application/pdf"
    text = pdf_text(draft.content)
    assert order["order_number"] in text and "Nicht freigegeben" in text
    assert "RK-100" in text and "aus " + order["children"][0]["order_number"] in text
    assert "Gutmenge" in text and "Unterschrift" in text
    # freigegeben: reservierte Chargen stehen auf dem Papier
    child = h["leo"].get(f"{FA}/{order['children'][0]['id']}").json()
    child = h["leo"].post(f"{FA}/{child['id']}/release", json={"version": child["version"]}).json()
    text = pdf_text(h["lisa"].get(f"{FA}/{child['id']}/pdf").content)
    assert "Nicht freigegeben" not in text
    assert child["components"][0]["reservations"][0]["batch_number"] in text
    assert "Neue Charge" in text
    # Default deny und Storno
    assert h["anna"].get(f"{FA}/{child['id']}/pdf").status_code == 403
    other = end_order(d, "1")
    h["leo"].post(f"{FA}/{other['id']}/cancel", json={"version": other["version"], "reason": "x"})
    assert h["leo"].get(f"{FA}/{other['id']}/pdf").status_code == 409


def test_auftrag_zur_nummer_aus_qr_code(stufen):
    d = stufen
    order = end_order(d)
    leo = d["http"]["leo"]
    found = leo.get(
        f"{FA}/by-number", params={"number": f"https://vamireo.example/?fa={order['order_number']}"}
    )
    assert found.status_code == 200 and found.json()["id"] == order["id"]
    assert leo.get(f"{FA}/by-number", params={"number": "FA-1999-99999"}).status_code == 404
    assert (
        d["http"]["anna"]
        .get(f"{FA}/by-number", params={"number": order["order_number"]})
        .status_code
        == 403
    )
