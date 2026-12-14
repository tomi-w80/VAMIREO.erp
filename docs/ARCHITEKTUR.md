# Architektur

Stand: VAMIREO.erp 0.1.0 (15.12.2026). Das Dokument beschreibt, was im Code tatsächlich vorhanden
ist; Geplantes ist als solches gekennzeichnet.

**Herkunft:** VAMIREO.erp ist aus zwei Quellen zusammengesetzt. Die Grundausstattung – Betrieb
hinter nginx, Anmeldung mit Zwei-Faktor, AD und Windows-Anmeldung, Sys-Bereich, E-Mail-Warteschlange,
Betriebsskripte, Handbücher in der Anwendung – stammt aus **VAMIREO.doku 0.5.5**; dessen Fachteil
(Klienten, Dokumentation, Mitteilungen, Spracherkennung, Offline-Erfassung, Übernahme aus VAMIREO)
ist entfernt. Der Fachteil ist der ERP-Teil von **VAMIREO 0.37.5** (Gesamtsystem): Backend
`backend/app/erp/` und `backend/app/api/erp/`, Oberfläche `frontend/src/erp/`.

## 1. Überblick

VAMIREO.erp ist eine eigenständige Webanwendung (React-Oberfläche, FastAPI-Backend,
PostgreSQL) für die Warenwirtschaft von Werkstätten: Lager, Einkauf, Produktion und
Auftragsbearbeitung bis zur Rechnung mit E-Rechnung. Sie läuft als Docker-Compose-Projekt
`vamireo-erp` hinter dem vorhandenen nginx der Einrichtung. Dieser beendet TLS und leitet an den
einzigen veröffentlichten Port weiter. VAMIREO.doku kann auf demselben Host daneben laufen
(eigenes Projekt, Port 8090, Netze 172.30.71/72; [`INSTALLATION.md`](INSTALLATION.md), Abschnitt 11).

```text
 Browser / installierte App (Desktop, Tablet, Smartphone)
        │ HTTPS  (Adresse nur in LH_PUBLIC_URL, z. B. https://erp.vamireo.meine-lebenshilfe.cloud)
        ▼
 nginx der Einrichtung  ← TLS-Zertifikat, HSTS
        │ HTTP an 127.0.0.1:8091 (ERP_BIND:ERP_PORT, einziger veröffentlichter Port)
        ▼
 ┌─────────────────────────── Compose-Projekt "vamireo-erp" ────────────────────────────┐
 │ Netz "edge"                                                                          │
 │   proxy   nginx: Oberfläche (SPA) + Sicherheits-Header, leitet /api/ an api:8000      │
 │      │                                                                               │
 │ Netz "intern" (internal: true, kein Internet, kein Host-Port)                        │
 │      ▼                                                                               │
 │   api     FastAPI (uvicorn)  ──►  db      PostgreSQL 17                              │
 │      │  ├──► clamav   Virenprüfung der Uploads                                       │
 │      │  └──► Volume "files" (/data/files)                                            │
 │   worker  gleiches Image wie api: E-Mail-Warteschlange                               │
 │                                                                                      │
 │ Netz "egress"  (nur api, worker): SMTP, Active Directory                             │
 │ Netz "updates" (nur clamav): Signatur-Updates                                        │
 └──────────────────────────────────────────────────────────────────────────────────────┘
```

## 2. Container (`compose.yaml`)

| Dienst | Aufgabe | Image / Quelle | Netze |
|---|---|---|---|
| `proxy` | nginx mit der gebauten Oberfläche; leitet `/api/` an `api:8000`; setzt die Sicherheits-Header (`frontend/docker/security-headers.conf`); einziger veröffentlichter Port | `vamireo-erp-proxy` aus `frontend/Dockerfile` (Node 22 zum Bauen, `nginx-unprivileged` zur Laufzeit) | `edge`, `intern` (feste Adresse `ERP_PROXY_IP`, Standard `172.30.73.10`) |
| `api` | REST-API unter `/api`; führt beim Start `alembic upgrade head` aus (`backend/docker-entrypoint.sh`) | `vamireo-erp-api` aus `backend/Dockerfile` (Python 3.12) | `intern`, `egress` |
| `worker` | verschickt die Aufträge der E-Mail-Warteschlange (`python -m app.worker`); Healthcheck über ein Lebenszeichen in `/tmp` | wie `api` | `intern`, `egress` |
| `db` | PostgreSQL 17 (`postgres:17-alpine`), Volume `db-data`; **kein** veröffentlichter Port | – | `intern` |
| `clamav` | Virenprüfung der Uploads (ADR 0003); ohne Scanner lehnt die API Uploads ab | `clamav/clamav:1.4` | `intern`, `updates` |

`api` und `worker` laufen mit schreibgeschütztem Dateisystem (`read_only`, nur `/tmp` beschreibbar)
und `no-new-privileges`.

Netze:

| Netz | Eigenschaften | Wer hängt daran |
|---|---|---|
| `intern` | `internal: true` (kein Internet), fester Bereich `ERP_INTERN_SUBNET` (Standard `172.30.73.0/24`) | proxy, api, worker, db, clamav |
| `edge` | nur für den veröffentlichten Port; fester Bereich `ERP_EDGE_SUBNET` (Standard `172.30.74.0/24`), damit die Adresse eines nginx auf demselben Host (Gateway `.1`, Standard für `UPSTREAM_PROXIES`) bekannt ist | proxy |
| `egress` | ausgehende Verbindungen: SMTP (Zugangsdaten, Versionshinweise, Bestellungen und Verkaufsbelege per E-Mail) und AD (Kerberos braucht keine Verbindung zum AD: das Ticket wird mit der Keytab geprüft) | api, worker |
| `updates` | Signatur-Updates des Virenscanners | clamav |

Volumes: `db-data` (Datenbank), `files` (Dateiablage unter `/data/files`), `clamav-db`
(Virensignaturen). Mit dem Projektnamen heißen sie auf dem Host z. B. `vamireo-erp_files`.

Weitere Compose-Dateien: `compose.dev.yaml` (Entwicklung, optional Mailpit) und
`compose.test.yaml` (Teststapel für CI und Probeläufe, Port 8091).

Secret: `kerberos_keytab` aus `secrets/kerberos.keytab` (oder `ERP_KERBEROS_KEYTAB`), im
Container `api` nur lesbar unter `/run/secrets/kerberos.keytab`. Ohne Windows-Anmeldung ist die
Datei leer; `scripts/lib.sh` legt sie bei Bedarf an. Zertifikate für die AD-Verbindung liegen in
`certs/` und sind nur lesbar unter `/etc/vamireo/certs` eingebunden.

### Vertrauen in weitergeleitete Header

- Der Proxy-Container übernimmt die Client-Adresse nur vom vorgeschalteten nginx, dessen Adresse
  in `UPSTREAM_PROXIES` steht (`TRUSTED_PROXIES` im Container, `frontend/docker/15-realip.sh`).
  Einen vom Browser mitgeschickten `X-Forwarded-For` verwirft er.
- Die API wertet `X-Forwarded-*` nur von der Adresse des Proxy-Containers aus
  (`LH_TRUSTED_PROXIES`, an uvicorn `--forwarded-allow-ips` übergeben). Begrenzung der
  Anmeldeversuche und Audit sehen so die echte Client-Adresse (HL-504).
- Ändernde Anfragen mit einem `Origin`, der nicht zu `LH_PUBLIC_URL` passt, weist die API ab
  (`backend/app/core/origin.py`, HL-505).

### Sicherheits-Header

Der Proxy-Container setzt für alle Antworten (`frontend/docker/security-headers.conf`):
`Content-Security-Policy` (`default-src 'self'`, `frame-ancestors 'none'` u. a.),
`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` und
`Permissions-Policy: geolocation=(), microphone=(), camera=(self)`. Die Kamera ist nur für die
eigene Seite freigegeben – für den Kamera-Scan (Abschnitt 4). HSTS setzt nur der nginx der
Einrichtung.

## 3. Backend (`backend/`)

Python 3.12, FastAPI, SQLAlchemy 2, Alembic, psycopg 3, Argon2id, ReportLab und pypdf (PDF),
drafthorse (E-Rechnung), Pillow (Bilder), ldap3 (AD), python-gssapi (Kerberos).

```text
backend/
├── app/
│   ├── main.py            App-Fabrik: Middleware, Router unter /api, Start-Aufgaben
│   ├── models.py          Kerntabellen (Konten, Rollen, Rechte, Sitzungen, Fachbereiche, Protokoll,
│   │                      Einstellungen, E-Mail-Warteschlange, Kerberos) – siehe DATENMODELL.md
│   ├── permissions.py     Rechte-Katalog und Prüfung je Rolle (ADR 0004, ROLLEN_RECHTE.md)
│   ├── accounts.py        Zuordnungen kopieren (Rollen, Lagergruppen, Lager), Löschprüfung von Konten
│   ├── audit.py           Prüfprotokoll, nur Metadaten (SEC-003)
│   ├── changelog.py       Version und Versionshistorie aus VERSION / CHANGELOG.md
│   ├── cli.py             create-admin, reset-2fa, grant-directory-admin, seed-demo, kerberos-test
│   ├── startpruefung.py   Startprüfung von .env und Datenbankzugang (HL-507)
│   ├── worker.py          Worker-Dienst (E-Mail-Warteschlange)
│   ├── api/               HTTP-Router der Grundausstattung, je Bereich eine Datei (s. u.)
│   │   └── erp/           HTTP-Router von VAMIREO.erp unter /api/erp/v1 (s. u.)
│   ├── erp/               Fachlogik von VAMIREO.erp (s. u.) und models.py mit den erp_*-Tabellen
│   ├── auth/              Anmeldung, Sitzungen, CSRF, Rollenprüfung, Zwei-Faktor, AD (LDAP),
│   │                      Abgleich, Kerberos, Anmeldebremse, Regeln für Sys-Rollen
│   ├── core/              Konfiguration (LH_*), Logging, Passwort-Hash und -regeln, Verschlüsselung
│   │                      gespeicherter Geheimnisse, Sicherheits-Header, Herkunftsprüfung
│   ├── db/                Basismodell, Session
│   ├── files/             Uploads: Typprüfung, ClamAV, Ablage (attachments.py); Organisationsdaten und Logo
│   ├── mail/              SMTP-Versand, Einstellungen, Vorlagen, Warteschlange (outbox.py),
│   │                      Zugangsdaten und Versionshinweis
│   ├── reports/           PDF: gemeinsame Bausteine (pdf.py), PDF/A-3 mit eingebetteten Schriften
│   │                      (pdfa.py, fonts/), Geschäftsbriefe (sales_pdf.py), Bestandsliste und
│   │                      Etiketten (erp_pdf.py)
│   └── stammdaten/        CSV-Einlesen (Kodierung, Trennzeichen), Profilfotos
├── migrations/
│   ├── grundschema_erp_0_37_5.sql  Schema-Abzug aus VAMIREO 0.37.5: erp_* und Kerntabellen
│   ├── grunddaten_erp_0_37_5.sql   Grunddaten (Einheiten, Steuersätze, Preisgruppen,
│   │                               Buchungsgründe, Chargenarten, Mustertext)
│   └── versions/20261215_0001_grundschema_erp.py
└── tests/                 pytest
```

Router der Grundausstattung in `backend/app/api/` (alle unter `/api`):

| Datei | Pfad | Inhalt |
|---|---|---|
| `health.py` | `/health`, `/health/ready`, `/info` | Betrieb (Lebenszeichen, Bereitschaft, Produkt und Version) |
| `../auth/router.py`, `../auth/mfa_router.py` | `/auth/…`, `/auth/mfa/…` | Anmelden, Abmelden, aktueller Benutzer, Windows-Anmeldung (`/auth/kerberos`), Zwei-Faktor |
| `profile.py` | `/me/…` | eigenes Profil, Passwort, Profilfoto |
| `admin.py`, `directory.py` | `/admin/…` | Benutzer, Rollen, Active Directory, Windows-Anmeldung, Zuordnungen kopieren |
| `departments.py` | `/admin/departments` | Fachbereiche (Recht `departments.manage`) |
| `organization.py` | `/admin/organization`, `/public/…` | Organisation, Logo; Impressum und Datenschutz ohne Anmeldung |
| `permissions.py` | `/admin/permissions` | Rollen und Rechte |
| `mail.py` | `/admin/mail…` | E-Mail-Einstellungen, Testnachricht, Vorlagen, Warteschlange |
| `system.py` | `/admin/settings/…`, `/settings/apps`, `/admin/audit` | Einstellungen (VAMIREO-Anwendungen), Audit-Protokoll |

Router von VAMIREO.erp in `backend/app/api/erp/` (alle unter `/api/erp/v1`):

| Datei | Inhalt |
|---|---|
| `dashboard.py` | Übersicht: Kennzahlen nur aus berechtigten Bereichen |
| `items.py`, `catalogs.py`, `work_groups.py` | Artikel und Preistabelle (mit Material- und Lohnanteil); Einheiten, Artikel- und Preisgruppen, Konditionen, Steuersätze, Buchungsgründe; Arbeitsgruppen mit Kostenstelle |
| `partners.py` | Kunden und Lieferanten mit Ansprechpartnern und Lieferanschriften |
| `imports.py` | CSV-Import mit Vorschau für Artikel, Preise und Geschäftspartner |
| `warehouses.py` | Standorte, Lager, Lagerplätze, Freilager, Lagergruppen und Lagerzuordnung |
| `stock.py` | Bestände, Ein-, Aus- und Umlagern, Anfangsbestand, Korrektur, Storno, Bewegungen, Prüflauf, Bestandsliste |
| `batches.py` | Chargenarten, Chargen mit Status und Historie, Chargenetiketten |
| `labels.py` | Artikeletiketten mit QR-Code |
| `boms.py` | Stücklisten mit Versionen, Freigabe und Bedarfsrechnung |
| `production.py`, `planning.py`, `roasting.py` | Fertigungsaufträge mit Reservierung und Rückmeldung; Fertigungsvorschläge aus der Bedarfsauflösung; Röster und Röstprotokoll |
| `purchase.py` | Lieferanten je Artikel, Bestellvorschläge, Bestellungen (PDF, E-Mail), Wareneingang mit Lieferpapieren |
| `sales.py`, `sales_orders.py` | Firmendaten für Belege, Textbausteine, Angebote; Kundenaufträge mit Fassungen |
| `deliveries.py`, `returns.py` | Lieferscheine und Warenausgang (auch als Packzettel); Retouren ins Sperrlager mit Prüfung |
| `invoices.py` | Rechnungen, Gutschriften, Stornorechnungen mit Archiv (PDF/A-3, XML) |
| `forms.py` | Eigene Formulare (Briefpapier-PDF) mit Fassungen, Zuordnung und Probedruck |

Fachlogik in `backend/app/erp/`: `access.py` (Modulzugang und Lagerbezug), `stock.py`
(Buchungskern), `items.py` und `values.py` (Prüfregeln), `csv_import.py`, `batches.py`,
`bom.py`, `planning.py` (Bedarfsauflösung), `production.py`, `purchase.py`, `sales.py`
(Preisfindung, Rabatte, Steuer), `sales_mail.py` (Versand der Belege), `delivery.py`,
`returns.py`, `invoices.py`, `einvoice.py` (E-Rechnung), `forms.py` (Formulare), `organic.py`
(Biolager und Bio-Artikel).

Jeder ERP-Endpunkt verlangt eine ERP-Rolle (`require_erp`, AUTH-ERP-001) und das jeweilige Recht
(`Perm(…)`); Lagerbezüge prüft `erp/access.py` (Abschnitt 8). Die Systemadministration hat keinen
Zugang zu den ERP-Endpunkten.

Beim Start der API (nicht in Tests):
- Versionshinweis: Ist die Version neu, legt `mail/version_notice.py` Versandaufträge an (ADR 0008).
- AD-Abgleich: Bei `LH_LDAP=ad` startet ein Hintergrund-Abgleich in der API (`auth/directory_sync.py`).

### Belege als PDF und E-Rechnung

- **PDF:** ReportLab mit eingebetteter Schrift Liberation Sans (`reports/fonts/`, SIL Open Font
  License). Geschäftsbriefe nach DIN 5008 Form B (`reports/sales_pdf.py`) für Angebot,
  Auftragsbestätigung, Lieferschein, Rechnung, Gutschrift, Stornorechnung und Bestellung; interne
  Ausdrucke (Packzettel, Fertigungsauftrag, Bestandsliste, Röstprotokoll, Etiketten) ohne Formular.
  Name und Logo der Organisation kommen aus sys → Organisation, Briefkopf und Fußzeile aus den
  Firmendaten (`app_settings`, Schlüssel `erp_company`).
- **Formulare** (`erp/forms.py`): Ein Formular ist Briefpapier als PDF (A4 hoch, eine oder zwei
  Seiten, ohne Formularfelder, Schriften eingebettet). Der Beleg wird ohne Briefkopf gesetzt und mit
  pypdf auf Seite 1 bzw. die Folgeseite des Formulars gelegt (Overlay). Fassungen mit „gültig ab“
  sind unveränderlich; ein Beleg nutzt die Fassung, die an seinem Belegdatum gilt.
- **E-Rechnung** (`erp/einvoice.py`, `reports/pdfa.py`): Beim Ausgeben einer Rechnung, Gutschrift
  oder Stornorechnung entsteht die XML nach ZUGFeRD/Factur-X (Profil EN 16931, CII) und bei Kunden
  mit Leitweg-ID zusätzlich eine XRechnung. Die XML wird gegen das Schema geprüft; schlägt das fehl,
  wird der Beleg nicht ausgegeben. Das PDF wird als PDF/A-3 mit eingebetteter XML erzeugt. PDF und
  XML liegen unveränderlich mit Prüfsumme in `erp_invoice_documents` (Datenbank, nicht im Volume).
  Grenzen (Docstring von `einvoice.py`, offene Fragen): nur Inland (Ländercode DE), nur
  Umsatzsteuer mit Regelsatz bzw. ermäßigtem Satz (kein 0 %), keine Umkehr der
  Steuerschuldnerschaft.

## 4. Oberfläche (`frontend/`)

React 18, TypeScript, Vite 5, Vitest; jsQR für den Kamera-Scan.

```text
frontend/
├── src/
│   ├── main.tsx, App.tsx      Einstieg, Anmeldung, Seitenwahl, Navigation (NAV)
│   ├── api.ts                 Zugriff auf /api (Cookie, CSRF-Token), Rollenbezeichnungen
│   ├── changelog.ts           liest die beim Bau eingebundene CHANGELOG.md
│   ├── theme.ts, styles.css   Farbrollen hell/dunkel, Navigationsfarbe
│   ├── components/            Bausteine: Header, Sidebar, Login, Zwei-Faktor, Profil, SoftwareInfo …
│   │   └── admin/             sys: Benutzer, Rollen und Rechte, Organisation, Verzeichnisdienst und
│   │                          Windows-Anmeldung, E-Mail-Versand, Einstellungen, Audit, Fachbereiche
│   ├── erp/                   VAMIREO.erp: Übersicht, Artikel, Stücklisten, Kunden & Lieferanten,
│   │                          Lager, Chargen, Buchen, Bestände, Bewegungen, Fertigung, Rösten,
│   │                          Einkauf, Angebote, Aufträge, Lieferscheine, Retouren, Rechnungen,
│   │                          Formulare, Lagerzuordnung, CSV-Import, Etiketten, Scanner
│   ├── help/                  Handbücher in der Anwendung (ADR 0019): Anzeige, Suche, Druck, „?“-Verweise
│   ├── pwa/                   Anmeldung des Service Workers, Hinweis „Neue Version verfügbar“
│   └── assets/brand/          Markenlogos
├── public/                    manifest.webmanifest, sw.js (Service Worker), offline.html, theme.js, Symbole
├── docker/                    security-headers.conf, 15-realip.sh
├── nginx.conf                 Konfiguration des Proxy-Containers
└── vite.config.ts
```

- Navigation mit zwei Reitern: **erp** und **sys** (HL-101). Der Reiter erp gliedert sich in
  Übersicht, Stammdaten, Lager & Buchungen, Produktion, Einkauf, Auftragsbearbeitung und
  Einstellungen; Einträge erscheinen nur mit dem passenden Recht. Der Sys-Bereich folgt der
  Pflichtgliederung von VAMIREO.sys (TA §5.1, HL-404): Benutzer und Rechte, Organisation,
  Anbindungen, System (Einstellungen, Audit-Protokoll), Info. Struktur: `NAV` in `App.tsx`,
  geprüft in `navigation.test.tsx`.
- Unten in der Navigation: Links zu anderen VAMIREO-Anwendungen aus `GET /api/settings/apps`
  (nur Einträge mit Adresse, TA-Q01–Q04).
- **Kamera-Scan** (`src/erp/Scanner.tsx`): liest Barcodes und QR-Codes im Browser – mit dem
  eingebauten `BarcodeDetector`, wo vorhanden, sonst mit **jsQR** (nur QR-Codes). Die Bilder bleiben
  auf dem Gerät; an den Server geht nur der gelesene Text (ohne Steuerzeichen, höchstens 200
  Zeichen). Voraussetzung: HTTPS und `Permissions-Policy` mit `camera=(self)`.
- **PWA:** Die App heißt „VAMIREO.erp“ (eigenes Manifest, `theme_color` = Navigationsfarbe,
  HL-408). Der Service Worker speichert nur statische Programmdateien, nie `/api/`-Antworten.
  VAMIREO.erp arbeitet nur mit Verbindung; ohne Verbindung erscheint die Seite „Keine Verbindung“
  (`offline.html`). Arbeiten ohne Verbindung gibt es nicht.
- Farben: Grundfarbe `#0069B4` (Interaktion). **Navigationsfarbe von VAMIREO.erp (TA-F01–F04,
  HL-409):** „ERP-Petrol“, fest für alle Reiter und in hellem wie dunklem Modus gleich, weil die
  Leiste immer dunkel ist. Die Seitenleiste trägt die Klasse `sidebar--erp`. Die Werte stehen als
  Variablen `--nav-*` in den Paletten von `styles.css` (hell und beide Stellen der dunklen
  Palette); Komponenten verwenden nur diese Variablen, eigene Farben je `.sidebar--…` verbietet
  `navigation-colors.test.ts`. Der Test misst die Kontraste bei jedem Testlauf:

  | Variable | Wert | Rolle |
  | --- | --- | --- |
  | `--nav-bg` | `#0a4047` | Hintergrund |
  | `--nav-bg-2` | `#0f5961` | gewählter Reiter |
  | `--nav-hover` | `#1a4c52` | Hover |
  | `--nav-selected` | `#2a5a60` | aktive Seite |
  | `--nav-text` | `#ffffff` | Schrift |
  | `--nav-muted` | `#c8d6d8` | Nebenschrift |
  | `--nav-mark` | `#5ee6e0` | Markierung, Symbole |
  | `--nav-focus` | `#ffffff` | Fokusrahmen |

  Kontraste (Mindestwerte: Schrift 4,5 : 1, Symbole, Fokus und Markierung 3 : 1):

  | Hintergrund | Schrift | Nebenschrift | Markierung | Fokus |
  | --- | --- | --- | --- | --- |
  | `--nav-bg` | 11,43 | 7,66 | 7,55 | 11,43 |
  | `--nav-bg-2` | 8,01 | 5,36 | 5,29 | 8,01 |
  | `--nav-hover` | 9,55 | 6,40 | 6,31 | 9,55 |
  | `--nav-selected` | 7,69 | 5,15 | 5,08 | 7,69 |

## 5. Version und Versionshistorie

`VERSION` und `CHANGELOG.md` im Wurzelverzeichnis sind die **einzige Quelle** (HL-003, TA-V01–V05).

- Backend: `backend/app/changelog.py` liest beide Dateien (im Container unter `/`, im Repository
  zwei Ebenen über dem Paket). `pyproject.toml` führt nur den Platzhalter `version = "0"`.
- Oberfläche: `frontend/vite.config.ts` liest beide Dateien beim Bau und bindet sie als
  `__APP_VERSION__` und `__APP_CHANGELOG__` ein; `src/changelog.ts` zerlegt den Text.
- Die Dockerfiles holen beide Dateien über den Build-Kontext `root` (`additional_contexts` in
  `compose.yaml`).

## 6. E-Mail-Warteschlange (HL-103)

- Tabelle `mail_jobs`: Art, Empfänger-ID, Angaben ohne Personenbezug (`meta`), Status, Versuche,
  Zeitpunkte, Fehlerkategorie, `dedupe_key` (verhindert doppelte Aufträge). Keine Adressen, keine
  Inhalte.
- `backend/app/mail/outbox.py`: Aufträge anlegen (`queue`), übernehmen mit
  `FOR UPDATE SKIP LOCKED` und Ablaufzeit, senden, bis zu 5 Versuche mit wachsendem Abstand
  (1, 5, 15, 60 Minuten). Ein beim Senden abgebrochener Auftrag geht „zur Prüfung“ und wird
  nicht von selbst wiederholt.
- `backend/app/worker.py`: Schleife im Takt `LH_WORKER_INTERVAL_S` (Standard 60 s); vermerkt
  den letzten Lauf in `app_settings` (`worker_seen`) für die Übersicht unter sys.
- Einzige Auftragsart ist `version_notice` (Empfänger: Lagerleitung, ERP-Administration,
  Systemadministration). Zugangsdaten gehen direkt hinaus, weil sie ein Passwort enthalten.
  Bestellungen und Verkaufsbelege versendet die API beim Klick direkt über denselben Mailserver;
  jeder Versuch steht in `erp_purchase_order_events` bzw. `erp_sales_document_mails`.
- Ohne laufenden Worker arbeitet die Anwendung normal; die Aufträge warten dann.

## 7. Daten und Dateien

- Datenbank: 75 Tabellen (9 Kerntabellen, 66 `erp_*`), siehe [`DATENMODELL.md`](DATENMODELL.md).
  Schema aus der Grundmigration 0001; weitere Änderungen nur als Alembic-Migration.
- Dateien im Volume `files` unter `/data/files`, außerhalb des Web-Verzeichnisses, mit
  zufälligen Namen: `photos/` (Profilfotos), `attachments/` (Lieferpapiere des Wareneingangs),
  `organization/` (Logo). Abruf nur über die API mit Rechteprüfung (DAT-002).
- In der Datenbank liegen dagegen die Dateien, die unveränderlich zu Belegen gehören: das Archiv
  der ausgegebenen Rechnungen (PDF, XML) und die Fassungen der Formulare (PDF).

## 8. Sicherheit und Berechtigungen (Kurzfassung)

- **Default deny:** Jeder Endpunkt prüft Anmeldung und – wo nötig – Rolle oder Recht serverseitig
  (`auth/deps.py`, `permissions.py`). Fachliche Endpunkte nur mit ERP-Rolle (`require_erp`).
  Einzelheiten: [`ROLLEN_RECHTE.md`](ROLLEN_RECHTE.md), [`SICHERHEIT.md`](SICHERHEIT.md).
- **Objektbezogen über die Lagerzuordnung:** Ohne das Recht `erp.warehouses.all` sieht eine Person
  nur die Lager, die ihr direkt oder über aktive Lagergruppen zugeordnet sind
  (`erp/access.py`, `visible_warehouses`, AUTH-ERP-003); fremde Lager behandelt die API wie nicht
  vorhanden (404). Bestände, Buchungen, Wareneingang, Warenausgang, Retouren und Rückmeldungen
  sind daran gebunden.
- **Sitzungen:** serverseitig (`auth_sessions`), im Cookie nur ein zufälliges Token; CSRF-Token;
  Begrenzung fehlgeschlagener Anmeldungen (im Speicher des API-Prozesses).
- **Zwei-Faktor (HL-401, ADR 0017):** `auth_sessions.mfa_passed`; `deps.get_current_session` lässt
  vor der Bestätigung nur `/auth/mfa/verify` zu, bei Pflichtkonten ohne Einrichtung nur
  `/auth/mfa/setup` und `/activate` (Antwort-Header `X-MFA-Required`). TOTP-Schlüssel mit
  AES-GCM verschlüsselt (`core/crypto.py`), Wiederherstellungscodes als Argon2-Hash.
- **Windows-Anmeldung (HL-403, ADR 0020):** `POST /api/auth/kerberos` (SPNEGO) prüft das Ticket
  mit der Keytab (`auth/kerberos.py`, python-gssapi, nur AES, kein NTLM), sperrt Wiederholungen
  über `kerberos_replay` und legt Konten wie die AD-Anmeldung an (`directory_login.provision`).
  Die Keytab ist ein Docker-Secret (`/run/secrets/kerberos.keytab`, nur lesbar).
- **Administrationsrollen (HL-402):** `User.role_names` lässt Sys-Rollen an Nicht-Lokalkonten weg;
  `auth/role_rules.py` lehnt Vergabe an AD-Konten und Mischungen mit ERP-Rollen ab.
- **Nur anfügbar:** Trigger in der Datenbank schützen `audit_events`, `erp_stock_movements`,
  `erp_stock_movement_lines` und `erp_sales_order_revisions`.
- **Logs:** nur technische Metadaten, keine Inhalte, Namen oder Passwörter (SEC-003,
  `core/logging.py`); der Proxy-Container schreibt kein Zugriffslog.
- **Externe Dienste:** E-Mail und AD sind standardmäßig aus (TECH-006); keine Telemetrie.

## 9. Tests und Probeläufe

- `backend/tests/` (pytest, SQLite und PostgreSQL 17, Migration hin und zurück), Frontend mit
  Vitest, `e2e/browser/` mit Playwright und axe.
- `e2e/betrieb/probelauf.sh`: Installation, Sicherung, Neuinstallation mit erstem Konto,
  Startprüfung, Wiederherstellung und Update über die Betriebsskripte (CI-Job `probelauf`).
