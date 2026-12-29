"""Chargenverwaltung (0.30.0, docs/erp/chargenverwaltung.md, Schritt 1).

Chargenarten, Übersicht mit Filtern, Detail (Übersicht, Bestände, Bewegungen, Dokumente des
Wareneingangs, Historie), Stammdaten ändern, Qualitätsstatus, Entnahmevorschlag und Etiketten.
Bestände werden nie hier geändert – nur über Buchungen (CH-STAMM-003). Bestände und Bewegungen
sind auf die sichtbaren Lager beschränkt; Statusänderungen nur für Chargen in sichtbaren Lagern.
"""

import json
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import audit
from app.api.erp.common import Num, conflict, not_found, text_fields
from app.auth.deps import DbSession
from app.core.config import get_settings
from app.erp import batches as B
from app.erp import stock as core
from app.erp.access import visible_warehouses
from app.erp.models import (
    ErpBatch,
    ErpBatchEvent,
    ErpBatchLink,
    ErpBatchType,
    ErpBin,
    ErpGoodsReceipt,
    ErpItem,
    ErpPartner,
    ErpProductionOrder,
    ErpProductionReservation,
    ErpPurchaseOrder,
    ErpReceiptDocument,
    ErpStockBalance,
    ErpStockMovement,
    ErpStockMovementLine,
    ErpUnit,
    ErpWarehouse,
)
from app.models import User
from app.permissions import Perm, permissions_of
from app.reports import erp_pdf

router = APIRouter(tags=["ERP – Chargen"])
BatchesRead = Perm("erp.batches.read")
BatchesEdit = Perm("erp.batches.edit")
BatchesRelease = Perm("erp.batches.release")
CatalogsManage = Perm("erp.catalogs.manage")
TypesRead = Perm("erp.batches.read", "erp.catalogs.manage", "erp.items.read")
MOVEMENT_LABELS = {
    "initial": "Anfangsbestand",
    "receipt": "Zugang",
    "issue": "Entnahme",
    "transfer": "Umlagerung",
    "correction": "Korrektur",
    "reversal": "Storno",
    "production": "Fertigung",
    "delivery": "Warenausgang",
    "return": "Retoure",
    "inventory": "Inventurdifferenz",
}
NO_SCOPE = [uuid.UUID(int=0)]


def _raise(exc: B.BatchError) -> HTTPException:
    return HTTPException(exc.status, detail=str(exc))


# ===================================================================== Chargenarten


class BatchTypeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    prefix: str
    initial_status: str
    is_active: bool
    usage: int = 0


class BatchTypeIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    prefix: str = Field(min_length=1, max_length=10, pattern=r"^[A-Z0-9]{1,10}$")
    initial_status: Literal["released", "quarantine"] = "released"
    is_active: bool = True

    _clean = text_fields("name")


def _type_out(db: Session, row: ErpBatchType) -> BatchTypeOut:
    out = BatchTypeOut.model_validate(row)
    out.usage = (
        db.execute(
            select(func.count()).select_from(ErpItem).where(ErpItem.batch_type_id == row.id)
        ).scalar_one()
        + db.execute(
            select(func.count()).select_from(ErpBatch).where(ErpBatch.batch_type_id == row.id)
        ).scalar_one()
    )
    return out


@router.get("/batch-types", response_model=list[BatchTypeOut], summary="Chargenarten")
def list_types(user: TypesRead, db: DbSession) -> list[BatchTypeOut]:
    if B.ensure_defaults(db):
        db.commit()
    rows = db.execute(select(ErpBatchType).order_by(ErpBatchType.prefix)).scalars()
    return [_type_out(db, r) for r in rows]


def _type_clash(db: Session, body: BatchTypeIn, own: uuid.UUID | None) -> str | None:
    for column, value, label in (
        (ErpBatchType.prefix, body.prefix, "Präfix"),
        (func.lower(ErpBatchType.name), body.name.lower(), "Bezeichnung"),
    ):
        stmt = select(ErpBatchType.id).where(column == value)
        if own:
            stmt = stmt.where(ErpBatchType.id != own)
        if db.execute(stmt).first():
            return label
    return None


@router.post(
    "/batch-types", response_model=BatchTypeOut, status_code=201, summary="Chargenart anlegen"
)
def create_type(body: BatchTypeIn, actor: CatalogsManage, db: DbSession) -> BatchTypeOut:
    clash = _type_clash(db, body, None)
    if clash:
        raise conflict(f"Diese {clash} gibt es schon.")
    row = ErpBatchType(**body.model_dump())
    db.add(row)
    db.flush()
    audit.record(
        db, "erp.batch_type.created", actor_id=actor.id, entity="erp_batch_type", entity_id=row.id
    )
    db.commit()
    return _type_out(db, row)


@router.put("/batch-types/{type_id}", response_model=BatchTypeOut, summary="Chargenart ändern")
def update_type(
    type_id: uuid.UUID, body: BatchTypeIn, actor: CatalogsManage, db: DbSession
) -> BatchTypeOut:
    row = db.get(ErpBatchType, type_id)
    if row is None:
        raise not_found("Chargenart")
    clash = _type_clash(db, body, row.id)
    if clash:
        raise conflict(f"Diese {clash} gibt es schon.")
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    audit.record(
        db, "erp.batch_type.updated", actor_id=actor.id, entity="erp_batch_type", entity_id=row.id
    )
    db.commit()
    return _type_out(db, row)


# ===================================================================== Übersicht


class BatchSummary(BaseModel):
    id: uuid.UUID
    batch_number: str
    supplier_batch_number: str | None
    item_id: uuid.UUID
    item_number: str
    item_name: str
    unit: str
    batch_type: str
    batch_type_prefix: str
    supplier: str | None
    origin_country: str | None
    received_on: date | None
    produced_on: date | None
    best_before: date | None
    quality_status: str
    quality_label: str
    stock: Num
    stock_state: str
    stock_label: str
    is_legacy: bool


class BatchPage(BaseModel):
    total: int
    batches: list[BatchSummary]


def _partner_label(partner: ErpPartner | None) -> str | None:
    return f"{partner.partner_number} {partner.name}" if partner else None


def _summary(
    db: Session,
    batch: ErpBatch,
    stock: Decimal,
    cache: dict,
    cls=BatchSummary,  # noqa: ANN001
    **extra,
):  # noqa: ANN202
    item = cache.setdefault(("item", batch.item_id), db.get(ErpItem, batch.item_id))
    kind = cache.setdefault(
        ("type", batch.batch_type_id), db.get(ErpBatchType, batch.batch_type_id)
    )
    unit = cache.setdefault(("unit", item.unit_id), db.get(ErpUnit, item.unit_id))
    supplier = (
        cache.setdefault(("partner", batch.supplier_id), db.get(ErpPartner, batch.supplier_id))
        if batch.supplier_id
        else None
    )
    state = B.stock_state(stock)
    return cls(
        id=batch.id,
        batch_number=batch.batch_number,
        supplier_batch_number=batch.supplier_batch_number,
        item_id=item.id,
        item_number=item.item_number,
        item_name=item.name1,
        unit=unit.code if unit else "",
        batch_type=kind.name,
        batch_type_prefix=kind.prefix,
        supplier=_partner_label(supplier),
        origin_country=batch.origin_country,
        received_on=batch.received_on,
        produced_on=batch.produced_on,
        best_before=batch.best_before,
        quality_status=batch.quality_status,
        quality_label=B.STATUS_LABELS[batch.quality_status],
        stock=stock,
        stock_state=state,
        stock_label=B.STOCK_LABELS[state],
        is_legacy=batch.is_legacy,
        **extra,
    )


SORTS = {
    "number": ErpBatch.batch_number,
    "received": ErpBatch.received_on,
    "produced": ErpBatch.produced_on,
    "best_before": ErpBatch.best_before,
}


@router.get("/batches", response_model=BatchPage, summary="Chargenübersicht")
def list_batches(  # noqa: PLR0913, C901
    user: BatchesRead,
    db: DbSession,
    q: Annotated[str | None, Query(max_length=100)] = None,
    item_id: uuid.UUID | None = None,
    supplier_id: uuid.UUID | None = None,
    batch_type_id: uuid.UUID | None = None,
    warehouse_id: uuid.UUID | None = None,
    bin_id: uuid.UUID | None = None,
    quality_status: Literal["released", "quarantine", "blocked", "recalled"] | None = None,
    availability: Literal["in_stock", "empty", "all"] = "in_stock",
    produced_from: date | None = None,
    produced_to: date | None = None,
    best_before_to: date | None = None,
    sort: Literal["number", "received", "produced", "best_before"] = "received",
    descending: bool = True,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> BatchPage:
    """Suche in Chargen- und Lieferantenchargennummer, Artikelnummer und -bezeichnung
    (CH-UI-002). Bestand = Summe in den sichtbaren Lagern."""
    allowed = visible_warehouses(db, user)
    stmt = select(ErpBatch)
    if q and q.strip():
        term = q.strip().lower()
        items = select(ErpItem.id).where(
            func.lower(ErpItem.item_number).contains(term, autoescape=True)
            | func.lower(ErpItem.name1).contains(term, autoescape=True)
        )
        stmt = stmt.where(
            or_(
                func.lower(ErpBatch.batch_number).contains(term, autoescape=True),
                func.lower(ErpBatch.supplier_batch_number).contains(term, autoescape=True),
                ErpBatch.item_id.in_(items),
            )
        )
    for column, value in (
        (ErpBatch.item_id, item_id),
        (ErpBatch.supplier_id, supplier_id),
        (ErpBatch.batch_type_id, batch_type_id),
        (ErpBatch.quality_status, quality_status),
    ):
        if value is not None:
            stmt = stmt.where(column == value)
    if produced_from:
        stmt = stmt.where(ErpBatch.produced_on >= produced_from)
    if produced_to:
        stmt = stmt.where(ErpBatch.produced_on <= produced_to)
    if best_before_to:
        stmt = stmt.where(ErpBatch.best_before <= best_before_to)
    placed = select(ErpStockBalance.batch_id).where(ErpStockBalance.batch_id.is_not(None))
    if allowed is not None:
        placed = placed.where(ErpStockBalance.warehouse_id.in_(allowed or NO_SCOPE))
    if warehouse_id:
        placed = placed.where(ErpStockBalance.warehouse_id == warehouse_id)
    if bin_id:
        placed = placed.where(ErpStockBalance.bin_id == bin_id)
    if availability == "in_stock" or warehouse_id or bin_id:
        placed = placed.where(ErpStockBalance.quantity > 0)
    if availability == "in_stock" or warehouse_id or bin_id or allowed is not None:
        stmt = stmt.where(ErpBatch.id.in_(placed))
    if availability == "empty":
        stocked = select(ErpStockBalance.batch_id).where(
            ErpStockBalance.batch_id.is_not(None), ErpStockBalance.quantity > 0
        )
        if allowed is not None:
            stocked = stocked.where(ErpStockBalance.warehouse_id.in_(allowed or NO_SCOPE))
        stmt = stmt.where(ErpBatch.id.not_in(stocked))
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    column = SORTS[sort]
    order = column.desc().nulls_last() if descending else column.asc().nulls_last()
    rows = list(
        db.execute(
            stmt.order_by(order, ErpBatch.batch_number).offset(offset).limit(limit)
        ).scalars()
    )
    stocks = B.stock_of(db, [r.id for r in rows], allowed)
    cache: dict = {}
    return BatchPage(
        total=total,
        batches=[_summary(db, r, stocks.get(r.id, Decimal(0)), cache) for r in rows],
    )


# ===================================================================== Detail


class BatchStock(BaseModel):
    warehouse_id: uuid.UUID
    warehouse: str
    warehouse_kind: str
    bin_id: uuid.UUID
    bin: str
    quantity: Num


class BatchMovement(BaseModel):
    movement_id: uuid.UUID
    doc_number: str
    movement_type: str
    type_label: str
    booking_date: date
    posted_at: datetime
    posted_by: str | None
    reference: str | None
    warehouse: str
    bin: str
    quantity: Num


class BatchEventOut(BaseModel):
    kind: str
    created_at: datetime
    created_by: str | None
    from_status: str | None
    to_status: str | None
    changes: dict[str, list[str | None]] | None
    reason: str | None


class BatchDocument(BaseModel):
    id: uuid.UUID
    receipt_id: uuid.UUID
    kind: str
    filename: str
    uploaded_at: datetime


class BatchRelation(BaseModel):
    """Chargenbeziehung (CH-GEN-001/002): Vorgänger- oder Folgecharge mit Menge und Auftrag."""

    batch_id: uuid.UUID
    batch_number: str
    item_number: str
    item_name: str
    quantity: Num
    unit: str
    order_id: uuid.UUID
    order_number: str
    reversed: bool


class BatchDetail(BatchSummary):
    batch_type_id: uuid.UUID
    supplier_id: uuid.UUID | None
    initial_quantity: Num
    note: str | None
    version: int
    goods_receipt_id: uuid.UUID | None
    goods_receipt_number: str | None
    order_number: str | None
    created_at: datetime
    created_by: str | None
    best_before_required: bool
    stocks: list[BatchStock]
    movements: list[BatchMovement]
    events: list[BatchEventOut]
    documents: list[BatchDocument]
    #: Herkunft (verbrauchte Vorgängerchargen) und Verwendung (Folgechargen), 0.31.0
    parents: list[BatchRelation] = []
    children: list[BatchRelation] = []
    #: für Fertigungsaufträge reserviert (PROD-004)
    reserved: Num = Decimal(0)
    can_edit: bool
    can_release: bool
    can_block: bool


def _relations(db: Session, batch_id: uuid.UUID, *, up: bool) -> list[BatchRelation]:
    """Direkte Vorgänger (up) bzw. Folgechargen; die Menge ist immer die verbrauchte Menge der
    Vorgängercharge in deren Einheit."""
    link = ErpBatchLink
    mine, other = (
        (link.child_batch_id, link.parent_batch_id)
        if up
        else (
            link.parent_batch_id,
            link.child_batch_id,
        )
    )
    units = dict(db.execute(select(ErpUnit.id, ErpUnit.code)).all())
    out = []
    rows = db.execute(
        select(link, ErpBatch, ErpItem, ErpProductionOrder)
        .join(ErpBatch, ErpBatch.id == other)
        .join(ErpItem, ErpItem.id == ErpBatch.item_id)
        .join(ErpProductionOrder, ErpProductionOrder.id == link.production_order_id)
        .where(mine == batch_id)
        .order_by(link.created_at)
    ).all()
    for row, batch, item, order in rows:
        out.append(
            BatchRelation(
                batch_id=batch.id,
                batch_number=batch.batch_number,
                item_number=item.item_number,
                item_name=item.name1,
                quantity=row.quantity,
                unit=units.get(row.unit_id, ""),
                order_id=order.id,
                order_number=order.order_number,
                reversed=row.reversed,
            )
        )
    return out


def _names(db: Session, ids) -> dict[uuid.UUID, str]:  # noqa: ANN001
    wanted = {i for i in ids if i}
    if not wanted:
        return {}
    return dict(db.execute(select(User.id, User.display_name).where(User.id.in_(wanted))).all())


def _batch(db: Session, batch_id: uuid.UUID) -> ErpBatch:
    batch = db.get(ErpBatch, batch_id)
    if batch is None:
        raise not_found("Charge")
    return batch


def _in_scope(db: Session, batch: ErpBatch, allowed: set[uuid.UUID] | None) -> bool:
    """Charge liegt (oder lag) in einem sichtbaren Lager – oder hat noch nie Bestand gehabt."""
    if allowed is None:
        return True
    places = set(
        db.execute(
            select(ErpStockBalance.warehouse_id).where(ErpStockBalance.batch_id == batch.id)
        ).scalars()
    )
    return not places or bool(places & allowed)


def _detail(db: Session, user: User, batch: ErpBatch) -> BatchDetail:
    allowed = visible_warehouses(db, user)
    if not _in_scope(db, batch, allowed):
        raise not_found("Charge")
    perms = permissions_of(db, user)
    stmt = select(ErpStockBalance).where(
        ErpStockBalance.batch_id == batch.id, ErpStockBalance.quantity != 0
    )
    if allowed is not None:
        stmt = stmt.where(ErpStockBalance.warehouse_id.in_(allowed or NO_SCOPE))
    stocks = []
    for row in db.execute(stmt).scalars():
        warehouse, place = db.get(ErpWarehouse, row.warehouse_id), db.get(ErpBin, row.bin_id)
        stocks.append(
            BatchStock(
                warehouse_id=warehouse.id,
                warehouse=f"{warehouse.code} {warehouse.name}",
                warehouse_kind=warehouse.kind,
                bin_id=place.id,
                bin=place.code,
                quantity=row.quantity,
            )
        )
    stocks.sort(key=lambda s: (s.warehouse, s.bin))
    lines = (
        select(ErpStockMovementLine, ErpStockMovement)
        .join(ErpStockMovement, ErpStockMovement.id == ErpStockMovementLine.movement_id)
        .where(ErpStockMovementLine.batch_id == batch.id)
    )
    if allowed is not None:
        lines = lines.where(ErpStockMovementLine.warehouse_id.in_(allowed or NO_SCOPE))
    found = list(
        db.execute(
            lines.order_by(ErpStockMovement.posted_at.desc(), ErpStockMovement.doc_number.desc())
        ).all()
    )
    events = list(
        db.execute(
            select(ErpBatchEvent)
            .where(ErpBatchEvent.batch_id == batch.id)
            .order_by(ErpBatchEvent.created_at.desc())
        ).scalars()
    )
    names = _names(
        db,
        [batch.created_by, *(m.posted_by for _, m in found), *(e.created_by for e in events)],
    )
    places: dict = {}

    def where(line: ErpStockMovementLine) -> tuple[str, str]:
        if line.bin_id not in places:
            wh, place = db.get(ErpWarehouse, line.warehouse_id), db.get(ErpBin, line.bin_id)
            places[line.bin_id] = (f"{wh.code} {wh.name}", place.code)
        return places[line.bin_id]

    receipt = db.get(ErpGoodsReceipt, batch.goods_receipt_id) if batch.goods_receipt_id else None
    order = db.get(ErpPurchaseOrder, receipt.order_id) if receipt else None
    documents = []
    if receipt is not None:
        documents = [
            BatchDocument(
                id=d.id,
                receipt_id=receipt.id,
                kind=d.kind,
                filename=d.filename,
                uploaded_at=d.uploaded_at,
            )
            for d in db.execute(
                select(ErpReceiptDocument)
                .where(ErpReceiptDocument.receipt_id == receipt.id)
                .order_by(ErpReceiptDocument.uploaded_at)
            ).scalars()
        ]
    item = db.get(ErpItem, batch.item_id)
    return _summary(
        db,
        batch,
        sum((s.quantity for s in stocks), Decimal(0)),
        {},
        BatchDetail,
        batch_type_id=batch.batch_type_id,
        supplier_id=batch.supplier_id,
        initial_quantity=batch.initial_quantity,
        note=batch.note,
        version=batch.version,
        goods_receipt_id=receipt.id if receipt else None,
        goods_receipt_number=receipt.receipt_number if receipt else None,
        order_number=order.order_number if order else None,
        created_at=batch.created_at,
        created_by=names.get(batch.created_by),
        best_before_required=item.best_before_required,
        stocks=stocks,
        movements=[
            BatchMovement(
                movement_id=m.id,
                doc_number=m.doc_number,
                movement_type=m.movement_type,
                type_label=MOVEMENT_LABELS.get(m.movement_type, m.movement_type),
                booking_date=m.booking_date,
                posted_at=m.posted_at,
                posted_by=names.get(m.posted_by),
                reference=m.reference,
                warehouse=where(line)[0],
                bin=where(line)[1],
                quantity=line.quantity,
            )
            for line, m in found
        ],
        events=[
            BatchEventOut(
                kind=e.kind,
                created_at=e.created_at,
                created_by=names.get(e.created_by),
                from_status=e.from_status,
                to_status=e.to_status,
                changes=json.loads(e.changes) if e.changes else None,
                reason=e.reason,
            )
            for e in events
        ],
        documents=documents,
        parents=_relations(db, batch.id, up=True),
        reserved=db.execute(
            select(func.coalesce(func.sum(ErpProductionReservation.quantity), 0)).where(
                ErpProductionReservation.batch_id == batch.id
            )
        ).scalar_one(),
        children=_relations(db, batch.id, up=False),
        can_edit="erp.batches.edit" in perms,
        can_release="erp.batches.release" in perms and batch.quality_status != "released",
        can_block="erp.batches.block" in perms,
    )


@router.get("/batches/by-number", response_model=BatchDetail, summary="Charge zur Nummer")
def batch_by_number(
    user: BatchesRead,
    db: DbSession,
    number: Annotated[str, Query(min_length=1, max_length=200)],
) -> BatchDetail:
    """Für Scan und QR-Code: interne Chargennummer oder Link mit `?charge=`."""
    value = number.strip()
    if "charge=" in value:
        value = value.split("charge=", 1)[1].split("&", 1)[0]
    batch = db.execute(select(ErpBatch).where(ErpBatch.batch_number == value)).scalar()
    if batch is None:
        raise not_found("Charge")
    return _detail(db, user, batch)


@router.get("/batches/{batch_id}", response_model=BatchDetail, summary="Charge")
def get_batch(batch_id: uuid.UUID, user: BatchesRead, db: DbSession) -> BatchDetail:
    return _detail(db, user, _batch(db, batch_id))


# ===================================================================== Ändern und Status


class BatchPatch(BaseModel):
    version: int
    supplier_batch_number: str | None = Field(default=None, max_length=60)
    origin_country: str | None = Field(default=None, max_length=60)
    produced_on: date | None = None
    best_before: date | None = None
    note: str | None = Field(default=None, max_length=2000)

    _clean = text_fields("supplier_batch_number", "origin_country", "note")


def _scoped(db: Session, user: User, batch: ErpBatch) -> None:
    if not _in_scope(db, batch, visible_warehouses(db, user)):
        raise not_found("Charge")


@router.patch("/batches/{batch_id}", response_model=BatchDetail, summary="Chargenstammdaten")
def patch_batch(
    batch_id: uuid.UUID, body: BatchPatch, actor: BatchesEdit, db: DbSession
) -> BatchDetail:
    """Nur Stammdaten – der Bestand ergibt sich aus Buchungen (CH-STAMM-003)."""
    batch = _batch(db, batch_id)
    _scoped(db, actor, batch)
    if body.version != batch.version:
        raise conflict("Die Charge wurde zwischenzeitlich geändert. Bitte neu laden.")
    if batch.is_legacy and body.supplier_batch_number:
        raise HTTPException(
            422,
            detail="Altbestand: die Lieferantencharge ist unbekannt und wird nicht nachgetragen.",
        )
    try:
        B.update(db, actor, batch, body.model_dump(exclude={"version"}, exclude_unset=True))
    except B.BatchError as exc:
        db.rollback()
        raise _raise(exc) from None
    db.commit()
    return _detail(db, actor, batch)


class StatusIn(BaseModel):
    status: Literal["released", "quarantine", "blocked", "recalled"]
    reason: str | None = Field(default=None, max_length=300)

    _clean = text_fields("reason")


@router.post(
    "/batches/{batch_id}/status", response_model=BatchDetail, summary="Qualitätsstatus ändern"
)
def set_status(
    batch_id: uuid.UUID, body: StatusIn, user: BatchesRead, db: DbSession
) -> BatchDetail:
    """Freigeben braucht „Chargen freigeben“, Quarantäne/Sperre/Rückruf „Chargen sperren“."""
    needed = B.TRANSITIONS[body.status]
    if needed not in permissions_of(db, user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Keine Berechtigung.")
    batch = _batch(db, batch_id)
    _scoped(db, user, batch)
    previous = batch.quality_status
    try:
        B.change_status(db, user, batch, body.status, body.reason)
        if previous == "quarantine" and body.status == "released":
            B.move_after_release(db, user, batch, visible_warehouses(db, user))
    except B.BatchError as exc:
        db.rollback()
        raise _raise(exc) from None
    except core.StockError as exc:
        db.rollback()
        raise HTTPException(exc.status, detail=str(exc)) from None
    db.commit()
    return _detail(db, user, batch)


class ReleaseIn(BaseModel):
    batch_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)
    note: str | None = Field(default=None, max_length=300)

    _clean = text_fields("note")


class ReleaseOut(BaseModel):
    released: list[str]
    skipped: list[str]
    #: Umlagerungsbelege ins Rohmateriallager (0.33.0, Nr. 58 (5))
    moved: list[str] = []


@router.post(
    "/batches/release", response_model=ReleaseOut, summary="Geprüft: Chargen gemeinsam freigeben"
)
def release_many(body: ReleaseIn, user: BatchesRelease, db: DbSession) -> ReleaseOut:
    """Wareneingang geprüft (Nr. 55): alle Chargen in Quarantäne freigeben. Gesperrte oder
    zurückgerufene Chargen bleiben – die gibt nur eine einzelne, bewusste Freigabe frei."""
    released, skipped, moved = [], [], []
    allowed = visible_warehouses(db, user)
    for batch_id in dict.fromkeys(body.batch_ids):
        batch = db.get(ErpBatch, batch_id)
        if batch is None or not _in_scope(db, batch, allowed):
            raise not_found("Charge")
        if batch.quality_status != "quarantine":
            skipped.append(batch.batch_number)
            continue
        B.change_status(db, user, batch, "released", body.note or "Wareneingang geprüft")
        released.append(batch.batch_number)
        try:
            moved += B.move_after_release(db, user, batch, allowed)
        except core.StockError as exc:
            db.rollback()
            raise HTTPException(exc.status, detail=str(exc)) from None
    db.commit()
    return ReleaseOut(released=released, skipped=skipped, moved=moved)


# ===================================================================== Entnahmevorschlag


class Suggestion(BaseModel):
    batch_id: uuid.UUID
    batch_number: str
    supplier_batch_number: str | None
    quality_status: str
    quality_label: str
    received_on: date | None
    best_before: date | None
    warehouse_id: uuid.UUID
    warehouse: str
    bin_id: uuid.UUID
    bin: str
    quantity: Num
    usable: bool


@router.get(
    "/batches-suggest", response_model=list[Suggestion], summary="Chargen eines Artikels zur Wahl"
)
def suggest(
    user: BatchesRead,
    db: DbSession,
    item_id: uuid.UUID,
    bin_id: uuid.UUID | None = None,
) -> list[Suggestion]:
    """Chargen mit Bestand in der Reihenfolge der Entnahmestrategie (FIFO/FEFO/manuell);
    der erste freigegebene Eintrag ist der Vorschlag (CH-ART-005)."""
    item = db.get(ErpItem, item_id)
    if item is None:
        raise not_found("Artikel")
    allowed = visible_warehouses(db, user)
    out = []
    for batch, balance in B.suggest(db, item, bin_id, allowed):
        wh, place = db.get(ErpWarehouse, balance.warehouse_id), db.get(ErpBin, balance.bin_id)
        out.append(
            Suggestion(
                batch_id=batch.id,
                batch_number=batch.batch_number,
                supplier_batch_number=batch.supplier_batch_number,
                quality_status=batch.quality_status,
                quality_label=B.STATUS_LABELS[batch.quality_status],
                received_on=batch.received_on,
                best_before=batch.best_before,
                warehouse_id=wh.id,
                warehouse=f"{wh.code} {wh.name}",
                bin_id=place.id,
                bin=place.code,
                quantity=balance.quantity,
                usable=batch.quality_status in core.USABLE_BATCH,
            )
        )
    return out


# ===================================================================== Etiketten


def qr_content(batch: ErpBatch) -> str:
    """Link zur Chargendetailansicht (CH-ETI-003) – ohne öffentliche Adresse nur die Nummer,
    die sich in der Chargenverwaltung scannen lässt."""
    base = (get_settings().public_url or "").rstrip("/")
    return f"{base}/?charge={batch.batch_number}" if base else batch.batch_number


def _label(db: Session, batch: ErpBatch) -> erp_pdf.BatchLabelData:
    item = db.get(ErpItem, batch.item_id)
    unit = db.get(ErpUnit, item.unit_id)
    net = None
    if item.pack_quantity and unit is not None:
        net = f"{core._plain(item.pack_quantity)} {unit.code}"
    return erp_pdf.BatchLabelData(
        item_number=item.item_number,
        name1=item.name1,
        batch_number=batch.batch_number,
        supplier_batch_number=batch.supplier_batch_number,
        produced_on=batch.produced_on,
        best_before=batch.best_before,
        net_weight=net,
        origin_country=batch.origin_country,
        barcode=item.barcode,
        qr=qr_content(batch),
    )


@router.get("/labels/batches.pdf", summary="Chargenetiketten als PDF")
def batch_labels(
    user: BatchesRead,
    db: DbSession,
    batches: Annotated[list[str], Query(min_length=1, max_length=200)],
    label_format: Annotated[str, Query(alias="format")] = erp_pdf.DEFAULT_FORMAT,
    start: Annotated[int, Query(ge=1, le=100)] = 1,
) -> Response:
    """`batches=<Chargen-ID>:<Anzahl>` beliebig oft (CH-ETI-001/002)."""
    fmt = erp_pdf.FORMATS.get(label_format)
    if fmt is None:
        raise HTTPException(422, detail="Unbekanntes Etikettenformat.")
    if fmt.carton:
        raise HTTPException(422, detail="Kartonetiketten gibt es nur für Artikel.")
    if start > fmt.per_page:
        raise HTTPException(422, detail=f"Startposition 1 bis {fmt.per_page}.")
    allowed = visible_warehouses(db, user)
    labels: list = []
    for entry in batches:
        raw_id, _, raw_copies = entry.partition(":")
        try:
            batch_id = uuid.UUID(raw_id)
            copies = int(raw_copies) if raw_copies else 1
        except ValueError as exc:
            raise HTTPException(422, detail="Ungültige Etikettenauswahl.") from exc
        if not 1 <= copies <= 500:
            raise HTTPException(422, detail="Anzahl je Charge: 1 bis 500.")
        batch = db.get(ErpBatch, batch_id)
        if batch is None or not _in_scope(db, batch, allowed):
            raise not_found("Charge")
        labels += [_label(db, batch)] * copies
        if len(labels) > 1000:
            raise HTTPException(422, detail="Höchstens 1000 Etiketten je Druck.")
    content = erp_pdf.render_labels(labels, fmt, start)
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'inline; filename="chargenetiketten.pdf"',
            "Cache-Control": "private, no-store",
        },
    )
