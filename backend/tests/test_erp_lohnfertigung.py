# ruff: noqa: F811 – Fixtures werden aus anderen Testmodulen übernommen
"""VAMIREO.erp 0.7.0: Lohnfertigung (Nr. 88).

Fertigungsauftrag ohne Stückliste für den bestellten Lohnfertigungsartikel, Kundenartikelnummern
und Sammellieferschein über alle offenen Aufträge eines Kunden – höchstens der freie Bestand.
Nur synthetische Daten.
"""

import io
import uuid
from datetime import date, timedelta

import pytest
from pypdf import PdfReader
from sqlalchemy import select

from app.erp.models import ErpProductionOrder, ErpUnit
from tests.test_erp_angebote import SALES, verkauf  # noqa: F401
from tests.test_erp_auftraege import confirm, new_order, save
from tests.test_erp_buchungen import API, book, lager  # noqa: F401
from tests.test_erp_fertigung import FA, fertigung, report, stock_row  # noqa: F401

PP = f"{API}/production-proposals"


def pdf_text(content: bytes) -> str:
    return " ".join(page.extract_text() for page in PdfReader(io.BytesIO(content)).pages)


@pytest.fixture
def lohn(verkauf, db):
    """Lohnfertigungsartikel LF-4711 (Fertigungsteil ohne Stückliste, 100 % Lohnanteil) mit
    Kundenpreis für den Kunden 0815."""
    h = verkauf["http"]
    leo = h["leo"]
    stk = db.execute(select(ErpUnit).where(ErpUnit.code == "Stk")).scalar_one()
    item = leo.post(
        f"{API}/items",
        json={
            "item_number": "LF-4711",
            "name1": "Montage Gehäuse",
            "item_type": "manufactured",
            "unit_id": str(stk.id),
            "tax_rate_id": verkauf["r19"]["id"],
        },
    )
    assert item.status_code == 201, item.text
    item = item.json()
    price = leo.post(
        f"{API}/items/{item['id']}/prices",
        json={
            "kind": "sale",
            "price": "2.50",
            "partner_id": verkauf["k"]["id"],
            "valid_from": str(date.today() - timedelta(days=30)),
        },
    )
    assert price.status_code == 201, price.text
    return {**verkauf, "lf": item, "target": verkauf["bins"]["PROD/STANDARD"]}


def lf_order(d, quantity="5", http=None, **extra):
    body = {
        "item_id": d["lf"]["id"],
        "quantity": quantity,
        "target_bin_id": d["target"],
        **extra,
    }
    return (http or d["http"]["leo"]).post(FA, json=body)


# ============================================================ Fertigungsauftrag ohne Stückliste


def test_fa_ohne_stueckliste_bucht_fertigware(lohn, db):
    d = lohn
    h = d["http"]
    # ohne Wahl: Hinweis auf „ohne Stückliste“
    missing = lf_order(d)
    assert missing.status_code == 422
    assert "ohne Stückliste" in missing.json()["detail"]
    created = lf_order(d, without_bom=True)
    assert created.status_code == 201, created.text
    order = created.json()
    assert order["bom_id"] is None and order["bom_version"] is None
    assert order["components"] == []
    released = h["leo"].post(
        f"{FA}/{order['id']}/release", json={"version": order["version"], "allow_shortage": False}
    )
    assert released.status_code == 200, released.text
    order = released.json()
    done = report(h["lisa"], order, "5", rows=[], finish=True)
    assert done.status_code in (200, 201), done.text
    assert stock_row(h["leo"], d["lf"])["available"] == "5"
    final = h["leo"].get(f"{FA}/{order['id']}").json()
    assert final["status"] == "completed"
    pdf = h["leo"].get(f"{FA}/{order['id']}/pdf")
    assert pdf.status_code == 200
    assert "ohne St" in pdf_text(pdf.content)
    row = db.get(ErpProductionOrder, uuid.UUID(order["id"]))
    assert row.bom_id is None


def test_fa_ohne_stueckliste_abgewiesen(lohn, db):
    d = lohn
    h = d["http"]
    stk = db.execute(select(ErpUnit).where(ErpUnit.code == "Stk")).scalar_one()

    def other(number, item_type, **extra):
        response = h["leo"].post(
            f"{API}/items",
            json={
                "item_number": number,
                "name1": number,
                "item_type": item_type,
                "unit_id": str(stk.id),
                **extra,
            },
        )
        assert response.status_code == 201, response.text
        return response.json()

    for item in (
        other("EK-1", "purchased"),
        other("DL-LF-1", "service"),
    ):
        response = h["leo"].post(
            FA, json={"item_id": item["id"], "quantity": "1", "without_bom": True}
        )
        assert response.status_code == 422, response.text
    loose = other("LF-NL", "manufactured", stock_managed=False)
    response = h["leo"].post(
        FA, json={"item_id": loose["id"], "quantity": "1", "without_bom": True}
    )
    assert response.status_code == 422 and "Lager" in response.text
    # Default deny: Lager und Revision legen keine Aufträge an
    assert lf_order(d, http=h["lisa"], without_bom=True).status_code == 403
    assert lf_order(d, http=h["rita"], without_bom=True).status_code == 403


def test_fa_ohne_stueckliste_trotz_freigegebener_stueckliste(fertigung):
    d = fertigung
    response = d["http"]["leo"].post(
        FA,
        json={
            "item_id": d["head"]["id"],
            "quantity": "10",
            "target_bin_id": d["target"],
            "without_bom": True,
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["components"] == []
    with_bom = d["http"]["leo"].post(
        FA, json={"item_id": d["head"]["id"], "quantity": "10", "target_bin_id": d["target"]}
    )
    assert with_bom.status_code == 201
    assert len(with_bom.json()["components"]) == 2


def test_fertigungsvorschlag_ohne_stueckliste(lohn):
    d = lohn
    h = d["http"]
    order = save(
        h["sven"],
        new_order(h["sven"], d["k"]),
        [{"kind": "item", "item_id": d["lf"]["id"], "quantity": "8"}],
    )
    confirm(h["sven"], order)
    assert h["leo"].post(f"{PP}/check").status_code == 200
    proposal = next(p for p in h["leo"].get(PP).json() if p["item_number"] == "LF-4711")
    assert proposal["without_bom"] is True
    assert proposal["demand"] == "8"
    assert proposal["can_release"] is True
    released = h["leo"].post(f"{PP}/{proposal['id']}/release")
    assert released.status_code == 200, released.text
    fa = h["leo"].get(f"{FA}/{released.json()['order_id']}").json()
    assert fa["bom_id"] is None and fa["components"] == []
    assert fa["status"] == "planned"
    assert fa["quantity"] == "8"


# ============================================================ Kundenartikelnummern

CN = "0077-A"


def set_numbers(http, item, entries):
    return http.put(f"{API}/items/{item['id']}/customer-numbers", json={"entries": entries})


def test_kundenartikelnummern_pflegen_und_suchen(lohn):
    d = lohn
    h = d["http"]
    leo, k = h["leo"], d["k"]
    saved = set_numbers(leo, d["lf"], [{"partner_id": k["id"], "customer_item_number": CN}])
    assert saved.status_code == 200, saved.text
    assert saved.json()[0]["customer_item_number"] == CN  # führende Nullen bleiben
    assert saved.json()[0]["partner"] == "0815 Weltladen Musterstadt"
    detail = leo.get(f"{API}/items/{d['lf']['id']}").json()
    assert [c["customer_item_number"] for c in detail["customer_numbers"]] == [CN]
    # Suche: mit Kunde auch über seine Nummer, ohne Kunde nicht
    hits = leo.get(f"{API}/items", params={"q": "0077", "partner_id": k["id"]}).json()["items"]
    assert [(i["item_number"], i["customer_item_number"]) for i in hits] == [("LF-4711", CN)]
    assert leo.get(f"{API}/items", params={"q": "0077"}).json()["items"] == []
    other = leo.get(f"{API}/items", params={"q": "0077", "partner_id": d["p"]["id"]}).json()
    assert other["items"] == []
    # Prüfungen
    twice = set_numbers(
        leo,
        d["lf"],
        [
            {"partner_id": k["id"], "customer_item_number": "1"},
            {"partner_id": k["id"], "customer_item_number": "2"},
        ],
    )
    assert twice.status_code == 422
    supplier = set_numbers(
        leo, d["lf"], [{"partner_id": d["supplier"]["id"], "customer_item_number": "9"}]
    )
    assert supplier.status_code == 422 and "Kunden" in supplier.text
    blank = set_numbers(leo, d["lf"], [{"partner_id": k["id"], "customer_item_number": "  "}])
    assert blank.status_code == 422
    taken = set_numbers(leo, d["a"], [{"partner_id": k["id"], "customer_item_number": "0077-a"}])
    assert taken.status_code == 409 and "LF-4711" in taken.text
    # dieselbe Nummer bei einem anderen Kunden ist erlaubt
    shared = set_numbers(leo, d["a"], [{"partner_id": d["p"]["id"], "customer_item_number": CN}])
    assert shared.status_code == 200, shared.text
    # Default deny: Lager, Verkauf und Revision pflegen keine Artikel
    for name in ("lisa", "sven", "rita"):
        assert set_numbers(h[name], d["lf"], []).status_code == 403
    # Leere Liste entfernt die Nummern
    assert set_numbers(leo, d["lf"], []).json() == []


def test_kundenartikelnummer_auf_auftrag_lieferschein_und_rechnung(lohn, db):
    from tests.test_erp_erechnung import FULL_COMPANY, NS, tree
    from tests.test_erp_lieferschein import from_order, post, suggest
    from tests.test_erp_rechnungen import INV, from_notes, issue

    d = lohn
    h = d["http"]
    sven, k = h["sven"], d["k"]
    assert h["erik"].put(f"{SALES}/company", json=FULL_COMPANY).status_code == 200
    stk = next(u for u in h["erik"].get(f"{API}/units").json() if u["code"] == "Stk")
    assert (
        h["erik"].patch(f"{API}/units/{stk['id']}", json={"unece_code": "H87"}).status_code == 200
    )
    assert (
        set_numbers(
            h["leo"], d["lf"], [{"partner_id": k["id"], "customer_item_number": CN}]
        ).status_code
        == 200
    )
    assert book(h["leo"], "initial", d["lf"], d["target"], 10).status_code == 201
    order = save(
        sven,
        new_order(sven, k),
        [{"kind": "item", "item_id": d["lf"]["id"], "quantity": "4"}],
    )
    assert order["lines"][0]["customer_item_number"] == CN
    order = confirm(sven, order)
    ab = sven.get(f"{SALES}/orders/{order['id']}/pdf")
    assert ab.status_code == 200 and f"Ihre Art.-Nr. {CN}" in pdf_text(ab.content)
    note = suggest(h["lisa"], from_order(sven, order))
    assert note["lines"][0]["customer_item_number"] == CN
    posted = post(h["lisa"], note)
    assert posted.status_code == 200, posted.text
    ls = sven.get(f"{API}/deliveries/{note['id']}/pdf")
    assert ls.status_code == 200 and f"Ihre Art.-Nr. {CN}" in pdf_text(ls.content)
    created = from_notes(sven, posted.json())
    assert created.status_code == 201, created.text
    inv = created.json()
    line = next(x for x in inv["lines"] if x["kind"] == "item")
    assert line["customer_item_number"] == CN
    # Nummer am Artikel ändern: der Entwurf zieht nach, die ausgegebene Rechnung nicht mehr
    issued = issue(sven, inv)
    assert issued.status_code == 200, issued.text
    assert (
        set_numbers(
            h["leo"], d["lf"], [{"partner_id": k["id"], "customer_item_number": "NEU-1"}]
        ).status_code
        == 200
    )
    again = sven.get(f"{INV}/{inv['id']}").json()
    assert next(x for x in again["lines"] if x["kind"] == "item")["customer_item_number"] == CN
    xml = sven.get(f"{INV}/{inv['id']}/xml")
    assert xml.status_code == 200
    root = tree(xml.content)
    found = root.xpath("//ram:SpecifiedTradeProduct/ram:BuyerAssignedID", namespaces=NS)
    assert [x.text for x in found] == [CN]
    pdf = sven.get(f"{INV}/{inv['id']}/pdf")
    assert f"Ihre Art.-Nr. {CN}" in pdf_text(pdf.content)
