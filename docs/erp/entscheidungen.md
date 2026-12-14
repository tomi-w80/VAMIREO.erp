# VAMIREO.erp – Entscheidungen

Stand: 17.11.2026

Teil A enthält technische Entscheidungen, die vor dem ersten Code nötig sind, jeweils mit
Empfehlung. Teil B sammelt die fachlichen Entscheidungen aus Pflichtenheft §18 und dem
Prüfbericht; bis zur Klärung gilt die genannte sichere Annahme, und die betroffene Funktion
bleibt für den Echtbetrieb gesperrt.

## A. Vor Beginn von P1

| Nr. | Frage | Empfehlung | Status |
|---|---|---|---|
| E-01 | ERP als Modul im bestehenden Monolithen oder als eigener Dienst? | Modul im Monolithen (`app/erp`, Tabellen `erp_*`, dieselbe Datenbank). Entspricht PLAT-005, kein Stackwechsel, daher kein ADR nötig. | angenommen (17.11.2026) |
| E-02 | Woher kommen die elf ERP-Rollen? (a) weitere feste Rollen, (b) frei anlegbare Rollen jetzt umsetzen | (a): feste Rollen ERP-Administration, Einkauf, Lager, Produktionsplanung, Produktion, Rösterei, Qualitätssicherung, Inventurleitung, Zoll/Kaffeesteuer, Revision. Rechte je Rolle bleiben per Häkchen einstellbar. (b) wäre ein eigenes Vorhaben und ändert Nr. 26. | angenommen: Lager, Lagerleitung, ERP-Administration, ERP-Revision (17.11.2026) |
| E-03 | Geschäftspartner: eigener Stamm oder Mitnutzung der Kontaktpersonen? | Eigener Stamm `erp_business_partners`. Kontaktpersonen stammen aus dem Betreuungszusammenhang und bleiben für ERP-Rollen unsichtbar. Kein Bezug Klient ↔ Geschäftspartner in P1. | angenommen (17.11.2026) |
| E-04 | Wer vergibt ERP-Rechte und Lagerzuordnungen? | Rollen wie bisher die Systemadministration, Rechte je Rolle die Organisationsadministration, Lagerzuordnungen die ERP-Administration. | angenommen (17.11.2026) |
| E-05 | ERP-Tests auf PostgreSQL verpflichtend? | Ja. Mengen- und Paralleltests laufen nur auf PostgreSQL; ohne Datenbank werden sie übersprungen und in der CI erzwungen. | angenommen (17.11.2026) |
| E-06 | Pfad der ERP-API | `/api/erp/v1`; bestehende Pfade unverändert. | angenommen (17.11.2026) |
| E-07 | Genauigkeit der Mengen | `NUMERIC(18,6)`; Anzeige für kg mit drei Nachkommastellen. | angenommen (17.11.2026) |
| E-08 | Schnittstelle zur bisherigen Warenwirtschaft (API-004 nennt Micos) | Nur Import neutraler CSV-Dateien mit Vorschau. Keine Nutzung von MICOS-Code oder -APIs (Projektregel). | offen |
| E-09 | Reihenfolge: allgemeines Lager zuerst oder Rösterei zuerst? | Reihenfolge des Pflichtenhefts (P1 → P2 → P3 → P3a → P3b → P4 → P5). Die Rösterei baut auf Lager und Losen auf. | angenommen (17.11.2026) |

## B. Fachentscheidungen vor dem Echtbetrieb

| Nr. | Thema | Zuständig | Sichere Annahme bis zur Klärung |
|---|---|---|---|
| F-01 | Kaffeesteuer: Steuerlager oder Herstellung außerhalb; Auflagen und Aufzeichnungsform des Hauptzollamts | Geschäftsführung, Hauptzollamt | Keine Steuerereignisse; nur neutrale Röst- und Mengenjournale (TAX-016) |
| F-02 | Rösttechnik: Chargengröße, Wägezeitpunkt, Waagen, Grenzen für Einbrand | Röstmeister | Grenzwerte leer; jede Röstung braucht eine manuelle Prüfung |
| F-03 | Rohkaffee- und Produktfreigabe, HACCP-Kontrollpunkte | Qualitätsverantwortung | Neue Lose beginnen „in Prüfung“; Freigabe nur durch Qualitätssicherung |
| F-04 | Füllmengenkontrolle: Messverfahren, Stichprobe, Toleranzen | Qualitätsverantwortung, ggf. Eichamt | Keine Toleranzen hinterlegt; Abschluss nur mit gewogener Gesamtentnahme |
| F-05 | Etiketten und Mindesthaltbarkeit | Lebensmittelverantwortung | Ohne freigegebene Regel und Vorlage keine Freigabe des Packungsloses |
| F-06 | Rolle nach EUDR und Stichtag | Geschäftsführung | Herkunftsfelder erfassbar; fehlende Nachweise erzeugen eine Warnung, keine Konformitätsaussage |
| F-07 | Abgabe: an wen und wie werden Packungslose abgegeben? | Vertrieb, Laden | Einfacher Abgabebeleg mit Empfänger, Los und Menge |
| F-08 | Mischungen: vor oder nach der Röstung, Rezepte | Röstmeister | Beide Verfahren als getrennte Vorgänge |
| F-09 | Standorte, Lager, Lagerplätze | Lagerleitung | Frei anlegbar |
| F-10 | Vier-Augen-Prinzip und Grenzen bei Korrekturen und Inventur | Kaufmännische Leitung | Freigabe und Buchung durch getrennte Rechte |
| F-11 | Rückdatierte Buchungen | Kaufmännische Leitung | **Entschieden (18.11.2026):** rückwirkend erlaubt mit Recht `erp.stock.backdate`, nicht in die Zukunft (Nr. 43) |
| F-17 | Auftragsbearbeitung: Angebot, Auftrag, Lieferschein, Rechnung im ERP? | Projektleitung | **Entschieden (26.11.2026):** ja, kompletter Durchlauf in Teilabschnitten, beginnend mit dem Angebot; Aufträge auch ohne Angebot; Fertigungsaufträge mit und ohne Auftragsbezug; alle Belege als PDF; Navigation „Auftragsbearbeitung“ (aufklappbar); eigene Rolle „Auftragsbearbeitung“; mehrere Ansprechpartner je Kunde; Positions- und Gesamtrabatt in % und als Betrag, Standardrabatt am Kunden; Preisausweis netto/brutto je Kunde; Kundenaufträge: Übernahme einmal je Angebot (Angebot angenommen), Änderungen mit neuer Fassung der Auftragsbestätigung, mehrere Lieferanschriften je Kunde, Bestand nur anzeigen; alle Belege per E-Mail; nach Storno erneute Übernahme; verfügbare Menge nach Freigabe mit automatischem Fertigungsauftrag über die (mehrstufige) Stückliste; Chargen durchgängig bis ins Endprodukt rückverfolgbar (Nr. 53) |
| F-16 | Gründe für manuelle Buchungen | Projektleitung | **Entschieden (17.11.2026):** Wareneingang, Verbrauch, Ausschuss, Korrektur, Abgabe, Umlagerung, Anfangsbestand; erweiterbar |
| F-12 | Lagerbewertung | Buchhaltung | Keine Bewertung; Preise nur kalkulatorisch |
| F-13 | Nummernkreise für Belege, Lose, Chargen | Fachbereiche | **Entschieden für Lagerbelege (17.11.2026):** `LB-2026-00001`; Artikelnummern vergibt der Fachbereich |
| F-14 | Übernahme von Beständen aus der bisherigen Warenwirtschaft | Lagerleitung | **Entschieden (18.11.2026):** Anfangsbestand wird von Hand gebucht, kein CSV-Import |
| F-15 | Sollen Klienten als Abnehmer geführt werden? | Datenschutzbeauftragter | Nein; kein Bezug Klient ↔ Geschäftspartner |

## C. Bereits festgelegt (aus Pflichtenheft und Projektregeln)

- Negative Bestände sind nicht erlaubt.
- Reservierung bei Planung, Verbrauch erst bei Entnahme.
- Während einer Inventur sind Bewegungen im Zählbereich gesperrt.
- Nur erfundene Testdaten. Artikel-, Los- und Partnernummern sind Text.
- Die Software bescheinigt keine rechtliche Konformität (Steuer, Kennzeichnung, EUDR).
