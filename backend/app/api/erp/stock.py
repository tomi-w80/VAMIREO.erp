"""Bestände und Buchungen (LAG-003 … LAG-010, AT-04/05/06/18/22).

Handbuchungen: Anfangsbestand, Einlagern, Auslagern, Umlagern, Korrektur; Storno als
Gegenbuchung. Gebucht wird nur in sichtbaren Lagern; ohne Recht nichts.
"""

import csv
import io
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.api.erp.common import Num, conflict, not_found, text_fields
from app.auth.deps import DbSession
from app.erp import batches, delivery, production, purchase
from app.erp import stock as core
from app.erp.access import ErpUser, visible_warehouses
from app.erp.models import (
    ErpBatch,
    ErpBin,
    ErpItem,
    ErpProductionReservation,
    ErpStockBalance,
    ErpStockMovement,
    ErpStockMovementLine,
    ErpStockReason,
    ErpUnit,
    ErpWarehouse,
)
from app.files import organization as ORG
from app.models import User
from app.permissions import Perm, permissions_of
from app.reports import erp_pdf
from app.reports import pdf as PDF

router = APIRouter(prefix="/stock", tags=["ERP – Bestände und Buchungen"])
StockRead = Perm("erp.stock.read")
StockCheck = Perm("erp.stock.check")
CatalogsManage = Perm("erp.catalogs.manage")
Kind = Literal["initial", "receipt", "issue", "transfer", "correction"]
TYPE_LABELS = {
    "initial": "Anfangsbestand",
    "receipt": "Einlagern",
    "issue": "Auslagern",
    "transfer": "Umlagern",
    "correction": "Korrektur",
    "reversal": "Storno",
    "production": "Fertigung",
    "delivery": "Warenausgang",
    "return": "Retoure",
    "inventory": "Inventurdifferenz",
}
NO_SCOPE = [uuid.UUID(int=0)]


def _scope(stmt, column, allowed: set[uuid.UUID] | None):  # noqa: ANN001, ANN202
    return stmt if allowed is None else stmt.where(column.in_(allowed or NO_SCOPE))


# ----------------------------------------------------------------------- Gründe


class ReasonOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    direction: str
    is_active: bool


class ReasonIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    direction: Literal["in", "out", "both", "transfer"]

    _clean = text_fields("name")


class ReasonPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    is_active: bool | None = None

    _clean = text_fields("name")


@router.get("/reasons", response_model=list[ReasonOut], summary="Gründe für Handbuchungen")
def list_reasons(user: ErpUser, db: DbSession) -> list[ErpStockReason]:
    return list(db.execute(select(ErpStockReason).order_by(ErpStockReason.name)).scalars())


@router.post("/reasons", response_model=ReasonOut, status_code=201, summary="Grund anlegen")
def create_reason(body: ReasonIn, actor: CatalogsManage, db: DbSession) -> ErpStockReason:
    if db.execute(
        select(ErpStockReason.id).where(func.lower(ErpStockReason.name) == body.name.lower())
    ).first():
        raise conflict("Diesen Grund gibt es schon.")
    reason = ErpStockReason(name=body.name, direction=body.direction, is_active=True)
    db.add(reason)
    db.flush()
    audit.record(
        db, "erp.reason.created", actor_id=actor.id, entity="erp_reason", entity_id=reason.id
    )
    db.commit()
    return reason


@router.patch("/reasons/{reason_id}", response_model=ReasonOut, summary="Grund ändern")
def patch_reason(
    reason_id: uuid.UUID, body: ReasonPatch, actor: CatalogsManage, db: DbSession
) -> ErpStockReason:
    reason = db.get(ErpStockReason, reason_id)
    if reason is None:
        raise not_found("Grund")
    sent = body.model_dump(exclude_unset=True, exclude_none=True)
    if (
        "name" in sent
        and db.execute(
            select(ErpStockReason.id).where(
                func.lower(ErpStockReason.name) == sent["name"].lower(),
                ErpStockReason.id != reason.id,
            )
        ).first()
    ):
        raise conflict("Diesen Grund gibt es schon.")
    for key, value in sent.items():
        setattr(reason, key, value)
    if sent:
        audit.record(
            db,
            "erp.reason.updated",
            actor_id=actor.id,
            entity="erp_reason",
            entity_id=reason.id,
            details={"fields": sorted(sent)},
        )
        db.commit()
    return reason


# --------------------------------------------------------------------- Buchen


class MovementIn(BaseModel):
    kind: Kind
    item_id: uuid.UUID
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=6)
    #: base = Artikeleinheit, pack = Verpackungseinheit (z. B. Sack)
    unit: Literal["base", "pack"] = "base"
    #: Zielplatz (Einlagern, Anfangsbestand, Korrektur +) bzw.
    #: Quellplatz (Auslagern, Umlagern, Korrektur −)
    bin_id: uuid.UUID
    to_bin_id: uuid.UUID | None = None
    #: nur Korrektur: in = Zugang, out = Abgang
    direction: Literal["in", "out"] | None = None
    reason_id: uuid.UUID | None = None
    reference: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=500)
    booking_date: date | None = None
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=64)
    #: Chargenpflichtige Artikel (0.30.0): vorhandene Charge …
    batch_id: uuid.UUID | None = None
    #: … oder beim Zugang eine neue Charge anlegen
    new_batch: "NewBatchIn | None" = None

    _clean = text_fields("reference", "note")


class NewBatchIn(BaseModel):
    """Neue Charge beim Einlagern/Anfangsbestand (CH-WE-002)."""

    batch_number: str | None = Field(default=None, max_length=40)
    supplier_batch_number: str | None = Field(default=None, max_length=60)
    origin_country: str | None = Field(default=None, max_length=60)
    produced_on: date | None = None
    best_before: date | None = None
    note: str | None = Field(default=None, max_length=2000)
    #: Erstzuordnung eines Altbestands – Lieferantencharge unbekannt (CH-TECH-004)
    legacy: bool = False

    _clean = text_fields("batch_number", "supplier_batch_number", "origin_country", "note")


MovementIn.model_rebuild()


class LineOut(BaseModel):
    item_id: uuid.UUID
    item_number: str
    item_name: str
    unit: str
    warehouse_id: uuid.UUID
    warehouse: str
    bin: str
    quantity: Num
    entered: str | None = None
    batch_id: uuid.UUID | None = None
    batch_number: str | None = None


class MovementOut(BaseModel):
    id: uuid.UUID
    doc_number: str
    movement_type: str
    type_label: str
    reason: str | None
    reference: str | None
    note: str | None
    booking_date: date
    posted_at: datetime
    posted_by: str
    reversed_by: str | None = None
    reverses: str | None = None
    can_reverse: bool = False
    lines: list[LineOut]


class MovementPage(BaseModel):
    total: int
    movements: list[MovementOut]


def _bin(db: Session, user: User, bin_id: uuid.UUID, allowed) -> tuple[ErpBin, ErpWarehouse]:  # noqa: ANN001
    place = db.get(ErpBin, bin_id)
    warehouse = db.get(ErpWarehouse, place.warehouse_id) if place else None
    if place is None or warehouse is None or (allowed is not None and warehouse.id not in allowed):
        raise not_found("Lagerplatz")
    if not place.is_active or not warehouse.is_active:
        raise HTTPException(422, detail="Lager oder Lagerplatz ist deaktiviert.")
    return place, warehouse


def _reason(db: Session, reason_id: uuid.UUID | None, direction: str) -> ErpStockReason | None:
    if reason_id is None:
        return None
    reason = db.get(ErpStockReason, reason_id)
    if reason is None or not reason.is_active:
        raise HTTPException(422, detail="Der Grund ist unbekannt oder deaktiviert.")
    if reason.direction not in (direction, "both"):
        raise HTTPException(422, detail="Der Grund passt nicht zur Buchungsart.")
    return reason


def _reason_by_name(db: Session, name: str) -> ErpStockReason | None:
    return db.execute(select(ErpStockReason).where(ErpStockReason.name == name)).scalar()


def _can_reverse(db: Session, user: User, movement: ErpStockMovement, perms: set[str]) -> bool:
    if movement.movement_type in ("reversal", "delivery", "return"):
        return False
    if "erp.stock.reverse" in perms:
        return True
    posted = movement.posted_at.replace(tzinfo=movement.posted_at.tzinfo or UTC)
    same_day = posted.astimezone(core.BERLIN).date() == core.today_berlin()
    return "erp.stock.post" in perms and movement.posted_by == user.id and same_day


def _movement_out(
    db: Session,
    user: User,
    movement: ErpStockMovement,
    allowed,
    perms: set[str],  # noqa: ANN001
) -> MovementOut:
    reason = db.get(ErpStockReason, movement.reason_id) if movement.reason_id else None
    author = db.get(User, movement.posted_by)
    reversal = db.execute(
        select(ErpStockMovement.doc_number).where(ErpStockMovement.reverses_id == movement.id)
    ).scalar()
    reverses = db.get(ErpStockMovement, movement.reverses_id) if movement.reverses_id else None
    lines = []
    stmt = select(ErpStockMovementLine).where(ErpStockMovementLine.movement_id == movement.id)
    for line in db.execute(_scope(stmt, ErpStockMovementLine.warehouse_id, allowed)).scalars():
        item = db.get(ErpItem, line.item_id)
        unit = db.get(ErpUnit, item.unit_id)
        warehouse = db.get(ErpWarehouse, line.warehouse_id)
        place = db.get(ErpBin, line.bin_id)
        entered = None
        if line.entered_unit_id and line.entered_quantity is not None:
            entered_unit = db.get(ErpUnit, line.entered_unit_id)
            entered = f"{core._plain(line.entered_quantity)} {entered_unit.code}"
        batch = db.get(ErpBatch, line.batch_id) if line.batch_id else None
        lines.append(
            LineOut(
                item_id=item.id,
                item_number=item.item_number,
                item_name=item.name1,
                unit=unit.code,
                warehouse_id=warehouse.id,
                warehouse=f"{warehouse.code} {warehouse.name}",
                bin=place.code,
                quantity=line.quantity,
                entered=entered,
                batch_id=batch.id if batch else None,
                batch_number=batch.batch_number if batch else None,
            )
        )
    return MovementOut(
        id=movement.id,
        doc_number=movement.doc_number,
        movement_type=movement.movement_type,
        type_label=TYPE_LABELS[movement.movement_type],
        reason=reason.name if reason else None,
        reference=movement.reference,
        note=movement.note,
        booking_date=movement.booking_date,
        posted_at=movement.posted_at,
        posted_by=author.display_name if author else "",
        reversed_by=reversal,
        reverses=reverses.doc_number if reverses else None,
        can_reverse=reversal is None and _can_reverse(db, user, movement, perms),
        lines=lines,
    )


def _booking_batch(  # noqa: PLR0913
    db: Session,
    user: User,
    perms: set[str],
    item: ErpItem,
    body: MovementIn,
    incoming: bool,
    quantity: Decimal,
    booking_date: date,
) -> uuid.UUID | None:
    """Charge der Handbuchung: bei Zugang vorhandene oder neue Charge, sonst vorhandene."""
    if not item.lot_managed:
        if body.batch_id or body.new_batch:
            raise HTTPException(422, detail=f"{item.item_number} ist nicht chargenpflichtig.")
        return None
    if body.batch_id and body.new_batch:
        raise HTTPException(422, detail="Bitte entweder eine Charge wählen oder eine neue anlegen.")
    if body.new_batch is not None:
        if not incoming:
            raise HTTPException(422, detail="Neue Chargen entstehen nur beim Zugang.")
        if "erp.batches.create" not in perms:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, detail="Keine Berechtigung, Chargen anzulegen."
            )
        data = body.new_batch
        if data.legacy and body.kind != "initial":
            raise HTTPException(
                422, detail="Altbestand ohne Lieferantencharge nur beim Anfangsbestand."
            )
        if data.legacy and data.supplier_batch_number:
            raise HTTPException(
                422, detail="Altbestand: die Lieferantencharge ist unbekannt – bitte leer lassen."
            )
        try:
            batch = batches.create(
                db,
                user,
                item,
                batches.NewBatch(
                    batch_number=data.batch_number,
                    supplier_batch_number=data.supplier_batch_number,
                    origin_country=data.origin_country,
                    produced_on=data.produced_on,
                    best_before=data.best_before,
                    note=data.note,
                ),
                received_on=booking_date,
                quantity=quantity,
                legacy=data.legacy,
            )
        except batches.BatchError as exc:
            db.rollback()
            raise HTTPException(exc.status, detail=str(exc)) from None
        return batch.id
    if body.batch_id is None:
        raise HTTPException(
            422, detail=f"{item.item_number} ist chargenpflichtig – bitte eine Charge wählen."
        )
    found = db.get(ErpBatch, body.batch_id)
    if found is None or found.item_id != item.id:
        raise HTTPException(422, detail="Die Charge gehört nicht zu diesem Artikel.")
    return found.id


@router.post("/movements", response_model=MovementOut, status_code=201, summary="Handbuchung")
def create_movement(
    body: MovementIn, user: ErpUser, db: DbSession, response: Response
) -> MovementOut:
    perms = permissions_of(db, user)
    needed = "erp.stock.correct" if body.kind in ("initial", "correction") else "erp.stock.post"
    if needed not in perms:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, detail="Keine Berechtigung für diese Buchung."
        )
    allowed = visible_warehouses(db, user)

    # Wiederholte Anfrage (Doppelklick, Funkloch): vorhandenen Beleg zurückgeben, nicht neu buchen
    existing = core.find_idempotent(db, user, body.idempotency_key)
    if existing is not None:
        response.status_code = status.HTTP_200_OK
        return _movement_out(db, user, existing, allowed, perms)

    today = core.today_berlin()
    booking_date = body.booking_date or today
    if booking_date > today:
        raise HTTPException(422, detail="Das Buchungsdatum darf nicht in der Zukunft liegen.")
    if booking_date < today and "erp.stock.backdate" not in perms:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, detail="Rückwirkendes Buchen ist für Sie nicht freigegeben."
        )

    item = db.get(ErpItem, body.item_id)
    if item is None:
        raise not_found("Artikel")
    if not item.stock_managed:
        raise HTTPException(422, detail="Dieser Artikel wird nicht im Lager geführt.")
    if item.passive_on(today):
        raise HTTPException(422, detail="Der Artikel ist passiv – keine neuen Buchungen.")
    quantity, entered_qty, entered_unit = body.quantity, None, None
    if body.unit == "pack":
        if not item.pack_quantity or not item.pack_unit_id:
            raise HTTPException(
                422, detail="Für diesen Artikel ist keine Verpackungseinheit hinterlegt."
            )
        entered_qty, entered_unit = body.quantity, item.pack_unit_id
        quantity = body.quantity * item.pack_quantity
    quantity = quantity.quantize(core.SIX)
    if quantity <= 0:
        raise HTTPException(422, detail="Die Menge ist zu klein.")

    place, warehouse = _bin(db, user, body.bin_id, allowed)
    lines: list[core.Line] = []
    reason: ErpStockReason | None
    incoming = body.kind in ("initial", "receipt") or (
        body.kind == "correction" and body.direction == "in"
    )
    batch_id = _booking_batch(db, user, perms, item, body, incoming, quantity, booking_date)
    if body.kind == "transfer":
        if body.to_bin_id is None or body.to_bin_id == body.bin_id:
            raise HTTPException(422, detail="Bitte einen anderen Ziel-Lagerplatz wählen.")
        target, target_wh = _bin(db, user, body.to_bin_id, allowed)
        reason = _reason(db, body.reason_id, "transfer") or _reason_by_name(db, "Umlagerung")
        # Umlagerung: dieselbe Charge, keine neue (CH-LAG-002)
        lines = [
            core.Line(
                item.id, warehouse.id, place.id, -quantity, entered_qty, entered_unit, batch_id
            ),
            core.Line(
                item.id, target_wh.id, target.id, quantity, entered_qty, entered_unit, batch_id
            ),
        ]
    else:
        if body.kind == "correction":
            if body.direction is None:
                raise HTTPException(422, detail="Bitte angeben: Korrektur als Zugang oder Abgang.")
            direction = body.direction
        else:
            direction = "out" if body.kind == "issue" else "in"
        reason = _reason(db, body.reason_id, direction)
        if body.kind == "initial":
            reason = reason or _reason_by_name(db, "Anfangsbestand")
        if reason is None:
            raise HTTPException(422, detail="Bitte einen Grund wählen.")
        sign = Decimal(1) if direction == "in" else Decimal(-1)
        lines = [
            core.Line(
                item.id,
                warehouse.id,
                place.id,
                sign * quantity,
                entered_qty,
                entered_unit,
                batch_id,
            )
        ]

    try:
        movement = core.post(
            db,
            user,
            movement_type=body.kind,
            lines=lines,
            booking_date=booking_date,
            reason_id=reason.id if reason else None,
            reference=body.reference,
            note=body.note,
            idempotency_key=body.idempotency_key,
        )
        db.commit()
    except (core.StockError, batches.BatchError) as exc:
        db.rollback()
        raise HTTPException(exc.status, detail=str(exc)) from None
    except IntegrityError:
        # Gleichzeitige Wiederholung mit demselben Schlüssel: der andere Beleg gilt
        db.rollback()
        existing = core.find_idempotent(db, user, body.idempotency_key)
        if existing is None:
            raise conflict(
                "Die Buchung kollidierte mit einer anderen. Bitte erneut versuchen."
            ) from None
        response.status_code = status.HTTP_200_OK
        return _movement_out(db, user, existing, allowed, perms)
    purchase.check_items_after_commit(db, [line.item_id for line in lines])
    return _movement_out(db, user, movement, allowed, perms)


def _visible_movement(db: Session, movement_id: uuid.UUID, allowed) -> ErpStockMovement:  # noqa: ANN001
    movement = db.get(ErpStockMovement, movement_id)
    if movement is None:
        raise not_found("Beleg")
    if allowed is not None:
        warehouses = set(
            db.execute(
                select(ErpStockMovementLine.warehouse_id).where(
                    ErpStockMovementLine.movement_id == movement.id
                )
            ).scalars()
        )
        if not warehouses & allowed:
            raise not_found("Beleg")
    return movement


@router.get("/movements/{movement_id}", response_model=MovementOut, summary="Beleg")
def get_movement(movement_id: uuid.UUID, user: StockRead, db: DbSession) -> MovementOut:
    allowed = visible_warehouses(db, user)
    movement = _visible_movement(db, movement_id, allowed)
    return _movement_out(db, user, movement, allowed, permissions_of(db, user))


@router.post(
    "/movements/{movement_id}/reverse",
    response_model=MovementOut,
    status_code=201,
    summary="Storno",
)
def reverse_movement(movement_id: uuid.UUID, user: ErpUser, db: DbSession) -> MovementOut:
    perms = permissions_of(db, user)
    allowed = visible_warehouses(db, user)
    movement = _visible_movement(db, movement_id, allowed)
    if allowed is not None:
        # Storno nur, wenn alle betroffenen Lager sichtbar sind (z. B. beide Umlagerungsseiten)
        warehouses = set(
            db.execute(
                select(ErpStockMovementLine.warehouse_id).where(
                    ErpStockMovementLine.movement_id == movement.id
                )
            ).scalars()
        )
        if not warehouses <= allowed:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, detail="Der Beleg betrifft fremde Lager."
            )
    if not _can_reverse(db, user, movement, perms):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Eigene Buchungen können am selben Tag storniert werden, "
            "sonst durch die Lagerleitung.",
        )
    report = production.report_for_movement(db, movement.id)
    if report is not None:
        raise conflict(
            "Dieser Beleg ist eine Rückmeldung eines Fertigungsauftrags. Bitte im "
            "Fertigungsauftrag stornieren, damit Mengen und Chargenbeziehungen stimmen."
        )
    note = delivery.note_for_movement(db, movement.id)
    if note is not None:
        raise conflict(
            f"Dieser Beleg gehört zum Lieferschein {note.delivery_number}. "
            "Bitte im Lieferschein stornieren, damit Auftrag und Chargen stimmen."
        )
    receipt = purchase.receipt_for_movement(db, movement.id)
    if receipt is not None:
        raise conflict(
            f"Dieser Beleg gehört zum Wareneingang {receipt.receipt_number}. "
            "Bitte im Einkauf unter „Wareneingang“ stornieren, damit die Bestellung stimmt."
        )
    try:
        reversal = core.reverse(db, user, movement)
        db.commit()
    except core.StockError as exc:
        db.rollback()
        raise HTTPException(exc.status, detail=str(exc)) from None
    except IntegrityError:
        db.rollback()
        raise conflict("Dieser Beleg ist bereits storniert.") from None
    purchase.check_items_after_commit(
        db,
        db.execute(
            select(ErpStockMovementLine.item_id).where(
                ErpStockMovementLine.movement_id == reversal.id
            )
        ).scalars(),
    )
    return _movement_out(db, user, reversal, allowed, perms)


def _journal_query(
    db: Session,
    allowed,  # noqa: ANN001
    *,
    date_from: date | None,
    date_to: date | None,
    warehouse_id: uuid.UUID | None,
    item_id: uuid.UUID | None,
    movement_type: str | None,
    mine: uuid.UUID | None,
):
    lines = select(ErpStockMovementLine.movement_id)
    lines = _scope(lines, ErpStockMovementLine.warehouse_id, allowed)
    if warehouse_id:
        lines = lines.where(ErpStockMovementLine.warehouse_id == warehouse_id)
    if item_id:
        lines = lines.where(ErpStockMovementLine.item_id == item_id)
    stmt = select(ErpStockMovement).where(ErpStockMovement.id.in_(lines))
    if date_from:
        stmt = stmt.where(ErpStockMovement.booking_date >= date_from)
    if date_to:
        stmt = stmt.where(ErpStockMovement.booking_date <= date_to)
    if movement_type:
        stmt = stmt.where(ErpStockMovement.movement_type == movement_type)
    if mine:
        stmt = stmt.where(ErpStockMovement.posted_by == mine)
    return stmt


@router.get("/movements", response_model=MovementPage, summary="Bewegungsjournal")
def list_movements(  # noqa: PLR0913
    user: StockRead,
    db: DbSession,
    date_from: date | None = None,
    date_to: date | None = None,
    warehouse_id: uuid.UUID | None = None,
    item_id: uuid.UUID | None = None,
    movement_type: str | None = Query(default=None, max_length=12),
    mine: bool = False,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> MovementPage:
    allowed = visible_warehouses(db, user)
    perms = permissions_of(db, user)
    stmt = _journal_query(
        db,
        allowed,
        date_from=date_from,
        date_to=date_to,
        warehouse_id=warehouse_id,
        item_id=item_id,
        movement_type=movement_type,
        mine=user.id if mine else None,
    )
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(
        stmt.order_by(ErpStockMovement.posted_at.desc()).limit(limit).offset(offset)
    ).scalars()
    return MovementPage(
        total=total, movements=[_movement_out(db, user, m, allowed, perms) for m in rows]
    )


@router.get("/movements-export", summary="Bewegungsjournal als CSV")
def export_movements(  # noqa: PLR0913
    user: StockRead,
    db: DbSession,
    date_from: date | None = None,
    date_to: date | None = None,
    warehouse_id: uuid.UUID | None = None,
    item_id: uuid.UUID | None = None,
) -> Response:
    from app.erp.csv_import import _export_cell

    allowed = visible_warehouses(db, user)
    perms = permissions_of(db, user)
    stmt = _journal_query(
        db,
        allowed,
        date_from=date_from,
        date_to=date_to,
        warehouse_id=warehouse_id,
        item_id=item_id,
        movement_type=None,
        mine=None,
    ).order_by(ErpStockMovement.posted_at)
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow(
        [
            "Beleg",
            "Buchungsdatum",
            "Gebucht am",
            "Art",
            "Grund",
            "Referenz",
            "Artikelnummer",
            "Bezeichnung",
            "Lager",
            "Lagerplatz",
            "Menge",
            "Einheit",
            "Erfasst als",
            "Von",
            "Storno",
            "Charge",
        ]
    )
    count = 0
    for movement in db.execute(stmt).scalars():
        out = _movement_out(db, user, movement, allowed, perms)
        for line in out.lines:
            count += 1
            writer.writerow(
                [
                    _export_cell(v)
                    for v in (
                        out.doc_number,
                        out.booking_date,
                        out.posted_at.astimezone(core.BERLIN).strftime("%d.%m.%Y %H:%M"),
                        out.type_label,
                        out.reason,
                        out.reference,
                        line.item_number,
                        line.item_name,
                        line.warehouse,
                        line.bin,
                        line.quantity,
                        line.unit,
                        line.entered,
                        out.posted_by,
                        out.reversed_by or out.reverses,
                        line.batch_number,
                    )
                ]
            )
    audit.record(db, "erp.stock.exported", actor_id=user.id, details={"rows": count})
    db.commit()
    return Response(
        content="﻿" + buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="lagerbewegungen.csv"'},
    )


# ------------------------------------------------------------------- Bestände


class WarehouseQty(BaseModel):
    warehouse_id: uuid.UUID
    code: str
    name: str
    kind: str
    quantity: Num


class StockRow(BaseModel):
    item_id: uuid.UUID
    item_number: str
    name1: str
    name2: str | None
    unit: str
    pack_quantity: Num | None
    pack_unit: str | None
    total: Num
    #: ohne Sperrlager und Ausschuss
    available: Num
    min_stock: Num | None
    target_stock: Num | None
    below_min: bool
    warehouses: list[WarehouseQty]


class StockPage(BaseModel):
    total: int
    rows: list[StockRow]


class BinQty(BaseModel):
    warehouse_id: uuid.UUID
    warehouse: str
    kind: str
    bin_id: uuid.UUID
    bin: str
    quantity: Num
    #: Charge (0.30.0)
    batch_id: uuid.UUID | None = None
    batch_number: str | None = None
    quality_status: str | None = None
    best_before: date | None = None
    #: für Fertigungsaufträge reserviert (0.31.0) – nicht frei für Auslagern/Umlagern
    reserved: Num = Decimal(0)


def _batch_statuses(db: Session, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    return dict(
        db.execute(select(ErpBatch.id, ErpBatch.quality_status).where(ErpBatch.id.in_(ids))).all()
    )


def _reserved_by_item(
    db: Session,
    allowed,  # noqa: ANN001
    warehouse_id: uuid.UUID | None,
) -> dict[uuid.UUID, Decimal]:
    r = ErpProductionReservation
    stmt = _scope(
        select(r.item_id, func.sum(r.quantity)).group_by(r.item_id), r.warehouse_id, allowed
    )
    if warehouse_id:
        stmt = stmt.where(r.warehouse_id == warehouse_id)
    return {k: Decimal(v or 0) for k, v in db.execute(stmt).all()}


def stock_rows(  # noqa: PLR0913
    db: Session,
    allowed,  # noqa: ANN001
    *,
    q: str | None = None,
    warehouse_id: uuid.UUID | None = None,
    item_ids: list[uuid.UUID] | None = None,
    below_min: bool = False,
    include_empty: bool = False,
) -> list[StockRow]:
    balances = select(ErpStockBalance).where(ErpStockBalance.quantity != 0)
    balances = _scope(balances, ErpStockBalance.warehouse_id, allowed)
    if warehouse_id:
        balances = balances.where(ErpStockBalance.warehouse_id == warehouse_id)
    if item_ids is not None:
        balances = balances.where(ErpStockBalance.item_id.in_(item_ids or NO_SCOPE))
    per_item: dict[uuid.UUID, dict[uuid.UUID, Decimal]] = {}
    #: Bestand in nicht freigegebenen Chargen (Quarantäne, gesperrt, zurückgerufen) je Artikel
    held: dict[uuid.UUID, Decimal] = {}
    warehouses = {w.id: w for w in db.execute(select(ErpWarehouse)).scalars()}
    rows_found = list(db.execute(balances).scalars())
    statuses = _batch_statuses(db, {b.batch_id for b in rows_found if b.batch_id})
    for b in rows_found:
        per_item.setdefault(b.item_id, {})
        per_item[b.item_id][b.warehouse_id] = (
            per_item[b.item_id].get(b.warehouse_id, Decimal(0)) + b.quantity
        )
        blocked_place = warehouses[b.warehouse_id].kind in core.BLOCKED_KINDS
        if b.batch_id and not blocked_place and statuses.get(b.batch_id) not in core.USABLE_BATCH:
            held[b.item_id] = held.get(b.item_id, Decimal(0)) + b.quantity

    items_stmt = select(ErpItem).where(ErpItem.stock_managed.is_(True))
    if item_ids is not None:
        items_stmt = items_stmt.where(ErpItem.id.in_(item_ids or NO_SCOPE))
    elif not include_empty and not below_min:
        items_stmt = items_stmt.where(ErpItem.id.in_(list(per_item) or NO_SCOPE))
    if q and q.strip():
        like = f"%{q.strip().lower().replace('%', '').replace('_', '')}%"
        items_stmt = items_stmt.where(
            or_(
                func.lower(ErpItem.item_number).like(like),
                func.lower(ErpItem.name1).like(like),
                ErpItem.barcode == q.strip(),
            )
        )
    if below_min:
        items_stmt = items_stmt.where(ErpItem.min_stock.is_not(None))
    codes = dict(db.execute(select(ErpUnit.id, ErpUnit.code)).all())
    reserved = _reserved_by_item(db, allowed, warehouse_id)
    today = core.today_berlin()
    rows = []
    for item in db.execute(items_stmt.order_by(ErpItem.item_number)).scalars():
        if item.passive_on(today) and item.id not in per_item:
            continue
        quantities = per_item.get(item.id, {})
        total = sum(quantities.values(), Decimal(0))
        available = sum(
            (v for k, v in quantities.items() if warehouses[k].kind not in core.BLOCKED_KINDS),
            Decimal(0),
        )
        # nicht freigegebene Chargen sind nicht verfügbar (Sperrlager-Bestand ist schon abgezogen)
        available -= held.get(item.id, Decimal(0))
        # für Fertigungsaufträge reserviert = nicht frei (PROD-004)
        available -= reserved.get(item.id, Decimal(0))
        low = item.min_stock is not None and available < item.min_stock
        if below_min and not low:
            continue
        rows.append(
            StockRow(
                item_id=item.id,
                item_number=item.item_number,
                name1=item.name1,
                name2=item.name2,
                unit=codes.get(item.unit_id, ""),
                pack_quantity=item.pack_quantity,
                pack_unit=codes.get(item.pack_unit_id) if item.pack_unit_id else None,
                total=total,
                available=available,
                min_stock=item.min_stock,
                target_stock=item.target_stock,
                below_min=low,
                warehouses=[
                    WarehouseQty(
                        warehouse_id=k,
                        code=warehouses[k].code,
                        name=warehouses[k].name,
                        kind=warehouses[k].kind,
                        quantity=v,
                    )
                    for k, v in sorted(quantities.items(), key=lambda kv: warehouses[kv[0]].code)
                    if v != 0
                ],
            )
        )
    return rows


@router.get("", response_model=StockPage, summary="Bestandsübersicht")
def list_stock(  # noqa: PLR0913
    user: StockRead,
    db: DbSession,
    q: str | None = Query(default=None, max_length=100),
    warehouse_id: uuid.UUID | None = None,
    below_min: bool = False,
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
) -> StockPage:
    allowed = visible_warehouses(db, user)
    if warehouse_id and allowed is not None and warehouse_id not in allowed:
        raise not_found("Lager")
    rows = stock_rows(db, allowed, q=q, warehouse_id=warehouse_id, below_min=below_min)
    return StockPage(total=len(rows), rows=rows[offset : offset + limit])


@router.get("/report.pdf", summary="Bestandsliste als PDF")
def stock_pdf(
    user: StockRead,
    db: DbSession,
    q: str | None = Query(default=None, max_length=100),
    warehouse_id: uuid.UUID | None = None,
    below_min: bool = False,
) -> Response:
    """Wie die Bestandsübersicht – nur sichtbare Lager, gleiche Filter."""
    allowed = visible_warehouses(db, user)
    warehouse = db.get(ErpWarehouse, warehouse_id) if warehouse_id else None
    if warehouse_id and (
        warehouse is None or (allowed is not None and warehouse_id not in allowed)
    ):
        raise not_found("Lager")
    rows = stock_rows(db, allowed, q=q, warehouse_id=warehouse_id, below_min=below_min)
    filters = [
        f"Lager: {warehouse.code} {warehouse.name}"
        if warehouse
        else "Lager: alle für Sie sichtbaren Lager"
    ]
    if below_min:
        filters.append("Nur Artikel unter Meldebestand")
    if q and q.strip():
        filters.append(f"Suche: {q.strip()}")
    logo = ORG.logo_path()
    context = PDF.ReportContext(
        org_name=ORG.get(db, ORG.ORG_NAME),
        org_logo=logo if ORG.get(db, ORG.ORG_LOGO) and logo.is_file() else None,
        generated_by=user.display_name,
        generated_at=datetime.now(UTC),
        signature_images={},
    )
    content = erp_pdf.render_stock(rows, context, filters)
    audit.record(
        db,
        "erp.stock.report_exported",
        actor_id=user.id,
        details={"rows": len(rows), "below_min": below_min},
    )
    db.commit()
    stamp = core.today_berlin().strftime("%Y%m%d")
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="bestandsliste_{stamp}.pdf"',
            "Cache-Control": "private, no-store",
        },
    )


@router.get(
    "/items/{item_id}", response_model=list[BinQty], summary="Bestand eines Artikels je Platz"
)
def item_stock(item_id: uuid.UUID, user: StockRead, db: DbSession) -> list[BinQty]:
    if db.get(ErpItem, item_id) is None:
        raise not_found("Artikel")
    allowed = visible_warehouses(db, user)
    stmt = select(ErpStockBalance).where(
        ErpStockBalance.item_id == item_id, ErpStockBalance.quantity != 0
    )
    out = []
    for b in db.execute(_scope(stmt, ErpStockBalance.warehouse_id, allowed)).scalars():
        warehouse, place = db.get(ErpWarehouse, b.warehouse_id), db.get(ErpBin, b.bin_id)
        batch = db.get(ErpBatch, b.batch_id) if b.batch_id else None
        out.append(
            BinQty(
                warehouse_id=warehouse.id,
                warehouse=f"{warehouse.code} {warehouse.name}",
                kind=warehouse.kind,
                bin_id=place.id,
                bin=place.code,
                quantity=b.quantity,
                batch_id=batch.id if batch else None,
                batch_number=batch.batch_number if batch else None,
                quality_status=batch.quality_status if batch else None,
                best_before=batch.best_before if batch else None,
                reserved=production.reserved(db, item_id, place.id, b.batch_id),
            )
        )
    return sorted(out, key=lambda r: (r.warehouse, r.bin, r.batch_number or ""))


class Difference(BaseModel):
    item_id: uuid.UUID
    bin_id: uuid.UUID
    journal: Num
    balance: Num
    batch_id: uuid.UUID | None = None


class CheckOut(BaseModel):
    checked_at: datetime
    consistent: bool
    differences: list[Difference]


@router.post("/check", response_model=CheckOut, summary="Prüflauf Journal und Bestände")
def check(actor: StockCheck, db: DbSession) -> CheckOut:
    differences = core.check_consistency(db)
    audit.record(
        db, "erp.stock.checked", actor_id=actor.id, details={"differences": len(differences)}
    )
    db.commit()
    return CheckOut(
        checked_at=datetime.now(UTC),
        consistent=not differences,
        differences=[Difference(**d) for d in differences],
    )
