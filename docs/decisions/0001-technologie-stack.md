# ADR 0001 – Technologie-Stack

> In VAMIREO.erp übernommen aus VAMIREO.doku 0.5.5 (Commit `b204eea`); Nummer beibehalten. Aussagen über VAMIREO.doku gelten sinngemäß für VAMIREO.erp, soweit ADR 0021 nichts anderes sagt.

> Übernommen aus VAMIREO 0.37.5; Nummer beibehalten.

- **Status:** Angenommen (P0)
- **Datum:** 2026-11-09
- **Bezug:** TECH-001, TECH-002, TECH-006, TECH-007, DB-001

## Kontext
Das Pflichtenheft empfiehlt React + TypeScript, Python FastAPI und PostgreSQL, betrieben per Docker Compose auf eigener Linux-VM, ohne Pflichtverbindung zu externen Diensten. Das Projekt wird von einer Person mit wenig Programmiererfahrung gemeinsam mit Claude Code entwickelt.

## Entscheidung
| Schicht | Wahl | Begründung |
|---|---|---|
| Frontend | React 18 + TypeScript, Vite | Verbreitet, gute Typisierung, viele Beispiele; Vite ist schnell und einfach. |
| Backend | Python 3.12 + FastAPI | Gut lesbar für Einsteiger; automatische OpenAPI-Doku (TECH-007); Pydantic-Validierung (SEC-002). |
| ORM / Migration | SQLAlchemy 2 + Alembic | Parametrisierte Abfragen per Default (SEC-002); versionierte Migrationen (TECH-005). |
| Datenbank | PostgreSQL 16 | Referenzielle Integrität, UUIDs, Volltextsuche, `timestamptz` (DB-002). |
| Passwort-Hash | Argon2id (`argon2-cffi`) | AUTH-005. |
| Hintergrundjobs | Zunächst eigener Worker-Container mit DB-gestützter Job-Tabelle (ab P2) | Kein zusätzlicher Broker nötig; Entscheidung für Redis/Celery o. Ä. erst bei Bedarf per ADR. |
| Malware-Scan | ClamAV-Container (ab P4) | Lokal, ohne Cloud (DAT-002). |
| PDF | Serverseitig, Bibliothek in P4 per ADR | |
| Auslieferung | Nginx für statisches Frontend; vorgeschalteter Reverse Proxy für HTTPS | TECH-003. |

## Konsequenzen
- Zwei Sprachen (Python, TypeScript) – akzeptiert, da vom Pflichtenheft vorgegeben.
- Tests: `pytest` (Backend), `vitest` (Frontend), Playwright (E2E, ab P5).
