# Ergänzung zum Pflichtenheft – Chargenverwaltung und Chargenrückverfolgung

Quelle: „Ergänzung zum Pflichtenheft – VAMIREO.erp, Modul Chargenverwaltung und
Chargenrückverfolgung“ (Projektleitung, 27.11.2026). Inhaltlich übernommen und mit
Anforderungs-IDs versehen, damit Commits, Tests und Issues darauf verweisen können. Die Spalte
**Schritt** zeigt, in welcher Version die Anforderung umgesetzt wird (Umsetzungsplan unten).
Entscheidungen zu offenen Punkten: offene Fragen Nr. 54 und Nr. 55.

## 1. Zielsetzung

Vollständige, mehrstufige Chargenverwaltung mit lückenloser Rückverfolgbarkeit vom Rohmaterial
über alle Fertigungsstufen bis zum Verkauf. Für die Kaffeerösterei:

Wareneingang → Rohmaterialcharge → Röstung → Röstcharge → ggf. Mischung → Mischcharge →
Verpackung → Fertigproduktcharge → Warenausgang → Kunde.

Die Chargenverwaltung ist ein branchenunabhängiger Bestandteil der Warenwirtschaft.

## Umsetzungsplan (Teilschritte)

| Schritt | Version | Inhalt | Abnahmekriterien |
| --- | --- | --- | --- |
| 1 | 0.30.0 | Chargen in Lager und Wareneingang: Artikelfelder, Chargenarten und Nummernkreise, Chargenstamm, Bestand je Charge und Lagerplatz, Wareneingang mit mehreren Chargen, Qualitätsstatus, Menü „Chargenverwaltung“, Etiketten | 1, 2, 13 (Lager), 14, 16, 18 |
| 2a | 0.31.0 | Fertigungsaufträge: Stücklisten-Snapshot, Status, Materialliste mit Chargenvorschlag und Reservierung, Rückmeldung (Verbrauch und Zugang in einer Buchung), neue Charge, Chargengenealogie, Mengenbilanz | 3, 4, 8, 13 (Fertigung), 17 (allgemein) |
| 2b | 0.32.0 | Bedarfsauflösung: Fertigungsvorschläge aus Mindestbestand und Fehlmengen bestätigter Kundenaufträge, mehrstufig über die Stückliste, Bestellvorschläge für Einkaufsteile, Mindestlos und Rundung, Ausschuss | – (Nr. 54, VOR-007) |
| 3a | 0.33.0 | Röstung: Röster mit Kapazität, Röstmeldung je Röstvorgang mit Einbrand (kg/%), Ausbeute, Warnung gegen den Richtwert, Röstprotokoll und Einbrand-Auswertung (PDF/CSV); Umbuchung ins Rohmateriallager nach der Wareneingangsprüfung | 5 |
| 3b | 0.38.0 | Mischung (Soll-/Ist-Anteile), Abfüllung (Gut-/Ausschusstüten, Kaffeeentnahme, Rest), Chargenetiketten aus der Rückmeldung, MHD-Regel | 6, 7 |
| 4a | 0.35.0 | Lieferschein und Warenausgang mit Chargen (aus dem Kundenauftrag und ohne Auftrag); Retouren als 0.36.1 | 9, 15 |
| 4b | 0.37.0 | Rechnung mit E-Rechnung (Auftragsbearbeitung, Nr. 53/60), Chargennummern optional auf der Rechnung | – (Nr. 60) |
| 5 | 0.40.0 | Rückwärts-/Vorwärtsverfolgung, Netzwerkansicht, Sperre mit Folgechargen, Rückrufbericht, Auswertungen (PDF/CSV) | 10, 11, 12, 17 (vollständig) |

Schritt 3 wurde am 28.11.2026 geteilt (Nr. 58): zuerst die Röstung mit auswertbarem Einbrand,
danach Mischung und Abfüllung.
Am 28.11.2026 wurde festgelegt, nach Mischen und Abfüllen zuerst Lieferschein und Rechnung
(E-Rechnung) umzusetzen; die Rückverfolgung folgt als 0.37.0 (Nr. 60). Die Fragen vor den
nächsten Schritten stehen in `docs/offene-fragen.md` (Nr. 59 für 0.34.0, Nr. 60 für 0.35.0/0.36.0).
Am 03.12.2026 wurden Arbeitsgruppen und Lohnanteil (Nr. 65) als 0.36.0 eingeschoben; die
Rechnung folgt als 0.37.0, die übrigen Schritte verschieben sich um eine Version.

Schritt 2 wurde am 27.11.2026 geteilt (Nr. 56): Die Bedarfsauflösung zieht laufende Fertigung und
Reservierungen ab (VOR-004) und braucht deshalb zuerst die Fertigungsaufträge. In der Spalte
„Schritt“ der Tabellen unten steht „2“ für 2a, soweit nicht anders vermerkt.

## 2. Allgemeine Anforderungen

| ID | Anforderung | Schritt |
| --- | --- | --- |
| CH-001 | Durchgängige Chargenrückverfolgung über beliebig viele Fertigungsstufen | 2, 5 |
| CH-002 | Rückwärts- und Vorwärtsverfolgung von Chargen | 5 |
| CH-003 | Verarbeitung mehrerer Chargen innerhalb eines Fertigungsauftrags | 2 |
| CH-004 | Aufteilung einer Charge auf mehrere Fertigungsaufträge | 2 |
| CH-005 | Zusammenführung unterschiedlicher Chargen zu einer neuen Charge | 2, 3 |
| CH-006 | Mengenbezogene Dokumentation sämtlicher Chargenbeziehungen | 2 |
| CH-007 | Integration in Einkauf, Verkauf, Fertigung und Lager | 1–4 |
| CH-008 | Vollständige, nachvollziehbare Dokumentation sämtlicher Chargenbewegungen | 1 |

## 3. Artikelstammdaten (CH-ART)

| ID | Anforderung | Schritt |
| --- | --- | --- |
| CH-ART-001 | Chargenpflichtig ja/nein – individuell für Rohmaterial, Zwischen-, Fertigprodukte und Verpackungsmaterial | 1 |
| CH-ART-002 | Chargenart je Artikel | 1 |
| CH-ART-003 | Automatische oder manuelle Chargennummernvergabe | 1 |
| CH-ART-004 | Mindesthaltbarkeitsdatum erforderlich ja/nein; Standardhaltbarkeit in Tagen | 1 |
| CH-ART-005 | Entnahmestrategie FIFO, FEFO oder manuell | 1 (Vorschlag beim Buchen), 2 (Fertigung) |
| CH-ART-006 | Verpackungseinheit und Menge bzw. Gewicht je Verpackungseinheit (vorhanden seit 0.21.0) | 1 |
| CH-ART-007 | Keine bestandswirksame Buchung chargenpflichtiger Artikel ohne Chargenzuordnung | 1 |

## 4. Chargenarten und Nummernvergabe (CH-NR)

| ID | Anforderung | Schritt |
| --- | --- | --- |
| CH-NR-001 | Chargenarten vorbelegt: Rohmaterialcharge RM, Röstcharge RO, Mischcharge MI, Verpackungscharge VP, Allgemeine Fertigungscharge FE; weitere administrativ anlegbar | 1 |
| CH-NR-002 | Automatische Nummer `[Präfix]-[JJJJMMTT]-[laufende Nummer]`, z. B. RM-20261127-0001 | 1 |
| CH-NR-003 | Nummernkreise und Präfixe administrativ konfigurierbar; interne Chargennummer systemweit eindeutig | 1 |
| CH-NR-004 | Externe Lieferantenchargennummer zusätzlich dauerhaft speichern | 1 |

## 5. Chargenstammdaten (CH-STAMM)

| ID | Anforderung | Schritt |
| --- | --- | --- |
| CH-STAMM-001 | Je Charge: interne ID und Nummer, Lieferantencharge, Artikel, Chargenart, Lieferant, Ursprungsland, Wareneingangs- und Herstellungsdatum, MHD, ursprüngliche Menge, aktueller/reservierter/verfügbarer Bestand, Einheit, Lagerort und -platz, Wareneingangsbeleg, Fertigungsauftrag, Vorgänger-/Folgechargen, Status, Bemerkungen, Dokumente, Historie | 1 (Fertigung/Genealogie: 2) |
| CH-STAMM-002 | Angezeigte Felder richten sich nach der Chargenart | 1 |
| CH-STAMM-003 | Bestände nie direkt in den Stammdaten ändern – nur aus gebuchten Bewegungen | 1 |

## 6. Wareneingang (CH-WE)

| ID | Anforderung | Schritt |
| --- | --- | --- |
| CH-WE-001 | Beim Wareneingang neue Charge anlegen oder geeignete bestehende wählen | 1 |
| CH-WE-002 | Erfassen: Lieferant, Lieferantencharge, interne Charge, Eingangsmenge, Anzahl und Gewicht je Verpackungseinheit, Ursprungsland, Lagerort/-platz, MHD (falls erforderlich) | 1 |
| CH-WE-003 | Gesamtmenge automatisch aus den Verpackungseinheiten (Beispiel: 10 Säcke × 69 kg = 690 kg) | 1 |
| CH-WE-004 | Ein Wareneingang unterstützt mehrere Chargen desselben Artikels | 1 |

## 7.–10. Fertigung (CH-FA, CH-ROE, CH-MI, CH-VP)

| ID | Anforderung | Schritt |
| --- | --- | --- |
| CH-FA-001 | Komponenten des Fertigungsauftrags aus der Stückliste; für chargenpflichtige Komponenten geeignete verfügbare Chargen vorschlagen, durch Berechtigte änderbar | 2 |
| CH-FA-002 | Geplante, reservierte und tatsächlich verbrauchte Chargenmengen unterscheiden; nur gebuchte Verbräuche zählen für die Rückverfolgung | 2 |
| CH-FA-003 | Teilfertigungen, Restmengen und mehrere Fertigungsbuchungen je Auftrag | 2 |
| CH-ROE-001 | Röstung: eine oder mehrere Rohmaterialchargen → neue Röstcharge je Röstvorgang; dokumentiert werden Auftrag, Chargen, eingesetzte Mengen, geplante und tatsächliche Ausbringung, Röstverlust (kg), Einbrand (%), Datum/Uhrzeit, Mitarbeiter, optional Röstmaschine und Röstprofil | 3 |
| CH-ROE-002 | Einbrand (%) = (Rohkaffeegewicht − Röstkaffeegewicht) / Rohkaffeegewicht × 100 (Beispiel 10 kg → 8,4 kg: 1,6 kg, 16 %); für Produktions- und Zollauswertungen gespeichert | 3 |
| CH-ROE-003 | Abschlussbuchung: Rohmaterial ausbuchen, Röstkaffee unter der neuen Röstcharge einbuchen; Röstcharge dauerhaft mit allen Rohmaterialchargen verbunden | 3 |
| CH-MI-001 | Mischung von Roh- oder Röstkaffeechargen, vor und nach der Röstung, mehrstufig; Mischcharge dauerhaft mit Vorgängern und Mengen verbunden; ursprüngliche Rohmaterialchargen jederzeit ermittelbar | 3 |
| CH-VP-001 | Verpackung als eigene Fertigungsstufe: Auftrag, verwendete Chargen und Mengen, Fertigartikel, Füllgewicht, Anzahl Verpackungseinheiten, abgefüllte Menge, Verpackungsverluste, Datum, MHD, erzeugte Verpackungscharge | 3 |
| CH-VP-002 | Eine Röstcharge für mehrere Fertigartikel und Gebindegrößen; je Fertigartikel eine eigene Verpackungscharge; Restbestand bleibt (Beispiel 8,4 kg → 16 × 250 g, 8 × 500 g, 0,4 kg Rest) | 3 |
| CH-VP-003 | Chargenpflichtige Verpackungsmaterialien in die Rückverfolgung einbeziehen | 3 |

## 11. Chargengenealogie (CH-GEN)

| ID | Anforderung | Schritt |
| --- | --- | --- |
| CH-GEN-001 | n:m-Beziehungen: mehrere Vorgänger, mehrere Folgechargen, anteilige Verwendung in mehreren Aufträgen, Zusammenführung | 2 |
| CH-GEN-002 | Je Beziehung Fertigungsvorgang, tatsächlich verwendete Menge und Einheit | 2 |
| CH-GEN-003 | Eindeutige Zuordnung von Eingangs- zu Ausgangschargen; pauschal nur bei tatsächlicher gemeinsamer Verarbeitung | 2, 3 |
| CH-GEN-004 | Zyklische Chargenbeziehungen technisch verhindern | 2 |

## 12. Rückverfolgung (CH-RV)

| ID | Anforderung | Schritt |
| --- | --- | --- |
| CH-RV-001 | Rückwärts von einer Fertigproduktcharge: Verpackungs-, Misch-, Röst-, Rohmaterialchargen, Lieferantenchargen, Lieferanten, Ursprungsland, Wareneingangsbelege, Mengen, Fertigungsaufträge | 5 |
| CH-RV-002 | Vorwärts von einer Rohmaterialcharge: Zwischen- und Fertigprodukte, Restbestände, Lagerorte/-plätze, ausgelieferte Mengen, Kunden, Lieferscheine, Warenausgangsdaten | 5 |
| CH-RV-003 | Rekursiv über sämtliche Fertigungsstufen | 5 |

## 13. Lager und Bestandsführung (CH-LAG)

| ID | Anforderung | Schritt |
| --- | --- | --- |
| CH-LAG-001 | Chargenbezogen: Wareneingang, Warenausgang, Fertigungsentnahme und -zugang, Umlagerung, Reservierung, Inventur, Bestandskorrektur, Ausschuss, Retoure, Storno | 1 (Lagerbuchungen, Wareneingang, Storno), 2 (Fertigung, Reservierung), 4 (Warenausgang, Retoure); Inventur folgt mit dem Inventurmodul |
| CH-LAG-002 | Eine Umlagerung erzeugt keine neue Charge | 1 |
| CH-LAG-003 | Chargenbestände je Artikel, Lagerort und Lagerplatz auswertbar | 1 |
| CH-LAG-004 | Negative Bestände und Doppelentnahmen serverseitig und transaktionssicher verhindern | 1 |

## 14. Status und Qualitätssicherung (CH-QS)

| ID | Anforderung | Schritt |
| --- | --- | --- |
| CH-QS-001 | Qualitätsstatus: Freigegeben, In Quarantäne, Gesperrt, Zurückgerufen | 1 |
| CH-QS-002 | Bestandsstatus automatisch: Verfügbar, Vollständig reserviert, Aufgebraucht; getrennt vom Qualitätsstatus | 1 (Reservierung: 2) |
| CH-QS-003 | Gesperrte, zurückgerufene oder in Quarantäne befindliche Chargen nicht regulär verarbeiten oder verkaufen | 1 (Lager), 2 (Fertigung), 4 (Verkauf) |
| CH-QS-004 | Bei Sperre betroffene Folgechargen automatisch ermitteln und gesammelt sperren | 5 |

## 15. Verkauf und Warenausgang (CH-VK)

| ID | Anforderung | Schritt |
| --- | --- | --- |
| CH-VK-001 | Bei Kommissionierung und Warenausgang die tatsächlich ausgelieferte Charge erfassen; mehrere Chargen je Lieferscheinposition | 4 |
| CH-VK-002 | Dauerhaft verknüpft: Kunde, Kundenauftrag, Lieferschein, Artikel, Chargennummer, Menge, Auslieferungsdatum | 4 |
| CH-VK-003 | Chargennummer auf dem Lieferschein, optional auf weiteren Verkaufsbelegen | 4 |

## 16. Benutzeroberfläche (CH-UI)

| ID | Anforderung | Schritt |
| --- | --- | --- |
| CH-UI-001 | Menüpunkt „Chargenverwaltung“ in VAMIREO.erp | 1 |
| CH-UI-002 | Chargenübersicht mit Suche, Sortierung und Filtern (Chargen-/Lieferantenchargennummer, Artikel, Lieferant, Chargenart, Lagerort, Lagerplatz, Status, Herstellungsdatum, MHD, Verfügbarkeit) | 1 |
| CH-UI-003 | Detailansicht mit Registerkarten: Übersicht, Lagerbestände, Warenbewegungen, Vorgänger-/Folgechargen, Fertigungsaufträge, Warenausgänge und Kunden, Dokumente, Änderungshistorie | 1 (Übersicht, Bestände, Bewegungen, Dokumente des Wareneingangs, Historie), 2–4 (übrige) |
| CH-UI-004 | Interaktive grafische Netzwerkansicht mit anklickbaren Chargen und Mengen an den Verbindungen | 5 |

## 17. Etikettendruck (CH-ETI)

| ID | Anforderung | Schritt |
| --- | --- | --- |
| CH-ETI-001 | Platzhalter: Artikelnummer und -bezeichnung, interne und Lieferantenchargennummer, Herstellungsdatum, MHD, Nettogewicht, Ursprungsland, Barcode, QR-Code | 1 |
| CH-ETI-002 | Druck aus Wareneingang, Fertigungsauftrag und Chargendetail | 1 (Wareneingang, Chargendetail), 2 (Fertigungsauftrag) |
| CH-ETI-003 | QR-Code führt angemeldete Berechtigte direkt zur Chargendetailansicht | 1 |

## 18. Auswertungen und Produktrückruf (CH-AUS)

| ID | Anforderung | Schritt |
| --- | --- | --- |
| CH-AUS-001 | Chargenbestandsliste, Bewegungsprotokoll, Rohmaterialverbrauch, Ausbeute, Röstverluste/Einbrand, bevorstehendes MHD, gesperrte Chargen, Genealogie, Rückrufbericht, Mengenbilanz, Zoll-Datengrundlage – als PDF und CSV | 5 |
| CH-AUS-002 | Rückrufbericht zu einer Charge mit Folgechargen, Restbeständen, Lagerorten, ausgelieferten Mengen, Kunden und Lieferscheinen | 5 |

## 19. Berechtigungen und Protokollierung (CH-RECHT)

| ID | Anforderung | Schritt |
| --- | --- | --- |
| CH-RECHT-001 | Einzelrechte: Chargen anzeigen, anlegen, Stammdaten bearbeiten, freigeben, sperren, Chargenbuchungen stornieren, Produktrückrufe verwalten, Auswertungen exportieren | 1 (anzeigen, anlegen, bearbeiten, freigeben, sperren; Storno über die vorhandenen Lagerrechte), 5 (Rückruf, Export) |
| CH-RECHT-002 | Alle relevanten Änderungen und Buchungen mit Benutzer, Zeitpunkt und Inhalt protokollieren; abgeschlossene Buchungen nicht unprotokolliert ändern oder löschen; Korrekturen per Storno und Neubuchung | 1 |

## 20. Technische Anforderungen (CH-TECH)

| ID | Anforderung | Schritt |
| --- | --- | --- |
| CH-TECH-001 | Bestehende Funktionen, Tabellen und Geschäftslogik weiterverwenden; keine parallelen Module | alle |
| CH-TECH-002 | Chargenbeziehungen relational über IDs, nicht in Textfeldern; Dezimaltypen für Mengen; einheitliche Umrechnung g/kg/Stück | alle |
| CH-TECH-003 | Transaktionssichere Buchungen, eindeutige Nummern bei paralleler Nutzung, serverseitige Pflichtfeldprüfung, keine redundanten Bestandsdaten, performante rekursive Abfragen, automatisierte Migrationen, Docker-kompatibel, Erhalt aller bestehenden Daten | alle |
| CH-TECH-004 | Kontrollierte Erstzuordnung vorhandener Lagerbestände; unbekannte historische Lieferantenchargen nicht durch erfundene Angaben ersetzen | 1 |

Die im Original vorgeschlagenen Tabellen (`batches`, `batch_relations`, `batch_stock`,
`batch_movements`, `production_batch_inputs/-outputs`, `delivery_batch_allocations`,
`batch_audit_log`) werden an die bestehende Architektur angepasst: Bestand und Bewegungen je
Charge entstehen als Erweiterung der vorhandenen Bestands- und Journaltabellen
(`erp_stock_balances`, `erp_stock_movement_lines`) um die Charge – kein zweites Bestandssystem.

## 21. Abnahmekriterien

| Nr. | Szenario | Schritt |
| --- | --- | --- |
| 1 | Wareneingang eines Rohmaterials mit Lieferantencharge | 1 |
| 2 | Wareneingang mehrerer Chargen desselben Artikels | 1 |
| 3 | Teilentnahme einer Rohmaterialcharge für einen Röstauftrag | 2 |
| 4 | Verarbeitung mehrerer Rohmaterialchargen in einem Röstauftrag | 2 |
| 5 | Automatische Berechnung des Einbrands | 3 |
| 6 | Erzeugung einer Mischcharge aus mehreren Röstchargen | 3 |
| 7 | Verpackung einer Röstcharge in unterschiedlichen Gebindegrößen | 3 |
| 8 | Korrekte Verwaltung verbleibender Restmengen | 2 |
| 9 | Verkauf eines Fertigproduktes mit Chargenzuordnung | 4 |
| 10 | Vollständige Rückverfolgung vom Kunden bis zum Rohmateriallieferanten | 5 |
| 11 | Vollständige Vorwärtsverfolgung vom Rohmaterial bis zum Kunden | 5 |
| 12 | Ermittlung sämtlicher betroffener Chargen bei einem Produktrückruf | 5 |
| 13 | Verhinderung der Verarbeitung gesperrter Chargen | 1 (Lager), 2 (Fertigung) |
| 14 | Verhinderung negativer Chargenbestände | 1 |
| 15 | Korrekte Verarbeitung von Stornierungen und Retouren | 1 (Storno), 4 (Retoure) |
| 16 | Gleichzeitige Buchung durch mehrere Mitarbeiter ohne Doppelentnahmen | 1 |
| 17 | Vollständige Mengenbilanz über sämtliche Fertigungsstufen | 2, 5 |
| 18 | Etikettendruck mit Chargennummer und MHD | 1 |
