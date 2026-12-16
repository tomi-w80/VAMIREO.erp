"""Inventur (0.4.0, Nr. 85; INV-001 … INV-010).

- Tabellen ``erp_inventories``, ``erp_inventory_warehouses``, ``erp_inventory_item_groups``
  und ``erp_inventory_lines``.
- Buchungsart ``inventory`` (Inventurdifferenz) im Journal.
- Rechte „Inventur durchführen“ und „Inventur freigeben“ mit ihren Standardrollen.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-16
"""

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

#: Neue Rechte mit ihren Standardrollen – muss app.permissions.default_grants() entsprechen
NEW_GRANTS = {
    "erp.inventory.count": ("erp_admin", "erp_lead", "erp_storekeeper"),
    "erp.inventory.release": ("erp_admin", "erp_lead"),
}
TYPES_OLD = (
    "'initial', 'receipt', 'issue', 'transfer', 'correction', "
    "'reversal', 'production', 'delivery', 'return'"
)
TYPES_NEW = TYPES_OLD + ", 'inventory'"


def _movement_types(types: str) -> None:
    name = "ck_erp_stock_movements_movement_type"
    op.execute(f"ALTER TABLE erp_stock_movements DROP CONSTRAINT {name}")
    op.execute(
        f"ALTER TABLE erp_stock_movements ADD CONSTRAINT {name} CHECK (movement_type IN ({types}))"
    )


def upgrade() -> None:
    op.create_table(
        "erp_inventories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.String(length=20), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("count_date", sa.Date(), nullable=False),
        sa.Column("responsible", sa.String(length=200), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("threshold_percent", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_by", sa.Uuid(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("submitted_by", sa.Uuid(), nullable=True),
        sa.Column("booked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("booked_by", sa.Uuid(), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_by", sa.Uuid(), nullable=True),
        sa.Column("movement_id", sa.Uuid(), nullable=True),
        sa.Column("report_pdf", sa.LargeBinary(), nullable=True),
        sa.Column("report_sha256", sa.String(length=64), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "kind IN ('full', 'partial', 'initial')", name=op.f("ck_erp_inventories_kind")
        ),
        sa.CheckConstraint(
            "status IN ('prepared', 'counting', 'review', 'booked', 'cancelled')",
            name=op.f("ck_erp_inventories_status"),
        ),
        sa.CheckConstraint(
            "threshold_percent IS NULL OR (threshold_percent >= 0 AND threshold_percent <= 100)",
            name=op.f("ck_erp_inventories_threshold_percent"),
        ),
        sa.ForeignKeyConstraint(
            ["booked_by"], ["users.id"], name=op.f("fk_erp_inventories_booked_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["cancelled_by"], ["users.id"], name=op.f("fk_erp_inventories_cancelled_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_erp_inventories_created_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["movement_id"],
            ["erp_stock_movements.id"],
            name=op.f("fk_erp_inventories_movement_id_erp_stock_movements"),
        ),
        sa.ForeignKeyConstraint(
            ["started_by"], ["users.id"], name=op.f("fk_erp_inventories_started_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by"], ["users.id"], name=op.f("fk_erp_inventories_submitted_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"], ["users.id"], name=op.f("fk_erp_inventories_updated_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_erp_inventories")),
        sa.UniqueConstraint("number", name=op.f("uq_erp_inventories_number")),
    )
    op.create_index("ix_erp_inventories_status", "erp_inventories", ["status"], unique=False)
    op.create_table(
        "erp_inventory_item_groups",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("inventory_id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["erp_item_groups.id"],
            name=op.f("fk_erp_inventory_item_groups_group_id_erp_item_groups"),
        ),
        sa.ForeignKeyConstraint(
            ["inventory_id"],
            ["erp_inventories.id"],
            name=op.f("fk_erp_inventory_item_groups_inventory_id_erp_inventories"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_erp_inventory_item_groups")),
        sa.UniqueConstraint("inventory_id", "group_id", name="uq_erp_inventory_item_groups"),
    )
    op.create_index(
        op.f("ix_erp_inventory_item_groups_inventory_id"),
        "erp_inventory_item_groups",
        ["inventory_id"],
        unique=False,
    )
    op.create_table(
        "erp_inventory_warehouses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("inventory_id", sa.Uuid(), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["inventory_id"],
            ["erp_inventories.id"],
            name=op.f("fk_erp_inventory_warehouses_inventory_id_erp_inventories"),
        ),
        sa.ForeignKeyConstraint(
            ["warehouse_id"],
            ["erp_warehouses.id"],
            name=op.f("fk_erp_inventory_warehouses_warehouse_id_erp_warehouses"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_erp_inventory_warehouses")),
        sa.UniqueConstraint("inventory_id", "warehouse_id", name="uq_erp_inventory_warehouses"),
    )
    op.create_index(
        op.f("ix_erp_inventory_warehouses_inventory_id"),
        "erp_inventory_warehouses",
        ["inventory_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_erp_inventory_warehouses_warehouse_id"),
        "erp_inventory_warehouses",
        ["warehouse_id"],
        unique=False,
    )
    op.create_table(
        "erp_inventory_lines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("inventory_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(), nullable=False),
        sa.Column("bin_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=True),
        sa.Column("book_qty", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("counted_qty", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("counted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("counted_by", sa.Uuid(), nullable=True),
        sa.Column("comment", sa.String(length=500), nullable=True),
        sa.Column("recount", sa.Boolean(), nullable=False),
        sa.Column("is_found", sa.Boolean(), nullable=False),
        sa.Column("unit_value", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "counted_qty IS NULL OR counted_qty >= 0",
            name=op.f("ck_erp_inventory_lines_counted_qty"),
        ),
        sa.CheckConstraint("position >= 1", name=op.f("ck_erp_inventory_lines_position")),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["erp_batches.id"],
            name=op.f("fk_erp_inventory_lines_batch_id_erp_batches"),
        ),
        sa.ForeignKeyConstraint(
            ["bin_id"], ["erp_bins.id"], name=op.f("fk_erp_inventory_lines_bin_id_erp_bins")
        ),
        sa.ForeignKeyConstraint(
            ["counted_by"], ["users.id"], name=op.f("fk_erp_inventory_lines_counted_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["inventory_id"],
            ["erp_inventories.id"],
            name=op.f("fk_erp_inventory_lines_inventory_id_erp_inventories"),
        ),
        sa.ForeignKeyConstraint(
            ["item_id"], ["erp_items.id"], name=op.f("fk_erp_inventory_lines_item_id_erp_items")
        ),
        sa.ForeignKeyConstraint(
            ["warehouse_id"],
            ["erp_warehouses.id"],
            name=op.f("fk_erp_inventory_lines_warehouse_id_erp_warehouses"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_erp_inventory_lines")),
        sa.UniqueConstraint("inventory_id", "position", name="uq_erp_inventory_lines_position"),
    )
    op.create_index(
        op.f("ix_erp_inventory_lines_inventory_id"),
        "erp_inventory_lines",
        ["inventory_id"],
        unique=False,
    )
    op.create_index(
        "ix_erp_inventory_lines_place",
        "erp_inventory_lines",
        ["inventory_id", "item_id", "bin_id", "batch_id"],
        unique=False,
    )
    _movement_types(TYPES_NEW)
    grants = sa.table(
        "role_permissions",
        sa.column("role", sa.String),
        sa.column("permission", sa.String),
        sa.column("granted_at", sa.DateTime(timezone=True)),
    )
    now = datetime.now(UTC)
    op.bulk_insert(
        grants,
        [
            {"role": r, "permission": k, "granted_at": now}
            for k, roles in NEW_GRANTS.items()
            for r in roles
        ],
    )


def downgrade() -> None:
    op.execute(
        "DELETE FROM role_permissions WHERE permission IN "
        "('erp.inventory.count', 'erp.inventory.release')"
    )
    _movement_types(TYPES_OLD)
    op.drop_index("ix_erp_inventory_lines_place", table_name="erp_inventory_lines")
    op.drop_index(op.f("ix_erp_inventory_lines_inventory_id"), table_name="erp_inventory_lines")
    op.drop_table("erp_inventory_lines")
    op.drop_index(
        op.f("ix_erp_inventory_warehouses_warehouse_id"), table_name="erp_inventory_warehouses"
    )
    op.drop_index(
        op.f("ix_erp_inventory_warehouses_inventory_id"), table_name="erp_inventory_warehouses"
    )
    op.drop_table("erp_inventory_warehouses")
    op.drop_index(
        op.f("ix_erp_inventory_item_groups_inventory_id"), table_name="erp_inventory_item_groups"
    )
    op.drop_table("erp_inventory_item_groups")
    op.drop_index("ix_erp_inventories_status", table_name="erp_inventories")
    op.drop_table("erp_inventories")
