"""Standard-Preisgruppe, Gegenkonto und Kostenstelle (0.3.2, Nr. 84).

Ein Kunde ohne eigene Preisgruppe bekommt die Preise der Standard-Preisgruppe – samt Lohnanteil
für den Hinweis auf der Rechnung. Ohne Treffer nennt der Hinweis die Preisgruppen, in denen der
Artikel einen Preis hat. Gegenkonto und Kostenstelle stehen am Verkaufspreis, gehen in die
Rechnungsposition über, sind im Entwurf änderbar und mit dem Ausgeben festgeschrieben.
"""

# ruff: noqa: F811 – Fixtures werden importiert und als Parameter verwendet

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import AuditEvent
from tests.fibu_listen import fibu_listen
from tests.test_erp_angebote import SALES, TODAY, verkauf  # noqa: F401
from tests.test_erp_buchungen import API, lager  # noqa: F401
from tests.test_erp_erechnung import erechnung, free_invoice  # noqa: F401
from tests.test_erp_lieferschein import lieferung  # noqa: F401
from tests.test_erp_rechnungen import (
    INV,
    LABOR,
    from_notes,
    inv_body,
    issue,
    items,
    posted_note,
    save,
)


@pytest.fixture(autouse=True)
def _fibu_listen(db):
    """Sachkonten und Kostenstellen, die diese Tests verwenden (0.8.0, Nr. 89)."""
    fibu_listen(
        db,
        accounts=("08400", "0008400", "8400", "8410", "8999", "3400", "8300"),
        cost_centers=("4711-W", "0042", "200"),
    )


FROM = str(TODAY - timedelta(days=30))


def group(http, name, kind="sale"):
    made = http.post(f"{API}/price-groups", json={"name": name, "kind": kind})
    assert made.status_code == 201, made.text
    return made.json()


def make_default(http, g, value=True):
    return http.put(f"{API}/price-groups/{g['id']}/default", json={"is_default": value})


def washing_item(d):
    """Artikel „Wäsche glätten“ mit Preis nur in der Gruppe „Wäscherei“: 2,50 €, Lohn 10 %,
    Gegenkonto 08400, Kostenstelle 4711-W."""
    h = d["http"]
    leo = h["leo"]
    item = leo.post(
        f"{API}/items",
        json={
            "item_number": "0815",
            "name1": "Wäsche glätten",
            "item_type": "manufactured",
            "unit_id": d["a"]["unit_id"],
            "tax_rate_id": d["r7"]["id"],
        },
    ).json()
    g = group(leo, "Wäscherei")
    price = leo.post(
        f"{API}/items/{item['id']}/prices",
        json={
            "kind": "sale",
            "price_group_id": g["id"],
            "price": "2.50",
            "valid_from": FROM,
            "share_basis": "labor_percent",
            "share_value": "10",
            "contra_account": " 08400 ",
            "cost_center": "4711-W",
        },
    )
    assert price.status_code == 201, price.text
    row = price.json()[0]
    assert (row["contra_account"], row["cost_center"]) == ("08400", "4711-W")
    return item, g


def laundry_customer(d):
    """Kunde 4711 ohne Preisgruppe, mit Anschrift und Zahlungsbedingung (für die E-Rechnung)."""
    made = d["http"]["leo"].post(
        f"{API}/partners",
        json={
            "partner_number": "4711",
            "name": "Wäschereikunde",
            "is_customer": True,
            "street": "Musterstraße",
            "house_number": "1",
            "postal_code": "06484",
            "city": "Musterstadt",
            "payment_terms_id": d["k"]["payment_terms_id"],
        },
    )
    assert made.status_code == 201, made.text
    return made.json()


def labor_template(d):
    made = d["http"]["sven"].post(
        f"{SALES}/texts",
        json={"kind": "labor", "name": "WfbM-Hinweis", "text": LABOR, "is_default": True},
    )
    assert made.status_code == 201, made.text


def line(item, quantity="10", **extra):
    return {"kind": "item", "item_id": item["id"], "quantity": quantity, **extra}


# ===================================================================== Standard-Preisgruppe


def test_kunde_ohne_preisgruppe_bekommt_standardpreis_mit_lohnanteil(erechnung, db):
    d, h = erechnung, erechnung["http"]
    item, g = washing_item(d)
    labor_template(d)
    # vorher (Fehlerbild aus dem Piloten): kein Preis, Hinweis nennt die Preisgruppe
    inv = free_invoice(h["sven"], d, [line(item)], partner=d["p"])
    (pos,) = items(inv)
    assert pos["unit_price"] is None and pos["labor_percent"] is None
    assert "Preisgruppe „Wäscherei“" in " ".join(pos["problems"])
    assert inv["totals"]["labor_total"] in (None, "0")
    # Standard festlegen → gleiche Rechnung findet Preis, Lohnanteil und Fibu-Angaben
    assert make_default(h["leo"], g).status_code == 200
    saved = save(h["sven"], inv)
    assert saved.status_code == 200, saved.text
    (pos,) = items(saved.json())
    assert pos["problems"] == []
    assert pos["price_source"] == "Preisgruppe Wäscherei (Standard)"
    assert (pos["labor_percent"], pos["contra_account"], pos["cost_center"]) == (
        "10",
        "08400",
        "4711-W",
    )
    # brutto-Kunde: 2,50 € netto × 1,07 = 2,675 € brutto je Stück
    assert pos["unit_price"] == "2.675"
    # Hinweis zur Ausgleichsabgabe: 10 % vom Nettobetrag nach 5 % Kundenrabatt
    # (25,00 € × 0,95 = 23,75 € → 2,38 €)
    assert saved.json()["totals"]["labor_total"] == "2.38"
    assert "2,38 EUR" in saved.json()["labor_text"]
    # Kunde mit eigener Preisgruppe (K: Wiederverkäufer) bekommt den Standard nicht
    other = free_invoice(h["sven"], d, [line(item)])
    (pos,) = items(other)
    assert pos["unit_price"] is None and "Wäscherei" in " ".join(pos["problems"])


def test_standard_nur_eine_aktive_verkaufsgruppe(erechnung, db):
    h = erechnung["http"]
    leo, lisa = h["leo"], h["lisa"]
    first, second = group(leo, "Wäscherei"), group(leo, "Kantine")
    purchase = group(leo, "Einkauf Großhandel", "purchase")
    assert make_default(lisa, first).status_code == 403  # Lager pflegt keine Kataloge
    assert make_default(leo, purchase).status_code == 422
    rows = make_default(leo, first).json()
    assert [r["name"] for r in rows if r["is_default"]] == ["Wäscherei"]
    rows = make_default(leo, second).json()  # löst den bisherigen Standard ab
    assert [r["name"] for r in rows if r["is_default"]] == ["Kantine"]
    # deaktivierte Gruppe ist kein Standard mehr und kann keiner werden
    off = leo.patch(f"{API}/price-groups/{second['id']}", json={"is_active": False})
    assert off.status_code == 200 and off.json()["is_default"] is False
    assert make_default(leo, second).status_code == 422
    rows = make_default(leo, first).json()
    assert [r["name"] for r in rows if r["is_default"]] == ["Wäscherei"]
    assert make_default(leo, first, False).status_code == 200
    groups = leo.get(f"{API}/price-groups").json()
    assert not any(r["is_default"] for r in groups)
    events = db.execute(
        select(AuditEvent).where(AuditEvent.action == "erp_price_group.default")
    ).scalars()
    assert {e.details["is_default"] for e in events} == {True, False}


# ===================================================================== Gegenkonto, Kostenstelle


def test_fibu_felder_nur_am_verkaufspreis_und_nur_gueltige_zeichen(erechnung):
    d, h = erechnung, erechnung["http"]
    leo, lisa = h["leo"], h["lisa"]
    url = f"{API}/items/{d['a']['id']}/prices"
    base = {"kind": "sale", "price": "7.10", "valid_from": FROM, "min_quantity": "50"}
    bad = leo.post(url, json={**base, "contra_account": "84 00"})
    assert bad.status_code == 422 and "Gegenkonto" in bad.text
    assert leo.post(url, json={**base, "cost_center": "=SUMME(A1)"}).status_code == 422
    assert leo.post(url, json={**base, "cost_center": "x" * 21}).status_code == 422
    purchase = leo.post(
        url,
        json={
            "kind": "purchase",
            "partner_id": d["supplier"]["id"],
            "price": "3",
            "valid_from": FROM,
            "contra_account": "3400",
        },
    )
    assert purchase.status_code == 422 and "Verkaufspreisen" in purchase.text
    assert lisa.post(url, json={**base, "contra_account": "8400"}).status_code == 403
    ok = leo.post(url, json={**base, "contra_account": "0008400", "cost_center": ""})
    assert ok.status_code == 201, ok.text
    row = next(p for p in ok.json() if p["min_quantity"] == "50")
    assert (row["contra_account"], row["cost_center"]) == ("0008400", None)


def test_rechnung_uebernimmt_aendert_und_schreibt_fest(erechnung, db):
    d, h = erechnung, erechnung["http"]
    sven = h["sven"]
    item, g = washing_item(d)
    assert make_default(h["leo"], g).status_code == 200
    customer = laundry_customer(d)
    inv = free_invoice(sven, d, [line(item), line(item, "2", cost_center="0042")], partner=customer)
    first, second = items(inv)
    assert (first["contra_account"], first["cost_center"]) == ("08400", "4711-W")
    assert (second["contra_account"], second["cost_center"]) == ("08400", "0042")
    # ungültige Eingabe in der Position wird abgewiesen
    body = inv_body(inv)
    body["lines"][0]["contra_account"] = "84;00"
    assert sven.put(f"{INV}/{inv['id']}", json=body).status_code == 422
    # leeren = wieder aus dem Preis; geänderter Wert bleibt
    body = inv_body(inv)
    body["lines"][0]["contra_account"] = "8410"
    body["lines"][1]["cost_center"] = None
    saved = sven.put(f"{INV}/{inv['id']}", json=body)
    assert saved.status_code == 200, saved.text
    first, second = items(saved.json())
    assert (first["contra_account"], first["cost_center"]) == ("8410", "4711-W")
    assert second["cost_center"] == "4711-W"
    # Ausgeben: festgeschrieben, auch wenn sich der Preis danach ändert
    done = issue(sven, saved.json())
    assert done.status_code == 200, done.text
    prices = h["leo"].get(f"{API}/items/{item['id']}/prices").json()
    changed = h["leo"].put(
        f"{API}/prices/{prices[0]['id']}",
        json={
            "kind": "sale",
            "price_group_id": g["id"],
            "price": "2.50",
            "valid_from": FROM,
            "contra_account": "8999",
        },
    )
    assert changed.status_code == 200, changed.text
    final = sven.get(f"{INV}/{inv['id']}").json()
    first, _ = items(final)
    assert (first["contra_account"], first["cost_center"]) == ("8410", "4711-W")
    assert sven.put(f"{INV}/{inv['id']}", json=inv_body(final)).status_code == 409
    # Gutschrift übernimmt die Angaben der Rechnung
    credit = sven.post(f"{INV}/{inv['id']}/credit")
    assert credit.status_code == 201, credit.text
    first, second = items(credit.json())
    assert (first["contra_account"], second["cost_center"]) == ("8410", "4711-W")


def test_rechnung_aus_lieferschein_uebernimmt_gegenkonto(erechnung):
    """Auch Positionen aus dem Lieferschein (Preis aus dem Auftrag) bekommen die Angaben aus der
    Preistabelle des Kunden."""
    d, h = erechnung, erechnung["http"]
    leo = h["leo"]
    prices = leo.get(f"{API}/items/{d['a']['id']}/prices").json()
    row = next(p for p in prices if p["partner_id"] == d["k"]["id"])
    changed = leo.put(
        f"{API}/prices/{row['id']}",
        json={
            "kind": "sale",
            "partner_id": d["k"]["id"],
            "price": "6.20",
            "valid_from": row["valid_from"],
            "contra_account": "8300",
            "cost_center": "200",
        },
    )
    assert changed.status_code == 200, changed.text
    created = from_notes(h["sven"], posted_note(d))
    assert created.status_code == 201, created.text
    a, b = items(created.json())
    assert (a["contra_account"], a["cost_center"]) == ("8300", "200")
    assert (b["contra_account"], b["cost_center"]) == (None, None)
