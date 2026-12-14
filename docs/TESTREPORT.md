# Testreport

Ehrlicher Testreport nach TA §13: Hier steht nur, was tatsächlich gelaufen ist. Nicht
ausgeführte oder noch nicht vorhandene Prüfungen werden als solche benannt. Was wo geprüft wird,
beschreibt der [`TESTPLAN.md`](TESTPLAN.md).

Die Testreports der Herkunftsversionen stehen in den jeweiligen Repositories: VAMIREO 0.37.5
(ERP-Fachteil) und VAMIREO.doku 0.5.5 (Grundausstattung).

---

## Version 0.1.0

| | |
|---|---|
| Version | 0.1.0 |
| Stand | Branch `claude/erp-0.1.0` |
| Datum | 15.12.2026 |
| CI-Lauf | noch nicht gelaufen – die CI startet mit dem Pull Request |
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
| Docker-Images, Compose-Stapel, Probelauf, Trivy | CI-Jobs `images`, `compose`, `probelauf`, `e2e` | **nicht lokal gelaufen** (kein Docker in der Arbeitsumgebung); prüft erst die CI | – |
| ShellCheck | CI-Job `skripte` | nicht lokal gelaufen | – |

### Handbuchbilder

Die 54 Bilder in `docs/bilder/` stammen aus dem Handbuch von VAMIREO 0.37.5 (Demodaten). Masken,
die sich durch die Grundausstattung geändert haben (sys-Bereich, Anmeldung, Navigationsfarbe),
zeigen dort noch den alten Stand. Neue Aufnahmen mit eigenem Werkzeug folgen mit 0.2.0.

### Bekannte Abweichungen und offene Punkte

- PostgreSQL 17 läuft nur in der CI; lokal steht PostgreSQL 16 zur Verfügung. Die Prüfung auf
  Version 17 schlägt lokal deshalb erwartungsgemäß fehl.
- Nr. 80: „Zuordnungen kopieren“ überträgt keine Lagergruppen und Lager, weil die
  Systemadministration keine ERP-Rechte hat. Unverändert aus 0.37.5 übernommen, Entscheidung offen.
- Nr. 81: Lieferpapiere sind mit „Einkauf ansehen“ unabhängig von der Lagerzuordnung sichtbar.
  Unverändert übernommen, Entscheidung offen.
- Im Frontend liegen noch ungenutzte Stile und Symbole aus doku (z. B. Kacheln „Meine Klienten“,
  Diktat). Sie werden nicht angezeigt und werden mit 0.2.0 entfernt.
- Im Test `test_parallele_freigabe_und_pruefung` (gleichzeitige Freigabe eines Bestellvorschlags)
  bricht auf PostgreSQL einer der Aufrufe mit einem Deadlock-Fehler der Datenbank ab. Das Ergebnis
  bleibt richtig (genau eine Bestellung, Test bestanden), im Betrieb sähe die zweite Person aber
  eine allgemeine Fehlermeldung statt eines Hinweises. Der Code ist unverändert aus 0.37.5; ob es
  dort ebenso auftritt, ist nicht erneut geprüft. Kandidat für eine Korrektur nach 1.0.0.
- Abnahme nach [`ABNAHME.md`](ABNAHME.md) steht aus (geplant 23.12. und 28.–30.12.2026).
