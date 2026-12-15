"""VAMIREO.erp Grundlagen (0.21.0): Modulzugang, Rollen, Lagerbezug, Artikel, Preise, CSV.

Pflichtenheft ERP: PLAT-003, AUTH-ERP-001/003, ART-001…006, LAG-001/002, PARTY-001; Nr. 40, 41.
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.erp.models import ErpItem, ErpPartner, ErpUnit
from app.models import AuditEvent, Role
from tests import factories as f

API = "/api/erp/v1"


def unit(db, code, dimension="count", factor="1"):
    found = db.execute(select(ErpUnit).where(ErpUnit.code == code)).scalar()
    if found:
        return found
    u = ErpUnit(
        code=code, name=code, dimension=dimension, factor=Decimal(factor) if factor else None
    )
    db.add(u)
    db.commit()
    return u


@pytest.fixture
def erp(db, client, make_client):
    units = {
        "Stk": unit(db, "Stk"),
        "kg": unit(db, "kg", "mass"),
        "Sack": unit(db, "Sack", "package", None),
    }
    http = {}
    for name, roles in {
        "lager": (Role.ERP_STOREKEEPER,),
        "leitung": (Role.ERP_LEAD,),
        "admin": (Role.ERP_ADMIN,),
        "revision": (Role.ERP_AUDITOR,),
        "anna": (),  # Konto ohne Rolle (Gegenprobe)
        "sys": (Role.SYSTEM_ADMIN,),
    }.items():
        f.user(db, name, *roles)
        http[name] = make_client()
        f.login(http[name], name)
    return {"http": http, "units": units}


def item_body(units, **extra):
    return {
        "item_number": "000123",
        "name1": "Röstkaffee Hausmischung",
        "name2": "250 g, Bohne",
        "item_type": "manufactured",
        "unit_id": str(units["Stk"].id),
        **extra,
    }


# ------------------------------------------------------------ Modulzugang


def test_modules_are_separated_by_role(erp, db):
    """Nur ERP-Rollen sehen VAMIREO.erp; ohne Rolle und als Systemadministration kein Zugang."""
    http = erp["http"]
    for path in ("/dashboard", "/items", "/warehouses", "/units"):
        assert http["anna"].get(API + path).status_code == 403, path
        assert http["sys"].get(API + path).status_code == 403, path
        assert http["lager"].get(API + path).status_code == 200, path
    # doku-Endpunkte gibt es in VAMIREO.erp nicht
    for path in ("/api/clients", "/api/documentations"):
        assert http["lager"].get(path).status_code == 404, path


def test_unauthenticated_gets_401(client):
    assert client.get(f"{API}/dashboard").status_code == 401
    assert client.get(f"{API}/items").status_code == 401


# ------------------------------------------------------------------ Artikel


def test_create_item_with_all_fields(erp):
    http, units = erp["http"], erp["units"]
    body = item_body(
        units,
        pack_quantity="12",
        pack_unit_id=str(units["Sack"].id),
        barcode="04012345678901",
        min_stock="10,5".replace(",", "."),
        target_stock="40",
    )
    created = http["leitung"].post(f"{API}/items", json=body)
    assert created.status_code == 201, created.text
    item = created.json()
    assert item["item_number"] == "000123"  # Text, führende Nullen bleiben
    assert item["barcode"] == "04012345678901"
    assert (item["unit"], item["pack_unit"], item["pack_quantity"]) == ("Stk", "Sack", "12")
    assert item["stock_managed"] is True and item["version"] == 1
    assert item["prices"] == []  # Lagerleitung sieht Preise


def test_item_validation(erp):
    http, units = erp["http"], erp["units"]
    lead = http["leitung"]
    assert lead.post(f"{API}/items", json=item_body(units)).status_code == 201
    assert lead.post(f"{API}/items", json=item_body(units)).status_code == 409  # Nummer doppelt
    bad = [
        {"item_number": "a b"},
        {"item_number": "=1+1"},
        {"name1": "=HYPERLINK(1)"},
        {"item_type": "unbekannt"},
        {"pack_quantity": "5"},  # ohne Verpackungseinheit
        {"pack_unit_id": str(units["Sack"].id)},  # ohne Menge
        {"pack_quantity": "0", "pack_unit_id": str(units["Sack"].id)},
        {"min_stock": "-1"},
        {"min_stock": "50", "target_stock": "10"},
    ]
    for n, extra in enumerate(bad):
        body = item_body(units, item_number=f"X{n}") | extra
        assert lead.post(f"{API}/items", json=body).status_code == 422, extra
    lead.post(f"{API}/items", json=item_body(units, item_number="B1", barcode="111"))
    dup = lead.post(f"{API}/items", json=item_body(units, item_number="B2", barcode="111"))
    assert dup.status_code == 409 and "B1" in dup.json()["detail"]


def test_service_items_are_never_stock_managed(erp):
    body = item_body(erp["units"], item_type="service", stock_managed=True)
    assert erp["http"]["leitung"].post(f"{API}/items", json=body).json()["stock_managed"] is False


def test_passive_flag_and_date(erp):
    lead = erp["http"]["leitung"]
    item = lead.post(f"{API}/items", json=item_body(erp["units"])).json()
    url = f"{API}/items/{item['id']}"
    passive = lead.patch(url, json={"version": 1, "is_passive": True}).json()
    assert passive["is_passive"] and passive["passive_since"] == date.today().isoformat()
    assert passive["passive_now"] is True
    assert lead.get(f"{API}/items").json()["total"] == 0  # Standard: nur aktive
    assert lead.get(f"{API}/items?passive=passive").json()["total"] == 1

    future = (date.today() + timedelta(days=30)).isoformat()
    later = lead.patch(url, json={"version": 2, "passive_since": future}).json()
    assert later["passive_now"] is False  # wird erst am Passivdatum passiv
    assert lead.get(f"{API}/items").json()["total"] == 1
    active = lead.patch(url, json={"version": 3, "is_passive": False}).json()
    assert active["passive_since"] is None


def test_concurrent_edit_is_rejected(erp):
    lead = erp["http"]["leitung"]
    item = lead.post(f"{API}/items", json=item_body(erp["units"])).json()
    url = f"{API}/items/{item['id']}"
    assert lead.patch(url, json={"version": 1, "name1": "Neu"}).status_code == 200
    assert lead.patch(url, json={"version": 1, "name1": "Alt"}).status_code == 409


def test_search_by_number_name_and_barcode(erp):
    lead, units = erp["http"]["leitung"], erp["units"]
    lead.post(f"{API}/items", json=item_body(units, barcode="4001"))
    lead.post(f"{API}/items", json=item_body(units, item_number="T-1", name1="Tüte 250 g"))
    assert [i["item_number"] for i in lead.get(f"{API}/items?q=tüte").json()["items"]] == ["T-1"]
    assert [i["item_number"] for i in lead.get(f"{API}/items?q=4001").json()["items"]] == ["000123"]
    assert lead.get(f"{API}/items?q=00012").json()["total"] == 1
    assert (
        lead.get(f"{API}/items?q=%25").json()["total"] == 0
    )  # Platzhalter werden nicht ausgewertet


def test_filter_by_item_group_and_without_group(erp):
    """0.27.1: Filter „Artikelgruppe“ in der Artikelliste, auch „ohne Artikelgruppe“."""
    lead, units = erp["http"]["leitung"], erp["units"]
    kaffee = lead.post(f"{API}/item-groups", json={"name": "Kaffee"}).json()
    tueten = lead.post(f"{API}/item-groups", json={"name": "Verpackung"}).json()
    lead.post(f"{API}/items", json=item_body(units, group_id=kaffee["id"]))
    lead.post(f"{API}/items", json=item_body(units, item_number="T-1", group_id=tueten["id"]))
    lead.post(f"{API}/items", json=item_body(units, item_number="X-1"))

    def numbers(query):
        response = lead.get(f"{API}/items?{query}")
        assert response.status_code == 200, response.text
        return [i["item_number"] for i in response.json()["items"]]

    assert numbers(f"group_id={kaffee['id']}") == ["000123"]
    assert numbers(f"group_id={tueten['id']}&q=T-") == ["T-1"]
    assert numbers("no_group=true") == ["X-1"]
    assert numbers("") == ["000123", "T-1", "X-1"]
    assert lead.get(f"{API}/items?group_id=keine-id").status_code == 422
    # Gruppe in der Liste sichtbar
    rows = lead.get(f"{API}/items").json()["items"]
    assert {i["item_number"]: i["group"] for i in rows} == {
        "000123": "Kaffee",
        "T-1": "Verpackung",
        "X-1": None,
    }


def test_rights_per_role(erp):
    http, units = erp["http"], erp["units"]
    item = http["leitung"].post(f"{API}/items", json=item_body(units)).json()
    url = f"{API}/items/{item['id']}"
    for name in ("lager", "revision"):
        assert http[name].get(url).status_code == 200
        assert http[name].get(url).json()["prices"] is None  # Preise erst ab Lagerleitung
        assert http[name].get(f"{url}/prices").status_code == 403
        assert http[name].patch(url, json={"version": 1, "name1": "X"}).status_code == 403
        body = item_body(units, item_number="N1")
        assert http[name].post(f"{API}/items", json=body).status_code == 403
    assert http["admin"].patch(url, json={"version": 1, "name1": "Y"}).status_code == 200


# ------------------------------------------------------------------- Preise


@pytest.fixture
def priced(erp, db):
    lead = erp["http"]["leitung"]
    item = lead.post(f"{API}/items", json=item_body(erp["units"])).json()
    groups = {g["name"]: g["id"] for g in lead.get(f"{API}/price-groups").json()}
    for name, kind in (
        ("Kundenpreis", "sale"),
        ("Interner Preis", "sale"),
        ("Einkaufspreis", "purchase"),
    ):
        if name not in groups:
            groups[name] = lead.post(
                f"{API}/price-groups", json={"name": name, "kind": kind}
            ).json()["id"]
    supplier = lead.post(
        f"{API}/partners",
        json={"partner_number": "L-0001", "name": "Kaffeehandel Muster", "is_supplier": True},
    ).json()
    customer = lead.post(
        f"{API}/partners",
        json={"partner_number": "K-0001", "name": "Weltladen Musterstadt", "is_customer": True},
    ).json()
    return {"item": item, "groups": groups, "supplier": supplier, "customer": customer}


def test_price_table_with_groups_partners_and_validity(erp, priced):
    lead = erp["http"]["leitung"]
    url = f"{API}/items/{priced['item']['id']}/prices"
    g, today = priced["groups"], date.today()
    rows = [
        {
            "kind": "sale",
            "price_group_id": g["Kundenpreis"],
            "price": "6.90",
            "valid_from": today.isoformat(),
        },
        {
            "kind": "sale",
            "price_group_id": g["Interner Preis"],
            "price": "4.50",
            "valid_from": today.isoformat(),
        },
        {
            "kind": "sale",
            "partner_id": priced["customer"]["id"],
            "price": "6.20",
            "min_quantity": "50",
            "valid_from": today.isoformat(),
        },
        {
            "kind": "purchase",
            "partner_id": priced["supplier"]["id"],
            "price": "8.40",
            "per_quantity": "1",
            "supplier_item_number": "ARA-60",
            "valid_from": (today - timedelta(days=60)).isoformat(),
            "valid_until": (today - timedelta(days=1)).isoformat(),
        },
    ]
    for row in rows:
        assert lead.post(url, json=row).status_code == 201, row
    prices = lead.get(url).json()
    assert len(prices) == 4
    assert sum(p["current"] for p in prices) == 3  # Einkaufspreis ist abgelaufen
    assert {p["price"] for p in prices} == {"6.9", "4.5", "6.2", "8.4"}

    bad = [
        {
            "kind": "purchase",
            "price_group_id": g["Kundenpreis"],
            "price": "1",
            "valid_from": today.isoformat(),
        },
        {
            "kind": "purchase",
            "partner_id": priced["customer"]["id"],
            "price": "1",
            "valid_from": today.isoformat(),
        },
        {
            "kind": "sale",
            "partner_id": priced["supplier"]["id"],
            "price": "1",
            "valid_from": today.isoformat(),
        },
        {"kind": "sale", "price": "-1", "valid_from": today.isoformat()},
        {
            "kind": "sale",
            "price": "1",
            "valid_from": today.isoformat(),
            "valid_until": "2000-01-01",
        },
    ]
    for row in bad:
        assert lead.post(url, json=row).status_code == 422, row

    first = prices[0]["id"]
    assert len(lead.delete(f"{API}/prices/{first}").json()) == 3
    assert erp["http"]["lager"].delete(f"{API}/prices/{prices[1]['id']}").status_code == 403


# -------------------------------------------------------- Lager und Lagerbezug


def test_warehouses_and_scoping(erp, db):
    http = erp["http"]
    admin = http["admin"]
    site = admin.post(f"{API}/sites", json={"name": "Werkstatt Musterstadt"}).json()
    roh = admin.post(
        f"{API}/warehouses", json={"site_id": site["id"], "code": "roh", "name": "Rohwaren"}
    ).json()
    fert = admin.post(
        f"{API}/warehouses", json={"site_id": site["id"], "code": "FW", "name": "Fertigwaren"}
    ).json()
    assert roh["code"] == "ROH" and [b["code"] for b in roh["bins"]] == ["STANDARD"]
    assert roh["bins"][0]["is_default"] is True
    with_bin = admin.post(
        f"{API}/warehouses/{roh['id']}/bins", json={"code": "a-01", "is_default": True}
    ).json()
    assert {b["code"]: b["is_default"] for b in with_bin["bins"]} == {
        "A-01": True,
        "STANDARD": False,
    }
    assert (
        admin.post(f"{API}/warehouses/{roh['id']}/bins", json={"code": "A-01"}).status_code == 409
    )
    assert (
        admin.post(
            f"{API}/warehouses", json={"site_id": site["id"], "code": "ROH", "name": "x"}
        ).status_code
        == 409
    )

    lager = http["lager"]
    assert lager.get(f"{API}/warehouses").json() == []  # ohne Zuordnung: nichts
    assert lager.get(f"{API}/warehouses/{roh['id']}").status_code == 404
    assert lager.post(f"{API}/sites", json={"name": "X"}).status_code == 403

    users = {u["username"]: u for u in admin.get(f"{API}/assignments").json()}
    assert "anna" not in users and users["leitung"]["all_warehouses"] is True
    result = admin.put(
        f"{API}/assignments/{users['lager']['user_id']}", json={"warehouse_ids": [roh["id"]]}
    )
    assert result.json()["warehouse_ids"] == [roh["id"]]
    assert [w["code"] for w in lager.get(f"{API}/warehouses").json()] == ["ROH"]
    assert lager.get(f"{API}/warehouses/{fert['id']}").status_code == 404
    assert [w["code"] for w in lager.get(f"{API}/dashboard").json()["warehouses"]] == ["ROH"]
    assert [w["code"] for w in http["leitung"].get(f"{API}/warehouses").json()] == ["FW", "ROH"]

    assert lager.get(f"{API}/assignments").status_code == 403
    assert (
        http["leitung"]
        .put(f"{API}/assignments/{users['lager']['user_id']}", json={"warehouse_ids": []})
        .status_code
        == 403
    )
    anna_id = db.execute(select(f.User.id).where(f.User.username == "anna")).scalar()
    assert (
        admin.put(f"{API}/assignments/{anna_id}", json={"warehouse_ids": [roh["id"]]}).status_code
        == 404
    )
    event = db.execute(
        select(AuditEvent).where(AuditEvent.action == "erp.assignments.changed")
    ).scalar_one()
    assert event.details == {"kind": "user-warehouse", "added": 1, "removed": 0}


def test_units_catalog(erp):
    lead = erp["http"]["leitung"]
    created = lead.post(
        f"{API}/units", json={"code": "Rolle", "name": "Rolle", "dimension": "package"}
    )
    assert created.status_code == 201 and created.json()["factor"] is None
    assert (
        lead.post(
            f"{API}/units", json={"code": "mg", "name": "Milligramm", "dimension": "mass"}
        ).status_code
        == 422
    )
    assert (
        lead.post(
            f"{API}/units",
            json={"code": "KG", "name": "doppelt", "dimension": "mass", "factor": "1"},
        ).status_code
        == 409
    )
    assert (
        erp["http"]["lager"]
        .post(f"{API}/units", json={"code": "x", "name": "x", "dimension": "count", "factor": "1"})
        .status_code
        == 403
    )


# ----------------------------------------------------------------- CSV-Import


def upload(http, kind, text, step="preview", checksum=None):
    data = {"checksum": checksum} if checksum else {}
    return http.post(
        f"{API}/imports/{kind}/{step}",
        files={"file": ("daten.csv", text.encode("utf-8"), "text/csv")},
        data=data,
    )


ITEM_CSV = (
    "Artikelnummer;Bezeichnung 1;Bezeichnung 2;Artikelart;Einheit;Verpackungsmenge;"
    "Verpackungseinheit;Barcode;Mindestbestand;Passiv;Passivdatum\n"
    "000815;Rohkaffee Arabica;Brasilien;Einkaufsteil;kg;60;Sack;;100,5;nein;\n"
    "000816;Röstkaffee 250 g;Hausmischung;Fertigungsteil;Stk;;;04012345678901;;;\n"
)


def test_item_import_preview_execute_and_reimport(erp, db):
    lead = erp["http"]["leitung"]
    preview = upload(lead, "items", ITEM_CSV).json()
    assert preview["file_errors"] == [] and preview["counts"] == {
        "new": 2,
        "changed": 0,
        "unchanged": 0,
        "error": 0,
    }
    assert db.execute(select(ErpItem)).first() is None  # Vorschau speichert nichts

    done = upload(lead, "items", ITEM_CSV, "execute", preview["checksum"])
    assert done.status_code == 200 and done.json()["executed"] is True
    roh = db.execute(select(ErpItem).where(ErpItem.item_number == "000815")).scalar_one()
    assert roh.pack_quantity == Decimal(60) and roh.min_stock == Decimal("100.5")
    assert roh.item_type == "purchased"

    again = upload(lead, "items", ITEM_CSV).json()
    assert again["counts"]["unchanged"] == 2  # erneuter Import ändert nichts

    changed = ITEM_CSV.replace("Brasilien", "Brasilien, Santos").replace(";100,5;", ";;")
    update = upload(lead, "items", changed).json()
    rows = {r["key"]: r for r in update["rows"]}
    assert rows["000815"]["status"] == "changed"
    assert rows["000815"]["changes"] == {
        "Bezeichnung 2": ["Brasilien", "Brasilien, Santos"]
    }  # leer überschreibt nicht


def test_item_import_errors_block_everything(erp, db):
    lead = erp["http"]["leitung"]
    bad = ITEM_CSV + "000817;;;Fertigungsteil;Liter;;;;;;\n000815;Doppelt;;Einkaufsteil;kg;;;;;;\n"
    preview = upload(lead, "items", bad).json()
    errors = {r["line"]: r["errors"] for r in preview["rows"] if r["status"] == "error"}
    assert any("Einheit" in e for e in errors[4])
    assert any("mehrfach" in e for e in errors[2]) and any("mehrfach" in e for e in errors[5])
    response = upload(lead, "items", bad, "execute", preview["checksum"])
    assert response.status_code == 409
    assert db.execute(select(ErpItem)).first() is None
    assert upload(lead, "items", "Bezeichnung 1\nx\n").json()["file_errors"]


def test_import_checksum_and_rights(erp):
    http = erp["http"]
    preview = upload(http["leitung"], "items", ITEM_CSV).json()
    other = ITEM_CSV.replace("Brasilien", "Peru")
    assert (
        upload(http["leitung"], "items", other, "execute", preview["checksum"]).status_code == 409
    )
    for name in ("lager", "revision", "anna"):
        assert upload(http[name], "items", ITEM_CSV).status_code == 403


def test_partner_and_price_import_and_export(erp, db):
    lead = erp["http"]["leitung"]
    partners = (
        "Partnernummer;Name;Kunde;Lieferant;PLZ;Ort\n"
        "L-0001;Kaffeehandel Muster;nein;ja;01067;Dresden\n"
        "K-0001;Weltladen;ja;nein;06484;Musterstadt\n"
    )
    p = upload(lead, "partners", partners).json()
    assert upload(lead, "partners", partners, "execute", p["checksum"]).status_code == 200
    assert (
        db.execute(select(ErpPartner).where(ErpPartner.partner_number == "L-0001"))
        .scalar_one()
        .postal_code
        == "01067"
    )
    items = upload(lead, "items", ITEM_CSV).json()
    upload(lead, "items", ITEM_CSV, "execute", items["checksum"])
    lead.post(f"{API}/price-groups", json={"name": "Kundenpreis", "kind": "sale"})
    prices = (
        "Artikelnummer;Preisart;Preisgruppe;Partnernummer;Preis;Gültig ab\n"
        "000815;Einkauf;;L-0001;8,40;01.01.2026\n"
        "000816;Verkauf;Kundenpreis;;6,90;01.01.2026\n"
        "000816;Verkauf;;L-0001;6,90;01.01.2026\n"
    )
    pr = upload(lead, "prices", prices).json()
    assert [r["status"] for r in pr["rows"]] == ["new", "new", "error"]  # Lieferant ist kein Kunde
    fixed = prices.rsplit("000816;Verkauf;;L-0001", 1)[0]
    pr = upload(lead, "prices", fixed).json()
    assert upload(lead, "prices", fixed, "execute", pr["checksum"]).status_code == 200
    assert upload(lead, "prices", fixed).json()["counts"]["unchanged"] == 2

    export = lead.get(f"{API}/items/export")
    assert export.status_code == 200
    text = export.content.decode("utf-8-sig")
    assert text.startswith("Artikelnummer;Bezeichnung 1;")
    assert "000815;Rohkaffee Arabica;Brasilien;Einkaufsteil;kg;60;Sack;;;100,5;;;nein;;" in text
    assert erp["http"]["lager"].get(f"{API}/items/export").status_code == 403


def test_unknown_permissions_and_roles_are_rejected(db, client):
    """Nur bekannte Rechte an die ERP-Rollen; Sys- und fremde Rollen sind nicht konfigurierbar."""
    f.user(db, "org", Role.SYSTEM_ADMIN)
    f.login(client, "org")
    grants = client.get("/api/admin/permissions").json()["grants"]
    assert set(grants) == {"erp_storekeeper", "erp_lead", "erp_admin", "erp_auditor", "erp_sales"}
    bad = client.put(
        "/api/admin/permissions",
        json={"grants": {"erp_storekeeper": [*grants["erp_storekeeper"], "contacts.read"]}},
    )
    assert bad.status_code == 422
    for role in ("staff", "system_admin"):
        bad = client.put("/api/admin/permissions", json={"grants": {role: ["erp.items.read"]}})
        assert bad.status_code == 422, role
    ok = client.put(
        "/api/admin/permissions",
        json={"grants": {"erp_storekeeper": [*grants["erp_storekeeper"], "erp.prices.read"]}},
    )
    assert ok.status_code == 200


# ------------------------------------------- Lagergruppen und Zuordnung (Nr. 42)


def test_warehouse_groups_like_doku_groups(erp, db):
    """Gruppen, Mitarbeiter/Gruppe, Lager/Gruppe, Mitarbeiter/Lager direkt – sichtbar ist beides."""
    http = erp["http"]
    admin, lager = http["admin"], http["lager"]
    site = admin.post(f"{API}/sites", json={"name": "Werkstatt"}).json()
    wh = {
        code: admin.post(
            f"{API}/warehouses", json={"site_id": site["id"], "code": code, "name": code}
        ).json()
        for code in ("ROH", "FW", "PROD", "SPERR")
    }
    users = {u["username"]: u for u in admin.get(f"{API}/assignments").json()}
    lisa = users["lager"]["user_id"]

    group = admin.post(f"{API}/warehouse-groups", json={"name": "Rösterei"}).json()
    assert admin.post(f"{API}/warehouse-groups", json={"name": "rösterei"}).status_code == 409
    url = f"{API}/warehouse-groups/{group['id']}"
    admin.put(f"{url}/warehouses", json={"warehouse_ids": [wh["ROH"]["id"], wh["PROD"]["id"]]})
    members = admin.put(f"{url}/users", json={"user_ids": [lisa]}).json()
    assert members["user_ids"] == [lisa] and len(members["warehouse_ids"]) == 2
    admin.put(f"{API}/assignments/{lisa}", json={"warehouse_ids": [wh["FW"]["id"]]})

    seen = sorted(w["code"] for w in lager.get(f"{API}/warehouses").json())
    assert seen == ["FW", "PROD", "ROH"]  # direkt + über Gruppe
    detail = next(u for u in admin.get(f"{API}/assignments").json() if u["user_id"] == lisa)
    assert detail["group_ids"] == [group["id"]] and len(detail["effective_warehouse_ids"]) == 3
    assert lager.get(f"{API}/warehouses/{wh['SPERR']['id']}").status_code == 404

    # Deaktivierte Gruppe gewährt nichts mehr; direkte Zuordnung bleibt
    admin.patch(url, json={"is_active": False})
    assert [w["code"] for w in lager.get(f"{API}/warehouses").json()] == ["FW"]
    admin.patch(url, json={"is_active": True})
    admin.put(f"{url}/users", json={"user_ids": []})
    assert [w["code"] for w in lager.get(f"{API}/warehouses").json()] == ["FW"]


def test_warehouse_group_rules_and_rights(erp, db):
    http = erp["http"]
    admin = http["admin"]
    group = admin.post(f"{API}/warehouse-groups", json={"name": "Lagerbereich Nord"}).json()
    url = f"{API}/warehouse-groups/{group['id']}"
    anna_id = db.execute(select(f.User.id).where(f.User.username == "anna")).scalar()
    assert admin.put(f"{url}/users", json={"user_ids": [str(anna_id)]}).status_code == 404
    unknown = "00000000-0000-0000-0000-000000000001"
    assert admin.put(f"{url}/warehouses", json={"warehouse_ids": [unknown]}).status_code == 404
    for name in ("lager", "leitung", "revision", "anna"):
        assert http[name].get(f"{API}/warehouse-groups").status_code == 403
        assert http[name].post(f"{API}/warehouse-groups", json={"name": "X"}).status_code == 403
        assert http[name].put(f"{url}/users", json={"user_ids": []}).status_code == 403


def test_prices_net_or_gross(erp, priced):
    lead = erp["http"]["leitung"]
    url = f"{API}/items/{priced['item']['id']}/prices"
    today = date.today().isoformat()
    gross = lead.post(
        url, json={"kind": "sale", "price": "6.90", "tax_mode": "gross", "valid_from": today}
    )
    assert gross.status_code == 201 and gross.json()[0]["tax_mode"] == "gross"
    net = lead.post(url, json={"kind": "sale", "price": "5.80", "valid_from": today}).json()
    assert {p["tax_mode"] for p in net} == {"gross", "net"}  # Standard: netto
    bad = {"kind": "sale", "price": "1", "tax_mode": "mwst", "valid_from": today}
    assert lead.post(url, json=bad).status_code == 422

    csv_text = (
        "Artikelnummer;Preisart;Preis;Brutto/Netto;Gültig ab\n"
        "000123;Verkauf;7,20;brutto;01.01.2026\n"
        "000123;Einkauf;3,10;netto;01.01.2026\n"
    )
    preview = upload(lead, "prices", csv_text).json()
    assert [r["status"] for r in preview["rows"]] == ["new", "new"]
    assert preview["rows"][0]["changes"]["Brutto/Netto"] == [None, "brutto"]
    assert (
        upload(lead, "prices", csv_text.replace("brutto", "mwst"), "preview").json()["counts"][
            "error"
        ]
        == 1
    )
