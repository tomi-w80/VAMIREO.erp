"""Synthetische Demodaten für die Handbuch-Bildschirmfotos (tools/handbuch-bilder.cjs).

Nur für eine leere Entwicklungs- oder Demo-Datenbank, NIE für Produktion (CLAUDE.md: nur
synthetische Daten). Legt nach ``python -m app.cli seed-demo`` eine kleine Rösterei an – Artikel,
Lager, Einkauf, Chargen, Rösten, Fertigung, Verkauf mit Lieferscheinen, Retouren, Rechnungen,
Formulare, Arbeitsgruppen und Lohnanteile. Alle Fachdaten laufen über die Schnittstelle, mit
denselben Prüfungen wie in der Oberfläche. Dazu Versandaufträge der E-Mail-Warteschlange in
verschiedenen Zuständen (Bild „E-Mail-Versand“).

Für die Bilder der Windows-Anmeldung erhält demo.admin zusätzlich die Verzeichnisadministration.
Ist ``LH_KERBEROS_KEYTAB`` gesetzt, wird dort eine **synthetische** Keytab mit Zufallsschlüsseln für
``HTTP/erp.vamireo.example@VAMIREO.EXAMPLE`` angelegt – sie passt zu keinem echten Dienstkonto.

    cd backend
    LH_DATABASE_URL=postgresql+psycopg://…/vamireo_erp_demo alembic upgrade head
    LH_DATABASE_URL=… python -m app.cli seed-demo
    LH_DATABASE_URL=… python ../tools/handbuch_demodaten.py

Konten (Passwort wie seed-demo): lisa.lager (Lager), leo.leitung (Lagerleitung), erik.erp
(ERP-Administration), sven.verkauf (Auftragsbearbeitung), rita.revision (ERP-Revision),
demo.admin (Systemadministration).
"""

import os
import struct
import sys
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

os.environ.setdefault("LH_COOKIE_SECURE", "false")  # TestClient spricht http://testserver
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app import __version__  # noqa: E402
from app.cli import DEMO_PASSWORD  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.db.session import get_sessionmaker  # noqa: E402
from app.erp.models import ErpItem  # noqa: E402
from app.files import organization as ORG  # noqa: E402
from app.mail import version_notice  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import AppSetting, MailJob, Role, User, UserRole  # noqa: E402
from app.worker import SEEN_SETTING  # noqa: E402

API = "/api/erp/v1"
TODAY = date.today()

#: Zustand, Versuche, Fehlerkategorie, Grund – je Empfänger ein Auftrag
JOBS = (
    ("sent", 1, None, None),
    ("sent", 1, None, None),
    ("suppressed", 0, None, "not_recipient"),
    ("pending", 2, "timeout", None),
    ("failed", 1, "recipient_refused", None),
    ("review", 1, None, None),
)


class Fail(RuntimeError):
    pass


def call(http, method, url, ok=(200, 201), **kw):  # noqa: ANN001, ANN201
    response = http.request(method, url, **kw)
    if response.status_code not in ok:
        raise Fail(f"{method} {url}: {response.status_code} {response.text[:400]}")
    return response.json() if response.content else None


def users() -> None:
    with get_sessionmaker()() as db:
        names = set(db.execute(select(User.username)).scalars())
    missing = {"demo.admin", "erik.erp", "leo.leitung", "lisa.lager", "sven.verkauf"} - names
    if missing:
        raise Fail("Zuerst `python -m app.cli seed-demo` ausführen.")


def login(app, username: str) -> TestClient:  # noqa: ANN001
    http = TestClient(app)
    r = http.post("/api/auth/login", json={"username": username, "password": DEMO_PASSWORD})
    if r.status_code != 200:
        raise Fail(f"Anmeldung {username}: {r.text}")
    http.headers["X-CSRF-Token"] = r.json()["csrf_token"]
    return http


# ======================================================================= VAMIREO.erp


def erp(app) -> None:  # noqa: ANN001, PLR0915
    with get_sessionmaker()() as db:
        if db.execute(select(ErpItem.id).limit(1)).first():
            raise Fail("Die Handbuch-Demodaten sind bereits vorhanden.")
        admin = db.execute(select(User).where(User.username == "demo.admin")).scalar_one()
        ORG.put(db, ORG.ORG_NAME, "Lebenshilfe Musterkreis gGmbH", admin.id)
        db.commit()
    erik, leo = login(app, "erik.erp"), login(app, "leo.leitung")
    lisa, sven = login(app, "lisa.lager"), login(app, "sven.verkauf")

    units = {u["code"]: u["id"] for u in call(erik, "GET", f"{API}/units")}
    rates = {r["rate"].split(".")[0]: r["id"] for r in call(erik, "GET", f"{API}/tax-rates")}
    if "7" not in rates:
        rates["7"] = call(
            erik, "POST", f"{API}/tax-rates", json={"name": "Ermäßigt 7 %", "rate": "7"}
        )["id"]
    if "19" not in rates:
        rates["19"] = call(
            erik, "POST", f"{API}/tax-rates", json={"name": "Regelsatz 19 %", "rate": "19"}
        )["id"]
    groups = {
        name: call(erik, "POST", f"{API}/item-groups", json={"name": name})["id"]
        for name in ("Kaffee", "Verpackung")
    }
    resale = call(
        leo, "POST", f"{API}/price-groups", json={"name": "Wiederverkäufer", "kind": "sale"}
    )
    # „Kundenpreis“ aus den Grunddaten ist seit 0.3.2 Standard-Preisgruppe (Migration 0003, Nr. 84)
    terms = {
        kind: call(erik, "POST", f"{API}/partner-terms", json={"kind": kind, "name": name})["id"]
        for kind, name in (
            ("payment_terms", "30 Tage netto"),
            ("shipping_terms", "frei Haus"),
            ("payment_method", "Überweisung"),
        )
    }

    # ------------------------------------------------------------ Lager
    site = call(erik, "POST", f"{API}/sites", json={"name": "Werkstatt Musterstadt"})
    wh = {}
    for code, name, kind in (
        ("ROH", "Rohwarenlager", "normal"),
        ("PROD", "Rösterei", "production"),
        ("FW", "Fertigwarenlager", "normal"),
        ("SPERR", "Sperrlager", "quarantine"),
        ("AUS", "Ausschuss", "scrap"),
        ("BIO", "Biolager Rohkaffee", "normal"),
    ):
        wh[code] = call(
            erik,
            "POST",
            f"{API}/warehouses",
            json={
                "site_id": site["id"],
                "code": code,
                "name": name,
                "kind": kind,
                # Biolager (0.37.3): nur Bio-Artikel, Bio-Artikel nur hierhin
                "is_organic": code == "BIO",
            },
        )
    # Lagerplätze mit Bezeichnung (Reiter „Lagerplätze“, 0.37.4)
    for code, name in (("A-01", "Regal A, Fach 1"), ("A-02", "Regal A, Fach 2"), ("B-01", None)):
        wh["ROH"] = call(
            erik,
            "POST",
            f"{API}/warehouses/{wh['ROH']['id']}/bins",
            json={"code": code, "name": name},
        )
    wh["FW"] = call(
        erik,
        "POST",
        f"{API}/warehouses/{wh['FW']['id']}/bins",
        json={"code": "R-01", "name": "Versandregal"},
    )
    bins = {f"{c}/{b['code']}": b["id"] for c, w in wh.items() for b in w["bins"]}
    assigned = {u["username"]: u["user_id"] for u in call(erik, "GET", f"{API}/assignments")}
    call(
        erik,
        "PUT",
        f"{API}/assignments/{assigned['lisa.lager']}",
        json={"warehouse_ids": [w["id"] for w in wh.values()]},
    )
    # Auftragsbearbeitung liefert aus dem Fertigwarenlager (Lieferscheine, 0.35.0) und bucht
    # Retouren ins Sperrlager (0.36.1)
    call(
        erik,
        "PUT",
        f"{API}/assignments/{assigned['sven.verkauf']}",
        json={"warehouse_ids": [wh["FW"]["id"], wh["SPERR"]["id"]]},
    )

    # ------------------------------------------------------------ Partner
    def partner(**body):  # noqa: ANN003, ANN202
        return call(leo, "POST", f"{API}/partners", json=body)

    importer = partner(
        partner_number="70001",
        name="Kaffeeimport Beispiel GmbH",
        is_supplier=True,
        email="bestellung@example.org",
        street="Hafenstraße",
        house_number="12",
        postal_code="20457",
        city="Hamburg",
        payment_terms_id=terms["payment_terms"],
        shipping_terms_id=terms["shipping_terms"],
        payment_method_id=terms["payment_method"],
    )
    packer = partner(
        partner_number="70002",
        name="Verpackung Muster KG",
        is_supplier=True,
        email="einkauf@example.org",
        street="Industrieweg",
        house_number="4",
        postal_code="06484",
        city="Musterstadt",
        payment_terms_id=terms["payment_terms"],
    )
    shop = partner(
        partner_number="10001",
        name="Weltladen Musterstadt",
        is_customer=True,
        debtor_account="10001",  # Fibu-Export (0.5.0); das Café hat keins
        street="Markt",
        house_number="3",
        postal_code="06484",
        city="Musterstadt",
        price_group_id=resale["id"],
        payment_terms_id=terms["payment_terms"],
        shipping_terms_id=terms["shipping_terms"],
    )
    call(
        sven,
        "POST",
        f"{API}/partners/{shop['id']}/contacts",
        json={
            "salutation": "Frau",
            "first_name": "Erika",
            "last_name": "Beispiel",
            "function": "Einkauf",
            "email": "einkauf@weltladen.example.org",
            "is_primary": True,
        },
    )
    call(  # Reiter „Lieferanschriften“ im Handbuch (0.37.2)
        sven,
        "POST",
        f"{API}/partners/{shop['id']}/addresses",
        json={
            "label": "Lager Weltladen",
            "name": "Weltladen Musterstadt",
            "name2": "Warenannahme",
            "street": "Industrieweg",
            "house_number": "8",
            "postal_code": "06484",
            "city": "Musterstadt",
            "note": "Anlieferung Mo–Fr 8–12 Uhr",
            "is_default": True,
        },
    )
    cafe = partner(
        partner_number="10002",
        name="Café am Markt",
        is_customer=True,
        street="Markt",
        house_number="7",
        postal_code="06484",
        city="Musterstadt",
        payment_terms_id=terms["payment_terms"],  # E-Rechnung braucht sie (0.37.1)
    )

    # ------------------------------------------------------------ Arbeitsgruppen (0.36.0)
    def work_group(name, cost_center=None):  # noqa: ANN001, ANN202
        body = {"name": name, "cost_center": cost_center}
        return call(erik, "POST", f"{API}/work-groups", json=body)["id"]

    roastery = work_group("Rösterei", "0815")
    packing_group = work_group("Verpackung", "0816")
    work_group("Montage", "0820")
    old = work_group("Gartenpflege")
    call(
        erik,
        "PUT",
        f"{API}/work-groups/{old}",
        json={"name": "Gartenpflege", "cost_center": None, "is_active": False},
    )

    # ------------------------------------------------------------ Artikel
    def item(number, name, kind, unit, **extra):  # noqa: ANN001, ANN003, ANN202
        return call(
            leo,
            "POST",
            f"{API}/items",
            json={
                "item_number": number,
                "name1": name,
                "item_type": kind,
                "unit_id": units[unit],
                **extra,
            },
        )

    sack = {"pack_quantity": "60", "pack_unit_id": units["Sack"]}
    arabica = item(
        "100010",
        "Rohkaffee Arabica",
        "purchased",
        "kg",
        name2="Brasilien, Santos",
        group_id=groups["Kaffee"],
        lot_managed=True,
        min_stock="100",
        target_stock="300",
        tax_rate_id=rates["7"],
        **sack,
    )
    robusta = item(
        "100011",
        "Rohkaffee Robusta",
        "purchased",
        "kg",
        name2="Indien",
        group_id=groups["Kaffee"],
        lot_managed=True,
        min_stock="60",
        target_stock="180",
        tax_rate_id=rates["7"],
        **sack,
    )
    sidamo = item(
        "100020",
        "Rohkaffee Sidamo",
        "purchased",
        "kg",
        name2="Äthiopien",
        group_id=groups["Kaffee"],
        lot_managed=True,
        tax_rate_id=rates["7"],
        **sack,
    )
    organic = item(
        "100030",
        "Bio-Rohkaffee Peru",
        "purchased",
        "kg",
        name2="Cajamarca, Bio",
        group_id=groups["Kaffee"],
        lot_managed=True,
        is_organic=True,
        min_stock="60",
        target_stock="120",
        tax_rate_id=rates["7"],
        **sack,
    )
    bag = item(
        "110010",
        "Kaffeebeutel 250 g",
        "purchased",
        "Stk",
        name2="mit Aromaventil",
        group_id=groups["Verpackung"],
        min_stock="500",
        target_stock="2000",
        tax_rate_id=rates["19"],
    )
    label = item(
        "110011",
        "Etikett Hausmischung",
        "purchased",
        "Stk",
        group_id=groups["Verpackung"],
        min_stock="300",
        target_stock="1500",
        tax_rate_id=rates["19"],
    )
    box = item(
        "110020",
        "Geschenkkarton",
        "purchased",
        "Stk",
        group_id=groups["Verpackung"],
        min_stock="20",
        target_stock="60",
        tax_rate_id=rates["19"],
    )
    # Verbrauchsmaterial ohne Lieferant: Bestellvorschlag mit Klärungsbedarf
    item(
        "110030",
        "Reinigungstabletten Röster",
        "consumable",
        "Stk",
        min_stock="10",
        target_stock="30",
        tax_rate_id=rates["19"],
    )
    roast = item(
        "200010",
        "Röstkaffee Hausmischung",
        "semi_finished",
        "kg",
        group_id=groups["Kaffee"],
        lot_managed=True,
        shelf_life_days=180,
        production_kind="roasting",
        work_group_id=roastery,
        roast_loss_target="16",
        roast_loss_tolerance="3",
        min_lot="20",
        lot_rounding="5",
        tax_rate_id=rates["7"],
    )
    blend = item(
        "300010",
        "Hausmischung 250 g",
        "manufactured",
        "Stk",
        name2="ganze Bohne",
        group_id=groups["Kaffee"],
        lot_managed=True,
        shelf_life_days=365,
        production_kind="packing",
        work_group_id=packing_group,
        min_stock="40",
        target_stock="160",
        tax_rate_id=rates["7"],
    )
    gift = item(
        "500010",
        "Geschenkset Kaffee",
        "manufactured",
        "Stk",
        name2="2 × Hausmischung im Karton",
        work_group_id=packing_group,
        tax_rate_id=rates["19"],
    )

    def price(it, value, **extra):  # noqa: ANN001, ANN003, ANN202
        body = {"kind": "sale", "price": value, "valid_from": str(TODAY - timedelta(days=60))}
        call(leo, "POST", f"{API}/items/{it['id']}/prices", json={**body, **extra})

    # Sachkonten (0.8.0, Nr. 89): Gegenkonto am Preis nur aus dieser Liste
    for number, name in (
        ("8300", "Erlöse 7 % USt"),
        ("8400", "Erlöse 19 % USt"),
        ("8410", "Erlöse Lohnarbeiten 19 % USt"),
    ):
        call(leo, "POST", f"{API}/gl-accounts", json={"number": number, "name": name})

    # Material- und Lohnanteil (0.36.0): eine Angabe, die übrigen drei rechnet VAMIREO
    # Gegenkonto und Kostenstelle für den Rechnungsexport an die Fibu (0.3.2, Nr. 84)
    labor = {
        "share_basis": "labor_percent",
        "share_value": "35",
        "contra_account": "8400",
        "cost_center": "0815",
    }
    price(blend, "6.90", **labor)
    price(blend, "6.50", min_quantity="10", **labor)
    price(blend, "5.90", price_group_id=resale["id"], **labor)
    price(gift, "19.90", share_basis="labor_amount", share_value="6.40")
    price(gift, "16.50", price_group_id=resale["id"])
    for it, supplier, values, lead in (
        (arabica, importer, (("1", "7.80"), ("300", "7.20")), 14),
        (robusta, importer, (("1", "5.60"), ("300", "5.10")), 14),
        (sidamo, importer, (("1", "9.40"),), 21),
        (bag, packer, (("1", "0.32"), ("1000", "0.24")), 7),
        (label, packer, (("1", "0.08"), ("1000", "0.05")), 7),
        (box, packer, (("1", "1.90"), ("50", "1.60")), 10),
    ):
        call(
            leo,
            "POST",
            f"{API}/purchase/items/{it['id']}/suppliers",
            json={
                "partner_id": supplier["id"],
                "valid_from": str(TODAY - timedelta(days=90)),
                "lead_time_days": lead,
                "preferred": True,
            },
        )
        for minimum, value in values:
            price(it, value, kind="purchase", partner_id=supplier["id"], min_quantity=minimum)

    def bom(head, base, lines):  # noqa: ANN001, ANN202
        created = call(
            leo,
            "POST",
            f"{API}/boms",
            json={
                "item_id": head["id"],
                "base_quantity": base,
                "lines": [{"component_id": c["id"], "quantity": q} for c, q in lines],
            },
        )
        call(leo, "POST", f"{API}/boms/{created['id']}/release")

    bom(roast, "1", [(arabica, "0.84"), (robusta, "0.36")])
    bom(blend, "1", [(roast, "0.25"), (bag, "1"), (label, "1")])
    bom(gift, "1", [(blend, "2"), (box, "1")])

    # ------------------------------------------------------------ Bestand
    def book(http, kind, it, bin_id, qty, **extra):  # noqa: ANN001, ANN003, ANN202
        return call(
            http,
            "POST",
            f"{API}/stock/movements",
            json={
                "kind": kind,
                "item_id": it["id"],
                "bin_id": bin_id,
                "quantity": str(qty),
                **extra,
            },
        )

    batches = []
    for it, place, qty, supplier_batch, country in (
        (arabica, "ROH/A-01", 180, "BR-SAN-2207", "Brasilien"),
        (arabica, "ROH/A-02", 60, "BR-SAN-2231", "Brasilien"),
        (robusta, "ROH/A-02", 120, "IN-CHE-0412", "Indien"),
        (organic, "BIO/STANDARD", 120, "PE-CAJ-0907", "Peru"),
    ):
        booked = book(
            leo,
            "initial",
            it,
            bins[place],
            qty,
            new_batch={"supplier_batch_number": supplier_batch, "origin_country": country},
        )
        batches.append(booked["lines"][0]["batch_id"])
    call(leo, "POST", f"{API}/batches/release", json={"batch_ids": batches})
    book(leo, "initial", bag, bins["ROH/B-01"], 1600)
    book(leo, "initial", label, bins["ROH/B-01"], 900)
    book(leo, "initial", box, bins["ROH/B-01"], 12)

    # Beistellung (0.6.0, Nr. 64): Kartons des Weltladens für die Lohnfertigung
    supplied = item(
        "900010",
        "Präsentkarton mit Logo",
        "supplied",
        "Stk",
        name2="Beistellung Weltladen",
        owner_partner_id=shop["id"],
    )
    supply_reason = next(
        r["id"]
        for r in call(leo, "GET", f"{API}/stock/reasons")
        if r["name"] == "Zugang Beistellung"
    )
    book(
        leo,
        "receipt",
        supplied,
        bins["ROH/B-01"],
        40,
        reason_id=supply_reason,
        reference="LS-WL-1207",
    )

    # ------------------------------------------------------------ Rösten und Abfüllen
    machines = [
        call(erik, "POST", f"{API}/machines", json={"name": name, "capacity_kg": cap})
        for name, cap in (("Röster 1", "25"), ("Röster 2", "15"))
    ]
    FA = f"{API}/production-orders"

    def order(head, qty, target, **extra):  # noqa: ANN001, ANN003, ANN202
        return call(
            leo,
            "POST",
            FA,
            json={
                "item_id": head["id"],
                "quantity": str(qty),
                "target_bin_id": bins[target],
                **extra,
            },
        )

    def release(o):  # noqa: ANN001, ANN202
        return call(
            leo,
            "POST",
            f"{FA}/{o['id']}/release",
            json={"version": o["version"], "allow_shortage": False},
        )

    def proposed(http, o, qty):  # noqa: ANN001, ANN202
        rows = call(http, "GET", f"{FA}/{o['id']}/report-proposal", params={"quantity": qty})
        return [
            {
                "component_id": e["component_id"],
                "bin_id": r["bin_id"],
                "batch_id": r["batch_id"],
                "quantity": r["quantity"],
            }
            for e in rows
            for r in e["rows"]
        ]

    def report(http, o, qty, raw_qty=None, **extra):  # noqa: ANN001, ANN003, ANN202
        rows = proposed(http, o, raw_qty or qty)
        return call(
            http,
            "POST",
            f"{FA}/{o['id']}/reports",
            json={
                "version": o["version"],
                "quantity": str(qty),
                "bin_id": o["target_bin_id"],
                "consumptions": rows,
                **extra,
            },
        )

    # Röstauftrag 1: zwei Röstvorgänge, abgeschlossen (Röstprotokoll, RO-Chargen)
    first = release(order(roast, 40, "PROD/STANDARD", note="Wochenröstung"))
    first = call(lisa, "POST", f"{FA}/{first['id']}/start", json={"version": first["version"]})
    yesterday = datetime.combine(TODAY - timedelta(days=1), datetime.min.time())
    first = report(
        lisa,
        first,
        "20.2",
        "20",
        machine_id=machines[0]["id"],
        roasted_at=(yesterday + timedelta(hours=8, minutes=30)).isoformat(),
    )
    # zweiter Röstvorgang mit 20 % Einbrand – Abweichung vom Richtwert im Röstprotokoll
    first = report(
        lisa,
        first,
        "12",
        "12.5",
        machine_id=machines[1]["id"],
        roasted_at=(yesterday + timedelta(hours=10, minutes=5)).isoformat(),
        finish=True,
    )
    # Abfüllen: Hausmischung 250 g aus Röstkaffee → FE-Charge mit Herkunft
    packing = release(order(blend, 80, "FW/R-01", note="Abfüllung für den Weltladen"))
    packing = call(
        lisa, "POST", f"{FA}/{packing['id']}/start", json={"version": packing["version"]}
    )
    report(lisa, packing, "80", finish=True)
    # Röstauftrag 2: freigegeben, wartet auf die Röstmeldung
    release(order(roast, 25, "PROD/STANDARD", start_date=str(TODAY)))
    # Abfüllauftrag: freigegeben, wartet auf die Rückmeldung
    release(order(blend, 40, "FW/R-01", start_date=str(TODAY)))
    # Entwürfe: Geschenkset (Bedarf Geschenkkarton) und Hausmischung (Unterstufe Röstkaffee)
    order(gift, 60, "FW/R-01", start_date=str(TODAY + timedelta(days=7)))
    order(blend, 200, "FW/R-01", start_date=str(TODAY + timedelta(days=6)))

    # ------------------------------------------------------------ Einkauf
    P = f"{API}/purchase"
    # Lieferadresse für Bestellungen (Einstellungen → Einkauf), steht im Bestell-PDF (0.37.5)
    call(
        erik,
        "PUT",
        f"{P}/settings",
        json={
            "delivery_address": "Werkstatt Musterstadt – Rösterei\nMusterweg 1\n12345 Musterstadt"
        },
    )

    def purchase(supplier, lines, released=True):  # noqa: ANN001, ANN202
        draft = call(leo, "POST", f"{P}/orders", json={"partner_id": supplier["id"]})
        saved = call(
            leo,
            "PUT",
            f"{P}/orders/{draft['id']}",
            json={
                "version": draft["version"],
                "lines": [{"item_id": it["id"], "quantity": q} for it, q in lines],
            },
        )
        if not released:
            return saved
        return call(
            leo, "POST", f"{P}/orders/{draft['id']}/release", json={"version": saved["version"]}
        )

    robusta_order = purchase(importer, [(robusta, "240")])
    call(
        lisa,
        "POST",
        f"{P}/orders/{robusta_order['id']}/receipts",
        json={
            "delivery_date": str(TODAY - timedelta(days=2)),
            "delivery_note": "LS-2026-3310",
            "lines": [
                {
                    "order_line_id": robusta_order["lines"][0]["id"],
                    "bin_id": bins["ROH/A-02"],
                    "quantity": "120",
                    "batches": [
                        {
                            "supplier_batch_number": "IN-CHE-0430",
                            "origin_country": "Indien",
                            "quantity": "120",
                        }
                    ],
                }
            ],
        },
    )
    purchase(importer, [(sidamo, "690")])
    purchase(packer, [(bag, "2000"), (label, "1500")])
    purchase(packer, [(box, "50")], released=False)

    # ------------------------------------------------------------ Verkauf
    S = f"{API}/sales"
    keys = (
        "partner_id",
        "contact_id",
        "quote_date",
        "valid_until",
        "price_mode",
        "discount_percent",
        "discount_amount",
    )
    quote = call(sven, "POST", f"{S}/quotes", json={"partner_id": shop["id"]})
    call(
        sven,
        "PUT",
        f"{S}/quotes/{quote['id']}",
        json={
            **{k: quote[k] for k in keys},
            "version": quote["version"],
            "lines": [
                {"kind": "item", "item_id": blend["id"], "quantity": "40"},
                {"kind": "text", "description": "Lieferung in Mehrwegkisten."},
                {"kind": "item", "item_id": gift["id"], "quantity": "12", "discount_percent": "5"},
            ],
        },
    )
    okeys = (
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

    def sales_order(customer, lines, confirm):  # noqa: ANN001, ANN202
        o = call(sven, "POST", f"{S}/orders", json={"partner_id": customer["id"]})
        o = call(
            sven,
            "PUT",
            f"{S}/orders/{o['id']}",
            json={**{k: o[k] for k in okeys}, "version": o["version"], "lines": lines},
        )
        if confirm:
            o = call(sven, "POST", f"{S}/orders/{o['id']}/confirm")
        return o

    sales_order(shop, [{"kind": "item", "item_id": gift["id"], "quantity": "40"}], True)
    sales_order(
        cafe,
        [
            {"kind": "item", "item_id": blend["id"], "quantity": "24"},
            {"kind": "item", "item_id": gift["id"], "quantity": "6"},
        ],
        False,
    )

    # ------------------------------------------------------------ Lieferscheine (0.35.0)
    D = f"{API}/deliveries"
    dkeys = (
        "contact_id",
        "delivery_address_id",
        "delivery_date",
        "customer_order_ref",
        "packages",
        "weight_kg",
        "header_text",
        "footer_text",
        "note",
    )

    def save_delivery(note, lines, **head):  # noqa: ANN001, ANN003, ANN202
        return call(
            sven,
            "PUT",
            f"{D}/{note['id']}",
            json={
                **{k: note[k] for k in dkeys},
                **head,
                "version": note["version"],
                "lines": [
                    {
                        "id": r["id"],
                        "kind": r["kind"],
                        "description": r["description"],
                        "item_id": r["item_id"],
                        "quantity": r["quantity"],
                        "order_line_key": r["order_line_key"],
                    }
                    for r in lines
                ],
            },
        )

    # Teillieferung: Hausmischung gebucht, Geschenksets noch offen (Lieferstand im Auftrag)
    partial = sales_order(
        shop,
        [
            {"kind": "item", "item_id": blend["id"], "quantity": "30"},
            {"kind": "item", "item_id": gift["id"], "quantity": "10"},
        ],
        True,
    )
    note = call(sven, "POST", f"{S}/orders/{partial['id']}/delivery")
    note = save_delivery(
        note,
        [r for r in note["lines"] if r["item_id"] == blend["id"]],
        packages=2,
        weight_kg="8.5",
    )
    note = call(sven, "POST", f"{D}/{note['id']}/post", json={"version": note["version"]})
    returns(sven, leo, note, bins)
    town = partner(
        partner_number="10003",
        name="Stadtverwaltung Musterstadt",
        name2="Amt für Schulen und Kitas",
        is_customer=True,
        street="Rathausplatz",
        house_number="1",
        postal_code="06484",
        city="Musterstadt",
        payment_terms_id=terms["payment_terms"],
        # Rechnungsanschrift und Leitweg-ID (0.37.1, Nr. 66 F6, Nr. 60 E2) – erfundene Werte
        billing_name="Stadtkasse Musterstadt",
        billing_name2="Rechnungseingang",
        billing_street="Postfach",
        billing_house_number="1234",
        billing_postal_code="06480",
        billing_city="Musterstadt",
        leitweg_id="04011000-12345-03",
    )
    forms(erik)
    invoices(erik, sven, shop, cafe, blend, note, sales_order, save_delivery)
    fibu(erik)
    public_invoice(sven, town, blend)
    # Entwurf mit vorgeschlagenen Entnahmen (FIFO/FEFO) für das Café
    cafe_order = sales_order(
        cafe, [{"kind": "item", "item_id": blend["id"], "quantity": "20"}], True
    )
    call(sven, "POST", f"{S}/orders/{cafe_order['id']}/delivery")

    call(leo, "POST", f"{API}/production-proposals/check")
    call(leo, "POST", f"{P}/proposals/check")
    inventories(erik, leo, lisa, site, groups, bag, label, box)
    photos(leo, blend, gift)
    # Kundenartikelnummern (0.7.0, Nr. 88): Bestellnummern der Kunden, führende Nullen bleiben
    call(
        erik,
        "PUT",
        f"{API}/items/{gift['id']}/customer-numbers",
        json={
            "entries": [
                {"partner_id": shop["id"], "customer_item_number": "WL-0815"},
                {"partner_id": cafe["id"], "customer_item_number": "00731"},
            ]
        },
    )
    call(
        erik,
        "PUT",
        f"{API}/items/{blend['id']}/customer-numbers",
        json={"entries": [{"partner_id": shop["id"], "customer_item_number": "WL-0230"}]},
    )


def product_picture(kind: str) -> bytes:
    """Gezeichnetes Produktbild (keine echte Aufnahme): Kaffeebeutel bzw. Geschenkkarton."""
    import io

    from PIL import Image, ImageDraw

    img = Image.new("RGB", (1200, 900), (238, 232, 220))
    d = ImageDraw.Draw(img)
    d.ellipse([200, 760, 1000, 860], fill=(214, 206, 192))
    if kind == "beutel":
        d.polygon([(420, 170), (780, 170), (820, 800), (380, 800)], fill=(92, 62, 40))
        d.rectangle([420, 130, 780, 190], fill=(70, 46, 30))
        d.rounded_rectangle([450, 380, 750, 560], radius=18, fill=(240, 236, 226))
        d.ellipse([560, 420, 640, 520], fill=(0, 105, 180))
    else:
        d.polygon([(260, 330), (640, 250), (940, 330), (560, 410)], fill=(196, 160, 112))
        d.polygon([(260, 330), (560, 410), (560, 800), (260, 710)], fill=(170, 132, 88))
        d.polygon([(560, 410), (940, 330), (940, 710), (560, 800)], fill=(150, 114, 74))
        d.rectangle([395, 290, 425, 770], fill=(0, 105, 180))
        d.polygon([(720, 360), (750, 352), (750, 735), (720, 742)], fill=(0, 105, 180))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=88)
    return out.getvalue()


def photos(leo, blend, gift) -> None:  # noqa: ANN001
    """Produktfotos (1.1.0, Nr. 90): Hauptfoto der Hausmischung und des Geschenksets."""
    for it, kind in ((blend, "beutel"), (gift, "karton"), (gift, "beutel")):
        call(
            leo,
            "POST",
            f"{API}/items/{it['id']}/photos",
            files={"file": (f"{kind}.jpg", product_picture(kind), "image/jpeg")},
        )


def returns(sven, leo, note, bins) -> None:  # noqa: ANN001
    """Retouren (0.36.1): eine in Prüfung (mit Ersatz, teilweise freigegeben), eine geprüft."""
    options = call(sven, "GET", f"{API}/deliveries/{note['id']}/return-options")
    pick = options["options"][0]
    quarantine = bins["SPERR/STANDARD"]
    day = str(TODAY - timedelta(days=1)) if note["delivery_date"] < str(TODAY) else str(TODAY)

    def create(quantity, reason, replacement, version):  # noqa: ANN001, ANN202
        return call(
            sven,
            "POST",
            f"{API}/deliveries/{note['id']}/returns",
            json={
                "version": version,
                "return_date": day,
                "reason": reason,
                "replacement": replacement,
                "bin_id": quarantine,
                "lines": [{"pick_id": pick["pick_id"], "quantity": quantity}],
            },
        )

    def check(ret, decision, quantity, bin_id=None):  # noqa: ANN001, ANN202
        # Vorschlag Ursprungsplatz sieht nur, wer prüfen darf
        ret = call(leo, "GET", f"{API}/returns/{ret['id']}")
        bin_id = bin_id or ret["lines"][0]["suggested_bin_id"]
        return call(
            leo,
            "POST",
            f"{API}/returns/{ret['id']}/checks",
            json={
                "version": ret["version"],
                "line_id": ret["lines"][0]["id"],
                "decision": decision,
                "quantity": quantity,
                "bin_id": bin_id,
            },
        )

    done = create("1", "Falsch bestellt", False, options["version"])
    check(done, "release", "1")
    open_ = create("4", "Verpackung beim Transport beschädigt", True, options["version"])
    check(open_, "release", "2")


def letterhead() -> bytes:
    """Erfundenes Briefpapier (A4, Seite 1 und Folgeseite) mit eingebetteter Schrift – Kopf,
    Rücksendezeile (DIN 5008 Form B) und Fußzeile mit Bank- und Registerangaben."""
    import io

    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    from app.reports.pdfa import register_fonts

    font, bold = register_fonts()
    green, grey = HexColor("#2E6B3A"), HexColor("#555555")
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4, initialFontName=font)
    c.setTitle("Briefpapier Rösterei (Demodaten)")
    w, h = A4

    def footer() -> None:
        c.setStrokeColor(green)
        c.setLineWidth(0.8)
        c.line(20 * mm, 30 * mm, w - 15 * mm, 30 * mm)
        c.setFillColor(grey)
        columns = (
            (
                "Lebenshilfe Musterkreis gGmbH",
                "Werkstatt Musterstadt – Rösterei",
                "Musterweg 1 · 12345 Musterstadt",
            ),
            ("Telefon 01234 56789-0", "verkauf@example.org", "www.example.org"),
            ("Musterbank", "IBAN DE02 1203 0000 0000 2020 51", "BIC BYLADEM1001"),
            (
                "Amtsgericht Musterstadt HRB 0815",
                "Geschäftsführung: Monika Meyer",
                "St.-Nr. 12/345/67890",
            ),
        )
        for i, lines in enumerate(columns):
            t = c.beginText(20 * mm + i * 45 * mm, 25 * mm)
            t.setFont(font, 6.5)
            for line in lines:
                t.textLine(line)
            c.drawText(t)

    # Seite 1: Kopf mit Bildmarke, Rücksendezeile
    c.setFillColor(green)
    c.circle(w - 32 * mm, h - 22 * mm, 10 * mm, stroke=0, fill=1)
    c.setFillColor(HexColor("#FFFFFF"))
    c.setFont(bold, 14)
    c.drawCentredString(w - 32 * mm, h - 24.5 * mm, "LM")
    c.setFillColor(green)
    c.setFont(bold, 16)
    c.drawString(20 * mm, h - 22 * mm, "Werkstatt Musterstadt")
    c.setFont(font, 10)
    c.setFillColor(grey)
    c.drawString(20 * mm, h - 28 * mm, "Rösterei · Kaffee aus inklusiver Herstellung")
    c.setFont(font, 6.5)
    c.drawString(
        20 * mm,
        h - 49 * mm,
        "Lebenshilfe Musterkreis gGmbH · Musterweg 1 · 12345 Musterstadt",
    )
    c.setStrokeColor(grey)
    c.setLineWidth(0.3)
    c.line(20 * mm, h - 50 * mm, 105 * mm, h - 50 * mm)
    footer()
    c.showPage()
    # Folgeseite: schmaler Kopf
    c.setFillColor(green)
    c.setFont(bold, 11)
    c.drawString(20 * mm, h - 18 * mm, "Werkstatt Musterstadt")
    c.setStrokeColor(green)
    c.setLineWidth(0.8)
    c.line(20 * mm, h - 21 * mm, w - 15 * mm, h - 21 * mm)
    footer()
    c.showPage()
    c.save()
    return buf.getvalue()


def forms(erik) -> None:  # noqa: ANN001
    """Eigenes Formular (0.37.1, Nr. 66): Briefpapier für alle Verkaufsbelege und Bestellungen
    (0.37.5), Sven und Leo zugeordnet; Fassung seit 30 Tagen gültig (die erste Fassung darf
    zurückliegen). Die Bestellungen der Demodaten entstehen vorher und bleiben beim Briefkopf aus
    den Firmendaten."""
    people = {
        u["name"]: u["id"] for u in call(erik, "GET", f"{API}/sales/forms/assignable")["users"]
    }
    form = call(
        erik,
        "POST",
        f"{API}/sales/forms",
        json={
            "name": "Briefpapier Rösterei",
            "kinds": [
                "quote",
                "order",
                "delivery",
                "invoice",
                "credit",
                "cancellation",
                "purchase",
            ],
            "user_ids": [people["Sven Verkauf"], people["Leo Leitung"]],
        },
    )
    call(
        erik,
        "POST",
        f"{API}/sales/forms/{form['id']}/versions",
        files={"file": ("briefpapier-roesterei.pdf", letterhead(), "application/pdf")},
        data={
            "valid_from": (TODAY - timedelta(days=30)).isoformat(),
            "margin_top_first": "52",
        },
    )
    # Testformular von heute, auf keinem Beleg und niemandem zugeordnet: löschbar (0.37.4)
    test = call(
        erik, "POST", f"{API}/sales/forms", json={"name": "Testformular", "kinds": ["invoice"]}
    )
    call(
        erik,
        "POST",
        f"{API}/sales/forms/{test['id']}/versions",
        files={"file": ("test.pdf", letterhead(), "application/pdf")},
        data={"valid_from": TODAY.isoformat()},
    )


def public_invoice(sven, town, blend) -> None:  # noqa: ANN001
    """Rechnung ohne Lieferschein an einen öffentlichen Auftraggeber: XRechnung (0.37.1)."""
    R = f"{API}/sales/invoices"
    inv = call(sven, "POST", R, json={"partner_id": town["id"]})
    inv = call(
        sven,
        "PUT",
        f"{R}/{inv['id']}",
        json={
            "version": inv["version"],
            "invoice_date": inv["invoice_date"],
            "service_date": inv["invoice_date"],
            "customer_order_ref": "Bestellung 2026/0815",
            "price_mode": "net",
            "form_id": inv["form_id"],
            "lines": [{"kind": "item", "item_id": blend["id"], "quantity": "20"}],
        },
    )
    call(sven, "POST", f"{R}/{inv['id']}/issue", json={"version": inv["version"]})


def invoices(erik, sven, shop, cafe, blend, note, sales_order, save_delivery) -> None:  # noqa: ANN001, PLR0913
    """Rechnungen (0.37.0): Sammelrechnung ausgegeben, Gutschrift-Entwurf, Storno, offene LS."""
    call(
        erik,
        "PUT",
        f"{API}/sales/company",
        json={
            "name": "Lebenshilfe Musterkreis gGmbH",
            "name2": "Werkstatt Musterstadt – Rösterei",
            "street": "Musterweg 1",
            "postal_code": "12345",
            "city": "Musterstadt",
            "phone": "01234 56789-0",
            "email": "verkauf@example.org",
            "bank_name": "Musterbank",
            "iban": "DE02120300000000202051",
            "bic": "BYLADEM1001",
            "tax_number": "12/345/67890",
            "register_court": "Amtsgericht Musterstadt",
            "register_number": "HRB 0815",
            "managing_directors": "Monika Meyer",
            "invoice_contact": "Monika Meyer",
        },
    )
    R = f"{API}/sales/invoices"
    D = f"{API}/deliveries"
    hkeys = (
        "invoice_date",
        "service_date",
        "contact_id",
        "customer_order_ref",
        "price_mode",
        "header_text",
        "footer_text",
        "note",
        "discount_percent",
        "discount_amount",
        "labor_template_id",
    )

    def posted(customer, quantity):  # noqa: ANN001, ANN202
        o = sales_order(
            customer, [{"kind": "item", "item_id": blend["id"], "quantity": quantity}], True
        )
        n = call(sven, "POST", f"{API}/sales/orders/{o['id']}/delivery")
        n = save_delivery(n, n["lines"])
        return call(sven, "POST", f"{D}/{n['id']}/post", json={"version": n["version"]})

    # Sammelrechnung Weltladen: Teillieferung (abzüglich Retouren) und zweiter Lieferschein
    second = posted(shop, "12")
    inv = call(
        sven, "POST", f"{R}/from-deliveries", json={"delivery_ids": [note["id"], second["id"]]}
    )
    inv = call(
        sven,
        "PUT",
        f"{R}/{inv['id']}",
        json={
            **{k: inv[k] for k in hkeys},
            "version": inv["version"],
            "customer_order_ref": inv["customer_order_ref"] or "WL-2026-118",
            "lines": [line_in(r) for r in inv["lines"]],
        },
    )
    inv = call(sven, "POST", f"{R}/{inv['id']}/issue", json={"version": inv["version"]})
    # Gutschrift-Entwurf: Preisnachlass auf 2 Beutel der Sammelrechnung
    credit = call(sven, "POST", f"{R}/{inv['id']}/credit")
    item_line = next(r for r in credit["lines"] if r["kind"] == "item")
    call(
        sven,
        "PUT",
        f"{R}/{credit['id']}",
        json={
            **{k: credit[k] for k in hkeys},
            "version": credit["version"],
            "header_text": "Preisnachlass wegen beschädigter Verpackung.",
            "lines": [{**line_in(item_line), "quantity": "2", "unit_price": "2.00"}],
        },
    )
    # Rechnung ohne Lieferschein an das Café, ausgegeben und storniert (Stornorechnung)
    free = call(sven, "POST", R, json={"partner_id": cafe["id"]})
    free = call(
        sven,
        "PUT",
        f"{R}/{free['id']}",
        json={
            **{k: free[k] for k in hkeys},
            "version": free["version"],
            "lines": [{"kind": "item", "item_id": blend["id"], "quantity": "5"}],
        },
    )
    free = call(sven, "POST", f"{R}/{free['id']}/issue", json={"version": free["version"]})
    call(sven, "POST", f"{R}/{free['id']}/cancel", json={"reason": "Falscher Kunde berechnet"})
    # zwei gebuchte, noch nicht berechnete Lieferscheine des Cafés (Foto Sammelrechnung)
    posted(cafe, "8")
    posted(cafe, "6")


def fibu(erik) -> None:  # noqa: ANN001
    """Fibu-Export und E-Mail-Texte (0.5.0, Nr. 86): DATEV-Einstellungen, angepasste Vorlage."""
    call(
        erik,
        "PUT",
        f"{API}/sales/fibu/settings",
        json={
            "consultant_number": "1001",
            "client_number": "1",
            "account_length": 4,
            "fiscal_year_start": 1,
        },
    )
    call(
        erik,
        "PUT",
        f"{API}/mail-texts/invoice",
        json={
            "subject": "Rechnung {{belegnummer}} – {{firma}}",
            "body": (
                "{{anrede}}\n\nanbei erhalten Sie unsere Rechnung {{belegnummer}} über "
                "{{betrag}} als PDF mit E-Rechnung (ZUGFeRD).{{anlagen}}\n"
                "Zahlungsbedingung: {{zahlungsbedingung}}\n\n"
                "Mit freundlichen Grüßen\n{{firma}}"
            ),
        },
    )


def line_in(r) -> dict:  # noqa: ANN001
    keys = ("id", "kind", "description", "item_id", "quantity", "unit_price", "per_quantity")
    more = ("discount_percent", "discount_amount", "tax_rate_id")
    return {k: r[k] for k in keys + more}


def mail_jobs() -> None:
    now = datetime.now(UTC)
    with get_sessionmaker()() as db:
        admin = db.execute(select(User).where(User.username == "demo.admin")).scalar_one_or_none()
        if admin is None:
            raise Fail("Zuerst `python -m app.cli seed-demo` ausführen.")
        users = db.execute(select(User).order_by(User.username)).scalars().all()
        for index, (status, attempts, error, reason) in enumerate(JOBS):
            user = users[index % len(users)]
            created = now - timedelta(hours=6 - index)
            db.add(
                MailJob(
                    id=uuid.uuid4(),
                    kind=version_notice.KIND,
                    recipient_id=user.id,
                    meta={"version": __version__, "previous": "0.0.9"},
                    status=status,
                    reason=reason,
                    attempts=attempts,
                    created_at=created,
                    next_attempt_at=now + timedelta(minutes=5) if status == "pending" else created,
                    last_error_category=error,
                    last_error_at=created + timedelta(minutes=1) if error else None,
                    sent_at=created + timedelta(seconds=40) if status == "sent" else None,
                    finished_at=created + timedelta(seconds=40)
                    if status in ("sent", "suppressed", "failed")
                    else None,
                    dedupe_key=f"demo:{index}:{user.id}",
                )
            )
        db.merge(AppSetting(key=SEEN_SETTING, value=now.isoformat(), updated_at=now))
        db.commit()


DEMO_PRINCIPAL = ("HTTP", "erp.vamireo.example", "VAMIREO.EXAMPLE")


def demo_keytab() -> bytes:
    """MIT-Keytab 0x0502 mit zwei AES-Einträgen; Schlüssel sind Zufallszahlen (synthetisch)."""
    service, host, realm = DEMO_PRINCIPAL
    out = b"\x05\x02"
    for enctype, size in ((18, 32), (17, 16)):
        rec = struct.pack(">HH", 2, len(realm)) + realm.encode()
        for part in (service, host):
            rec += struct.pack(">H", len(part)) + part.encode()
        key = os.urandom(size)
        rec += struct.pack(">IIBHH", 1, 0, 2, enctype, len(key)) + key
        out += struct.pack(">i", len(rec)) + rec
    return out


def windows_login() -> None:
    with get_sessionmaker()() as db:
        admin = db.execute(select(User).where(User.username == "demo.admin")).scalar_one()
        if Role.DIRECTORY_ADMIN.value not in admin.role_names:
            admin.roles = [*admin.roles, UserRole(role=Role.DIRECTORY_ADMIN.value)]
            db.commit()
    target = os.environ.get("LH_KERBEROS_KEYTAB")
    if target and not (Path(target).exists() and Path(target).stat().st_size):
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        Path(target).write_bytes(demo_keytab())
        print("Synthetische Keytab angelegt:", target)


def inventories(erik, leo, lisa, site, groups, bag, label, box) -> None:  # noqa: ANN001, PLR0913
    """Inventur (0.4.0, Nr. 85): gebuchte Teilinventur „Verpackung“ im Rohwarenlager (gezählt von
    Lisa, freigegeben von Leo – Vier-Augen) und eine laufende Vollinventur im Außenlager."""
    INV = f"{API}/inventories"
    wh = {w["code"]: w for w in call(erik, "GET", f"{API}/warehouses")}

    def counted(inv, changes, comments):  # noqa: ANN001, ANN202
        # Buchbestand sieht nur, wer freigeben darf – Leo liest ihn, Lisa zählt
        rows = call(leo, "GET", f"{INV}/{inv['id']}/lines")
        for row in rows:
            delta = changes.get(row["item_id"])
            if delta is None:
                continue
            qty = Decimal(row["book_qty"]) + Decimal(delta)
            call(
                lisa,
                "PUT",
                f"{INV}/{inv['id']}/lines/{row['id']}",
                json={
                    "version": row["version"],
                    "quantity": str(qty),
                    "comment": comments.get(row["item_id"]),
                },
            )

    teil = call(
        lisa,
        "POST",
        INV,
        json={
            "kind": "partial",
            "count_date": str(TODAY),
            "warehouse_ids": [wh["ROH"]["id"]],
            "group_ids": [groups["Verpackung"]],
            "responsible": "Zählteam Lager",
        },
    )
    call(lisa, "POST", f"{INV}/{teil['id']}/start")
    counted(
        teil,
        {bag["id"]: "-12", label["id"]: "20", box["id"]: "-1"},
        {
            bag["id"]: "12 Beutel mit defektem Aromaventil aussortiert",
            box["id"]: "1 Karton beim Umlagern beschädigt, entsorgt",
        },
    )
    call(lisa, "POST", f"{INV}/{teil['id']}/submit")
    call(leo, "POST", f"{INV}/{teil['id']}/book")

    # Außenlager mit etwas Verpackung; die Vollinventur dort bleibt in der Zählung
    aussen = call(
        erik,
        "POST",
        f"{API}/warehouses",
        json={"site_id": site["id"], "code": "HOF", "name": "Außenlager Hofladen", "kind": "normal"},
    )
    assigned = {u["username"]: u["user_id"] for u in call(erik, "GET", f"{API}/assignments")}
    call(
        erik,
        "PUT",
        f"{API}/assignments/{assigned['lisa.lager']}",
        json={"warehouse_ids": [w["id"] for w in wh.values()] + [aussen["id"]]},
    )
    standard = aussen["bins"][0]["id"]
    for it, qty in ((bag, 240), (label, 180), (box, 6)):
        call(
            leo,
            "POST",
            f"{API}/stock/movements",
            json={"kind": "initial", "item_id": it["id"], "bin_id": standard, "quantity": str(qty)},
        )
    voll = call(
        lisa,
        "POST",
        INV,
        json={"kind": "full", "count_date": str(TODAY), "warehouse_ids": [aussen["id"]]},
    )
    call(lisa, "POST", f"{INV}/{voll['id']}/start")
    counted(voll, {bag["id"]: "-4"}, {})


def main() -> int:
    if get_settings().environment == "production":
        print("Fehler: Demodaten sind in Produktion nicht erlaubt.", file=sys.stderr)
        return 1
    try:
        users()
        app = create_app()
        erp(app)
        mail_jobs()
        windows_login()
    except Fail as exc:
        print("Fehler:", exc, file=sys.stderr)
        return 1
    print("Handbuch-Demodaten angelegt. Passwort:", DEMO_PASSWORD)
    return 0


if __name__ == "__main__":
    sys.exit(main())
