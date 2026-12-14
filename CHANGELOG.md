# Changelog

Alle nennenswerten Änderungen an VAMIREO.erp. Format nach
[Keep a Changelog](https://keepachangelog.com/de/1.1.0/), Versionen nach
[Semantic Versioning](https://semver.org/lang/de/). Die Versionsnummer steht nur in `VERSION`.

Pflege: Jede Version bekommt eine Überschrift `## [X.Y.Z] - JJJJ-MM-TT – Titel` und darunter
Abschnitte (`### Hinzugefügt`, `### Geändert`, `### Entfernt`, `### Behoben`, `### Sicherheit`)
mit Aufzählungspunkten. Die Software-Info der Anwendung und der E-Mail-Hinweis nach einem Update
lesen diese Datei; ein Aufzählungspunkt ist ein Absatz und steht in einer Zeile.

## [0.1.0] - 2026-12-15 – VAMIREO.erp als eigenständige Anwendung

### Hinzugefügt

- VAMIREO.erp läuft als eigene Anwendung unter eigener Adresse hinter nginx, neben VAMIREO.doku auf demselben Docker-Host möglich (eigener Port 8091, eigene Netze, eigene Datenbank). Grundlage sind Betrieb, Anmeldung und sys-Bereich von VAMIREO.doku 0.5.5 und der ERP-Fachteil aus VAMIREO 0.37.5 ohne fachliche Änderungen: Artikel, Lager und Lagerplätze, Buchen, Bestände, Bewegungen, Stücklisten, Kunden und Lieferanten, Preise, Bestellvorschläge, Bestellungen, Wareneingang, Angebote, Aufträge, Lieferscheine, Retouren, Rechnungen mit E-Rechnung, Chargen, Fertigungsaufträge, Fertigungsvorschläge, Röstprotokoll, Formulare und CSV-Import.
- Anmeldung mit lokalem Konto, mit dem Active Directory (eigene Zugangsgruppe) und mit Windows-Anmeldung über Kerberos; Zwei-Faktor-Anmeldung für die Systemadministration.
- Benutzerhandbuch und Administrationshandbuch für VAMIREO.erp in der Anwendung (sys → Info), mit „?“-Hilfe auf jeder ERP-Seite.
- Fachbereiche für die Standorte pflegt die ERP-Administration unter erp → Einstellungen → Fachbereiche.
- Betriebsskripte für Installation, Update, Sicherung und Wiederherstellung (`scripts/`), CI mit Probelauf von Installation, Sicherung, Neuinstallation und Wiederherstellung.

### Geändert

- Die Rollen und Rechte der ERP-Rollen (Lager, Lagerleitung, ERP-Administration, ERP-Revision, Auftragsbearbeitung) vergibt die Systemadministration unter sys → Benutzer und Rechte → Rollen und Rechte.
- Die Kamera darf im Browser für den Barcode- und QR-Scan genutzt werden; Mikrofon und Standort bleiben gesperrt.

### Entfernt

- Betreuungsdokumentation (VAMIREO.doku) und Projektverwaltung (VAMIREO.project) gehören nicht zu dieser Anwendung. Daten aus VAMIREO werden nicht übernommen; VAMIREO.erp startet mit leerer Datenbank.
