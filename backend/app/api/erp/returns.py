"""Retouren gegen gebuchte Lieferscheine (0.36.1, Nr. 60 L6, r1–r3).

Lesen: ``erp.returns.read``; erfassen und ungeprüft stornieren: ``erp.returns.create`` (nur in
sichtbare Sperrlager); prüfen (Freigabe, Ausschuss): ``erp.returns.check`` (nur zwischen
sichtbaren Lagern). Jeder Endpunkt prüft das Recht serverseitig (AUTH-001).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.erp.common import Num, conflict, not_found, text_fields
from app.api.erp.invoices import InvoiceRefOut, refs
from app.api.erp.sales import _names, _partner_label
from app.auth.deps import DbSession
from app.erp import delivery as D
from app.erp import invoices as I
from app.erp import returns as R
from app.erp.access import visible_warehouses
from app.erp.models import (
    ErpBatch,
    ErpBin,
    ErpDeliveryNote,
    ErpPartner,
    ErpReturn,
    ErpSalesOrder,
    ErpStockMovement,
    ErpWarehouse,
)
from app.models import User
from app.permissions import Perm, permissions_of

router = APIRouter(tags=["ERP – Retouren"])
ReturnRead = Perm("erp.returns.read")
ReturnCreate = Perm("erp.returns.create")
ReturnCheck = Perm("erp.returns.check")
ReturnBins = Perm("erp.returns.create", "erp.returns.check")

QtyField = Field(gt=0, max_digits=18, decimal_places=6)


def _raise(exc: R.ReturnError) -> HTTPException:
    return HTTPException(exc.status, detail=str(exc))


# ===================================================================== Schemata


class ReturnLineIn(BaseModel):
    pick_id: uuid.UUID
    quantity: Decimal = QtyField


class ReturnIn(BaseModel):
    version: int
    return_date: date
    reason: str = Field(min_length=3, max_length=300)
    replacement: bool = False
    bin_id: uuid.UUID
    note: str | None = Field(default=None, max_length=5000)
    lines: list[ReturnLineIn] = Field(min_length=1, max_length=500)

    _clean = text_fields("reason", "note")


class CheckIn(BaseModel):
    version: int
    line_id: uuid.UUID
    decision: Literal["release", "scrap"]
    quantity: Decimal = QtyField
    bin_id: uuid.UUID


class CancelIn(BaseModel):
    version: int
    reason: str = Field(min_length=3, max_length=300)

    _clean = text_fields("reason")


class BinOut(BaseModel):
    warehouse_id: uuid.UUID
    warehouse: str
    bin_id: uuid.UUID
    bin: str


class ReturnOption(BaseModel):
    """Eine Entnahme des Lieferscheins und wie viel davon noch zurückgegeben werden kann."""

    pick_id: uuid.UUID
    position: int
    item_number: str | None
    description: str
    unit_code: str | None
    warehouse: str
    bin: str
    batch_id: uuid.UUID | None
    batch_number: str | None
    best_before: date | None
    delivered: Num
    returned: Num
    returnable: Num


class ReturnOptions(BaseModel):
    delivery_id: uuid.UUID
    delivery_number: str
    version: int
    order_number: str | None
    can_replace: bool
    options: list[ReturnOption]
    bins: list[BinOut]


class CheckOut(BaseModel):
    id: uuid.UUID
    decision: str
    decision_label: str
    quantity: Num
    warehouse: str
    bin: str
    movement_doc: str | None
    checked_at: datetime
    checked_by: str | None


class ReturnLineOut(BaseModel):
    id: uuid.UUID
    position: int
    item_number: str | None
    description: str
    unit_code: str | None
    batch_number: str | None
    quantity: Num
    checked: Num
    open_quantity: Num
    #: Platz der ursprünglichen Entnahme (Vorschlag für die Freigabe), falls dort zulässig
    suggested_bin_id: uuid.UUID | None = None
    source: str | None = None
    checks: list[CheckOut] = []


class ReturnSummary(BaseModel):
    id: uuid.UUID
    return_number: str
    status: str
    status_label: str
    return_date: date
    partner_id: uuid.UUID
    partner: str
    delivery_id: uuid.UUID
    delivery_number: str
    sales_order_id: uuid.UUID | None
    order_number: str | None
    replacement: bool
    reason: str


class ReturnDetail(ReturnSummary):
    note: str | None
    warehouse: str
    bin: str
    version: int
    created_by: str | None
    created_at: datetime
    movement_doc: str | None
    cancelled_at: datetime | None
    cancelled_by: str | None
    cancel_reason: str | None
    reversal_doc: str | None
    lines: list[ReturnLineOut]
    can_check: bool
    can_cancel: bool
    release_bins: list[BinOut] = []
    scrap_bins: list[BinOut] = []
    #: Gutschrift zur Retoure (0.37.0); möglich, wenn die Rechnung zum Lieferschein ausgegeben ist
    credit: InvoiceRefOut | None = None
    invoice: InvoiceRefOut | None = None
    can_credit: bool = False


# ===================================================================== Hilfen


def _label(warehouse: ErpWarehouse | None, bin_: ErpBin | None) -> tuple[str, str]:
    return (
        f"{warehouse.code} {warehouse.name}" if warehouse else "–",
        bin_.code if bin_ else "–",
    )


def _bins(targets: list[R.Target]) -> list[BinOut]:
    return [
        BinOut(
            warehouse_id=t.warehouse.id,
            warehouse=_label(t.warehouse, t.bin)[0],
            bin_id=t.bin.id,
            bin=t.bin.code,
        )
        for t in targets
    ]


def _doc(db: Session, movement_id: uuid.UUID | None) -> str | None:
    movement = db.get(ErpStockMovement, movement_id) if movement_id else None
    return movement.doc_number if movement else None


def _summary(db: Session, ret: ErpReturn, cls=ReturnSummary, **extra):  # noqa: ANN001, ANN202
    note = db.get(ErpDeliveryNote, ret.delivery_id)
    order = db.get(ErpSalesOrder, ret.sales_order_id) if ret.sales_order_id else None
    return cls(
        id=ret.id,
        return_number=ret.return_number,
        status=ret.status,
        status_label=R.STATUS_LABELS[ret.status],
        return_date=ret.return_date,
        partner_id=ret.partner_id,
        partner=_partner_label(db.get(ErpPartner, ret.partner_id)),
        delivery_id=ret.delivery_id,
        delivery_number=note.delivery_number,
        sales_order_id=ret.sales_order_id,
        order_number=order.order_number if order else None,
        replacement=ret.replacement,
        reason=ret.reason,
        **extra,
    )


def _get(db: Session, return_id: uuid.UUID, lock: bool = False) -> ErpReturn:
    ret = R.lock(db, return_id) if lock else db.get(ErpReturn, return_id)
    if ret is None:
        raise not_found("Retoure")
    return ret


def _version(ret: ErpReturn, version: int) -> None:
    if version != ret.version:
        raise conflict("Die Retoure wurde zwischenzeitlich geändert. Bitte neu laden.")


def _detail(db: Session, user: User, ret: ErpReturn) -> ReturnDetail:
    perms = permissions_of(db, user)
    allowed = visible_warehouses(db, user)
    rows = R.lines(db, ret.id)
    done = R.checks(db, [r.id for r in rows])
    can_check = (
        ret.status == "open"
        and "erp.returns.check" in perms
        and (allowed is None or ret.warehouse_id in allowed)
    )
    release = R.bins(db, "release", allowed) if can_check else []
    release_ids = {t.bin.id for t in release}
    names = _names(
        db,
        ret.created_by,
        ret.cancelled_by,
        *(c.checked_by for entries in done.values() for c in entries),
    )
    out_lines = []
    for row in rows:
        batch = db.get(ErpBatch, row.batch_id) if row.batch_id else None
        pick = R.pick_of(db, row)
        source = None
        if pick is not None:
            wh, bn = _label(db.get(ErpWarehouse, pick.warehouse_id), db.get(ErpBin, pick.bin_id))
            source = f"{wh} · {bn}"
        checked = R.checked_quantity(done[row.id])
        out_lines.append(
            ReturnLineOut(
                id=row.id,
                position=row.position,
                item_number=row.item_number,
                description=row.description,
                unit_code=row.unit_code,
                batch_number=batch.batch_number if batch else None,
                quantity=row.quantity,
                checked=checked,
                open_quantity=row.quantity - checked if ret.status != "cancelled" else 0,
                suggested_bin_id=pick.bin_id if pick and pick.bin_id in release_ids else None,
                source=source,
                checks=[
                    CheckOut(
                        id=c.id,
                        decision=c.decision,
                        decision_label=R.DECISION_LABELS[c.decision],
                        quantity=c.quantity,
                        warehouse=_label(db.get(ErpWarehouse, c.warehouse_id), None)[0],
                        bin=db.get(ErpBin, c.bin_id).code,
                        movement_doc=_doc(db, c.movement_id),
                        checked_at=c.checked_at,
                        checked_by=names.get(c.checked_by),
                    )
                    for c in done[row.id]
                ],
            )
        )
    warehouse, bin_ = _label(db.get(ErpWarehouse, ret.warehouse_id), db.get(ErpBin, ret.bin_id))
    unchecked = not any(done.values())
    return _summary(
        db,
        ret,
        ReturnDetail,
        note=ret.note,
        warehouse=warehouse,
        bin=bin_,
        version=ret.version,
        created_by=names.get(ret.created_by),
        created_at=ret.created_at,
        movement_doc=_doc(db, ret.movement_id),
        cancelled_at=ret.cancelled_at,
        cancelled_by=names.get(ret.cancelled_by),
        cancel_reason=ret.cancel_reason,
        reversal_doc=_doc(db, ret.reversal_movement_id),
        lines=out_lines,
        can_check=can_check,
        can_cancel=ret.status == "open"
        and unchecked
        and "erp.returns.create" in perms
        and (allowed is None or ret.warehouse_id in allowed),
        release_bins=_bins(release),
        scrap_bins=_bins(R.bins(db, "scrap", allowed)) if can_check else [],
        **_invoicing(db, ret, perms),
    )


def _invoicing(db: Session, ret: ErpReturn, perms: set[str]) -> dict:
    if "erp.invoices.read" not in perms:
        return {}
    credit = I.credit_of_return(db, ret.id)
    invoice = I.invoice_of_delivery(db, ret.delivery_id)
    return {
        "credit": refs([credit])[0] if credit else None,
        "invoice": refs([invoice])[0] if invoice else None,
        "can_credit": credit is None
        and ret.status != "cancelled"
        and invoice is not None
        and invoice.status == "issued"
        and I.created_before(invoice, ret)
        and "erp.invoices.edit" in perms,
    }


# ===================================================================== Endpunkte


@router.get("/returns", response_model=list[ReturnSummary], summary="Retouren")
def list_returns(
    user: ReturnRead,
    db: DbSession,
    status_filter: Literal["open", "checked", "cancelled", "all"] = Query(
        default="all", alias="status"
    ),
    delivery_id: uuid.UUID | None = None,
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=200, ge=1, le=500),
) -> list[ReturnSummary]:
    stmt = select(ErpReturn)
    if status_filter != "all":
        stmt = stmt.where(ErpReturn.status == status_filter)
    if delivery_id:
        stmt = stmt.where(ErpReturn.delivery_id == delivery_id)
    if q and q.strip():
        term = q.strip().lower()
        partners = select(ErpPartner.id).where(
            func.lower(ErpPartner.name).contains(term, autoescape=True)
            | func.lower(ErpPartner.partner_number).contains(term, autoescape=True)
        )
        notes = select(ErpDeliveryNote.id).where(
            func.lower(ErpDeliveryNote.delivery_number).contains(term, autoescape=True)
        )
        stmt = stmt.where(
            or_(
                func.lower(ErpReturn.return_number).contains(term, autoescape=True),
                ErpReturn.partner_id.in_(partners),
                ErpReturn.delivery_id.in_(notes),
            )
        )
    rows = db.execute(
        stmt.order_by(ErpReturn.return_date.desc(), ErpReturn.return_number.desc()).limit(limit)
    ).scalars()
    return [_summary(db, r) for r in rows]


@router.get("/returns/bins", response_model=list[BinOut], summary="Lagerplätze für Retouren")
def return_bins(
    user: ReturnBins,
    db: DbSession,
    purpose: Literal["quarantine", "release", "scrap"] = "quarantine",
) -> list[BinOut]:
    perms = permissions_of(db, user)
    needed = "erp.returns.create" if purpose == "quarantine" else "erp.returns.check"
    if needed not in perms:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Keine Berechtigung.")
    return _bins(R.bins(db, purpose, visible_warehouses(db, user)))


@router.get(
    "/deliveries/{delivery_id}/return-options",
    response_model=ReturnOptions,
    summary="Was sich zu einem Lieferschein zurückgeben lässt",
)
def return_options(delivery_id: uuid.UUID, user: ReturnCreate, db: DbSession) -> ReturnOptions:
    note = db.get(ErpDeliveryNote, delivery_id)
    if note is None:
        raise not_found("Lieferschein")
    if note.status != "posted":
        raise HTTPException(409, detail="Retouren gibt es nur zu gebuchten Lieferscheinen.")
    rows = {r.id: r for r in D.lines(db, note.id) if r.kind == "item"}
    entries = [p for group in D.picks(db, list(rows)).values() for p in group]
    done = R.returned_by_pick(db, [p.id for p in entries])
    options = []
    for pick in sorted(entries, key=lambda p: (rows[p.line_id].position, str(p.id))):
        line = rows[pick.line_id]
        batch = db.get(ErpBatch, pick.batch_id) if pick.batch_id else None
        warehouse, bin_ = _label(
            db.get(ErpWarehouse, pick.warehouse_id), db.get(ErpBin, pick.bin_id)
        )
        back = done.get(pick.id, Decimal(0))
        options.append(
            ReturnOption(
                pick_id=pick.id,
                position=line.position,
                item_number=line.item_number,
                description=line.description,
                unit_code=line.unit_code,
                warehouse=warehouse,
                bin=bin_,
                batch_id=pick.batch_id,
                batch_number=batch.batch_number if batch else None,
                best_before=batch.best_before if batch else None,
                delivered=pick.quantity,
                returned=back,
                returnable=max(pick.quantity - back, Decimal(0)),
            )
        )
    order = db.get(ErpSalesOrder, note.sales_order_id) if note.sales_order_id else None
    return ReturnOptions(
        delivery_id=note.id,
        delivery_number=note.delivery_number,
        version=note.version,
        order_number=order.order_number if order else None,
        can_replace=order is not None,
        options=options,
        bins=_bins(R.bins(db, "quarantine", visible_warehouses(db, user))),
    )


@router.post(
    "/deliveries/{delivery_id}/returns",
    response_model=ReturnDetail,
    status_code=201,
    summary="Retoure erfassen und ins Sperrlager buchen",
)
def create_return(
    delivery_id: uuid.UUID, body: ReturnIn, actor: ReturnCreate, db: DbSession
) -> ReturnDetail:
    note = D.lock(db, delivery_id)
    if note is None:
        raise not_found("Lieferschein")
    if body.version != note.version:
        raise conflict("Der Lieferschein wurde zwischenzeitlich geändert. Bitte neu laden.")
    data = R.ReturnData(
        return_date=body.return_date,
        reason=body.reason,
        replacement=body.replacement,
        bin_id=body.bin_id,
        note=body.note,
        lines=[R.LineData(line.pick_id, line.quantity) for line in body.lines],
    )
    try:
        ret = R.create(db, actor, note, data, visible_warehouses(db, actor))
        db.commit()
    except R.ReturnError as exc:
        db.rollback()
        raise _raise(exc) from None
    return _detail(db, actor, ret)


@router.get("/returns/{return_id}", response_model=ReturnDetail, summary="Retoure")
def get_return(return_id: uuid.UUID, user: ReturnRead, db: DbSession) -> ReturnDetail:
    return _detail(db, user, _get(db, return_id))


@router.post(
    "/returns/{return_id}/checks",
    response_model=ReturnDetail,
    summary="Prüfergebnis buchen (Freigabe oder Ausschuss)",
)
def check_return(
    return_id: uuid.UUID, body: CheckIn, actor: ReturnCheck, db: DbSession
) -> ReturnDetail:
    ret = _get(db, return_id, lock=True)
    _version(ret, body.version)
    try:
        R.check(
            db,
            actor,
            ret,
            body.line_id,
            body.decision,
            body.quantity,
            body.bin_id,
            visible_warehouses(db, actor),
        )
        db.commit()
    except R.ReturnError as exc:
        db.rollback()
        raise _raise(exc) from None
    return _detail(db, actor, ret)


@router.post(
    "/returns/{return_id}/cancel",
    response_model=ReturnDetail,
    summary="Ungeprüfte Retoure stornieren (Gegenbuchung aus dem Sperrlager)",
)
def cancel_return(
    return_id: uuid.UUID, body: CancelIn, actor: ReturnCreate, db: DbSession
) -> ReturnDetail:
    ret = _get(db, return_id, lock=True)
    _version(ret, body.version)
    try:
        R.cancel(db, actor, ret, body.reason, visible_warehouses(db, actor))
        db.commit()
    except R.ReturnError as exc:
        db.rollback()
        raise _raise(exc) from None
    return _detail(db, actor, ret)
