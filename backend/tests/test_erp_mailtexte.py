"""E-Mail-Texte für Belege (0.5.0, Nr. 86).

Vorlagen je Belegart mit Platzhaltern, gepflegt mit „Kataloge pflegen“; im Versanddialog
vorbelegt und für einen Versand änderbar. Negative Fälle: Rechte, unbekannte Platzhalter,
Pflicht-Platzhalter, Kopfzeilen-Einschleusung, Entwürfe, kein Text im Audit-Protokoll.
"""

# ruff: noqa: F811 – Fixtures werden importiert und als Parameter verwendet

from sqlalchemy import select

from app.models import AuditEvent
from tests.test_erp_angebote import SALES, verkauf  # noqa: F401
from tests.test_erp_begleitpapiere import lines, upload
from tests.test_erp_buchungen import API, lager  # noqa: F401
from tests.test_erp_erechnung import erechnung, free_invoice  # noqa: F401
from tests.test_erp_lieferschein import lieferung  # noqa: F401
from tests.test_erp_rechnungen import INV, issue
from tests.test_willkommensmail import FakeSMTP, mailer  # noqa: F401

TEXTS = f"{API}/mail-texts"
CUSTOM_BODY = (
    "{{anrede}}\n\nhier kommt unsere Rechnung {{belegnummer}} über {{betrag}}.{{anlagen}}\n\n"
    "Zahlbar: {{zahlungsbedingung}}\n\nViele Grüße\n{{firma}}"
)


def _contact(sven, d):
    sven.post(
        f"{API}/partners/{d['k']['id']}/contacts",
        json={
            "first_name": "Monika",
            "last_name": "Meyer",
            "email": "buchhaltung@example.org",
            "is_primary": True,
        },
    )


def test_vorlagen_liste_standard_und_aendern(erechnung, db):
    h = erechnung["http"]
    erik = h["erik"]
    rows = {r["key"]: r for r in erik.get(TEXTS).json()}
    assert set(rows) == {
        "quote",
        "order",
        "delivery",
        "invoice",
        "credit",
        "cancellation",
        "purchase",
    }
    invoice = rows["invoice"]
    assert invoice["customized"] is False and invoice["subject"] == "Rechnung {{belegnummer}}"
    names = {p["name"] for p in invoice["placeholders"]}
    assert {"anrede", "belegnummer", "betrag", "anlagen", "zahlungsbedingung"} <= names
    saved = erik.put(
        f"{TEXTS}/invoice", json={"subject": "Ihre Rechnung {{belegnummer}}", "body": CUSTOM_BODY}
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["customized"] is True
    preview = erik.post(
        f"{TEXTS}/invoice/preview", json={"subject": "R {{belegnummer}}", "body": CUSTOM_BODY}
    ).json()
    assert preview["subject"] == "R RE-2027-00001" and "1.234,56 €" in preview["body"]
    reset = erik.delete(f"{TEXTS}/invoice").json()
    assert reset["customized"] is False and reset["subject"] == "Rechnung {{belegnummer}}"
    actions = [
        e.details
        for e in db.execute(
            select(AuditEvent).where(AuditEvent.action.like("erp.mail_text.%"))
        ).scalars()
    ]
    # Im Protokoll steht nur die Vorlage, nie ihr Text (SEC-003)
    assert actions and all(not a or "body" not in a for a in actions)


def test_vorlage_pruefung(erechnung):
    erik = erechnung["http"]["erik"]
    unknown = erik.put(
        f"{TEXTS}/invoice", json={"subject": "Rechnung {{belegnummer}}", "body": "{{passwort}}"}
    )
    assert unknown.status_code == 422 and "{{passwort}}" in unknown.json()["detail"]
    missing = erik.put(f"{TEXTS}/quote", json={"subject": "Angebot", "body": "Hallo"})
    assert missing.status_code == 422 and "{{belegnummer}}" in missing.json()["detail"]
    newline = erik.put(
        f"{TEXTS}/quote", json={"subject": "A\nBcc: x@example.org", "body": "{{belegnummer}}"}
    )
    assert newline.status_code == 422
    assert erik.get(f"{TEXTS}/../x").status_code in (404, 405)
    assert erik.put(f"{TEXTS}/gibtesnicht", json={"subject": "a", "body": "b"}).status_code == 404


def test_rechte(erechnung):
    h = erechnung["http"]
    for name in ("sven", "lisa", "rita"):
        assert h[name].get(TEXTS).status_code == 403
        assert (
            h[name]
            .put(f"{TEXTS}/invoice", json={"subject": "{{belegnummer}}", "body": "x"})
            .status_code
            == 403
        )
        assert h[name].delete(f"{TEXTS}/invoice").status_code == 403
    assert h["leo"].get(TEXTS).status_code == 200


def test_versand_mit_vorlage_und_eigenem_text(erechnung, mailer):
    h, d = erechnung["http"], erechnung
    sven, erik = h["sven"], h["erik"]
    _contact(sven, d)
    erik.put(
        f"{TEXTS}/invoice", json={"subject": "Ihre Rechnung {{belegnummer}}", "body": CUSTOM_BODY}
    )
    inv = free_invoice(sven, d, lines(d))
    assert sven.get(f"{INV}/{inv['id']}/mail-draft").status_code == 409
    upload(sven, inv)
    inv = issue(sven, inv).json()
    draft = sven.get(f"{INV}/{inv['id']}/mail-draft")
    assert draft.status_code == 200, draft.text
    draft = draft.json()
    number = inv["invoice_number"]
    assert draft["to"] == "buchhaltung@example.org"
    assert draft["subject"] == f"Ihre Rechnung {number}"
    assert draft["body"].startswith("Guten Tag Monika Meyer,")
    assert "Das Begleitpapier liegt als eigene Datei bei." in draft["body"]
    assert "€" in draft["body"]
    # ohne Angaben im Dialog: Text aus der Vorlage
    assert sven.post(f"{INV}/{inv['id']}/send", json={}).status_code == 200
    message = FakeSMTP.sent[-1]
    assert message["Subject"] == f"Ihre Rechnung {number}"
    assert message.get_body().get_content().startswith("Guten Tag Monika Meyer,")
    # eigener Text für diesen Versand; Zeilenumbrüche im Betreff werden entfernt
    sent = sven.post(
        f"{INV}/{inv['id']}/send",
        json={"subject": "Korrektur\r\nBcc: x@example.org", "body": "Hallo,\n\nbitte beachten."},
    )
    assert sent.status_code == 200, sent.text
    message = FakeSMTP.sent[-1]
    assert message["Subject"] == "Korrektur Bcc: x@example.org"
    assert message["Bcc"] is None
    assert message.get_body().get_content().startswith("Hallo,\n\nbitte beachten.")
    # Die Vorlage bleibt unverändert
    assert sven.get(f"{INV}/{inv['id']}/mail-draft").json()["subject"] == f"Ihre Rechnung {number}"


def test_standardtext_wie_bisher(erechnung, mailer):
    h, d = erechnung["http"], erechnung
    sven = h["sven"]
    inv = issue(sven, free_invoice(sven, d, lines(d))).json()
    draft = sven.get(f"{INV}/{inv['id']}/mail-draft").json()
    assert draft["subject"] == f"Rechnung {inv['invoice_number']}"
    assert draft["body"].startswith("Guten Tag,\n\nanbei erhalten Sie unsere Rechnung ")
    assert draft["body"].rstrip().endswith("Mit freundlichen Grüßen\nLebenshilfe Musterkreis gGmbH")


def test_vorbelegung_rechte(erechnung):
    h, d = erechnung["http"], erechnung
    inv = issue(h["sven"], free_invoice(h["sven"], d, lines(d))).json()
    for name in ("lisa", "rita", "leo", "erik"):
        assert h[name].get(f"{INV}/{inv['id']}/mail-draft").status_code == 403
