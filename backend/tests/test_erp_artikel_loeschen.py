# ruff: noqa: F811 – Fixtures werden aus anderen Testmodulen übernommen
"""VAMIREO.erp 0.7.1: Unbenutzte Artikel löschen (ART-005) und Lagerführung bei allen
Artikelarten außer Dienstleistung.

Ein Artikel lässt sich nur löschen, solange er nirgends verwendet wird (kein Bestand, keine
Buchung, kein Beleg, keine Stückliste, kein Fertigungsauftrag). Preise, Lieferanten und
Kundenartikelnummern werden mitgelöscht. Nur synthetische Daten.
"""

import uuid
from datetime import date, timedelta

from sqlalchemy import func, select

from app.erp.models import (
    ErpItem,
    ErpItemCustomerNumber,
    ErpItemPrice,
    ErpItemSupplier,
    ErpUnit,
)
from app.models import AuditEvent
from tests.test_erp_angebote import verkauf  # noqa: F401
from tests.test_erp_auftraege import new_order, save
from tests.test_erp_buchungen import API, book, lager  # noqa: F401
from tests.test_erp_fertigung import FA, fertigung  # noqa: F401


def new_item(http, unit_id, number="LOE-1", item_type="manufactured", **extra):
    body = {
        "item_number": number,
        "name1": "Testartikel Löschen",
        "item_type": item_type,
        "unit_id": str(unit_id),
        **extra,
    }
    response = http.post(f"{API}/items", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def count(db, model, item_id) -> int:
    db.expire_all()
    return db.execute(
        select(func.count()).select_from(model).where(model.item_id == uuid.UUID(item_id))
    ).scalar_one()


def stk(db):
    return db.execute(select(ErpUnit).where(ErpUnit.code == "Stk")).scalar_one().id


# ============================================================ Löschen erlaubt


def test_unbenutzter_artikel_wird_mit_stammdaten_geloescht(verkauf, db):
    d = verkauf
    leo = d["http"]["leo"]
    item = new_item(leo, stk(db), item_type="purchased")
    iid = item["id"]
    price = leo.post(
        f"{API}/items/{iid}/prices",
        json={"kind": "sale", "price": "3.00", "valid_from": str(date.today() - timedelta(days=1))},
    )
    assert price.status_code == 201, price.text
    supplier = leo.post(
        f"{API}/purchase/items/{iid}/suppliers",
        json={"partner_id": d["supplier"]["id"], "valid_from": str(date.today())},
    )
    assert supplier.status_code == 201, supplier.text
    numbers = leo.put(
        f"{API}/items/{iid}/customer-numbers",
        json={"entries": [{"partner_id": d["k"]["id"], "customer_item_number": "00731"}]},
    )
    assert numbers.status_code == 200, numbers.text

    response = leo.delete(f"{API}/items/{iid}")
    assert response.status_code == 204, response.text

    db.expire_all()
    assert db.get(ErpItem, uuid.UUID(iid)) is None
    for model in (ErpItemPrice, ErpItemSupplier, ErpItemCustomerNumber):
        assert count(db, model, iid) == 0
    assert leo.get(f"{API}/items/{iid}").status_code == 404
    # zweites Löschen: Artikel ist weg
    assert leo.delete(f"{API}/items/{iid}").status_code == 404

    event = db.execute(
        select(AuditEvent).where(AuditEvent.action == "erp.item.deleted")
    ).scalar_one()
    assert event.details == {"prices": 1, "suppliers": 1, "customer_numbers": 1, "photos": 0}
    # keine Artikelnummer oder Bezeichnung im Audit-Protokoll (SEC-003)
    assert "LOE-1" not in str(event.details)


def test_artikelnummer_nach_loeschen_wieder_frei(lager, db):
    leo = lager["http"]["leo"]
    item = new_item(leo, stk(db), number="0815-X")
    assert leo.delete(f"{API}/items/{item['id']}").status_code == 204
    again = new_item(leo, stk(db), number="0815-X")
    assert again["id"] != item["id"]


# ============================================================ Löschen abgelehnt


def test_artikel_mit_buchung_laesst_sich_nicht_loeschen(lager, db):
    leo = lager["http"]["leo"]
    item = new_item(leo, stk(db))
    bin_id = next(iter(lager["bins"].values()))
    assert book(leo, "initial", item, bin_id, 5).status_code == 201

    response = leo.delete(f"{API}/items/{item['id']}")
    assert response.status_code == 409
    detail = response.json()["detail"]
    assert "Buchungen" in detail and "Bestände" in detail and "passiv" in detail
    db.expire_all()
    assert db.get(ErpItem, uuid.UUID(item["id"])) is not None


def test_artikel_im_auftrag_laesst_sich_nicht_loeschen(verkauf, db):
    d = verkauf
    sven = d["http"]["sven"]
    item = new_item(d["http"]["leo"], stk(db), tax_rate_id=d["r19"]["id"])
    save(sven, new_order(sven, d["k"]), [{"kind": "item", "item_id": item["id"], "quantity": "1"}])

    response = d["http"]["leo"].delete(f"{API}/items/{item['id']}")
    assert response.status_code == 409
    assert "Aufträge" in response.json()["detail"]
    assert db.get(ErpItem, uuid.UUID(item["id"])) is not None


def test_artikel_in_stueckliste_laesst_sich_nicht_loeschen(fertigung, db):
    d = fertigung
    leo = d["http"]["leo"]
    # Material einer freigegebenen Stückliste und Kopfartikel
    for key, label in (("raw", "Stücklisten (als Material)"), ("head", "Stücklisten (als Kopf)")):
        item = d[key]
        response = leo.delete(f"{API}/items/{item['id']}")
        assert response.status_code == 409, (key, response.text)
        assert label in response.json()["detail"]


def test_loeschen_nur_mit_bearbeitungsrecht(verkauf, db):
    d = verkauf
    h = d["http"]
    item = new_item(h["leo"], stk(db))
    for name in ("lisa", "sven", "rita", "anna"):
        response = h[name].delete(f"{API}/items/{item['id']}")
        assert response.status_code == 403, (name, response.status_code)
    assert db.get(ErpItem, uuid.UUID(item["id"])) is not None
    # unbekannter Artikel
    assert h["leo"].delete(f"{API}/items/{uuid.uuid4()}").status_code == 404
    # ERP-Administration darf ebenfalls
    assert h["erik"].delete(f"{API}/items/{item['id']}").status_code == 204


# ============================================================ Lagerführung (0.7.1)


def test_fa_ohne_lagerfuehrung_nennt_abhilfe(fertigung, db):
    d = fertigung
    leo = d["http"]["leo"]
    item = new_item(leo, stk(db), number="LF-OHNE", stock_managed=False)
    assert item["stock_managed"] is False
    response = leo.post(
        FA,
        json={
            "item_id": item["id"],
            "quantity": "2",
            "target_bin_id": d["target"],
            "without_bom": True,
        },
    )
    assert response.status_code == 422
    assert "Lagerführung" in response.json()["detail"]

    # Lagerführung einschalten (ohne Bestand erlaubt), danach klappt der Auftrag
    patched = leo.patch(
        f"{API}/items/{item['id']}", json={"version": item["version"], "stock_managed": True}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["stock_managed"] is True
    response = leo.post(
        FA,
        json={
            "item_id": item["id"],
            "quantity": "2",
            "target_bin_id": d["target"],
            "without_bom": True,
        },
    )
    assert response.status_code == 201, response.text


def test_dienstleistung_bleibt_ohne_lagerfuehrung(lager, db):
    leo = lager["http"]["leo"]
    item = new_item(leo, stk(db), number="DL-LOE", item_type="service", stock_managed=True)
    assert item["stock_managed"] is False
