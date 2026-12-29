# Changelog

Alle nennenswerten Änderungen an VAMIREO.erp. Format nach
[Keep a Changelog](https://keepachangelog.com/de/1.1.0/), Versionen nach
[Semantic Versioning](https://semver.org/lang/de/). Die Versionsnummer steht nur in `VERSION`.

Pflege: Jede Version bekommt eine Überschrift `## [X.Y.Z] - JJJJ-MM-TT – Titel` und darunter
Abschnitte (`### Hinzugefügt`, `### Geändert`, `### Entfernt`, `### Behoben`, `### Sicherheit`)
mit Aufzählungspunkten. Die Software-Info der Anwendung und der E-Mail-Hinweis nach einem Update
lesen diese Datei; ein Aufzählungspunkt ist ein Absatz und steht in einer Zeile.

## [1.1.0] - 2026-12-29 – Produktfotos, Kartonetiketten, Lohnanteil auf Angebot und Auftrag

### Hinzugefügt

- Produktfotos (Nr. 90): Jeder Artikel, gleich welcher Artikelart, kann bis zu 5 Fotos haben (JPG oder PNG, je höchstens 10 MB). Neuer Reiter „Fotos“ in der Artikelkarte zum Hochladen, Löschen und Umsortieren; das erste Foto ist das Hauptfoto. Pflege mit dem Recht „Artikel bearbeiten“ (Lagerleitung, ERP-Administration), sehen dürfen alle ERP-Rollen.
- Das Hauptfoto steht beim Aufruf eines Artikels oben in der Artikelkarte und erscheint als kleines Bild in der Artikelliste, in der Artikelsuche, beim Buchen (auch nach dem Kamera-Scan) und in den Positionen von Angebot, Auftrag, Lieferschein und Rechnung in der Anwendung. Die PDF-Belege bleiben ohne Fotos.
- Kartonetikett mit Foto: drei neue Etikettenformate (A6 105 × 148 mm, 100 × 150 mm, A4-Bogen 2 × 2 je A6) mit Artikelnummer, QR-Code, Hauptfoto und Bezeichnung 1 und 2. Artikel ohne Foto erhalten das Etikett ohne Bild; für Chargen gibt es das Format nicht.
- Migration 0009 legt die Tabelle `erp_item_photos` an.
- Hinweis Lohnanteil auch auf Angebot und Auftragsbestätigung (Nr. 91): Auswahl „Hinweis Lohnanteil“ im Kopf (Vorschlag: die als Vorschlag markierte Vorlage), Summe „darin Arbeitsleistung (netto)“ und Hinweistext in der Maske und auf dem PDF wie bei der Rechnung. Ausgeben bzw. Bestätigen schreibt Summe und Text fest; ein Auftrag aus einem Angebot übernimmt dessen Vorlage, eine Angebotskopie ebenso.
- Migration 0010 ergänzt Angebot und Auftrag um Vorlage, Summe und Text des Lohnanteils; bestehende Entwürfe erhalten die Vorschlagsvorlage, ausgegebene Angebote und bestätigte Aufträge bleiben unverändert.

### Geändert

- Hochgeladene Fotos werden auf Schadsoftware geprüft, nach der Kameraausrichtung gedreht, auf höchstens 2.000 Pixel verkleinert und ohne Kamera-Metadaten (EXIF) gespeichert; das Audit-Protokoll nennt Position, Typ und Größe, aber keine Dateinamen.
- Positionen in Angebot, Auftrag, Rechnung und Lieferschein sind zweizeilig: oben Artikel, Menge, Preise und Steuer, darunter die Beschreibung über die ganze Breite.
- Textbausteine „Hinweis Lohnanteil“ gelten für Angebot, Auftragsbestätigung und Rechnung; der Vorschlag gilt für alle neuen Belege.
- Artikel löschen entfernt auch die Fotos; `scripts/fachdaten-entfernen` nennt sie in der Übersicht.
- Handbuch-Demodaten und Handbuchbilder enthalten gezeichnete Produktfotos (keine echten Aufnahmen).

## [1.0.0] - 2026-12-22 – Echtbetrieb

### Geändert

- VAMIREO.erp ist für den Echtbetrieb ab 01.01.2027 freigegeben (Freigabe durch die Projektleitung am 26.12.2026, HL-701): Die Abnahme nach `docs/ABNAHME.md` ist bestanden; offen ist nur M13, der Probeimport der DATEV-Datei in die Fibu, der im Januar 2027 nachgetragen wird. Bis dahin den Fibu-Export nicht produktiv nutzen.
- Keine Änderung an Funktionen oder Datenbank gegenüber 0.8.1; keine Migration.

## [0.8.1] - 2026-12-22 – Inventur: Kommentar bei Abweichungen freiwillig

### Geändert

- Inventur (Nr. 85 d): Der Kommentar zu einer Abweichung ist freiwillig. Abweichungen ab der Inventurschwelle (vorbelegt 5 %, bei Buchbestand 0 jede) sind in der Prüfung als „auffällig“ markiert; die Übergabe zur Prüfung verlangt keinen Kommentar mehr.
- Erp → Einstellungen → Inventurschwelle hat einen Schalter „Kommentar bei auffälligen Abweichungen verlangen“ (vorbelegt aus). Eingeschaltet gilt die Kommentarpflicht wie in 0.4.0; der Schalter wirkt sofort, auch auf laufende Inventuren, und steht im Audit-Protokoll.

## [0.8.0] - 2026-12-21 – Sachkonten, Auswahl von Gegenkonto und Kostenstelle, Arbeitsgruppe je Rückmeldung

### Hinzugefügt

- Sachkonten (Nr. 89): neue Liste unter Einstellungen → Einheiten & Gruppen, Reiter Fibu, mit Kontonummer (nur Ziffern, führende Nullen bleiben), Bezeichnung und Aktivstatus. Die Kontonummer ist änderbar, solange kein Preis und keine Rechnung sie verwendet; die Bezeichnung jederzeit. Pflege mit dem Recht „Kataloge pflegen“.
- Arbeitsgruppe je Rückmeldung eines Fertigungsauftrags: vorbelegt mit der Gruppe des Auftrags, je Rückmeldung änderbar, Pflicht sobald aktive Arbeitsgruppen gepflegt sind; die Liste der Rückmeldungen zeigt die Gruppe. Grundlage für eine spätere Auswertung des Erlöses je Arbeitsgruppe.
- Datenbank: Migration 0008 (Tabelle der Sachkonten mit Übernahme der Gegenkonten aus den Verkaufspreisen, Arbeitsgruppe an der Rückmeldung mit Übernahme aus dem Auftrag).

### Geändert

- Gegenkonto und Kostenstelle am Verkaufspreis und in der Rechnungsposition werden aus Listen gewählt: Gegenkonto aus den aktiven Sachkonten, Kostenstelle aus den Kostenstellen der aktiven Arbeitsgruppen. Der Server lehnt andere Werte ab; ein gespeicherter Wert bleibt gültig, auch wenn sein Eintrag später deaktiviert wird. Rechnung, E-Rechnung und DATEV-Export bleiben unverändert.
- `scripts/fachdaten-entfernen` lässt die Sachkonten als Katalog stehen.

## [0.7.1] - 2026-12-21 – Unbenutzte Artikel löschen, Lagerführung bei allen Artikelarten

### Hinzugefügt

- Unbenutzte Artikel löschen (ART-005): „Artikel löschen“ in der Artikelkarte mit Rückfrage, für alle mit dem Recht, Artikel zu bearbeiten. Erlaubt nur, solange der Artikel keinen Bestand, keine Buchung, keine Charge und keine Verwendung in Angebot, Auftrag, Lieferschein, Rechnung, Bestellung, Retoure, Stückliste, Fertigungsauftrag oder Inventur hat; Preise, Lieferanten, Kundenartikelnummern und offene Vorschläge werden mitgelöscht. Sonst nennt die Meldung, wo der Artikel verwendet wird, und verweist auf „passiv setzen“. Das Audit-Protokoll hält nur Anzahlen fest.

### Geändert

- Das Häkchen „Lagerführung“ steht bei allen Artikelarten außer Dienstleistung, statt wie zuvor nur bei Beistellungen. Beim Wechsel von Dienstleistung oder Beistellung auf eine andere Artikelart schaltet die Maske die Lagerführung wieder ein.

### Behoben

- Ein Fertigungsteil, das früher Dienstleistung oder Beistellung ohne Lagerführung war, blieb ohne Lagerführung, ohne dass sich das in der Maske ändern ließ; der Fertigungsauftrag meldete nur „wird nicht im Lager geführt“. Die Meldung sagt jetzt, dass in den Stammdaten die Lagerführung einzuschalten ist.

## [0.7.0] - 2026-12-21 – Lohnfertigung in der Praxis: Auftrag ohne Stückliste, Kundenartikelnummern, Sammellieferschein

### Hinzugefügt

- Fertigungsauftrag wahlweise „ohne Stückliste fertigen“ (Nr. 88): keine Materialliste, keine Reservierung und kein Materialverbrauch; die Rückmeldung bucht nur die Fertigware ins Lager. Auftragsansicht und Ausdruck zeigen „ohne Stückliste“; ein Fertigungsvorschlag ohne freigegebene Stückliste wird als Auftrag ohne Stückliste freigegeben.
- Kundenartikelnummern am Artikel (Reiter Preise): je Kunde eine Nummer (Text, führende Nullen bleiben). Die Artikelsuche in Angebot, Auftrag und Rechnung findet den Artikel auch über die Nummer des Kunden; sie wird mit der Position festgeschrieben und steht als „Ihre Art.-Nr.“ auf Angebot, Auftragsbestätigung, Lieferschein und Rechnung sowie in der E-Rechnung (Artikelkennung des Käufers, BT-156).
- Sammellieferschein (Lieferscheine → „+ Sammellieferschein“): über alle offenen Positionen aller bestätigten Aufträge eines Kunden mit derselben Lieferanschrift, je Auftrag eine Textzeile; Buchen, Storno, PDF („Unsere Aufträge“), Versand, Rechnung („zu Aufträgen …“, Preise je Auftrag) und Retouren wie beim Lieferschein aus einem Auftrag.
- Datenbank: Migration 0007 (Auftrag ohne Stückliste, Tabelle der Kundenartikelnummern, Kundenartikelnummer an den Belegpositionen, Auftragsbezug je Lieferscheinposition, Kennzeichen Sammellieferschein).
- Abnahme: neuer Punkt M15 (Lohnfertigung in der Praxis).

### Geändert

- Lieferscheine aus Aufträgen schlagen je Position höchstens den freien Bestand der lieferbaren Lager vor (ohne Sperr- und Ausschusslager, nur freigegebene Chargen, abzüglich Reservierungen); Positionen ohne Bestand entfallen, der Rest bleibt im Auftrag offen. Ohne jeden freien Bestand wird kein Lieferschein angelegt. Der Lieferschein ohne Auftrag bleibt unverändert.
- Eine Retoure mit Ersatzlieferung zu einem Sammellieferschein ist nur für Positionen eines Auftrags möglich.

## [0.6.0] - 2026-12-21 – Beistellung für die Lohnfertigung

### Hinzugefügt

- Neue Artikelart „Beistellung“ (Nr. 64) für Teile, die ein Kunde für die Lohnfertigung beistellt: Pflichtfeld „Eigentümer (Kunde)“ (nur aktive Kunden) und wählbare Lagerführung; die Artikelliste zeigt den Kunden neben der Artikelart.
- Neuer Buchungsgrund „Zugang Beistellung“ zum Einlagern der angelieferten Teile (mit Referenz, z. B. Lieferscheinnummer des Kunden); die Fertigung bucht lagergeführte Beistellungen wie anderes Material ab.
- Materialbedarf der Stückliste: Fehlende Beistellungen erscheinen als „vom Kunden beistellen“ statt „beschaffen“.
- CSV-Import und -Export der Artikel mit den Spalten „Lagerführung“ und „Eigentümer“ (Partnernummer); Artikelart „Beistellteil“ im Import.
- Datenbank: Migration 0006 (Spalte `owner_partner_id` mit Prüfregel, Artikelart `supplied`, Buchungsgrund „Zugang Beistellung“).
- Abnahme: neuer Punkt M14 (Beistellung anlegen, einbuchen, fertigen, gefertigten Artikel liefern und berechnen).

### Geändert

- Eine Beistellung hat keine Preise, wird nicht bestellt (kein Bestellvorschlag, in Bestellungen als Problem gemeldet) und nicht verkauft (Hinweis in Angebot, Auftrag und Rechnung; Lieferschein ohne Auftrag lehnt sie ab). In der Inventur hat sie den Hinweiswert 0 („Kundeneigentum“).
- Kunde, Artikelart und Lagerführung eines Artikels lassen sich nur ändern, solange er keinen Bestand hat.

## [0.5.1] - 2026-12-17 – Einheiten & Gruppen in Reitern, Rechnung rechnet sofort

### Hinzugefügt

- Rechnungsentwurf: Preis, Steuersatz, Lohnanteil, Gegenkonto, Kostenstelle und Summen werden während der Eingabe berechnet, wie schon bei Angebot und Auftrag; gespeichert wird erst mit „Speichern“ (neuer Endpunkt „Entwurf berechnen, ohne zu speichern“).
- Einheiten & Gruppen: Bezeichnungen von Einheiten, Artikel- und Preisgruppen, Buchungsgründen, Chargenarten, Zahlungs- und Versandbedingungen, Zahlungsarten und Steuersätzen lassen sich mit „Ändern“ jederzeit korrigieren, auch wenn sie schon verwendet werden; Kennungen der Konditionen und Steuersätze ebenso. Ausgegebene Belege behalten den Text von damals.

### Geändert

- Einheiten & Gruppen ist in Reiter gegliedert: Artikel (Einheiten, Artikelgruppen, Preisgruppen), Lager (Buchungsgründe, Chargenarten), Auftragsbearbeitung (Zahlungs- und Versandbedingungen) und Fibu (Zahlungsarten, Steuersätze).
- Gegenkonto und Kostenstelle einer Rechnungsposition zeigen den Wert aus dem Verkaufspreis als Vorschlag, solange das Feld leer ist.

### Behoben

- Ein Buchungsgrund, der umbenannt wird und dabei einen vorhandenen Namen bekäme, führte zu einem Serverfehler; jetzt kommt die Meldung „Diesen Grund gibt es schon.“

## [0.5.0] - 2026-12-17 – E-Mail-Texte und DATEV-Export

### Hinzugefügt

- E-Mail-Texte für Belege (Nr. 86) unter erp → Einstellungen → E-Mail-Texte: je Belegart (Angebot, Auftragsbestätigung, Lieferschein, Rechnung, Gutschrift, Stornorechnung, Bestellung) eine Vorlage für Betreff und Text mit Platzhaltern wie Belegnummer, Anrede, Firma und Betrag, mit Vorschau und „Standard wiederherstellen“. Gepflegt mit dem Recht „Kataloge pflegen“.
- Beim Senden eines Belegs sind Betreff und Text aus der Vorlage vorbelegt und lassen sich für diesen einen Versand ändern („Betreff und Text ansehen oder ändern“); die Vorlage bleibt unverändert. Ins Audit-Protokoll kommt nur, ob der Text geändert wurde, nicht der Text selbst.
- Fibu-Export (Nr. 86) unter erp → Auftragsbearbeitung → Fibu-Export: Ausgegebene Rechnungen, Gutschriften und Stornorechnungen eines Zeitraums als DATEV-Buchungsstapel (EXTF 700, Windows-1252, Semikolon). Je Rechnung eine Buchungszeile je Gegenkonto, Kostenstelle und Steuersatz (Bruttobetrag, Debitor an Erlöskonto, Kostenstelle als KOST1, Rechnungsnummer als Belegfeld 1); Gutschriften und Stornos im Haben.
- Vorschau vor dem Export mit Summen und Problemen: Rechnungen ohne Debitorenkonto oder Gegenkonto werden genannt und nicht exportiert. Exportläufe mit Nummer `FE-JJJJ-NNNNN`, jederzeit wieder herunterladbar (gleiche Datei, SHA-256-Prüfsumme); exportierte Rechnungen kommen nicht doppelt in einen Lauf. Ein Lauf lässt sich zurücknehmen, wenn die Fibu die Datei nicht einlesen konnte; die Belege werden dann wieder exportierbar.
- Neues Feld „Debitorenkonto“ am Kunden (Text, nur Ziffern), auch im CSV-Import und -Export der Kunden; neuer optionaler DATEV-BU-Schlüssel am Steuersatz; DATEV-Einstellungen (Berater- und Mandantennummer, Sachkontenlänge, Beginn des Wirtschaftsjahres).
- Neue Rechte „Fibu-Exporte ansehen“ (Lagerleitung, ERP-Administration, Revision) und „An die Fibu exportieren“ (Lagerleitung, ERP-Administration); Audit-Protokoll für Einstellungen, Exportlauf, Herunterladen und Zurücknehmen (nur Nummer, Anzahlen und Saldo).
- Datenbank: Migration 0005 (Tabelle `erp_fibu_exports`, Spalten `debtor_account`, `datev_bu_key`, `fibu_export_id`, neue Rechte).
- Abnahme: neuer Punkt M13 (E-Mail-Text ändern, Probeimport der ersten DATEV-Datei durch Fibu oder Steuerberatung).

### Geändert

- Die festen E-Mail-Texte der Belege sind jetzt die Standardvorlagen; ohne eigene Vorlage bleibt der Text wie bisher.
- `scripts/fachdaten-entfernen` entfernt auch Fibu-Exportläufe; E-Mail-Texte und DATEV-Einstellungen bleiben.
- Benutzerhandbuch Kapitel 12, 18 und 21 und Administrationshandbuch B13 und B15 ergänzt; neue Bilder zu Fibu-Export und E-Mail-Texten (Demodaten).

## [0.4.0] - 2026-12-16 – Inventur

### Hinzugefügt

- Inventur (Nr. 85) unter erp → Lager → Inventur: Stichtagsinventur als Vollinventur (alle Artikel der gewählten Lager, auch Lagerplätze mit Bestand 0), Teilinventur (nur gewählte Artikelgruppen) oder Erstinventur (gezählte Mengen werden als Anfangsbestand gebucht). Nummern `IV-JJJJ-NNNNN`.
- Ablauf Vorbereitet → Zählung läuft → Zur Prüfung → Gebucht (oder Abgebrochen): Beim Start werden die Buchbestände je Artikel, Lagerplatz und Charge festgehalten; die beteiligten Lager sind bis zur Buchung oder zum Abbruch für alle anderen Buchungen gesperrt (Meldung mit Inventurnummer).
- Inventurliste je Lager als PDF zum Zählen auf Papier, mit Feldern für gezählte Menge, Kommentar und Unterschriften; der Buchbestand steht nur auf Wunsch darauf.
- Blinde Mengenerfassung am PC, Tablet oder Telefon (Buchbestand wird beim Zählen nicht angezeigt); Funde (Artikel, Platz oder Charge, die nicht in der Liste stehen) lassen sich ergänzen, bei chargenpflichtigen Artikeln mit neuer Charge.
- Prüfung mit Differenzliste: Ab einer einstellbaren Abweichung (vorbelegt 5 %, bei Buchbestand 0 jede Abweichung) ist ein Kommentar Pflicht; die Prüfung kann für einzelne Positionen eine Nachzählung anfordern.
- Freigeben und buchen in einem Schritt, nur mit dem neuen Recht „Inventur freigeben“ und nicht durch jemanden, der in dieser Inventur gezählt hat (Vier-Augen-Prinzip). Gebucht wird genau die Differenz als Buchungsart „Inventurdifferenz“ (Erstinventur: Anfangsbestand); doppeltes Absenden bucht nicht doppelt.
- Inventurbericht als PDF (beim Buchen festgeschrieben, mit SHA-256-Prüfsumme) und CSV: Buchbestand, gezählte Menge, Differenz, Kommentar, Zähler, dazu Werte als Hinweiswerte (Preis der letzten eingegangenen Bestellung bis zum Stichtag, sonst gültiger Einkaufspreis) – keine Bilanzbewertung.
- Neue Rechte „Inventur durchführen“ (Lager, Lagerleitung, ERP-Administration) und „Inventur freigeben“ (Lagerleitung, ERP-Administration); erp → Einstellungen → Inventurschwelle.
- Audit-Protokoll: Anlegen, Start, Übergabe, Nachzählung, Buchung und Abbruch einer Inventur (nur Nummer und Anzahlen).
- Datenbank: Migration 0004 (Tabellen `erp_inventories`, `erp_inventory_warehouses`, `erp_inventory_item_groups`, `erp_inventory_lines`, Buchungsart `inventory`, neue Rechte).
- Abnahme: neuer Punkt M12 (Inventur); `scripts/fachdaten-entfernen` entfernt auch Inventuren.

### Geändert

- Benutzerhandbuch Kapitel 10 heißt jetzt „Bewegungen und Inventur“; neue Bilder zur Inventur und zu Inventurliste und Inventurbericht (Demodaten).
- Installationsanleitung: Anfangsbestände zum Start über eine Erstinventur erfassen.

## [0.3.2] - 2026-12-16 – Standard-Preisgruppe, Gegenkonto und Kostenstelle

### Hinzugefügt

- Standard-Preisgruppe (Nr. 84): Eine aktive Verkaufs-Preisgruppe lässt sich unter erp → Einstellungen → Einheiten & Gruppen mit „Als Standard“ markieren. Ihre Preise gelten für alle Kunden ohne eigene Preisgruppe; Reihenfolge der Preisfindung: Preis für den Kunden, Preisgruppe des Kunden (oder Standard), Preis ohne Preisgruppe. Höchstens eine Standard-Gruppe; Änderung im Audit-Protokoll.
- Gegenkonto und Kostenstelle am Verkaufspreis (Nr. 84), für den späteren Export der Rechnungen an die Fibu: Text bis 20 Zeichen (führende Nullen bleiben), beim Anlegen oder mit „Anteile / Fibu“ zu pflegen, neue Spalte „Fibu“. Einkaufspreise haben keine Fibu-Angaben.
- Rechnungspositionen übernehmen Gegenkonto und Kostenstelle aus dem Verkaufspreis, im Entwurf änderbar (leer = aus dem Preis), beim Ausgeben festgeschrieben; Gutschriften und Stornos übernehmen sie. Nicht auf dem PDF und nicht in der E-Rechnung.
- Hinweis, wenn ein Verkaufspreis nur in einer Preisgruppe steht, die für den Kunden nicht gilt: „Kein Verkaufspreis für diesen Kunden – Preise gibt es nur in der Preisgruppe „…“.“
- Datenbank: Migration 0003 (`erp_price_groups.is_default`, `contra_account` und `cost_center` an Preisen und Rechnungspositionen); die Grunddaten-Gruppe „Kundenpreis“ wird dabei Standard.

### Behoben

- Kunden ohne Preisgruppe bekamen keine Preise aus Preisgruppen: In Angebot, Auftrag und Rechnung fehlte der Preis, auf der Rechnung damit auch der Lohnanteil und der Hinweis zur Ausgleichsabgabe. Mit der Standard-Preisgruppe gelten diese Preise jetzt.
- Rechnung für Kunden mit Bruttopreisen: Beim ersten Speichern einer Position ohne Steuersatz wurde der Lohnanteil aus dem Preis nicht übernommen.

## [0.3.1] - 2026-12-16 – Probedaten entfernen, Einstellungen behalten

### Hinzugefügt

- `scripts/fachdaten-entfernen` (Nr. 83): entfernt vor dem Echtbetrieb alle ERP-Daten der Probezeit – Artikel, Kunden und Lieferanten, Standorte und Lager mit Zuordnungen, Bestände und Buchungen, Einkauf, Verkauf mit Rechnungen und Begleitpapieren, Chargen, Fertigung, Formulare und Firmendaten für Belege – und die Demokonten; die Nummernkreise beginnen neu.
- Erhalten bleiben `.env`, die Einstellungen in sys, die eigenen Konten mit Rollen und Zwei-Faktor, die Rechte, die Fachbereiche, die ERP-Kataloge und das Audit-Protokoll. Eine leere Neuinstallation ist damit nicht mehr nötig.
- Ablauf: Vorschau mit Anzahlen, Rückfrage „LÖSCHEN“, verschlüsselte Sicherung, Löschen in einem Schritt; Eintrag `fachdaten.removed` im Audit-Protokoll nur mit Anzahlen. Sind die Tabellen belegt, bricht der Befehl nach höchstens 60 Sekunden ohne Änderung ab.
- Befehl `python -m app.cli fachdaten-entfernen [--ja]`; ohne `--ja` nur Vorschau.

## [0.3.0] - 2026-12-16 – Begleitpapiere zur Rechnung

### Hinzugefügt

- Begleitpapiere zur Rechnung (Nr. 82): Im Entwurf einer Rechnung, Gutschrift oder Stornorechnung lassen sich mehrere Dateien (PDF, JPG, PNG) hochladen, ordnen und entfernen, z. B. unterschriebene Lieferscheine – auch bei Rechnungen ohne Lieferschein. Jede Datei wird auf Viren und Dateityp geprüft, Fotos ohne Metadaten gespeichert.
- Mit dem Ausgeben werden die Begleitpapiere festgeschrieben und bekommen eine Kennung aus Rechnungsnummer und laufender Nummer (z. B. RE-2026-00001-A01); danach lassen sie sich nur noch ansehen und herunterladen.
- Versand per E-Mail: zuerst das Rechnungs-PDF mit eingebetteter E-Rechnung, danach jedes Begleitpapier als eigene Datei („Anlage-01_…“); der Mailtext nennt die Anlagen.
- E-Rechnung: Die Begleitpapiere stehen in der XML (ZUGFeRD, EN 16931) als zusätzliche Belege (BG-24); in der XRechnung für Kunden mit Leitweg-ID sind die Dateien eingebettet.
- Grenzen in `.env`: `LH_INVOICE_ATTACHMENT_MAX_FILES` (10), `LH_INVOICE_ATTACHMENT_MAX_BYTES` (10 MB je Datei), `LH_INVOICE_MAIL_MAX_BYTES` (15 MB mit der Rechnung). Wird es beim Ausgeben zu groß, bleibt die Rechnung Entwurf.
- Datenbank: Migration 0002 mit der Tabelle `erp_invoice_attachments`.

### Geändert

- Größenangaben in der Oberfläche mit deutschem Dezimalkomma (z. B. „15,0 MB“).

## [0.2.2] - 2026-12-15 – Hinweis ohne Verbindung, Prüfung des Dienstprinzipals

### Hinzugefügt

- Hinweis „Keine Verbindung zum Server“: Erreicht VAMIREO.erp den Server nicht (Gerät offline oder Server nicht erreichbar), erscheint oben ein Balken mit dem Hinweis, dass Buchungen, Belege und Änderungen erst wieder mit Verbindung möglich sind. Er verschwindet von selbst, sobald die Verbindung wieder steht; „Erneut prüfen“ prüft sofort.
- Startet die App ohne Verbindung, erscheint die Seite „Keine Verbindung“ mit „Erneut versuchen“ statt der Anmeldeseite.
- sys → Anbindungen → Verzeichnisdienst: Konten ohne die Rolle Verzeichnisadministration sehen einen Hinweis, wie die Windows-Anmeldung eingerichtet wird (Rolle auf dem Server mit `grant-directory-admin` vergeben).

### Geändert

- Die Startprüfung von `scripts/install`, `scripts/update` und der API prüft `LH_KERBEROS_SERVICE_PRINCIPAL` auf die Form `HTTP/<Hostname>@<BEREICH>`. Ein doppelt eingetragener Variablenname oder Anführungszeichen fallen damit vor dem Start auf.

### Behoben

- Bestellmenge im Bestellvorschlag und in der Planung: Eine sehr schnell nach dem Laden eingegebene Menge konnte beim ersten Anzeigen der Zeile wieder geleert werden. Das Feld übernimmt die gespeicherte Menge jetzt nur noch, wenn sie sich auf dem Server ändert (in der CI aufgefallen).

## [0.2.1] - 2026-12-15 – Verständliche Meldung bei falschem Basis-DN

### Behoben

- Stand in `LH_LDAP_BASE_DN` kein gültiger LDAP-Name (z. B. der Domänenname `firma.local` statt `DC=firma,DC=local`), brach die Seite sys → Anbindungen → Verzeichnisdienst mit „Serverfehler“ ab. Fehler bei der Suche im Verzeichnis werden jetzt mit einer verständlichen Meldung angezeigt, die die zu prüfenden Einstellungen nennt.

### Geändert

- Die Startprüfung von `scripts/install`, `scripts/update` und der API prüft `LH_LDAP_BASE_DN` und einen als DN angegebenen `LH_LDAP_GROUP` auf die richtige Form und nennt bei einem Fehler Variable und Beispiel, bevor etwas startet.

## [0.2.0] - 2026-12-15 – Neue Handbuchbilder, Aufräumen, mehr Browser-Tests

### Hinzugefügt

- Alle Bildschirmfotos und Belegbilder im Benutzer- und Administrationshandbuch sind neu aus VAMIREO.erp aufgenommen (Demodaten), dazu neue Bilder für Anmeldung, Windows-Anmeldung, Zwei-Faktor-Anmeldung, Handbuch, Fachbereiche sowie im Administrationshandbuch für Benutzer, Mailserver, Versandprotokoll, Einstellungen, Audit-Protokoll und Windows-Anmeldung.
- Werkzeuge für die Handbuchbilder in `tools/`: Demodaten, Bildschirmfotos mit Playwright und Belegbilder aus der laufenden Instanz.
- Browser-Tests mit Barrierefreiheitsprüfung für 24 weitere ERP-Seiten (Lagerleitung, Auftragsbearbeitung, ERP-Administration) und kurze Abläufe mit positiven und negativen Fällen, u. a. dass der Server Belege ohne Recht verweigert.

### Behoben

- Die vorbelegten Links zu anderen VAMIREO-Anwendungen (sys → Einstellungen) enthielten VAMIREO.erp selbst statt VAMIREO.doku. Vorbelegt sind jetzt VAMIREO.doku, VAMIREO.project und VAMIREO.recruiting; bereits gespeicherte Links bleiben unverändert.

### Entfernt

- Ungenutzte Reste aus VAMIREO.doku in Oberfläche und Server: Symbole und Stile für „Meine Klienten“, Diktat, Mitteilungen und Unterschriften sowie die Prüfung des Klientenstamms beim CSV-Einlesen. Sichtbar ändert sich dadurch nichts.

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
