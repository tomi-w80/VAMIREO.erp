"""Schemavergleich mit der Quelle VAMIREO 0.37.5.

``fixtures/schema_erp_0_37_5.json`` enthält Name, Datentyp, Länge und Nullbarkeit aller Spalten
der übernommenen Tabellen, ausgelesen aus einer Datenbank mit allen Migrationen von 0.37.5 (nur
``erp_*`` und die Kerntabellen). Zulässige Abweichungen sind nur die Warteschlange ``mail_jobs``
(TA §8), die Wiederholungssperre der Windows-Anmeldung ``kerberos_replay`` (TA-SSO22) und die
Spalten der Zwei-Faktor-Anmeldung (TA-P02) – alle aus VAMIREO.doku übernommen –, die Begleitpapiere
(Nr. 82) sowie Standard-Preisgruppe, Gegenkonto und Kostenstelle (Nr. 84),
die Inventur (Nr. 85) und der DATEV-Export (Nr. 86).
"""

import json
from pathlib import Path

import pytest
from sqlalchemy import inspect, text

from app.db.base import Base
from tests.conftest import IS_POSTGRES

SOURCE = json.loads(
    (Path(__file__).parent / "fixtures" / "schema_erp_0_37_5.json").read_text("utf-8")
)
TABLES = SOURCE["tabellen"]
#: Tabellen, die es in der Quelle nicht gab – mit der Anforderung, die sie verlangt
NEW_TABLES = {
    "mail_jobs": "TA §8",
    "kerberos_replay": "TA-SSO22",
    "erp_invoice_attachments": "Nr. 82",
    "erp_inventories": "Nr. 85",
    "erp_inventory_warehouses": "Nr. 85",
    "erp_inventory_item_groups": "Nr. 85",
    "erp_inventory_lines": "Nr. 85",
    "erp_fibu_exports": "Nr. 86",
    "erp_item_customer_numbers": "Nr. 88",
    "erp_gl_accounts": "Nr. 89",
    "erp_item_photos": "Nr. 90",
}
#: Spalten, die es in der Quelle nicht gab: (Tabelle, Spalte) → (Datentyp, Länge, nullbar, Anf.)
NEW_COLUMNS = {
    ("users", "mfa_secret_enc"): ("bytea", None, "YES", "TA-P02"),
    ("users", "mfa_pending_secret_enc"): ("bytea", None, "YES", "TA-P02"),
    ("users", "mfa_enabled_at"): ("timestamp with time zone", None, "YES", "TA-P02"),
    ("users", "mfa_last_step"): ("bigint", None, "YES", "TA-P02"),
    ("users", "mfa_recovery_hashes"): ("json", None, "YES", "TA-P02"),
    ("auth_sessions", "mfa_passed"): ("boolean", None, "NO", "TA-P02"),
    ("erp_price_groups", "is_default"): ("boolean", None, "NO", "Nr. 84"),
    ("erp_item_prices", "contra_account"): ("character varying", 20, "YES", "Nr. 84"),
    ("erp_item_prices", "cost_center"): ("character varying", 20, "YES", "Nr. 84"),
    ("erp_invoice_lines", "contra_account"): ("character varying", 20, "YES", "Nr. 84"),
    ("erp_invoice_lines", "cost_center"): ("character varying", 20, "YES", "Nr. 84"),
    ("erp_partners", "debtor_account"): ("character varying", 20, "YES", "Nr. 86"),
    ("erp_tax_rates", "datev_bu_key"): ("character varying", 4, "YES", "Nr. 86"),
    ("erp_invoices", "fibu_export_id"): ("uuid", None, "YES", "Nr. 86"),
    ("erp_items", "owner_partner_id"): ("uuid", None, "YES", "Nr. 64"),
    ("erp_quote_lines", "customer_item_number"): ("character varying", 60, "YES", "Nr. 88"),
    ("erp_sales_order_lines", "customer_item_number"): ("character varying", 60, "YES", "Nr. 88"),
    ("erp_delivery_note_lines", "customer_item_number"): (
        "character varying",
        60,
        "YES",
        "Nr. 88",
    ),
    ("erp_invoice_lines", "customer_item_number"): ("character varying", 60, "YES", "Nr. 88"),
    ("erp_delivery_notes", "collective"): ("boolean", None, "NO", "Nr. 88"),
    ("erp_delivery_note_lines", "sales_order_id"): ("uuid", None, "YES", "Nr. 88"),
    # Arbeitsgruppe je Rückmeldung (0.8.0)
    ("erp_production_reports", "work_group_id"): ("uuid", None, "YES", "Nr. 89"),
    # Hinweis Lohnanteil auf Angebot und Auftrag (1.1.0)
    ("erp_quotes", "labor_template_id"): ("uuid", None, "YES", "Nr. 91"),
    ("erp_quotes", "labor_total"): ("numeric", None, "NO", "Nr. 91"),
    ("erp_quotes", "labor_text"): ("text", None, "YES", "Nr. 91"),
    ("erp_sales_orders", "labor_template_id"): ("uuid", None, "YES", "Nr. 91"),
    ("erp_sales_orders", "labor_total"): ("numeric", None, "NO", "Nr. 91"),
    ("erp_sales_orders", "labor_text"): ("text", None, "YES", "Nr. 91"),
}
#: Spalten der Quelle, die sich geändert haben: (Tabelle, Spalte) → (Typ, Länge, nullbar, Anf.)
CHANGED_COLUMNS = {
    # Fertigungsauftrag ohne Stückliste (0.7.0)
    ("erp_production_orders", "bom_id"): ("uuid", None, "YES", "Nr. 88"),
    ("erp_production_orders", "bom_version"): ("integer", None, "YES", "Nr. 88"),
}


def expected_columns(table: str) -> list[list]:
    """Spalten der Quelle plus die neuen Spalten dieser Anwendung."""
    columns = [list(c) for c in TABLES[table]]
    for (t, name), (type_, length, nullable, _req) in CHANGED_COLUMNS.items():
        if t == table:
            columns = [c for c in columns if c[0] != name] + [[name, type_, length, nullable]]
    for (t, name), (type_, length, nullable, _req) in NEW_COLUMNS.items():
        if t == table:
            columns.append([name, type_, length, nullable])
    return columns


def test_models_cover_exactly_the_source_tables():
    models = set(Base.metadata.tables)
    assert models - set(TABLES) == set(NEW_TABLES)
    assert set(TABLES) - models == set()
    assert not [t for t in models if t.startswith("prj_")]
    assert {"clients", "documentations"} & models == set()


def test_model_columns_and_nullability_match_source():
    """Läuft auch ohne PostgreSQL: Spaltennamen und Nullbarkeit der Modelle."""
    for table in TABLES:
        model = Base.metadata.tables[table]
        assert {c.name: c.nullable for c in model.columns} == {
            name: nullable == "YES" for name, _type, _length, nullable in expected_columns(table)
        }, table


def test_customer_and_item_numbers_stay_text():
    """DB-001: Partner- und Artikelnummern bleiben Text (führende Nullen)."""
    for table, column in (("erp_partners", "partner_number"), ("erp_items", "item_number")):
        source = {c[0]: c for c in TABLES[table]}[column]
        assert source[1] == "character varying", (table, column)
        assert str(Base.metadata.tables[table].c[column].type).startswith("VARCHAR")


@pytest.mark.skipif(not IS_POSTGRES, reason="nur gegen PostgreSQL (CI)")
def test_migrated_schema_matches_source(engine):
    """Nach ``alembic upgrade head``: Spalten mit Typ, Länge und Nullbarkeit wie in 0.37.5."""
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT table_name, column_name, data_type, character_maximum_length, is_nullable "
                "FROM information_schema.columns WHERE table_schema = 'public' "
                "AND table_name <> 'alembic_version'"
            )
        ).all()
        version = conn.execute(text("SHOW server_version")).scalar_one()
    actual: dict[str, list] = {}
    for table, *column in rows:
        actual.setdefault(table, []).append(list(column))
    assert set(actual) - set(TABLES) == set(NEW_TABLES)
    for table in TABLES:
        assert sorted(actual[table]) == sorted(expected_columns(table)), table
    assert int(version.split(".")[0]) >= 17  # TA: PostgreSQL 17


@pytest.mark.skipif(not IS_POSTGRES, reason="nur gegen PostgreSQL (CI)")
def test_append_only_triggers_survive(engine):
    """Unveränderliche Tabellen bleiben durch Trigger geschützt (DB-001)."""
    with engine.connect() as conn:
        triggers = set(
            conn.execute(text("SELECT tgname FROM pg_trigger WHERE NOT tgisinternal")).scalars()
        )
    assert {
        "audit_events_append_only",
        "erp_sales_order_revisions_append_only",
        "erp_stock_movement_lines_append_only",
        "erp_stock_movements_append_only",
    } <= triggers
    assert inspect(engine).has_table("mail_jobs")
