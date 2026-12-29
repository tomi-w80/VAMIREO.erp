"""Artikeletiketten als PDF: QR-Code mit Artikelnummer, Bezeichnung 1 und 2 (ART-007); als
Kartonetikett zusätzlich mit Produktfoto (1.1.0, Nr. 90)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel

from app.auth.deps import DbSession
from app.erp import item_photos
from app.erp.models import ErpItem
from app.permissions import Perm
from app.reports import erp_pdf

router = APIRouter(prefix="/labels", tags=["ERP – Etiketten"])
ItemsRead = Perm("erp.items.read")
MAX_LABELS = 1000
MAX_COPIES = 500


class FormatOut(BaseModel):
    key: str
    label: str
    per_page: int
    #: Kartonetikett mit Produktfoto (1.1.0) – nur für Artikel
    carton: bool = False


@router.get("/formats", response_model=list[FormatOut], summary="Etikettenformate")
def formats(user: ItemsRead) -> list[FormatOut]:
    return [
        FormatOut(key=f.key, label=f.label, per_page=f.per_page, carton=f.carton)
        for f in erp_pdf.FORMATS.values()
    ]


def _bad(message: str) -> HTTPException:
    return HTTPException(422, detail=message)


def _parse(entry: str) -> tuple[uuid.UUID, int]:
    """`<Artikel-ID>` oder `<Artikel-ID>:<Anzahl>`"""
    raw_id, _, raw_copies = entry.partition(":")
    try:
        item_id = uuid.UUID(raw_id)
        copies = int(raw_copies) if raw_copies else 1
    except ValueError as exc:
        raise _bad("Ungültige Etikettenauswahl.") from exc
    if not 1 <= copies <= MAX_COPIES:
        raise _bad(f"Anzahl je Artikel: 1 bis {MAX_COPIES}.")
    return item_id, copies


@router.get("/items.pdf", summary="Artikeletiketten als PDF")
def item_labels(
    user: ItemsRead,
    db: DbSession,
    items: Annotated[list[str], Query(min_length=1, max_length=200)],
    label_format: Annotated[str, Query(alias="format")] = erp_pdf.DEFAULT_FORMAT,
    start: Annotated[int, Query(ge=1, le=100)] = 1,
) -> Response:
    """`items=<id>:<Anzahl>` beliebig oft. `start` = erste freie Position auf dem ersten Bogen."""
    fmt = erp_pdf.FORMATS.get(label_format)
    if fmt is None:
        raise _bad("Unbekanntes Etikettenformat.")
    if start > fmt.per_page:
        raise _bad(f"Startposition 1 bis {fmt.per_page}.")
    labels: list[erp_pdf.LabelData] = []
    for entry in items:
        item_id, copies = _parse(entry)
        item = db.get(ErpItem, item_id)
        if item is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Artikel nicht gefunden.")
        photo = None
        if fmt.carton:
            main = item_photos.main_photo(db, item.id)
            photo = item_photos.label_image(main) if main is not None else None
        labels += [erp_pdf.LabelData(item.item_number, item.name1, item.name2, photo)] * copies
        if len(labels) > MAX_LABELS:
            raise _bad(f"Höchstens {MAX_LABELS} Etiketten je Druck.")
    content = erp_pdf.render_labels(labels, fmt, start)
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'inline; filename="etiketten.pdf"',
            "Cache-Control": "private, no-store",
        },
    )
