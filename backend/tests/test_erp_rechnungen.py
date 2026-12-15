# ruff: noqa: F811 – Fixtures werden aus anderen Testmodulen übernommen
"""VAMIREO.erp 0.37.0: Rechnung, Gutschrift und Stornorechnung (Nr. 60 R1–R4, E3, E5; Nr. 65).

Rechnung aus Lieferscheinen (auch Sammelrechnung) und ohne Lieferschein, Nummer beim Ausgeben
(RE-/GS-Kreis, lückenlos, chronologisch), Archiv-PDF mit Prüfsumme, Storno nur per
Stornorechnung, Gutschrift zur Rechnung oder aus der Retoure, Summe Lohnanteil netto mit
Textvorlage, Rechte. Nur synthetische Daten.
"""

import hashlib
import threading
import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.erp import invoices as I
from app.erp import sales as S
from app.erp.models import ErpInvoiceDocument, ErpStockMovement
from app.models import AuditEvent, Role
from tests import factories as f
from tests.conftest import IS_POSTGRES
from tests.test_erp_angebote import SALES, TODAY, verkauf  # noqa: F401
from tests.test_erp_buchungen import API, lager  # noqa: F401
from tests.test_erp_lieferschein import (
    DL,
    body,
    from_order,
    lieferung,  # noqa: F401
    post,
    put,
    suggest,
)
from tests.test_erp_retouren import RT, create, retoure  # noqa: F401
from tests.test_erp_stuecklisten import pdf_text
from tests.test_willkommensmail import FakeSMTP, mailer  # noqa: F401

INV = f"{SALES}/invoices"
YEAR = TODAY.year
COMPANY = {
    "name": "Lebenshilfe Musterkreis gGmbH",
    "street": "Industrieweg 7",
    "postal_code": "06484",
    "city": "Musterstadt",
    "tax_number": "111/222/33333",
    "register_court": "Amtsgericht Musterstadt",
    "register_number": "HRB 0815",
    "quote_validity_days": 30,
}
LABOR = (
    "Im Rechnungsbetrag ist ein Anteil für die Arbeitsleistung der Werkstatt von {lohnanteil} "
    "(netto) enthalten."
)


def setup_billing(d):
    """Firmendaten, Hinweisvorlage Lohnanteil (Vorschlag) und 60 % Lohnanteil im Kundenpreis
    von Artikel A (6,20 €) für Kunde K."""
    h = d["http"]
    assert h["erik"].put(f"{SALES}/company", json=COMPANY).status_code == 200
    made = h["sven"].post(
        f"{SALES}/texts",
        json={"kind": "labor", "name": "WfbM-Hinweis", "text": LABOR, "is_default": True},
    )
    assert made.status_code == 201, made.text
    prices = h["leo"].get(f"{API}/items/{d['a']['id']}/prices").json()
    row = next(p for p in prices if p["partner_id"] == d["k"]["id"])
    changed = h["leo"].put(
        f"{API}/prices/{row['id']}",
        json={
            "kind": "sale",
            "partner_id": d["k"]["id"],
            "price": "6.20",
            "valid_from": row["valid_from"],
            "share_basis": "labor_percent",
            "share_value": "60",
        },
    )
    assert changed.status_code == 200, changed.text
    return made.json()


def posted_note(d, note=None):
    h = d["http"]
    note = suggest(h["lisa"], note or from_order(h["sven"], d["order"]))
    done = post(h["lisa"], note)
    assert done.status_code == 200, done.text
    return done.json()


def from_notes(http, *notes):
    return http.post(f"{INV}/from-deliveries", json={"delivery_ids": [n["id"] for n in notes]})


def inv_body(inv, lines=None, **extra):
    out = {
        "version": inv["version"],
        "invoice_date": inv["invoice_date"],
        "service_date": inv["service_date"],
        "contact_id": inv["contact_id"],
        "customer_order_ref": inv["customer_order_ref"],
        "price_mode": inv["price_mode"],
        "header_text": inv["header_text"],
        "footer_text": inv["footer_text"],
        "note": inv["note"],
        "discount_percent": inv["discount_percent"],
        "discount_amount": inv["discount_amount"],
        "labor_template_id": inv["labor_template_id"],
        "lines": lines
        if lines is not None
        else [
            {
                "id": x["id"],
                "kind": x["kind"],
                "description": x["description"],
                "item_id": x["item_id"],
                "quantity": x["quantity"],
                "unit_price": x["unit_price"] if x["price_fixed"] else None,
                "per_quantity": x["per_quantity"] if x["price_fixed"] else None,
                "discount_percent": x["discount_percent"],
                "discount_amount": x["discount_amount"],
                "tax_rate_id": x["tax_rate_id"],
            }
            for x in inv["lines"]
        ],
    }
    out.update(extra)
    return out


def save(http, inv, lines=None, **extra):
    return http.put(f"{INV}/{inv['id']}", json=inv_body(inv, lines, **extra))


def issue(http, inv):
    return http.post(f"{INV}/{inv['id']}/issue", json={"version": inv["version"]})


def items(inv):
    return [x for x in inv["lines"] if x["kind"] == "item"]


# ============================================================ Rechnung aus dem Lieferschein


def test_rechnung_aus_lieferschein_lohnanteil_archiv_und_storno(lieferung, db):
    h, d = lieferung["http"], lieferung
    sven, erik = h["sven"], h["erik"]
    template = setup_billing(d)
    note = posted_note(d)
    detail = sven.get(f"{DL}/{note['id']}").json()
    assert detail["can_invoice"] is True and detail["invoice"] is None
    assert [n["id"] for n in sven.get(f"{INV}/open-deliveries").json()] == [note["id"]]

    created = from_notes(sven, note)
    assert created.status_code == 201, created.text
    inv = created.json()
    assert (inv["kind"], inv["status"], inv["invoice_number"]) == ("invoice", "draft", None)
    assert inv["deliveries"] == [note["delivery_number"]]
    assert inv["lines"][0]["kind"] == "text"
    assert inv["lines"][0]["description"].startswith(f"Lieferschein {note['delivery_number']}")
    a, b = items(inv)
    assert (a["quantity"], a["unit_price"], a["labor_percent"]) == ("10", "6.2", "60")
    assert (b["quantity"], b["unit_price"], b["labor_percent"]) == ("3", "15", None)
    assert a["price_source"].startswith("Auftrag ") and a["price_fixed"] is True
    assert a["delivery_number"] == note["delivery_number"]
    assert inv["totals"]["net_total"] == "107"
    assert inv["totals"]["gross_total"] == "119.89"
    # Lohnanteil: 60 % von 62,00 € = 37,20 € netto; Text aus der Vorschlagsvorlage
    assert inv["labor_template_id"] == template["id"]
    assert inv["totals"]["labor_total"] == "37.2"
    assert "37,20 EUR" in inv["labor_text"]
    assert inv["problems"] == [] and inv["can_issue"] is True
    # höchstens eine gültige Rechnung je Lieferschein; Storno des Lieferscheins gesperrt
    assert from_notes(sven, note).status_code == 409
    detail = sven.get(f"{DL}/{note['id']}").json()
    assert detail["invoice"]["status"] == "draft" and detail["can_cancel"] is False
    cancel = sven.post(f"{DL}/{note['id']}/cancel", json={"reason": "Falsch gebucht"})
    assert cancel.status_code == 409 and "berechnet" in cancel.json()["detail"]
    assert sven.get(f"{INV}/open-deliveries").json() == []

    # Gesamtrabatt kürzt den Lohnanteil anteilig: 37,20 × 55,80 / 62,00 = 33,48
    saved = save(sven, inv, discount_percent="10")
    assert saved.status_code == 200, saved.text
    inv = saved.json()
    assert inv["totals"]["net_total"] == "96.3" and inv["totals"]["labor_total"] == "33.48"
    assert save(sven, {**inv, "version": inv["version"] - 1}).status_code == 409
    # Menge über die gelieferte Menge hinaus blockiert das Ausgeben
    lines = inv_body(inv)["lines"]
    lines[1]["quantity"] = "11"
    too_much = save(sven, inv, lines).json()
    assert too_much["can_issue"] is False
    assert any("berechnet werden können nur 10" in p for p in too_much["problems"])
    assert issue(sven, too_much).status_code == 422
    inv = save(sven, too_much, inv_body(inv)["lines"]).json()

    issued = issue(sven, inv)
    assert issued.status_code == 200, issued.text
    inv = issued.json()
    assert inv["invoice_number"] == f"RE-{YEAR}-00001" and inv["status"] == "issued"
    assert inv["payment_terms"] == "14 Tage netto"
    assert inv["recipient_address"].startswith("Weltladen Musterstadt")
    # Archiv: PDF unverändert mit Prüfsumme; Abruf liefert dieselben Bytes
    pdf = sven.get(f"{INV}/{inv['id']}/pdf")
    assert pdf.status_code == 200
    assert hashlib.sha256(pdf.content).hexdigest() == inv["archive_sha256"]
    text = pdf_text(pdf.content)
    assert f"Rechnung {inv['invoice_number']}" in text
    assert "darin Arbeitsleistung" in text and "33,48" in text
    assert "ENTWURF" not in text
    # danach unveränderlich
    assert save(sven, inv).status_code == 409
    assert sven.delete(f"{INV}/{inv['id']}").status_code == 409
    assert issue(sven, inv).status_code == 409

    # Gutschrift über 2 Stück A
    credit = sven.post(f"{INV}/{inv['id']}/credit")
    assert credit.status_code == 201, credit.text
    credit = credit.json()
    assert (credit["kind"], credit["original"]["number"]) == ("credit", inv["invoice_number"])
    line_a = next(x for x in inv_body(credit)["lines"] if x.get("item_id") == d["a"]["id"])
    keep = [{**line_a, "quantity": "2"}]
    credit = save(sven, credit, keep).json()
    assert credit["totals"]["net_total"] == "11.16"  # 12,40 abzgl. 10 %
    credit = issue(sven, credit).json()
    assert credit["invoice_number"] == f"GS-{YEAR}-00001"
    assert "Gutschrift" in pdf_text(sven.get(f"{INV}/{credit['id']}/pdf").content)
    # zweite Gutschrift über mehr als den Rest (8 Stück) wird nicht ausgegeben
    again = sven.post(f"{INV}/{inv['id']}/credit").json()
    line = next(x for x in inv_body(again)["lines"] if x.get("item_id") == d["a"]["id"])
    over = save(sven, again, [{**line, "quantity": "9"}]).json()
    assert any("höchstens 8" in p for p in over["problems"])
    assert issue(sven, over).status_code == 422
    assert sven.delete(f"{INV}/{over['id']}").status_code == 204

    # Storno: erst die Gutschrift, dann die Rechnung
    inv = sven.get(f"{INV}/{inv['id']}").json()
    assert inv["can_cancel"] is False
    blocked = sven.post(f"{INV}/{inv['id']}/cancel", json={"reason": "Doppelt berechnet"})
    assert blocked.status_code == 409
    storno = sven.post(f"{INV}/{credit['id']}/cancel", json={"reason": "Irrtum"})
    assert storno.status_code == 200, storno.text
    assert storno.json()["invoice_number"] == f"GS-{YEAR}-00002"
    storno = sven.post(f"{INV}/{inv['id']}/cancel", json={"reason": "Doppelt berechnet"})
    assert storno.status_code == 200, storno.text
    storno = storno.json()
    assert (storno["kind"], storno["status"]) == ("cancellation", "issued")
    assert storno["invoice_number"] == f"GS-{YEAR}-00003"
    assert storno["totals"]["gross_total"] == inv["totals"]["gross_total"]
    assert storno["totals"]["labor_total"] == "33.48"
    assert "hebt die Rechnung" in pdf_text(sven.get(f"{INV}/{storno['id']}/pdf").content)
    inv = sven.get(f"{INV}/{inv['id']}").json()
    assert inv["status"] == "cancelled" and inv["cancel_reason"] == "Doppelt berechnet"
    assert sven.post(f"{INV}/{inv['id']}/cancel", json={"reason": "nochmal"}).status_code == 409
    assert sven.post(f"{INV}/{storno['id']}/cancel", json={"reason": "nochmal"}).status_code in (
        409,
        422,
    )
    # Lieferschein wieder frei: neu berechnen oder stornieren
    detail = sven.get(f"{DL}/{note['id']}").json()
    assert detail["invoice"] is None and detail["can_invoice"] is True
    order = sven.get(f"{SALES}/orders/{d['order']['id']}").json()
    assert {i["number"] for i in order["invoices"]} >= {
        inv["invoice_number"],
        storno["invoice_number"],
    }
    # Archiv bleibt; Prüfprotokoll ohne Inhalte (SEC-003)
    db.expire_all()
    kinds = db.execute(
        select(ErpInvoiceDocument.kind, func.count()).group_by(ErpInvoiceDocument.kind)
    ).all()
    assert dict(kinds) == {"pdf": 4, "xml": 4}  # E-Rechnung: PDF/A-3 und XML (0.37.1)
    events = db.execute(select(AuditEvent).where(AuditEvent.entity == "erp_invoice")).scalars()
    for event in events:
        flat = str(event.details)
        assert "Hausmischung" not in flat and "Weltladen" not in flat
    assert erik.get(f"{INV}/{inv['id']}").status_code == 200


def test_sammelrechnung_und_pruefungen_beim_anlegen(lieferung):
    h, d = lieferung["http"], lieferung
    sven = h["sven"]
    setup_billing(d)
    # Teillieferung A 4, danach der Rest (A 6, B 3)
    first = from_order(sven, d["order"])
    lines = body(first)["lines"][:1]
    lines[0]["quantity"] = "4"
    first = posted_note(d, put(sven, first, lines).json())
    draft = from_order(sven, d["order"])
    assert from_notes(sven, draft).status_code == 409  # Entwurf ist nicht gebucht
    second = posted_note(d, draft)
    assert len(sven.get(f"{INV}/open-deliveries", params={"partner_id": d["k"]["id"]}).json()) == 2
    created = from_notes(sven, second, first)
    assert created.status_code == 201, created.text
    inv = created.json()
    assert [x["kind"] for x in inv["lines"]] == ["text", "item", "text", "item", "item"]
    assert inv["lines"][0]["description"].startswith(f"Lieferschein {first['delivery_number']}")
    assert [x["quantity"] for x in items(inv)] == ["4", "6", "3"]
    assert inv["totals"]["net_total"] == "107" and inv["totals"]["labor_total"] == "37.2"
    assert inv["sales_order_id"] == d["order"]["id"]
    # Lieferschein ohne Auftrag eines anderen Kunden: keine Sammelrechnung
    other = sven.post(DL, json={"partner_id": d["p"]["id"]}).json()
    other = put(sven, other, [{"kind": "item", "item_id": d["b"]["id"], "quantity": "1"}]).json()
    other = posted_note(d, other)
    assert from_notes(sven, first).status_code == 409  # schon berechnet
    assert sven.delete(f"{INV}/{inv['id']}").status_code == 204
    mixed = from_notes(sven, other, first)
    assert mixed.status_code == 422 and "eines Kunden" in mixed.json()["detail"]
    # Lieferschein ohne Auftrag: Preis am Lieferdatum (Kunde P brutto: 19,90 netto + 19 %)
    alone = from_notes(sven, other).json()
    line = items(alone)[0]
    assert (line["unit_price"], line["price_fixed"]) == ("23.681", True)
    assert line["price_source"] == "Standardpreis am Lieferdatum"
    assert alone["price_mode"] == "gross" and alone["sales_order_id"] is None
    assert sven.post(f"{INV}/from-deliveries", json={"delivery_ids": []}).status_code == 422
    unknown = sven.post(f"{INV}/from-deliveries", json={"delivery_ids": [str(uuid.uuid4())]})
    assert unknown.status_code == 404


def test_rechnung_ohne_lieferschein_ohne_lagerbuchung_und_chronologie(lieferung, db):
    h, d = lieferung["http"], lieferung
    sven, erik = h["sven"], h["erik"]
    assert sven.post(INV, json={"partner_id": d["supplier"]["id"]}).status_code == 422
    created = sven.post(INV, json={"partner_id": d["k"]["id"]})
    assert created.status_code == 201, created.text
    inv = created.json()
    assert inv["lines"] == [] and inv["service_date"] == str(TODAY)
    lines = [
        {"kind": "text", "description": "Röstservice im Auftrag"},
        {
            "kind": "item",
            "item_id": d["service"]["id"],
            "quantity": "2",
            "unit_price": "45",
            "tax_rate_id": d["r19"]["id"],
        },
        {"kind": "item", "item_id": d["a"]["id"], "quantity": "5"},
    ]
    inv = save(sven, inv, lines).json()
    service, a = items(inv)
    assert (service["line_total"], service["price_source"]) == ("90", "manuell")
    assert (a["unit_price"], a["price_fixed"]) == ("6.2", False)
    # ohne Firmendaten (Steuernummer) kein Ausgeben
    assert any("Steuernummer" in p for p in inv["problems"])
    assert issue(sven, inv).status_code == 422
    assert erik.put(f"{SALES}/company", json=COMPANY).status_code == 200
    future = save(sven, inv, invoice_date=str(TODAY + timedelta(days=1))).json()
    assert issue(sven, future).status_code == 422
    inv = save(sven, future, invoice_date=str(TODAY)).json()
    assert save(sven, inv, service_date=str(TODAY + timedelta(days=1))).status_code == 422
    db.expire_all()
    before = db.execute(select(func.count(ErpStockMovement.id))).scalar_one()
    issued = issue(sven, inv)
    assert issued.status_code == 200, issued.text
    assert issued.json()["invoice_number"] == f"RE-{YEAR}-00001"
    db.expire_all()
    assert db.execute(select(func.count(ErpStockMovement.id))).scalar_one() == before
    # chronologisch: ein späterer Beleg mit früherem Datum wird abgelehnt – Nummer bleibt frei
    late = sven.post(INV, json={"partner_id": d["k"]["id"]}).json()
    late = save(
        sven,
        late,
        lines[1:2],
        invoice_date=str(TODAY - timedelta(days=1)),
        service_date=str(TODAY - timedelta(days=1)),
    ).json()
    refused = issue(sven, late)
    assert refused.status_code == 422 and "fortlaufend" in refused.json()["detail"]
    late = save(sven, late, invoice_date=str(TODAY)).json()
    assert issue(sven, late).json()["invoice_number"] == f"RE-{YEAR}-00002"
    # Entwurf löschen
    gone = sven.post(INV, json={"partner_id": d["k"]["id"]}).json()
    assert sven.delete(f"{INV}/{gone['id']}").status_code == 204
    assert sven.get(f"{INV}/{gone['id']}").status_code == 404
    listed = sven.get(INV, params={"status": "issued"}).json()
    assert [x["invoice_number"] for x in listed] == [f"RE-{YEAR}-00002", f"RE-{YEAR}-00001"]
    assert sven.get(INV, params={"q": "0815"}).json()


def test_gutschrift_aus_retoure(retoure):
    h, d = retoure["http"], retoure
    sven = h["sven"]
    setup_billing(d)
    note = d["note"]
    # Retoure vor der Rechnung: die Menge wird abgezogen, keine Gutschrift
    before = create(sven, note, [(d["pick_frueh"], 1)], d=d).json()
    inv = from_notes(sven, note).json()
    assert [x["quantity"] for x in items(inv)] == ["9", "3"]
    inv = issue(sven, inv).json()
    ret = sven.get(f"{RT}/{before['id']}").json()
    assert ret["can_credit"] is False and ret["invoice"]["number"] == inv["invoice_number"]
    refused = sven.post(f"{INV}/from-return", json={"return_id": before["id"]})
    assert refused.status_code == 422
    # die Retoure ist in der Rechnung abgezogen: Storno der Retoure gesperrt
    blocked = sven.post(
        f"{RT}/{before['id']}/cancel", json={"version": before["version"], "reason": "Irrtum"}
    )
    assert blocked.status_code == 409 and "berechnet" in blocked.json()["detail"]
    # Retoure nach der Rechnung: Gutschrift zum Rechnungspreis
    after = create(sven, note, [(d["pick_spaet"], 2)], d=d).json()
    ret = sven.get(f"{RT}/{after['id']}").json()
    assert ret["can_credit"] is True
    made = sven.post(f"{INV}/from-return", json={"return_id": after["id"]})
    assert made.status_code == 201, made.text
    credit = made.json()
    assert credit["return_ref"]["number"] == after["return_number"]
    assert [(x["quantity"], x["unit_price"]) for x in items(credit)] == [("2", "6.2")]
    assert credit["totals"]["labor_total"] == "7.44"  # 60 % von 12,40
    assert sven.post(f"{INV}/from-return", json={"return_id": after["id"]}).status_code == 409
    blocked = sven.post(
        f"{RT}/{after['id']}/cancel", json={"version": after["version"], "reason": "Irrtum"}
    )
    assert blocked.status_code == 409 and "Gutschrift" in blocked.json()["detail"]
    credit = issue(sven, credit).json()
    assert credit["invoice_number"] == f"GS-{YEAR}-00001"
    unknown = sven.post(f"{INV}/from-return", json={"return_id": str(uuid.uuid4())})
    assert unknown.status_code == 404


def test_rechte(lieferung):
    h, d = lieferung["http"], lieferung
    setup_billing(d)
    note = posted_note(d)
    inv = from_notes(h["sven"], note).json()
    for name in ("lisa", "lars"):
        assert h[name].get(INV).status_code == 403
        assert h[name].get(f"{INV}/{inv['id']}").status_code == 403
        assert h[name].get(f"{INV}/{inv['id']}/pdf").status_code == 403
    for name in ("leo", "erik", "rita"):
        assert h[name].get(f"{INV}/{inv['id']}").status_code == 200
        assert h[name].get(f"{INV}/{inv['id']}").json()["can_edit"] is False
        assert from_notes(h[name], note).status_code == 403
        assert issue(h[name], inv).status_code == 403
        assert h[name].delete(f"{INV}/{inv['id']}").status_code == 403
    inv = issue(h["sven"], inv).json()
    for name in ("leo", "erik", "rita", "lisa"):
        cancel = h[name].post(f"{INV}/{inv['id']}/cancel", json={"reason": "Test"})
        assert cancel.status_code == 403
        assert h[name].post(f"{INV}/{inv['id']}/send", json={}).status_code == 403
    # Lieferschein: Lager sieht keinen Rechnungsbezug, Auftragsbearbeitung schon
    assert h["lisa"].get(f"{DL}/{note['id']}").json()["invoice"] is None
    assert h["sven"].get(f"{DL}/{note['id']}").json()["invoice"]["number"] == inv["invoice_number"]
    assert h["sven"].post(INV, json={"partner_id": str(uuid.uuid4())}).status_code == 422


def test_versand_per_email(lieferung, mailer):
    h, d = lieferung["http"], lieferung
    sven = h["sven"]
    setup_billing(d)
    sven.post(
        f"{API}/partners/{d['k']['id']}/contacts",
        json={"last_name": "Muster", "email": "buchhaltung@example.org", "is_primary": True},
    )
    inv = from_notes(sven, posted_note(d)).json()
    assert sven.post(f"{INV}/{inv['id']}/send", json={}).status_code == 409
    inv = issue(sven, inv).json()
    assert inv["mail_to"] == "buchhaltung@example.org" and inv["can_send"] is True
    sent = sven.post(f"{INV}/{inv['id']}/send", json={})
    assert sent.status_code == 200, sent.text
    message = FakeSMTP.sent[-1]
    assert message["To"] == "buchhaltung@example.org"
    assert message["Subject"] == f"Rechnung {inv['invoice_number']}"
    attachment = next(p for p in message.iter_attachments())
    content = attachment.get_payload(decode=True)
    assert hashlib.sha256(content).hexdigest() == inv["archive_sha256"]
    assert sent.json()["mails"][0]["status"] == "ok"
    bad = sven.post(f"{INV}/{inv['id']}/send", json={"to": "kaputt"})
    assert bad.status_code == 422


def test_textvorlage_lohnanteil(verkauf):
    h = verkauf["http"]
    sven = h["sven"]
    url = f"{SALES}/texts"
    missing = sven.post(url, json={"kind": "labor", "name": "Ohne", "text": "Kein Betrag"})
    assert missing.status_code == 422 and "{lohnanteil}" in missing.json()["detail"]
    header = sven.post(
        url, json={"kind": "header", "name": "Kopf", "text": "Hallo", "is_default": True}
    )
    assert header.status_code == 422
    first = sven.post(
        url, json={"kind": "labor", "name": "Alt", "text": LABOR, "is_default": True}
    ).json()
    second = sven.post(
        url, json={"kind": "labor", "name": "Neu", "text": LABOR, "is_default": True}
    ).json()
    rows = {r["name"]: r for r in sven.get(url).json() if r["kind"] == "labor"}
    assert rows["Neu"]["is_default"] is True and rows["Alt"]["is_default"] is False
    assert rows["Neu"]["kind_label"] == "Hinweis Lohnanteil"
    inactive = sven.put(
        f"{url}/{second['id']}",
        json={
            "kind": "labor",
            "name": "Neu",
            "text": LABOR,
            "is_active": False,
            "is_default": True,
        },
    )
    assert inactive.status_code == 422
    kind_change = sven.put(
        f"{url}/{first['id']}", json={"kind": "footer", "name": "Alt", "text": "x"}
    )
    assert kind_change.status_code == 422
    listed = sven.get(f"{INV}/labor-templates").json()
    assert {t["name"] for t in listed} >= {"Alt", "Neu"}
    assert h["lisa"].get(f"{INV}/labor-templates").status_code == 403


def test_lohnanteil_rechenregel():
    """Summe Lohnanteil netto je Steuersatz, bei Gesamtrabatt anteilig, im Bruttobeleg aus dem
    Nettobetrag (Nr. 65, 8)."""
    lines = [
        S.LineOut(position=1, kind="item", description="A", tax_rate=Decimal(7)),
        S.LineOut(position=2, kind="item", description="B", tax_rate=Decimal(19)),
        S.LineOut(position=3, kind="text", description="Text"),
    ]
    lines[0].line_total, lines[1].line_total = Decimal("107.00"), Decimal("119.00")
    result = S.summarize(lines, "gross", Decimal(10), None)
    # 7 %: 96,30 brutto → 90,00 netto; 50 % Lohn von 107,00 brutto anteilig = 45,00 netto
    # 19 %: 107,10 brutto → 90,00 netto; 20 % Lohn von 119,00 brutto anteilig = 18,00 netto
    total = I.labor_total(result, [Decimal(50), Decimal(20), None])
    assert total == Decimal("63.00")
    assert I.labor_total(result, [None, None, None]) == Decimal(0)


# ============================================================ Gleichzeitigkeit


def sales_client(db, make_client, name):
    f.user(db, name, Role.ERP_SALES)
    http = make_client()
    f.login(http, name)
    return http


@pytest.mark.skipif(
    not IS_POSTGRES, reason="echte Gleichzeitigkeit nur mit PostgreSQL (SQLite: eine Verbindung)"
)
def test_gleichzeitig_ausgeben_vergibt_lueckenlose_nummern(lieferung, db, make_client):
    h, d = lieferung["http"], lieferung
    setup_billing(d)
    clients = [h["sven"], *(sales_client(db, make_client, f"svea{i}") for i in (1, 2))]
    drafts = []
    for _ in range(3):
        inv = h["sven"].post(INV, json={"partner_id": d["k"]["id"]}).json()
        line = {"kind": "item", "item_id": d["a"]["id"], "quantity": "1"}
        drafts.append(save(h["sven"], inv, [line]).json())
    results = []
    barrier = threading.Barrier(3)

    def run(http, inv):
        barrier.wait()
        response = issue(http, inv)
        results.append((response.status_code, response.json().get("invoice_number")))

    threads = [
        threading.Thread(target=run, args=pair) for pair in zip(clients, drafts, strict=True)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [(200, f"RE-{YEAR}-0000{i}") for i in (1, 2, 3)]


@pytest.mark.skipif(
    not IS_POSTGRES, reason="echte Gleichzeitigkeit nur mit PostgreSQL (SQLite: eine Verbindung)"
)
def test_gleichzeitig_berechnen_nur_einmal(lieferung, db, make_client):
    h, d = lieferung["http"], lieferung
    setup_billing(d)
    note = posted_note(d)
    results = []
    barrier = threading.Barrier(2)

    def run(http):
        barrier.wait()
        results.append(from_notes(http, note).status_code)

    clients = (h["sven"], sales_client(db, make_client, "svea"))
    threads = [threading.Thread(target=run, args=(c,)) for c in clients]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [201, 409]
