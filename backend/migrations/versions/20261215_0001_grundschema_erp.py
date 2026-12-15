"""Grundschema von VAMIREO.erp: Stand von VAMIREO.erp in VAMIREO 0.37.5 plus Grundausstattung.

Das Schema steht in ``migrations/grundschema_erp_0_37_5.sql`` (pg_dump aus VAMIREO 0.37.5, nur
erp_* und die Kerntabellen), die Grunddaten in ``migrations/grunddaten_erp_0_37_5.sql``
(Einheiten, Steuersätze, Preisgruppen, Buchungsgründe, Chargenarten, Mustertext).

Neu gegenüber 0.37.5 – aus VAMIREO.doku übernommen:
- Zwei-Faktor-Anmeldung (Spalten an users und auth_sessions, TA-P02/P03),
- die allgemeine E-Mail-Warteschlange ``mail_jobs`` (TA §8),
- die Wiederholungssperre der Windows-Anmeldung ``kerberos_replay`` (TA-SSO22),
- die Rechte je Rolle nur für die ERP-Rollen; „Fachbereiche pflegen“ bei der
  ERP-Administration.

Revision ID: 0001
Revises:
Create Date: 2026-12-15
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

HERE = Path(__file__).resolve().parents[1]
SCHEMA = HERE / "grundschema_erp_0_37_5.sql"
DATA = HERE / "grunddaten_erp_0_37_5.sql"

#: Rechte je Rolle beim Start – muss app.permissions.default_grants() entsprechen
DEFAULTS = {
    'departments.manage': ('erp_admin',),
    'erp.assignments.manage': ('erp_admin',),
    'erp.batches.block': ('erp_lead', 'erp_storekeeper'),
    'erp.batches.create': ('erp_lead', 'erp_storekeeper'),
    'erp.batches.edit': ('erp_lead', 'erp_storekeeper'),
    'erp.batches.read': ('erp_admin', 'erp_auditor', 'erp_lead', 'erp_sales', 'erp_storekeeper'),
    'erp.batches.release': ('erp_lead', 'erp_storekeeper'),
    'erp.bom.approve': ('erp_lead',),
    'erp.bom.edit': ('erp_admin', 'erp_lead'),
    'erp.bom.read': ('erp_admin', 'erp_auditor', 'erp_lead', 'erp_sales', 'erp_storekeeper'),
    'erp.catalogs.manage': ('erp_admin', 'erp_lead'),
    'erp.company.manage': ('erp_admin',),
    'erp.delivery.cancel': ('erp_lead', 'erp_sales'),
    'erp.delivery.edit': ('erp_sales',),
    'erp.delivery.post': ('erp_lead', 'erp_sales', 'erp_storekeeper'),
    'erp.delivery.read': ('erp_admin', 'erp_auditor', 'erp_lead', 'erp_sales', 'erp_storekeeper'),
    'erp.invoices.cancel': ('erp_sales',),
    'erp.invoices.edit': ('erp_sales',),
    'erp.invoices.read': ('erp_admin', 'erp_auditor', 'erp_lead', 'erp_sales'),
    'erp.items.csv': ('erp_admin', 'erp_lead'),
    'erp.items.edit': ('erp_admin', 'erp_lead'),
    'erp.items.read': ('erp_admin', 'erp_auditor', 'erp_lead', 'erp_sales', 'erp_storekeeper'),
    'erp.partners.edit': ('erp_admin', 'erp_lead', 'erp_sales'),
    'erp.partners.read': ('erp_admin', 'erp_auditor', 'erp_lead', 'erp_sales'),
    'erp.prices.edit': ('erp_admin', 'erp_lead', 'erp_sales'),
    'erp.prices.read': ('erp_admin', 'erp_lead', 'erp_sales'),
    'erp.production.manage': ('erp_lead',),
    'erp.production.read': ('erp_admin', 'erp_auditor', 'erp_lead', 'erp_sales', 'erp_storekeeper'),
    'erp.production.report': ('erp_lead', 'erp_storekeeper'),
    'erp.purchase.approve': ('erp_lead',),
    'erp.purchase.conditions': ('erp_admin', 'erp_lead'),
    'erp.purchase.read': ('erp_admin', 'erp_auditor', 'erp_lead', 'erp_sales', 'erp_storekeeper'),
    'erp.purchase.receive': ('erp_lead', 'erp_storekeeper'),
    'erp.purchase.send': ('erp_lead',),
    'erp.returns.check': ('erp_admin', 'erp_lead'),
    'erp.returns.create': ('erp_lead', 'erp_sales', 'erp_storekeeper'),
    'erp.returns.read': ('erp_admin', 'erp_auditor', 'erp_lead', 'erp_sales', 'erp_storekeeper'),
    'erp.sales.orders': ('erp_sales',),
    'erp.sales.quotes': ('erp_sales',),
    'erp.sales.read': ('erp_admin', 'erp_auditor', 'erp_lead', 'erp_sales'),
    'erp.sales.texts': ('erp_admin', 'erp_sales'),
    'erp.stock.backdate': ('erp_lead', 'erp_storekeeper'),
    'erp.stock.check': ('erp_admin',),
    'erp.stock.correct': ('erp_lead',),
    'erp.stock.post': ('erp_lead', 'erp_storekeeper'),
    'erp.stock.read': ('erp_admin', 'erp_auditor', 'erp_lead', 'erp_sales', 'erp_storekeeper'),
    'erp.stock.reverse': ('erp_lead',),
    'erp.warehouses.all': ('erp_admin', 'erp_auditor', 'erp_lead'),
    'erp.warehouses.manage': ('erp_admin',),
    'erp.warehouses.tax': ('erp_admin',),
    'erp.workgroups.manage': ('erp_admin',),
}

#: in umgekehrter Reihenfolge der Abhängigkeiten
TABLES = (
    "mail_jobs",
    "kerberos_replay",
    "users",
    "user_roles",
    "role_permissions",
    "erp_work_groups",
    "erp_warehouses",
    "erp_warehouse_groups",
    "erp_user_warehouses",
    "erp_units",
    "erp_text_templates",
    "erp_tax_rates",
    "erp_stock_reasons",
    "erp_stock_movements",
    "erp_stock_movement_lines",
    "erp_stock_balances",
    "erp_sites",
    "erp_sales_orders",
    "erp_sales_order_revisions",
    "erp_sales_order_lines",
    "erp_sales_order_line_closures",
    "erp_sales_document_mails",
    "erp_returns",
    "erp_return_lines",
    "erp_return_checks",
    "erp_receipt_documents",
    "erp_quotes",
    "erp_quote_lines",
    "erp_purchase_proposals",
    "erp_purchase_orders",
    "erp_purchase_order_lines",
    "erp_purchase_order_events",
    "erp_production_reservations",
    "erp_production_reports",
    "erp_production_proposals",
    "erp_production_orders",
    "erp_production_components",
    "erp_price_groups",
    "erp_partners",
    "erp_partner_terms",
    "erp_partner_contacts",
    "erp_partner_addresses",
    "erp_number_ranges",
    "erp_machines",
    "erp_items",
    "erp_item_suppliers",
    "erp_item_prices",
    "erp_item_groups",
    "erp_invoices",
    "erp_invoice_lines",
    "erp_invoice_documents",
    "erp_invoice_deliveries",
    "erp_group_warehouses",
    "erp_group_users",
    "erp_goods_receipts",
    "erp_goods_receipt_lines",
    "erp_forms",
    "erp_form_versions",
    "erp_form_users",
    "erp_form_groups",
    "erp_delivery_notes",
    "erp_delivery_note_picks",
    "erp_delivery_note_lines",
    "erp_boms",
    "erp_bom_lines",
    "erp_bins",
    "erp_batches",
    "erp_batch_types",
    "erp_batch_links",
    "erp_batch_events",
    "erp_batch_counters",
    "departments",
    "auth_sessions",
    "audit_events",
    "app_settings",
)
FUNCTIONS = ("audit_events_append_only", "erp_journal_append_only")


def upgrade() -> None:
    op.execute(SCHEMA.read_text(encoding="utf-8"))
    # Zwei-Faktor-Anmeldung (TA-P02, TA-P03)
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("mfa_secret_enc", sa.LargeBinary(), nullable=True))
        batch.add_column(sa.Column("mfa_pending_secret_enc", sa.LargeBinary(), nullable=True))
        batch.add_column(sa.Column("mfa_enabled_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("mfa_last_step", sa.BigInteger(), nullable=True))
        batch.add_column(sa.Column("mfa_recovery_hashes", sa.JSON(), nullable=True))
    with op.batch_alter_table("auth_sessions") as batch:
        batch.add_column(
            sa.Column("mfa_passed", sa.Boolean(), nullable=False, server_default=sa.false())
        )
    # Allgemeine E-Mail-Warteschlange (TA §8)
    op.create_table('mail_jobs',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('recipient_id', sa.Uuid(), nullable=False),
    sa.Column('meta', sa.JSON(), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('reason', sa.String(length=30), nullable=True),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('next_attempt_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('claimed_until', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_error_category', sa.String(length=30), nullable=True),
    sa.Column('last_error_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('dedupe_key', sa.String(length=160), nullable=False),
    sa.CheckConstraint("kind IN ('version_notice')", name=op.f('ck_mail_jobs_kind')),
    sa.CheckConstraint("status IN ('pending', 'sending', 'sent', 'suppressed', 'skipped', 'failed', 'review', 'discarded')", name=op.f('ck_mail_jobs_status')),
    sa.ForeignKeyConstraint(['recipient_id'], ['users.id'], name=op.f('fk_mail_jobs_recipient_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_mail_jobs')),
    sa.UniqueConstraint('dedupe_key', name=op.f('uq_mail_jobs_dedupe_key'))
    )
    op.create_index('ix_mail_jobs_due', 'mail_jobs', ['status', 'next_attempt_at'], unique=False)
    # Wiederholungssperre der Windows-Anmeldung (TA-SSO22)
    op.create_table(
        "kerberos_replay",
        sa.Column("token_hash", sa.String(length=64), primary_key=True),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_kerberos_replay_seen_at", "kerberos_replay", ["seen_at"])
    op.execute(DATA.read_text(encoding="utf-8"))
    now = datetime.now(UTC)
    grants = sa.table(
        "role_permissions",
        sa.column("role", sa.String),
        sa.column("permission", sa.String),
        sa.column("granted_at", sa.DateTime(timezone=True)),
    )
    op.bulk_insert(
        grants,
        [{"role": r, "permission": k, "granted_at": now} for k, roles in DEFAULTS.items() for r in roles],
    )


def downgrade() -> None:
    for table in TABLES:
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
    for function in FUNCTIONS:
        op.execute(f"DROP FUNCTION IF EXISTS {function}()")
