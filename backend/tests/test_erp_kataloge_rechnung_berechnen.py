"""Rechnungsentwurf berechnen ohne zu speichern, Kataloge umbenennen (0.5.1).

Die Rechnung rechnet Preis, Steuersatz, Lohnanteil, Gegenkonto und Kostenstelle schon während der
Eingabe – wie beim Speichern, aber ohne etwas festzuhalten. Bezeichnungen in Einheiten & Gruppen
lassen sich jederzeit ändern; ausgegebene Belege behalten den Text, der beim Ausgeben galt.
"""

# ruff: noqa: F811 – Fixtures werden importiert und als Parameter verwendet

import pytest
from sqlalchemy import select

from app.erp.models import ErpInvoiceLine
from app.models import AuditEvent
from tests.fibu_listen import fibu_listen
from tests.test_erp_angebote import verkauf  # noqa: F401
from tests.test_erp_buchungen import API, lager  # noqa: F401
from tests.test_erp_erechnung import erechnung, free_invoice  # noqa: F401
from tests.test_erp_lieferschein import lieferung  # noqa: F401
from tests.test_erp_preisgruppe_fibu import laundry_customer, line, make_default, washing_item
from tests.test_erp_rechnungen import INV, inv_body, issue, items


@pytest.fixture(autouse=True)
def _fibu_listen(db):
    """Sachkonten und Kostenstellen, die diese Tests verwenden (0.8.0, Nr. 89)."""
    fibu_listen(
        db,
        accounts=("08400", "8400", "8410", "8300"),
        cost_centers=("4711-W", "0042", "200"),
    )


def test_rechnung_berechnen_ohne_speichern(erechnung, db):
    d, h = erechnung, erechnung["http"]
    sven = h["sven"]
    item, g = washing_item(d)
    assert make_default(h["leo"], g).status_code == 200
    customer = laundry_customer(d)
    inv = free_invoice(sven, d, [], partner=customer)
    assert inv["lines"] == []
    audits = db.execute(select(AuditEvent.id)).all()
    # neue Zeile: Preis, Steuersatz, Lohnanteil und Fibu-Angaben sofort, ohne Speichern
    calc = sven.post(f"{INV}/{inv['id']}/calculate", json=inv_body(inv, [line(item, "4")]))
    assert calc.status_code == 200, calc.text
    out = calc.json()
    (pos,) = items(out)
    assert pos["unit_price"] == "2.5" and pos["tax_rate_id"] == d["r7"]["id"]
    assert (pos["labor_percent"], pos["contra_account"], pos["cost_center"]) == (
        "10",
        "08400",
        "4711-W",
    )
    assert out["totals"]["net_total"] == "10"
    assert out["version"] == inv["version"]
    # nichts gespeichert: keine Zeile, gleiche Fassung, kein Audit-Eintrag
    db.expire_all()
    assert db.execute(select(ErpInvoiceLine)).scalars().all() == []
    assert sven.get(f"{INV}/{inv['id']}").json()["lines"] == []
    assert db.execute(select(AuditEvent.id)).all() == audits
    # Speichern ergibt dasselbe
    saved = sven.put(f"{INV}/{inv['id']}", json=inv_body(inv, [line(item, "4")]))
    assert saved.status_code == 200, saved.text
    assert items(saved.json())[0]["unit_price"] == "2.5"
    assert saved.json()["totals"] == out["totals"]


def test_rechnung_berechnen_negativ(erechnung):
    d, h = erechnung, erechnung["http"]
    sven, lisa, rita = h["sven"], h["lisa"], h["rita"]
    item, g = washing_item(d)
    assert make_default(h["leo"], g).status_code == 200
    inv = free_invoice(sven, d, [line(item)], partner=laundry_customer(d))
    url = f"{INV}/{inv['id']}/calculate"
    body = inv_body(inv)
    # nur mit Bearbeitungsrecht
    assert lisa.post(url, json=body).status_code == 403
    assert rita.post(url, json=body).status_code == 403
    # veraltete Fassung, unbekannter Steuersatz, fremde Rechnung
    assert sven.post(url, json={**body, "version": inv["version"] + 1}).status_code == 409
    bad = inv_body(inv, [line(item, tax_rate_id="00000000-0000-0000-0000-000000000000")])
    assert sven.post(url, json=bad).status_code == 422
    missing = f"{INV}/00000000-0000-0000-0000-000000000000/calculate"
    assert sven.post(missing, json=body).status_code == 404
    # ausgegebene Rechnung lässt sich nicht mehr berechnen
    done = issue(sven, inv)
    assert done.status_code == 200, done.text
    after = inv_body(done.json())
    assert sven.post(url, json=after).status_code in (409, 422)


def test_bezeichnungen_umbenennen(erechnung, db):
    d, h = erechnung, erechnung["http"]
    leo, lisa, sven = h["leo"], h["lisa"], h["sven"]
    # Zahlungsbedingung ist beim Kunden verwendet – trotzdem umbenennbar
    terms = leo.get(f"{API}/partner-terms").json()
    term = next(t for t in terms if t["id"] == d["k"]["payment_terms_id"])
    assert term["usage"] >= 1
    inv = free_invoice(sven, d, [line(d["a"])])
    done = issue(sven, inv)
    assert done.status_code == 200, done.text
    before = done.json()["payment_terms"]
    renamed = leo.patch(f"{API}/partner-terms/{term['id']}", json={"name": "14 Tage netto Kasse"})
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["name"] == "14 Tage netto Kasse"
    # ausgegebener Beleg behält den Text von damals
    assert sven.get(f"{INV}/{inv['id']}").json()["payment_terms"] == before
    # doppelter Name, fehlendes Recht
    other = leo.post(f"{API}/partner-terms", json={"kind": term["kind"], "name": "30 Tage"})
    assert other.status_code == 201, other.text
    other = other.json()
    clash = leo.patch(f"{API}/partner-terms/{other['id']}", json={"name": "14 Tage netto Kasse"})
    assert clash.status_code == 409
    assert lisa.patch(f"{API}/partner-terms/{term['id']}", json={"name": "x"}).status_code == 403
    blank = leo.patch(f"{API}/partner-terms/{term['id']}", json={"name": " "})
    assert blank.json()["name"] == "14 Tage netto Kasse"  # leerer Name ändert nichts
    # Buchungsgrund: Umbenennen, doppelter Name gibt 409 statt Serverfehler
    reasons = leo.get(f"{API}/stock/reasons").json()
    first, second = reasons[0], reasons[1]
    ok = leo.patch(f"{API}/stock/reasons/{first['id']}", json={"name": "Bruch (Lager)"})
    assert ok.status_code == 200 and ok.json()["name"] == "Bruch (Lager)"
    dup = leo.patch(f"{API}/stock/reasons/{second['id']}", json={"name": "bruch (lager)"})
    assert dup.status_code == 409
    # Einheit: Bezeichnung änderbar, Code bleibt
    unit = next(u for u in leo.get(f"{API}/units").json() if u["id"] == d["a"]["unit_id"])
    changed = leo.patch(f"{API}/units/{unit['id']}", json={"name": "Stück (Stk)"})
    assert changed.status_code == 200 and changed.json()["code"] == unit["code"]
    assert changed.json()["name"] == "Stück (Stk)"
    events = {
        e.action
        for e in db.execute(select(AuditEvent).where(AuditEvent.action.like("%updated"))).scalars()
    }
    assert {"erp_partner_term.updated", "erp.reason.updated", "erp.unit.updated"} <= events
