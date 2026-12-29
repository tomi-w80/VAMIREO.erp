# ruff: noqa: F811 – Fixtures werden aus anderen Testmodulen übernommen
"""VAMIREO.erp 1.1.0: Produktfotos zum Artikel (Nr. 90).

Bis zu fünf Fotos je Artikel (JPG oder PNG), das erste ist das Hauptfoto; Vorschaubild, Ordnen,
Löschen, Hauptfoto in der Artikelsuche. Dazu die negativen Fälle: Rechte, Objektbezug, Dateityp,
Virus, Größe, Anzahl. Nur synthetische Bilder.
"""

import io
import uuid

from PIL import Image
from pypdf import PdfReader
from sqlalchemy import func, select

from app.core.config import get_settings
from app.erp import item_photos as P
from app.erp.models import ErpItemPhoto
from app.files import attachments as FILES
from app.models import AuditEvent
from tests.test_erp_buchungen import API, lager  # noqa: F401
from tests.test_erp_einkauf import SMALL_PDF


def jpeg(w=40, h=30, color=(0, 105, 180), exif=False) -> bytes:
    out = io.BytesIO()
    img = Image.new("RGB", (w, h), color)
    if exif:
        data = Image.Exif()
        data[0x010F] = "Testkamera"  # Make
        img.save(out, format="JPEG", exif=data.tobytes())
    else:
        img.save(out, format="JPEG")
    return out.getvalue()


def png_alpha() -> bytes:
    out = io.BytesIO()
    Image.new("RGBA", (20, 20), (0, 105, 180, 0)).save(out, format="PNG")
    return out.getvalue()


def upload(http, item_id, name="Röstkaffee Müller.jpg", content=None, ctype="image/jpeg"):
    return http.post(
        f"{API}/items/{item_id}/photos",
        files={"file": (name, content if content is not None else jpeg(), ctype)},
    )


def photos(http, item_id):
    response = http.get(f"{API}/items/{item_id}/photos")
    assert response.status_code == 200, response.text
    return response.json()["photos"]


# ===================================================================== Ablauf


def test_hochladen_hauptfoto_vorschau_und_suche(lager, db):
    leo = lager["http"]["leo"]
    iid = lager["item"]["id"]
    assert photos(leo, iid) == []
    assert leo.get(f"{API}/items/{iid}/photo").status_code == 404
    big = upload(leo, iid, content=jpeg(3000, 1500))
    assert big.status_code == 201, big.text
    first = big.json()["photos"][0]
    assert first["position"] == 1 and first["width"] == 2000 and first["height"] == 1000
    assert big.json()["max_photos"] == 5
    second = upload(leo, iid, "Etikett.png", png_alpha(), "image/png")
    assert second.status_code == 201, second.text
    listed = photos(leo, iid)
    assert [p["position"] for p in listed] == [1, 2]
    assert listed[1]["content_type"] == "image/png"

    thumb = leo.get(f"{API}/items/{iid}/photo")
    assert thumb.status_code == 200 and thumb.headers["content-type"] == "image/jpeg"
    with Image.open(io.BytesIO(thumb.content)) as img:
        assert max(img.size) == P.THUMB_SIDE
    full = leo.get(f"{API}/items/{iid}/photos/{listed[1]['id']}")
    assert full.status_code == 200 and full.headers["content-type"] == "image/png"
    small = leo.get(f"{API}/items/{iid}/photos/{listed[1]['id']}?size=thumb")
    assert small.headers["content-type"] == "image/jpeg"  # Transparenz auf Weiß

    # Hauptfoto in Suche und Artikelansicht
    found = leo.get(f"{API}/items?q=KAFFEE-ROH-01").json()["items"][0]
    assert found["photo_id"] == first["id"]
    assert leo.get(f"{API}/items/{iid}").json()["photo_id"] == first["id"]
    other = leo.get(f"{API}/items?q=DL-1").json()["items"][0]
    assert other["photo_id"] is None
    # Hauptfotos mehrerer Artikel auf einmal (Belegpositionen)
    service = lager["service"]["id"]
    bulk = leo.get(f"{API}/items/main-photos", params={"ids": [iid, service, iid]})
    assert bulk.status_code == 200 and bulk.json() == {iid: first["id"]}
    assert leo.get(f"{API}/items/main-photos").status_code == 422


def test_ordnen_und_loeschen_nummeriert_neu(lager, db):
    leo = lager["http"]["leo"]
    iid = lager["item"]["id"]
    for n in range(3):
        assert upload(leo, iid, f"Foto {n}.jpg", jpeg(10 + n, 10)).status_code == 201
    ids = [p["id"] for p in photos(leo, iid)]
    turned = leo.put(f"{API}/items/{iid}/photos/order", json={"ids": [ids[2], ids[0], ids[1]]})
    assert turned.status_code == 200, turned.text
    assert [p["id"] for p in turned.json()["photos"]] == [ids[2], ids[0], ids[1]]
    assert leo.get(f"{API}/items/{iid}").json()["photo_id"] == ids[2]

    gone = leo.delete(f"{API}/items/{iid}/photos/{ids[2]}")
    assert gone.status_code == 200, gone.text
    rest = gone.json()["photos"]
    assert [(p["id"], p["position"]) for p in rest] == [(ids[0], 1), (ids[1], 2)]

    # Reihenfolge unvollständig oder mit fremden IDs
    assert leo.put(f"{API}/items/{iid}/photos/order", json={"ids": [ids[0]]}).status_code == 409
    wrong = [ids[0], str(uuid.uuid4())]
    assert leo.put(f"{API}/items/{iid}/photos/order", json={"ids": wrong}).status_code == 409


def test_hoechstens_fuenf_fotos(lager, db):
    leo = lager["http"]["leo"]
    iid = lager["item"]["id"]
    for n in range(P.MAX_PHOTOS):
        assert upload(leo, iid, f"F{n}.jpg").status_code == 201
    sixth = upload(leo, iid, "F6.jpg")
    assert sixth.status_code == 409 and "Höchstens 5" in sixth.json()["detail"]
    assert len(photos(leo, iid)) == P.MAX_PHOTOS


def test_metadaten_entfernt_und_audit_ohne_dateinamen(lager, db):
    leo = lager["http"]["leo"]
    iid = lager["item"]["id"]
    assert upload(leo, iid, "Monika Meyer privat.jpg", jpeg(exif=True)).status_code == 201
    pid = photos(leo, iid)[0]["id"]
    full = leo.get(f"{API}/items/{iid}/photos/{pid}").content
    assert b"Testkamera" not in full
    db.expire_all()
    events = db.execute(select(AuditEvent).where(AuditEvent.action == "erp.item.photo_added"))
    event = events.scalars().one()
    assert event.details["position"] == 1
    assert "Monika" not in str(event.details)


# ===================================================================== Negativ


def test_rechte_und_objektbezug(lager, db):
    h = lager["http"]
    iid = lager["item"]["id"]
    assert upload(h["leo"], iid).status_code == 201
    pid = photos(h["leo"], iid)[0]["id"]
    # Lager und Revision sehen Fotos, dürfen aber nichts ändern
    for name in ("lisa", "rita"):
        assert h[name].get(f"{API}/items/{iid}/photo").status_code == 200
        assert upload(h[name], iid).status_code == 403
        assert h[name].delete(f"{API}/items/{iid}/photos/{pid}").status_code == 403
        assert (
            h[name].put(f"{API}/items/{iid}/photos/order", json={"ids": [pid]}).status_code == 403
        )
    # Konto ohne Rolle sieht nichts
    assert h["anna"].get(f"{API}/items/{iid}/photo").status_code == 403
    assert h["anna"].get(f"{API}/items/{iid}/photos").status_code == 403
    assert h["anna"].get(f"{API}/items/main-photos", params={"ids": [iid]}).status_code == 403
    # Foto über einen anderen Artikel abrufen oder löschen: nicht gefunden
    other = lager["service"]["id"]
    assert h["leo"].get(f"{API}/items/{other}/photos/{pid}").status_code == 404
    assert h["leo"].delete(f"{API}/items/{other}/photos/{pid}").status_code == 404
    assert h["leo"].get(f"{API}/items/{uuid.uuid4()}/photos").status_code == 404
    assert len(photos(h["leo"], iid)) == 1


def test_ohne_anmeldung(lager, client):
    iid = lager["item"]["id"]
    client.cookies.clear()
    assert client.get(f"{API}/items/{iid}/photo").status_code == 401
    assert client.post(
        f"{API}/items/{iid}/photos", files={"file": ("a.jpg", jpeg())}
    ).status_code in (
        401,
        403,
    )


def test_dateityp_groesse_und_virus(lager, db, monkeypatch):
    leo = lager["http"]["leo"]
    iid = lager["item"]["id"]
    pdf = upload(leo, iid, "Datenblatt.pdf", SMALL_PDF, "application/pdf")
    assert pdf.status_code == 422 and "JPG oder PNG" in pdf.json()["detail"]
    renamed = upload(leo, iid, "foto.png", jpeg(), "image/png")
    assert renamed.status_code == 422 and "Dateiendung" in renamed.json()["detail"]
    broken = upload(leo, iid, "kaputt.jpg", b"\xff\xd8\xff" + b"0" * 50)
    assert broken.status_code == 422
    monkeypatch.setenv("LH_MALWARE_SCAN", "clamav")
    get_settings.cache_clear()
    monkeypatch.setattr(FILES, "scan", lambda data: "Eicar-Test-Signature")
    virus = upload(leo, iid)
    assert virus.status_code == 422 and "Schadsoftware" in virus.json()["detail"]
    monkeypatch.undo()
    get_settings.cache_clear()
    assert db.execute(select(func.count()).select_from(ErpItemPhoto)).scalar_one() == 0


def test_zu_grosses_foto(lager, db, monkeypatch):
    leo = lager["http"]["leo"]
    iid = lager["item"]["id"]
    monkeypatch.setattr(P, "MAX_BYTES", 100)
    too_big = upload(leo, iid)
    assert too_big.status_code == 413
    assert "Das Foto ist zu groß" in too_big.json()["detail"]


def test_artikel_loeschen_entfernt_fotos(lager, db):
    leo = lager["http"]["leo"]
    beutel = lager["beutel"]["id"]
    assert upload(leo, beutel).status_code == 201
    assert leo.delete(f"{API}/items/{beutel}").status_code == 204
    db.expire_all()
    left = db.execute(
        select(func.count())
        .select_from(ErpItemPhoto)
        .where(ErpItemPhoto.item_id == uuid.UUID(beutel))
    ).scalar_one()
    assert left == 0


# ===================================================================== Kartonetikett


def pdf_images(content: bytes) -> list[int]:
    return [len(page.images) for page in PdfReader(io.BytesIO(content)).pages]


def test_kartonetikett_mit_und_ohne_foto(lager, db):
    h = lager["http"]
    kaffee, dienst = lager["item"]["id"], lager["service"]["id"]
    assert upload(h["leo"], kaffee, content=jpeg(800, 600)).status_code == 201
    url = f"{API}/labels/items.pdf"
    a6 = h["lisa"].get(url, params={"items": [f"{kaffee}:2", dienst], "format": "carton-a6"})
    assert a6.status_code == 200, a6.text
    assert a6.headers["content-type"] == "application/pdf"
    reader = PdfReader(io.BytesIO(a6.content))
    assert len(reader.pages) == 3
    text = [page.extract_text() for page in reader.pages]
    assert "KAFFEE-ROH-01" in text[0] and "Rohkaffee Arabica" in text[0]
    assert "DL-1" in text[2] and "Röstservice" in text[2]
    # Foto nur beim Artikel mit Foto; das Bild steckt einmal im PDF
    assert pdf_images(a6.content) == [1, 1, 0]
    width = float(reader.pages[0].mediabox.width) / 72 * 25.4
    assert round(width) == 105
    sheet = h["lisa"].get(url, params={"items": [f"{kaffee}:5"], "format": "carton-a4-2x2"})
    assert sheet.status_code == 200 and len(PdfReader(io.BytesIO(sheet.content)).pages) == 2
    # Normale Etiketten bleiben ohne Foto
    plain = h["lisa"].get(url, params={"items": [kaffee], "format": "a4-3x8"})
    assert pdf_images(plain.content) == [0]


def test_kartonetikett_nicht_fuer_chargen_und_ohne_recht(lager, db):
    h = lager["http"]
    kaffee = lager["item"]["id"]
    batch = h["lisa"].get(
        f"{API}/labels/batches.pdf",
        params={"batches": [str(uuid.uuid4())], "format": "carton-a6"},
    )
    assert batch.status_code == 422 and "nur für Artikel" in batch.json()["detail"]
    params = {"items": [kaffee], "format": "carton-a6"}
    assert h["anna"].get(f"{API}/labels/items.pdf", params=params).status_code == 403
