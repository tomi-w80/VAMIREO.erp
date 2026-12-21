"""Fertigungsaufträge (0.31.0, PROD-001 … 009, CH-FA-001 … 003, Nr. 56).

Jeder Endpunkt prüft Anmeldung und Recht serverseitig (AUTH-001). Lesen: alle mit
„Fertigungsaufträge ansehen“; Anlegen bis Abschließen: „Fertigungsaufträge verwalten“;
Rückmelden: „Fertigungsaufträge zurückmelden“ – gebucht wird nur in sichtbaren Lagern.
"""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.api.erp.common import Num, conflict, not_found, text_fields
from app.api.erp.work_groups import work_group_label
from app.auth.deps import DbSession
from app.core.config import get_settings
from app.erp import batches as B
from app.erp import bom as BOM
from app.erp import planning as PL
from app.erp import production as P
from app.erp import purchase
from app.erp import stock as core
from app.erp.access import ErpUser, visible_warehouses
from app.erp.models import (
    ErpBatch,
    ErpBin,
    ErpItem,
    ErpMachine,
    ErpProductionComponent,
    ErpProductionOrder,
    ErpProductionReport,
    ErpSalesOrder,
    ErpSalesOrderLine,
    ErpStockMovement,
    ErpStockMovementLine,
    ErpUnit,
    ErpWarehouse,
    ErpWorkGroup,
)
from app.files import organization as ORG
from app.models import User
from app.permissions import Perm, permissions_of
from app.reports import erp_pdf
from app.reports import pdf as PDF

router = APIRouter(prefix="/production-orders", tags=["ERP – Fertigungsaufträge"])
Read = Perm("erp.production.read")
Manage = Perm("erp.production.manage")
Report = Perm("erp.production.report")


def _raise(exc: P.ProductionError) -> HTTPException:
    if exc.details:
        return HTTPException(exc.status, detail={"message": str(exc), "shortages": exc.details})
    return HTTPException(exc.status, detail=str(exc))


# ------------------------------------------------------------------ Schemas


class OrderIn(BaseModel):
    item_id: uuid.UUID
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=6)
    priority: int = Field(default=2, ge=1, le=3)
    start_date: date | None = None
    due_date: date | None = None
    target_bin_id: uuid.UUID | None = None
    material_warehouse_id: uuid.UUID | None = None
    note: str | None = Field(default=None, max_length=5000)
    #: Arbeitsgruppe (Nr. 65): weggelassen = Vorschlag aus dem Artikel bzw. unverändert
    work_group_id: uuid.UUID | None = None
    #: ohne Stückliste anlegen (0.7.0, Nr. 88): keine Materialliste
    without_bom: bool = False

    _clean = text_fields("note")


class OrderUpdate(BaseModel):
    version: int
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=6)
    priority: int = Field(default=2, ge=1, le=3)
    start_date: date | None = None
    due_date: date | None = None
    target_bin_id: uuid.UUID | None = None
    material_warehouse_id: uuid.UUID | None = None
    note: str | None = Field(default=None, max_length=5000)
    #: Arbeitsgruppe (Nr. 65): weggelassen = Vorschlag aus dem Artikel bzw. unverändert
    work_group_id: uuid.UUID | None = None

    _clean = text_fields("note")


class VersionIn(BaseModel):
    version: int


class ReleaseIn(BaseModel):
    version: int
    allow_shortage: bool = False


class CancelIn(BaseModel):
    version: int
    reason: str = Field(min_length=1, max_length=300)

    _clean = text_fields("reason")


class ReservationRow(BaseModel):
    bin_id: uuid.UUID
    batch_id: uuid.UUID | None = None
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=6)


class ReservationsIn(BaseModel):
    version: int
    rows: list[ReservationRow] = Field(max_length=200)


class ConsumptionRow(BaseModel):
    component_id: uuid.UUID
    bin_id: uuid.UUID
    batch_id: uuid.UUID | None = None
    quantity: Decimal = Field(ge=0, max_digits=18, decimal_places=6)


class NewBatchIn(BaseModel):
    batch_number: str | None = Field(default=None, max_length=40)
    produced_on: date | None = None
    best_before: date | None = None
    origin_country: str | None = Field(default=None, max_length=60)
    note: str | None = Field(default=None, max_length=2000)

    _clean = text_fields("batch_number", "origin_country", "note")


class ReportBody(BaseModel):
    version: int
    quantity: Decimal = Field(ge=0, max_digits=18, decimal_places=6)
    scrap_quantity: Decimal = Field(default=Decimal(0), ge=0, max_digits=18, decimal_places=6)
    bin_id: uuid.UUID
    booking_date: date | None = None
    consumptions: list[ConsumptionRow] = Field(default_factory=list, max_length=500)
    new_batch: NewBatchIn | None = None
    note: str | None = Field(default=None, max_length=500)
    finish: bool = False
    idempotency_key: str | None = Field(default=None, max_length=64)
    #: Röstmeldung (0.33.0): Röster und Zeitpunkt; ohne Zeitzone = Ortszeit
    machine_id: uuid.UUID | None = None
    roasted_at: datetime | None = None
    #: Arbeitsgruppe dieser Rückmeldung (0.8.0, Nr. 89); leer = die des Auftrags
    work_group_id: uuid.UUID | None = None

    _clean = text_fields("note")


class ReservationOut(BaseModel):
    id: uuid.UUID
    warehouse_id: uuid.UUID
    warehouse: str
    bin_id: uuid.UUID
    bin: str
    batch_id: uuid.UUID | None
    batch_number: str | None
    quality_status: str | None
    best_before: date | None
    quantity: Num


class ComponentOut(BaseModel):
    id: uuid.UUID
    position: int
    item_id: uuid.UUID
    item_number: str
    item_name: str
    unit: str
    lot_managed: bool
    stock_managed: bool
    per_unit: Num
    scrap_percent: Num
    planned_quantity: Num
    consumed_quantity: Num
    #: Soll für die gebuchte Gutmenge (Mengenbilanz) und Differenz Ist − Soll
    target_for_produced: Num
    difference: Num
    reserved: Num
    open_need: Num
    note: str | None
    reservations: list[ReservationOut]
    #: offene Unterstufen, die dieses Material fertigen
    supplied_by: list[dict] = []


class ReportOut(BaseModel):
    id: uuid.UUID
    doc_number: str
    booking_date: date
    quantity: Num
    scrap_quantity: Num
    batch_id: uuid.UUID | None
    batch_number: str | None
    bin: str
    note: str | None
    reported_at: datetime
    reported_by: str | None
    reversed: bool
    reversal_doc: str | None
    can_reverse: bool
    consumptions: list[dict]
    #: Röstmeldung (0.33.0)
    machine: str | None = None
    roasted_at: datetime | None = None
    input_kg: Num | None = None
    output_kg: Num | None = None
    roast_loss_kg: Num | None = None
    roast_loss_percent: Num | None = None
    roast_warning: str | None = None
    #: Arbeitsgruppe der Rückmeldung (0.8.0, Nr. 89)
    work_group_id: uuid.UUID | None = None
    work_group: str | None = None


class RoastSummary(BaseModel):
    count: int
    input_kg: Num
    output_kg: Num
    loss_kg: Num
    #: gewichteter Einbrand aller nicht stornierten Röstvorgänge des Auftrags
    loss_percent: Num | None


class ClosingOut(BaseModel):
    released_reservations: Num
    open_components: list[dict]


class OrderSummary(BaseModel):
    id: uuid.UUID
    order_number: str
    item_id: uuid.UUID
    item_number: str
    item_name: str
    unit: str
    quantity: Num
    produced_quantity: Num
    status: str
    status_label: str
    priority: int
    start_date: date | None
    due_date: date | None
    #: Arbeitsgruppe (0.36.0, Nr. 65)
    work_group_id: uuid.UUID | None = None
    work_group: str | None = None


class OrderPage(BaseModel):
    total: int
    orders: list[OrderSummary]


class OrderDetail(OrderSummary):
    version: int
    bom_id: uuid.UUID | None
    bom_version: int | None
    scrap_quantity: Num
    lot_managed: bool
    target_bin_id: uuid.UUID | None
    target_bin: str | None
    material_warehouse_id: uuid.UUID | None
    material_warehouse: str | None
    note: str | None
    cancel_reason: str | None
    created_at: datetime
    created_by: str | None
    released_at: datetime | None
    released_by: str | None
    completed_at: datetime | None
    completed_by: str | None
    components: list[ComponentOut]
    reports: list[ReportOut]
    shortages: list[dict] = []
    closing: ClosingOut | None = None
    #: aus einem Fertigungsvorschlag (0.32.0): Herkunft des Bedarfs bei der Freigabe
    origin: list[dict] = []
    #: Hinweise, wenn der Bedarf gesunken ist (Nr. 54 f): Mehrmenge geht ins Lager
    notices: list[str] = []
    #: verknüpfte Stufen (0.32.0): übergeordneter Auftrag und Unterstufen
    parent: dict | None = None
    children: list[dict] = []
    #: zuletzt angelegte Unterstufen (Antwort auf „Unterstufen anlegen“)
    created_children: list[str] = []
    can_create_children: bool = False
    #: Röstauftrag (0.33.0): Richtwert, geplante Röstvorgänge, Einbrand der Röstmeldungen
    production_kind: str = "general"
    roast_loss_target: Num | None = None
    roast_loss_tolerance: Num | None = None
    planned_roasts: int | None = None
    roast_summary: RoastSummary | None = None
    can_manage: bool
    can_report: bool
    can_overproduce: bool


class PlaceOut(BaseModel):
    warehouse_id: uuid.UUID
    warehouse: str
    bin_id: uuid.UUID
    bin: str
    batch_id: uuid.UUID | None
    batch_number: str | None
    best_before: date | None
    free: Num


class ProposalRow(BaseModel):
    bin_id: uuid.UUID
    bin: str
    warehouse: str
    batch_id: uuid.UUID | None
    batch_number: str | None
    quantity: Num
    reserved: Num


class ProposalOut(BaseModel):
    component_id: uuid.UUID
    rows: list[ProposalRow]
    missing: Num


# ------------------------------------------------------------------ Hilfen


def _name(db: Session, user_id: uuid.UUID | None) -> str | None:
    user = db.get(User, user_id) if user_id else None
    return user.display_name if user else None


def _units(db: Session) -> dict[uuid.UUID, str]:
    return dict(db.execute(select(ErpUnit.id, ErpUnit.code)).all())


def _bin_label(db: Session, bin_id: uuid.UUID | None) -> tuple[str, str]:
    place = db.get(ErpBin, bin_id) if bin_id else None
    if place is None:
        return "", ""
    warehouse = db.get(ErpWarehouse, place.warehouse_id)
    return place.code, f"{warehouse.code} {warehouse.name}"


def _order(db: Session, order_id: uuid.UUID, lock: bool = False) -> ErpProductionOrder:
    stmt = select(ErpProductionOrder).where(ErpProductionOrder.id == order_id)
    if lock and core._locking(db):  # noqa: SLF001
        stmt = stmt.with_for_update()
    order = db.execute(stmt).scalar()
    if order is None:
        raise not_found("Fertigungsauftrag")
    return order


def _check_version(order: ErpProductionOrder, version: int) -> None:
    if order.version != version:
        raise conflict("Der Fertigungsauftrag wurde zwischenzeitlich geändert. Bitte neu laden.")


def _summary(db: Session, order: ErpProductionOrder, units: dict) -> OrderSummary:
    item = db.get(ErpItem, order.item_id)
    return OrderSummary(
        id=order.id,
        order_number=order.order_number,
        item_id=item.id,
        item_number=item.item_number,
        item_name=item.name1,
        unit=units.get(item.unit_id, ""),
        quantity=order.quantity,
        produced_quantity=order.produced_quantity,
        status=order.status,
        status_label=P.STATUS_LABELS[order.status],
        priority=order.priority,
        start_date=order.start_date,
        due_date=order.due_date,
        work_group_id=order.work_group_id,
        work_group=work_group_label(db.get(ErpWorkGroup, order.work_group_id))
        if order.work_group_id
        else None,
    )


def _can_reverse_report(
    order: ErpProductionOrder, entry: ErpProductionReport, user: User, perms: set[str]
) -> bool:
    if entry.reversal_movement_id is not None or order.status == "cancelled":
        return False
    if "erp.production.manage" in perms:
        return True
    reported = entry.reported_at.replace(tzinfo=entry.reported_at.tzinfo or UTC)
    same_day = reported.astimezone(core.BERLIN).date() == core.today_berlin()
    return "erp.production.report" in perms and entry.reported_by == user.id and same_day


def _machine(db: Session, machine_id: uuid.UUID | None) -> ErpMachine | None:
    return db.get(ErpMachine, machine_id) if machine_id else None


def _roast_summary(db: Session, order: ErpProductionOrder) -> RoastSummary:
    rows = list(
        db.execute(
            select(ErpProductionReport).where(
                ErpProductionReport.order_id == order.id,
                ErpProductionReport.reversal_movement_id.is_(None),
                ErpProductionReport.input_kg.is_not(None),
            )
        ).scalars()
    )
    total_in = sum((r.input_kg for r in rows), Decimal(0))
    total_out = sum((r.output_kg for r in rows), Decimal(0))
    loss = sum((r.roast_loss_kg for r in rows), Decimal(0))
    return RoastSummary(
        count=len(rows),
        input_kg=total_in,
        output_kg=total_out,
        loss_kg=loss,
        loss_percent=(loss / total_in * 100).quantize(Decimal("0.001")) if total_in else None,
    )


def _link(db: Session, order: ErpProductionOrder) -> dict:
    item = db.get(ErpItem, order.item_id)
    return {
        "id": str(order.id),
        "order_number": order.order_number,
        "item_number": item.item_number,
        "item_name": item.name1,
        "quantity": core.num(order.quantity),
        "produced_quantity": core.num(order.produced_quantity),
        "status": order.status,
        "status_label": P.STATUS_LABELS[order.status],
    }


def _has_sub_levels(db: Session, order: ErpProductionOrder) -> bool:
    for comp in P.components(db, order.id):
        item = db.get(ErpItem, comp.item_id)
        if item.item_type in BOM.HEAD_TYPES and BOM.released_bom(db, item.id) is not None:
            return True
    return False


def _detail(  # noqa: PLR0913
    db: Session,
    user: User,
    order: ErpProductionOrder,
    *,
    shortages: list[P.Shortage] | None = None,
    closing: P.Closing | None = None,
    created_children: list[ErpProductionOrder] | None = None,
) -> OrderDetail:
    perms = permissions_of(db, user)
    children = P.children_of(db, order.id)
    units = _units(db)
    item = db.get(ErpItem, order.item_id)
    reservations = P.reservations(db, order.id)
    comps = []
    for comp in P.components(db, order.id):
        comp_item = db.get(ErpItem, comp.item_id)
        rows = []
        for r in (x for x in reservations if x.component_id == comp.id):
            bin_code, wh = _bin_label(db, r.bin_id)
            batch = db.get(ErpBatch, r.batch_id) if r.batch_id else None
            rows.append(
                ReservationOut(
                    id=r.id,
                    warehouse_id=r.warehouse_id,
                    warehouse=wh,
                    bin_id=r.bin_id,
                    bin=bin_code,
                    batch_id=r.batch_id,
                    batch_number=batch.batch_number if batch else None,
                    quality_status=batch.quality_status if batch else None,
                    best_before=batch.best_before if batch else None,
                    quantity=r.quantity,
                )
            )
        target = P._up(comp.per_unit * order.produced_quantity)  # noqa: SLF001
        open_need = (
            P._open_need(comp, order)  # noqa: SLF001
            if order.status not in ("completed", "cancelled")
            else Decimal(0)
        )
        comps.append(
            ComponentOut(
                id=comp.id,
                position=comp.position,
                item_id=comp_item.id,
                item_number=comp_item.item_number,
                item_name=comp_item.name1,
                unit=units.get(comp_item.unit_id, ""),
                lot_managed=comp_item.lot_managed,
                stock_managed=comp_item.stock_managed,
                per_unit=comp.per_unit.normalize(),
                scrap_percent=comp.scrap_percent,
                planned_quantity=comp.planned_quantity,
                consumed_quantity=comp.consumed_quantity,
                target_for_produced=target,
                difference=comp.consumed_quantity - target,
                reserved=sum((r.quantity for r in rows), Decimal(0)),
                open_need=open_need,
                note=comp.note,
                reservations=rows,
                supplied_by=[
                    _link(db, c)
                    for c in children
                    if c.item_id == comp.item_id and c.status != "cancelled"
                ],
            )
        )
    reports = []
    for entry in db.execute(
        select(ErpProductionReport)
        .where(ErpProductionReport.order_id == order.id)
        .order_by(ErpProductionReport.reported_at)
    ).scalars():
        movement = db.get(ErpStockMovement, entry.movement_id)
        reversal = (
            db.get(ErpStockMovement, entry.reversal_movement_id)
            if entry.reversal_movement_id
            else None
        )
        batch = db.get(ErpBatch, entry.batch_id) if entry.batch_id else None
        consumptions = []
        for line in db.execute(
            select(ErpStockMovementLine).where(
                ErpStockMovementLine.movement_id == movement.id,
                ErpStockMovementLine.quantity < 0,
            )
        ).scalars():
            line_item = db.get(ErpItem, line.item_id)
            line_batch = db.get(ErpBatch, line.batch_id) if line.batch_id else None
            consumptions.append(
                {
                    "item_number": line_item.item_number,
                    "item_name": line_item.name1,
                    "unit": units.get(line_item.unit_id, ""),
                    "batch_number": line_batch.batch_number if line_batch else None,
                    "batch_id": str(line_batch.id) if line_batch else None,
                    "bin": _bin_label(db, line.bin_id)[0],
                    "quantity": core.num(-line.quantity),
                }
            )
        reports.append(
            ReportOut(
                id=entry.id,
                doc_number=movement.doc_number,
                booking_date=entry.booking_date,
                quantity=entry.quantity,
                scrap_quantity=entry.scrap_quantity,
                batch_id=entry.batch_id,
                batch_number=batch.batch_number if batch else None,
                bin=_bin_label(db, entry.bin_id)[0],
                note=entry.note,
                reported_at=entry.reported_at,
                reported_by=_name(db, entry.reported_by),
                reversed=reversal is not None,
                reversal_doc=reversal.doc_number if reversal else None,
                can_reverse=_can_reverse_report(order, entry, user, perms),
                consumptions=consumptions,
                machine=machine.name if (machine := _machine(db, entry.machine_id)) else None,
                roasted_at=entry.roasted_at,
                input_kg=entry.input_kg,
                output_kg=entry.output_kg,
                roast_loss_kg=entry.roast_loss_kg,
                roast_loss_percent=entry.roast_loss_percent,
                roast_warning=entry.roast_warning,
                work_group_id=entry.work_group_id,
                work_group=work_group_label(db.get(ErpWorkGroup, entry.work_group_id))
                if entry.work_group_id
                else None,
            )
        )
    target_code, _ = _bin_label(db, order.target_bin_id)
    target_wh = None
    if order.target_bin_id:
        target_wh = _bin_label(db, order.target_bin_id)[1]
    material = (
        db.get(ErpWarehouse, order.material_warehouse_id) if order.material_warehouse_id else None
    )
    base = _summary(db, order, units)
    return OrderDetail(
        **base.model_dump(),
        version=order.version,
        bom_id=order.bom_id,
        bom_version=order.bom_version,
        scrap_quantity=order.scrap_quantity,
        lot_managed=item.lot_managed,
        target_bin_id=order.target_bin_id,
        target_bin=f"{target_wh} · {target_code}" if target_code else None,
        material_warehouse_id=order.material_warehouse_id,
        material_warehouse=f"{material.code} {material.name}" if material else None,
        note=order.note,
        cancel_reason=order.cancel_reason,
        created_at=order.created_at,
        created_by=_name(db, order.created_by),
        released_at=order.released_at,
        released_by=_name(db, order.released_by),
        completed_at=order.completed_at,
        completed_by=_name(db, order.completed_by),
        components=comps,
        reports=reports,
        shortages=[
            {
                "item_number": s.item_number,
                "name1": s.name1,
                "needed": core.num(s.needed),
                "reserved": core.num(s.reserved),
                "missing": core.num(s.missing),
            }
            for s in shortages or []
        ],
        closing=ClosingOut(
            released_reservations=closing.released_reservations,
            open_components=closing.open_components,
        )
        if closing
        else None,
        production_kind=item.production_kind,
        roast_loss_target=item.roast_loss_target,
        roast_loss_tolerance=item.roast_loss_tolerance,
        planned_roasts=P.planned_roasts(db, order),
        roast_summary=_roast_summary(db, order) if item.production_kind == "roasting" else None,
        origin=PL.sources_of(order.origin),
        parent=_link(db, db.get(ErpProductionOrder, order.parent_order_id))
        if order.parent_order_id
        else None,
        children=[_link(db, c) for c in children],
        created_children=[c.order_number for c in created_children or []],
        can_create_children="erp.production.manage" in perms
        and order.status not in ("completed", "cancelled")
        and _has_sub_levels(db, order),
        notices=_notices(db, order, PL.sources_of(order.origin)),
        can_manage="erp.production.manage" in perms,
        can_report="erp.production.report" in perms,
        can_overproduce="erp.production.manage" in perms,
    )


def _sales_quantity(db: Session, order: ErpSalesOrder, item_id: uuid.UUID) -> Decimal:
    return sum(
        (
            r.quantity or Decimal(0)
            for r in db.execute(
                select(ErpSalesOrderLine).where(
                    ErpSalesOrderLine.order_id == order.id,
                    ErpSalesOrderLine.item_id == item_id,
                    ErpSalesOrderLine.kind == "item",
                )
            ).scalars()
        ),
        Decimal(0),
    )


def _notices(db: Session, order: ErpProductionOrder, origin: list[dict]) -> list[str]:
    """Nr. 54 f: Freigegebene Aufträge bleiben bestehen; sinkt der Bedarf eines Kundenauftrags,
    zeigt der Fertigungsauftrag einen Hinweis – die Mehrmenge geht ins Lager."""
    if order.status in ("completed", "cancelled"):
        return []
    out = []
    for source in origin:
        if source.get("kind") != "sales_order" or not source.get("id"):
            continue
        try:
            sales = db.get(ErpSalesOrder, uuid.UUID(source["id"]))
        except ValueError:
            continue
        if sales is None:
            continue
        label = source.get("label") or sales.order_number
        if sales.status == "cancelled":
            out.append(
                f"Kundenauftrag {label} wurde storniert – die Menge dieses Auftrags geht ins "
                "Lager, falls Sie ihn nicht anpassen."
            )
            continue
        before = Decimal(str(source.get("quantity") or "0").replace(",", "."))
        now = _sales_quantity(db, sales, order.item_id)
        if now < before:
            out.append(
                f"Kundenauftrag {label}: Menge von {core._plain(before)} auf "  # noqa: SLF001
                f"{core._plain(now)} verringert – die Mehrmenge geht ins Lager."  # noqa: SLF001
            )
    return out


def _data(body: OrderIn | OrderUpdate) -> P.OrderData:
    return P.OrderData(
        quantity=body.quantity,
        priority=body.priority,
        start_date=body.start_date,
        due_date=body.due_date,
        target_bin_id=body.target_bin_id,
        material_warehouse_id=body.material_warehouse_id,
        note=body.note,
        work_group_id=body.work_group_id,
        work_group_given="work_group_id" in body.model_fields_set,
        without_bom=getattr(body, "without_bom", False),
    )


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise conflict(
            "Die Änderung kollidierte mit einer anderen. Bitte erneut versuchen."
        ) from None


# ------------------------------------------------------------------ Liste und Anlage

StatusFilter = Literal[
    "open", "all", "draft", "planned", "released", "running", "done", "cancelled"
]
GROUPS = {
    "open": P.OPEN,
    "draft": ("draft",),
    "planned": ("planned",),
    "released": ("released",),
    "running": ("in_progress", "partial"),
    "done": ("completed",),
    "cancelled": ("cancelled",),
}


@router.get("", response_model=OrderPage, summary="Fertigungsaufträge")
def list_orders(  # noqa: PLR0913
    user: Read,
    db: DbSession,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status_filter: Annotated[StatusFilter, Query(alias="status")] = "open",
    item_id: uuid.UUID | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> OrderPage:
    stmt = select(ErpProductionOrder).join(ErpItem, ErpItem.id == ErpProductionOrder.item_id)
    if status_filter != "all":
        stmt = stmt.where(ErpProductionOrder.status.in_(GROUPS[status_filter]))
    if item_id:
        stmt = stmt.where(ErpProductionOrder.item_id == item_id)
    if q and q.strip():
        like = f"%{q.strip().lower().replace('%', '').replace('_', '')}%"
        stmt = stmt.where(
            or_(
                func.lower(ErpProductionOrder.order_number).like(like),
                func.lower(ErpItem.item_number).like(like),
                func.lower(ErpItem.name1).like(like),
            )
        )
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(
        stmt.order_by(
            ErpProductionOrder.priority,
            ErpProductionOrder.due_date.is_(None),
            ErpProductionOrder.due_date,
            ErpProductionOrder.order_number.desc(),
        )
        .offset(offset)
        .limit(limit)
    ).scalars()
    units = _units(db)
    return OrderPage(total=total, orders=[_summary(db, o, units) for o in rows])


@router.post(
    "",
    response_model=OrderDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Fertigungsauftrag anlegen",
)
def create_order(body: OrderIn, actor: Manage, db: DbSession) -> OrderDetail:
    item = db.get(ErpItem, body.item_id)
    if item is None:
        raise not_found("Artikel")
    try:
        order = P.create(db, actor, item, _data(body))
        db.commit()
    except P.ProductionError as exc:
        db.rollback()
        raise _raise(exc) from None
    purchase.check_items_after_commit(db)
    return _detail(db, actor, order)


@router.get("/by-number", response_model=OrderDetail, summary="Fertigungsauftrag zur Nummer")
def by_number(
    user: Read, db: DbSession, number: Annotated[str, Query(min_length=1, max_length=200)]
) -> OrderDetail:
    """Für den QR-Code des Ausdrucks: akzeptiert die Nummer oder den Link mit `fa=`."""
    text = number.strip()
    if "fa=" in text:
        text = text.split("fa=", 1)[1].split("&", 1)[0]
    order = db.execute(
        select(ErpProductionOrder).where(ErpProductionOrder.order_number == text.upper())
    ).scalar()
    if order is None:
        raise not_found("Fertigungsauftrag")
    return _detail(db, user, order)


@router.get("/{order_id}", response_model=OrderDetail, summary="Fertigungsauftrag")
def get_order(order_id: uuid.UUID, user: Read, db: DbSession) -> OrderDetail:
    return _detail(db, user, _order(db, order_id))


@router.put("/{order_id}", response_model=OrderDetail, summary="Fertigungsauftrag ändern")
def update_order(
    order_id: uuid.UUID, body: OrderUpdate, actor: Manage, db: DbSession
) -> OrderDetail:
    order = _order(db, order_id, lock=True)
    _check_version(order, body.version)
    try:
        P.update(db, actor, order, _data(body))
        _commit(db)
    except P.ProductionError as exc:
        db.rollback()
        raise _raise(exc) from None
    purchase.check_items_after_commit(db)
    return _detail(db, actor, order)


def _action(order_id: uuid.UUID, version: int, actor: User, db: Session, fn) -> OrderDetail:  # noqa: ANN001
    order = _order(db, order_id, lock=True)
    _check_version(order, version)
    try:
        fn(order)
        _commit(db)
    except P.ProductionError as exc:
        db.rollback()
        raise _raise(exc) from None
    purchase.check_items_after_commit(db)
    return _detail(db, actor, order)


@router.post("/{order_id}/refresh-bom", response_model=OrderDetail, summary="Stückliste neu")
def refresh_bom(order_id: uuid.UUID, body: VersionIn, actor: Manage, db: DbSession) -> OrderDetail:
    return _action(order_id, body.version, actor, db, lambda o: P.refresh_bom(db, actor, o))


@router.post("/{order_id}/plan", response_model=OrderDetail, summary="Planen")
def plan(order_id: uuid.UUID, body: VersionIn, actor: Manage, db: DbSession) -> OrderDetail:
    return _action(order_id, body.version, actor, db, lambda o: P.plan(db, actor, o))


@router.post("/{order_id}/release", response_model=OrderDetail, summary="Freigeben und reservieren")
def release(order_id: uuid.UUID, body: ReleaseIn, actor: Manage, db: DbSession) -> OrderDetail:
    order = _order(db, order_id, lock=True)
    _check_version(order, body.version)
    allowed = visible_warehouses(db, actor)
    try:
        shortages = P.release(db, actor, order, allowed, allow_shortage=body.allow_shortage)
        _commit(db)
    except P.ProductionError as exc:
        db.rollback()
        raise _raise(exc) from None
    purchase.check_items_after_commit(db, [c.item_id for c in P.components(db, order.id)])
    return _detail(db, actor, order, shortages=shortages)


@router.post("/{order_id}/start", response_model=OrderDetail, summary="Produktion starten")
def start(order_id: uuid.UUID, body: VersionIn, user: ErpUser, db: DbSession) -> OrderDetail:
    perms = permissions_of(db, user)
    if not perms & {"erp.production.manage", "erp.production.report"}:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Keine Berechtigung.")
    return _action(order_id, body.version, user, db, lambda o: P.start(db, user, o))


@router.post("/{order_id}/complete", response_model=OrderDetail, summary="Abschließen")
def complete(order_id: uuid.UUID, body: VersionIn, actor: Manage, db: DbSession) -> OrderDetail:
    order = _order(db, order_id, lock=True)
    _check_version(order, body.version)
    try:
        closing = P.complete(db, actor, order)
        _commit(db)
    except P.ProductionError as exc:
        db.rollback()
        raise _raise(exc) from None
    purchase.check_items_after_commit(db, [c.item_id for c in P.components(db, order.id)])
    return _detail(db, actor, order, closing=closing)


@router.post("/{order_id}/cancel", response_model=OrderDetail, summary="Stornieren")
def cancel(order_id: uuid.UUID, body: CancelIn, actor: Manage, db: DbSession) -> OrderDetail:
    return _action(order_id, body.version, actor, db, lambda o: P.cancel(db, actor, o, body.reason))


@router.post(
    "/{order_id}/children",
    response_model=OrderDetail,
    summary="Unterstufen anlegen (verknüpfte Fertigungsaufträge für Halbfertigteile)",
)
def create_children(
    order_id: uuid.UUID, body: VersionIn, actor: Manage, db: DbSession
) -> OrderDetail:
    order = _order(db, order_id, lock=True)
    _check_version(order, body.version)
    allowed = visible_warehouses(db, actor)
    try:
        created = P.create_children(db, actor, order, allowed)
        _commit(db)
    except P.ProductionError as exc:
        db.rollback()
        raise _raise(exc) from None
    purchase.check_items_after_commit(db)
    return _detail(db, actor, order, created_children=created)


def _pdf(db: Session, user: User, order: ErpProductionOrder) -> bytes:
    units = _units(db)
    item = db.get(ErpItem, order.item_id)
    children = P.children_of(db, order.id)
    reservations = P.reservations(db, order.id)
    comps = []
    for comp in P.components(db, order.id):
        comp_item = db.get(ErpItem, comp.item_id)
        rows = []
        for r in (x for x in reservations if x.component_id == comp.id):
            bin_code, wh = _bin_label(db, r.bin_id)
            batch = db.get(ErpBatch, r.batch_id) if r.batch_id else None
            rows.append(
                erp_pdf.ProductionReservationData(
                    place=f"{wh.split(' ')[0]} {bin_code}",
                    batch_number=batch.batch_number if batch else None,
                    best_before=batch.best_before if batch else None,
                    quantity=r.quantity,
                )
            )
        comps.append(
            erp_pdf.ProductionComponentData(
                position=comp.position,
                item_number=comp_item.item_number,
                name=comp_item.name1,
                unit=units.get(comp_item.unit_id, ""),
                planned=comp.planned_quantity,
                open_need=P._open_need(comp, order),  # noqa: SLF001
                lot_managed=comp_item.lot_managed,
                reservations=rows,
                supplied_by=[
                    c.order_number
                    for c in children
                    if c.item_id == comp.item_id and c.status != "cancelled"
                ],
            )
        )
    target_code, target_wh = _bin_label(db, order.target_bin_id)
    material = (
        db.get(ErpWarehouse, order.material_warehouse_id) if order.material_warehouse_id else None
    )
    parent = db.get(ErpProductionOrder, order.parent_order_id) if order.parent_order_id else None
    origin = [
        f"{s.get('label')} ({s.get('quantity')})"
        if s.get("kind") != "min_stock"
        else f"Mindestbestand ({s.get('quantity')})"
        for s in PL.sources_of(order.origin)
    ]
    base = (get_settings().public_url or "").rstrip("/")
    data = erp_pdf.ProductionOrderData(
        order_number=order.order_number,
        status_label=P.STATUS_LABELS[order.status],
        released=order.status in (*P.REPORTABLE, "completed"),
        item_number=item.item_number,
        item_name=item.name1,
        unit=units.get(item.unit_id, ""),
        quantity=order.quantity,
        produced=order.produced_quantity,
        priority=P.PRIORITY_LABELS[order.priority],
        start_date=order.start_date,
        due_date=order.due_date,
        target_bin=f"{target_wh} · {target_code}" if target_code else None,
        material_warehouse=f"{material.code} {material.name}" if material else None,
        work_group=work_group_label(db.get(ErpWorkGroup, order.work_group_id))
        if order.work_group_id
        else None,
        bom_version=order.bom_version,
        lot_managed=item.lot_managed,
        note=order.note,
        parent=f"{parent.order_number} ({db.get(ErpItem, parent.item_id).item_number})"
        if parent
        else None,
        origin=origin,
        components=comps,
        qr=f"{base}/?fa={order.order_number}" if base else order.order_number,
    )
    logo = ORG.logo_path()
    context = PDF.ReportContext(
        org_name=ORG.get(db, ORG.ORG_NAME),
        org_logo=logo if ORG.get(db, ORG.ORG_LOGO) and logo.is_file() else None,
        generated_by=user.display_name,
        generated_at=datetime.now(UTC),
        signature_images={},
    )
    return erp_pdf.render_production_order(data, context)


@router.get("/{order_id}/pdf", summary="Fertigungsauftrag als PDF (Arbeitspapier)")
def order_pdf(order_id: uuid.UUID, user: Read, db: DbSession) -> Response:
    order = _order(db, order_id)
    if order.status == "cancelled":
        raise conflict("Ein stornierter Fertigungsauftrag wird nicht gedruckt.")
    content = _pdf(db, user, order)
    audit.record(
        db,
        "erp.production.pdf",
        actor_id=user.id,
        entity="erp_production_order",
        entity_id=order.id,
        details={"order": order.order_number},
    )
    db.commit()
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="fertigungsauftrag-{order.order_number}.pdf"',
            "Cache-Control": "private, no-store",
        },
    )


# ------------------------------------------------------------------ Reservierungen


def _component(
    db: Session, order: ErpProductionOrder, comp_id: uuid.UUID
) -> ErpProductionComponent:
    comp = db.get(ErpProductionComponent, comp_id)
    if comp is None or comp.order_id != order.id:
        raise not_found("Materialposition")
    return comp


@router.get(
    "/{order_id}/components/{component_id}/places",
    response_model=list[PlaceOut],
    summary="Freier Bestand für eine Materialposition",
)
def places(
    order_id: uuid.UUID, component_id: uuid.UUID, user: Read, db: DbSession
) -> list[PlaceOut]:
    order = _order(db, order_id)
    comp = _component(db, order, component_id)
    item = db.get(ErpItem, comp.item_id)
    allowed = visible_warehouses(db, user)
    out = []
    for place in P.candidates(db, item, order, allowed):
        bin_code, wh = _bin_label(db, place.bin_id)
        batch = db.get(ErpBatch, place.batch_id) if place.batch_id else None
        out.append(
            PlaceOut(
                warehouse_id=place.warehouse_id,
                warehouse=wh,
                bin_id=place.bin_id,
                bin=bin_code,
                batch_id=place.batch_id,
                batch_number=batch.batch_number if batch else None,
                best_before=batch.best_before if batch else None,
                free=place.free,
            )
        )
    return out


@router.put(
    "/{order_id}/components/{component_id}/reservations",
    response_model=OrderDetail,
    summary="Reservierungen einer Materialposition ändern",
)
def set_reservations(
    order_id: uuid.UUID,
    component_id: uuid.UUID,
    body: ReservationsIn,
    actor: Manage,
    db: DbSession,
) -> OrderDetail:
    order = _order(db, order_id, lock=True)
    _check_version(order, body.version)
    comp = _component(db, order, component_id)
    allowed = visible_warehouses(db, actor)
    rows = [P.ReservationIn(r.bin_id, r.batch_id, r.quantity) for r in body.rows]
    try:
        P.set_reservations(db, actor, order, comp, rows, allowed)
        _commit(db)
    except P.ProductionError as exc:
        db.rollback()
        raise _raise(exc) from None
    purchase.check_items_after_commit(db, [comp.item_id])
    return _detail(db, actor, order)


@router.post("/{order_id}/reserve", response_model=OrderDetail, summary="Neu reservieren")
def reserve_again(
    order_id: uuid.UUID, body: VersionIn, actor: Manage, db: DbSession
) -> OrderDetail:
    """Reservierungen für den offenen Bedarf neu vorschlagen (z. B. nach einem Wareneingang)."""
    order = _order(db, order_id, lock=True)
    _check_version(order, body.version)
    if order.status not in P.REPORTABLE:
        raise conflict("Reservieren lässt sich nur ein freigegebener Auftrag.")
    allowed = visible_warehouses(db, actor)
    shortages = P.reserve(db, actor, order, allowed)
    P._touch(order, actor)  # noqa: SLF001
    _commit(db)
    purchase.check_items_after_commit(db, [c.item_id for c in P.components(db, order.id)])
    return _detail(db, actor, order, shortages=shortages)


# ------------------------------------------------------------------ Rückmeldung


@router.get(
    "/{order_id}/report-proposal",
    response_model=list[ProposalOut],
    summary="Verbrauchsvorschlag für eine Gutmenge",
)
def report_proposal(
    order_id: uuid.UUID,
    user: Read,
    db: DbSession,
    quantity: Annotated[Decimal, Query(ge=0, max_digits=18, decimal_places=6)],
) -> list[ProposalOut]:
    order = _order(db, order_id)
    out = []
    for entry in P.proposal(db, order, quantity):
        rows = []
        for row in entry["rows"]:
            bin_code, wh = _bin_label(db, row["bin_id"])
            batch = db.get(ErpBatch, row["batch_id"]) if row["batch_id"] else None
            rows.append(
                ProposalRow(
                    bin_id=row["bin_id"],
                    bin=bin_code,
                    warehouse=wh,
                    batch_id=row["batch_id"],
                    batch_number=batch.batch_number if batch else None,
                    quantity=row["quantity"],
                    reserved=row["reserved"],
                )
            )
        out.append(
            ProposalOut(component_id=entry["component_id"], rows=rows, missing=entry["missing"])
        )
    return out


@router.post(
    "/{order_id}/reports",
    response_model=OrderDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Zurückmelden: Verbrauch und Fertigware buchen",
)
def create_report(  # noqa: C901
    order_id: uuid.UUID, body: ReportBody, actor: Report, db: DbSession, response: Response
) -> OrderDetail:
    perms = permissions_of(db, actor)
    existing = core.find_idempotent(db, actor, body.idempotency_key)
    if existing is not None:
        entry = P.report_for_movement(db, existing.id)
        if entry is None or entry.order_id != order_id:
            raise conflict("Dieser Vorgang wurde bereits anders gebucht.")
        response.status_code = status.HTTP_200_OK
        return _detail(db, actor, _order(db, order_id))
    order = _order(db, order_id, lock=True)
    _check_version(order, body.version)
    today = core.today_berlin()
    booking_date = body.booking_date or today
    if booking_date > today:
        raise HTTPException(422, detail="Das Buchungsdatum darf nicht in der Zukunft liegen.")
    if booking_date < today and "erp.stock.backdate" not in perms:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, detail="Rückwirkendes Buchen ist für Sie nicht freigegeben."
        )
    head = db.get(ErpItem, order.item_id)
    if head.lot_managed and body.quantity > 0 and "erp.batches.create" not in perms:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, detail="Keine Berechtigung, Chargen anzulegen."
        )
    data = P.ReportIn(
        quantity=body.quantity,
        scrap_quantity=body.scrap_quantity,
        bin_id=body.bin_id,
        booking_date=booking_date,
        consumptions=[
            P.ConsumptionIn(c.component_id, c.bin_id, c.batch_id, c.quantity)
            for c in body.consumptions
        ],
        new_batch=B.NewBatch(
            batch_number=body.new_batch.batch_number,
            produced_on=body.new_batch.produced_on,
            best_before=body.new_batch.best_before,
            origin_country=body.new_batch.origin_country,
            note=body.new_batch.note,
        )
        if body.new_batch
        else None,
        note=body.note,
        finish=body.finish,
        idempotency_key=body.idempotency_key,
        machine_id=body.machine_id,
        roasted_at=body.roasted_at,
        work_group_id=body.work_group_id,
    )
    allowed = visible_warehouses(db, actor)
    try:
        _, closing = P.report(
            db,
            actor,
            order,
            data,
            allowed=allowed,
            may_overproduce="erp.production.manage" in perms,
        )
        db.commit()
    except P.ProductionError as exc:
        db.rollback()
        raise _raise(exc) from None
    except IntegrityError:
        db.rollback()
        existing = core.find_idempotent(db, actor, body.idempotency_key)
        if existing is None:
            raise conflict(
                "Die Buchung kollidierte mit einer anderen. Bitte erneut versuchen."
            ) from None
        response.status_code = status.HTTP_200_OK
        return _detail(db, actor, _order(db, order_id))
    purchase.check_items_after_commit(
        db, [head.id, *(c.item_id for c in P.components(db, order.id))]
    )
    return _detail(db, actor, order, closing=closing)


@router.post(
    "/{order_id}/reports/{report_id}/reverse",
    response_model=OrderDetail,
    summary="Rückmeldung stornieren",
)
def reverse_report(
    order_id: uuid.UUID, report_id: uuid.UUID, body: VersionIn, user: ErpUser, db: DbSession
) -> OrderDetail:
    perms = permissions_of(db, user)
    order = _order(db, order_id, lock=True)
    _check_version(order, body.version)
    entry = db.get(ErpProductionReport, report_id)
    if entry is None or entry.order_id != order.id:
        raise not_found("Rückmeldung")
    if entry.reversal_movement_id is not None:
        raise conflict("Diese Rückmeldung ist bereits storniert.")
    if not _can_reverse_report(order, entry, user, perms):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Eigene Rückmeldungen können am selben Tag storniert werden, sonst durch die "
            "Fertigungsleitung.",
        )
    allowed = visible_warehouses(db, user)
    if allowed is not None:
        places = set(
            db.execute(
                select(ErpStockMovementLine.warehouse_id).where(
                    ErpStockMovementLine.movement_id == entry.movement_id
                )
            ).scalars()
        )
        if not places <= allowed:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, detail="Der Beleg betrifft fremde Lager."
            )
    try:
        P.reverse_report(db, user, order, entry)
        db.commit()
    except P.ProductionError as exc:
        db.rollback()
        raise _raise(exc) from None
    except IntegrityError:
        db.rollback()
        raise conflict("Diese Rückmeldung ist bereits storniert.") from None
    purchase.check_items_after_commit(
        db, [order.item_id, *(c.item_id for c in P.components(db, order.id))]
    )
    return _detail(db, user, order)
