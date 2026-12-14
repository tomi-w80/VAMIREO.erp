# ADR 0021 – Herauslösung von VAMIREO.erp als eigenständige Anwendung

- **Status:** Angenommen (Projektleitung, 14.12.2026)
- **Datum:** 2026-12-14
- **Bezug:**
  - Nr. 79 in [`../OFFENE_ENTSCHEIDUNGEN.md`](../OFFENE_ENTSCHEIDUNGEN.md)
  - Anforderung [`../ANFORDERUNG_HERAUSLOESUNG.md`](../ANFORDERUNG_HERAUSLOESUNG.md)
  - ADR 0014 (Herauslösung von VAMIREO.doku), ADR 0009 (ERP als Modul), ADR 0015 (Abweichungen von der TA)
  - `TECHNISCHE_ANFORDERUNGEN_VAMIREO.md` in `tomi-w80/VAMIREO.sys`: TA-G03, TA-G04

## Kontext

VAMIREO.erp war seit ADR 0009 ein Modul der Plattform VAMIREO neben VAMIREO.doku und
VAMIREO.project. Mit ADR 0014 wurde VAMIREO.doku als eigene Anwendung herausgelöst und läuft seit
Dezember 2026 unter eigener Adresse. Für den Weiterbetrieb des ERP-Piloten war zunächst geplant,
die doku-Rollen in der bisherigen Instanz zu sperren. Dabei zeigte sich, dass dort die
Organisationsadministration als doku-Rolle zugleich Rechte, Organisation und Fachbereiche für ERP
pflegt. In der bisherigen Instanz waren noch keine ERP-Daten gepflegt.

## Entscheidung

1. VAMIREO.erp wird wie VAMIREO.doku eine eigenständige Anwendung im öffentlichen Repository
   `tomi-w80/VAMIREO.erp`.
2. **Grundlage** ist die Grundausstattung von VAMIREO.doku 0.5.5 (Anmeldung mit Zwei-Faktor und
   Kerberos, sys-Bereich, E-Mail, Handbücher, Betriebsskripte, CI). Der doku-Fachteil wird entfernt
   und der ERP-Fachteil aus VAMIREO 0.37.5 **fachlich unverändert** eingesetzt.
3. **Keine Datenübernahme;** VAMIREO.erp startet leer. Die bisherige VAMIREO-Instanz wird nach dem
   Start gelöscht; die geplante Sperre von doku dort entfällt.
4. Die Rechte der ERP-Rollen pflegt die Systemadministration. Die Fachbereiche werden ein Katalog
   unter erp → Einstellungen, gepflegt von der ERP-Administration.
5. Betrieb auf demselben Docker-Host wie VAMIREO.doku mit eigenem Port (8091), eigenen Netzen und
   eigener Datenbank; eigene AD-Zugangsgruppe und eigenes Kerberos-Dienstkonto.
6. Eine Grundmigration `0001` bildet das ERP-Schema von 0.37.5 ab; ein Test vergleicht beides.
7. VAMIREO.project entfällt vorerst und wird später eigenständig.

## Folgen

- VAMIREO.doku und VAMIREO.erp werden getrennt versioniert und weiterentwickelt. Änderungen an der
  gemeinsamen Grundausstattung müssen in beiden Repositories nachgezogen werden, bis eine
  gemeinsame Bibliothek oder VAMIREO.sys sie übernimmt.
- Ohne Datenübernahme entfallen Übernahmeskripte und Probelauf mit Quelle; der Probelauf in der CI
  prüft nur Installation, Sicherung, Neuinstallation und Wiederherstellung.
- Die Handbuchbilder stammen zunächst aus VAMIREO 0.37.5; neue Bilder und die Werkzeuge dafür
  folgen mit 0.2.0.
- Der Zeitplan bis zum Echtbetrieb am 01.01.2027 setzt voraus, dass keine neuen Funktionen
  hinzukommen.
