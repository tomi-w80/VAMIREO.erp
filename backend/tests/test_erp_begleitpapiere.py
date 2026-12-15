"""Begleitpapiere zur Rechnung (0.3.0, Nr. 82).

Im Entwurf hochladen, ordnen und entfernen; beim Ausgeben festgeschrieben; in der XML als
zusätzliche Belege (BG-24), in der XRechnung eingebettet; Versand als eigene Dateien nach der
Rechnung. Dazu die negativen Fälle: Rechte, Objektbezug, Dateityp, Virus, Grenzen, ausgegebene
Belege.
"""

# ruff: noqa: F811 – Fixtures werden importiert und als Parameter verwendet

import base64
import io
import uuid

import pytest
from PIL import Image
from sqlalchemy import select

from app.core.config import get_settings
from app.erp.models import ErpInvoice, ErpInvoiceAttachment
from app.files import attachments as FILES
from app.models import AuditEvent
from tests.test_erp_angebote import SALES, TODAY, verkauf  # noqa: F401
from tests.test_erp_buchungen import API, lager  # noqa: F401
from tests.test_erp_einkauf import SMALL_PDF
from tests.test_erp_erechnung import (
    LEITWEG,
    NS,
    erechnung,  # noqa: F401
    free_invoice,
    tree,
)
from tests.test_erp_lieferschein import lieferung  # noqa: F401
from tests.test_erp_rechnungen import INV, YEAR, issue
from tests.test_willkommensmail import FakeSMTP, mailer  # noqa: F401


def png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (4, 4), (0, 105, 180)).save(out, format="PNG")
    return out.getvalue()


def upload(http, inv, name="Lieferschein-0815.pdf", content=SMALL_PDF, ctype="application/pdf"):
    return http.post(f"{INV}/{inv['id']}/attachments", files={"file": (name, content, ctype)})


def lines(d):
    return [{"kind": "item", "item_id": d["a"]["id"], "quantity": "2"}]


@pytest.fixture
def limits(monkeypatch):
    def set_(**values):
        for key, value in values.items():
            monkeypatch.setenv(f"LH_INVOICE_{key.upper()}", str(value))
        get_settings.cache_clear()

    yield set_
    monkeypatch.undo()
    get_settings.cache_clear()


# ===================================================================== Ablauf


def test_hochladen_ordnen_entfernen_ausgeben_und_xml(erechnung, db):
    h, d = erechnung["http"], erechnung
    sven = h["sven"]
    inv = free_invoice(sven, d, lines(d))
    assert inv["can_attach"] is True and inv["attachments"] == []
    assert inv["attachment_limits"] == {
        "max_files": 10,
        "max_file_bytes": 10 * 1024 * 1024,
        "max_total_bytes": 15 * 1024 * 1024,
    }
    first = upload(sven, inv)
    assert first.status_code == 201, first.text
    second = upload(sven, inv, "Übergabe Müller.png", png(), "image/png")
    assert second.status_code == 201, second.text
    third = upload(sven, inv, "Lieferschein-0816.pdf")
    got = third.json()["attachments"]
    assert [(a["position"], a["filename"]) for a in got] == [
        (1, "Lieferschein-0815.pdf"),
        (2, "Übergabe Müller.png"),
        (3, "Lieferschein-0816.pdf"),
    ]
    assert got[0]["created_by"] and got[0]["reference"] is None
    assert got[1]["content_type"] == "image/png"
    # Reihenfolge ändern, eines entfernen → lückenlos neu nummeriert
    ids = [a["id"] for a in got]
    moved = sven.put(f"{INV}/{inv['id']}/attachments/order", json={"ids": [ids[2], ids[0], ids[1]]})
    assert moved.status_code == 200, moved.text
    assert [a["id"] for a in moved.json()["attachments"]] == [ids[2], ids[0], ids[1]]
    removed = sven.delete(f"{INV}/{inv['id']}/attachments/{ids[0]}")
    assert removed.status_code == 200
    rest = removed.json()["attachments"]
    assert [(a["position"], a["id"]) for a in rest] == [(1, ids[2]), (2, ids[1])]
    # Abruf: Inhalt unverändert, Umlaute im Dateinamen korrekt kodiert
    pdf = sven.get(f"{INV}/{inv['id']}/attachments/{ids[2]}")
    assert pdf.status_code == 200 and pdf.content == SMALL_PDF
    assert pdf.headers["cache-control"] == "private, no-store"
    image = sven.get(f"{INV}/{inv['id']}/attachments/{ids[1]}")
    assert (
        "filename*=UTF-8''Anlage-02_%C3%9Cbergabe%20M%C3%BCller.png"
        in (image.headers["content-disposition"])
    )

    issued = issue(sven, inv)
    assert issued.status_code == 200, issued.text
    inv = issued.json()
    number = inv["invoice_number"]
    assert inv["can_attach"] is False
    assert [a["reference"] for a in inv["attachments"]] == [f"{number}-A01", f"{number}-A02"]
    # festgeschrieben: weder hinzufügen noch entfernen noch ordnen
    assert upload(sven, inv).status_code == 409
    assert sven.delete(f"{INV}/{inv['id']}/attachments/{ids[2]}").status_code == 409
    assert (
        sven.put(f"{INV}/{inv['id']}/attachments/order", json={"ids": [ids[1], ids[2]]}).status_code
        == 409
    )
    db.expire_all()
    assert db.execute(select(ErpInvoiceAttachment)).scalars().all().__len__() == 2

    # XML (ZUGFeRD, EN 16931): zusätzliche Belege als Verweis, ohne eingebettete Datei
    xml = sven.get(f"{INV}/{inv['id']}/xml")
    root = tree(xml.content)
    refs = root.xpath(
        "//ram:ApplicableHeaderTradeAgreement/ram:AdditionalReferencedDocument", namespaces=NS
    )
    assert [r.findtext("ram:IssuerAssignedID", namespaces=NS) for r in refs] == [
        f"{number}-A01",
        f"{number}-A02",
    ]
    assert {r.findtext("ram:TypeCode", namespaces=NS) for r in refs} == {"916"}
    assert [r.findtext("ram:Name", namespaces=NS) for r in refs] == [
        "Lieferschein-0816.pdf",
        "Übergabe Müller.png",
    ]
    assert root.xpath("//ram:AttachmentBinaryObject", namespaces=NS) == []
    assert number == f"RE-{YEAR}-00001"


def test_xrechnung_bettet_begleitpapiere_ein(erechnung):
    h, d = erechnung["http"], erechnung
    sven, leo = h["sven"], h["leo"]
    k = leo.get(f"{API}/partners/{d['k']['id']}").json()
    assert (
        leo.put(f"{API}/partners/{k['id']}", json={**k, "leitweg_id": LEITWEG}).status_code == 200
    )
    inv = free_invoice(sven, d, lines(d), customer_order_ref="Az. 0815/2026")
    image = png()
    assert upload(sven, inv, "Abnahme.png", image, "image/png").status_code == 201
    inv = issue(sven, inv).json()
    got = sven.get(f"{INV}/{inv['id']}/xml", params={"kind": "xrechnung"})
    root = tree(got.content)
    obj = root.xpath("//ram:AdditionalReferencedDocument/ram:AttachmentBinaryObject", namespaces=NS)
    assert len(obj) == 1
    assert obj[0].get("mimeCode") == "image/png"
    assert obj[0].get("filename") == "Anlage-01_Abnahme.png"
    # Bilder werden beim Hochladen ohne Metadaten neu gespeichert – eingebettet ist genau die
    # archivierte Fassung
    stored = sven.get(f"{INV}/{inv['id']}/attachments/{inv['attachments'][0]['id']}").content
    assert base64.b64decode(obj[0].text) == stored
    assert stored.startswith(b"\x89PNG")


def test_versand_mit_begleitpapieren(erechnung, mailer, db):  # noqa: F811
    h, d = erechnung["http"], erechnung
    sven = h["sven"]
    sven.post(
        f"{API}/partners/{d['k']['id']}/contacts",
        json={"last_name": "Meyer", "email": "buchhaltung@example.org", "is_primary": True},
    )
    inv = free_invoice(sven, d, lines(d))
    image = png()
    upload(sven, inv, "Lieferschein 0815 unterschrieben.pdf")
    upload(sven, inv, "Foto.png", image, "image/png")
    inv = issue(sven, inv).json()
    sent = sven.post(f"{INV}/{inv['id']}/send", json={})
    assert sent.status_code == 200, sent.text
    message = FakeSMTP.sent[-1]
    parts = list(message.iter_attachments())
    assert [p.get_filename() for p in parts] == [
        f"Rechnung-{inv['invoice_number']}.pdf",
        "Anlage-01_Lieferschein 0815 unterschrieben.pdf",
        "Anlage-02_Foto.png",
    ]
    assert parts[1].get_payload(decode=True) == SMALL_PDF
    stored = sven.get(f"{INV}/{inv['id']}/attachments/{inv['attachments'][1]['id']}").content
    assert parts[2].get_payload(decode=True) == stored
    assert "Die 2 Begleitpapiere liegen als eigene Dateien bei." in message.get_body().get_content()
    event = (
        db.execute(
            select(AuditEvent)
            .where(AuditEvent.action == "erp.invoice.mail")
            .order_by(AuditEvent.id.desc())
        )
        .scalars()
        .first()
    )
    assert event.details["attachments"] == 2


# ===================================================================== negative Fälle


def test_rechte_und_objektbezug(erechnung):
    h, d = erechnung["http"], erechnung
    sven = h["sven"]
    inv = free_invoice(sven, d, lines(d))
    other = free_invoice(sven, d, lines(d))
    att = upload(sven, inv).json()["attachments"][0]
    for name in ("leo", "erik", "rita"):
        # lesen ja, ändern nein
        assert h[name].get(f"{INV}/{inv['id']}/attachments/{att['id']}").status_code == 200
        assert h[name].get(f"{INV}/{inv['id']}").json()["can_attach"] is False
        assert upload(h[name], inv).status_code == 403
        assert h[name].delete(f"{INV}/{inv['id']}/attachments/{att['id']}").status_code == 403
        moved = h[name].put(f"{INV}/{inv['id']}/attachments/order", json={"ids": [att["id"]]})
        assert moved.status_code == 403
    for name in ("lisa", "lars"):
        assert h[name].get(f"{INV}/{inv['id']}/attachments/{att['id']}").status_code == 403
        assert upload(h[name], inv).status_code == 403
    # nur über den eigenen Beleg (AUTH-010)
    assert sven.get(f"{INV}/{other['id']}/attachments/{att['id']}").status_code == 404
    assert sven.delete(f"{INV}/{other['id']}/attachments/{att['id']}").status_code == 404
    assert sven.get(f"{INV}/{inv['id']}/attachments/{uuid.uuid4()}").status_code == 404
    assert upload(sven, {"id": str(uuid.uuid4())}).status_code == 404
    # Reihenfolge nur mit genau den eigenen Begleitpapieren
    wrong = sven.put(f"{INV}/{inv['id']}/attachments/order", json={"ids": [str(uuid.uuid4())]})
    assert wrong.status_code == 409
    twice = sven.put(f"{INV}/{inv['id']}/attachments/order", json={"ids": [att["id"], att["id"]]})
    assert twice.status_code == 409


def test_dateitypen_und_virus(erechnung, db, monkeypatch):
    h, d = erechnung["http"], erechnung
    sven = h["sven"]
    inv = free_invoice(sven, d, lines(d))
    exe = upload(sven, inv, "lieferschein.exe", b"MZ\x90\x00", "application/octet-stream")
    assert exe.status_code == 422
    renamed = upload(sven, inv, "lieferschein.png", SMALL_PDF, "image/png")
    assert renamed.status_code == 422 and "Dateiendung" in renamed.json()["detail"]
    script = upload(sven, inv, "a.pdf", SMALL_PDF + b"/JavaScript (x)", "application/pdf")
    assert script.status_code == 422
    # Word ist als Anhang sonst erlaubt, als Begleitpapier nicht
    docx = io.BytesIO()
    import zipfile

    with zipfile.ZipFile(docx, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", "<w:document/>")
    word = upload(
        sven,
        inv,
        "lieferschein.docx",
        docx.getvalue(),
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    assert word.status_code == 422 and "PDF, JPG oder PNG" in word.json()["detail"]
    # Virenfund: abgewiesen und protokolliert – ohne Dateinamen
    monkeypatch.setenv("LH_MALWARE_SCAN", "clamav")
    get_settings.cache_clear()
    monkeypatch.setattr(FILES, "scan", lambda data: "Eicar-Test-Signature")
    virus = upload(sven, inv, "Lieferschein Müller.pdf")
    assert virus.status_code == 422 and "Schadsoftware" in virus.json()["detail"]

    def down(data):
        raise FILES.ScannerUnavailable()

    monkeypatch.setattr(FILES, "scan", down)
    assert upload(sven, inv).status_code == 503
    monkeypatch.undo()
    get_settings.cache_clear()
    events = (
        db.execute(select(AuditEvent).where(AuditEvent.action == "erp.invoice.attachment_rejected"))
        .scalars()
        .all()
    )
    assert events and all("Müller" not in str(e.details) for e in events)
    assert sven.get(f"{INV}/{inv['id']}").json()["attachments"] == []


def test_grenzen_anzahl_groesse_und_mail(erechnung, limits, db):
    h, d = erechnung["http"], erechnung
    sven = h["sven"]
    inv = free_invoice(sven, d, lines(d))
    limits(attachment_max_files=2)
    assert upload(sven, inv).status_code == 201
    assert upload(sven, inv).status_code == 201
    third = upload(sven, inv)
    assert third.status_code == 422 and "höchstens 2" in third.json()["detail"]
    limits(attachment_max_files=10, attachment_max_bytes=2048)
    big = upload(sven, inv, content=SMALL_PDF + b"%" * 4096)
    assert big.status_code == 413
    # Gesamtgröße: Begleitpapiere allein dürfen das Mail-Limit nicht überschreiten …
    limits(attachment_max_bytes=2 * 1024 * 1024, mail_max_bytes=1024 * 1024)
    huge = SMALL_PDF + b"%" * (1024 * 1024)
    over = upload(sven, inv, content=huge)
    assert over.status_code == 413 and "zu groß für eine E-Mail" in over.json()["detail"]
    # … und mit der Rechnung zusammen nicht – dann wird nicht ausgegeben
    fits = SMALL_PDF + b"%" * (1024 * 1024 - 2 * len(SMALL_PDF) - 200)
    assert upload(sven, inv, content=fits).status_code == 201
    refused = issue(sven, inv)
    assert refused.status_code == 422 and "zu groß für eine E-Mail" in refused.json()["detail"]
    db.expire_all()
    assert db.get(ErpInvoice, uuid.UUID(inv["id"])).status == "draft"
    # Audit: Anzahl und Größe, nie Dateinamen (SEC-003)
    added = (
        db.execute(select(AuditEvent).where(AuditEvent.action == "erp.invoice.attachment_added"))
        .scalars()
        .all()
    )
    assert added and all(
        "filename" not in e.details and ".pdf" not in str(e.details) for e in added
    )


def test_entwurf_loeschen_entfernt_begleitpapiere(erechnung, db):
    h, d = erechnung["http"], erechnung
    sven = h["sven"]
    inv = free_invoice(sven, d, lines(d))
    upload(sven, inv)
    assert sven.delete(f"{INV}/{inv['id']}").status_code == 204
    db.expire_all()
    assert db.execute(select(ErpInvoiceAttachment)).scalars().all() == []


def test_ohne_begleitpapiere_unveraendert(erechnung):
    """Rechnungen ohne Begleitpapiere: keine zusätzlichen Belege in der XML."""
    h, d = erechnung["http"], erechnung
    inv = issue(h["sven"], free_invoice(h["sven"], d, lines(d))).json()
    root = tree(h["sven"].get(f"{INV}/{inv['id']}/xml").content)
    assert root.xpath("//ram:AdditionalReferencedDocument", namespaces=NS) == []
