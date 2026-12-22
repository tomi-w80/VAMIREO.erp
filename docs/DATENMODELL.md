# Datenmodell

Stand: VAMIREO.erp 0.1.0 (15.12.2026). Quellen: `backend/app/models.py` (Kerntabellen),
`backend/app/erp/models.py` (`erp_*`), die Grundmigration
`backend/migrations/versions/20261215_0001_grundschema_erp.py` mit dem Schema-Abzug
`backend/migrations/grundschema_erp_0_37_5.sql` und den Grunddaten
`backend/migrations/grunddaten_erp_0_37_5.sql`.

Die Datenbank hat **75 Tabellen** (dazu `alembic_version` für den Migrationsstand):
- **66 `erp_*`-Tabellen** und **7 Kerntabellen** wie in VAMIREO 0.37.5. Ihre Spalten (Name, Typ,
  Länge, Nullbarkeit) stehen in `backend/tests/fixtures/schema_erp_0_37_5.json`;
  `backend/tests/test_grundschema.py` vergleicht sie mit Modellen und migrierter Datenbank.
- **2 Tabellen aus VAMIREO.doku:** `mail_jobs`, die E-Mail-Warteschlange (HL-103), und
  `kerberos_replay` für die Windows-Anmeldung (HL-403); dazu die Spalten der Zwei-Faktor-Anmeldung
  an `users` und `auth_sessions`.

Es gibt genau eine Migration (`0001`). Eine Datenübernahme aus VAMIREO oder VAMIREO.doku ist nicht
vorgesehen; VAMIREO.erp startet mit leerer Datenbank und den Grunddaten (siehe unten).

## Grundsätze

- **Kennungen** sind UUIDs.
- **Nummern sind Text**, niemals Zahlen – führende Nullen bleiben erhalten (DB-001, CSV-002):
  Kunden- bzw. Partnernummer (`erp_partners.partner_number`, `VARCHAR(50)`, eindeutig),
  Artikelnummer (`erp_items.item_number`, `VARCHAR(50)`), Barcode (`VARCHAR(64)`),
  Artikelnummer beim Lieferanten, Kostenstelle der Arbeitsgruppe (`VARCHAR(20)`), Kontonummer des
  Sachkontos (`VARCHAR(20)`), Leitweg-ID
  (`VARCHAR(46)`), Lager- und Platzcodes, Belegnummern, Rufnummern und Postleitzahlen.
- **Beträge und Mengen** sind Dezimalzahlen, nie Gleitkomma: Geld `NUMERIC(18,4)`, Mengen
  `NUMERIC(18,6)`.
- **Zeitstempel** mit Zeitzone (`timestamptz`), gespeichert in UTC.
- **Nur anfügbar (append-only):** Für vier Tabellen verhindern Datenbank-Trigger jedes `UPDATE`
  und `DELETE`:

  | Tabelle | Trigger | Funktion |
  |---|---|---|
  | `audit_events` | `audit_events_append_only` | `audit_events_append_only()` |
  | `erp_stock_movements` | `erp_stock_movements_append_only` | `erp_journal_append_only()` |
  | `erp_stock_movement_lines` | `erp_stock_movement_lines_append_only` | `erp_journal_append_only()` |
  | `erp_sales_order_revisions` | `erp_sales_order_revisions_append_only` | `erp_journal_append_only()` |

  Die Trigger gibt es nur in PostgreSQL; ein Test prüft sie gegen die migrierte Datenbank.
  Korrekturen im Journal sind neue Buchungen (Storno, Korrektur).
- **Bestand aus dem Journal:** `erp_stock_balances` wird transaktional aus den Buchungszeilen
  fortgeschrieben und nie direkt überschrieben (LAG-005, DB-ERP-005).
- **Festschreiben statt nachträglich ändern:** Ausgegebene Angebote, bestätigte Auftragsfassungen,
  gebuchte Lieferscheine, ausgegebene Rechnungen, freigegebene Bestellungen und Materiallisten von
  Fertigungsaufträgen behalten Anschrift, Preise, Steuersätze bzw. Stückliste vom Zeitpunkt der
  Ausgabe; spätere Stammdatenänderungen wirken nicht zurück.
- **Deaktivieren statt Löschen:** Stammdaten und Kataloge (Artikel „passiv“, Partner, Lager,
  Lagerplätze, Gruppen, Einheiten, Konditionen) haben einen Aktivstatus; verwendete Einträge
  werden deaktiviert. Ein Artikel, der nirgends verwendet wird, lässt sich seit 0.7.1 löschen
  (ART-005); Preise, Lieferanten und Kundenartikelnummern gehen mit.
- **Keine Inhalte in Protokoll und Warteschlange:** `audit_events` und `mail_jobs` enthalten nur
  Metadaten und Verweise (SEC-003).

## Kerntabellen (9)

### Identität & Rechte (5)

| Tabelle | Zweck |
|---|---|
| `users` | Benutzerkonten: Anmeldename (klein geschrieben), Anzeigename, Herkunft `local` oder `ldap`, AD-Kennung (`objectGUID`), Passwort-Hash (Argon2id, nur lokale Konten), E-Mail, Profilbild (Dateiname), Kennzeichen „Passwort bei nächster Anmeldung ändern“, Stand des AD-Abgleichs, Zwei-Faktor (TOTP-Schlüssel AES-GCM-verschlüsselt, Wiederherstellungscodes als Argon2-Hash). |
| `user_roles` | Rollen je Konto (siehe [`ROLLEN_RECHTE.md`](ROLLEN_RECHTE.md)), mit Zeitpunkt und vergebender Person. |
| `role_permissions` | Rechte je ERP-Rolle (Rollen und Rechte, ADR 0004). Fehlt eine Zeile, gibt es das Recht nicht. Startwerte aus der Grundmigration. |
| `auth_sessions` | Serverseitige Sitzungen: Hash des Sitzungstokens, CSRF-Token, letzte Aktivität, Ablauf, Kennzeichen „zweiter Faktor bestätigt“. |
| `kerberos_replay` | SHA-256 jedes angenommenen Kerberos-Tickets mit Zeitpunkt, damit ein Ticket nur einmal gilt; Einträge älter als 15 Minuten werden gelöscht. Kein Personenbezug. |

### Organisation, Einstellungen, Audit, Versand (4)

| Tabelle | Zweck |
|---|---|
| `departments` | Fachbereiche (Name, aktiv). Gepflegt unter *erp → Einstellungen → Fachbereiche*; Standorte verweisen darauf (`erp_sites.department_id`). |
| `app_settings` | Schlüssel-Wert-Einstellungen, u. a. Name und Logo der Organisation (`org_name`, `org_logo`), Impressum (`imprint`), Datenschutzerklärung (`privacy`), E-Mail-Server (`mail_server`) und Vorlagen (`mail_template:…`), Versionshinweis (`announced_version`, `version_notice_enabled`), letzter Lauf des Worker-Dienstes (`worker_seen`), Links zu anderen VAMIREO-Anwendungen (`vamireo_apps`), Windows-Anmeldung (`kerberos`), **Firmendaten für Belege** (`erp_company`: Name, Anschrift, Kontakt, Bankverbindung, USt-IdNr., Steuernummer, Registerangaben, Geschäftsführung, Fußzeile, Ansprechpartner für Rechnungen, Gültigkeit von Angeboten), Lieferanschrift für Bestellungen (`erp_delivery_address`) und Zielplatz für Freigaben aus dem Sperrlager (`erp_release_target_bin`). |
| `audit_events` | Prüfprotokoll: Zeit, handelnde Person (Kennung, ohne Fremdschlüssel), Aktion, betroffenes Objekt, Details ohne Inhalte. Nur anfügbar. |
| `mail_jobs` | Versandaufträge der E-Mail-Warteschlange (HL-103): Art (derzeit nur `version_notice`), Empfänger-Kennung, `meta` ohne Personenbezug, Status (`pending`, `sending`, `sent`, `suppressed`, `skipped`, `failed`, `review`, `discarded`), Versuche, nächster Versuch, Übernahme bis, Fehlerkategorie, `dedupe_key` (eindeutig). Keine Adressen, keine Betreffe oder Texte. |

## ERP-Tabellen (66)

### Kataloge (8)

| Tabelle | Zweck |
|---|---|
| `erp_units` | Einheiten (z. B. kg, g, Stk, Sack); Umrechnung nur innerhalb derselben Dimension. |
| `erp_item_groups` | Artikelgruppen. |
| `erp_price_groups` | Preisgruppen für Verkauf (z. B. „Kundenpreis“, „Interner Preis“) oder Einkauf. |
| `erp_partner_terms` | Zentral gepflegte Konditionen: Zahlungsbedingung, Versandbedingung, Zahlungsart; mit Kennung für den CSV-Import. |
| `erp_tax_rates` | Umsatzsteuersätze; werden in Belegpositionen übernommen, spätere Änderungen wirken nicht zurück. |
| `erp_stock_reasons` | Gründe für Handbuchungen (Zugang, Abgang, Umlagerung). |
| `erp_work_groups` | Arbeitsgruppen mit Kostenstelle (Text), am Artikel hinterlegt, als Vorschlag im Fertigungsauftrag und je Rückmeldung; ihre Kostenstellen sind die Auswahl am Verkaufspreis und in der Rechnung. |
| `erp_gl_accounts` | Sachkonten (Gegenkonten) für den Fibu-Export: Kontonummer (Text, eindeutig), Bezeichnung, aktiv; Auswahl des Gegenkontos am Verkaufspreis und in der Rechnung (Nr. 89). |
| `erp_number_ranges` | Fortlaufende Belegnummern je Art und Jahr (z. B. `LB-2026-00001`). |

### Geschäftspartner (3)

| Tabelle | Zweck |
|---|---|
| `erp_partners` | Kunden und Lieferanten: Partnernummer (Text), Namen, Anschrift und abweichende Rechnungsanschrift, Kontakt, Konditionen, Preisgruppe, Standardrabatt, Netto-/Bruttoanzeige, Leitweg-ID für die XRechnung, aktiv. |
| `erp_partner_contacts` | Ansprechpartner bei einem Kunden oder Lieferanten. |
| `erp_partner_addresses` | Lieferanschriften eines Kunden (z. B. Filiale). |

### Lager und Lagerzuordnung (7)

| Tabelle | Zweck |
|---|---|
| `erp_sites` | Standorte, optional einem Fachbereich zugeordnet (`department_id`). |
| `erp_warehouses` | Lager je Standort: Code, Name, Art (`normal`, `receiving`, `production`, `quarantine` = Sperrlager, `scrap` = Ausschuss), Biolager, Freilager (Kaffeesteuer) mit Bezug, Zollamt und Datum. |
| `erp_bins` | Lagerplätze je Lager, einer davon Standardplatz. |
| `erp_warehouse_groups` | Lagergruppen (z. B. ein Lagerbereich), aktiv/inaktiv. |
| `erp_group_users` | Mitarbeiter/in ↔ Lagergruppe. |
| `erp_group_warehouses` | Lager ↔ Lagergruppe. |
| `erp_user_warehouses` | Direkte Zuordnung Mitarbeiter/in ↔ Lager, zusätzlich zu den Lagergruppen (AUTH-ERP-003). |

### Artikel und Preise (3)

| Tabelle | Zweck |
|---|---|
| `erp_items` | Artikel: Artikelnummer und Barcode (Text), Bezeichnungen, Art, Einheit und Verpackungseinheit, Gruppe, Arbeitsgruppe, Bestandsführung, Bio, Chargenpflicht mit Chargenart und Nummernvergabe, Mindesthaltbarkeit, Entnahmestrategie (FIFO/FEFO), Losgrößen, Röstverlust-Sollwerte, Mindest- und Zielbestand, Steuersatz, passiv, Versionsnummer (Sperre gegen gleichzeitiges Ändern). |
| `erp_item_prices` | Preistabelle: Einkaufspreise je Lieferant (mit Artikelnummer beim Lieferanten), Verkaufspreise je Preisgruppe oder je Kunde, mit Gültigkeit und Staffel; bei Verkaufspreisen Material- und Lohnanteil (Ausweis nach § 223 SGB IX). |
| `erp_item_suppliers` | Lieferanten eines Einkaufsteils: Gültigkeit, „bevorzugt“, Wiederbeschaffungszeit, Artikelnummer beim Lieferanten. |

### Buchungen und Bestand (3)

| Tabelle | Zweck |
|---|---|
| `erp_stock_movements` | Buchungsbeleg (Journal): Art, Buchungsdatum, Grund, Bezug (z. B. Wareneingang, Lieferschein, Fertigung), Storno-Bezug. Nur anfügbar. |
| `erp_stock_movement_lines` | Buchungszeilen: Artikel, Lagerplatz, Charge, Menge mit Vorzeichen in der Artikeleinheit. Nur anfügbar. |
| `erp_stock_balances` | Bestand je Artikel, Lagerplatz und Charge – aus dem Journal abgeleitet. |

### Chargen (5)

| Tabelle | Zweck |
|---|---|
| `erp_batch_types` | Chargenarten mit Präfix und Anfangsstatus (z. B. Rohmaterial in Quarantäne). |
| `erp_batch_counters` | Laufende Nummer je Präfix und Tag (z. B. `RM-20261127-0001`). |
| `erp_batches` | Chargen mit Status (freigegeben, Quarantäne, gesperrt, zurückgerufen) und Mindesthaltbarkeit; der Bestand steht nicht hier, sondern im Journal. |
| `erp_batch_events` | Erstellungs- und Änderungshistorie einer Charge. |
| `erp_batch_links` | Chargengenealogie: Vorgängercharge → Folgecharge mit verbrauchter Menge und Fertigungsvorgang. |

### Stücklisten und Fertigung (8)

| Tabelle | Zweck |
|---|---|
| `erp_boms` | Stücklistenversionen eines Artikels: Entwurf → Freigegeben → Veraltet; je Artikel höchstens eine freigegebene Version. |
| `erp_bom_lines` | Komponenten mit Menge je Bezugsmenge, Einheit und Ausschusszuschlag. |
| `erp_machines` | Anlagen der Fertigung, derzeit Röster mit Kapazität je Röstvorgang. |
| `erp_production_orders` | Fertigungsaufträge; die Stückliste wird bei der Anlage als Materialliste festgeschrieben. |
| `erp_production_components` | Materialpositionen eines Fertigungsauftrags (Abzug der Stücklistenzeile). |
| `erp_production_reservations` | Reservierungen je Lagerplatz und Charge; verringern den freien, nicht den physischen Bestand. |
| `erp_production_reports` | Rückmeldungen: Verbrauch und Zugang in einem Lagerbeleg, mit der Arbeitsgruppe, die gefertigt hat. |
| `erp_production_proposals` | Fertigungsvorschläge aus der Bedarfsauflösung; je Artikel höchstens ein offener Vorschlag. |

### Einkauf (7)

| Tabelle | Zweck |
|---|---|
| `erp_purchase_proposals` | Bestellvorschläge; je Artikel höchstens ein offener Vorschlag. |
| `erp_purchase_orders` | Bestellungen; Lieferanten- und Lieferadresse werden bei der Freigabe festgeschrieben. |
| `erp_purchase_order_lines` | Bestellpositionen mit festgeschriebenem Preis, Preiseinheit und Währung. |
| `erp_purchase_order_events` | Protokoll der Bestellausgabe: PDF-Ausgabe und E-Mail-Versand (mit Empfängeradresse und Ergebnis). |
| `erp_goods_receipts` | Wareneingänge zu einer Bestellung mit eigenem Lagerbeleg. |
| `erp_goods_receipt_lines` | Positionen eines Wareneingangs. |
| `erp_receipt_documents` | Lieferpapiere zum Wareneingang (Lieferschein, Zoll, Zertifikat, Rechnung, Sonstiges): Name, geprüfter Typ, Größe, Prüfsumme; die Datei liegt im Volume `files` (`attachments/`). |

### Verkauf (8)

| Tabelle | Zweck |
|---|---|
| `erp_text_templates` | Textbausteine für Belege: Kopftext, Schlusstext, Freitextzeile, Hinweis Lohnanteil. |
| `erp_quotes` | Angebote; nach der Ausgabe unveränderlich. |
| `erp_quote_lines` | Angebotspositionen: Artikel (Menge, Einheit, Preis, Rabatte, Steuersatz) oder Freitext. |
| `erp_sales_orders` | Kundenaufträge: Entwurf → bestätigt; ein bestätigter Auftrag kann wieder geöffnet werden, jede Bestätigung ist eine neue Fassung. |
| `erp_sales_order_lines` | Auftragspositionen mit Liefertermin. |
| `erp_sales_order_revisions` | Bestätigte Fassungen eines Auftrags als vollständiger Stand (JSON). Nur anfügbar. |
| `erp_sales_order_line_closures` | „Rest streichen“: die offene Menge einer Auftragsposition zählt nicht mehr als Bedarf. |
| `erp_sales_document_mails` | Versandprotokoll der Verkaufsbelege per E-Mail (Beleg, Fassung, Ergebnis, Fehlercode, Empfängeradresse). |

### Lieferung und Retouren (6)

| Tabelle | Zweck |
|---|---|
| `erp_delivery_notes` | Lieferscheine: Entwurf (als Packzettel druckbar) → gebucht (Warenausgang, unveränderlich) → ggf. storniert. |
| `erp_delivery_note_lines` | Lieferscheinpositionen: Artikel oder Freitext. |
| `erp_delivery_note_picks` | Entnahmen je Position: Lagerplatz und Charge (mehrere Chargen je Position). |
| `erp_returns` | Retouren gegen einen gebuchten Lieferschein; die Ware geht ins Sperrlager. |
| `erp_return_lines` | Retourenpositionen je Entnahme (Platz, Charge). |
| `erp_return_checks` | Prüfergebnis: Freigabe auf einen nutzbaren Lagerplatz oder Ausschuss, Teilmengen möglich. |

### Rechnungen (4)

| Tabelle | Zweck |
|---|---|
| `erp_invoices` | Rechnungen, Gutschriften und Stornorechnungen: Entwurf (ohne Nummer) → ausgegeben (Nummer lückenlos, unveränderlich) → ggf. storniert. |
| `erp_invoice_lines` | Rechnungspositionen mit festem Preis nach dem Ausgeben; Bezüge auf Lieferschein-, Retouren- oder Rechnungsposition. |
| `erp_invoice_deliveries` | Berechnete Lieferscheine – jeder höchstens einmal aktiv berechnet, nach Storno wieder frei. |
| `erp_invoice_documents` | Archiv: beim Ausgeben erzeugtes PDF/A-3, ZUGFeRD-XML und ggf. XRechnung, unveränderlich mit Prüfsumme (Datei in der Datenbank). Es gibt keine Funktion zum Ändern oder Löschen. |

### Formulare (4)

| Tabelle | Zweck |
|---|---|
| `erp_forms` | Eigene Formulare (Briefpapier als PDF) für Belege. |
| `erp_form_versions` | Fassungen mit „gültig ab“, unveränderlich; Seite 1 für die erste, Seite 2 für die Folgeseiten, Ränder in mm; das PDF liegt in der Datenbank. |
| `erp_form_users` | Formular ↔ Mitarbeiter/in (direkte Zuordnung). |
| `erp_form_groups` | Formular ↔ Lagergruppe (wie die Lagerzuordnung). |

Summe: 8 + 3 + 7 + 3 + 3 + 5 + 8 + 7 + 8 + 6 + 4 + 4 = 66.

## Dateien außerhalb der Datenbank

Im Volume `files` (`/data/files`) liegen mit zufälligen Namen: Profilfotos (`photos/`), Lieferpapiere
des Wareneingangs (`attachments/`) und das Organisationslogo (`organization/`). Die Tabellen
verweisen nur auf den Dateinamen. Rechnungsarchiv und Formulare liegen dagegen in der Datenbank.

## Startwerte der Grundmigration

Migration 0001 legt nach dem Schema die Grunddaten aus `grunddaten_erp_0_37_5.sql` an:
- 13 Einheiten, 3 Steuersätze (19 %, 7 %, 0 %), 3 Preisgruppen (Kundenpreis, Interner Preis,
  Einkaufspreis), 7 Buchungsgründe (Wareneingang, Verbrauch, Ausschuss, Korrektur, Abgabe,
  Umlagerung, Anfangsbestand), 5 Chargenarten (`RM` Rohmaterial, `RO` Röstcharge, `MI` Mischcharge,
  `VP` Verpackung, `FE` allgemeine Fertigung) und einen Mustertext;
- die Standardrechte je Rolle. `backend/tests/test_permissions.py` prüft, dass sie mit
  `app.permissions.default_grants()` übereinstimmen.

Synthetische Demodaten legt nur `python -m app.cli seed-demo` an (nicht in `production`).

## Änderungen am Schema

Seit der Grundmigration hinzugekommen:

| Migration | Version | Änderung |
|---|---|---|
| 0002 | 0.3.0 | `erp_invoice_attachments`: Begleitpapiere zur Rechnung (Name, Typ, Größe, Prüfsumme, Reihenfolge; Datei im Volume `files`). |
| 0003 | 0.3.2 | `erp_price_groups.is_default`; `contra_account` und `cost_center` an `erp_item_prices` und `erp_invoice_lines`. |
| 0004 | 0.4.0 | Inventur: `erp_inventories` (Kopf mit Nummer, Art, Stichtag, Zustand, festgeschriebenem Bericht und Prüfsumme), `erp_inventory_warehouses` und `erp_inventory_item_groups` (Umfang), `erp_inventory_lines` (Buchbestand, gezählte Menge, Kommentar, Zähler, Nachzählung, Fund, Hinweiswert); Buchungsart `inventory` in `erp_stock_movements`; Rechte „Inventur durchführen“ und „Inventur freigeben“. |
| 0005 | 0.5.0 | Fibu-Export: `erp_partners.debtor_account` (Debitorenkonto, Text), `erp_tax_rates.datev_bu_key`, Tabelle `erp_fibu_exports` (Exportlauf mit Zeitraum, Anzahlen, Saldo, Datei und Prüfsumme), `erp_invoices.fibu_export_id`; Rechte „Fibu-Exporte ansehen“ und „An die Fibu exportieren“. E-Mail-Texte und DATEV-Einstellungen liegen in `app_settings`. |
| 0008 | 0.8.0 | Tabelle `erp_gl_accounts` (Sachkonten), befüllt aus den Gegenkonten der Verkaufspreise; `erp_production_reports.work_group_id`, befüllt aus dem Auftrag. |


Nur als neue Alembic-Migration mit Up und Down (`cd backend && alembic revision -m "…"`). Die
Dateien `grundschema_erp_0_37_5.sql` und `grunddaten_erp_0_37_5.sql` werden nie geändert. Nach einer
Modelländerung muss `alembic check` in der CI ohne Unterschiede durchlaufen.
