"""Eigene Formulare für Verkaufsbelege (0.37.1, Nr. 66 F1–F10, ADR 0013).

Upload und Prüfungen (F9), Fassungen mit „gültig ab“ (F8), Zuordnung direkt und über Gruppen
(F7), Auswahl im Belegkopf, Überlagerung auf Seite 1 und Folgeseite (F2, F4), Storno mit dem
Gutschriftformular (v2), Briefkopf ohne Formular (v1), Probedruck (F3). Nur synthetische Daten;
die Testformulare entstehen hier mit ReportLab.
"""

import io
import json
import uuid
from datetime import date, timedelta

from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4, A5
from reportlab.pdfgen import canvas
from sqlalchemy import select

from app.erp import stock as core
from app.erp.models import ErpGroupUser, ErpWarehouseGroup
from app.models import User
from app.reports.pdfa import FONT, register_fonts
from tests.test_erp_angebote import SALES, verkauf  # noqa: F401
from tests.test_erp_buchungen import API, lager  # noqa: F401
from tests.test_erp_erechnung import FULL_COMPANY, check_pdfa
from tests.test_erp_lieferschein import lieferung  # noqa: F401
from tests.test_erp_rechnungen import INV, issue, save

FORMS = f"{SALES}/forms"


def letterhead(pages=2, font=None, size=A4, field=False, password=None) -> bytes:
    """Briefpapier: Seite 1 mit Kopf und Fuß, Seite 2 als Folgeseite."""
    register_fonts()
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=size, initialFontName=font or FONT)
    for page in range(pages):
        c.setFont(font or FONT, 14)
        c.drawString(60, size[1] - 60, "FORMULAR-SEITE-1" if page == 0 else "FORMULAR-FOLGESEITE")
        c.setFont(font or FONT, 7)
        c.drawString(60, 40, "Fusszeile Lebenshilfe Musterkreis gGmbH - Bank - Register")
        if field and page == 0:
            c.acroForm.textfield(name="kunde", x=60, y=500, width=200, height=20)
        c.showPage()
    c.save()
    data = buf.getvalue()
    if password:
        writer = PdfWriter(clone_from=PdfReader(io.BytesIO(data)))
        writer.encrypt(password)
        out = io.BytesIO()
        writer.write(out)
        data = out.getvalue()
    return data


def texts(content: bytes) -> list[str]:
    return [page.extract_text() for page in PdfReader(io.BytesIO(content)).pages]


def upload(http, form, data, valid_from=None, name="briefpapier.pdf", **margins):
    return http.post(
        f"{FORMS}/{form['id']}/versions",
        files={"file": (name, data, "application/pdf")},
        data={"valid_from": str(valid_from or core.today_berlin()), **margins},
    )


def user_id(db, name):
    return str(db.execute(select(User.id).where(User.username == name)).scalar_one())


def new_form(http, name, kinds, users=(), groups=()):
    made = http.post(
        FORMS,
        json={"name": name, "kinds": kinds, "user_ids": list(users), "group_ids": list(groups)},
    )
    assert made.status_code == 201, made.text
    return made.json()


def many_lines(d, count=40):
    return [{"kind": "item", "item_id": d["a"]["id"], "quantity": "1"} for _ in range(count)]


# ===================================================================== Pflege und Prüfungen


def test_formular_hochladen_pruefungen_und_fassungen(lieferung, db):  # noqa: F811
    h = lieferung["http"]
    erik, sven = h["erik"], h["sven"]
    # nur die ERP-Administration pflegt Formulare (F9)
    body = {"name": "Rechnung Briefpapier", "kinds": ["invoice", "credit"]}
    for name in ("sven", "leo", "lisa", "rita"):
        assert h[name].post(FORMS, json=body).status_code == 403
        assert h[name].get(FORMS).status_code == 403
        assert h[name].get(f"{FORMS}/assignable").status_code == 403
    people = erik.get(f"{FORMS}/assignable").json()
    assert user_id(db, "sven") in [u["id"] for u in people["users"]]
    form = new_form(erik, "Rechnung Briefpapier", ["invoice", "credit"], [user_id(db, "sven")])
    assert form["kind_labels"] == ["Rechnung", "Gutschrift"]
    assert erik.post(FORMS, json=body).status_code == 409  # Name doppelt
    assert erik.post(FORMS, json={**body, "kinds": []}).status_code == 422
    assert erik.post(FORMS, json={**body, "name": "x", "kinds": ["bill"]}).status_code == 422
    # Prüfungen beim Hochladen
    refused = {
        "Schriften sind eingebettet": letterhead(font="Helvetica"),
        "A4 hoch": letterhead(size=A5),
        "eine oder zwei Seiten": letterhead(pages=3),
        "Formularfelder": letterhead(field=True),
        "verschlüsselt": letterhead(password="geheim"),
    }
    for hint, data in refused.items():
        response = upload(erik, form, data)
        assert response.status_code == 422 and hint in response.json()["detail"], (
            hint,
            response.text,
        )
    script = letterhead().replace(b"%%EOF", b"/JavaScript (app.alert(1))\n%%EOF")
    assert upload(erik, form, script).status_code == 422
    assert upload(erik, form, b"kein pdf", name="x.pdf").status_code == 422
    assert upload(erik, form, letterhead(), margin_top_first="20").status_code == 422
    assert upload(sven, form, letterhead()).status_code == 403
    # erste Fassung darf rückwirkend gelten, weitere frühestens ab heute
    today = core.today_berlin()
    first = upload(erik, form, letterhead(), valid_from=today - timedelta(days=30))
    assert first.status_code == 201, first.text
    assert first.json()["versions"][0]["page_count"] == 2
    assert upload(erik, form, letterhead(), valid_from=today - timedelta(days=1)).status_code == 422
    later = upload(erik, form, letterhead(pages=1), valid_from=today + timedelta(days=10))
    assert later.status_code == 201
    versions = later.json()["versions"]
    # künftige Fassung löschbar; die gültige auch, solange kein Beleg sie trägt (0.37.4)
    assert [v["deletable"] for v in versions] == [True, True]
    assert later.json()["current_version_id"] == versions[1]["id"]
    again = upload(erik, form, letterhead(), valid_from=today + timedelta(days=10))
    assert again.status_code == 409
    gone = erik.delete(f"{FORMS}/{form['id']}/versions/{versions[0]['id']}")
    assert gone.status_code == 200 and len(gone.json()["versions"]) == 1
    original = erik.get(f"{FORMS}/{form['id']}/versions/{versions[1]['id']}/pdf")
    assert original.status_code == 200 and original.content.startswith(b"%PDF")
    # Probedruck: Musterbeleg auf dem Formular, nichts gespeichert
    sample = erik.post(
        f"{FORMS}/test-print",
        files={"file": ("b.pdf", letterhead(), "application/pdf")},
        data={"margin_top_first": "60", "margin_bottom": "40"},
    )
    assert sample.status_code == 200, sample.text
    pages = texts(sample.content)
    assert len(pages) >= 2
    assert "FORMULAR-SEITE-1" in pages[0] and "Monika Meyer" in pages[0]
    assert "FORMULAR-FOLGESEITE" in pages[1] and "Probedruck" in pages[1]
    stored = erik.post(f"{FORMS}/test-print", data={"version_id": versions[1]["id"]})
    assert stored.status_code == 200
    assert erik.post(f"{FORMS}/test-print", data={}).status_code == 422
    assert (
        sven.post(f"{FORMS}/test-print", data={"version_id": versions[1]["id"]}).status_code == 403
    )


# ===================================================================== Auswahl und Ausgabe


def test_rechnung_auf_formular_seite_1_und_folgeseite(lieferung, db):  # noqa: F811
    h, d = lieferung["http"], lieferung
    erik, sven = h["erik"], h["sven"]
    assert erik.put(f"{SALES}/company", json=FULL_COMPANY).status_code == 200
    form = new_form(erik, "Rechnung Briefpapier", ["invoice"], [user_id(db, "sven")])
    assert upload(erik, form, letterhead(), valid_from=core.today_berlin()).status_code == 201
    # zur Wahl: nur passende Belegart, nur zugeordnete Personen
    choices = sven.get(f"{FORMS}/choices", params={"kind": "invoice"}).json()
    assert [c["name"] for c in choices] == ["Rechnung Briefpapier"]
    assert sven.get(f"{FORMS}/choices", params={"kind": "delivery"}).json() == []
    assert h["leo"].get(f"{FORMS}/choices", params={"kind": "invoice"}).json() == []
    assert sven.get(f"{FORMS}/choices", params={"kind": "bill"}).status_code == 422
    # neuer Entwurf: genau ein Formular zur Wahl → vorgeschlagen
    inv = sven.post(INV, json={"partner_id": d["k"]["id"]}).json()
    assert (inv["form_id"], inv["form_name"]) == (form["id"], "Rechnung Briefpapier")
    inv = save(sven, inv, many_lines(d)).json()
    assert inv["form_id"] == form["id"]  # nicht gesendet = unverändert
    inv = issue(sven, inv)
    assert inv.status_code == 200, inv.text
    pdf = sven.get(f"{INV}/{inv.json()['id']}/pdf").content
    pages = texts(pdf)
    assert len(pages) >= 2
    assert "FORMULAR-SEITE-1" in pages[0] and "Weltladen Musterstadt" in pages[0]
    assert all("FORMULAR-FOLGESEITE" in p for p in pages[1:])
    # F4: keine Absenderzeile und keine Fußzeile aus den Firmendaten
    assert "Industrieweg 7" not in pdf_all(pages)
    assert "Steuernummer" not in pdf_all(pages)
    check_pdfa(pdf)  # PDF/A-3 mit XML bleibt erhalten


def pdf_all(pages: list[str]) -> str:
    return "\n".join(pages)


def test_auswahl_pruefen_gruppe_und_briefkopf_ohne_formular(lieferung, db):  # noqa: F811
    h, d = lieferung["http"], lieferung
    erik, sven, leo = h["erik"], h["sven"], h["leo"]
    group = ErpWarehouseGroup(name="Verkauf Musterstadt", is_active=True)
    db.add(group)
    db.flush()
    db.add(ErpGroupUser(group_id=group.id, user_id=uuid.UUID(user_id(db, "sven"))))
    db.commit()
    one = new_form(erik, "Briefpapier A", ["invoice", "quote"], groups=[str(group.id)])
    other = new_form(erik, "Briefpapier B", ["invoice"], [user_id(db, "leo")])
    for f in (one, other):
        assert upload(erik, f, letterhead()).status_code == 201
    choices = sven.get(f"{FORMS}/choices", params={"kind": "invoice"}).json()
    assert [c["name"] for c in choices] == ["Briefpapier A"]
    groups = erik.get(f"{FORMS}/assignable").json()["groups"]
    assert {"id": str(group.id), "name": "Verkauf Musterstadt", "is_active": True} in groups
    inv = sven.post(INV, json={"partner_id": d["k"]["id"]}).json()
    assert inv["form_id"] == one["id"]
    # nicht zugeordnetes Formular: abgelehnt
    refused = save(sven, inv, many_lines(d, 1), form_id=other["id"])
    assert refused.status_code == 422 and "nicht zur Wahl" in refused.text
    # ohne Formular: Briefkopf aus den Firmendaten (v1)
    inv = save(sven, inv, many_lines(d, 1), form_id=None).json()
    assert inv["form_id"] is None
    pages = texts(sven.get(f"{INV}/{inv['id']}/pdf").content)
    assert "FORMULAR-SEITE-1" not in pages[0]
    # Gruppe inaktiv → kein Formular mehr zur Wahl; ein gesetztes bleibt erlaubt
    inv = save(sven, inv, many_lines(d, 1), form_id=one["id"]).json()
    group.is_active = False
    db.commit()
    assert sven.get(f"{FORMS}/choices", params={"kind": "invoice"}).json() == []
    kept = save(sven, inv, many_lines(d, 1), form_id=one["id"])
    assert kept.status_code == 200
    # Angebot: Formular A passt auch zum Angebot – nach Deaktivieren nicht mehr vorgeschlagen
    group.is_active = True
    db.commit()
    quote = sven.post(f"{SALES}/quotes", json={"partner_id": d["k"]["id"]}).json()
    assert quote["form_id"] == one["id"]
    changed = erik.put(
        f"{FORMS}/{one['id']}",
        json={
            "name": "Briefpapier A",
            "kinds": ["invoice"],
            "is_active": False,
            "group_ids": [str(group.id)],
        },
    )
    assert changed.status_code == 200 and changed.json()["in_use"] is True
    assert sven.post(f"{SALES}/quotes", json={"partner_id": d["k"]["id"]}).json()["form_id"] is None
    assert (
        leo.get(f"{FORMS}/choices", params={"kind": "invoice"}).json()[0]["name"] == "Briefpapier B"
    )


def test_storno_nutzt_gutschriftformular(lieferung, db):  # noqa: F811
    h, d = lieferung["http"], lieferung
    erik, sven = h["erik"], h["sven"]
    assert erik.put(f"{SALES}/company", json=FULL_COMPANY).status_code == 200
    sven_id = user_id(db, "sven")
    invoice_form = new_form(erik, "Rechnung", ["invoice"], [sven_id])
    credit_form = new_form(erik, "Gutschrift", ["credit"], [sven_id])
    for f in (invoice_form, credit_form):
        assert upload(erik, f, letterhead()).status_code == 201
    inv = sven.post(INV, json={"partner_id": d["k"]["id"]}).json()
    assert inv["form_id"] == invoice_form["id"]
    inv = issue(sven, save(sven, inv, many_lines(d, 2)).json()).json()
    credit = sven.post(f"{INV}/{inv['id']}/credit").json()
    assert credit["form_id"] == credit_form["id"]
    sven.delete(f"{INV}/{credit['id']}")
    storno = sven.post(f"{INV}/{inv['id']}/cancel", json={"reason": "Doppelt erfasst"})
    assert storno.status_code == 200, storno.text
    assert storno.json()["form_id"] == credit_form["id"]  # v2
    pages = texts(sven.get(f"{INV}/{storno.json()['id']}/pdf").content)
    assert "FORMULAR-SEITE-1" in pages[0] and "Stornorechnung" in pages[0]


def test_angebot_auftrag_lieferschein_mit_formular(lieferung, db):  # noqa: F811
    h, d = lieferung["http"], lieferung
    erik, sven = h["erik"], h["sven"]
    form = new_form(
        erik, "Verkauf", ["quote", "order", "delivery"], [user_id(db, "sven"), user_id(db, "lisa")]
    )
    assert upload(erik, form, letterhead()).status_code == 201
    quote = sven.post(f"{SALES}/quotes", json={"partner_id": d["k"]["id"]}).json()
    assert quote["form_id"] == form["id"]
    pages = texts(sven.get(f"{SALES}/quotes/{quote['id']}/pdf").content)
    assert "FORMULAR-SEITE-1" in pages[0] and "Angebot" in pages[0]
    order = sven.get(f"{SALES}/orders/{d['order']['id']}").json()
    pages = texts(sven.get(f"{SALES}/orders/{order['id']}/pdf").content)
    # Auftrag stammt aus der Zeit vor dem Formular: Briefkopf (v1)
    assert order["form_id"] is None and "FORMULAR-SEITE-1" not in pages[0]
    order = sven.post(f"{SALES}/orders", json={"partner_id": d["k"]["id"]}).json()
    assert order["form_id"] == form["id"]


# ===================================================================== Löschen (0.37.4)


def test_formular_und_gueltige_fassung_ohne_belege_loeschen(lieferung, db):  # noqa: F811
    h = lieferung["http"]
    erik = h["erik"]
    form = new_form(erik, "Testformular", ["invoice"])
    # heute hochgeladen und schon gültig – aber auf keinem Beleg: löschbar
    made = upload(erik, form, letterhead())
    assert made.status_code == 201
    version = made.json()["versions"][0]
    assert version["deletable"] is True and made.json()["in_use"] is False
    gone = erik.delete(f"{FORMS}/{form['id']}/versions/{version['id']}")
    assert gone.status_code == 200 and gone.json()["versions"] == []
    # danach gilt wieder die „erste Fassung“-Regel
    assert upload(erik, form, letterhead()).status_code == 201
    # nur die ERP-Administration löscht
    for name in ("sven", "leo", "lisa", "rita"):
        assert h[name].delete(f"{FORMS}/{form['id']}").status_code == 403
    assert erik.delete(f"{FORMS}/{form['id']}").status_code == 204
    assert form["id"] not in [f["id"] for f in erik.get(FORMS).json()]
    assert erik.get(f"{FORMS}/{form['id']}/versions/{version['id']}/pdf").status_code == 404
    assert erik.delete(f"{FORMS}/{form['id']}").status_code == 404
    assert erik.delete(f"{FORMS}/{uuid.uuid4()}").status_code == 404
    # der Name ist wieder frei
    assert new_form(erik, "Testformular", ["invoice"])["name"] == "Testformular"


def test_formular_auf_beleg_bleibt_erhalten(lieferung, db):  # noqa: F811
    h, d = lieferung["http"], lieferung
    erik, sven = h["erik"], h["sven"]
    form = new_form(erik, "Angebotsformular", ["quote"], [user_id(db, "sven")])
    today = core.today_berlin()
    old = upload(erik, form, letterhead(), valid_from=today - timedelta(days=30)).json()
    quote = sven.post(f"{SALES}/quotes", json={"partner_id": d["k"]["id"]}).json()
    assert quote["form_id"] == form["id"]
    listed = next(f for f in erik.get(FORMS).json() if f["id"] == form["id"])
    assert listed["in_use"] is True
    # die gültige Fassung steht im Angebot von heute: bleibt
    assert listed["versions"][0]["deletable"] is False
    refused = erik.delete(f"{FORMS}/{form['id']}/versions/{old['versions'][0]['id']}")
    assert refused.status_code == 409 and "auf Belegen" in refused.json()["detail"]
    refused = erik.delete(f"{FORMS}/{form['id']}")
    assert refused.status_code == 409 and "deaktivieren" in refused.json()["detail"]
    # eine künftige Fassung lässt sich weiter löschen
    later = upload(erik, form, letterhead(), valid_from=today + timedelta(days=5)).json()
    assert [v["deletable"] for v in later["versions"]] == [True, False]
    assert (
        erik.delete(f"{FORMS}/{form['id']}/versions/{later['versions'][0]['id']}").status_code
        == 200
    )
    # Formular und Fassung sind unverändert, das Angebot druckt weiter darauf
    pages = texts(sven.get(f"{SALES}/quotes/{quote['id']}/pdf").content)
    assert "FORMULAR-SEITE-1" in pages[0]
    # ohne Beleg wieder löschbar: Angebotsentwurf löschen
    assert sven.delete(f"{SALES}/quotes/{quote['id']}").status_code in (200, 204)
    assert erik.delete(f"{FORMS}/{form['id']}").status_code == 204


def test_formular_in_bestaetigter_auftragsfassung_bleibt(lieferung, db):  # noqa: F811
    from app.erp import forms as F
    from app.erp.models import ErpSalesOrderRevision

    erik = lieferung["http"]["erik"]
    form = new_form(erik, "Auftragsformular", ["order"])
    upload(erik, form, letterhead())
    # nur der unveränderliche Stand einer bestätigten Fassung nennt das Formular
    revision = db.execute(select(ErpSalesOrderRevision).limit(1)).scalar_one()
    data = json.loads(revision.data)
    assert data["head"].get("form_id") is None
    data["head"]["form_id"] = form["id"]
    db.execute(
        ErpSalesOrderRevision.__table__.insert().values(
            id=uuid.uuid4(),
            order_id=revision.order_id,
            revision=999,
            confirmed_at=revision.confirmed_at,
            data=json.dumps(data),
        )
    )
    db.commit()
    form_id = uuid.UUID(form["id"])
    day = date.fromisoformat(data["head"]["order_date"])
    assert F.in_use(db, form_id) is True
    assert F.used_since(db, form_id, day) is True
    assert F.used_since(db, form_id, day + timedelta(days=1)) is False
    assert erik.delete(f"{FORMS}/{form['id']}").status_code == 409
