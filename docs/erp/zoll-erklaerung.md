---
title: "VAMIREO.erp – Nachvollziehbarkeit von Beständen und Lagerbewegungen"
subtitle: "Erläuterung für das Hauptzollamt im Hinblick auf die Kaffeesteuer"
---

**Einrichtung:** [Name und Anschrift der Einrichtung]\
**Betriebsstätte:** Kaffeerösterei „Kaffeewerk“, [Anschrift], Quedlinburg\
**Bestätigung des Freilagers:** [Aktenzeichen / Datum der Bestätigung]\
**Zuständiges Hauptzollamt:** [Hauptzollamt]\
**Ansprechperson der Einrichtung:** [Name, Funktion, Telefon, E-Mail]\
**Stand:** Softwareversion 0.28.0 vom [Datum]

Sehr geehrte Frau [Name],

vielen Dank für die Bestätigung, dass das Lager unserer Kaffeerösterei „Kaffeewerk“ in Quedlinburg
als **Freilager** gilt und der Kaffee erst beim Verkauf der Kaffeesteuer unterliegt.

Wir möchten die Warenwirtschaft für das Freilager künftig mit dem System **VAMIREO.erp** führen und
legen Ihnen das System hiermit zur Freigabe vor. Die folgende Übersicht beschreibt, wie VAMIREO
Bestände, Lager und Bewegungen nachvollziehbar und gegen nachträgliche Veränderung geschützt führt.
Sie unterscheidet ausdrücklich zwischen dem, was **heute bereits vorhanden** ist, und dem, was **vor
Aufnahme des steuerlichen Echtbetriebs** noch ergänzt wird.

# 1. Unser Verfahren (von Ihnen bestätigt)

- Das Lager der Kaffeerösterei **„Kaffeewerk“ in Quedlinburg** gilt als **Freilager**. Für Kaffee,
  der sich dort befindet, fällt keine Kaffeesteuer an.
- Wir beziehen **Rohkaffee** und lagern ihn im Freilager ein.
- Im Freilager wird der Rohkaffee zu **Röstkaffee** verarbeitet und anschließend ggf. gemahlen,
  gemischt und abgepackt. Diese Verarbeitung löst keine Kaffeesteuer aus.
- Die Kaffeesteuer entsteht erst mit dem **Verkauf** des fertigen Kaffees.

Für die Warenwirtschaft folgt daraus: VAMIREO muss jederzeit belegen können, **welche Mengen sich im
Freilager befinden, was dort verarbeitet wurde und welche Mengen verkauft wurden**. Die Software
trifft dabei **keine eigene steuerliche Entscheidung** und ersetzt keine amtlichen Vordrucke oder
Anmeldungen, solange dies nicht mit Ihnen vereinbart ist.

# 2. Das System im Überblick

- **VAMIREO** ist eine webbasierte Anwendung, die die Einrichtung **selbst betreibt** (eigener Server
  in der Einrichtung, keine Cloud, keine Datenübermittlung an Dritte).
- Daten liegen in einer **PostgreSQL-Datenbank**. Alle Zeitstempel werden in koordinierter Weltzeit
  (UTC) gespeichert und in deutscher Zeit angezeigt.
- Der Zugang erfolgt **personengebunden** (Anmeldung mit dem Windows-Konto der Einrichtung); jede
  Buchung ist der buchenden Person eindeutig zugeordnet.
- Bestände werden **je Artikel, Lager und Lagerplatz** in der Basiseinheit des Artikels (z. B. kg)
  geführt. Mengen werden als Dezimalzahl mit sechs Nachkommastellen gespeichert, nicht als
  Gleitkommazahl, sodass keine Rundungsdifferenzen entstehen.

# 3. Was heute bereits sichergestellt ist

## 3.1 Jede Bestandsänderung ist ein Beleg

- Bestände ändern sich **ausschließlich durch Buchungen**. Jede Buchung erzeugt einen Beleg mit
  **fortlaufender Belegnummer** (z. B. LB-2026-00014). Die Nummern werden je Jahr lückenlos in
  derselben Datenbanktransaktion vergeben wie die Buchung selbst; scheitert eine Buchung, wird auch
  keine Nummer verbraucht.
- Jeder Beleg enthält: Art der Buchung (Anfangsbestand, Einlagern, Auslagern, Umlagern, Korrektur,
  Storno), Grund, Referenz (z. B. Lieferscheinnummer), Artikel, Lager, Lagerplatz, Menge mit
  Vorzeichen, **fachliches Buchungsdatum**, den **tatsächlichen Buchungszeitpunkt** und die buchende
  Person.
- Der Bestand je Lagerplatz wird bei jeder Buchung in derselben Transaktion fortgeschrieben. Ein
  **Prüflauf** vergleicht jederzeit die Summe aller Journalzeilen mit dem geführten Bestand und
  meldet jede Abweichung.

## 3.2 Keine nachträgliche Veränderung, Korrektur nur durch Gegenbuchung

- Gebuchte Belege können **weder geändert noch gelöscht** werden: Die Anwendung bietet keine
  solche Funktion, und zusätzlich weist die **Datenbank selbst** jede Änderung oder Löschung im
  Bewegungsjournal ab – auch bei direktem Datenbankzugriff.
- Fehler werden durch einen **Storno** berichtigt: Er ist ein eigener Beleg mit eigener Nummer, der
  auf den Ursprungsbeleg verweist und die Mengen gegenbucht. Der Ursprungsbeleg bleibt unverändert
  sichtbar. Ein Beleg kann nur einmal storniert werden, ein Storno nicht erneut.
- Stornieren dürfen Lagermitarbeitende nur eigene Buchungen am selben Tag, danach ausschließlich
  die Lagerleitung.
- **Rückwirkende Buchungen** (Buchungsdatum in der Vergangenheit) sind nur mit einem gesonderten
  Recht möglich; der tatsächliche Buchungszeitpunkt bleibt zusätzlich gespeichert und erkennbar.
  Buchungen in die Zukunft sind ausgeschlossen.
- Ein **Minusbestand** ist ausgeschlossen; dies ist zusätzlich in der Datenbank als Regel
  hinterlegt.
- Doppelte Buchungen durch Doppelklick oder Verbindungsabbruch werden technisch verhindert.

## 3.3 Lager und Stammdaten

- Lager sind Standorten zugeordnet und haben eine Art: normales Lager, Wareneingang, Produktion,
  **Sperrlager** und **Ausschuss**. Bestände in Sperrlager und Ausschuss zählen nicht als verfügbar.
- Die Lager des Freilagers sind im System als **Freilager** gekennzeichnet, mit Aktenzeichen Ihrer
  Bestätigung, zuständigem Hauptzollamt und Gültigkeitsdatum. Die Kennzeichnung dürfen nur
  berechtigte Personen ändern; jede Änderung wird protokolliert, ein Gültigkeitsdatum in der
  Vergangenheit ist ausgeschlossen.
- Das **Lagerkürzel** kann nicht mehr geändert werden, sobald in dem Lager gebucht wurde.
  Artikel, Lager und Benutzerkonten mit Buchungen werden nicht gelöscht, sondern nur deaktiviert.
- Artikelnummern werden als Text geführt (führende Nullen bleiben erhalten).

## 3.4 Wareneingang und Einkauf

- Wareneingänge zu einer Bestellung erhalten eine eigene Nummer (z. B. WE-2026-00001) und einen
  Lagerbeleg. Bestandszugang, offene Bestellmenge und Status der Bestellung werden in **einer**
  Transaktion gebucht; Mehrmengen werden abgewiesen.
- **Lieferscheine, Zollpapiere, Zertifikate und weitere Begleitpapiere** werden direkt am
  jeweiligen Wareneingang abgelegt, nach Dateiart geprüft, auf Schadsoftware untersucht und mit
  Prüfsumme (SHA-256), Zeitpunkt und hochladender Person gespeichert.

## 3.5 Rechte, Protokoll und Prüfzugang

- Jede Funktion ist an ein **Recht** gebunden, das serverseitig geprüft wird. Wer was darf
  (z. B. Buchen, Korrigieren, Stornieren, rückwirkend Buchen), legt die Organisationsadministration
  fest. Mitarbeitende sehen und buchen nur in den ihnen **zugeordneten Lagern**.
- Ein **Prüfprotokoll** zeichnet sicherheits- und buchungsrelevante Vorgänge auf (z. B. Buchungen,
  Stornos, Exporte, Freigaben, Anmeldungen). Es ist **auf Datenbankebene gegen Änderung und Löschung
  gesperrt** (nur Hinzufügen möglich).
- Es gibt die Rolle **ERP-Revision** mit reinem Lesezugriff auf Bestände, Journal und Belege. Auf
  Wunsch richten wir Ihnen für Prüfungen einen solchen Zugang ein.

## 3.6 Auswertungen

- **Bewegungsjournal** mit Filtern nach Zeitraum, Lager, Artikel und Buchungsart, als **CSV-Export**
  (alle Belegzeilen mit Belegnummer, Buchungsdatum, Buchungszeitpunkt, Art, Grund, Referenz,
  Artikel, Lager, Lagerplatz, Menge, Einheit, buchender Person und Stornobezug).
- **Bestandsliste** je Artikel und Lager als PDF.
- Jeder Wert einer Auswertung lässt sich auf die einzelnen Belege zurückführen.

# 4. Was vor dem steuerlichen Echtbetrieb ergänzt wird

Die folgenden Funktionen sind geplant und werden **nach Abstimmung mit Ihnen** umgesetzt und vor
dem Echtbetrieb vorgestellt. Bis dahin führt VAMIREO nur neutrale Mengen- und Bestandsnachweise und
keine steuerlichen Berechnungen.

1. **Röstaufträge und Chargen:** je Röstcharge Einsatz Rohkaffee (kg, mit Rohkaffee-Partie),
   Ausbringung Röstkaffee (kg), **Röstverlust (Einbrand) in kg und %**, Datum, Uhrzeit,
   verantwortliche Person. Mahlen, Mischen und Abpacken als eigene, nachvollziehbare Schritte; sie
   lösen im Freilager keine Steuer aus.
2. **Verkauf als steuerrelevantes Ereignis:** Jeder Verkauf aus dem Freilager wird mit Beleg
   (Lieferschein bzw. Abgabebeleg), Datum, Artikel und Menge in kg gebucht und als steuerrelevante
   Menge ausgewiesen – genau einmal, ohne doppelte Erfassung. Kaffee innerhalb des Freilagers wird
   als **unversteuert**, verkaufter Kaffee als **versteuert** geführt.
3. **Kaffeesteuer-Journal und Monatsbericht für das Freilager:** Anfangsbestand, Zugänge
   (Rohkaffee), Röstung, Verkäufe (steuerrelevante Menge), sonstige Abgänge, Endbestand und
   begründete Differenzen je Monat und Artikel, als PDF und CSV, rückführbar auf Belege. Ein abgeschlossener Monat wird festgeschrieben; spätere
   Korrekturen erscheinen als berichtigende Belege.
4. **Sonderfälle** wie Verlust, Vernichtung, Proben, Rücksendungen und Inventurdifferenzen mit
   Begründung und Nachweis; keine stillschweigende Steuerfreiheit.
5. **Inventur** mit Zählliste, Freigabe und Differenzbuchung.
6. **Aufbewahrung und Sicherung:** dokumentiertes Sicherungs- und Wiederherstellungsverfahren und
   Aufbewahrung der Belege über die gesetzlichen Fristen.
7. **Verfahrensdokumentation** des Gesamtablaufs, die wir Ihnen zur Verfügung stellen.

# 5. Unsere Fragen an Sie

1. In welcher Form sind die Aufzeichnungen für das Freilager zu führen: amtliches Lagerbuch und
   Belegheft, oder können betriebliche Aufzeichnungen aus VAMIREO zugelassen werden? Welche Angaben
   und welcher Aufbau werden erwartet?
2. Wie sind **Röstverluste** (Einbrand), Proben, Bruch und Vernichtung nachzuweisen?
3. Wie sind Warenbewegungen **zwischen dem Freilager und anderen Lagern** der Einrichtung zu
   behandeln, z. B. die Umlagerung in ein Verkaufs- oder Ausgabelager außerhalb des Freilagers?
   Gilt bereits diese Umlagerung als steuerauslösend oder erst der spätere Verkauf?
4. Welche Fristen und welches Verfahren gelten für die **Steueranmeldung**, und in welcher Form
   sollen Auswertungen vorgelegt werden (PDF, CSV, Papier)?
5. Welche Aufbewahrungsfristen und welche Form des Prüfzugangs wünschen Sie?

Für Rückfragen und eine Vorführung des Systems stehen wir gern zur Verfügung.

Mit freundlichen Grüßen

[Name, Funktion]\
[Einrichtung]
