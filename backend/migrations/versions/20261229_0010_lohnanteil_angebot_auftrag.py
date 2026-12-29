"""Hinweis Lohnanteil auch auf Angebot und Auftragsbestätigung (1.1.0, Nr. 91).

Angebot und Auftrag erhalten wie die Rechnung die Textvorlage „Hinweis Lohnanteil“, die Summe
Lohnanteil netto und den festgeschriebenen Hinweistext. Bestehende Entwürfe bekommen die
Standardvorlage; ausgegebene Angebote und bestätigte Aufträge bleiben ohne Hinweis, wie gedruckt.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("erp_quotes", "erp_sales_orders")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(table, sa.Column("labor_template_id", sa.Uuid(), nullable=True))
        op.add_column(
            table,
            sa.Column(
                "labor_total", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")
            ),
        )
        op.add_column(table, sa.Column("labor_text", sa.Text(), nullable=True))
        op.create_foreign_key(
            op.f(f"fk_{table}_labor_template_id_erp_text_templates"),
            table,
            "erp_text_templates",
            ["labor_template_id"],
            ["id"],
        )
        op.execute(
            f"UPDATE {table} SET labor_template_id = ("  # noqa: S608 – feste Tabellennamen
            "SELECT t.id FROM erp_text_templates t "
            "WHERE t.kind = 'labor' AND t.is_default AND t.is_active) "
            "WHERE status = 'draft'"
        )


def downgrade() -> None:
    for table in TABLES:
        op.drop_constraint(
            op.f(f"fk_{table}_labor_template_id_erp_text_templates"), table, type_="foreignkey"
        )
        op.drop_column(table, "labor_text")
        op.drop_column(table, "labor_total")
        op.drop_column(table, "labor_template_id")
