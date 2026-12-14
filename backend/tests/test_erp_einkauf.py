"""VAMIREO.erp 0.27.0: Einkauf – Lieferantenkonditionen, Bestellvorschlag, Freigabe,
Bestellausgabe (PDF/E-Mail) und Wareneingang mit Belegen (EK-001 … EK-010).

Die Tests „test_abnahme_N_…“ bilden die Abnahmefälle 1–8 der Anforderung ab.
Nur synthetische Daten.
"""

import smtplib
import threading
import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.erp import purchase as P
from app.erp.models import (
    ErpGoodsReceipt,
    ErpItem,
    ErpPurchaseOrder,
    ErpPurchaseOrderEvent,
    ErpPurchaseOrderLine,
    ErpPurchaseProposal,
    ErpUnit,
)
from app.models import AuditEvent
from tests.conftest import IS_POSTGRES
from tests.test_erp_buchungen import API, book, lager, qty  # noqa: F401
from tests.test_erp_stuecklisten import pdf_text
from tests.test_willkommensmail import FakeSMTP, mailer  # noqa: F401

SMALL_PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
TODAY = date.today()
YESTERDAY = TODAY - timedelta(days=1)


@pytest.fixture
def einkauf(lager, db):  # noqa: F811
    """Einkaufsteil 400010 (Stk, Mindestbestand 10, Sollbestand 25), Lieferant A mit
    Staffeln ab 1 und ab 10 Stück, ein abgelaufener Lieferant X."""
    h = lager["http"]
    lead, erik = h["leo"], h["erik"]
    stk = db.execute(select(ErpUnit).where(ErpUnit.code == "Stk")).scalar_one()
    existing = {r["name"]: r for r in erik.get(f"{API}/tax-rates").json()}
    if "Regelsatz 19 %" in existing:  # PostgreSQL: von Migration 0024 angelegt
        rate_json = existing["Regelsatz 19 %"]
    else:
        created = erik.post(
            f"{API}/tax-rates", json={"name": "Regelsatz 19 %", "rate": "19", "code": "19"}
        )
        assert created.status_code == 201, created.text
        rate_json = created.json()
        erik.post(f"{API}/tax-rates", json={"name": "Ermäßigt 7 %", "rate": "7", "code": "7"})
    terms = {
        kind: erik.post(f"{API}/partner-terms", json={"kind": kind, "name": name}).json()["id"]
        for kind, name in (
            ("payment_terms", "30 Tage netto"),
            ("shipping_terms", "frei Haus"),
            ("payment_method", "Überweisung"),
        )
    }
    item = lead.post(
        f"{API}/items",
        json={
            "item_number": "400010",
            "name1": "Schraube M6",
            "name2": "verzinkt",
            "item_type": "purchased",
            "unit_id": str(stk.id),
            "min_stock": "10",
            "target_stock": "25",
            "tax_rate_id": rate_json["id"],
        },
    ).json()

    def partner(number, name, email=None, **extra):
        body = {"partner_number": number, "name": name, "is_supplier": True, **extra}
        if email:
            body["email"] = email
        response = lead.post(f"{API}/partners", json=body)
        assert response.status_code == 201, response.text
        return response.json()

    a = partner(
        "70001",
        "Muster Schrauben GmbH",
        "bestellung@example.org",
        street="Musterweg",
        house_number="1",
        postal_code="12345",
        city="Musterstadt",
        payment_terms_id=terms["payment_terms"],
        shipping_terms_id=terms["shipping_terms"],
        payment_method_id=terms["payment_method"],
    )
    b = partner("70002", "Beispiel Handel KG", "einkauf@example.org")
    x = partner("70009", "Alt Lieferant AG")
    customer = lead.post(
        f"{API}/partners", json={"partner_number": "0815", "name": "Kunde", "is_customer": True}
    ).json()
    assert (
        lead.post(
            f"{API}/purchase/items/{item['id']}/suppliers",
            json={"partner_id": a["id"], "valid_from": str(TODAY), "lead_time_days": 3},
        ).status_code
        == 201
    )
    expired = lead.post(
        f"{API}/purchase/items/{item['id']}/suppliers",
        json={
            "partner_id": x["id"],
            "valid_from": str(TODAY - timedelta(days=60)),
            "valid_until": str(YESTERDAY),
            "preferred": True,
        },
    )
    assert expired.status_code == 201, expired.text
    for minimum, price in (("1", "2.00"), ("10", "1.50")):
        response = lead.post(
            f"{API}/items/{item['id']}/prices",
            json={
                "kind": "purchase",
                "partner_id": a["id"],
                "price": price,
                "min_quantity": minimum,
                "valid_from": str(TODAY - timedelta(days=10)),
            },
        )
        assert response.status_code == 201, response.text
    erik.put(
        f"{API}/purchase/settings",
        json={"delivery_address": "Werkstatt Beispielhof\nLieferrampe 2\n12345 Musterstadt"},
    )
    return {
        **lager,
        "p_item": item,
        "a": a,
        "b": b,
        "x": x,
        "customer": customer,
        "roh": lager["bins"]["ROH/STANDARD"],
        "rate": rate_json,
    }


def proposals(http, state="open"):
    response = http.get(f"{API}/purchase/proposals?state={state}")
    assert response.status_code == 200, response.text
    return response.json()


def proposal_for(http, item):
    found = [p for p in proposals(http) if p["item"]["id"] == item["id"]]
    assert len(found) <= 1
    return found[0] if found else None


def release(http, proposal, seen=None):
    return http.post(
        f"{API}/purchase/proposals/{proposal['id']}/release",
        json={"seen": proposal["snapshot"] if seen is None else seen},
    )


def open_count(db, item):
    db.expire_all()
    return db.execute(
        select(func.count())
        .select_from(ErpPurchaseProposal)
        .where(
            ErpPurchaseProposal.item_id == uuid.UUID(item["id"]),
            ErpPurchaseProposal.status == "open",
        )
    ).scalar_one()


def order_count(db):
    db.expire_all()
    return db.execute(select(func.count()).select_from(ErpPurchaseOrder)).scalar_one()


def released_order(einkauf):
    """Bestand 8 → Vorschlag 17 → freigegebene Bestellung (ohne Versand)."""
    h, item = einkauf["http"], einkauf["p_item"]
    assert book(h["leo"], "initial", item, einkauf["roh"], 8).status_code == 201
    response = release(h["leo"], proposal_for(h["leo"], item))
    assert response.status_code == 201, response.text
    return response.json()


# ============================================================ Abnahme 1–3: Bedarf


def test_abnahme_1_vorschlag_17_stueck(einkauf, db):
    """Lagerbestand 8, Mindestbestand 10, Sollbestand 25, nichts bestellt → Vorschlag 17."""
    h, item = einkauf["http"], einkauf["p_item"]
    assert proposal_for(h["leo"], item) is None
    assert book(h["leo"], "initial", item, einkauf["roh"], 8).status_code == 201
    p = proposal_for(h["leo"], item)
    assert (p["stock"], p["on_order"], p["effective"]) == ("8", "0", "8")
    assert (p["min_stock"], p["target_stock"], p["quantity"]) == ("10", "25", "17")
    assert p["partner"] == "70001 Muster Schrauben GmbH"
    assert p["issues"] == [] and p["can_release"] is True
    assert p["price"]["unit_price"] == "1.5" and p["price"]["currency"] == "EUR"
    assert p["expected_date"] == str(P.add_workdays(TODAY, 3))
    # abgelaufener Lieferant steht nicht zur Auswahl
    assert [c["partner"] for c in p["candidates"]] == ["70001 Muster Schrauben GmbH"]
    assert open_count(db, item) == 1


def test_abnahme_2_offene_bestellung_zaehlt_und_schliesst_vorschlag(einkauf, db):
    """Lagerbestand 8 + 5 offen bestellt = 13 ≥ 10: kein Vorschlag; offener wird geschlossen."""
    h, item, a = einkauf["http"], einkauf["p_item"], einkauf["a"]
    assert book(h["leo"], "initial", item, einkauf["roh"], 8).status_code == 201
    assert open_count(db, item) == 1
    # bereits erstellte, wirksame Bestellung über 5 Stück (z. B. telefonisch nacherfasst)
    db_item = db.get(ErpItem, uuid.UUID(item["id"]))
    order = ErpPurchaseOrder(
        order_number="BE-ALT-1",
        partner_id=uuid.UUID(a["id"]),
        order_date=TODAY,
        status="ordered",
        supplier_address="Muster Schrauben GmbH",
    )
    db.add(order)
    db.flush()
    db.add(
        ErpPurchaseOrderLine(
            order_id=order.id,
            position=1,
            item_id=db_item.id,
            quantity=Decimal(5),
            unit_id=db_item.unit_id,
            unit_price=Decimal("1.5"),
            per_quantity=Decimal(1),
            currency="EUR",
            tax_mode="net",
            tax_rate=Decimal(19),
            expected_date=TODAY,
            received_qty=Decimal(0),
            cancelled_qty=Decimal(0),
        )
    )
    db.commit()
    assert P.open_order_quantity(db, db_item.id) == Decimal(5)
    result = h["leo"].post(f"{API}/purchase/proposals/check").json()
    assert result["closed"] >= 1
    assert proposal_for(h["leo"], item) is None and open_count(db, item) == 0
    closed = [p for p in proposals(h["leo"], "closed") if p["item"]["id"] == item["id"]]
    assert closed[0]["status"] == "done"
    assert (closed[0]["stock"], closed[0]["on_order"], closed[0]["effective"]) == ("8", "5", "13")
    # weitere Buchung ohne Bedarf: kein neuer Vorschlag
    assert (
        book(
            h["leo"],
            "correction",
            item,
            einkauf["roh"],
            1,
            direction="out",
            reason_id=str(einkauf["reasons"]["Korrektur"]),
        ).status_code
        == 201
    )
    assert open_count(db, item) == 0  # 7 + 5 = 12 ≥ 10

    # Stornierte Restmengen zählen nicht mehr: Rest stornieren → Bedarf 25 − 7 = 18
    leo = h["leo"]
    cancelled = leo.post(f"{API}/purchase/orders/{order.id}/cancel-remainder")
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "closed"
    assert proposal_for(leo, item)["quantity"] == "18"


def test_abnahme_3_genau_mindestbestand_kein_vorschlag(einkauf, db):
    h, item = einkauf["http"], einkauf["p_item"]
    assert book(h["leo"], "initial", item, einkauf["roh"], 10).status_code == 201
    assert open_count(db, item) == 0
    h["leo"].post(f"{API}/purchase/proposals/check")
    assert open_count(db, item) == 0
    # ein Stück weniger → unter Mindestbestand
    assert (
        book(
            h["lisa"],
            "issue",
            item,
            einkauf["roh"],
            1,
            reason_id=str(einkauf["reasons"]["Verbrauch"]),
        ).status_code
        == 201
    )
    assert proposal_for(h["leo"], item)["quantity"] == "16"


def test_sperrlager_zaehlt_nicht_und_offener_vorschlag_wird_aktualisiert(einkauf, db):
    h, item, b = einkauf["http"], einkauf["p_item"], einkauf["bins"]
    assert book(h["leo"], "initial", item, b["SPERR/STANDARD"], 50).status_code == 201
    assert proposal_for(h["leo"], item)["stock"] == "0"
    assert book(h["leo"], "initial", item, einkauf["roh"], 4).status_code == 201
    p = proposal_for(h["leo"], item)
    assert (p["stock"], p["quantity"]) == ("4", "21") and open_count(db, item) == 1


def test_sollbestand_mindestens_mindestbestand(einkauf):
    h, item = einkauf["http"], einkauf["p_item"]
    current = h["leo"].get(f"{API}/items/{item['id']}").json()
    bad = h["leo"].patch(
        f"{API}/items/{item['id']}", json={"version": current["version"], "target_stock": "5"}
    )
    assert bad.status_code == 422 and "Zielbestand" in bad.json()["detail"]
    ok = h["leo"].patch(
        f"{API}/items/{item['id']}", json={"version": current["version"], "target_stock": "10"}
    )
    assert ok.status_code == 200


def test_ohne_sollbestand_bleibt_vorschlag_zur_klaerung(einkauf):
    h, item = einkauf["http"], einkauf["p_item"]
    current = h["leo"].get(f"{API}/items/{item['id']}").json()
    h["leo"].patch(
        f"{API}/items/{item['id']}", json={"version": current["version"], "target_stock": None}
    )
    book(h["leo"], "initial", item, einkauf["roh"], 3)
    p = proposal_for(h["leo"], item)
    assert p["quantity"] is None and [i["code"] for i in p["issues"]] == ["no_target"]
    assert p["can_release"] is False
    assert release(h["leo"], p).status_code == 409


def test_aenderung_mindestbestand_prueft_bedarf(einkauf, db):
    h, item = einkauf["http"], einkauf["p_item"]
    book(h["leo"], "initial", item, einkauf["roh"], 12)
    assert open_count(db, item) == 0
    current = h["leo"].get(f"{API}/items/{item['id']}").json()
    h["leo"].patch(
        f"{API}/items/{item['id']}", json={"version": current["version"], "min_stock": "15"}
    )
    assert proposal_for(h["leo"], item)["quantity"] == "13"


# ============================================================ Abnahme 4: keine Dubletten


def test_abnahme_4_mehrfach_pruefen_und_freigeben(einkauf, db):
    h, item = einkauf["http"], einkauf["p_item"]
    leo = h["leo"]
    book(leo, "initial", item, einkauf["roh"], 8)
    for _ in range(3):
        assert leo.post(f"{API}/purchase/proposals/check").status_code == 200
        P.check_items_after_commit(db, [uuid.UUID(item["id"])])
    assert open_count(db, item) == 1
    p = proposal_for(leo, item)
    first = release(leo, p)
    assert first.status_code == 201, first.text
    again = release(leo, p)
    assert again.status_code == 200 and again.json()["id"] == first.json()["id"]
    assert order_count(db) == 1
    # nach der Freigabe kein neuer Vorschlag: 8 + 17 bestellt = 25
    leo.post(f"{API}/purchase/proposals/check")
    assert open_count(db, item) == 0
    order = first.json()
    assert order["status"] == "ordered" and order["mail_status"] == "none"
    assert order["order_number"] == f"BE-{TODAY.year}-00001"
    assert order["events"] == []  # Freigabe löst keinen Versand aus


@pytest.mark.skipif(not IS_POSTGRES, reason="Zeilensperren gibt es nur in PostgreSQL")
def test_parallele_freigabe_und_pruefung(einkauf, db):
    h, item = einkauf["http"], einkauf["p_item"]
    book(h["leo"], "initial", item, einkauf["roh"], 8)
    p = proposal_for(h["leo"], item)
    results = []
    barrier = threading.Barrier(3)

    def go(kind):
        barrier.wait()
        if kind == "check":
            results.append(h["leo"].post(f"{API}/purchase/proposals/check").status_code)
        else:
            results.append(release(h["leo"], p).status_code)

    threads = [threading.Thread(target=go, args=(k,)) for k in ("release", "release", "check")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert order_count(db) == 1
    assert open_count(db, item) == 0
    assert sorted(results).count(201) == 1


def test_aenderung_vor_freigabe_wird_angezeigt(einkauf, db):
    h, item = einkauf["http"], einkauf["p_item"]
    leo = h["leo"]
    book(leo, "initial", item, einkauf["roh"], 8)
    shown = proposal_for(leo, item)
    # zwischen Anzeige und Freigabe: Entnahme von 2 → Menge 19
    book(
        h["lisa"], "issue", item, einkauf["roh"], 2, reason_id=str(einkauf["reasons"]["Verbrauch"])
    )
    response = release(leo, shown)
    assert response.status_code == 409
    detail = response.json()["detail"]
    changed = {c["field"]: (c["before"], c["after"]) for c in detail["changes"]}
    assert changed["quantity"] == ("17", "19") and changed["stock"] == ("8", "6")
    assert order_count(db) == 0
    fresh = proposal_for(leo, item)
    assert release(leo, fresh).status_code == 201
    line = db.execute(select(ErpPurchaseOrderLine)).scalar_one()
    assert line.quantity == Decimal(19)


def test_bedarf_entfallen_vor_freigabe(einkauf, db):
    h, item = einkauf["http"], einkauf["p_item"]
    book(h["leo"], "initial", item, einkauf["roh"], 8)
    shown = proposal_for(h["leo"], item)
    # Bedarf entfällt in einem Vorgang ohne Bedarfsprüfung (z. B. direkte Datenkorrektur)
    db_item = db.get(ErpItem, uuid.UUID(item["id"]))
    db_item.min_stock = Decimal(5)
    db.commit()
    response = release(h["leo"], shown)
    assert response.status_code == 409 and "entfallen" in response.json()["detail"]
    assert open_count(db, item) == 0 and order_count(db) == 0


# ============================================================ Abnahme 5: Klärung


def test_abnahme_5_abgelaufener_lieferant_und_klaerung(einkauf, db):
    h, item, a, b = einkauf["http"], einkauf["p_item"], einkauf["a"], einkauf["b"]
    leo = h["leo"]
    suppliers = leo.get(f"{API}/purchase/items/{item['id']}/suppliers").json()
    current_a = next(s for s in suppliers if s["partner_id"] == a["id"])
    # A läuft gestern ab → nur noch der (ebenfalls abgelaufene) X: kein gültiger Lieferant
    assert (
        leo.put(
            f"{API}/purchase/suppliers/{current_a['id']}",
            json={
                "partner_id": a["id"],
                "valid_from": str(TODAY - timedelta(days=30)),
                "valid_until": str(YESTERDAY),
                "lead_time_days": 3,
            },
        ).status_code
        == 200
    )
    book(leo, "initial", item, einkauf["roh"], 8)
    p = proposal_for(leo, item)
    assert [i["code"] for i in p["issues"]] == ["no_supplier"]
    assert "Kein gültiger Lieferant" in p["issues"][0]["text"]
    assert p["partner"] is None and p["can_release"] is False
    blocked = release(leo, p)
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["issues"][0]["code"] == "no_supplier"
    assert order_count(db) == 0

    # Zwei gültige Lieferanten, keiner bevorzugt → manuelle Klärung
    for partner in (a, b):
        leo.post(
            f"{API}/purchase/items/{item['id']}/suppliers",
            json={"partner_id": partner["id"], "valid_from": str(TODAY), "lead_time_days": 5},
        )
    p = proposal_for(leo, item)
    assert [i["code"] for i in p["issues"]] == ["supplier_ambiguous"]
    assert len(p["candidates"]) == 2
    # Lieferant B gewählt, hat aber keinen Preis → weiterhin gesperrt
    chosen = leo.put(f"{API}/purchase/proposals/{p['id']}/supplier", json={"partner_id": b["id"]})
    assert chosen.status_code == 200
    assert [i["code"] for i in chosen.json()["issues"]] == ["no_price"]
    assert release(leo, chosen.json()).status_code == 409
    # Lieferant A gewählt → Preis eindeutig → Freigabe möglich
    chosen = leo.put(f"{API}/purchase/proposals/{p['id']}/supplier", json={"partner_id": a["id"]})
    assert chosen.json()["issues"] == [] and chosen.json()["can_release"] is True
    assert release(leo, chosen.json()).status_code == 201
    # nicht zugeordneter Lieferant ist nicht wählbar
    book(
        h["lisa"], "issue", item, einkauf["roh"], 1, reason_id=str(einkauf["reasons"]["Verbrauch"])
    )


def test_bevorzugter_lieferant_und_grenztage(einkauf, db):
    h, item, a, b = einkauf["http"], einkauf["p_item"], einkauf["a"], einkauf["b"]
    leo = h["leo"]
    # B gilt genau bis heute (Grenztag zählt) und ist bevorzugt
    assert (
        leo.post(
            f"{API}/purchase/items/{item['id']}/suppliers",
            json={
                "partner_id": b["id"],
                "valid_from": str(TODAY - timedelta(days=5)),
                "valid_until": str(TODAY),
                "preferred": True,
                "lead_time_days": 1,
            },
        ).status_code
        == 201
    )
    leo.post(
        f"{API}/items/{item['id']}/prices",
        json={"kind": "purchase", "partner_id": b["id"], "price": "1.80", "valid_from": str(TODAY)},
    )
    book(leo, "initial", item, einkauf["roh"], 8)
    p = proposal_for(leo, item)
    assert p["partner_id"] == b["id"] and p["issues"] == []
    assert p["price"]["unit_price"] == "1.8"
    # Datum vor Start: unzulässig; Kunde statt Lieferant: unzulässig
    bad = leo.post(
        f"{API}/purchase/items/{item['id']}/suppliers",
        json={
            "partner_id": a["id"],
            "valid_from": str(TODAY),
            "valid_until": str(YESTERDAY),
        },
    )
    assert bad.status_code == 422
    customer = leo.post(
        f"{API}/purchase/items/{item['id']}/suppliers",
        json={"partner_id": einkauf["customer"]["id"], "valid_from": str(TODAY)},
    )
    assert customer.status_code == 422
    overlap = leo.post(
        f"{API}/purchase/items/{item['id']}/suppliers",
        json={"partner_id": a["id"], "valid_from": str(TODAY + timedelta(days=3))},
    )
    assert overlap.status_code == 409
    # Nur Einkaufsteile
    other = leo.post(
        f"{API}/purchase/items/{einkauf['beutel']['id']}/suppliers",
        json={"partner_id": a["id"], "valid_from": str(TODAY)},
    )
    assert other.status_code == 422


def test_zwei_bevorzugte_sind_nicht_eindeutig(einkauf):
    h, item, b = einkauf["http"], einkauf["p_item"], einkauf["b"]
    leo = h["leo"]
    suppliers = leo.get(f"{API}/purchase/items/{item['id']}/suppliers").json()
    a_row = next(s for s in suppliers if s["partner_id"] == einkauf["a"]["id"])
    leo.put(
        f"{API}/purchase/suppliers/{a_row['id']}",
        json={"partner_id": einkauf["a"]["id"], "valid_from": str(TODAY), "preferred": True},
    )
    leo.post(
        f"{API}/purchase/items/{item['id']}/suppliers",
        json={"partner_id": b["id"], "valid_from": str(TODAY), "preferred": True},
    )
    book(leo, "initial", item, einkauf["roh"], 8)
    assert [i["code"] for i in proposal_for(leo, item)["issues"]] == ["supplier_ambiguous"]


# ============================================================ Abnahme 6: Staffeln


def test_abnahme_6_staffel_ab_10_und_preis_festgeschrieben(einkauf, db):
    h, item = einkauf["http"], einkauf["p_item"]
    order = released_order(einkauf)
    line = order["lines"][0]
    assert line["quantity"] == "17"
    assert (line["unit_price"], line["per_quantity"], line["currency"]) == ("1.5", "1", "EUR")
    assert line["expected_date"] == str(P.add_workdays(TODAY, 3))

    # spätere Preisänderung ändert die Bestellung nicht
    prices = h["leo"].get(f"{API}/items/{item['id']}/prices").json()
    tier = next(p for p in prices if p["min_quantity"] == "10")
    changed = h["leo"].put(
        f"{API}/prices/{tier['id']}",
        json={
            "kind": "purchase",
            "partner_id": einkauf["a"]["id"],
            "price": "1.20",
            "currency": "EUR",
            "min_quantity": "10",
            "valid_from": tier["valid_from"],
        },
    )
    assert changed.status_code == 200
    again = h["leo"].get(f"{API}/purchase/orders/{order['id']}").json()
    assert again["lines"][0]["unit_price"] == "1.5"
    pdf = h["leo"].get(f"{API}/purchase/orders/{order['id']}/pdf")
    assert "1,50 EUR" in pdf_text(pdf.content) and "1,20" not in pdf_text(pdf.content)


def test_staffel_unter_mindestmenge_und_gleichrang(einkauf, db):
    h, item, a = einkauf["http"], einkauf["p_item"], einkauf["a"]
    leo = h["leo"]
    # 25 − 18 = 7 Stück → nur Staffel ab 1 erreicht
    book(leo, "initial", item, einkauf["roh"], 9)
    current = leo.get(f"{API}/items/{item['id']}").json()
    leo.patch(
        f"{API}/items/{item['id']}", json={"version": current["version"], "target_stock": "16"}
    )
    p = proposal_for(leo, item)
    assert p["quantity"] == "7" and p["price"]["unit_price"] == "2"
    # künftige Staffel (noch nicht gültig) wird ignoriert
    leo.post(
        f"{API}/items/{item['id']}/prices",
        json={
            "kind": "purchase",
            "partner_id": a["id"],
            "price": "0.10",
            "min_quantity": "5",
            "valid_from": str(TODAY + timedelta(days=1)),
        },
    )
    assert proposal_for(leo, item)["price"]["unit_price"] == "2"
    # zwei gültige Staffeln mit gleicher Mindestmenge → Klärung
    leo.post(
        f"{API}/items/{item['id']}/prices",
        json={
            "kind": "purchase",
            "partner_id": a["id"],
            "price": "1.90",
            "min_quantity": "1",
            "valid_from": str(TODAY),
        },
    )
    p = proposal_for(leo, item)
    assert [i["code"] for i in p["issues"]] == ["price_ambiguous"] and p["can_release"] is False


def test_preise_nur_mit_recht(einkauf):
    h, item = einkauf["http"], einkauf["p_item"]
    book(h["leo"], "initial", item, einkauf["roh"], 8)
    as_storekeeper = proposal_for(h["lisa"], item)
    assert as_storekeeper["price"] is None and as_storekeeper["snapshot"] == {}
    assert as_storekeeper["can_release"] is False
    assert release(h["lisa"], proposal_for(h["leo"], item)).status_code == 403


# ============================================================ Abnahme 7: PDF und E-Mail


def test_abnahme_7_pdf_und_email_getrennt(einkauf, db, mailer):  # noqa: F811
    h = einkauf["http"]
    leo = h["leo"]
    order = released_order(einkauf)

    pdf = leo.get(f"{API}/purchase/orders/{order['id']}/pdf")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    text = pdf_text(pdf.content)
    for expected in (
        order["order_number"],
        TODAY.strftime("%d.%m.%Y"),
        "Muster Schrauben GmbH",
        "Lieferrampe 2",
        "400010 Schraube M6",
        "17",
        "Stk",
        "1,50 EUR",
        P.add_workdays(TODAY, 3).strftime("%d.%m.%Y"),
        "19 %",
        "Summe netto",
        "25,50 EUR",
        "zzgl. USt. 19 % auf 25,50 EUR",
        "4,85 EUR",
        "Gesamtbetrag",
        "30,35 EUR",
        "Zahlungsbedingung",
        "30 Tage netto",
        "Lieferbedingung",
        "frei Haus",
    ):
        assert expected in text, expected
    detail = leo.get(f"{API}/purchase/orders/{order['id']}").json()
    assert detail["pdf_count"] == 1 and detail["mail_status"] == "none"  # PDF ≠ Versand

    # Versandfehler: sichtbarer Fehlerstatus, kein erfolgreicher Versandeintrag
    FakeSMTP.fail = smtplib.SMTPRecipientsRefused({})
    failed = leo.post(f"{API}/purchase/orders/{order['id']}/send", json={})
    assert failed.status_code == 502 and "Empfängeradresse" in failed.json()["detail"]
    detail = leo.get(f"{API}/purchase/orders/{order['id']}").json()
    assert detail["mail_status"] == "error"
    mails = [e for e in detail["events"] if e["kind"] == "mail"]
    assert [m["status"] for m in mails] == ["error"]
    assert FakeSMTP.sent == []

    # erneuter Versuch gelingt
    FakeSMTP.fail = None
    sent = leo.post(f"{API}/purchase/orders/{order['id']}/send", json={})
    assert sent.status_code == 200, sent.text
    assert sent.json()["mail_status"] == "sent"
    assert [e["status"] for e in sent.json()["events"] if e["kind"] == "mail"] == ["ok", "error"]
    message = FakeSMTP.sent[0]
    assert message["To"] == "bestellung@example.org"
    assert message["Subject"] == f"Bestellung {order['order_number']}"
    assert message["Auto-Submitted"] is None
    attachments = list(message.iter_attachments())
    assert attachments[0].get_filename() == f"Bestellung-{order['order_number']}.pdf"
    assert attachments[0].get_content().startswith(b"%PDF")

    # keine Adressen im Prüfprotokoll (SEC-003)
    audits = db.execute(
        select(AuditEvent).where(AuditEvent.action == "erp.purchase.mail")
    ).scalars()
    assert all("example.org" not in str(a.details) for a in audits)


def test_email_ohne_adresse_und_ohne_recht(einkauf, db, mailer):  # noqa: F811
    h = einkauf["http"]
    leo = h["leo"]
    order = released_order(einkauf)
    # Lagerist darf weder PDF noch E-Mail
    assert h["lisa"].get(f"{API}/purchase/orders/{order['id']}/pdf").status_code == 403
    assert h["lisa"].post(f"{API}/purchase/orders/{order['id']}/send", json={}).status_code == 403
    assert h["anna"].get(f"{API}/purchase/orders/{order['id']}").status_code == 403
    # ungültige abweichende Adresse
    bad = leo.post(f"{API}/purchase/orders/{order['id']}/send", json={"to": "kein-mail"})
    assert bad.status_code == 422
    # Lieferant ohne E-Mail-Adresse
    db.execute(ErpPurchaseOrder.__table__.update().values(supplier_email=None))
    from app.erp.models import ErpPartner

    db.execute(ErpPartner.__table__.update().values(email=None))
    db.commit()
    missing = leo.post(f"{API}/purchase/orders/{order['id']}/send", json={})
    assert missing.status_code == 422
    detail = leo.get(f"{API}/purchase/orders/{order['id']}").json()
    assert detail["mail_status"] == "error"
    # abweichende Adresse angeben
    ok = leo.post(f"{API}/purchase/orders/{order['id']}/send", json={"to": "info@example.org"})
    assert ok.status_code == 200 and FakeSMTP.sent[-1]["To"] == "info@example.org"


def test_mail_ausgeschaltet_gibt_fehlerstatus(einkauf, db):
    order = released_order(einkauf)
    response = einkauf["http"]["leo"].post(f"{API}/purchase/orders/{order['id']}/send", json={})
    assert response.status_code == 502 and "ausgeschaltet" in response.json()["detail"]
    events = db.execute(select(ErpPurchaseOrderEvent)).scalars().all()
    assert [(e.kind, e.status, e.error_code) for e in events] == [("mail", "error", "disabled")]


def test_liefertermin_manuell_anpassen(einkauf):
    h = einkauf["http"]
    order = released_order(einkauf)
    line = order["lines"][0]
    new = str(TODAY + timedelta(days=20))
    changed = h["leo"].patch(
        f"{API}/purchase/order-lines/{line['id']}", json={"expected_date": new}
    )
    assert changed.status_code == 200 and changed.json()["lines"][0]["expected_date"] == new
    too_early = h["leo"].patch(
        f"{API}/purchase/order-lines/{line['id']}",
        json={"expected_date": str(TODAY - timedelta(days=1))},
    )
    assert too_early.status_code == 422
    assert (
        h["lisa"]
        .patch(f"{API}/purchase/order-lines/{line['id']}", json={"expected_date": new})
        .status_code
        == 403
    )


def test_arbeitstage():
    friday = date(2026, 11, 27)
    assert friday.weekday() == 4
    assert P.add_workdays(friday, 0) == friday
    assert P.add_workdays(friday, 1) == date(2026, 11, 30)  # Montag
    assert P.add_workdays(friday, 5) == date(2026, 12, 4)
    assert P.add_workdays(date(2026, 11, 28), 1) == date(2026, 11, 30)  # Samstag → Montag


# ============================================================ Abnahme 8: Wareneingang


def receive(http, order, quantity, bin_id, note="LS-1001", key=None, **extra):
    body = {
        "delivery_date": str(TODAY),
        "delivery_note": note,
        "lines": [
            {"order_line_id": order["lines"][0]["id"], "quantity": str(quantity), "bin_id": bin_id}
        ],
        **extra,
    }
    if key:
        body["idempotency_key"] = key
    return http.post(f"{API}/purchase/orders/{order['id']}/receipts", json=body)


def test_abnahme_8_teillieferung_und_rest(einkauf, db):
    h, item, roh = einkauf["http"], einkauf["p_item"], einkauf["roh"]
    lisa = h["lisa"]
    order = released_order(einkauf)
    before = qty(db, item, roh)

    first = receive(lisa, order, 6, roh, note="LS-1001", key="we-test-0001")
    assert first.status_code == 201, first.text
    receipt = first.json()
    assert receipt["receipt_number"] == f"WE-{TODAY.year}-00001"
    assert qty(db, item, roh) == before + 6
    detail = h["leo"].get(f"{API}/purchase/orders/{order['id']}").json()
    assert detail["status"] == "partial" and detail["status_label"] == "Teilweise geliefert"
    line = detail["lines"][0]
    assert (line["quantity"], line["received"], line["open"]) == ("17", "6", "11")
    # Doppelte Ausführung (gleicher Schlüssel) bucht nicht erneut
    repeat = receive(lisa, order, 6, roh, note="LS-1001", key="we-test-0001")
    assert repeat.status_code == 200 and repeat.json()["id"] == receipt["id"]
    assert qty(db, item, roh) == before + 6

    # Lieferschein am konkreten Wareneingang ablegen und wieder abrufen
    up = lisa.post(
        f"{API}/purchase/receipts/{receipt['id']}/documents",
        files={"file": ("Lieferschein-1001.pdf", SMALL_PDF, "application/pdf")},
    )
    assert up.status_code == 201, up.text
    doc = up.json()["documents"][0]
    assert doc["filename"] == "Lieferschein-1001.pdf"
    got = h["rita"].get(f"{API}/purchase/receipts/{receipt['id']}/documents/{doc['id']}")
    assert got.status_code == 200 and got.content == SMALL_PDF
    assert got.headers["cache-control"] == "private, no-store"

    # Mehrmenge über die offenen 11 hinaus → verständliche Meldung
    over = receive(lisa, order, 12, roh, note="LS-1002")
    assert over.status_code == 422
    assert "nur noch 11 offen" in over.json()["detail"] and "Mehrmengen" in over.json()["detail"]

    # Rest von 11 → vollständig geliefert
    rest = receive(lisa, order, 11, roh, note="LS-1002", key="we-test-0002")
    assert rest.status_code == 201
    detail = h["leo"].get(f"{API}/purchase/orders/{order['id']}").json()
    assert detail["status"] == "received" and detail["status_label"] == "Vollständig geliefert"
    assert detail["lines"][0]["open"] == "0"
    assert [r["delivery_note"] for r in detail["receipts"]] == ["LS-1001", "LS-1002"]
    assert len(detail["receipts"][0]["documents"]) == 1
    assert detail["receipts"][1]["documents"] == []
    assert qty(db, item, roh) == before + 17
    # keine offenen Bestellungen mehr; Bestand 25 = Soll → kein Vorschlag
    assert h["leo"].get(f"{API}/purchase/orders?state=open").json() == []
    assert open_count(db, item) == 0
    # weitere Buchung auf geschlossene Bestellung abgewiesen
    assert receive(lisa, order, 1, roh, note="LS-1003").status_code == 409


def test_wareneingang_rechte_lager_und_belege(einkauf, db):
    h, b = einkauf["http"], einkauf["bins"]
    order = released_order(einkauf)
    # Prüfer darf nicht buchen, Doku-Konto gar nichts
    assert receive(h["rita"], order, 1, einkauf["roh"]).status_code == 403
    assert receive(h["anna"], order, 1, einkauf["roh"]).status_code == 403
    # Lisa sieht FW nicht → Lagerplatz unbekannt
    assert receive(h["lisa"], order, 1, b["FW/STANDARD"]).status_code == 404
    # Lieferdatum in der Zukunft
    future = receive(h["lisa"], order, 1, einkauf["roh"], delivery_date=str(TODAY + timedelta(1)))
    assert future.status_code == 422
    # fremde Position
    foreign = h["lisa"].post(
        f"{API}/purchase/orders/{order['id']}/receipts",
        json={
            "delivery_date": str(TODAY),
            "delivery_note": "LS-9",
            "lines": [
                {"order_line_id": str(uuid.uuid4()), "quantity": "1", "bin_id": einkauf["roh"]}
            ],
        },
    )
    assert foreign.status_code == 422
    receipt = receive(h["lisa"], order, 2, einkauf["roh"]).json()
    # unzulässige Datei
    bad = h["lisa"].post(
        f"{API}/purchase/receipts/{receipt['id']}/documents",
        files={"file": ("lieferschein.exe", b"MZ\x90\x00", "application/octet-stream")},
    )
    assert bad.status_code == 422
    assert (
        h["rita"]
        .post(
            f"{API}/purchase/receipts/{receipt['id']}/documents",
            files={"file": ("a.pdf", SMALL_PDF, "application/pdf")},
        )
        .status_code
        == 403
    )
    up = (
        h["lisa"]
        .post(
            f"{API}/purchase/receipts/{receipt['id']}/documents",
            files={"file": ("a.pdf", SMALL_PDF, "application/pdf")},
        )
        .json()
    )
    doc_id = up["documents"][0]["id"]
    # Beleg nur über seinen eigenen Wareneingang abrufbar
    other = receive(h["lisa"], order, 1, einkauf["roh"], note="LS-2").json()
    wrong = h["leo"].get(f"{API}/purchase/receipts/{other['id']}/documents/{doc_id}")
    assert wrong.status_code == 404
    assert (
        h["anna"].get(f"{API}/purchase/receipts/{receipt['id']}/documents/{doc_id}").status_code
        == 403
    )


def test_wareneingang_storno_nur_im_einkauf(einkauf, db):
    h, item, roh = einkauf["http"], einkauf["p_item"], einkauf["roh"]
    order = released_order(einkauf)
    receipt = receive(h["lisa"], order, 6, roh).json()
    movement = db.execute(
        select(ErpGoodsReceipt.movement_id).where(ErpGoodsReceipt.id == uuid.UUID(receipt["id"]))
    ).scalar_one()
    journal = h["leo"].post(f"{API}/stock/movements/{movement}/reverse")
    assert journal.status_code == 409 and receipt["receipt_number"] in journal.json()["detail"]
    # fremde Person, kein Recht auf beliebige Stornos
    assert h["lars"].post(f"{API}/purchase/receipts/{receipt['id']}/reverse").status_code == 403
    done = h["lisa"].post(f"{API}/purchase/receipts/{receipt['id']}/reverse")
    assert done.status_code == 200, done.text
    assert done.json()["reversed_at"] is not None
    detail = h["leo"].get(f"{API}/purchase/orders/{order['id']}").json()
    assert detail["status"] == "ordered" and detail["lines"][0]["open"] == "17"
    assert qty(db, item, roh) == Decimal(8)
    assert h["lisa"].post(f"{API}/purchase/receipts/{receipt['id']}/reverse").status_code == 409


def test_rechte_einkauf(einkauf):
    h, item = einkauf["http"], einkauf["p_item"]
    assert h["anna"].get(f"{API}/purchase/proposals").status_code == 403
    assert h["rita"].get(f"{API}/purchase/proposals").status_code == 200
    assert h["rita"].post(f"{API}/purchase/proposals/check").status_code == 403
    assert (
        h["lisa"]
        .post(
            f"{API}/purchase/items/{item['id']}/suppliers",
            json={"partner_id": einkauf["b"]["id"], "valid_from": str(TODAY)},
        )
        .status_code
        == 403
    )
    assert (
        h["lisa"].put(f"{API}/purchase/settings", json={"delivery_address": "x"}).status_code == 403
    )
    assert (
        h["lisa"].get(f"{API}/purchase/settings").json()["delivery_address"].startswith("Werkstatt")
    )


# ============================================================ Ergänzungen: Steuersatz, Belegarten


def test_steuersatz_fehlt_sperrt_freigabe_und_wird_festgeschrieben(einkauf, db):
    h, item = einkauf["http"], einkauf["p_item"]
    leo, erik = h["leo"], h["erik"]
    current = leo.get(f"{API}/items/{item['id']}").json()
    assert current["tax_rate"] == "Regelsatz 19 %"
    leo.patch(
        f"{API}/items/{item['id']}", json={"version": current["version"], "tax_rate_id": None}
    )
    book(leo, "initial", item, einkauf["roh"], 8)
    p = proposal_for(leo, item)
    assert [i["code"] for i in p["issues"]] == ["no_tax_rate"] and p["can_release"] is False
    assert release(leo, p).status_code == 409
    current = leo.get(f"{API}/items/{item['id']}").json()
    leo.patch(
        f"{API}/items/{item['id']}",
        json={"version": current["version"], "tax_rate_id": einkauf["rate"]["id"]},
    )
    p = proposal_for(leo, item)
    assert p["snapshot"]["tax_rate"] == "19"
    order = release(leo, p).json()
    assert order["lines"][0]["tax_rate"] == "19"
    assert (order["payment_terms"], order["shipping_terms"], order["payment_method"]) == (
        "30 Tage netto",
        "frei Haus",
        "Überweisung",
    )
    # spätere Änderung des Satzes oder der Konditionen ändert die Bestellung nicht
    erik.patch(f"{API}/tax-rates/{einkauf['rate']['id']}", json={"rate": "16"})
    terms = erik.get(f"{API}/partner-terms").json()
    payment = next(t for t in terms if t["name"] == "30 Tage netto")
    erik.patch(f"{API}/partner-terms/{payment['id']}", json={"name": "14 Tage 2 % Skonto"})
    again = leo.get(f"{API}/purchase/orders/{order['id']}").json()
    assert again["lines"][0]["tax_rate"] == "19" and again["payment_terms"] == "30 Tage netto"


def test_steuerausweis_brutto_und_mehrere_saetze():
    from app.reports.erp_pdf import OrderLineData, tax_summary

    def line(price, rate, mode="net", qty="10"):
        return OrderLineData(
            1,
            "1",
            "x",
            None,
            Decimal(qty),
            "Stk",
            Decimal(price),
            Decimal(1),
            "EUR",
            mode,
            Decimal(rate),
            TODAY,
        )

    summary = tax_summary([line("1.00", "19"), line("2.00", "7"), line("1.19", "19", "gross")])
    # 19 %: 10,00 netto + 11,90 brutto (= 10,00 netto) → 20,00 netto, 3,80 USt.
    assert summary["EUR"] == [
        (Decimal(19), Decimal("20.00"), Decimal("3.80")),
        (Decimal(7), Decimal("20.00"), Decimal("1.40")),
    ]


def test_steuersaetze_katalog_rechte_und_pruefung(einkauf):
    h = einkauf["http"]
    assert h["lisa"].post(f"{API}/tax-rates", json={"name": "X", "rate": "5"}).status_code == 403
    assert (
        h["erik"].post(f"{API}/tax-rates", json={"name": "Zu hoch", "rate": "100"}).status_code
        == 422
    )
    dup = h["erik"].post(f"{API}/tax-rates", json={"name": "Regelsatz 19 %", "rate": "19"})
    assert dup.status_code == 409
    rates = h["lisa"].get(f"{API}/tax-rates").json()
    assert {r["name"]: r["usage"] for r in rates}["Regelsatz 19 %"] == 1
    # deaktivierter Satz lässt sich neuen Artikeln nicht zuordnen
    reduced = next(r for r in rates if r["code"] == "7")
    h["erik"].patch(f"{API}/tax-rates/{reduced['id']}", json={"is_active": False})
    item = einkauf["p_item"]
    current = h["leo"].get(f"{API}/items/{item['id']}").json()
    bad = h["leo"].patch(
        f"{API}/items/{item['id']}",
        json={"version": current["version"], "tax_rate_id": reduced["id"]},
    )
    assert bad.status_code == 422 and "Steuersatz" in bad.json()["detail"]


def test_csv_import_steuersatz(einkauf, db):
    leo = einkauf["http"]["leo"]
    text = "Artikelnummer;Steuersatz\n400010;7 %\n"

    def preview(body):
        return leo.post(
            f"{API}/imports/items/preview", files={"file": ("a.csv", body.encode(), "text/csv")}
        ).json()

    ok = preview(text)
    assert ok["counts"]["error"] == 0, ok
    assert preview("Artikelnummer;Steuersatz\n400010;12\n")["counts"]["error"] == 1


def test_belegarten_am_wareneingang(einkauf, db):
    h = einkauf["http"]
    order = released_order(einkauf)
    receipt = receive(h["lisa"], order, 6, einkauf["roh"]).json()
    for kind, name in (("delivery_note", "LS.pdf"), ("customs", "Zoll.pdf")):
        up = h["lisa"].post(
            f"{API}/purchase/receipts/{receipt['id']}/documents",
            data={"kind": kind},
            files={"file": (name, SMALL_PDF, "application/pdf")},
        )
        assert up.status_code == 201, up.text
    docs = up.json()["documents"]
    assert [(d["kind_label"], d["filename"]) for d in docs] == [
        ("Lieferschein", "LS.pdf"),
        ("Zollpapier", "Zoll.pdf"),
    ]
    bad = h["lisa"].post(
        f"{API}/purchase/receipts/{receipt['id']}/documents",
        data={"kind": "geheim"},
        files={"file": ("x.pdf", SMALL_PDF, "application/pdf")},
    )
    assert bad.status_code == 422
