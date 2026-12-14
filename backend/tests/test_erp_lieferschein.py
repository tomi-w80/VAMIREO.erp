# ruff: noqa: F811 – Fixtures werden aus anderen Testmodulen übernommen
"""VAMIREO.erp 0.35.0: Lieferschein und Warenausgang mit Chargen (Nr. 60 L1–L8).

CH-VK-001 (Charge je Entnahme, mehrere Chargen je Position), CH-VK-002 (Verknüpfung Kunde,
Auftrag, Lieferschein, Charge, Menge, Datum), CH-VK-003 (Charge auf dem Lieferschein),
Chargenverwaltung Abnahmekriterien 9 und 15. Nur synthetische Daten.
"""

import threading
import uuid
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.erp import planning as PL
from app.erp.models import ErpItem, ErpUnit
from app.models import AuditEvent
from tests.conftest import IS_POSTGRES
from tests.test_erp_angebote import SALES, TODAY, verkauf  # noqa: F401
from tests.test_erp_auftraege import confirm, new_order, save
from tests.test_erp_buchungen import API, book, lager  # noqa: F401
from tests.test_erp_chargen import patch_item
from tests.test_erp_stuecklisten import pdf_text
from tests.test_willkommensmail import FakeSMTP, mailer  # noqa: F401

DL = f"{API}/deliveries"


@pytest.fixture
def lieferung(verkauf):
    """Artikel A (300010) chargenpflichtig nach FEFO mit zwei freigegebenen Chargen auf
    ROH/STANDARD (früh: 4 Stk MHD 31.01.2027, spät: 20 Stk MHD 31.12.2027) und einer Charge in
    Quarantäne (5 Stk); Artikel B (500010) ohne Charge, 10 Stk. Auftrag: A 10, Text, B 3."""
    h, b = verkauf["http"], verkauf["bins"]
    leo = h["leo"]
    roh = b["ROH/STANDARD"]
    a = patch_item(leo, verkauf["a"], lot_managed=True, pick_strategy="fefo").json()
    batches = {}
    for name, quantity, mhd in (("spaet", 20, "2027-12-31"), ("frueh", 4, "2027-01-31")):
        done = book(
            leo, "initial", a, roh, quantity, new_batch={"legacy": True, "best_before": mhd}
        )
        assert done.status_code == 201, done.text
        batches[name] = done.json()["lines"][0]["batch_id"]
        leo.post(f"{API}/batches/{batches[name]}/status", json={"status": "released"})
    held = book(leo, "initial", a, roh, 5, new_batch={"legacy": True, "best_before": "2027-06-30"})
    batches["quarantaene"] = held.json()["lines"][0]["batch_id"]
    # Fertigware startet freigegeben – für den Test zurück in die Quarantäne
    moved = leo.post(
        f"{API}/batches/{batches['quarantaene']}/status",
        json={"status": "quarantine", "reason": "Nachprüfung"},
    )
    assert moved.status_code == 200, moved.text
    assert book(leo, "initial", verkauf["b"], roh, 10).status_code == 201
    order = save(
        h["sven"],
        new_order(h["sven"], verkauf["k"]),
        [
            {"kind": "item", "item_id": a["id"], "quantity": "10"},
            {"kind": "text", "description": "Bitte trocken lagern."},
            {"kind": "item", "item_id": verkauf["b"]["id"], "quantity": "3"},
        ],
    )
    order = confirm(h["sven"], order)
    return {**verkauf, "a": a, "batches": batches, "order": order, "roh": roh}


def from_order(http, order):
    response = http.post(f"{SALES}/orders/{order['id']}/delivery")
    assert response.status_code == 201, response.text
    return response.json()


def body(note, note_lines=None, **extra):
    out = {
        "version": note["version"],
        "contact_id": note["contact_id"],
        "delivery_address_id": note["delivery_address_id"],
        "delivery_date": note["delivery_date"],
        "customer_order_ref": note["customer_order_ref"],
        "packages": note["packages"],
        "weight_kg": note["weight_kg"],
        "header_text": note["header_text"],
        "footer_text": note["footer_text"],
        "note": note["note"],
        "lines": note_lines
        if note_lines is not None
        else [
            {
                "id": line["id"],
                "kind": line["kind"],
                "description": line["description"],
                "item_id": line["item_id"],
                "quantity": line["quantity"],
                "order_line_key": line["order_line_key"],
            }
            for line in note["lines"]
        ],
    }
    out.update(extra)
    return out


def put(http, note, note_lines=None, **extra):
    return http.put(f"{DL}/{note['id']}", json=body(note, note_lines, **extra))


def suggest(http, note):
    response = http.post(f"{DL}/{note['id']}/suggest", json={"version": note["version"]})
    assert response.status_code == 200, response.text
    return response.json()


def post(http, note):
    return http.post(f"{DL}/{note['id']}/post", json={"version": note["version"]})


def order_detail(http, order):
    return http.get(f"{SALES}/orders/{order['id']}").json()


def batch_stock(http, batch_id):
    return http.get(f"{API}/batches/{batch_id}").json()["stock"]


# ============================================================ Aus dem Auftrag, Teillieferung


def test_teillieferung_mit_chargen_rest_streichen_und_storno(lieferung, db):
    h, d = lieferung["http"], lieferung
    sven, lisa, leo = h["sven"], h["lisa"], h["leo"]
    order = d["order"]
    note = from_order(sven, order)
    assert note["delivery_number"] == f"LS-{TODAY.year}-00001"
    assert note["order_number"] == order["order_number"] and note["status"] == "draft"
    # nur Artikelpositionen mit offener Menge; die Auftragsbearbeitung sieht kein Lager
    assert [(x["item_number"], x["quantity"]) for x in note["lines"]] == [
        ("300010", "10"),
        ("500010", "3"),
    ]
    assert all(x["picks"] == [] for x in note["lines"])
    assert note["problems"] and note["can_post"] is False
    # Teillieferung: A nur 6, B später
    lines = body(note)["lines"][:1]
    lines[0]["quantity"] = "6"
    saved = put(sven, note, lines)
    assert saved.status_code == 200, saved.text
    # Lager: Vorschlag nach FEFO – erst die frühe Charge (4), dann die späte (2); keine
    # Quarantäne-Charge
    note = suggest(lisa, saved.json())
    picks_a = note["lines"][0]["picks"]
    assert [(p["batch_id"], p["quantity"]) for p in picks_a] == [
        (d["batches"]["frueh"], "4"),
        (d["batches"]["spaet"], "2"),
    ]
    assert note["problems"] == [] and note["can_post"] is True
    # Packzettel zum Entwurf mit Lagerplatz und Charge
    packing = lisa.get(f"{DL}/{note['id']}/pdf", params={"packing": "true"})
    assert packing.status_code == 200
    text = pdf_text(packing.content)
    assert "Packzettel" in text and "Platz" in text and "Charge VP-" in text
    posted = post(lisa, note)
    assert posted.status_code == 200, posted.text
    note = posted.json()
    assert note["status"] == "posted" and note["movement_doc"].startswith("LB-")
    assert note["recipient_address"] and note["shipping_terms"] == "frei Haus"
    assert batch_stock(leo, d["batches"]["frueh"]) == "0"
    assert batch_stock(leo, d["batches"]["spaet"]) == "18"
    # gebucht = unveränderlich, kein zweites Buchen
    assert put(sven, note).status_code == 409
    assert post(lisa, note).status_code == 409
    assert sven.delete(f"{DL}/{note['id']}").status_code == 409
    # Auftrag: teilweise geliefert, offene Mengen je Position
    detail = order_detail(sven, order)
    assert (detail["status"], detail["status_label"]) == ("partial", "Teilweise geliefert")
    item_lines = [x for x in detail["lines"] if x["kind"] == "item"]
    assert [(x["delivered"], x["open_quantity"]) for x in item_lines] == [("6", "4"), ("0", "3")]
    assert [x["delivery_number"] for x in detail["deliveries"]] == [note["delivery_number"]]
    # Lagerbuchung als Warenausgang mit Lieferscheinnummer (CH-VK-002)
    journal = leo.get(f"{API}/stock/movements", params={"movement_type": "delivery"}).json()
    issue = next(m for m in journal["movements"] if m["doc_number"] == note["movement_doc"])
    assert issue["type_label"] == "Warenausgang" and issue["reference"] == note["delivery_number"]
    assert issue["can_reverse"] is False
    # direkter Storno im Lager ist gesperrt – nur über den Lieferschein
    assert leo.post(f"{API}/stock/movements/{issue['id']}/reverse").status_code in (403, 409)
    # PDF ohne Preise mit Charge und MHD (CH-VK-003)
    pdf = sven.get(f"{DL}/{note['id']}/pdf")
    text = pdf_text(pdf.content)
    assert "Lieferschein" in text and "Einzelpreis" not in text
    assert "Charge VP-" in text and "MHD" in text

    # zweiter Lieferschein: höchstens die offene Menge
    second = from_order(sven, order)
    assert [(x["item_number"], x["quantity"]) for x in second["lines"]] == [
        ("300010", "4"),
        ("500010", "3"),
    ]
    too_much = body(second)["lines"]
    too_much[0]["quantity"] = "5"
    saved = put(sven, second, too_much)
    assert saved.status_code == 200
    assert any("offen sind nur noch 4" in p for p in saved.json()["problems"])
    assert post(lisa, suggest(lisa, saved.json())).status_code == 409
    # Rest von B streichen (Pflichtbegründung) → nicht mehr lieferbar
    key_b = item_lines[1]["line_key"]
    url = f"{SALES}/orders/{order['id']}/lines/{key_b}/close"
    assert sven.post(url, json={"reason": ""}).status_code == 422
    assert lisa.post(url, json={"reason": "Kunde verzichtet"}).status_code == 403
    closed = sven.post(url, json={"reason": "Kunde verzichtet"})
    assert closed.status_code == 200, closed.text
    line_b = [x for x in closed.json()["lines"] if x["kind"] == "item"][1]
    assert (line_b["closed"], line_b["open_quantity"]) == ("3", "0")
    assert line_b["closed_reason"] == "Kunde verzichtet"
    assert sven.post(url, json={"reason": "noch einmal"}).status_code == 409
    current = sven.get(f"{DL}/{second['id']}").json()
    only_a = body(current)["lines"][:1]
    only_a[0]["quantity"] = "4"
    current = put(sven, current, only_a).json()
    current = suggest(lisa, current)
    assert post(lisa, current).status_code == 200
    detail = order_detail(sven, order)
    assert detail["status"] == "delivered" and detail["delivery_status"] == "complete"
    assert detail["can_create_delivery"] is False
    assert sven.post(f"{SALES}/orders/{order['id']}/delivery").status_code == 409
    # Auftrag mit gebuchten Lieferscheinen: kein Storno; gelieferte Positionen bleiben
    refused = sven.post(f"{SALES}/orders/{order['id']}/cancel", json={"reason": "Test"})
    assert refused.status_code == 409
    reopened = sven.post(f"{SALES}/orders/{order['id']}/reopen").json()
    keep = [
        {
            "kind": x["kind"],
            "description": x["description"],
            "item_id": x["item_id"],
            "quantity": x["quantity"],
            "line_key": x["line_key"],
        }
        for x in reopened["lines"]
    ]
    for lines_in, message in (
        ([keep[1], keep[2]], "entfallen"),
        ([{**keep[0], "quantity": "8"}, keep[1], keep[2]], "nicht kleiner"),
    ):
        response = sven.put(
            f"{SALES}/orders/{order['id']}",
            json={**_order_body(reopened, lines_in), "version": reopened["version"]},
        )
        assert response.status_code == 422 and message in response.json()["detail"]
    # Menge erhöhen ist erlaubt; der Schlüssel bleibt, die Lieferung bleibt zugeordnet
    more = sven.put(
        f"{SALES}/orders/{order['id']}",
        json={
            **_order_body(reopened, [{**keep[0], "quantity": "12"}, keep[1], keep[2]]),
            "version": reopened["version"],
        },
    )
    assert more.status_code == 200, more.text
    assert more.json()["lines"][0]["line_key"] == keep[0]["line_key"]
    confirmed = confirm(sven, more.json())
    assert confirmed["lines"][0]["delivered"] == "10"
    assert confirmed["lines"][0]["open_quantity"] == "2"
    assert confirmed["status"] == "partial"

    # Storno des ersten Lieferscheins: dieselben Chargen zurück, Menge wieder offen (L7)
    assert lisa.post(f"{DL}/{note['id']}/cancel", json={"reason": "falsch"}).status_code == 403
    # wie beim Buchen nur, wenn alle betroffenen Lager sichtbar sind (AUTH-ERP-003)
    foreign = sven.post(f"{DL}/{note['id']}/cancel", json={"reason": "Falsche Charge"})
    assert foreign.status_code == 403
    cancelled = leo.post(f"{DL}/{note['id']}/cancel", json={"reason": "Falsche Charge"})
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled" and cancelled.json()["reversal_doc"]
    assert batch_stock(leo, d["batches"]["frueh"]) == "4"
    assert leo.post(f"{DL}/{note['id']}/cancel", json={"reason": "noch mal"}).status_code == 409
    assert order_detail(sven, order)["lines"][0]["open_quantity"] == "8"
    actions = set(db.execute(select(AuditEvent.action)).scalars())
    assert {"erp.delivery.posted", "erp.delivery.cancelled", "erp.order.rest_closed"} <= actions


def _order_body(order, order_lines):
    keys = (
        "partner_id",
        "contact_id",
        "order_date",
        "requested_date",
        "customer_order_ref",
        "delivery_address_id",
        "price_mode",
        "header_text",
        "footer_text",
        "discount_percent",
        "discount_amount",
        "note",
    )
    return {**{k: order[k] for k in keys}, "lines": order_lines}


def test_auftrag_in_aenderung_oder_als_geliefert_gekennzeichnet(lieferung):
    h, order = lieferung["http"], lieferung["order"]
    sven = h["sven"]
    draft = from_order(sven, order)
    sven.post(f"{SALES}/orders/{order['id']}/reopen")
    refused = sven.post(f"{SALES}/orders/{order['id']}/delivery")
    assert refused.status_code == 409 and "in Änderung" in refused.json()["detail"]
    assert post(h["lisa"], suggest(h["lisa"], draft)).status_code == 409
    sven.post(f"{SALES}/orders/{order['id']}/discard")
    special = {"reason": "Abholung vor Einführung der Lieferscheine"}
    assert sven.post(f"{SALES}/orders/{order['id']}/delivered", json=special).status_code == 200
    assert sven.post(f"{SALES}/orders/{order['id']}/delivery").status_code == 409
    # Entwurf darf gelöscht werden
    assert sven.delete(f"{DL}/{draft['id']}").status_code == 204
    assert sven.get(f"{DL}/{draft['id']}").status_code == 404


def test_planung_zaehlt_nur_die_offene_menge(lieferung, db):
    h, d = lieferung["http"], lieferung
    note = from_order(h["sven"], d["order"])
    lines = body(note)["lines"][:1]
    lines[0]["quantity"] = "6"
    note = suggest(h["lisa"], put(h["sven"], note, lines).json())
    assert post(h["lisa"], note).status_code == 200

    def demand():
        db.expire_all()
        needs: dict = {}
        items = {i.id: i for i in db.execute(select(ErpItem)).scalars()}
        units = {u.id: u for u in db.execute(select(ErpUnit)).scalars()}
        PL._sales(db, needs, items, units)  # noqa: SLF001
        return {str(k): v["quantity"] for k, v in needs.items()}

    assert demand() == {d["a"]["id"]: Decimal(4), d["b"]["id"]: Decimal(3)}
    key_b = [x for x in order_detail(h["sven"], d["order"])["lines"] if x["kind"] == "item"][1]
    h["sven"].post(
        f"{SALES}/orders/{d['order']['id']}/lines/{key_b['line_key']}/close",
        json={"reason": "Kunde verzichtet"},
    )
    assert demand() == {d["a"]["id"]: Decimal(4)}
    reopened = h["sven"].delete(
        f"{SALES}/orders/{d['order']['id']}/lines/{key_b['line_key']}/close"
    )
    assert reopened.status_code == 200
    assert demand() == {d["a"]["id"]: Decimal(4), d["b"]["id"]: Decimal(3)}


# ============================================================ Ohne Auftrag (L1, a)


def test_lieferschein_ohne_auftrag(lieferung, db):
    h, d = lieferung["http"], lieferung
    sven, lisa, leo = h["sven"], h["lisa"], h["leo"]
    created = sven.post(DL, json={"partner_id": d["k"]["id"]})
    assert created.status_code == 201, created.text
    note = created.json()
    assert note["sales_order_id"] is None and note["lines"] == []
    assert sven.post(DL, json={"partner_id": d["supplier"]["id"]}).status_code == 422
    free_lines = [
        {"kind": "item", "item_id": d["b"]["id"], "quantity": "2"},
        {"kind": "text", "description": "Beistellung laut Absprache"},
        {"kind": "item", "item_id": d["service"]["id"], "quantity": "1"},
    ]
    saved = put(sven, note, free_lines, packages=2, weight_kg="3.5")
    assert saved.status_code == 200, saved.text
    note = saved.json()
    assert [x["kind"] for x in note["lines"]] == ["item", "text", "item"]
    assert note["lines"][2]["stock_managed"] is False and note["packages"] == 2
    # Negativfälle beim Speichern
    for bad, status in (
        (
            [
                {
                    "kind": "item",
                    "item_id": d["b"]["id"],
                    "quantity": "1",
                    "order_line_key": str(uuid.uuid4()),
                }
            ],
            422,
        ),
        ([{"kind": "item", "item_id": str(uuid.uuid4()), "quantity": "1"}], 422),
        ([{"kind": "text", "description": "  "}], 422),
    ):
        assert put(sven, note, bad).status_code == status
    future = put(sven, note, free_lines, delivery_date=str(TODAY.replace(year=TODAY.year + 1)))
    assert future.status_code == 422
    assert put(sven, {**note, "version": note["version"] - 1}, free_lines).status_code == 409
    # Entnahmen von Hand (Lager): Sperrlager und fremde Lager sind ausgeschlossen
    line_b = note["lines"][0]
    sperr = d["bins"]["SPERR/STANDARD"]
    url = f"{DL}/{note['id']}/picks"

    def picks(http, bin_id, quantity="2", line=line_b, **extra):
        return http.put(
            url,
            json={
                "version": note["version"],
                "lines": [
                    {
                        "line_id": line["id"],
                        "picks": [{"bin_id": bin_id, "quantity": quantity, **extra}],
                    }
                ],
            },
        )

    assert picks(lisa, sperr).status_code == 422
    assert picks(lisa, d["bins"]["FW/STANDARD"]).status_code == 403
    assert picks(lisa, d["roh"], batch_id=d["batches"]["frueh"]).status_code == 422
    assert picks(lisa, d["roh"], quantity="0").status_code == 422
    assert picks(h["rita"], d["roh"]).status_code == 403
    done = picks(lisa, d["roh"])
    assert done.status_code == 200, done.text
    note = done.json()
    assert note["can_post"] is True
    # Dienstleistung ohne Entnahme; Buchen durch das Lager
    posted = post(lisa, note)
    assert posted.status_code == 200, posted.text
    stock = leo.get(f"{API}/stock", params={"q": "500010"}).json()["rows"][0]
    assert stock["total"] == "8"


def test_chargen_pruefungen_beim_buchen(lieferung):
    h, d = lieferung["http"], lieferung
    sven, lisa = h["sven"], h["lisa"]
    note = sven.post(DL, json={"partner_id": d["k"]["id"]}).json()
    note = put(sven, note, [{"kind": "item", "item_id": d["a"]["id"], "quantity": "3"}]).json()
    line = note["lines"][0]
    # Entnahmeplätze: nur freigegebene Chargen in FEFO-Reihenfolge
    places = lisa.get(f"{DL}/places", params={"item_id": d["a"]["id"]}).json()
    assert [p["batch_id"] for p in places] == [d["batches"]["frueh"], d["batches"]["spaet"]]
    assert h["anna"].get(f"{DL}/places", params={"item_id": d["a"]["id"]}).status_code == 403
    # ohne Charge geht es nicht; Charge in Quarantäne wird beim Buchen abgewiesen
    url = f"{DL}/{note['id']}/picks"
    no_batch = lisa.put(
        url,
        json={
            "version": note["version"],
            "lines": [{"line_id": line["id"], "picks": [{"bin_id": d["roh"], "quantity": "3"}]}],
        },
    )
    assert no_batch.status_code == 422
    held = lisa.put(
        url,
        json={
            "version": note["version"],
            "lines": [
                {
                    "line_id": line["id"],
                    "picks": [
                        {
                            "bin_id": d["roh"],
                            "batch_id": d["batches"]["quarantaene"],
                            "quantity": "3",
                        }
                    ],
                }
            ],
        },
    )
    assert held.status_code == 200
    refused = post(lisa, held.json())
    assert refused.status_code == 409 and "Quarantäne" in refused.json()["detail"]
    # zu wenig zugeordnet → nicht buchbar
    partial = lisa.put(
        url,
        json={
            "version": held.json()["version"],
            "lines": [
                {
                    "line_id": line["id"],
                    "picks": [
                        {"bin_id": d["roh"], "batch_id": d["batches"]["spaet"], "quantity": "2"}
                    ],
                }
            ],
        },
    ).json()
    assert partial["can_post"] is False and partial["problems"]
    assert post(lisa, partial).status_code == 422
    # mehrere Chargen je Position (CH-VK-001)
    both = lisa.put(
        url,
        json={
            "version": partial["version"],
            "lines": [
                {
                    "line_id": line["id"],
                    "picks": [
                        {"bin_id": d["roh"], "batch_id": d["batches"]["spaet"], "quantity": "2"},
                        {"bin_id": d["roh"], "batch_id": d["batches"]["frueh"], "quantity": "1"},
                    ],
                }
            ],
        },
    ).json()
    assert post(lisa, both).status_code == 200


# ============================================================ Rechte und Versand


def test_rechte(lieferung):
    h, d = lieferung["http"], lieferung
    note = from_order(h["sven"], d["order"])
    # Lesen: Verkauf, Lager, Leitung, Prüfung – nicht die Doku-Rolle
    for name in ("sven", "lisa", "leo", "rita"):
        assert h[name].get(f"{DL}/{note['id']}").status_code == 200
        assert h[name].get(DL).status_code == 200
    assert h["anna"].get(DL).status_code == 403
    assert h["anna"].get(f"{DL}/{note['id']}/pdf").status_code == 403
    # Anlegen und Ändern: nur Auftragsbearbeitung
    assert h["lisa"].post(DL, json={"partner_id": d["k"]["id"]}).status_code == 403
    assert h["lisa"].post(f"{SALES}/orders/{d['order']['id']}/delivery").status_code == 403
    assert put(h["lisa"], note).status_code == 403
    assert h["lisa"].delete(f"{DL}/{note['id']}").status_code == 403
    # Buchen: nicht die Prüfung
    note = suggest(h["lisa"], note)
    assert post(h["rita"], note).status_code == 403
    assert h["rita"].post(f"{DL}/{note['id']}/suggest", json={"version": 1}).status_code == 403
    assert h["sven"].get(f"{DL}/{uuid.uuid4()}").status_code == 404


def test_lieferschein_per_email(lieferung, mailer):
    h, d = lieferung["http"], lieferung
    sven = h["sven"]
    sven.post(
        f"{API}/partners/{d['k']['id']}/contacts",
        json={"last_name": "Muster", "email": "einkauf@example.org", "is_primary": True},
    )
    note = from_order(sven, d["order"])
    assert sven.post(f"{DL}/{note['id']}/send", json={}).status_code == 409
    note = suggest(h["lisa"], note)
    posted = post(h["lisa"], note)
    assert posted.status_code == 200, posted.text
    note = sven.get(f"{DL}/{note['id']}").json()
    assert note["can_send"] is True
    sent = sven.post(f"{DL}/{note['id']}/send", json={"to": "lager@example.org"})
    assert sent.status_code == 200, sent.text
    message = FakeSMTP.sent[-1]
    assert message["To"] == "lager@example.org"
    assert message["Subject"] == f"Lieferschein {note['delivery_number']}"
    assert sent.json()["mails"][0]["status"] == "ok"
    assert h["lisa"].post(f"{DL}/{note['id']}/send", json={}).status_code == 403


# ============================================================ Gleichzeitigkeit


@pytest.mark.skipif(
    not IS_POSTGRES, reason="echte Gleichzeitigkeit nur mit PostgreSQL (SQLite: eine Verbindung)"
)
def test_gleichzeitige_lieferscheine_liefern_nicht_zu_viel(lieferung):
    """Zwei Lieferscheine über je 8 von 10 offenen Stück: nur einer wird gebucht."""
    h, d = lieferung["http"], lieferung
    notes = []
    for _ in range(2):
        note = from_order(h["sven"], d["order"])
        lines = body(note)["lines"][:1]
        lines[0]["quantity"] = "8"
        notes.append(suggest(h["leo"], put(h["sven"], note, lines).json()))
    results = []
    barrier = threading.Barrier(2)

    def run(name, note):
        barrier.wait()
        results.append(post(h[name], note).status_code)

    threads = [
        threading.Thread(target=run, args=(name, note))
        for name, note in zip(("lisa", "lars"), notes, strict=True)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [200, 409]
    line = order_detail(h["sven"], d["order"])["lines"][0]
    assert (line["delivered"], line["open_quantity"]) == ("8", "2")
