# VAMIREO.erp

Webbasierte Warenwirtschaft für Werkstätten – Lager, Einkauf, Produktion und Auftragsbearbeitung
bis zur Rechnung mit E-Rechnung. Eigenständige Anwendung der VAMIREO-Familie.
Lizenz: GPL-3.0-or-later, © Thomas Warnecke.

## Herkunft

VAMIREO.erp ist aus dem VAMIREO-Gesamtsystem herausgelöst (HL-002, Nr. 79):

- **ERP-Fachteil:** VAMIREO 0.37.5, Commit `25d33ec` ([tomi-w80/VAMIREO](https://github.com/tomi-w80/VAMIREO)),
  fachlich unverändert.
- **Grundausstattung** (Anmeldung, Zwei-Faktor, Windows-Anmeldung, sys-Bereich, E-Mail, Handbücher,
  Betrieb): VAMIREO.doku 0.5.5, Commit `b204eea`
  ([tomi-w80/VAMIREO.doku](https://github.com/tomi-w80/VAMIREO.doku)).

Die Git-Historie der Quellen ist nicht übernommen. Daten aus VAMIREO werden nicht übernommen;
VAMIREO.erp startet mit leerer Datenbank.

## Status

**Version 1.0.0 – abgenommen und für den Echtbetrieb ab 01.01.2027 freigegeben (26.12.2026).** Abnahme nach
[`docs/ABNAHME.md`](docs/ABNAHME.md); offen ist nur der Probeimport der DATEV-Datei in die Fibu
(M13, Januar 2027). Bis dahin den Fibu-Export nicht produktiv nutzen. Was nach 1.0.0 kommt, steht
in [`docs/ENTWICKLUNGSPLAN.md`](docs/ENTWICKLUNGSPLAN.md).

**Version 1.1.0** ergänzt Produktfotos je Artikel und das Kartonetikett mit Foto (Nr. 90) sowie
den Hinweis Lohnanteil auf Angebot und Auftragsbestätigung und zweizeilige Belegpositionen
(Nr. 91). Die Abnahme dafür ist M17 und M18 in [`docs/ABNAHME.md`](docs/ABNAHME.md).

Vorhanden in 1.1.0:

- Alle ERP-Funktionen wie in VAMIREO 0.37.5: Artikel, Lager und Lagerplätze, Buchen, Bestände,
  Bewegungen, Stücklisten, Kunden und Lieferanten, Preise, Bestellvorschläge, Bestellungen,
  Wareneingang, Angebote, Aufträge, Lieferscheine, Retouren, Rechnungen mit E-Rechnung
  (ZUGFeRD, XRechnung), Chargen, Fertigungsaufträge und -vorschläge, Röstprotokoll, Formulare für
  Belege, CSV-Import, Kamera-Scan von QR-Codes
- Begleitpapiere zur Rechnung (z. B. unterschriebene Lieferscheine): im Entwurf hochladen, beim
  Versand als eigene Dateien nach der Rechnung, in der E-Rechnung als zusätzliche Belege
- Standard-Preisgruppe für Kunden ohne eigene Preisgruppe; Gegenkonto und Kostenstelle am
  Verkaufspreis, in die Rechnungsposition übernommen (für den späteren Fibu-Export)
- Produktfotos: bis zu 5 Fotos je Artikel mit Hauptfoto, kleines Bild in Artikelliste, Suche,
  Buchen und Belegpositionen; Kartonetikett mit Artikelnummer, QR-Code, Foto und Bezeichnungen
- Hinweis Lohnanteil (Summe und Hinweistext) auf Angebot, Auftragsbestätigung und Rechnung;
  Belegpositionen zweizeilig mit der Beschreibung über die ganze Breite
- Inventur als Voll-, Teil- oder Erstinventur: Inventurliste je Lager (PDF), blinde Erfassung auch
  auf Tablet und Telefon, Sperre der Lager während der Zählung, Prüfung mit Kommentar (Pflicht
  wählbar) und Nachzählung, Freigabe nach dem Vier-Augen-Prinzip, Inventurbericht als PDF und CSV
- E-Mail-Texte der Belege als Vorlagen je Belegart, beim Senden vorbelegt und für den einzelnen
  Versand änderbar
- Fibu-Export der Ausgangsrechnungen als DATEV-Buchungsstapel: Debitorenkonto am Kunden,
  BU-Schlüssel am Steuersatz, Vorschau mit Problemen, Exportläufe ohne doppelten Export
- Einheiten & Gruppen in Reitern; Bezeichnungen falsch erfasster Einträge jederzeit korrigierbar;
  der Rechnungsentwurf zeigt Preis, Steuersatz und Lohnanteil schon während der Eingabe
- Lohnfertigung mit Beistellung: Artikelart „Beistellung“ mit Kunde als Eigentümer und wählbarer
  Lagerführung, Zugang mit eigenem Buchungsgrund, Verbrauch in der Fertigung; verkauft und berechnet
  wird der gefertigte Artikel mit Lieferschein und Sammelrechnung
- Lohnfertigung in der Praxis: Fertigungsauftrag wahlweise ohne Stückliste, Kundenartikelnummern
  je Kunde (auf Belegen und in der E-Rechnung), Sammellieferschein über alle offenen Aufträge eines
  Kunden; Lieferscheine aus Aufträgen schlagen höchstens den freien Bestand vor
- Unbenutzte Artikel lassen sich löschen; verwendete Artikel werden passiv gesetzt
- Sachkonten im Reiter Fibu; Gegenkonto und Kostenstelle am Preis und in der Rechnung nur als
  Auswahl aus Sachkonten und Arbeitsgruppen; Arbeitsgruppe je Rückmeldung eines Fertigungsauftrags
- Übergang in den Echtbetrieb ohne Neuinstallation: `scripts/fachdaten-entfernen` entfernt die
  Probedaten und Demokonten, Einstellungen, Konten und Kataloge bleiben
- Nur mit Verbindung: Ohne Verbindung zum Server erscheint ein Hinweis; keine Offline-Funktion
- Rollen Lager, Lagerleitung, ERP-Administration, ERP-Revision und Auftragsbearbeitung; Rechte je
  Rolle in sys pflegbar; Zuordnung zu Lagern über Lagergruppen
- Fachbereiche für die Standorte unter erp → Einstellungen
- Eigene Datenbank auf PostgreSQL 17 mit einer Grundmigration, die das Schema von 0.37.5 abbildet
  (ein Test vergleicht beides)
- Anmeldung mit lokalem Konto, Active Directory (eigene Zugangsgruppe) und Windows-Anmeldung über
  Kerberos; Zwei-Faktor-Anmeldung Pflicht für die Systemadministration
- Sys-Bereich nach VAMIREO.sys mit Benutzern und Rechten, Anbindungen, E-Mail-Versand,
  Audit-Protokoll, Einstellungen (Links zu anderen VAMIREO-Anwendungen) und Info
- Benutzer- und Administrationshandbuch in der Anwendung (sys → Info), durchsuchbar, mit
  „?“-Hilfe auf den Seiten; alle Bilder aus dieser Anwendung (Demodaten), Werkzeuge dafür in `tools/`
- Eigene App „VAMIREO.erp“ mit Seite „Keine Verbindung“; Bedienung auf Smartphone und Tablet
- Betrieb unter eigener, einstellbarer Adresse hinter dem nginx der Einrichtung, auch neben
  VAMIREO.doku auf demselben Docker-Host (eigener Port 8091, eigene Netze)
- Betriebsskripte für Installation, Update, verschlüsselte Sicherung, Wiederherstellung,
  Deinstallation und das erste Administratorkonto (`scripts/`)
- CI: Backend (SQLite und PostgreSQL 17, Migrationen hin und zurück, Mailpit), Frontend,
  Teststapel mit Compose, E2E mit Playwright und axe, Probelauf für Sicherung und
  Wiederherstellung, ShellCheck, Trivy für Repository und Images

Noch **nicht** vorhanden (geplante Version):

- Probeimport der DATEV-Datei in die Fibu (Abnahme M13): Januar 2027
- Fachliche Erweiterungen ab VAMIREO 0.38.0 (z. B. Mischen und Abfüllen) sowie Rücklieferung und
  Schwund bei der Lohnfertigung: nach 1.0.0

## Schnellstart

Installation und Betrieb hinter nginx: [`docs/INSTALLATION.md`](docs/INSTALLATION.md).
Administration: [`docs/ADMINISTRATION.md`](docs/ADMINISTRATION.md).

```bash
scripts/install --url https://erp.example.org
```

Entwicklung:

```bash
docker compose -f compose.yaml -f compose.dev.yaml --env-file .env up --build
```

## Aufbau

| Ordner / Datei | Inhalt |
|---|---|
| `backend/` | API (FastAPI, SQLAlchemy, Alembic), Worker, ERP-Fachteil in `app/erp/` und `app/api/erp/` |
| `frontend/` | Oberfläche (React, Vite; ERP-Seiten in `src/erp/`) und Proxy-Container (nginx) |
| `e2e/` | Browser-Tests (Playwright, axe) und Probelauf für den Betrieb |
| `scripts/` | Installation, Update, Sicherung, Wiederherstellung |
| `assets/branding/` | Logos |
| `tools/` | Hilfsskripte für CI und Handbuch |
| `docs/` | Pflichtenheft, Anforderungen, Architektur, Sicherheit, Betrieb, Handbücher, Entscheidungen |
| `compose.yaml`, `compose.dev.yaml`, `compose.test.yaml` | Betrieb, Entwicklung, Test |
| `VERSION`, `CHANGELOG.md` | einzige Quelle für Version und Änderungen |

Maßgeblich sind außerdem die gemeinsamen technischen Anforderungen
(`TECHNISCHE_ANFORDERUNGEN_VAMIREO.md` in [tomi-w80/VAMIREO.sys](https://github.com/tomi-w80/VAMIREO.sys)).
Abweichungen davon stehen in [`docs/decisions/0015-abweichungen-ta.md`](docs/decisions/0015-abweichungen-ta.md).
