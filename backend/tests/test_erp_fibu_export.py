# ruff: noqa: F811 – Fixtures werden aus anderen Testmodulen übernommen
"""VAMIREO.erp 0.5.0: Export der Ausgangsrechnungen als DATEV-Buchungsstapel (Nr. 86).

Einstellungen, Debitorenkonto am Kunden, BU-Schlüssel am Steuersatz, Vorschau mit Problemen,
Exportlauf (EXTF 700, Windows-1252, CRLF), Aufteilung je Gegenkonto/Kostenstelle/Steuersatz mit
Gesamtrabatt, Gutschrift im Haben, kein doppelter Export, Zurücknehmen, Rechte und Audit ohne
Namen. Nur synthetische Daten.
"""

import hashlib
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models import AuditEvent, Role
from tests import factories as f
from tests.fibu_listen import fibu_listen
from tests.test_erp_angebote import SALES, TODAY, verkauf  # noqa: F401
from tests.test_erp_buchungen import API, lager  # noqa: F401
from tests.test_erp_rechnungen import COMPANY, INV, inv_body, issue, save


@pytest.fixture(autouse=True)
def _fibu_listen(db):
    """Sachkonten und Kostenstellen, die diese Tests verwenden (0.8.0, Nr. 89)."""
    fibu_listen(
        db,
        accounts=("8300", "8400"),
        cost_centers=("100", "200"),
    )


FIBU = f"{SALES}/fibu"
SETTINGS = {
    "consultant_number": 1001,
    "client_number": 4711,
    "account_length": 4,
    "fiscal_year_start": 1,
}
PERIOD = {"date_from": str(TODAY.replace(day=1)), "date_to": str(TODAY)}


def partner_body(partner, **changes):
    keep = {k: v for k, v in partner.items() if k not in ("id",)}
    keep.update(changes)
    return keep


def set_debtor(http, partner, value):
    return http.put(
        f"{API}/partners/{partner['id']}", json=partner_body(partner, debtor_account=value)
    )


def invoice(http, d, lines, **extra):
    created = http.post(INV, json={"partner_id": d["k"]["id"]})
    assert created.status_code == 201, created.text
    inv = save(http, created.json(), lines, **extra)
    assert inv.status_code == 200, inv.text
    return inv.json()


def line(item, rate, price, quantity="1", contra=None, cost=None):
    return {
        "kind": "item",
        "item_id": item["id"],
        "quantity": quantity,
        "unit_price": price,
        "tax_rate_id": rate["id"],
        "contra_account": contra,
        "cost_center": cost,
    }


def ready(d):
    """Firmendaten, DATEV-Einstellungen, Debitor 10001 für Kunde K, BU-Schlüssel nur für 7 %."""
    h = d["http"]
    assert h["erik"].put(f"{SALES}/company", json=COMPANY).status_code == 200
    assert h["leo"].put(f"{FIBU}/settings", json=SETTINGS).status_code == 200
    changed = set_debtor(h["leo"], d["k"], "10001")
    assert changed.status_code == 200, changed.text
    d["k"] = changed.json()
    bu = h["erik"].patch(f"{API}/tax-rates/{d['r7']['id']}", json={"datev_bu_key": "2"})
    assert bu.status_code == 200, bu.text


def parse(content):
    text = content.decode("cp1252")
    assert text.endswith("\r\n") and "\n" not in text.replace("\r\n", "")
    return [row.split(";") for row in text.split("\r\n")[:-1]]


def test_einstellungen_debitor_bu_und_rechte(verkauf, db):
    h, d = verkauf["http"], verkauf
    leo, erik, rita, sven, lisa = h["leo"], h["erik"], h["rita"], h["sven"], h["lisa"]
    empty = rita.get(f"{FIBU}/settings")
    assert empty.status_code == 200 and empty.json()["complete"] is False
    assert sven.get(f"{FIBU}/settings").status_code == 403
    assert lisa.get(f"{FIBU}/exports").status_code == 403
    assert rita.put(f"{FIBU}/settings", json=SETTINGS).status_code == 403
    for bad in (
        {"consultant_number": 999},
        {"client_number": 100000},
        {"account_length": 9},
        {"fiscal_year_start": 13},
    ):
        assert leo.put(f"{FIBU}/settings", json={**SETTINGS, **bad}).status_code == 422
    saved = erik.put(f"{FIBU}/settings", json={**SETTINGS, "fiscal_year_start": 7})
    assert saved.status_code == 200 and saved.json()["complete"] is True
    assert rita.get(f"{FIBU}/settings").json()["fiscal_year_start"] == 7
    # Debitorenkonto: Text, nur Ziffern, nicht mit 0 beginnend
    for bad in ("0815", "12a45", "123", "1234567890"):
        assert set_debtor(leo, d["k"], bad).status_code == 422, bad
    ok = set_debtor(leo, d["k"], " 10001 ")
    assert ok.status_code == 200 and ok.json()["debtor_account"] == "10001"
    assert set_debtor(leo, ok.json(), "").json()["debtor_account"] is None
    # BU-Schlüssel am Steuersatz: 1–4 Ziffern, leer = keiner; nur mit „Kataloge pflegen“
    rate = f"{API}/tax-rates/{d['r19']['id']}"
    assert erik.patch(rate, json={"datev_bu_key": "A1"}).status_code == 422
    assert erik.patch(rate, json={"datev_bu_key": "12345"}).status_code == 422
    assert sven.patch(rate, json={"datev_bu_key": "3"}).status_code == 403
    assert erik.patch(rate, json={"datev_bu_key": "3"}).json()["datev_bu_key"] == "3"
    assert erik.patch(rate, json={"datev_bu_key": ""}).json()["datev_bu_key"] is None
    events = db.execute(select(AuditEvent).where(AuditEvent.action.like("erp.fibu.%"))).scalars()
    assert [e.action for e in events] == ["erp.fibu.settings_changed"]


def test_exportlauf_buchungsstapel(verkauf, db):
    h, d = verkauf["http"], verkauf
    sven, leo, rita = h["sven"], h["leo"], h["rita"]
    assert leo.post(f"{FIBU}/exports", json=PERIOD).status_code == 409  # nicht eingerichtet
    ready(d)
    inv = invoice(
        sven,
        d,
        [
            line(d["a"], d["r7"], "10", "3", contra="8300"),
            line(d["b"], d["r19"], "20", "2", contra="8400", cost="100"),
            line(d["b"], d["r19"], "10", "1", contra="8400", cost="200"),
        ],
        discount_percent="10",
    )
    done = issue(sven, inv)
    assert done.status_code == 200, done.text
    inv = done.json()
    gross = Decimal(inv["totals"]["gross_total"])

    pre = rita.get(f"{FIBU}/preview", params=PERIOD)
    assert pre.status_code == 200, pre.text
    pre = pre.json()
    assert (pre["ready"], pre["blocked"], pre["rows"], pre["already_exported"]) == (1, 0, 3, 0)
    (entry,) = pre["entries"]
    assert entry["problems"] == [] and Decimal(pre["balance"]) == gross
    amounts = sorted(
        (b["contra"], b["cost_center"], b["bu_key"], Decimal(b["amount"]))
        for b in entry["bookings"]
    )
    # 7 %: 30 − 10 % = 27 netto → 28,89 brutto; 19 %: 50 − 10 % = 45 → 53,55 im Verhältnis 40:10
    assert amounts == [
        ("8300", None, "2", Decimal("28.89")),
        ("8400", "100", None, Decimal("42.84")),
        ("8400", "200", None, Decimal("10.71")),
    ]
    assert sum(a[3] for a in amounts) == gross

    assert rita.post(f"{FIBU}/exports", json=PERIOD).status_code == 403
    created = leo.post(f"{FIBU}/exports", json=PERIOD)
    assert created.status_code == 201, created.text
    run = created.json()["export"]
    assert run["number"] == f"FE-{TODAY.year}-00001"
    assert (run["invoice_count"], run["row_count"], Decimal(run["balance"])) == (1, 3, gross)
    file = rita.get(f"{FIBU}/exports/{run['id']}/file")
    assert file.status_code == 200
    assert file.headers["content-type"].startswith("text/csv; charset=windows-1252")
    assert hashlib.sha256(file.content).hexdigest() == run["sha256"]
    head, columns, *rows = parse(file.content)
    assert head[:5] == ['"EXTF"', "700", "21", '"Buchungsstapel"', "13"] and len(head) == 31
    assert head[10:16] == [
        "1001",
        "4711",
        f"{TODAY.year}0101",
        "4",
        TODAY.replace(day=1).strftime("%Y%m%d"),
        TODAY.strftime("%Y%m%d"),
    ]
    assert len(columns) == 125 and columns[36] == "KOST1 - Kostenstelle"
    assert len(rows) == 3 and all(len(r) == 125 for r in rows)
    first = rows[0]
    assert first[:3] == ["28,89", '"S"', '"EUR"']
    assert (first[6], first[7], first[8]) == ("10001", "8300", '"2"')
    assert first[9] == TODAY.strftime("%d%m") and first[10] == f'"{inv["invoice_number"]}"'
    assert first[13].startswith(f'"Rechnung {inv["invoice_number"]} Weltladen')
    assert {r[36] for r in rows} == {"", '"100"', '"200"'}
    assert sum(Decimal(r[0].replace(",", ".")) for r in rows) == gross
    # kein doppelter Export; erneutes Herunterladen liefert dieselbe Datei
    assert leo.post(f"{FIBU}/exports", json=PERIOD).status_code == 409
    again = rita.get(f"{FIBU}/exports/{run['id']}/file").content
    assert again == file.content
    assert rita.get(f"{FIBU}/preview", params=PERIOD).json()["already_exported"] == 1

    # Gutschrift: Haben auf dem Debitor
    credit = sven.post(f"{INV}/{inv['id']}/credit").json()
    first_line = next(x for x in inv_body(credit)["lines"] if x.get("item_id") == d["a"]["id"])
    credit = save(sven, credit, [{**first_line, "quantity": "1", "contra_account": "8300"}])
    assert credit.status_code == 200, credit.text
    credit = issue(sven, credit.json())
    assert credit.status_code == 200, credit.text
    second = leo.post(f"{FIBU}/exports", json=PERIOD)
    assert second.status_code == 201, second.text
    second = second.json()["export"]
    assert Decimal(second["balance"]) < 0
    (_, _, row) = parse(rita.get(f"{FIBU}/exports/{second['id']}/file").content)
    assert row[1] == '"H"' and row[13].startswith('"Gutschrift')
    assert [x["number"] for x in rita.get(f"{FIBU}/exports").json()] == [
        f"FE-{TODAY.year}-00002",
        f"FE-{TODAY.year}-00001",
    ]
    # Audit nur mit Anzahlen und Summen, ohne Kundennamen
    events = list(
        db.execute(select(AuditEvent).where(AuditEvent.action.like("erp.fibu.%"))).scalars()
    )
    assert {e.action for e in events} >= {"erp.fibu.exported", "erp.fibu.downloaded"}
    assert not any("Weltladen" in str(e.details) for e in events)


def test_probleme_zeitraum_und_zuruecknehmen(verkauf, db, make_client):
    h, d = verkauf["http"], verkauf
    sven, leo = h["sven"], h["leo"]
    ready(d)
    ok = invoice(sven, d, [line(d["a"], d["r7"], "10", contra="8300")])
    assert issue(sven, ok).status_code == 200
    missing = invoice(sven, d, [line(d["b"], d["r19"], "5")])  # ohne Gegenkonto
    missing = issue(sven, missing)
    assert missing.status_code == 200, missing.text
    missing = missing.json()
    filled = leo.put(
        f"{API}/partners/{d['p']['id']}",
        json=partner_body(
            leo.get(f"{API}/partners/{d['p']['id']}").json(),
            postal_code="06484",
            city="Musterstadt",
            payment_terms_id=d["k"]["payment_terms_id"],
        ),
    )
    assert filled.status_code == 200, filled.text
    d["p"] = filled.json()
    other = sven.post(INV, json={"partner_id": d["p"]["id"]}).json()  # Kunde ohne Debitor
    other = save(sven, other, [line(d["a"], d["r7"], "4", contra="8300")]).json()
    done = issue(sven, other)
    assert done.status_code == 200, done.text
    draft = invoice(sven, d, [line(d["a"], d["r7"], "1", contra="8300")])  # Entwurf: nie dabei

    pre = leo.get(f"{FIBU}/preview", params=PERIOD).json()
    assert (pre["ready"], pre["blocked"]) == (1, 2)
    problems = {e["invoice_number"]: e["problems"] for e in pre["entries"]}
    assert draft["id"] not in {e["invoice_id"] for e in pre["entries"]}
    assert any("Gegenkonto fehlt" in p for p in problems[missing["invoice_number"]])
    texts = [p for e in pre["entries"] for p in e["problems"]]
    assert any("Debitorenkonto" in p for p in texts)
    # Zeitraum: nicht in der Zukunft, nur ein Wirtschaftsjahr, Beginn vor Ende
    future = {"date_from": PERIOD["date_from"], "date_to": str(TODAY + timedelta(days=1))}
    assert leo.get(f"{FIBU}/preview", params=future).status_code == 422
    across = {"date_from": str(date(TODAY.year - 1, 12, 1)), "date_to": str(TODAY)}
    assert leo.get(f"{FIBU}/preview", params=across).status_code == 422
    assert leo.post(f"{FIBU}/exports", json=across).status_code == 422
    turned = {"date_from": PERIOD["date_to"], "date_to": PERIOD["date_from"]}
    if turned["date_from"] != turned["date_to"]:
        assert leo.get(f"{FIBU}/preview", params=turned).status_code == 422

    created = leo.post(f"{FIBU}/exports", json=PERIOD).json()
    assert (created["export"]["invoice_count"], created["skipped"]) == (1, 2)
    # Debitorenkonto mit falscher Länge (Sachkontenlänge 4 → 5 Stellen)
    assert set_debtor(leo, d["p"], "100001").status_code == 200
    pre = leo.get(f"{FIBU}/preview", params=PERIOD).json()
    assert any("5 Stellen" in p for e in pre["entries"] for p in e["problems"])

    # Zurücknehmen: Belege werden wieder exportierbar
    run_id = created["export"]["id"]
    f.user(db, "sina", Role.ERP_SALES)
    sina = make_client()
    f.login(sina, "sina")
    assert sina.delete(f"{FIBU}/exports/{run_id}").status_code == 403
    assert h["rita"].delete(f"{FIBU}/exports/{run_id}").status_code == 403
    assert leo.delete(f"{FIBU}/exports/{run_id}").status_code == 204
    assert leo.get(f"{FIBU}/exports/{run_id}/file").status_code == 404
    assert leo.get(f"{FIBU}/preview", params=PERIOD).json()["ready"] == 1
    again = leo.post(f"{FIBU}/exports", json=PERIOD).json()["export"]
    assert again["number"] == f"FE-{TODAY.year}-00002"  # Nummer wird nicht wiederverwendet
    actions = [
        e.action
        for e in db.execute(
            select(AuditEvent)
            .where(AuditEvent.action.like("erp.fibu.%"))
            .order_by(AuditEvent.occurred_at)
        ).scalars()
    ]
    assert "erp.fibu.reverted" in actions
