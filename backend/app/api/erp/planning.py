"""Fertigungsvorschläge aus der Bedarfsauflösung (0.32.0, VOR-003/007, Nr. 54, Nr. 57).

Lesen: „Fertigungsaufträge ansehen“; Menge ändern, Freigeben und „Bedarf prüfen“:
„Fertigungsaufträge verwalten“. Die Freigabe erzeugt einen Fertigungsauftrag (Status Geplant).
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.api.erp.common import Num, conflict, not_found
from app.auth.deps import DbSession
from app.erp import bom as BOM
from app.erp import planning as PL
from app.erp import production as PR
from app.erp import purchase
from app.erp import stock as core
from app.erp.models import ErpItem, ErpProductionOrder, ErpProductionProposal, ErpUnit
from app.permissions import Perm, permissions_of

router = APIRouter(prefix="/production-proposals", tags=["ERP – Fertigungsvorschläge"])
Read = Perm("erp.production.read")
Manage = Perm("erp.production.manage")

ISSUES = {
    "no_target": "Kein Sollbestand (Zielbestand) gepflegt – die Menge lässt sich nicht berechnen. "
    "Bitte Sollbestand pflegen oder die Menge von Hand eintragen.",
    "item_passive": "Der Artikel ist passiv.",
}


class Source(BaseModel):
    kind: str
    label: str
    quantity: str | None = None
    id: str | None = None


class ProposalOut(BaseModel):
    id: uuid.UUID
    status: str
    item_id: uuid.UUID
    item_number: str
    item_name: str
    item_type: str
    unit: str
    stock: Num
    in_production: Num
    demand: Num
    effective: Num
    min_stock: Num | None
    target_stock: Num | None
    min_lot: Num | None
    lot_rounding: Num | None
    quantity: Num | None
    calculated_quantity: Num | None
    manual_quantity: Num | None
    sources: list[Source]
    issues: list[dict]
    checked_at: datetime
    closed_at: datetime | None
    released_at: datetime | None
    order_id: uuid.UUID | None = None
    order_number: str | None = None
    #: keine freigegebene Stückliste: die Freigabe legt einen Auftrag ohne Stückliste an (Nr. 88)
    without_bom: bool = False
    can_release: bool


class QuantityIn(BaseModel):
    #: leer = berechnete Menge
    quantity: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=6)


class ReleaseOut(BaseModel):
    order_id: uuid.UUID
    order_number: str


class CheckOut(BaseModel):
    checked: int
    open: int
    created: int
    closed: int


def _out(
    db: Session, row: ErpProductionProposal, perms: set[str], plans: dict | None, units: dict
) -> ProposalOut:
    item = db.get(ErpItem, row.item_id)
    stock, in_prod, demand = row.stock_qty, row.in_production_qty, row.demand_qty
    min_stock, target, calculated = row.min_stock, row.target_stock, row.quantity
    sources = PL.sources_of(row.sources)
    if row.status == "open" and plans is not None and item.id in plans:
        live = plans[item.id].demand
        stock, in_prod, demand = live.stock, live.on_order, live.demand
        min_stock, target, calculated = live.min_stock, live.target_stock, live.quantity
        sources = live.sources
    quantity = row.manual_quantity if row.manual_quantity is not None else calculated
    issues = []
    if row.status == "open":
        if quantity is None:
            issues.append("no_target")
        if item.passive_on(core.today_berlin()):
            issues.append("item_passive")
    order = db.get(ErpProductionOrder, row.production_order_id) if row.production_order_id else None
    return ProposalOut(
        id=row.id,
        status=row.status,
        item_id=item.id,
        item_number=item.item_number,
        item_name=item.name1,
        item_type=item.item_type,
        unit=units.get(item.unit_id, ""),
        stock=stock,
        in_production=in_prod,
        demand=demand,
        effective=stock + in_prod - demand,
        min_stock=min_stock,
        target_stock=target,
        min_lot=item.min_lot,
        lot_rounding=item.lot_rounding,
        quantity=quantity,
        calculated_quantity=calculated,
        manual_quantity=row.manual_quantity,
        sources=[
            Source(**{k: v for k, v in s.items() if k in Source.model_fields}) for s in sources
        ],
        issues=[{"code": c, "text": ISSUES[c]} for c in issues],
        checked_at=row.checked_at,
        closed_at=row.closed_at,
        released_at=row.released_at,
        order_id=order.id if order else None,
        order_number=order.order_number if order else None,
        without_bom=row.status == "open" and BOM.released_bom(db, item.id) is None,
        can_release=row.status == "open" and not issues and "erp.production.manage" in perms,
    )


def _units(db: Session) -> dict:
    return dict(db.execute(select(ErpUnit.id, ErpUnit.code)).all())


@router.get("", response_model=list[ProposalOut], summary="Fertigungsvorschläge")
def list_proposals(
    user: Read,
    db: DbSession,
    state: Literal["open", "closed"] = "open",
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[ProposalOut]:
    stmt = select(ErpProductionProposal)
    if state == "open":
        stmt = stmt.where(ErpProductionProposal.status == "open").order_by(
            ErpProductionProposal.created_at
        )
    else:
        stmt = stmt.where(ErpProductionProposal.status != "open").order_by(
            ErpProductionProposal.updated_at.desc()
        )
    rows = list(db.execute(stmt.limit(limit)).scalars())
    plans = PL.compute(db) if state == "open" and rows else None
    perms, units = permissions_of(db, user), _units(db)
    return [_out(db, r, perms, plans, units) for r in rows]


def _proposal(db: Session, proposal_id: uuid.UUID, lock: bool = False) -> ErpProductionProposal:
    stmt = select(ErpProductionProposal).where(ErpProductionProposal.id == proposal_id)
    if lock and core._locking(db):  # noqa: SLF001
        stmt = stmt.with_for_update()
    row = db.execute(stmt).scalar()
    if row is None:
        raise not_found("Fertigungsvorschlag")
    return row


@router.put("/{proposal_id}/quantity", response_model=ProposalOut, summary="Menge von Hand")
def set_quantity(
    proposal_id: uuid.UUID, body: QuantityIn, actor: Manage, db: DbSession
) -> ProposalOut:
    """Wie beim Bestellvorschlag (0.29.1): leer = berechnete Menge. Die Handmenge wird auch
    für die Auflösung der Stückliste verwendet (Bestellvorschläge der Komponenten)."""
    row = _proposal(db, proposal_id, lock=True)
    if row.status != "open":
        raise conflict("Nur offene Vorschläge lassen sich ändern.")
    row.manual_quantity = body.quantity.quantize(core.SIX) if body.quantity else None
    audit.record(
        db,
        "erp.production.proposal_quantity",
        actor_id=actor.id,
        entity="erp_production_proposal",
        entity_id=row.id,
        details={"manual": body.quantity is not None},
    )
    db.commit()
    purchase.check_items_after_commit(db)
    db.refresh(row)
    plans = PL.compute(db) if row.status == "open" else None
    return _out(db, row, permissions_of(db, actor), plans, _units(db))


@router.post("/{proposal_id}/release", response_model=ReleaseOut, summary="Freigeben → Auftrag")
def release(proposal_id: uuid.UUID, actor: Manage, db: DbSession) -> ReleaseOut:
    row = _proposal(db, proposal_id, lock=True)
    if row.status == "released" and row.production_order_id:
        order = db.get(ErpProductionOrder, row.production_order_id)
        return ReleaseOut(order_id=order.id, order_number=order.order_number)
    if row.status != "open":
        raise conflict("Der Vorschlag ist bereits erledigt – es besteht kein Bedarf mehr.")
    try:
        PL.sync(db)
    except IntegrityError:
        db.rollback()
        raise conflict("Gleichzeitige Prüfung – bitte erneut versuchen.") from None
    db.refresh(row)
    if row.status != "open":
        db.commit()
        raise conflict(
            "Der Bedarf ist inzwischen entfallen. Der Vorschlag wurde als erledigt geschlossen."
        )
    quantity = row.manual_quantity if row.manual_quantity is not None else row.quantity
    if quantity is None or quantity <= 0:
        db.commit()
        raise HTTPException(422, detail=ISSUES["no_target"])
    item = db.get(ErpItem, row.item_id)
    if item.passive_on(core.today_berlin()):
        db.commit()
        raise HTTPException(422, detail=ISSUES["item_passive"])
    try:
        order = PR.from_proposal(db, actor, row, quantity, PL.sources_of(row.sources))
    except PR.ProductionError as exc:
        db.rollback()
        raise HTTPException(exc.status, detail=str(exc)) from None
    row.status = "released"
    row.released_at = order.created_at
    row.released_by = actor.id
    row.production_order_id = order.id
    audit.record(
        db,
        "erp.production.proposal_released",
        actor_id=actor.id,
        entity="erp_production_proposal",
        entity_id=row.id,
        details={"order": order.order_number},
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise conflict("Der Vorschlag wurde gleichzeitig freigegeben.") from None
    purchase.check_items_after_commit(db)
    return ReleaseOut(order_id=order.id, order_number=order.order_number)


@router.post("/check", response_model=CheckOut, summary="Bedarf prüfen (Planungslauf)")
def check(actor: Manage, db: DbSession) -> CheckOut:
    try:
        result = PL.sync(db)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise conflict("Gleichzeitige Prüfung – bitte erneut versuchen.") from None
    audit.record(db, "erp.production.checked", actor_id=actor.id, details=result)
    db.commit()
    return CheckOut(**result)
