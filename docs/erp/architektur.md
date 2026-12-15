# VAMIREO.erp – Architektur (Vorschlag aus P0)

Stand: 17.11.2026 · gilt vorbehaltlich der Entscheidungen in `entscheidungen.md`

## 1. Grundsatz

VAMIREO.erp wird ein **gekapseltes Modul im bestehenden Monolithen** (PLAT-005): dieselbe
Anwendung, dieselbe Datenbank, dieselbe Anmeldung. Kein neuer Stack, kein eigener Dienst.

```text
apps/backend/app/
  auth/ permissions.py audit.py     gemeinsam, unverändert genutzt
  api/                              VAMIREO.doku und VAMIREO.sys (unverändert)
  erp/                              NEU
    models.py                       Tabellen erp_*
    permissions.py                  Rechte erp.* und Lagerbezug
    quantities.py                   Decimal, Einheiten, Rundung
    stock.py                        Buchungskern: Journal, Salden, Sperren, Idempotenz
    api/                            Router unter /api/erp/v1
apps/frontend/src/
  erp/                              NEU: Ansichten des Moduls
  assets/brand/vamireo-erp.webp     Logo des Moduls
```

## 2. Abgrenzung zu VAMIREO.doku

- Code unter `app/erp/` importiert aus dem Doku-Bereich **nur** `User`, Anmeldung, Rechte,
  Audit und Dateiablage. Kein Import von Klienten-, Akten- oder Dokumentationsmodellen.
  Ein Test prüft diese Importregel.
- ERP-Tabellen tragen das Präfix `erp_`. Fremdschlüssel in bestehende Tabellen gibt es nur
  auf `users.id` und `departments.id`.
- Die bestehenden Pfade `/api/...` bleiben unverändert.

## 3. Rechte

- Der Rechtekatalog (`app/permissions.py`) wird um den Bereich „ERP“ mit den Schlüsseln aus
  AUTH-ERP-002 und AUTH-ERP-002A erweitert.
- Keine bestehende Rolle erhält ein ERP-Recht als Standard. Die Zuweisung erfolgt bewusst.
- Lagerbezug: Tabelle `erp_user_warehouses` (Benutzer, Lager, gültig von/bis). Jede Abfrage
  filtert serverseitig darauf, auch Summen und Exporte (AUTH-ERP-003).
- Fremde Objekte werden wie bisher mit 404 beantwortet, fehlende Rechte mit 403.

## 4. Mengen

- Datenbank: `NUMERIC(18,6)` für Mengen, `NUMERIC(18,4)` für Preise mit Währung.
- Python: ausschließlich `Decimal`; JSON überträgt Mengen als Zeichenkette.
- Einheiten mit Dimension (Masse, Volumen, Stück); Umrechnung nur innerhalb einer Dimension
  oder über eine Artikelregel (ART-003).
- Rundung nur an festgelegten Stellen (Anzeige, Bestellvorschlag), nie stillschweigend.

## 5. Buchungskern

Alle Bestandsänderungen laufen durch eine einzige Funktion in `erp/stock.py`:

1. Idempotenzschlüssel prüfen (`erp_idempotency_keys`, eindeutiger Index). Ein bekannter
   Schlüssel liefert den früheren Beleg zurück, ohne erneut zu buchen (LAG-009).
2. Betroffene Saldenzeilen in fester Reihenfolge sperren (`SELECT … FOR UPDATE`).
3. Prüfen: Rechte, Lagerbezug, Inventursperre, Losstatus, kein negativer Bestand (LAG-007).
4. Beleg und Zeilen in das Journal schreiben (`erp_stock_movements`, `…_lines`).
5. Salden fortschreiben (`erp_stock_balances`).
6. Audit-Eintrag, dann ein gemeinsames `COMMIT`.

Das Journal ist führend; Salden sind daraus ableitbar. Ein Prüflauf vergleicht beide
(DB-ERP-005). Gebuchte Belege werden nie geändert, nur durch Gegenbelege berichtigt.

Röstung, Mischung, Mahlung, Abfüllung, Wareneingang und Inventur sind **Vorgänge**, die
diesen Kern mit mehreren Zeilen in einer Transaktion aufrufen. Der Einbrand einer Röstung
ist eine Kennzahl am Röstbeleg, keine Lagerzeile.

## 6. Lose und Abstammung

- `erp_lots`: Artikel, Losnummer, Status (in Prüfung, freigegeben, gesperrt), MHD.
- Salden werden je Artikel × Lagerplatz × Los geführt.
- `erp_lot_links`: Kante Elternlos → Kindlos mit tatsächlich eingesetzter Menge und
  Vorgangsbezug. Rückverfolgung vorwärts und rückwärts über rekursive Abfragen.
- Eine Sperre wirkt bei der Buchung: gesperrte Lose lassen sich serverseitig nicht
  entnehmen. Die transitive Wirkung (QA-002) ergibt sich aus den Kanten.

## 7. Kaffeesteuer

Drei getrennte Sichten (TAX-011): Röstjournal, Bestandsbewegungen, Steuerereignisregister.
Solange die Betriebsform nicht schriftlich bestätigt ist (TAX-016), wird **kein**
Steuerereignis erzeugt; verfügbar sind nur neutrale Mengenjournale. Die Steuerlogik wird als
versioniertes Regelwerk je Standort gebaut und erst nach Freigabe eingeschaltet.

## 8. Oberfläche

- Neuer Menübereich „VAMIREO.erp“ mit eigenem Logo, sichtbar nur mit `erp.view`.
- Ansichten nach UI-ERP-003; Umsetzung im vorhandenen Stil (Farbe #0069B4, hell/dunkel).
- Buchungsmasken zeigen vor dem Buchen eine Zusammenfassung und danach die Belegnummer.
- **Kein Offline-Betrieb** für ERP-Buchungen. Der Service Worker speichert weiterhin keine
  API-Antworten.

## 9. Betrieb

- Keine neuen Container. Compose, Reverse Proxy, Volumes und Healthchecks bleiben.
- Migrationen in der bestehenden Alembic-Kette ab 0016, jede umkehrbar.
- Einstellungen des ERP in der Datenbank, nicht in `infra/.env`.

## 10. Tests

- Rechenregeln: Unit-Tests mit `Decimal` (laufen überall).
- Buchungen, Rechte, Parallelität: auf PostgreSQL (siehe E-05).
- Doku-Regression: die bestehende Testsuite läuft unverändert mit; zusätzlich AT-01, AT-02,
  AT-19 als eigene Tests.
- Abnahmetests AT-01 bis AT-22 und AT-R01 bis AT-R35 tragen ihre Nummer im Testnamen.
