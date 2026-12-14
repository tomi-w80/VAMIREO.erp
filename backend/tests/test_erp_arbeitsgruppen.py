# ruff: noqa: F811 – Fixtures werden aus anderen Testmodulen übernommen
"""VAMIREO.erp 0.36.0: Arbeitsgruppen mit Kostenstelle und Material-/Lohnanteil (Nr. 65).

Arbeitsgruppen pflegt die ERP-Administration; sie hängen am Artikel und werden im
Fertigungsauftrag vorgeschlagen (bis zur Freigabe änderbar). Verkaufspreise tragen Material- und
Lohnanteil in % und absolut (Ausweis nach § 223 SGB IX). Nur synthetische Daten.
"""

from datetime import date

import pytest
from sqlalchemy import select

from app.models import AuditEvent, Role
from tests import factories as f
from tests.test_erp_buchungen import API, book, lager  # noqa: F401
from tests.test_erp_chargen import patch_item
from tests.test_erp_fertigung import FA, fertigung, new_order  # noqa: F401
from tests.test_erp_stuecklisten import pdf_text

WG = f"{API}/work-groups"
TODAY = date.today().isoformat()


@pytest.fixture
def gruppen(fertigung, db, make_client):
    h = dict(fertigung["http"])
    f.user(db, "sven", Role.ERP_SALES)
    h["sven"] = make_client()
    f.login(h["sven"], "sven")
    erik = h["erik"]
    roest = erik.post(WG, json={"name": "Rösterei", "cost_center": "0815"})
    assert roest.status_code == 201, roest.text
    pack = erik.post(WG, json={"name": "Verpackung"})
    assert pack.status_code == 201, pack.text
    return {**fertigung, "http": h, "roest": roest.json(), "pack": pack.json()}


def test_work_groups_only_erp_admin_manages(gruppen, db):
    h = gruppen["http"]
    roest = gruppen["roest"]
    # Kostenstelle ist Text: führende Nullen bleiben
    assert roest["cost_center"] == "0815"
    assert roest["is_active"] is True
    for name in ("leo", "lisa", "sven", "rita"):
        assert h[name].post(WG, json={"name": f"Gruppe {name}"}).status_code == 403, name
        assert h[name].put(f"{WG}/{roest['id']}", json={"name": "X"}).status_code == 403, name
        assert h[name].delete(f"{WG}/{gruppen['pack']['id']}").status_code == 403, name
    # Lesen: wer Artikel oder Fertigungsaufträge sieht; nicht die Betreuung
    for name in ("leo", "lisa", "sven", "rita"):
        names = {g["name"] for g in h[name].get(WG).json()}
        assert names == {"Rösterei", "Verpackung"}, name
    assert h["anna"].get(WG).status_code == 403
    assert h["anna"].post(WG, json={"name": "X"}).status_code == 403

    erik = h["erik"]
    assert erik.post(WG, json={"name": "Rösterei"}).status_code == 409
    for bad in ("=SUMME(1)", "a b", "x" * 21):
        assert erik.post(WG, json={"name": "Neu", "cost_center": bad}).status_code == 422, bad
    changed = erik.put(
        f"{WG}/{roest['id']}",
        json={"name": "Rösterei Nord", "cost_center": "00420", "is_active": True},
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["cost_center"] == "00420"
    actions = set(db.execute(select(AuditEvent.action)).scalars())
    assert {"erp.work_group.created", "erp.work_group.updated"} <= actions


def test_item_group_suggested_in_production_order_until_release(gruppen):
    h, head = gruppen["http"], gruppen["head"]
    leo, erik = h["leo"], h["erik"]
    roest, pack = gruppen["roest"], gruppen["pack"]
    item = patch_item(leo, head, work_group_id=roest["id"])
    assert item.status_code == 200, item.text
    item = item.json()
    assert item["work_group"] == "Rösterei (Kostenstelle 0815)"

    order = new_order(gruppen)
    assert order.status_code == 201, order.text
    order = order.json()
    assert order["work_group_id"] == roest["id"]  # Vorschlag aus dem Artikel
    assert order["work_group"] == "Rösterei (Kostenstelle 0815)"

    # vor der Freigabe änderbar (Auswahlliste)
    body = {
        "version": order["version"],
        "quantity": order["quantity"],
        "target_bin_id": order["target_bin_id"],
        "work_group_id": pack["id"],
    }
    changed = leo.put(f"{FA}/{order['id']}", json=body)
    assert changed.status_code == 200, changed.text
    order = changed.json()
    assert order["work_group_id"] == pack["id"]
    listed = leo.get(FA).json()["orders"]
    assert [o["work_group"] for o in listed if o["id"] == order["id"]] == ["Verpackung"]
    # ohne Feld bleibt die Gruppe unverändert
    body = {k: v for k, v in body.items() if k != "work_group_id"}
    body["version"] = order["version"]
    kept = leo.put(f"{FA}/{order['id']}", json=body)
    assert kept.status_code == 200, kept.text
    assert kept.json()["work_group_id"] == pack["id"]
    order = kept.json()
    # die Gruppe steht auf dem Arbeitspapier
    pdf = leo.get(f"{FA}/{order['id']}/pdf")
    assert pdf.status_code == 200
    assert "Arbeitsgruppe" in pdf_text(pdf.content)
    assert "Verpackung" in pdf_text(pdf.content)

    released = leo.post(
        f"{FA}/{order['id']}/release",
        json={"version": order["version"], "allow_shortage": True},
    )
    assert released.status_code == 200, released.text
    order = released.json()
    after = leo.put(
        f"{FA}/{order['id']}",
        json={
            "version": order["version"],
            "quantity": order["quantity"],
            "target_bin_id": order["target_bin_id"],
            "work_group_id": roest["id"],
        },
    )
    assert after.status_code == 409  # nach der Freigabe nicht mehr änderbar
    assert leo.get(f"{FA}/{order['id']}").json()["work_group_id"] == pack["id"]

    # Gruppe am Auftrag: gelöscht wird nicht, nur deaktiviert
    assert erik.delete(f"{WG}/{pack['id']}").status_code == 409
    off = erik.put(f"{WG}/{pack['id']}", json={"name": "Verpackung", "is_active": False})
    assert off.status_code == 200
    # deaktivierte Gruppe: nicht neu zuweisbar, kein Vorschlag mehr
    assert patch_item(leo, item, work_group_id=pack["id"]).status_code == 422
    explicit = new_order(gruppen, work_group_id=pack["id"])
    assert explicit.status_code == 422
    erik.put(f"{WG}/{roest['id']}", json={"name": "Rösterei", "is_active": False})
    unsuggested = new_order(gruppen)
    assert unsuggested.status_code == 201
    assert unsuggested.json()["work_group_id"] is None
    item = leo.get(f"{API}/items/{head['id']}").json()
    assert item["work_group_id"] == roest["id"]  # bleibt am Artikel trotz Deaktivierung


def test_production_order_without_group_on_request(gruppen):
    h, head = gruppen["http"], gruppen["head"]
    leo = h["leo"]
    assert patch_item(leo, head, work_group_id=gruppen["roest"]["id"]).status_code == 200
    none = new_order(gruppen, work_group_id=None)  # ausdrücklich ohne Gruppe
    assert none.status_code == 201, none.text
    assert none.json()["work_group_id"] is None
    other = new_order(gruppen, work_group_id=gruppen["pack"]["id"])  # andere Gruppe als Vorschlag
    assert other.json()["work_group_id"] == gruppen["pack"]["id"]
    # Lager darf Fertigungsaufträge nicht anlegen oder ändern – auch nicht die Gruppe
    order = other.json()
    response = h["lisa"].put(
        f"{FA}/{order['id']}",
        json={"version": order["version"], "quantity": order["quantity"], "work_group_id": None},
    )
    assert response.status_code == 403


def test_unused_work_group_can_be_deleted(gruppen):
    erik = gruppen["http"]["erik"]
    spare = erik.post(WG, json={"name": "Montage"}).json()
    assert erik.delete(f"{WG}/{spare['id']}").status_code == 204
    assert "Montage" not in {g["name"] for g in erik.get(WG).json()}
    assert erik.delete(f"{WG}/{spare['id']}").status_code == 404


def _price(http, item, **row):
    body = {"kind": "sale", "price": "5", "valid_from": TODAY, **row}
    return http.post(f"{API}/items/{item['id']}/prices", json=body)


def _row(prices, **match):
    return next(p for p in prices if all(p[k] == v for k, v in match.items()))


def test_price_shares_material_and_labor(gruppen):
    h, item = gruppen["http"], gruppen["head"]
    sven = h["sven"]
    # Lohnanteil in %: übrige Werte gerechnet, Summe = Preis
    made = _price(sven, item, share_basis="labor_percent", share_value="60")
    assert made.status_code == 201, made.text
    row = _row(made.json(), price="5")
    assert row["share_basis"] == "labor_percent"
    assert (row["labor_percent"], row["material_percent"]) == ("60", "40")
    assert (row["labor_amount"], row["material_amount"]) == ("3", "2")
    # Lohnanteil absolut
    made = _price(
        sven, item, price="4.99", min_quantity="10", share_basis="labor_amount", share_value="1.25"
    )
    row = _row(made.json(), price="4.99")
    assert (row["labor_amount"], row["material_amount"]) == ("1.25", "3.74")
    assert (row["labor_percent"], row["material_percent"]) == ("25.05", "74.95")
    # Materialanteil in % und absolut
    made = _price(
        sven, item, price="10", min_quantity="20", share_basis="material_percent", share_value="30"
    )
    row = _row(made.json(), price="10")
    assert (row["material_percent"], row["labor_percent"]) == ("30", "70")
    assert (row["material_amount"], row["labor_amount"]) == ("3", "7")
    made = _price(
        sven, item, price="8", min_quantity="30", share_basis="material_amount", share_value="2"
    )
    row = _row(made.json(), price="8")
    assert (row["material_percent"], row["labor_percent"]) == ("25", "75")
    # Preis 0 nur mit Prozentangabe
    made = _price(
        sven, item, price="0", min_quantity="40", share_basis="labor_percent", share_value="50"
    )
    assert made.status_code == 201, made.text
    assert _row(made.json(), price="0")["labor_amount"] == "0"
    # ohne Angabe: keine Anteile
    plain = _row(_price(sven, item, price="7", min_quantity="50").json(), price="7")
    assert plain["share_basis"] is None and plain["labor_percent"] is None

    # Preis ändern: die Eingabe (60 %) bleibt, Beträge folgen dem Preis
    first = _row(sven.get(f"{API}/items/{item['id']}/prices").json(), price="5")
    changed = sven.put(
        f"{API}/prices/{first['id']}",
        json={
            "kind": "sale",
            "price": "6",
            "valid_from": TODAY,
            "share_basis": "labor_percent",
            "share_value": "60",
        },
    )
    assert changed.status_code == 200, changed.text
    row = _row(changed.json(), id=first["id"])
    assert (row["labor_amount"], row["material_amount"]) == ("3.6", "2.4")
    # Anteile entfernen
    cleared = sven.put(
        f"{API}/prices/{first['id']}",
        json={"kind": "sale", "price": "6", "valid_from": TODAY},
    )
    row = _row(cleared.json(), id=first["id"])
    assert row["share_basis"] is None and row["labor_amount"] is None


def test_price_shares_rejected(gruppen):
    h, item = gruppen["http"], gruppen["head"]
    sven, leo = h["sven"], h["leo"]
    bad = [
        {"share_basis": "labor_percent", "share_value": "100.5"},
        {"share_basis": "labor_percent", "share_value": "-1"},
        {"share_basis": "labor_percent"},
        {"share_basis": "labor_amount", "share_value": "5.01"},
        {"price": "0", "share_basis": "material_amount", "share_value": "0"},
        {"share_basis": "lohn", "share_value": "1"},
        {"kind": "purchase", "share_basis": "labor_percent", "share_value": "10"},
    ]
    for row in bad:
        assert _price(leo, item, **row).status_code == 422, row
    assert sven.get(f"{API}/items/{item['id']}/prices").json() == []


def test_price_rights_with_shares(gruppen):
    """Preise pflegen: Lagerleitung, ERP-Administration und neu Auftragsbearbeitung."""
    h, item = gruppen["http"], gruppen["head"]
    share = {"share_basis": "labor_percent", "share_value": "50"}
    for i, name in enumerate(("leo", "erik", "sven"), start=1):
        response = _price(h[name], item, min_quantity=str(i), **share)
        assert response.status_code == 201, (name, response.text)
    for name in ("lisa", "rita", "anna"):
        assert _price(h[name], item, min_quantity="99", **share).status_code == 403, name
    assert len(h["sven"].get(f"{API}/items/{item['id']}/prices").json()) == 3
    # Lager sieht keine Preise
    assert h["lisa"].get(f"{API}/items/{item['id']}/prices").status_code == 403


def test_stock_untouched_by_groups(gruppen):
    """Gegenprobe: Arbeitsgruppe am Artikel ändert keine Buchungslogik."""
    h, b = gruppen["http"], gruppen["bins"]
    leo = h["leo"]
    item = patch_item(
        leo,
        gruppen["beutel"],
        work_group_id=gruppen["pack"]["id"],
    )
    assert item.status_code == 200, item.text
    assert book(leo, "initial", item.json(), b["ROH/STANDARD"], 5).status_code == 201
