# Pflichtenheft – VAMIREO.erp

> **Herkunft:** Übernommen aus VAMIREO 0.37.5 (Commit `25d33ec`, dort `docs/erp/pflichtenheft.md`), Inhalt unverändert bis auf die Verweise auf die Ergänzungen (jetzt `erp/`). Das Pflichtenheft entstand, als VAMIREO.erp noch ein Modul der Plattform VAMIREO war; Aussagen zur gemeinsamen Plattform (z. B. Reiter doku, gemeinsame Benutzerverwaltung) gelten seit der Herauslösung sinngemäß für die eigenständige Anwendung (`ANFORDERUNG_HERAUSLOESUNG.md`, ADR 0021). Die Ergänzungen und Vorarbeiten stehen unter [`erp/`](erp/): Chargenverwaltung, Erläuterung für das Hauptzollamt, Ist-Analyse, Architekturvorschlag, Entscheidungen, Umsetzungsplan, Migrationsskizzen und Prüfbericht v1.2. Offene Fachentscheidungen stehen in [`OFFENE_ENTSCHEIDUNGEN.md`](OFFENE_ENTSCHEIDUNGEN.md).

**ERP-Erweiterung der Plattform VAMIREO für die Lebenshilfe Harzkreis-Quedlinburg gGmbH – einschließlich Lebensmittelproduktion / Kaffeerösterei**

| Dokumentmerkmal | Angabe |
|---|---|
| Produkt | **VAMIREO.erp** – Warenwirtschaft, Lager und Fertigung |
| Plattform | VAMIREO mit bestehendem Modul VAMIREO.doku |
| Auftraggeber | Lebenshilfe Harzkreis-Quedlinburg gGmbH |
| Version | **1.2 – vertiefte Rösterei-Prüfung, fachlich-technischer Entwurf** |
| Stand | 16.11.2026 |
| Umsetzung | Erweiterung der bestehenden Anwendung mit Claude Code |
| Betrieb | Self-Hosting mit Docker / Docker Compose auf eigener Infrastruktur |
| Vertraulichkeit | Intern; keine Echtdaten an externe KI-Dienste übergeben |
| Freigabe | Fachliche, kaufmännische, datenschutzrechtliche und technische Prüfung erforderlich |

> **Zentrale Vorgabe:** VAMIREO.erp ist **kein isoliertes neues Programm**. Es wird als weiteres Modul derselben VAMIREO-Plattform erstellt. Benutzeridentitäten, Anmeldung, Rollenverwaltung, Organisationsstruktur und zulässige Stammdatenbezüge werden wiederverwendet. Bestehende Funktionen und Daten von VAMIREO.doku dürfen nicht beeinträchtigt werden. Eine vorhandene Architektur muss vor dem Programmieren tatsächlich untersucht werden; dieses Dokument behauptet **nicht**, dass bestimmte Komponenten schon implementiert sind.

## Änderungsübersicht Version 1.2 – Ergebnisse der fachlichen Nachprüfung

**Unverändert gültig:** Plattformintegration, Artikel, Lager, BOM, Produktionsaufträge, Zoll-Grundmodell, Inventur und AT-R01 bis AT-R14 aus v1.1.

**Wesentliche Ergänzungen:** Rohkaffee-Lose und Wareneingangsfreigabe (RAW), Arbeitspläne/Wiegepunkte und Maschinenbeladung (FLOW), Pre- und Post-Roast-Mischungen/Mahlung (BLEND/GRIND), Ist-Füllgewicht und Füllmengenkontrolle (FILL), detaillierter Steuer-/Bestandsabgleich (TAX-011 bis 016), HACCP- und Rückrufabläufe (QA), EUDR-Felder (ORIGIN), variable Ausbeute in Planung/Inventur (PLAN/INV), Datenmodell und Abnahmetests AT-R15 bis AT-R35. Für die produktive Rösterei haben ausdrücklich mit **MUSS** markierte v1.2-Anforderungen Vorrang vor abweichenden älteren Soll-Formulierungen.

**Nicht automatisch freigegeben:** Kaffeesteuererklärungen, amtliche Lagerbücher, lebensmittelrechtlich geprüfte Etiketten, Fertigpackungs-Konformität, EUDR-Konformität oder Zertifizierungen. Diese Prozesse erfordern betriebliche/fachliche Prüfung und je nach Sachverhalt eine Behördenabstimmung.

## 1. Zielsetzung und Geltungsbereich

Die Lebenshilfe benötigt ein webbasiertes ERP-Modul, um Artikel, Materialbestände und betriebliche Fertigungsvorgänge zentral zu führen. Es soll sowohl **Einkaufs- und Verbrauchsartikel** als auch **Baugruppen, Halbfertig- und Fertigartikel** verwalten. Typische Szenarien sind die Eigenproduktion einschließlich mehrstufiger Stücklisten, Materialbereitstellung, Vorfertigung für das Lager und Nachschubplanung.

Der fachliche Schwerpunkt der ersten Version ist **Warenwirtschaft und Materialfluss einschließlich der Rösterei**, nicht Finanzbuchhaltung, Lohnabrechnung oder vollständiger Vertrieb. Produktions- und Inventurbuchungen müssen dennoch von Beginn an belastbar und revisionsfähig nachvollziehbar sein.

**Erfolgskriterien:**

1. Eine berechtigte Person kann Artikel anlegen und in frei definierbaren Lagern/Lagerplätzen führen.
2. Jede Bestandsänderung ist auf einen nachvollziehbaren, unveränderbar referenzierten Buchungsbeleg zurückführbar.
3. Mehrstufige Stücklisten liefern korrekte Materialbedarfe, auch bei Halbfertigprodukten.
4. Produktionsaufträge reservieren/entnehmen Material und buchen fertige Mengen kontrolliert ein.
5. Interne Lageraufträge ermöglichen **Vorfertigung auf Vorrat**, auch ohne Kundenauftrag.
6. Einkaufsmaterialien mit Unterschreitung von Meldebeständen erscheinen als nachvollziehbare **Bestellvorschläge**.
7. Eine Inventur kann **alle Artikel in allen Lagern und Lagerplätzen** erfassen, vergleichen, freigeben und als Korrekturbuchungen übernehmen.
8. VAMIREO.doku bleibt weiterhin funktionsfähig und vor unzulässiger Offenlegung seiner Klientendaten geschützt.
9. Die Rösterei kann über eine konkrete Chargenfolge (Rohkaffee, Röstung, ggf. Mischung/Mahlen, Abfüllung und Verpackung) ohne Mengen- oder Herkunftsverlust abgewickelt und überprüft werden.
10. Für Zoll, Lebensmittelkontrolle und interne Qualitätssicherung stehen getrennte, beleggestützte Auswertungen zur Verfügung.

### 1.1 Prioritäten

- **MUSS / MVP:** Für den fachlichen Pilotbetrieb zwingend.
- **SOLL / Ausbaustufe 2:** Sinnvoll nach stabilem Pilotbetrieb.
- **KANN / Ausbaustufe 3:** Optionale spätere Erweiterung nach eigenem Auftrag.

| Bereich | Priorität | Hinweis |
|---|---|---|
| Gemeinsame Anmeldung, getrennte Modulrechte | MUSS | Keine doppelte Benutzerverwaltung |
| Artikel-, Einheiten- und Geschäftspartnerstamm | MUSS | Geeignete Daten gemeinsam nutzen |
| Mehrlager-/Lagerplatzstruktur und Bestandsbuchungen | MUSS | Bewegungsjournal als führende Quelle |
| Mehrstufige Stücklisten und Versionierung | MUSS | Mindestens drei Ebenen |
| Produktionsaufträge und interne Vorfertigungsaufträge | MUSS | Reservierung, Verbrauch, Fertigmeldung |
| Lieferanten, Bestandsüberwachung und Bestellvorschläge | MUSS | Mindest-/Zielbestand, offene Zugänge |
| Inventur über alle Lager und Artikel | MUSS | Zählung, Differenz, Freigabe, Buchung |
| Einfache Bestellung/Wareneingang | MUSS | Materialzugänge müssen fachlich erfasst werden |
| CSV-Import/Export, Listen und Buchungsbelege | MUSS | Mit Prüf-/Vorschaufunktion |
| Scannen von EAN/Barcode und Druck von Etiketten | SOLL | Für mobile Lagerprozesse |
| Chargen-/Losrückverfolgung, qualitätsbezogene Sperrung | MUSS für Rösterei | Rohkaffee -> Röstcharge -> Verpackungscharge -> Abgabe |
| Röstung mit variablem Einbrand / Ausbeute | MUSS für Rösterei | Ist-Mengen statt nur Soll-Stücklisten; separates Verlustjournal |
| Röstablauf, Mischungen, Ausruhen, Mahlen | MUSS für Rösterei | Eigenständige Operationen, chargenbezogen und ohne Doppelverbrauch |
| Tatsächliche Abfüllgewichte und Füllmengenkontrolle | MUSS für Rösterei | Nennfüllmenge von Ist-Gewicht unterscheiden |
| EUDR-relevante Lieferkettennachweise | MUSS für Datenvorhaltung | Konkrete Pflichten abhängig von Unternehmensrolle und Frist |
| Zoll-/Kaffeesteuerregister und prüfbare Exporte | MUSS für Rösterei | Steuerregime je Betriebsstätte, Steuerentstehung und Nachweise trennen |
| MHD-/Etiketten- und Loskennzeichnung | MUSS für verpackte Röstereiprodukte | Datengestützt, Vorlagen fachlich prüfen |
| Seriennummern | SOLL | Andere Artikelgruppen, nicht typisch für Kaffee |
| Wertmäßige Lagerbewertung und Fibu-Schnittstelle | SOLL | Bewertungsregeln gesondert freigeben |
| Kundenaufträge, Verkauf, Rechnungen, E-Rechnungen | **MUSS (geändert 26.11.2026, F-17)** | Auftragsbearbeitung in Teilabschnitten: Angebot (0.28.0) → Auftrag (0.29.0) → Fertigungsauftrag → Lieferschein → Rechnung; E-Rechnung im Abschnitt Rechnung klären |
| Disposition nach Prognosen, Kapazitätsplanung, KI | KANN | Erst nach stabiler Datenbasis |

### 1.2 Explizite Nichtziele für das MVP

Keine vollwertige doppelte Buchführung, kein steuerrechtlich freigegebenes Rechnungswesen, kein Online-Shop, keine automatische Lieferantenbestellung ohne menschliche Freigabe, keine Personal- oder Zeiterfassung und keine automatische Übertragung sensibler Betreuungsdaten in das ERP. **Die zollseitig prüfbaren Produktions-, Bestands- und Steuerbasisdaten für Kaffee sind dagegen Bestandteil des Rösterei-MVP; eine amtliche Steueranmeldung wird nicht ohne abgestimmtes amtliches Verfahren automatisch versendet.** Es wird **keine rechtliche GoBD- oder Bilanzrechtskonformität durch die bloße Softwarebeschreibung zugesichert**.

## 2. Einbindung in die bestehende VAMIREO-Plattform

### 2.1 Modulkonzept

**PLAT-001 (MUSS):** Das neue Modul heißt `VAMIREO.erp` und erscheint für Berechtigte in der vorhandenen Navigation. Das vorhandene Modul `VAMIREO.doku` bleibt unverändert erreichbar.

**PLAT-002 (MUSS):** Dieselbe Benutzeridentität und Anmeldung werden verwendet. Die vorhandene Anmeldung über AD/LDAP bzw. lokale Benutzerkonten wird **nicht** im ERP dupliziert. Existiert ein gemeinsamer Dienst `VAMIREO.sys`, ist dieser zu verwenden; existiert er noch nicht, ist die gemeinsame Identitäts- und Rechtekomponente anhand des Ist-Codes zu entwerfen.

**PLAT-003 (MUSS):** Berechtigungen werden um ERP-spezifische Aktionen und Lager-/Organisationseinheiten erweitert. Bereits eingerichtete Benutzer und Doku-Rechte dürfen nicht verloren gehen oder implizit zu ERP-Vollrechten werden.

**PLAT-004 (MUSS):** Gemeinsame Stammdaten werden über eindeutige, stabile IDs/Services referenziert. **Keine zweiten, unverbundenen Kopien** desselben Benutzers oder Geschäftspartners; keine direkten Datenbankverknüpfungen über mehrere Dienste ohne dokumentierten Vertrag.

**PLAT-005 (MUSS):** Gemeinsame Komponenten (Navigation, Layout, Authentifizierung, Audit, Benachrichtigungen, Organisationseinheiten) werden soweit technisch vorhanden wiederverwendet. Falls die aktuelle Anwendung ein Monolith ist, bleibt eine sauber gekapselte Modullösung zulässig. **Keinen Microservice-Umbau erzwingen.**

**PLAT-006 (MUSS):** Die technische Umsetzung muss migrationsfähig und rückwärtskompatibel sein. Bestehende URLs, doku-Datensätze, Benutzer, Gruppen, Dateien und LDAP-Anbindung dürfen weder überschrieben noch gelöscht werden.

### 2.2 Gemeinsame Kundendaten – datenschutzkonform

Die Bezeichnung **„Kunde“** wird in den vorhandenen Systemen möglicherweise für **Klienten** verwendet; das ERP benötigt zusätzlich **externe Kunden/Abnehmer**, **Lieferanten** und andere **Geschäftspartner**. Diese Begriffe sind fachlich zu trennen.

**PARTY-001 (MUSS):** Ein gemeinsamer, neutraler Geschäftspartnerstamm kann natürliche Personen und Organisationen abbilden: interne UUID, Typ, Anzeigename/Firma, ggf. Debitoren-/Kundennummer (als **Text**), Kontaktkanäle, Adresse, Aktivstatus und Zuordnungen.

**PARTY-002 (MUSS):** VAMIREO.erp darf vorhandene Kunden-/Klientenstammdaten **nur für ausdrücklich freigegebene Zwecke und Felder** verwenden. Betreuungsverläufe, Diagnosen, Entwicklungsziele, vertrauliche Klientenakten und sonstige Fachinhalte aus VAMIREO.doku sind **nicht** über ERP-Suche, Export, APIs oder Berechtigungserweiterungen zugänglich.

**PARTY-003 (MUSS):** Bestehende `Client`-Datensätze aus VAMIREO.doku bleiben fachlich eigenständige Objekte. Falls erforderlich, wird ein autorisierter Bezug `Client <-> BusinessPartner` mit explizitem Link und Berechtigungsprüfung eingerichtet; **nicht** die bisherigen Kliententabellen in ERP-Tabellen umwandeln.

**PARTY-004 (MUSS):** Für Lieferanten gelten separate Zusatzfelder, z. B. Lieferantennummer, Ansprechpartner, Lieferzeit, Artikelbezug, Mindestbestellmenge. Für ERP-Kunden können spätere Auftrags-/Rechnungsattribute ergänzt werden. Es erfolgt kein unkontrollierter Stammdatenrückschreibprozess.

**PARTY-005 (MUSS):** Änderungen an gemeinsamen Feldern haben eine definierte führende Quelle und eine Änderungs-/Konfliktstrategie. Vor der Implementierung wird je Feld dokumentiert: wer darf es sehen, schreiben und synchronisieren?

## 3. Rollen, Rechte und Organisationsbezug

| Rolle | Beispiele erlaubter Aktionen | Beschränkung |
|---|---|---|
| Plattformadministrator | Technischer Betrieb, Rollen-/Modulzuordnung | Kein pauschaler Zugriff auf fachliche Doku-Inhalte |
| ERP-Administrator | ERP-Stammdaten, Lager, Einstellungen, Berechtigungszuordnung | Nur mit expliziter Zuweisung |
| Einkauf | Lieferanten, Bestellvorschläge, Bestellungen, Wareneingang | Lager-/Standortscope je Benutzer |
| Lager | Bestandsabfrage, Ein-/Aus-/Umlagern, Zählungen | Korrekturen ggf. nur mit Freigabe |
| Produktionsplanung | Stücklisten, Produktions-/Lageraufträge, Materialplanung | Lager-/Standortscope |
| Produktion | Materialentnahme, Fertig-/Teilfertigmeldung | Nur zugewiesene Aufträge |
| Inventurleitung | Inventur eröffnen, Zählungen prüfen, Differenzen freigeben | Freigabe und Buchung getrennt konfigurierbar |
| Revision/Controlling | Lesender, protokollierter Zugriff auf Buchungsjournal und Berichte | Kein Buchungsrecht |
| Röstereiproduktion | Rohkaffee-Charge zuordnen, Röstvorgang erfassen, Ist-Gewichte melden | Keine nachträgliche stille Änderung gebuchter Chargen |
| Qualitätssicherung | Chargen freigeben/sperren, Los und MHD prüfen | Sperrung und Freigabe getrennt nachvollziehbar |
| Kaffeesteuer / Zollauswertung | Steuerregime pflegen (nur mit berechtigter Freigabe), Journale lesen, Periodenabschluss, Zollberichte exportieren | Keine Produktionsbuchung oder Steuerdatenkorrektur ohne Berechtigung |

**AUTH-ERP-001 (MUSS):** Rechte sind serverseitig nach **Aktion, Modul und fachlichem Objekt** zu prüfen; eine ausgeblendete Schaltfläche ist keine Berechtigung.

**AUTH-ERP-002 (MUSS):** Minimaler Rechtekatalog: `erp.view`, `erp.item.read/write`, `erp.bom.read/write/approve`, `erp.stock.read/post/adjust`, `erp.purchase.propose/order/receive`, `erp.production.plan/release/consume/finish`, `erp.inventory.count/review/post`, `erp.report.export`, `erp.admin`.

**AUTH-ERP-002A (MUSS für Rösterei):** Zusätzlich werden Berechtigungen `erp.roast.record/post`, `erp.lot.read/release/block`, `erp.coffee_tax.read/configure/close/export` sowie `erp.dispatch.post` eingeführt. Die Rollenprüfung erfolgt in jeder API serverseitig, einschließlich der exportierten Rohdaten.

**AUTH-ERP-003 (MUSS):** Eine Rolle gilt zusätzlich für freigegebene Organisationseinheiten, Standorte und Lager. Ein nicht berechtigter Lagerbestand darf weder in Listen, Summen, API-Antworten noch Exporten erscheinen.

**AUTH-ERP-004 (MUSS):** Bestandskorrekturen, Inventurfreigaben, Rückbuchungen und Rollenänderungen werden mit Wer/Wann/Warum protokolliert. Genehmigungsgrenzen sind administrierbar.

**AUTH-ERP-005 (MUSS):** Deaktivierte Benutzer können keine Buchung mehr ausführen; ihre historischen Belege behalten die Verfasserreferenz. Für LDAP-Ausfall gilt die bestehende sichere Plattformregel.

## 4. Artikelstammdaten und Einheiten

**ART-001 (MUSS):** Artikel besitzen eine unveränderliche interne UUID und eine eindeutige, als Text gespeicherte `Artikelnummer`. Stammdaten mindestens: Bezeichnung, Beschreibung, Artikeltyp, Basiseinheit, Artikelgruppe, Aktivstatus, Lagerführung ja/nein, Standardlager, Ersteller/Änderungszeit.

**ART-002 (MUSS):** Unterstützte Artikeltypen: `Einkaufsartikel`, `Verbrauchsmaterial`, `Halbfertigartikel`, `Fertigartikel`, `Dienstleistung/nicht lagergeführt` (letzterer ohne Lagerbuchungen). Ein Artikel kann sowohl eingekauft als auch produziert werden, wenn fachlich freigegeben.

**ART-003 (MUSS):** Einheiten wie Stück, kg, g, l, ml, Packung; dokumentierte Umrechnungen pro Artikel. Alle Mengen als genaue Dezimalwerte, **keine Fließkommaarithmetik für Bestandsmengen**. Dimensionen prüfen (kg <-> g, nicht kg <-> Stück ohne Artikelregel).

**ART-004 (MUSS):** Optional erfassbar: EAN/GTIN, Lieferantenartikelnummer, Einkaufspreis/Preisdatum, kalkulatorischer Preis, Maße/Gewicht, Foto, Kennzeichnung, Mindestbestand, Zielbestand, Los-/Packungsgröße, Meldebestand, Lieferzeit und bevorzugter Lieferant. **Preis ist nicht automatisch bilanzrechtlicher Lagerwert.**

**ART-005 (MUSS):** Artikel mit Buchungen dürfen nicht hart gelöscht werden, sondern nur archiviert/deaktiviert. Artikelnummern sind eindeutig; eine Änderung ist nur über einen berechtigten, protokollierten Korrekturprozess möglich.

**ART-006 (MUSS):** CSV-Import und -Export mit Vorschau, Fehlermeldungen, Dublettenprüfung und Idempotenz. Artikelnummern/EAN mit führenden Nullen bleiben Text.

**ART-007 (SOLL):** Benutzerdefinierte Zusatzattribute je Artikelgruppe und druckbare Etiketten mit Name, Nummer, EAN und optional Bild.

## 5. Lager, Lagerplätze und Bestandsführung

**LAG-001 (MUSS):** Hierarchie `Standort -> Lager -> Lagerplatz`. Ein Artikel kann gleichzeitig in beliebig vielen Lagern und Lagerplätzen geführt werden; ein Lager hat optional einen Standardplatz. Bewegungen können Lagern und Organisationseinheiten zugeordnet werden.

**LAG-002 (MUSS):** Lagerarten mindestens: normal, Wareneingang, Produktion/Bereitstellung, gesperrt/Quarantäne, Ausschuss. Nicht verfügbare Bestände aus gesperrten Bereichen dürfen den disponiblen Bestand nicht erhöhen.

**LAG-003 (MUSS):** Bestandsänderungen entstehen ausschließlich durch **gebuchte Lagerbewegungen**. Das direkte Überschreiben eines Mengenfeldes ist verboten. Zulässige Bewegungsarten: Anfangsbestand, Wareneingang, Einlagerung, Umlagerung, Entnahme/Verbrauch, Produktionszugang, Korrektur, Inventurdifferenz, Rückbuchung.

**LAG-004 (MUSS):** Für jede Bewegung: eindeutige ID/Belegnummer, Artikel, Menge, Einheit, Quell-/Ziellagerplatz, Typ, Belegbezug, Zeitstempel, Benutzer, optional Kostenstelle/Auftrag und Begründung. Gebuchte Bewegungen sind nicht still änder- oder löschbar; Fehler werden durch referenzierte Gegenbuchungen berichtigt.

**LAG-005 (MUSS):** Der Systembestand ergibt sich aus der Summe gültiger Buchungen. Aus Performancegründen sind konsistente materialisierte Salden zulässig, wenn diese transaktional aktualisiert und aus dem Bewegungsjournal prüfbar rekonstruierbar sind.

**LAG-006 (MUSS):** Pro Artikel/Lagerplatz werden `Istbestand`, `reserviert`, `verfügbar` und `gesperrt` transparent ausgewiesen. Grundregel: `verfügbar = physisch buchbarer Bestand – gültige Reservierungen – gesperrter Anteil`.

**LAG-007 (MUSS):** Negative Bestände sind **standardmäßig verboten**. Eine Unterdeckung muss vor Buchung verständlich angezeigt werden; Ausnahmen sind nur nach separater, auditierter Fachfreigabe zulässig und für das MVP standardmäßig deaktiviert.

**LAG-008 (MUSS):** Einlagerung, Umlagerung und Verbrauch erfolgen in einer atomaren Transaktion. Bei gleichzeitigen Zugriffen dürfen weder doppelte Buchungen noch verlorene Aktualisierungen oder Überentnahmen entstehen (Datenbanksperren/Transaktionsprüfung).

**LAG-009 (MUSS):** Eine wiederholte technische Anfrage zur gleichen Buchung (`idempotency_key`) darf keinen zweiten Bestandszugang oder -abgang erzeugen.

**LAG-010 (MUSS):** Historische Bestände zu einem Stichtag müssen über das Journal nachvollziehbar sein. Buchungs- und Erfassungszeit sind unterscheidbar, Rückdatierungen nur nach Berechtigung und im Rahmen festgelegter Buchungsperioden.

**LAG-011 (SOLL):** Reservierungs-/Bereitstellungsansicht für die Produktion, mobile Lagerbuchung über Barcode und Buchungsvorschläge aus offenen Aufträgen.

### 5.1 Lagerbuchungsbeispiel (verbindlich als Testfall)

Artikel `KAFFEE-ROH-01`, Lager `Rohwaren`, Anfangsbestand 100 kg. Wareneingang +20 kg, Materialentnahme für Fertigung −15 kg, Umlagerung −10 kg nach `Produktionslager`. Ergebnis im Rohwarenlager: **95 kg**, im Produktionslager **10 kg**, standortübergreifend **105 kg**. Beide Seiten der Umlagerung müssen zusammen erfolgreich sein oder vollständig zurückrollen.

## 6. Stücklisten (BOM) und Rezepturen

**BOM-001 (MUSS):** Für fertigungsfähige Artikel lassen sich versionierte Stücklisten mit `Kopfartikel`, `Menge Bezugsmenge`, `Version`, `Gültigkeit`, `Status`, Komponenten, Einheit und Mengenfaktor anlegen.

**BOM-002 (MUSS):** Stücklisten sind **mehrstufig, mindestens drei Ebenen tief**, technisch ohne künstliche Tiefenbegrenzung mit sinnvoller Schutzgrenze. Halbfertigartikel können selbst einen Stücklistenkopf besitzen.

**BOM-003 (MUSS):** Automatische, rekursive **Stücklistenauflösung** bis zu den benötigten Roh-/Einkaufsartikeln. Mengen einschließlich Einheitenumrechnung, Ausschusszuschlag und gegebenenfalls Skalierung korrekt berechnen.

**BOM-004 (MUSS):** Zirkuläre Stücklisten (A enthält B enthält A) sind zu verhindern; auch direkte Selbstreferenz und fachlich ungültige Einheiten sind abzuweisen.

**BOM-005 (MUSS):** `Entwurf -> Freigegeben -> Veraltet` als Mindeststatus. Produktionsaufträge referenzieren einen **unveränderlichen Snapshot der freigegebenen Stücklistenversion**; spätere Rezeptänderungen ändern laufende Aufträge nicht rückwirkend.

**BOM-006 (MUSS):** Eine Materialbedarfsliste zeigt je Komponente: Gesamtbedarf, freien Bestand nach Berechtigung, Fehlmenge, Lager und vorgesehene Beschaffung/Produktion.

**BOM-007 (MUSS):** Bei vorhandenen Halbfertigartikeln muss die Fertigungsplanung zwischen **Entnahme eines vorhandenen Halbfertigbestands** und **Eigenfertigung seiner Komponenten** unterscheiden. Kein doppelter Rohmaterialverbrauch.

**BOM-008 (SOLL):** Alternative Komponenten, Verschnitt-/Schwundfaktoren und optionale Arbeitsgänge. Jede Alternativverwendung wird vor Fertigung ausdrücklich dokumentiert.

**BOM-009 (MUSS für Rösterei):** Röst-Rezepturen unterscheiden **Soll-Ausbeute** (Planung, z. B. 84 %) von **Ist-Ausbeute** (Rückmeldung). Der tatsächliche Einbrand wird pro Röstcharge berechnet und dokumentiert; ein Soll-Faktor darf niemals die verwogene Ist-Menge ersetzen. Mengen gelten in kg mit ausreichender Dezimalgenauigkeit.

**BOM-010 (MUSS für Rösterei):** Die Planung kann für eine gewünschte Röstkaffee-Sollmenge den rechnerisch notwendigen Rohkaffee-Einsatz anhand des freigegebenen Soll-Ausbeutefaktors ermitteln und Rundungen / maximal zulässige Röstchargengrößen beachten. Produktionsergebnisse werden **nicht** künstlich auf den Planwert gebucht.

### 6.1 Beispiel für eine dreistufige Stückliste

- **Ebene 0 – Verkaufs-/Fertigartikel:** `Geschenkset Kaffee`, 1 Stück.
- **Ebene 1 – Komponenten:** `Kaffeebeutel verpackt`, 2 Stück; `Geschenkverpackung`, 1 Stück.
- **Ebene 2 – Unterbaugruppe:** `Kaffeebeutel verpackt` benötigt `Röstkaffee 250 g`, 1 Portion; `Beutel`, 1 Stück; `Etikett`, 1 Stück.
- **Ebene 3 – Rohmaterial:** `Röstkaffee 250 g` basiert auf `Rohkaffee` nach hinterlegtem Rezept bzw. Ausbeutefaktor.

Aus 10 Geschenksets resultiert zunächst ein Bedarf von 20 verpackten Kaffeebeuteln. Liegen 8 passende Halbfertig-Beutel im freien Bestand und sollen diese entnommen werden, sind nur 12 weitere Beutel zu produzieren. Die Stücklistenauflösung für die Vorfertigung berücksichtigt **diesen Bedarf**, nicht fälschlich alle 20 noch einmal.

## 7. Produktionsaufträge

**PROD-001 (MUSS):** Ein Produktionsauftrag hat Nummer, Zielartikel, geplante Sollmenge, freigegebene BOM-Version als Snapshot, Status, Priorität, Start-/Endtermin, verantwortliche Einheit, zugeordnete Materiallager und Fertigwarenlager.

**PROD-002 (MUSS):** Statusmodell mindestens `Entwurf -> Geplant -> Freigegeben -> In Produktion -> Teilfertig -> Abgeschlossen`; zusätzlich `Storniert` nach festgelegten Regeln. Rückwechsel/Abbruch nach gebuchten Bewegungen nur über nachvollziehbare Storno-/Korrekturvorgänge.

**PROD-003 (MUSS):** Vor Freigabe: aufgelöste Materialbedarfsliste, ausreichender freier Bestand, Fehlmengen, Reservierungen, verfügbare Halbfertigartikel. Eine Freigabe unter Fehlbestand erfordert eine explizite Prozessentscheidung (z. B. Auftrag bleibt geplant, ohne Buchung).

**PROD-004 (MUSS):** Reservierungen sind pro Auftrag und Position nachvollziehbar; eine Reservierung reduziert die freie Menge, **nicht den physischen Lagerbestand**.

**PROD-005 (MUSS):** Materialverbrauch wird erst bei bestätigter Entnahme/Verbrauch gebucht, mit eindeutigem Auftragsbezug. Aufhebung von Reservierungen darf keinen Doppelverbrauch bewirken.

**PROD-006 (MUSS):** Fertigmeldung als Teil- oder Gesamtmenge erzeugt einen **Produktionszugang** des produzierten Artikels im angegebenen Lager; Überproduktion nur nach festgelegter Genehmigungsregel.

**PROD-007 (MUSS):** Tatsächlicher Materialeinsatz, Ausschuss, Minder-/Mehrmengen und Arbeitsnotizen sind je Auftrag dokumentierbar. Auftragsabschluss prüft offene Reservierungen und nicht verbrauchte Materialmengen.

**PROD-008 (MUSS):** Teileinlagerung und weitere Produktion dürfen keinen doppelten Fertigwareneingang erzeugen; gebuchte Mengen sind kumulativ und rückverfolgbar.

**PROD-009 (MUSS):** Parallelbearbeitung, konkurrierende Reservierungen und wiederholte API-Aufrufe dürfen keinen negativen oder widersprüchlichen Bestand hervorrufen.

**PROD-010 (SOLL):** Produktionsrückmeldung per Smartphone/Tablet, Soll-Ist-Vergleich, Ausdruck einer Materialbereitstellungsliste und QR-/Barcode auf Aufträgen.


### 7.1 Rösterei-Prozess als obligatorische Spezialausprägung

Die Grundfertigung wird um einen eigenständigen Arbeitsschritt `Rösten` ergänzt. Ein Röstvorgang ist eine gewichtsbasierte Umwandlung mit naturbedingtem Masseverlust, keine 1:1-Stückliste. Alle Mengen sind **Ist-Gewichte**; ein Prozentfaktor darf nur als Planungshilfe und Warnschwelle dienen. Der Grundprozess bleibt für andere Betriebszweige generisch.

**ROAST-001 (MUSS):** Jeder Röstvorgang besitzt eindeutige Röstchargen-ID, Produktionsauftrag, Röst-Datum und -Uhrzeit, Standort, ggf. Röstmaschine, verantwortliche Person, Rohkaffeeartikel, Rohkaffee-Los(e), tatsächliches Einsatzgewicht, gerösteten Zielartikel, tatsächliches Ausbringungsgewicht und Status. Eine Röstcharge kann mit mehreren Rohkaffeelosen beschickt werden; Einsatzmengen je Los sind einzeln zu buchen.

**ROAST-002 (MUSS):** Buchen eines bestätigten Röstvorgangs erzeugt **atomar** (a) Rohkaffeeverbrauch je Los, (b) Zugang gerösteter Kaffee mit neuer Röstcharge und (c) protokollierten *prozessbedingten Einbrand* als Mengendifferenz, ohne den Einbrand fälschlich einem Warenlager als verkaufsfähige Ware zuzuschlagen.

**ROAST-003 (MUSS):** Formeln: `Einbrand_kg = Rohkaffee_Ist_kg − Röstkaffee_Ist_kg`; `Einbrand_% = Einbrand_kg / Rohkaffee_Ist_kg × 100` (bei Rohkaffee > 0); `Ausbeute_% = Röstkaffee_Ist_kg / Rohkaffee_Ist_kg × 100`. Negative Werte, Null-Einsatz oder unplausible Ausbeute werden gesperrt bzw. mit Freigaberegel auf Klärung gesetzt. Grenzwerte und Waagenauflösung sind konfigurierbar.

**ROAST-004 (MUSS):** Soll-Ist-Auswertung zeigt je Batch und Zeitraum den Einsatz, die Ausbringung, den absoluten/prozentualen Einbrand und die Abweichung von der Rezeptur. Röst- und ggf. Verpackungsverlust sowie Ausschuss/Vernichtung werden **separat** gebucht und als eigene Ursachen ausgewiesen.

**ROAST-005 (MUSS):** Teilröstungen, abgebrochene Vorgänge, Ausschuss, Nachverwiegung und Röstchargenstorno sind durch dokumentierte Status- und Korrekturvorgänge abbildbar. Nach Buchung sind die Ursprungswerte unverändert nachvollziehbar; eine Stornierung erzeugt Gegenbuchungen und ggf. einen Steuerkorrekturhinweis.

**ROAST-006 (MUSS):** Reihenfolge: `Rohcharge bereitstellen -> Röstung erfassen -> Ist-Gewichte prüfen -> buchen -> Röstcharge auf Lager -> ggf. Qualitätssperre/Freigabe -> Verpackung`. Der Mengenverbrauch erfolgt niemals schon allein beim Speichern eines Entwurfs oder einer Reservierung.

**ROAST-007 (SOLL):** Chargenfelder wie Rohkaffee-Herkunft, Sorte, Lieferant, Lieferant-Chargennummer, Röstprofil/Temperaturen, Röstgrad, Maschine, Feuchtigkeit, Qualitätsnotizen, Freigaben und optionale Waagen-/Barcode-Anbindung. Fachliche Pflichtfelder werden standortbezogen festgelegt.

#### 7.1.1 Verbindliches Röst-Beispiel

Rohkaffeeartikel `ROH-ARABICA`, Rohlos `RL-2026-001`, Lager `Rohkaffee`: 25,000 kg Einsatz. Röstcharge `RC-2026-001`, Zielartikel `ROEST-ARABICA`, Ist-Ausbringung **21,000 kg**. Beim **einmaligen** Buchen: Rohlos **−25,000 kg**, neue Röstcharge **+21,000 kg**, **4,000 kg Einbrand / 16,00 %**, **84,00 % Ausbeute**. Die 4,000 kg werden als Prozessdifferenz ausgewiesen, **nicht** als Lagerartikel gezählt; sie dürfen auch nicht mit späterem Verpackungsausschuss verrechnet werden. Zwei identische Buchungsanfragen erzeugen genau eine Röstmeldung.

### 7.2 Chargen, Lose, Rückverfolgbarkeit und Qualität

> **Ergänzung (27.11.2026):** Die Chargenverwaltung ist in `erp/chargenverwaltung.md` ausführlich spezifiziert (Anforderungen CH-…, Abnahmekriterien 1–18, Umsetzung in fünf Schritten ab 0.30.0). Bei Abweichungen gilt die Ergänzung; LOT-001 bis LOT-003 bleiben als Grundsatz bestehen.

**LOT-001 (MUSS):** Chargen-/Los-ID mit Artikel, Menge, Einheiten, Wareneingangs- oder Produktionsdatum, Lieferant und Ursprungsbeleg sowie Status (z. B. in Prüfung, freigegeben, gesperrt). Für kaffeebezogene Waren darf Bestands- und Produktionsbuchung die Los-ID nicht verlieren.

**LOT-002 (MUSS):** Lückenlose Mengenbeziehung `Rohkaffeelose -> Röstchargen -> Verpackungslose/Verkaufseinheiten -> Versand-/Abgabebelege` inklusive n:m-Beziehungen (mehrere Rohlose je Röstcharge, mehrere Röstchargen je Misch-/Verpackungslos, ein Röstlos in mehreren Verpackungsläufen). Jede Kante enthält die tatsächlich verbrauchte Menge.

**LOT-003 (MUSS):** Vorwärts- und Rückwärtssuche: Welche verkauften/abgegebenen Lose enthalten einen bestimmten Rohkaffee-Lieferantenposten? Aus welchen Roh- und Röstchargen entstand eine konkrete Tüte? Auch nach Verpackung, Umlagerung, Umbuchung und Storno nachvollziehbar.

**LOT-004 (MUSS):** Chargen- und Qualitäts-Sperre verhindert Bereitstellung, Verbrauch, Fertigmeldung oder Abgabe entsprechend der konfigurierten Prüfstufe. Sperre/Freigabe nur mit Berechtigung, Begründung und Zeitstempel.

**LOT-005 (MUSS):** Für verpackten Kaffee werden Loskennzeichnung und Mindesthaltbarkeitsdatum einschließlich Erzeugungsregel, manuellem Override nur mit Berechtigung und Speicherung der tatsächlich gedruckten Werte unterstützt. Die konkrete Kennzeichnungsvorlage muss lebensmittelrechtlich fachlich freigegeben werden.

**LOT-006 (MUSS):** Weil Vertrieb/Rechnungswesen im ERP-MVP noch fehlen können, gibt es mindestens einen **Abgabe-/Versandbeleg** mit Empfänger (soweit geschäftlich erforderlich), Datum, Artikel, Los, Menge und Belegnummer oder eine nachweisbar gleichwertige Schnittstelle; sonst wäre die Vorwärtsrückverfolgbarkeit bei verkauften Produkten unvollständig.

**LOT-007 (SOLL):** Rückruf-/Sperrbericht, FEFO-Vorschlag (first expiry, first out), Dokumente zur Qualitätsprüfung, Chargenetikett per Barcode/QR-Code und optionale HACCP-Prozesschecks.

### 7.3 Verpackung, Etikettierung und Trays

**PACK-001 (MUSS):** Die Abfüllung ist ein eigener Produktionsschritt nach der Röstung. Eingesetzte Röstkaffeemenge wird in kg gebucht; Verpackungsartikel (z. B. Beutel, Ventil, Etikett, Tray) in Stück. Einheitenumrechnung `kg <-> g` und `Stück <-> Füllgewicht` ist exakt und nicht verlustbehaftet implementiert.

**PACK-002 (MUSS):** Bei einer 250-g-Tüte werden 0,250 kg Röstkaffee und die konfigurierten Verbrauchsmaterialien aus den jeweiligen Beständen entnommen. Fertige Tüten werden als Fertigartikel mit eigenem Verpackungslos eingebucht; Restmengen an Röstkaffee bleiben verfügbar oder werden als gesondert begründeter Verpackungsverlust gebucht.

**PACK-003 (MUSS):** Mehrstufige Verpackung: z. B. `Röstkaffee lose -> 250-g-Tüte -> Tray mit 10 Tüten`. Wahlweise Fertigung der Tüten auf Lager oder unmittelbare Weiterverarbeitung zu Trays; keine Doppelentnahme von Kaffee/Material.

**PACK-004 (MUSS):** Etikettendaten stammen aus Artikeldaten/Losdaten (Bezeichnung, Nettofüllmenge, Los/ggf. MHD, freigegebene Produktinformationen). Es muss dokumentiert sein, **welche Druckdaten/Vorlagenversion** für welches Los verwendet wurde; Drucker-Integration selbst kann eine zweite Ausbaustufe sein.

**PACK-005 (MUSS):** Jede Verpackungscharge bilanziert eingesetzten Röstkaffee gegen abgefüllte Nettomenge plus verbleibende Restmenge und separat verbuchten Ausschuss/Verlust. Keine Differenz darf stillschweigend verschwinden.

#### 7.3.1 Beispiel Verpackung

Im rechnerischen Sollfall werden von **21,000 kg** geröstetem und freigegebenem Kaffee **80 Tüten à exakt 250 g = 20,000 kg** hergestellt. **In der Praxis sind tatsächliche Füll-/Verbrauchsmengen gesondert zu erfassen; nominale 250 g sind nicht automatisch Ist-250 g.** Verbrauch: −20,000 kg Röstkaffee, −80 Beutel, −80 Etiketten; Zugang +80 Tüten (dem Verpackungslos zugeordnet). **1,000 kg gerösteter Kaffee bleibt auf Lager**, sofern keine andere Buchung existiert. Werden je Tray 10 Tüten verwendet, entstehen **8 Trays** durch Verbrauch von 80 Tüten und 8 Trays/Umverpackungen. An keiner Stelle entsteht erneut ein steuerlich relevanter Röstvorgang allein durch Abfüllung oder Verpacken.

### 7.4 Kaffeesteuer / Zoll – prozessbezogene Nachweise

**Rechtliche Leitplanken (keine automatische Freigabe):** Nach § 11 KaffeeStG hängt der Steuerentstehungszeitpunkt davon ab, ob ohne Steuerlagererlaubnis hergestellt wird oder Kaffee aus einem zugelassenen Steuerlager in den steuerrechtlich freien Verkehr entnommen wird. § 20a KaffeeStV fordert Aufzeichnungen für Hersteller außerhalb eines Steuerlagers; für Steuerlager bestehen insbesondere Lagerbuch- und Belegheftpflichten nach § 9 KaffeeStV. Art, Umfang, Vordrucke, Steuererklärung und gegebenenfalls Erlaubnisfragen sind anhand des **tatsächlichen Verfahrens der Rösterei** mit dem zuständigen Hauptzollamt abzustimmen. **Die Software darf nicht pauschal jede Verpackung als neue Steuerentstehung oder jede Röstung automatisch als steuerpflichtige Entnahme behandeln.**

**TAX-001 (MUSS):** Je Produktionsstandort/steuerlich relevantem Lager gibt es eine fachlich freigegebene Einstellung zur Betriebs-/Steuerlagerkonstellation (`Herstellung außerhalb Steuerlager`, `Herstellung im zugelassenen Steuerlager`, weitere ausdrücklich freigegebene Varianten), ggf. Kennzeichen, Erlaubnis-/Verbrauchsteuernummern, zuständigem Hauptzollamt und zeitlicher Gültigkeit. Änderungen sind privilegiert, dokumentiert und nicht rückwirkend stillschweigend möglich.

**TAX-002 (MUSS):** Zusätzlich zum physischen Lagerbuch wird ein **steuerbezogenes Ereignisregister** geführt: referenzierter Röstbeleg, Produktart, tatsächliche Röstkaffeemenge, Steuerstatus, relevante Entnahme/Verwendung, maßgeblicher Steuerentstehungstatbestand, Ereigniszeitpunkt, Zeitraum, ggf. Berichtigungsbeleg. Buchungsvorgänge können Steuerereignisse auslösen, aber nicht nachträglich unbemerkt ändern.

**TAX-003 (MUSS):** Für **Herstellung außerhalb des Steuerlagers** wird die tatsächliche Menge des hergestellten Röstkaffees je Röstcharge als steuerrelevante Bemessungsgrundlage erfasst; Steuerentstehung und Anmeldeverfahren werden nach konfiguriertem, fachlich bestätigtem Regelwerk bestimmt. Ein einmaliger Chargenabschluss erzeugt höchstens das vorgesehene Steuerereignis; Verpackung/Mahlung/Umfüllen darf keine Dublette erzeugen.

**TAX-004 (MUSS):** Für **zugelassene Steuerlager** wird zwischen Röstkaffee **unter Steueraussetzung** und **bereits versteuertem** Kaffee unterschieden. Die steuerlich relevante Entnahme in den freien Verkehr muss aus einer tatsächlichen, belegten Bewegung ableitbar sein; zulässige interne Umfüll-/Verpackungsprozesse dürfen nicht pauschal versteuert werden. Sonderfälle (Verlust, Vernichtung, Proben, Versand, Rückwaren) werden nicht willkürlich als steuerfrei gesetzt, sondern nach vorher freigegebenen Regeln mit Nachweis und Status `klärungsbedürftig` geführt.

**TAX-005 (MUSS):** Steuerrelevante Mengen werden in **kg Röstkaffee** geführt; Rohkaffee-Einsatz wird **getrennt als Produktionsnachweis** ausgewiesen. Der per Röstung ermittelte Einbrand ist keine zusätzliche Röstkaffeemenge. Steuerbetrag/Tarif gelten nur nach versioniertem Steuertarif und bestätigtem Steuertatbestand. Keine einfache Multiplikation des Rohkaffee-Gewichts mit dem Röstkaffee-Steuersatz.

**TAX-006 (MUSS):** Ein **Zoll-/Röstjournal** ist nach von/bis, Standort/Steuerlager, Röstmaschine, Rohlos, Röstcharge und Artikel filterbar und als CSV/Excel-kompatible CSV und PDF exportierbar. Mindestspalten: Chargennummer, Datum/Uhrzeit, Standort, Rohkaffeeartikel/Los, Einsatzmenge kg, Röstkaffeeartikel/Charge, Ausbringung kg, Einbrand kg und %, verantwortliche Person, Referenzbeleg, ggf. Steuerstatus/Steuerereignis. Summenbildung je Tag, Kalendermonat, Artikel, Standort und steuerlichem Regime.

**TAX-007 (MUSS):** Ein separater **Kaffeesteuer-/Bewegungsbericht** bildet, je nach Betriebsmodell, steuerrelevante Herstellungsmengen oder steuerpflichtige Entnahmen sowie Bestandsbewegungen nach Status ab. Ausweis von Anfangsbestand, Produktion, Zugang, Abgang, steuerrelevanter Menge, Endbestand und begründeten Differenzen. Export ist nachvollziehbar auf einzelne Belege und Buchungen rückführbar.

**TAX-008 (MUSS):** Periode abschließen/freigeben durch berechtigte Person; Zeitraum nach Abschluss sperren. Änderungen erfolgen ausschließlich über neue, verknüpfte Berichtigungsbuchungen. Export-Metadaten enthalten Erzeugungszeit, Zeitraum, benutzte Regel-/Tarifversion und Ersteller. Rückrechnungen und steuerliche Berichtigungen benötigen explizite Fachprüfung.

**TAX-009 (MUSS):** **Keine Zusicherung**, dass ein frei gestalteter PDF-/CSV-Bericht bereits das amtlich vorgeschriebene Lagerbuch, die Steueranmeldung oder alle vom Hauptzollamt angeordneten Aufzeichnungen ersetzt. Für Steuerlager muss bei beabsichtigter Ersetzung des amtlichen Lagerbuchs eine entsprechende Zustimmung/zulässige betriebliche Aufzeichnung vorliegen; erzeugte amtliche Vordrucke werden nur nach bestätigtem Formular/Mapping vorgesehen.

**TAX-010 (SOLL):** Versionierte Steuerparameter, Auswertung von Bestands- und Steuerstatusdifferenzen, Export von Belegen und Genehmigungsreferenzen, Ausnahmeliste für fragliche Vorgänge, spätere amtliche Schnittstelle nur mit freigegebenem Verfahrensumfang.

#### 7.4.1 Zahlenbeispiel für Zollauswertung (nicht automatisch Steuerbescheid)

Aus **25,000 kg Rohkaffee** entstehen **21,000 kg Röstkaffee**. Der in § 2 KaffeeStG genannte derzeitige Röstkaffee-Steuersatz beträgt **2,19 €/kg**. Ein rechnerischer Betrag von **45,99 €** ergibt sich **nur dann** für dieses Beispiel, wenn **21,000 kg tatsächlich steuerpflichtig** sind und kein abweichender Tatbestand greift. Im zugelassenen Steuerlager kann die Steuer bis zur maßgeblichen Entnahme ausgesetzt sein; die Röstung selbst ist dann lediglich ein Produktions- und Bestandsereignis. **Vor dem produktiven Einsatz von TAX-003/004 müssen das tatsächliche Steuerlagermodell und die Vorgaben des Hauptzollamts bekannt sein.**

### 7.5 Lebensmittelhygiene und Chargensicherheit

**FOOD-001 (MUSS):** Rückverfolgbarkeit entlang der Lebensmittelkette nach Art. 18 VO (EG) 178/2002 unterstützen. Mindestens Lieferant <-> Rohlos <-> Röstcharge <-> Verpackungslos <-> empfangender Geschäftspartner/Abgabe. Die zu erfassenden Empfänger- und Verkaufsdaten bleiben auf den erforderlichen Umfang begrenzt.

**FOOD-002 (MUSS):** Loskennzeichnung nach den einschlägigen Vorschriften unterstützen, etwa § 1 Los-Kennzeichnungs-Verordnung; erlaubte Ausnahmefälle und Etiketteninhalte werden fachlich geprüft, nicht von Claude Code automatisch als rechtmäßig vorausgesetzt.

**FOOD-003 (MUSS):** Technische Dokumentation von Temperatur-/Qualitätskontrollen, Freigabechecks, Reinigungsnachweisen und HACCP-bezogenen Prüfungen gemäß dem betrieblichen Hygiene-/Eigenkontrollkonzept. Welche Kontrollen echte Pflichtfelder sind, entscheidet der verantwortliche Fachbereich.

**FOOD-004 (MUSS):** Technische Verknüpfung zwischen rückverfolgbaren Chargendaten und Datenexport für Rückrufe/Produktrücknahmen. Ein gesperrtes Los darf nicht kommentarlos als freigegeben verkauft oder verarbeitet werden.

### 7.6 Rösterei-Datenmodell und Schnittstellen

Zusätzlich zu den generischen Modellen müssen existieren oder fachlich äquivalent abgebildet werden:

| Entität | Minimalattribute / Beziehungen |
|---|---|
| `CoffeeRoastBatch` | Röstchargennummer, Produktionsauftrag, Zeit, Maschine, Standort, Status, Ist-Einsatz, Ist-Ausbringung, Einbrand, Verantwortlicher |
| `CoffeeRoastInputLot` | n:1 Röstcharge, Rohkaffee-Los, Einsatzmenge, Verbrauchsbewegung |
| `ItemLot` / `LotGenealogy` | Artikel-/Loskennung, Zustandsstatus, Eltern-/Kind-Beziehung mit Mengennachweis, zulässige Mischung |
| `PackagingBatch` | Verpackungslos, Röstlos-Verbräuche, Füllgewichte, erzeugte Stück, Rest, Ausschuss, Etikettenvorlage |
| `TaxRegime` | Standort/Lager, gültige Zulassungsart, Berechtigungen, Steuerstatus-Regeln, Gültigkeitszeitraum |
| `CoffeeTaxEvent` | Ereignistyp, Steuergrund, maßgebliche Menge, Datum, Steuer-/Tarifversion, Quellbeleg, Korrekturverknüpfung |
| `CoffeeTaxPeriod` | Zeitraum, Salden, Prüf-/Freigabe- und Abschlussstatus, Exportversion |
| `DispatchLotLine` | Abgabe-/Versandbeleg, Empfänger, Artikel, Los, Menge, Datum, Rückverfolgbarkeit |

**DATA-COFFEE-001 (MUSS):** Chargenbeziehungen, Lagerbuchungen und steuerbezogene Ereignisse sind nach Beleg/Transaktion referenziert; Status und Zuordnung dürfen nicht durch bloße Änderung der Mengenfelder umgangen werden. Mit `NUMERIC/DECIMAL` rechnen, nicht mit binären Gleitkommazahlen.

**DATA-COFFEE-002 (MUSS):** Bereits versteuerte und noch unter Steueraussetzung stehende Kaffeechargen müssen ggf. im Lager- und Buchungsmodell unterscheidbar sein. Kein stiller steuerstatusübergreifender Mischbestand. Stornos/Berichtigungen müssen den historischen Pfad erhalten.

**DATA-COFFEE-003 (MUSS):** Mindestens automatisierte Tests für gewichtsbasierten Verbrauch/Ertrag, Mehrfachlos-Verbrauch, Split/Merge von Röstchargen, Verpackung, Bestands-/Steuerstatus, Inventur, Fehl-/Doppelbuchungen und Rückverfolgbarkeit. Vorhandenes `VAMIREO.doku` darf durch die Erweiterung nicht beeinflusst werden.



### 7.7 Rohkaffee-Eingang, Qualifizierung und getrennte Bestände (Ergänzung v1.2)

Ein Rohkaffeeartikel ist vom zugehörigen **konkreten Rohwarenlos** zu unterscheiden. Zwei Lieferungen desselben Rohkaffees können andere Herkunfts-, Qualitäts- oder Nachweisdaten besitzen. Ein Material ohne ausreichenden Status darf nicht allein aufgrund einer vorhandenen Menge zur Röstung freigegeben werden.

**RAW-001 (MUSS):** Für jeden Rohkaffee-Wareneingang sind mindestens Artikel, Lieferant, Belegdatum und Lieferbeleg, interne Losnummer, externe Chargen-/Partienummer (soweit vorhanden), kg-Nettomenge, Lager/Lagerplatz, Status, Zugangsbuchung und Bearbeiter erfassbar. Freiwillige Zusatzattribute: Ursprungsland, Region/Kooperative/Farm, Sorte/Varietät, Aufbereitung, Erntejahr, Sackanzahl, Sackgewichte, Fremdkörper-/Feuchteangaben und Zertifikate.

**RAW-002 (MUSS):** Wiegevorgänge unterscheiden **Brutto, Tara, Netto, Einheit und Messmethode**. Sack-/Gebindegewicht und Gebindeanzahl dürfen nicht unbemerkt als tatsächliches Nettogewicht behandelt werden. Falls ein Gewicht nur aus einer Lieferantenangabe übernommen wird, ist es als solches zu kennzeichnen.

**RAW-003 (MUSS):** Rohkaffeelose beginnen konfigurierbar im Status `Wareneingang / in Prüfung`. Nur freigegebene Lose dürfen für Röstaufträge reserviert oder verbraucht werden. Abweichungen und Freigaben haben dokumentierten Prüfer, Datum, Ergebnis und gegebenenfalls Anhang (z. B. Prüfprotokoll oder Lieferantendokument).

**RAW-004 (MUSS):** Teilmengen, Umlagerungen, interne Umverpackungen und Zusammenführung von Rohlosen behalten die vollständige Chargenabstammung. Vermischungen sind als eigener Vorgang mit n:m-Mengenzuordnung abzubilden; nicht einfach nur die Artikelnummer und Gesamtmenge übernehmen.

**RAW-005 (SOLL):** Rohkaffee kann getrennt nach Handelsqualitäten, Zertifizierungsstatus (z. B. Bio, Fairtrade nur bei einschlägiger Berechtigung), Einkaufspartie und Besitzer geführt werden. Zertifizierungsangaben sind keine automatische Anerkennung oder rechtliche Freigabe.

### 7.8 Produktionsfolge, Röstmaschine und verbindliche Wägepunkte

Die Rösterei soll eine flexible, aber kontrollierte Folge aus `Rohware -> Röstung -> ggf. Ruhe-/Freigabephase -> Mischung/Mahlen -> Abfüllung -> Tray/Set -> Abgabe` verwenden. Nicht jeder Artikel benötigt alle Schritte.

**FLOW-001 (MUSS):** Pro fertigem Artikel wird eine freigegebene **Arbeitsfolge/Arbeitsplanversion** mit möglichen Arbeitsgängen und verpflichtenden Prüf-/Buchungspunkten geführt. Der zugehörige Auftrag speichert einen unveränderlichen Snapshot. Übersprungene oder wiederholte Arbeitsgänge erfordern einen dokumentierten Grund.

**FLOW-002 (MUSS):** Eine Produktionsplanung darf Röstchargen auf eine einstellbare maximale Anlagenbeladung begrenzen (z. B. 25 kg je Charge), mit tatsächlicher Beladung, Röstbeginn/-ende, Maschine und verantwortlichem Mitarbeitenden. Ein Auftrag kann mehrere separate Röstungen enthalten; eine Röstung muss nicht den gesamten Auftrag abschließen.

**FLOW-003 (MUSS):** Für Röstungen müssen der **maßgebliche Wägezeitpunkt** (z. B. nach Austrag und Abkühlung), Wägegerät/Waage-ID, Tara und Ist-Werte dokumentierbar sein. Dieselbe physische Menge darf nicht vor und nach Abkühlung als zwei unterschiedliche Zugänge gebucht werden. Abweichende Messmethoden sind auf dem Beleg kenntlich zu machen.

**FLOW-004 (MUSS):** Plausibilitätsgrenzen für Einbrand, Ist-Ausbeute und Chargengröße sind je Rezept/Anlage konfigurierbar. Eine Überschreitung führt mindestens zu einem Warn-/Prüfstatus; ohne ausdrücklich berechtigte Freigabe darf ein unplausibler Vorgang nicht als normaler freier Fertigwarenbestand enden.

**FLOW-005 (MUSS):** `geplant -> vorbereitet -> geröstet -> abgekühlt/verwogen -> in Prüfung -> freigegeben/gesperrt -> abgeschlossen` ist als fachlich äquivalenter Statusweg abbildbar. Ein Entwurf, eine Maschinenreservierung oder ein Speichern der Gewichtswerte erzeugt **noch keine** Bestands- oder Steuerbuchung; nur ein bestätigter atomarer Buchungsvorgang.

**FLOW-006 (MUSS):** Eine konfigurierbare Ruhe-/Entgasungszeit oder Freigabefrist kann die Abfüllung blockieren, ohne den physischen Bestand zu verändern. Ausnahmen werden rollenbasiert freigegeben. Die Frist ist eine **betriebliche Prozessregel**, keine pauschale gesetzliche Vorschrift.

**FLOW-007 (SOLL):** Röstprofile, Temperaturen, Zeitpunkte, Maschinenstörungen und Sensorwerte können als Dateianhang/CSV importiert und der Röstcharge zugeordnet werden. Die Erfassung manueller Ist-Werte bleibt unabhängig von einer Maschinenanbindung möglich.

### 7.9 Mischungen, Mahlung und Nachbearbeitung

**BLEND-001 (MUSS):** Das System unterstützt **Pre-Roast-Blend** (mehrere Rohkaffeelose vor einer gemeinsamen Röstung) und **Post-Roast-Blend** (mehrere fertig geröstete Lose werden später gemischt). Beide Verfahren sind gesonderte, nachweisbare Auftragsarten und dürfen nicht im selben Datensatz ununterscheidbar sein.

**BLEND-002 (MUSS):** Bei Post-Roast-Mischungen werden die einzelnen Röstkaffee-Lose in **tatsächlich eingesetzten kg** entnommen; ein neues Mischlos wird mit eigener kg-Menge, Rezept-/Arbeitsplanversion und n:m-Abstammungsbeziehungen zugebucht. Falls Mischung und Umfüllen keine zusätzliche Herstellung im kaffeesteuerrechtlichen Sinne darstellen, darf daraus **nicht automatisch ein zweites Steuerereignis** erzeugt werden; Sonderfälle bedürfen bestätigter steuerlicher Regeln.

**BLEND-003 (MUSS):** Eine Mischung kann Soll-Anteile (z. B. 60 %/40 %) vorschlagen, muss aber die **Ist-Anteile** speichern. Daraus werden alle Liefer-/Röstlose für einen späteren Rückruf ermittelbar. Ein Mischen gesperrter Lose ist technisch blockiert.

**GRIND-001 (MUSS):** Mahlen ist ein eigener optionaler Arbeitsschritt mit Roh-/Fertigartikel, Eingangs-/Ausgangsgewicht, dokumentierbarem Mahlverlust/Staub und fortgeführter Losabstammung. Eine reine Umwandlung durch Mahlen darf keine zweite Kaffeesteuerbemessungsgrundlage aus derselben Menge erzeugen.

**REWORK-001 (MUSS):** Nacharbeit, Wiederverwendung, Umverpackung und Ausschuss müssen zwischen Lagerbestand und Chargengenealogie atomar verbucht werden. Keine Rückführung gesperrter bzw. abgelaufener Ware ohne Qualitätssicherungsfreigabe; steuerliche Sonderfälle werden gesondert geprüft.

### 7.10 Abfüllung mit Ist-Füllgewichten, Verpackungsausschuss und Etikettenfreigabe

Die **aufgedruckte Nennfüllmenge** und der **für die Charge tatsächlich entnommene Kaffeebestand** sind verschiedene Größen. Sie dürfen nicht automatisch gleichgesetzt werden. Das System muss die betriebliche Füllmengenkontrolle unterstützen, ohne automatisch rechtliche Konformität zu bescheinigen.

**FILL-001 (MUSS):** Für einen Abfülllauf sind Ziel-SKU, Packungsnennmenge, Anzahl guter Packungen, verworfener Packungen, Losbezüge, tatsächliche Kaffeeentnahme in kg und Verpackungsverbrauch in Stück zu erfassen. Nacharbeits- und Ausschussmengen bleiben getrennt. Bei Waagendaten: Brutto/Tara/Netto und Messmethode protokollieren.

**FILL-002 (MUSS):** Massenbilanz pro Abfülllauf: `Kaffeeentnahme = Summe tatsächliche Füllmengen guter Packungen + Kaffee in Ausschuss/Nacharbeit + erklärter Prozessverlust`, soweit alles messbar; bei nur Stichproben ist die tatsächliche Entnahme **separat zu wiegen**, statt stillschweigend aus `Anzahl × Nenngewicht` abgeleitet zu werden. Nicht aufgeklärte Differenzen sperren den Abschluss oder erfordern dokumentierte Freigabe.

**FILL-003 (MUSS):** Messwertprotokoll einer konfigurierbaren Stichproben-/Kontrollroutine (Nenngewicht, Nettoeinzelwerte, Stichprobenanzahl, Los, Zeitpunkt, Prüfgerät, Bearbeiter, Ergebnis). Toleranzen und Stichprobenverfahren sind **versionierbare Fachparameter**, die sich nach den für das Produkt tatsächlich geltenden Vorschriften richten; Claude Code darf sie nicht eigenständig als Rechtsgrenze festlegen.

**FILL-004 (MUSS):** Druckdaten und Kennzeichnung (Artikelname, Form [Bohnen/gemahlen], Nennfüllmenge, Los, MHD und ggf. weitere gesetzlich erforderliche Informationen) entstehen nur aus freigegebenen Produkt-/Etikettenversionen. Jeder Verpackungslauf protokolliert die verwendete **Vorlagenversion und Druckfreigabe**. Kennzeichnungspflichten werden für die konkrete Produktgruppe fachlich abgenommen.

**FILL-005 (MUSS):** Separate Zählung von guten, fehlbefüllten, beschädigten und nachzubearbeitenden Packungen sowie von Beutel-, Etiketten-, Karton- und Tray-Ausschuss. Die Buchungen ergeben einen abgestimmten Mengen- und Materialfluss; die Stückzahlen produzierte Tüten und Trays müssen reproduzierbar sein.

**FILL-006 (MUSS):** Haltbarkeit/MHD wird anhand einer **freigegebenen, versionierten Artikelregel** (z. B. Bezug auf Röst- oder Abfülldatum, Produktvariante und Haltbarkeitszeitraum) berechnet. Fehlendes MHD, ungeprüfte Etiketten oder gesperrte Komponenten blockieren die Freigabe; kein automatisch frei erfundenes MHD.

**FILL-007 (SOLL):** Barcode-/Scannerprüfung erkennt falschen Artikel, falsches Los oder falsche Etikettenversion am Arbeitsplatz. Ein angeschlossener Etikettendrucker ist nicht Voraussetzung für die fachliche Protokollierung.

**Rechenbeispiel Ist-Abfüllung:** Aus der 21,000-kg-Röstcharge entstehen 80 als 250 g gekennzeichnete Tüten. Angenommen, **alle** enthalten nach tatsächlicher, nachweisbarer Vollerfassung **252 g netto**: `80 × 0,252 kg = 20,160 kg` tatsächlicher Verbrauch. Es bleiben `21,000 − 20,160 = 0,840 kg` Röstkaffee. Die `80 × 0,250 = 20,000 kg` sind nur die **nominell ausgewiesene Packungsmenge**, nicht die korrekt zu buchende Ist-Kaffeemenge. Ein Stichprobenmittelwert allein ersetzt keine tatsächliche Verbrauchs- oder Gesamtverwiegung.

### 7.11 Zoll, Kaffeesteuer, Differenzabgleich und Sonderverwendungen

Die vorhandenen Regelungen TAX-001 bis TAX-010 bleiben bestehen und werden ergänzt. Entscheidend: Die Steuerlogik muss durch die **tatsächliche zugelassene Betriebsform und das vom Hauptzollamt akzeptierte Verfahren** gesteuert sein. § 3 Abs. 2 KaffeeStV nennt im Steuerlager das Aus-, Um-, Verpacken, Umfüllen, Mahlen und Mischen als **keine Herstellungshandlungen**; diese Verarbeitungsvorgänge sind im ERP dennoch als **lager- und ggf. steuerstatusrelevante Bewegungen** zu führen.

**TAX-011 (MUSS):** Drei getrennte, verknüpfbare Sichten: **(a)** physisches Röst-/Produktionsjournal, **(b)** Bestandsbewegungen nach Roh-/Röst-/Verpackungsartikel, Lager und Steuerstatus, **(c)** Steuerereignisregister. Dieselbe Menge darf wegen Röstung, Mischung, Mahlen und Verpackung **nicht mehrfach** als steuerpflichtige Herstellung zählen.

**TAX-012 (MUSS):** Periodenabgleich in kg und Stückzahlen: Anfangsbestand + Zugänge + Produktion − Entnahmen − Abgänge − dokumentierte Verluste/Korrekturen = Endbestand je Produkt, Lager, Los und (wo relevant) Steuerstatus. Differenzen zwischen physischem Bestand, Roh-/Röstbilanz und Steuerregister erscheinen als **Klärungsposten mit Belegketten**.

**TAX-013 (MUSS):** Proben, Mitarbeiterverbrauch, Verkostung, Spenden, Schwund, zerstörter/vernichteter Kaffee, Rücksendungen und Umlagerungen zwischen steuerlich unterschiedlichen Standorten besitzen eigene **Ereignistypen und Nachweisfelder**. Der steuerliche Status wird **nicht** allein wegen einer Auswahl „Probe“ oder „Vernichtung“ auf steuerfrei gesetzt. Fachfreigabe/ggf. HZA-Anzeige und Nachweise sind erforderlich, soweit rechtlich einschlägig.

**TAX-014 (MUSS):** Für das Röstjournal sind neben gewichtsbasierten Chargenangaben die **Freigabe-/Berichtigungsbelege**, optional Waagen-/Maschinenreferenzen und Export-/Versionskennung verfügbar. Korrekturen nach Periodenabschluss ändern nicht die archivierte Ursprungsdatei. Berichte besitzen maschinenlesbare Spaltenbezeichnungen, nachvollziehbare Summen und explizite Zeitzone/Zeitraumgrenzen.

**TAX-015 (MUSS):** Ein abschließbarer Monatsabgleich weist mindestens `Rohkaffee Einsatz`, `Röstkaffee Ausbringung`, `Einbrand`, `Produktion bereits versteuert/unter Steueraussetzung`, `steuerrelevante Entnahmen`, `Verpackung/Mischung ohne erneute Herstellung` sowie `Sonderfälle/Korrekturen` getrennt aus. Einstellungen und Steuerbeträge sind zeitlich versioniert. Dies ist eine **Prüfvorlage** und ersetzt nicht ohne Zulassung/Abstimmung das amtliche Lagerbuch oder die Steueranmeldung.

**TAX-016 (MUSS):** Die Steuerlager- und Hersteller-Konstellation wird **vor Aktivierung der steuerlichen Produktivbuchung** durch eine zuständige Person dokumentiert (Steuerlagererlaubnis/Status, HZA, zulässiges Aufzeichnungsverfahren, relevante Kontrollen). Bis dahin stehen **nur neutrale Röst- und Mengenjournale** zur Verfügung; steuerliche Simulation ist deutlich als Test ausgewiesen.

### 7.12 Lebensmittelsicherheit, Freigabe, Rückruf und Mindesthaltbarkeit

**QA-001 (MUSS):** Versionierbarer Prüfkatalog je Prozess/Artikel, mit Prüfgegenstand, Zeitpunkt, Sollwert/Entscheidungsregel, Ist-Wert/Ergebnis, dokumentierendem Mitarbeiter, ggf. Dokument und `bestanden / offen / nicht bestanden`. Unabgeschlossene Pflichttests blockieren die konfigurierten Folgeschritte. Die Prüfplanung folgt dem **betrieblichen HACCP-/Eigenkontrollkonzept**; eine Software erfindet keine Grenzwerte.

**QA-002 (MUSS):** Chargensperre wirkt **transitiv** auf alle bekannten nachgelagerten Lose, Mischungen, Packungen und noch lagernden Verkaufseinheiten. Eine Freigabe nach Sperre setzt einen separaten, begründeten und berechtigten Vorgang voraus; bereits abgegebene Waren werden in der Rückrufliste angezeigt.

**QA-003 (MUSS):** Rückruf-/Rücknahmebericht kann vom Rohlos und von einem konkreten Verkaufsartikel-/Verpackungslos aus gestartet werden. Ausgabe der betroffenen Lagerorte, physischen Mengen, Abgabebelege, Geschäftspartner und verfügbaren Kontaktdaten gemäß Rolle; protokollierte Erstellungszeit und Datenstand. Keine pauschale Einsicht in VAMIREO.doku.

**QA-004 (MUSS):** Prüfanhänge (z. B. Lieferantenanalysen, Laborergebnisse, Reinigungs-/Wartungsnachweise und amtliche Unterlagen) können datenschutzgerecht, dateitypgeprüft und revisionsbezogen hinterlegt werden. Fachlich gebotene Laborprüfung, etwa für Kontaminanten, muss als bestätigter Nachweis auswertbar sein; die Software führt **selbst keine Laboranalyse** aus.

**QA-005 (MUSS):** FEFO-/MHD-Auswahllogik und Lagerfreigabe: MHD und Losstatus sind auf Lagerplätzen und bei Produktionsentnahmen verfügbar. Gesperrte, nicht freigegebene oder abgelaufene Bestände dürfen nicht stillschweigend als frei verwendbar disponiert werden; fachlich definierte Ausnahmen sind auditierbar.

**QA-006 (SOLL):** Reinigungsplan, Maschinenwartung/Kalibrierung und dokumentierte Unterweisungen können mit Chargen und Aufträgen verknüpft werden. Nur wenn im betrieblichen HACCP-Konzept vorgeschrieben, werden diese Prüfungen zu blockierenden Freigabebedingungen.

### 7.13 Herkunft, Nachhaltigkeits- und EUDR-Nachweise

**EUDR-Hinweis (Rechtsstand: 16.11.2026):** Die EU-Kommission nennt als Anwendungsbeginn für mittlere/große Marktteilnehmer **30.12.2026**, für die meisten Kleinst- und Kleinunternehmen **30.06.2027**. Pflichten hängen von Unternehmensgröße, Einfuhr-/Inverkehrbringungsrolle, vorgelagerten Nachweisen und Produktkategorie ab. **Nicht annehmen**, dass die Lebenshilfe allein wegen der Größe der Rösterei als Kleinunternehmen gilt; maßgebliche Rechtsform, Konzern-/Unternehmensbezüge und die konkrete Marktbeteiligung sind zu prüfen. Für unmittelbar nachgelagerte Akteure können andere Pflichten gelten als für Erstinverkehrbringer.

**ORIGIN-001 (MUSS):** Rohkaffeelose können **herkunfts- und lieferkettenbezogene Daten und Nachweise** speichern: Ursprungsland, Lieferant/Importeur, relevante Belegnummern, ggf. EUDR-Referenz-/Erklärungsnummern, Produkt-/Warentarifbezug, Gültigkeit, Quelldokument und überprüfter Status. Geodaten werden nur erfasst, **falls sie für die konkrete Rolle und den tatsächlichen Sorgfaltspflichtenprozess erforderlich sind**.

**ORIGIN-002 (MUSS):** Herkunftsreferenzen werden über n:m-Losgenealogie an die nachgelagerten Röst-, Blend- und Verpackungslose weitergetragen. Fehlende/ungültige Pflichtnachweise führen abhängig von der **fachlich freigegebenen Unternehmensrolle** zu einer nachvollziehbaren Warnung oder Buchungs-/Freigabesperre, nicht zu automatisch behaupteter EUDR-Konformität.

**ORIGIN-003 (SOLL):** Recherchierbarer Herkunfts-/Belegexport je Röstcharge und Zeitraum sowie Ablage von Lieferantenzertifikaten und etwaigen Bio-/Fairtrade-Nachweisen; Verwendung solcher Siegel nur nach tatsächlicher Zertifizierungs-/Kennzeichnungsfreigabe.

### 7.14 Planung, Inventur und Kosten bei schwankender Röstausbeute

**PLAN-COFFEE-001 (MUSS):** Der Materialbedarfsplan berücksichtigt aus der Rezeptur/Anlage einen **versionierten Soll-Ausbeutefaktor**: `Rohbedarf_kg = gewünschte Röstmenge_kg / Soll-Ausbeute` (Ausbeute als Dezimalzahl größer 0 und höchstens 1), danach Aufteilung in zulässige Röstchargengrößen unter Beachtung vorhandener qualitätsfreigegebener Roh-/Röstbestände.

**PLAN-COFFEE-002 (MUSS):** Wiederbeschaffung berücksichtigt reservierte Rohkaffeemengen, offenen Wareneingang, Mindest-/Sicherheitsbestände und Lieferzeit. Ein gemeldeter **Ist-Einbrand** aktualisiert die tatsächlich entstandene Ware, darf den **Soll-Faktor** einer freigegebenen Rezeptur aber nur durch eine neue versionierte Freigabe ändern.

**INV-COFFEE-001 (MUSS):** Inventuren enthalten bei Rohkaffee, Röstkaffee und Zwischenprodukten die Aufschlüsselung **Artikel × Los × Lagerplatz × Status × ggf. Steuerstatus**. Gewichtsartikel werden mit Waage/Netto und Ist-Einheit gezählt, Verpackungsmaterial in Stück; sachlich erforderliche Vor-/Nachverwiegung und umgefüllte Teilpartien sind erkennbar.

**INV-COFFEE-002 (MUSS):** Eine Bestandskorrektur von geröstetem Kaffee wird als **Inventurdifferenz** und gegebenenfalls als **Steuerprüffall** erfasst; sie darf **nicht rückwirkend den Einbrand** einer bereits abgeschlossenen Röstcharge verändern. Nachträgliche Differenzen sind kein nachträglicher physischer Röstverlust.

**COST-COFFEE-001 (SOLL):** Analytische Ist-Kostenrechnung kann den Rohkaffeepreis über die Ist-Ausbeute auf geröstete kg verteilen und zusätzliche Verpackungs-/Energiekosten berücksichtigen. Das Ergebnis ist ausdrücklich **kalkulatorisch**, solange keine separat freigegebene Lagerbewertung/Fibu-Regel vorliegt.

**PLAN-Beispiel:** Für **42,000 kg** geplanten Röstkaffee bei **84 % Soll-Ausbeute** beträgt der rechnerische Rohbedarf **50,000 kg**. Bei maximal **25 kg** Rohbeladung sind **zwei Röstchargen à 25 kg** zu planen. Liegen nur **45 kg verfügbarer und freigegebener Rohkaffee** vor und keine gültigen offenen Zugänge, entsteht eine **Fehlmenge von 5 kg**. Eine tatsächlich geringere Ausbeute erzeugt keine erfundene Fertigmenge.

### 7.15 Ergänzendes Mindest-Datenmodell (v1.2)

| Entität | Zweck / Pflichtbeziehung |
|---|---|
| `RawCoffeeLotSpec` | Rohlos, Lieferant/Anlieferung, Herkunfts-/Zertifikatsangaben, Wägeverfahren, Wareneingangsstatus |
| `RoastWorkStep` / `WorkPlanVersion` | Röst-/Misch-/Mahl-/Abfüllschritte, Soll-Parameter, freigegebener Snapshot und tatsächliche Ausführung |
| `WeighingRecord` | Brutto, Tara, Netto, Einheit, Waage, Wägepunkt, Quelle, Zeit und Freigabe |
| `BlendBatchInput` / `GrindBatch` | n:m-Einsatzmengen, neuer Losbezug, Verluste und Abstammung |
| `FillingRun` / `FillWeightCheck` | Nenngewicht, tatsächliche Gesamtentnahme, Stichproben, Gut-/Ausschussstückzahlen, Prüfergebnis |
| `LabelTemplateVersion` / `LabelApproval` | Druckvorlage, Freigabe, Etikettenversion, zugehöriges Verpackungslos |
| `QualityCheck` / `LotHoldEvent` | Prüfkatalog, Messung, Sperre, Freigabe und übergreifende Rückrufrelevanz |
| `SupplyChainEvidence` | Herkunfts-/EUDR-/Zertifizierungsreferenzen und versionsbezogene Belege |
| `CoffeeMassReconciliation` | Chargen-/Periodenbilanz, Status, Differenzen, Korrektur-/Freigabebelege |

**DATA-COFFEE-004 (MUSS):** Persistenz in `NUMERIC/DECIMAL` mit konfigurierter Präzision und expliziten Einheitencodes. Gut-/Ausschuss-/Nacharbeitsmengen sowie Massen-/Stückbuchungen werden in **einer atomaren Transaktion oder eindeutig verknüpften, transaktional geschützten Beleggruppe** verarbeitet. Gegenbuchungen korrigieren nur den zulässigen Belegpfad und erzeugen keinen doppelten Verbrauch/Steuerfall.

**DATA-COFFEE-005 (MUSS):** Jede fachliche Doppelbuchungsgefahr erhält stabile Idempotenzschlüssel/Unique Constraints (Röstung, Mischung, Mahlung, Abfüllung, Traybildung, Chargenfreigabe, Steuerereignis, Versand, Inventur). Historische Genealogie bleibt bei Storno/Retoure/Teilmenge rekonstruierbar.

**DATA-COFFEE-006 (MUSS):** Für Lager-/Steuer-/Qualitätsberichte ist der **fachliche Stichtag** inklusive Zeitzone zu speichern. Jeder abgeschlossene Export enthält Datenstand, Prüfsumme/Versionskennung oder fachlich äquivalente Integritätsmetadaten; eine Neuberechnung darf keine ältere, freigegebene Auswertung überschreiben.


## 8. Lageraufträge zur Vorfertigung

Ein **Lagerauftrag** ist ein interner Auftrag, Material oder Halbfertig-/Fertigartikel **für künftigen Lagerbedarf** herzustellen. Er ist von einem **Kundenauftrag** und von einer **Umlagerung** zu unterscheiden.

**VOR-001 (MUSS):** Interner Vorfertigungs-/Lagerauftrag mit Zielartikel, Sollmenge, Ziellager, gewünschten Termin, Veranlasser und Status erstellen; **kein externer Kundenauftrag erforderlich**.

**VOR-002 (MUSS):** Ein Lagerauftrag kann einen oder mehrere verknüpfte Produktionsaufträge erzeugen bzw. referenzieren. Die Mengenbeziehung und Teilfertigmeldungen bleiben nachvollziehbar.

**VOR-003 (MUSS):** Ein Bestell-/Produktionsvorschlag kann aus einer Unterschreitung des Zielbestands eines selbstgefertigten Artikels einen **Vorfertigungsvorschlag** auslösen. **Einkaufsartikel -> Beschaffungsvorschlag**, **Eigenfertigungsartikel -> Fertigungs-/Lagerauftragsvorschlag**; keine Vermischung.

**VOR-004 (MUSS):** Bereits vorhandene, reservierte und im Zulauf bzw. in laufender Produktion befindliche Mengen werden berücksichtigt, damit keine Mehrfachvorfertigung ausgelöst wird.

**VOR-005 (MUSS):** Teilfertigmeldungen erhöhen den Bestand erst nach Buchung; Lagerauftrag wechselt nach vollständiger Zielmengenerfüllung in `Erledigt`.

**VOR-006 (SOLL):** Bündelung mehrerer Lageraufträge, Priorisierung, Übersicht über offenen Vorfertigungsbedarf und automatische Vorschläge zum nächsten Planungslauf.

**VOR-007 (MUSS, ergänzt 27.11.2026, offene Frage Nr. 54):** Unterschreitet ein Eigenfertigungsartikel seinen Mindestbestand oder fehlt Bestand für einen bestätigten Kundenauftrag, wird seine Stückliste **mehrstufig aufgelöst**: Halbfertigteile erzeugen weitere Fertigungsvorschläge, **Einkaufsteile erzeugen Bestellvorschläge** – jeweils nur für die Fehlmenge nach Abzug von Bestand, Reservierungen, offenen Bestellungen und laufender Fertigung (VOR-004, EK-003). Die Herkunft eines Vorschlags (welcher Fertigartikel bzw. Auftrag) ist im Vorschlag sichtbar. Ein Einkaufsteil ohne eigenen Mindestbestand erhält Vorschläge allein aus dieser Auflösung.

## 9. Einkauf, Lieferanten und Bestellvorschläge

**EK-001 (MUSS):** Lieferanten sind über den gemeinsamen Geschäftspartnerstamm verwaltbar. Je Einkaufsartikel können ein oder mehrere Lieferanten mit Lieferantenartikelnummer, Preis (mit Gültigkeit), Lieferzeit, Mindestbestellmenge und Verpackungseinheit geführt werden.

**EK-002 (MUSS):** Pro Einkaufsartikel und relevantem Lager: `Meldebestand/Minimum`, `Zielbestand`, `Bestelllosgröße`, `Mindestbestellmenge`, `Lieferzeit`, ggf. Sicherheitsbestand. Standardwerte dürfen mit Begründung durch Lagerwerte überschrieben werden.

**EK-003 (MUSS):** Ein Dispositionslauf berechnet **pro Artikel und Lager** einen prognostizierten freien Bestand: `physisch verwendbar – reserviert – bestätigter offener Bedarf + bestätigte offene Zugänge`, wobei Zugänge nur **einmal** gezählt und gesperrte Bestände ausgeschlossen werden. Die genaue Semantik der Bedarfshorizonte ist im System konfiguriert und sichtbar.

**EK-004 (MUSS):** Liegt der prognostizierte Bestand **unter dem Meldebestand**, wird ein Bestellvorschlag erzeugt. Vorschlagsmenge entspricht grundsätzlich `Zielbestand – prognostizierter Bestand`, mindestens null, gerundet nach Mindestbestellmenge/Verpackungseinheit; der Rechenweg wird angezeigt.

**EK-005 (MUSS):** Wiederholte Planläufe dürfen **keine doppelten offenen Vorschläge** für denselben Bedarf anlegen. Bestehende Vorschläge/Bestellungen sind einzubeziehen, Änderungen sind nachvollziehbar.

**EK-006 (MUSS):** Bestellvorschläge zeigen Artikel, Artikelnummer, Lager, Istbestand, reserviert, Zulauf, Fehlmenge, vorgeschlagene Menge, Lieferant, geschätzte Lieferzeit und Grund. Sie sind filterbar nach Standort, Dringlichkeit und Lieferant.

**EK-007 (MUSS):** Status mindestens `Offen -> Zurückgestellt/Genehmigt -> In Bestellung überführt/Verworfen`. Es erfolgt **keine automatische Übermittlung** an Lieferanten ohne ausdrückliche Benutzeraktion.

**EK-008 (MUSS):** Aus einem freigegebenen Vorschlag kann eine einfache Bestellung mit Bestellnummer, Lieferant, Positionen, Mengen und Status erzeugt werden. Wareneingänge können vollständig oder teilweise zu einer Bestellung verbucht werden. Nicht bestellte Zugänge sind mit Beleg/Begründung möglich.

**EK-009 (MUSS):** Teilwareneingänge aktualisieren den Bestand und die offene Bestellmenge; Doppelverbuchung derselben Lieferung verhindern. Stornos erfolgen über Gegenbuchung.

**EK-010 (SOLL):** Bestellübersicht und PDF-Bestellformular, Lieferantenvergleich, Preisverlauf, Export von Vorschlägen, Warnung bei überfälligen Lieferungen.

### 9.1 Rechenbeispiel Bestellvorschlag

Einkaufsartikel `ETIKETT-01` im Lager A: **12 Stück Istbestand**, **5 Stück reserviert**, **8 Stück bestätigter offener Wareneingang**, kein weiterer offener Bedarf, **Meldebestand 20**, **Zielbestand 50**, Verpackungseinheit **10**.

Prognostizierter Bestand = 12 − 5 + 8 = **15**. Da 15 < 20, entsteht ein Vorschlag über 50 − 15 = 35 Stück, auf Verpackungseinheit 10 aufgerundet = **40 Stück**. Ein erneuter Planungslauf darf den bestehenden offenen Vorschlag nicht duplizieren.

## 10. Vollinventur, Teilinventur und Differenzbuchungen

**INV-001 (MUSS):** Inventuren lassen sich für **alle Standorte, alle Lager und alle relevanten Lagerplätze und Artikel** starten. Eine Vollinventur umfasst nach festgelegter Zählpolitik auch aktive, derzeit mit Nullbestand geführte Artikel-/Lagerplatzkombinationen, soweit sie zählpflichtig sind.

**INV-002 (MUSS):** Inventurkopf: Nummer, Stichtag, Art (Voll-/Teilinventur), Bereich, Verantwortlicher, Status, Erstellungszeit und Zählregeln. Zähllisten enthalten Artikelnummer, Bezeichnung, Einheit, Lagerplatz, systemseitigen Snapshot und erfasste Zählmenge.

**INV-003 (MUSS):** Eine Inventur durchläuft mindestens `Vorbereitet -> Zählung läuft -> Zur Prüfung -> Freigegeben -> Gebucht -> Abgeschlossen`; zusätzlich `Abgebrochen`, sofern noch nicht gebucht. Mengen dürfen während der Zählung als Entwürfe gespeichert werden.

**INV-004 (MUSS):** Für das MVP gilt die **sichere Sperrstrategie**: für den betroffenen Inventurbereich werden produktive Lagerbewegungen während des Zählfensters gesperrt; Startbestand wird als Snapshot festgehalten. Ein späterer Modus mit laufender Inventur ist nur mit ausdrücklich implementierter Stichtags-/Bewegungsnachrechnung zulässig.

**INV-005 (MUSS):** Zähler können Einträge per Desktop, Tablet oder Smartphone erfassen. Die Inventur kann mehreren zugewiesenen Personen aufgeteilt werden; parallele Eingaben in dieselbe Position dürfen nicht kommentarlos überschrieben werden.

**INV-006 (MUSS):** Differenz = `gezählt – Snapshot-Bestand`; Abweichungen werden je Artikel/Lagerplatz ausgewiesen, gegebenenfalls mit Kommentarpflicht, Zählnachprüfung und Freigabegrenze.

**INV-007 (MUSS):** Nach Freigabe erzeugt **nur die Inventurbuchung** die entsprechenden Lagerkorrekturen. Zähleingaben allein verändern Bestände nie. Der Vorgang ist atomar, einmalig und revisionsfähig; keine doppelte Buchung beim Wiederholen der Anfrage.

**INV-008 (MUSS):** Nach der Buchung enthält der Inventurbericht Snapshot, Zählmenge, Differenz, Korrekturbuchung, Benutzer, Zeit und Freigaben; PDF/CSV-Export ist mit ERP-Exportrecht möglich.

**INV-009 (MUSS):** Inventurabschluss hebt die Bewegungsblockade kontrolliert auf und verhindert nachträgliche Änderungen an freigegebenen/buchten Zähllisten. Fehler werden durch gesondert dokumentierte Korrekturverfahren behoben.

**INV-010 (SOLL):** Nachzählung ab bestimmter Differenz, Blindzählung ohne angezeigten Systembestand, Barcode-Zählung, Zyklus-/permanente Inventur und werthaltiger Inventurreport mit separat genehmigter Bewertungslogik.

### 10.1 Beispiel Inventurdifferenz

Artikel `BEUTEL-250`, Lagerplatz `A-01`: System-Snapshot **100 Stück**, gezählt **96 Stück**. Die Zählung erzeugt zunächst **keine Buchung**; die freigegebene Inventur erzeugt genau **eine Bewegung −4 Stück**. Zwei wiederholte Klicks auf „Inventur buchen“ dürfen nur eine Korrektur ergeben.

## 11. Bedienoberfläche und Auswertungen

**UI-ERP-001 (MUSS):** Responsives Design im bestehenden VAMIREO-Stil; Grundfarbe #0069B4, gemeinsame Navigation, deutsche Beschriftungen, mobile Lager-/Produktionsseiten.

**UI-ERP-002 (MUSS):** Start-Dashboard mit Karten für niedrige Bestände, offene Bestellvorschläge, aktuelle Produktions-/Lageraufträge, offene Wareneingänge und laufende Inventuren; nur berechtigte Bereiche anzeigen.

**UI-ERP-003 (MUSS):** Kernnavigation: `Artikel`, `Lager & Bestände`, `Lagerbewegungen`, `Stücklisten`, `Produktion`, `Vorfertigung`, `Einkauf`, `Inventur`, `Auswertungen`, `ERP-Einstellungen` (rechteabhängig).

**UI-ERP-004 (MUSS):** Artikelübersicht mit Suche/Filtern (Artikelnummer, Bezeichnung, Typ, Gruppe, EAN), Detailseite mit Beständen nach Lager, Bewegungsverlauf, Lieferanten, Stücklisten und offenen Vorgängen.

**UI-ERP-005 (MUSS):** Jede Buchungsmaske zeigt vor endgültiger Ausführung eine eindeutige Zusammenfassung (Artikel, Menge, Einheit, Lager, Auftrag), Validierungsfehler und eine klare Erfolgsmeldung mit Belegnummer.

**UI-ERP-006 (MUSS):** Listen mit sicheren Filtern, Pagination und serverseitiger Berechtigungsfilterung; PDF/CSV-Export entsprechend Rechteumfang, Schutz gegen CSV-Formelinjektion.

**UI-ERP-007 (SOLL):** Scan-/Etikettenmodus (USB-Scanner als Tastatureingabe und Kamera sofern freigegeben), druckbare Lager- und Produktionsbelege.

### 11.1 Mindestberichte

- Artikelstamm und Lagerbestandsliste (Artikel, Lager, Lagerplatz, Ist/reserviert/verfügbar).
- Lagerbewegungsjournal mit Filter nach Zeitraum, Bewegungstyp, Benutzer und Beleg.
- Materialbedarfs-/Fehlteileliste je Produktionsauftrag.
- Offene und erledigte Produktions-/Vorfertigungsaufträge; Soll-Ist-Mengen.
- Bestellvorschlagsliste und offene Bestellungen/Wareneingänge.
- Inventurliste, Zählprotokoll, Differenzenliste und Freigabe-/Buchungsprotokoll.

## 12. Datenmodell – fachliches Mindestmodell

**Wichtig:** Die folgenden Tabellenbezeichnungen sind **logische Entitäten**, keine Anweisung, vorhandene Tabellen umzubenennen. Die tatsächlich vorhandene Datenbank/ORM-Struktur muss Claude Code vorher untersuchen.

| Entität | Kerndaten und Beziehungen |
|---|---|
| `User`, `Role`, `Permission`, `OrgUnit` | Bereits vorhandene VAMIREO-Identitäten/Strukturen referenzieren |
| `BusinessPartner` | Geschäftspartner-Typ, ID, Name, Adressen/Kontakte, Status |
| `ClientPartnerLink` | Optionaler, kontrollierter Bezug zu Doku-Klient; ohne Doku-Fachinhalte |
| `SupplierProfile`, `SupplierItem` | Lieferanteneigenschaften, Artikelbezug, Konditionen |
| `Item`, `ItemGroup`, `Unit`, `ItemUnitConversion` | Artikelstamm, Einheiten, Umrechnung, Version/Status |
| `Site`, `Warehouse`, `Bin` | Standort, Lager, Lagerplatz, Lagerart, Berechtigungsumfang |
| `StockMovement`, `StockMovementLine` | Unveränderliche gebuchte Bewegungen, Quelle/Ziel, Mengen, Beleg |
| `StockBalance`, `StockReservation` | Transaktional konsistenter Bestand, Reservierungen, Auftragsbezug |
| `Bom`, `BomVersion`, `BomLine` | Freigabestatus, Gültigkeit, Komponenten, Mengen, Alternativen später |
| `ProductionOrder`, `ProductionMaterial`, `ProductionReport` | Sollmenge, BOM-Snapshot, Verbrauch, Fertigmeldungen |
| `PreproductionOrder` | Interner Lagerauftrag, Sollmenge, Zielort, Produktionsbezüge |
| `CoffeeRoastBatch`, `PackagingBatch` | Rösterei: Ist-Gewichte, Einbrand, Losverfolgung, Abfüll- und Trayeinheiten |
| `CoffeeTaxEvent`, `TaxRegime` | Fachlich bestätigter Steuerstatus und steuerrelevante Ereignisse mit Referenzbeleg |
| `ReorderPolicy`, `ProcurementSuggestion` | Mindest-/Zielbestand, Planlauf, Status, Rechenweg |
| `PurchaseOrder`, `PurchaseOrderLine`, `GoodsReceipt` | Einfache Bestellung, Teillieferungen, Buchungsreferenz |
| `InventorySession`, `InventoryLine`, `InventoryCount`, `InventoryPosting` | Stichtag, Snapshot, Zählungen, Differenzen, Buchungsbezug |
| `AuditEvent`, `IdempotencyRequest` | Benutzer/Änderung/Grund, sicherer Retry-Schutz |

**DB-ERP-001 (MUSS):** UUID für technische Primärschlüssel, separate unveränderliche fachliche Belegnummern. Artikel-, Kunden-/Lieferanten- und Lagerplatzkennungen sind Strings, nicht Integer.

**DB-ERP-002 (MUSS):** PostgreSQL bzw. das **tatsächlich bestehende** Datenbanksystem, falls eine Abweichung vorliegt. Schemaänderungen stets über reversible/geprüfte Migrationen, niemals durch `DROP` vorhandener produktiver Fachdatentabellen.

**DB-ERP-003 (MUSS):** Mengen mit `DECIMAL/NUMERIC` und expliziter Genauigkeit; Preise/Werte separat als Dezimalzahl mit Währung. UTC-Zeitstempel plus Geschäfts-/Inventurstichtag und Europe/Berlin-Anzeige.

**DB-ERP-004 (MUSS):** Eindeutige Idempotenzschlüssel, Indizes auf Artikel/Lager/Status/Beleg, referenzielle Integrität, Versionierung bei paralleler Bearbeitung. Gebuchte Belege und deren Audit-Trail bleiben nachvollziehbar.

**DB-ERP-005 (MUSS):** Bestandsjournal ist führend; `StockBalance` ist nur ein transaktional abgeleiteter/verifizierbarer Saldo. Automatischer Konsistenzcheck Journal <-> Salden (mindestens administrativ anstoßbar).

## 13. Schnittstellen und technische Architektur

**API-001 (MUSS):** Die vorhandene Frontend-/Backend-Architektur, Auth-Middleware, API-Konventionen und Migrationswerkzeuge haben Vorrang. Ein neuer Stack ist **nicht** zu erfinden, ohne Ist-Analyse und dokumentierte Freigabe. Die frühere VAMIREO-Planung sah React/TypeScript, FastAPI und PostgreSQL vor; der tatsächliche Codebestand ist maßgeblich.

**API-002 (MUSS):** Versionierte, dokumentierte ERP-API für Artikel, Lager, Buchungen, Stücklisten, Produktion, Einkauf und Inventur. Einheitliche Fehlerobjekte, Rechteprüfung, Pagination und OpenAPI/gleichwertige Dokumentation.

**API-003 (MUSS):** Konsistente fachliche Transaktionen für sämtliche Mengenbewegungen (auch über mehrere Lagerplätze). Retries über Idempotenzschlüssel, Duplikate serverseitig abweisen.

**API-004 (MUSS):** Externe Integrationen (z. B. bestehendes Micos/ERP oder später Finanzbuchhaltung) werden über dokumentierte Adapter/Schnittstellen isoliert. Ein Import muss Dry-Run, Mapping, Konfliktbericht und definierte Feldführerschaft besitzen.

**API-005 (MUSS):** Der Docker-Betrieb auf eigener Linux-/Proxmox-Infrastruktur wird beibehalten; vorhandene Compose-Konfiguration, Reverse Proxy, Volumes, Secrets, Healthchecks und Backup-Konzept werden ergänzt statt ersetzt. Kein Zwang zu Cloud-Diensten.

**API-006 (MUSS):** Bei Erweiterung gemeinsame Authentifizierung und Audit nutzen; ERP-spezifische DB-Migrationen dürfen bestehende Doku-Migrationen nicht beeinträchtigen. Für jedes Release ist ein getesteter Rollback-/Restore-Weg dokumentiert.

**API-007 (SOLL):** Ereignisse nach gebuchten Bestands-/Auftragsänderungen für spätere Module über einen internen Event-/Outbox-Mechanismus; **keine** ungeprüften direkten Cross-Modul-Datenbankzugriffe.

### 13.1 Architekturprinzip (logisch)

```text
                    VAMIREO-Plattform
      ┌────────────────────────────────────┐
      │ Benutzer / LDAP / Rollen / Org.   │
      │ Navigation / gemeinsamer Audit    │
      │ freigegebene Geschäftspartner-IDs │
      └─────────────────┬──────────────────┘
                        │
              ┌─────────┴─────────┐
              │                   │
         VAMIREO.doku         VAMIREO.erp
         Betreuungsdaten      Artikel/Lager
         Fachliche Rechte     BOM/Produktion
         sensible Inhalte     Einkauf/Inventur
              │                   │
              └─────────┬─────────┘
                        │
           bestehende Docker-Infrastruktur
```

> Die Grafik stellt eine **logische Trennung** dar, keine verbindliche Anzahl von Containern oder Datenbanken.

## 14. Sicherheit, Qualität und Betrieb

**SEC-ERP-001 (MUSS):** Serverseitige objektbezogene Zugriffskontrolle für alle Listen, Summen, IDs, Buchungen, Berichte und Exporte; kein Umgehen durch manipulierte Lager-IDs oder Fremdbelege.

**SEC-ERP-002 (MUSS):** Schutz gegen SQL-Injection, XSS, CSRF, Rechteausweitung, unautorisierte Exporte und Race Conditions. Kritische Bestandsbuchungen benötigen gezielte Negative-/Parallelitätstests.

**SEC-ERP-003 (MUSS):** Audit für alle Freigaben, Belegstatusänderungen, Bestandskorrekturen und Inventurabschluss. Keine Klartext-Passwörter, Tokens oder Doku-Fachinhalte in Logs. Datenminimierung bei gemeinsamen Geschäftspartnerdaten.

**OPS-001 (MUSS):** Persistente Docker-Volumes, nur intern erreichbare DB, verschlüsselte Übertragung, Secret-Management, Healthchecks, versionierte Images und reproducible Deployment.

**OPS-002 (MUSS):** Konsistente Sicherung aller benötigten Datenbanken, ERP-/Doku-Anhänge, Konfigurationen und Schlüssel; mindestens ein erfolgreicher Wiederherstellungstest vor Go-live. Backup/Restore bestehender Doku-Daten muss unverändert möglich bleiben.

**OPS-003 (MUSS):** Tests mindestens: Unit-Tests (Berechnung), Integrationstests (DB und Rechte), Transaktionstests (parallele Buchungen), End-to-End-Tests (Mitarbeiterabläufe), Regressionstests gegen VAMIREO.doku.

**OPS-004 (MUSS):** Bedienungsanleitung, Administratorhandbuch, Rollenmatrix, API-Dokumentation, Datenmodell und Wiederherstellungsanleitung auf Deutsch. Demo- und Testdaten ausschließlich synthetisch.

**OPS-005 (SOLL):** Überwachung von Fehlern, langen Dispositionsläufen und fehlgeschlagenen Buchungen ohne Geheimnis- oder personenbezogene Inhaltsprotokollierung.

### 14.1 Rechtliche und organisatorische Prüfpunkte

Für die handelsrechtliche Inventarisierung können je nach betrieblicher Einordnung insbesondere **§§ 240 und 241 HGB** relevant sein. Sofern Daten als steuerlich relevante Aufzeichnungen genutzt werden, sind zusätzlich die **GoBD in jeweils geltender Fassung** und eine dokumentierte Verfahrensbeschreibung zu prüfen. Für personenbezogene Stammdaten gilt insbesondere der Grundsatz der **Zweckbindung und Datenminimierung** aus Art. 5 DSGVO. Die tatsächliche fachliche und rechtliche Anwendbarkeit sowie Bewertungs- und Aufbewahrungsregeln sind durch die zuständigen Stellen freizugeben – **nicht durch Claude Code festzulegen**.

**Ergänzende aktuelle Fachquellen (v1.2):** [§ 3 KaffeeStV – steuerlagerbezogene Verarbeitungen](https://www.gesetze-im-internet.de/kaffeestv_2010/__3.html) · [EU-Kommission zur EUDR und Fristen](https://environment.ec.europa.eu/topics/forests/deforestation/eu-deforestation-regulation-eudr_en) · [Art. 5 VO (EG) 852/2004 – HACCP](https://eur-lex.europa.eu/eli/reg/2004/852/oj) · [VO (EU) 1169/2011 – Verbraucherinformation](https://eur-lex.europa.eu/eli/reg/2011/1169/oj) · [Fertigpackungsverordnung](https://www.gesetze-im-internet.de/fpackv/BJNR250410020.html) · [VO (EU) 2023/915 – Kontaminantenhöchstgehalte](https://eur-lex.europa.eu/eli/reg/2023/915/oj).

**Weitere Quellen für die Rösterei:** [§ 11 KaffeeStG](https://www.gesetze-im-internet.de/kaffeestg_2009/__11.html) · [§ 2 KaffeeStG](https://www.gesetze-im-internet.de/kaffeestg_2009/__2.html) · [§ 9 KaffeeStV](https://www.gesetze-im-internet.de/kaffeestv_2010/__9.html) · [§ 20a KaffeeStV](https://www.gesetze-im-internet.de/kaffeestv_2010/__20a.html) · [§ 20 KaffeeStV](https://www.gesetze-im-internet.de/kaffeestv_2010/__20.html) · [Art. 18 VO (EG) 178/2002](https://eur-lex.europa.eu/eli/reg/2002/178/oj) · [Los-Kennzeichnungs-Verordnung](https://www.gesetze-im-internet.de/lkv/__1.html).

**Quellen:** [§ 240 HGB](https://www.gesetze-im-internet.de/hgb/__240.html) · [§ 241 HGB](https://www.gesetze-im-internet.de/hgb/__241.html) · [BMF: GoBD-Anpassung 14.07.2025](https://www.bundesfinanzministerium.de/Content/DE/Downloads/BMF_Schreiben/Weitere_Steuerthemen/Abgabenordnung/2025-07-14-GoBD-2-aenderung.html) · [DSGVO](https://eur-lex.europa.eu/eli/reg/2016/679/oj)

## 15. Verbindliche Abnahmetests

| ID | Testfall | Erwartetes Ergebnis |
|---|---|---|
| **AT-01** | Bisheriger VAMIREO.doku-Benutzer meldet sich an und erhält ERP-Recht. | Gleiche Identität; Doku-Rechte unverändert; ERP erscheint nur bei Zuweisung. |
| **AT-02** | ERP-Lagermitarbeiter ruft Doku-Klientenakte über API auf. | Kein Zugriff; ERP-Rolle erzeugt keine Doku-Berechtigung. |
| **AT-03** | Artikel `000123`, EAN mit führenden Nullen importieren. | Kennungen bleiben exakt erhalten; kein Duplikat beim Wiederholungsimport. |
| **AT-04** | 100 kg +20 kg −15 kg, anschließend 10 kg von Lager A nach B. | A = 95 kg, B = 10 kg, Summe = 105 kg, vollständiger Belegpfad. |
| **AT-05** | Zwei Mitarbeiter entnehmen gleichzeitig je 8 Stück bei nur 10 Stück Bestand. | Maximal eine erfolgreiche Entnahme; keine negative Menge. |
| **AT-06** | Doppelklick/retry einer Wareneingangsbuchung mit identischem Schlüssel. | Bestandszugang nur einmal. |
| **AT-07** | BOM A->B->C->Rohmaterial, Auftrag Menge 10. | Korrekte dreistufige Explosion und Bedarfsanzeige. |
| **AT-08** | BOM A->B->A. | Freigabe mit nachvollziehbarer Validierungsfehlermeldung blockiert. |
| **AT-09** | Freigegebene BOM nach Erstellung eines Auftrags ändern. | Laufender Auftrag behält seine ursprüngliche BOM-Snapshot-Version. |
| **AT-10** | Vorfertigung 20 Halbfertigteile, 8 frei lagernd. | Nur 12 Stück zusätzlicher Produktionsbedarf; keine Doppelverrechnung. |
| **AT-11** | Produktionsauftrag: 10 geplant, 4 teilfertig, später 6. | Fertigwarenzugang in Summe genau 10; Materialverbrauch korrekt verknüpft. |
| **AT-12** | Einkaufsartikel 12 Ist, 5 reserviert, 8 offen, Min 20, Ziel 50, VE 10. | Vorschlag 40 Stück mit sichtbarer Berechnung; kein Duplikat beim erneuten Lauf. |
| **AT-13** | Zwei Teillieferungen zu 100 Stück: 30 und 70. | Bestand +100; offene Menge 0; identischer Lieferschein nicht doppelt. |
| **AT-14** | Vollinventur über zwei Lager inkl. Nullbestandsartikeln. | Vollständiger Zählumfang, eindeutige Zähllisten pro Lagerplatz. |
| **AT-15** | Inventur Bestand 100, gezählt 96. | Vor Freigabe keine Änderung; danach genau −4 als belegte Differenz. |
| **AT-16** | Bewegung während gesperrtem Zählfenster. | Buchung wird abgewiesen oder gemäß ausdrücklich autorisiertem Verfahren behandelt. |
| **AT-17** | Inventurabschlusspost wird zweimal gesendet. | Keine doppelte Inventurbuchung. |
| **AT-18** | Benutzer greift auf fremdes Lager oder fremden ERP-Export zu. | Serverseitige Sperre; keine Bestände oder Metadaten offengelegt. |
| **AT-19** | ERP-Migration und Deployment, danach Doku-Regressionstest. | Bestehende Doku-Daten, Auth, Gruppen, Dokumente und APIs funktionieren. |
| **AT-20** | Wiederherstellung auf leerem Testsystem. | ERP-Bestände stimmen mit Journal überein; Doku bleibt vollständig zugänglich. |
| **AT-21** | Inventurprüfung und Buchung durch unberechtigte Rolle. | 403/404; auditierter Versuch, keine Bestandänderung. |
| **AT-22** | Material ist reserviert, aber nicht physisch entnommen. | Physischer Bestand gleich, freier Bestand reduziert; Verbrauch erst nach Entnahme. |


### 15.1 Zusätzliche Abnahmetests für die Rösterei

| ID | Testfall | Erwartetes Ergebnis |
|---|---|---|
| **AT-R01** | 25,000 kg Rohkaffee-Charge -> 21,000 kg gerösteter Kaffee. | Verbrauch 25,000 kg, Zugang 21,000 kg, Einbrand 4,000 kg / 16 %, Ausbeute 84 %. Kein lagerfähiger 4-kg-Rest. |
| **AT-R02** | Dieselbe Röstfertigmeldung zweimal absenden. | Ein Rohverbrauch, ein Röstzugang und maximal ein zulässiges Steuerereignis. |
| **AT-R03** | Ziel 21 kg, Soll-Ausbeute 84 %, tatsächliche Ausbringung 20,5 kg. | Röstzugang 20,5 kg; die Sollmenge überschreibt niemals das gewogene Ergebnis. |
| **AT-R04** | Röstung aus zwei Rohkaffee-Losen à 10 und 15 kg. | Rückverfolgung beider Lose und Mengen bis zur Röstcharge und ihren Verkaufseinheiten. |
| **AT-R05** | Röstcharge 21 kg -> 80 Tüten à 250 g. | −20 kg Kaffee, −80 Beutel, −80 Etiketten, +80 Tüten; 1 kg Röstkaffee bleibt frei, sofern nicht gesperrt. |
| **AT-R06** | 80 Tüten -> 8 Trays à 10 Stück. | −80 Tüten, −8 Tray-Verpackungen und +8 fertige Trays ohne erneuten Kaffeeverbrauch. |
| **AT-R07** | Mehrere Röstchargen werden zu einem Verpackungslos gemischt. | Mengenanteile jeder ursprünglichen Charge rückwärts und vorwärts abrufbar. |
| **AT-R08** | Rohkaffeelos für Qualitätsproblem sperren. | Alle abhängigen Chargen/Lose sind recherchierbar; betroffene Bestände/Abgaben müssen gemäß Freigaberegel gesperrt werden können. |
| **AT-R09** | Herstellung außerhalb Steuerlager: 21 kg steuerpflichtiger Röstkaffee. | Steuerbasis 21 kg, rechnerisch 45,99 € bei 2,19 €/kg; keine zweite Steuerbasis bei Verpackung. Nur bei freigegebenem Steuerregime. |
| **AT-R10** | Röstung im zugelassenen Steuerlager und später freigegebene Entnahme. | Röstung erzeugt keine pauschale Steuerentstehung; die relevante Entnahme wird einmalig im Steuerregister geführt. |
| **AT-R11** | Export Röstjournal für Monat mit zwei Röstungen. | Einzelchargen, 25/21/4-Beziehung, Summen nach Zeitraum/Standort/Artikel und Belegverweise vollständig. |
| **AT-R12** | Steuerperiode abschließen und nachträglich Röstcharge korrigieren. | Keine stille Veränderung der alten Aufzeichnungen; berichtigender Beleg mit Prüfhinweis. |
| **AT-R13** | Verpackungslose an Geschäftspartner ausgeben. | Rückverfolgbarkeit von Abgabebeleg zum Rohkaffeelos und vom Rohkaffeelos zu allen Abgaben. |
| **AT-R14** | ERP-Benutzer ohne Kaffeesteuerrecht ruft Zoll-Export-API auf. | Zugriff gesperrt, keine Steuer-/Personen-/Betriebsdaten im Antwortinhalt. |



### 15.2 Neue Abnahmetests für die Röstereipraxis (v1.2)

| ID | Testfall | Erwartetes Ergebnis |
|---|---|---|
| **AT-R15** | Rohkaffee 25 kg empfangen, aber Prüfstatus offen. | Bestand sichtbar als Prüfbestand, nicht als frei verwendbares Röstmaterial. |
| **AT-R16** | Drei Sackgewichte inklusive Tara erfassen. | Nur das dokumentierte Nettogewicht wird auf Rohkaffeelose gebucht; Herleitung und Methode sichtbar. |
| **AT-R17** | 50 kg Auftrag, Rösterkapazität 25 kg. | Auftrag wird in mindestens zwei eindeutig nummerierte Röstchargen geteilt. |
| **AT-R18** | Röstung 25 kg → 21 kg; Wägepunkt nach Kühlung. | Ein Rohverbrauch, genau ein freigegebener Röstzugang, 4 kg Einbrand; ein erneuter Wägeeintrag führt nicht zu zweitem Zugang. |
| **AT-R19** | Soll-Ausbeute 84 %, Ist-Ausbeute außerhalb freigegebener Warnschwelle. | Warn-/Prüfstatus; ohne Freigabe kein ungesperrter Abschluss. |
| **AT-R20** | Rohkaffee aus Los A 10 kg + Los B 15 kg vor Rösten mischen. | Pre-Roast-Abstammung beider Rohlose und Mengen am Röstlos nachvollziehbar. |
| **AT-R21** | Post-Roast-Blend aus 6 kg Röstlos X und 4 kg Röstlos Y. | −6/−4 kg, Zugang neuer Blend mit dokumentierter Ausbringung, n:m-Genealogie, kein zusätzlicher pauschaler Herstellungs-Steuerfall. |
| **AT-R22** | 5 kg Röstkaffee mahlen; 4,97 kg Mahlgut, 0,03 kg Staubverlust. | Beleg zeigt −5 kg Einsatz, +4,97 kg neues Los und 0,03 kg Verlust ohne erneuten Röststeuerfall. |
| **AT-R23** | 80 Tüten mit 250 g Nenngewicht und tatsächlichem, vollständig belegtem Netto von je 252 g. | Kaffeeentnahme 20,160 kg, Rest aus 21 kg = 0,840 kg; nicht 1,000 kg. |
| **AT-R24** | Abfüllung mit nur 10 Stichprobenwerten, aber ohne Gesamtentnahme. | Die Software erfindet keinen tatsächlichen Gesamtverbrauch aus dem Stichprobenmittel; Abschluss erfordert verwertbaren Bilanznachweis. |
| **AT-R25** | Abfüllung 100 Beutel, davon 3 Ausschuss und 2 Nacharbeit. | Separate Bestands-/Materialbuchungen und 95 Gutstücke; vollständiger Abgleich. |
| **AT-R26** | MHD-Freigaberegel oder Etikettenversion fehlt. | Abfüllung kann als Entwurf vorliegen, Ausliefer-/Freigabestatus bleibt gesperrt. |
| **AT-R27** | Rohlos wird nach Abgabe eines Trays gesperrt. | Alle abhängig produzierten Zwischen-, Pack- und Traylose sowie bereits abgegebene Belegempfänger erscheinen im Rückrufbericht. |
| **AT-R28** | Gesperrtes Post-Roast-Los soll in Mischung oder Verpackung entnommen werden. | Serverseitige Buchungssperre trotz manipulierter API-Nutzdaten. |
| **AT-R29** | Rohkaffee herkunftsbezogene Nachweise fehlen bei als pflichtig konfigurierter Rolle. | Definierte Warnung/Sperre mit Begründung und Prüfstatus; keine automatische Konformitätsbehauptung. |
| **AT-R30** | 42 kg Röstkaffeebedarf bei 84 % und 25 kg Chargenkapazität; 45 kg Rohkaffee verfügbar. | 50 kg Rohbedarf, zwei Chargen à 25 kg und 5 kg Fehlmenge. |
| **AT-R31** | Inventur findet 0,5 kg weniger Röstkaffee als im Bestand. | Korrekturbeleg und ggf. steuerlicher Klärungsposten; historischer Röst-Einbrand bleibt unverändert. |
| **AT-R32** | Steuerlagerprozess: geröstete Charge wird gemahlen, gemischt und abgefüllt. | Physische Bewegungen und neue Lose, aber kein unbegründetes mehrfaches Herstellungs-Steuerereignis. |
| **AT-R33** | Probe/Verkostung wird als kostenfreie Abgabe gebucht. | Eigener Beleg mit kg, Charge, Anlass und steuerlichem Prüfstatus; keine automatische Steuerbefreiung. |
| **AT-R34** | Monatsabschluss mit Kaffeesteuerbericht, danach Rückbuchung einer Charge. | Originalexport bleibt unverändert auffindbar; berichtigender Beleg und Ausnahmeliste erscheinen in späterer Prüfung. |
| **AT-R35** | Mitarbeiter hat ERP-Produktionsrecht, aber nicht Qualität-/Zollfreigaberecht. | Röstung erfassen möglich, Qualitätsfreigabe/Steuerperiodenabschluss über API verboten. |


## 16. Umsetzungsreihenfolge für Claude Code

### P0 – Ist-Analyse (ohne Änderungen an produktiven Daten)

Repository-, Docker-, Datenbank-, Auth-, Rollen-, Mandanten-/Organisationseinheiten-, API-, Frontend- und Migrationsstruktur untersuchen. Bestandsaufnahme von tatsächlich bestehenden Modulen und gemeinsamen Services erstellen. Widersprüche zum Pflichtenheft sowie Migrations- und Datenschutzrisiken dokumentieren. **Kein zweites Login oder neue Plattform erfinden.**

**Lieferung:** `erp/ist-analyse.md`, `erp/architektur.md`, `erp/entscheidungen.md`, `erp/umsetzungsplan.md` und konkrete Migrationsskizzen.

### P1 – Plattformintegration, Rechte und Stammdaten

ERP-Modul/Navigationsrecht, ERP-Rollen und Lager-Scope; neutrale Geschäftspartner-Felder und sicherer Bezug zu vorhandenen Stammdaten; Artikel-/Einheitensystem; Migration und Regressionstest.

### P2 – Lager und Bewegungsjournal

Standorte/Lager/Lagerplätze, Bestände, Reservationen, Belegjournal, Anfangsbestände, Ein-/Aus-/Umlagerung, Konsistenzchecks, Parallelitäts- und Idempotenztests.

### P3 – Stücklisten und Produktion

Versionierte BOM mit rekursiver Auflösung, Prüfung auf Zyklen, Bedarf, Produktionsaufträge, Materialreservierung/-entnahme, Teil-/Fertigmeldungen, Fertigwarenzugang. **Für die Rösterei zwingend ergänzen:** Rohkaffee-/Röstlose, gewichtsbasierten Chargenabschluss und Einbrand mit Tests AT-R01 bis AT-R04. Ohne dieses Fundament keine Rösterei-Pilotfreigabe.

### P3a – Chargen, Abfüllung, Trays und Zoll-Auswertung (Rösterei-MVP)

Chargenrückverfolgung, 250-g-Abfüllung, **Ist-Füllgewicht/Gesamtverwiegung**, Verpackungslose, Tray-Materialverbrauch, freigegebene Etikettendaten, separate Versand-/Abgabebelege und Kaffeesteuer-Ereignisjournal mit erforderlichen Exporten. **Rechtliche Freigabe durch verantwortliche Person und Abstimmung mit dem zuständigen Hauptzollamt vor Echtbetrieb.**

### P3b – Rösterei-Reifegrad und Lebensmittelsicherheit (v1.2)

Rohkaffee-Wareneingangsprüfung, Arbeitspläne/Röstkapazität, Wägepunkte, Pre-/Post-Roast-Mischung, Mahlung, Gut-/Ausschussabfüllung, Prüfpläne/HACCP-Nachweise, Quarantäne/Charge/Rückruf, EUDR-relevante Nachweisfelder, FEFO und atomare Massenbilanz. **AT-R15 bis AT-R35 müssen für den Rösterei-Produktivbetrieb bestehen**; ohne belegte Pflichtenfestlegung bei Qualitäts-/Zoll-/Herkunftsthemen keine Freigabe.

### P4 – Vorfertigung und Einkauf

Interne Lageraufträge, lagerbezogene Wiederbeschaffungsregeln, Bestell-/Fertigungsvorschläge, Lieferanten, einfache Bestellungen, Teilwareneingänge.

### P5 – Inventur

Voll-/Teilinventur, Snapshot und Bewegungsblockade, Zähllisten, Nachzählung, Prüfung/Freigabe, Differenzbuchung, PDF/CSV-Nachweise und Wiederholungs-/Parallelitätstests.

### P6 – Pilot und Stabilisierung

Rollenprüfung mit Testbenutzern, vollständige Beispielprozesse, Last-/Sicherheitstests, doku-Regression, Backup/Restore, Benutzerdokumentation, fachliche Freigabe.

> **Verpflichtender Ablauf:** Pro Arbeitspaket zuerst Architektur/Änderungsplan, dann kleine nachvollziehbare Commits, Migrationen und automatisierte Tests. Bei ungeklärten Fachentscheidungen sichere Defaults dokumentieren und die betreffende Produktivfunktion bis zur Freigabe sperren. Nicht durch Dummy-Endpunkte oder rein visuelle Platzhalter als „fertig“ darstellen.

## 17. Definition of Done

Ein Arbeitspaket gilt nur als abgeschlossen, wenn alle folgenden Punkte erfüllt sind:

- Die zugehörigen **MUSS-Kriterien** und Abnahmetests sind nachweislich erfüllt.
- Datenbankmigrationen funktionieren mit Testdaten und beschädigen keine bestehende Doku-Struktur.
- Die Berechtigungen werden **serverseitig** und objektspezifisch geprüft; negative Tests bestehen.
- Bestandsbewegungen sind atomar, idempotent, nachprüfbar und ohne unzulässige Negativbestände.
- Frontend und API sind konsistent; Formulare sind auf Desktop und Mobilgeräten bedienbar.
- Logs, Fehlerbehandlung und Audit sind datensparsam, verständlich und nachvollziehbar.
- Deployment, Backup/Restore, Tests und Benutzeranleitung sind dokumentiert.
- Der bestehende VAMIREO.doku-Funktionsumfang besteht die Regressionstests.
- Für Röstereiprodukte wurden zusätzlich Rohkaffee-Qualitätsstatus, Chargengenealogie, echte Wäge- und Abfüllverbräuche, HACCP-Eigenkontrollen sowie der steuerlich freigegebene Betriebsmodus nachgewiesen.
- Prüflisten AT-R01 bis AT-R35 sind mit realitätsnahen **synthetischen** Beispielen dokumentiert und ohne Ausnahmetest-Erleichterungen bestanden.

## 18. Offene Fachentscheidungen vor dem Produktivbetrieb

| Entscheidung | Sichere Anfangsannahme / Klärung |
|---|---|
| Tatsächlicher Programmstand von VAMIREO | Erst nach Repository-Analyse endgültige Architekturentscheidung |
| Führende Quelle gemeinsamer Kunden-/Klientendaten | Datenminimierung, explizites Feldmapping, kein Doku-Fachzugriff im ERP |
| Betriebsbereiche und Lagerhierarchie | Frei konfigurierbar, Fachbereiche/Lager einzeln berechtigen |
| Negative Lagerbestände | Nicht zulassen |
| Einkauf vs. Eigenfertigung bei Mischartikeln | Artikelbezogene Planungsregel durch Fachverwaltung |
| Reservierung/Materialverbrauch | Reservierung bei Planung/Freigabe, Verbrauch erst bei Entnahme |
| Rückdatierte Bestandsbuchungen | Standardmäßig gesperrt bzw. nur nach Genehmigungsregel |
| Lagerbewertung / Steuer-/Handelsrecht | Keine automatische Bilanzbewertung im MVP; zuständige Stellen entscheiden Methode |
| Chargen-/MHD-Pflicht | Für die Rösterei verbindliche Chargen-/Losverfolgung; konkrete MHD-/Loskennzeichnung fachlich prüfen |
| Kaffeesteuer-Konstellation / Zollregister | Tatsächlicher Status (Steuerlager oder Herstellung außerhalb) und Hauptzollamts-Vorgaben vor produktiver Steuerlogik schriftlich bestätigen |
| Weitergabe / Versand an Kunden | Für Rückverfolgbarkeit mindestens Chargen-bezogene Abgabebelege vorsehen, auch ohne Rechnungsmodul |
| Mischchargen und Waagengenauigkeit | Mischungen, Chargensplitting, Rundung und Röstchargengröße mit Röster-Fachbereich festlegen |
| Inventursperre | Im MVP physische Bewegungssperre während der Zählung |
| Kaufmännische Freigaben / Vier-Augen-Prinzip | Für Inventurdifferenzen und Korrekturen konfigurierbar |
| Import aus bisheriger Warenwirtschaft | Später als gesondertes Mapping mit Tests und Stichtagsabgleich |
| Nummernkreise, Maßeinheiten, Etiketten | Vor Pilot anhand realer Arbeitsabläufe freigeben |
| Röstkette und Freigaben | Röstmeister: Wägepunkt, Geräte, Chargengröße, Ruhezeit, Abweichungsgrenzen, Nacharbeit, Abfüllverluste und Prüfschritte festlegen |
| Kaffeeblends | Vor oder nach Röstung, Varianten, Rezeptgültigkeit, Freigaben, tatsächliche Soll-/Ist-Anteile |
| Füllmengenkontrolle | Qualitätsverantwortung/ggf. Eichamt: Messverfahren, Toleranzen, Stichproben, Dokumente freigeben |
| Etiketten/MHD | Lebensmittelverantwortung: konkrete Pflichtkennzeichnung und MHD-Regeln freigeben |
| EUDR-Rolle | Verantwortliche Unternehmensgröße, Import-/Inverkehrbringer-/Nachgelagertenrolle und geltenden Stichtag prüfen |
| Produktiver Zollnachweis | Genehmigungs-/Aufzeichnungsform, Sonderverwendungen und Berichtsmapping schriftlich abstimmen |
| Betriebsfreigabe | IT, Rösterei, Einkauf/Lager/Produktion, Qualitätsverantwortliche, Datenschutz und Buchhaltung beteiligen |
