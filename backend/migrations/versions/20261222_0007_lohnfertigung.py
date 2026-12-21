"""Lohnfertigung: Auftrag ohne Stückliste, Kundenartikelnummern, Sammellieferschein (0.7.0, Nr. 88).

- ``erp_production_orders.bom_id``/``bom_version``: leer erlaubt (Fertigungsauftrag ohne
  Stückliste); beide gemeinsam gesetzt oder leer (Prüfregel ``bom_pair``).
- ``erp_item_customer_numbers``: Kundenartikelnummern (je Artikel und Kunde eine, beim Kunden
  eindeutig, Text).
- ``customer_item_number`` an Angebots-, Auftrags-, Lieferschein- und Rechnungspositionen.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


LINE_TABLES = (
    "erp_quote_lines",
    "erp_sales_order_lines",
    "erp_delivery_note_lines",
    "erp_invoice_lines",
)


def upgrade() -> None:
    op.create_table(
        "erp_item_customer_numbers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("partner_id", sa.Uuid(), nullable=False),
        sa.Column("customer_item_number", sa.String(length=60), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["erp_items.id"],
            name=op.f("fk_erp_item_customer_numbers_item_id_erp_items"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["partner_id"],
            ["erp_partners.id"],
            name=op.f("fk_erp_item_customer_numbers_partner_id_erp_partners"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_erp_item_customer_numbers")),
        sa.UniqueConstraint(
            "item_id", "partner_id", name=op.f("uq_erp_item_customer_numbers_item")
        ),
        sa.UniqueConstraint(
            "partner_id",
            "customer_item_number",
            name=op.f("uq_erp_item_customer_numbers_number"),
        ),
    )
    for table in LINE_TABLES:
        op.add_column(table, sa.Column("customer_item_number", sa.String(length=60)))
    with op.batch_alter_table("erp_production_orders") as batch:
        batch.alter_column("bom_id", existing_type=sa.Uuid(), nullable=True)
        batch.alter_column("bom_version", existing_type=sa.Integer(), nullable=True)
        batch.create_check_constraint(
            op.f("ck_erp_production_orders_bom_pair"),
            "(bom_id IS NULL) = (bom_version IS NULL)",
        )


def downgrade() -> None:
    without = op.get_bind().execute(
        sa.text("SELECT count(*) FROM erp_production_orders WHERE bom_id IS NULL")
    ).scalar()
    if without:
        raise RuntimeError(
            f"{without} Fertigungsaufträge ohne Stückliste vorhanden – Zurückstufen nicht möglich."
        )
    with op.batch_alter_table("erp_production_orders") as batch:
        batch.drop_constraint(op.f("ck_erp_production_orders_bom_pair"), type_="check")
        batch.alter_column("bom_version", existing_type=sa.Integer(), nullable=False)
        batch.alter_column("bom_id", existing_type=sa.Uuid(), nullable=False)
    for table in LINE_TABLES:
        op.drop_column(table, "customer_item_number")
    op.drop_table("erp_item_customer_numbers")
