# ruff: noqa: F811 – Fixtures werden aus anderen Testmodulen übernommen
"""VAMIREO.erp 0.30.0: Chargenverwaltung, Schritt 1 (docs/erp/chargenverwaltung.md).

„test_abnahme_N_…“ bilden die Abnahmekriterien N der Pflichtenheft-Ergänzung ab (Schritt 1:
1, 2, 13 Lager, 14, 15 Storno, 16, 18). Nur synthetische Daten.
"""

import threading
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.erp.models import ErpBatch
from app.models import AuditEvent
from tests.conftest import IS_POSTGRES
from tests.test_erp_buchungen import API, book, lager  # noqa: F401
from tests.test_erp_einkauf import TODAY, einkauf, proposal_for  # noqa: F401
from tests.test_erp_stuecklisten import pdf_text

DAY = TODAY.strftime("%Y%m%d")
PURCHASE = f"{API}/purchase"


def patch_item(http, item, **values):
    current = http.get(f"{API}/items/{item['id']}").json()
    response = http.patch(
        f"{API}/items/{item['id']}", json={"version": current["version"], **values}
    )
    return response


@pytest.fixture
def chargen(einkauf):
    """Einkaufsteil 400010 chargenpflichtig (Chargenart RM, Quarantäne bis zur Prüfung)."""
    h, item = einkauf["http"], einkauf["p_item"]
    changed = patch_item(h["leo"], item, lot_managed=True)
    assert changed.status_code == 200, changed.text
    assert changed.json()["batch_type"] == "Rohmaterialcharge (RM)"
    return {**einkauf, "p_item": changed.json()}


def order_for(chargen, quantity="690"):
    """Freigegebene Bestellung ohne Vorschlag über `quantity` Stück."""
    leo, a, item = chargen["http"]["leo"], chargen["a"], chargen["p_item"]
    draft = leo.post(f"{PURCHASE}/orders", json={"partner_id": a["id"]}).json()
    saved = leo.put(
        f"{PURCHASE}/orders/{draft['id']}",
        json={
            "version": draft["version"],
            "lines": [{"item_id": item["id"], "quantity": quantity}],
        },
    ).json()
    released = leo.post(
        f"{PURCHASE}/orders/{draft['id']}/release", json={"version": saved["version"]}
    )
    assert released.status_code == 200, released.text
    return released.json()


def receive(http, order, batches, bin_id, quantity=None, note="LS-4711"):
    line = {"order_line_id": order["lines"][0]["id"], "bin_id": bin_id, "batches": batches}
    if quantity is not None:
        line["quantity"] = quantity
    return http.post(
        f"{PURCHASE}/orders/{order['id']}/receipts",
        json={"delivery_date": str(TODAY), "delivery_note": note, "lines": [line]},
    )


def batch(http, batch_id):
    response = http.get(f"{API}/batches/{batch_id}")
    assert response.status_code == 200, response.text
    return response.json()


# ============================================================ Abnahme 1 und 2: Wareneingang


def test_abnahme_1_wareneingang_mit_lieferantencharge(chargen, db):
    h, item, roh = chargen["http"], chargen["p_item"], chargen["roh"]
    order = order_for(chargen)
    # 10 Säcke × 69 kg = 690 (CH-WE-003)
    response = receive(
        h["lisa"],
        order,
        [
            {
                "supplier_batch_number": "BRA-47281",
                "packages": 10,
                "per_package": "69",
                "origin_country": "Brasilien",
            }
        ],
        roh,
    )
    assert response.status_code == 201, response.text
    line = response.json()["lines"][0]
    assert line["batch_number"] == f"RM-{DAY}-0001"
    assert line["supplier_batch_number"] == "BRA-47281" and line["quantity"] == "690"
    assert line["quality_status"] == "quarantine"  # bis zur Prüfung gesperrt (Nr. 55)
    b = batch(h["lisa"], line["batch_id"])
    assert (b["stock"], b["initial_quantity"], b["origin_country"]) == ("690", "690", "Brasilien")
    assert b["supplier"] == "70001 Muster Schrauben GmbH" and b["received_on"] == str(TODAY)
    assert b["goods_receipt_number"] == response.json()["receipt_number"]
    assert b["order_number"] == order["order_number"]
    assert [m["type_label"] for m in b["movements"]] == ["Zugang"]
    assert b["quality_label"] == "In Quarantäne" and b["can_release"] is True
    assert b["events"][0]["kind"] == "created"
    # Quarantäne: im Lager vorhanden, aber nicht verfügbar; für Bestellvorschläge vorhanden
    stock = h["leo"].get(f"{API}/stock", params={"q": item["item_number"]}).json()["rows"][0]
    assert (stock["total"], stock["available"]) == ("690", "0")
    assert proposal_for(h["leo"], item) is None
    # Wareneingang geprüft → gemeinsam freigeben
    released = h["lisa"].post(f"{API}/batches/release", json={"batch_ids": [b["id"]]})
    assert released.status_code == 200 and released.json()["released"] == [b["batch_number"]]
    after = batch(h["lisa"], b["id"])
    assert after["quality_status"] == "released"
    assert [e["kind"] for e in after["events"]] == ["status", "created"]
    stock = h["leo"].get(f"{API}/stock", params={"q": item["item_number"]}).json()["rows"][0]
    assert stock["available"] == "690"


def test_abnahme_2_mehrere_chargen_desselben_artikels(chargen):
    h, roh = chargen["http"], chargen["roh"]
    order = order_for(chargen)
    response = receive(
        h["lisa"],
        order,
        [
            {"supplier_batch_number": "BRA-1", "quantity": "300"},
            {"supplier_batch_number": "BRA-2", "packages": 5, "per_package": "78"},
        ],
        roh,
        quantity="690",
    )
    assert response.status_code == 201, response.text
    lines = response.json()["lines"]
    assert [(x["batch_number"], x["quantity"]) for x in lines] == [
        (f"RM-{DAY}-0001", "300"),
        (f"RM-{DAY}-0002", "390"),
    ]
    detail = h["leo"].get(f"{PURCHASE}/orders/{order['id']}").json()
    assert detail["status"] == "received" and detail["lines"][0]["received"] == "690"
    listed = h["lisa"].get(f"{API}/batches", params={"q": "BRA-"}).json()
    assert listed["total"] == 2
    # Erweiterung einer vorhandenen Charge in einer zweiten Lieferung
    order2 = order_for(chargen, "10")
    more = receive(h["lisa"], order2, [{"batch_id": lines[0]["batch_id"], "quantity": "10"}], roh)
    assert more.status_code == 201, more.text
    assert batch(h["lisa"], lines[0]["batch_id"])["stock"] == "310"


def test_wareneingang_pruefungen(chargen):
    h, roh, item = chargen["http"], chargen["roh"], chargen["p_item"]
    order = order_for(chargen)
    no_batch = h["lisa"].post(
        f"{PURCHASE}/orders/{order['id']}/receipts",
        json={
            "delivery_date": str(TODAY),
            "delivery_note": "LS-1",
            "lines": [{"order_line_id": order["lines"][0]["id"], "bin_id": roh, "quantity": "5"}],
        },
    )
    assert no_batch.status_code == 422 and "chargenpflichtig" in no_batch.json()["detail"]
    mismatch = receive(h["lisa"], order, [{"quantity": "300"}], roh, quantity="310")
    assert mismatch.status_code == 422 and "Summe der Chargen" in mismatch.json()["detail"]
    half = receive(h["lisa"], order, [{"packages": 10}], roh)
    assert half.status_code == 422
    wrong = receive(h["lisa"], order, [{"quantity": "60", "packages": 10, "per_package": "5"}], roh)
    assert wrong.status_code == 422
    manual_number = receive(h["lisa"], order, [{"quantity": "5", "batch_number": "X-1"}], roh)
    assert manual_number.status_code == 422 and "automatisch" in manual_number.json()["detail"]
    over = receive(h["lisa"], order, [{"quantity": "700"}], roh)
    assert over.status_code == 422
    # nichts angelegt: keine Charge ohne Buchung
    assert h["lisa"].get(f"{API}/batches", params={"availability": "all"}).json()["total"] == 0
    # nicht chargenpflichtiger Artikel mit Charge
    patch_item(h["leo"], item, lot_managed=False)
    plain = receive(h["lisa"], order, [{"quantity": "5"}], roh)
    assert plain.status_code == 422 and "nicht chargenpflichtig" in plain.json()["detail"]


# ============================================================ Lagerbuchungen mit Charge


def test_buchen_mit_charge_umlagern_storno_und_fehlmengen(chargen, db):
    """Abnahme 13 (Lager), 14, 15 (Storno); CH-LAG-002: Umlagern ohne neue Charge."""
    h, item, b, r = chargen["http"], chargen["p_item"], chargen["bins"], chargen["reasons"]
    leo, lisa = h["leo"], h["lisa"]
    roh, a01 = b["ROH/STANDARD"], b["ROH/A-01"]
    # ohne Charge geht nichts
    assert book(leo, "initial", item, roh, 10).status_code == 422
    # Anfangsbestand: Altbestand ohne Lieferantencharge (Erstzuordnung, CH-TECH-004)
    first = book(leo, "initial", item, roh, 10, new_batch={"legacy": True})
    assert first.status_code == 201, first.text
    first_batch = first.json()["lines"][0]
    assert first_batch["batch_number"] == f"RM-{DAY}-0001"
    created = db.execute(select(ErpBatch)).scalar_one()
    assert created.is_legacy and created.supplier_batch_number is None
    assert created.quality_status == "quarantine"
    bid = first_batch["batch_id"]
    # Abnahme 13: aus Quarantäne keine Entnahme
    issue = dict(reason_id=str(r["Verbrauch"]), batch_id=bid)
    blocked = book(lisa, "issue", item, roh, 2, **issue)
    assert blocked.status_code == 409 and "Quarantäne" in blocked.json()["detail"]
    # Umlagern ist erlaubt und erzeugt keine neue Charge
    moved = book(lisa, "transfer", item, roh, 4, to_bin_id=a01, batch_id=bid)
    assert moved.status_code == 201, moved.text
    assert {line["batch_id"] for line in moved.json()["lines"]} == {bid}
    assert db.execute(select(ErpBatch)).scalars().all() == [created]
    lisa.post(f"{API}/batches/{bid}/status", json={"status": "released"})
    taken = book(lisa, "issue", item, roh, 6, **issue)
    assert taken.status_code == 201, taken.text
    # Abnahme 14: nicht mehr als auf dem Platz in dieser Charge
    over = book(lisa, "issue", item, a01, 5, **issue)
    assert over.status_code == 409 and f"RM-{DAY}-0001" in over.json()["detail"]
    detail = batch(lisa, bid)
    assert detail["stock"] == "4" and [s["bin"] for s in detail["stocks"]] == ["A-01"]
    # Abnahme 15: Storno bucht dieselbe Charge zurück
    reversal = lisa.post(f"{API}/stock/movements/{taken.json()['id']}/reverse")
    assert reversal.status_code == 201, reversal.text
    assert reversal.json()["lines"][0]["batch_id"] == bid
    assert batch(lisa, bid)["stock"] == "10"
    stock = h["leo"].get(f"{API}/stock", params={"q": item["item_number"]}).json()["rows"][0]
    assert stock["total"] == "10"
    # Journal und Bestände stimmen je Charge überein
    check = h["erik"].post(f"{API}/stock/check")
    if check.status_code == 403:
        check = leo.post(f"{API}/stock/check")
    assert check.status_code == 200 and check.json()["consistent"] is True
    # Neue Charge mit Lieferantencharge nur beim Zugang
    out_new = book(lisa, "issue", item, roh, 1, reason_id=str(r["Verbrauch"]), new_batch={})
    assert out_new.status_code == 422
    # Altbestand nur beim Anfangsbestand
    legacy_receipt = book(
        lisa, "receipt", item, roh, 1, reason_id=str(r["Wareneingang"]), new_batch={"legacy": True}
    )
    assert legacy_receipt.status_code == 422


@pytest.mark.skipif(
    not IS_POSTGRES, reason="echte Gleichzeitigkeit nur mit PostgreSQL (SQLite: eine Verbindung)"
)
def test_abnahme_16_gleichzeitige_entnahmen_ohne_doppelentnahme(chargen):
    h, item, roh, r = chargen["http"], chargen["p_item"], chargen["roh"], chargen["reasons"]
    first = book(h["leo"], "initial", item, roh, 10, new_batch={"legacy": True}).json()
    bid = first["lines"][0]["batch_id"]
    h["leo"].post(f"{API}/batches/{bid}/status", json={"status": "released"})
    results = []
    barrier = threading.Barrier(2)

    def take(name):
        barrier.wait()
        results.append(
            book(
                h[name], "issue", item, roh, 8, reason_id=str(r["Verbrauch"]), batch_id=bid
            ).status_code
        )

    threads = [threading.Thread(target=take, args=(n,)) for n in ("lisa", "lars")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [201, 409]
    assert batch(h["leo"], bid)["stock"] == "2"


def test_chargenpflicht_nur_bei_bestand_null(einkauf):
    h, item, roh, r = einkauf["http"], einkauf["p_item"], einkauf["roh"], einkauf["reasons"]
    assert book(h["leo"], "initial", item, roh, 5).status_code == 201
    refused = patch_item(h["leo"], item, lot_managed=True)
    assert refused.status_code == 409 and "keinen Bestand" in refused.json()["detail"]
    assert book(h["leo"], "issue", item, roh, 5, reason_id=str(r["Verbrauch"])).status_code == 201
    assert patch_item(h["leo"], item, lot_managed=True).status_code == 200
    # und zurück nur ohne Bestand
    book(h["leo"], "initial", item, roh, 1, new_batch={"legacy": True})
    assert patch_item(h["leo"], item, lot_managed=False).status_code == 409


def test_manuelle_nummer_mhd_und_haltbarkeit(chargen):
    h, item, roh = chargen["http"], chargen["p_item"], chargen["roh"]
    leo = h["leo"]
    assert (
        patch_item(leo, item, batch_numbering="manual", best_before_required=True).status_code
        == 200
    )
    missing_number = book(leo, "initial", item, roh, 1, new_batch={"best_before": "2027-06-30"})
    assert missing_number.status_code == 422 and "von Hand" in missing_number.json()["detail"]
    missing_mhd = book(leo, "initial", item, roh, 1, new_batch={"batch_number": "EIG-1"})
    assert missing_mhd.status_code == 422 and "Mindesthaltbarkeit" in missing_mhd.json()["detail"]
    ok = book(
        leo,
        "initial",
        item,
        roh,
        1,
        new_batch={"batch_number": "EIG-1", "best_before": "2027-06-30"},
    )
    assert ok.status_code == 201, ok.text
    again = book(
        leo,
        "initial",
        item,
        roh,
        1,
        new_batch={"batch_number": "EIG-1", "best_before": "2027-06-30"},
    )
    assert again.status_code == 409
    # Standardhaltbarkeit: MHD = Eingang + Tage
    patch_item(leo, item, shelf_life_days=365)
    auto = book(leo, "initial", item, roh, 1, new_batch={"batch_number": "EIG-2"})
    assert auto.status_code == 201, auto.text
    detail = batch(leo, auto.json()["lines"][0]["batch_id"])
    assert detail["best_before"] == str(TODAY + timedelta(days=365))
    bad = patch_item(leo, item, shelf_life_days=0)
    assert bad.status_code == 422


def test_entnahmevorschlag_fefo_und_fifo(chargen):
    h, item, roh = chargen["http"], chargen["p_item"], chargen["roh"]
    leo = h["leo"]
    patch_item(leo, item, pick_strategy="fefo")
    late = book(
        leo, "initial", item, roh, 5, new_batch={"legacy": True, "best_before": "2027-12-31"}
    ).json()["lines"][0]
    early = book(
        leo, "initial", item, roh, 5, new_batch={"legacy": True, "best_before": "2027-01-31"}
    ).json()["lines"][0]
    leo.post(f"{API}/batches/{late['batch_id']}/status", json={"status": "released"})
    leo.post(f"{API}/batches/{early['batch_id']}/status", json={"status": "released"})
    order = h["lisa"].get(f"{API}/batches-suggest", params={"item_id": item["id"]}).json()
    assert [s["batch_id"] for s in order] == [early["batch_id"], late["batch_id"]]
    patch_item(leo, item, pick_strategy="fifo")
    leo.post(
        f"{API}/batches/{early['batch_id']}/status", json={"status": "blocked", "reason": "Bruch"}
    )
    order = h["lisa"].get(f"{API}/batches-suggest", params={"item_id": item["id"]}).json()
    # gesperrte Charge steht am Ende und ist nicht verwendbar
    assert [s["usable"] for s in order] == [True, False]
    assert order[-1]["batch_id"] == early["batch_id"]


# ============================================================ Status, Rechte, Stammdaten


def test_status_rechte_und_historie(chargen, db):
    h, item, roh = chargen["http"], chargen["p_item"], chargen["roh"]
    bid = book(h["leo"], "initial", item, roh, 3, new_batch={"legacy": True}).json()["lines"][0][
        "batch_id"
    ]
    url = f"{API}/batches/{bid}/status"
    assert h["lisa"].post(url, json={"status": "blocked"}).status_code == 422  # Grund fehlt
    assert h["rita"].post(url, json={"status": "released"}).status_code == 403
    assert h["anna"].get(f"{API}/batches/{bid}").status_code == 403
    assert h["rita"].get(f"{API}/batches/{bid}").status_code == 200
    assert h["lisa"].post(url, json={"status": "released"}).status_code == 200
    assert h["lisa"].post(url, json={"status": "released"}).status_code == 409
    recalled = h["lisa"].post(url, json={"status": "recalled", "reason": "Rückruf Lieferant"})
    assert recalled.status_code == 200 and recalled.json()["quality_label"] == "Zurückgerufen"
    # Stammdaten mit Version; Altbestand bekommt keine erfundene Lieferantencharge
    current = batch(h["lisa"], bid)
    invented = h["lisa"].patch(
        f"{API}/batches/{bid}",
        json={"version": current["version"], "supplier_batch_number": "ERFUNDEN"},
    )
    assert invented.status_code == 422
    changed = h["lisa"].patch(
        f"{API}/batches/{bid}",
        json={"version": current["version"], "origin_country": "Uganda", "note": "Sack beschädigt"},
    )
    assert changed.status_code == 200, changed.text
    stale = h["lisa"].patch(
        f"{API}/batches/{bid}", json={"version": current["version"], "note": "x"}
    )
    assert stale.status_code == 409
    events = batch(h["lisa"], bid)["events"]
    assert [e["kind"] for e in events] == ["edited", "status", "status", "created"]
    assert events[0]["changes"]["origin_country"] == [None, "Uganda"]
    assert events[1]["reason"] == "Rückruf Lieferant"
    assert h["rita"].patch(f"{API}/batches/{bid}", json={"version": 9}).status_code == 403
    # Prüfprotokoll ohne Inhalte (SEC-003)
    audits = db.execute(select(AuditEvent).where(AuditEvent.action == "erp.batch.updated"))
    assert all("Uganda" not in str(a.details) for a in audits.scalars())


def test_lagerbezug_der_chargen(chargen):
    """Lisa/Lars sehen nur ihre Lager (ROH, PROD, SPERR); Bestand in FW bleibt verborgen."""
    h, item, b = chargen["http"], chargen["p_item"], chargen["bins"]
    fw = b["FW/STANDARD"]
    bid = book(h["leo"], "initial", item, fw, 3, new_batch={"legacy": True}).json()["lines"][0][
        "batch_id"
    ]
    assert h["lisa"].get(f"{API}/batches/{bid}").status_code == 404
    assert (
        h["lisa"].post(f"{API}/batches/{bid}/status", json={"status": "released"}).status_code
        == 404
    )
    assert h["lisa"].get(f"{API}/batches").json()["total"] == 0
    assert h["leo"].get(f"{API}/batches").json()["total"] == 1


def test_chargenarten_verwalten(chargen):
    h, item = chargen["http"], chargen["p_item"]
    erik = h["erik"]
    types = {t["prefix"]: t for t in erik.get(f"{API}/batch-types").json()}
    assert set(types) >= {"RM", "RO", "MI", "VP", "FE"}
    assert (
        types["RM"]["initial_status"] == "quarantine"
        and types["RO"]["initial_status"] == "released"
    )
    created = erik.post(
        f"{API}/batch-types",
        json={"name": "Mahlcharge", "prefix": "MA", "initial_status": "released"},
    )
    assert created.status_code == 201, created.text
    assert erik.post(f"{API}/batch-types", json={"name": "X", "prefix": "MA"}).status_code == 409
    assert erik.post(f"{API}/batch-types", json={"name": "Y", "prefix": "ma"}).status_code == 422
    assert (
        h["lisa"].post(f"{API}/batch-types", json={"name": "Z", "prefix": "ZZ"}).status_code == 403
    )
    # Artikel mit eigener Chargenart: neuer Präfix, freigegeben angelegt
    patch_item(h["leo"], item, batch_type_id=created.json()["id"])
    line = book(h["leo"], "initial", item, chargen["roh"], 2, new_batch={"legacy": True}).json()[
        "lines"
    ][0]
    assert line["batch_number"] == f"MA-{DAY}-0001"
    assert batch(h["leo"], line["batch_id"])["quality_status"] == "released"


# ============================================================ Abnahme 18: Etiketten


def test_abnahme_18_etikett_mit_chargennummer_und_mhd(chargen):
    h, item, roh = chargen["http"], chargen["p_item"], chargen["roh"]
    patch_item(h["leo"], item, best_before_required=True)
    line = book(
        h["leo"],
        "initial",
        item,
        roh,
        2,
        new_batch={"legacy": True, "best_before": "2027-06-30", "origin_country": "Brasilien"},
    ).json()["lines"][0]
    response = h["lisa"].get(
        f"{API}/labels/batches.pdf", params={"batches": f"{line['batch_id']}:2"}
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    text = pdf_text(response.content)
    assert line["batch_number"] in text
    assert "MHD: 30.06.2027" in text and "Ursprung: Brasilien" in text
    bad = h["lisa"].get(f"{API}/labels/batches.pdf", params={"batches": "kaputt"})
    assert bad.status_code == 422
    assert (
        h["anna"].get(f"{API}/labels/batches.pdf", params={"batches": line["batch_id"]}).status_code
        == 403
    )
    # Scan/QR: Charge über die Nummer finden (auch als Link)
    found = h["lisa"].get(
        f"{API}/batches/by-number", params={"number": f"https://x/?charge={line['batch_number']}"}
    )
    assert found.status_code == 200 and found.json()["id"] == line["batch_id"]
