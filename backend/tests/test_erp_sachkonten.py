# ruff: noqa: F811 – Fixtures werden aus anderen Testmodulen übernommen
"""VAMIREO.erp 0.8.0 (Nr. 89): Sachkonten, Gegenkonto und Kostenstelle nur aus den Listen,
Arbeitsgruppe je Rückmeldung eines Fertigungsauftrags. Nur synthetische Daten.
"""

import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.erp.models import ErpInvoiceLine, ErpItemPrice, ErpProductionReport
from app.models import AuditEvent
from tests.test_erp_angebote import verkauf  # noqa: F401
from tests.test_erp_buchungen import API, lager  # noqa: F401
from tests.test_erp_fertigung import FA, fertigung, report  # noqa: F401
from tests.test_erp_lohnfertigung import lf_order, lohn  # noqa: F401

GL = f"{API}/gl-accounts"
WG = f"{API}/work-groups"
INVOICES = f"{API}/sales/invoices"


def gl(http, number, name="Erlöse 19 %"):
    response = http.post(GL, json={"number": number, "name": name})
    assert response.status_code == 201, response.text
    return response.json()


def work_group(http, name, cost_center):
    response = http.post(WG, json={"name": name, "cost_center": cost_center})
    assert response.status_code == 201, response.text
    return response.json()


def sale_price(http, item, **extra):
    return http.post(
        f"{API}/items/{item['id']}/prices",
        json={
            "kind": "sale",
            "price": "4.00",
            "valid_from": str(date.today() - timedelta(days=1)),
            **extra,
        },
    )


# ============================================================ Sachkonten


def test_sachkonten_pflegen(lager, db):
    h = lager["http"]
    erik, leo = h["erik"], h["leo"]
    account = gl(leo, "08400")
    assert account["number"] == "08400"  # führende Null bleibt
    assert account["is_active"] is True and account["number_locked"] is False
    # Bezeichnung und Nummer ändern, solange unbenutzt
    patched = erik.patch(f"{GL}/{account['id']}", json={"number": "8401", "name": "Erlöse 7 %"})
    assert patched.status_code == 200, patched.text
    assert patched.json()["number"] == "8401"
    # doppelte Nummer
    gl(leo, "8400")
    clash = leo.patch(f"{GL}/{account['id']}", json={"number": "8400"})
    assert clash.status_code == 409
    assert leo.post(GL, json={"number": "8400", "name": "x"}).status_code == 409
    # nur Ziffern
    assert leo.post(GL, json={"number": "84A0", "name": "x"}).status_code == 422
    assert leo.post(GL, json={"number": "", "name": "x"}).status_code == 422
    # deaktivieren
    off = leo.patch(f"{GL}/{account['id']}", json={"is_active": False})
    assert off.json()["is_active"] is False
    numbers = [a["number"] for a in leo.get(GL).json()]
    assert numbers == sorted(numbers) and "8401" in numbers
    actions = set(db.execute(select(AuditEvent.action)).scalars())
    assert {"erp.gl_account.created", "erp.gl_account.updated"} <= actions


def test_sachkonten_rechte(lager):
    h = lager["http"]
    account = gl(h["leo"], "8400")
    for name in ("lisa", "rita"):
        assert h[name].post(GL, json={"number": "8500", "name": "x"}).status_code == 403
        assert h[name].patch(f"{GL}/{account['id']}", json={"name": "y"}).status_code == 403
        # lesen dürfen alle mit ERP-Zugang (Auswahlliste im Preis)
        assert h[name].get(GL).status_code == 200
    assert h["anna"].get(GL).status_code == 403
    assert h["leo"].patch(f"{GL}/{uuid.uuid4()}", json={"name": "y"}).status_code == 404


# ============================================================ Gegenkonto und Kostenstelle am Preis


def test_preis_nur_mit_werten_aus_den_listen(verkauf, db):
    d = verkauf
    leo, erik = d["http"]["leo"], d["http"]["erik"]
    account = gl(leo, "8400")
    group = work_group(erik, "Rösterei", "0815")

    unknown = sale_price(leo, d["a"], contra_account="9999")
    assert unknown.status_code == 422
    assert "kein aktives Sachkonto" in unknown.json()["detail"]
    unknown = sale_price(leo, d["a"], cost_center="4711")
    assert unknown.status_code == 422
    assert "keiner aktiven Arbeitsgruppe" in unknown.json()["detail"]

    created = sale_price(leo, d["a"], contra_account="8400", cost_center="0815")
    assert created.status_code == 201, created.text
    price = next(p for p in created.json() if p["contra_account"] == "8400")
    assert price["cost_center"] == "0815"

    # Nummer ist jetzt gesperrt, Bezeichnung bleibt änderbar
    listed = next(a for a in leo.get(GL).json() if a["number"] == "8400")
    assert listed["usage"] == 1 and listed["number_locked"] is True
    locked = leo.patch(f"{GL}/{account['id']}", json={"number": "8410"})
    assert locked.status_code == 409
    assert leo.patch(f"{GL}/{account['id']}", json={"name": "Erlöse Kaffee"}).status_code == 200

    # deaktivierte Einträge: bestehender Preis bleibt änderbar, neuer Wert nicht erlaubt
    leo.patch(f"{GL}/{account['id']}", json={"is_active": False})
    erik.put(
        f"{WG}/{group['id']}", json={"name": "Rösterei", "cost_center": "0815", "is_active": False}
    )
    body = {
        "kind": "sale",
        "price": "4.50",
        "valid_from": price["valid_from"],
        "contra_account": "8400",
        "cost_center": "0815",
    }
    kept = leo.put(f"{API}/prices/{price['id']}", json=body)
    assert kept.status_code == 200, kept.text
    again = sale_price(leo, d["b"], contra_account="8400")
    assert again.status_code == 422
    row = db.get(ErpItemPrice, uuid.UUID(price["id"]))
    db.refresh(row)
    assert row.price == 4.5 and row.contra_account == "8400"


def test_rechnungsposition_nur_mit_werten_aus_den_listen(verkauf, db):
    d = verkauf
    h = d["http"]
    leo, sven = h["leo"], h["sven"]
    gl(leo, "8400")
    work_group(h["erik"], "Verpackung", "0900")
    invoice = sven.post(INVOICES, json={"partner_id": d["k"]["id"]})
    assert invoice.status_code == 201, invoice.text
    inv = invoice.json()

    def save(**fibu):
        return sven.put(
            f"{INVOICES}/{inv['id']}",
            json={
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
                "labor_template_id": inv.get("labor_template_id"),
                "lines": [{"kind": "item", "item_id": d["a"]["id"], "quantity": "1", **fibu}],
            },
        )

    bad = save(contra_account="1234")
    assert bad.status_code == 422
    assert "Pos. 1" in bad.json()["detail"] and "Sachkonto" in bad.json()["detail"]
    bad = save(cost_center="0815")
    assert bad.status_code == 422
    good = save(contra_account="8400", cost_center="0900")
    assert good.status_code == 200, good.text
    line = db.execute(
        select(ErpInvoiceLine).where(ErpInvoiceLine.invoice_id == uuid.UUID(inv["id"]))
    ).scalar_one()
    assert (line.contra_account, line.cost_center) == ("8400", "0900")


# ============================================================ Arbeitsgruppe je Rückmeldung


@pytest.fixture
def gruppen(lohn):
    erik = lohn["http"]["erik"]
    return {
        **lohn,
        "montage": work_group(erik, "Montage", "0815"),
        "verpackung": work_group(erik, "Verpackung", "0900"),
    }


def released(d, **extra):
    leo = d["http"]["leo"]
    created = lf_order(d, quantity="10", without_bom=True, **extra)
    assert created.status_code == 201, created.text
    order = created.json()
    response = leo.post(
        f"{FA}/{order['id']}/release", json={"version": order["version"], "allow_shortage": False}
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_rueckmeldung_je_arbeitsgruppe(gruppen, db):
    d = gruppen
    lisa, leo = d["http"]["lisa"], d["http"]["leo"]
    order = released(d, work_group_id=d["montage"]["id"])

    # ohne Wahl: Gruppe des Auftrags
    first = report(lisa, order, "4", rows=[])
    assert first.status_code in (200, 201), first.text
    order = leo.get(f"{FA}/{order['id']}").json()
    # zweite Rückmeldung durch eine andere Gruppe
    second = report(lisa, order, "6", rows=[], work_group_id=d["verpackung"]["id"])
    assert second.status_code in (200, 201), second.text

    detail = leo.get(f"{FA}/{order['id']}").json()
    groups = sorted(r["work_group"] for r in detail["reports"])
    assert groups == ["Montage (Kostenstelle 0815)", "Verpackung (Kostenstelle 0900)"]
    stored = {
        r.quantity: r.work_group_id
        for r in db.execute(
            select(ErpProductionReport).where(
                ErpProductionReport.order_id == uuid.UUID(order["id"])
            )
        ).scalars()
    }
    assert stored[4] == uuid.UUID(d["montage"]["id"])
    assert stored[6] == uuid.UUID(d["verpackung"]["id"])


def test_rueckmeldung_ohne_arbeitsgruppe_abgelehnt(gruppen):
    d = gruppen
    lisa, leo, erik = d["http"]["lisa"], d["http"]["leo"], d["http"]["erik"]
    order = released(d)  # Auftrag ohne Arbeitsgruppe

    missing = report(lisa, order, "2", rows=[])
    assert missing.status_code == 422
    assert "Arbeitsgruppe" in missing.json()["detail"]
    unknown = report(lisa, order, "2", rows=[], work_group_id=str(uuid.uuid4()))
    assert unknown.status_code == 422
    # inaktive Gruppe
    group = d["verpackung"]
    erik.put(
        f"{WG}/{group['id']}",
        json={"name": "Verpackung", "cost_center": "0900", "is_active": False},
    )
    inactive = report(lisa, order, "2", rows=[], work_group_id=group["id"])
    assert inactive.status_code == 422
    assert "nicht mehr aktiv" in inactive.json()["detail"]
    ok = report(lisa, order, "2", rows=[], work_group_id=d["montage"]["id"])
    assert ok.status_code in (200, 201), ok.text
    assert leo.get(f"{FA}/{order['id']}").json()["reports"][0]["work_group"].startswith("Montage")


def test_rueckmeldung_ohne_gepflegte_arbeitsgruppen_bleibt_moeglich(lohn):
    """Solange es keine aktive Arbeitsgruppe gibt, ist keine Wahl möglich und nicht verlangt."""
    d = lohn
    order = released(d)
    done = report(d["http"]["lisa"], order, "3", rows=[])
    assert done.status_code in (200, 201), done.text
    detail = d["http"]["leo"].get(f"{FA}/{order['id']}").json()
    assert detail["reports"][0]["work_group"] is None
