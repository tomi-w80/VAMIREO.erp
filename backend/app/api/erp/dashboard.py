"""ERP-Übersicht (UI-ERP-002): nur Kennzahlen aus berechtigten Bereichen."""

import uuid
from datetime import date

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select

from app.api.erp.common import Num
from app.api.erp.stock import _movement_out, stock_rows
from app.auth.deps import DbSession
from app.erp import stock as core
from app.erp.access import ErpUser, visible_warehouses
from app.erp.models import ErpItem, ErpPartner, ErpStockMovement, ErpStockMovementLine, ErpWarehouse
from app.models import ERP_ROLES
from app.permissions import permissions_of

router = APIRouter(tags=["ERP – Übersicht"])


class WarehouseRef(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    kind: str


class LowStock(BaseModel):
    item_id: uuid.UUID
    item_number: str
    name1: str
    unit: str
    available: Num
    min_stock: Num
    missing: Num


class RecentMovement(BaseModel):
    id: uuid.UUID
    doc_number: str
    type_label: str
    booking_date: date
    summary: str
    can_reverse: bool


class Dashboard(BaseModel):
    roles: list[str]
    items_active: int | None
    items_passive: int | None
    items_without_barcode: int | None
    partners: int | None
    warehouses: list[WarehouseRef]
    #: Artikel unter Mindestbestand (verfügbar in den sichtbaren Lagern); None ohne Leserecht
    below_min_stock: int | None = None
    low_stock: list[LowStock] = []
    movements_today: int | None = None
    my_movements: list[RecentMovement] = []


@router.get("/dashboard", response_model=Dashboard, summary="ERP-Übersicht")
def dashboard(user: ErpUser, db: DbSession) -> Dashboard:
    perms = permissions_of(db, user)
    today = date.today()
    passive_now = ErpItem.is_passive.is_(True) & (
        ErpItem.passive_since.is_(None) | (ErpItem.passive_since <= today)
    )

    def count(stmt) -> int:  # noqa: ANN001
        return db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()

    items = "erp.items.read" in perms
    allowed = visible_warehouses(db, user)
    stmt = select(ErpWarehouse).where(ErpWarehouse.is_active.is_(True)).order_by(ErpWarehouse.code)
    if allowed is not None:
        stmt = stmt.where(ErpWarehouse.id.in_(allowed or [uuid.UUID(int=0)]))
    stock: dict = {}
    if "erp.stock.read" in perms:
        rows = stock_rows(db, allowed, below_min=True)
        lines = select(ErpStockMovementLine.movement_id)
        if allowed is not None:
            lines = lines.where(
                ErpStockMovementLine.warehouse_id.in_(allowed or [uuid.UUID(int=0)])
            )
        today_count = count(
            select(ErpStockMovement.id).where(
                ErpStockMovement.id.in_(lines), ErpStockMovement.booking_date == core.today_berlin()
            )
        )
        mine = db.execute(
            select(ErpStockMovement)
            .where(ErpStockMovement.posted_by == user.id, ErpStockMovement.id.in_(lines))
            .order_by(ErpStockMovement.posted_at.desc())
            .limit(5)
        ).scalars()
        recent = []
        for movement in mine:
            out = _movement_out(db, user, movement, allowed, perms)
            first = out.lines[0] if out.lines else None
            summary = ""
            if first:
                amount = core._plain(abs(first.quantity))
                summary = f"{first.item_number} {first.item_name}: {amount} {first.unit}"
            recent.append(
                RecentMovement(
                    id=out.id,
                    doc_number=out.doc_number,
                    type_label=out.type_label,
                    booking_date=out.booking_date,
                    summary=summary,
                    can_reverse=out.can_reverse,
                )
            )
        stock = {
            "below_min_stock": len(rows),
            "low_stock": [
                LowStock(
                    item_id=r.item_id,
                    item_number=r.item_number,
                    name1=r.name1,
                    unit=r.unit,
                    available=r.available,
                    min_stock=r.min_stock,
                    missing=r.min_stock - r.available,
                )
                for r in rows[:10]
            ],
            "movements_today": today_count,
            "my_movements": recent,
        }
    return Dashboard(
        **stock,
        roles=sorted(user.role_names & ERP_ROLES),
        items_active=count(select(ErpItem.id).where(~passive_now)) if items else None,
        items_passive=count(select(ErpItem.id).where(passive_now)) if items else None,
        items_without_barcode=count(
            select(ErpItem.id).where(~passive_now, ErpItem.barcode.is_(None))
        )
        if items
        else None,
        partners=count(select(ErpPartner.id).where(ErpPartner.is_active.is_(True)))
        if "erp.partners.read" in perms
        else None,
        warehouses=[
            WarehouseRef(id=w.id, code=w.code, name=w.name, kind=w.kind)
            for w in db.execute(stmt).scalars()
        ],
    )
