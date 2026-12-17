"""E-Mail-Texte für Belege und DATEV-Export an die Fibu (0.5.0, Nr. 86).

- ``erp_partners.debtor_account`` (Debitorenkonto, Text) und ``erp_tax_rates.datev_bu_key``.
- Tabelle ``erp_fibu_exports`` (Exportläufe mit Datei und Prüfsumme) und
  ``erp_invoices.fibu_export_id``.
- Rechte „Fibu-Exporte ansehen“ und „An die Fibu exportieren“ mit ihren Standardrollen.

Die E-Mail-Texte werden als Einstellungen gespeichert und brauchen keine Tabelle.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-17
"""

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

#: Neue Rechte mit ihren Standardrollen – muss app.permissions.default_grants() entsprechen
NEW_GRANTS = {
    "erp.fibu.read": ("erp_admin", "erp_auditor", "erp_lead"),
    "erp.fibu.export": ("erp_admin", "erp_lead"),
}


def upgrade() -> None:
    op.add_column("erp_partners", sa.Column("debtor_account", sa.String(length=20), nullable=True))
    op.add_column("erp_tax_rates", sa.Column("datev_bu_key", sa.String(length=4), nullable=True))
    op.create_table(
        "erp_fibu_exports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.String(length=20), nullable=False),
        sa.Column("date_from", sa.Date(), nullable=False),
        sa.Column("date_to", sa.Date(), nullable=False),
        sa.Column("invoice_count", sa.Integer(), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("balance", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column("filename", sa.String(length=100), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint("date_from <= date_to", name=op.f("ck_erp_fibu_exports_period")),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_erp_fibu_exports_created_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_erp_fibu_exports")),
        sa.UniqueConstraint("number", name=op.f("uq_erp_fibu_exports_number")),
    )
    op.add_column("erp_invoices", sa.Column("fibu_export_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_erp_invoices_fibu_export_id_erp_fibu_exports"),
        "erp_invoices",
        "erp_fibu_exports",
        ["fibu_export_id"],
        ["id"],
    )
    op.create_index(
        op.f("ix_erp_invoices_fibu_export_id"), "erp_invoices", ["fibu_export_id"], unique=False
    )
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
        "DELETE FROM role_permissions WHERE permission IN ('erp.fibu.read', 'erp.fibu.export')"
    )
    op.drop_index(op.f("ix_erp_invoices_fibu_export_id"), table_name="erp_invoices")
    op.drop_constraint(
        op.f("fk_erp_invoices_fibu_export_id_erp_fibu_exports"), "erp_invoices", type_="foreignkey"
    )
    op.drop_column("erp_invoices", "fibu_export_id")
    op.drop_table("erp_fibu_exports")
    op.drop_column("erp_tax_rates", "datev_bu_key")
    op.drop_column("erp_partners", "debtor_account")
