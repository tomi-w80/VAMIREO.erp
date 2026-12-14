# ruff: noqa: F811 – Fixtures werden aus anderen Testmodulen übernommen
"""VAMIREO.erp 0.33.0: Röstung mit Einbrand (CH-ROE-001 … 003, ROAST-001/003/004, AT-R17/18,
Abnahmekriterium 5, Nr. 58). Nur synthetische Daten.

Aufbau aus test_erp_fertigung: Röstkaffee RK-100 (kg) aus 1,2 kg Rohkaffee und 1 Beutel je kg;
Rohkaffee 100 kg (ROH/A-01) und 50 kg (ROH/STANDARD). Zwei Röster mit je 25 kg (Nr. 58 (2)).
"""

import pytest

from tests.test_erp_buchungen import API, book, lager  # noqa: F401
from tests.test_erp_chargen import patch_item
from tests.test_erp_fertigung import FA, fertigung, released_order  # noqa: F401
from tests.test_erp_stuecklisten import pdf_text

LOG = f"{API}/roasting-log"


@pytest.fixture
def roesten(fertigung):
    h = fertigung["http"]
    head = patch_item(
        h["leo"], fertigung["head"], production_kind="roasting", roast_loss_target="16"
    )
    assert head.status_code == 200, head.text
    machines = []
    for name in ("Röster 1", "Röster 2"):
        created = h["erik"].post(f"{API}/machines", json={"name": name, "capacity_kg": "25"})
        assert created.status_code == 201, created.text
        machines.append(created.json())
    return {**fertigung, "head": head.json(), "machines": machines}


def roast(d, order, raw_kg, roasted_kg, machine=0, **extra):
    """Röstmeldung: Rohkaffee aus Charge 1 (ROH/A-01), Beutel von ROH/STANDARD."""
    raw = next(c for c in order["components"] if c["item_number"] == d["raw"]["item_number"])
    bag = next(c for c in order["components"] if c["item_number"] == "BEUTEL-250")
    body = {
        "version": order["version"],
        "quantity": str(roasted_kg),
        "bin_id": order["target_bin_id"],
        "machine_id": d["machines"][machine]["id"] if machine is not None else None,
        "consumptions": [
            {
                "component_id": raw["id"],
                "bin_id": d["bins"]["ROH/A-01"],
                "batch_id": d["raw_batches"][0],
                "quantity": str(raw_kg),
            },
            {"component_id": bag["id"], "bin_id": d["bins"]["ROH/STANDARD"], "quantity": "1"},
        ],
        **extra,
    }
    return d["http"]["lisa"].post(f"{FA}/{order['id']}/reports", json=body)


def test_roester_stammdaten(roesten):
    h = roesten["http"]
    assert (
        h["lisa"].post(f"{API}/machines", json={"name": "X", "capacity_kg": "5"}).status_code == 403
    )
    assert (
        h["erik"].post(f"{API}/machines", json={"name": "Röster 1", "capacity_kg": "5"}).status_code
        == 409
    )
    assert (
        h["erik"].post(f"{API}/machines", json={"name": "Röster 3", "capacity_kg": "0"}).status_code
        == 422
    )
    listed = h["lisa"].get(f"{API}/machines").json()
    assert [(m["name"], m["capacity_kg"]) for m in listed] == [
        ("Röster 1", "25"),
        ("Röster 2", "25"),
    ]
    assert h["anna"].get(f"{API}/machines").status_code == 403


def test_abnahme_5_roestmeldung_berechnet_den_einbrand(roesten):
    """AT-R18: 25 kg Rohkaffee → 21 kg Röstkaffee = 4 kg Einbrand, 16 %."""
    d = roesten
    order = released_order(d, "21")  # 25,2 kg Rohkaffee
    assert order["production_kind"] == "roasting" and order["planned_roasts"] == 2  # AT-R17
    done = roast(d, order, 25, 21, roasted_at="2026-11-28T09:15:00")
    assert done.status_code == 201, done.text
    order = done.json()
    entry = order["reports"][0]
    assert (entry["machine"], entry["input_kg"], entry["output_kg"]) == ("Röster 1", "25", "21")
    assert (entry["roast_loss_kg"], entry["roast_loss_percent"]) == ("4", "16")
    assert entry["roast_warning"] is None
    assert entry["roasted_at"].startswith("2026-11-28T08:15")  # Ortszeit 09:15 → UTC
    summary = order["roast_summary"]
    assert (summary["count"], summary["loss_kg"], summary["loss_percent"]) == (1, "4", "16")
    # Röstkaffee sofort frei (Chargenart nach Artikel, Nr. 58 (4))
    batch = d["http"]["lisa"].get(f"{API}/batches/{entry['batch_id']}").json()
    assert batch["quality_status"] == "released" and batch["stock"] == "21"


def test_roestmeldung_abgewiesen_und_warnung(roesten):
    d = roesten
    order = released_order(d, "40")
    too_much = roast(d, order, 26, 21)
    assert too_much.status_code == 422 and "Kapazität" in too_much.json()["detail"]
    heavier = roast(d, order, 20, 21)
    assert heavier.status_code == 422 and "Gewichte" in heavier.json()["detail"]
    no_machine = roast(d, order, 25, 21, machine=None)
    assert no_machine.status_code == 422 and "Röster" in no_machine.json()["detail"]
    future = roast(d, order, 25, 21, roasted_at="2099-01-01T08:00:00")
    assert future.status_code == 422
    # 25 → 19 kg = 24 % Einbrand: weicht um mehr als 3 Prozentpunkte ab → nur Warnung
    warned = roast(d, order, 25, 19, machine=1)
    assert warned.status_code == 201, warned.text
    entry = warned.json()["reports"][0]
    assert entry["roast_loss_percent"] == "24" and "Richtwert 16 %" in entry["roast_warning"]
    # Ausschuss zählt nicht als Einbrand (ROAST-004): 25 = 20 + 1 Ausschuss + 4 Einbrand
    order = warned.json()
    scrap = roast(d, order, 25, 20, scrap_quantity="1")
    assert scrap.status_code == 201, scrap.text
    assert scrap.json()["reports"][1]["roast_loss_kg"] == "4"


def test_roestfelder_nur_bei_roestauftraegen(roesten):
    d = roesten
    patch_item(d["http"]["leo"], d["head"], production_kind="general")
    order = released_order(d, "10")
    refused = roast(d, order, 12, 10)
    assert refused.status_code == 422 and "Röstaufträgen" in refused.json()["detail"]


def test_roestprotokoll_mit_summen_filtern_csv_und_pdf(roesten):
    d = roesten
    h = d["http"]
    order = released_order(d, "40")
    order = roast(d, order, 25, 21).json()
    order = roast(d, order, 25, 19, machine=1).json()
    log = h["leo"].get(LOG).json()
    assert log["count"] == 2 and log["warnings"] == 1
    assert (log["input_kg"], log["output_kg"], log["loss_kg"], log["loss_percent"]) == (
        "50",
        "40",
        "10",
        "20",
    )
    row = log["rows"][-1]
    assert row["raw_batches"] and row["target_percent"] == "16" and row["order_number"]
    only = h["leo"].get(LOG, params={"warnings_only": "true"}).json()
    assert only["count"] == 1 and only["rows"][0]["machine"] == "Röster 2"
    by_machine = h["leo"].get(LOG, params={"machine_id": d["machines"][0]["id"]}).json()
    assert by_machine["count"] == 1
    future = h["leo"].get(LOG, params={"date_from": "2099-01-01"}).json()
    assert future["count"] == 0
    csv_text = h["rita"].get(f"{LOG}.csv").content.decode("utf-8-sig")
    assert csv_text.splitlines()[0].startswith("Röstzeit;Fertigungsauftrag")
    assert ";16;" in csv_text and ";24;" in csv_text
    pdf = h["rita"].get(f"{LOG}.pdf")
    assert pdf.headers["content-type"] == "application/pdf"
    text = pdf_text(pdf.content)
    assert "stprotokoll" in text and "Einbrand" in text and "16" in text
    assert h["anna"].get(LOG).status_code == 403
    # stornierte Röstmeldung zählt nicht mehr
    entry = order["reports"][1]
    reversed_ = h["lisa"].post(
        f"{FA}/{order['id']}/reports/{entry['id']}/reverse", json={"version": order["version"]}
    )
    assert reversed_.status_code == 200, reversed_.text
    assert h["leo"].get(LOG).json()["count"] == 1


def test_freigabe_bucht_wareneingang_ins_rohmateriallager(roesten):
    """Nr. 58 (5): nach der Prüfung vom Wareneingangslager in den eingestellten Lagerplatz."""
    d = roesten
    h = d["http"]
    erik, leo = h["erik"], h["leo"]
    site = erik.get(f"{API}/sites").json()[0]
    we = erik.post(
        f"{API}/warehouses",
        json={"site_id": site["id"], "code": "WE", "name": "Wareneingang", "kind": "receiving"},
    ).json()
    we_bin = we["bins"][0]["id"]
    # Ziel darf kein Wareneingangslager sein
    bad = erik.put(f"{API}/purchase/settings", json={"release_target_bin_id": we_bin})
    assert bad.status_code == 422
    ok = erik.put(
        f"{API}/purchase/settings", json={"release_target_bin_id": d["bins"]["ROH/STANDARD"]}
    )
    assert ok.status_code == 200 and ok.json()["release_target_bin_id"] == d["bins"]["ROH/STANDARD"]
    booked = book(
        leo, "initial", d["raw"], we_bin, 60, new_batch={"supplier_batch_number": "ETH-9"}
    )
    assert booked.status_code == 201, booked.text
    batch_id = booked.json()["lines"][0]["batch_id"]
    released = leo.post(f"{API}/batches/release", json={"batch_ids": [batch_id]})
    assert released.status_code == 200, released.text
    assert len(released.json()["moved"]) == 1
    stocks = leo.get(f"{API}/batches/{batch_id}").json()["stocks"]
    assert [(s["bin_id"], s["quantity"]) for s in stocks if s["quantity"] != "0"] == [
        (d["bins"]["ROH/STANDARD"], "60")
    ]
    # Einzelfreigabe aus Quarantäne bucht ebenfalls um; ohne Einstellung bleibt der Bestand
    second = book(leo, "initial", d["raw"], we_bin, 10, new_batch={}).json()["lines"][0]["batch_id"]
    leo.post(f"{API}/batches/{second}/status", json={"status": "released"})
    assert [
        s["bin_id"]
        for s in leo.get(f"{API}/batches/{second}").json()["stocks"]
        if s["quantity"] != "0"
    ] == [d["bins"]["ROH/STANDARD"]]
    erik.put(f"{API}/purchase/settings", json={"release_target_bin_id": None})
    third = book(leo, "initial", d["raw"], we_bin, 5, new_batch={}).json()["lines"][0]["batch_id"]
    assert leo.post(f"{API}/batches/release", json={"batch_ids": [third]}).json()["moved"] == []
