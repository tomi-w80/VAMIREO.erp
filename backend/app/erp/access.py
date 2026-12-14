"""Zugriff in VAMIREO.erp: Modulzugang und Lagerbezug (AUTH-ERP-001, AUTH-ERP-003)."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import ErpUser, require_erp
from app.erp.models import ErpGroupUser, ErpGroupWarehouse, ErpUserWarehouse, ErpWarehouseGroup
from app.models import User
from app.permissions import has_permission

__all__ = ["ErpUser", "require_erp", "visible_warehouses"]


def visible_warehouses(db: Session, user: User) -> set[uuid.UUID] | None:
    """`None` = alle Lager; sonst direkt zugeordnete Lager plus die Lager aller aktiven
    Lagergruppen der Person (Nr. 42) – auch eine leere Menge."""
    if has_permission(db, user, "erp.warehouses.all"):
        return None
    direct = select(ErpUserWarehouse.warehouse_id).where(ErpUserWarehouse.user_id == user.id)
    via_groups = (
        select(ErpGroupWarehouse.warehouse_id)
        .join(ErpGroupUser, ErpGroupUser.group_id == ErpGroupWarehouse.group_id)
        .join(ErpWarehouseGroup, ErpWarehouseGroup.id == ErpGroupWarehouse.group_id)
        .where(ErpGroupUser.user_id == user.id, ErpWarehouseGroup.is_active.is_(True))
    )
    return set(db.execute(direct).scalars()) | set(db.execute(via_groups).scalars())


def may_see_warehouse(db: Session, user: User, warehouse_id: uuid.UUID) -> bool:
    allowed = visible_warehouses(db, user)
    return allowed is None or warehouse_id in allowed
