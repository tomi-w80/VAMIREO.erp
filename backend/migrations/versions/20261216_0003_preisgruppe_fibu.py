"""Standard-Preisgruppe, Gegenkonto und Kostenstelle (0.3.2, Nr. 84).

- ``erp_price_groups.is_default``: Preise dieser Verkaufsgruppe gelten für Kunden ohne eigene
  Preisgruppe. Vorbelegt ist die Gruppe „Kundenpreis“ aus den Grunddaten, falls vorhanden.
- ``erp_item_prices`` und ``erp_invoice_lines``: ``contra_account`` und ``cost_center`` (Text).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FIBU_TABLES = ("erp_item_prices", "erp_invoice_lines")


def upgrade() -> None:
    op.add_column(
        "erp_price_groups",
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute(
        "UPDATE erp_price_groups SET is_default = TRUE "
        "WHERE name = 'Kundenpreis' AND kind = 'sale' AND is_active"
    )
    for table in FIBU_TABLES:
        op.add_column(table, sa.Column("contra_account", sa.String(length=20), nullable=True))
        op.add_column(table, sa.Column("cost_center", sa.String(length=20), nullable=True))


def downgrade() -> None:
    for table in FIBU_TABLES:
        op.drop_column(table, "cost_center")
        op.drop_column(table, "contra_account")
    op.drop_column("erp_price_groups", "is_default")
