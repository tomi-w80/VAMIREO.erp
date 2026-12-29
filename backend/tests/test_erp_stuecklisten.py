"""VAMIREO.erp 0.23.0: Stücklisten, Bedarfsrechnung, Etiketten und Bestandsliste als PDF.

Pflichtenheft ERP: BOM-001 … BOM-007, ART-007, AT-07, AT-08, AT-10.
"""

import base64
import re
import zlib
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.erp.models import ErpUnit
from app.models import AuditEvent
from tests.test_erp_buchungen import API, book, get_or_create, lager  # noqa: F401


def pdf_text(content: bytes) -> str:
    """Rohtext aller (ggf. komprimierten) Inhaltsströme – reicht zum Suchen nach Texten."""
    out = []
    for raw in re.findall(rb"stream\r?\n(.*?)\s*endstream", content, re.S):
        data = raw.strip()
        if data.endswith(b"~>"):  # ReportLab: ASCII85, dann Flate
            data = base64.a85decode(data[:-2].replace(b"\n", b""))
        try:
            out.append(zlib.decompress(data).decode("latin-1"))
        except zlib.error:
            out.append(data.decode("latin-1"))
    return "\n".join(out)


def page_count(content: bytes) -> int:
    return len(re.findall(rb"/Type /Page\b", content))


@pytest.fixture
def bom_data(lager, db):  # noqa: F811
    """A (Fertigteil) ← B (Halbfertig) ← C (Halbfertig) ← Rohstoffe (AT-07)."""
    lead = lager["http"]["leo"]
    kg = db.execute(select(ErpUnit).where(ErpUnit.code == "kg")).scalar_one()
    stk = db.execute(select(ErpUnit).where(ErpUnit.code == "Stk")).scalar_one()
    g = get_or_create(
        db, ErpUnit, {"code": "g"}, name="Gramm", dimension="mass", factor=Decimal("0.001")
    )

    def item(number, kind, unit, name2=None):
        body = {"item_number": number, "name1": f"Artikel {number}", "item_type": kind}
        body["unit_id"] = str(unit.id)
        if name2:
            body["name2"] = name2
        resp = lead.post(f"{API}/items", json=body)
        assert resp.status_code == 201, resp.text
        return resp.json()

    items = {
        "A": item("A-100", "manufactured", stk, "Geschenkkarton"),
        "B": item("B-200", "semi_finished", stk),
        "C": item("C-300", "semi_finished", kg),
        "ROH": lager["item"],  # Rohkaffee, kg, Einkaufsteil
        "BEUTEL": lager["beutel"],  # Stück, Verbrauchsmaterial
    }
    return {**lager, "items": items, "kg": kg, "stk": stk, "g": g}


def create(http, head, lines, base="1"):
    body = {
        "item_id": head["id"],
        "base_quantity": base,
        "lines": [{"component_id": c["id"], "quantity": str(q), **extra} for c, q, extra in lines],
    }
    return http.post(f"{API}/boms", json=body)


def release(http, bom):
    return http.post(f"{API}/boms/{bom['id']}/release")


def build_chain(d):
    """A: 2 B + 1 Beutel · B: 0,5 kg C · C (Bezug 10 kg): 10 500 g Rohkaffee mit 5 % Ausschuss."""
    lead, i = d["http"]["leo"], d["items"]
    c = create(
        lead,
        i["C"],
        [(i["ROH"], "10500", {"unit_id": str(d["g"].id), "scrap_percent": "5"})],
        base="10",
    ).json()
    b = create(lead, i["B"], [(i["C"], "0.5", {})]).json()
    a = create(lead, i["A"], [(i["B"], 2, {}), (i["BEUTEL"], 1, {})]).json()
    for bom in (c, b, a):
        assert release(lead, bom).status_code == 200
    return a, b, c


def explode(http, item, quantity, **params):
    query = {"item_id": item["id"], "quantity": str(quantity), **params}
    return http.get(f"{API}/boms/explode", params=query)


def row(summary, number):
    return next(r for r in summary if r["item_number"] == number)


def test_at07_three_level_explosion(bom_data):
    """AT-07: Auflösung über drei Stufen inklusive Einheitenumrechnung und Ausschuss."""
    lead = bom_data["http"]["leo"]
    build_chain(bom_data)
    resp = explode(lead, bom_data["items"]["A"], 10)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    levels = [(r["level"], r["item_number"], r["required"]) for r in data["tree"]]
    # 10 A → 20 B → 10 kg C → 10 kg × 1,05 Rohkaffee (10 500 g je 10 kg mit 5 % Zuschlag)
    assert levels == [
        (1, "B-200", "20"),
        (2, "C-300", "10"),
        (3, "KAFFEE-ROH-01", "11.025"),
        (1, "BEUTEL-250", "10"),
    ]
    roh = row(data["summary"], "KAFFEE-ROH-01")
    assert roh["available"] == "0" and roh["shortage"] == "11.025" and roh["action"] == "buy"
    assert row(data["summary"], "B-200")["action"] == "make"
    assert data["warnings"] == []


def test_at10_existing_semi_finished_stock_is_used_once(bom_data):
    """AT-10: 20 Halbfertigteile nötig, 8 frei lagernd → nur 12 fertigen, Rohstoff nur dafür."""
    h, b, i = bom_data["http"], bom_data["bins"], bom_data["items"]
    build_chain(bom_data)
    assert book(h["leo"], "initial", i["B"], b["ROH/STANDARD"], 8).status_code == 201
    data = explode(h["leo"], i["A"], 10).json()
    first = data["tree"][0]
    assert (first["required"], first["from_stock"], first["to_make"]) == ("20", "8", "12")
    assert row(data["summary"], "C-300")["required"] == "6"
    assert row(data["summary"], "KAFFEE-ROH-01")["required"] == "6.615"
    # Ohne Bestandsnutzung: alles selbst fertigen
    full = explode(h["leo"], i["A"], 10, use_stock="false").json()
    assert full["tree"][0]["to_make"] == "20"
    assert row(full["summary"], "KAFFEE-ROH-01")["required"] == "11.025"


def test_stock_in_explosion_respects_warehouse_scope(bom_data):
    """Bestand nur aus sichtbaren Lagern; Sperrlager zählt nicht (BOM-006, AUTH-ERP-003)."""
    h, b, i = bom_data["http"], bom_data["bins"], bom_data["items"]
    build_chain(bom_data)
    book(h["leo"], "initial", i["ROH"], b["FW/STANDARD"], 50)  # FW: Lisa nicht zugeordnet
    book(h["leo"], "initial", i["ROH"], b["SPERR/STANDARD"], 50)
    book(h["leo"], "initial", i["ROH"], b["ROH/STANDARD"], 4)
    lisa = explode(h["lisa"], i["A"], 10).json()
    assert row(lisa["summary"], "KAFFEE-ROH-01")["available"] == "4"
    lead = explode(h["leo"], i["A"], 10).json()
    assert row(lead["summary"], "KAFFEE-ROH-01")["available"] == "54"
    assert row(lead["summary"], "KAFFEE-ROH-01")["action"] == "none"


def test_at08_cycles_and_self_reference_are_refused(bom_data):
    """AT-08: A → B → A wird mit verständlicher Meldung abgewiesen; Selbstbezug ebenso."""
    lead, i = bom_data["http"]["leo"], bom_data["items"]
    own = create(lead, i["A"], [(i["A"], 1, {})])
    assert own.status_code == 422 and "selbst" in own.json()["detail"]
    b = create(lead, i["B"], [(i["A"], 1, {})]).json()
    assert release(lead, b).status_code == 200
    # Entwurf A mit B: Kreis über die freigegebene Stückliste von B
    cyc = create(lead, i["A"], [(i["B"], 1, {})])
    assert cyc.status_code == 422
    assert cyc.json()["detail"] == "Kreisbezug: A-100 → B-200 → A-100"
    # Beide als Entwurf: Speichern geht, Freigabe des zweiten wird blockiert
    lead.post(f"{API}/boms/{b['id']}/obsolete")
    a = create(lead, i["A"], [(i["B"], 1, {})]).json()
    b2 = lead.post(f"{API}/boms/{b['id']}/copy").json()
    assert release(lead, a).status_code == 200
    blocked = release(lead, b2)
    assert blocked.status_code == 422
    assert "Kreisbezug: B-200 → A-100 → B-200" in blocked.json()["detail"]
    assert lead.get(f"{API}/boms/{b2['id']}").json()["status"] == "draft"


def test_units_heads_and_line_rules(bom_data):
    """Ungültige Einheiten, Kopfartikel ohne Fertigung, doppelte Komponenten (BOM-004)."""
    lead, i, d = bom_data["http"]["leo"], bom_data["items"], bom_data
    wrong_unit = create(lead, i["A"], [(i["ROH"], 1, {"unit_id": str(d["stk"].id)})])
    assert wrong_unit.status_code == 422 and "passt nicht" in wrong_unit.json()["detail"]
    purchased = create(lead, i["ROH"], [(i["BEUTEL"], 1, {})])
    assert purchased.status_code == 422
    twice = create(lead, i["A"], [(i["BEUTEL"], 1, {}), (i["BEUTEL"], 2, {})])
    assert twice.status_code == 422 and "bereits" in twice.json()["detail"]
    scrap = create(lead, i["A"], [(i["BEUTEL"], 1, {"scrap_percent": "100"})])
    assert scrap.status_code == 422
    zero = create(lead, i["A"], [(i["BEUTEL"], 0, {})])
    assert zero.status_code == 422
    empty = create(lead, i["A"], []).json()
    assert release(lead, empty).status_code == 422


def test_versions_status_and_immutability(bom_data, db):
    """BOM-005: eine freigegebene Version je Artikel; Freigegebenes ist unveränderlich."""
    lead, i = bom_data["http"]["leo"], bom_data["items"]
    v1 = create(lead, i["A"], [(i["BEUTEL"], 1, {})]).json()
    assert v1["version"] == 1 and v1["status"] == "draft" and v1["can_edit"]
    changed = lead.put(
        f"{API}/boms/{v1['id']}",
        json={
            "base_quantity": "2",
            "lines": [{"component_id": i["BEUTEL"]["id"], "quantity": "3"}],
        },
    )
    assert changed.status_code == 200 and changed.json()["lines"][0]["quantity"] == "3"
    assert release(lead, v1).status_code == 200
    locked = lead.put(f"{API}/boms/{v1['id']}", json={"lines": []})
    assert locked.status_code == 409
    assert lead.delete(f"{API}/boms/{v1['id']}").status_code == 409
    v2 = lead.post(f"{API}/boms/{v1['id']}/copy").json()
    assert v2["version"] == 2 and v2["base_quantity"] == "2" and len(v2["lines"]) == 1
    assert release(lead, v2).status_code == 200
    assert lead.get(f"{API}/boms/{v1['id']}").json()["status"] == "obsolete"
    current = lead.get(f"{API}/boms", params={"item_id": i["A"]["id"]}).json()
    assert [(b["version"], b["status"]) for b in current] == [(2, "released")]
    every = lead.get(f"{API}/boms", params={"item_id": i["A"]["id"], "status": "obsolete"})
    assert [b["version"] for b in every.json()] == [1]
    # Verwendungsnachweis
    used = lead.get(f"{API}/boms", params={"component_id": i["BEUTEL"]["id"]}).json()
    assert [b["item_number"] for b in used] == ["A-100"]
    # Entwurf löschen
    v3 = lead.post(f"{API}/boms/{v2['id']}/copy").json()
    assert lead.delete(f"{API}/boms/{v3['id']}").status_code == 204
    assert lead.get(f"{API}/boms/{v3['id']}").status_code == 404
    actions = set(db.execute(select(AuditEvent.action)).scalars())
    assert {"erp.bom.created", "erp.bom.released", "erp.bom.deleted"} <= actions


def test_bom_rights(bom_data):
    """Default deny: Lager liest nur, ERP-Admin pflegt ohne Freigabe, Doku-Rollen nichts."""
    h, i = bom_data["http"], bom_data["items"]
    bom = create(h["erik"], i["A"], [(i["BEUTEL"], 1, {})])
    assert bom.status_code == 201
    bom = bom.json()
    assert release(h["erik"], bom).status_code == 403
    assert create(h["lisa"], i["A"], [(i["BEUTEL"], 1, {})]).status_code == 403
    assert h["lisa"].get(f"{API}/boms/{bom['id']}").status_code == 200
    assert h["rita"].get(f"{API}/boms").status_code == 200
    for name in ("anna", "org"):
        assert h[name].get(f"{API}/boms").status_code == 403
        assert h[name].get(f"{API}/boms/{bom['id']}").status_code == 403
        assert explode(h[name], i["A"], 1).status_code == 403
    assert release(h["leo"], bom).status_code == 200
    assert h["lisa"].post(f"{API}/boms/{bom['id']}/obsolete").status_code == 403
    missing = explode(h["leo"], i["B"], 1)
    assert missing.status_code == 422 and "keine freigegebene" in missing.json()["detail"]


def test_item_labels_pdf(bom_data):
    """ART-007: QR-Code mit Artikelnummer, Bezeichnung 1 und 2; Anzahl, Format, Start."""
    h, i = bom_data["http"], bom_data["items"]
    formats = h["lisa"].get(f"{API}/labels/formats").json()
    assert {f["key"] for f in formats} == {
        "a4-3x8",
        "a4-2x4",
        "roll-100x50",
        "carton-a6",
        "carton-100x150",
        "carton-a4-2x2",
    }
    assert {f["key"] for f in formats if f["carton"]} == {
        "carton-a6",
        "carton-100x150",
        "carton-a4-2x2",
    }
    resp = h["lisa"].get(
        f"{API}/labels/items.pdf",
        params={"items": [f"{i['A']['id']}:3"], "format": "a4-3x8"},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content.startswith(b"%PDF")
    text = pdf_text(resp.content)
    assert text.count("(A-100)") == 3 and "Artikel A-100" in text and "Geschenkkarton" in text
    # Startposition 24 auf dem 3×8-Bogen: zweites Etikett beginnt eine neue Seite
    two = h["lisa"].get(
        f"{API}/labels/items.pdf", params={"items": [f"{i['A']['id']}:2"], "start": "24"}
    )
    assert page_count(two.content) == 2
    roll = h["lisa"].get(
        f"{API}/labels/items.pdf",
        params={"items": [i["A"]["id"], f"{i['B']['id']}:2"], "format": "roll-100x50"},
    )
    assert page_count(roll.content) == 3


def test_item_labels_refusals(bom_data):
    h, i = bom_data["http"], bom_data["items"]
    url = f"{API}/labels/items.pdf"
    ok = {"items": [i["A"]["id"]]}
    assert h["anna"].get(url, params=ok).status_code == 403
    assert h["lisa"].get(url, params={"items": ["kein-uuid"]}).status_code == 422
    assert h["lisa"].get(url, params={"items": [f"{i['A']['id']}:0"]}).status_code == 422
    assert h["lisa"].get(url, params={**ok, "format": "a5"}).status_code == 422
    assert h["lisa"].get(url, params={**ok, "start": "25"}).status_code == 422
    assert h["lisa"].get(url, params={"items": [f"{i['A']['id']}:501"]}).status_code == 422
    missing = "00000000-0000-0000-0000-000000000000"
    assert h["lisa"].get(url, params={"items": [missing]}).status_code == 404


def test_stock_report_pdf_respects_scope(bom_data, db):
    """Bestandsliste als PDF: gleiche Filter und Lagergrenzen wie die Übersicht."""
    h, b, i = bom_data["http"], bom_data["bins"], bom_data["items"]
    book(h["leo"], "initial", i["ROH"], b["ROH/STANDARD"], 1234.5)
    book(h["leo"], "initial", i["BEUTEL"], b["FW/STANDARD"], 7)
    resp = h["lisa"].get(f"{API}/stock/report.pdf")
    assert resp.status_code == 200 and resp.content.startswith(b"%PDF")
    text = pdf_text(resp.content)
    assert "KAFFEE-ROH-01" in text and "1.234,5" in text
    assert "BEUTEL-250" not in text  # Lager FW ist Lisa nicht zugeordnet
    lead = pdf_text(h["leo"].get(f"{API}/stock/report.pdf").content)
    assert "BEUTEL-250" in lead
    low = pdf_text(h["leo"].get(f"{API}/stock/report.pdf", params={"below_min": "true"}).content)
    assert "KAFFEE-ROH-01" not in low  # 1.234,5 kg über Meldebestand 100
    fw = bom_data["wh"]["FW"]["id"]
    assert h["lisa"].get(f"{API}/stock/report.pdf", params={"warehouse_id": fw}).status_code == 404
    assert h["anna"].get(f"{API}/stock/report.pdf").status_code == 403
    actions = list(db.execute(select(AuditEvent.action)).scalars())
    assert "erp.stock.report_exported" in actions
