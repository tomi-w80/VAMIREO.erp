# ruff: noqa: F811 – Fixtures werden aus anderen Testmodulen übernommen
"""VAMIREO.erp 0.36.1: Retouren gegen gebuchte Lieferscheine (Nr. 60 L6, r1–r3).

Retoure je Entnahme (Platz, Charge) ins Sperrlager, „Ersatz liefern“ öffnet die Menge im Auftrag
wieder, Prüfung mit Freigabe oder Ausschuss, Storno nur ungeprüft; Rechte und Lagersichtbarkeit.
Chargenverwaltung Abnahmekriterium 15 (Retouren), CH-LAG-001. Nur synthetische Daten.
"""

import threading
import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.erp import planning as PL
from app.erp.models import ErpItem, ErpStockBalance, ErpUnit
from app.models import AuditEvent
from tests.conftest import IS_POSTGRES
from tests.test_erp_angebote import SALES, TODAY, verkauf  # noqa: F401
from tests.test_erp_buchungen import API, lager  # noqa: F401
from tests.test_erp_lieferschein import (
    DL,
    from_order,
    lieferung,  # noqa: F401
    order_detail,
    post,
    put,
    suggest,
)

RT = f"{API}/returns"
REASON = "Beim Kunden beschädigt angekommen"


@pytest.fixture
def retoure(lieferung):
    """Gebuchter Lieferschein über den ganzen Auftrag: A 10 (frühe Charge 4, späte 6), B 3.
    Zusätzlich ein Ausschusslager AUS; die Auftragsbearbeitung (sven) sieht das Sperrlager."""
    h = lieferung["http"]
    erik = h["erik"]
    site = erik.get(f"{API}/sites").json()[0]
    scrap = erik.post(
        f"{API}/warehouses",
        json={"site_id": site["id"], "code": "AUS", "name": "Ausschuss", "kind": "scrap"},
    )
    assert scrap.status_code == 201, scrap.text
    warehouses = {w["code"]: w for w in erik.get(f"{API}/warehouses").json()}
    users = {u["username"]: u["user_id"] for u in erik.get(f"{API}/assignments").json()}
    erik.put(
        f"{API}/assignments/{users['sven']}",
        json={"warehouse_ids": [warehouses["SPERR"]["id"]]},
    )
    note = suggest(h["lisa"], from_order(h["sven"], lieferung["order"]))
    posted = post(h["lisa"], note)
    assert posted.status_code == 200, posted.text
    note = posted.json()
    picks = {
        (line["item_number"], p["batch_id"]): p["id"]
        for line in note["lines"]
        for p in line["picks"]
    }
    b = lieferung["batches"]
    return {
        **lieferung,
        "note": note,
        "warehouses": warehouses,
        "users": users,
        "pick_frueh": picks[("300010", b["frueh"])],
        "pick_spaet": picks[("300010", b["spaet"])],
        "pick_b": picks[("500010", None)],
        "sperr": lieferung["bins"]["SPERR/STANDARD"],
        "aus": warehouses["AUS"]["bins"][0]["id"],
    }


def options(http, note):
    return http.get(f"{DL}/{note['id']}/return-options")


def create(http, note, lines, replacement=False, bin_id=None, d=None, **extra):
    payload = {
        "version": note["version"],
        "return_date": str(TODAY),
        "reason": REASON,
        "replacement": replacement,
        "bin_id": bin_id or d["sperr"],
        "lines": [{"pick_id": pick, "quantity": str(q)} for pick, q in lines],
        **extra,
    }
    return http.post(f"{DL}/{note['id']}/returns", json=payload)


def check(http, ret, line, decision, quantity, bin_id):
    return http.post(
        f"{RT}/{ret['id']}/checks",
        json={
            "version": ret["version"],
            "line_id": line["id"],
            "decision": decision,
            "quantity": str(quantity),
            "bin_id": bin_id,
        },
    )


def stock_on(db, bin_id, item_id=None):
    db.expire_all()
    stmt = select(func.coalesce(func.sum(ErpStockBalance.quantity), 0)).where(
        ErpStockBalance.bin_id == uuid.UUID(str(bin_id))
    )
    if item_id:
        stmt = stmt.where(ErpStockBalance.item_id == uuid.UUID(str(item_id)))
    return Decimal(db.execute(stmt).scalar_one())


def item_lines(http, order):
    return [x for x in order_detail(http, order)["lines"] if x["kind"] == "item"]


def demand(db):
    db.expire_all()
    needs: dict = {}
    items = {i.id: i for i in db.execute(select(ErpItem)).scalars()}
    units = {u.id: u for u in db.execute(select(ErpUnit)).scalars()}
    PL._sales(db, needs, items, units)  # noqa: SLF001
    return {str(k): v["quantity"] for k, v in needs.items()}


# ============================================================ Ersatz liefern, Prüfung


def test_retoure_mit_ersatz_pruefung_freigabe_und_ausschuss(retoure, db):
    h, d = retoure["http"], retoure
    sven, leo, lisa = h["sven"], h["leo"], h["lisa"]
    note, order = d["note"], d["order"]
    a_id, b_id = d["a"]["id"], d["b"]["id"]
    assert demand(db) == {}
    # Auswahl: je Entnahme die gelieferte Menge; Sperrlager der Person
    got = options(sven, note)
    assert got.status_code == 200, got.text
    opts = {o["pick_id"]: o for o in got.json()["options"]}
    assert opts[d["pick_frueh"]]["returnable"] == "4" and opts[d["pick_b"]]["returnable"] == "3"
    assert opts[d["pick_frueh"]]["batch_number"].startswith("VP-")
    assert [b["bin_id"] for b in got.json()["bins"]] == [d["sperr"]]
    assert got.json()["can_replace"] is True

    created = create(sven, note, [(d["pick_frueh"], 2), (d["pick_b"], 1)], True, d=d)
    assert created.status_code == 201, created.text
    ret = created.json()
    assert ret["return_number"] == f"RT-{TODAY.year}-00001"
    assert (ret["status"], ret["status_label"]) == ("open", "In Prüfung")
    assert ret["delivery_number"] == note["delivery_number"] and ret["replacement"] is True
    assert ret["warehouse"].startswith("SPERR") and ret["movement_doc"].startswith("LB-")
    assert [(x["item_number"], x["quantity"]) for x in ret["lines"]] == [
        ("300010", "2"),
        ("500010", "1"),
    ]
    # Bestand im Sperrlager – nicht verfügbar
    assert stock_on(db, d["sperr"], a_id) == 2 and stock_on(db, d["sperr"], b_id) == 1
    # Auftrag: zurückgegeben, mit Ersatz wieder offen → Bedarf
    rows = item_lines(sven, order)
    assert [(x["delivered"], x["returned"], x["replaced"], x["open_quantity"]) for x in rows] == [
        ("10", "2", "2", "2"),
        ("3", "1", "1", "1"),
    ]
    detail = order_detail(sven, order)
    assert detail["status"] == "partial"
    assert [r["return_number"] for r in detail["returns"]] == [ret["return_number"]]
    assert demand(db) == {a_id: Decimal(2), b_id: Decimal(1)}
    # Lieferschein zeigt die Retoure; Storno des Lieferscheins ist gesperrt
    shown = sven.get(f"{DL}/{note['id']}").json()
    assert [r["return_number"] for r in shown["returns"]] == [ret["return_number"]]
    assert shown["can_cancel"] is False and shown["can_return"] is True
    blocked = sven.post(f"{DL}/{note['id']}/cancel", json={"reason": "Irrtum beim Buchen"})
    assert blocked.status_code == 409 and "Retoure" in blocked.json()["detail"]
    # Journal: Buchungsart Retoure, nicht einzeln stornierbar
    journal = leo.get(f"{API}/stock/movements", params={"movement_type": "return"}).json()
    entry = next(m for m in journal["movements"] if m["doc_number"] == ret["movement_doc"])
    assert entry["type_label"] == "Retoure" and entry["reference"] == ret["return_number"]
    assert entry["can_reverse"] is False
    # mehr als geliefert lässt sich nicht zurückgeben
    note = sven.get(f"{DL}/{note['id']}").json()
    too_much = create(sven, note, [(d["pick_frueh"], 3)], d=d)
    assert too_much.status_code == 422 and "höchstens 2" in too_much.json()["detail"]

    # Prüfen: nur mit dem Recht; Vorschlag = ursprünglicher Platz
    assert check(sven, ret, ret["lines"][0], "release", 1, d["roh"]).status_code == 403
    assert check(lisa, ret, ret["lines"][0], "release", 1, d["roh"]).status_code == 403
    ret = leo.get(f"{RT}/{ret['id']}").json()
    assert ret["can_check"] is True and ret["lines"][0]["suggested_bin_id"] == d["roh"]
    assert {b["bin_id"] for b in ret["scrap_bins"]} == {d["aus"]}
    assert d["sperr"] not in {b["bin_id"] for b in ret["release_bins"]}
    # falsches Ziel: Freigabe ins Sperrlager, Ausschuss auf einen normalen Platz, zu viel
    line_a, line_b = ret["lines"]
    assert check(leo, ret, line_a, "release", 1, d["sperr"]).status_code == 422
    assert check(leo, ret, line_a, "scrap", 1, d["roh"]).status_code == 422
    assert check(leo, ret, line_a, "release", 3, d["roh"]).status_code == 422
    # Teilmengen: 1 frei, 1 Ausschuss
    done = check(leo, ret, line_a, "release", 1, d["roh"])
    assert done.status_code == 200, done.text
    ret = done.json()
    assert ret["status"] == "open" and ret["lines"][0]["open_quantity"] == "1"
    ret = check(leo, ret, ret["lines"][0], "scrap", 1, d["aus"]).json()
    assert [c["decision_label"] for c in ret["lines"][0]["checks"]] == ["Freigabe", "Ausschuss"]
    # Versionsschutz
    stale = {**ret, "version": ret["version"] - 1}
    assert check(leo, stale, ret["lines"][1], "release", 1, d["roh"]).status_code == 409
    ret = check(leo, ret, ret["lines"][1], "release", 1, d["roh"]).json()
    assert (ret["status"], ret["status_label"]) == ("checked", "Geprüft")
    assert ret["can_check"] is False and ret["can_cancel"] is False
    assert stock_on(db, d["sperr"]) == 0
    assert stock_on(db, d["aus"], a_id) == 1
    # Chargenbestand: freigegebene Ware wieder auf ROH, mit derselben Charge
    batch = leo.get(f"{API}/batches/{d['batches']['frueh']}").json()
    assert batch["batch_number"] == ret["lines"][0]["batch_number"]
    # geprüft: weder weiter prüfen noch stornieren
    assert check(leo, ret, ret["lines"][1], "release", 1, d["roh"]).status_code == 409
    cancel = sven.post(
        f"{RT}/{ret['id']}/cancel", json={"version": ret["version"], "reason": "x y z"}
    )
    assert cancel.status_code == 409
    # Ersatz liefern: ein neuer Lieferschein über die wieder offenen Mengen
    second = from_order(sven, order)
    assert [(x["item_number"], x["quantity"]) for x in second["lines"]] == [
        ("300010", "2"),
        ("500010", "1"),
    ]
    assert post(lisa, suggest(lisa, second)).status_code == 200
    assert order_detail(sven, order)["status"] == "delivered"
    assert demand(db) == {}
    # Audit ohne Inhalte (SEC-003): kein Rücksendegrund
    events = db.execute(select(AuditEvent).where(AuditEvent.action.like("erp.return.%"))).scalars()
    actions = []
    for event in events:
        actions.append(event.action)
        assert REASON not in str(event.details)
    assert {"erp.return.created", "erp.return.checked"} <= set(actions)


# ============================================================ Ohne Ersatz, Storno


def test_retoure_ohne_ersatz_und_storno(retoure, db):
    h, d = retoure["http"], retoure
    sven, lisa = h["sven"], h["lisa"]
    note, order = d["note"], d["order"]
    ret = create(lisa, note, [(d["pick_spaet"], 3)], d=d).json()
    assert ret["replacement"] is False
    # ohne Ersatz bleibt die Menge geliefert – kein neuer Bedarf
    rows = item_lines(sven, order)
    assert (rows[0]["returned"], rows[0]["replaced"], rows[0]["open_quantity"]) == ("3", "0", "0")
    assert order_detail(sven, order)["status"] == "delivered"
    assert demand(db) == {}
    assert stock_on(db, d["sperr"]) == 3
    # Storno nur mit Begründung und aktueller Version; danach Bestand wieder weg
    url = f"{RT}/{ret['id']}/cancel"
    assert lisa.post(url, json={"version": ret["version"], "reason": ""}).status_code == 422
    stale = lisa.post(url, json={"version": ret["version"] + 1, "reason": "Falsch erfasst"})
    assert stale.status_code == 409
    done = lisa.post(url, json={"version": ret["version"], "reason": "Falsch erfasst"})
    assert done.status_code == 200, done.text
    ret = done.json()
    assert ret["status"] == "cancelled" and ret["reversal_doc"].startswith("LB-")
    assert ret["cancel_reason"] == "Falsch erfasst" and ret["lines"][0]["open_quantity"] == "0"
    assert stock_on(db, d["sperr"]) == 0
    assert (
        lisa.post(url, json={"version": ret["version"], "reason": "noch einmal"}).status_code == 409
    )
    # stornierte Retoure zählt nicht: wieder alles rückgabefähig, Lieferschein stornierbar
    opts = {o["pick_id"]: o for o in options(sven, note).json()["options"]}
    assert opts[d["pick_spaet"]]["returnable"] == "6"
    assert sven.get(f"{DL}/{note['id']}").json()["can_cancel"] is True
    rows = item_lines(sven, order)
    assert rows[0]["returned"] == "0"


def test_storno_nach_ersatzlieferung_gesperrt(retoure):
    h, d = retoure["http"], retoure
    sven, lisa = h["sven"], h["lisa"]
    ret = create(sven, d["note"], [(d["pick_frueh"], 2)], True, d=d).json()
    second = from_order(sven, d["order"])
    assert post(lisa, suggest(lisa, second)).status_code == 200
    refused = sven.post(
        f"{RT}/{ret['id']}/cancel", json={"version": ret["version"], "reason": "Falsch erfasst"}
    )
    assert refused.status_code == 409 and "Ersatz" in refused.json()["detail"]


# ============================================================ Prüfungen beim Erfassen


def test_pruefungen_beim_erfassen(retoure, db):
    h, d = retoure["http"], retoure
    sven, erik = h["sven"], h["erik"]
    note = d["note"]
    # nur gebuchte Lieferscheine
    draft = sven.post(f"{DL}", json={"partner_id": d["k"]["id"]}).json()
    assert options(sven, draft).status_code == 409
    assert create(sven, draft, [(d["pick_b"], 1)], d=d).status_code == 409
    # Datum: nicht in der Zukunft
    future = create(sven, note, [(d["pick_b"], 1)], d=d, return_date=str(TODAY + timedelta(days=1)))
    assert future.status_code == 422
    # Ziel muss ein Sperrlager sein, das die Person sieht
    assert create(sven, note, [(d["pick_b"], 1)], bin_id=d["roh"], d=d).status_code == 422
    erik.put(f"{API}/assignments/{d['users']['sven']}", json={"warehouse_ids": []})
    hidden = create(sven, note, [(d["pick_b"], 1)], d=d)
    assert hidden.status_code == 422 and "Sperrlager" in hidden.json()["detail"]
    assert options(sven, note).json()["bins"] == []
    erik.put(
        f"{API}/assignments/{d['users']['sven']}",
        json={"warehouse_ids": [d["warehouses"]["SPERR"]["id"]]},
    )
    # Pflichtgrund, Menge > 0, jede Entnahme nur einmal, keine fremde Entnahme
    assert create(sven, note, [(d["pick_b"], 1)], d=d, reason="").status_code == 422
    assert create(sven, note, [(d["pick_b"], 0)], d=d).status_code == 422
    twice = create(sven, note, [(d["pick_b"], 1), (d["pick_b"], 1)], d=d)
    assert twice.status_code == 422
    foreign = create(sven, note, [(d["note"]["lines"][0]["id"], 1)], d=d)
    assert foreign.status_code == 422
    # Versionsschutz des Lieferscheins
    assert (
        create(sven, {**note, "version": note["version"] - 1}, [(d["pick_b"], 1)], d=d).status_code
        == 409
    )
    # ohne Auftrag kein „Ersatz liefern“
    free = sven.post(f"{DL}", json={"partner_id": d["k"]["id"]}).json()
    free = put(
        sven,
        free,
        [{"kind": "item", "item_id": d["b"]["id"], "quantity": "1", "description": "B"}],
    ).json()
    free = post(h["lisa"], suggest(h["lisa"], free)).json()
    assert free["status"] == "posted"
    pick = free["lines"][0]["picks"][0]["id"]
    no_order = create(sven, free, [(pick, 1)], True, d=d)
    assert no_order.status_code == 422 and "Ersatz" in no_order.json()["detail"]
    assert create(sven, free, [(pick, 1)], d=d).status_code == 201
    # nichts angelegt bei den Fehlversuchen: nur die eine Retoure
    assert [r["delivery_number"] for r in sven.get(RT).json()] == [free["delivery_number"]]
    assert stock_on(db, d["sperr"]) == 1


# ============================================================ Rechte


def test_rechte(retoure):
    h, d = retoure["http"], retoure
    note = d["note"]
    # Revision liest, erfasst nicht; Doku-Konten sehen nichts
    assert h["rita"].get(RT).status_code == 200
    assert options(h["rita"], note).status_code == 403
    assert create(h["rita"], note, [(d["pick_b"], 1)], d=d).status_code == 403
    assert h["anna"].get(RT).status_code == 403
    assert h["anna"].get(f"{RT}/bins").status_code == 403
    # ERP-Administration prüft, erfasst aber nicht
    assert create(h["erik"], note, [(d["pick_b"], 1)], d=d).status_code == 403
    ret = create(h["lisa"], note, [(d["pick_b"], 1)], d=d).json()
    assert h["sven"].get(f"{RT}/bins", params={"purpose": "release"}).status_code == 403
    done = check(h["erik"], ret, ret["lines"][0], "release", 1, d["roh"])
    assert done.status_code == 200, done.text
    # Lager prüft nicht; Retouren erscheinen in der Liste mit Status
    listed = h["rita"].get(RT, params={"status": "checked"}).json()
    assert [(r["return_number"], r["status_label"]) for r in listed] == [
        (ret["return_number"], "Geprüft")
    ]
    assert h["rita"].get(RT, params={"status": "open"}).json() == []
    assert h["rita"].get(RT, params={"q": note["delivery_number"]}).json()[0]["id"] == ret["id"]


def test_pruefen_nur_in_sichtbaren_lagern(retoure):
    """Lagerleitung ohne „Alle Lager sehen“: Prüfen nur, wenn Sperr- und Ziellager sichtbar."""
    h, d = retoure["http"], retoure
    ret = create(h["lisa"], d["note"], [(d["pick_b"], 1)], d=d).json()
    org = h["org"]
    lead = org.get("/api/admin/permissions").json()["grants"]["erp_lead"]
    lead = [p for p in lead if p != "erp.warehouses.all"]
    revoke = org.put("/api/admin/permissions", json={"grants": {"erp_lead": lead}})
    assert revoke.status_code == 200, revoke.text
    # leo sieht nur ROH, nicht das Sperrlager der Retoure
    h["erik"].put(
        f"{API}/assignments/{d['users']['leo']}",
        json={"warehouse_ids": [d["warehouses"]["ROH"]["id"]]},
    )
    assert h["leo"].get(f"{RT}/{ret['id']}").json()["can_check"] is False
    refused = check(h["leo"], ret, ret["lines"][0], "release", 1, d["roh"])
    assert refused.status_code == 403
    # mit sichtbarem Sperrlager klappt es
    h["erik"].put(
        f"{API}/assignments/{d['users']['leo']}",
        json={"warehouse_ids": [d["warehouses"]["ROH"]["id"], d["warehouses"]["SPERR"]["id"]]},
    )
    assert check(h["leo"], ret, ret["lines"][0], "release", 1, d["roh"]).status_code == 200


# ============================================================ Gleichzeitigkeit


@pytest.mark.skipif(
    not IS_POSTGRES, reason="echte Gleichzeitigkeit nur mit PostgreSQL (SQLite: eine Verbindung)"
)
def test_gleichzeitige_retouren_geben_nicht_zu_viel_zurueck(retoure, db):
    """Zwei Retouren über je 3 der 4 Stück einer Entnahme: nur eine wird gebucht."""
    h, d = retoure["http"], retoure
    results = []
    barrier = threading.Barrier(2)

    def run(name):
        barrier.wait()
        results.append(create(h[name], d["note"], [(d["pick_frueh"], 3)], d=d).status_code)

    threads = [threading.Thread(target=run, args=(name,)) for name in ("lisa", "lars")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [201, 422]
    assert stock_on(db, d["sperr"]) == 3
