# Anforderungsmatrix

Stand: VAMIREO.erp 0.4.0 (16.12.2026). Erzeugt aus dem Quelltext der Tests.

Die Matrix ordnet jeder Anforderung die Testdateien zu, die ihre Kennung nennen (im Testnamen,
Docstring oder Kommentar). Durchsucht werden `backend/tests/**/*.py` und
`frontend/src/**/*.test.ts(x)`.

**Bitte beachten:**
- „noch ohne Test“ heißt: **kein Test nennt diese Kennung**. Es kann Tests geben, die die
  Anforderung prüfen, ohne die Kennung zu nennen (viele ERP-Tests der Quelle nennen die
  Version oder die Entscheidung, z. B. „Nr. 60“, statt der Kennung). Solche Tests sollen nach und
  nach mit der Kennung versehen werden (CLAUDE.md).
- Eine Nennung im Test sagt nicht, dass die Anforderung vollständig abgedeckt ist.
- Viele Anforderungen des Pflichtenhefts betreffen Funktionen, die noch nicht umgesetzt sind
  (z. B. Mischen und Abfüllen, Kaffeesteuer); sie folgen nach 1.0.0.
- Prüfungen außerhalb von Testdateien (CI-Schritte, Probelauf) und manuelle Prüfungen stehen im
  [`TESTREPORT.md`](TESTREPORT.md).

Neu erzeugen (Überblick, welche Kennung wie oft vorkommt):

```bash
grep -rhoE "\b([A-Z]{2,5}(-[A-Z]{2,4})?-[0-9]{3}|AT-[0-9]{2})\b" backend/tests frontend/src \
  --include=*.py --include=*.test.ts --include=*.test.tsx | sort | uniq -c
```

## Übersicht

| Gruppe | mit Test | gesamt |
|---|---:|---:|
| Pflichtenheft-Anforderungen | 36 | 176 |
| Abnahmetests (Pflichtenheft §15) | 13 | 22 |
| Chargenverwaltung (CH) | 0 | 8 |
| Herauslösung (HL) ¹ | 17 | 44 |

¹ Ohne HL-801: begründete Abweichung (ADR 0015), wird nicht getestet.

## 1. Pflichtenheft

Kennungen und Stufen aus [`PFLICHTENHEFT.md`](PFLICHTENHEFT.md); die Kurzfassung ist der Anfang
des Anforderungstextes.

| Kennung | Stufe | Anforderung (Anfang) | Testdateien |
|---|---|---|---|
| PLAT-001 | MUSS | Das neue Modul heißt VAMIREO.erp und erscheint für Berechtigte in der … | noch ohne Test |
| PLAT-002 | MUSS | Dieselbe Benutzeridentität und Anmeldung werden verwendet. Die … | noch ohne Test |
| PLAT-003 | MUSS | Berechtigungen werden um ERP-spezifische Aktionen und … | `backend/tests/test_erp_grundlagen.py` |
| PLAT-004 | MUSS | Gemeinsame Stammdaten werden über eindeutige, stabile IDs/Services … | noch ohne Test |
| PLAT-005 | MUSS | Gemeinsame Komponenten (Navigation, Layout, Authentifizierung, Audit, … | noch ohne Test |
| PLAT-006 | MUSS | Die technische Umsetzung muss migrationsfähig und rückwärtskompatibel … | noch ohne Test |
| PARTY-001 | MUSS | Ein gemeinsamer, neutraler Geschäftspartnerstamm kann natürliche … | `backend/tests/test_erp_grundlagen.py` |
| PARTY-002 | MUSS | VAMIREO.erp darf vorhandene Kunden-/Klientenstammdaten nur für … | noch ohne Test |
| PARTY-003 | MUSS | Bestehende Client-Datensätze aus VAMIREO.doku bleiben fachlich … | noch ohne Test |
| PARTY-004 | MUSS | Für Lieferanten gelten separate Zusatzfelder, z. B. … | noch ohne Test |
| PARTY-005 | MUSS | Änderungen an gemeinsamen Feldern haben eine definierte führende … | noch ohne Test |
| AUTH-ERP-001 | MUSS | Rechte sind serverseitig nach Aktion, Modul und fachlichem Objekt zu … | `backend/tests/test_erp_grundlagen.py` |
| AUTH-ERP-002 | MUSS | Minimaler Rechtekatalog: erp.view, erp.item.read/write, … | noch ohne Test |
| AUTH-ERP-003 | MUSS | Eine Rolle gilt zusätzlich für freigegebene Organisationseinheiten, … | `backend/tests/test_erp_lieferschein.py`<br>`backend/tests/test_erp_stuecklisten.py` |
| AUTH-ERP-004 | MUSS | Bestandskorrekturen, Inventurfreigaben, Rückbuchungen und … | noch ohne Test |
| AUTH-ERP-005 | MUSS | Deaktivierte Benutzer können keine Buchung mehr ausführen; ihre … | noch ohne Test |
| ART-001 | MUSS | Artikel besitzen eine unveränderliche interne UUID und eine … | `backend/tests/test_erp_grundlagen.py` |
| ART-002 | MUSS | Unterstützte Artikeltypen: Einkaufsartikel, Verbrauchsmaterial, … | noch ohne Test |
| ART-003 | MUSS | Einheiten wie Stück, kg, g, l, ml, Packung; dokumentierte … | noch ohne Test |
| ART-004 | MUSS | Optional erfassbar: EAN/GTIN, Lieferantenartikelnummer, … | noch ohne Test |
| ART-005 | MUSS | Artikel mit Buchungen dürfen nicht hart gelöscht werden, sondern nur … | `backend/tests/test_erp_artikel_loeschen.py`, `frontend/src/erp/artikel-loeschen.test.tsx` |
| ART-006 | MUSS | CSV-Import und -Export mit Vorschau, Fehlermeldungen, … | noch ohne Test |
| ART-007 | SOLL | Benutzerdefinierte Zusatzattribute je Artikelgruppe und druckbare … | `backend/tests/test_erp_stuecklisten.py` |
| LAG-001 | MUSS | Hierarchie Standort -> Lager -> Lagerplatz. Ein Artikel kann … | `backend/tests/test_erp_grundlagen.py` |
| LAG-002 | MUSS | Lagerarten mindestens: normal, Wareneingang, … | noch ohne Test |
| LAG-003 | MUSS | Bestandsänderungen entstehen ausschließlich durch gebuchte … | `backend/tests/test_erp_buchungen.py` |
| LAG-004 | MUSS | Für jede Bewegung: eindeutige ID/Belegnummer, Artikel, Menge, … | noch ohne Test |
| LAG-005 | MUSS | Der Systembestand ergibt sich aus der Summe gültiger Buchungen. Aus … | noch ohne Test |
| LAG-006 | MUSS | Pro Artikel/Lagerplatz werden Istbestand, reserviert, verfügbar und … | noch ohne Test |
| LAG-007 | MUSS | Negative Bestände sind standardmäßig verboten. Eine Unterdeckung muss … | noch ohne Test |
| LAG-008 | MUSS | Einlagerung, Umlagerung und Verbrauch erfolgen in einer atomaren … | noch ohne Test |
| LAG-009 | MUSS | Eine wiederholte technische Anfrage zur gleichen Buchung … | noch ohne Test |
| LAG-010 | MUSS | Historische Bestände zu einem Stichtag müssen über das Journal … | `backend/tests/test_erp_buchungen.py` |
| LAG-011 | SOLL | Reservierungs-/Bereitstellungsansicht für die Produktion, mobile … | noch ohne Test |
| BOM-001 | MUSS | Für fertigungsfähige Artikel lassen sich versionierte Stücklisten mit … | `backend/tests/test_erp_stuecklisten.py` |
| BOM-002 | MUSS | Stücklisten sind mehrstufig, mindestens drei Ebenen tief, technisch … | noch ohne Test |
| BOM-003 | MUSS | Automatische, rekursive Stücklistenauflösung bis zu den benötigten … | noch ohne Test |
| BOM-004 | MUSS | Zirkuläre Stücklisten (A enthält B enthält A) sind zu verhindern; … | `backend/tests/test_erp_stuecklisten.py` |
| BOM-005 | MUSS | Entwurf -> Freigegeben -> Veraltet als Mindeststatus. … | `backend/tests/test_erp_stuecklisten.py` |
| BOM-006 | MUSS | Eine Materialbedarfsliste zeigt je Komponente: Gesamtbedarf, freien … | `backend/tests/test_erp_stuecklisten.py` |
| BOM-007 | MUSS | Bei vorhandenen Halbfertigartikeln muss die Fertigungsplanung … | `backend/tests/test_erp_stuecklisten.py` |
| BOM-008 | SOLL | Alternative Komponenten, Verschnitt-/Schwundfaktoren und optionale … | noch ohne Test |
| BOM-009 | MUSS | Röst-Rezepturen unterscheiden Soll-Ausbeute (Planung, z. B. 84 %) von … | noch ohne Test |
| BOM-010 | MUSS | Die Planung kann für eine gewünschte Röstkaffee-Sollmenge den … | noch ohne Test |
| PROD-001 | MUSS | Ein Produktionsauftrag hat Nummer, Zielartikel, geplante Sollmenge, … | `backend/tests/test_erp_fertigung.py` |
| PROD-002 | MUSS | Statusmodell mindestens Entwurf -> Geplant -> Freigegeben -> In … | noch ohne Test |
| PROD-003 | MUSS | Vor Freigabe: aufgelöste Materialbedarfsliste, ausreichender freier … | `backend/tests/test_erp_fertigung.py` |
| PROD-004 | MUSS | Reservierungen sind pro Auftrag und Position nachvollziehbar; eine … | `backend/tests/test_erp_fertigung.py` |
| PROD-005 | MUSS | Materialverbrauch wird erst bei bestätigter Entnahme/Verbrauch … | noch ohne Test |
| PROD-006 | MUSS | Fertigmeldung als Teil- oder Gesamtmenge erzeugt einen … | `backend/tests/test_erp_fertigung.py` |
| PROD-007 | MUSS | Tatsächlicher Materialeinsatz, Ausschuss, Minder-/Mehrmengen und … | `backend/tests/test_erp_fertigung.py` |
| PROD-008 | MUSS | Teileinlagerung und weitere Produktion dürfen keinen doppelten … | `backend/tests/test_erp_fertigung.py` |
| PROD-009 | MUSS | Parallelbearbeitung, konkurrierende Reservierungen und wiederholte … | `backend/tests/test_erp_fertigung.py` |
| PROD-010 | SOLL | Produktionsrückmeldung per Smartphone/Tablet, Soll-Ist-Vergleich, … | noch ohne Test |
| ROAST-001 | MUSS | Jeder Röstvorgang besitzt eindeutige Röstchargen-ID, … | `backend/tests/test_erp_roesten.py` |
| ROAST-002 | MUSS | Buchen eines bestätigten Röstvorgangs erzeugt atomar (a) … | noch ohne Test |
| ROAST-003 | MUSS | Formeln: Einbrand_kg = Rohkaffee_Ist_kg − Röstkaffee_Ist_kg; … | noch ohne Test |
| ROAST-004 | MUSS | Soll-Ist-Auswertung zeigt je Batch und Zeitraum den Einsatz, die … | `backend/tests/test_erp_roesten.py` |
| ROAST-005 | MUSS | Teilröstungen, abgebrochene Vorgänge, Ausschuss, Nachverwiegung und … | noch ohne Test |
| ROAST-006 | MUSS | Reihenfolge: Rohcharge bereitstellen -> Röstung erfassen -> … | noch ohne Test |
| ROAST-007 | SOLL | Chargenfelder wie Rohkaffee-Herkunft, Sorte, Lieferant, … | noch ohne Test |
| LOT-001 | MUSS | Chargen-/Los-ID mit Artikel, Menge, Einheiten, Wareneingangs- oder … | noch ohne Test |
| LOT-002 | MUSS | Lückenlose Mengenbeziehung Rohkaffeelose -> Röstchargen -> … | noch ohne Test |
| LOT-003 | MUSS | Vorwärts- und Rückwärtssuche: Welche verkauften/abgegebenen Lose … | noch ohne Test |
| LOT-004 | MUSS | Chargen- und Qualitäts-Sperre verhindert Bereitstellung, Verbrauch, … | noch ohne Test |
| LOT-005 | MUSS | Für verpackten Kaffee werden Loskennzeichnung und … | noch ohne Test |
| LOT-006 | MUSS | Weil Vertrieb/Rechnungswesen im ERP-MVP noch fehlen können, gibt es … | noch ohne Test |
| LOT-007 | SOLL | Rückruf-/Sperrbericht, FEFO-Vorschlag (first expiry, first out), … | noch ohne Test |
| PACK-001 | MUSS | Die Abfüllung ist ein eigener Produktionsschritt nach der Röstung. … | noch ohne Test |
| PACK-002 | MUSS | Bei einer 250-g-Tüte werden 0,250 kg Röstkaffee und die … | noch ohne Test |
| PACK-003 | MUSS | Mehrstufige Verpackung: z. B. Röstkaffee lose -> 250-g-Tüte -> Tray … | noch ohne Test |
| PACK-004 | MUSS | Etikettendaten stammen aus Artikeldaten/Losdaten (Bezeichnung, … | noch ohne Test |
| PACK-005 | MUSS | Jede Verpackungscharge bilanziert eingesetzten Röstkaffee gegen … | noch ohne Test |
| TAX-001 | MUSS | Je Produktionsstandort/steuerlich relevantem Lager gibt es eine … | noch ohne Test |
| TAX-002 | MUSS | Zusätzlich zum physischen Lagerbuch wird ein steuerbezogenes … | noch ohne Test |
| TAX-003 | MUSS | Für Herstellung außerhalb des Steuerlagers wird die tatsächliche … | noch ohne Test |
| TAX-004 | MUSS | Für zugelassene Steuerlager wird zwischen Röstkaffee unter … | noch ohne Test |
| TAX-005 | MUSS | Steuerrelevante Mengen werden in kg Röstkaffee geführt; … | noch ohne Test |
| TAX-006 | MUSS | Ein Zoll-/Röstjournal ist nach von/bis, Standort/Steuerlager, … | noch ohne Test |
| TAX-007 | MUSS | Ein separater Kaffeesteuer-/Bewegungsbericht bildet, je nach … | noch ohne Test |
| TAX-008 | MUSS | Periode abschließen/freigeben durch berechtigte Person; Zeitraum nach … | noch ohne Test |
| TAX-009 | MUSS | Keine Zusicherung, dass ein frei gestalteter PDF-/CSV-Bericht bereits … | noch ohne Test |
| TAX-010 | SOLL | Versionierte Steuerparameter, Auswertung von Bestands- und … | noch ohne Test |
| FOOD-001 | MUSS | Rückverfolgbarkeit entlang der Lebensmittelkette nach Art. 18 VO (EG) … | noch ohne Test |
| FOOD-002 | MUSS | Loskennzeichnung nach den einschlägigen Vorschriften unterstützen, … | noch ohne Test |
| FOOD-003 | MUSS | Technische Dokumentation von Temperatur-/Qualitätskontrollen, … | noch ohne Test |
| FOOD-004 | MUSS | Technische Verknüpfung zwischen rückverfolgbaren Chargendaten und … | noch ohne Test |
| RAW-001 | MUSS | Für jeden Rohkaffee-Wareneingang sind mindestens Artikel, Lieferant, … | noch ohne Test |
| RAW-002 | MUSS | Wiegevorgänge unterscheiden Brutto, Tara, Netto, Einheit und … | noch ohne Test |
| RAW-003 | MUSS | Rohkaffeelose beginnen konfigurierbar im Status Wareneingang / in … | noch ohne Test |
| RAW-004 | MUSS | Teilmengen, Umlagerungen, interne Umverpackungen und Zusammenführung … | noch ohne Test |
| RAW-005 | SOLL | Rohkaffee kann getrennt nach Handelsqualitäten, Zertifizierungsstatus … | noch ohne Test |
| FLOW-001 | MUSS | Pro fertigem Artikel wird eine freigegebene … | noch ohne Test |
| FLOW-002 | MUSS | Eine Produktionsplanung darf Röstchargen auf eine einstellbare … | noch ohne Test |
| FLOW-003 | MUSS | Für Röstungen müssen der maßgebliche Wägezeitpunkt (z. B. nach … | noch ohne Test |
| FLOW-004 | MUSS | Plausibilitätsgrenzen für Einbrand, Ist-Ausbeute und Chargengröße … | noch ohne Test |
| FLOW-005 | MUSS | geplant -> vorbereitet -> geröstet -> abgekühlt/verwogen -> in … | noch ohne Test |
| FLOW-006 | MUSS | Eine konfigurierbare Ruhe-/Entgasungszeit oder Freigabefrist kann die … | noch ohne Test |
| FLOW-007 | SOLL | Röstprofile, Temperaturen, Zeitpunkte, Maschinenstörungen und … | noch ohne Test |
| BLEND-001 | MUSS | Das System unterstützt Pre-Roast-Blend (mehrere Rohkaffeelose vor … | noch ohne Test |
| BLEND-002 | MUSS | Bei Post-Roast-Mischungen werden die einzelnen Röstkaffee-Lose in … | noch ohne Test |
| BLEND-003 | MUSS | Eine Mischung kann Soll-Anteile (z. B. 60 %/40 %) vorschlagen, muss … | noch ohne Test |
| GRIND-001 | MUSS | Mahlen ist ein eigener optionaler Arbeitsschritt mit … | noch ohne Test |
| FILL-001 | MUSS | Für einen Abfülllauf sind Ziel-SKU, Packungsnennmenge, Anzahl guter … | noch ohne Test |
| FILL-002 | MUSS | Massenbilanz pro Abfülllauf: Kaffeeentnahme = Summe tatsächliche … | noch ohne Test |
| FILL-003 | MUSS | Messwertprotokoll einer konfigurierbaren Stichproben-/Kontrollroutine … | noch ohne Test |
| FILL-004 | MUSS | Druckdaten und Kennzeichnung (Artikelname, Form [Bohnen/gemahlen], … | noch ohne Test |
| FILL-005 | MUSS | Separate Zählung von guten, fehlbefüllten, beschädigten und … | noch ohne Test |
| FILL-006 | MUSS | Haltbarkeit/MHD wird anhand einer freigegebenen, versionierten … | noch ohne Test |
| FILL-007 | SOLL | Barcode-/Scannerprüfung erkennt falschen Artikel, falsches Los oder … | noch ohne Test |
| TAX-011 | MUSS | Drei getrennte, verknüpfbare Sichten: (a) physisches … | noch ohne Test |
| TAX-012 | MUSS | Periodenabgleich in kg und Stückzahlen: Anfangsbestand + Zugänge + … | noch ohne Test |
| TAX-013 | MUSS | Proben, Mitarbeiterverbrauch, Verkostung, Spenden, Schwund, … | noch ohne Test |
| TAX-014 | MUSS | Für das Röstjournal sind neben gewichtsbasierten Chargenangaben die … | noch ohne Test |
| TAX-015 | MUSS | Ein abschließbarer Monatsabgleich weist mindestens Rohkaffee Einsatz, … | noch ohne Test |
| TAX-016 | MUSS | Die Steuerlager- und Hersteller-Konstellation wird vor Aktivierung … | noch ohne Test |
| QA-001 | MUSS | Versionierbarer Prüfkatalog je Prozess/Artikel, mit Prüfgegenstand, … | noch ohne Test |
| QA-002 | MUSS | Chargensperre wirkt transitiv auf alle bekannten nachgelagerten Lose, … | noch ohne Test |
| QA-003 | MUSS | Rückruf-/Rücknahmebericht kann vom Rohlos und von einem konkreten … | noch ohne Test |
| QA-004 | MUSS | Prüfanhänge (z. B. Lieferantenanalysen, Laborergebnisse, … | noch ohne Test |
| QA-005 | MUSS | FEFO-/MHD-Auswahllogik und Lagerfreigabe: MHD und Losstatus sind auf … | noch ohne Test |
| QA-006 | SOLL | Reinigungsplan, Maschinenwartung/Kalibrierung und dokumentierte … | noch ohne Test |
| VOR-001 | MUSS | Interner Vorfertigungs-/Lagerauftrag mit Zielartikel, Sollmenge, … | noch ohne Test |
| VOR-002 | MUSS | Ein Lagerauftrag kann einen oder mehrere verknüpfte … | noch ohne Test |
| VOR-003 | MUSS | Ein Bestell-/Produktionsvorschlag kann aus einer Unterschreitung des … | `backend/tests/test_erp_bedarf.py` |
| VOR-004 | MUSS | Bereits vorhandene, reservierte und im Zulauf bzw. in laufender … | noch ohne Test |
| VOR-005 | MUSS | Teilfertigmeldungen erhöhen den Bestand erst nach Buchung; … | noch ohne Test |
| VOR-006 | SOLL | Bündelung mehrerer Lageraufträge, Priorisierung, Übersicht über … | noch ohne Test |
| VOR-007 | MUSS | Unterschreitet ein Eigenfertigungsartikel seinen Mindestbestand oder … | noch ohne Test |
| EK-001 | MUSS | Lieferanten sind über den gemeinsamen Geschäftspartnerstamm … | `backend/tests/test_erp_einkauf.py` |
| EK-002 | MUSS | Pro Einkaufsartikel und relevantem Lager: Meldebestand/Minimum, … | noch ohne Test |
| EK-003 | MUSS | Ein Dispositionslauf berechnet pro Artikel und Lager einen … | noch ohne Test |
| EK-004 | MUSS | Liegt der prognostizierte Bestand unter dem Meldebestand, wird ein … | noch ohne Test |
| EK-005 | MUSS | Wiederholte Planläufe dürfen keine doppelten offenen Vorschläge für … | noch ohne Test |
| EK-006 | MUSS | Bestellvorschläge zeigen Artikel, Artikelnummer, Lager, Istbestand, … | noch ohne Test |
| EK-007 | MUSS | Status mindestens Offen -> Zurückgestellt/Genehmigt -> In Bestellung … | noch ohne Test |
| EK-008 | MUSS | Aus einem freigegebenen Vorschlag kann eine einfache Bestellung mit … | noch ohne Test |
| EK-009 | MUSS | Teilwareneingänge aktualisieren den Bestand und die offene … | noch ohne Test |
| EK-010 | SOLL | Bestellübersicht und PDF-Bestellformular, Lieferantenvergleich, … | `backend/tests/test_erp_einkauf.py` |
| INV-001 | MUSS | Inventuren lassen sich für alle Standorte, alle Lager und alle … | `backend/tests/test_erp_inventur.py` |
| INV-002 | MUSS | Inventurkopf: Nummer, Stichtag, Art (Voll-/Teilinventur), Bereich, … | `backend/tests/test_erp_inventur.py` |
| INV-003 | MUSS | Eine Inventur durchläuft mindestens Vorbereitet -> Zählung läuft -> … | `backend/tests/test_erp_inventur.py` |
| INV-004 | MUSS | Für das MVP gilt die sichere Sperrstrategie: für den betroffenen … | `backend/tests/test_erp_inventur.py` |
| INV-005 | MUSS | Zähler können Einträge per Desktop, Tablet oder Smartphone erfassen. … | `backend/tests/test_erp_inventur.py` |
| INV-006 | MUSS | Differenz = gezählt – Snapshot-Bestand; Abweichungen werden je … | `backend/tests/test_erp_inventur.py` |
| INV-007 | MUSS | Nach Freigabe erzeugt nur die Inventurbuchung die entsprechenden … | `backend/tests/test_erp_inventur.py` |
| INV-008 | MUSS | Nach der Buchung enthält der Inventurbericht Snapshot, Zählmenge, … | `backend/tests/test_erp_inventur.py` |
| INV-009 | MUSS | Inventurabschluss hebt die Bewegungsblockade kontrolliert auf und … | `backend/tests/test_erp_inventur.py` |
| INV-010 | SOLL | Nachzählung ab bestimmter Differenz, Blindzählung ohne angezeigten … | `backend/tests/test_erp_inventur.py` |
| UI-ERP-001 | MUSS | Responsives Design im bestehenden VAMIREO-Stil; Grundfarbe #0069B4, … | noch ohne Test |
| UI-ERP-002 | MUSS | Start-Dashboard mit Karten für niedrige Bestände, offene … | noch ohne Test |
| UI-ERP-003 | MUSS | Kernnavigation: Artikel, Lager & Bestände, Lagerbewegungen, … | noch ohne Test |
| UI-ERP-004 | MUSS | Artikelübersicht mit Suche/Filtern (Artikelnummer, Bezeichnung, Typ, … | noch ohne Test |
| UI-ERP-005 | MUSS | Jede Buchungsmaske zeigt vor endgültiger Ausführung eine eindeutige … | noch ohne Test |
| UI-ERP-006 | MUSS | Listen mit sicheren Filtern, Pagination und serverseitiger … | noch ohne Test |
| UI-ERP-007 | SOLL | Scan-/Etikettenmodus (USB-Scanner als Tastatureingabe und Kamera … | noch ohne Test |
| DB-ERP-001 | MUSS | UUID für technische Primärschlüssel, separate unveränderliche … | noch ohne Test |
| DB-ERP-002 | MUSS | PostgreSQL bzw. das tatsächlich bestehende Datenbanksystem, falls … | noch ohne Test |
| DB-ERP-003 | MUSS | Mengen mit DECIMAL/NUMERIC und expliziter Genauigkeit; Preise/Werte … | noch ohne Test |
| DB-ERP-004 | MUSS | Eindeutige Idempotenzschlüssel, Indizes auf … | noch ohne Test |
| DB-ERP-005 | MUSS | Bestandsjournal ist führend; StockBalance ist nur ein transaktional … | noch ohne Test |
| API-001 | MUSS | Die vorhandene Frontend-/Backend-Architektur, Auth-Middleware, … | noch ohne Test |
| API-002 | MUSS | Versionierte, dokumentierte ERP-API für Artikel, Lager, Buchungen, … | noch ohne Test |
| API-003 | MUSS | Konsistente fachliche Transaktionen für sämtliche Mengenbewegungen … | noch ohne Test |
| API-004 | MUSS | Externe Integrationen (z. B. bestehendes Micos/ERP oder später … | noch ohne Test |
| API-005 | MUSS | Der Docker-Betrieb auf eigener Linux-/Proxmox-Infrastruktur wird … | noch ohne Test |
| API-006 | MUSS | Bei Erweiterung gemeinsame Authentifizierung und Audit nutzen; … | noch ohne Test |
| API-007 | SOLL | Ereignisse nach gebuchten Bestands-/Auftragsänderungen für spätere … | noch ohne Test |
| SEC-ERP-001 | MUSS | Serverseitige objektbezogene Zugriffskontrolle für alle Listen, … | noch ohne Test |
| SEC-ERP-002 | MUSS | Schutz gegen SQL-Injection, XSS, CSRF, Rechteausweitung, … | noch ohne Test |
| SEC-ERP-003 | MUSS | Audit für alle Freigaben, Belegstatusänderungen, Bestandskorrekturen … | noch ohne Test |
| OPS-001 | MUSS | Persistente Docker-Volumes, nur intern erreichbare DB, verschlüsselte … | noch ohne Test |
| OPS-002 | MUSS | Konsistente Sicherung aller benötigten Datenbanken, … | noch ohne Test |
| OPS-003 | MUSS | Tests mindestens: Unit-Tests (Berechnung), Integrationstests (DB und … | noch ohne Test |
| OPS-004 | MUSS | Bedienungsanleitung, Administratorhandbuch, Rollenmatrix, … | noch ohne Test |
| OPS-005 | SOLL | Überwachung von Fehlern, langen Dispositionsläufen und … | noch ohne Test |

## 2. Abnahmetests (Pflichtenheft §15)

Gezählt werden nur ERP-Tests (`test_erp_*.py`, `frontend/src/erp/`): Die Tests der Grundausstattung aus
VAMIREO.doku nennen mit AT-nn die Abnahmetests des doku-Pflichtenhefts. AT-01 und AT-02 betreffen die
gemeinsame Plattform mit VAMIREO.doku und entfallen seit der Herauslösung (ADR 0021).

| Kennung | Testfall (Anfang) | Testdateien |
|---|---|---|
| AT-01 | Bisheriger VAMIREO.doku-Benutzer meldet sich an und erhält ERP-Recht. | noch ohne Test |
| AT-02 | ERP-Lagermitarbeiter ruft Doku-Klientenakte über API auf. | noch ohne Test |
| AT-03 | Artikel 000123, EAN mit führenden Nullen importieren. | noch ohne Test |
| AT-04 | 100 kg +20 kg −15 kg, anschließend 10 kg von Lager A nach B. | `backend/tests/test_erp_buchungen.py` |
| AT-05 | Zwei Mitarbeiter entnehmen gleichzeitig je 8 Stück bei nur 10 Stück … | `backend/tests/test_erp_buchungen.py` |
| AT-06 | Doppelklick/retry einer Wareneingangsbuchung mit identischem … | `backend/tests/test_erp_buchungen.py` |
| AT-07 | BOM A->B->C->Rohmaterial, Auftrag Menge 10. | `backend/tests/test_erp_stuecklisten.py` |
| AT-08 | BOM A->B->A. | `backend/tests/test_erp_stuecklisten.py` |
| AT-09 | Freigegebene BOM nach Erstellung eines Auftrags ändern. | noch ohne Test |
| AT-10 | Vorfertigung 20 Halbfertigteile, 8 frei lagernd. | `backend/tests/test_erp_stuecklisten.py` |
| AT-11 | Produktionsauftrag: 10 geplant, 4 teilfertig, später 6. | noch ohne Test |
| AT-12 | Einkaufsartikel 12 Ist, 5 reserviert, 8 offen, Min 20, Ziel 50, VE 10. | noch ohne Test |
| AT-13 | Zwei Teillieferungen zu 100 Stück: 30 und 70. | noch ohne Test |
| AT-14 | Vollinventur über zwei Lager inkl. Nullbestandsartikeln. | `backend/tests/test_erp_inventur.py` |
| AT-15 | Inventur Bestand 100, gezählt 96. | `backend/tests/test_erp_inventur.py` |
| AT-16 | Bewegung während gesperrtem Zählfenster. | `backend/tests/test_erp_inventur.py` |
| AT-17 | Inventurabschlusspost wird zweimal gesendet. | `backend/tests/test_erp_inventur.py` |
| AT-18 | Benutzer greift auf fremdes Lager oder fremden ERP-Export zu. | `backend/tests/test_erp_buchungen.py` |
| AT-19 | ERP-Migration und Deployment, danach Doku-Regressionstest. | noch ohne Test |
| AT-20 | Wiederherstellung auf leerem Testsystem. | noch ohne Test |
| AT-21 | Inventurprüfung und Buchung durch unberechtigte Rolle. | `backend/tests/test_erp_inventur.py` |
| AT-22 | Material ist reserviert, aber nicht physisch entnommen. | `backend/tests/test_erp_buchungen.py` |

## 3. Chargenverwaltung

Kennungen aus [`erp/chargenverwaltung.md`](erp/chargenverwaltung.md).

| Kennung | Anforderung | Testdateien |
|---|---|---|
| CH-001 | Durchgängige Chargenrückverfolgung über beliebig viele … | noch ohne Test |
| CH-002 | Rückwärts- und Vorwärtsverfolgung von Chargen | noch ohne Test |
| CH-003 | Verarbeitung mehrerer Chargen innerhalb eines Fertigungsauftrags | noch ohne Test |
| CH-004 | Aufteilung einer Charge auf mehrere Fertigungsaufträge | noch ohne Test |
| CH-005 | Zusammenführung unterschiedlicher Chargen zu einer neuen Charge | noch ohne Test |
| CH-006 | Mengenbezogene Dokumentation sämtlicher Chargenbeziehungen | noch ohne Test |
| CH-007 | Integration in Einkauf, Verkauf, Fertigung und Lager | noch ohne Test |
| CH-008 | Vollständige, nachvollziehbare Dokumentation sämtlicher … | noch ohne Test |

## 4. Herauslösung (HL)

Kennungen aus [`ANFORDERUNG_HERAUSLOESUNG.md`](ANFORDERUNG_HERAUSLOESUNG.md). Viele HL-Anforderungen
betreffen Dokumente, Compose-Dateien oder die CI und werden nicht durch eine Testdatei nachgewiesen.

| Kennung | Anforderung (Anfang) | Testdateien |
|---|---|---|
| HL-001 | Oberste Ordnerstruktur nach TA §14 (backend/, frontend/, e2e/, … | noch ohne Test |
| HL-002 | Herkunftsvermerk: beide Quellen mit Version und Commit stehen im … | noch ohne Test |
| HL-003 | Eigene Versionszählung mit VERSION als einziger Quelle und … | `backend/tests/test_health.py`<br>`backend/tests/test_mail.py` |
| HL-004 | Lizenz GPL-3.0-or-later, © Thomas Warnecke (TA-G11); LICENSE ist … | noch ohne Test |
| HL-005 | CLAUDE.md mit den unveränderten harten Regeln (synthetische Daten, … | noch ohne Test |
| HL-006 | Die Dokumente nach TA §13.2 liegen vor (Zuordnung unter der Tabelle). | noch ohne Test |
| HL-007 | Änderungen nur per Pull Request mit grüner CI; Releases als Tag … | noch ohne Test |
| HL-101 | Backend, Oberfläche und Tests enthalten keinen doku- oder … | `frontend/src/navigation.test.tsx` |
| HL-102 | Die Kopplungen des ERP-Fachteils an doku werden gelöst: Zuordnung von … | noch ohne Test |
| HL-103 | E-Mails laufen über die allgemeine Warteschlange mail_jobs mit … | `backend/tests/test_mail.py` |
| HL-104 | Rollen und Rechte enthalten nur ERP- und sys-Rechte: Lager, … | noch ohne Test |
| HL-105 | Fachlich unverändert: Alle ERP-Funktionen der Quelle stehen im selben … | noch ohne Test |
| HL-106 | Bezeichnungen in Oberfläche, Mails und PDFs lauten „VAMIREO.erp“ … | noch ohne Test |
| HL-107 | Umgebungsvariablen der Anwendung behalten ihre Namen (LH_); Variablen … | noch ohne Test |
| HL-201 | PostgreSQL 17 (TA §2.1). | noch ohne Test |
| HL-202 | Eine Grundmigration 0001 erzeugt das Schema: Kerntabellen und … | noch ohne Test |
| HL-203 | Ein Test vergleicht Name, Typ, Länge und Nullbarkeit aller Spalten … | noch ohne Test |
| HL-204 | Kunden-, Lieferanten- und Artikelnummern bleiben Text (VARCHAR, … | noch ohne Test |
| HL-401 | Lokale Administration mit nicht abschaltbarer Zwei-Faktor-Anmeldung … | `backend/tests/factories.py`<br>`backend/tests/test_zwei_faktor.py`<br>`frontend/src/components/Header.test.tsx`<br>`frontend/src/components/Mfa.test.tsx` |
| HL-402 | Sys-Rechte nur für lokale Konten; Sys-Rollen und ERP-Rollen nie an … | `backend/tests/test_admin.py`<br>`backend/tests/test_cli.py`<br>`backend/tests/test_departments.py`<br>`backend/tests/test_endpunkte.py`<br>`backend/tests/test_sys_rechte.py` |
| HL-403 | Windows-Anmeldung über Kerberos (nur AES, ohne Sys-Rechte) mit … | `backend/tests/kdc.py`<br>`backend/tests/test_endpunkte.py`<br>`backend/tests/test_kerberos.py`<br>`frontend/src/components/Login.test.tsx`<br>`frontend/src/components/admin/WindowsLogin.test.tsx` |
| HL-404 | Sys-Bereich in der Pflichtgliederung nach TA §5.1; ERP-Einstellungen … | `backend/tests/test_sys_rechte.py`<br>`backend/tests/test_system.py`<br>`frontend/src/navigation.test.tsx` |
| HL-405 | Links zu anderen VAMIREO-Anwendungen in sys → Einstellungen frei … | `backend/tests/test_endpunkte.py`<br>`backend/tests/test_system.py`<br>`frontend/src/components/Sidebar.test.tsx`<br>`frontend/src/components/admin/AdminSystem.test.tsx` |
| HL-406 | Info: Software-Info aus VERSION, Changelog-Seite aus CHANGELOG.md. … | `backend/tests/test_handbuch.py` |
| HL-407 | E-Mail nach TA §8: Mailserver, Testmail, Vorlagen, Versandprotokoll; … | `backend/tests/test_mail_sys.py`<br>`backend/tests/test_mailpit.py` |
| HL-408 | PWA mit eigenem Namen „VAMIREO.erp“, Seite „Keine Verbindung“ und … | `frontend/src/pwa/pwa.test.tsx` |
| HL-409 | Navigationsfarbe: das ERP-Petrol der Quelle (#0a4047) ist die feste … | noch ohne Test |
| HL-410 | Sicherheit: CSP default-src 'self' und Sicherheits-Header im … | `backend/tests/test_proxy_header.py` |
| HL-411 | Test, dass jeder Endpunkt Authentifizierung und Autorisierung prüft … | `backend/tests/test_endpunkte.py` |
| HL-412 | Mobile Endgeräte: Bedienung ab 360 px Breite ohne waagerechtes … | noch ohne Test |
| HL-501 | Docker Compose mit eigenem Projektnamen vamireo-erp sowie eigenen … | noch ohne Test |
| HL-502 | Genau ein veröffentlichter Port (Standard 8091), standardmäßig nur an … | noch ohne Test |
| HL-503 | Der vorgeschaltete nginx beendet TLS und leitet an den … | `backend/tests/test_proxy_header.py` |
| HL-504 | Weitergeleitete Header werden nur von konfigurierten Proxy-Adressen … | noch ohne Test |
| HL-505 | Die Adresse ist anpassbar und steht nur in LH_PUBLIC_URL. Im … | `backend/tests/test_herkunft.py` |
| HL-506 | Für Kerberos beschreibt docs/INSTALLATION.md: SPN HTTP/<Adresse>, … | `backend/tests/test_kerberos.py` |
| HL-507 | Skripte install, update, backup, restore, uninstall, create-admin und … | `backend/tests/test_startpruefung.py` |
| HL-508 | Das Ziel läuft neben VAMIREO.doku auf demselben Host ohne Konflikte … | noch ohne Test |
| HL-509 | Images reproduzierbar gebaut; keine CDNs, keine Webfonts von außen, … | noch ohne Test |
| HL-601 | GitHub Actions: Lint, Backend- und Frontend-Tests, Build, Migration … | noch ohne Test |
| HL-602 | Die Tests sind im Testreport ehrlich nachgewiesen (TA §13). | noch ohne Test |
| HL-603 | Ziel WCAG 2.2 AA; axe meldet in den E2E-Tests keine schweren Verstöße. | noch ohne Test |
| HL-413 | Mitteilungen per WhatsApp | noch ohne Test |
| HL-701 | Ablauf der Inbetriebnahme mit leerer Datenbank als Checkliste in … | noch ohne Test |
