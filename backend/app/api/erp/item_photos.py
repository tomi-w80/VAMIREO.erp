"""Produktfotos zum Artikel (1.1.0, Nr. 90): hochladen, ordnen, löschen, abrufen."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from app import audit
from app.api.erp.common import not_found
from app.auth.deps import DbSession
from app.erp import item_photos as P
from app.erp.models import ErpItem, ErpItemPhoto
from app.files import attachments as FILES
from app.files.upload import read_upload
from app.permissions import Perm

router = APIRouter(tags=["ERP – Artikel"])
ItemsRead = Perm("erp.items.read")
ItemsEdit = Perm("erp.items.edit")


class PhotoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    position: int
    filename: str
    content_type: str
    size_bytes: int
    width: int
    height: int
    created_at: datetime


class PhotoList(BaseModel):
    photos: list[PhotoOut]
    max_photos: int = P.MAX_PHOTOS
    max_bytes: int = P.MAX_BYTES


class OrderIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=P.MAX_PHOTOS)


def _item(db: DbSession, item_id: uuid.UUID, lock: bool = False) -> ErpItem:
    item = db.get(ErpItem, item_id, with_for_update=lock)
    if item is None:
        raise not_found("Artikel")
    return item


def _list(db: DbSession, item_id: uuid.UUID) -> PhotoList:
    return PhotoList(photos=[PhotoOut.model_validate(r) for r in P.listing(db, item_id)])


def _error(exc: P.PhotoError) -> HTTPException:
    return HTTPException(exc.status, detail=str(exc))


def _image(row: ErpItemPhoto, size: str) -> Response:
    thumb = size == "thumb"
    return Response(
        content=row.thumb if thumb else row.content,
        media_type="image/jpeg" if thumb else row.content_type,
        headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"},
    )


@router.get(
    "/items/main-photos",
    response_model=dict[uuid.UUID, uuid.UUID],
    summary="Hauptfotos mehrerer Artikel (für Belegpositionen)",
)
def main_photos(
    user: ItemsRead,
    db: DbSession,
    ids: Annotated[list[uuid.UUID], Query(min_length=1, max_length=200)],
) -> dict[uuid.UUID, uuid.UUID]:
    """Artikel-ID → ID des Hauptfotos; Artikel ohne Foto fehlen in der Antwort."""
    return P.main_photo_ids(db, list(dict.fromkeys(ids)))


@router.get("/items/{item_id}/photos", response_model=PhotoList, summary="Produktfotos")
def list_photos(item_id: uuid.UUID, user: ItemsRead, db: DbSession) -> PhotoList:
    _item(db, item_id)
    return _list(db, item_id)


@router.post(
    "/items/{item_id}/photos",
    response_model=PhotoList,
    status_code=201,
    summary="Produktfoto hochladen",
)
def add_photo(
    item_id: uuid.UUID,
    file: Annotated[UploadFile, File(description="JPG oder PNG")],
    actor: ItemsEdit,
    db: DbSession,
) -> PhotoList:
    """Ein Foto je Anfrage, höchstens fünf je Artikel. Das erste wird Hauptfoto."""
    item = _item(db, item_id)
    raw = read_upload(file, P.MAX_BYTES, "Das Foto")
    try:
        checked = FILES.check_upload(raw, file.filename)
    except FILES.UploadRejected as exc:
        audit.record(
            db,
            "erp.item.photo_rejected",
            actor_id=actor.id,
            entity="erp_item",
            entity_id=item.id,
            details={"reason": str(exc)[:120]},
        )
        db.commit()
        raise HTTPException(422, detail=str(exc)) from None
    except FILES.ScannerUnavailable:
        raise HTTPException(
            503,
            detail="Die Virenprüfung ist derzeit nicht erreichbar. Bitte später erneut versuchen.",
        ) from None
    item = _item(db, item_id, lock=True)
    try:
        P.add(db, actor, item, checked)
    except P.PhotoError as exc:
        db.rollback()
        raise _error(exc) from None
    db.commit()
    return _list(db, item_id)


@router.put("/items/{item_id}/photos/order", response_model=PhotoList, summary="Fotos ordnen")
def reorder_photos(item_id: uuid.UUID, body: OrderIn, actor: ItemsEdit, db: DbSession) -> PhotoList:
    """Die erste ID wird Hauptfoto."""
    item = _item(db, item_id, lock=True)
    try:
        P.reorder(db, actor, item, body.ids)
    except P.PhotoError as exc:
        db.rollback()
        raise _error(exc) from None
    db.commit()
    return _list(db, item_id)


@router.delete(
    "/items/{item_id}/photos/{photo_id}", response_model=PhotoList, summary="Foto löschen"
)
def remove_photo(
    item_id: uuid.UUID, photo_id: uuid.UUID, actor: ItemsEdit, db: DbSession
) -> PhotoList:
    item = _item(db, item_id, lock=True)
    try:
        P.remove(db, actor, item, photo_id)
    except P.PhotoError as exc:
        db.rollback()
        raise _error(exc) from None
    db.commit()
    return _list(db, item_id)


@router.get("/items/{item_id}/photo", summary="Hauptfoto (404 ohne Foto)")
def main_photo(
    item_id: uuid.UUID,
    user: ItemsRead,
    db: DbSession,
    size: Annotated[Literal["thumb", "full"], Query()] = "thumb",
) -> Response:
    _item(db, item_id)
    row = P.main_photo(db, item_id)
    if row is None:
        raise not_found("Foto")
    response = _image(row, size)
    # Das Hauptfoto kann wechseln – nur kurz zwischenspeichern
    response.headers["Cache-Control"] = "private, max-age=60"
    return response


@router.get("/items/{item_id}/photos/{photo_id}", summary="Foto abrufen")
def get_photo(
    item_id: uuid.UUID,
    photo_id: uuid.UUID,
    user: ItemsRead,
    db: DbSession,
    size: Annotated[Literal["thumb", "full"], Query()] = "full",
) -> Response:
    row = P.get(db, _item(db, item_id), photo_id)
    if row is None:
        raise not_found("Foto")
    return _image(row, size)
