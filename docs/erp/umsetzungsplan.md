# VAMIREO.erp – Umsetzungsplan

Stand: 17.11.2026 · folgt Pflichtenheft §16

Jede Stufe endet mit einer lauffähigen, getesteten Version und einem Pull Request. Eine
Stufe gilt erst als fertig, wenn ihre Abnahmetests bestehen und die Doku-Regression grün
ist (Pflichtenheft §17). Nichts wird als fertig dargestellt, was nur als Maske existiert.

## Stufen

| Stufe | Inhalt | Abnahmetests | Voraussetzung |
|---|---|---|---|
| **P0** | Ist-Analyse, Architektur, Entscheidungen, Plan (dieses Paket) | – | – |
| **P1** | Menübereich VAMIREO.erp, Rechte `erp.*`, ERP-Rollen, Lagerbezug, Einheiten, Artikelstamm mit CSV-Import/-Export, Geschäftspartner und Lieferanten | AT-01, AT-02, AT-03, AT-19 | E-01 bis E-07 |
| **P2** | Standorte, Lager, Lagerplätze; Buchungskern mit Journal, Salden, Reservierung; Anfangsbestand, Ein-, Aus-, Umlagerung; Konsistenzprüfung | AT-04, AT-05, AT-06, AT-18, AT-22 | P1, F-09 |
| **P3** | Stücklisten mit Versionen und Auflösung; Produktionsaufträge; Lose; Röstung mit Ist-Gewichten und Einbrand | AT-07 bis AT-11, AT-R01 bis AT-R04 | P2, F-13 |
| **P3a** | Rückverfolgung, Abfüllung mit Ist-Füllgewicht, Trays, Abgabebelege, Röstjournal und Exporte; Steuerregister nur nach Freigabe | AT-R05 bis AT-R14 | P3, F-07; für AT-R09/R10 zusätzlich F-01 |
| **P3b** | Rohkaffee-Eingang mit Prüfstatus und Wägung, Arbeitspläne, Röstkapazität, Mischung vor und nach der Röstung, Mahlung, Ausschuss, Prüfkatalog, Sperre und Rückruf, Herkunftsnachweise, FEFO | AT-R15 bis AT-R35 | P3a, F-02 bis F-06, F-08 |
| **P4** | Lageraufträge zur Vorfertigung, Meldebestände, Bestell- und Fertigungsvorschläge, Bestellungen, Teilwareneingänge | AT-10, AT-12, AT-13 | P3 |
| **P5** | Voll- und Teilinventur mit Sperre, Zähllisten, Prüfung, Buchung, Berichte | AT-14 bis AT-17, AT-21, AT-R31 | P2 |
| **P6** | Pilot: Rollenprüfung, Beispielabläufe, Sicherheitstests, Backup/Restore, Handbücher | AT-20 | alle; getestetes Restore |

## Stand der Umsetzung

| Version | Inhalt | Abnahmetests mit Test |
|---|---|---|
| 0.21.0 | P1: Rollen, Rechte, Lagerbezug, Artikel, Preise, Partner, CSV-Import | AT-01, AT-02, AT-03, AT-19 |
| 0.22.0 | P2 ohne Reservierung: Buchungskern, Handbuchungen, Storno, Journal, Bestände | AT-04, AT-05, AT-06 |
| 0.23.0 | P3 Teil 1: Stücklisten mit Versionen, Freigabe, Kreisprüfung, Bedarfsrechnung; Etiketten (ART-007); Bestandsliste als PDF | AT-07, AT-08, AT-10 (Bedarfsanzeige) |

Noch offen in P3: Fertigungsaufträge mit Stücklisten-Kopie (AT-09), Lose, Röstung.

P4 und P5 hängen nicht von der Rösterei ab und können vorgezogen werden, wenn das
allgemeine Lager zuerst gebraucht wird.

## Umfang

Das Pflichtenheft beschreibt 172 als Muss gekennzeichnete Anforderungen und 57 Abnahmetests. Das ist
deutlich mehr als der bisherige Umfang von VAMIREO.doku. Die Stufen P1 und P2 sind
überschaubar; P3 bis P3b sind der größte Block.

## Arbeitsweise je Stufe

1. Kurzer Änderungsplan mit den betroffenen Anforderungen.
2. Migration, Modell, Buchungslogik, Rechte, API, Oberfläche – in kleinen Commits.
3. Positive und negative Tests; Abnahmetests mit ihrer Nummer im Namen.
4. Dokumentation: Benutzerhinweise, Rollenmatrix, Datenmodell, Versionshistorie.
5. Pull Request; Merge und Release wie bisher durch den Projektverantwortlichen.

## Nicht im Plan

Finanzbuchhaltung, Rechnungen, Online-Shop, Zeiterfassung, automatische Bestellungen an
Lieferanten, amtliche Steueranmeldung, Offline-Buchungen (Pflichtenheft §1.2).

## Vor einem Pilot mit echten Beständen

- Getestetes Backup und Restore (OPS-002) – fehlt bisher auch für VAMIREO.doku.
- Zwei-Faktor-Anmeldung für Administratoren.
- Schriftliche Klärung von F-01 (Kaffeesteuer), bevor Steuerfunktionen eingeschaltet werden.
