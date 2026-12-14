"""VAMIREO.erp 0.28.0: Auftragsbearbeitung – Angebote und Grundlagen.

Rolle Auftragsbearbeitung, Ansprechpartner, Firmendaten, Textbausteine, Freilager,
Journalsperre; Angebote mit Preisfindung, Rabatten, Steuer, Ausgabe und PDF.
Alle Beträge sind von Hand nachgerechnet. Nur synthetische Daten.
"""

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.erp import sales as S
from app.erp.models import ErpStockMovement, ErpUnit
from app.models import AuditEvent, Role
from tests import factories as f
from tests.conftest import IS_POSTGRES
from tests.test_erp_buchungen import API, book, lager  # noqa: F401
from tests.test_erp_stuecklisten import pdf_text

TODAY = date.today()
SALES = f"{API}/sales"


@pytest.fixture
def verkauf(lager, db, make_client):  # noqa: F811
    """Kunden K (netto, Preisgruppe Wiederverkäufer, Kundenpreis) und P (brutto), Artikel
    A (7 %) und B (19 %) mit Standard-, Gruppen-, Kunden- und Staffelpreisen."""
    h = dict(lager["http"])
    f.user(db, "sven", Role.ERP_SALES)
    h["sven"] = make_client()
    f.login(h["sven"], "sven")
    erik, leo = h["erik"], h["leo"]
    stk = db.execute(select(ErpUnit).where(ErpUnit.code == "Stk")).scalar_one()

    def rate(name, value):
        # In PostgreSQL legt Migration 0024 die Sätze an (erster Test der Sitzung)
        existing = {r["name"]: r for r in erik.get(f"{API}/tax-rates").json()}
        if name in existing:
            return existing[name]
        return erik.post(f"{API}/tax-rates", json={"name": name, "rate": value}).json()

    r19 = rate("Regelsatz 19 %", "19")
    r7 = rate("Ermäßigt 7 %", "7")
    group = leo.post(f"{API}/price-groups", json={"name": "Wiederverkäufer", "kind": "sale"}).json()
    terms = {
        kind: erik.post(f"{API}/partner-terms", json={"kind": kind, "name": name}).json()["id"]
        for kind, name in (("payment_terms", "14 Tage netto"), ("shipping_terms", "frei Haus"))
    }
    k = leo.post(
        f"{API}/partners",
        json={
            "partner_number": "0815",
            "name": "Weltladen Musterstadt",
            "is_customer": True,
            "street": "Markt",
            "house_number": "3",
            "postal_code": "06484",
            "city": "Musterstadt",
            "price_group_id": group["id"],
            "payment_terms_id": terms["payment_terms"],
            "shipping_terms_id": terms["shipping_terms"],
        },
    )
    assert k.status_code == 201, k.text
    p = leo.post(
        f"{API}/partners",
        json={
            "partner_number": "0816",
            "name": "Monika Meyer",
            "is_customer": True,
            "price_display": "gross",
            "default_discount_percent": "5",
        },
    ).json()
    supplier = leo.post(
        f"{API}/partners", json={"partner_number": "L-1", "name": "Lieferant", "is_supplier": True}
    ).json()

    def item(number, name, rate):
        return leo.post(
            f"{API}/items",
            json={
                "item_number": number,
                "name1": name,
                "item_type": "manufactured",
                "unit_id": str(stk.id),
                "tax_rate_id": rate["id"],
            },
        ).json()

    a = item("300010", "Hausmischung 250 g", r7)
    b = item("500010", "Geschenkset Kaffee", r19)

    def price(it, value, **extra):
        body = {"kind": "sale", "price": value, "valid_from": str(TODAY - timedelta(days=30))}
        response = leo.post(f"{API}/items/{it['id']}/prices", json={**body, **extra})
        assert response.status_code == 201, response.text

    price(a, "6.90")
    price(a, "6.50", min_quantity="10")
    price(a, "6.20", partner_id=k.json()["id"])
    price(b, "19.90")
    price(b, "15.00", price_group_id=group["id"])
    return {
        **lager,
        "http": h,
        "k": k.json(),
        "p": p,
        "supplier": supplier,
        "a": a,
        "b": b,
        "r7": r7,
        "r19": r19,
        "group": group,
    }


def new_quote(http, partner):
    response = http.post(f"{SALES}/quotes", json={"partner_id": partner["id"]})
    assert response.status_code == 201, response.text
    return response.json()


def body(quote, lines, **extra):
    data = {
        "partner_id": quote["partner_id"],
        "contact_id": quote["contact_id"],
        "quote_date": quote["quote_date"],
        "valid_until": quote["valid_until"],
        "price_mode": quote["price_mode"],
        "discount_percent": quote["discount_percent"],
        "discount_amount": quote["discount_amount"],
        "lines": lines,
        **extra,
    }
    return data


def save(http, quote, lines, **extra):
    response = http.put(
        f"{SALES}/quotes/{quote['id']}",
        json={**body(quote, lines, **extra), "version": quote["version"]},
    )
    assert response.status_code == 200, response.text
    return response.json()


# ============================================================ Grundlagen


def test_rolle_auftragsbearbeitung_und_rechte(verkauf):
    h, k = verkauf["http"], verkauf["k"]
    me = h["sven"].get("/api/auth/me").json()
    assert "erp.sales.quotes" in me["permissions"] and "erp.items.read" in me["permissions"]
    assert "erp.stock.post" not in me["permissions"]
    assert h["sven"].post(f"{SALES}/quotes", json={"partner_id": k["id"]}).status_code == 201
    # Lager darf keine Angebote, Revision nur lesen, Doku-Konto gar nichts
    assert h["lisa"].get(f"{SALES}/quotes").status_code == 403
    assert h["rita"].get(f"{SALES}/quotes").status_code == 200
    assert h["rita"].post(f"{SALES}/quotes", json={"partner_id": k["id"]}).status_code == 403
    assert h["anna"].get(f"{SALES}/quotes").status_code == 403
    # Lieferant ist kein Kunde
    supplier = h["sven"].post(f"{SALES}/quotes", json={"partner_id": verkauf["supplier"]["id"]})
    assert supplier.status_code == 422


def test_ansprechpartner(verkauf):
    h, k = verkauf["http"], verkauf["k"]
    url = f"{API}/partners/{k['id']}/contacts"
    first = h["sven"].post(
        url,
        json={
            "salutation": "Frau",
            "first_name": "Erika",
            "last_name": "Muster",
            "function": "Einkauf",
            "email": "einkauf@example.org",
            "is_primary": True,
        },
    )
    assert first.status_code == 201, first.text
    second = h["sven"].post(url, json={"last_name": "Beispiel", "is_primary": True}).json()
    primaries = [c for c in second if c["is_primary"]]
    assert [c["last_name"] for c in primaries] == ["Beispiel"]  # nur einer ist Standard
    assert first.json()[0]["full_name"] == "Frau Erika Muster"
    bad = h["sven"].post(url, json={"last_name": "X", "email": "kein-mail"})
    assert bad.status_code == 422
    inactive_primary = h["sven"].post(
        url, json={"last_name": "Y", "is_primary": True, "is_active": False}
    )
    assert inactive_primary.status_code == 422
    assert h["lisa"].post(url, json={"last_name": "Z"}).status_code == 403
    # Standard-Ansprechpartner wird im neuen Angebot vorgeschlagen
    quote = new_quote(h["sven"], k)
    assert quote["contact_name"] == "Beispiel"


def test_kundenfelder_pruefen(verkauf):
    h, k = verkauf["http"], verkauf["k"]
    current = h["leo"].get(f"{API}/partners/{k['id']}").json()
    assert current["price_group_id"] == verkauf["group"]["id"] and current["price_display"] == "net"
    purchase_group = (
        h["leo"].post(f"{API}/price-groups", json={"name": "Einkauf", "kind": "purchase"}).json()
    )
    payload = {k2: v for k2, v in current.items() if k2 not in ("id",)}
    bad = h["leo"].put(
        f"{API}/partners/{k['id']}", json={**payload, "price_group_id": purchase_group["id"]}
    )
    assert bad.status_code == 422
    assert (
        h["leo"]
        .put(f"{API}/partners/{k['id']}", json={**payload, "default_discount_percent": "101"})
        .status_code
        == 422
    )


def test_firmendaten(verkauf):
    h = verkauf["http"]
    data = {
        "name": "Lebenshilfe Musterkreis gGmbH",
        "name2": "Kaffeerösterei Kaffeewerk",
        "street": "Industrieweg 7",
        "postal_code": "06484",
        "city": "Musterstadt",
        "iban": "DE02 1203 0000 0000 2020 51",
        "bic": "BYLADEM1001",
        "vat_id": "DE123456789",
        "register_court": "Amtsgericht Musterstadt",
        "register_number": "HRB 0815",
        "managing_directors": "Max Mustermann",
        "quote_validity_days": 14,
    }
    assert h["sven"].put(f"{SALES}/company", json=data).status_code == 403
    saved = h["erik"].put(f"{SALES}/company", json=data)
    assert saved.status_code == 200, saved.text
    assert saved.json()["iban"] == "DE02120300000000202051"
    assert h["sven"].get(f"{SALES}/company").json()["name2"] == "Kaffeerösterei Kaffeewerk"
    assert h["erik"].put(f"{SALES}/company", json={**data, "iban": "kaputt"}).status_code == 422
    quote = new_quote(h["sven"], verkauf["k"])
    assert quote["valid_until"] == str(TODAY + timedelta(days=14))


def test_textbausteine(verkauf):
    h = verkauf["http"]
    created = h["sven"].post(
        f"{SALES}/texts",
        json={"kind": "header", "name": "Standard", "text": "Vielen Dank für Ihre Anfrage."},
    )
    assert created.status_code == 201
    assert (
        h["sven"]
        .post(f"{SALES}/texts", json={"kind": "header", "name": "standard", "text": "x"})
        .status_code
        == 409
    )
    assert (
        h["sven"]
        .post(f"{SALES}/texts", json={"kind": "footer", "name": "Standard", "text": "Gruß"})
        .status_code
        == 201
    )
    assert (
        h["lisa"]
        .post(f"{SALES}/texts", json={"kind": "line", "name": "a", "text": "b"})
        .status_code
        == 403
    )
    texts = h["rita"].get(f"{SALES}/texts").json()
    assert {(t["kind_label"], t["name"]) for t in texts} == {
        ("Kopftext", "Standard"),
        ("Schlusstext", "Standard"),
    }


def test_freilager_kennzeichnen(verkauf, db):
    h, wh = verkauf["http"], verkauf["wh"]
    url = f"{API}/warehouses/{wh['ROH']['id']}/free-warehouse"
    body = {
        "is_free_warehouse": True,
        "free_warehouse_reference": "Az. V 1234-B",
        "customs_office": "Hauptzollamt Musterstadt",
    }
    assert h["leo"].put(url, json=body).status_code == 403
    assert h["erik"].put(url, json={"is_free_warehouse": True}).status_code == 422
    past = h["erik"].put(url, json={**body, "free_warehouse_since": str(TODAY - timedelta(1))})
    assert past.status_code == 422 and "Vergangenheit" in past.json()["detail"]
    ok = h["erik"].put(url, json=body)
    assert ok.status_code == 200, ok.text
    assert ok.json()["is_free_warehouse"] is True and ok.json()["free_warehouse_since"] == str(
        TODAY
    )
    listed = {w["code"]: w for w in h["lisa"].get(f"{API}/warehouses").json()}
    assert listed["ROH"]["free_warehouse_reference"] == "Az. V 1234-B"
    off = h["erik"].put(url, json={"is_free_warehouse": False})
    assert off.json()["is_free_warehouse"] is False and off.json()["customs_office"] is None
    actions = (
        db.execute(
            select(AuditEvent.action).where(AuditEvent.action == "erp.warehouse.free_warehouse")
        )
        .scalars()
        .all()
    )
    assert len(actions) == 2


@pytest.mark.skipif(not IS_POSTGRES, reason="Trigger existiert nur in PostgreSQL")
def test_bewegungsjournal_ist_unveraenderlich(verkauf, db):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    h, b = verkauf["http"], verkauf["bins"]
    assert book(h["leo"], "initial", verkauf["item"], b["ROH/STANDARD"], 5).status_code == 201
    with pytest.raises(DBAPIError):
        db.execute(text("UPDATE erp_stock_movements SET note = 'manipuliert'"))
    db.rollback()
    with pytest.raises(DBAPIError):
        db.execute(text("DELETE FROM erp_stock_movement_lines"))
    db.rollback()
    assert db.execute(select(ErpStockMovement)).scalars().first() is not None


# ============================================================ Angebote


def test_angebot_vorschlaege_aus_dem_kunden(verkauf):
    h, p = verkauf["http"], verkauf["p"]
    quote = new_quote(h["sven"], p)
    assert quote["quote_number"] == f"AN-{TODAY.year}-00001"
    assert quote["status"] == "draft" and quote["status_label"] == "Entwurf"
    assert quote["price_mode"] == "gross" and quote["discount_percent"] == "5"
    assert quote["valid_until"] == str(TODAY + timedelta(days=30))
    assert quote["can_edit"] is True and quote["can_issue"] is False


def test_angebot_preisfindung_rabatte_und_steuer_netto(verkauf):
    """Kunde K (netto): A 10 × Kundenpreis 6,20 − 10 % = 55,80 (7 %);
    B 3 × Gruppenpreis 15,00 − 5,00 € = 40,00 (19 %); Freitext; Gesamtrabatt 2 % = 1,92,
    anteilig 0,80 auf 19 % und 1,12 auf 7 %.
    7 %: 54,68 + 3,83 = 58,51 · 19 %: 39,20 + 7,45 = 46,65 · Summe 93,88 + 11,28 = 105,16"""
    h, k, a, b = verkauf["http"], verkauf["k"], verkauf["a"], verkauf["b"]
    quote = new_quote(h["sven"], k)
    lines = [
        {"kind": "item", "item_id": a["id"], "quantity": "10", "discount_percent": "10"},
        {"kind": "text", "description": "Lieferung in Mehrwegkisten."},
        {"kind": "item", "item_id": b["id"], "quantity": "3", "discount_amount": "5.00"},
    ]
    saved = save(h["sven"], quote, lines, discount_percent="2", header_text="Gern bieten wir an:")
    assert [(x["price_source"], x["unit_price"], x["line_total"]) for x in saved["lines"]] == [
        ("Kundenpreis", "6.2", "55.8"),
        (None, None, None),
        ("Preisgruppe Wiederverkäufer", "15", "40"),
    ]
    t = saved["totals"]
    assert (t["subtotal"], t["discount_total"]) == ("95.8", "1.92")
    assert [(x["rate"], x["net"], x["tax"], x["gross"]) for x in t["taxes"]] == [
        ("19", "39.2", "7.45", "46.65"),
        ("7", "54.68", "3.83", "58.51"),
    ]
    assert (t["net_total"], t["tax_total"], t["gross_total"]) == ("93.88", "11.28", "105.16")
    assert saved["can_issue"] is True
    # Vorschau rechnet identisch, ohne zu speichern
    preview = (
        h["sven"]
        .post(f"{SALES}/quotes/calculate", json=body(saved, lines, discount_percent="2"))
        .json()
    )
    assert preview["gross_total"] == "105.16"


def test_angebot_wie_aus_der_oberflaeche(verkauf):
    """Die Oberfläche schickt leere Felder als Leertext bzw. null mit (Fehler aus der Vorschau)."""
    h, k, a = verkauf["http"], verkauf["k"], verkauf["a"]
    quote = new_quote(h["sven"], k)
    lines = [
        {
            "kind": "item",
            "description": "",
            "item_id": a["id"],
            "quantity": "10",
            "unit_price": None,
            "per_quantity": None,
            "discount_percent": None,
            "discount_amount": None,
            "tax_rate_id": None,
        },
        {"kind": "text", "description": "", "item_id": None, "quantity": None},
    ]
    preview = h["sven"].post(f"{SALES}/quotes/calculate", json=body(quote, lines, header_text=""))
    assert preview.status_code == 200, preview.text
    assert preview.json()["lines"][0]["description"] == "Hausmischung 250 g"
    assert "Freitextzeile ohne Text." in " ".join(preview.json()["problems"])
    saved = save(h["sven"], quote, lines, header_text="", customer_reference="")
    assert saved["lines"][0]["line_total"] == "62" and saved["header_text"] is None


def test_angebot_brutto_staffel_und_manueller_preis(verkauf):
    """Kunde P (brutto, 5 % Standardrabatt): A 12 Stk → Staffel ab 10: 6,50 netto = 6,955
    brutto → 83,46; manueller Preis bleibt; Rabatt 5 % = 4,17 → 79,29 brutto,
    netto 79,29 / 1,07 = 74,10, USt. 5,19."""
    h, p, a = verkauf["http"], verkauf["p"], verkauf["a"]
    quote = new_quote(h["sven"], p)
    saved = save(h["sven"], quote, [{"kind": "item", "item_id": a["id"], "quantity": "12"}])
    line = saved["lines"][0]
    assert (line["price_source"], line["unit_price"], line["line_total"]) == (
        "Standardpreis",
        "6.955",
        "83.46",
    )
    t = saved["totals"]
    assert (t["discount_total"], t["gross_total"], t["net_total"], t["tax_total"]) == (
        "4.17",
        "79.29",
        "74.1",
        "5.19",
    )
    # weniger als 10 Stück → normale Staffel (6,90 netto = 7,383 brutto)
    saved = save(h["sven"], saved, [{"kind": "item", "item_id": a["id"], "quantity": "2"}])
    assert saved["lines"][0]["unit_price"] == "7.383"
    # manueller Preis bleibt auch beim Neuladen
    saved = save(
        h["sven"], saved, [{"kind": "item", "item_id": a["id"], "quantity": "2", "unit_price": "7"}]
    )
    again = h["sven"].get(f"{SALES}/quotes/{saved['id']}").json()
    assert (again["lines"][0]["price_source"], again["lines"][0]["unit_price"]) == ("manuell", "7")


def test_angebot_klaerungen_sperren_ausgabe(verkauf):
    h, k, a = verkauf["http"], verkauf["k"], verkauf["a"]
    leo = h["leo"]
    item = leo.post(
        f"{API}/items",
        json={
            "item_number": "X-1",
            "name1": "Ohne Preis",
            "item_type": "manufactured",
            "unit_id": verkauf["a"]["unit_id"],
        },
    ).json()
    quote = new_quote(h["sven"], k)
    saved = save(
        h["sven"],
        quote,
        [
            {"kind": "item", "item_id": item["id"], "quantity": "1"},
            {"kind": "item", "item_id": a["id"], "quantity": "1", "discount_amount": "99"},
        ],
    )
    problems = " ".join(saved["totals"]["problems"])
    assert "Kein Steuersatz" in problems and "Rabattbetrag" in problems
    assert saved["can_issue"] is False
    issued = h["sven"].post(f"{SALES}/quotes/{saved['id']}/issue")
    assert issued.status_code == 422 and "klären" in issued.json()["detail"]
    empty = save(h["sven"], saved, [{"kind": "text", "description": "Nur Text"}])
    assert h["sven"].post(f"{SALES}/quotes/{empty['id']}/issue").status_code == 422
    bad_dates = h["sven"].put(
        f"{SALES}/quotes/{empty['id']}",
        json={
            **body(empty, [], valid_until=str(TODAY - timedelta(1))),
            "version": empty["version"],
        },
    )
    assert bad_dates.status_code == 422
    stale = h["sven"].put(f"{SALES}/quotes/{empty['id']}", json={**body(empty, []), "version": 1})
    assert stale.status_code == 409


def test_angebot_ausgeben_festschreiben_entscheiden_kopieren(verkauf, db):
    h, k, a, b = verkauf["http"], verkauf["k"], verkauf["a"], verkauf["b"]
    sven, leo, erik = h["sven"], h["leo"], h["erik"]
    quote = new_quote(sven, k)
    saved = save(
        sven,
        quote,
        [
            {"kind": "item", "item_id": a["id"], "quantity": "10"},
            {"kind": "item", "item_id": b["id"], "quantity": "1"},
        ],
        customer_reference="Anfrage vom 20.11.",
    )
    issued = sven.post(f"{SALES}/quotes/{saved['id']}/issue")
    assert issued.status_code == 200, issued.text
    issued = issued.json()
    assert issued["status"] == "issued" and issued["can_edit"] is False
    assert issued["recipient_address"].startswith("Weltladen Musterstadt\nMarkt 3\n06484")
    assert (issued["payment_terms"], issued["shipping_terms"]) == ("14 Tage netto", "frei Haus")
    gross = issued["totals"]["gross_total"]  # 62,00 × 1,07 + 15,00 × 1,19 = 66,34 + 17,85
    assert gross == "84.19"
    # spätere Änderungen an Preis, Steuersatz und Konditionen ändern das Angebot nicht
    prices = leo.get(f"{API}/items/{a['id']}/prices").json()
    customer_price = next(x for x in prices if x["partner_id"] == k["id"])
    leo.delete(f"{API}/prices/{customer_price['id']}")
    erik.patch(f"{API}/tax-rates/{verkauf['r7']['id']}", json={"rate": "5"})
    again = sven.get(f"{SALES}/quotes/{saved['id']}").json()
    assert again["totals"]["gross_total"] == "84.19"
    assert [x["unit_price"] for x in again["lines"]] == ["6.2", "15"]
    assert again["totals"]["taxes"][1]["rate"] == "7"
    assert (
        sven.put(
            f"{SALES}/quotes/{saved['id']}", json={**body(saved, []), "version": again["version"]}
        ).status_code
        == 409
    )
    assert sven.delete(f"{SALES}/quotes/{saved['id']}").status_code == 409
    # Entscheidung
    assert (
        h["rita"]
        .post(f"{SALES}/quotes/{saved['id']}/decision", json={"decision": "accepted"})
        .status_code
        == 403
    )
    decided = sven.post(
        f"{SALES}/quotes/{saved['id']}/decision",
        json={"decision": "accepted", "note": "telefonisch"},
    ).json()
    assert decided["status_label"] == "Angenommen" and decided["decided_by"] == "Test Person"
    assert (
        sven.post(
            f"{SALES}/quotes/{saved['id']}/decision", json={"decision": "rejected"}
        ).status_code
        == 409
    )
    # Kopie: neuer Entwurf mit festen Preisen des Originals
    copy = sven.post(f"{SALES}/quotes/{saved['id']}/copy").json()
    assert copy["status"] == "draft" and copy["quote_number"] == f"AN-{TODAY.year}-00002"
    assert [x["unit_price"] for x in copy["lines"]] == ["6.2", "15"]
    assert [x["price_source"] for x in copy["lines"]] == ["manuell", "manuell"]
    assert sven.delete(f"{SALES}/quotes/{copy['id']}").status_code == 204
    listed = sven.get(f"{SALES}/quotes?status=all").json()
    assert [q["quote_number"] for q in listed] == [f"AN-{TODAY.year}-00001"]


def test_abgelaufenes_angebot(verkauf, db):
    from app.erp.models import ErpQuote

    h, k, a = verkauf["http"], verkauf["k"], verkauf["a"]
    quote = new_quote(h["sven"], k)
    saved = save(h["sven"], quote, [{"kind": "item", "item_id": a["id"], "quantity": "1"}])
    h["sven"].post(f"{SALES}/quotes/{saved['id']}/issue")
    row = db.get(ErpQuote, uuid.UUID(saved["id"]))
    row.quote_date, row.valid_until = TODAY - timedelta(40), TODAY - timedelta(10)
    db.commit()
    got = h["sven"].get(f"{SALES}/quotes/{saved['id']}").json()
    assert (got["status"], got["status_label"]) == ("expired", "Abgelaufen")
    # verspätete Annahme bleibt möglich
    assert (
        h["sven"]
        .post(f"{SALES}/quotes/{saved['id']}/decision", json={"decision": "accepted"})
        .status_code
        == 200
    )


def test_angebot_pdf(verkauf, db):
    h, k, a, b = verkauf["http"], verkauf["k"], verkauf["a"], verkauf["b"]
    h["erik"].put(
        f"{SALES}/company",
        json={
            "name": "Lebenshilfe Musterkreis gGmbH",
            "street": "Industrieweg 7",
            "postal_code": "06484",
            "city": "Musterstadt",
            "iban": "DE02120300000000202051",
            "vat_id": "DE123456789",
        },
    )
    contact = h["sven"].post(
        f"{API}/partners/{k['id']}/contacts",
        json={"salutation": "Frau", "last_name": "Muster", "is_primary": True},
    )
    assert contact.status_code == 201
    quote = new_quote(h["sven"], k)
    saved = save(
        h["sven"],
        quote,
        [
            {"kind": "item", "item_id": a["id"], "quantity": "10", "discount_percent": "10"},
            {"kind": "text", "description": "Lieferung in Mehrwegkisten."},
            {"kind": "item", "item_id": b["id"], "quantity": "3", "discount_amount": "5"},
        ],
        discount_percent="2",
        header_text="Gern bieten wir an:",
        footer_text="Wir freuen uns auf Ihren Auftrag.",
    )
    draft = h["sven"].get(f"{SALES}/quotes/{saved['id']}/pdf")
    assert draft.status_code == 200 and draft.headers["content-type"] == "application/pdf"
    assert "ENTWURF" in pdf_text(draft.content)
    h["sven"].post(f"{SALES}/quotes/{saved['id']}/issue")
    final = h["rita"].get(f"{SALES}/quotes/{saved['id']}/pdf")
    text = pdf_text(final.content)
    for expected in (
        f"Angebot AN-{TODAY.year}-00001",
        "Weltladen Musterstadt",
        "Frau Muster",
        "Gern bieten wir an:",
        "Lieferung in Mehrwegkisten.",
        "300010",
        "6,20 EUR",
        "10 %",
        "55,80 EUR",
        "Summe netto",
        "93,88 EUR",
        "zzgl. USt. 19 % auf 39,20 EUR",
        "7,45 EUR",
        "Gesamtbetrag",
        "105,16 EUR",
        "14 Tage netto",
        "IBAN DE02120300000000202051",
        "USt-IdNr. DE123456789",
        "Lebenshilfe Musterkreis gGmbH",
    ):
        assert expected in text, expected
    assert "ENTWURF" not in text
    assert h["lisa"].get(f"{SALES}/quotes/{saved['id']}/pdf").status_code == 403


def test_rechenregeln_einheit():
    """Gesamtrabatt anteilig mit Rest-Cent beim größten Anteil; brutto herausgerechnet."""
    lines = [
        S.LineOut(
            position=1,
            kind="item",
            description="a",
            tax_rate=Decimal(19),
            line_total=Decimal("10.00"),
        ),
        S.LineOut(
            position=2,
            kind="item",
            description="b",
            tax_rate=Decimal(7),
            line_total=Decimal("20.00"),
        ),
        S.LineOut(
            position=3,
            kind="item",
            description="c",
            tax_rate=Decimal(0),
            line_total=Decimal("0.01"),
        ),
    ]
    result = S.summarize(lines, "net", None, Decimal("1.00"))
    shares = {t.rate: Decimal("10.00") - t.net for t in result.taxes if t.rate == 19}
    assert shares[Decimal(19)] == Decimal("0.33")
    assert sum(t.net for t in result.taxes) == Decimal("29.01")
    gross = S.summarize(lines[:1], "gross", None, None)
    assert (gross.taxes[0].net, gross.taxes[0].tax) == (Decimal("8.40"), Decimal("1.60"))
    too_much = S.summarize(lines[:1], "net", Decimal(50), Decimal("6"))
    assert too_much.problems and too_much.discount_total == Decimal("10.00")
