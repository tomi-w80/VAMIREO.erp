# Testreport

Ehrlicher Testreport nach TA §13: Hier steht nur, was tatsächlich gelaufen ist. Nicht
ausgeführte oder noch nicht vorhandene Prüfungen werden als solche benannt. Was wo geprüft wird,
beschreibt der [`TESTPLAN.md`](TESTPLAN.md).

Die Testreports der Herkunftsversionen stehen in den jeweiligen Repositories: VAMIREO 0.37.5
(ERP-Fachteil) und VAMIREO.doku 0.5.5 (Grundausstattung).

---

## Version 1.1.0

| | |
|---|---|
| Version | 1.1.0 |
| Stand | Branch `claude/erp-0.9.0`, Commit `6286460` (Code), Testreport im Folgecommit |
| Datum | 29.12.2026 |
| CI-Lauf | [Lauf 52565745143](https://github.com/tomi-w80/VAMIREO.erp/actions/runs/52565745143) auf `82617ac`: alle 9 Jobs grün |
| Geprüft von | Claude Code (lokal); Abnahme M17 auf dem Server durch die Projektleitung |

Produktfotos je Artikel und Kartonetikett mit Foto (Nr. 90). Migration 0009 (`erp_item_photos`).
Hinweis Lohnanteil auf Angebot und Auftragsbestätigung, zweizeilige Belegpositionen (Nr. 91).
Migration 0010 (Lohnanteil an `erp_quotes` und `erp_sales_orders`).
Hinweis: Der Testreport von 0.8.1 wurde bereits mit 1.0.0 vervollständigt (siehe unten).

### Automatische Prüfungen

| Prüfung | Befehl / Ort | Ergebnis | Anzahl (bestanden / übersprungen / fehlgeschlagen) |
|---|---|---|---|
| Backend mit SQLite | `pytest` | bestanden | 990 / 16 / 0 |
| Backend mit PostgreSQL 16 (lokal) | `LH_TEST_DATABASE_URL=… pytest` | bestanden bis auf die Versionsprüfung (PostgreSQL 17 nötig, lokal 16) | 1002 / 3 / 1 |
| Produktfotos und Kartonetikett (neu) | `pytest tests/test_erp_produktfotos.py` | bestanden (13 neue Tests: Hochladen, Hauptfoto, Reihenfolge, höchstens 5, EXIF, Rechte, 401/403/404, Dateityp, beschädigt, Virus, 413, Löschen mit Artikel, Kartonetikett mit/ohne Foto, A4 2 × 2, nicht für Chargen) | 13 / 0 / 0 |
| Lohnanteil auf Angebot und Auftrag (neu) | `pytest tests/test_erp_lohnanteil_belege.py` | bestanden (3 neue Tests: Vorschlagsvorlage, Summe und Text im Entwurf, Vorschau und PDF, Festschreiben beim Ausgeben und Bestätigen, Übernahme in Auftrag und Kopie, ohne Vorlage, ohne Lohnanteil, falsche Vorlage 422, Rechte) – SQLite und PostgreSQL | 3 / 0 / 0 |
| Migration 0010 auf PostgreSQL | `alembic upgrade head`, `downgrade 0009`, `upgrade head`, Schemavergleich | bestanden, keine Abweichung zwischen Modell und Migration | – |
| Migration 0009 auf PostgreSQL | `alembic upgrade head`, `downgrade 0008`, `upgrade head`, Schemavergleich der Tabelle | bestanden, keine Abweichung zwischen Modell und Migration | – |
| Lint und Format | `ruff check . && ruff format --check .` | bestanden | – |
| CI: Backend mit SQLite | Job `backend` | bestanden | 990 / 16 / 0 |
| CI: Backend mit PostgreSQL 17 (mit Schemavergleich) | Job `backend` | bestanden | 1003 / 3 / 0 |
| CI: Frontend | Job `frontend` | bestanden | 336 / 0 / 0 |
| CI: Browser-Tests | Job `e2e` | bestanden | 127 / 0 / 0 |
| CI: Images, Compose, Probelauf, Trivy, ShellCheck | Jobs `images`, `compose`, `probelauf`, `trivy`, `skripte` | bestanden | – |
| Frontend: Typprüfung, Lint, Tests, Build | `npx tsc --noEmit && npm run lint && npx vitest run && npm run build` | bestanden (neu: `produktfotos.test.tsx` mit 6 Tests, je ein Test für Lohnanteil und zweizeilige Positionen in Angebot und Auftrag) | 336 / 0 / 0 |
| Browser-Tests mit frischer Datenbank | `npx playwright test` | bestanden (neu: Foto hochladen, PDF abgelehnt, Kartonetikett drucken, Artikel mit Foto löschen) | 127 / 0 / 0 |
| Handbuchbilder | `tools/handbuch_demodaten.py`, `tools/handbuch-bilder.cjs` | neu: `artikel-fotos`, `artikel-liste-fotos`, `etikett-karton`, `kartonetikett-pdf`, `angebot-lohnanteil`; Artikel-, Buchungs- und Belegbilder sowie `angebot-pdf` und `auftragsbestaetigung-pdf` neu aufgenommen; alle angesehen, nur Demodaten und gezeichnete Produktbilder | – |

Der lokale PostgreSQL-Lauf nutzt Version 16; der Schemavergleich `test_migrated_schema_matches_source`
braucht PostgreSQL 17 und läuft nur in der CI.

### Bekannte Abweichungen und offene Punkte

- Abnahme M17 (Produktfotos und Kartonetikett auf dem Etikettendrucker) steht aus.
- Nr. 90 (d)–(i) und Nr. 91 (e)–(h) sind vorläufig festgelegt und von der Projektleitung zu bestätigen.
- Abnahme M18 (Lohnanteil auf Angebot und Auftragsbestätigung, zweizeilige Positionen) steht aus.
- M13 (Probeimport der DATEV-Datei) weiterhin offen, Januar 2027.

## Version 1.0.0

| | |
|---|---|
| Version | 1.0.0 |
| Stand | Branch `claude/erp-1.0.0`, Commit `80c3774` |
| Datum | 22.12.2026 |
| CI-Lauf | [Lauf 51092162899](https://github.com/tomi-w80/VAMIREO.erp/actions/runs/51092162899) auf `80c3774`: alle 9 Jobs grün |
| Geprüft von | Claude Code (lokal); Abnahme auf dem Server durch die Projektleitung |

Version für den Echtbetrieb ab 01.01.2027. Gegenüber 0.8.1 ändern sich nur Versionsnummer und
Dokumentation; keine Migration.

### Abnahme auf dem Server ([`ABNAHME.md`](ABNAHME.md))

| Teil | Ergebnis |
|---|---|
| Teil 1 – Grundausstattung nach TA §15 | alle Punkte erledigt laut Projektleitung (21.12.2026); die gemeinsame Anmeldung über den VAMIREO-Anmeldedienst entfällt wie bei VAMIREO.doku |
| Teil 2 – M1 bis M12, M14 bis M16 | erledigt laut Projektleitung (15.12. bis 22.12.2026, Einzelheiten im Protokoll) |
| Teil 2 – M13 (Probeimport der DATEV-Datei) | **offen**: E-Mail-Texte und Exportlauf geprüft; der Probeimport in die Fibu folgt im Januar 2027. Die Freigabe erfolgt mit diesem offenen Punkt (Entscheidung der Projektleitung vom 22.12.2026) |
| Teil 3 – Inbetriebnahme und Freigabe | erledigt laut Projektleitung, gemeldet am 26.12.2026: Probedaten mit `scripts/fachdaten-entfernen` entfernt und geprüft, Checkliste vor echten Daten vollständig, erste Sicherung angelegt, bisherige VAMIREO-Instanz gelöscht; **Freigabe am 26.12.2026** mit M13 als offenem Punkt |

### Automatische Prüfungen

| Prüfung | Befehl / Ort | Ergebnis | Anzahl (bestanden / übersprungen / fehlgeschlagen) |
|---|---|---|---|
| Handbuch, Changelog und Grundschema (SQLite) | `pytest tests/test_handbuch.py tests/test_grundschema.py tests/test_mail.py` | bestanden (Stand 1.0.0 in beiden Handbüchern, Changelog-Format) | 42 / 2 / 0 |
| Frontend: Typprüfung, Lint, Tests, Build | `npx tsc --noEmit && npm run lint && npx vitest run && npm run build` | bestanden | 328 / 0 / 0 |
| CI: Backend mit SQLite | Job `backend` | bestanden | 969 / 16 / 0 |
| CI: Backend mit PostgreSQL 17 (mit Schemavergleich) | Job `backend` | bestanden | 982 / 3 / 0 |
| CI: Frontend | Job `frontend` | bestanden | 328 / 0 / 0 |
| CI: Browser-Tests | Job `e2e` | bestanden | 126 / 0 / 0 |
| CI: Images, Compose, Probelauf, Trivy, ShellCheck | Jobs `images`, `compose`, `probelauf`, `trivy`, `skripte` | bestanden | – |

Weitere Prüfungen entfallen lokal, weil sich am Code nichts geändert hat; die vollständigen Läufe
von 0.8.1 stehen unten, die CI prüft alles erneut.

### Bekannte Abweichungen und offene Punkte

- M13 (Probeimport der DATEV-Datei), Januar 2027.
- Weiter offen nach 1.0.0: B5, B6, B8, Nr. 80, Nr. 81, der Deadlock-Fehler bei gleichzeitiger
  Freigabe eines Bestellvorschlags.

---

## Version 0.8.1

| | |
|---|---|
| Version | 0.8.1 |
| Stand | Branch `claude/erp-0.8.1`, Commit `2f774f2`, gemergt als `c62b800` (Tag `v0.8.1`) |
| Datum | 22.12.2026 |
| CI-Lauf | [Lauf 51070618838](https://github.com/tomi-w80/VAMIREO.erp/actions/runs/51070618838) auf `2f774f2`: alle 9 Jobs grün |
| Geprüft von | Claude Code (lokal) |

Inventur: Kommentar bei Abweichungen freiwillig, auffällige Abweichungen ab der Schwelle markiert;
Kommentarpflicht als Schalter in der Inventurschwelle (Nr. 85 d, geändert). Keine Migration.

### Automatische Prüfungen

| Prüfung | Befehl / Ort | Ergebnis | Anzahl (bestanden / übersprungen / fehlgeschlagen) |
|---|---|---|---|
| Inventur-Tests (SQLite) | `pytest tests/test_erp_inventur.py` | bestanden; neu: Kommentar ohne Einstellung freiwillig, Abweichung nur markiert (nur sichtbar mit Buchbestand), Übergabe und Buchung ohne Kommentar; Pflicht eingeschaltet lehnt die Übergabe ab; Ausschalten wirkt sofort auf eine laufende Inventur; Einstellung ohne Recht 403, ohne Angabe bleibt die Pflicht unverändert | 22 / 0 / 0 |
| Backend-Tests mit SQLite | `cd backend && pytest` | bestanden (nachgetragen mit 1.0.0; beim Anlegen des Pull Requests lief der Lauf noch) | 969 / 16 / 0 |
| Backend-Tests mit PostgreSQL 16 (lokal) | wie oben mit `LH_TEST_DATABASE_URL` | bestanden bis auf `test_migrated_schema_matches_source`, der PostgreSQL 17 verlangt (nachgetragen mit 1.0.0) | 981 / 3 / 1 |
| Lint und Format im Backend | `ruff check . && ruff format --check .` | bestanden | – |
| Frontend: Typprüfung, Lint, Tests, Build | `npx tsc --noEmit && npm run lint && npx vitest run && npm run build` | bestanden; `inventur.test.tsx`: Einstellung mit Schalter, Prüfung zeigt „auffällig“ ohne Pflicht und „Kommentar fehlt“ mit Pflicht | 328 / 0 / 0 |
| Browser-Tests mit frischer Datenbank (lokal) | `npx playwright test` | bestanden | 126 / 0 / 0 |
| Handbuchbilder | `tools/handbuch-bilder.cjs` | Inventur in der Zählung und gebuchte Inventur neu aufgenommen; angesehen, nur Demodaten | – |
| CI: Backend mit SQLite | Job `backend` | bestanden | 969 / 16 / 0 |
| CI: Backend mit PostgreSQL 17 (mit Schemavergleich) | Job `backend` | bestanden | 982 / 3 / 0 |
| CI: Frontend | Job `frontend` | bestanden | 328 / 0 / 0 |
| CI: Browser-Tests | Job `e2e` | bestanden | 126 / 0 / 0 |
| CI: Images, Compose, Probelauf, Trivy, ShellCheck | Jobs `images`, `compose`, `probelauf`, `trivy`, `skripte` | bestanden | – |

### Bekannte Abweichungen und offene Punkte

- Weiter offen: B5, B6, B8; M13 (Probeimport der DATEV-Datei, erst im Januar möglich), Nr. 80,
  Nr. 81, der Deadlock-Fehler bei gleichzeitiger Freigabe eines Bestellvorschlags.

---

## Version 0.8.0

| | |
|---|---|
| Version | 0.8.0 |
| Stand | Branch `claude/erp-0.8.0`, Commit `f16a7ff` (aufbauend auf 0.7.1) |
| Datum | 21.12.2026 |
| CI-Lauf | [Lauf 50988553526](https://github.com/tomi-w80/VAMIREO.erp/actions/runs/50988553526) – alle 9 Jobs grün (backend, frontend, e2e, images, compose, probelauf, trivy, skripte, handbuch-hinweis) |
| Geprüft von | Claude Code (lokal) |

Sachkonten im Reiter Fibu; Gegenkonto und Kostenstelle am Verkaufspreis und in der Rechnung nur als
Auswahl aus Sachkonten und Arbeitsgruppen; Arbeitsgruppe je Rückmeldung (Nr. 89). Migration 0008.

### Automatische Prüfungen

| Prüfung | Befehl / Ort | Ergebnis | Anzahl (bestanden / übersprungen / fehlgeschlagen) |
|---|---|---|---|
| Neue Backend-Tests (SQLite) | `pytest tests/test_erp_sachkonten.py` | bestanden: Sachkonten pflegen (führende Null, umbenennen, Nummer ändern solange unbenutzt, deaktivieren, Audit), Rechte (Lager, Revision, Konto ohne Rolle 403; unbekannt 404), Preis und Rechnungsposition nur aus Listen (422, „Pos. 1“), gespeicherter Wert bleibt nach dem Deaktivieren gültig, Nummer eines verwendeten Kontos 409, Rückmeldung je Arbeitsgruppe, ohne/unbekannte/inaktive Gruppe 422, ohne gepflegte Gruppen weiter möglich | 7 / 0 / 0 |
| Backend-Tests mit SQLite | `cd backend && pytest` | bestanden nach einer Korrektur: Im Volllauf schlug `test_handbuch.py::test_no_html_in_handbooks` fehl, weil das Handbuch „<Nummer>“ enthielt; umformuliert, `tests/test_handbuch.py` und `tests/test_mail.py` danach 39 / 0 / 0 | 966 / 16 / 1 (Volllauf vor der Korrektur) |
| Backend-Tests mit PostgreSQL 16 (lokal) | wie oben mit `LH_TEST_DATABASE_URL` | wie SQLite (dieselbe Handbuch-Prüfung, danach behoben); sonst nur die Prüfung auf PostgreSQL 17 in `test_migrated_schema_matches_source` (lokal läuft 16) | 978 / 3 / 2 (Volllauf vor der Korrektur) |
| Migration 0008 auf PostgreSQL 16 | `alembic upgrade head`, `downgrade 0007`, `upgrade head`, `alembic check` | bestanden; mit Handbuch-Demodaten: Gegenkonto 8400 der Preise als „Sachkonto 8400“ übernommen, alle 3 Rückmeldungen erhalten die Arbeitsgruppe ihres Auftrags | – |
| Lint und Format im Backend | `ruff check . && ruff format --check .` | bestanden | – |
| Frontend: Typprüfung, Lint, Tests, Build | `npx tsc --noEmit && npm run lint && npx vitest run && npm run build` | bestanden; neu in `kataloge.test.tsx` (Sachkonten pflegen, Revision nur lesen), `fertigung.test.tsx` (Arbeitsgruppe vorbelegt, änderbar, Pflicht; Anzeige in der Liste); angepasst `preisgruppe-fibu`, `rechnungen`, `arbeitsgruppen` (Auswahl statt Eingabe, inaktive Einträge) | 327 / 0 / 0 |
| Browser-Tests mit frischer Datenbank (lokal) | `npx playwright test` | bestanden; neu: Sachkonto anlegen (mit Barrierefreiheit) und am Verkaufspreis auswählen | 126 / 0 / 0 |
| CI (PostgreSQL 17, SQLite, Frontend, Browser) | GitHub Actions | bestanden, auch der vollständige Backend-Lauf nach der Handbuchkorrektur; Backend SQLite 967 / 16 / 0, PostgreSQL 17 980 / 3 / 0 (auch der Schemavergleich nach Migration 0008), Frontend 327 / 0 / 0, Browser 126 / 0 / 0; Docker-Images, Compose, Probelauf, Trivy und ShellCheck bestanden | – |
| Handbuchbilder | `tools/handbuch-bilder.cjs` | neu: Sachkonten; neu aufgenommen: Preis mit Anteilen und Fibu, Rechnungsentwurf, Rückmeldung; angesehen, nur Demodaten | – |

### Bekannte Abweichungen und offene Punkte

- Auswertung des Erlöses je Arbeitsgruppe folgt nach 1.0.0 (Nr. 89).
- Weiter offen: Bestätigung von Nr. 89 (d)–(j), Nr. 88 (e)–(j) und Nr. 64 (e)–(i), B5, B6, B8; M13
  (Probeimport der DATEV-Datei, erst im Januar möglich), Nr. 80, Nr. 81, der Deadlock-Fehler bei
  gleichzeitiger Freigabe eines Bestellvorschlags.

---

## Version 0.7.1

| | |
|---|---|
| Version | 0.7.1 |
| Stand | Branch `claude/erp-0.7.1`, Commit `3966e40` |
| Datum | 21.12.2026 |
| CI-Lauf | [Lauf 50840202049](https://github.com/tomi-w80/VAMIREO.erp/actions/runs/50840202049) – alle 9 Jobs grün (backend, frontend, e2e, images, compose, probelauf, trivy, skripte, handbuch-hinweis) |
| Geprüft von | Claude Code (lokal) |

Unbenutzte Artikel löschen (ART-005), Häkchen „Lagerführung“ bei allen Artikelarten außer
Dienstleistung, klarere Meldung im Fertigungsauftrag. Keine Migration.

### Automatische Prüfungen

| Prüfung | Befehl / Ort | Ergebnis | Anzahl (bestanden / übersprungen / fehlgeschlagen) |
|---|---|---|---|
| Neue Backend-Tests (SQLite und PostgreSQL 16) | `pytest tests/test_erp_artikel_loeschen.py` | bestanden: unbenutzten Artikel samt Preisen, Lieferanten und Kundenartikelnummern löschen, Audit nur mit Anzahlen, Nummer danach wieder frei; negativ: Buchung und Bestand, Auftrag, Stückliste als Kopf und als Material (409 mit Nennung der Verwendung), Lager, Auftragsbearbeitung, Revision und Konto ohne Rolle 403, unbekannter Artikel und zweites Löschen 404; Fertigungsauftrag ohne Lagerführung nennt die Abhilfe und klappt nach dem Einschalten; Dienstleistung bleibt ohne Lagerführung | 8 / 0 / 0 |
| Backend-Tests mit SQLite | `cd backend && pytest` | bestanden nach einer Korrektur: Im Volllauf schlug `test_mail.py::test_first_start_without_stored_version` fehl, weil der neue Changelog-Text „(bisher“ enthielt; Text umformuliert, `tests/test_mail.py` danach 30 / 0 / 0 | 956 / 16 / 1 (Volllauf vor der Korrektur) |
| Backend-Tests mit PostgreSQL 16 (lokal) | wie oben mit `LH_TEST_DATABASE_URL` | bestanden bis auf die Prüfung auf PostgreSQL 17 in `test_migrated_schema_matches_source` (lokal läuft 16) | 969 / 3 / 1 |
| Lint und Format im Backend | `ruff check . && ruff format --check .` | bestanden | – |
| Frontend: Typprüfung, Lint, Tests, Build | `npx tsc --noEmit && npm run lint && npx vitest run && npm run build` | bestanden; neu `artikel-loeschen.test.tsx` (Häkchen bei Fertigungsteil, nicht bei Dienstleistung; Wechsel von Beistellung schaltet ein; Löschen mit Rückfrage, ohne Bestätigung nichts, Meldung bei Verwendung, ohne Recht kein Knopf) | 323 / 0 / 0 |
| Browser-Tests mit frischer Datenbank (lokal) | `npx playwright test` | bestanden; neu: unbenutzten Artikel anlegen und wieder löschen | 125 / 0 / 0 |
| CI (PostgreSQL 17, SQLite, Frontend, Browser) | GitHub Actions | bestanden; Backend SQLite 957 / 16 / 0, PostgreSQL 17 970 / 3 / 0 (auch der Schemavergleich), Frontend 323 / 0 / 0, Browser 125 / 0 / 0; Docker-Images, Compose, Probelauf, Trivy und ShellCheck bestanden | – |
| Handbuchbilder | `tools/handbuch-bilder.cjs` | Artikelkarte (Bio-Rohkaffee, Beistellung) neu aufgenommen; angesehen, nur Demodaten | – |

### Bekannte Abweichungen und offene Punkte

- Weiter offen: Bestätigung von Nr. 88 (e)–(j) und Nr. 64 (e)–(i), B5, B6, B8; M13 (Probeimport der
  DATEV-Datei, erst im Januar möglich), Nr. 80, Nr. 81, der Deadlock-Fehler bei gleichzeitiger
  Freigabe eines Bestellvorschlags.

---

## Version 0.7.0

| | |
|---|---|
| Version | 0.7.0 |
| Stand | Branch `claude/erp-0.7.0`, Commit `435c00a` |
| Datum | 21.12.2026 |
| CI-Lauf | [Lauf 50782208805](https://github.com/tomi-w80/VAMIREO.erp/actions/runs/50782208805) – alle 9 Jobs grün (backend, frontend, e2e, images, compose, probelauf, trivy, skripte, handbuch-hinweis) |
| Geprüft von | Claude Code (lokal) |

Lohnfertigung in der Praxis (Nr. 88): Fertigungsauftrag ohne Stückliste, Kundenartikelnummern,
Sammellieferschein, Liefermengen aus Aufträgen höchstens Bestand. Migration 0007 lokal auf
PostgreSQL 16 hin, zurück und wieder hin geprüft (mit Übernahme des Auftragsbezugs vorhandener
Lieferscheine in die Positionen); `alembic check` ohne Abweichung.

### Automatische Prüfungen

| Prüfung | Befehl / Ort | Ergebnis | Anzahl (bestanden / übersprungen / fehlgeschlagen) |
|---|---|---|---|
| Neue Backend-Tests (SQLite und PostgreSQL 16) | `pytest tests/test_erp_lohnfertigung.py` | bestanden: Fertigungsauftrag ohne Stückliste (Fertigmeldung bucht nur Fertigware, auch trotz freigegebener Stückliste, Vorschlag ohne Stückliste); Kundenartikelnummern pflegen, suchen, auf Auftrag, Lieferschein, Rechnung, PDF und E-Rechnung; Lieferschein aus Auftrag höchstens Bestand; Lieferschein ohne Auftrag unverändert; Sammellieferschein mit Buchen, Auftragsstatus, PDF, Rechnung, Storno; negativ: Lager und Revision 403, Lieferant, doppelte Nummer, fremder Auftrag, leer, Entwurf, verschiedene Lieferanschriften, kein Bestand, freie Position, Retoure mit Ersatz über zwei Aufträge | 11 / 0 / 0 |
| Backend-Tests mit SQLite | `cd backend && pytest` | bestanden (mit Handbuch-, Rechte- und Endpunktprüfung) | 948 / 16 / 0 |
| Backend-Tests mit PostgreSQL 16 (lokal) | wie oben mit `LH_TEST_DATABASE_URL` | bestanden bis auf die Prüfung auf PostgreSQL 17 in `test_migrated_schema_matches_source` (lokal läuft 16) | 960 / 3 / 1 |
| Lint und Format im Backend | `ruff check . && ruff format --check .` | bestanden | – |
| Frontend: Typprüfung, Lint, Tests, Build | `npx tsc --noEmit && npm run lint && npx vitest run && npm run build` | bestanden; neu `lohnfertigung.test.tsx` (Kundenartikelnummern pflegen und nur lesen, Sammellieferschein anlegen, Listenanzeige) und ein Test in `fertigung.test.tsx` (Auftrag ohne Stückliste) | 317 / 0 / 0 |
| Browser-Tests mit frischer Datenbank (lokal) | `npx playwright test` | bestanden; neu: Sammellieferschein über zwei Aufträge mit Menge höchstens Bestand, Barrierefreiheit | 124 / 0 / 0 |
| CI (PostgreSQL 17, SQLite, Frontend, Browser) | GitHub Actions | bestanden; Backend SQLite 948 / 16 / 0, PostgreSQL 17 961 / 3 / 0 (auch der Schemavergleich mit Migration 0007), Frontend 317 / 0 / 0, Browser 124 / 0 / 0; Docker-Images, Compose, Probelauf, Trivy und ShellCheck bestanden | – |
| Handbuchbilder | `tools/handbuch-bilder.cjs` | neu: Kundenartikelnummern am Artikel, Sammellieferschein anlegen; Lieferscheinliste und Entnahmen neu aufgenommen; angesehen, nur Demodaten | – |

### Bekannte Abweichungen und offene Punkte

- Nr. 88 (e)–(j) sind bei der Umsetzung festgelegt und warten auf Bestätigung. Abweichend von der
  ersten Beschreibung zählt der freie Bestand über **alle** lieferbaren Lager, nicht nur die der
  Person zugeordneten, weil die Auftragsbearbeitung keine Lager sieht; Entnahmen werden weiter nur
  aus zugeordneten Lagern vorgeschlagen.
- Weiter offen: Nr. 64 (e)–(i) (Bestätigung), B5, B6, B8; M13 (Probeimport der DATEV-Datei, erst im
  Januar möglich), Nr. 80, Nr. 81, der Deadlock-Fehler bei gleichzeitiger Freigabe eines
  Bestellvorschlags.

---

## Version 0.6.0

| | |
|---|---|
| Version | 0.6.0 |
| Stand | Branch `claude/erp-0.6.0`, Commit `eee5aed` |
| Datum | 21.12.2026 |
| CI-Lauf | [Lauf 50754736045](https://github.com/tomi-w80/VAMIREO.erp/actions/runs/50754736045) – alle 9 Jobs grün (backend, frontend, e2e, images, compose, probelauf, trivy, skripte, handbuch-hinweis) |
| Geprüft von | Claude Code (lokal) |

Beistellung für die Lohnfertigung (Nr. 64). Migration 0006 (Spalte `owner_partner_id`, Artikelart
`supplied`, Buchungsgrund „Zugang Beistellung“), lokal auf PostgreSQL 16 hin, zurück und wieder hin
geprüft; `alembic check` ohne Abweichung.

### Automatische Prüfungen

| Prüfung | Befehl / Ort | Ergebnis | Anzahl (bestanden / übersprungen / fehlgeschlagen) |
|---|---|---|---|
| Neue Backend-Tests (SQLite und PostgreSQL 16) | `pytest tests/test_erp_beistellung.py` | bestanden: Anlegen mit Kunde, mit und ohne Lagerführung; Zugang mit „Zugang Beistellung“; Stücklistenauflösung „vom Kunden beistellen“; Fertigung bucht ab; negativ: ohne Kunde, Lieferant, deaktivierter Kunde, Preis (API und CSV), Wechsel mit Preisen, Änderung von Kunde, Artikelart und Lagerführung mit Bestand, ohne Recht 403, ohne Lagerführung nicht buchbar, Bestellung meldet Problem, kein Stücklistenkopf, Hinweis im Angebot, Lieferschein ohne Auftrag lehnt ab; Inventur-Hinweiswert 0; CSV-Import und -Export | 16 / 0 / 0 |
| Backend-Tests mit SQLite | `cd backend && pytest` | bestanden (mit Handbuch-, Rechte- und Endpunktprüfung); 14 Tests wiederholt, weil im ersten Lauf die Versionsnummer während des Laufs wechselte bzw. das Logging-Plugin abgeschaltet war | 934 / 16 / 0 |
| Backend-Tests mit PostgreSQL 16 (lokal) | wie oben mit `LH_TEST_DATABASE_URL` | bestanden bis auf die Prüfung auf PostgreSQL 17 in `test_migrated_schema_matches_source` (lokal läuft 16); dieselben 14 Tests wiederholt | 946 / 3 / 1 |
| Lint und Format im Backend | `ruff check . && ruff format --check .` | bestanden | – |
| Frontend: Typprüfung, Lint, Tests, Build | `npx tsc --noEmit && npm run lint && npx vitest run && npm run build` | bestanden; neu `beistellung.test.tsx` (Kunde Pflicht, nur Kunden zur Wahl, Lagerführung abwählbar, keine Preise) | 312 / 0 / 0 |
| Browser-Tests mit frischer Datenbank (lokal) | `npx playwright test` | bestanden; neu: Beistellung anlegen mit Pflichtfeld Kunde und Hinweis statt Preisen, Barrierefreiheit | 123 / 0 / 0 |
| CI (PostgreSQL 17, SQLite, Frontend, Browser) | GitHub Actions | bestanden; Backend SQLite 934 / 16 / 0, PostgreSQL 17 947 / 3 / 0 (auch der Schemavergleich mit Migration 0006), Frontend 312 / 0 / 0, Browser 123 / 0 / 0; Docker-Images, Compose, Probelauf, Trivy und ShellCheck bestanden | – |
| Handbuchbilder | `tools/handbuch-bilder.cjs` | neu: Artikelkarte einer Beistellung; angesehen, nur Demodaten | – |

### Bekannte Abweichungen und offene Punkte

- Nr. 64 (e)–(i) sind bei der Umsetzung festgelegt und warten auf Bestätigung; B5 (Rücklieferung
  nicht verbrauchter Teile), B6 (Schwund und Ausschuss je Kunde) und B8 (Auswertung der
  Kundenchargen) sind offen.
- Ein bei einer anderen Artikelart mitgeschickter Eigentümer wird verworfen, nicht abgelehnt.
- In zwei Testdateien stand noch der Name einer echten AD-Gruppe; er ist durch einen Platzhalter
  ersetzt.
- Unverändert offen: M13 (Probeimport der DATEV-Datei, erst im Januar möglich), Nr. 80, Nr. 81, der
  Deadlock-Fehler bei gleichzeitiger Freigabe eines Bestellvorschlags. Nr. 85 (e)–(k) und Nr. 86
  (e)–(k) sind am 21.12.2026 bestätigt.

---

## Version 0.5.1

| | |
|---|---|
| Version | 0.5.1 |
| Stand | Branch `claude/erp-0.5.1`, Commit `b9a8a7c` |
| Datum | 17.12.2026 |
| CI-Lauf | [Lauf 50239894980](https://github.com/tomi-w80/VAMIREO.erp/actions/runs/50239894980) – alle 9 Jobs grün (backend, frontend, e2e, images, compose, probelauf, trivy, skripte, handbuch-hinweis) |
| Geprüft von | Claude Code (lokal) |

Einheiten & Gruppen in Reitern, Bezeichnungen änderbar; Rechnungsentwurf rechnet während der
Eingabe (Nr. 87). Keine Migration.

### Automatische Prüfungen

| Prüfung | Befehl / Ort | Ergebnis | Anzahl (bestanden / übersprungen / fehlgeschlagen) |
|---|---|---|---|
| Neue Backend-Tests (SQLite) | `pytest tests/test_erp_kataloge_rechnung_berechnen.py` | bestanden: Entwurf berechnen ohne Speichern (Preis 2,50, 7 %, Lohnanteil, Gegenkonto, Kostenstelle; nichts gespeichert, kein Audit, Fassung unverändert, Speichern liefert dieselben Summen); negativ: Lager und Revision 403, veraltete Fassung 409, unbekannter Steuersatz 422, fehlende Rechnung 404, ausgegebene Rechnung abgelehnt; Umbenennen einer verwendeten Zahlungsbedingung (ausgegebene Rechnung behält den alten Text), vorhandener Name 409, ohne Recht 403; Buchungsgrund mit doppeltem Namen 409 statt Serverfehler; Einheit umbenannt, Code bleibt | 3 / 0 / 0 |
| Backend-Tests mit SQLite | `cd backend && pytest` | bestanden (mit Handbuch-, Rechte- und Endpunktprüfung) | 918 / 16 / 0 |
| Backend-Tests mit PostgreSQL 16 (lokal) | wie oben mit `LH_TEST_DATABASE_URL` | bestanden bis auf die Prüfung auf PostgreSQL 17 in `test_migrated_schema_matches_source` (lokal läuft 16) | 930 / 3 / 1 |
| Lint und Format im Backend | `ruff check . && ruff format --check .` | bestanden | – |
| Frontend: Typprüfung, Lint, Tests, Build | `npx tsc --noEmit && npm run lint && npx vitest run && npm run build` | bestanden; neu `kataloge.test.tsx` (Reiter mit Tastatur, Umbenennen mit Übernehmen, Kennung leeren, ohne Recht kein „Ändern“, Fehlermeldung des Servers bleibt mit Eingabe stehen) und in `rechnungen.test.tsx` die Vorschau während der Eingabe ohne Speichern | 310 / 0 / 0 |
| Browser-Tests mit frischer Datenbank (lokal) | `npx playwright test` | bestanden; neu: Zahlungsbedingung umbenennen, vorhandener Name abgelehnt, Barrierefreiheit beim Ändern und in den Reitern Lager und Fibu | 122 / 0 / 0 |
| CI (PostgreSQL 17, SQLite, Frontend, Browser) | GitHub Actions | bestanden; Backend SQLite 918 / 16 / 0, PostgreSQL 17 931 / 3 / 0 (auch der Schemavergleich), Frontend 310 / 0 / 0, Browser 122 / 0 / 0; Docker-Images, Compose, Probelauf, Trivy und ShellCheck bestanden | – |
| Handbuchbilder | `tools/handbuch-bilder.cjs` | neu: Einheiten & Gruppen, Reiter Auftragsbearbeitung beim Ändern; Preisgruppen neu aufgenommen; angesehen, nur Demodaten | – |

### Bekannte Abweichungen und offene Punkte

- Die Berechnung während der Eingabe ist eine Vorschau; gespeichert wird weiterhin erst mit
  „Speichern“. Bei langsamer Verbindung erscheinen die Werte mit kurzer Verzögerung.
- Unverändert offen: M13 (Probeimport der DATEV-Datei), Nr. 85 (e)–(k) und Nr. 86 (e)–(k) zur
  Bestätigung, Nr. 80, Nr. 81, der Deadlock-Fehler bei gleichzeitiger Freigabe eines
  Bestellvorschlags.

---

## Version 0.5.0

| | |
|---|---|
| Version | 0.5.0 |
| Stand | Branch `claude/erp-0.5.0`, Commit `2f8134c` |
| Datum | 17.12.2026 |
| CI-Lauf | [Lauf 50005224453](https://github.com/tomi-w80/VAMIREO.erp/actions/runs/50005224453) – alle 9 Jobs grün (backend, frontend, e2e, images, compose, probelauf, trivy, skripte, handbuch-hinweis) |
| Geprüft von | Claude Code (lokal) |

E-Mail-Texte für Belege und Fibu-Export als DATEV-Buchungsstapel (Nr. 86). Migration 0005.

### Automatische Prüfungen

| Prüfung | Befehl / Ort | Ergebnis | Anzahl (bestanden / übersprungen / fehlgeschlagen) |
|---|---|---|---|
| Neue Tests E-Mail-Texte (SQLite) | `pytest tests/test_erp_mailtexte.py` | bestanden: Vorlagen je Belegart mit Vorschau und Zurücksetzen, unbekannte und fehlende Pflicht-Platzhalter und Zeilenumbrüche im Betreff abgelehnt, Rechte, Versand mit Vorlage und eigenem Text nur für diesen Versand (Vorlage bleibt), Standardtext wie bisher, Vorbelegung nur mit Senderecht, kein Text im Audit-Protokoll | 6 / 0 / 0 |
| Neue Tests Fibu-Export (SQLite) | `pytest tests/test_erp_fibu_export.py` | bestanden: DATEV-Einstellungen, Debitorenkonto und BU-Schlüssel mit Prüfung und Rechten; Exportlauf mit Aufteilung je Gegenkonto, Kostenstelle und Steuersatz bei Rabatt (28,89 / 42,84 / 10,71 €), Kopf, 125 Spalten, Windows-1252 und CRLF, kein doppelter Export, identische Datei beim erneuten Herunterladen, Gutschrift im Haben, Audit ohne Namen; Probleme (fehlendes Debitoren- oder Gegenkonto), Zeitraum in der Zukunft und über das Wirtschaftsjahr abgelehnt, Zurücknehmen, Nummern nicht wiederverwendet | 3 / 0 / 0 |
| Migration 0005 (PostgreSQL 16, lokal) | `alembic upgrade head`, `downgrade 0004`, `upgrade head`; `alembic check` | bestanden, keine Unterschiede zwischen Modellen und Schema | – |
| Backend-Tests mit SQLite | `cd backend && pytest` | bestanden (mit Handbuch-, Rechte- und Endpunktprüfung) | 914 / 16 / 0 |
| Backend-Tests mit PostgreSQL 16 (lokal) | wie oben mit `LH_TEST_DATABASE_URL` | bestanden bis auf die Prüfung auf PostgreSQL 17 in `test_migrated_schema_matches_source` (lokal läuft 16) | 926 / 3 / 1 |
| Lint und Format im Backend | `ruff check . && ruff format --check .` | bestanden | – |
| Frontend: Typprüfung, Lint, Tests, Build | `npx tsc --noEmit && npm run lint && npx vitest run && npm run build` | bestanden; neu `fibu-export.test.tsx` (Versand ohne Änderung, Vorbelegung und geänderter Text, leerer Text sperrt das Senden, Vorlagen der Belegarten; Zeitraum prüfen mit Problemen und Exportlauf, nur Lesen ohne Schaltflächen, Hinweis auf fehlende Einrichtung und Einstellungen speichern, DATEV-BU-Schlüssel) und Debitorenkonto in `kundenstamm.test.tsx`; „?“-Hilfe zeigt auf die neuen Abschnitte | 306 / 0 / 0 |
| Browser-Tests mit frischer Datenbank (lokal) | `npx playwright test` | bestanden; neu: DATEV-Einstellungen speichern und Zeitraum prüfen, Barrierefreiheit von Fibu-Export und E-Mail-Texten | 121 / 0 / 0 |
| CI (PostgreSQL 17, SQLite, Frontend, Browser) | GitHub Actions | bestanden; Backend SQLite 914 / 16 / 0, PostgreSQL 17 927 / 3 / 0 (auch der Schemavergleich), Frontend 306 / 0 / 0, Browser 121 / 0 / 0; Docker-Images, Compose, Probelauf mit Migration 0005, Trivy und ShellCheck bestanden | – |
| Handbuchbilder | `tools/handbuch-bilder.cjs` | neu: Fibu-Export mit Vorschau, E-Mail-Texte für Belege; angesehen, nur Demodaten | – |

### Bekannte Abweichungen und offene Punkte

- Die DATEV-Datei ist gegen das veröffentlichte Format EXTF 700 gebaut und mit Tests geprüft, aber
  noch nicht von einer echten Fibu eingelesen. Das ist Abnahmepunkt M13 (Probeimport durch Fibu
  oder Steuerberatung), bevor die erste echte Datei übergeben wird.
- Festlegungen aus der Umsetzung (Nr. 86 (e)–(k)) stehen zur Bestätigung.
- Der optionale BU-Schlüssel wird ungeprüft übernommen; welcher Schlüssel zu welchem Steuersatz
  gehört, legt die Steuerberatung fest.
- Unverändert offen: Nr. 80, Nr. 81, der Deadlock-Fehler bei gleichzeitiger Freigabe eines
  Bestellvorschlags.

---

## Version 0.4.0

| | |
|---|---|
| Version | 0.4.0 |
| Stand | Branch `claude/erp-0.4.0`, Commit `b65a655` |
| Datum | 16.12.2026 |
| CI-Lauf | [Lauf 49831858567](https://github.com/tomi-w80/VAMIREO.erp/actions/runs/49831858567) – alle 9 Jobs grün (backend, frontend, e2e, images, compose, probelauf, trivy, skripte, handbuch-hinweis) |
| Geprüft von | Claude Code (lokal) |

Inventur (Nr. 85; INV-001 … INV-010, AT-14 … AT-17, AT-21). Migration 0004.

### Automatische Prüfungen

| Prüfung | Befehl / Ort | Ergebnis | Anzahl (bestanden / übersprungen / fehlgeschlagen) |
|---|---|---|---|
| Neue Tests Inventur (SQLite) | `pytest tests/test_erp_inventur.py` | bestanden: Vollinventur über zwei Lager mit Nullbestand (AT-14), Bestand 100 gezählt 96 bucht −4 als Inventurdifferenz (AT-15), Sperre aller Buchungen in Zählung und Prüfung und Aufhebung nach Buchung oder Abbruch (AT-16), doppelte Buchung bucht nicht doppelt (AT-17), Freigabe ohne Recht und durch die zählende Person abgelehnt (AT-21, Vier-Augen), Teilinventur nach Artikelgruppen, Erstinventur als Anfangsbestand, Funde mit neuer Charge, Pflichtkommentar ab Schwelle, Nachzählung, Hinweiswerte, Bericht PDF mit Prüfsumme und CSV, Lagerzuordnung | 20 / 0 / 0 |
| Migration 0004 (PostgreSQL 16, lokal) | `alembic upgrade head`, `downgrade 0003`, `upgrade head`; `alembic check` | bestanden, keine Unterschiede zwischen Modellen und Schema | – |
| Backend-Tests mit SQLite | `cd backend && pytest` | bestanden (mit Handbuch-, Rechte- und Endpunktprüfung) | 889 / 16 / 0 |
| Backend-Tests mit PostgreSQL 16 (lokal) | wie oben mit `LH_TEST_DATABASE_URL` | bestanden bis auf die Prüfung auf PostgreSQL 17 in `test_migrated_schema_matches_source` (lokal läuft 16) | 901 / 3 / 1 |
| Lint und Format im Backend | `ruff check . && ruff format --check .` | bestanden | – |
| Frontend: Typprüfung, Lint, Tests, Build | `npx tsc --noEmit && npm run lint && npx vitest run && npm run build` | bestanden; neu `inventur.test.tsx` (Erfassung ohne Buchbestand, auch in Verpackungseinheiten; Prüfung mit Differenzliste, Nachzählung und Vier-Augen-Hinweis; Bericht als PDF und CSV; Teilinventur nur mit Artikelgruppe; ohne Zählrecht keine neue Inventur; Inventurschwelle); „?“-Hilfe zeigt auf das umbenannte Kapitel 10 und den Abschnitt Inventur | 298 / 0 / 0 |
| Browser-Tests mit frischer Datenbank (lokal) | `npx playwright test` | bestanden; neu: Erstinventur mit zwei Personen (Vier-Augen), Barrierefreiheit von Inventur und Inventurschwelle, Erfassung auf Telefon und Tablet | 116 / 0 / 0 |
| CI (PostgreSQL 17, SQLite, Frontend, Browser) | GitHub Actions | bestanden; Backend SQLite 889 / 16 / 0, PostgreSQL 17 902 / 3 / 0 (auch der Schemavergleich), Frontend 298 / 0 / 0, Browser 116 / 0 / 0; Docker-Images, Compose, Probelauf mit Migration 0004, Trivy und ShellCheck bestanden | – |
| Handbuchbilder | `tools/handbuch-bilder.cjs`, `tools/handbuch_pdfbilder.py` | neu: Inventurliste, Inventur anlegen, Zählung, Ergebnis, Inventurliste (PDF), Inventurbericht (PDF); angesehen, nur Demodaten | – |

### Bekannte Abweichungen und offene Punkte

- Festlegungen aus der Umsetzung (Sperre aller Buchungen, Freigabe und Buchung in einem Schritt,
  Umfang des Snapshots, kein eigenes Exportrecht) stehen zur Bestätigung in Nr. 85 (e)–(k).
- Die Werte im Bericht sind Hinweiswerte, keine Bilanzbewertung.
- Die Inventur auf echten Geräten im Lager ist Abnahmepunkt M12 und noch nicht geprüft.
- Unverändert offen: Nr. 80, Nr. 81, der Deadlock-Fehler bei gleichzeitiger Freigabe eines
  Bestellvorschlags.

---

## Version 0.3.2

| | |
|---|---|
| Version | 0.3.2 |
| Stand | Branch `claude/erp-0.3.2`, Commit `54d8cf0` |
| Datum | 16.12.2026 |
| CI-Lauf | [Lauf 49764538286](https://github.com/tomi-w80/VAMIREO.erp/actions/runs/49764538286) – alle 9 Jobs grün (backend, frontend, e2e, images, compose, probelauf, trivy, skripte, handbuch-hinweis) |
| Geprüft von | Claude Code (lokal) |

Standard-Preisgruppe, Gegenkonto und Kostenstelle am Verkaufspreis (Nr. 84). Migration 0003.

### Automatische Prüfungen

| Prüfung | Befehl / Ort | Ergebnis | Anzahl (bestanden / übersprungen / fehlgeschlagen) |
|---|---|---|---|
| Neue Tests Preisgruppe und Fibu (SQLite) | `pytest tests/test_erp_preisgruppe_fibu.py` | bestanden: Kunde ohne Preisgruppe bekommt Standardpreis mit Lohnanteil und Hinweistext (brutto, mit Rabatt), Kunde mit eigener Gruppe nicht, Hinweis nennt die Gruppe; Standard nur für aktive Verkaufsgruppen und nur mit Katalogrecht, höchstens eine, Audit; Fibu-Felder nur am Verkaufspreis und nur gültige Zeichen; Rechnung übernimmt, ändert, schreibt fest (409 nach dem Ausgeben), Gutschrift übernimmt; Rechnung aus Lieferschein übernimmt | 5 / 0 / 0 |
| Migration 0003 (PostgreSQL 16, lokal) | `alembic upgrade head`, `downgrade 0002`, `upgrade head` | bestanden; „Kundenpreis“ aus den Grunddaten ist danach Standard, die übrigen Gruppen nicht | – |
| Backend-Tests mit SQLite | `cd backend && pytest` | bestanden (mit Handbuch-, Rechte- und Endpunktprüfung); fünf Versionsprüfungen schlugen im Gesamtlauf fehl, weil `VERSION` und Handbücher während des Laufs geändert wurden, und sind danach einzeln bestanden | 852 / 16 / 0 |
| Backend-Tests mit PostgreSQL 16 (lokal) | wie oben mit `LH_TEST_DATABASE_URL` | bestanden bis auf die Prüfung auf PostgreSQL 17 in `test_migrated_schema_matches_source` (lokal läuft 16); fünf Versionsprüfungen wie bei SQLite einzeln wiederholt | 864 / 3 / 1 |
| Lint und Format im Backend | `ruff check . && ruff format --check .` | bestanden | – |
| Frontend: Typprüfung, Lint, Tests, Build | `npx tsc --noEmit && npm run lint && npx vitest run && npm run build` | bestanden; neu `preisgruppe-fibu.test.tsx` (Standard setzen, ohne Katalogrecht keine Schaltflächen, Fibu nur beim Verkaufspreis), erweitert `rechnungen.test.tsx` und `arbeitsgruppen.test.tsx` | 292 / 0 / 0 |
| Browser-Tests mit frischer Datenbank (lokal) | `npx playwright test` | bestanden, auch Barrierefreiheit der geänderten Masken | 107 / 0 / 0 |
| CI (PostgreSQL 17, SQLite, Frontend, Browser) | GitHub Actions | bestanden; Backend SQLite 852 / 16 / 0, PostgreSQL 17 865 / 3 / 0 (auch der Schemavergleich), Frontend 292 / 0 / 0, Browser 107 / 0 / 0; Docker-Images, Compose, Probelauf mit Migration 0003, Trivy und ShellCheck bestanden | – |
| Handbuchbilder | `tools/handbuch-bilder.cjs` | „Preise“, „Rechnungsentwurf“, „Rechnung aus Lieferscheinen“ neu, „Preisgruppen“ neu; angesehen, nur Demodaten | – |

### Bekannte Abweichungen und offene Punkte

- Der Export der Rechnungen an die Fibu selbst ist noch nicht gebaut; Format und Zielsystem sind
  offen (Nr. 84).
- Unverändert offen: Nr. 80, Nr. 81, der Deadlock-Fehler bei gleichzeitiger Freigabe eines
  Bestellvorschlags.

---

## Version 0.3.1

| | |
|---|---|
| Version | 0.3.1 |
| Stand | Branch `claude/erp-0.3.1`, Commit `69116fc` |
| Datum | 16.12.2026 |
| CI-Lauf | [Lauf 49751779568](https://github.com/tomi-w80/VAMIREO.erp/actions/runs/49751779568) – alle 9 Jobs grün (backend, frontend, e2e, images, compose, probelauf, trivy, skripte, handbuch-hinweis) |
| Geprüft von | Claude Code (lokal) |

ERP-Daten der Probezeit entfernen, Einstellungen behalten (Nr. 83). Keine Schemaänderung.

### Automatische Prüfungen

| Prüfung | Befehl / Ort | Ergebnis | Anzahl (bestanden / übersprungen / fehlgeschlagen) |
|---|---|---|---|
| Neue Tests ERP-Daten entfernen (SQLite) | `pytest tests/test_fachdaten.py` | bestanden; der Test mit belegter Datenbank läuft nur auf PostgreSQL | 6 / 1 / 0 |
| Neue Tests ERP-Daten entfernen (PostgreSQL 16, lokal) | wie oben mit `LH_TEST_DATABASE_URL` | bestanden: Vorschau ändert nichts, alle ERP-Tabellen außer den Katalogen leer, Firmendaten und Lieferpapier-Dateien entfernt, Demokonten gelöscht (Anmeldung 401), Kataloge, Fachbereiche, Rollen, Einstellungen, Profilfoto und Logo erhalten, Audit nur mit Anzahlen, zweiter Lauf ohne Fehler, Demokonto mit Verweis gesperrt, belegte Tabelle führt nach dem Zeitlimit zum Abbruch ohne Änderung | 7 / 0 / 0 |
| Backend-Tests mit SQLite | `cd backend && pytest` | bestanden (mit Handbuch-, Rechte- und Endpunktprüfung) | 846 / 16 / 0 |
| Backend-Tests mit PostgreSQL 16 (lokal) | wie oben mit `LH_TEST_DATABASE_URL` | bestanden bis auf die Prüfung auf PostgreSQL 17 in `test_migrated_schema_matches_source` (lokal läuft 16) | 858 / 3 / 1 |
| Lint und Format im Backend | `ruff check . && ruff format --check .` | bestanden | – |
| ShellCheck | `shellcheck -x scripts/fachdaten-entfernen e2e/betrieb/probelauf.sh` | bestanden | – |
| Probelauf mit Docker (neuer Schritt „ERP-Daten entfernen“) | CI, Job `probelauf` | bestanden: falsche Eingabe bricht ohne Änderung ab; mit „LÖSCHEN“ Sicherung vorher, ERP-Tabellen leer, Demokonten entfernt, Kataloge erhalten, Audit-Eintrag | – |

Die Oberfläche ist unverändert; Frontend- und Browser-Tests sind in der CI bestanden.

Das Skript `scripts/fachdaten-entfernen` mit Docker (Rückfrage, Sicherung, Löschen) ist lokal nicht
gelaufen, aber im Probelauf der CI bestanden.

### Bekannte Abweichungen und offene Punkte

- Die Fachbereiche aus den Demodaten (Werkstatt, Rösterei, Verpackung) bleiben und werden bei
  Bedarf von Hand umbenannt oder deaktiviert.
- Unverändert offen: Nr. 80, Nr. 81, der Deadlock-Fehler bei gleichzeitiger Freigabe eines
  Bestellvorschlags, die Korrektur des Basis-DN für VAMIREO.doku, M11, Teil 1 und Teil 3 der Abnahme.

---

## Version 0.3.0

| | |
|---|---|
| Version | 0.3.0 |
| Stand | Branch `claude/erp-0.3.0`, Commit `f2b2894` |
| Datum | 16.12.2026 |
| CI-Lauf | [49735051722](https://github.com/tomi-w80/VAMIREO.erp/actions/runs/49735051722): alle 9 Jobs bestanden (skripte, trivy, backend, handbuch-hinweis, frontend, images, probelauf, compose, e2e) |
| Geprüft von | Claude Code (lokal und CI) |

Begleitpapiere zur Rechnung (Nr. 82). Schemaänderung: Migration 0002 mit der Tabelle
`erp_invoice_attachments` (lokal auf PostgreSQL 16 hin und zurück geprüft: `alembic downgrade 0001`,
`alembic upgrade head`).

### Automatische Prüfungen

| Prüfung | Befehl / Ort | Ergebnis | Anzahl (bestanden / übersprungen / fehlgeschlagen) |
|---|---|---|---|
| Neue Tests Begleitpapiere (Backend) | `pytest tests/test_erp_begleitpapiere.py` | bestanden: Hochladen, Reihenfolge, Entfernen, Festschreiben beim Ausgeben (danach 409), Kennungen `RE-…-A01` als BG-24 in der ZUGFeRD-XML ohne eingebettete Datei, Einbetten der gespeicherten Datei in die XRechnung, Reihenfolge der Mailanhänge und Mailtext, Rechte (Lesen für Lagerleitung, ERP-Administration, Revision; 403 für Lager) und Objektprüfung (404 bei fremder Rechnung), abgelehnte Dateitypen (exe, umbenannt, PDF mit JavaScript, docx), Virusfund ohne Dateinamen im Audit-Protokoll, Virenprüfung nicht erreichbar (503), Grenzen (Anzahl, je Datei 413, zusammen 413, Ausgeben bei zu großer Mail bleibt Entwurf), Löschen des Entwurfs entfernt die Begleitpapiere, Rechnung ohne Begleitpapiere ohne BG-24 | 8 / 0 / 0 |
| Neue Tests Begleitpapiere (Oberfläche) | `src/erp/rechnungen.test.tsx`, `src/format.test.ts` | bestanden: mehrere Dateien mit Fehlermeldung je Datei, Umordnen und Entfernen ohne Verlust ungespeicherter Eingaben, nach dem Ausgeben nur Anzeige mit Kennung und Hinweis im Versand, Abschnitt ausgeblendet ohne Begleitpapiere; Größen mit Dezimalkomma | 6 / 0 / 0 |
| Neuer Browser-Test | `ablaeufe.spec.ts`, „Begleitpapiere an einer Rechnung ohne Lieferschein“ | bestanden: PDF hochgeladen und heruntergeladen, Textdatei abgelehnt, axe ohne Befund, Entfernen | 1 / 0 / 0 |
| Browser-Tests gesamt (lokal) | `npx playwright test` gegen API und `vite preview` | bestanden | 107 / 0 / 0 |
| Backend-Tests mit SQLite | `cd backend && pytest` | bestanden (mit Handbuch-, Rechte- und Endpunktprüfung) | 840 / 15 / 0 |
| Backend-Tests mit PostgreSQL 16 (lokal) | wie oben mit `LH_TEST_DATABASE_URL` | bestanden bis auf die Prüfung auf PostgreSQL 17 in `test_migrated_schema_matches_source` (lokal läuft 16) | 851 / 3 / 1 |
| Lint und Format im Backend | `ruff check . && ruff format --check .` | bestanden | – |
| Frontend | `npm run lint && npm run typecheck && npx vitest run && npm run build` | bestanden | 288 / 0 / 0 |
| Docker-Images, Compose-Stapel, Probelauf, Trivy, ShellCheck | CI | bestanden im CI-Lauf 49735051722 (Jobs images, compose, probelauf, trivy, skripte); Backend dort auf PostgreSQL 17 mit Migration 0002, Browser-Tests mit ClamAV | – |

Neues Handbuchbild `rechnung-begleitpapiere.jpg` (Benutzerhandbuch Kapitel 18) mit
`tools/handbuch-bilder.cjs` (Schritt `rechnung-begleitpapiere`, erfundene Dateien) aufgenommen und
angesehen; `rechnung-aus-lieferscheinen.jpg` und `rechnung-entwurf.jpg` im selben Lauf neu
aufgenommen.

Nicht geprüft: Versand mit großen Anhängen über einen echten Mailserver und die Darstellung der
Anlagen in E-Rechnungs-Software beim Empfänger – das ist M11 der Abnahme. Die Virenprüfung mit
ClamAV läuft nur in der CI (lokal `LH_MALWARE_SCAN=disabled`; die Ablehnung bei Fund und bei nicht
erreichbarer Prüfung ist mit einem nachgebildeten Scanner getestet).

### Bekannte Abweichungen und offene Punkte

- Gutschriften und Stornorechnungen übernehmen die Begleitpapiere der Rechnung nicht (Nr. 82 e).
- Unverändert offen: Nr. 80, Nr. 81, der Deadlock-Fehler bei gleichzeitiger Freigabe eines
  Bestellvorschlags, die Korrektur des Basis-DN für VAMIREO.doku, Teil 1 und Teil 3 der Abnahme.

---

## Version 0.2.2

| | |
|---|---|
| Version | 0.2.2 |
| Stand | Branch `claude/erp-0.2.2`, Commit `599fa4d` |
| Datum | 15.12.2026 |
| CI-Lauf | [49557307876](https://github.com/tomi-w80/VAMIREO.erp/actions/runs/49557307876): alle 9 Jobs bestanden (skripte, trivy, backend, handbuch-hinweis, frontend, images, probelauf, compose, e2e) |
| Geprüft von | Claude Code (lokal und CI) |

Korrekturen aus der Abnahme auf dem Server: Ohne Verbindung gab es keinen Hinweis (M6), ein doppelt
eingetragener Variablenname in `LH_KERBEROS_SERVICE_PRINCIPAL` fiel erst im Selbsttest auf, und ohne
die Rolle Verzeichnisadministration fehlte der Bereich Windows-Anmeldung ohne Erklärung (M4). Keine
Schemaänderung.

### Automatische Prüfungen

| Prüfung | Befehl / Ort | Ergebnis | Anzahl (bestanden / übersprungen / fehlgeschlagen) |
|---|---|---|---|
| Neue Tests Verbindung | `src/pwa/connection.test.tsx` | bestanden: Netzfehler setzt den Zustand, Fehlerantwort des Servers (403) nicht; Antwort hebt ihn auf; Meldungen des Browsers; Hinweis erscheint und verschwindet nach „Erneut prüfen“, bleibt bei weiter fehlender Verbindung; Start ohne Verbindung zeigt „Keine Verbindung“ statt der Anmeldung, ohne zusätzlichen Balken; nach „Erneut versuchen“ die Anmeldung; ohne Anmeldung kein Fehlalarm | 10 / 0 / 0 |
| Neue Tests Verzeichnisadministration | `AdminDirectory.test.tsx` | bestanden: Hinweis mit `grant-directory-admin` ohne die Rolle; mit der Rolle die Einrichtung statt des Hinweises | 2 / 0 / 0 |
| Neue Tests Dienstprinzipal | `pytest tests/test_kerberos_prinzipal.py` | bestanden: gültige und leere Werte; abgelehnt werden doppelter Variablenname, Anführungszeichen, Leerzeichen, fehlender Bereich, fehlendes `HTTP/`, Platzhalter; Startprüfung nennt Variable und Form | 14 / 0 / 0 |
| Neue Browser-Tests | `mobil.spec.ts`, „ohne Verbindung“, Telefon und Tablet, gegen den fertigen Build mit Service Worker | bestanden: Hinweis bei abgeschaltetem Netz (mit axe und ohne waagerechtes Scrollen) und Verschwinden nach dem Wiederverbinden; Neuladen ohne Netz zeigt „Keine Verbindung“ | 4 / 0 / 0 |
| Browser-Tests gesamt (lokal) | `npx playwright test` gegen API und `vite preview` | bestanden | 106 / 0 / 0 |
| Backend-Tests mit SQLite | `cd backend && pytest` | bestanden (mit Handbuch-, Rechte- und Endpunktprüfung) | 828 / 15 / 0 |
| Backend-Tests mit PostgreSQL 16 (lokal) | wie oben mit `LH_TEST_DATABASE_URL` | bestanden bis auf die Prüfung auf PostgreSQL 17 in `test_migrated_schema_matches_source` (lokal läuft 16) | 839 / 3 / 1 |
| Lint und Format im Backend | `ruff check . && ruff format --check .` | bestanden | – |
| Frontend | `npm run lint && npm run typecheck && npx vitest run && npm run build` | bestanden | 282 / 0 / 0 |
| Docker-Images, Compose-Stapel, Probelauf, Trivy, ShellCheck | CI | bestanden im CI-Lauf 49557307876 (Jobs images, compose, probelauf, trivy, skripte) | – |

Neues Handbuchbild `keine-verbindung.jpg` (Benutzerhandbuch Kapitel 5) mit `tools/handbuch-bilder.cjs`
(Schritt `keine-verbindung`) aus den Handbuch-Demodaten aufgenommen und angesehen. In zwei Testdateien
(`test_ad_anmeldung.py`, `AdminDirectory.test.tsx`) stehen jetzt synthetische Domänennamen
(`beispiel.local`).

Im ersten CI-Lauf ist der Test „speichert eine Handmenge“ im Bestellvorschlag einmal fehlgeschlagen:
Ein Effekt beim ersten Anzeigen der Zeile konnte eine sehr schnell eingegebene Menge wieder leeren
(Code aus 0.37.5, ebenso in der Planung). Behoben, indem das Feld die gespeicherte Menge nur noch bei
einer Änderung übernimmt; neuer Test „übernimmt die gespeicherte Handmenge nach dem Neuladen“.

Nicht geprüft: das Verhalten auf echten Geräten (Android, iOS, PC) im Flugmodus – das bleibt M6 der
Abnahme.

### Bekannte Abweichungen und offene Punkte

- Die Korrektur des Basis-DN aus 0.2.1 steht für VAMIREO.doku noch aus.
- Unverändert offen: Nr. 80, Nr. 81, der Deadlock-Fehler bei gleichzeitiger Freigabe eines
  Bestellvorschlags, Teil 1 und Teil 3 der Abnahme.

---

## Version 0.2.1

| | |
|---|---|
| Version | 0.2.1 |
| Stand | Branch `claude/erp-0.2.1`, Code-Stand `c8af85f` |
| Datum | 15.12.2026 |
| CI-Lauf | [49510939370](https://github.com/tomi-w80/VAMIREO.erp/actions/runs/49510939370) zu Pull Request #5: alle 9 Jobs grün – Backend SQLite 814/15/0, PostgreSQL 17 826/3/0, Browser-Tests 102 bestanden, Images, Compose, Probelauf, Trivy, ShellCheck ohne Befund |
| Geprüft von | Claude Code (lokal) |

Korrektur aus der Probeinstallation: Stand in `LH_LDAP_BASE_DN` der Domänenname statt eines DN,
brach die Seite Verzeichnisdienst mit „Serverfehler“ ab (`LDAPInvalidDnError` aus ldap3 wurde nicht
abgefangen). Jetzt prüft die Startprüfung Basis-DN und Gruppen-DN, und Fehler bei der Suche im
Verzeichnis erscheinen als Meldung mit den zu prüfenden Einstellungen. Keine Schemaänderung,
keine Änderung an der Oberfläche.

### Automatische Prüfungen

| Prüfung | Befehl / Ort | Ergebnis | Anzahl (bestanden / übersprungen / fehlgeschlagen) |
|---|---|---|---|
| Neue Tests | `pytest tests/test_ldap_dn.py` und `test_falscher_basis_dn_zeigt_meldung_statt_serverfehler` | bestanden: gültige und ungültige Basis- und Gruppen-DN, Startprüfung mit Meldung ohne Geheimnisse, Suche mit Fehler bei `members`, `check` und `find`, API antwortet mit 502 und Meldung statt 500 | 17 / 0 / 0 |
| Backend-Tests mit SQLite | `cd backend && pytest` | bestanden (mit Handbuch-, Rechte- und Endpunktprüfung); vollständige Wiederholung mit Rückgabewert 0 | 814 / 15 / 0 |
| Backend-Tests mit PostgreSQL 16 (lokal) | wie oben mit `LH_TEST_DATABASE_URL` | bestanden bis auf die Prüfung auf PostgreSQL 17 in `test_migrated_schema_matches_source` (lokal läuft 16); ein erster Lauf brach ab, weil die lokale Datenbank zwischendurch ausfiel, und wurde wiederholt | 825 / 3 / 1 |
| Lint und Format im Backend | `ruff check . && ruff format --check .` | bestanden | – |
| Frontend | unverändert | nicht erneut gelaufen | – |
| Docker-Images, Compose-Stapel, Probelauf, Browser-Tests, Trivy, ShellCheck | CI | bestanden (Lauf 49510939370) | – |

Die Anmeldung gegen das echte AD der Einrichtung ist damit nicht geprüft; das bleibt Teil der
Abnahme (M3).

### Bekannte Abweichungen und offene Punkte

- Derselbe Fehler steckt in VAMIREO.doku (gleicher Code); dort folgt die Korrektur getrennt.
- Unverändert offen aus 0.2.0: Nr. 80, Nr. 81, der Deadlock-Fehler bei gleichzeitiger Freigabe
  eines Bestellvorschlags und die Abnahme.

---

## Version 0.2.0

| | |
|---|---|
| Version | 0.2.0 |
| Stand | Branch `claude/erp-0.2.0`, Pull Request [#2](https://github.com/tomi-w80/VAMIREO.erp/pull/2) |
| Datum | 15.12.2026 |
| CI-Lauf | [Lauf 49487690462](https://github.com/tomi-w80/VAMIREO.erp/actions/runs/49487690462) auf `238e88a`: alle 9 Jobs grün. Backend mit SQLite 797 / 15 / 0, mit PostgreSQL 17 und Test-KDC 809 / 3 / 0; Browser-Tests im Compose-Stapel 102 bestanden; Images, Compose, Probelauf (Installation 42 s, Wiederherstellung 25 s), Trivy und ShellCheck ohne Befund |
| Geprüft von | Claude Code (lokal) |

Handbuchbilder aus VAMIREO.erp selbst, Werkzeuge dafür in `tools/`, ungenutzte Reste aus doku
entfernt, Browser-Tests für alle ERP-Masken. Keine neuen Funktionen, keine Schemaänderung.
Drei Backend-Tests weniger als in 0.1.0, weil die Tests der entfernten CSV-Funktionen aus doku
entfallen und durch Tests der verbleibenden Hilfen ersetzt sind.

### Automatische Prüfungen

| Prüfung | Befehl / Ort | Ergebnis | Anzahl (bestanden / übersprungen / fehlgeschlagen) |
|---|---|---|---|
| Backend-Tests mit SQLite | `cd backend && pytest` | bestanden (mit Handbuch-, Rechte- und Endpunktprüfung) | 797 / 15 / 0 |
| Backend-Tests mit PostgreSQL 16 (lokal) | wie oben mit `LH_TEST_DATABASE_URL` | bestanden bis auf die Prüfung auf PostgreSQL 17 in `test_migrated_schema_matches_source` (lokal läuft 16) | 808 / 3 / 1 |
| Lint und Format im Backend und in `tools/` | `ruff check . ../tools && ruff format --check . ../tools` | bestanden | – |
| Frontend-Tests | `npm test` | bestanden (39 Testdateien) | 269 / 0 / 0 |
| Lint, Typprüfung, Build im Frontend | `npm run lint && npm run typecheck && npm run build` | bestanden; Build nur mit dem bekannten Hinweis zur Größe eines Bündels | – |
| Browser-Tests mit axe (lokal, ohne Proxy) | `e2e/browser`, Playwright, frische Datenbank mit `seed-demo` | bestanden | 102 / 0 / 0 |
| Docker-Images, Compose-Stapel, Probelauf, Trivy, ShellCheck | CI-Jobs `images`, `compose`, `probelauf`, `e2e`, `trivy`, `skripte` | lokal nicht gelaufen (kein Docker); in der CI bestanden, siehe CI-Lauf oben | – |

Neu in den Browser-Tests (`ablaeufe.spec.ts`, `barrierefreiheit.spec.ts`):

- axe-Prüfung aller ERP-Masken der Lagerleitung, der Auftragsbearbeitung und der
  ERP-Administration, hell und dunkel (vorher nur die Masken des Lagers).
- Fachbereich anlegen und doppelt anlegen (Fehlermeldung, auch mit axe geprüft).
- Lager sieht in der Navigation keine ERP-Einstellungen, Angebote, Aufträge und Rechnungen, aber
  Lieferscheine.
- default deny am Server: Angebote, Rechnungen, Formulare und Fachbereiche antworten dem Lager
  mit 403, Artikel ohne Anmeldung mit 401.

### Handbuchbilder

Alle 66 Bilder in `docs/bilder/` sind mit `tools/handbuch_demodaten.py`,
`tools/handbuch-bilder.cjs` und `tools/handbuch_pdfbilder.py` aus VAMIREO.erp 0.2.0 neu
aufgenommen (nur Demodaten, Ablauf in `tools/README.md`). Neu sind 13 Bilder zu Anmeldung,
Windows-Anmeldung, Zwei-Faktor, Handbuch, Fachbereichen und sys-Bereich. Jedes Bild ist vor dem
Einchecken angesehen worden. `vamireo-bedeutung.jpg` ist eine Grafik und unverändert.

### Entfernt

- 20 ungenutzte Symbole und rund 220 ungenutzte Stilregeln aus doku (Stylesheet 75 KB → 55 KB).
- Ungenutzte CSV-Funktionen aus doku in `backend/app/stammdaten/csv_parser.py`; die verbleibenden
  Hilfen (Zeichensatz, Trennzeichen, Spaltenköpfe) haben eigene Tests.

### Behoben

- Die vorbelegten App-Links nannten VAMIREO.erp selbst statt VAMIREO.doku.

### Bekannte Abweichungen und offene Punkte

- Unverändert offen aus 0.1.0: Nr. 80, Nr. 81 und der Deadlock-Fehler bei gleichzeitiger
  Freigabe eines Bestellvorschlags auf PostgreSQL.
- PostgreSQL 17 läuft nur in der CI; die Prüfung auf Version 17 schlägt lokal erwartungsgemäß fehl.
- Abnahme nach [`ABNAHME.md`](ABNAHME.md) steht aus (geplant 23.12. und 28.–30.12.2026).

---

## Version 0.1.0

| | |
|---|---|
| Version | 0.1.0 |
| Stand | Branch `claude/erp-0.1.0`, Pull Request [#1](https://github.com/tomi-w80/VAMIREO.erp/pull/1) |
| Datum | 15.12.2026 |
| CI-Lauf | [Lauf 49385295836](https://github.com/tomi-w80/VAMIREO.erp/actions/runs/49385295836) auf `b2569d7`: alle 9 Jobs grün. Backend mit SQLite 800 / 15 / 0, mit PostgreSQL 17 und Test-KDC 812 / 3 / 0; Browser-Tests im Compose-Stapel 50 bestanden; Images, Compose, Probelauf (Installation 41 s, Wiederherstellung 25 s), Trivy und ShellCheck ohne Befund |
| Geprüft von | Claude Code (lokal) |

Erste Fassung von VAMIREO.erp als eigenständige Anwendung (ADR 0021, Nr. 79): ERP-Fachteil aus
VAMIREO 0.37.5 ohne neue Funktionen, Grundausstattung (Anmeldung, sys, Betrieb) aus
VAMIREO.doku 0.5.5, eine Grundmigration, leerer Start ohne Datenübernahme.

### Automatische Prüfungen

| Prüfung | Befehl / Ort | Ergebnis | Anzahl (bestanden / übersprungen / fehlgeschlagen) |
|---|---|---|---|
| Backend-Tests mit SQLite | `cd backend && pytest` | bestanden (mit Handbuch-, Rechte- und Endpunktprüfung) | 800 / 15 / 0 |
| Backend-Tests mit PostgreSQL 16 (lokal) | wie oben mit `LH_TEST_DATABASE_URL` | bestanden bis auf die Prüfung auf PostgreSQL 17 in `test_migrated_schema_matches_source` (lokal läuft 16); der Schemavergleich selbst ist durchgelaufen | 811 / 3 / 1 |
| Nachlauf nach letzten Änderungen | `pytest tests/test_startpruefung.py tests/test_kerberos.py tests/test_handbuch.py tests/test_grundschema.py tests/test_proxy_header.py` | bestanden | 68 / 2 / 0 |
| Lint und Format im Backend | `ruff check . && ruff format --check .` | bestanden | – |
| Frontend-Tests | `npm test` | bestanden (39 Testdateien) | 269 / 0 / 0 |
| Lint, Typprüfung, Build im Frontend | `npm run lint && npm run typecheck && npm run build` | bestanden; Build nur mit dem bekannten Hinweis zur Größe eines Bündels | – |
| Browser-Tests mit axe (lokal, ohne Proxy) | `e2e/browser`, Playwright | bestanden (vor den letzten Textänderungen) | 50 / 0 / 0 |
| Docker-Images, Compose-Stapel, Probelauf, Trivy, ShellCheck | CI-Jobs `images`, `compose`, `probelauf`, `e2e`, `trivy`, `skripte` | lokal nicht gelaufen (kein Docker); in der CI bestanden, siehe CI-Lauf oben | – |

### Korrekturen aus den ersten CI-Läufen

- Lauf 49377866844: Die Grunddaten der Grundmigration (`backend/migrations/grunddaten_erp_0_37_5.sql`)
  fehlten im Repository, weil `.gitignore` alle SQL-Dateien ausschloss. Datei eingecheckt, Ausnahme
  ergänzt (`0aaa7b6`).
- Lauf 49380085106: Der Probelauf erwartete Artikel und Partner aus `seed-demo`, das in VAMIREO.erp
  nur Konten und Fachbereiche anlegt. Der Probelauf legt jetzt einen synthetischen Artikel und
  Lieferanten (Nummer `0815`) selbst an (`b2569d7`); vorher lokal gegen eine laufende API geprüft.

### Handbuchbilder

Die 54 Bilder in `docs/bilder/` stammen aus dem Handbuch von VAMIREO 0.37.5 (Demodaten). Masken,
die sich durch die Grundausstattung geändert haben (sys-Bereich, Anmeldung, Navigationsfarbe),
zeigen dort noch den alten Stand. Neue Aufnahmen mit eigenem Werkzeug folgen mit 0.2.0
(erledigt, siehe oben).

### Bekannte Abweichungen und offene Punkte

- PostgreSQL 17 läuft nur in der CI; lokal steht PostgreSQL 16 zur Verfügung. Die Prüfung auf
  Version 17 schlägt lokal deshalb erwartungsgemäß fehl.
- Nr. 80: „Zuordnungen kopieren“ überträgt keine Lagergruppen und Lager, weil die
  Systemadministration keine ERP-Rechte hat. Unverändert aus 0.37.5 übernommen, Entscheidung offen.
- Nr. 81: Lieferpapiere sind mit „Einkauf ansehen“ unabhängig von der Lagerzuordnung sichtbar.
  Unverändert übernommen, Entscheidung offen.
- Im Frontend liegen noch ungenutzte Stile und Symbole aus doku (z. B. Kacheln „Meine Klienten“,
  Diktat). Sie werden nicht angezeigt und werden mit 0.2.0 entfernt (erledigt, siehe oben).
- Im Test `test_parallele_freigabe_und_pruefung` (gleichzeitige Freigabe eines Bestellvorschlags)
  bricht auf PostgreSQL einer der Aufrufe mit einem Deadlock-Fehler der Datenbank ab. Das Ergebnis
  bleibt richtig (genau eine Bestellung, Test bestanden), im Betrieb sähe die zweite Person aber
  eine allgemeine Fehlermeldung statt eines Hinweises. Der Code ist unverändert aus 0.37.5; ob es
  dort ebenso auftritt, ist nicht erneut geprüft. Kandidat für eine Korrektur nach 1.0.0.
- Abnahme nach [`ABNAHME.md`](ABNAHME.md) steht aus (geplant 23.12. und 28.–30.12.2026).
