"""Fertigungsaufträge (0.31.0, PROD-001 … 009, CH-FA-001 … 003, CH-GEN-001 … 004, Nr. 56).

Ablauf: Anlage mit Materialliste aus der freigegebenen Stückliste (Snapshot) → Planen →
Freigeben (reserviert Material, bei Chargen nach FIFO/FEFO) → Starten → Rückmelden (Verbrauch
und Zugang in **einem** Lagerbeleg, neue Charge, Genealogie) → Abschließen. Stornieren nur ohne
gebuchte Rückmeldung; eine Rückmeldung wird hier storniert (Gegenbuchung), nicht im Journal.

Alle Funktionen schreiben ohne COMMIT – das übernimmt der Aufrufer.
"""

import json
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, ROUND_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit
from app.erp import batches as B
from app.erp import bom as BOM
from app.erp import stock as core
from app.erp.models import (
    ErpBatch,
    ErpBatchLink,
    ErpBin,
    ErpBom,
    ErpBomLine,
    ErpItem,
    ErpMachine,
    ErpProductionComponent,
    ErpProductionOrder,
    ErpProductionReport,
    ErpProductionReservation,
    ErpStockBalance,
    ErpStockMovement,
    ErpStockMovementLine,
    ErpUnit,
    ErpWarehouse,
    ErpWorkGroup,
)
from app.models import User

STATUS_LABELS = {
    "draft": "Entwurf",
    "planned": "Geplant",
    "released": "Freigegeben",
    "in_progress": "In Produktion",
    "partial": "Teilfertig",
    "completed": "Abgeschlossen",
    "cancelled": "Storniert",
}
PRIORITY_LABELS = {1: "hoch", 2: "normal", 3: "niedrig"}
#: Status, in denen Stammdaten und Menge geändert werden dürfen
EDITABLE = ("draft", "planned")
#: Status mit Reservierungen, in denen zurückgemeldet werden darf
REPORTABLE = ("released", "in_progress", "partial")
#: offene Aufträge (zählen als laufende Fertigung, VOR-004)
OPEN = ("draft", "planned", "released", "in_progress", "partial")
ZERO = Decimal(0)
SIX = core.SIX
NINE = Decimal("0.000000001")


class ProductionError(ValueError):
    def __init__(self, message: str, status: int = 409, details: list | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.details = details or []


def _up(value: Decimal) -> Decimal:
    return value.quantize(SIX, rounding=ROUND_UP)


def next_number(db: Session) -> str:
    return core.next_number(db, "FA")


# ------------------------------------------------------------------ Anlage und Änderung


def _snapshot(db: Session, order: ErpProductionOrder, bom: ErpBom) -> None:
    """Materialliste aus der Stückliste festschreiben (PROD-001): Bedarf je Einheit Fertigware
    in der Einheit der Komponente, mit Ausschusszuschlag (BOM-003)."""
    units = {u.id: u for u in db.execute(select(ErpUnit)).scalars()}
    lines = db.execute(
        select(ErpBomLine).where(ErpBomLine.bom_id == bom.id).order_by(ErpBomLine.position)
    ).scalars()
    for position, line in enumerate(lines, start=1):
        comp = db.get(ErpItem, line.component_id)
        try:
            factor = BOM.unit_factor(units[line.unit_id], units[comp.unit_id])
        except BOM.BomError as exc:
            raise ProductionError(str(exc), 422) from None
        per_unit = (
            line.quantity * factor * (1 + line.scrap_percent / 100) / bom.base_quantity
        ).quantize(NINE, rounding=ROUND_UP)
        db.add(
            ErpProductionComponent(
                order_id=order.id,
                position=position,
                item_id=comp.id,
                per_unit=per_unit,
                scrap_percent=line.scrap_percent,
                planned_quantity=_up(per_unit * order.quantity),
                consumed_quantity=ZERO,
                note=line.note,
            )
        )


def components(db: Session, order_id: uuid.UUID) -> list[ErpProductionComponent]:
    return list(
        db.execute(
            select(ErpProductionComponent)
            .where(ErpProductionComponent.order_id == order_id)
            .order_by(ErpProductionComponent.position)
        ).scalars()
    )


@dataclass
class OrderData:
    quantity: Decimal
    priority: int = 2
    start_date: date | None = None
    due_date: date | None = None
    target_bin_id: uuid.UUID | None = None
    material_warehouse_id: uuid.UUID | None = None
    note: str | None = None
    #: Arbeitsgruppe (0.36.0, Nr. 65); ohne Angabe beim Anlegen: Vorschlag aus dem Artikel,
    #: beim Ändern: unverändert
    work_group_id: uuid.UUID | None = None
    work_group_given: bool = False
    #: Fertigungsauftrag ohne Stückliste (0.7.0, Nr. 88): keine Materialliste, z. B. Lohnarbeit
    without_bom: bool = False


def _check_work_group(db: Session, group_id: uuid.UUID | None, current: uuid.UUID | None) -> None:
    if group_id is None or group_id == current:
        return
    group = db.get(ErpWorkGroup, group_id)
    if group is None or not group.is_active:
        raise ProductionError("Die Arbeitsgruppe ist unbekannt oder deaktiviert.", 422)


def _suggested_group(db: Session, item: ErpItem) -> uuid.UUID | None:
    """Vorschlag aus dem Artikel – nur, wenn die Gruppe aktiv ist."""
    if item.work_group_id is None:
        return None
    group = db.get(ErpWorkGroup, item.work_group_id)
    return group.id if group is not None and group.is_active else None


def _check_data(db: Session, data: OrderData) -> None:
    if data.quantity <= 0:
        raise ProductionError("Die Menge muss größer als 0 sein.", 422)
    if data.priority not in PRIORITY_LABELS:
        raise ProductionError("Die Priorität ist ungültig.", 422)
    if data.start_date and data.due_date and data.due_date < data.start_date:
        raise ProductionError("Der Endtermin liegt vor dem Starttermin.", 422)
    if data.target_bin_id is not None:
        place = db.get(ErpBin, data.target_bin_id)
        if place is None or not place.is_active:
            raise ProductionError("Der Lagerplatz für die Fertigware ist unbekannt.", 422)
    if data.material_warehouse_id is not None:
        warehouse = db.get(ErpWarehouse, data.material_warehouse_id)
        if warehouse is None or not warehouse.is_active:
            raise ProductionError("Das Materiallager ist unbekannt.", 422)


def create(db: Session, user: User, item: ErpItem, data: OrderData) -> ErpProductionOrder:
    """Fertigungsauftrag im Entwurf mit Materialliste aus der freigegebenen Stückliste."""
    if item.item_type not in BOM.HEAD_TYPES:
        raise ProductionError(
            "Fertigungsaufträge gibt es nur für Fertigungs- und Halbfertigteile.", 422
        )
    if item.passive_on(core.today_berlin()):
        raise ProductionError("Der Artikel ist passiv – keine neuen Fertigungsaufträge.", 422)
    if not item.stock_managed:
        raise ProductionError(
            f"{item.item_number} wird nicht im Lager geführt. Ein Fertigungsauftrag bucht den "
            "Artikel ins Lager – bitte in den Stammdaten des Artikels „Lagerführung“ einschalten.",
            422,
        )
    bom = None if data.without_bom else BOM.released_bom(db, item.id)
    if bom is None and not data.without_bom:
        raise ProductionError(
            f"Für {item.item_number} gibt es keine freigegebene Stückliste. Den Auftrag „ohne "
            "Stückliste“ anlegen oder zuerst eine Stückliste freigeben.",
            422,
        )
    _check_data(db, data)
    if data.work_group_given:
        _check_work_group(db, data.work_group_id, None)
        work_group_id = data.work_group_id
    else:
        work_group_id = _suggested_group(db, item)
    order = ErpProductionOrder(
        order_number=next_number(db),
        item_id=item.id,
        bom_id=bom.id if bom else None,
        bom_version=bom.version if bom else None,
        quantity=data.quantity.quantize(SIX),
        produced_quantity=ZERO,
        scrap_quantity=ZERO,
        status="draft",
        priority=data.priority,
        start_date=data.start_date,
        due_date=data.due_date,
        target_bin_id=data.target_bin_id,
        material_warehouse_id=data.material_warehouse_id,
        work_group_id=work_group_id,
        note=(data.note or "").strip() or None,
        version=1,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(order)
    db.flush()
    if bom is not None:
        _snapshot(db, order, bom)
        db.flush()
    details = {"quantity": str(order.quantity)}
    if bom is None:
        details["without_bom"] = True
    _audit(db, user, order, "erp.production.created", details)
    return order


def update(db: Session, user: User, order: ErpProductionOrder, data: OrderData) -> None:
    """Menge, Termine, Priorität, Plätze ändern – nur im Entwurf und geplant."""
    if order.status not in EDITABLE:
        raise ProductionError(
            "Nur Entwürfe und geplante Aufträge lassen sich ändern. Für Mengenänderungen nach "
            "der Freigabe bitte abschließen oder stornieren und neu anlegen."
        )
    _check_data(db, data)
    if data.work_group_given:
        _check_work_group(db, data.work_group_id, order.work_group_id)
        order.work_group_id = data.work_group_id
    order.quantity = data.quantity.quantize(SIX)
    order.priority = data.priority
    order.start_date = data.start_date
    order.due_date = data.due_date
    order.target_bin_id = data.target_bin_id
    order.material_warehouse_id = data.material_warehouse_id
    order.note = (data.note or "").strip() or None
    for comp in components(db, order.id):
        comp.planned_quantity = _up(comp.per_unit * order.quantity)
    _touch(order, user)
    _audit(db, user, order, "erp.production.updated", {"quantity": str(order.quantity)})


def refresh_bom(db: Session, user: User, order: ErpProductionOrder) -> None:
    """Materialliste im Entwurf neu aus der aktuell freigegebenen Stückliste übernehmen."""
    if order.status != "draft":
        raise ProductionError("Die Stückliste lässt sich nur im Entwurf neu übernehmen.")
    bom = BOM.released_bom(db, order.item_id)
    if bom is None:
        raise ProductionError("Es gibt keine freigegebene Stückliste.", 422)
    for comp in components(db, order.id):
        db.delete(comp)
    db.flush()
    order.bom_id, order.bom_version = bom.id, bom.version
    _snapshot(db, order, bom)
    _touch(order, user)
    _audit(db, user, order, "erp.production.bom_refreshed", {"bom_version": bom.version})


def _touch(order: ErpProductionOrder, user: User) -> None:
    order.version += 1
    order.updated_by = user.id
    order.updated_at = datetime.now(UTC)


def _audit(db: Session, user: User, order: ErpProductionOrder, action: str, details: dict) -> None:
    audit.record(
        db,
        action,
        actor_id=user.id,
        entity="erp_production_order",
        entity_id=order.id,
        details={"order": order.order_number, "status": order.status, **details},
    )


# ------------------------------------------------------------------ Reservierungen


def reserved(
    db: Session,
    item_id: uuid.UUID,
    bin_id: uuid.UUID,
    batch_id: uuid.UUID | None,
    exclude_order: uuid.UUID | None = None,
) -> Decimal:
    """Reservierte Menge auf einem Platz (je Charge) – ohne die eines bestimmten Auftrags."""
    r = ErpProductionReservation
    stmt = select(func.coalesce(func.sum(r.quantity), 0)).where(
        r.item_id == item_id,
        r.bin_id == bin_id,
        r.batch_id.is_(None) if batch_id is None else r.batch_id == batch_id,
    )
    if exclude_order is not None:
        stmt = stmt.where(r.order_id != exclude_order)
    return Decimal(db.execute(stmt).scalar_one())


def reserved_by_item(db: Session, item_ids: set[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    if not item_ids:
        return {}
    r = ErpProductionReservation
    rows = db.execute(
        select(r.item_id, func.sum(r.quantity)).where(r.item_id.in_(item_ids)).group_by(r.item_id)
    ).all()
    return {k: Decimal(v or 0) for k, v in rows}


def reservations(db: Session, order_id: uuid.UUID) -> list[ErpProductionReservation]:
    return list(
        db.execute(
            select(ErpProductionReservation)
            .where(ErpProductionReservation.order_id == order_id)
            .order_by(ErpProductionReservation.created_at)
        ).scalars()
    )


@dataclass
class Place:
    """Freie Menge auf einem Platz (je Charge) für eine Reservierung."""

    warehouse_id: uuid.UUID
    bin_id: uuid.UUID
    batch_id: uuid.UUID | None
    free: Decimal


def candidates(
    db: Session,
    item: ErpItem,
    order: ErpProductionOrder,
    allowed: set[uuid.UUID] | None,
) -> list[Place]:
    """Plätze mit freiem, verwendbarem Bestand in der Reihenfolge der Entnahmestrategie
    (CH-FA-001): nur freigegebene Chargen, keine Sperr-/Ausschusslager, ohne fremde
    Reservierungen; bei einem Materiallager nur dieses."""
    places: list[Place] = []
    if item.lot_managed:
        rows = [
            (batch, balance)
            for batch, balance in B.suggest(db, item, None, allowed)
            if batch.quality_status in core.USABLE_BATCH
        ]
    else:
        stmt = select(ErpStockBalance).where(
            ErpStockBalance.item_id == item.id,
            ErpStockBalance.batch_id.is_(None),
            ErpStockBalance.quantity > 0,
        )
        if allowed is not None:
            stmt = stmt.where(ErpStockBalance.warehouse_id.in_(allowed or [uuid.UUID(int=0)]))
        rows = [(None, b) for b in db.execute(stmt.order_by(ErpStockBalance.bin_id)).scalars()]
    kinds = {w.id: w for w in db.execute(select(ErpWarehouse)).scalars()}
    for batch, balance in rows:
        warehouse = kinds.get(balance.warehouse_id)
        if warehouse is None or warehouse.kind in core.BLOCKED_KINDS or not warehouse.is_active:
            continue
        if order.material_warehouse_id and balance.warehouse_id != order.material_warehouse_id:
            continue
        free = balance.quantity - reserved(db, item.id, balance.bin_id, batch.id if batch else None)
        if free > 0:
            places.append(
                Place(balance.warehouse_id, balance.bin_id, batch.id if batch else None, free)
            )
    return places


@dataclass
class Shortage:
    item_number: str
    name1: str
    needed: Decimal
    reserved: Decimal

    @property
    def missing(self) -> Decimal:
        return self.needed - self.reserved


def _open_need(comp: ErpProductionComponent, order: ErpProductionOrder) -> Decimal:
    """Noch zu verbrauchende Menge: Soll für die offene Restmenge (nie negativ)."""
    rest = max(order.quantity - order.produced_quantity, ZERO)
    return _up(comp.per_unit * rest)


def _lock_places(db: Session, places: list[tuple[uuid.UUID, uuid.UUID, uuid.UUID | None]]) -> None:
    """Bestandszeilen in fester Reihenfolge sperren (PROD-009: keine Doppelreservierung)."""
    if not core._locking(db):  # noqa: SLF001
        return
    for item_id, bin_id, batch_id in sorted(set(places), key=str):
        stmt = select(ErpStockBalance).where(
            ErpStockBalance.item_id == item_id,
            ErpStockBalance.bin_id == bin_id,
            ErpStockBalance.batch_id.is_(None)
            if batch_id is None
            else ErpStockBalance.batch_id == batch_id,
        )
        db.execute(stmt.with_for_update()).scalar()


def _lock_item_balances(db: Session, item_ids: set[uuid.UUID]) -> None:
    if not core._locking(db) or not item_ids:  # noqa: SLF001
        return
    db.execute(
        select(ErpStockBalance.id)
        .where(ErpStockBalance.item_id.in_(item_ids))
        .order_by(ErpStockBalance.id)
        .with_for_update()
    ).all()


def reserve(
    db: Session,
    user: User,
    order: ErpProductionOrder,
    allowed: set[uuid.UUID] | None,
) -> list[Shortage]:
    """Reservierungen für den offenen Bedarf neu vorschlagen und anlegen (CH-FA-001)."""
    comps = components(db, order.id)
    _lock_item_balances(db, {c.item_id for c in comps})
    for row in reservations(db, order.id):
        db.delete(row)
    db.flush()
    shortages = []
    for comp in comps:
        item = db.get(ErpItem, comp.item_id)
        need = _open_need(comp, order)
        if not item.stock_managed or need <= 0:
            continue
        got = ZERO
        for place in candidates(db, item, order, allowed):
            if got >= need:
                break
            take = min(place.free, need - got)
            db.add(
                ErpProductionReservation(
                    order_id=order.id,
                    component_id=comp.id,
                    item_id=item.id,
                    warehouse_id=place.warehouse_id,
                    bin_id=place.bin_id,
                    batch_id=place.batch_id,
                    quantity=take,
                    created_by=user.id,
                )
            )
            got += take
        db.flush()
        if got < need:
            shortages.append(Shortage(item.item_number, item.name1, need, got))
    return shortages


@dataclass
class ReservationIn:
    bin_id: uuid.UUID
    batch_id: uuid.UUID | None
    quantity: Decimal


def set_reservations(
    db: Session,
    user: User,
    order: ErpProductionOrder,
    comp: ErpProductionComponent,
    rows: list[ReservationIn],
    allowed: set[uuid.UUID] | None,
) -> None:
    """Reservierungen einer Materialposition ersetzen (Chargen ändern, CH-FA-001)."""
    if order.status not in REPORTABLE:
        raise ProductionError("Reservierungen gibt es nur bei freigegebenen Aufträgen.")
    item = db.get(ErpItem, comp.item_id)
    _lock_item_balances(db, {item.id})
    for row in db.execute(
        select(ErpProductionReservation).where(ErpProductionReservation.component_id == comp.id)
    ).scalars():
        db.delete(row)
    db.flush()
    merged: dict[tuple[uuid.UUID, uuid.UUID | None], Decimal] = {}
    for row in rows:
        if row.quantity <= 0:
            raise ProductionError("Reservierte Mengen müssen größer als 0 sein.", 422)
        key = (row.bin_id, row.batch_id)
        merged[key] = merged.get(key, ZERO) + row.quantity.quantize(SIX)
    for (bin_id, batch_id), quantity in merged.items():
        place = db.get(ErpBin, bin_id)
        warehouse = db.get(ErpWarehouse, place.warehouse_id) if place else None
        hidden = allowed is not None and warehouse is not None and warehouse.id not in allowed
        if place is None or warehouse is None or hidden:
            raise ProductionError("Lagerplatz unbekannt.", 404)
        if warehouse.kind in core.BLOCKED_KINDS:
            raise ProductionError(
                "Aus Sperr- und Ausschusslagern kann nicht reserviert werden.", 422
            )
        if order.material_warehouse_id and warehouse.id != order.material_warehouse_id:
            raise ProductionError("Der Lagerplatz liegt nicht im Materiallager des Auftrags.", 422)
        _check_batch(db, item, batch_id)
        balance = (
            db.execute(
                select(ErpStockBalance.quantity).where(
                    ErpStockBalance.item_id == item.id,
                    ErpStockBalance.bin_id == bin_id,
                    ErpStockBalance.batch_id.is_(None)
                    if batch_id is None
                    else ErpStockBalance.batch_id == batch_id,
                )
            ).scalar()
            or ZERO
        )
        free = balance - reserved(db, item.id, bin_id, batch_id)
        if quantity > free:
            raise ProductionError(
                f"Auf diesem Platz sind nur {core._plain(max(free, ZERO))} frei.",  # noqa: SLF001
            )
        db.add(
            ErpProductionReservation(
                order_id=order.id,
                component_id=comp.id,
                item_id=item.id,
                warehouse_id=warehouse.id,
                bin_id=bin_id,
                batch_id=batch_id,
                quantity=quantity,
                created_by=user.id,
            )
        )
    db.flush()
    _touch(order, user)
    _audit(db, user, order, "erp.production.reservations", {"component": comp.position})


def _check_batch(db: Session, item: ErpItem, batch_id: uuid.UUID | None) -> ErpBatch | None:
    if item.lot_managed and batch_id is None:
        raise ProductionError(
            f"{item.item_number} ist chargenpflichtig – bitte eine Charge wählen.", 422
        )
    if not item.lot_managed and batch_id is not None:
        raise ProductionError(f"{item.item_number} ist nicht chargenpflichtig.", 422)
    if batch_id is None:
        return None
    batch = db.get(ErpBatch, batch_id)
    if batch is None or batch.item_id != item.id:
        raise ProductionError("Die Charge gehört nicht zu diesem Artikel.", 422)
    if batch.quality_status not in core.USABLE_BATCH:
        raise ProductionError(
            f"Die Charge {batch.batch_number} ist {core.QUALITY_LABELS[batch.quality_status]} – "
            "sie darf nicht verarbeitet werden."
        )
    return batch


def release_reservations(db: Session, order: ErpProductionOrder) -> Decimal:
    """Alle Reservierungen eines Auftrags aufheben; liefert die freigegebene Menge."""
    total = ZERO
    for row in reservations(db, order.id):
        total += row.quantity
        db.delete(row)
    db.flush()
    return total


# ------------------------------------------------------------------ Status


def plan(db: Session, user: User, order: ErpProductionOrder) -> None:
    if order.status != "draft":
        raise ProductionError("Nur ein Entwurf lässt sich planen.")
    if order.bom_id is not None and not components(db, order.id):
        raise ProductionError("Die Materialliste ist leer.", 422)
    order.status = "planned"
    _touch(order, user)
    _audit(db, user, order, "erp.production.planned", {})


def release(
    db: Session,
    user: User,
    order: ErpProductionOrder,
    allowed: set[uuid.UUID] | None,
    *,
    allow_shortage: bool = False,
) -> list[Shortage]:
    """Freigabe mit Reservierung (PROD-003): bei Fehlmengen nur ausdrücklich."""
    if order.status not in ("draft", "planned"):
        raise ProductionError("Der Auftrag ist bereits freigegeben oder abgeschlossen.")
    if order.bom_id is not None and not components(db, order.id):
        raise ProductionError("Die Materialliste ist leer.", 422)
    if order.target_bin_id is None:
        raise ProductionError("Bitte zuerst den Lagerplatz für die Fertigware wählen.", 422)
    shortages = reserve(db, user, order, allowed)
    if shortages and not allow_shortage:
        raise ProductionError(
            "Nicht genug freies Material – Freigabe nur ausdrücklich trotz Fehlmenge.",
            409,
            [
                {
                    "item_number": s.item_number,
                    "name1": s.name1,
                    "needed": core.num(s.needed),
                    "reserved": core.num(s.reserved),
                    "missing": core.num(s.missing),
                }
                for s in shortages
            ],
        )
    order.status = "released"
    order.released_at = datetime.now(UTC)
    order.released_by = user.id
    _touch(order, user)
    _audit(
        db,
        user,
        order,
        "erp.production.released",
        {"shortages": len(shortages)},
    )
    return shortages


def start(db: Session, user: User, order: ErpProductionOrder) -> None:
    if order.status != "released":
        raise ProductionError("Nur ein freigegebener Auftrag lässt sich starten.")
    order.status = "in_progress"
    _touch(order, user)
    _audit(db, user, order, "erp.production.started", {})


def _active_reports(db: Session, order_id: uuid.UUID) -> list[ErpProductionReport]:
    return list(
        db.execute(
            select(ErpProductionReport)
            .where(
                ErpProductionReport.order_id == order_id,
                ErpProductionReport.reversal_movement_id.is_(None),
            )
            .order_by(ErpProductionReport.reported_at)
        ).scalars()
    )


def cancel(db: Session, user: User, order: ErpProductionOrder, reason: str) -> None:
    """Stornieren nur ohne gebuchte Rückmeldung (PROD-002); Reservierungen werden aufgehoben."""
    if order.status in ("completed", "cancelled"):
        raise ProductionError("Der Auftrag ist bereits abgeschlossen oder storniert.")
    if _active_reports(db, order.id):
        raise ProductionError(
            "Es gibt gebuchte Rückmeldungen – bitte zuerst stornieren oder den Auftrag abschließen."
        )
    reason = (reason or "").strip()
    if not reason:
        raise ProductionError("Bitte einen Grund angeben.", 422)
    release_reservations(db, order)
    order.status = "cancelled"
    order.cancel_reason = reason[:300]
    _touch(order, user)
    _audit(db, user, order, "erp.production.cancelled", {})


@dataclass
class Closing:
    released_reservations: Decimal
    #: Materialpositionen mit weniger Verbrauch als Soll für die Gutmenge (PROD-007)
    open_components: list[dict] = field(default_factory=list)


def complete(db: Session, user: User, order: ErpProductionOrder) -> Closing:
    """Abschließen (PROD-007): offene Reservierungen aufheben, Minderverbrauch ausweisen."""
    if order.status not in REPORTABLE:
        raise ProductionError("Nur freigegebene oder laufende Aufträge lassen sich abschließen.")
    closing = Closing(released_reservations=release_reservations(db, order))
    for comp in components(db, order.id):
        target = _up(comp.per_unit * order.produced_quantity)
        if comp.consumed_quantity != target:
            item = db.get(ErpItem, comp.item_id)
            closing.open_components.append(
                {
                    "item_number": item.item_number,
                    "target": str(target),
                    "consumed": str(comp.consumed_quantity),
                    "difference": str(comp.consumed_quantity - target),
                }
            )
    order.status = "completed"
    order.completed_at = datetime.now(UTC)
    order.completed_by = user.id
    _touch(order, user)
    _audit(
        db,
        user,
        order,
        "erp.production.completed",
        {"released": str(closing.released_reservations)},
    )
    return closing


# ------------------------------------------------------------------ Rückmeldung


@dataclass
class ConsumptionIn:
    component_id: uuid.UUID
    bin_id: uuid.UUID
    batch_id: uuid.UUID | None
    quantity: Decimal


@dataclass
class ReportIn:
    quantity: Decimal
    scrap_quantity: Decimal
    bin_id: uuid.UUID
    consumptions: list[ConsumptionIn]
    booking_date: date
    new_batch: B.NewBatch | None = None
    note: str | None = None
    finish: bool = False
    idempotency_key: str | None = None
    #: Röstmeldung (0.33.0): Röster und Zeitpunkt des Röstvorgangs
    machine_id: uuid.UUID | None = None
    roasted_at: datetime | None = None
    #: Arbeitsgruppe dieser Rückmeldung (0.8.0, Nr. 89); leer = die des Auftrags
    work_group_id: uuid.UUID | None = None


def report_work_group(
    db: Session, order: ErpProductionOrder, chosen: uuid.UUID | None
) -> uuid.UUID | None:
    """Arbeitsgruppe einer Rückmeldung (0.8.0, Nr. 89): gewählt oder die des Auftrags. Pflicht,
    sobald es aktive Arbeitsgruppen gibt; eine gewählte Gruppe muss aktiv sein."""
    group_id = chosen or order.work_group_id
    if group_id is None:
        if db.execute(select(ErpWorkGroup.id).where(ErpWorkGroup.is_active)).first():
            raise ProductionError("Bitte die Arbeitsgruppe dieser Rückmeldung wählen.", 422)
        return None
    group = db.get(ErpWorkGroup, group_id)
    if group is None:
        raise ProductionError("Arbeitsgruppe nicht gefunden.", 422)
    if not group.is_active:
        raise ProductionError(
            f"Die Arbeitsgruppe {group.name} ist nicht mehr aktiv. Bitte eine aktive wählen.", 422
        )
    return group.id


def report(  # noqa: C901, PLR0912, PLR0915
    db: Session,
    user: User,
    order: ErpProductionOrder,
    data: ReportIn,
    *,
    allowed: set[uuid.UUID] | None,
    may_overproduce: bool,
) -> tuple[ErpProductionReport, Closing | None]:
    """Rückmeldung (PROD-005/006/008, CH-FA-002/003): Verbrauch der tatsächlich verwendeten
    Chargen und Zugang der Fertigware in **einem** Beleg; neue Charge und Genealogie."""
    if order.status not in REPORTABLE:
        raise ProductionError("Zurückmelden lässt sich nur ein freigegebener Auftrag.")
    if data.quantity < 0 or data.scrap_quantity < 0:
        raise ProductionError("Mengen dürfen nicht negativ sein.", 422)
    work_group_id = report_work_group(db, order, data.work_group_id)
    if data.quantity == 0 and data.scrap_quantity == 0:
        raise ProductionError("Bitte eine Gutmenge oder Ausschuss angeben.", 422)
    produced = (order.produced_quantity + data.quantity).quantize(SIX)
    if produced > order.quantity and not may_overproduce:
        raise ProductionError(
            f"Die Gutmenge überschreitet die Sollmenge ({core._plain(order.quantity)}). "  # noqa: SLF001
            "Überproduktion darf nur die Fertigungsleitung buchen.",
            403,
        )
    head = db.get(ErpItem, order.item_id)
    place = db.get(ErpBin, data.bin_id)
    warehouse = db.get(ErpWarehouse, place.warehouse_id) if place else None
    if place is None or warehouse is None or (allowed is not None and warehouse.id not in allowed):
        raise ProductionError("Lagerplatz für die Fertigware unbekannt.", 404)
    if not place.is_active or not warehouse.is_active:
        raise ProductionError("Lager oder Lagerplatz ist deaktiviert.", 422)

    comps = {c.id: c for c in components(db, order.id)}
    lines: list[core.Line] = []
    used: dict[uuid.UUID, Decimal] = {}
    parents: dict[uuid.UUID, Decimal] = {}
    merged: dict[tuple[uuid.UUID, uuid.UUID, uuid.UUID | None], Decimal] = {}
    for row in data.consumptions:
        if row.quantity <= 0:
            continue
        comp = comps.get(row.component_id)
        if comp is None:
            raise ProductionError("Die Materialposition gehört nicht zu diesem Auftrag.", 422)
        key = (comp.id, row.bin_id, row.batch_id)
        merged[key] = merged.get(key, ZERO) + row.quantity.quantize(SIX)
    _lock_item_balances(db, {comps[k[0]].item_id for k in merged})
    for (comp_id, bin_id, batch_id), quantity in merged.items():
        comp = comps[comp_id]
        item = db.get(ErpItem, comp.item_id)
        src = db.get(ErpBin, bin_id)
        src_wh = db.get(ErpWarehouse, src.warehouse_id) if src else None
        if src is None or src_wh is None or (allowed is not None and src_wh.id not in allowed):
            raise ProductionError("Lagerplatz für das Material unbekannt.", 404)
        if src_wh.kind in core.BLOCKED_KINDS:
            raise ProductionError(
                "Aus Sperr- und Ausschusslagern darf nicht verbraucht werden.", 422
            )
        batch = _check_batch(db, item, batch_id)
        lines.append(core.Line(item.id, src_wh.id, src.id, -quantity, batch_id=batch_id))
        used[comp_id] = used.get(comp_id, ZERO) + quantity
        if batch is not None:
            parents[batch.id] = parents.get(batch.id, ZERO) + quantity
    for comp in comps.values():
        item = db.get(ErpItem, comp.item_id)
        if item.stock_managed and comp.id not in used and data.quantity > 0:
            raise ProductionError(
                f"Für {item.item_number} ist kein Verbrauch angegeben. Bitte die tatsächlich "
                "verbrauchte Menge eintragen.",
                422,
            )

    roast = (
        roast_values(db, head, data, merged, comps) if head.production_kind == "roasting" else None
    )
    if roast is None and (data.machine_id or data.roasted_at):
        raise ProductionError("Röster und Röstzeit gibt es nur bei Röstaufträgen.", 422)

    # Neue Charge der Fertigware (CH-FA, Nr. 56: je Rückmeldung eine neue Charge)
    batch_out: ErpBatch | None = None
    if data.quantity > 0:
        if head.lot_managed:
            info = data.new_batch or B.NewBatch()
            if info.produced_on is None:
                info.produced_on = data.booking_date
            try:
                batch_out = B.create(db, user, head, info, quantity=data.quantity)
            except B.BatchError as exc:
                raise ProductionError(str(exc), exc.status) from None
        lines.append(
            core.Line(
                head.id,
                warehouse.id,
                place.id,
                data.quantity.quantize(SIX),
                batch_id=batch_out.id if batch_out else None,
            )
        )
    if not lines:
        raise ProductionError("Es gibt nichts zu buchen.", 422)
    try:
        movement = core.post(
            db,
            user,
            movement_type="production",
            lines=lines,
            booking_date=data.booking_date,
            reference=order.order_number,
            note=(data.note or "").strip()[:500] or None,
            idempotency_key=data.idempotency_key,
            reservation_owner=order.id,
            describe={"production_order": order.order_number},
        )
    except core.StockError as exc:
        raise ProductionError(str(exc), exc.status) from None

    entry = ErpProductionReport(
        order_id=order.id,
        movement_id=movement.id,
        quantity=data.quantity.quantize(SIX),
        scrap_quantity=data.scrap_quantity.quantize(SIX),
        batch_id=batch_out.id if batch_out else None,
        bin_id=place.id,
        booking_date=data.booking_date,
        note=(data.note or "").strip()[:500] or None,
        reported_by=user.id,
        work_group_id=work_group_id,
    )
    if roast is not None:
        entry.machine_id = roast.machine.id
        entry.roasted_at = roast.roasted_at
        entry.input_kg = roast.input_kg
        entry.output_kg = roast.output_kg
        entry.roast_loss_kg = roast.loss_kg
        entry.roast_loss_percent = roast.loss_percent
        entry.roast_warning = roast.warning
    db.add(entry)
    db.flush()
    # Genealogie: jede verbrauchte Charge → neue Charge (CH-GEN-001/002)
    if batch_out is not None:
        for parent_id, quantity in parents.items():
            parent = db.get(ErpBatch, parent_id)
            check_no_cycle(db, parent_id, batch_out.id)
            db.add(
                ErpBatchLink(
                    parent_batch_id=parent_id,
                    child_batch_id=batch_out.id,
                    production_order_id=order.id,
                    report_id=entry.id,
                    quantity=quantity,
                    unit_id=db.get(ErpItem, parent.item_id).unit_id,
                    reversed=False,
                )
            )
    # Reservierungen um den Verbrauch verringern (PROD-005: kein Doppelverbrauch)
    for (comp_id, bin_id, batch_id), quantity in merged.items():
        _consume_reservation(db, order.id, comp_id, bin_id, batch_id, quantity)
    for comp_id, quantity in used.items():
        comps[comp_id].consumed_quantity = (comps[comp_id].consumed_quantity + quantity).quantize(
            SIX
        )
    order.produced_quantity = produced
    order.scrap_quantity = (order.scrap_quantity + data.scrap_quantity).quantize(SIX)
    order.status = "partial"
    _touch(order, user)
    _audit(
        db,
        user,
        order,
        "erp.production.reported",
        {
            "doc": movement.doc_number,
            "quantity": str(entry.quantity),
            "scrap": str(entry.scrap_quantity),
        },
    )
    reserve_for_parent(db, user, order, head, place, warehouse, batch_out, data.quantity)
    closing = complete(db, user, order) if data.finish else None
    db.flush()
    return entry, closing


def _consume_reservation(  # noqa: PLR0913
    db: Session,
    order_id: uuid.UUID,
    comp_id: uuid.UUID,
    bin_id: uuid.UUID,
    batch_id: uuid.UUID | None,
    quantity: Decimal,
) -> None:
    r = ErpProductionReservation
    rows = db.execute(
        select(r).where(
            r.order_id == order_id,
            r.component_id == comp_id,
            r.bin_id == bin_id,
            r.batch_id.is_(None) if batch_id is None else r.batch_id == batch_id,
        )
    ).scalars()
    rest = quantity
    for row in rows:
        if rest <= 0:
            break
        take = min(row.quantity, rest)
        rest -= take
        if take >= row.quantity:
            db.delete(row)
        else:
            row.quantity = (row.quantity - take).quantize(SIX)
    db.flush()


def check_no_cycle(db: Session, parent_id: uuid.UUID, child_id: uuid.UUID) -> None:
    """Zyklische Chargenbeziehungen verhindern (CH-GEN-004): die Folgecharge darf nicht unter
    den Vorgängern der Vorgängercharge vorkommen."""
    if parent_id == child_id:
        raise ProductionError("Eine Charge kann nicht aus sich selbst entstehen.", 422)
    seen: set[uuid.UUID] = set()
    todo = [parent_id]
    while todo:
        current = todo.pop()
        if current in seen:
            continue
        seen.add(current)
        for (above,) in db.execute(
            select(ErpBatchLink.parent_batch_id).where(
                ErpBatchLink.child_batch_id == current, ErpBatchLink.reversed.is_(False)
            )
        ).all():
            if above == child_id:
                raise ProductionError("Zyklische Chargenbeziehung – Buchung abgelehnt.", 422)
            todo.append(above)


def reverse_report(
    db: Session, user: User, order: ErpProductionOrder, entry: ErpProductionReport
) -> None:
    """Rückmeldung stornieren: Gegenbuchung des Belegs, Mengen und Genealogie zurücknehmen.
    Bei offenem Auftrag wird der Verbrauch wieder reserviert (soweit frei)."""
    if entry.reversal_movement_id is not None:
        raise ProductionError("Diese Rückmeldung ist bereits storniert.")
    if order.status == "cancelled":
        raise ProductionError("Der Auftrag ist storniert.")
    movement = db.get(ErpStockMovement, entry.movement_id)
    lines = list(
        db.execute(
            select(ErpStockMovementLine).where(ErpStockMovementLine.movement_id == movement.id)
        ).scalars()
    )
    try:
        reversal = core.reverse(db, user, movement)
    except core.StockError as exc:
        raise ProductionError(
            f"{exc} Die Fertigware ist bereits ganz oder teilweise verbraucht oder umgelagert.",
            exc.status,
        ) from None
    entry.reversal_movement_id = reversal.id
    entry.reversed_at = datetime.now(UTC)
    entry.reversed_by = user.id
    for link in db.execute(
        select(ErpBatchLink).where(ErpBatchLink.report_id == entry.id)
    ).scalars():
        link.reversed = True
    comps = {c.item_id: c for c in components(db, order.id)}
    reopen = order.status in REPORTABLE
    for line in lines:
        if line.item_id == order.item_id and line.quantity > 0:
            continue
        comp = comps.get(line.item_id)
        if comp is None:
            continue
        quantity = -line.quantity
        comp.consumed_quantity = max(comp.consumed_quantity - quantity, ZERO).quantize(SIX)
        if reopen:
            db.add(
                ErpProductionReservation(
                    order_id=order.id,
                    component_id=comp.id,
                    item_id=line.item_id,
                    warehouse_id=line.warehouse_id,
                    bin_id=line.bin_id,
                    batch_id=line.batch_id,
                    quantity=quantity,
                    created_by=user.id,
                )
            )
    order.produced_quantity = max(order.produced_quantity - entry.quantity, ZERO).quantize(SIX)
    order.scrap_quantity = max(order.scrap_quantity - entry.scrap_quantity, ZERO).quantize(SIX)
    db.flush()
    if order.status == "completed":
        # wieder offen: Restmenge kann erneut zurückgemeldet werden
        order.status = "partial"
        order.completed_at = None
        order.completed_by = None
    elif not _active_reports(db, order.id):
        order.status = "in_progress"
    _touch(order, user)
    db.flush()
    _audit(
        db,
        user,
        order,
        "erp.production.report_reversed",
        {"doc": movement.doc_number, "reversal": reversal.doc_number},
    )


def report_for_movement(db: Session, movement_id: uuid.UUID) -> ErpProductionReport | None:
    return db.execute(
        select(ErpProductionReport).where(
            (ErpProductionReport.movement_id == movement_id)
            | (ErpProductionReport.reversal_movement_id == movement_id)
        )
    ).scalar()


# ------------------------------------------------------------------ Vorschlag für die Rückmeldung


def proposal(db: Session, order: ErpProductionOrder, quantity: Decimal) -> list[dict]:
    """Verbrauchsvorschlag für eine Gutmenge: Soll je Komponente aus den Reservierungen in
    ihrer Reihenfolge; fehlt Reservierung, bleibt der Rest ohne Platz (bitte wählen)."""
    result = []
    res = reservations(db, order.id)
    for comp in components(db, order.id):
        need = _up(comp.per_unit * quantity)
        rows = []
        for row in (r for r in res if r.component_id == comp.id):
            if need <= 0:
                break
            take = min(row.quantity, need)
            rows.append(
                {
                    "bin_id": row.bin_id,
                    "batch_id": row.batch_id,
                    "quantity": take,
                    "reserved": row.quantity,
                }
            )
            need -= take
        result.append({"component_id": comp.id, "rows": rows, "missing": max(need, ZERO)})
    return result


# -------------------------------------------------------- aus Fertigungsvorschlag (0.32.0)


def from_proposal(
    db: Session,
    user: User,
    proposal,
    quantity: Decimal,
    sources: list[dict],  # noqa: ANN001
) -> ErpProductionOrder:
    """Freigabe eines Fertigungsvorschlags (Nr. 54 e, Nr. 57 (5)): Auftrag im Status „Geplant“
    mit der Herkunft des Bedarfs; Lagerplatz und Termine ergänzt die Leitung."""
    item = db.get(ErpItem, proposal.item_id)
    without = BOM.released_bom(db, item.id) is None
    order = create(db, user, item, OrderData(quantity=quantity, without_bom=without))
    order.origin = json.dumps(sources, ensure_ascii=False)
    plan(db, user, order)
    return order


# -------------------------------------------------------- verknüpfte Unterstufen (0.32.0)

THOUSANDTH = Decimal("0.001")


def children_of(db: Session, order_id: uuid.UUID) -> list[ErpProductionOrder]:
    return list(
        db.execute(
            select(ErpProductionOrder)
            .where(ErpProductionOrder.parent_order_id == order_id)
            .order_by(ErpProductionOrder.order_number)
        ).scalars()
    )


def _reserved_for(db: Session, comp: ErpProductionComponent) -> Decimal:
    r = ErpProductionReservation
    return Decimal(
        db.execute(
            select(func.coalesce(func.sum(r.quantity), 0)).where(r.component_id == comp.id)
        ).scalar_one()
    )


def create_children(
    db: Session,
    user: User,
    order: ErpProductionOrder,
    allowed: set[uuid.UUID] | None,
) -> list[ErpProductionOrder]:
    """„Unterstufen anlegen“: für fehlende Fertigungs-/Halbfertigteile der Materialliste
    verknüpfte Fertigungsaufträge (Status Geplant) – über alle Stufen. Fehlend = offener Bedarf
    − eigene Reservierung − freier Bestand − Restmenge bereits verknüpfter Unterstufen."""
    if order.status in ("completed", "cancelled"):
        raise ProductionError("Der Auftrag ist abgeschlossen oder storniert.")
    created: list[ErpProductionOrder] = []
    _children(db, user, order, allowed, created, 0)
    if created:
        _touch(order, user)
        _audit(
            db,
            user,
            order,
            "erp.production.children_created",
            {"children": [c.order_number for c in created]},
        )
    return created


def _children(  # noqa: PLR0913
    db: Session,
    user: User,
    order: ErpProductionOrder,
    allowed: set[uuid.UUID] | None,
    created: list[ErpProductionOrder],
    depth: int,
) -> None:
    from app.erp import planning as PL  # noqa: PLC0415 – planning importiert production nicht

    if depth > BOM.MAX_DEPTH:
        raise ProductionError("Zu viele Stufen – bitte Stücklisten prüfen.", 422)
    running = {}
    for child in children_of(db, order.id):
        if child.status not in ("completed", "cancelled"):
            rest = max(child.quantity - child.produced_quantity, ZERO)
            running[child.item_id] = running.get(child.item_id, ZERO) + rest
    for comp in components(db, order.id):
        item = db.get(ErpItem, comp.item_id)
        if item.item_type not in BOM.HEAD_TYPES or not item.stock_managed:
            continue
        if BOM.released_bom(db, item.id) is None or item.passive_on(core.today_berlin()):
            continue
        need = _open_need(comp, order)
        free = max(BOM.available_stock(db, {item.id}, allowed).get(item.id, ZERO), ZERO)
        missing = need - _reserved_for(db, comp) - free - running.get(item.id, ZERO)
        if missing <= 0:
            continue
        quantity = PL.lot_size(
            missing.quantize(THOUSANDTH, rounding=ROUND_UP), item.min_lot, item.lot_rounding
        )
        due = order.start_date - timedelta(days=1) if order.start_date else order.due_date
        child = create(
            db,
            user,
            item,
            OrderData(
                quantity=quantity,
                priority=order.priority,
                due_date=due,
                target_bin_id=order.target_bin_id,
                material_warehouse_id=order.material_warehouse_id,
            ),
        )
        child.parent_order_id = order.id
        child.origin = json.dumps(
            [
                {
                    "kind": "production_order",
                    "id": str(order.id),
                    "label": order.order_number,
                    "quantity": core.num(missing),
                }
            ],
            ensure_ascii=False,
        )
        plan(db, user, child)
        created.append(child)
        _children(db, user, child, allowed, created, depth + 1)


def reserve_for_parent(  # noqa: PLR0913
    db: Session,
    user: User,
    order: ErpProductionOrder,
    head: ErpItem,
    place: ErpBin,
    warehouse: ErpWarehouse,
    batch: ErpBatch | None,
    quantity: Decimal,
) -> Decimal:
    """Nach der Rückmeldung einer Unterstufe: die neue Fertigware gleich für den übergeordneten
    Auftrag reservieren (soweit dort noch offen und die Charge verwendbar ist)."""
    if order.parent_order_id is None or quantity <= 0:
        return ZERO
    parent = db.get(ErpProductionOrder, order.parent_order_id)
    if parent is None or parent.status not in REPORTABLE:
        return ZERO
    if warehouse.kind in core.BLOCKED_KINDS:
        return ZERO
    if batch is not None and batch.quality_status not in core.USABLE_BATCH:
        return ZERO
    if parent.material_warehouse_id and parent.material_warehouse_id != warehouse.id:
        return ZERO
    comp = next((c for c in components(db, parent.id) if c.item_id == head.id), None)
    if comp is None:
        return ZERO
    take = min(_open_need(comp, parent) - _reserved_for(db, comp), quantity)
    if take <= 0:
        return ZERO
    db.add(
        ErpProductionReservation(
            order_id=parent.id,
            component_id=comp.id,
            item_id=head.id,
            warehouse_id=warehouse.id,
            bin_id=place.id,
            batch_id=batch.id if batch else None,
            quantity=take.quantize(SIX),
            created_by=user.id,
        )
    )
    _touch(parent, user)
    _audit(
        db,
        user,
        parent,
        "erp.production.reserved_from_child",
        {"child": order.order_number, "quantity": core.num(take)},
    )
    return take


# -------------------------------------------------------- Röstmeldung mit Einbrand (0.33.0)

#: Toleranz für die Warnung, wenn am Artikel keine gepflegt ist (Nr. 58, vorläufig)
DEFAULT_TOLERANCE = Decimal(3)


@dataclass
class Roast:
    machine: ErpMachine
    roasted_at: datetime
    input_kg: Decimal
    output_kg: Decimal
    loss_kg: Decimal
    loss_percent: Decimal
    warning: str | None


def kg_factor(db: Session, unit_id: uuid.UUID) -> Decimal | None:
    """Faktor von einer Gewichtseinheit nach kg (kg = 1, g = 0,001); sonst None."""
    unit = db.get(ErpUnit, unit_id)
    if unit is None or unit.dimension != "mass" or not unit.factor:
        return None
    return unit.factor


def roast_values(  # noqa: PLR0913
    db: Session,
    head: ErpItem,
    data: ReportIn,
    merged: dict,
    comps: dict,
) -> Roast:
    """Röstmeldung (CH-ROE-001/002, ROAST-001/003, AT-R18): je Röstvorgang Röster, Uhrzeit,
    Rohkaffee-Einsatz und Röstkaffee-Gewicht in kg. Einbrand = Einsatz − Röstkaffee − Ausschuss,
    in % des Einsatzes. Abweichung vom Richtwert nur als Warnung (Nr. 58 (1))."""
    if data.machine_id is None:
        raise ProductionError("Bitte den Röster wählen.", 422)
    machine = db.get(ErpMachine, data.machine_id)
    if machine is None or machine.kind != "roaster" or not machine.is_active:
        raise ProductionError("Der Röster ist unbekannt oder deaktiviert.", 422)
    head_factor = kg_factor(db, head.unit_id)
    if head_factor is None:
        raise ProductionError(
            f"{head.item_number} braucht eine Gewichtseinheit (z. B. kg) für die Röstmeldung.",
            422,
        )
    input_kg = ZERO
    for (comp_id, _bin, _batch), quantity in merged.items():
        factor = kg_factor(db, db.get(ErpItem, comps[comp_id].item_id).unit_id)
        if factor is not None:
            input_kg += quantity * factor
    output_kg = data.quantity * head_factor
    scrap_kg = data.scrap_quantity * head_factor
    if input_kg <= 0:
        raise ProductionError("Bitte den eingesetzten Rohkaffee in kg eintragen.", 422)
    if input_kg > machine.capacity_kg:
        raise ProductionError(
            f"Der Einsatz von {core._plain(input_kg)} kg überschreitet die Kapazität von "  # noqa: SLF001
            f"{machine.name} ({core._plain(machine.capacity_kg)} kg). Bitte je Röstvorgang "  # noqa: SLF001
            "eine eigene Röstmeldung erfassen.",
            422,
        )
    if output_kg <= 0:
        raise ProductionError("Bitte das Gewicht des Röstkaffees eintragen.", 422)
    loss_kg = input_kg - output_kg - scrap_kg
    if loss_kg < 0:
        raise ProductionError(
            "Röstkaffee und Ausschuss wiegen mehr als der eingesetzte Rohkaffee – bitte die "
            "Gewichte prüfen.",
            422,
        )
    percent = (loss_kg / input_kg * 100).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    warning = None
    if head.roast_loss_target is not None:
        tolerance = (
            head.roast_loss_tolerance
            if head.roast_loss_tolerance is not None
            else DEFAULT_TOLERANCE
        )
        if abs(percent - head.roast_loss_target) > tolerance:
            warning = (
                f"Einbrand {core._plain(percent.quantize(Decimal('0.1')))} % weicht vom "  # noqa: SLF001
                f"Richtwert {core._plain(head.roast_loss_target)} % (± "  # noqa: SLF001
                f"{core._plain(tolerance)} Prozentpunkte) ab."  # noqa: SLF001
            )
    roasted_at = data.roasted_at or datetime.now(UTC)
    if roasted_at.tzinfo is None:
        roasted_at = roasted_at.replace(tzinfo=core.BERLIN).astimezone(UTC)
    if roasted_at > datetime.now(UTC) + timedelta(minutes=5):
        raise ProductionError("Die Röstzeit darf nicht in der Zukunft liegen.", 422)
    return Roast(
        machine=machine,
        roasted_at=roasted_at,
        input_kg=input_kg.quantize(SIX),
        output_kg=output_kg.quantize(SIX),
        loss_kg=loss_kg.quantize(SIX),
        loss_percent=percent,
        warning=warning,
    )


def planned_roasts(db: Session, order: ErpProductionOrder) -> int | None:
    """Röstvorgänge für die offene Menge: Rohkaffee-Bedarf / größte Rösterkapazität (AT-R17)."""
    head = db.get(ErpItem, order.item_id)
    if head.production_kind != "roasting":
        return None
    capacity = db.execute(
        select(func.max(ErpMachine.capacity_kg)).where(
            ErpMachine.kind == "roaster", ErpMachine.is_active.is_(True)
        )
    ).scalar()
    if not capacity:
        return None
    raw = ZERO
    for comp in components(db, order.id):
        factor = kg_factor(db, db.get(ErpItem, comp.item_id).unit_id)
        if factor is not None:
            raw += _open_need(comp, order) * factor
    if raw <= 0:
        return 0
    return int((raw / Decimal(capacity)).to_integral_value(rounding=ROUND_UP))
