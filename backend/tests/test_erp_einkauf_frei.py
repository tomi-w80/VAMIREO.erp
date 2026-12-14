# ruff: noqa: F811 – Fixtures werden aus anderen Testmodulen übernommen
"""VAMIREO.erp 0.29.1: Bestellmenge im Vorschlag von Hand, Bestellung ohne Vorschlag (Entwurf).

Positive und negative Fälle; nur synthetische Daten.
"""

from datetime import timedelta

from sqlalchemy import select

from app.erp import purchase as P
from app.models import AuditEvent
from tests.test_erp_buchungen import API, book, lager  # noqa: F401
from tests.test_erp_einkauf import (  # noqa: F401
    TODAY,
    einkauf,
    open_count,
    proposal_for,
    release,
)

PURCHASE = f"{API}/purchase"


def set_quantity(http, proposal, quantity):
    return http.put(f"{PURCHASE}/proposals/{proposal['id']}/quantity", json={"quantity": quantity})


def new_draft(http, partner):
    response = http.post(f"{PURCHASE}/orders", json={"partner_id": partner["id"]})
    assert response.status_code == 201, response.text
    return response.json()


def save(http, order, lines, **extra):
    return http.put(
        f"{PURCHASE}/orders/{order['id']}",
        json={"version": order["version"], "lines": lines, **extra},
    )


def other_item(einkauf, number="400020", name="Unterlegscheibe M6"):
    """Artikel ohne Lieferantenzuordnung."""
    h = einkauf["http"]
    response = h["leo"].post(
        f"{API}/items",
        json={
            "item_number": number,
            "name1": name,
            "item_type": "purchased",
            "unit_id": einkauf["p_item"]["unit_id"],
            "tax_rate_id": einkauf["rate"]["id"],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


# ============================================================ Menge im Vorschlag


def test_menge_im_vorschlag_von_hand(einkauf, db):
    h, item = einkauf["http"], einkauf["p_item"]
    leo = h["leo"]
    assert book(leo, "initial", item, einkauf["roh"], 8).status_code == 201
    p = proposal_for(leo, item)
    assert (p["quantity"], p["calculated_quantity"], p["manual_quantity"]) == ("17", "17", None)

    # 30 statt 17: Staffel ab 10 → 1,50
    changed = set_quantity(leo, p, "30")
    assert changed.status_code == 200, changed.text
    p = changed.json()
    assert (p["quantity"], p["calculated_quantity"], p["manual_quantity"]) == ("30", "17", "30")
    assert p["price"]["unit_price"] == "1.5" and p["can_release"] is True

    # 5 Stück: Staffel ab 1 → 2,00; die Freigabe bestellt die eingetragene Menge
    p = set_quantity(leo, p, "5").json()
    assert p["quantity"] == "5" and p["price"]["unit_price"] == "2"
    released = release(leo, p)
    assert released.status_code == 201, released.text
    line = released.json()["lines"][0]
    assert (line["quantity"], line["unit_price"]) == ("5", "2")

    # nach der Freigabe nicht mehr änderbar
    assert set_quantity(leo, p, "6").status_code == 409


def test_menge_zuruecksetzen_und_pruefungen(einkauf):
    h, item = einkauf["http"], einkauf["p_item"]
    leo = h["leo"]
    book(leo, "initial", item, einkauf["roh"], 8)
    p = proposal_for(leo, item)
    assert set_quantity(leo, p, "0").status_code == 422
    assert set_quantity(leo, p, "-3").status_code == 422
    assert set_quantity(h["lisa"], p, "20").status_code == 403
    assert set_quantity(h["rita"], p, "20").status_code == 403
    set_quantity(leo, p, "20")
    reset = set_quantity(leo, p, None).json()
    assert (reset["quantity"], reset["manual_quantity"]) == ("17", None)
    # eine neue Bedarfsprüfung lässt die Handmenge stehen
    set_quantity(leo, p, "20")
    assert leo.post(f"{PURCHASE}/proposals/check").status_code == 200
    assert proposal_for(leo, item)["quantity"] == "20"


def test_handmenge_ohne_sollbestand_macht_freigabefaehig(einkauf):
    h, item = einkauf["http"], einkauf["p_item"]
    leo = h["leo"]
    current = leo.get(f"{API}/items/{item['id']}").json()
    updated = leo.patch(
        f"{API}/items/{item['id']}", json={"version": current["version"], "target_stock": None}
    )
    assert updated.status_code == 200, updated.text
    book(leo, "initial", item, einkauf["roh"], 8)
    p = proposal_for(leo, item)
    assert [i["code"] for i in p["issues"]] == ["no_target"] and p["can_release"] is False
    p = set_quantity(leo, p, "12").json()
    assert p["issues"] == [] and p["can_release"] is True
    assert release(leo, p).json()["lines"][0]["quantity"] == "12"


# ============================================================ Bestellung ohne Vorschlag


def test_bestellung_ohne_vorschlag_entwurf_und_freigabe(einkauf, db):
    h, item, a = einkauf["http"], einkauf["p_item"], einkauf["a"]
    leo = h["leo"]
    washer = other_item(einkauf)
    order = new_draft(leo, a)
    assert order["order_number"] == f"BE-{TODAY.year}-00001"
    assert (order["status"], order["status_label"]) == ("draft", "Entwurf")
    assert order["can_edit"] and order["can_delete"] and not order["can_send"]
    assert order["can_release"] is False  # noch keine Position
    # Entwurf: kein PDF, kein Versand, kein Wareneingang
    assert leo.get(f"{PURCHASE}/orders/{order['id']}/pdf").status_code == 409
    assert leo.post(f"{PURCHASE}/orders/{order['id']}/send", json={}).status_code == 409

    later = str(TODAY + timedelta(days=10))
    saved = save(
        leo,
        order,
        [
            {"item_id": item["id"], "quantity": "12"},
            {
                "item_id": washer["id"],
                "quantity": "100",
                "unit_price": "0.05",
                "expected_date": later,
            },
        ],
        note="Bitte mit Lieferschein",
    )
    assert saved.status_code == 200, saved.text
    d = saved.json()
    first, second = d["lines"]
    # Lieferantenpreis aus der Staffel ab 10, Liefertermin aus 3 Arbeitstagen
    assert (first["unit_price"], first["price_source"]) == ("1.5", "Lieferantenpreis")
    assert first["expected_date"] == str(P.add_workdays(TODAY, 3))
    assert first["manual_expected_date"] is None and first["problems"] == []
    # nicht zugeordneter Artikel: Preis von Hand, Hinweis statt Sperre
    assert (second["unit_price"], second["price_source"]) == ("0.05", "manuell")
    assert second["hints"] == ["Der Artikel ist diesem Lieferanten nicht zugeordnet."]
    assert second["problems"] == [] and second["expected_date"] == later
    assert d["can_release"] is True and d["note"] == "Bitte mit Lieferschein"

    # Entwurf zählt nicht als offen bestellt: Vorschlag bei Bestand 8 bleibt
    book(leo, "initial", item, einkauf["roh"], 8)
    assert proposal_for(leo, item)["on_order"] == "0"

    released = leo.post(f"{PURCHASE}/orders/{order['id']}/release", json={"version": d["version"]})
    assert released.status_code == 200, released.text
    r = released.json()
    assert (r["status"], r["status_label"]) == ("ordered", "Bestellt")
    assert r["payment_terms"] == "30 Tage netto" and "Lieferrampe 2" in r["delivery_address"]
    assert [x["unit_price"] for x in r["lines"]] == ["1.5", "0.05"]
    assert r["can_edit"] is False and r["can_send"] is True and r["can_receive"] is True
    # jetzt offen bestellt: 8 + 12 = 20 ≥ 10 → Vorschlag erledigt
    assert open_count(db, item) == 0
    assert leo.get(f"{PURCHASE}/orders/{order['id']}/pdf").status_code == 200
    # freigegeben: nicht mehr änderbar oder löschbar
    assert save(leo, r, []).status_code == 409
    assert leo.delete(f"{PURCHASE}/orders/{order['id']}").status_code == 409
    actions = {
        e.action
        for e in db.execute(select(AuditEvent).where(AuditEvent.entity_id == order["id"])).scalars()
    }
    assert {"erp.purchase.order_drafted", "erp.purchase.order_released"} <= actions


def test_entwurf_klaerung_sperrt_freigabe(einkauf):
    h, a = einkauf["http"], einkauf["a"]
    leo = h["leo"]
    washer = other_item(einkauf)
    order = new_draft(leo, a)
    # nicht zugeordnet, ohne Preis und ohne Termin → Klärung
    d = save(leo, order, [{"item_id": washer["id"], "quantity": "10"}]).json()
    problems = d["lines"][0]["problems"]
    assert any("Preis eintragen" in x for x in problems)
    assert any("Liefertermin" in x for x in problems)
    assert d["can_release"] is False
    blocked = leo.post(f"{PURCHASE}/orders/{order['id']}/release", json={"version": d["version"]})
    assert blocked.status_code == 422
    # Termin vor dem Bestelldatum
    past = str(TODAY - timedelta(days=1))
    d = save(
        leo,
        d,
        [{"item_id": washer["id"], "quantity": "10", "unit_price": "1", "expected_date": past}],
    ).json()
    assert any("vor dem Bestelldatum" in x for x in d["lines"][0]["problems"])
    # veraltete Version
    assert save(leo, order, []).status_code == 409
    # leerer Entwurf lässt sich nicht freigeben, aber löschen
    d = save(leo, d, []).json()
    assert d["problems"] == ["Die Bestellung enthält keine Position."]
    empty = leo.post(f"{PURCHASE}/orders/{order['id']}/release", json={"version": d["version"]})
    assert empty.status_code == 422
    assert leo.delete(f"{PURCHASE}/orders/{order['id']}").status_code == 204
    assert leo.get(f"{PURCHASE}/orders/{order['id']}").status_code == 404


def test_entwurf_rechte_und_pruefungen(einkauf):
    h, a, item = einkauf["http"], einkauf["a"], einkauf["p_item"]
    leo = h["leo"]
    # nur Lieferanten, nur mit Freigaberecht
    customer = leo.post(f"{PURCHASE}/orders", json={"partner_id": einkauf["customer"]["id"]})
    assert customer.status_code == 422
    for name in ("lisa", "rita", "anna"):
        assert h[name].post(f"{PURCHASE}/orders", json={"partner_id": a["id"]}).status_code == 403
    order = new_draft(leo, a)
    assert save(h["lisa"], order, []).status_code == 403
    assert h["lisa"].delete(f"{PURCHASE}/orders/{order['id']}").status_code == 403
    release_by_lisa = h["lisa"].post(
        f"{PURCHASE}/orders/{order['id']}/release", json={"version": order["version"]}
    )
    assert release_by_lisa.status_code == 403
    # Lesende sehen den Entwurf, dürfen ihn aber nicht bearbeiten
    seen = h["rita"].get(f"{PURCHASE}/orders/{order['id']}").json()
    assert seen["status"] == "draft" and seen["can_edit"] is False
    bad = save(leo, order, [{"item_id": item["id"], "quantity": "0"}])
    assert bad.status_code == 422
    # Liste: Entwürfe unter „offen“ und eigenem Filter
    drafts = leo.get(f"{PURCHASE}/orders?state=draft").json()
    assert [o["id"] for o in drafts] == [order["id"]]
    assert order["id"] in [o["id"] for o in leo.get(f"{PURCHASE}/orders?state=open").json()]


def test_preis_im_entwurf_folgt_der_staffel_bis_zur_freigabe(einkauf):
    h, a, item = einkauf["http"], einkauf["a"], einkauf["p_item"]
    leo = h["leo"]
    order = new_draft(leo, a)
    d = save(leo, order, [{"item_id": item["id"], "quantity": "5"}]).json()
    assert d["lines"][0]["unit_price"] == "2"
    d = save(leo, d, [{"item_id": item["id"], "quantity": "50"}]).json()
    assert d["lines"][0]["unit_price"] == "1.5"
    # von Hand: Sonderpreis bleibt
    d = save(leo, d, [{"item_id": item["id"], "quantity": "50", "unit_price": "1.20"}]).json()
    assert (d["lines"][0]["unit_price"], d["lines"][0]["price_source"]) == ("1.2", "manuell")
    r = leo.post(f"{PURCHASE}/orders/{order['id']}/release", json={"version": d["version"]})
    assert r.json()["lines"][0]["unit_price"] == "1.2"
