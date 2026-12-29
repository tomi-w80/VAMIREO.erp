"""Produktfotos zum Artikel (1.1.0, Nr. 90): Tabelle ``erp_item_photos``.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "erp_item_photos",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(length=200), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("thumb", sa.LargeBinary(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("scan_status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "content_type IN ('image/png', 'image/jpeg')",
            name=op.f("ck_erp_item_photos_content_type"),
        ),
        sa.CheckConstraint("position >= 1", name=op.f("ck_erp_item_photos_position")),
        sa.ForeignKeyConstraint(
            ["item_id"], ["erp_items.id"], name=op.f("fk_erp_item_photos_item_id_erp_items")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_erp_item_photos_created_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_erp_item_photos")),
    )
    op.create_index("ix_erp_item_photos_item_id", "erp_item_photos", ["item_id"])


def downgrade() -> None:
    op.drop_index("ix_erp_item_photos_item_id", table_name="erp_item_photos")
    op.drop_table("erp_item_photos")
