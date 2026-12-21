"""Beistellung für die Lohnfertigung (0.6.0, Nr. 64).

- ``erp_items.item_type``: neue Artikelart ``supplied`` (Beistellung des Kunden).
- ``erp_items.owner_partner_id``: Kunde, dem die Beistellung gehört; Pflicht genau bei
  ``supplied`` (Prüfregel ``supplied_owner``).
- Buchungsgrund „Zugang Beistellung“ (Zugang), falls noch nicht vorhanden.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-21
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_TYPES = "'manufactured', 'semi_finished', 'purchased', 'consumable', 'service'"
REASON = "Zugang Beistellung"


def upgrade() -> None:
    op.add_column("erp_items", sa.Column("owner_partner_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_erp_items_owner_partner_id_erp_partners"),
        "erp_items",
        "erp_partners",
        ["owner_partner_id"],
        ["id"],
    )
    op.drop_constraint(op.f("ck_erp_items_item_type"), "erp_items", type_="check")
    op.create_check_constraint(
        op.f("ck_erp_items_item_type"),
        "erp_items",
        f"item_type IN ({OLD_TYPES}, 'supplied')",
    )
    op.create_check_constraint(
        op.f("ck_erp_items_supplied_owner"),
        "erp_items",
        "(item_type = 'supplied') = (owner_partner_id IS NOT NULL)",
    )
    reasons = sa.table(
        "erp_stock_reasons",
        sa.column("id", sa.Uuid()),
        sa.column("name", sa.String()),
        sa.column("direction", sa.String()),
        sa.column("is_active", sa.Boolean()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    bind = op.get_bind()
    exists = bind.execute(
        sa.select(reasons.c.id).where(sa.func.lower(reasons.c.name) == REASON.lower())
    ).first()
    if exists is None:
        bind.execute(
            reasons.insert().values(
                id=uuid.uuid4(),
                name=REASON,
                direction="in",
                is_active=True,
                created_at=sa.func.now(),
                updated_at=sa.func.now(),
            )
        )


def downgrade() -> None:
    op.execute("DELETE FROM erp_items WHERE item_type = 'supplied'")
    op.drop_constraint(op.f("ck_erp_items_supplied_owner"), "erp_items", type_="check")
    op.drop_constraint(op.f("ck_erp_items_item_type"), "erp_items", type_="check")
    op.create_check_constraint(
        op.f("ck_erp_items_item_type"), "erp_items", f"item_type IN ({OLD_TYPES})"
    )
    op.drop_constraint(
        op.f("fk_erp_items_owner_partner_id_erp_partners"), "erp_items", type_="foreignkey"
    )
    op.drop_column("erp_items", "owner_partner_id")
