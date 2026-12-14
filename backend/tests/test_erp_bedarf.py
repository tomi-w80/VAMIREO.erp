# ruff: noqa: F811 – Fixtures werden aus anderen Testmodulen übernommen
"""VAMIREO.erp 0.32.0: Bedarfsauflösung (VOR-003/004/007, Nr. 54, Nr. 56 (8), Nr. 57).

Aufbau aus test_erp_fertigung: Röstkaffee RK-100 (Halbfertigteil, kg) aus 1,2 kg Rohkaffee
(Einkaufsteil, Mindestbestand 100) und 1 Beutel (Verbrauchsmaterial) je kg. Rohkaffee: 150 kg
in zwei freigegebenen Chargen, Beutel 300 Stück. Nur synthetische Daten.
"""

from decimal import Decimal

import pytest
from sqlalchemy import select

from app.erp import planning as PL
from app.erp.models import ErpTaxRate
from app.models import Role
from tests import factories as f
from tests.test_erp_buchungen import API, book, lager  # noqa: F401
from tests.test_erp_chargen import patch_item
from tests.test_erp_fertigung import FA, fertigung  # noqa: F401

PP = f"{API}/production-proposals"
PURCHASE = f"{API}/purchase"
SALES = f"{API}/sales"


@pytest.fixture
def bedarf(fertigung, db, make_client):
    h = dict(fertigung["http"])
    f.user(db, "sven", Role.ERP_SALES)
    h["sven"] = make_client()
    f.login(h["sven"], "sven")
    rate = db.execute(select(ErpTaxRate)).scalars().first()
    if rate is None:
        created = h["erik"].post(f"{API}/tax-rates", json={"name": "Ermäßigt 7 %", "rate": "7"})
        rate_id = created.json()["id"]
    else:
        rate_id = str(rate.id)
    head = patch_item(h["leo"], fertigung["head"], tax_rate_id=rate_id).json()
    customer = (
        h["leo"]
        .post(
            f"{API}/partners",
            json={"partner_number": "0815", "name": "Weltladen Musterstadt", "is_customer": True},
        )
        .json()
    )
    return {**fertigung, "http": h, "head": head, "customer": customer}


def check(http):
    response = http.post(f"{PP}/check")
    assert response.status_code == 200, response.text
    return response.json()


def production_proposal(http, item):
    rows = http.get(PP).json()
    return next((p for p in rows if p["item_id"] == item["id"]), None)


def purchase_proposal(http, item):
    rows = http.get(f"{PURCHASE}/proposals").json()
    return next((p for p in rows if p["item"]["id"] == item["id"]), None)


def sales_order(d, quantity):
    sven = d["http"]["sven"]
    order = sven.post(f"{SALES}/orders", json={"partner_id": d["customer"]["id"]}).json()
    return save_and_confirm(d, order, quantity)


def save_and_confirm(d, order, quantity):
    sven = d["http"]["sven"]
    body = {
        key: order[key]
        for key in (
            "partner_id",
            "contact_id",
            "order_date",
            "requested_date",
            "customer_order_ref",
            "delivery_address_id",
            "price_mode",
            "header_text",
            "footer_text",
            "discount_percent",
            "discount_amount",
            "note",
        )
    }
    body["lines"] = [
        {
            "kind": "item",
            "item_id": d["head"]["id"],
            "quantity": str(quantity),
            "unit_price": "24.90",
        }
    ]
    saved = sven.put(f"{SALES}/orders/{order['id']}", json={**body, "version": order["version"]})
    assert saved.status_code == 200, saved.text
    confirmed = sven.post(f"{SALES}/orders/{order['id']}/confirm")
    assert confirmed.status_code == 200, confirmed.text
    return confirmed.json()


def kinds(proposal):
    return {(s["kind"], s["label"].split()[0], s.get("quantity")) for s in proposal["sources"]}


# ============================================================ Losgröße


@pytest.mark.parametrize(
    ("raw", "min_lot", "rounding", "expected"),
    [
        ("130", "60", "30", "150"),  # Nr. 54 d: Beispiel aus der Entscheidung
        ("130", None, None, "130"),  # ohne Vorgabe: genau die Fehlmenge
        ("40", "60", None, "60"),  # Mindestlos
        ("61", None, "25", "75"),  # Rundung auf ein Vielfaches
        ("150", "60", "30", "150"),  # schon passend
    ],
)
def test_mindestlos_und_rundung(raw, min_lot, rounding, expected):
    dec = lambda v: Decimal(v) if v else None  # noqa: E731
    assert PL.lot_size(Decimal(raw), dec(min_lot), dec(rounding)) == Decimal(expected)


def test_losgroesse_am_artikel_pruefen(bedarf):
    leo = bedarf["http"]["leo"]
    refused = patch_item(leo, bedarf["head"], min_lot="0")
    assert refused.status_code == 422
    ok = patch_item(leo, bedarf["head"], min_lot="60", lot_rounding="30")
    assert ok.status_code == 200, ok.text
    assert (ok.json()["min_lot"], ok.json()["lot_rounding"]) == ("60", "30")


# ============================================================ Mehrstufige Auflösung (Nr. 54)


def test_mindestbestand_am_fertigartikel_loest_mehrstufig_aus(bedarf):
    """Nr. 54: Mindestbestand am Eigenfertigungsartikel → Fertigungsvorschlag; dessen
    Stückliste erzeugt Bedarf und Bestellvorschläge für Einkaufsteile (a, b, c)."""
    d = bedarf
    leo = d["http"]["leo"]
    raw, bag = d["raw"], d["beutel"]
    patch_item(leo, d["head"], min_stock="50", target_stock="130", min_lot="60", lot_rounding="25")
    patch_item(leo, raw, target_stock="200")
    patch_item(leo, bag, min_stock="20", target_stock="250")
    result = check(leo)
    assert result["open"] >= 2
    make = production_proposal(leo, d["head"])
    # Bestand 0 < Mindestbestand 50 → bis Sollbestand 130, gerundet auf 25 → 150
    assert (make["stock"], make["effective"], make["calculated_quantity"]) == ("0", "0", "150")
    assert ("min_stock", "Mindestbestand", "50") in kinds(make)
    assert make["can_release"] is True
    # Rohkaffee: 150 kg − 180 kg Bedarf (150 × 1,2) = −30 → bis Sollbestand 200 → 230
    buy = purchase_proposal(leo, raw)
    assert (buy["stock"], buy["demand"], buy["effective"]) == ("150", "180", "-30")
    assert buy["calculated_quantity"] == "230"
    assert ("proposal", "RK-100", "180") in kinds(buy)
    # Verbrauchsmaterial (Nr. 57 (2)): 300 − 150 = 150 ≥ Mindestbestand 20 → kein Vorschlag
    assert purchase_proposal(leo, bag) is None
    # Handmenge am Fertigungsvorschlag wirkt auf die Auflösung
    changed = leo.put(f"{PP}/{make['id']}/quantity", json={"quantity": "300"})
    assert changed.status_code == 200 and changed.json()["quantity"] == "300"
    bag_now = purchase_proposal(leo, bag)
    assert bag_now is not None and bag_now["demand"] == "300"  # 300 − 300 = 0 < 20
    assert bag_now["calculated_quantity"] == "250"
    assert purchase_proposal(leo, raw)["demand"] == "360"


def test_freigabe_erzeugt_geplanten_fertigungsauftrag(bedarf):
    d = bedarf
    leo = d["http"]["leo"]
    patch_item(leo, d["head"], min_stock="50", target_stock="100")
    check(leo)
    make = production_proposal(leo, d["head"])
    released = leo.post(f"{PP}/{make['id']}/release")
    assert released.status_code == 200, released.text
    order = leo.get(f"{FA}/{released.json()['order_id']}").json()
    assert (order["status"], order["quantity"]) == ("planned", "100")
    assert order["origin"][0]["kind"] == "min_stock"
    # Wiederholung: derselbe Auftrag, kein zweiter
    again = leo.post(f"{PP}/{make['id']}/release")
    assert again.json()["order_id"] == order["id"]
    # Der Auftrag ist Zulauf → kein neuer Vorschlag; Rohkaffee-Bedarf kommt jetzt vom Auftrag
    assert production_proposal(leo, d["head"]) is None
    closed = leo.get(PP, params={"state": "closed"}).json()
    assert closed[0]["status"] == "released" and closed[0]["order_number"] == order["order_number"]
    buy = purchase_proposal(leo, d["raw"])
    assert ("production_order", order["order_number"], "120") in kinds(buy)


def test_rechte(bedarf):
    d = bedarf
    h = d["http"]
    patch_item(h["leo"], d["head"], min_stock="50", target_stock="100")
    check(h["leo"])
    make = production_proposal(h["leo"], d["head"])
    assert h["lisa"].post(f"{PP}/{make['id']}/release").status_code == 403
    assert h["lisa"].post(f"{PP}/check").status_code == 403
    assert h["lisa"].put(f"{PP}/{make['id']}/quantity", json={"quantity": "1"}).status_code == 403
    assert h["rita"].get(PP).status_code == 200
    assert h["anna"].get(PP).status_code == 403
    assert h["leo"].put(f"{PP}/{make['id']}/quantity", json={"quantity": "0"}).status_code == 422


# ============================================================ Kundenaufträge (Nr. 53 i, 54 f, 57)


def test_kundenauftrag_loest_bedarf_aus_bis_geliefert(bedarf):
    d = bedarf
    leo, sven = d["http"]["leo"], d["http"]["sven"]
    order = sales_order(d, 40)
    make = production_proposal(leo, d["head"])
    assert make is not None and make["calculated_quantity"] == "40"
    assert ("sales_order", order["order_number"], "40") in kinds(make)
    # als geliefert kennzeichnen → Bedarf entfällt, Vorschlag wird geschlossen
    future = sven.post(
        f"{SALES}/orders/{order['id']}/delivered",
        json={"delivered_on": "2099-01-01", "reason": "vor Einführung der Lieferscheine"},
    )
    assert future.status_code == 422
    # Nr. 60 L8: Begründung ist Pflicht
    no_reason = sven.post(f"{SALES}/orders/{order['id']}/delivered", json={})
    assert no_reason.status_code == 422
    special = {"reason": "Lieferung vor Einführung der Lieferscheine"}
    delivered = sven.post(f"{SALES}/orders/{order['id']}/delivered", json=special)
    assert delivered.status_code == 200, delivered.text
    detail = delivered.json()
    assert (detail["status"], detail["status_label"]) == ("delivered", "Geliefert")
    assert detail["delivered_on"] and detail["can_undeliver"] and not detail["can_cancel"]
    assert detail["delivered_reason"] == special["reason"]
    assert production_proposal(leo, d["head"]) is None
    twice = sven.post(f"{SALES}/orders/{order['id']}/delivered", json=special)
    assert twice.status_code == 409
    # gekennzeichnet: weder ändern noch stornieren (serverseitig)
    assert sven.post(f"{SALES}/orders/{order['id']}/reopen").status_code == 409
    refused = sven.post(f"{SALES}/orders/{order['id']}/cancel", json={"reason": "zu spät"})
    assert refused.status_code == 409
    # zurücknehmen → wieder Bedarf
    undone = sven.post(f"{SALES}/orders/{order['id']}/undeliver")
    assert undone.status_code == 200 and undone.json()["status"] == "confirmed"
    assert production_proposal(leo, d["head"])["calculated_quantity"] == "40"
    # Rechte: Lager darf nicht kennzeichnen
    assert (
        d["http"]["lisa"].post(f"{SALES}/orders/{order['id']}/delivered", json=special).status_code
        == 403
    )


def test_storno_des_kundenauftrags_schliesst_vorschlag_und_zeigt_hinweis_im_auftrag(bedarf):
    """Nr. 54 f: offene Vorschläge passen sich an; ein freigegebener Fertigungsauftrag bleibt
    und zeigt einen Hinweis."""
    d = bedarf
    leo, sven = d["http"]["leo"], d["http"]["sven"]
    order = sales_order(d, 40)
    make = production_proposal(leo, d["head"])
    fa = leo.post(f"{PP}/{make['id']}/release").json()
    cancelled = sven.post(
        f"{SALES}/orders/{order['id']}/cancel", json={"reason": "Kunde storniert"}
    )
    assert cancelled.status_code == 200, cancelled.text
    detail = leo.get(f"{FA}/{fa['order_id']}").json()
    assert detail["status"] == "planned"
    assert any("storniert" in n and order["order_number"] in n for n in detail["notices"])
    # zweiter Auftrag, dann verringert: offener Vorschlag folgt der Menge
    second = sales_order(d, 100)
    # 100 Bedarf − 40 im Fertigungsauftrag = 60
    assert production_proposal(leo, d["head"])["calculated_quantity"] == "60"
    reopened = sven.post(f"{SALES}/orders/{second['id']}/reopen")
    assert reopened.status_code == 200
    # in Änderung bleibt der Bedarf bestehen
    assert production_proposal(leo, d["head"]) is not None
    sven.post(f"{SALES}/orders/{second['id']}/cancel", json={"reason": "Kunde storniert"})
    assert production_proposal(leo, d["head"]) is None


def test_bestand_im_auftrag_nur_freigegeben_planung_mit_quarantaene(bedarf):
    """Nr. 56 (8): Quarantäne zählt im Kundenauftrag nicht, für die Planung schon."""
    d = bedarf
    leo, sven = d["http"]["leo"], d["http"]["sven"]
    booked = book(leo, "initial", d["head"], d["target"], 30, new_batch={})
    assert booked.status_code == 201, booked.text
    batch_id = booked.json()["lines"][0]["batch_id"]
    leo.post(f"{API}/batches/{batch_id}/status", json={"status": "quarantine"})
    order = sales_order(d, 40)
    line = next(x for x in order["lines"] if x["kind"] == "item")
    assert (line["stock"], line["shortage"]) == ("0", True)
    # Planung: 30 in Quarantäne zählen → Fertigungsvorschlag nur über 10
    make = production_proposal(leo, d["head"])
    assert (make["stock"], make["calculated_quantity"]) == ("30", "10")
    assert sven.get(f"{SALES}/orders/{order['id']}").json()["lines"][0]["stock"] == "0"


def test_verringerter_kundenauftrag_zeigt_hinweis_im_fertigungsauftrag(bedarf):
    d = bedarf
    leo, sven = d["http"]["leo"], d["http"]["sven"]
    order = sales_order(d, 40)
    fa = leo.post(f"{PP}/{production_proposal(leo, d['head'])['id']}/release").json()
    opened = sven.post(f"{SALES}/orders/{order['id']}/reopen").json()
    save_and_confirm(d, opened, 25)
    detail = leo.get(f"{FA}/{fa['order_id']}").json()
    assert any("von 40 auf 25 verringert" in n for n in detail["notices"]), detail["notices"]
    # Mehrmenge im Auftrag → kein neuer Fertigungsvorschlag
    assert production_proposal(leo, d["head"]) is None


def test_herkunftsmengen_mit_punkt_fuer_die_oberflaeche(bedarf, db):
    """Mengen in Herkunft und Fehlmengen sind Daten (Punkt), keine deutschen Meldungstexte."""
    import uuid

    d = bedarf
    leo = d["http"]["leo"]
    patch_item(leo, d["head"], min_stock="50", target_stock="100")
    check(leo)
    make = production_proposal(leo, d["head"])
    leo.put(f"{PP}/{make['id']}/quantity", json={"quantity": "12.25"})
    db.expire_all()
    plans = PL.compute(db)
    raw = plans[uuid.UUID(d["raw"]["id"])].demand
    assert {s["quantity"] for s in raw.sources if s["kind"] == "proposal"} == {"14.7"}


def test_vorschlagsmenge_auf_drei_nachkommastellen_aufgerundet():
    demand = PL.Demand(
        stock=Decimal("18.396428"),
        on_order=Decimal(0),
        min_stock=Decimal(60),
        target_stock=Decimal(180),
    )
    assert demand.quantity == Decimal("161.604")
