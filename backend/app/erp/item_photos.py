"""Produktfotos zum Artikel (1.1.0, Nr. 90).

Bis zu fünf Fotos je Artikel, JPG oder PNG, geprüft wie alle Uploads (Dateityp, Virenprüfung,
Metadaten entfernt). Position 1 ist das Hauptfoto: Es steht in der Artikelansicht oben, als
Vorschaubild in Listen, Suche, beim Buchen und in Belegpositionen, und auf dem Kartonetikett.

Gespeichert werden das Bild, auf höchstens ``MAX_SIDE`` Pixel verkleinert, und ein Vorschaubild
(JPG, höchstens ``THUMB_SIDE`` Pixel). Das Audit-Protokoll enthält nur Position, Typ und Größe –
keine Dateinamen (SEC-003).
"""

import hashlib
import io
import uuid
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import func, select
from sqlalchemy.orm import Session, defer

from app import audit
from app.erp.models import ErpItem, ErpItemPhoto
from app.files.attachments import CheckedFile
from app.models import User

ALLOWED = {"image/png", "image/jpeg"}
ALLOWED_TEXT = "JPG oder PNG"
MAX_PHOTOS = 5
MAX_BYTES = 10 * 1024 * 1024
MAX_SIDE = 2000
THUMB_SIDE = 320


class PhotoError(ValueError):
    def __init__(self, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Prepared:
    content: bytes
    thumb: bytes
    width: int
    height: int


def prepare(checked: CheckedFile) -> Prepared:
    """Bild verkleinern (höchstens MAX_SIDE) und Vorschaubild erzeugen."""
    if checked.content_type not in ALLOWED:
        raise PhotoError(f"Als Produktfoto sind nur {ALLOWED_TEXT} erlaubt.", status=422)
    try:
        with Image.open(io.BytesIO(checked.data)) as src:
            src.load()
            img = ImageOps.exif_transpose(src)
            img.thumbnail((MAX_SIDE, MAX_SIDE))
            out = io.BytesIO()
            if checked.content_type == "image/jpeg":
                img.convert("RGB").save(out, format="JPEG", quality=88, optimize=True)
            else:
                img.save(out, format="PNG", optimize=True)
            width, height = img.size
            small = img.copy()
            small.thumbnail((THUMB_SIDE, THUMB_SIDE))
            if small.mode in ("RGBA", "LA", "P"):
                rgba = small.convert("RGBA")
                flat = Image.new("RGB", rgba.size, (255, 255, 255))
                flat.paste(rgba, mask=rgba.getchannel("A"))
                small = flat
            thumb = io.BytesIO()
            small.convert("RGB").save(thumb, format="JPEG", quality=82, optimize=True)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError):
        raise PhotoError("Das Bild ist beschädigt.", status=422) from None
    return Prepared(out.getvalue(), thumb.getvalue(), width, height)


LABEL_SIDE = 1200


def label_image(row: ErpItemPhoto) -> bytes | None:
    """Hauptfoto für das Kartonetikett: höchstens LABEL_SIDE Pixel, als JPG auf Weiß."""
    try:
        with Image.open(io.BytesIO(row.content)) as src:
            img = src.convert("RGBA") if src.mode in ("RGBA", "LA", "P") else src.convert("RGB")
            img.thumbnail((LABEL_SIDE, LABEL_SIDE))
            if img.mode == "RGBA":
                flat = Image.new("RGB", img.size, (255, 255, 255))
                flat.paste(img, mask=img.getchannel("A"))
                img = flat
            out = io.BytesIO()
            img.save(out, format="JPEG", quality=85)
            return out.getvalue()
    except (UnidentifiedImageError, OSError, SyntaxError):
        return None


def listing(db: Session, item_id: uuid.UUID) -> list[ErpItemPhoto]:
    """Fotos ohne Bilddaten, Hauptfoto zuerst."""
    return list(
        db.execute(
            select(ErpItemPhoto)
            .options(defer(ErpItemPhoto.content), defer(ErpItemPhoto.thumb))
            .where(ErpItemPhoto.item_id == item_id)
            .order_by(ErpItemPhoto.position)
        ).scalars()
    )


def get(db: Session, item: ErpItem, photo_id: uuid.UUID) -> ErpItemPhoto | None:
    """Objektbezug (AUTH-010): nur Fotos genau dieses Artikels."""
    row = db.get(ErpItemPhoto, photo_id)
    return row if row is not None and row.item_id == item.id else None


def main_photo(db: Session, item_id: uuid.UUID) -> ErpItemPhoto | None:
    return db.execute(
        select(ErpItemPhoto)
        .where(ErpItemPhoto.item_id == item_id)
        .order_by(ErpItemPhoto.position)
        .limit(1)
    ).scalar_one_or_none()


def main_photo_ids(db: Session, item_ids: list[uuid.UUID]) -> dict[uuid.UUID, uuid.UUID]:
    """Hauptfoto je Artikel (für Listen): Artikel-ID → Foto-ID."""
    if not item_ids:
        return {}
    first = (
        select(ErpItemPhoto.item_id, func.min(ErpItemPhoto.position).label("pos"))
        .where(ErpItemPhoto.item_id.in_(item_ids))
        .group_by(ErpItemPhoto.item_id)
        .subquery()
    )
    rows = db.execute(
        select(ErpItemPhoto.item_id, ErpItemPhoto.id).join(
            first,
            (ErpItemPhoto.item_id == first.c.item_id) & (ErpItemPhoto.position == first.c.pos),
        )
    )
    return {item_id: photo_id for item_id, photo_id in rows}


def _audit(db: Session, user: User, item: ErpItem, action: str, **details) -> None:
    audit.record(
        db,
        f"erp.item.{action}",
        actor_id=user.id,
        entity="erp_item",
        entity_id=item.id,
        details=details,
    )


def add(db: Session, user: User, item: ErpItem, checked: CheckedFile) -> ErpItemPhoto:
    """Legt ein geprüftes Foto als letztes an. Der Aufrufer hat den Artikel gesperrt."""
    count = len(listing(db, item.id))
    if count >= MAX_PHOTOS:
        raise PhotoError(f"Höchstens {MAX_PHOTOS} Fotos je Artikel.")
    ready = prepare(checked)
    row = ErpItemPhoto(
        item_id=item.id,
        position=count + 1,
        filename=checked.filename,
        content_type=checked.content_type,
        content=ready.content,
        thumb=ready.thumb,
        width=ready.width,
        height=ready.height,
        size_bytes=len(ready.content),
        sha256=hashlib.sha256(ready.content).hexdigest(),
        scan_status=checked.scan_status,
        created_by=user.id,
    )
    db.add(row)
    db.flush()
    _audit(
        db,
        user,
        item,
        "photo_added",
        position=row.position,
        content_type=row.content_type,
        size_bytes=row.size_bytes,
    )
    return row


def _renumber(rows: list[ErpItemPhoto]) -> None:
    for index, row in enumerate(rows, start=1):
        row.position = index


def remove(db: Session, user: User, item: ErpItem, photo_id: uuid.UUID) -> None:
    row = get(db, item, photo_id)
    if row is None:
        raise PhotoError("Foto nicht gefunden.", status=404)
    position = row.position
    db.delete(row)
    db.flush()
    _renumber(listing(db, item.id))
    db.flush()
    _audit(db, user, item, "photo_removed", position=position)


def reorder(db: Session, user: User, item: ErpItem, ids: list[uuid.UUID]) -> None:
    """Neue Reihenfolge; die erste ist das Hauptfoto. Alle Fotos genau einmal."""
    rows = listing(db, item.id)
    by_id = {r.id: r for r in rows}
    if len(ids) != len(rows) or set(ids) != set(by_id):
        raise PhotoError("Die Reihenfolge muss alle Fotos des Artikels genau einmal enthalten.")
    _renumber([by_id[i] for i in ids])
    db.flush()
    _audit(db, user, item, "photos_reordered", count=len(ids))
