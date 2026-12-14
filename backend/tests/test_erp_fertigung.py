# ruff: noqa: F811 – Fixtures werden aus anderen Testmodulen übernommen
"""VAMIREO.erp 0.31.0: Fertigungsaufträge (PROD-001 … 009, CH-FA-001 … 003, CH-GEN-001 … 004).

„test_abnahme_N_…“ bilden die Abnahmekriterien N der Pflichtenheft-Ergänzung Chargenverwaltung
ab (Schritt 2a: 3, 4, 8, 13 Fertigung, 17 allgemein). Nur synthetische Daten.

Aufbau: Röstkaffee RK-100 (Halbfertigteil, kg, chargenpflichtig) aus 1,2 kg Rohkaffee
(chargenpflichtig) und 1 Beutel (ohne Charge) je kg. Rohkaffee liegt in zwei Chargen vor:
100 kg auf ROH/A-01 (älter) und 50 kg auf ROH/STANDARD.
"""

import threading
import uuid

import pytest
from sqlalchemy import select

from app.erp import production as P
from app.erp.models import ErpBatchLink, ErpProductionReservation, ErpUnit
from app.models import AuditEvent
from tests.conftest import IS_POSTGRES
from tests.test_erp_buchungen import API, book, lager  # noqa: F401
from tests.test_erp_chargen import DAY, batch, patch_item

FA = f"{API}/production-orders"


@pytest.fixture
def fertigung(lager, db):
    h, b = lager["http"], lager["bins"]
    leo = h["leo"]
    kg = db.execute(select(ErpUnit).where(ErpUnit.code == "kg")).scalar_one()
    raw = patch_item(leo, lager["item"], lot_managed=True)
    assert raw.status_code == 200, raw.text
    raw = raw.json()
    head = leo.post(
        f"{API}/items",
        json={
            "item_number": "RK-100",
            "name1": "Röstkaffee Hausmischung",
            "item_type": "semi_finished",
            "unit_id": str(kg.id),
            "lot_managed": True,
            "shelf_life_days": 180,
        },
    )
    assert head.status_code == 201, head.text
    head = head.json()
    bom = leo.post(
        f"{API}/boms",
        json={
            "item_id": head["id"],
            "base_quantity": "1",
            "lines": [
                {"component_id": raw["id"], "quantity": "1.2"},
                {"component_id": lager["beutel"]["id"], "quantity": "1"},
            ],
        },
    ).json()
    assert leo.post(f"{API}/boms/{bom['id']}/release").status_code == 200
    # Rohkaffee: zwei Chargen, nach Prüfung freigegeben
    ids = []
    for place, quantity, supplier in (
        (b["ROH/A-01"], 100, "BRA-1"),
        (b["ROH/STANDARD"], 50, "BRA-2"),
    ):
        booked = book(
            leo,
            "initial",
            raw,
            place,
            quantity,
            new_batch={"supplier_batch_number": supplier},
        )
        assert booked.status_code == 201, booked.text
        ids.append(booked.json()["lines"][0]["batch_id"])
    assert leo.post(f"{API}/batches/release", json={"batch_ids": ids}).status_code == 200
    assert book(leo, "initial", lager["beutel"], b["ROH/STANDARD"], 300).status_code == 201
    return {
        **lager,
        "raw": raw,
        "head": head,
        "bom": bom,
        "raw_batches": ids,
        "target": b["PROD/STANDARD"],
    }


def new_order(d, quantity="100", http=None, **extra):
    body = {
        "item_id": d["head"]["id"],
        "quantity": str(quantity),
        "target_bin_id": d["target"],
        **extra,
    }
    return (http or d["http"]["leo"]).post(FA, json=body)


def released_order(d, quantity="100", allow_shortage=False):
    order = new_order(d, quantity)
    assert order.status_code == 201, order.text
    order = order.json()
    response = d["http"]["leo"].post(
        f"{FA}/{order['id']}/release",
        json={"version": order["version"], "allow_shortage": allow_shortage},
    )
    assert response.status_code == 200, response.text
    return response.json()


def comp(order, number):
    return next(c for c in order["components"] if c["item_number"] == number)


def consumptions(http, order, quantity):
    """Verbrauch wie vorgeschlagen (aus den Reservierungen)."""
    proposal = http.get(f"{FA}/{order['id']}/report-proposal", params={"quantity": quantity})
    assert proposal.status_code == 200, proposal.text
    return [
        {
            "component_id": entry["component_id"],
            "bin_id": row["bin_id"],
            "batch_id": row["batch_id"],
            "quantity": row["quantity"],
        }
        for entry in proposal.json()
        for row in entry["rows"]
    ]


def report(http, order, quantity, rows=None, **extra):
    body = {
        "version": order["version"],
        "quantity": str(quantity),
        "bin_id": extra.pop("bin_id", None) or order["target_bin_id"],
        "consumptions": rows if rows is not None else consumptions(http, order, quantity),
        **extra,
    }
    return http.post(f"{FA}/{order['id']}/reports", json=body)


def stock_row(http, item):
    return http.get(f"{API}/stock", params={"q": item["item_number"]}).json()["rows"][0]


# ============================================================ Anlage, Snapshot, Status


def test_auftrag_mit_stuecklisten_snapshot(fertigung):
    d = fertigung
    leo = d["http"]["leo"]
    created = new_order(d, "100", priority=1, due_date="2026-12-31", note="Weihnachtsröstung")
    assert created.status_code == 201, created.text
    order = created.json()
    assert order["order_number"].startswith("FA-") and order["order_number"].endswith("-00001")
    assert (order["status"], order["status_label"], order["priority"]) == ("draft", "Entwurf", 1)
    assert order["bom_version"] == 1 and order["lot_managed"] is True
    raw = comp(order, d["raw"]["item_number"])
    assert (raw["per_unit"], raw["planned_quantity"], raw["lot_managed"]) == ("1.2", "120", True)
    assert comp(order, "BEUTEL-250")["planned_quantity"] == "100"
    # Menge ändern rechnet die Materialliste nach (nur Entwurf/geplant)
    changed = leo.put(
        f"{FA}/{order['id']}",
        json={"version": order["version"], "quantity": "50", "target_bin_id": d["target"]},
    )
    assert changed.status_code == 200, changed.text
    assert comp(changed.json(), d["raw"]["item_number"])["planned_quantity"] == "60"
    # alte Version → Konflikt
    stale = leo.put(
        f"{FA}/{order['id']}",
        json={"version": order["version"], "quantity": "70", "target_bin_id": d["target"]},
    )
    assert stale.status_code == 409
    # Snapshot: eine neue Stücklistenversion ändert den Auftrag nicht
    copy = leo.post(f"{API}/boms/{d['bom']['id']}/copy")
    assert copy.status_code == 201, copy.text
    again = leo.get(f"{FA}/{order['id']}").json()
    assert again["bom_version"] == 1 and len(again["components"]) == 2
    planned = leo.post(f"{FA}/{order['id']}/plan", json={"version": again["version"]})
    assert planned.status_code == 200 and planned.json()["status"] == "planned"
    listed = leo.get(FA, params={"status": "open"}).json()
    assert listed["total"] == 1 and listed["orders"][0]["status_label"] == "Geplant"
    assert leo.get(FA, params={"status": "done"}).json()["total"] == 0
    assert leo.get(FA, params={"q": "RK-100"}).json()["total"] == 1


def test_anlage_abgewiesen(fertigung):
    d = fertigung
    h = d["http"]
    purchased = h["leo"].post(FA, json={"item_id": d["raw"]["id"], "quantity": "1"})
    assert purchased.status_code == 422 and "Fertigungs- und Halbfertigteile" in purchased.text
    assert new_order(d, "0").status_code == 422
    assert new_order(d, "1", due_date="2026-01-01", start_date="2026-02-01").status_code == 422
    # Default deny: Lager darf nicht anlegen, Revision nicht, Doku-Rolle sieht nichts
    assert new_order(d, "1", http=h["lisa"]).status_code == 403
    assert new_order(d, "1", http=h["rita"]).status_code == 403
    assert h["anna"].get(FA).status_code == 403
    assert h["rita"].get(FA).status_code == 200
    # ohne freigegebene Stückliste
    other = (
        h["leo"]
        .post(
            f"{API}/items",
            json={
                "item_number": "RK-200",
                "name1": "Ohne Stückliste",
                "item_type": "semi_finished",
                "unit_id": d["head"]["unit_id"],
            },
        )
        .json()
    )
    missing = h["leo"].post(FA, json={"item_id": other["id"], "quantity": "1"})
    assert missing.status_code == 422 and "keine freigegebene Stückliste" in missing.text


# ============================================================ Freigabe und Reservierung


def test_freigabe_reserviert_nach_fifo(fertigung):
    d = fertigung
    h, b, r = d["http"], d["bins"], d["reasons"]
    b1, b2 = d["raw_batches"]
    order = new_order(d, "100").json()
    # Lager darf nicht freigeben
    refused = h["lisa"].post(f"{FA}/{order['id']}/release", json={"version": order["version"]})
    assert refused.status_code == 403
    order = released_order(d, "100")
    raw = comp(order, d["raw"]["item_number"])
    rows = [(x["batch_id"], x["bin"], x["quantity"]) for x in raw["reservations"]]
    assert rows == [(b1, "A-01", "100"), (b2, "STANDARD", "20")]  # FIFO: ältere zuerst
    assert comp(order, "BEUTEL-250")["reserved"] == "100" and order["shortages"] == []
    # reserviert = nicht frei (PROD-004) – der physische Bestand bleibt
    stock = stock_row(h["leo"], d["raw"])
    assert (stock["total"], stock["available"]) == ("150", "30")
    places = h["lisa"].get(f"{API}/stock/items/{d['raw']['id']}").json()
    assert {(p["bin"], p["reserved"]) for p in places} == {("A-01", "100"), ("STANDARD", "20")}
    # Auslagern und Umlagern dürfen reservierte Mengen nicht wegnehmen (Nr. 56 (6))
    too_much = book(
        h["lisa"],
        "issue",
        d["raw"],
        b["ROH/STANDARD"],
        31,
        reason_id=str(r["Verbrauch"]),
        batch_id=b2,
    )
    assert too_much.status_code == 409 and "reserviert" in too_much.json()["detail"]
    moved = book(
        h["lisa"],
        "transfer",
        d["raw"],
        b["ROH/A-01"],
        1,
        to_bin_id=b["PROD/STANDARD"],
        batch_id=b1,
    )
    assert moved.status_code == 409
    ok = book(
        h["lisa"],
        "issue",
        d["raw"],
        b["ROH/STANDARD"],
        30,
        reason_id=str(r["Verbrauch"]),
        batch_id=b2,
    )
    assert ok.status_code == 201, ok.text
    # Zweiter Auftrag: nichts mehr frei → Freigabe nur ausdrücklich (PROD-003)
    second = new_order(d, "10").json()
    blocked = h["leo"].post(f"{FA}/{second['id']}/release", json={"version": second["version"]})
    assert blocked.status_code == 409
    detail = blocked.json()["detail"]
    assert detail["shortages"][0]["missing"] == "12" and "Fehlmenge" in detail["message"]
    assert h["leo"].get(f"{FA}/{second['id']}").json()["status"] == "draft"
    forced = h["leo"].post(
        f"{FA}/{second['id']}/release",
        json={"version": second["version"], "allow_shortage": True},
    )
    assert forced.status_code == 200 and forced.json()["status"] == "released"
    assert comp(forced.json(), d["raw"]["item_number"])["reserved"] == "0"
    # Abgang über Bedarf: Einkaufsteil bekommt einen Bestellvorschlag (Bestand − Reservierung)
    assert stock_row(h["leo"], d["raw"])["available"] == "0"


def test_reservierung_aendern_und_neu_vorschlagen(fertigung):
    d = fertigung
    h = d["http"]
    b1, b2 = d["raw_batches"]
    order = released_order(d, "50")  # 60 kg aus Charge 1
    raw = comp(order, d["raw"]["item_number"])
    places = h["leo"].get(f"{FA}/{order['id']}/components/{raw['id']}/places").json()
    assert [(p["batch_id"], p["free"]) for p in places] == [(b1, "40"), (b2, "50")]
    # Charge wechseln: 60 kg aus Charge 2 geht nicht (nur 50 frei), 50 + 10 geht
    path = f"{FA}/{order['id']}/components/{raw['id']}/reservations"
    one = [{"bin_id": d["bins"]["ROH/STANDARD"], "batch_id": b2, "quantity": "60"}]
    refused = h["leo"].put(path, json={"version": order["version"], "rows": one})
    assert refused.status_code == 409 and "frei" in refused.json()["detail"]
    rows = [
        {"bin_id": d["bins"]["ROH/STANDARD"], "batch_id": b2, "quantity": "50"},
        {"bin_id": d["bins"]["ROH/A-01"], "batch_id": b1, "quantity": "10"},
    ]
    changed = h["leo"].put(path, json={"version": order["version"], "rows": rows})
    assert changed.status_code == 200, changed.text
    raw = comp(changed.json(), d["raw"]["item_number"])
    assert {(x["batch_id"], x["quantity"]) for x in raw["reservations"]} == {
        (b2, "50"),
        (b1, "10"),
    }
    # ohne Charge geht bei chargenpflichtigen Artikeln nicht; Lager darf nicht ändern
    no_batch = [{"bin_id": d["bins"]["ROH/A-01"], "quantity": "1"}]
    current = changed.json()["version"]
    assert h["leo"].put(path, json={"version": current, "rows": no_batch}).status_code == 422
    assert h["lisa"].put(path, json={"version": current, "rows": rows}).status_code == 403
    again = h["leo"].post(f"{FA}/{order['id']}/reserve", json={"version": current})
    assert again.status_code == 200
    raw = comp(again.json(), d["raw"]["item_number"])
    assert [(x["batch_id"], x["quantity"]) for x in raw["reservations"]] == [(b1, "60")]


# ============================================================ Rückmeldung, Genealogie


def test_abnahme_3_4_8_rueckmeldung_teilentnahme_und_mehrere_chargen(fertigung, db):
    """Teilentnahme einer Rohkaffeecharge (3), mehrere Rohkaffeechargen in einem Auftrag (4),
    korrekte Restmengen (8) und Mengenbilanz (17 allgemein)."""
    d = fertigung
    h = d["http"]
    lisa = h["lisa"]
    b1, b2 = d["raw_batches"]
    order = released_order(d, "100")  # reserviert 100 kg Charge 1 + 20 kg Charge 2
    started = lisa.post(f"{FA}/{order['id']}/start", json={"version": order["version"]})
    assert started.status_code == 200 and started.json()["status"] == "in_progress"
    order = started.json()

    # 1. Rückmeldung: 50 kg Röstkaffee aus 60 kg Rohkaffee (Charge 1) und 50 Beuteln
    rows = consumptions(lisa, order, "50")
    assert {(r["batch_id"], r["quantity"]) for r in rows if r["batch_id"]} == {(b1, "60")}
    first = report(lisa, order, "50", rows=rows, idempotency_key="rm-1")
    assert first.status_code == 201, first.text
    order = first.json()
    assert (order["status"], order["produced_quantity"]) == ("partial", "50")
    out1 = order["reports"][0]
    assert out1["batch_number"] == f"FE-{DAY}-0001"  # Chargenart nach Artikelart (Halbfertig)
    assert {c["quantity"] for c in out1["consumptions"]} == {"60", "50"}
    # Abnahme 3/8: Charge 1 hat noch 40 kg, davon 40 reserviert
    raw1 = batch(lisa, b1)
    assert raw1["stock"] == "40"
    assert comp(order, d["raw"]["item_number"])["consumed_quantity"] == "60"
    assert {
        (x["batch_id"], x["quantity"]) for x in comp(order, d["raw"]["item_number"])["reservations"]
    } == {(b1, "40"), (b2, "20")}
    # Wiederholung mit demselben Schlüssel bucht nicht doppelt (PROD-008/009)
    again = report(
        lisa, {**order, "version": order["version"] - 1}, "50", rows=rows, idempotency_key="rm-1"
    )
    assert again.status_code == 200 and len(again.json()["reports"]) == 1

    # 2. Rückmeldung: 50 kg aus 40 kg Charge 1 + 20 kg Charge 2, Auftrag abschließen
    second = report(lisa, order, "50", finish=True)
    assert second.status_code == 201, second.text
    order = second.json()
    assert (order["status"], order["produced_quantity"]) == ("completed", "100")
    out2 = order["reports"][1]
    assert out2["batch_number"] == f"FE-{DAY}-0002"
    used = {(c["batch_number"], c["quantity"]) for c in out2["consumptions"] if c["batch_number"]}
    assert len(used) == 2  # Abnahme 4: zwei Rohkaffeechargen in einer Rückmeldung
    # Restmengen (8): Charge 1 leer, Charge 2 hat 30 kg und keine Reservierung mehr
    assert batch(lisa, b1)["stock"] == "0" and batch(lisa, b2)["stock"] == "30"
    assert db.execute(select(ErpProductionReservation)).first() is None
    # Mengenbilanz: Verbrauch = Soll für die Gutmenge
    raw = comp(order, d["raw"]["item_number"])
    assert (raw["consumed_quantity"], raw["target_for_produced"], raw["difference"]) == (
        "120",
        "120",
        "0",
    )
    assert order["closing"]["open_components"] == []
    # Genealogie (CH-GEN-001/002): Charge 1 → beide Röstchargen, Röstcharge 2 ← zwei Chargen
    raw1 = batch(lisa, b1)
    assert [(c["batch_number"], c["quantity"], c["unit"]) for c in raw1["children"]] == [
        (f"FE-{DAY}-0001", "60", "kg"),
        (f"FE-{DAY}-0002", "40", "kg"),
    ]
    roast2 = batch(lisa, out2["batch_id"])
    assert {(p["batch_id"], p["quantity"]) for p in roast2["parents"]} == {(b1, "40"), (b2, "20")}
    assert roast2["parents"][0]["order_number"] == order["order_number"]
    assert roast2["stock"] == "50" and roast2["produced_on"] is not None
    assert roast2["movements"][0]["type_label"] == "Fertigung"
    # Zyklen sind ausgeschlossen (CH-GEN-004)
    with pytest.raises(P.ProductionError):
        P.check_no_cycle(db, uuid.UUID(out2["batch_id"]), uuid.UUID(b1))
    # keine Inhalte im Audit (SEC-003): nur Nummern und Mengen
    details = [
        e.details
        for e in db.execute(
            select(AuditEvent).where(AuditEvent.action.like("erp.production%"))
        ).scalars()
    ]
    assert details and all("note" not in x for x in details)


def test_rueckmeldung_abgewiesen(fertigung):
    d = fertigung
    h = d["http"]
    lisa = h["lisa"]
    b1, b2 = d["raw_batches"]
    order = new_order(d, "10").json()
    # Entwurf: noch nicht zurückmeldbar
    assert report(lisa, order, "1", rows=[]).status_code == 409
    order = released_order(d, "10")
    rows = consumptions(lisa, order, "10")
    # Verbrauch für eine Komponente fehlt
    without_bag = [r for r in rows if r["batch_id"]]
    missing = report(lisa, order, "10", rows=without_bag)
    assert missing.status_code == 422 and "BEUTEL-250" in missing.json()["detail"]
    # Überproduktion nur mit „verwalten“ (PROD-006)
    over = report(lisa, order, "11")
    assert over.status_code == 403 and "Sollmenge" in over.json()["detail"]
    # Revision darf nicht zurückmelden; fremdes Lager ist nicht sichtbar
    assert report(h["rita"], order, "1").status_code == 403
    foreign = report(lisa, order, "1", bin_id=d["bins"]["FW/STANDARD"])
    assert foreign.status_code == 404
    # Zukunftsdatum, nichts zu buchen
    assert report(lisa, order, "1", booking_date="2099-01-01").status_code == 422
    assert report(lisa, order, "0", rows=[]).status_code == 422
    # Leitung darf überproduzieren
    ok = report(h["leo"], order, "11")
    assert ok.status_code == 201, ok.text


def test_abnahme_13_gesperrte_charge_wird_nicht_verarbeitet(fertigung):
    d = fertigung
    h = d["http"]
    leo, lisa = h["leo"], h["lisa"]
    b1, b2 = d["raw_batches"]
    order = released_order(d, "10")  # 12 kg aus Charge 1
    blocked = leo.post(
        f"{API}/batches/{b1}/status", json={"status": "blocked", "reason": "Schimmelverdacht"}
    )
    assert blocked.status_code == 200, blocked.text
    refused = report(lisa, order, "10")
    assert refused.status_code == 409 and "gesperrt" in refused.json()["detail"]
    raw = comp(order, d["raw"]["item_number"])
    # Kandidaten enthalten die gesperrte Charge nicht; reservieren lässt sie sich nicht
    places = leo.get(f"{FA}/{order['id']}/components/{raw['id']}/places").json()
    assert [p["batch_id"] for p in places] == [b2]
    path = f"{FA}/{order['id']}/components/{raw['id']}/reservations"
    rows = [{"bin_id": d["bins"]["ROH/A-01"], "batch_id": b1, "quantity": "12"}]
    assert leo.put(path, json={"version": order["version"], "rows": rows}).status_code == 409
    # Umreservieren auf Charge 2 und zurückmelden
    moved = leo.post(f"{FA}/{order['id']}/reserve", json={"version": order["version"]})
    assert moved.status_code == 200
    raw = comp(moved.json(), d["raw"]["item_number"])
    assert [x["batch_id"] for x in raw["reservations"]] == [b2]
    assert report(lisa, moved.json(), "10").status_code == 201


def test_rueckmeldung_stornieren(fertigung, db):
    d = fertigung
    h = d["http"]
    leo, lisa = h["leo"], h["lisa"]
    b1, _ = d["raw_batches"]
    order = released_order(d, "20")
    order = report(lisa, order, "10").json()
    entry = order["reports"][0]
    # nicht im Journal stornieren
    movement = leo.get(f"{API}/stock/movements", params={"q": entry["doc_number"]}).json()
    mid = next(m["id"] for m in movement["movements"] if m["doc_number"] == entry["doc_number"])
    journal = leo.post(f"{API}/stock/movements/{mid}/reverse")
    assert journal.status_code == 409 and "Fertigungsauftrag" in journal.json()["detail"]
    # fremde Rückmeldung: Lager-Kollege darf nicht, Leitung darf
    path = f"{FA}/{order['id']}/reports/{entry['id']}/reverse"
    assert h["lars"].post(path, json={"version": order["version"]}).status_code == 403
    assert entry["can_reverse"] is True
    reversed_ = lisa.post(path, json={"version": order["version"]})
    assert reversed_.status_code == 200, reversed_.text
    order = reversed_.json()
    assert order["reports"][0]["reversed"] is True and order["reports"][0]["reversal_doc"]
    assert (order["produced_quantity"], order["status"]) == ("0", "in_progress")
    raw = comp(order, d["raw"]["item_number"])
    assert (raw["consumed_quantity"], raw["reserved"]) == ("0", "24")
    assert batch(lisa, b1)["stock"] == "100"
    assert batch(lisa, entry["batch_id"])["stock"] == "0"
    links = db.execute(select(ErpBatchLink)).scalars().all()
    assert links and all(link.reversed for link in links)
    assert batch(lisa, b1)["children"][0]["reversed"] is True
    twice = lisa.post(path, json={"version": order["version"]})
    assert twice.status_code == 409
    # verbrauchte Fertigware: Storno nicht möglich
    order = report(lisa, order, "5").json()
    out = order["reports"][1]
    taken = book(
        lisa,
        "issue",
        d["head"],
        d["target"],
        5,
        reason_id=str(d["reasons"]["Verbrauch"]),
        batch_id=out["batch_id"],
    )
    assert taken.status_code == 201, taken.text
    refused = lisa.post(
        f"{FA}/{order['id']}/reports/{out['id']}/reverse", json={"version": order["version"]}
    )
    assert refused.status_code == 409 and "verbraucht" in refused.json()["detail"]


def test_abschliessen_und_stornieren(fertigung):
    d = fertigung
    h = d["http"]
    leo, lisa = h["leo"], h["lisa"]
    order = released_order(d, "20")
    order = report(lisa, order, "10").json()
    # Stornieren mit gebuchter Rückmeldung geht nicht
    refused = leo.post(
        f"{FA}/{order['id']}/cancel", json={"version": order["version"], "reason": "x"}
    )
    assert refused.status_code == 409
    # Abschließen hebt Reservierungen auf und weist Minderverbrauch aus (PROD-007)
    assert (
        lisa.post(f"{FA}/{order['id']}/complete", json={"version": order["version"]}).status_code
        == 403
    )
    done = leo.post(f"{FA}/{order['id']}/complete", json={"version": order["version"]})
    assert done.status_code == 200, done.text
    closing = done.json()["closing"]
    assert closing["released_reservations"] == "22"  # 12 kg Rohkaffee + 10 Beutel
    assert stock_row(leo, d["raw"])["available"] == "138"
    after = done.json()
    assert report(lisa, after, "1").status_code == 409
    # Entwurf stornieren: Grund Pflicht
    draft = new_order(d, "5").json()
    no_reason = leo.post(
        f"{FA}/{draft['id']}/cancel", json={"version": draft["version"], "reason": " "}
    )
    assert no_reason.status_code == 422
    cancelled = leo.post(
        f"{FA}/{draft['id']}/cancel",
        json={"version": draft["version"], "reason": "doppelt angelegt"},
    )
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["cancel_reason"] == "doppelt angelegt"
    # freigegebener Auftrag: Stornieren hebt Reservierungen auf
    third = released_order(d, "5")
    assert stock_row(leo, d["raw"])["available"] == "132"
    gone = leo.post(
        f"{FA}/{third['id']}/cancel", json={"version": third["version"], "reason": "entfällt"}
    )
    assert gone.status_code == 200
    assert stock_row(leo, d["raw"])["available"] == "138"
    # Ändern nach Freigabe geht nicht
    fourth = released_order(d, "5")
    edit = leo.put(
        f"{FA}/{fourth['id']}",
        json={"version": fourth["version"], "quantity": "6", "target_bin_id": d["target"]},
    )
    assert edit.status_code == 409


@pytest.mark.skipif(not IS_POSTGRES, reason="echte Nebenläufigkeit nur mit PostgreSQL")
def test_gleichzeitige_freigaben_reservieren_nicht_doppelt(fertigung):
    """PROD-009: zwei Freigaben gleichzeitig – zusammen nie mehr reserviert als vorhanden."""
    d = fertigung
    leo = d["http"]["leo"]
    orders = [new_order(d, "100").json() for _ in range(2)]
    results = []
    barrier = threading.Barrier(2)

    def go(order):
        barrier.wait()
        results.append(
            leo.post(
                f"{FA}/{order['id']}/release",
                json={"version": order["version"], "allow_shortage": True},
            ).json()
        )

    threads = [threading.Thread(target=go, args=(o,)) for o in orders]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    reserved = sum(
        float(comp(r, d["raw"]["item_number"])["reserved"]) for r in results if "components" in r
    )
    assert reserved <= 150
