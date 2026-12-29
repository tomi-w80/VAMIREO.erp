"""Hinweis Lohnanteil auf Angebot und Auftragsbestätigung (1.1.0, Nr. 91).

Wie bei der Rechnung: Vorlage im Belegkopf (Vorschlag = Standardvorlage), Summe Lohnanteil netto
und Hinweistext im Entwurf live, beim Ausgeben bzw. Bestätigen festgeschrieben; der Auftrag
übernimmt die Vorlage aus dem Angebot. Nur Vorlagen der Art „Hinweis Lohnanteil“.
"""

import uuid

from tests.test_erp_angebote import SALES, new_quote, verkauf  # noqa: F401, F811
from tests.test_erp_angebote import save as save_quote
from tests.test_erp_auftraege import confirm, new_order, save
from tests.test_erp_buchungen import lager  # noqa: F401
from tests.test_erp_rechnungen import setup_billing
from tests.test_erp_stuecklisten import pdf_text


#: A 10 × 6,20 = 62,00 € (60 % Lohnanteil) · B 3 × 15,00 € (ohne Anteil)
def two_lines(v):
    return [
        {"kind": "item", "item_id": v["a"]["id"], "quantity": "10"},
        {"kind": "item", "item_id": v["b"]["id"], "quantity": "3"},
    ]


def test_angebot_lohnanteil_entwurf_ausgabe_pdf_und_auftrag(verkauf):  # noqa: F811
    h, k = verkauf["http"], verkauf["k"]
    template = setup_billing(verkauf)
    sven = h["sven"]
    quote = new_quote(sven, k)
    assert quote["labor_template_id"] == template["id"]  # Vorschlag: Standardvorlage
    saved = save_quote(sven, quote, two_lines(verkauf))
    assert saved["totals"]["labor_total"] == "37.2"
    assert "37,20 EUR" in saved["totals"]["labor_text"]
    # Vorschau rechnet ebenso
    calc = sven.post(
        f"{SALES}/quotes/calculate",
        json={
            k_: saved[k_]
            for k_ in ("partner_id", "quote_date", "valid_until", "price_mode", "contact_id")
        }
        | {"lines": two_lines(verkauf), "labor_template_id": template["id"]},
    )
    assert calc.status_code == 200 and calc.json()["labor_total"] == "37.2"
    draft_pdf = pdf_text(sven.get(f"{SALES}/quotes/{saved['id']}/pdf").content)
    assert "darin Arbeitsleistung" in draft_pdf and "37,20" in draft_pdf

    issued = sven.post(f"{SALES}/quotes/{saved['id']}/issue").json()
    assert issued["totals"]["labor_total"] == "37.2"
    # Festgeschrieben: eine spätere Änderung der Vorlage ändert das Angebot nicht
    changed = sven.put(
        f"{SALES}/texts/{template['id']}",
        json={**template, "text": "Neu: {lohnanteil}"},
    )
    assert changed.status_code == 200, changed.text
    again = sven.get(f"{SALES}/quotes/{saved['id']}").json()
    assert (
        "37,20 EUR" in again["totals"]["labor_text"] and "Neu:" not in again["totals"]["labor_text"]
    )
    final_pdf = pdf_text(sven.get(f"{SALES}/quotes/{saved['id']}/pdf").content)
    assert "darin Arbeitsleistung" in final_pdf

    # Auftrag aus dem Angebot übernimmt die Vorlage; Bestätigung schreibt Summe und Text fest
    order = sven.post(f"{SALES}/quotes/{saved['id']}/order").json()
    assert order["labor_template_id"] == template["id"]
    assert order["totals"]["labor_total"] == "37.2"
    assert "Neu: 37,20 EUR" in order["totals"]["labor_text"]  # Entwurf: aktueller Text
    confirmed = confirm(sven, order)
    assert confirmed["totals"]["labor_total"] == "37.2"
    pdf = pdf_text(sven.get(f"{SALES}/orders/{order['id']}/pdf").content)
    assert "darin Arbeitsleistung" in pdf and "37,20" in pdf
    # Nach „Ändern“ und erneutem Bestätigen bleibt der Hinweis erhalten
    reopened = sven.post(f"{SALES}/orders/{order['id']}/reopen")
    assert reopened.status_code == 200, reopened.text
    assert reopened.json()["totals"]["labor_total"] == "37.2"


def test_auftrag_ohne_hinweis_und_falsche_vorlage(verkauf):  # noqa: F811
    h, k = verkauf["http"], verkauf["k"]
    setup_billing(verkauf)
    sven = h["sven"]
    order = new_order(sven, k)
    assert order["labor_template_id"] is not None
    # Ohne Vorlage: Summe ja, kein Text, kein Hinweis auf dem PDF
    saved = save(sven, order, two_lines(verkauf), labor_template_id=None)
    assert saved["labor_template_id"] is None
    assert saved["totals"]["labor_total"] == "37.2" and saved["totals"]["labor_text"] is None
    confirmed = confirm(sven, saved)
    assert confirmed["totals"]["labor_text"] is None
    # Ohne Lohnanteil in den Preisen keine Zeile „darin Arbeitsleistung“
    plain = new_order(sven, k)
    plain = save(sven, plain, two_lines(verkauf)[1:])
    assert plain["totals"]["labor_total"] == "0"
    assert "darin Arbeitsleistung" not in pdf_text(
        sven.get(f"{SALES}/orders/{plain['id']}/pdf").content
    )
    # Nur Vorlagen der Art „Hinweis Lohnanteil“
    header = sven.post(
        f"{SALES}/texts", json={"kind": "header", "name": "Kopf", "text": "Guten Tag"}
    ).json()
    for wrong in (header["id"], str(uuid.uuid4())):
        response = sven.put(
            f"{SALES}/orders/{plain['id']}",
            json={
                **{
                    key: plain[key]
                    for key in (
                        "partner_id",
                        "contact_id",
                        "order_date",
                        "requested_date",
                        "customer_order_ref",
                        "delivery_address_id",
                        "price_mode",
                        "discount_percent",
                        "discount_amount",
                    )
                },
                "lines": two_lines(verkauf),
                "labor_template_id": wrong,
                "version": plain["version"],
            },
        )
        assert response.status_code == 422, response.text
    quote = new_quote(sven, k)
    response = sven.put(
        f"{SALES}/quotes/{quote['id']}",
        json={
            **{
                key: quote[key]
                for key in ("partner_id", "contact_id", "quote_date", "valid_until", "price_mode")
            },
            "lines": [],
            "labor_template_id": header["id"],
            "version": quote["version"],
        },
    )
    assert response.status_code == 422 and "Lohnanteil" in response.json()["detail"]


def test_kopie_und_rechte(verkauf):  # noqa: F811
    h, k = verkauf["http"], verkauf["k"]
    template = setup_billing(verkauf)
    quote = save_quote(h["sven"], new_quote(h["sven"], k), two_lines(verkauf))
    copy = h["sven"].post(f"{SALES}/quotes/{quote['id']}/copy")
    assert copy.status_code == 201, copy.text
    assert copy.json()["labor_template_id"] == template["id"]
    # Lesen mit Leserecht, Ändern nur mit Bearbeitungsrecht (wie bisher)
    assert h["rita"].get(f"{SALES}/quotes/{quote['id']}").json()["totals"]["labor_total"] == "37.2"
    assert h["lisa"].get(f"{SALES}/quotes/{quote['id']}").status_code == 403
