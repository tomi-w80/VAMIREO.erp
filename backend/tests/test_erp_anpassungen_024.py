"""0.24.0: Impressum, Datenschutz, Partnerfelder, Konditionen-Katalog, Import (Nr. 45)."""

from sqlalchemy import select

from app.erp.models import ErpPartner
from app.models import AuditEvent, Role
from tests import factories as f
from tests.test_erp_grundlagen import API, erp, upload  # noqa: F401

# Synthetische Daten – Spalten wie im Export des bisherigen Systems
CUSTOMER_CSV = (
    "Kunden-Nr.;Name1;Name2;Name3;Straße;Haus-Nr.;PLZ;Ort;Ortsteil;Telefon;E-Mail;"
    "Zahlungsbedingung;Versandbedingung;Zahlungsart\n"
    "0815;Weltladen Musterstadt;eG;Einkauf;Marktstraße;12a;06484;Musterstadt;Altstadt;"
    "03946 123456;einkauf@weltladen.example;14 Tage netto;frei Haus;Überweisung\n"
    "00042;Café Beispiel;;;Hauptstraße;3;06502;Beispielort;;;;sofort;Abholung;Bar\n"
)


def test_imprint_is_public_and_only_org_admin_edits(client, db, make_client):
    """Impressum ohne Anmeldung lesbar; pflegen nur mit organization.manage."""
    assert client.get("/api/public/imprint").json() == {"organization": None, "text": None}
    f.user(db, "org", Role.SYSTEM_ADMIN)
    f.user(db, "anna")
    org, anna = make_client(), make_client()
    f.login(org, "org")
    f.login(anna, "anna")
    text = "Lebenshilfe Musterkreis gGmbH\r\nMusterstraße 1\r\n\r\nE-Mail: info@example.org"
    assert anna.put("/api/admin/organization/imprint", json={"text": text}).status_code == 403
    anon = make_client()
    assert anon.put("/api/admin/organization/imprint", json={"text": text}).status_code == 401
    org.put("/api/admin/organization", json={"name": "Lebenshilfe Musterkreis gGmbH"})
    saved = org.put("/api/admin/organization/imprint", json={"text": text})
    assert saved.status_code == 200
    assert saved.json()["imprint"] == text.replace("\r\n", "\n")
    public = anon.get("/api/public/imprint")
    assert public.status_code == 200
    assert public.json() == {
        "organization": "Lebenshilfe Musterkreis gGmbH",
        "text": text.replace("\r\n", "\n"),
    }
    # Nur diese beiden Angaben – kein Logo, keine weiteren Einstellungen
    assert set(public.json()) == {"organization", "text"}
    too_long = org.put("/api/admin/organization/imprint", json={"text": "x" * 20001})
    assert too_long.status_code == 422
    assert org.put("/api/admin/organization/imprint", json={"text": "  "}).json()["imprint"] is None
    assert anon.get("/api/public/imprint").json()["text"] is None
    assert "organization.imprint_set" in set(db.execute(select(AuditEvent.action)).scalars())


def test_imprint_reachable_while_password_change_pending(client, db, make_client):
    """Auch ein Konto, das noch sein Passwort ändern muss, sieht das Impressum."""
    user = f.user(db, "neu")
    http = make_client()
    f.login(http, "neu")
    user.must_change_password = True
    db.commit()
    assert http.get(API + "/items").status_code == 403
    assert http.get("/api/public/imprint").status_code == 200


def terms(erp):  # noqa: F811
    """Konditionen zentral anlegen (ERP-Administration); Kennungen wie im bisherigen System."""
    admin = erp["http"]["admin"]
    out = {}
    for kind, name, code in (
        ("payment_terms", "14 Tage netto", "Z14"),
        ("payment_terms", "sofort", None),
        ("shipping_terms", "frei Haus", "FH"),
        ("shipping_terms", "Abholung", None),
        ("payment_method", "Überweisung", "UEB"),
        ("payment_method", "Bar", None),
    ):
        resp = admin.post(f"{API}/partner-terms", json={"kind": kind, "name": name, "code": code})
        assert resp.status_code == 201, resp.text
        out[name] = resp.json()["id"]
    return out


def test_privacy_is_public_like_imprint(client, db, make_client):
    f.user(db, "org", Role.SYSTEM_ADMIN)
    org = make_client()
    f.login(org, "org")
    assert client.get("/api/public/privacy").json()["text"] is None
    saved = org.put("/api/admin/organization/privacy", json={"text": "Verantwortlich: …"})
    assert saved.json()["privacy"] == "Verantwortlich: …"
    assert make_client().get("/api/public/privacy").json()["text"] == "Verantwortlich: …"
    f.user(db, "anna")
    anna = make_client()
    f.login(anna, "anna")
    assert anna.put("/api/admin/organization/privacy", json={"text": "x"}).status_code == 403
    assert "organization.privacy_set" in set(db.execute(select(AuditEvent.action)).scalars())


def test_partner_terms_catalog(erp, db):  # noqa: F811
    """Konditionen zentral pflegen; Partner wählen nur passende, aktive Einträge (Nr. 45)."""
    http = erp["http"]
    ids = terms(erp)
    admin, lead, lager = http["admin"], http["leitung"], http["lager"]
    dup = admin.post(f"{API}/partner-terms", json={"kind": "payment_terms", "name": "sofort"})
    assert dup.status_code == 409
    code = admin.post(
        f"{API}/partner-terms", json={"kind": "payment_terms", "name": "30 Tage", "code": "z14"}
    )
    assert code.status_code == 409
    # gleicher Name in anderer Art ist erlaubt
    other = admin.post(f"{API}/partner-terms", json={"kind": "payment_method", "name": "sofort"})
    assert other.status_code == 201
    assert (
        lager.post(f"{API}/partner-terms", json={"kind": "payment_terms", "name": "x"}).status_code
        == 403
    )
    assert len(lager.get(f"{API}/partner-terms", params={"kind": "shipping_terms"}).json()) == 2
    body = {
        "partner_number": "P-1",
        "name": "Weltladen",
        "is_customer": True,
        "payment_terms_id": ids["14 Tage netto"],
        "shipping_terms_id": ids["frei Haus"],
        "payment_method_id": ids["Bar"],
    }
    created = lead.post(f"{API}/partners", json=body)
    assert created.status_code == 201, created.text
    assert created.json()["payment_method_id"] == ids["Bar"]
    wrong = lead.post(
        f"{API}/partners",
        json={**body, "partner_number": "P-2", "payment_terms_id": ids["frei Haus"]},
    )
    assert wrong.status_code == 422 and "Zahlungsbedingung" in wrong.json()["detail"]
    usage = {t["name"]: t["usage"] for t in admin.get(f"{API}/partner-terms").json()}
    assert usage["14 Tage netto"] == 1 and usage["sofort"] == 0
    # Deaktiviert: bleibt am Partner, ist für neue Partner nicht wählbar
    admin.patch(f"{API}/partner-terms/{ids['Bar']}", json={"is_active": False})
    pid = created.json()["id"]
    assert (
        lead.put(f"{API}/partners/{pid}", json={**body, "name": "Weltladen eG"}).status_code == 200
    )
    blocked = lead.post(f"{API}/partners", json={**body, "partner_number": "P-3"})
    assert blocked.status_code == 422 and "nicht mehr aktiv" in blocked.json()["detail"]


def test_partner_csv_with_customer_columns(erp, db):  # noqa: F811
    """Spalten aus dem bisherigen System; ohne Spalte „Kunde“ wird die Art beim Import gewählt."""
    lead = erp["http"]["leitung"]
    ids = terms(erp)
    without_role = upload(lead, "partners", CUSTOMER_CSV).json()
    assert without_role["counts"]["error"] == 2
    assert "Kunde und/oder Lieferant" in without_role["rows"][0]["errors"][0]
    assert without_role["file_warnings"] == []  # alle Spalten erkannt

    def send(step, checksum=None):
        data = {"role": "customer", **({"checksum": checksum} if checksum else {})}
        return lead.post(
            f"{API}/imports/partners/{step}",
            files={"file": ("kunden.csv", CUSTOMER_CSV.encode("utf-8"), "text/csv")},
            data=data,
        )

    preview = send("preview").json()
    assert preview["counts"] == {"new": 2, "changed": 0, "unchanged": 0, "error": 0}
    assert preview["columns"]["Kunden-Nr."] == "Partnernummer"
    assert preview["columns"]["Zahlungsart"] == "Zahlungsart"
    assert send("execute", preview["checksum"]).status_code == 200
    p = db.execute(select(ErpPartner).where(ErpPartner.partner_number == "0815")).scalar_one()
    assert (p.name, p.name2, p.name3) == ("Weltladen Musterstadt", "eG", "Einkauf")
    assert (p.street, p.house_number, p.postal_code, p.city, p.district) == (
        "Marktstraße",
        "12a",
        "06484",
        "Musterstadt",
        "Altstadt",
    )
    assert (str(p.payment_terms_id), str(p.shipping_terms_id), str(p.payment_method_id)) == (
        ids["14 Tage netto"],
        ids["frei Haus"],
        ids["Überweisung"],
    )
    assert p.is_customer and not p.is_supplier
    # Kundennummer bleibt Text mit führenden Nullen
    assert db.execute(select(ErpPartner).where(ErpPartner.partner_number == "00042")).scalar()
    # Zweiter Lauf: nichts geändert
    assert send("preview").json()["counts"]["unchanged"] == 2
    # API liefert die neuen Felder
    one = lead.get(f"{API}/partners/{p.id}").json()
    assert one["house_number"] == "12a" and one["payment_method_id"] == ids["Überweisung"]
    # Export enthält die neuen Spalten
    export = lead.get(f"{API}/partners/export").content.decode("utf-8-sig")
    assert export.splitlines()[0].startswith("Partnernummer;Name;Name 2;Name 3;Kunde;Lieferant")
    assert "Zahlungsbedingung;Versandbedingung;Zahlungsart" in export.splitlines()[0]
    assert "14 Tage netto;frei Haus;Überweisung" in export


def test_partner_import_terms_by_code_and_unknown(erp, db):  # noqa: F811
    """Kennung (Z14) oder Bezeichnung; Unbekanntes und Inaktives wird abgewiesen."""
    lead, admin = erp["http"]["leitung"], erp["http"]["admin"]
    ids = terms(erp)
    csv = (
        "Kunden-Nr.;Name1;Zahlungsbedingung;Versandbedingung;Zahlungsart\n"
        "1;Eins;z14;FH;bar\n"
        "2;Zwei;60 Tage;Abholung;Bar\n"
    )

    def preview():
        return lead.post(
            f"{API}/imports/partners/preview",
            files={"file": ("k.csv", csv.encode(), "text/csv")},
            data={"role": "customer"},
        ).json()

    rows = preview()["rows"]
    assert rows[0]["status"] == "new"
    assert rows[0]["changes"]["Zahlungsbedingung"] == [None, "14 Tage netto"]
    assert rows[1]["status"] == "error"
    assert "Zahlungsbedingung: nicht im Katalog" in rows[1]["errors"][0]
    admin.patch(f"{API}/partner-terms/{ids['Bar']}", json={"is_active": False})
    assert "nicht mehr aktiv" in " ".join(preview()["rows"][0]["errors"])


def test_partner_import_role_and_rights(erp, db):  # noqa: F811
    lead, lager = erp["http"]["leitung"], erp["http"]["lager"]
    csv = "Lieferanten-Nr.;Name1\nL-001;Röstbedarf Beispiel GmbH\n"
    bad = lead.post(
        f"{API}/imports/partners/preview",
        files={"file": ("l.csv", csv.encode(), "text/csv")},
        data={"role": "irgendwas"},
    )
    assert bad.status_code == 422
    ok = lead.post(
        f"{API}/imports/partners/preview",
        files={"file": ("l.csv", csv.encode(), "text/csv")},
        data={"role": "supplier"},
    ).json()
    assert ok["counts"]["new"] == 1
    # Ausdrückliche Spalte geht der Auswahl vor
    explicit = "Partnernummer;Name;Lieferant;Kunde\nX-1;Test;nein;nein\n"
    col = lead.post(
        f"{API}/imports/partners/preview",
        files={"file": ("x.csv", explicit.encode(), "text/csv")},
        data={"role": "customer"},
    ).json()
    assert col["counts"]["error"] == 1
    # Lagerkraft darf nicht importieren
    assert upload(lager, "partners", CUSTOMER_CSV).status_code == 403
    # Formeln werden abgewiesen
    formula = "Kunden-Nr.;Name1;Name3\n1;Test;=HYPERLINK(1)\n"
    rows = lead.post(
        f"{API}/imports/partners/preview",
        files={"file": ("f.csv", formula.encode(), "text/csv")},
        data={"role": "customer"},
    ).json()["rows"]
    assert "Name 3" in rows[0]["errors"][0]
