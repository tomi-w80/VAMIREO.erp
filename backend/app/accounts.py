"""Zuordnungen eines Benutzers auf andere übertragen („wie Benutzer X einrichten“, Nr. 46).

Kopiert wird nur, was der handelnden Person selbst zusteht, und immer ergänzend – vorhandene
Rollen und Zuordnungen bleiben unverändert. Sys-Rollen (System-, Verzeichnisadministration)
und die ERP-Administration werden nie kopiert, nur einzeln vergeben.
"""

import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.erp.models import ErpGroupUser, ErpUserWarehouse
from app.models import SYS_ROLES, Role, User, UserRole
from app.permissions import has_permission

#: Rollen, die nie per Kopie vergeben werden
NOT_COPIED = SYS_ROLES | {Role.ERP_ADMIN.value}
PARTS = ("roles", "erp")


@dataclass
class CopyResult:
    user_id: uuid.UUID
    roles: list[str] = field(default_factory=list)
    erp_groups: list[uuid.UUID] = field(default_factory=list)
    erp_warehouses: list[uuid.UUID] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.roles) + len(self.erp_groups) + len(self.erp_warehouses)


def allowed_parts(db: Session, actor: User) -> dict[str, bool]:
    """Welche Teile die handelnde Person übertragen darf (AUTH-009: getrennte Zuständigkeiten)."""
    return {
        "roles": Role.SYSTEM_ADMIN.value in actor.role_names,
        "erp": has_permission(db, actor, "erp.assignments.manage"),
    }


def copy_assignments(
    db: Session,
    actor: User,
    source: User,
    target: User,
    parts: set[str],
    *,
    apply: bool,
) -> CopyResult:
    """Ermittelt (und mit `apply` legt an), was das Ziel zusätzlich bekommt."""
    result = CopyResult(target.id)
    if "roles" in parts and not target.assigned_role_names & SYS_ROLES:
        # Kein fachliches Recht an Administrationskonten (TA-A04)
        result.roles = sorted((source.role_names - NOT_COPIED) - target.role_names)
        if apply and result.roles:
            target.roles = list(target.roles) + [
                UserRole(role=r, granted_by=actor.id) for r in result.roles
            ]
    if "erp" in parts:

        def ids(column, user_id):  # noqa: ANN001, ANN202
            model = column.class_
            return set(db.execute(select(column).where(model.user_id == user_id)).scalars())

        result.erp_groups = sorted(
            ids(ErpGroupUser.group_id, source.id) - ids(ErpGroupUser.group_id, target.id), key=str
        )
        result.erp_warehouses = sorted(
            ids(ErpUserWarehouse.warehouse_id, source.id)
            - ids(ErpUserWarehouse.warehouse_id, target.id),
            key=str,
        )
        if apply:
            db.add_all(
                ErpGroupUser(group_id=g, user_id=target.id, created_by=actor.id)
                for g in result.erp_groups
            )
            db.add_all(
                ErpUserWarehouse(warehouse_id=w, user_id=target.id, created_by=actor.id)
                for w in result.erp_warehouses
            )
    return result


# ------------------------------------------------------------ Konto löschen (Nr. 47)

#: Zuordnungen des Kontos selbst – werden beim Löschen mit entfernt
OWN_ROWS = {
    "mail_jobs": "recipient_id",
    "auth_sessions": "user_id",
    "user_roles": "user_id",
    "erp_group_users": "user_id",
    "erp_user_warehouses": "user_id",
}
#: Lesbare Gründe, warum ein Konto nicht gelöscht werden kann
WORK_LABELS = {
    "erp_stock_movements": "Lagerbuchungen",
    "erp_items": "Artikel",
    "erp_item_prices": "Preise",
    "erp_boms": "Stücklisten",
    "erp_item_suppliers": "Lieferantenzuordnungen",
    "erp_purchase_proposals": "Bestellvorschläge",
    "erp_purchase_orders": "Bestellungen",
    "erp_purchase_order_events": "Bestellausgaben",
    "erp_goods_receipts": "Wareneingänge",
    "erp_receipt_documents": "Belege zum Wareneingang",
    "erp_quotes": "Angebote",
    "erp_sales_orders": "Kundenaufträge",
    "erp_sales_order_revisions": "Auftragsbestätigungen",
    "erp_sales_order_line_closures": "gestrichene Restmengen",
    "erp_delivery_notes": "Lieferscheine",
    "role_permissions": "Rechtevergabe",
    "user_roles": "an andere vergebene Rollen",
    "erp_group_users": "für andere angelegte Zuordnungen",
    "erp_group_warehouses": "für andere angelegte Zuordnungen",
    "erp_user_warehouses": "für andere angelegte Zuordnungen",
    "app_settings": "Einstellungen der Organisation",
}


def _user_references():  # noqa: ANN202
    """Alle Spalten, die per Fremdschlüssel auf users.id zeigen (auch künftige Tabellen)."""
    from app.db.base import Base

    for table in Base.metadata.sorted_tables:
        for column in table.columns:
            if any(fk.column.table.name == "users" for fk in column.foreign_keys):
                yield table, column


def deletion_blockers(db: Session, user: User) -> dict[str, int]:
    """Was das Konto im Betrieb hinterlassen hat. Leer = darf gelöscht werden.

    Nicht blockierend: die eigenen Rollen, ERP-Gruppen- und Lagerzuordnungen, Mail-Aufträge und
    Sitzungen; das Prüfprotokoll bleibt ohnehin erhalten.
    """
    from sqlalchemy import func

    found: dict[str, int] = {}
    for table, column in _user_references():
        if table.name == "users":
            continue
        own = OWN_ROWS.get(table.name)
        if own == column.name:
            continue  # die eigene Zuordnung selbst
        stmt = select(func.count()).select_from(table).where(column == user.id)
        if own:
            stmt = stmt.where(table.c[own] != user.id)
        count = db.execute(stmt).scalar_one()
        if count:
            label = WORK_LABELS.get(table.name, table.name)
            found[label] = found.get(label, 0) + count
    return found


def delete_user(db: Session, user: User) -> None:
    """Löscht Konto und eigene Zuordnungen. Vorher `deletion_blockers` prüfen."""
    from sqlalchemy import delete as sql_delete

    for table, column in _user_references():
        # Rollen entfernt die ORM-Kaskade (Beziehung User.roles)
        if OWN_ROWS.get(table.name) == column.name and table.name != "user_roles":
            db.execute(sql_delete(table).where(column == user.id))
    db.flush()
    db.delete(user)
