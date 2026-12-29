# Testplan

Stand: VAMIREO.erp 0.2.0. Der Plan beschreibt, was wo geprüft wird – vorhanden und geplant.
Ergebnisse je Version stehen im [`TESTREPORT.md`](TESTREPORT.md), die Zuordnung von Anforderungen
zu Tests in der [`ANFORDERUNGSMATRIX.md`](ANFORDERUNGSMATRIX.md).

Grundregeln (CLAUDE.md):
- zu jeder Änderung positive **und** negative Tests;
- nur synthetische Testdaten (z. B. Kundennummer `0815`, Artikel „Kaffee Hausmischung“);
- Anforderungs-IDs (z. B. ART-001, CH-003, HL-103) im Test nennen;
- externe Dienste (AD, Mailserver, ClamAV, Kerberos) werden in Tests nachgebildet, nie echt
  angesprochen.

## 1. Vorhanden

### 1.1 Backend: pytest

```bash
cd backend && pytest
```

- Ort: `backend/tests/` (Einstellungen in `backend/tests/conftest.py`).
- **Standard: SQLite im Speicher** – schnell, ohne Docker. Die Tabellen entstehen aus den Modellen.
  Tests, die PostgreSQL brauchen, werden dabei übersprungen.
- **PostgreSQL 17:** Mit `LH_TEST_DATABASE_URL=postgresql+psycopg://…` laufen dieselben Tests gegen
  PostgreSQL; die Test-Sitzung baut das Schema mit den echten Migrationen und prüft zusätzlich:
  - den Spaltenvergleich mit der Quelle VAMIREO 0.37.5 (`test_grundschema.py`, HL-202, HL-203):
    Name, Typ, Länge und Nullbarkeit gegen `backend/tests/fixtures/schema_erp_0_37_5.json`;
    zulässige Abweichungen sind nur `mail_jobs`, `kerberos_replay`, `erp_invoice_attachments`
    (Begleitpapiere, Nr. 82) und die Spalten der Zwei-Faktor-Anmeldung; Server-Version mindestens 17 (HL-201);
  - die Trigger der nur anfügbaren Tabellen (Audit-Protokoll, Buchungen) und Sperren bei
    gleichzeitigen Buchungen.
- Ohne Datenbank laufen auch: Modelle decken genau die Tabellen der Quelle ab, Nullbarkeit wie in
  der Quelle, Kunden-, Lieferanten- und Artikelnummern bleiben Text (HL-204).
- Jeder Test startet mit leeren Tabellen und den Standardrechten je Rolle.
- **ERP-Fachteil** (`test_erp_*.py`, aus VAMIREO 0.37.5 übernommen, HL-105): Grundlagen (Artikel,
  Lager, Lagergruppen, Zuordnung), Buchungen und Storno, Stücklisten, Unterstufen, Bedarf,
  Einkauf (Bestellvorschlag, Bestellung, Wareneingang, freie Bestellung, Bestellung als
  Geschäftsbrief), Angebote, Aufträge, Lieferscheine, Retouren, Rechnungen, E-Rechnung
  (ZUGFeRD/XRechnung, PDF/A-3), Begleitpapiere zur Rechnung (`test_erp_begleitpapiere.py`, 0.3.0:
  Hochladen, Reihenfolge, Festschreiben, BG-24 in der XML, Einbetten in die XRechnung, Reihenfolge
  im Versand, Rechte und Objektprüfung, Dateityp und Virenprüfung, Grenzen), Formulare, Chargen, Fertigung, Rösten, Arbeitsgruppen, Biolager,
  Anpassungen aus 0.24.0 (Kamera-Feld, Partnerfelder, CSV-Import).
- **Inventur** (`test_erp_inventur.py`, 0.4.0, Nr. 85; INV-001 … INV-010, AT-14 … AT-17,
  AT-21): Vollinventur über zwei Lager mit Nullbeständen, Bestand 100 gezählt 96 bucht −4 als
  Inventurdifferenz, Sperre aller Buchungen während Zählung und Prüfung und Aufhebung danach,
  doppelte Buchung, Freigabe ohne Recht und durch die zählende Person (Vier-Augen), Teilinventur
  nach Artikelgruppen, Erstinventur als Anfangsbestand, Funde mit neuer Charge, Kommentar ab der
  Schwelle freiwillig und nur markiert, als Pflicht einschaltbar und sofort wirksam (0.8.1), Nachzählung, Abbruch, Hinweiswerte, Bericht PDF mit Prüfsumme und CSV, Lagerzuordnung.
  Oberfläche: `inventur.test.tsx`; Browser: Ablauf mit zwei Personen, Barrierefreiheit, Erfassung
  auf dem Telefon.
- **Lohnanteil auf Angebot und Auftrag** (`test_erp_lohnanteil_belege.py`, 1.1.0, Nr. 91):
  Vorschlagsvorlage, Summe und Text im Entwurf und in der Vorschau, Festschreiben beim Ausgeben und
  Bestätigen (spätere Änderung der Vorlage wirkt nicht), PDF mit „darin Arbeitsleistung“, Übernahme
  in den Auftrag aus dem Angebot und in die Kopie, ohne Vorlage nur Summe, ohne Lohnanteil keine Zeile,
  falsche oder unbekannte Vorlage 422, Rechte unverändert.
- **Produktfotos und Kartonetikett** (`test_erp_produktfotos.py`, 1.1.0, Nr. 90): Hochladen mit
  Hauptfoto, Vorschaubild und Suche, Hauptfotos mehrerer Artikel auf einmal, Reihenfolge und
  Löschen, höchstens 5 Fotos, EXIF entfernt und Audit ohne Dateinamen, Rechte und Objektprüfung
  (Lesen für alle ERP-Rollen, Ändern nur mit „Artikel bearbeiten“, fremder Artikel 404), ohne
  Anmeldung 401, falscher Dateityp, beschädigtes Bild, Virenfund, zu große Datei (413), Artikel
  löschen entfernt die Fotos, Kartonetikett mit und ohne Foto (Bild im PDF, Seitengröße, A4 2 × 2),
  kein Kartonetikett für Chargen. Oberfläche: `produktfotos.test.tsx`, `artikel-reiter.test.tsx`;
  Browser: Foto hochladen, Kartonetikett drucken, Artikel mit Foto löschen.
- **Beistellung** (`test_erp_beistellung.py`, 0.6.0, Nr. 64): Anlegen mit Eigentümer (Kunde),
  mit und ohne Lagerführung; negativ: ohne Kunde, Lieferant als Eigentümer, deaktivierter Kunde,
  Preis an einer Beistellung (API und CSV), Wechsel zur Beistellung mit vorhandenen Preisen, Kunde,
  Artikelart und Lagerführung mit Bestand, ohne Recht; Zugang mit „Zugang Beistellung“, ohne
  Lagerführung nicht buchbar, nicht bestellbar und nie im Bestellvorschlag, kein Stücklistenkopf,
  Materialbedarf „vom Kunden beistellen“, Fertigung bucht die Beistellung ab, Hinweis in Angebot,
  Auftrag und Rechnung, Lieferschein ohne Auftrag lehnt ab, Inventur-Hinweiswert 0, CSV-Import mit
  Eigentümer und Lagerführung. Oberfläche: `beistellung.test.tsx`; Browser: Beistellung anlegen
  mit Pflichtfeld Kunde, ohne Preise, Barrierefreiheit.
- **Lohnfertigung in der Praxis** (`test_erp_lohnfertigung.py`, 0.7.0, Nr. 88): Fertigungsauftrag
  ohne Stückliste (anlegen, fertigmelden, Bestand; Vorschlag ohne Stückliste), Kundenartikelnummern
  (pflegen, Suche, Übernahme in Angebot/Auftrag/Lieferschein/Rechnung, PDF, E-Rechnung BT-156;
  negativ: Lieferant, doppelte Nummer, ohne Recht), Lieferschein aus Auftrag höchstens Bestand,
  Lieferschein ohne Auftrag unverändert, Sammellieferschein (Gruppen, Positionen je Auftrag, Buchen,
  Auftragsstatus, PDF, Rechnung mit Preisen je Auftrag, Storno; negativ: fremder Auftrag, leer,
  Entwurf, verschiedene Lieferanschriften, ohne Recht, kein Bestand, freie Position), Retoure mit
  Ersatz nur je Auftrag; Migration 0007 mit Übernahme der Auftragsbezüge. Oberfläche:
  `lohnfertigung.test.tsx`, `fertigung.test.tsx`; Browser: Sammellieferschein über zwei Aufträge
  mit Menge höchstens Bestand, Barrierefreiheit.
- **Artikel löschen und Lagerführung** (`test_erp_artikel_loeschen.py`, 0.7.1, ART-005): unbenutzten
  Artikel samt Preisen, Lieferanten und Kundenartikelnummern löschen, Audit nur mit Anzahlen,
  Artikelnummer danach wieder frei; negativ: Buchung und Bestand, Auftrag, Stückliste (Kopf und
  Material) mit 409 und Nennung der Verwendung, Lager, Auftragsbearbeitung, Revision und Konto ohne
  Rolle 403, unbekannter Artikel und zweites Löschen 404; Fertigungsauftrag ohne Lagerführung nennt
  die Abhilfe, nach dem Einschalten klappt er; Dienstleistung bleibt ohne Lagerführung.
  Oberfläche: `artikel-loeschen.test.tsx`.
- **Sachkonten und Auswahl aus Listen** (`test_erp_sachkonten.py`, 0.8.0, Nr. 89): Sachkonten
  anlegen (führende Null), umbenennen, Nummer ändern solange unbenutzt, deaktivieren, Audit;
  Gegenkonto und Kostenstelle am Verkaufspreis und in der Rechnungsposition nur aus aktiven
  Sachkonten bzw. Kostenstellen aktiver Arbeitsgruppen; gespeicherter Wert bleibt nach dem
  Deaktivieren gültig; Arbeitsgruppe je Rückmeldung (vorbelegt aus dem Auftrag, je Rückmeldung
  änderbar). Negativ: doppelte und nicht numerische Kontonummer, Nummer eines verwendeten Kontos
  ändern (409), unbekannte Werte im Preis und in der Rechnung (422, „Pos. N“), Rückmeldung ohne,
  mit unbekannter oder inaktiver Arbeitsgruppe (422), Lager, Revision und Konto ohne Rolle beim
  Pflegen 403, unbekanntes Sachkonto 404. Kataloge bleiben bei `fachdaten-entfernen`
  (`test_fachdaten.py`). Oberfläche: `kataloge.test.tsx`, `preisgruppe-fibu.test.tsx`,
  `rechnungen.test.tsx`, `arbeitsgruppen.test.tsx`, `fertigung.test.tsx`.
- **Einheiten & Gruppen, Rechnung berechnen** (`test_erp_kataloge_rechnung_berechnen.py`, 0.5.1,
  Nr. 87): Rechnungsentwurf berechnen ohne zu speichern (Preis, Steuersatz, Lohnanteil, Gegenkonto,
  Kostenstelle, Summen; nichts gespeichert, kein Audit; Ergebnis gleich dem späteren Speichern);
  negativ: ohne Recht, veraltete Fassung, unbekannter Steuersatz, ausgegebene Rechnung; Umbenennen
  verwendeter Konditionen, Buchungsgründe und Einheiten (ausgegebener Beleg behält den Text,
  vorhandener Name abgelehnt, ohne Recht abgelehnt). Oberfläche: `kataloge.test.tsx`
  (Reiter, Tastatur, Ändern und Übernehmen, Kennung leeren, ohne Recht kein „Ändern“, Fehlermeldung),
  `rechnungen.test.tsx` (Vorschau während der Eingabe ohne Speichern); Browser: Zahlungsbedingung
  umbenennen mit Ablehnung eines vorhandenen Namens, Barrierefreiheit aller Reiter.
- **E-Mail-Texte und Fibu-Export** (`test_erp_mailtexte.py`, `test_erp_fibu_export.py`, 0.5.0,
  Nr. 86): Vorlagen je Belegart mit Platzhaltern, Vorschau, Zurücksetzen, unbekannte Platzhalter
  abgelehnt; Vorbelegung im Versand und eigener Text nur für diesen Versand, Vorlage bleibt;
  DATEV-Einstellungen, Debitorenkonto und BU-Schlüssel mit Prüfung; Exportlauf mit Aufteilung je
  Gegenkonto, Kostenstelle und Steuersatz (Rabatt, Rundung), Kopf und 125 Spalten, Windows-1252
  und CRLF, kein doppelter Export, identische Datei beim erneuten Herunterladen, Gutschrift mit
  Haben, Probleme (fehlendes Debitoren- oder Gegenkonto), Zeitraum über das Wirtschaftsjahr und in
  der Zukunft abgelehnt, Zurücknehmen, Rechte, Audit ohne Namen. Oberfläche: `fibu-export.test.tsx`;
  Browser: DATEV-Einstellungen und Prüfen, Barrierefreiheit von Fibu-Export und E-Mail-Texten.
- **Standard-Preisgruppe, Gegenkonto und Kostenstelle** (`test_erp_preisgruppe_fibu.py`, 0.3.2,
  Nr. 84): Kunde ohne Preisgruppe bekommt den Preis der Standard-Gruppe mit Lohnanteil und
  Hinweistext (auch brutto), Kunde mit eigener Gruppe nicht; Hinweis nennt die Gruppe; höchstens eine
  Standard-Gruppe, nur aktive Verkaufsgruppen, nur mit Katalogrecht, Audit; Fibu-Felder nur am
  Verkaufspreis und nur mit gültigen Zeichen; Rechnung übernimmt, ändert und schreibt beim Ausgeben
  fest, Gutschrift übernimmt, auch aus Lieferscheinen. Oberfläche: `preisgruppe-fibu.test.tsx`,
  `rechnungen.test.tsx`, `arbeitsgruppen.test.tsx`.
- **ERP-Daten entfernen** (`test_fachdaten.py`, 0.3.1, Nr. 83): Vorschau ändert nichts; nach dem
  Entfernen sind alle ERP-Daten, Firmendaten und Lieferpapier-Dateien weg und die Demokonten
  gelöscht (Anmeldung 401), Kataloge, Fachbereiche, Rollen, Einstellungen, Profilfoto und Logo
  bleiben, Audit nur mit Anzahlen; Demokonto mit verbleibendem Verweis wird gesperrt; Kataloge
  hängen nicht an entfernten Tabellen; belegte Datenbank bricht ohne Änderung ab (nur
  PostgreSQL). Im CI-Probelauf: falsche Eingabe bricht ohne Änderung ab, „LÖSCHEN“ sichert vorher
  und leert die Tabellen.
- **Grundausstattung** (aus VAMIREO.doku 0.5.5): Zugriff und Rechte (`test_permissions.py`),
  Anmeldung und Sitzungen, AD (nachgebildet), Benutzer und Löschen von Konten, Begrüßung,
  Fachbereiche (`test_departments.py`), CSV-Parser, E-Mail und Warteschlange, Logging ohne
  Inhalte, Handbuch, Herkunftsprüfung, Version und Changelog, Kommandozeile, Startprüfung der
  `.env`.
- Zwei-Faktor-Anmeldung und Passwortregeln (`test_zwei_faktor.py`), Sys-Rechte nur für lokale
  Konten und getrennte Konten (`test_sys_rechte.py`), Links und Audit-Protokoll (`test_system.py`).
- **default deny** für jeden Endpunkt (`test_endpunkte.py`, HL-411): Die Endpunkte kommen aus dem
  OpenAPI-Schema der laufenden Anwendung; ein neuer Endpunkt ist automatisch dabei.
- E-Mail nach TA §8 (`test_mail_sys.py`) und Versand gegen **Mailpit** (`test_mailpit.py`,
  **Simulation**, TA-M09): läuft nur, wenn `LH_TEST_SMTP_HOST` gesetzt ist (in der CI immer).
- Sicherheits-Header im Proxy (`test_proxy_header.py`, HL-410): Kamera nur für die eigene Adresse,
  Mikrofon und Standort gesperrt.
- Windows-Anmeldung über Kerberos (`test_kerberos.py`, HL-403): echte Tickets eines lokalen
  MIT-KDC (`tests/kdc.py`, Bereich `VAMIREO.TEST`); ohne `krb5kdc` werden die Ticket-Tests
  übersprungen, in der CI (`LH_TEST_KDC=required`) schlagen sie dann fehl.

### 1.2 Migrationen

In der CI zusätzlich gegen PostgreSQL 17 (aus `backend/`):

```bash
alembic upgrade head && alembic downgrade base && alembic upgrade head && alembic check
```

### 1.3 Backend: Lint und Format

```bash
cd backend && ruff check . && ruff format --check .
```

### 1.4 Oberfläche: Lint, Typprüfung, Tests, Build

```bash
cd frontend && npm run lint && npm run typecheck && npm test && npm run build
```

- `npm test`: Vitest mit jsdom; Testdateien `frontend/src/**/*.test.ts(x)`: die ERP-Seiten aus
  VAMIREO 0.37.5 (`src/erp/*.test.tsx`), Navigation mit den Reitern erp und sys, Anmeldung,
  Erstpasswort, Zwei-Faktor, Kopfzeile, Sidebar, Darstellung hell/dunkel, Kontrast der
  Navigationsfarbe (`navigation-colors.test.ts`), Handbücher mit Suche und Hilfe-Knöpfen
  (`help/help.test.tsx`), Manifest und Service Worker (`pwa/pwa.test.tsx`), sys-Masken.
- `npm run build` liest `VERSION` und `CHANGELOG.md` aus dem Wurzelverzeichnis.

### 1.5 Betriebsskripte und Probelauf

```bash
shellcheck -x -s bash scripts/lib.sh scripts/install …   # alle Skripte, siehe CI-Job skripte
e2e/betrieb/probelauf.sh                                  # braucht Docker
```

Der Probelauf (HL-507) läuft nur über die Skripte:
1. `install`, Demokonten (`seed-demo`), Prüfdatei und Zählstand über die API
   (`e2e/betrieb/probelauf.py anlegen`);
2. `backup`;
3. `uninstall --alles`, `install`, `create-admin` in der leeren Installation (genau ein Konto);
4. Startprüfung: `install` mit falschem `POSTGRES_PASSWORD` und mit `LH_MAIL=enable` bricht mit
   verständlicher Meldung ab; danach wieder `install`;
5. `restore` und Prüfung (`probelauf.py pruefen`): Datei inhaltsgleich, Zählstand gleich,
   Anmeldung des Lagers, verweigerte Verwaltung, falsches Passwort abgelehnt;
6. nur in der CI: `update` auf einen eigens angelegten Tag mit `umask 077`; geänderte Dateien
   haben danach 755 bzw. 644.

### 1.6 E2E mit Playwright und axe

```bash
cd e2e/browser && npm ci && E2E_BASE_URL=http://127.0.0.1:8091 npx playwright test
```

Braucht einen laufenden Stapel mit Demokonten, Ablauf in [`e2e/README.md`](../e2e/README.md).
- `barrierefreiheit.spec.ts`: axe mit WCAG 2.0/2.1/2.2 A und AA auf Anmeldung, Impressum,
  allen ERP-Seiten von Lager, Lagerleitung (Einkauf, Fertigung, Partner, Chargen),
  Auftragsbearbeitung und ERP-Administration (Einstellungen) sowie den sys-Seiten, hell und
  dunkel; schwere und kritische Verstöße lassen den Test scheitern (HL-603).
- `ablaeufe.spec.ts`: Fachbereich anlegen und doppelt anlegen, Navigation des Lagers ohne
  Einstellungen und Verkaufsbelege, default deny am Server (403 ohne Recht, 401 ohne Anmeldung).
- `mobil.spec.ts`: kein waagerechtes Scrollen, Navigation als Schublade, Bedienelemente
  mindestens 44 px (HL-412); ohne Verbindung (Netz im Browser abgeschaltet): Hinweis erscheint und
  verschwindet nach dem Wiederverbinden, Start ohne Netz zeigt „Keine Verbindung“ (TA-W02, 0.2.2).

### 1.7 CI

`.github/workflows/ci.yml` führt bei jedem Pull Request und auf `main` aus:
- `backend`: Lint, Format, pytest mit SQLite und mit PostgreSQL 17, Migrationen hoch/runter und
  `alembic check`, Mailpit und Test-KDC;
- `frontend`: Lint, Typprüfung, Tests, Build;
- `compose`: Start mit Docker Compose und Prüfung über den veröffentlichten Port (Healthcheck,
  Herkunftsprüfung, Sicherheits-Header genau einmal, Manifest, Seite „Keine Verbindung“);
- `skripte` (ShellCheck) und `probelauf` (Abschnitt 1.5);
- `e2e`: Playwright und axe gegen den Compose-Stapel;
- `handbuch-hinweis`: Hinweis, wenn sich die Oberfläche ändert, das Handbuch aber nicht (TA-H03);
- `trivy` für Abhängigkeiten, Secrets und Konfiguration und `images` für die gebauten Images
  `api` und `proxy`, jeweils HIGH/CRITICAL; `tools/image-rechte.sh` prüft die Dateirechte in
  den Images.

Änderungen nur per Pull Request mit grüner CI (HL-007).

## 2. Geplant – noch nicht vorhanden

- Telefon und Tablet: Bisher prüft `mobil.spec.ts` nur die Seiten des Lagers. Die Masken der
  Lagerleitung, der Auftragsbearbeitung und der Einstellungen werden am Arbeitsplatz bedient und
  sind auf dem Telefon noch nicht eigens geprüft.

## 3. Manuelle Prüfungen

- Jedes neue oder geänderte Handbuchbild vor dem Einchecken ansehen (nur Demodaten).
- Vor 1.0.0: alle Punkte von [`ABNAHME.md`](ABNAHME.md) (Grundausstattung nach TA §15, Prüfungen
  M1–M11 auf dem Server, Inbetriebnahme und Freigabe).
- Vor 1.0.0: Windows-Anmeldung auf dem Terminalserver und einem Rechner der Domäne mit der echten
  Keytab (Selbsttest `kerberos-test`). Der lokale KDC der Tests ersetzt das Active Directory nicht.
- Vor 1.0.0: App und Kamera-Scan auf echten Geräten (Android mit Chrome, iPhone/iPad mit Safari,
  PC mit Chrome/Edge).
- Vor 1.0.0: E-Rechnung einer Probe-Rechnung mit einem externen Prüfwerkzeug für ZUGFeRD und
  XRechnung prüfen (Abnahme M10).
