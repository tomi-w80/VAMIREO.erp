# ruff: noqa: F811 – Fixtures werden aus anderen Testmodulen übernommen
"""VAMIREO.erp 0.29.0: Kundenaufträge.

Lieferanschriften je Kunde, Auftrag ohne Angebot, Übernahme aus Angebot (einmal, Angebot wird
angenommen), Bestätigung mit Fassungen, Ändern/Verwerfen, Storno, Bestandsanzeige, PDF.
Beträge wie im Angebotstest von Hand nachgerechnet. Nur synthetische Daten.
"""

import io
import smtplib
from datetime import timedelta

import pytest
from pypdf import PdfReader
from sqlalchemy import select, text

from app.erp.models import ErpSalesOrderRevision
from app.models import AuditEvent
from tests.conftest import IS_POSTGRES
from tests.test_erp_angebote import SALES, TODAY, new_quote, verkauf  # noqa: F401
from tests.test_erp_angebote import save as save_quote
from tests.test_erp_buchungen import API, book, lager  # noqa: F401
from tests.test_erp_stuecklisten import pdf_text
from tests.test_willkommensmail import FakeSMTP, mailer  # noqa: F401


def extracted(content: bytes) -> str:
    """Text der Seiten – Umlaute stehen bei eingebetteter Schrift nicht lesbar im PDF-Strom."""
    return " ".join(page.extract_text() for page in PdfReader(io.BytesIO(content)).pages)


#: A 10 × 6,20 − 10 % = 55,80 (7 %) · Freitext · B 3 × 15,00 − 5,00 = 40,00 (19 %) · 2 % Rabatt
LINES = [
    {"kind": "item", "item_id": None, "quantity": "10", "discount_percent": "10"},
    {"kind": "text", "description": "Lieferung in Mehrwegkisten."},
    {"kind": "item", "item_id": None, "quantity": "3", "discount_amount": "5.00"},
]


def lines(v, **changes):
    out = [dict(x) for x in LINES]
    out[0]["item_id"], out[2]["item_id"] = v["a"]["id"], v["b"]["id"]
    for index, values in changes.items():
        out[int(index[1:])].update(values)
    return out


def new_order(http, partner):
    response = http.post(f"{SALES}/orders", json={"partner_id": partner["id"]})
    assert response.status_code == 201, response.text
    return response.json()


def order_body(order, order_lines, **extra):
    return {
        "partner_id": order["partner_id"],
        "contact_id": order["contact_id"],
        "order_date": order["order_date"],
        "requested_date": order["requested_date"],
        "customer_order_ref": order["customer_order_ref"],
        "delivery_address_id": order["delivery_address_id"],
        "price_mode": order["price_mode"],
        "header_text": order["header_text"],
        "footer_text": order["footer_text"],
        "discount_percent": order["discount_percent"],
        "discount_amount": order["discount_amount"],
        "note": order["note"],
        "lines": order_lines,
        **extra,
    }


def put(http, order, order_lines, **extra):
    return http.put(
        f"{SALES}/orders/{order['id']}",
        json={**order_body(order, order_lines, **extra), "version": order["version"]},
    )


def save(http, order, order_lines, **extra):
    response = put(http, order, order_lines, **extra)
    assert response.status_code == 200, response.text
    return response.json()


def confirm(http, order):
    response = http.post(f"{SALES}/orders/{order['id']}/confirm")
    assert response.status_code == 200, response.text
    return response.json()


def address(http, partner, **values):
    body = {"label": "Filiale", "name": "Weltladen Filiale", "city": "Musterstadt", **values}
    response = http.post(f"{API}/partners/{partner['id']}/addresses", json=body)
    assert response.status_code == 201, response.text
    return next(a for a in response.json() if a["label"] == body["label"])


# ============================================================ Lieferanschriften


def test_lieferanschriften_beim_kunden(verkauf):
    h, k = verkauf["http"], verkauf["k"]
    url = f"{API}/partners/{k['id']}/addresses"
    first = address(
        h["sven"],
        k,
        label="Lager Nord",
        street="Hafenstraße",
        house_number="7",
        postal_code="06484",
        district="Nord",
        is_default=True,
    )
    assert first["is_default"] is True
    second = address(h["sven"], k, label="Filiale Markt", is_default=True)
    listed = h["sven"].get(url).json()
    assert [a["label"] for a in listed if a["is_default"]] == ["Filiale Markt"]
    assert {a["id"] for a in listed} == {first["id"], second["id"]}
    # Negativfälle
    assert (
        h["sven"].post(url, json={"label": "lager nord", "name": "X", "city": "Y"}).status_code
        == 409
    )
    assert h["sven"].post(url, json={"label": "Ohne Ort", "name": "X"}).status_code == 422
    inactive_default = {"label": "Alt", "name": "X", "city": "Y", "is_active": False}
    assert h["sven"].post(url, json={**inactive_default, "is_default": True}).status_code == 422
    assert h["lisa"].post(url, json={"label": "L", "name": "X", "city": "Y"}).status_code == 403
    assert h["anna"].get(url).status_code == 403
    supplier = f"{API}/partners/{verkauf['supplier']['id']}/addresses"
    assert h["leo"].post(supplier, json={"label": "L", "name": "X", "city": "Y"}).status_code == 422
    changed = h["sven"].put(
        f"{API}/partner-addresses/{first['id']}",
        json={**{k2: first[k2] for k2 in ("label", "name", "city")}, "is_default": True},
    )
    assert changed.status_code == 200
    assert [a["label"] for a in changed.json() if a["is_default"]] == ["Lager Nord"]
    assert (
        h["sven"].put(f"{API}/partner-addresses/{k['id']}", json=inactive_default).status_code
        == 404
    )


# ============================================================ Auftrag ohne Angebot


def test_auftrag_ohne_angebot_berechnen_und_bestaetigen(verkauf, db):
    h, k = verkauf["http"], verkauf["k"]
    nord = address(
        h["sven"], k, label="Lager Nord", street="Hafenstraße", house_number="7",
        postal_code="06484", is_default=True,
    )  # fmt: skip
    order = new_order(h["sven"], k)
    assert order["order_number"] == f"AU-{TODAY.year}-00001"
    assert (order["status"], order["status_label"], order["revision"]) == ("draft", "Entwurf", 0)
    assert order["delivery_address_id"] == nord["id"]  # Standard-Lieferanschrift vorgeschlagen
    assert order["delivery_address"] == "Weltladen Filiale\nHafenstraße 7\n06484 Musterstadt"
    assert order["can_delete"] is True and order["can_cancel"] is False
    assert order["can_confirm"] is False  # noch keine Position

    later = str(TODAY + timedelta(days=14))
    saved = save(
        h["sven"],
        order,
        lines(verkauf, l0={"delivery_date": later}),
        discount_percent="2",
        requested_date=str(TODAY + timedelta(days=7)),
        customer_order_ref="Bestellung 4711",
    )
    t = saved["totals"]
    assert (t["net_total"], t["tax_total"], t["gross_total"]) == ("93.88", "11.28", "105.16")
    assert saved["gross_total"] == "105.16"
    assert [x["price_source"] for x in saved["lines"]] == [
        "Kundenpreis",
        None,
        "Preisgruppe Wiederverkäufer",
    ]
    assert saved["lines"][0]["delivery_date"] == later
    assert saved["can_confirm"] is True
    # Vorschau rechnet identisch, ohne zu speichern
    preview = h["sven"].post(
        f"{SALES}/orders/calculate",
        json=order_body(saved, lines(verkauf), discount_percent="2"),
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["gross_total"] == "105.16"

    done = confirm(h["sven"], saved)
    assert (done["status"], done["status_label"], done["revision"]) == ("confirmed", "Bestätigt", 1)
    assert done["can_edit"] is False and done["can_reopen"] is True and done["can_cancel"] is True
    assert done["payment_terms"] == "14 Tage netto" and done["shipping_terms"] == "frei Haus"
    assert done["recipient_address"].startswith("Weltladen Musterstadt\nMarkt 3")
    assert [r["revision"] for r in done["revisions"]] == [1]
    assert done["revisions"][0]["confirmed_by"]
    assert done["totals"]["gross_total"] == "105.16"
    # bestätigt = nicht direkt änderbar, nicht löschbar, nicht erneut bestätigbar
    assert put(h["sven"], done, lines(verkauf)).status_code == 409
    assert h["sven"].delete(f"{SALES}/orders/{done['id']}").status_code == 409
    assert h["sven"].post(f"{SALES}/orders/{done['id']}/confirm").status_code == 409
    # Prüfprotokoll ohne Inhalte (SEC-003)
    events = db.execute(
        select(AuditEvent).where(AuditEvent.action.like("erp.order.%"))
    ).scalars().all()  # fmt: skip
    assert {e.action for e in events} >= {"erp.order.created", "erp.order.confirmed"}
    for event in events:
        assert "Mehrwegkisten" not in str(event.details)
        assert "Weltladen" not in str(event.details)


def test_auftrag_pruefungen(verkauf):
    h, k, p = verkauf["http"], verkauf["k"], verkauf["p"]
    foreign = address(h["sven"], p, label="Privat", name="Monika Meyer")
    order = new_order(h["sven"], k)
    assert put(h["sven"], order, [], delivery_address_id=foreign["id"]).status_code == 422
    contact = h["sven"].post(f"{API}/partners/{p['id']}/contacts", json={"last_name": "Meyer"})
    other_contact = contact.json()[0]["id"]
    assert put(h["sven"], order, [], contact_id=other_contact).status_code == 422
    before = str(TODAY - timedelta(days=1))
    assert put(h["sven"], order, [], requested_date=before).status_code == 422
    bad_line = lines(verkauf, l0={"delivery_date": before})
    assert put(h["sven"], order, bad_line).status_code == 422
    assert put(h["sven"], order, [{"kind": "item", "quantity": "1"}]).status_code == 422
    # veraltete Version
    save(h["sven"], order, lines(verkauf))
    assert put(h["sven"], order, lines(verkauf)).status_code == 409
    # nur Freitext → nicht bestätigbar
    text_only = new_order(h["sven"], k)
    text_only = save(h["sven"], text_only, [{"kind": "text", "description": "Nur Text"}])
    assert text_only["can_confirm"] is False
    assert h["sven"].post(f"{SALES}/orders/{text_only['id']}/confirm").status_code == 422
    # Lieferant ist kein Kunde
    supplier = h["sven"].post(f"{SALES}/orders", json={"partner_id": verkauf["supplier"]["id"]})
    assert supplier.status_code == 422


# ============================================================ Übernahme aus Angebot


def test_angebot_in_auftrag_uebernehmen(verkauf):
    h, k = verkauf["http"], verkauf["k"]
    nord = address(h["sven"], k, label="Lager Nord", is_default=True)
    quote = new_quote(h["sven"], k)
    quote = save_quote(
        h["sven"],
        quote,
        lines(verkauf),
        discount_percent="2",
        header_text="Gern bieten wir an:",
        customer_reference="Anfrage 12",
    )
    # Entwurf kann nicht übernommen werden
    assert h["sven"].post(f"{SALES}/quotes/{quote['id']}/order").status_code == 409
    issued = h["sven"].post(f"{SALES}/quotes/{quote['id']}/issue").json()
    assert issued["can_order"] is True and issued["order_id"] is None

    created = h["sven"].post(f"{SALES}/quotes/{quote['id']}/order")
    assert created.status_code == 201, created.text
    order = created.json()
    assert order["quote_id"] == quote["id"] and order["quote_number"] == quote["quote_number"]
    assert order["delivery_address_id"] == nord["id"]
    assert order["header_text"] == "Gern bieten wir an:"
    assert order["customer_order_ref"] == "Anfrage 12"
    assert order["discount_percent"] == "2"
    # Preise des Angebots stehen fest
    assert [(x["price_source"], x["unit_price"]) for x in order["lines"]] == [
        ("manuell", "6.2"),
        (None, None),
        ("manuell", "15"),
    ]
    assert order["totals"]["gross_total"] == "105.16"
    # Angebot ist angenommen und verweist auf den Auftrag
    after = h["sven"].get(f"{SALES}/quotes/{quote['id']}").json()
    assert after["status"] == "accepted"
    assert after["order_number"] == order["order_number"] and after["can_order"] is False
    # Nur einmal je Angebot
    again = h["sven"].post(f"{SALES}/quotes/{quote['id']}/order")
    assert again.status_code == 409 and order["order_number"] in again.json()["detail"]
    # Kunde bleibt fest
    changed = put(h["sven"], order, lines(verkauf), partner_id=verkauf["p"]["id"])
    assert changed.status_code == 422
    assert confirm(h["sven"], order)["revision"] == 1


def test_abgelehntes_angebot_nicht_uebernehmbar(verkauf):
    h, k = verkauf["http"], verkauf["k"]
    quote = save_quote(h["sven"], new_quote(h["sven"], k), lines(verkauf))
    h["sven"].post(f"{SALES}/quotes/{quote['id']}/issue")
    h["sven"].post(f"{SALES}/quotes/{quote['id']}/decision", json={"decision": "rejected"})
    assert h["sven"].post(f"{SALES}/quotes/{quote['id']}/order").status_code == 409
    assert h["sven"].post(f"{SALES}/quotes/{uuid_zero()}/order").status_code == 404


def uuid_zero():
    return "00000000-0000-0000-0000-000000000000"


# ============================================================ Änderungen und Fassungen


def test_aendern_ergibt_neue_fassung(verkauf, db):
    h, k = verkauf["http"], verkauf["k"]
    order = save(h["sven"], new_order(h["sven"], k), lines(verkauf), discount_percent="2")
    first = confirm(h["sven"], order)
    reopened = h["sven"].post(f"{SALES}/orders/{first['id']}/reopen")
    assert reopened.status_code == 200, reopened.text
    draft = reopened.json()
    assert (draft["status"], draft["status_label"]) == ("changing", "In Änderung")
    assert draft["can_edit"] and draft["can_discard"] and not draft["can_delete"]
    # bestätigte Preise bleiben fest
    assert [x["price_source"] for x in draft["lines"]] == ["manuell", None, "manuell"]
    # A von 10 auf 20 Stück: 20 × 6,20 − 10 % = 111,60
    changed = save(h["sven"], draft, lines(verkauf, l0={"quantity": "20", "unit_price": "6.20"}))
    assert changed["lines"][0]["line_total"] == "111.6"
    second = confirm(h["sven"], changed)
    assert second["revision"] == 2 and [r["revision"] for r in second["revisions"]] == [1, 2]

    # Fassung 1 bleibt unverändert abrufbar, Fassung 2 weist auf die Ersetzung hin
    old = h["sven"].get(f"{SALES}/orders/{order['id']}/pdf", params={"revision": 1})
    assert old.status_code == 200 and old.headers["content-type"] == "application/pdf"
    old_text = pdf_text(old.content)
    # Umlaute: eingebettete Schrift (PDF/A) – daher Textauszug statt PDF-Strom
    assert "Auftragsbestätigung" in extracted(old.content) and "105,16" in old_text
    assert "durch die 2. Fassung ersetzt" in old_text
    new_pdf = h["sven"].get(f"{SALES}/orders/{order['id']}/pdf").content
    new_text = pdf_text(new_pdf)
    assert "2. Fassung" in new_text and "ersetzt die Auftragsbestätigung vom" in extracted(new_pdf)
    assert "111,60" in new_text
    missing = h["sven"].get(f"{SALES}/orders/{order['id']}/pdf", params={"revision": 3})
    assert missing.status_code == 404

    rows = db.execute(
        select(ErpSalesOrderRevision).where(ErpSalesOrderRevision.revision == 1)
    ).scalars().all()  # fmt: skip
    assert len(rows) == 1 and "105.16" in rows[0].data
    if IS_POSTGRES:
        # bestätigte Fassungen sind in der Datenbank unveränderlich
        with pytest.raises(Exception, match="unveraenderlich"):
            db.execute(text("UPDATE erp_sales_order_revisions SET data = '{}'"))
            db.flush()
        db.rollback()


def test_aenderung_verwerfen(verkauf):
    h, k = verkauf["http"], verkauf["k"]
    order = save(h["sven"], new_order(h["sven"], k), lines(verkauf), note="intern")
    confirmed = confirm(h["sven"], order)
    draft = h["sven"].post(f"{SALES}/orders/{order['id']}/reopen").json()
    save(h["sven"], draft, lines(verkauf)[:1], note="geändert")
    restored = h["sven"].post(f"{SALES}/orders/{order['id']}/discard")
    assert restored.status_code == 200, restored.text
    back = restored.json()
    assert back["status"] == "confirmed" and back["revision"] == 1
    assert back["note"] == "intern" and len(back["lines"]) == 3
    assert back["totals"] == confirmed["totals"]
    # ohne offene Änderung gibt es nichts zu verwerfen
    assert h["sven"].post(f"{SALES}/orders/{order['id']}/discard").status_code == 409
    fresh = new_order(h["sven"], k)
    assert h["sven"].post(f"{SALES}/orders/{fresh['id']}/discard").status_code == 409


def test_stornieren_und_loeschen(verkauf):
    h, k = verkauf["http"], verkauf["k"]
    # nie bestätigter Entwurf: löschen ja, stornieren nein
    draft = new_order(h["sven"], k)
    reason = {"reason": "Kunde hat abgesagt"}
    assert h["sven"].post(f"{SALES}/orders/{draft['id']}/cancel", json=reason).status_code == 409
    assert h["sven"].delete(f"{SALES}/orders/{draft['id']}").status_code == 204
    assert h["sven"].get(f"{SALES}/orders/{draft['id']}").status_code == 404

    order = confirm(h["sven"], save(h["sven"], new_order(h["sven"], k), lines(verkauf)))
    changing = h["sven"].post(f"{SALES}/orders/{order['id']}/reopen").json()
    save(h["sven"], changing, lines(verkauf)[:1])
    assert (
        h["sven"].post(f"{SALES}/orders/{order['id']}/cancel", json={"reason": ""}).status_code
        == 422
    )
    cancelled = h["sven"].post(f"{SALES}/orders/{order['id']}/cancel", json=reason)
    assert cancelled.status_code == 200, cancelled.text
    c = cancelled.json()
    assert (c["status"], c["status_label"]) == ("cancelled", "Storniert")
    assert c["cancel_reason"] == "Kunde hat abgesagt" and len(c["lines"]) == 3  # Änderung verworfen
    assert not (c["can_edit"] or c["can_reopen"] or c["can_cancel"] or c["can_delete"])
    for action in ("reopen", "confirm", "discard"):
        assert h["sven"].post(f"{SALES}/orders/{order['id']}/{action}").status_code == 409
    assert h["sven"].post(f"{SALES}/orders/{order['id']}/cancel", json=reason).status_code == 409
    assert h["sven"].delete(f"{SALES}/orders/{order['id']}").status_code == 409
    assert "storniert" in pdf_text(h["sven"].get(f"{SALES}/orders/{order['id']}/pdf").content)
    # Liste: offen ohne storniert, Filter storniert
    listed = h["sven"].get(f"{SALES}/orders").json()
    assert order["id"] not in [o["id"] for o in listed]
    cancelled_list = h["sven"].get(f"{SALES}/orders", params={"status": "cancelled"}).json()
    assert [o["id"] for o in cancelled_list] == [order["id"]]


# ============================================================ Bestand, Rechte, Liste, PDF


def test_bestand_wird_je_position_angezeigt(verkauf):
    h, a, bins = verkauf["http"], verkauf["a"], verkauf["bins"]
    assert book(h["leo"], "initial", a, bins["ROH/STANDARD"], 5).status_code == 201
    # Sperrlager zählt nicht als verfügbar
    assert book(h["leo"], "initial", a, bins["SPERR/STANDARD"], 3).status_code == 201
    order = save(h["sven"], new_order(h["sven"], verkauf["k"]), lines(verkauf))
    first, text_line, second = order["lines"]
    assert (first["stock"], first["shortage"]) == ("5", True)  # 10 bestellt, 5 da
    assert (second["stock"], second["shortage"]) == ("0", True)
    assert text_line["stock"] is None and text_line["shortage"] is False
    fewer = save(h["sven"], order, lines(verkauf, l0={"quantity": "4"}))
    assert fewer["lines"][0]["shortage"] is False
    # nur Anzeige: Bestätigung trotz Fehlmenge möglich, Bestand unverändert
    assert confirm(h["sven"], fewer)["lines"][0]["stock"] == "5"


def test_rechte_und_liste(verkauf):
    h, k = verkauf["http"], verkauf["k"]
    order = save(
        h["sven"], new_order(h["sven"], k), lines(verkauf), customer_order_ref="Bestellung 4711"
    )
    assert h["lisa"].get(f"{SALES}/orders").status_code == 403
    assert h["anna"].get(f"{SALES}/orders/{order['id']}").status_code == 403
    assert h["rita"].get(f"{SALES}/orders/{order['id']}").status_code == 200
    read_only = h["leo"].get(f"{SALES}/orders/{order['id']}").json()
    assert read_only["can_edit"] is False and read_only["can_confirm"] is False
    for client in ("rita", "leo"):
        assert h[client].post(f"{SALES}/orders", json={"partner_id": k["id"]}).status_code == 403
        assert h[client].post(f"{SALES}/orders/{order['id']}/confirm").status_code == 403
    assert put(h["leo"], order, lines(verkauf)).status_code == 403
    assert h["leo"].delete(f"{SALES}/orders/{order['id']}").status_code == 403
    pdf = h["rita"].get(f"{SALES}/orders/{order['id']}/pdf")
    assert pdf.status_code == 200
    assert h["lisa"].get(f"{SALES}/orders/{order['id']}/pdf").status_code == 403
    # Suche über Auftragsnummer, Bestellzeichen und Kunde
    for term in ("AU-", "4711", "weltladen", "0815"):
        found = h["sven"].get(f"{SALES}/orders", params={"q": term}).json()
        assert [o["id"] for o in found] == [order["id"]], term
    assert h["sven"].get(f"{SALES}/orders", params={"q": "gibtsnicht"}).json() == []


def test_entwurf_pdf_mit_lieferanschrift_und_terminen(verkauf):
    h, k = verkauf["http"], verkauf["k"]
    address(h["sven"], k, label="Lager Nord", name="Weltladen Lager Nord", is_default=True)
    later = TODAY + timedelta(days=14)
    order = save(
        h["sven"],
        new_order(h["sven"], k),
        lines(verkauf, l0={"delivery_date": str(later)}),
        requested_date=str(TODAY + timedelta(days=7)),
        customer_order_ref="Bestellung 4711",
    )
    response = h["sven"].get(f"{SALES}/orders/{order['id']}/pdf")
    assert response.status_code == 200
    assert "entwurf" in response.headers["content-disposition"]
    content = pdf_text(response.content)
    assert "Auftragsbestätigung" in extracted(response.content)
    assert order["order_number"] in content
    assert "ENTWURF" in content
    assert "Lieferanschrift" in content and "Weltladen Lager Nord" in content
    assert f"Liefertermin {later.strftime('%d.%m.%Y')}" in content
    assert "Bestellung 4711" in content


# ============================================================ Nr. 53 h) und g)


def test_angebot_nach_storno_erneut_uebernehmbar(verkauf):
    h, k = verkauf["http"], verkauf["k"]
    quote = save_quote(h["sven"], new_quote(h["sven"], k), lines(verkauf))
    h["sven"].post(f"{SALES}/quotes/{quote['id']}/issue")
    first = h["sven"].post(f"{SALES}/quotes/{quote['id']}/order").json()
    # Entwurf (nie bestätigt) zählt als aktiver Auftrag
    assert h["sven"].post(f"{SALES}/quotes/{quote['id']}/order").status_code == 409
    confirm(h["sven"], first)
    cancel = {"reason": "Kunde hat Menge geändert"}
    assert h["sven"].post(f"{SALES}/orders/{first['id']}/cancel", json=cancel).status_code == 200
    after = h["sven"].get(f"{SALES}/quotes/{quote['id']}").json()
    assert after["status"] == "accepted" and after["order_cancelled"] is True
    assert after["can_order"] is True
    second = h["sven"].post(f"{SALES}/quotes/{quote['id']}/order")
    assert second.status_code == 201, second.text
    assert second.json()["order_number"] != first["order_number"]
    linked = h["sven"].get(f"{SALES}/quotes/{quote['id']}").json()
    assert linked["order_number"] == second.json()["order_number"]
    assert linked["order_cancelled"] is False and linked["can_order"] is False
    # wieder nur einmal, solange der neue Auftrag nicht storniert ist
    assert h["sven"].post(f"{SALES}/quotes/{quote['id']}/order").status_code == 409


def test_auftragsbestaetigung_per_email(verkauf, db, mailer):  # noqa: F811
    h, k = verkauf["http"], verkauf["k"]
    contact = h["sven"].post(
        f"{API}/partners/{k['id']}/contacts",
        json={
            "salutation": "Frau",
            "last_name": "Muster",
            "email": "einkauf@example.org",
            "is_primary": True,
        },
    )
    assert contact.status_code == 201
    order = save(h["sven"], new_order(h["sven"], k), lines(verkauf))
    assert order["mail_to"] == "einkauf@example.org" and order["can_send"] is False
    # Entwurf wird nicht versendet
    assert h["sven"].post(f"{SALES}/orders/{order['id']}/send", json={}).status_code == 409
    done = confirm(h["sven"], order)
    assert done["can_send"] is True
    # Versandfehler wird protokolliert
    FakeSMTP.fail = smtplib.SMTPRecipientsRefused({})
    failed = h["sven"].post(f"{SALES}/orders/{order['id']}/send", json={})
    assert failed.status_code == 502
    FakeSMTP.fail = None
    sent = h["sven"].post(f"{SALES}/orders/{order['id']}/send", json={})
    assert sent.status_code == 200, sent.text
    assert [m["status"] for m in sent.json()["mails"]] == ["ok", "error"]
    assert sent.json()["mails"][0]["revision"] == 1
    message = FakeSMTP.sent[-1]
    assert message["To"] == "einkauf@example.org"
    assert message["Subject"] == f"Auftragsbestätigung {order['order_number']}"
    assert "Guten Tag Frau Muster" in message.get_body().get_content()
    attachment = next(message.iter_attachments())
    assert attachment.get_filename() == f"Auftragsbestaetigung-{order['order_number']}-1.pdf"
    assert attachment.get_content().startswith(b"%PDF")
    # 2. Fassung: Betreff mit Fassung, abweichende Adresse
    reopened = h["sven"].post(f"{SALES}/orders/{order['id']}/reopen").json()
    assert h["sven"].post(f"{SALES}/orders/{order['id']}/send", json={}).status_code == 409
    confirm(h["sven"], save(h["sven"], reopened, lines(verkauf, l0={"quantity": "12"})))
    other = h["sven"].post(f"{SALES}/orders/{order['id']}/send", json={"to": "lager@example.org"})
    assert other.status_code == 200
    assert FakeSMTP.sent[-1]["To"] == "lager@example.org"
    assert FakeSMTP.sent[-1]["Subject"].endswith("(2. Fassung)")
    # Negativfälle: ungültige Adresse, ohne Recht
    bad = h["sven"].post(f"{SALES}/orders/{order['id']}/send", json={"to": "keine-adresse"})
    assert bad.status_code == 422
    assert h["leo"].post(f"{SALES}/orders/{order['id']}/send", json={}).status_code == 403
    # keine Adressen im Prüfprotokoll (SEC-003)
    audits = db.execute(select(AuditEvent).where(AuditEvent.action == "erp.order.mail")).scalars()
    assert all("example.org" not in str(a.details) for a in audits)


def test_angebot_per_email(verkauf, mailer):  # noqa: F811
    h, p = verkauf["http"], verkauf["p"]  # Kunde ohne E-Mail-Adresse
    quote = save_quote(h["sven"], new_quote(h["sven"], p), lines(verkauf))
    assert h["sven"].post(f"{SALES}/quotes/{quote['id']}/send", json={}).status_code == 409
    issued = h["sven"].post(f"{SALES}/quotes/{quote['id']}/issue").json()
    assert issued["can_send"] is True and issued["mail_to"] is None
    missing = h["sven"].post(f"{SALES}/quotes/{quote['id']}/send", json={})
    assert missing.status_code == 422 and "E-Mail-Adresse" in missing.json()["detail"]
    sent = h["sven"].post(f"{SALES}/quotes/{quote['id']}/send", json={"to": "meyer@example.org"})
    assert sent.status_code == 200, sent.text
    assert [m["status"] for m in sent.json()["mails"]] == ["ok", "error"]
    assert FakeSMTP.sent[-1]["Subject"] == f"Angebot {quote['quote_number']}"
    assert h["rita"].post(f"{SALES}/quotes/{quote['id']}/send", json={}).status_code == 403
