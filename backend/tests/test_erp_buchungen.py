"""VAMIREO.erp Buchungen (0.22.0): Ein-, Aus-, Umlagern, Storno, Bestände, Journal.

Pflichtenheft ERP: LAG-003 … LAG-010, AT-04, AT-05, AT-06, AT-18, AT-22 (ohne Reservierung).
"""

import threading
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select, text, update

from app.erp.models import (
    ErpStockBalance,
    ErpStockMovement,
    ErpStockReason,
    ErpUnit,
)
from app.models import AuditEvent, Role
from tests import factories as f
from tests.conftest import IS_POSTGRES

API = "/api/erp/v1"
TODAY = date.today()


def get_or_create(db, model, where, **values):
    found = db.execute(select(model).filter_by(**where)).scalar()
    if found:
        return found
    row = model(**where, **values)
    db.add(row)
    db.commit()
    return row


@pytest.fixture
def lager(db, client, make_client):
    kg = get_or_create(
        db, ErpUnit, {"code": "kg"}, name="Kilogramm", dimension="mass", factor=Decimal(1)
    )
    sack = get_or_create(db, ErpUnit, {"code": "Sack"}, name="Sack", dimension="package")
    stk = get_or_create(
        db, ErpUnit, {"code": "Stk"}, name="Stück", dimension="count", factor=Decimal(1)
    )
    reasons = {
        name: get_or_create(
            db, ErpStockReason, {"name": name}, direction=direction, is_active=True
        ).id
        for name, direction in (
            ("Wareneingang", "in"),
            ("Verbrauch", "out"),
            ("Ausschuss", "out"),
            ("Korrektur", "both"),
            ("Abgabe", "out"),
            ("Umlagerung", "transfer"),
            ("Anfangsbestand", "in"),
        )
    }
    http = {}
    for name, role in {
        "lisa": Role.ERP_STOREKEEPER,
        "lars": Role.ERP_STOREKEEPER,
        "leo": Role.ERP_LEAD,
        "erik": Role.ERP_ADMIN,
        "rita": Role.ERP_AUDITOR,
        "anna": None,  # Konto ohne Rolle (Gegenprobe)
        "org": Role.SYSTEM_ADMIN,  # Rechtevergabe (Rollen und Rechte)
    }.items():
        f.user(db, name, *([role] if role else []))
        http[name] = make_client()
        f.login(http[name], name)
    erik = http["erik"]
    site = erik.post(f"{API}/sites", json={"name": "Werkstatt"}).json()
    wh = {}
    for code, kind in (
        ("ROH", "normal"),
        ("PROD", "production"),
        ("SPERR", "quarantine"),
        ("FW", "normal"),
    ):
        wh[code] = erik.post(
            f"{API}/warehouses",
            json={"site_id": site["id"], "code": code, "name": code, "kind": kind},
        ).json()
    wh["ROH"] = erik.post(f"{API}/warehouses/{wh['ROH']['id']}/bins", json={"code": "A-01"}).json()
    bins = {f"{code}/{b['code']}": b["id"] for code, w in wh.items() for b in w["bins"]}
    users = {u["username"]: u["user_id"] for u in erik.get(f"{API}/assignments").json()}
    for user in ("lisa", "lars"):
        erik.put(
            f"{API}/assignments/{users[user]}",
            json={"warehouse_ids": [wh["ROH"]["id"], wh["PROD"]["id"], wh["SPERR"]["id"]]},
        )
    lead = http["leo"]
    item = lead.post(
        f"{API}/items",
        json={
            "item_number": "KAFFEE-ROH-01",
            "name1": "Rohkaffee Arabica",
            "item_type": "purchased",
            "unit_id": str(kg.id),
            "pack_quantity": "60",
            "pack_unit_id": str(sack.id),
            "min_stock": "100",
        },
    ).json()
    service = lead.post(
        f"{API}/items",
        json={
            "item_number": "DL-1",
            "name1": "Röstservice",
            "item_type": "service",
            "unit_id": str(stk.id),
        },
    ).json()
    beutel = lead.post(
        f"{API}/items",
        json={
            "item_number": "BEUTEL-250",
            "name1": "Beutel",
            "item_type": "consumable",
            "unit_id": str(stk.id),
        },
    ).json()
    return {
        "http": http,
        "wh": wh,
        "bins": bins,
        "item": item,
        "service": service,
        "beutel": beutel,
        "reasons": reasons,
        "users": users,
    }


def book(http, kind, item, bin_id, qty, **extra):
    body = {"kind": kind, "item_id": item["id"], "bin_id": bin_id, "quantity": str(qty), **extra}
    return http.post(f"{API}/stock/movements", json=body)


def qty(db, item, bin_id):
    db.expire_all()
    row = db.execute(
        select(ErpStockBalance).where(
            ErpStockBalance.item_id == uuid.UUID(item["id"]),
            ErpStockBalance.bin_id == uuid.UUID(bin_id),
        )
    ).scalar()
    return row.quantity if row else Decimal(0)


# -------------------------------------------------------- AT-04 Lagerbeispiel


def test_at04_initial_receipt_issue_transfer(lager, db):
    """100 kg + 20 − 15, dann 10 kg nach Produktion: ROH 95, PROD 10, zusammen 105."""
    h, b, item, r = lager["http"], lager["bins"], lager["item"], lager["reasons"]
    roh, prod = b["ROH/STANDARD"], b["PROD/STANDARD"]
    first = book(h["leo"], "initial", item, roh, 100)
    assert first.status_code == 201, first.text
    assert first.json()["doc_number"] == f"LB-{TODAY.year}-00001"
    assert first.json()["reason"] == "Anfangsbestand"
    assert (
        book(
            h["lisa"],
            "receipt",
            item,
            roh,
            20,
            reason_id=str(r["Wareneingang"]),
            reference="LS-4711",
        ).status_code
        == 201
    )
    assert book(h["lisa"], "issue", item, roh, 15, reason_id=str(r["Verbrauch"])).status_code == 201
    moved = book(h["lisa"], "transfer", item, roh, 10, to_bin_id=prod)
    assert moved.status_code == 201 and moved.json()["reason"] == "Umlagerung"
    assert [line["quantity"] for line in moved.json()["lines"]] == ["-10", "10"]
    assert (qty(db, item, roh), qty(db, item, prod)) == (Decimal(95), Decimal(10))

    stock = h["leo"].get(f"{API}/stock?q=KAFFEE").json()["rows"][0]
    assert (stock["total"], stock["available"]) == ("105", "105")
    assert {w["code"]: w["quantity"] for w in stock["warehouses"]} == {"PROD": "10", "ROH": "95"}
    journal = h["leo"].get(f"{API}/stock/movements").json()
    assert journal["total"] == 4
    assert [m["doc_number"][-2:] for m in journal["movements"]] == ["04", "03", "02", "01"]
    check = h["erik"].post(f"{API}/stock/check").json()
    assert check["consistent"] is True and check["differences"] == []


def test_pack_unit_conversion_and_entered_quantity(lager, db):
    h, b, item = lager["http"], lager["bins"], lager["item"]
    done = book(
        h["lisa"],
        "receipt",
        item,
        b["ROH/A-01"],
        2,
        unit="pack",
        reason_id=str(lager["reasons"]["Wareneingang"]),
    )
    assert done.status_code == 201
    line = done.json()["lines"][0]
    assert (line["quantity"], line["entered"], line["unit"]) == ("120", "2 Sack", "kg")
    assert qty(db, item, b["ROH/A-01"]) == Decimal(120)
    assert (
        book(
            h["lisa"],
            "receipt",
            lager["beutel"],
            b["ROH/A-01"],
            1,
            unit="pack",
            reason_id=str(lager["reasons"]["Wareneingang"]),
        ).status_code
        == 422
    )


# ------------------------------------------------- Minusbestand, Doppelklick


def test_negative_stock_is_refused_and_nothing_changes(lager, db):
    h, b, item = lager["http"], lager["bins"], lager["item"]
    book(h["leo"], "initial", item, b["ROH/STANDARD"], 10)
    refused = book(
        h["lisa"],
        "issue",
        item,
        b["ROH/STANDARD"],
        10.5,
        reason_id=str(lager["reasons"]["Verbrauch"]),
    )
    assert refused.status_code == 409 and "vorhanden 10" in refused.json()["detail"]
    assert qty(db, item, b["ROH/STANDARD"]) == Decimal(10)
    assert db.execute(select(ErpStockMovement)).scalars().all().__len__() == 1
    # Nummer wurde nicht verbraucht
    nxt = book(h["leo"], "initial", item, b["ROH/A-01"], 1).json()["doc_number"]
    assert nxt.endswith("00002")


def test_at06_same_key_books_once(lager, db):
    h, b, item = lager["http"], lager["bins"], lager["item"]
    key = str(uuid.uuid4())
    body = {"reason_id": str(lager["reasons"]["Wareneingang"]), "idempotency_key": key}
    first = book(h["lisa"], "receipt", item, b["ROH/STANDARD"], 5, **body)
    again = book(h["lisa"], "receipt", item, b["ROH/STANDARD"], 5, **body)
    assert (first.status_code, again.status_code) == (201, 200)
    assert first.json()["doc_number"] == again.json()["doc_number"]
    assert qty(db, item, b["ROH/STANDARD"]) == Decimal(5)
    # anderer Benutzer mit gleichem Schlüssel ist eine eigene Buchung
    assert book(h["lars"], "receipt", item, b["ROH/STANDARD"], 5, **body).status_code == 201


@pytest.mark.skipif(not IS_POSTGRES, reason="Zeilensperren gibt es nur in PostgreSQL")
def test_at05_parallel_issues_cannot_overdraw(lager, db, make_client):
    """Zwei Mitarbeitende entnehmen gleichzeitig je 8 bei 10 Bestand: höchstens eine gelingt."""
    h, b, item = lager["http"], lager["bins"], lager["beutel"]
    book(h["leo"], "initial", item, b["ROH/STANDARD"], 10)
    results = []
    barrier = threading.Barrier(2)

    def take(name):
        barrier.wait()
        results.append(
            book(
                h[name],
                "issue",
                item,
                b["ROH/STANDARD"],
                8,
                reason_id=str(lager["reasons"]["Verbrauch"]),
            ).status_code
        )

    threads = [threading.Thread(target=take, args=(n,)) for n in ("lisa", "lars")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [201, 409]
    assert qty(db, item, b["ROH/STANDARD"]) == Decimal(2)


# ---------------------------------------------------- Rechte und Lagerbezug


def test_rights_and_warehouse_scope(lager, db):
    h, b, item, r = lager["http"], lager["bins"], lager["item"], lager["reasons"]
    assert book(h["lisa"], "initial", item, b["ROH/STANDARD"], 1).status_code == 403
    assert (
        book(
            h["lisa"],
            "correction",
            item,
            b["ROH/STANDARD"],
            1,
            direction="in",
            reason_id=str(r["Korrektur"]),
        ).status_code
        == 403
    )
    for name in ("rita", "erik", "anna"):
        assert (
            book(
                h[name], "receipt", item, b["ROH/STANDARD"], 1, reason_id=str(r["Wareneingang"])
            ).status_code
            == 403
        )
    # fremdes Lager (FW) ist für die Lagerkraft nicht vorhanden
    assert (
        book(
            h["lisa"], "receipt", item, b["FW/STANDARD"], 1, reason_id=str(r["Wareneingang"])
        ).status_code
        == 404
    )
    book(h["leo"], "initial", item, b["FW/STANDARD"], 7)
    book(h["leo"], "initial", item, b["ROH/STANDARD"], 3)
    seen = h["lisa"].get(f"{API}/stock").json()["rows"][0]
    assert seen["total"] == "3" and [w["code"] for w in seen["warehouses"]] == ["ROH"]
    assert h["lisa"].get(f"{API}/stock/movements").json()["total"] == 1
    assert [x["warehouse"] for x in h["lisa"].get(f"{API}/stock/items/{item['id']}").json()] == [
        "ROH ROH"
    ]
    fw_doc = (
        h["leo"]
        .get(f"{API}/stock/movements?warehouse_id={lager['wh']['FW']['id']}")
        .json()["movements"][0]
    )
    assert h["lisa"].get(f"{API}/stock/movements/{fw_doc['id']}").status_code == 404
    assert h["lisa"].get(f"{API}/stock?warehouse_id={lager['wh']['FW']['id']}").status_code == 404
    assert h["anna"].get(f"{API}/stock").status_code == 403
    assert h["rita"].get(f"{API}/stock").json()["rows"][0]["total"] == "10"  # Revision sieht alles


def test_blocked_items_places_dates_and_reasons(lager, db):
    h, b, item, r = lager["http"], lager["bins"], lager["item"], lager["reasons"]
    lisa = h["lisa"]
    wein = {"reason_id": str(r["Wareneingang"])}
    assert book(lisa, "receipt", lager["service"], b["ROH/STANDARD"], 1, **wein).status_code == 422
    assert book(lisa, "receipt", item, b["ROH/STANDARD"], 1).status_code == 422  # Grund fehlt
    assert (
        book(lisa, "receipt", item, b["ROH/STANDARD"], 1, reason_id=str(r["Verbrauch"])).status_code
        == 422
    )
    future = (TODAY + timedelta(days=1)).isoformat()
    assert (
        book(lisa, "receipt", item, b["ROH/STANDARD"], 1, booking_date=future, **wein).status_code
        == 422
    )
    assert book(lisa, "receipt", item, b["ROH/STANDARD"], 0, **wein).status_code == 422
    assert (
        book(lisa, "transfer", item, b["ROH/STANDARD"], 1, to_bin_id=b["ROH/STANDARD"]).status_code
        == 422
    )

    # rückwirkend: erlaubt mit Recht, Buchungszeitpunkt bleibt heute
    past = (TODAY - timedelta(days=10)).isoformat()
    back = book(lisa, "receipt", item, b["ROH/STANDARD"], 1, booking_date=past, **wein)
    assert back.status_code == 201 and back.json()["booking_date"] == past
    event = (
        db.execute(select(AuditEvent).where(AuditEvent.action == "erp.stock.posted"))
        .scalars()
        .all()[-1]
    )
    assert event.details["backdated"] is True
    grants = h["org"].get("/api/admin/permissions").json()["grants"]["erp_storekeeper"]
    h["org"].put(
        "/api/admin/permissions",
        json={"grants": {"erp_storekeeper": [g for g in grants if g != "erp.stock.backdate"]}},
    )
    assert (
        book(lisa, "receipt", item, b["ROH/STANDARD"], 1, booking_date=past, **wein).status_code
        == 403
    )

    # passiver Artikel und deaktivierter Platz
    h["leo"].patch(f"{API}/items/{item['id']}", json={"version": 1, "is_passive": True})
    assert book(lisa, "receipt", item, b["ROH/STANDARD"], 1, **wein).status_code == 422
    h["erik"].patch(f"{API}/bins/{b['PROD/STANDARD']}", json={"is_default": False})


def test_quarantine_is_not_available_and_below_min(lager, db):
    h, b, item = lager["http"], lager["bins"], lager["item"]
    book(h["leo"], "initial", item, b["ROH/STANDARD"], 40)
    book(h["leo"], "initial", item, b["SPERR/STANDARD"], 80)
    row = h["lisa"].get(f"{API}/stock?q=KAFFEE").json()["rows"][0]
    assert (row["total"], row["available"], row["below_min"]) == ("120", "40", True)
    low = h["lisa"].get(f"{API}/stock?below_min=true").json()["rows"]
    assert [x["item_number"] for x in low] == ["KAFFEE-ROH-01"]
    dash = h["lisa"].get(f"{API}/dashboard").json()
    assert dash["below_min_stock"] == 1 and dash["low_stock"][0]["missing"] == "60"
    assert dash["movements_today"] == 2 and dash["my_movements"] == []


# --------------------------------------------------------------------- Storno


def test_reversal_rules(lager, db):
    h, b, item, r = lager["http"], lager["bins"], lager["item"], lager["reasons"]
    wein = {"reason_id": str(r["Wareneingang"])}
    own = book(h["lisa"], "receipt", item, b["ROH/STANDARD"], 30, **wein).json()
    assert own["can_reverse"] is True
    assert h["lars"].post(f"{API}/stock/movements/{own['id']}/reverse").status_code == 403  # fremde
    storno = h["lisa"].post(f"{API}/stock/movements/{own['id']}/reverse")
    assert storno.status_code == 201 and storno.json()["reverses"] == own["doc_number"]
    assert storno.json()["type_label"] == "Storno" and storno.json()["can_reverse"] is False
    assert qty(db, item, b["ROH/STANDARD"]) == Decimal(0)
    assert h["lisa"].post(f"{API}/stock/movements/{own['id']}/reverse").status_code == 409
    assert h["leo"].post(f"{API}/stock/movements/{storno.json()['id']}/reverse").status_code == 403
    original = h["leo"].get(f"{API}/stock/movements/{own['id']}").json()
    assert (
        original["reversed_by"] == storno.json()["doc_number"]
        and original["lines"][0]["quantity"] == "30"
    )

    # gestern gebucht: nur noch Lagerleitung
    old = book(h["lisa"], "receipt", item, b["ROH/STANDARD"], 10, **wein).json()
    # Nur zum Nachstellen einer älteren Buchung: die Journalsperre (0.28.0) kurz aussetzen
    if IS_POSTGRES:
        db.execute(text("ALTER TABLE erp_stock_movements DISABLE TRIGGER USER"))
    db.execute(
        update(ErpStockMovement)
        .where(ErpStockMovement.id == uuid.UUID(old["id"]))
        .values(posted_at=datetime.now(UTC) - timedelta(days=1))
    )
    if IS_POSTGRES:
        db.execute(text("ALTER TABLE erp_stock_movements ENABLE TRIGGER USER"))
    db.commit()
    assert h["lisa"].post(f"{API}/stock/movements/{old['id']}/reverse").status_code == 403
    # Storno, das zu Minusbestand führen würde, wird abgewiesen
    book(h["lisa"], "issue", item, b["ROH/STANDARD"], 8, reason_id=str(r["Verbrauch"]))
    refused = h["leo"].post(f"{API}/stock/movements/{old['id']}/reverse")
    assert refused.status_code == 409
    assert h["erik"].post(f"{API}/stock/check").json()["consistent"] is True


# ----------------------------------------------------- Lagerstamm bearbeiten


def test_warehouse_editing_rules(lager, db):
    h, b, wh, item = lager["http"], lager["bins"], lager["wh"], lager["item"]
    erik = h["erik"]
    fw = f"{API}/warehouses/{wh['FW']['id']}"
    assert (
        erik.patch(fw, json={"name": "Fertigwaren Halle 2", "code": "fw-2"}).json()["code"]
        == "FW-2"
    )
    assert erik.patch(fw, json={"code": "ROH"}).status_code == 409
    book(h["leo"], "initial", item, b["ROH/A-01"], 5)
    roh = f"{API}/warehouses/{wh['ROH']['id']}"
    assert erik.patch(roh, json={"name": "Rohwaren Keller"}).json()["name"] == "Rohwaren Keller"
    assert erik.patch(roh, json={"code": "RW"}).status_code == 409  # schon auf Belegen
    assert erik.patch(roh, json={"is_active": False}).status_code == 409  # Bestand vorhanden
    assert erik.patch(f"{API}/bins/{b['ROH/A-01']}", json={"code": "A-99"}).status_code == 409
    assert erik.patch(f"{API}/bins/{b['ROH/A-01']}", json={"name": "Regal A"}).status_code == 200
    assert erik.patch(f"{API}/bins/{b['ROH/A-01']}", json={"is_active": False}).status_code == 409
    assert erik.patch(f"{API}/bins/{b['PROD/STANDARD']}", json={"code": "P-1"}).status_code == 200
    assert (
        erik.patch(
            f"{API}/sites/{wh['ROH']['site_id']}", json={"name": "Werkstatt Nord"}
        ).status_code
        == 200
    )
    assert h["leo"].patch(roh, json={"name": "X"}).status_code == 403


def test_reason_catalog_and_export(lager, db):
    h, b, item = lager["http"], lager["bins"], lager["item"]
    created = h["leo"].post(f"{API}/stock/reasons", json={"name": "Probe", "direction": "out"})
    assert created.status_code == 201
    assert (
        h["lisa"].post(f"{API}/stock/reasons", json={"name": "X", "direction": "in"}).status_code
        == 403
    )
    book(h["leo"], "initial", item, b["ROH/STANDARD"], 12)
    probe = created.json()["id"]
    formula = book(
        h["lisa"], "issue", item, b["ROH/STANDARD"], 1, reason_id=probe, reference="=1+1"
    )
    assert formula.status_code == 422  # Formeln schon bei der Eingabe abgewiesen
    book(h["lisa"], "issue", item, b["ROH/STANDARD"], 1, reason_id=probe, reference="-5 Stück")
    text = h["lisa"].get(f"{API}/stock/movements-export").content.decode("utf-8-sig")
    assert text.startswith("Beleg;Buchungsdatum;")
    assert ";Probe;'-5 Stück;KAFFEE-ROH-01;" in text  # beim Export entschärft
    assert h["anna"].get(f"{API}/stock/movements-export").status_code == 403
