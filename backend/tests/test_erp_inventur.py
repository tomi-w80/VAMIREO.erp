"""Inventur (0.4.0, Nr. 85): INV-001 … INV-010, AT-14 … AT-17, AT-21.

Ablauf Vorbereiten → Zählung (Sperre, Blindzählung) → Prüfung (Pflichtkommentar, Nachzählung)
→ Freigabe und Buchung (Vier-Augen, genau die Differenz, Bericht mit Prüfsumme).
"""

import hashlib
import re
import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.erp.models import (
    ErpItemGroup,
    ErpItemPrice,
    ErpStockBalance,
    ErpStockMovement,
    ErpStockMovementLine,
)
from app.models import AuditEvent
from tests.test_erp_buchungen import API, TODAY, book, lager  # noqa: F401
from tests.test_erp_chargen import patch_item
from tests.test_erp_stuecklisten import pdf_text

INV = f"{API}/inventories"


@pytest.fixture
def inv(lager):  # noqa: F811
    """Lager ROH mit 137 kg Rohkaffee auf A-01 und 40 Beuteln auf dem Standardplatz."""
    h, bins = lager["http"], lager["bins"]
    roh_a = bins["ROH/A-01"]
    roh_std = bins["ROH/STANDARD"]
    assert book(h["leo"], "initial", lager["item"], roh_a, 137).status_code == 201
    assert book(h["leo"], "initial", lager["beutel"], roh_std, 40).status_code == 201
    return {**lager, "roh_a": roh_a, "roh_std": roh_std}


def create(http, warehouses, kind="full", **extra):
    body = {
        "kind": kind,
        "count_date": TODAY.isoformat(),
        "warehouse_ids": [w["id"] for w in warehouses],
        **extra,
    }
    return http.post(INV, json=body)


def lines(http, inventory, **params):
    response = http.get(f"{INV}/{inventory['id']}/lines", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def count(http, inventory, line, quantity=None, **extra):
    body = {"version": line["version"], **extra}
    if quantity is not None:
        body["quantity"] = str(quantity)
    return http.put(f"{INV}/{inventory['id']}/lines/{line['id']}", json=body)


def started(r, who="lisa", warehouses=("ROH",), **extra):
    http = r["http"][who]
    created = create(http, [r["wh"][w] for w in warehouses], **extra)
    assert created.status_code == 201, created.text
    response = http.post(f"{INV}/{created.json()['id']}/start")
    assert response.status_code == 200, response.text
    return response.json()


def by_item(rows, item):
    return next(row for row in rows if row["item_id"] == item["id"])


def count_all(r, inventory, values, who="lisa", comments=None):
    http = r["http"][who]
    for row in lines(http, inventory):
        qty = values.get(row["item_number"], 0)
        extra = (
            {"comment": comments[row["item_number"]]}
            if comments and row["item_number"] in comments
            else {}
        )
        response = count(http, inventory, row, qty, **extra)
        assert response.status_code == 200, response.text


def balance(db, item, bin_id):
    db.expire_all()
    return db.execute(
        select(ErpStockBalance.quantity).where(
            ErpStockBalance.item_id == uuid.UUID(item["id"]),
            ErpStockBalance.bin_id == uuid.UUID(bin_id),
        )
    ).scalar()


# -------------------------------------------------- Gutfall (AT-15, INV-006 … INV-008)


def test_full_inventory_books_exactly_the_difference(inv, db):
    """AT-15, INV-007: 137 gebucht, 133 gezählt → vor der Freigabe unverändert, danach genau −4 als
    Inventurdifferenz; Bericht festgeschrieben (INV-008)."""
    h = inv["http"]
    started_inv = started(inv)
    assert started_inv["status"] == "counting" and started_inv["lines_total"] == 2
    rows = lines(h["lisa"], started_inv)
    assert all(row["book_qty"] is None for row in rows), "Blindzählung: kein Buchbestand"
    count_all(inv, started_inv, {"KAFFEE-ROH-01": 133, "BEUTEL-250": 40})
    submitted = h["lisa"].post(f"{INV}/{started_inv['id']}/submit")
    assert submitted.status_code == 200 and submitted.json()["status"] == "review"

    diff = lines(h["leo"], started_inv, only="diff")
    assert [(d["item_number"], d["book_qty"], d["difference"]) for d in diff] == [
        ("KAFFEE-ROH-01", "137", "-4")
    ]
    booked = h["leo"].post(f"{INV}/{started_inv['id']}/book")
    assert booked.status_code == 200, booked.text
    out = booked.json()
    assert out["status"] == "booked" and out["has_report"] and out["booked_by"]
    assert balance(db, inv["item"], inv["roh_a"]) == Decimal(133)
    assert balance(db, inv["beutel"], inv["roh_std"]) == Decimal(40)
    movements = db.scalars(
        select(ErpStockMovement).where(ErpStockMovement.movement_type == "inventory")
    ).all()
    assert len(movements) == 1 and movements[0].reference == out["number"]
    moved = db.scalars(
        select(ErpStockMovementLine).where(ErpStockMovementLine.movement_id == movements[0].id)
    ).all()
    assert [line.quantity for line in moved] == [Decimal(-4)]

    report = h["rita"].get(f"{INV}/{out['id']}/report.pdf")
    assert report.status_code == 200 and report.content.startswith(b"%PDF")
    assert hashlib.sha256(report.content).hexdigest() == out["report_sha256"]
    text = pdf_text(report.content)
    assert "Inventurbericht" in text and "KAFFEE-ROH-01" in text and "Hinweiswert" in text
    csv = h["rita"].get(f"{INV}/{out['id']}/report.csv")
    assert csv.status_code == 200 and "KAFFEE-ROH-01" in csv.text and ";-4;" in csv.text
    # Journal: Buchungsart lesbar
    journal = h["leo"].get(f"{API}/stock/movements").json()
    assert any(m["type_label"] == "Inventurdifferenz" for m in journal["movements"])


def test_no_differences_books_nothing_but_closes(inv, db):
    h = inv["http"]
    started_inv = started(inv)
    count_all(inv, started_inv, {"KAFFEE-ROH-01": 137, "BEUTEL-250": 40})
    h["lisa"].post(f"{INV}/{started_inv['id']}/submit")
    booked = h["erik"].post(f"{INV}/{started_inv['id']}/book")
    assert booked.status_code == 200 and booked.json()["status"] == "booked"
    assert not db.scalars(
        select(ErpStockMovement).where(ErpStockMovement.movement_type == "inventory")
    ).all()
    # Sperre aufgehoben
    assert (
        book(
            h["lisa"],
            "issue",
            inv["item"],
            inv["roh_a"],
            1,
            reason_id=str(inv["reasons"]["Verbrauch"]),
        ).status_code
        == 201
    )


def test_full_inventory_two_warehouses_with_zero_stock(inv):
    """AT-14, INV-001: Vollinventur über zwei Lager enthält auch geführte Plätze mit Bestand 0."""
    h, bins = inv["http"], inv["bins"]
    prod = bins["PROD/STANDARD"]
    assert book(h["leo"], "initial", inv["beutel"], prod, 5).status_code == 201
    issued = book(
        h["lisa"], "issue", inv["beutel"], prod, 5, reason_id=str(inv["reasons"]["Verbrauch"])
    )
    assert issued.status_code == 201
    started_inv = started(inv, warehouses=("ROH", "PROD"))
    rows = lines(h["leo"], started_inv)
    places = {(r["warehouse"], r["item_number"]): r for r in rows}
    assert places[("PROD", "BEUTEL-250")]["book_qty"] in ("0", "0.000000", "0.00")
    assert Decimal(places[("ROH", "KAFFEE-ROH-01")]["book_qty"]) == 137
    assert len(rows) == 3
    # Der leere Platz ist zählpflichtig: ohne Eingabe keine Übergabe
    assert h["lisa"].post(f"{INV}/{started_inv['id']}/submit").status_code == 422


def test_pack_quantity_counts(inv):
    """Erfassung in Verpackungseinheiten: 2 Sack × 60 kg = 120 kg."""
    h = inv["http"]
    started_inv = started(inv)
    row = by_item(lines(h["lisa"], started_inv), inv["item"])
    response = h["lisa"].put(
        f"{INV}/{started_inv['id']}/lines/{row['id']}",
        json={"version": row["version"], "packs": "2"},
    )
    assert response.status_code == 200 and response.json()["counted_qty"] == "120"
    beutel = by_item(lines(h["lisa"], started_inv), inv["beutel"])
    refused = h["lisa"].put(
        f"{INV}/{started_inv['id']}/lines/{beutel['id']}",
        json={"version": beutel["version"], "packs": "1"},
    )
    assert refused.status_code == 422


# -------------------------------------------------- Sperre (INV-004, INV-009, AT-16)


def test_warehouses_locked_during_counting(inv):
    h = inv["http"]
    started_inv = started(inv)
    refused = book(h["leo"], "initial", inv["item"], inv["roh_a"], 1)
    assert refused.status_code == 409 and "Inventur" in refused.json()["detail"]
    refused = book(
        h["lisa"], "issue", inv["item"], inv["roh_a"], 1, reason_id=str(inv["reasons"]["Verbrauch"])
    )
    assert refused.status_code == 409
    # anderes Lager bleibt buchbar
    fw = inv["bins"]["FW/STANDARD"]
    assert book(h["leo"], "initial", inv["item"], fw, 5).status_code == 201
    # zweite Inventur auf demselben Lager lässt sich nicht starten
    second = create(h["lisa"], [inv["wh"]["ROH"]]).json()
    assert h["lisa"].post(f"{INV}/{second['id']}/start").status_code == 409
    # Abbruch hebt die Sperre auf; nur mit Freigaberecht
    assert h["lisa"].post(f"{INV}/{started_inv['id']}/cancel").status_code == 403
    cancelled = h["leo"].post(f"{INV}/{started_inv['id']}/cancel")
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
    assert book(h["leo"], "initial", inv["item"], inv["roh_a"], 1).status_code == 201


# ------------------------------------------------------------------ Prüfung (INV-006, INV-010)


def test_comment_optional_by_default(inv):
    """0.8.1: Ohne Einstellung ist der Kommentar freiwillig; die Abweichung ist nur markiert."""
    h = inv["http"]
    started_inv = started(inv)
    assert started_inv["comment_required"] is False
    count_all(inv, started_inv, {"KAFFEE-ROH-01": 120, "BEUTEL-250": 40})  # 11,8 % ≥ 5 %
    row = by_item(lines(h["leo"], started_inv), inv["item"])
    assert row["notable"] is True and row["comment_required"] is False
    # wer den Buchbestand nicht sieht, sieht auch die Markierung nicht
    assert by_item(lines(h["lisa"], started_inv), inv["item"])["notable"] is False
    assert h["lisa"].post(f"{INV}/{started_inv['id']}/submit").status_code == 200
    assert h["leo"].post(f"{INV}/{started_inv['id']}/book").status_code == 200


def test_comment_required_from_threshold(inv):
    h = inv["http"]
    assert (
        h["leo"]
        .put(f"{INV}/settings", json={"threshold_percent": "5", "comment_required": True})
        .status_code
        == 200
    )
    started_inv = started(inv)
    assert started_inv["comment_required"] is True
    count_all(inv, started_inv, {"KAFFEE-ROH-01": 120, "BEUTEL-250": 40})
    assert by_item(lines(h["leo"], started_inv), inv["item"])["comment_required"] is True
    refused = h["lisa"].post(f"{INV}/{started_inv['id']}/submit")
    assert refused.status_code == 422 and "Kommentar" in refused.json()["detail"]
    row = by_item(lines(h["lisa"], started_inv), inv["item"])
    assert count(h["lisa"], started_inv, row, 120, comment="Sack beschädigt").status_code == 200
    assert h["lisa"].post(f"{INV}/{started_inv['id']}/submit").status_code == 200


def test_switching_obligation_off_applies_to_running_inventory(inv):
    h = inv["http"]
    h["leo"].put(f"{INV}/settings", json={"threshold_percent": "5", "comment_required": True})
    started_inv = started(inv)
    count_all(inv, started_inv, {"KAFFEE-ROH-01": 120, "BEUTEL-250": 40})
    assert h["lisa"].post(f"{INV}/{started_inv['id']}/submit").status_code == 422
    h["leo"].put(f"{INV}/settings", json={"threshold_percent": "5", "comment_required": False})
    assert h["lisa"].post(f"{INV}/{started_inv['id']}/submit").status_code == 200


def test_small_difference_needs_no_comment_and_uncounted_blocks(inv):
    h = inv["http"]
    h["leo"].put(f"{INV}/settings", json={"threshold_percent": "5", "comment_required": True})
    started_inv = started(inv)
    row = by_item(lines(h["lisa"], started_inv), inv["item"])
    count(h["lisa"], started_inv, row, 133)  # 2,9 % < 5 %
    refused = h["lisa"].post(f"{INV}/{started_inv['id']}/submit")
    assert refused.status_code == 422 and "nicht gezählt" in refused.json()["detail"]
    count_all(inv, started_inv, {"KAFFEE-ROH-01": 133, "BEUTEL-250": 40})
    assert h["lisa"].post(f"{INV}/{started_inv['id']}/submit").status_code == 200


def test_recount_goes_back_to_counting(inv):
    h = inv["http"]
    started_inv = started(inv)
    count_all(
        inv, started_inv, {"KAFFEE-ROH-01": 130, "BEUTEL-250": 40}, comments={"KAFFEE-ROH-01": "?"}
    )
    h["lisa"].post(f"{INV}/{started_inv['id']}/submit")
    row = by_item(lines(h["leo"], started_inv), inv["item"])
    assert (
        h["lisa"]
        .post(f"{INV}/{started_inv['id']}/recount", json={"line_ids": [row["id"]]})
        .status_code
        == 403
    )
    again = h["leo"].post(f"{INV}/{started_inv['id']}/recount", json={"line_ids": [row["id"]]})
    assert again.status_code == 200 and again.json()["status"] == "counting"
    row = by_item(lines(h["lars"], started_inv), inv["item"])
    assert row["recount"] and row["counted_qty"] is None
    assert count(h["lars"], started_inv, row, 137).status_code == 200
    assert h["lars"].post(f"{INV}/{started_inv['id']}/submit").status_code == 200
    # gezählt haben lisa und lars – erik gibt frei
    assert h["erik"].post(f"{INV}/{started_inv['id']}/book").status_code == 200


def test_parallel_counting_does_not_overwrite(inv):
    h = inv["http"]
    started_inv = started(inv)
    row = by_item(lines(h["lisa"], started_inv), inv["item"])
    assert count(h["lisa"], started_inv, row, 130).status_code == 200
    stale = count(h["lars"], started_inv, row, 131)
    assert stale.status_code == 409 and "inzwischen" in stale.json()["detail"]
    assert by_item(lines(h["lisa"], started_inv), inv["item"])["counted_qty"] == "130"


# -------------------------------------------------- Freigabe (INV-003, AT-17, AT-21)


def test_four_eyes_and_double_booking(inv, db):
    h = inv["http"]
    started_inv = started(inv, who="leo")
    count_all(inv, started_inv, {"KAFFEE-ROH-01": 133, "BEUTEL-250": 40}, who="leo")
    h["leo"].post(f"{INV}/{started_inv['id']}/submit")
    refused = h["leo"].post(f"{INV}/{started_inv['id']}/book")
    assert refused.status_code == 403 and "Vier-Augen" in refused.json()["detail"]
    assert h["lisa"].post(f"{INV}/{started_inv['id']}/book").status_code == 403
    assert h["erik"].post(f"{INV}/{started_inv['id']}/book").status_code == 200
    second = h["erik"].post(f"{INV}/{started_inv['id']}/book")
    assert second.status_code == 409
    assert (
        len(
            db.scalars(
                select(ErpStockMovement).where(ErpStockMovement.movement_type == "inventory")
            ).all()
        )
        == 1
    )
    assert balance(db, inv["item"], inv["roh_a"]) == Decimal(133)
    # nach der Buchung ist nichts mehr änderbar
    row = by_item(lines(h["lisa"], started_inv), inv["item"])
    assert count(h["lisa"], started_inv, row, 1).status_code == 409
    assert h["leo"].post(f"{INV}/{started_inv['id']}/cancel").status_code == 409


# ------------------------------------------------------------------ Rechte und Sichtbarkeit


def test_rights(inv):
    h = inv["http"]
    assert h["anna"].get(INV).status_code == 403
    assert create(h["anna"], [inv["wh"]["ROH"]]).status_code == 403
    assert h["rita"].get(INV).status_code == 200
    assert create(h["rita"], [inv["wh"]["ROH"]]).status_code == 403
    started_inv = started(inv)
    row = lines(h["rita"], started_inv)[0]
    assert row["book_qty"] is None
    assert count(h["rita"], started_inv, row, 1).status_code == 403
    assert h["rita"].post(f"{INV}/{started_inv['id']}/book").status_code == 403
    assert (
        h["lisa"].get(f"{INV}/{started_inv['id']}/lines", params={"only": "diff"}).status_code
        == 403
    )
    # Leitung sieht den Buchbestand
    assert by_item(lines(h["leo"], started_inv), inv["item"])["book_qty"] == "137"


def test_foreign_warehouses_are_invisible(inv):
    """lisa sieht das Lager FW nicht: Inventuren mit FW sind für sie nicht auffindbar."""
    h = inv["http"]
    assert create(h["lisa"], [inv["wh"]["FW"]]).status_code == 404
    other = create(h["leo"], [inv["wh"]["FW"]]).json()
    assert h["lisa"].get(f"{INV}/{other['id']}").status_code == 404
    assert h["lisa"].get(f"{INV}/{other['id']}/lines").status_code == 404
    assert h["lisa"].post(f"{INV}/{other['id']}/start").status_code == 404
    assert other["id"] not in {i["id"] for i in h["lisa"].get(INV).json()}


# -------------------------------------------------- Liste (INV-002, INV-005, INV-010)


def test_sheet_pdf_without_book_quantity(inv):
    h = inv["http"]
    prepared = create(h["lisa"], [inv["wh"]["ROH"]]).json()
    assert (
        h["lisa"]
        .get(f"{INV}/{prepared['id']}/sheet.pdf", params={"warehouse_id": inv["wh"]["ROH"]["id"]})
        .status_code
        == 409
    )
    h["lisa"].post(f"{INV}/{prepared['id']}/start")
    response = h["lisa"].get(
        f"{INV}/{prepared['id']}/sheet.pdf", params={"warehouse_id": inv["wh"]["ROH"]["id"]}
    )
    assert response.status_code == 200 and response.content.startswith(b"%PDF")
    text = pdf_text(response.content)
    assert "Inventurliste" in text and "KAFFEE-ROH-01" in text and "Bemerkung" in text
    shown = re.findall(r"\((.*?)\) Tj", text)
    assert not any("137" in part for part in shown), "die Zählliste zeigt keinen Buchbestand"
    assert (
        h["rita"]
        .get(f"{INV}/{prepared['id']}/sheet.pdf", params={"warehouse_id": inv["wh"]["ROH"]["id"]})
        .status_code
        == 403
    )


# ------------------------------------------------------------------ Teil- und Erstinventur


def test_partial_inventory_by_item_group(inv, db):
    h = inv["http"]
    group = ErpItemGroup(name="Verpackung", is_active=True)
    db.add(group)
    db.commit()
    assert patch_item(h["leo"], inv["beutel"], group_id=str(group.id)).status_code == 200
    refused = create(h["lisa"], [inv["wh"]["ROH"]], kind="partial")
    assert refused.status_code == 422
    started_inv = started(inv, kind="partial", group_ids=[str(group.id)])
    rows = lines(h["lisa"], started_inv)
    assert [r["item_number"] for r in rows] == ["BEUTEL-250"]
    # Fund eines Artikels außerhalb der Gruppe wird abgewiesen
    found = h["lisa"].post(
        f"{INV}/{started_inv['id']}/lines",
        json={"item_id": inv["item"]["id"], "bin_id": inv["roh_std"], "quantity": "1"},
    )
    assert found.status_code == 422


def test_initial_inventory_books_opening_stock(inv, db):
    """Erstinventur: leeres Lager, alle Artikel auf dem Standardplatz, als Anfangsbestand."""
    h = inv["http"]
    assert create(h["leo"], [inv["wh"]["ROH"]], kind="initial").status_code == 201
    roh_inv = h["leo"].get(INV).json()[0]
    refused = h["leo"].post(f"{INV}/{roh_inv['id']}/start")
    assert refused.status_code == 422 and "ohne Bestand" in refused.json()["detail"]

    started_inv = started(inv, who="leo", warehouses=("FW",), kind="initial")
    rows = lines(h["leo"], started_inv)
    numbers = sorted(r["item_number"] for r in rows)
    assert numbers == ["BEUTEL-250", "KAFFEE-ROH-01"], "Dienstleistung ohne Bestandsführung fehlt"
    count_all(inv, started_inv, {"KAFFEE-ROH-01": 50}, who="leo")
    # Fund auf dem Standardplatz derselben Position ist doppelt
    dup = h["leo"].post(
        f"{INV}/{started_inv['id']}/lines",
        json={"item_id": inv["item"]["id"], "bin_id": inv["bins"]["FW/STANDARD"], "quantity": "1"},
    )
    assert dup.status_code == 409 and "Pos." in dup.json()["detail"]
    assert h["leo"].post(f"{INV}/{started_inv['id']}/submit").status_code == 200
    booked = h["erik"].post(f"{INV}/{started_inv['id']}/book")
    assert booked.status_code == 200, booked.text
    assert balance(db, inv["item"], inv["bins"]["FW/STANDARD"]) == Decimal(50)
    movement = db.get(
        ErpStockMovement,
        uuid.UUID(
            str(
                db.scalars(
                    select(ErpStockMovement.id).where(
                        ErpStockMovement.reference == started_inv["number"]
                    )
                ).one()
            )
        ),
    )
    assert (
        movement.movement_type == "initial"
        and movement.reason_id == inv["reasons"]["Anfangsbestand"]
    )


def test_found_lot_managed_with_new_batch(inv, db):
    h = inv["http"]
    lot = (
        h["leo"]
        .post(
            f"{API}/items",
            json={
                "item_number": "TEE-01",
                "name1": "Tee",
                "item_type": "purchased",
                "unit_id": inv["beutel"]["unit_id"],
            },
        )
        .json()
    )
    assert patch_item(h["leo"], lot, lot_managed=True).status_code == 200
    started_inv = started(inv, who="leo", warehouses=("FW",), kind="initial")
    row = by_item(lines(h["leo"], started_inv), lot)
    refused = count(h["leo"], started_inv, row, 5)
    assert refused.status_code == 422 and "chargenpflichtig" in refused.json()["detail"]
    assert count(h["leo"], started_inv, row, 0).status_code == 200
    missing = h["leo"].post(
        f"{INV}/{started_inv['id']}/lines",
        json={"item_id": lot["id"], "bin_id": inv["bins"]["FW/STANDARD"], "quantity": "5"},
    )
    assert missing.status_code == 422
    found = h["leo"].post(
        f"{INV}/{started_inv['id']}/lines",
        json={
            "item_id": lot["id"],
            "bin_id": inv["bins"]["FW/STANDARD"],
            "quantity": "5",
            "new_batch": {},
        },
    )
    assert found.status_code == 201, found.text
    assert found.json()["is_found"] and found.json()["batch"]
    count_all(inv, started_inv, {"KAFFEE-ROH-01": 0, "BEUTEL-250": 0}, who="leo")
    # die gefundene Position bleibt erfasst (count_all erfasst sie mit 0 neu – also wieder 5)
    row = next(r for r in lines(h["leo"], started_inv) if r["is_found"])
    count(h["leo"], started_inv, row, 5)
    assert h["leo"].post(f"{INV}/{started_inv['id']}/submit").status_code == 200
    assert h["erik"].post(f"{INV}/{started_inv['id']}/book").status_code == 200
    db.expire_all()
    assert db.execute(
        select(ErpStockBalance.quantity).where(
            ErpStockBalance.item_id == uuid.UUID(lot["id"]), ErpStockBalance.batch_id.is_not(None)
        )
    ).scalar() == Decimal(5)


# ------------------------------------------------------------------ Werte und Einstellungen


def test_values_from_purchase_price(inv, db):
    h = inv["http"]
    db.add(
        ErpItemPrice(
            item_id=uuid.UUID(inv["item"]["id"]),
            kind="purchase",
            price=Decimal("8.50"),
            currency="EUR",
            tax_mode="net",
            per_quantity=Decimal(1),
            valid_from=TODAY - timedelta(days=30),
        )
    )
    db.commit()
    started_inv = started(inv)
    count_all(inv, started_inv, {"KAFFEE-ROH-01": 133, "BEUTEL-250": 40})
    h["lisa"].post(f"{INV}/{started_inv['id']}/submit")
    h["leo"].post(f"{INV}/{started_inv['id']}/book")
    rows = lines(h["rita"], started_inv)
    coffee = by_item(rows, inv["item"])
    assert coffee["unit_value"] == "8.5" and by_item(rows, inv["beutel"])["unit_value"] is None
    csv = h["rita"].get(f"{INV}/{started_inv['id']}/report.csv").text
    assert "1.130,5" in csv and "-34" in csv  # 133 × 8,50 und −4 × 8,50


def test_threshold_setting(inv):
    h = inv["http"]
    assert h["lisa"].get(f"{INV}/settings").json() == {
        "threshold_percent": "5",
        "comment_required": False,
    }
    assert h["lisa"].put(f"{INV}/settings", json={"threshold_percent": "10"}).status_code == 403
    assert (
        h["lisa"]
        .put(f"{INV}/settings", json={"threshold_percent": "5", "comment_required": False})
        .status_code
        == 403
    )
    assert h["leo"].put(f"{INV}/settings", json={"threshold_percent": "150"}).status_code == 422
    assert (
        h["leo"]
        .put(f"{INV}/settings", json={"threshold_percent": "10", "comment_required": True})
        .json()["comment_required"]
        is True
    )
    # ohne Angabe bleibt die Pflicht unverändert
    unchanged = h["leo"].put(f"{INV}/settings", json={"threshold_percent": "10"})
    assert unchanged.status_code == 200 and unchanged.json()["comment_required"] is True
    started_inv = started(inv)
    assert started_inv["threshold_percent"] == "10"
    count_all(inv, started_inv, {"KAFFEE-ROH-01": 125, "BEUTEL-250": 40})  # 8,8 % < 10 %
    assert h["lisa"].post(f"{INV}/{started_inv['id']}/submit").status_code == 200


def test_count_date_in_future_cannot_start(inv):
    h = inv["http"]
    later = create(
        h["lisa"], [inv["wh"]["ROH"]], count_date=(TODAY + timedelta(days=3)).isoformat()
    ).json()
    refused = h["lisa"].post(f"{INV}/{later['id']}/start")
    assert refused.status_code == 422 and "Stichtag" in refused.json()["detail"]
    changed = h["lisa"].put(
        f"{INV}/{later['id']}",
        json={
            "kind": "full",
            "count_date": TODAY.isoformat(),
            "warehouse_ids": [inv["wh"]["ROH"]["id"]],
        },
    )
    assert changed.status_code == 200
    assert h["lisa"].post(f"{INV}/{later['id']}/start").status_code == 200


def test_audit_without_contents(inv, db):
    h = inv["http"]
    started_inv = started(inv)
    count_all(
        inv,
        started_inv,
        {"KAFFEE-ROH-01": 120, "BEUTEL-250": 40},
        comments={"KAFFEE-ROH-01": "Sack Monika Meyer"},
    )
    h["lisa"].post(f"{INV}/{started_inv['id']}/submit")
    h["leo"].post(f"{INV}/{started_inv['id']}/book")
    events = db.scalars(select(AuditEvent).where(AuditEvent.action.like("erp.inventory.%"))).all()
    actions = {e.action for e in events}
    assert {
        "erp.inventory.created",
        "erp.inventory.started",
        "erp.inventory.submitted",
        "erp.inventory.booked",
    } <= actions
    dumped = " ".join(str(e.details) for e in events)
    assert "Monika" not in dumped and "Rohkaffee" not in dumped
