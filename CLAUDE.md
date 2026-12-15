# Projektregeln für Claude Code

Produkt: **VAMIREO.erp** – Warenwirtschaft als eigenständige Anwendung der VAMIREO-Familie
(ERP-Fachteil aus VAMIREO 0.37.5, Commit `25d33ec`; Grundausstattung aus VAMIREO.doku 0.5.5,
Commit `b204eea`). Lizenz: GPL-3.0-or-later, © Thomas Warnecke.

Fachliche Grundlage: `docs/PFLICHTENHEFT.md` (ERP-Pflichtenheft); Herauslösung: `docs/ANFORDERUNG_HERAUSLOESUNG.md` (HL-…);
gemeinsame technische Anforderungen: `TECHNISCHE_ANFORDERUNGEN_VAMIREO.md` in tomi-w80/VAMIREO.sys (TA-…). Anforderungs-IDs (z. B. AUTH-002, CSV-003) in Commits, Tests und Issues nennen.

## Harte Regeln
- **Niemals echte Personen-, Kunden- oder Klientendaten** verwenden, anfordern oder erzeugen – nur synthetische Daten (z. B. „Monika Meyer“, Kundennummer `0815`).
- **Kundennummern sind Text** (`VARCHAR`), niemals Integer – führende Nullen bleiben erhalten (CSV-002, DB-001).
- **Default deny:** Jeder Endpunkt prüft Authentifizierung **und** objektbezogene Autorisierung serverseitig (AUTH-001, AUTH-010). Die Oberfläche ist keine Zugriffskontrolle.
- **Keine Inhalte in Logs:** Keine Namen, Belegtexte, Bankdaten, Passwörter in Logs/Traces (SEC-003).
- **Keine Secrets im Repo**; nur `.env.example` mit Platzhaltern (TECH-003).
- **Keine Pflicht-Abhängigkeit zu externen Diensten**, keine Telemetrie (TECH-006).
- **Offene Fachfragen nicht erfinden** – in `docs/OFFENE_ENTSCHEIDUNGEN.md` eintragen (Pflichtenheft §16).
- Keine Übernahme von MICOS-Code, -Design oder -APIs (Pflichtenheft §2).

## Arbeitsweise
- Kleine, reviewbare Commits; jede Schemaänderung als Alembic-Migration; zu jeder Änderung positive **und** negative Tests.
- Stack-Änderungen nur per ADR in `docs/decisions/`.
- Version nur in `VERSION`, Änderungen in `CHANGELOG.md` (Keep a Changelog); Software-Info und
  E-Mail-Hinweis lesen beide Dateien (HL-003).
- Unfertige Funktionen nie als fertig darstellen; README-Status aktuell halten.
- **Handbücher** (`docs/BENUTZERHANDBUCH.md` für Anwender, `docs/ADMINISTRATION.md` für Administration und Betrieb; beide werden in der Anwendung angezeigt, HL-406) bei jeder sichtbaren Änderung im selben PR ergänzen: Kapitel anpassen, „Stand: Version …“ setzen und unter „Änderungen“ im Anhang eintragen (Test `test_handbuch.py` prüft die Version). Neue Seiten in `frontend/src/help/context.ts` dem passenden Kapitel zuordnen. Nur beschreiben, was tatsächlich vorhanden ist.
- **Handbuchbilder** gehören dazu: Neue oder geänderte Masken und Belege im selben PR als Bildschirmfoto bzw. PDF-Seite ins Handbuch (`docs/bilder/`, Bildunterschrift mit „(Demodaten)“). Die Werkzeuge dafür kommen mit 0.2.0 nach `tools/` (Ablauf in `tools/README.md`); nur synthetische Daten, jedes Bild vor dem Einchecken ansehen.
- UI-Texte auf Deutsch; Markenlogos in `assets/branding/` (Kopien in `frontend/src/assets/brand/`); Interaktionsfarbe `#0069B4`; Ziel WCAG 2.2 AA.

## Befehle
- Backend-Tests: `cd backend && pytest` (PostgreSQL 17: `LH_TEST_DATABASE_URL=postgresql+psycopg://…`)
- Backend-Lint: `cd backend && ruff check . && ruff format --check .`
- Frontend: `cd frontend && npm run lint && npm run typecheck && npm test && npm run build`
- Entwicklung: `docker compose -f compose.yaml -f compose.dev.yaml --env-file .env up --build`
- Teststapel wie in der CI: `docker compose -f compose.yaml -f compose.test.yaml --env-file .env up -d --build --wait db api proxy`
- Neue Migration: `cd backend && alembic revision -m "beschreibung"` (Grundlage ist `0001` = ERP-Schema von VAMIREO 0.37.5)
