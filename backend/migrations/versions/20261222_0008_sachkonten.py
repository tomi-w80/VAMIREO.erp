"""Sachkonten und Arbeitsgruppe je Rückmeldung (0.8.0, Nr. 89).

- ``erp_gl_accounts``: Liste der Sachkonten (Gegenkonten) mit Kontonummer (Text, eindeutig),
  Bezeichnung und Aktivstatus. Gegenkonten, die schon an Verkaufspreisen stehen, werden als
  Sachkonten übernommen (Bezeichnung „Sachkonto <Nummer>“), damit die Preise gültig bleiben.
- ``erp_production_reports.work_group_id``: Arbeitsgruppe je Rückmeldung; vorhandene
  Rückmeldungen übernehmen die Arbeitsgruppe ihres Auftrags.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-22
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    accounts = op.create_table(
        "erp_gl_accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_erp_gl_accounts")),
        sa.UniqueConstraint("number", name=op.f("uq_erp_gl_accounts_number")),
    )
    bind = op.get_bind()
    used = bind.execute(
        sa.text(
            "SELECT DISTINCT contra_account FROM erp_item_prices "
            "WHERE contra_account IS NOT NULL AND contra_account <> ''"
        )
    ).scalars()
    now = datetime.now(UTC)
    rows = [
        {
            "id": uuid.uuid4(),
            "number": number,
            "name": f"Sachkonto {number}",
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
        for number in sorted(used)
    ]
    if rows:
        op.bulk_insert(accounts, rows)

    op.add_column("erp_production_reports", sa.Column("work_group_id", sa.Uuid()))
    op.create_foreign_key(
        op.f("fk_erp_production_reports_work_group_id_erp_work_groups"),
        "erp_production_reports",
        "erp_work_groups",
        ["work_group_id"],
        ["id"],
    )
    op.execute(
        "UPDATE erp_production_reports SET work_group_id = ("
        "SELECT o.work_group_id FROM erp_production_orders o "
        "WHERE o.id = erp_production_reports.order_id)"
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_erp_production_reports_work_group_id_erp_work_groups"),
        "erp_production_reports",
        type_="foreignkey",
    )
    op.drop_column("erp_production_reports", "work_group_id")
    op.drop_table("erp_gl_accounts")
