-- Grunddaten von VAMIREO.erp: Einheiten, Steuersätze, Preisgruppen, Buchungsgründe,
-- Chargenarten und der Mustertext „Arbeitsleistung“ – wie nach allen Migrationen von
-- VAMIREO 0.37.5 (Commit 376f6a6), erzeugt mit pg_dump --data-only --column-inserts.
-- Alle Einträge lassen sich in der Anwendung ändern oder deaktivieren.

INSERT INTO public.erp_batch_types (id, name, prefix, initial_status, is_active, created_at, updated_at) VALUES ('500bed28-5fb5-40c8-835f-366ab3514319', 'Rohmaterialcharge', 'RM', 'quarantine', true, now(), now());
INSERT INTO public.erp_batch_types (id, name, prefix, initial_status, is_active, created_at, updated_at) VALUES ('1f85c1aa-e962-4e1a-8ec8-0a20b171275f', 'Röstcharge', 'RO', 'released', true, now(), now());
INSERT INTO public.erp_batch_types (id, name, prefix, initial_status, is_active, created_at, updated_at) VALUES ('58e7112a-f6fd-45de-9de9-ff326ccb1aad', 'Mischcharge', 'MI', 'released', true, now(), now());
INSERT INTO public.erp_batch_types (id, name, prefix, initial_status, is_active, created_at, updated_at) VALUES ('ad455bdc-3136-44a4-9c2e-4e0a15af1740', 'Verpackungscharge', 'VP', 'released', true, now(), now());
INSERT INTO public.erp_batch_types (id, name, prefix, initial_status, is_active, created_at, updated_at) VALUES ('2e1fc5d9-bfdd-4cdb-a9c9-33c07dc66ec4', 'Allgemeine Fertigungscharge', 'FE', 'released', true, now(), now());
INSERT INTO public.erp_price_groups (id, name, kind, is_active, created_at, updated_at) VALUES ('b6411f95-cad9-408e-8d14-7b1517d00e0e', 'Kundenpreis', 'sale', true, now(), now());
INSERT INTO public.erp_price_groups (id, name, kind, is_active, created_at, updated_at) VALUES ('ccacb426-e6fb-4928-a664-1c2d967a679b', 'Interner Preis', 'sale', true, now(), now());
INSERT INTO public.erp_price_groups (id, name, kind, is_active, created_at, updated_at) VALUES ('f6b6885e-e16b-4311-8247-7e08cb7751ec', 'Einkaufspreis', 'purchase', true, now(), now());
INSERT INTO public.erp_stock_reasons (id, name, direction, is_active, created_at, updated_at) VALUES ('b21720c2-ecae-4249-8d7b-7dbb16f5e189', 'Wareneingang', 'in', true, now(), now());
INSERT INTO public.erp_stock_reasons (id, name, direction, is_active, created_at, updated_at) VALUES ('b3ee38e1-9091-4cc5-bccc-5f55ba7df7b0', 'Verbrauch', 'out', true, now(), now());
INSERT INTO public.erp_stock_reasons (id, name, direction, is_active, created_at, updated_at) VALUES ('03a157e2-40b2-4dff-8964-2e86a6a9954c', 'Ausschuss', 'out', true, now(), now());
INSERT INTO public.erp_stock_reasons (id, name, direction, is_active, created_at, updated_at) VALUES ('e4753db7-1186-4d3e-818e-1e67c072888f', 'Korrektur', 'both', true, now(), now());
INSERT INTO public.erp_stock_reasons (id, name, direction, is_active, created_at, updated_at) VALUES ('ef511d64-da00-441b-928c-ea36536ea5df', 'Abgabe', 'out', true, now(), now());
INSERT INTO public.erp_stock_reasons (id, name, direction, is_active, created_at, updated_at) VALUES ('458ce450-b919-4d34-bed3-a4239f000623', 'Umlagerung', 'transfer', true, now(), now());
INSERT INTO public.erp_stock_reasons (id, name, direction, is_active, created_at, updated_at) VALUES ('eb5af821-dd0a-4e34-8a33-a2ebdfda3dfc', 'Anfangsbestand', 'in', true, now(), now());
INSERT INTO public.erp_tax_rates (id, name, rate, code, is_active, created_at, updated_at) VALUES ('86ee0aee-f51e-4e3b-896e-e16c72b65bc1', 'Regelsatz 19 %', 19.00, '19', true, now(), now());
INSERT INTO public.erp_tax_rates (id, name, rate, code, is_active, created_at, updated_at) VALUES ('c11f76d3-212f-4ca1-81da-c01c77e355b5', 'Ermäßigt 7 %', 7.00, '7', true, now(), now());
INSERT INTO public.erp_tax_rates (id, name, rate, code, is_active, created_at, updated_at) VALUES ('d4a5c31b-ad32-4ddf-b3fc-e01f0fd1328c', 'Steuerfrei 0 %', 0.00, '0', true, now(), now());
INSERT INTO public.erp_text_templates (id, kind, name, text, is_active, created_at, updated_at, is_default) VALUES ('a8ac5195-0afa-480b-a0ba-96afd0901744', 'labor', 'Arbeitsleistung (Muster, bitte prüfen)', 'Im Rechnungsbetrag ist ein Anteil für die Arbeitsleistung der Werkstatt für behinderte Menschen von {lohnanteil} (netto) enthalten (§ 223 SGB IX).', true, now(), now(), true);
INSERT INTO public.erp_units (id, code, name, dimension, factor, is_active, created_at, updated_at, unece_code) VALUES ('68f2b96e-9d76-4df4-85cb-a14b2413f30a', 'Stk', 'Stück', 'count', 1.000000, true, now(), now(), 'H87');
INSERT INTO public.erp_units (id, code, name, dimension, factor, is_active, created_at, updated_at, unece_code) VALUES ('a07611d1-0968-457d-aa75-c3207873321e', 'kg', 'Kilogramm', 'mass', 1.000000, true, now(), now(), 'KGM');
INSERT INTO public.erp_units (id, code, name, dimension, factor, is_active, created_at, updated_at, unece_code) VALUES ('305cc971-32a4-4eea-bf54-13e0c977c8d0', 'g', 'Gramm', 'mass', 0.001000, true, now(), now(), 'GRM');
INSERT INTO public.erp_units (id, code, name, dimension, factor, is_active, created_at, updated_at, unece_code) VALUES ('e295f3dd-aedb-4b36-b964-b6aeb3a0170b', 't', 'Tonne', 'mass', 1000.000000, true, now(), now(), 'TNE');
INSERT INTO public.erp_units (id, code, name, dimension, factor, is_active, created_at, updated_at, unece_code) VALUES ('37400b2f-ede5-4d31-bbd0-e67b4d2f0f46', 'l', 'Liter', 'volume', 1.000000, true, now(), now(), 'LTR');
INSERT INTO public.erp_units (id, code, name, dimension, factor, is_active, created_at, updated_at, unece_code) VALUES ('74f874cc-f184-4bef-a3ba-846706de733c', 'ml', 'Milliliter', 'volume', 0.001000, true, now(), now(), 'MLT');
INSERT INTO public.erp_units (id, code, name, dimension, factor, is_active, created_at, updated_at, unece_code) VALUES ('655e1897-0118-4714-beca-23f8f6d249bd', 'm', 'Meter', 'length', 1.000000, true, now(), now(), 'MTR');
INSERT INTO public.erp_units (id, code, name, dimension, factor, is_active, created_at, updated_at, unece_code) VALUES ('a2ea5cb4-a1e0-4781-96b0-c8d9767f1863', 'Pkg', 'Packung', 'package', NULL, true, now(), now(), 'XPK');
INSERT INTO public.erp_units (id, code, name, dimension, factor, is_active, created_at, updated_at, unece_code) VALUES ('09b25ff7-4b40-48c5-b15c-7eabb9c7b140', 'Btl', 'Beutel', 'package', NULL, true, now(), now(), 'XBG');
INSERT INTO public.erp_units (id, code, name, dimension, factor, is_active, created_at, updated_at, unece_code) VALUES ('863f2b2e-54c4-4595-a49c-b32eb164aeb2', 'Krt', 'Karton', 'package', NULL, true, now(), now(), 'XCT');
INSERT INTO public.erp_units (id, code, name, dimension, factor, is_active, created_at, updated_at, unece_code) VALUES ('d0d84643-e3a1-499d-82e4-65bd226535ed', 'Sack', 'Sack', 'package', NULL, true, now(), now(), 'XSA');
INSERT INTO public.erp_units (id, code, name, dimension, factor, is_active, created_at, updated_at, unece_code) VALUES ('6fb0f943-b7bf-4203-b340-3ac88171f0dc', 'Tray', 'Tray', 'package', NULL, true, now(), now(), 'XPU');
INSERT INTO public.erp_units (id, code, name, dimension, factor, is_active, created_at, updated_at, unece_code) VALUES ('93480102-8225-4d3a-8588-d49ea336a280', 'Pal', 'Palette', 'package', NULL, true, now(), now(), 'XPX');
