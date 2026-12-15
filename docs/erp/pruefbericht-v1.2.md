# Prüfergebnis zum Pflichtenheft VAMIREO.erp – Rösterei (v1.2)

**Stand:** 16.11.2026 · **Prüfgegenstand:** vollständige Version 1.1, fachliche Lücken im durchgehenden Röstereibetrieb.

## Bereits gut abgedeckt (Version 1.1)

- Gemeinsame VAMIREO-Identitäten und Lager-/ERP-Rechte ohne Zugriff auf Doku-Akten.
- Mehrstufige Stücklisten und reale gewichtete Produktionsbuchungen inkl. 25 kg Rohkaffee → 21 kg Röstkaffee mit 4 kg Einbrand.
- Roh-/Röst-/Packungschargen, Rückverfolgbarkeit, Grund-Abfüllung, Trays, zollbezogene Basisberichte und Inventur.
- Atomare Lagerbuchungen, Korrekturen, Berechtigungs- und Idempotenztests.

## Wesentliche Lücken und neue Kapitel

| Prüfpunkt | Einstufung | Ergänzung |
|---|---|---|
| Rohkaffee-Annahme, Prüfsperren, Nettogewichte, Herkunft | kritisch | RAW-001–005, 7.7 |
| Arbeitsfolge, Röstmaschine, Wägepunkt, Warte-/Freigabezeit | hoch | FLOW-001–007, 7.8 |
| Pre-Roast-/Post-Roast-Mischung, Mahlen, Nacharbeit | kritisch | BLEND/GRIND/REWORK, 7.9 |
| Nennfüllmenge vs. Ist-Netto, Überfüllung, Ausschuss | kritisch | FILL-001–007, 7.10 |
| Beleg-/Zoll-/physischer Mengenabgleich und Sonderverwendung | kritisch | TAX-011–016, 7.11 |
| Dokumentierte QS-/HACCP-Kontrollen und Rückrufworkflow | kritisch | QA-001–006, 7.12 |
| EUDR-Referenzen für reale Lieferkettenrolle | hoch | ORIGIN-001–003, 7.13 |
| Ausbeutegesteuerte Planung und chargengenaue Inventur | hoch | PLAN-COFFEE/INV-COFFEE, 7.14 |
| Messbelege, Status, Buchungs- und Exportintegrität | hoch | DATA-COFFEE-004–006, 7.15 |

## Verbindliche Musterfälle

1. **Röstung:** 25,000 kg Rohkaffee → 21,000 kg Röstkaffee. 4,000 kg Einbrand = 16 %.
2. **Abfüllung (Ist-Menge):** 80 Beutel × 0,252 kg = 20,160 kg und 0,840 kg Rest; aufgedruckte 250 g sind kein Ist-Verbrauch.
3. **Planung:** 42 kg Röstkaffee / 84 % Ausbeute = 50 kg Rohkaffee; zwei 25-kg-Chargen. Bei 45 kg verfügbar fehlen 5 kg.
4. **Zoll:** Röst-, Lager- und Steuerereignis sind eigene Nachweise. Nach Mahlung, Mischung oder Verpackung ist ohne weiteren Steuertatbestand keine zweite pauschale Röststeuerbemessung anzusetzen.

## Fachentscheidungen / Freigabe vor Echtbetrieb

1. Betrieb als zugelassenes Steuerlager **oder** Herstellung außerhalb Steuerlagers; vorhandene Auflagen des Hauptzollamtes und anerkanntes Aufzeichnungsformat.
2. Rösttechnik: Chargenkapazität, Wägezeitpunkt, Waagen, typische Einbrand-/Ausschussgrenzen, Maschinenprotokolle.
3. Rohkaffee- und Produktfreigabe: Prüfprotokoll und HACCP-Kontrollpunkte.
4. Messverfahren, Prüfumfang und zugelassene Grenzwerte für Fertigpackungen sowie MHD-/Etikettenregeln.
5. Unternehmensrolle nach EUDR, Lieferkette, Verfügbarkeit von Referenz-/Herkunftsdaten und anzuwendender Starttermin.
6. Vertrieb/Abgaben: Wie werden Packungslose konkret an Händler, Laden, Kunden und ggf. interne Stellen abgegeben?

## Quellen (Abruf und Prüfung 16.11.2026)

- [KaffeeStG § 11](https://www.gesetze-im-internet.de/kaffeestg_2009/__11.html), [KaffeeStV §§ 3, 9, 20a](https://www.gesetze-im-internet.de/kaffeestv_2010/BJNR333400009.html)
- [VO (EG) 178/2002, Art. 18 – Rückverfolgbarkeit](https://eur-lex.europa.eu/eli/reg/2002/178/oj)
- [VO (EG) 852/2004, Art. 5 – HACCP](https://eur-lex.europa.eu/eli/reg/2004/852/oj)
- [EU-Kommission – EUDR und Anwendungsdaten](https://environment.ec.europa.eu/topics/forests/deforestation/eu-deforestation-regulation-eudr_en)
- [Fertigpackungsverordnung](https://www.gesetze-im-internet.de/fpackv/BJNR250410020.html), [LMIV 1169/2011](https://eur-lex.europa.eu/eli/reg/2011/1169/oj), [EU 2023/915 – Kontaminanten](https://eur-lex.europa.eu/eli/reg/2023/915/oj)

**Die Prüfung betrifft die fachliche Spezifikation, nicht eine auditierte Ist-Implementierung oder ein behördlich genehmigtes Verfahren.**
