# Anforderung: Herauslösung von VAMIREO.erp als eigenständige Anwendung

| | |
|---|---|
| Stand | 15.12.2026, Fassung 1.0 |
| Auftrag | Projektleitung, 14.12.2026 (Nr. 79) |
| Quellen | ERP-Fachteil: Repository `tomi-w80/VAMIREO`, Version 0.37.5 (Commit `25d33ec`). Grundausstattung (Anmeldung, sys, Betrieb): Repository `tomi-w80/VAMIREO.doku`, Version 0.5.5 (Commit `b204eea`) |
| Ziel | Repository `tomi-w80/VAMIREO.erp` (öffentlich) |
| Maßgeblich | `TECHNISCHE_ANFORDERUNGEN_VAMIREO.md` in `tomi-w80/VAMIREO.sys`, Fassung 1.3 (im Folgenden **TA**) |
| Vorbild | Herauslösung von VAMIREO.doku (dort `docs/ANFORDERUNG_HERAUSLOESUNG.md`, ADR 0014) |

Anforderungen tragen die Kennung **HL-nnn**. Die Nummern entsprechen der Anforderung von
VAMIREO.doku, damit Verweise in Code und Tests gleich bleiben. Anforderungen, die nur doku
betrafen, entfallen (Abschnitt 4.9). Die Stufe folgt der TA:
- **MUSS** ist Voraussetzung für die Abnahme.
- **SOLL** wird umgesetzt oder die Abweichung begründet.

## 1. Ziel und Rahmen

VAMIREO.erp (Warenwirtschaft: Lager, Einkauf, Produktion, Auftragsbearbeitung bis zur Rechnung
mit E-Rechnung) wird aus dem VAMIREO-Gesamtsystem herausgelöst und als eigene Anwendung unter
eigener Adresse hinter dem nginx der Einrichtung betrieben. Zusammen mit VAMIREO.doku entstehen
damit getrennte Anwendungen, die unabhängig voneinander weiterentwickelt werden.

Rahmenbedingungen (Nr. 79):

- **Fachlich unverändert:** Stand VAMIREO 0.37.5, keine neuen Funktionen. Die offenen fachlichen
  Punkte ab 0.38.0 (z. B. Mischen und Abfüllen, Lohnfertigung, Inventur) folgen erst nach 1.0.0.
- **Keine Datenübernahme:** In VAMIREO sind noch keine ERP-Daten gepflegt. VAMIREO.erp startet mit
  leerer Datenbank.
- **Echtbetrieb ab 01.01.2027.**
- VAMIREO.project entfällt vorerst; es wird später ebenfalls ausgelagert.
- Die bisherige VAMIREO-Instanz wird nach dem Start von VAMIREO.erp gelöscht.

## 2. Begriffe

| Begriff | Bedeutung |
|---|---|
| Quelle | VAMIREO 0.37.5 (ERP-Fachteil) und VAMIREO.doku 0.5.5 (Grundausstattung) |
| Ziel | VAMIREO.erp in `tomi-w80/VAMIREO.erp` |
| Grundausstattung | Anmeldung (lokal, AD, Kerberos, Zwei-Faktor), Benutzer und Rechte, sys-Bereich, E-Mail, Handbücher, Betrieb (Compose, Skripte, Sicherung) |
| ERP-Fachteil | `app/erp/`, `app/api/erp/` und `frontend/src/erp/` der Quelle VAMIREO 0.37.5 mit Tests |

## 3. Umfang

### 3.1 Was in das Ziel wandert

- Die Grundausstattung von VAMIREO.doku 0.5.5 ohne den doku-Fachteil (Klienten, Dokumentation,
  Gruppen der Betreuung, Kontakte, Kataloge, Mitteilungen, Diktat, Offline-Schnelldokumentation,
  Übernahme-Skripte).
- Der ERP-Fachteil aus VAMIREO 0.37.5 mit allen Funktionen aus Teil B des Handbuchs der Quelle
  (Kapitel 13–27): Artikel, Lager, Buchen, Bestände, Bewegungen, Stücklisten, Kunden und
  Lieferanten, Preise, Einkauf, Auftragsbearbeitung, Chargen, Fertigung, Röstprotokoll, Formulare,
  CSV-Import, ERP-Einstellungen.
- Die Fachbereiche als Katalog für die Standorte (in der Quelle von der Organisationsadministration
  unter doku gepflegt).
- Die ERP-bezogenen Einträge der offenen Entscheidungen mit ihren Nummern und die ADRs 0009, 0010
  und 0013 der Quelle.

### 3.2 Was nicht in das Ziel wandert

- Daten aus VAMIREO (Nr. 79 b).
- VAMIREO.project (Nr. 79 f).
- Der doku-Fachteil; er liegt in VAMIREO.doku.

## 4. Anforderungen

### 4.1 Repository und Versionierung

| Nr. | Anforderung | Stufe |
|---|---|---|
| HL-001 | Oberste Ordnerstruktur nach TA §14 (`backend/`, `frontend/`, `e2e/`, `scripts/`, `docs/`, `assets/branding/`, `compose.yaml`, `compose.test.yaml`, `.env.example`, `VERSION`, `CHANGELOG.md`, `LICENSE`, `README.md`, `CLAUDE.md`). | MUSS |
| HL-002 | Herkunftsvermerk: beide Quellen mit Version und Commit stehen im ersten Commit, im README und im CHANGELOG. Die Git-Historie der Quellen wird nicht übernommen. | MUSS |
| HL-003 | Eigene Versionszählung mit `VERSION` als einziger Quelle und `CHANGELOG.md` nach „Keep a Changelog“ (TA-V01–V05). Erste Version 0.1.0; der Echtbetrieb beginnt mit 1.0.0. | MUSS |
| HL-004 | Lizenz GPL-3.0-or-later, © Thomas Warnecke (TA-G11); `LICENSE` ist vorhanden. | MUSS |
| HL-005 | `CLAUDE.md` mit den unveränderten harten Regeln (synthetische Daten, Kundennummern als Text, default deny, keine Inhalte in Logs, keine Secrets, keine Pflicht-Abhängigkeit zu externen Diensten, offene Fragen nicht erfinden). | MUSS |
| HL-006 | Die Dokumente nach TA §13.2 liegen vor (Zuordnung unter der Tabelle). | MUSS |
| HL-007 | Änderungen nur per Pull Request mit grüner CI; Releases als Tag `vX.Y.Z` (TA-V04). | MUSS |

Zuordnung der Dokumente zu HL-006:

| Dokument | Herkunft bzw. Inhalt |
|---|---|
| `PFLICHTENHEFT.md` | ERP-Pflichtenheft aus `docs/erp/pflichtenheft.md` der Quelle |
| `ARCHITEKTUR.md`, `DATENMODELL.md`, `ROLLEN_RECHTE.md`, `SICHERHEIT.md` | neu für VAMIREO.erp |
| `ENTWICKLUNGSPLAN.md` | mit Abschnitt 7 dieser Anforderung |
| `ANFORDERUNGSMATRIX.md` | Anforderungen → Tests |
| `TESTPLAN.md`, `TESTREPORT.md` | neu |
| `OFFENE_ENTSCHEIDUNGEN.md` | die ERP- und sys-Einträge aus VAMIREO und VAMIREO.doku, Nummern beibehalten |
| `INSTALLATION.md`, `ADMINISTRATION.md`, `BENUTZERHANDBUCH.md` | siehe HL-406 und HL-505 |
| ADRs | Grundausstattung aus VAMIREO.doku, ERP-ADRs 0009, 0010, 0013 aus der Quelle, ADR 0021 für diese Herauslösung |

### 4.2 Zusammenführen des Codes

| Nr. | Anforderung | Stufe |
|---|---|---|
| HL-101 | Backend, Oberfläche und Tests enthalten keinen doku- oder project-Code. Die Anwendung hat die Reiter **erp \| sys** (TA-N01). | MUSS |
| HL-102 | Die Kopplungen des ERP-Fachteils an doku werden gelöst: Zuordnung von Mitarbeitenden zu Lagern nur über Lagergruppen und direkte Lagerzuordnung, Fachbereiche als eigener Katalog unter erp, Kopieren von Zuordnungen nur für Rollen, Lagergruppen und Lager. | MUSS |
| HL-103 | E-Mails laufen über die allgemeine Warteschlange `mail_jobs` mit Worker-Dienst wie in VAMIREO.doku; der Belegversand (Bestellung, Lieferschein, Rechnung) bleibt wie in der Quelle. | MUSS |
| HL-104 | Rollen und Rechte enthalten nur ERP- und sys-Rechte: Lager, Lagerleitung, ERP-Administration, ERP-Revision, Auftragsbearbeitung; dazu Systemadministration und Verzeichnis-Administration. Die Rechte-Matrix pflegt die Systemadministration. | MUSS |
| HL-105 | **Fachlich unverändert:** Alle ERP-Funktionen der Quelle stehen im selben Umfang zur Verfügung. Nachweis: alle ERP-Tests der Quelle (Backend und Oberfläche) laufen im Ziel grün. | MUSS |
| HL-106 | Bezeichnungen in Oberfläche, Mails und PDFs lauten „VAMIREO.erp“ statt „VAMIREO“. | MUSS |
| HL-107 | Umgebungsvariablen der Anwendung behalten ihre Namen (`LH_*`); Variablen nur für doku (Spracherkennung, WhatsApp) entfallen. Compose-Variablen tragen das Präfix `ERP_`. | SOLL |

### 4.3 Datenbank

| Nr. | Anforderung | Stufe |
|---|---|---|
| HL-201 | **PostgreSQL 17** (TA §2.1). | MUSS |
| HL-202 | Eine Grundmigration `0001` erzeugt das Schema: Kerntabellen und `erp_*`-Tabellen auf dem Stand von 0.37.5, dazu `mail_jobs`, `kerberos_replay` und die Spalten der Zwei-Faktor-Anmeldung aus VAMIREO.doku. | MUSS |
| HL-203 | Ein Test vergleicht Name, Typ, Länge und Nullbarkeit aller Spalten mit dem Schema der Quelle 0.37.5 (`tests/test_grundschema.py`). Abweichungen sind nur die in HL-202 genannten. | MUSS |
| HL-204 | Kunden-, Lieferanten- und Artikelnummern bleiben Text (`VARCHAR`, DB-001, CSV-002). | MUSS |

### 4.5 Grundausstattung nach TA

| Nr. | Anforderung | Herkunft | Stufe |
|---|---|---|---|
| HL-401 | Lokale Administration mit **nicht abschaltbarer Zwei-Faktor-Anmeldung** (TOTP) und 10 Wiederherstellungscodes, Skript `create-admin`, Passwortregeln. | TA-P02, doku 0.3.0 | MUSS |
| HL-402 | **Sys-Rechte nur für lokale Konten;** Sys-Rollen und ERP-Rollen nie an einem Konto. | TA-OE-01, doku 0.3.0 | MUSS |
| HL-403 | **Windows-Anmeldung über Kerberos** (nur AES, ohne Sys-Rechte) mit eigenem Dienstkonto und eigener AD-Zugangsgruppe (Nr. 79 e). | TA-SSO, doku 0.5.0–0.5.4 | MUSS |
| HL-404 | Sys-Bereich in der Pflichtgliederung nach TA §5.1; ERP-Einstellungen einschließlich Fachbereiche unter erp → Einstellungen. | TA §5.1 | MUSS |
| HL-405 | Links zu anderen VAMIREO-Anwendungen in sys → Einstellungen frei pflegbar (z. B. VAMIREO.doku). | TA-Q | MUSS |
| HL-406 | **Info:** Software-Info aus `VERSION`, Changelog-Seite aus `CHANGELOG.md`. Benutzer- und Administrationshandbuch in der Anwendung, durchsuchbar, mit „?“-Hilfe auf den Seiten. | TA-H | MUSS |
| HL-407 | **E-Mail** nach TA §8: Mailserver, Testmail, Vorlagen, Versandprotokoll; Versionshinweis an Lagerleitung, ERP- und Systemadministration (Nr. 36). | TA §8 | MUSS |
| HL-408 | **PWA** mit eigenem Namen „VAMIREO.erp“, Seite „Keine Verbindung“ und Hinweis „Neue Version verfügbar“. Kein Arbeiten ohne Verbindung. | TA-W | MUSS |
| HL-409 | **Navigationsfarbe:** das ERP-Petrol der Quelle (`#0a4047`) ist die feste Farbe der Anwendung; Kontrast im Test geprüft. | TA-F | MUSS |
| HL-410 | **Sicherheit:** CSP `default-src 'self'` und Sicherheits-Header im Proxy-Container; Kamera nur für die eigene Adresse (Barcode- und QR-Scan, ADR 0010), Mikrofon und Standort gesperrt; Uploads mit Typprüfung und ClamAV; Audit nur anfügbar. | TA §7 | MUSS |
| HL-411 | Test, dass **jeder Endpunkt** Authentifizierung und Autorisierung prüft (default deny). | TA-T02 | MUSS |
| HL-412 | **Mobile Endgeräte:** Bedienung ab 360 px Breite ohne waagerechtes Scrollen, Navigation als Schublade, Bedienelemente mindestens 44 px. | TA-W | MUSS |

### 4.6 Betrieb hinter nginx unter eigener Domain

| Nr. | Anforderung | Stufe |
|---|---|---|
| HL-501 | Docker Compose mit eigenem Projektnamen `vamireo-erp` sowie eigenen Netzen und Volumes (TA-G01, TA-G04). Container: `proxy`, `api`, `worker`, `db`, `clamav`. | MUSS |
| HL-502 | Genau **ein** veröffentlichter Port (Standard 8091), standardmäßig nur an `127.0.0.1` gebunden und in `.env` änderbar (`ERP_BIND`, `ERP_PORT`). | MUSS |
| HL-503 | Der vorgeschaltete nginx beendet TLS und leitet an den Proxy-Container weiter; `docs/INSTALLATION.md` enthält eine Beispielkonfiguration, auch für nginx auf einem eigenen Server. | MUSS |
| HL-504 | Weitergeleitete Header werden nur von konfigurierten Proxy-Adressen ausgewertet; Begrenzung der Anmeldeversuche und Audit sehen die echte Client-Adresse. | MUSS |
| HL-505 | Die Adresse ist **anpassbar** und steht nur in `LH_PUBLIC_URL`. Im Echtbetrieb `https://erp.vamireo.meine-lebenshilfe.cloud` (Nr. 79 c). | MUSS |
| HL-506 | Für Kerberos beschreibt `docs/INSTALLATION.md`: SPN `HTTP/<Adresse>`, Keytab nur lesbar eingebunden, DNS als A-Record (kein CNAME), Selbsttest `kerberos-test`. | MUSS |
| HL-507 | Skripte `install`, `update`, `backup`, `restore`, `uninstall`, `create-admin` und `reset-2fa` unter `scripts/` (TA-B01–B08); Sicherung verschlüsselt; Startprüfung der `.env`. | MUSS |
| HL-508 | Das Ziel läuft **neben VAMIREO.doku** auf demselben Host ohne Konflikte bei Namen, Ports, Netzen und Volumes (Nr. 79 d). | MUSS |
| HL-509 | Images reproduzierbar gebaut; keine CDNs, keine Webfonts von außen, keine Telemetrie (TA-G02, TECH-006). | MUSS |

### 4.7 Qualität und CI

| Nr. | Anforderung | Stufe |
|---|---|---|
| HL-601 | GitHub Actions: Lint, Backend- und Frontend-Tests, Build, Migration hin und zurück auf PostgreSQL 17, Probelauf von Installation, Sicherung, Neuinstallation und Wiederherstellung, Prüfung der Sicherheits-Header, ShellCheck, Trivy für Repository und Images. | MUSS |
| HL-602 | Die Tests sind im Testreport ehrlich nachgewiesen (TA §13). | MUSS |
| HL-603 | Ziel WCAG 2.2 AA; axe meldet in den E2E-Tests keine schweren Verstöße. | MUSS |

### 4.8 Abweichungen von TA §2.1

| Nr. | Anforderung | Stufe |
|---|---|---|
| HL-801 | Wie VAMIREO.doku: React 18 statt 19, Datenabruf ohne TanStack Query, eigene Jobtabelle mit Worker statt Celery und Redis, innere Backend-Paketstruktur wie in der Quelle (ADR 0015). Angleichung nach 1.0.0. | SOLL |

### 4.9 Entfallene Anforderungen gegenüber VAMIREO.doku

| Nr. in doku | Inhalt | Grund |
|---|---|---|
| HL-301–308 | Übernahme der Testdaten mit Probelauf | keine Datenübernahme (Nr. 79 b) |
| HL-413 | Mitteilungen per WhatsApp | nur doku |
| HL-702, HL-703 | Sperre von doku in der Quelle | die bisherige Instanz wird gelöscht (Nr. 79 g) |

## 5. Inbetriebnahme

| Nr. | Anforderung | Stufe |
|---|---|---|
| HL-701 | Ablauf der Inbetriebnahme mit leerer Datenbank als Checkliste in `docs/INSTALLATION.md` und `docs/ABNAHME.md`: Neuinstallation nach der Abnahme, erstes Konto, Einrichtung in sys, ERP-Stammdaten, erste Sicherung, Löschen der bisherigen VAMIREO-Instanz. | MUSS |

## 6. Abnahme

Die Abnahme erfolgt nach [`ABNAHME.md`](ABNAHME.md) auf dem Server der Einrichtung: Grundausstattung
nach TA §15, Prüfungen auf dem Server (Anmeldung, Windows-Anmeldung, E-Mail, App, Kamera-Scan,
Belege und E-Rechnung, Sicherung und Wiederherstellung, Parallelbetrieb mit VAMIREO.doku,
fachlicher Durchgang) und Freigabe durch die Projektleitung.

## 7. Arbeitspakete und Versionen

| Version | Zeitraum | Inhalt | Anforderungen |
|---|---|---|---|
| 0.1.0 | 15.–17.12.2026 | Repository, Code zusammengeführt, Grundmigration, alle Tests grün, Compose, CI, Skripte, Handbücher und Dokumente | HL-001–007, 101–107, 201–204, 401–412, 501–509, 601–603 |
| 0.2.0 | 18.–22.12.2026 | Neue Handbuchbilder mit Demodaten-Werkzeugen, Erweiterung der Browser-Tests, Erfahrungen aus der Probeinstallation | HL-406, 412, 603 |
| Abnahme | 23.12. und 28.–30.12.2026 | Installation neben VAMIREO.doku, Prüfungen nach `ABNAHME.md` | HL-701 |
| 1.0.0 | bis 30.12.2026 | Freigabe, Neuinstallation mit leerer Datenbank, Echtbetrieb ab 01.01.2027; danach Löschen der bisherigen VAMIREO-Instanz | HL-701 |

## 8. Entscheidungen und offene Punkte

Die Rahmenentscheidungen stehen in Nr. 79 von [`OFFENE_ENTSCHEIDUNGEN.md`](OFFENE_ENTSCHEIDUNGEN.md)
und in ADR 0021. Offene fachliche Punkte des ERP (z. B. Nr. 52, 59, 64) bleiben unverändert offen
und werden nach 1.0.0 eingeplant.
