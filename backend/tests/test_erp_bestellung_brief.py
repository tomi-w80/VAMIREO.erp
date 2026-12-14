# ruff: noqa: F811 – Fixtures werden aus anderen Testmodulen übernommen
"""VAMIREO.erp 0.37.5: Bestellung als Geschäftsbrief (Nr. 70 B1–B6).

Briefkopf und Fußzeile aus den Firmendaten, Lieferant im Anschriftfeld, „Erstellt von“ mit der
angemeldeten Person (B4), eigene Formulare der Belegart „Bestellung“ (B2), Nachdruck schon
ausgegebener Bestellungen im neuen Layout (B3). Positive und negative Fälle; nur synthetische
Daten.
"""

import uuid

from sqlalchemy import select

from app.erp import forms as F
from app.erp import stock as core
from app.erp.models import ErpPurchaseOrder
from app.models import AuditEvent, Role, User
from tests import factories
from tests.test_erp_buchungen import API, book, lager  # noqa: F401
from tests.test_erp_einkauf import einkauf, proposal_for, release  # noqa: F401
from tests.test_erp_einkauf_frei import new_draft, other_item, save
from tests.test_erp_erechnung import FULL_COMPANY
from tests.test_erp_formulare import FORMS, letterhead, new_form, texts, upload, user_id

PURCHASE = f"{API}/purchase"
SALES = f"{API}/sales"


def rename(db, username, display_name):
    person = db.execute(select(User).where(User.username == username)).scalar_one()
    person.display_name = display_name
    db.commit()


def released(einkauf):
    """Bestellung aus dem Vorschlag (8 Stück Bestand → 17 Stück zu 1,50 EUR)."""
    h, item = einkauf["http"], einkauf["p_item"]
    assert book(h["leo"], "initial", item, einkauf["roh"], 8).status_code == 201
    response = release(h["leo"], proposal_for(h["leo"], item))
    assert response.status_code == 201, response.text
    return response.json()


def pdf_of(http, order):
    response = http.get(f"{PURCHASE}/orders/{order['id']}/pdf")
    assert response.status_code == 200, response.text
    return texts(response.content)


def choose(http, order, form_id):
    return http.put(f"{PURCHASE}/orders/{order['id']}/form", json={"form_id": form_id})


# ===================================================================== Geschäftsbrief (B1, B4)


def test_bestellung_als_geschaeftsbrief(einkauf, db, make_client):
    h = einkauf["http"]
    erik, leo = h["erik"], h["leo"]
    assert erik.put(f"{SALES}/company", json=FULL_COMPANY).status_code == 200
    rename(db, "leo", "Leonie Lehmann")
    order = released(einkauf)
    assert order["form_id"] is None and order["form_name"] is None
    page = pdf_of(leo, order)[0]
    # Titel mit Nummer, Lieferant im Anschriftfeld, Absenderzeile und Fußzeile aus den Firmendaten
    assert f"Bestellung {order['order_number']}" in page
    assert "Muster Schrauben GmbH" in page and "Musterweg 1" in page
    assert "Lebenshilfe Musterkreis gGmbH · Industrieweg 7" in page
    assert "Steuernummer" in page and "DE02120300000000202051" in page
    # Infoblock: Lieferanten-Nr. und „Erstellt von“ = angemeldete Person (B4)
    assert "Lieferanten-Nr." in page and "70001" in page
    assert "Erstellt von" in page and "Leonie Lehmann" in page
    assert "03473 12345" in page
    # Position mit Preis, Summen, Bedingungen, Hinweis auf die Bestellnummer
    assert "Schraube M6" in page and "1,50" in page
    assert "Summe netto" in page and "Gesamtbetrag" in page and "zzgl. USt. 19" in page
    assert "Rabatt" not in page
    assert "30 Tage netto" in page and "frei Haus" in page and "Lieferrampe 2" in page
    assert f"unsere Bestellnummer {order['order_number']}" in page
    # B4: beim Druck durch eine andere Person steht diese als „Erstellt von“
    factories.user(db, "lena", Role.ERP_LEAD)
    rename(db, "lena", "Lena Beispiel")
    lena = make_client()
    factories.login(lena, "lena")
    other = pdf_of(lena, order)[0]
    assert "Lena Beispiel" in other and "Leonie Lehmann" not in other


def test_bestellung_gemischt_netto_brutto(einkauf):
    h, item, a = einkauf["http"], einkauf["p_item"], einkauf["a"]
    leo = h["leo"]
    washer = other_item(einkauf)
    assigned = leo.post(
        f"{PURCHASE}/items/{washer['id']}/suppliers",
        json={"partner_id": a["id"], "valid_from": str(core.today_berlin()), "lead_time_days": 2},
    )
    assert assigned.status_code == 201, assigned.text
    gross = leo.post(
        f"{API}/items/{washer['id']}/prices",
        json={
            "kind": "purchase",
            "partner_id": a["id"],
            "price": "0.12",
            "tax_mode": "gross",
            "min_quantity": "1",
            "valid_from": str(core.today_berlin()),
        },
    )
    assert gross.status_code == 201, gross.text
    order = new_draft(leo, a)
    lines = [
        {"item_id": item["id"], "quantity": "12"},
        {"item_id": washer["id"], "quantity": "100"},
    ]
    d = save(leo, order, lines).json()
    assert d["can_release"] is True, d
    ok = leo.post(f"{PURCHASE}/orders/{d['id']}/release", json={"version": d["version"]})
    assert ok.status_code == 200, ok.text
    assert {x["tax_mode"] for x in ok.json()["lines"]} == {"net", "gross"}
    page = pdf_of(leo, d)[0]
    assert "netto oder brutto wie je Position angegeben" in page
    assert "Preis brutto" in page and "Preis netto" in page
    # nur netto: Standardsatz, kein Hinweis je Position
    net = new_draft(leo, a)
    net = save(leo, net, lines[:1]).json()
    leo.post(f"{PURCHASE}/orders/{net['id']}/release", json={"version": net["version"]})
    plain = pdf_of(leo, net)[0]
    assert "Preis netto" not in plain and "je Position" not in plain
    assert "zzgl. USt." in plain


def test_bestellung_pdf_rechte_und_entwurf(einkauf):
    h = einkauf["http"]
    order = released(einkauf)
    for name in ("lisa",):
        assert h[name].get(f"{PURCHASE}/orders/{order['id']}/pdf").status_code == 403
    draft = new_draft(h["leo"], einkauf["b"])
    assert h["leo"].get(f"{PURCHASE}/orders/{draft['id']}/pdf").status_code == 409
    assert h["leo"].get(f"{PURCHASE}/orders/{uuid.uuid4()}/pdf").status_code == 404


# ===================================================================== Eigene Formulare (B2, B3)


def test_bestellung_auf_formular_und_vorschlag(einkauf, db):
    h = einkauf["http"]
    erik, leo = h["erik"], h["leo"]
    assert erik.put(f"{SALES}/company", json=FULL_COMPANY).status_code == 200
    # B3: schon ausgegebene Bestellung ohne Formular wird im neuen Layout nachgedruckt
    old = released(einkauf)
    assert "Bestellung" in pdf_of(leo, old)[0]
    form = new_form(erik, "Bestellung Briefpapier", ["purchase"], [user_id(db, "leo")])
    assert form["kind_labels"] == ["Bestellung"]
    assert upload(erik, form, letterhead()).status_code == 201
    choices = leo.get(f"{FORMS}/choices", params={"kind": "purchase"}).json()
    assert [c["name"] for c in choices] == ["Bestellung Briefpapier"]
    assert leo.get(f"{FORMS}/choices", params={"kind": "invoice"}).json() == []
    # neuer Entwurf: genau ein Formular zur Wahl → vorgeschlagen
    draft = new_draft(leo, einkauf["b"])
    assert (draft["form_id"], draft["form_name"]) == (form["id"], "Bestellung Briefpapier")
    assert draft["can_choose_form"] is True
    # schon freigegebene Bestellung: Formular nachträglich wählbar (B3)
    chosen = choose(leo, old, form["id"])
    assert chosen.status_code == 200, chosen.text
    assert chosen.json()["form_name"] == "Bestellung Briefpapier"
    pages = pdf_of(leo, old)
    assert "FORMULAR-SEITE-1" in pages[0] and "Muster Schrauben GmbH" in pages[0]
    # Formular ersetzt Absenderzeile und Fußzeile aus den Firmendaten
    assert "Industrieweg 7" not in "\n".join(pages)
    assert "Steuernummer" not in "\n".join(pages)
    # zurück auf den Briefkopf aus den Firmendaten
    back = choose(leo, old, None)
    assert back.status_code == 200 and back.json()["form_id"] is None
    assert "FORMULAR-SEITE-1" not in pdf_of(leo, old)[0]
    actions = [
        e.details
        for e in db.execute(
            select(AuditEvent).where(
                AuditEvent.entity_id == old["id"], AuditEvent.action == "erp.purchase.form_chosen"
            )
        ).scalars()
    ]
    # Protokoll ohne Inhalte: nur, ob ein eigenes Formular oder der Briefkopf gilt
    assert sorted(x["form"] for x in actions) == ["Briefkopf", "eigenes"]
    # Formular ist jetzt im Gebrauch (Entwurf trägt es) und lässt sich nicht mehr löschen
    assert F.in_use(db, uuid.UUID(form["id"])) is True
    assert erik.delete(f"{FORMS}/{form['id']}").status_code == 409


def test_bestellung_formularwahl_pruefungen(einkauf, db):
    h = einkauf["http"]
    erik, leo = h["erik"], h["leo"]
    order = released(einkauf)
    sales_only = new_form(erik, "Rechnung Briefpapier", ["invoice"], [user_id(db, "leo")])
    foreign = new_form(erik, "Bestellung Erik", ["purchase"], [user_id(db, "erik")])
    for f in (sales_only, foreign):
        assert upload(erik, f, letterhead()).status_code == 201
    # falsche Belegart und nicht zugeordnetes Formular: abgelehnt
    for f in (sales_only, foreign):
        refused = choose(leo, order, f["id"])
        assert refused.status_code == 422 and "nicht zur Wahl" in refused.text
    assert choose(leo, order, str(uuid.uuid4())).status_code == 422
    # Rechte: nur wer Bestellungen freigeben darf
    for name in ("lisa", "rita"):
        assert choose(h[name], order, None).status_code == 403
    assert choose(leo, {"id": str(uuid.uuid4())}, None).status_code == 404
    detail = h["rita"].get(f"{PURCHASE}/orders/{order['id']}")
    if detail.status_code == 200:
        assert detail.json()["can_choose_form"] is False
    # gesetztes Formular darf bleiben, auch wenn es inzwischen deaktiviert ist
    mine = new_form(erik, "Bestellung Leo", ["purchase"], [user_id(db, "leo")])
    assert upload(erik, mine, letterhead()).status_code == 201
    chosen = choose(leo, order, mine["id"])
    assert chosen.status_code == 200, chosen.text
    changed = erik.put(
        f"{FORMS}/{mine['id']}",
        json={
            "name": "Bestellung Leo",
            "kinds": ["purchase"],
            "is_active": False,
            "user_ids": [user_id(db, "leo")],
        },
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["in_use"] is True
    assert leo.get(f"{FORMS}/choices", params={"kind": "purchase"}).json() == []
    assert choose(leo, order, mine["id"]).status_code == 200
    # ohne Fassung am Bestelldatum: Briefkopf aus den Firmendaten
    row = db.get(ErpPurchaseOrder, uuid.UUID(order["id"]))
    assert F.pages_for(db, row.form_id, row.order_date.replace(year=2000)) is None


def test_vorschlag_mehrere_formulare_kein_vorschlag(einkauf, db):
    h = einkauf["http"]
    erik, leo = h["erik"], h["leo"]
    for name in ("Bestellung A", "Bestellung B"):
        f = new_form(erik, name, ["purchase"], [user_id(db, "leo")])
        assert upload(erik, f, letterhead()).status_code == 201
    assert new_draft(leo, einkauf["b"])["form_id"] is None
    assert released(einkauf)["form_id"] is None
