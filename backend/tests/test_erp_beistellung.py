# ruff: noqa: F811 – Fixtures werden aus anderen Testmodulen übernommen
"""VAMIREO.erp 0.6.0: Beistellung für Lohnfertigung (Nr. 64).

Artikelart „Beistellung“ mit genau einem Kunden als Eigentümer, wahlweise mit oder ohne
Lagerführung; Zugang über den Buchungsgrund „Zugang Beistellung“; Verbrauch über die Stückliste
des gefertigten Artikels; verkauft wird nur der gefertigte Artikel. Nur synthetische Daten.
"""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.erp import inventory as INV
from app.erp import planning as PL
from app.erp.models import ErpItem, ErpPartner, ErpStockReason, ErpUnit
from tests.test_erp_angebote import SALES, body, new_quote, verkauf  # noqa: F401
from tests.test_erp_buchungen import API, book, get_or_create, lager, qty  # noqa: F401
from tests.test_erp_chargen import patch_item
from tests.test_erp_grundlagen import upload
from tests.test_erp_lieferschein import DL, put


@pytest.fixture
def beistellung(verkauf, db):
    """Kunde K (0815) stellt Gehäuse bei (Beistellung, lagergeführt); gefertigter Artikel A
    (300010) enthält je Stück ein Gehäuse; Lieferant L-1 ist kein Kunde."""
    h = verkauf["http"]
    leo = h["leo"]
    stk = db.execute(select(ErpUnit).where(ErpUnit.code == "Stk")).scalar_one()
    reason = get_or_create(
        db, ErpStockReason, {"name": "Zugang Beistellung"}, direction="in", is_active=True
    )
    part = leo.post(
        f"{API}/items",
        json={
            "item_number": "B-0815",
            "name1": "Gehäuse (Beistellung)",
            "item_type": "supplied",
            "owner_partner_id": verkauf["k"]["id"],
            "unit_id": str(stk.id),
        },
    )
    assert part.status_code == 201, part.text
    return {**verkauf, "part": part.json(), "stk": stk, "reason": reason.id}


def item_json(d, **extra):
    return {
        "item_number": "B-0816",
        "name1": "Deckel (Beistellung)",
        "item_type": "supplied",
        "unit_id": str(d["stk"].id),
        **extra,
    }


# ------------------------------------------------------------------ Artikel


def test_beistellung_anlegen_mit_eigentuemer(beistellung):
    part = beistellung["part"]
    assert part["item_type"] == "supplied"
    assert part["owner_partner_id"] == beistellung["k"]["id"]
    assert part["owner"] == "0815 Weltladen Musterstadt"
    assert part["stock_managed"] is True
    leo = beistellung["http"]["leo"]
    # ohne Lagerführung (Teile laufen nur durch)
    loose = leo.post(
        f"{API}/items",
        json=item_json(beistellung, owner_partner_id=beistellung["k"]["id"], stock_managed=False),
    )
    assert loose.status_code == 201, loose.text
    assert loose.json()["stock_managed"] is False


def test_beistellung_eigentuemer_pflicht_und_nur_kunde(beistellung):
    d = beistellung
    leo = d["http"]["leo"]
    missing = leo.post(f"{API}/items", json=item_json(d))
    assert missing.status_code == 422
    assert "Kunden wählen" in missing.json()["detail"]
    supplier = leo.post(f"{API}/items", json=item_json(d, owner_partner_id=d["supplier"]["id"]))
    assert supplier.status_code == 422
    assert "Kunde sein" in supplier.json()["detail"]
    # Eigentümer nur bei Beistellung: bei anderer Artikelart wird er verworfen …
    other = leo.post(
        f"{API}/items",
        json=item_json(d, item_type="manufactured", owner_partner_id=d["k"]["id"]),
    )
    assert other.status_code == 201, other.text
    assert other.json()["owner_partner_id"] is None
    # … auch beim Ändern eines anderen Artikels
    late = patch_item(leo, d["b"], owner_partner_id=d["k"]["id"])
    assert late.status_code == 200, late.text
    assert late.json()["owner_partner_id"] is None


def test_beistellung_deaktivierter_kunde_abgewiesen(beistellung, db):
    d = beistellung
    leo = d["http"]["leo"]
    partner = db.get(ErpPartner, uuid.UUID(d["p"]["id"]))
    partner.is_active = False
    db.commit()
    bad = leo.post(f"{API}/items", json=item_json(d, owner_partner_id=d["p"]["id"]))
    assert bad.status_code == 422
    assert "deaktiviert" in bad.json()["detail"]


def test_beistellung_hat_keine_preise(beistellung):
    d = beistellung
    leo = d["http"]["leo"]
    price = leo.post(
        f"{API}/items/{d['part']['id']}/prices",
        json={"kind": "sale", "price": "1.00", "valid_from": str(date.today())},
    )
    assert price.status_code == 422
    assert "keine Preise" in price.json()["detail"]
    # Artikel mit Preis kann erst nach dem Löschen der Preise Beistellung werden
    change = patch_item(
        leo,
        d["a"],
        **{"item_type": "supplied", "owner_partner_id": d["k"]["id"]},
    )
    assert change.status_code == 422
    assert "Preise löschen" in change.json()["detail"]


def test_eigentuemer_und_art_nur_ohne_bestand_aenderbar(beistellung, db):
    d = beistellung
    leo = d["http"]["leo"]
    roh = d["bins"]["ROH/STANDARD"]
    assert book(leo, "receipt", d["part"], roh, 40, reason_id=str(d["reason"])).status_code == 201
    to_p = patch_item(leo, d["part"], owner_partner_id=d["p"]["id"])
    assert to_p.status_code == 422
    assert "kein Bestand" in to_p.json()["detail"]
    to_type = patch_item(leo, d["part"], item_type="purchased")
    assert to_type.status_code == 422
    no_stock = patch_item(leo, d["part"], stock_managed=False)
    assert no_stock.status_code == 422
    assert "Lagerführung" in no_stock.json()["detail"]
    # Bezeichnung bleibt änderbar
    name = patch_item(leo, d["part"], name2="Charge Dezember")
    assert name.status_code == 200, name.text
    # ohne Bestand ist der Wechsel des Kunden möglich
    assert (
        book(leo, "issue", d["part"], roh, 40, reason_id=str(d["reasons"]["Abgabe"])).status_code
        == 201
    )
    moved = patch_item(leo, d["part"], owner_partner_id=d["p"]["id"], stock_managed=False)
    assert moved.status_code == 200, moved.text
    assert moved.json()["stock_managed"] is False
    # Wechsel auf eine andere Artikelart entfernt den Eigentümer
    plain = patch_item(leo, d["part"], item_type="purchased")
    assert plain.status_code == 200, plain.text
    assert plain.json()["owner_partner_id"] is None
    db.expire_all()
    assert db.get(ErpItem, uuid.UUID(d["part"]["id"])).owner_partner_id is None


def test_artikel_anlegen_nur_mit_recht(beistellung):
    d = beistellung
    for name in ("lisa", "rita", "sven"):
        response = d["http"][name].post(
            f"{API}/items", json=item_json(d, owner_partner_id=d["k"]["id"])
        )
        assert response.status_code == 403, name


# ------------------------------------------------------------------ Lager


def test_zugang_beistellung_buchen(beistellung, db):
    d = beistellung
    roh = d["bins"]["ROH/STANDARD"]
    done = book(
        d["http"]["lisa"],
        "receipt",
        d["part"],
        roh,
        25,
        reason_id=str(d["reason"]),
        reference="LS-K-4711",
    )
    assert done.status_code == 201, done.text
    assert done.json()["reason"] == "Zugang Beistellung"
    assert qty(db, d["part"], roh) == Decimal(25)


def test_beistellung_ohne_lagerfuehrung_nicht_buchbar(beistellung):
    d = beistellung
    leo = d["http"]["leo"]
    loose = leo.post(
        f"{API}/items",
        json=item_json(d, owner_partner_id=d["k"]["id"], stock_managed=False),
    ).json()
    bad = book(leo, "receipt", loose, d["bins"]["ROH/STANDARD"], 5, reason_id=str(d["reason"]))
    assert bad.status_code == 422


def test_beistellung_kein_einkauf_und_kein_bestellvorschlag(beistellung, db):
    d = beistellung
    leo = d["http"]["leo"]
    patch_item(leo, d["part"], min_stock="100")
    db.expire_all()
    item = db.get(ErpItem, uuid.UUID(d["part"]["id"]))
    assert item.item_type not in (*PL.BUY, *PL.MAKE)  # nie im Bestellvorschlag
    purchase = f"{API}/purchase"
    order = leo.post(f"{purchase}/orders", json={"partner_id": d["supplier"]["id"]})
    assert order.status_code == 201, order.text
    order = order.json()
    saved = leo.put(
        f"{purchase}/orders/{order['id']}",
        json={
            "version": order["version"],
            "lines": [{"item_id": d["part"]["id"], "quantity": "5", "unit_price": "1"}],
        },
    )
    assert saved.status_code == 200, saved.text
    assert any("nicht bestellt" in x for x in saved.json()["lines"][0]["problems"])
    assert saved.json()["can_release"] is False


# ------------------------------------------------------------------ Stückliste, Fertigung


def test_stueckliste_mit_beistellung_und_aufloesung(beistellung):
    d = beistellung
    leo = d["http"]["leo"]
    bom = leo.post(
        f"{API}/boms",
        json={
            "item_id": d["a"]["id"],
            "base_quantity": "1",
            "lines": [{"component_id": d["part"]["id"], "quantity": "1"}],
        },
    )
    assert bom.status_code == 201, bom.text
    assert leo.post(f"{API}/boms/{bom.json()['id']}/release").status_code == 200
    data = leo.get(f"{API}/boms/explode", params={"item_id": d["a"]["id"], "quantity": "10"}).json()
    row = next(r for r in data["summary"] if r["item_number"] == "B-0815")
    assert row["shortage"] == "10" and row["action"] == "supply"
    # mit Bestand kein Handlungsbedarf
    book(leo, "receipt", d["part"], d["bins"]["ROH/STANDARD"], 10, reason_id=str(d["reason"]))
    data = leo.get(f"{API}/boms/explode", params={"item_id": d["a"]["id"], "quantity": "10"}).json()
    row = next(r for r in data["summary"] if r["item_number"] == "B-0815")
    assert row["action"] == "none"


def test_beistellung_ist_kein_stuecklistenkopf(beistellung):
    d = beistellung
    bom = d["http"]["leo"].post(
        f"{API}/boms",
        json={
            "item_id": d["part"]["id"],
            "base_quantity": "1",
            "lines": [{"component_id": d["b"]["id"], "quantity": "1"}],
        },
    )
    assert bom.status_code == 422


def test_fertigung_verbraucht_beistellung(beistellung, db):
    d = beistellung
    leo = d["http"]["leo"]
    roh, prod = d["bins"]["ROH/STANDARD"], d["bins"]["PROD/STANDARD"]
    bom = leo.post(
        f"{API}/boms",
        json={
            "item_id": d["a"]["id"],
            "base_quantity": "1",
            "lines": [{"component_id": d["part"]["id"], "quantity": "1"}],
        },
    ).json()
    assert leo.post(f"{API}/boms/{bom['id']}/release").status_code == 200
    assert book(leo, "receipt", d["part"], roh, 12, reason_id=str(d["reason"])).status_code == 201
    fa = f"{API}/production-orders"
    order = leo.post(fa, json={"item_id": d["a"]["id"], "quantity": "10", "target_bin_id": prod})
    assert order.status_code == 201, order.text
    order = order.json()
    released = leo.post(
        f"{fa}/{order['id']}/release", json={"version": order["version"], "allow_shortage": False}
    )
    assert released.status_code == 200, released.text
    order = released.json()
    proposal = leo.get(f"{fa}/{order['id']}/report-proposal", params={"quantity": "10"}).json()
    rows = [
        {
            "component_id": entry["component_id"],
            "bin_id": row["bin_id"],
            "batch_id": row["batch_id"],
            "quantity": row["quantity"],
        }
        for entry in proposal
        for row in entry["rows"]
    ]
    done = leo.post(
        f"{fa}/{order['id']}/reports",
        json={"version": order["version"], "quantity": "10", "bin_id": prod, "consumptions": rows},
    )
    assert done.status_code in (200, 201), done.text
    assert qty(db, d["part"], roh) == Decimal(2)
    assert qty(db, d["a"], prod) == Decimal(10)


# ------------------------------------------------------------------ Verkauf


def test_beistellung_nicht_verkaufbar(beistellung):
    d = beistellung
    sven = d["http"]["sven"]
    quote = new_quote(sven, d["k"])
    lines = [{"kind": "item", "item_id": d["part"]["id"], "quantity": "1"}]
    preview = sven.post(f"{SALES}/quotes/calculate", json=body(quote, lines))
    assert preview.status_code == 200, preview.text
    assert "Beistellung" in " ".join(preview.json()["problems"])
    # der gefertigte Artikel bleibt verkaufbar
    ok = sven.post(
        f"{SALES}/quotes/calculate",
        json=body(quote, [{"kind": "item", "item_id": d["a"]["id"], "quantity": "1"}]),
    )
    assert "Beistellung" not in " ".join(ok.json()["problems"])


def test_beistellung_nicht_auf_freiem_lieferschein(beistellung):
    d = beistellung
    sven = d["http"]["sven"]
    note = sven.post(DL, json={"partner_id": d["k"]["id"]})
    assert note.status_code == 201, note.text
    note = note.json()
    response = put(sven, note, [{"kind": "item", "item_id": d["part"]["id"], "quantity": "1"}])
    assert response.status_code == 422
    assert "gefertigte Artikel" in response.json()["detail"]


# ------------------------------------------------------------------ Inventur, CSV


def test_inventurwert_beistellung_null(beistellung, db):
    d = beistellung
    item = db.get(ErpItem, uuid.UUID(d["part"]["id"]))
    assert INV.unit_value(db, item, date.today()) == (Decimal(0), "Kundeneigentum")


def test_csv_import_beistellung(beistellung, db):
    d = beistellung
    leo = d["http"]["leo"]
    csv = (
        "Artikelnummer;Bezeichnung 1;Artikelart;Einheit;Lagerführung;Eigentümer\n"
        "B-0900;Rahmen;Beistellteil;Stk;nein;0815\n"
    )
    preview = upload(leo, "items", csv).json()
    assert preview["counts"]["new"] == 1, preview
    assert upload(leo, "items", csv, "execute", preview["checksum"]).status_code == 200
    item = db.execute(select(ErpItem).where(ErpItem.item_number == "B-0900")).scalar_one()
    assert item.item_type == "supplied" and item.stock_managed is False
    assert str(item.owner_partner_id) == d["k"]["id"]
    # ohne Eigentümer ein Fehler
    bad = upload(leo, "items", csv.replace("B-0900", "B-0901").replace(";0815", ";")).json()
    assert bad["counts"]["error"] == 1
    # Preise für Beistellungen werden abgewiesen
    prices = (
        "Artikelnummer;Preisart;Preisgruppe;Partnernummer;Preis;Gültig ab\n"
        "B-0900;Verkauf;;;1,00;01.01.2026\n"
    )
    assert upload(leo, "prices", prices).json()["counts"]["error"] == 1
    export = leo.get(f"{API}/items/export").content.decode("utf-8-sig")
    assert "B-0900;Rahmen;" in export and ";0815" in export
