"""Begleitpapiere zur Rechnung (0.3.0, Nr. 82): Tabelle ``erp_invoice_attachments``.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "erp_invoice_attachments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(length=200), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("scan_status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "content_type IN ('application/pdf', 'image/png', 'image/jpeg')",
            name=op.f("ck_erp_invoice_attachments_content_type"),
        ),
        sa.CheckConstraint("position >= 1", name=op.f("ck_erp_invoice_attachments_position")),
        sa.ForeignKeyConstraint(
            ["invoice_id"],
            ["erp_invoices.id"],
            name=op.f("fk_erp_invoice_attachments_invoice_id_erp_invoices"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_erp_invoice_attachments_created_by_users"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_erp_invoice_attachments")),
    )
    op.create_index(
        "ix_erp_invoice_attachments_invoice_id", "erp_invoice_attachments", ["invoice_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_erp_invoice_attachments_invoice_id", table_name="erp_invoice_attachments")
    op.drop_table("erp_invoice_attachments")
