# VAMIREO.erp – Ist-Analyse (P0)

Stand: 17.11.2026 · Grundlage: Repository auf `main` (Version 0.17.0), `docs/erp/pflichtenheft.md` (v1.2)

Diese Analyse beschreibt, was in VAMIREO **tatsächlich vorhanden** ist, und wo das
ERP-Pflichtenheft davon abweicht. Sie ändert keinen Code und keine Daten.

## 1. Was vorhanden ist

### 1.1 Aufbau

VAMIREO ist ein **modularer Monolith**, kein Verbund mehrerer Dienste:

| Baustein | Ist-Stand |
|---|---|
| Backend | eine FastAPI-Anwendung (`apps/backend/app`), Python 3.12, SQLAlchemy 2 |
| Datenbank | eine PostgreSQL-16-Datenbank, 39 Tabellen, eine Alembic-Kette (0001–0015) |
| Oberfläche | eine React-18-/TypeScript-Anwendung (`apps/frontend`), Vite, ohne Router-Bibliothek |
| Betrieb | Docker Compose `vamireo`: `db`, `api`, `web`, `clamav`, `stt` |
| Prüfungen | pytest (SQLite im Speicher und PostgreSQL), ruff, vitest, ESLint, CI auf GitHub |

„VAMIREO.doku“ und „VAMIREO.sys“ sind **Bereiche derselben Anwendung** (Menügruppen und
API-Pfade), keine eigenen Dienste. Einen gemeinsamen Dienst `VAMIREO.sys` im Sinne von
PLAT-002 gibt es nicht; die gemeinsame Identitäts- und Rechtekomponente ist Teil des Backends.

### 1.2 Wiederverwendbare Plattformteile

| Teil | Fundstelle | Für das ERP nutzbar |
|---|---|---|
| Anmeldung, Sitzung, CSRF | `app/auth/` | ja, unverändert (PLAT-002) |
| Benutzer und Rollen | `users`, `user_roles` | ja; Rollenliste muss erweitert werden (§2.2) |
| Rechte je Rolle | `app/permissions.py`, Tabelle `role_permissions` | ja; Katalog um `erp.*` erweitern |
| Prüfprotokoll | `app/audit.py`, Tabelle `audit_events` | ja (nur Metadaten) |
| Fachbereiche | `departments` | ja, als Organisationsbezug |
| Organisation (Name, Logo) | `app_settings` | ja |
| Dateiablage mit Virenprüfung | `app/files/`, Dienst `clamav` | ja, für Prüfanhänge (QA-004) |
| PDF-Berichte | `app/reports/` | ja, als Muster für Exporte |
| CSV-Import mit Vorschau | `app/stammdaten/`, `app/api/imports.py` | ja, als Muster (ART-006) |
| Benachrichtigungen, E-Mail | `app/api/profile.py`, `app/mail/` | ja |
| Navigation, Layout, Darstellung | `App.tsx`, `Sidebar.tsx`, `styles.css` | ja; neuer Menübereich |

### 1.3 Was es nicht gibt

- **Keine AD-/LDAP-Anmeldung.** Vorgesehen sind nur das Feld `auth_source` und die Rolle
  „Verzeichnis-Administration“; angemeldet wird ausschließlich mit lokalen Konten.
- **Keine Mandanten und keine Standorte.** Es gibt eine Organisation mit Fachbereichen und
  Betreuungsgruppen.
- **Keine Mengen- oder Geldrechnung.** Im gesamten Modell kommt kein `NUMERIC` vor.
- **Kein allgemeiner Schutz gegen Doppelbuchungen.** Nur die Offline-Schnelldokumentation hat
  eine Gerätekennung (`client_ref`).
- **Kein neutraler Geschäftspartnerstamm.** Vorhanden sind `contact_persons` (Ärzte,
  gesetzliche Betreuung, Kostenträger) mit Bezug zu Klienten.
- **Kein getestetes Backup-/Restore-Verfahren** und keine Zwei-Faktor-Anmeldung.

## 2. Abweichungen zum Pflichtenheft

### 2.1 Begriffe: „Kunde“

In VAMIREO.doku heißt die Kennung eines Klienten **Kundennummer**. Das ERP braucht
Kunden im kaufmännischen Sinn. Beide dürfen nicht vermischt werden (PARTY-002/003): Die
Tabelle `clients` bleibt unangetastet, das ERP bekommt eigene Geschäftspartner.

### 2.2 Rollen

Das Pflichtenheft nennt elf ERP-Rollen. VAMIREO hat sechs **feste** Rollen; frei anlegbare
Rollen wurden bewusst zurückgestellt (Entscheidung Nr. 26). Rechte je Rolle sind aber schon
per Häkchen einstellbar. Folge: Die ERP-Rollen müssen als weitere feste Rollen ergänzt
werden, oder die zurückgestellten „eigenen Rollen“ werden jetzt umgesetzt (Entscheidung E-02).

Bestehende Rollen dürfen **kein** ERP-Recht automatisch erhalten (PLAT-003). Heute würde die
Organisationsadministration neue Rechte nicht von selbst bekommen; das bleibt so.

### 2.3 Lagerbezogene Rechte

Welche Klienten jemand sieht, regeln Gruppen- und Direktzuordnungen (`app/access.py`). Dieses
Muster passt fachlich auf Lager (AUTH-ERP-003), ist aber auf Klienten zugeschnitten und nicht
wiederverwendbar. Das ERP braucht eine eigene Zuordnung Benutzer ↔ Lager.

### 2.4 Kontaktpersonen sind kein Lieferantenstamm

`contact_persons` enthält personenbezogene Daten aus dem Betreuungszusammenhang, etwa die
gesetzliche Betreuung eines Klienten. Eine gemeinsame Nutzung als Lieferanten- oder
Kundenstamm würde diese Daten für ERP-Rollen sichtbar machen. Empfehlung: getrennter
Geschäftspartnerstamm, kein automatischer Abgleich (Entscheidung E-03).

### 2.5 Schnittstelle zu MICOS

API-004 nennt einen Adapter zu „Micos“. Die Projektregeln verbieten die Übernahme von
MICOS-Code, -Design oder -APIs. Zulässig bleibt der Import neutraler Dateien (CSV) mit
Vorschau. Das ist als Entscheidung E-08 offen.

### 2.6 API-Versionierung

Die vorhandene API ist unversioniert (`/api/...`). API-002 verlangt eine versionierte ERP-API.
Vorschlag: `/api/erp/v1/...`; die bestehenden Pfade bleiben unverändert (PLAT-006).

### 2.7 Tests auf SQLite

Die Tests laufen standardmäßig auf SQLite, in der CI zusätzlich auf PostgreSQL. Für das ERP
reicht SQLite nicht:

- SQLite speichert `NUMERIC` als Gleitkommazahl. Das widerspricht ART-003 und DB-ERP-003.
- Zeilensperren (`SELECT … FOR UPDATE`) gibt es dort nicht. AT-05 (zwei gleichzeitige
  Entnahmen) lässt sich nur auf PostgreSQL prüfen.

Folge: ERP-Tests zu Mengen und Parallelität müssen auf PostgreSQL laufen (Entscheidung E-05).

### 2.8 Rückbau von Migrationen

Die CI führt `alembic downgrade base` aus. ERP-Migrationen müssen deshalb umkehrbar sein;
der Rückbau darf nur ERP-Tabellen entfernen (DB-ERP-002). Auf dem Server wird nie
zurückgebaut, ohne vorher zu sichern.

## 3. Risiken

| Risiko | Bewertung | Gegenmaßnahme |
|---|---|---|
| ERP-Rolle öffnet Zugriff auf Klientendaten | kritisch | eigene Rechte `erp.*`; Regressionstest AT-02 in jeder Stufe |
| ERP-Migration beschädigt Doku-Daten | hoch | eigene Tabellen mit Präfix `erp_`; keine Änderung an bestehenden Tabellen außer neuen Rechtezeilen; CI-Test hoch und runter |
| Falsche Mengen durch Gleitkomma | hoch | `NUMERIC(18,6)` und `Decimal` durchgängig; Tests auf PostgreSQL |
| Doppelbuchung bei Wiederholung oder Gleichzeitigkeit | hoch | Idempotenzschlüssel mit eindeutigem Index, Zeilensperren, Paralleltests |
| Steuerlogik ohne bestätigtes Verfahren | hoch | bis zur Freigabe nur neutrale Mengenjournale (TAX-016) |
| Kein getestetes Restore | hoch | vor Pilot mit echten Beständen nachholen (OPS-002) |
| Umfang | hoch | das Pflichtenheft entspricht einem Vielfachen des bisherigen Systems; Stufen P1–P6 einzeln abnehmen |
| Offline-Modus | mittel | ERP-Buchungen bleiben ausdrücklich ohne Offline-Betrieb |
| Öffentlich erreichbarer Pilotserver | mittel | Zwei-Faktor-Anmeldung vor ERP-Echtbetrieb |

## 4. Datenschutz

- ERP-Rechte geben keinen Zugriff auf `clients`, Dokumentationen, Akten oder Kontaktpersonen.
- Der Geschäftspartnerstamm des ERP enthält nur geschäftlich nötige Angaben (PARTY-001).
- Ein Bezug Klient ↔ Geschäftspartner (PARTY-003) wird in P1 **nicht** gebaut. Er wäre nur
  nötig, wenn Klienten als Abnehmer geführt werden sollen, und braucht eine eigene Freigabe.
- Im Prüfprotokoll stehen wie bisher nur Metadaten, keine Namen oder Inhalte.

## 5. Ergebnis

Das ERP lässt sich als weiteres Modul im bestehenden Monolithen bauen. Ein neuer Stack, ein
zweites Login oder ein Microservice-Umbau sind nicht nötig. Vor dem ersten Code sind die
Entscheidungen E-01 bis E-05 in `entscheidungen.md` zu treffen; die übrigen betreffen
spätere Stufen.
