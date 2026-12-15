# VAMIREO.erp – Migrationsskizzen

Stand: 17.11.2026 · Skizze, noch keine ausführbaren Migrationen

Alle Migrationen setzen die bestehende Alembic-Kette fort (letzte: `0015`). Regeln:

- Nur **neue** Tabellen mit Präfix `erp_`. An bestehenden Tabellen wird nichts geändert;
  einzige Ausnahme sind neue Zeilen in `role_permissions`.
- Jede Migration ist umkehrbar. Der Rückbau entfernt ausschließlich ERP-Tabellen.
- Primärschlüssel sind UUID; fachliche Nummern sind Text mit eindeutigem Index.
- Mengen `NUMERIC(18,6)`, Preise `NUMERIC(18,4)` mit Währung, Zeitstempel in UTC.

## 0016 – ERP-Rechte und Lagerbezug (P1)

```text
role_permissions      + Zeilen für erp.* (nur für die neuen ERP-Rollen)
erp_user_warehouses   user_id → users, warehouse_id, valid_from, valid_until
```

`user_roles.role` ist bereits Text; neue Rollen brauchen keine Schemaänderung. Der Test,
der Migrationen und Rechtekatalog vergleicht, wird um diese Migration ergänzt.

## 0017 – Einheiten, Artikel, Geschäftspartner (P1)

```text
erp_units              code (eindeutig), name, dimension (mass|volume|count), factor_to_base
erp_item_groups        name
erp_items              item_number TEXT eindeutig, name, description, item_type,
                       base_unit_id, group_id, stock_managed, lot_managed, is_active,
                       ean TEXT, created_by → users
erp_item_unit_conversions   item_id, unit_id, factor
erp_business_partners  partner_number TEXT, kind (person|organization), name,
                       street, postal_code, city, email, phone, is_active
erp_supplier_profiles  partner_id, supplier_number TEXT, lead_time_days
erp_supplier_items     partner_id, item_id, supplier_item_number TEXT, price, currency,
                       valid_from, min_order_qty, pack_size
erp_import_jobs / erp_import_rows   wie beim Stammdatenimport der Klienten
```

## 0018 – Lager und Buchungskern (P2)

```text
erp_sites               name, department_id → departments (optional)
erp_warehouses          site_id, name, kind (normal|receiving|production|quarantine|scrap)
erp_bins                warehouse_id, code TEXT, is_default
erp_stock_movements     doc_number TEXT eindeutig, movement_type, posted_at, booking_date,
                        posted_by → users, reference_type, reference_id, reason,
                        reverses_id → erp_stock_movements
erp_stock_movement_lines  movement_id, item_id, lot_id, bin_id, quantity (±), unit_id
erp_stock_balances      item_id, bin_id, lot_id, on_hand, reserved
                        eindeutig (item_id, bin_id, lot_id); CHECK on_hand >= 0
erp_stock_reservations  item_id, bin_id, lot_id, quantity, order_type, order_id, status
erp_idempotency_keys    key TEXT, user_id, operation, result_id; eindeutig (user_id, key)
erp_number_ranges       code, year, next_value
```

Der `CHECK` auf dem Saldo ist die letzte Sicherung gegen negative Bestände, zusätzlich zur
Prüfung im Buchungskern.

> **Umgesetzt in 0020 (0.23.0):** Stücklisten vereinfacht als `erp_boms` (je Zeile eine Version:
> item_id, version, status, base_quantity, valid_from; höchstens eine freigegebene Version je
> Artikel über einen Teilindex) und `erp_bom_lines` (bom_id, position, component_id, quantity,
> unit_id, scrap_percent). Lose, Produktion und Röstung folgen.

## 0019 – Lose, Stücklisten, Produktion, Röstung (P3)

```text
erp_lots               item_id, lot_number TEXT, status, produced_on, best_before,
                       supplier_id, source_type, source_id; eindeutig (item_id, lot_number)
erp_lot_links          parent_lot_id, child_lot_id, quantity, operation_type, operation_id
erp_lot_events         lot_id, event (hold|release), reason, actor_id, occurred_at
erp_boms               item_id
erp_bom_versions       bom_id, version, status, base_quantity, valid_from, target_yield
erp_bom_lines          bom_version_id, component_item_id, quantity, unit_id, scrap_percent
erp_production_orders  order_number TEXT, item_id, planned_quantity, status, bom_snapshot JSON
erp_production_reports order_id, kind (consume|finish|scrap), movement_id
erp_roast_batches      batch_number TEXT, order_id, site_id, machine, roasted_at, status,
                       input_kg, output_kg, output_lot_id, responsible_id, movement_id
erp_roast_inputs       batch_id, lot_id, quantity_kg
```

Einbrand und Ausbeute werden aus `input_kg` und `output_kg` berechnet und nicht als
eigener Bestand geführt.

## Spätere Stufen (nur Überschriften)

- **P3a:** `erp_filling_runs`, `erp_fill_checks`, `erp_dispatch_notes`, `erp_dispatch_lines`,
  `erp_tax_regimes`, `erp_tax_events`, `erp_tax_periods`, `erp_report_exports`
- **P3b:** `erp_raw_lot_specs`, `erp_weighing_records`, `erp_work_plans`, `erp_blend_batches`,
  `erp_grind_batches`, `erp_quality_checks`, `erp_label_templates`, `erp_supply_evidence`
- **P4:** `erp_reorder_policies`, `erp_suggestions`, `erp_purchase_orders`, `erp_goods_receipts`,
  `erp_preproduction_orders`
- **P5:** `erp_inventory_sessions`, `erp_inventory_lines`, `erp_inventory_counts`

## Prüfung jeder Migration

1. `alembic upgrade head` auf einer Kopie mit Doku-Testdaten.
2. Bestehende Testsuite (Doku-Regression) grün.
3. `alembic downgrade` um genau diese Migration, dann erneut hoch.
4. `alembic check` ohne Abweichung zwischen Modell und Schema.
