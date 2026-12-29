# Entwicklungsplan

Stand: 15.12.2026 (0.1.0). Grundlage ist Abschnitt 7 von [`ANFORDERUNG_HERAUSLOESUNG.md`](ANFORDERUNG_HERAUSLOESUNG.md).
Die Aufwände sind grobe Schätzungen in Arbeitstagen (AT) und werden hier fortgeschrieben.

Versionen nach „Keep a Changelog“ und Semantic Versioning; die Nummer steht nur in `VERSION`
(HL-003). Version 1.0.0 ist der abgenommene Echtbetrieb. Releases erhalten den Tag `vX.Y.Z`
(HL-007).

## Versionen bis 1.0.0

Ziel ist der **Echtbetrieb ab 01.01.2027** (Nr. 79 h). Der Zeitplan ist wegen der Feiertage eng;
er gilt nur, solange der Umfang beim fachlichen Stand von VAMIREO 0.37.5 bleibt.

| Version | Zeitraum | Status | Inhalt | Anforderungen | Aufwand |
|---|---|---|---|---|---|
| 0.1.0 | 15.–17.12.2026 | **fertig** | Grundausstattung aus VAMIREO.doku 0.5.5 und ERP-Fachteil aus VAMIREO 0.37.5 zusammengeführt, Grundmigration, alle Tests grün, Compose für den Betrieb neben VAMIREO.doku, CI, Skripte, Handbücher und Dokumente | HL-001–007, 101–107, 201–204, 401–412, 501–509, 601–603 | 3 AT |
| 0.2.0 | 15.12.2026 (geplant 18.–22.12.) | **fertig, Abnahme offen** | Neue Handbuchbilder mit Demodaten-Werkzeugen (`tools/`), weitere Browser-Tests für ERP-Seiten, Reste aus doku entfernt, Vorbelegung der App-Links korrigiert; Erfahrungen aus der Probeinstallation folgen als 0.2.x | HL-406, 412, 603 | 2–3 AT |
| 0.2.1 | 15.12.2026 | **fertig, Abnahme offen** | Aus der Probeinstallation: Startprüfung für Basis-DN und Gruppen-DN, verständliche Meldung statt Serverfehler bei Fehlern der Verzeichnissuche | AUTH-004 | 0,5 AT |
| 0.2.2 | 15.12.2026 | **fertig, Abnahme offen** | Aus der Abnahme (M4, M6): Hinweis „Keine Verbindung zum Server“ und Startseite ohne Verbindung, Startprüfung des Kerberos-Dienstprinzipals, Hinweis zur Rolle Verzeichnisadministration | HL-408, 403 | 0,5 AT |
| 0.3.0 | 16.12.2026 | **fertig, Abnahme offen** | Begleitpapiere zur Rechnung (Nr. 82): Hochladen im Entwurf, Festschreiben beim Ausgeben, Versand als eigene Dateien nach der Rechnung, zusätzliche Belege in der E-Rechnung; neuer Abnahmepunkt M11 | Nr. 82, DAT-002, SEC-003 | 2 AT |
| Abnahme | 23.12. und 28.–30.12.2026 | geplant | Installation auf dem Docker-Host neben VAMIREO.doku, Prüfungen nach [`ABNAHME.md`](ABNAHME.md); Korrekturen als 0.2.x | HL-701 | 2–3 AT |
| 0.3.1 | 16.12.2026 | **fertig** | ERP-Daten der Probezeit entfernen, Einstellungen und Kataloge behalten (`scripts/fachdaten-entfernen`) | Nr. 83, SEC-003 | 0,5 AT |
| 0.3.2 | 16.12.2026 | **fertig** | Standard-Preisgruppe für Kunden ohne Preisgruppe; Gegenkonto und Kostenstelle am Verkaufspreis, in die Rechnungsposition übernommen | Nr. 84, DB-001 | 1 AT |
| 0.4.0 | 16.12.2026 | **fertig, Abnahme offen** | Inventur (Voll-, Teil-, Erstinventur), Inventurliste, blinde Erfassung, Sperre, Prüfung mit Nachzählung, Vier-Augen-Freigabe, Bericht mit Hinweiswerten; neuer Abnahmepunkt M12 | Nr. 85, INV-001–010, AT-14–17, AT-21 | 3 AT |
| 0.5.0 | 17.12.2026 | **fertig, Abnahme offen** | E-Mail-Texte der Belege als Vorlagen je Belegart, beim Senden änderbar; Export der Ausgangsrechnungen als DATEV-Buchungsstapel mit Debitorenkonto, BU-Schlüssel, Exportläufen und Zurücknehmen; neuer Abnahmepunkt M13 | Nr. 86, SEC-003 | 2,5 AT |
| 0.5.1 | 17.12.2026 | **fertig** | Einheiten & Gruppen in Reitern, Bezeichnungen jederzeit korrigierbar; Rechnungsentwurf rechnet Preis, Steuersatz und Lohnanteil schon während der Eingabe | Nr. 87 | 1 AT |
| 0.6.0 | 21.12.2026 | **fertig** | Beistellung für die Lohnfertigung: Artikelart „Beistellung“ mit Kunde als Eigentümer und wählbarer Lagerführung, Buchungsgrund „Zugang Beistellung“, Verkauf über den gefertigten Artikel mit Lieferschein und Sammelrechnung | Nr. 64 | 2 AT |
| 0.7.0 | 21.12.2026 | **fertig** | Lohnfertigung in der Praxis: Fertigungsauftrag ohne Stückliste, Kundenartikelnummern je Kunde, Sammellieferschein über alle offenen Aufträge eines Kunden, Liefermengen aus Aufträgen höchstens Bestand; Lieferschein ohne Auftrag unverändert; neuer Abnahmepunkt M15 | Nr. 88, Nr. 64 | 2 AT |
| 0.7.1 | 21.12.2026 | **fertig** | Unbenutzte Artikel löschen (Preise, Lieferanten und Kundenartikelnummern werden mitgelöscht, sonst Hinweis auf „passiv“); Häkchen „Lagerführung“ bei allen Artikelarten außer Dienstleistung; klarere Meldung im Fertigungsauftrag | ART-005 | 0,5 AT |
| 0.8.0 | 21.12.2026 | **fertig** | Sachkonten (Reiter Fibu); Gegenkonto und Kostenstelle am Verkaufspreis und in der Rechnung nur als Auswahl aus Sachkonten und Arbeitsgruppen; Arbeitsgruppe je Rückmeldung (Pflicht, Auswertung nach 1.0.0) | Nr. 89 | 1 AT |
| 0.8.1 | 22.12.2026 | **fertig** | Inventur: Kommentar bei Abweichungen freiwillig, auffällige Abweichungen markiert; Kommentarpflicht als Schalter in der Inventurschwelle | Nr. 85 (d) | 0,25 AT |
| 1.0.0 | 22.12.2026 | **fertig**; freigegeben am 26.12.2026 (M13 folgt im Januar 2027) | Freigabe, ERP-Daten der Probezeit entfernt (oder leer neu installiert), Echtbetrieb ab 01.01.2027; danach Löschen der bisherigen VAMIREO-Instanz | HL-701 | 0,5 AT |

## Nach 1.0.0

| Version | Datum | Status | Inhalt | Bezug | Aufwand |
|---|---|---|---|---|---|
| 1.1.0 | 29.12.2026 | **fertig** | Produktfotos je Artikel (bis 5, Hauptfoto) mit kleinen Bildern in Liste, Suche, Buchen und Belegpositionen; Kartonetikett mit Foto (A6, 100 × 150 mm, A4 2 × 2); Hinweis Lohnanteil auf Angebot und Auftragsbestätigung, zweizeilige Belegpositionen | Nr. 90, Nr. 91 | 1,5 AT |

**Abnahme:** M13, der Probeimport der DATEV-Datei in die Fibu, im Januar 2027 nachtragen
(`ABNAHME.md`); bis dahin den Fibu-Export nicht produktiv nutzen.

**Fachlich:** die offenen Punkte aus VAMIREO ab 0.38.0, z. B. Mischen und Abfüllen (Nr. 59),
Rücklieferung und Schwund bei der Lohnfertigung (Nr. 64 B5, B6), Auswertung des Erlöses je
Arbeitsgruppe aus den Rückmeldungen (Nr. 89), Kaffeesteuer und Zoll (Nr. 52). Reihenfolge
und Aufwand legt die Projektleitung fest.

**Angleichung an die TA (HL-801, ADR 0015)** wie bei VAMIREO.doku:

| Thema | Heute | Ziel nach TA |
|---|---|---|
| Oberfläche | React 18 | React 19 |
| Datenabruf | eigene Funktionen in `frontend/src/api.ts` | TanStack Query |
| Hintergrundaufgaben | Worker-Dienst mit eigener Jobtabelle (`mail_jobs`) | Celery mit Redis |
| Backend-Pakete | Struktur der Quelle (ADR 0015 a) | `authz/`, `services/`, `workers/` nach TA §14 |

**VAMIREO.project** wird später ebenfalls als eigene Anwendung ausgelagert (Nr. 79 f, ohne Priorität).
