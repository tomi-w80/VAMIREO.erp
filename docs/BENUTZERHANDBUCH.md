# VAMIREO.erp – Benutzerhandbuch

Stand: Version 1.1.0 · 29.12.2026

Dieses Handbuch beschreibt die Arbeit mit VAMIREO.erp so, wie sie in der genannten Version
tatsächlich vorhanden ist. Es wird mit jeder neuen Version ergänzt. Alle Bildschirmfotos zeigen
erfundene Demodaten. Welche Menüpunkte Sie sehen, hängt von Ihren Rollen und Rechten ab – fehlt ein
beschriebener Punkt, haben Sie ihn nicht freigeschaltet. Die Einrichtung und Verwaltung durch die
Systemadministration beschreibt das **Administrationshandbuch**.

# Teil A – Grundlagen

## 1. Was ist VAMIREO.erp?

VAMIREO.erp ist die Warenwirtschaft der Einrichtung für die Werkstätten: Lager, Einkauf, Produktion
und Auftragsbearbeitung bis zur Rechnung mit E-Rechnung. Sie läuft als eigene Anwendung unter eigener
Adresse. Oben im Menü wechseln Sie über zwei Reiter:

- **erp** – Stammdaten, Lager und Buchungen, Produktion, Einkauf, Auftragsbearbeitung und – je nach
  Rechten – die ERP-Einstellungen.
- **sys** – Verwaltung durch die Systemadministration (Benutzer, Rechte, Organisation, Anbindungen,
  Einstellungen, Audit-Protokoll) und für alle die Info mit Software-Info, Changelog und Handbuch.

Die Betreuungs- und Maßnahmendokumentation VAMIREO.doku ist eine eigene Anwendung mit eigener Adresse
und eigenem Handbuch.

### Was bedeutet VAMIREO?

Der Name steht für die Werte, nach denen wir arbeiten:

- **V – Verantwortung:** für Menschen und ihre individuellen Bedürfnisse
- **A – Assistenz:** Unterstützung für ein selbstbestimmtes Leben
- **M – Miteinander:** Zusammenarbeit von Klienten, Fachkräften und Angehörigen
- **I – Inklusion:** gleichberechtigte Teilhabe am gesellschaftlichen Leben
- **R – Ressourcen:** Stärken und Fähigkeiten erkennen und fördern
- **E – Entwicklung:** individuelle Förderung und persönliche Fortschritte
- **O – Orientierung:** Struktur, Transparenz und Sicherheit im Alltag

![Die Bedeutung von VAMIREO (auch unter sys → Info → Software-Info)](bilder/vamireo-bedeutung.jpg)

## 2. Anmelden und Abmelden

1. Öffnen Sie die Adresse von VAMIREO.erp im Browser (Sie erhalten sie per E-Mail oder von der Administration).
2. Geben Sie Benutzername und Passwort ein und wählen Sie **Anmelden**.

Auf PC und Tablet steht links die Bedeutung von VAMIREO (Kapitel 1), rechts die Anmeldung. Auf dem
Smartphone erscheint nur die Anmeldung.

![Die Anmeldeseite: links die Bedeutung von VAMIREO, rechts die Anmeldung mit den Links zu Handbuch, Impressum und Datenschutz (Demodaten)](bilder/anmeldung.jpg)

**Mit dem Windows-Konto:** Ist Ihr Konto mit dem Active Directory verbunden, melden Sie sich mit Ihrem
Windows-Anmeldenamen (z. B. `mmeyer`) und Ihrem Windows-Passwort an. Ein eigenes VAMIREO-Passwort gibt
es dann nicht; das Passwort ändern Sie wie gewohnt in Windows.

**Windows-Anmeldung ohne Passwort:** Auf dem Terminalserver und auf Rechnern der Einrichtung kann
VAMIREO.erp Sie mit Ihrer Windows-Anmeldung anmelden, ohne dass Sie etwas eingeben. Hat die
Administration das eingerichtet, erscheint auf der Anmeldeseite oben die Schaltfläche **Mit
Windows-Anmeldung anmelden**. Meist geschieht die Anmeldung schon beim Öffnen der Seite von selbst.
Klappt sie nicht, zum Beispiel auf dem Smartphone oder einem privaten Rechner, melden Sie sich wie
gewohnt mit Benutzername und Passwort an. Nach dem **Abmelden** meldet die Seite Sie nicht sofort
wieder an; mit der Schaltfläche geht es bei Bedarf wieder.

![Die Anmeldeseite mit der Schaltfläche „Mit Windows-Anmeldung anmelden“ über der Anmeldung mit Benutzername und Passwort (Demodaten)](bilder/anmeldung-windows.jpg)

**Mit einem VAMIREO-Konto:** Haben Sie ein Startpasswort per E-Mail erhalten, verlangt VAMIREO bei der
ersten Anmeldung ein neues Passwort. Erst danach können Sie arbeiten. Löschen Sie die E-Mail mit dem
Startpasswort anschließend.

**Regeln für Passwörter:** mindestens 12 Zeichen, nicht Ihr Benutzername, keines der häufig benutzten
Passwörter (z. B. „passwort12345“) und nicht nur ein oder zwei Zeichen wiederholt. Ein Satz aus
mehreren Wörtern lässt sich gut merken.

**Zwei-Faktor-Anmeldung:** Wer sie eingerichtet hat (Kapitel 4), gibt nach dem Passwort noch einen
sechsstelligen Code aus der Authenticator-App auf dem Smartphone ein. Ist das Smartphone nicht zur
Hand, gilt stattdessen einer der Wiederherstellungscodes – jeder nur einmal. Für Konten mit
Administrationsrechten ist die Zwei-Faktor-Anmeldung vorgeschrieben (Administrationshandbuch, Kapitel A1).

![Der zweite Schritt der Anmeldung: Code aus der App oder Wiederherstellungscode (Demodaten)](bilder/anmeldung-bestaetigen.jpg)

**Noch keine Berechtigungen:** Erscheint nach der Anmeldung dieser Hinweis, sind für Ihr Konto noch
keine Rollen vergeben. Wenden Sie sich an die Administration und melden Sie sich danach erneut an.

**Abmelden:** unten im Menü **Abmelden**. Nach 30 Minuten ohne Aktivität meldet VAMIREO Sie aus
Sicherheitsgründen automatisch ab.

Unter der Anmeldung und unten im Menü finden Sie **Handbuch**, **Impressum** und **Datenschutz**.
Das Handbuch lässt sich auch ohne Anmeldung öffnen.

## 3. Die Oberfläche

- **Kopfzeile:** links das Logo, in der Mitte der Name der Einrichtung, rechts Ihr **Name** mit
  Profilbild (Mein Profil).
- **Menü links:** oben die Reiter **erp** und **sys**, darunter die Menüpunkte des Bereichs. Das
  Menü ist immer petrolfarben – daran erkennen Sie VAMIREO.erp. Gruppen wie „Stammdaten“ oder
  „Einkauf“ klappen Sie mit einem Klick auf; die Gruppe der geöffneten Seite ist immer aufgeklappt.
  Mit **Menü einklappen** zeigt das Menü nur noch Symbole – praktisch auf kleineren Bildschirmen. Am
  Computer bleiben Kopfzeile und Menü beim Scrollen stehen; ist das Menü länger als das Fenster, lässt
  es sich für sich allein scrollen.
- **Andere VAMIREO-Anwendungen:** Unten im Menü stehen unter „VAMIREO-Anwendungen“ Links zu z. B.
  VAMIREO.doku, sofern die Administration sie eingetragen hat. Sie öffnen sich in einem neuen Tab;
  dort melden Sie sich mit dem Konto der jeweiligen Anwendung an.
- **Info:** Unter sys → **Info** finden alle Software-Info, Changelog und dieses Handbuch.
- **Auf dem Smartphone** öffnen Sie das Menü über **Menü** oben rechts.

## 4. Mein Profil

Über Ihren Namen oben rechts öffnen Sie **Mein Profil**:

- **Farbschema** (hell/dunkel) für dieses Gerät.
- **Profilbild** (freiwillig, JPG, PNG oder WebP) – derzeit sehen nur Sie es.
- **E-Mail-Adresse** (freiwillig). Lagerleitung, ERP- und Systemadministration erhalten dorthin
  einen Hinweis, wenn VAMIREO.erp auf eine neue Version aktualisiert wurde.
- **Passwort ändern** – nur bei lokalen Konten; Windows-Konten ändern das Passwort in Windows.
- **Zwei-Faktor-Anmeldung** – nur bei lokalen Konten, freiwillig (siehe unten).
- **Meine Lagergruppen** – über welche Lagergruppen Sie Lager sehen (Lagerzuordnung, Kapitel 21).
- **Info und Handbuch** – Software-Info, Changelog und Handbuch.

**Zwei-Faktor-Anmeldung einrichten:** Sie brauchen eine Authenticator-App auf dem Smartphone
(z. B. FreeOTP, Aegis oder die App Ihres Passwort-Managers).

1. **Einrichten** und dann **Einrichtung starten** wählen.
2. In der App ein neues Konto hinzufügen und den QR-Code scannen. Geht das nicht, tippen Sie den
   Schlüssel darunter ab.
3. Den sechsstelligen Code aus der App eingeben und **Code bestätigen** wählen.
4. VAMIREO zeigt **zehn Wiederherstellungscodes** – nur dieses eine Mal. Speichern oder drucken Sie
   sie und bewahren Sie sie sicher auf, dann **Weiter**.

![Zwei-Faktor-Anmeldung einrichten: QR-Code und Schlüssel (Demodaten)](bilder/zwei-faktor-einrichten.jpg)

![Die Wiederherstellungscodes werden nur einmal angezeigt (Demodaten)](bilder/wiederherstellungscodes.jpg)

Mit **Neue Wiederherstellungscodes** ersetzen Sie die bisherigen, z. B. wenn nur noch wenige übrig
sind. **Ausschalten** (mit Passwort und Code) ist nur möglich, wo die Zwei-Faktor-Anmeldung nicht
vorgeschrieben ist. Smartphone verloren und keine Codes mehr? Dann setzt die Systemadministration
die Zwei-Faktor-Anmeldung zurück.

Name, Benutzername und Rollen ändert die Administration.

## 5. Als App nutzen

VAMIREO.erp lässt sich auf Smartphone, Tablet und PC wie eine App installieren. Die App heißt
„VAMIREO.erp“ und nutzt dieselbe Anmeldung wie die Webseite, auch mit Zwei-Faktor-Anmeldung.

| Gerät | So installieren Sie die App |
|---|---|
| Android (Chrome) | VAMIREO.erp öffnen, Menü ⋮ → „App installieren“ bzw. „Zum Startbildschirm hinzufügen“. |
| iPhone, iPad (Safari) | VAMIREO.erp öffnen, Teilen-Symbol → „Zum Home-Bildschirm“ → „Hinzufügen“. |
| Windows, macOS (Chrome, Edge) | VAMIREO.erp öffnen, in der Adresszeile auf das Symbol „App installieren“ klicken. |

VAMIREO.erp braucht immer eine Verbindung zum Server; ohne Verbindung wird nichts gespeichert oder
gebucht. Bricht die Verbindung während der Arbeit ab, erscheint oben der Hinweis **„Keine Verbindung
zum Server.“** Buchungen, Belege und Änderungen sind erst wieder möglich, wenn er verschwunden ist –
das geschieht von selbst, sobald die Verbindung wieder steht; **„Erneut prüfen“** prüft sofort.
Prüfen Sie danach, ob Ihre letzte Eingabe angekommen ist, bevor Sie sie wiederholen. Startet die App
ohne Verbindung, erscheint die Seite **„Keine Verbindung“** mit **„Erneut versuchen“**.

![Der Hinweis „Keine Verbindung zum Server“ oben über der Übersicht (Demodaten)](bilder/keine-verbindung.jpg)

Den Kamera-Scan (Kapitel 14) erlauben Sie beim ersten Mal im Browser bzw. in der App.

**Neue Version:** Wurde VAMIREO.erp aktualisiert, erscheint unten der Hinweis **„Neue Version
verfügbar.“** Speichern Sie, was Sie gerade bearbeiten, und wählen Sie dann **„Neu laden“**. Bis dahin
arbeiten Sie mit der bisherigen Version weiter; alte und neue Programmteile werden nie gemischt.

Die App gehört zur Adresse von VAMIREO.erp. Wechselt die Adresse, installieren Sie die App unter der
neuen Adresse neu.

**Umstellung von VAMIREO:** Bisher war VAMIREO.erp ein Bereich von VAMIREO. VAMIREO.erp startet **neu
und leer**; Daten aus VAMIREO werden nicht übernommen. Ihr Konto und Ihre Lagerzuordnung legt die
Administration neu an und teilt Ihnen mit, wie Sie sich anmelden.

# Teil B – VAMIREO.erp

## 6. Übersicht

Kennzahlen zu Artikeln, Ihren Lagern, Artikeln unter Mindestbestand, Bewegungen heute und Ihren
letzten Buchungen. Ein Klick auf eine Kachel öffnet die passende Liste. Im Schnellzugriff finden Sie –
je nach Recht – auch **Wareneingang**, **Bestellvorschläge** und **Bestellungen** (Kapitel 16).
Sie sehen nur die Lager, die Ihnen zugeordnet sind.

Das Menü von VAMIREO.erp ist in aufklappbare Gruppen geordnet (Sie sehen nur, wofür Sie Rechte
haben):

| Gruppe | Menüpunkte |
| --- | --- |
| **Stammdaten** | Artikel (Kapitel 7), Stücklisten (11), Kunden & Lieferanten (12), Lager (13), Chargenverwaltung (19) |
| **Lager & Buchungen** | Buchen (8), Bestände (9), Bewegungen (10) |
| **Produktion** | Fertigungsaufträge, Fertigungsvorschläge, Röstprotokoll (20) |
| **Einkauf** | Bestellungen, Bestellvorschläge, Wareneingang (16) |
| **Auftragsbearbeitung** | Angebote (17), Aufträge, Lieferscheine, Retouren, Rechnungen (18) |
| **Einstellungen** | CSV-Import, Einheiten & Gruppen, Einkauf, Röster, Arbeitsgruppen, Firmendaten, Formulare, Textbausteine, Fachbereiche, Lagerzuordnung (21) |

![Die Übersicht in VAMIREO.erp für das Lager (Demodaten)](bilder/erp-uebersicht.jpg)

## 7. Artikel

- **Suche** nach Artikelnummer, Bezeichnung oder Barcode; Filter nach Artikelart, **Artikelgruppe**
  (auch „Ohne Artikelgruppe“) und aktiv/passiv. Die Liste zeigt die Gruppe in einer eigenen Spalte
  und links das **Hauptfoto** als kleines Bild, wenn der Artikel eines hat.
- **Etiketten für mehrere Artikel:** Artikel links ankreuzen – auch auf mehreren Seiten und mit
  wechselnden Filtern; das Kästchen im Tabellenkopf wählt die ganze Seite. Über der Liste erscheint
  die Auswahl mit **Etiketten drucken** und **Auswahl aufheben** (siehe Kapitel 15).
- Mit **Scannen** neben dem Suchfeld lesen Sie den QR-Code eines Etiketts mit der Kamera – die
  Artikelkarte öffnet sich direkt (siehe Kapitel 14).
- Die **Artikelkarte** ist in **Reiter** gegliedert (wie die Karte der Kunden und Lieferanten,
  Kapitel 12):
  - **Stammdaten** – Artikelnummer, Bezeichnung 1 und 2, Artikelart, Artikelgruppe,
    **Arbeitsgruppe**, Barcode, **Bio** und der **Status** (Passiv, Bemerkung).
  - **Einheit und Verpackung** – Einheit, Verpackung und Steuersatz; **Bestand und Vorschläge**
    (Mindest- und Zielbestand, **Mindestlos** und **Rundungswert**); bei Fertigungs- und
    Halbfertigteilen die **Fertigung**; die **Chargen**.
  - **Fotos** – die Produktfotos des Artikels (siehe „Produktfotos“ unten).
  - **Einkauf** – die Lieferanten eines Einkaufsteils mit Preisstaffeln (Kapitel 16). Sichtbar mit
    dem Recht, den Einkauf zu sehen.
  - **Preise** – Verkaufs- und Einkaufspreise. Sichtbar für Lagerleitung, Auftragsbearbeitung und
    ERP-Administration.
  - **Bestand** – der Bestand je Lager und Lagerplatz mit Summe; Sperrlager und Ausschuss sind als
    nicht verfügbar gekennzeichnet.
  - **Bewegungen** – die letzten Buchungen des Artikels (wie Kapitel 10, auf den Artikel
    beschränkt). Bestand und Bewegungen gibt es bei lagergeführten Artikeln mit dem Recht, den
    Lagerbestand zu sehen.

  Mit den Pfeiltasten wechseln Sie zwischen den Reitern. **Speichern** sichert die Reiter
  Stammdaten und Einheit und Verpackung gemeinsam; Eingaben bleiben beim Wechsel erhalten, und
  „Ungespeicherte Änderungen“ erinnert an noch nicht Gesichertes. Fehlt ein Pflichtfeld
  (Artikelnummer, Bezeichnung 1, Einheit), öffnet VAMIREO den passenden Reiter. Einkauf, Preise,
  Bestand und Bewegungen gibt es erst, wenn der Artikel angelegt ist.
- **Etikett drucken** – siehe Kapitel 15. Bei Fertigungs- und Halbfertigteilen führt **Stücklisten**
  zu den zugehörigen Stücklisten.

Artikelarten: Fertigungsteil, Halbfertigteil, Einkaufsteil, Verbrauchsmaterial, Dienstleistung,
Beistellung (siehe „Beistellung für die Lohnfertigung“ unten).
Ein passiver Artikel kann ab dem Passivdatum nicht mehr gebucht werden.

**Lagerführung** (Reiter Stammdaten, bei allen Artikelarten außer Dienstleistung): Nur ein
lagergeführter Artikel hat Bestand, lässt sich buchen und kann mit einem Fertigungsauftrag ins
Lager gefertigt werden. Neue Artikel sind lagergeführt; eine Dienstleistung nie. Wechseln Sie die
Artikelart von Dienstleistung oder Beistellung auf eine andere Art, schaltet VAMIREO die
Lagerführung wieder ein. Die Lagerführung lässt sich nur ändern, solange der Artikel keinen
Bestand hat.

**Artikel löschen** (mit dem Recht, Artikel zu bearbeiten): Ein Artikel, der noch nirgends
verwendet wird, lässt sich über **Artikel löschen** oben in der Artikelkarte endgültig entfernen,
etwa nach einem Tippfehler. Seine Fotos, Preise, Lieferanten und Kundenartikelnummern werden
mitgelöscht.
Hat der Artikel schon Bestand, Buchungen, Chargen oder steht er in einem Beleg (Angebot, Auftrag,
Lieferschein, Rechnung, Bestellung, Retoure), einer Stückliste, einem Fertigungsauftrag oder einer
Inventur, lehnt VAMIREO das Löschen ab und nennt, wo er verwendet wird. Setzen Sie ihn dann
**passiv**. Das Löschen steht im Audit-Protokoll.

**Arbeitsgruppe** (optional): Die Gruppe, die den Artikel fertigt oder bearbeitet, z. B. „Rösterei
(Kostenstelle 0815)“. Sie wird im **Fertigungsauftrag vorgeschlagen** (Kapitel 20). Zur Auswahl
stehen die aktiven Arbeitsgruppen aus den ERP-Einstellungen (Kapitel 21); eine später deaktivierte
Gruppe bleibt am Artikel stehen, wird aber nicht mehr vorgeschlagen.

**Fertigungsstufe** (nur Fertigungs- und Halbfertigteile): allgemein, **Röstung**, Mischung oder
Verpackung. Bei **Röstung** wird die Rückmeldung eines Fertigungsauftrags zur **Röstmeldung** mit
Einbrand (Kapitel 20). Dazu gehören der **Richtwert Einbrand** in % (z. B. 16) und die **Toleranz**
in Prozentpunkten (leer = 3); weicht ein Röstvorgang mehr ab, warnt VAMIREO – gebucht wird
trotzdem. Mischung und Verpackung erhalten eigene Meldungen in einer späteren Version.

**Mindestlos und Rundungswert** (optional) gelten für Bestell- und Fertigungsvorschläge (Kapitel 16
und 20): Die vorgeschlagene Menge wird mindestens auf das Mindestlos angehoben und dann auf ein
Vielfaches des Rundungswerts aufgerundet. Beispiel: Fehlmenge 130 kg, Mindestlos 60, Rundung 30 →
Vorschlag 150 kg. Leer = genau die berechnete Menge (auf drei Nachkommastellen aufgerundet).

**Chargenpflichtig:** Im Reiter **Einheit und Verpackung**, Bereich **Chargen**, kreuzen Sie
**Chargenpflichtig** an, wenn jede Menge des
Artikels einer Charge zugeordnet sein soll (z. B. Rohkaffee, Röstkaffee). Das geht nur, solange der
Artikel **keinen Bestand** hat – auch das Abschalten. Danach erscheinen:

- **Chargenart** – leer lassen heißt: nach Artikelart vorbelegt (Einkaufsteil und
  Verbrauchsmaterial → Rohmaterialcharge RM, Halbfertigteil → Allgemeine Fertigungscharge FE,
  Fertigungsteil → Verpackungscharge VP). Die Chargenarten pflegen Sie unter ERP-Einstellungen
  (Kapitel 21).

  **Wichtig – welcher Artikel bekommt welche Chargenart?** Die Chargenart gilt für die Chargen
  *dieses* Artikels. Bei einer Fertigung entsteht die neue Charge immer beim **Kopfartikel der
  Stückliste**. Beispiel Rösterei: Der **Rohkaffee** (Einkaufsteil, Komponente) behält
  **RM – Rohmaterialcharge**; seine Chargen entstehen im Wareneingang. Beim **Röstkaffee**
  (Halbfertigteil, Kopfartikel der 1. Stückliste) stellen Sie **RO – Röstcharge** ein; seine
  Chargen entstehen bei der Rückmeldung des Fertigungsauftrags (z. B. RO-20261202-0001) und sind
  mit den verbrauchten RM-Chargen verknüpft. Für weitere Stufen gilt dasselbe: MI für eine
  Mischung, VP für den verpackten Kaffee – jeweils am Kopfartikel der Stückliste.
- **Chargennummer** – **automatisch** (Präfix-JJJJMMTT-0001, z. B. RM-20261127-0001) oder **von
  Hand**.
- **Entnahmestrategie** – **FIFO** (älteste Charge zuerst), **FEFO** (kürzestes MHD zuerst) oder
  **manuell**. Danach richtet sich der Vorschlag beim Auslagern.
- **Standardhaltbarkeit in Tagen** (optional) – daraus berechnet VAMIREO das Mindesthaltbarkeitsdatum
  (MHD), wenn beim Zugang keines eingetragen wird.
- **Mindesthaltbarkeitsdatum erforderlich** – ohne MHD (eingetragen oder berechnet) ist dann kein
  Zugang möglich.

**Bio:** Kreuzen Sie in den Stammdaten **Bio** an, wenn der Artikel als Bio-Ware geführt wird (z. B.
Bio-Rohkaffee). Ein Bio-Artikel wird dann nur noch in ein **Biolager** eingelagert (Kapitel 13) –
beim Anfangsbestand, beim Wareneingang, bei einer Korrektur nach oben und als Ziel einer
Umlagerung. Umgekehrt nimmt ein Biolager nur Bio-Artikel auf. Auslagern, Produktion und Versand
sind davon nicht betroffen. Die Artikelliste zeigt Bio-Artikel mit dem Abzeichen **Bio**.

Das Kennzeichen lässt sich auch ändern, wenn der Artikel schon Bestand hat. Der Bestand bleibt, wo
er ist; nach dem Speichern nennt VAMIREO die Lager, in denen er nicht mehr passt, z. B. „Bestand
dieses Bio-Artikels liegt noch in Lagern ohne Bio-Kennzeichen: ROH Rohkaffeelager“. Neue
Einlagerungen folgen sofort der Regel.

![Artikelkarte eines Bio-Rohkaffees, Reiter Stammdaten mit Lagerführung, dem Kennzeichen Bio, dem Status und dem Knopf „Artikel löschen“ (Demodaten)](bilder/artikel-bio.jpg)

![Artikelkarte eines Rohkaffees, Reiter Einheit und Verpackung mit Bestand und Vorschlägen sowie Chargen (Demodaten)](bilder/artikel-einheit.jpg)

![Artikelkarte eines Rohkaffees, Reiter Bestand je Lagerplatz mit Summe (Demodaten)](bilder/artikel-bestand.jpg)

### Produktfotos

Jeder Artikel – gleich welcher Artikelart – kann bis zu **5 Produktfotos** haben. Das **erste Foto
ist das Hauptfoto**. Es steht beim Aufruf des Artikels immer oben in der Artikelkarte (ein Klick
öffnet es in voller Größe) und erscheint als kleines Bild:

- in der **Artikelliste** und in der **Artikelsuche** (z. B. in den Stücklisten),
- beim **Buchen** (Kapitel 8) – zum gewählten Artikel und in den Suchtreffern, auch nach dem
  Kamera-Scan, als Kontrolle am Lager,
- in den **Positionen** von Angebot, Auftrag, Lieferschein und Rechnung in der Anwendung
  (Kapitel 17 und 18). In die PDF-Belege kommen keine Fotos.

Außerdem druckt das **Kartonetikett** das Hauptfoto mit (Kapitel 15).

**Fotos pflegen** (Lagerleitung und ERP-Administration, Recht „Artikel bearbeiten“): Reiter
**Fotos** in der Artikelkarte.

1. Unter **Fotos hinzufügen** eine oder mehrere Dateien wählen – **JPG oder PNG**, je höchstens
   **10 MB**. Jedes Foto wird beim Hochladen auf Schadsoftware geprüft. VAMIREO dreht es nach der
   Kameraausrichtung, verkleinert es auf höchstens 2.000 Pixel Kantenlänge und entfernt dabei die
   Bildinformationen der Kamera (z. B. Aufnahmeort). Das erste hochgeladene Foto wird Hauptfoto.
2. **Als Hauptfoto** macht ein anderes Foto zum Hauptfoto; die Pfeile **←** und **→** ändern die
   Reihenfolge.
3. **Löschen** entfernt ein Foto nach Rückfrage; die übrigen rücken nach.

Abgelehnt werden andere Dateiarten, beschädigte Bilder, zu große Dateien und ein sechstes Foto
(„Höchstens 5 Fotos je Artikel.“); die Meldung nennt die Datei. Alle anderen Rollen sehen die Fotos,
können sie aber nicht ändern. Hochladen, Löschen und Umsortieren stehen im Audit-Protokoll (ohne
Dateinamen).

![Artikelkarte eines Geschenksets, Reiter Fotos mit Hauptfoto und einem zweiten Foto, oben das Hauptfoto (Demodaten)](bilder/artikel-fotos.jpg)

![Artikelliste mit Gruppe Kaffee: kleines Hauptfoto vor der Artikelnummer, leere Fläche bei Artikeln ohne Foto (Demodaten)](bilder/artikel-liste-fotos.jpg)

### Beistellung für die Lohnfertigung

Bei der **Lohnfertigung** stellt ein Kunde Teile bei (z. B. Gehäuse oder Kartons), die Werkstatt
verarbeitet sie und liefert ein fertiges Erzeugnis zurück. Dafür gibt es die Artikelart
**Beistellung**:

- **Eigentümer (Kunde):** Eine Beistellung gehört genau einem Kunden; das Feld ist Pflicht. Zur Wahl
  stehen nur aktive Kunden. Die Artikelliste zeigt den Kunden neben der Artikelart.
- **Lagerführung:** Mit Lagerführung (Vorgabe) bucht das Lager die angelieferten Teile mit dem
  Buchungsgrund **„Zugang Beistellung“** ein (Kapitel 8, Einlagern; in „Referenz“ z. B. die
  Lieferscheinnummer des Kunden). Die Fertigung bucht sie dann wie anderes Material ab. Ohne
  Lagerführung laufen die Teile nur über die Stückliste und haben keinen Bestand.
- **Kunde, Artikelart und Lagerführung** lassen sich nur ändern, solange kein Bestand da ist.
- Eine Beistellung hat **keine Preise**, wird **nicht bestellt** (kein Bestellvorschlag, in einer
  Bestellung gesperrt) und **nicht verkauft**: In Angebot, Auftrag, Rechnung und auf einem
  Lieferschein ohne Auftrag weist VAMIREO sie mit einem Hinweis zurück.
- In der **Inventur** zählt eine Beistellung mit, hat aber den Hinweiswert 0 („Kundeneigentum“).

**Ablauf:**

1. Beistellung anlegen (Artikelart „Beistellung“, Kunde wählen).
2. Einen **Fertigungsteil** mit eigener Artikelnummer anlegen, z. B. „Geschenkset im Kundenkarton“,
   mit einer **Stückliste** aus der Beistellung und eigenem Material (Kapitel 11). Der Verkaufspreis
   dieses Artikels enthält Material und Lohnarbeit; den Lohnanteil tragen Sie wie unten beschrieben
   ein.
3. Teile beim Eintreffen mit „Zugang Beistellung“ einbuchen.
4. Fertigen (Kapitel 20). Fehlen Teile, zeigt der Materialbedarf der Stückliste
   **„vom Kunden beistellen“** statt „beschaffen“.
5. Den gefertigten Artikel mit einem **Lieferschein** ausliefern und mit einer **Sammelrechnung**
   über die Lieferscheine berechnen (Kapitel 18).

**Ohne Stückliste (übliche Praxis, solange keine Stücklisten gepflegt sind):** Der Kunde stellt
Material bei, das nicht eingebucht wird, und bestellt danach den gefertigten Artikel mit **seiner
Bestellartikelnummer**. Dann:

1. Den bestellten Artikel als **Fertigungsteil** mit Verkaufspreis und Lohnanteil anlegen und unter
   **Preise** → **Kundenartikelnummern** die Nummer des Kunden eintragen (siehe unten).
2. Die Bestellung des Kunden als **Auftrag** erfassen; die Artikelsuche findet den Artikel auch über
   die Nummer des Kunden.
3. Einen **Fertigungsauftrag ohne Stückliste** anlegen und fertigmelden (Kapitel 20): Der Artikel
   kommt ins Lager, Material wird nicht gebucht.
4. Aus dem Lager liefern – mit dem Lieferschein aus dem Auftrag oder einem **Sammellieferschein**
   über alle offenen Aufträge des Kunden (Kapitel 18). Vorgeschlagen wird höchstens der freie
   Bestand; der Rest bleibt offen.
5. Mit einer Rechnung bzw. Sammelrechnung über die Lieferscheine berechnen.

Noch nicht vorhanden: die Rücklieferung nicht verbrauchter Teile mit eigenem Lieferschein und eine
Auswertung von Schwund und Ausschuss je Kunde. Nicht verbrauchte Teile buchen Sie bis dahin mit
einer Abgabe aus.

![Artikelkarte einer Beistellung, Reiter Stammdaten mit Eigentümer (Kunde) und Lagerführung (Demodaten)](bilder/artikel-beistellung.jpg)

### Kundenartikelnummern

Viele Kunden bestellen mit **ihrer eigenen Artikelnummer**. Im Reiter **Preise** des Artikels steht
unter den Preisen der Abschnitt **Kundenartikelnummern**: je Kunde eine Nummer (Text, führende
Nullen bleiben erhalten). **Kundenartikelnummer hinzufügen**, Kunde wählen, Nummer eintragen,
**Speichern**. Je Kunde gibt es eine Nummer; dieselbe Nummer darf bei einem Kunden nur einmal
vorkommen, bei verschiedenen Kunden schon.

- **Suche:** In Angebot, Auftrag und Rechnung findet die Artikelsuche den Artikel auch über die
  Nummer des Kunden und zeigt sie als „Ihre Nr.“ an.
- **Belege:** Die Position zeigt unter der Artikelnummer „Ihre Art.-Nr. …“. Auf Angebot,
  Auftragsbestätigung, Lieferschein und Rechnung steht sie als „Ihre Art.-Nr.“, in der E-Rechnung
  als Artikelkennung des Käufers. Die Nummer wird beim Anlegen der Position übernommen; spätere
  Änderungen am Artikel ändern ausgegebene Belege nicht.
- Pflegen darf, wer Artikel bearbeiten darf; die übrigen Rollen sehen die Nummern nur.

![Artikel, Reiter Preise: Kundenartikelnummern zweier Kunden, eine mit führender Null (Demodaten)](bilder/artikel-kundennummern.jpg)

### Preise mit Material- und Lohnanteil

Im Reiter **Preise** stehen Verkaufspreise (je Preisgruppe oder Kunde, mit Gültigkeit und Staffel) und
Einkaufspreise (je Lieferant). Jeder **Verkaufspreis** – bei allen Artikelarten – kann
**Material- und Lohnanteil** tragen. Damit lässt sich später auf der Rechnung der **Lohnanteil**
(Arbeitsleistung) gesondert ausweisen, den Auftraggeber nach § 223 SGB IX auf die
Ausgleichsabgabe anrechnen können (Kapitel 18, „Lohnanteil“).

- Vier Felder: **Materialanteil %**, **Lohnanteil %**, **Materialanteil absolut** und
  **Lohnanteil absolut**. Sie geben **eines** ein; VAMIREO rechnet die übrigen drei aus.
  Material % + Lohn % = 100 % und Material + Lohn absolut = Preis.
- Beispiel: Preis 5,00 €, Lohnanteil 60 % → Lohnanteil 3,00 €, Materialanteil 40 % und 2,00 €.
  Beispiel absolut: Preis 4,99 €, Lohnanteil 1,25 € → 25,05 % Lohn, 74,95 % und 3,74 € Material.
- Die absoluten Anteile beziehen sich wie der Preis auf die **Preiseinheit** (z. B. je 100 Stk) und
  gelten je Preiszeile – also auch je Staffel und Gültigkeitszeitraum.
- Eingabe beim **Preis hinzufügen** (Preisart Verkauf) oder nachträglich mit **Anteile / Fibu** in
  der Zeile des Verkaufspreises. Alle Felder leeren entfernt die Anteile. Die Spalte **Material / Lohn**
  zeigt beide Anteile in % und in Euro.
- Abgewiesen werden Prozentwerte unter 0 oder über 100, ein Betrag über dem Preis und – bei einem
  Preis von 0 – ein Betrag (dann bitte in Prozent). Einkaufspreise haben keine Anteile.

**Welcher Verkaufspreis gilt?** Ein Verkaufspreis ohne Preisgruppe und ohne Kunde gilt für alle
Kunden („Standard“ in der Spalte Preisgruppe). Ein Preis mit **Preisgruppe** gilt für die Kunden,
denen diese Gruppe zugeordnet ist (Kapitel 12) – und, wenn die Gruppe als **Standard-Preisgruppe**
markiert ist, zusätzlich für alle Kunden **ohne** eigene Preisgruppe (Kapitel 21). Ein Preis mit
**Kunde** gilt nur für diesen Kunden. In der Auswahl der Preisgruppe steht bei der Standard-Gruppe
„(Standard: auch für Kunden ohne Preisgruppe)“. Wie Angebot, Auftrag und Rechnung daraus den Preis
ermitteln, steht in Kapitel 17, „Preise und Rechenweg“.

**Gegenkonto und Kostenstelle** (nur Verkaufspreise, optional): Für den späteren Export der
Rechnungen an die Finanzbuchhaltung wählen Sie am Verkaufspreis das **Gegenkonto** (Erlöskonto) und
die **Kostenstelle** aus – beim **Preis hinzufügen** oder nachträglich mit **Anteile / Fibu**. Zur
Auswahl stehen beim Gegenkonto die aktiven **Sachkonten** und bei der Kostenstelle die Kostenstellen
der aktiven **Arbeitsgruppen** (beides in Kapitel 21), angezeigt als „8400 – Erlöse 19 % USt“ bzw.
„0815 – Rösterei“. Andere Werte nimmt VAMIREO nicht an. Ein gespeicherter Wert bleibt erhalten und
wählbar, auch wenn sein Sachkonto oder seine Arbeitsgruppe später deaktiviert wird („nicht mehr
aktiv“). Fehlt ein Konto in der Liste, legt es die Lagerleitung oder ERP-Administration unter den
Sachkonten an. Die Spalte **Fibu** zeigt beide Angaben („Konto …“, „KSt …“). Eine Rechnung übernimmt beide
Angaben aus dem Verkaufspreis in ihre Positionen (Kapitel 18); auf dem Rechnungs-PDF erscheinen sie
nicht.

![Verkaufspreise mit Material- und Lohnanteil und Fibu-Angaben, „Anteile / Fibu“ einer Preiszeile geöffnet (Demodaten)](bilder/preis-anteile.jpg)

Recht: „Preise pflegen, auch Material- und Lohnanteil“ – standardmäßig Lagerleitung,
Auftragsbearbeitung und ERP-Administration.

## 8. Buchen

Oben wählen Sie die Art: **Einlagern**, **Auslagern**, **Umlagern** – mit Lagerleitung zusätzlich
**Anfangsbestand** und **Korrektur**.

1. **Artikel** suchen oder mit **Scannen** den QR-Code lesen. Hat der Artikel ein Produktfoto,
   zeigt VAMIREO es neben dem gewählten Artikel und in den Suchtreffern (Kapitel 7).
2. **Lagerplatz** wählen (beim Auslagern nur Plätze mit Bestand; beim Umlagern zusätzlich das Ziel).
3. **Menge** eingeben – in der Artikeleinheit oder in der Verpackung (z. B. 2 Sack = 120 kg). Zahlen
   mit Komma (1,5).
4. **Grund** wählen, optional **Referenz** (z. B. Lieferscheinnummer) und **Bemerkung**. Das
   Buchungsdatum darf in der Vergangenheit liegen, nicht in der Zukunft.
5. **Weiter** zeigt eine Zusammenfassung zum Prüfen – erst **Jetzt buchen** bucht.

![Einlagern von 2 Sack Rohkaffee: Zusammenfassung vor dem Buchen (Demodaten)](bilder/buchen-pruefen.jpg)

Danach sehen Sie die **Belegnummer** (z. B. LB-2026-00014). Von hier aus können Sie direkt
**Etiketten drucken** (beim Einlagern in Säcken oder Kartons wird ein Etikett je Stück vorgeschlagen).

**Chargenpflichtige Artikel** brauchen bei jeder Buchung eine Charge:

- **Zugang** (Einlagern, Anfangsbestand, Korrektur nach oben): **Neue Charge** – die Nummer vergibt
  VAMIREO (oder Sie tragen sie ein, wenn am Artikel „von Hand“ eingestellt ist), dazu optional
  Lieferantencharge, Ursprungsland, Herstellungsdatum und MHD – oder **Vorhandene Charge ergänzen**.
  Beim **Anfangsbestand** gibt es zusätzlich **Altbestand – Lieferantencharge unbekannt** für Ware,
  die schon vor VAMIREO im Lager lag.
- **Abgang** (Auslagern, Umlagern, Korrektur nach unten): Sie wählen die **Charge auf dem
  Lagerplatz**. VAMIREO schlägt sie nach der Entnahmestrategie des Artikels vor (FIFO oder FEFO).
  **Auslagern** ist nur aus **freigegebenen** Chargen möglich; Chargen in Quarantäne, gesperrte oder
  zurückgerufene lassen sich nur umlagern.
- Die Zusammenfassung und der fertige Beleg nennen die Charge. Nach einem Zugang öffnet
  **Chargenetiketten öffnen (PDF)** die Etiketten der Charge.

**Bio-Artikel und Biolager:** Einen Bio-Artikel können Sie nur in ein Biolager einlagern,
umlagern oder per Korrektur zubuchen; in ein Biolager nur Bio-Artikel. Bei einem unpassenden
Lagerplatz weist VAMIREO die Buchung ab und nennt Artikel und Lager. Sperrlager, Ausschuss und
Produktionslager sind ausgenommen (Kapitel 13).

**Hinweise:** Ein Minusbestand ist nicht möglich. Ein Doppelklick oder ein Funkloch führt nicht zu
einer doppelten Buchung. Sperrlager und Ausschuss zählen nicht als verfügbar. Für
**Fertigungsaufträge reservierte** Mengen lassen sich nicht auslagern oder umlagern (Kapitel 20);
die Meldung nennt, wie viel frei ist. Nach jeder Buchung
prüft VAMIREO bei Einkaufsteilen den Bestellbedarf (Kapitel 16).

**Inventur:** Während einer laufenden Inventur sind deren Lager für alle Buchungen gesperrt; die
Meldung nennt die Inventur (Kapitel 10).

Lieferungen zu einer **Bestellung** buchen Sie nicht hier, sondern unter **Wareneingang** – nur dann
werden die offene Bestellmenge und der Lieferschein mitgeführt.

**Storno:** Gebuchte Belege werden nie geändert, sondern durch eine Gegenbuchung storniert. Eigene
Buchungen können Sie am selben Tag stornieren, danach die Lagerleitung.

## 9. Bestände

Bestand je Artikel und Lager mit **Verfügbar** (ohne Sperrlager, Ausschuss, nicht freigegebene
Chargen und für Fertigungsaufträge reservierte Mengen) und Mindestbestand.
Filter: Suche (auch per **Scannen**), Lager, **Nur unter Mindestbestand**.

- **Als PDF drucken** – die Bestandsliste mit den gewählten Filtern.
- **Etiketten** – Etiketten für die angezeigten Artikel.

![Bestände mit Artikeln unter Mindestbestand (Demodaten)](bilder/bestaende.jpg)

## 10. Bewegungen und Inventur

Das Bewegungsjournal mit Filtern (Zeitraum, Lager, Art, nur eigene), **CSV-Export** (mit Spalte
„Charge“) und – soweit erlaubt – **Stornieren**. Ein Storno bucht dieselbe Charge zurück. Belege aus
einem Wareneingang zu einer Bestellung werden nicht hier, sondern unter **Wareneingang** storniert,
damit die Bestellung stimmt; ebenso werden Belege der Art **Fertigung** im Fertigungsauftrag
storniert (Kapitel 20).

### Inventur

Unter **Lager & Buchungen → Inventur** zählen Sie die Bestände zu einem **Stichtag** und gleichen
das Lager an das Gezählte an. Ablauf: **Vorbereitet → Zählung läuft → Zur Prüfung → Gebucht**.

![Inventurliste mit einer gebuchten Teilinventur und einer laufenden Vollinventur (Demodaten)](bilder/inventur-liste.jpg)

**Arten:**

- **Vollinventur** – alle Bestände der gewählten Lager, dazu Plätze, auf denen ein Artikel ohne
  Charge geführt wird, auch wenn sein Bestand gerade 0 ist (dort mit 0 bestätigen oder die
  gefundene Menge eintragen).
- **Teilinventur** – nur Artikel bestimmter **Artikelgruppen** (z. B. Verpackung).
- **Erstinventur** – für den Start mit leeren Lagern: Die Liste enthält alle bestandsgeführten
  Artikel auf dem Standardplatz, das Gezählte wird als **Anfangsbestand** gebucht. Sie geht nur,
  wenn die Lager noch keinen Bestand haben.

**1. Anlegen.** **Neue Inventur**, dann Art, Stichtag (nicht in der Zukunft), Lager, bei der
Teilinventur die Artikelgruppen und optional „Verantwortlich“ (z. B. Zählteams). Recht: „Inventur
durchführen“ (Lager, Lagerleitung, ERP-Administration) – nur in Lagern, die Sie sehen.

![Neue Teilinventur für das Fertigwarenlager, Artikelgruppe Kaffee (Demodaten)](bilder/inventur-anlegen.jpg)

**2. Zählung starten.** VAMIREO hält jetzt die Buchbestände je Artikel, Lagerplatz und Charge fest
und **sperrt die Lager für alle anderen Buchungen** – auch Wareneingang, Lieferschein und
Fertigung –, bis die Inventur gebucht oder abgebrochen ist. Planen Sie die Zählung deshalb in einer
ruhigen Zeit. Je Lager gibt es eine **Inventurliste (PDF)** zum Mitnehmen: ohne Buchbestand, mit
Feldern für die gezählte Menge, freien Zeilen für **Funde** und Unterschriften.

![Inventurliste zum Ausdrucken: Positionen ohne Buchbestand, Zeilen für Funde, Unterschriften (Demodaten)](bilder/inventurliste-pdf.jpg)

**3. Mengen erfassen** – am PC oder direkt am Telefon bzw. Tablet:

- Suchen Sie nach Artikelnummer, Barcode, Charge oder Bezeichnung oder **scannen** Sie den QR-Code.
  „Nur noch nicht gezählte“ blendet Erledigtes aus.
- Tragen Sie die **tatsächlich vorhandene Menge** ein – in der Artikeleinheit oder in der
  Verpackung (z. B. Sack). Leere Plätze bestätigen Sie mit **0**. Der Buchbestand wird hier
  bewusst nicht angezeigt.
- Mit **Ändern** korrigieren Sie eine Eingabe. Haben zwei Personen dieselbe Position gleichzeitig
  erfasst, gilt die erste Eingabe; die zweite bekommt einen Hinweis und prüft nach dem Neuladen.
- **Fund hinzufügen** – Ware, die nicht auf der Liste steht (anderer Platz, andere Charge): Artikel,
  Lagerplatz, Menge und bei chargenpflichtigen Artikeln die Charge oder **Neue Charge anlegen**.
- **Chargenpflichtige Artikel ohne Charge** (z. B. in der Erstinventur): Position mit 0 bestätigen
  und die Ware je Charge als Fund erfassen.
- Der **Kommentar** ist freiwillig. Abweichungen ab **5 %** (einstellbar, Kapitel 21) – bei
  Buchbestand 0 jede Abweichung – sind in der Prüfung als **auffällig** markiert. Ist in den
  Einstellungen „Kommentar bei auffälligen Abweichungen verlangen“ eingeschaltet, braucht jede
  auffällige Position einen Kommentar; die Prüfung zeigt dann „Kommentar fehlt“.

![Mengen erfassen am Bildschirm: Hinweis auf die Sperre, noch offene Positionen, Suche und Scannen (Demodaten)](bilder/inventur-zaehlung.jpg)

**4. Zur Prüfung übergeben**, sobald alle Positionen gezählt sind (und, wenn die Kommentarpflicht
eingeschaltet ist, alle auffälligen Abweichungen kommentiert).

**5. Prüfen** (Recht „Inventur freigeben und buchen“, Lagerleitung und ERP-Administration): Die
**Differenzliste** zeigt Buchbestand, Gezählt, Differenz, Wert und Kommentar; „Nur Positionen mit
Differenz“ blendet den Rest aus. Unplausible Positionen markieren Sie und wählen **Nachzählung
anfordern** – die Inventur geht dann zurück in die Zählung, nur diese Positionen sind neu zu zählen.

**6. Freigeben und buchen.** Es gilt das **Vier-Augen-Prinzip**: Wer in dieser Inventur gezählt
hat, darf sie nicht selbst freigeben. VAMIREO bucht genau die Differenzen als Buchungsart
**Inventurdifferenz** (Erstinventur: **Anfangsbestand**), schreibt den **Inventurbericht** als PDF
mit Prüfsumme (SHA-256) fest und hebt die Sperre auf. Der Bericht steht danach als PDF und CSV
bereit; die Buchungen erscheinen im Bewegungsjournal.

![Gebuchte Teilinventur: Bericht als PDF und CSV, Differenzen mit Wert und Kommentar (Demodaten)](bilder/inventur-ergebnis.jpg)

![Inventurbericht: Buchbestand, Gezählt, Differenz, Wert und Kommentar je Lager (Demodaten)](bilder/inventurbericht-pdf.jpg)

**Werte** sind **Hinweiswerte**, keine Bilanzbewertung: gezählte Menge × letzter Einstandspreis
(Preis der letzten eingegangenen Bestellung bis zum Stichtag, sonst der gültige Einkaufspreis).
Die Bewertung für den Jahresabschluss macht die Buchhaltung.

**Abbrechen:** Eine vorbereitete Inventur kann abbrechen, wer sie durchführen darf; eine laufende
oder zur Prüfung liegende nur mit dem Recht zum Freigeben. Es wird nichts gebucht, die Sperre endet.

## 11. Stücklisten

Stücklisten beschreiben, woraus ein Fertigungs- oder Halbfertigteil besteht.

- Jede Stückliste hat **Versionen** mit dem Status **Entwurf**, **Freigegeben** oder **Veraltet**. Je
  Artikel gilt genau eine freigegebene Version. Freigegebene Versionen sind unveränderlich – für
  Änderungen **Neue Version anlegen**.
- Im Entwurf pflegen Sie die **Bezugsmenge** und die **Komponenten** mit Menge, Einheit (auch z. B. g
  statt kg) und **Ausschuss %** (Zuschlag: Bedarf = Menge × (1 + Ausschuss / 100)).
- **Freigeben** darf standardmäßig die Lagerleitung. Kreisbezüge (A enthält B enthält A) werden
  abgewiesen.
- **Bedarf berechnen:** Menge eingeben – VAMIREO löst alle Stufen auf und zeigt je Artikel Bedarf,
  verfügbaren Bestand aus Ihren Lagern (ohne Reservierungen), Fehlmenge und Vorschlag (beschaffen
  oder fertigen). Gefertigt wird über einen Fertigungsauftrag (Kapitel 20). Mit
  **Vorhandene Halbfertigteile verwenden** werden vorhandene Zwischenprodukte zuerst eingeplant.

![Stückliste mit Bedarfsrechnung (Demodaten)](bilder/stueckliste-bedarf.jpg)

## 12. Kunden & Lieferanten

Liste mit Suche und Filter (Kunden/Lieferanten). Ein Klick auf die Nummer öffnet die Karte des
Kunden bzw. Lieferanten. Unter der Überschrift steht, ob es ein Kunde, ein Lieferant oder beides
ist. Die Karte ist in vier Reiter gegliedert; die Reiter **Lieferanschriften** und
**Ansprechpartner** zeigen in Klammern, wie viele Einträge es gibt. Mit der Maus oder – wenn ein
Reiter markiert ist – mit den Pfeiltasten wechseln Sie zwischen den Reitern.

**Warenwirtschaft** enthält die Hauptdaten:

- **Stammdaten:** Partnernummer, Name / Firma, Name 2 und 3, die Häkchen **Kunde** und
  **Lieferant** sowie **Aktiv**.
- **Anschrift** mit Ortsteil und **Kontakt** (Telefon, E-Mail, Ansprechpartner als Freitext).
- **Konditionen** (Zahlungsbedingung, Versandbedingung, Zahlungsart) – diese werden nur aus einer
  zentral gepflegten Liste ausgewählt.
- Bei Kunden der Bereich **Verkauf:** **Preisausweis** (netto zzgl. USt. für Geschäftskunden oder
  brutto inkl. USt. für Privat- und Endkunden), **Preisgruppe** für Verkaufspreise und ein
  **Standardrabatt** in %, der auf neuen Angeboten vorgeschlagen wird. Ohne eigene Preisgruppe gelten
  für den Kunden die Preise der **Standard-Preisgruppe** (in der Auswahl als „– keine – (Standard: …)“
  angezeigt).
- **Bemerkung** (keine Angaben über Klienten).

![Karte eines Kunden, Reiter Warenwirtschaft (Demodaten)](bilder/kunde-warenwirtschaft.jpg)

Im Reiter **Rechnungsanschrift** tragen Sie unter **Abweichende Rechnungsanschrift** eine Anschrift
ein, an die Rechnungen, Gutschriften und Stornorechnungen gehen sollen (z. B. die Buchhaltung des
Kunden). Sobald ein Feld ausgefüllt ist, sind Name, Postleitzahl und Ort Pflicht. Bleibt der
Bereich leer, gilt die Anschrift aus dem Reiter Warenwirtschaft. Rechts daneben zeigt VAMIREO, an
welche Anschrift Rechnungen gehen. Angebote, Aufträge und Lieferscheine nutzen weiterhin die
Anschrift des Kunden bzw. die Lieferanschrift.

Unter **E-Rechnung** steht die **Leitweg-ID** – nur für öffentliche Auftraggeber (Behörden,
Kommunen), die Rechnungen als XRechnung verlangen. VAMIREO prüft Aufbau und Prüfziffer (z. B.
`04011000-12345-03`). Mit Leitweg-ID entsteht beim Ausgeben einer Rechnung zusätzlich eine XRechnung
(Kapitel 18).

Bei Kunden steht darunter unter **Finanzbuchhaltung** das **Debitorenkonto** – die Nummer des
Kunden in der Fibu (nur Ziffern, eine Stelle mehr als die Sachkontenlänge, z. B. `10001`). Ohne
Debitorenkonto werden Rechnungen dieses Kunden nicht an die Fibu exportiert (Kapitel 18,
Fibu-Export). Im CSV-Import heißt die Spalte „Debitorenkonto“.

![Kunde mit abweichender Rechnungsanschrift und Leitweg-ID (Demodaten)](bilder/kunde-rechnungsanschrift.jpg)

**Speichern** gibt es in den Reitern Warenwirtschaft und Rechnungsanschrift; es sichert beide
Reiter zusammen. Eingaben bleiben beim Wechsel zwischen den Reitern erhalten. Solange etwas nicht
gespeichert ist, steht neben der Schaltfläche „Ungespeicherte Änderungen“, in den anderen Reitern
erscheint ein Hinweis. Wer nur lesen darf, sieht alle Reiter ohne Schaltflächen.

Den Reiter **Lieferanschriften** gibt es nur bei Kunden: z. B. Filiale oder Lager des Kunden, mit
Bezeichnung, Name, Anschrift und Bemerkung (z. B. Anlieferzeiten). Die **Standard-Lieferanschrift**
wird in neuen Aufträgen vorgeschlagen; ohne Lieferanschrift wird an die Anschrift des Kunden
geliefert. Nicht mehr genutzte Anschriften setzen Sie auf inaktiv – sie bleiben in alten Aufträgen
erhalten.

![Reiter Lieferanschriften eines Kunden (Demodaten)](bilder/kunde-lieferanschriften.jpg)

Im Reiter **Ansprechpartner** pflegen Sie beliebig viele Personen mit Anrede, Name, Funktion,
Telefon und E-Mail. Der **Standard-Ansprechpartner** wird auf neuen Belegen vorgeschlagen.
Lieferanschriften und Ansprechpartner stehen jeweils in einer Tabelle; **Ändern** öffnet den
Eintrag.

Bei einem **neuen Partner** füllen Sie zuerst den Reiter Warenwirtschaft aus und wählen **Partner
anlegen**. Die Karte bleibt danach geöffnet, sodass Sie gleich Lieferanschriften und
Ansprechpartner erfassen können.

## 13. Lager

Standorte, Lager und Lagerplätze. Pflege durch die ERP-Administration. Die Maske ist wie die Karten
der Kunden und Artikel in **Reiter** gegliedert; mit den Pfeiltasten wechseln Sie zwischen ihnen.

| Reiter | Inhalt |
| --- | --- |
| **Lagerübersicht** | Standorte mit ihren Lagern: Lagerart, Abzeichen „Freilager“ und „Biolager“, Lagerplätze (Standardplatz markiert, inaktive Plätze blass) und Status; je Lager **Bearbeiten**, **Lagerplätze** und **Deaktivieren** |
| **Freilager** | Kennzeichnung als Freilager mit Aktenzeichen, Hauptzollamt und „gültig ab“ |
| **Standort** | Liste der Standorte mit Fachbereich, Anzahl Lager und Status, **Umbenennen**; darunter **Standort anlegen** (Name, Fachbereich optional) |
| **Lager anlegen** | Standort (nur aktive), Kürzel, Bezeichnung, Lagerart und Ankreuzfeld „Biolager“ |
| **Lagerplätze** | Lager wählen, Plätze ändern, **Als Standard** setzen, deaktivieren und neue Plätze anlegen |

Wer Lager nicht verwalten darf (z. B. die Lager-Rolle), sieht keine Reiter, sondern nur die
Übersicht **Meine Lager** mit den zugeordneten Lagern. Den Reiter **Freilager** sieht nur, wer
Freilager kennzeichnen darf; die übrigen Reiter nur die ERP-Administration. Auch der Server prüft
diese Rechte bei jeder Änderung.

**Bearbeiten** öffnet in der Zeile des Lagers Kürzel, Bezeichnung, Lagerart und das Kennzeichen
„Biolager“. Das Kürzel lässt sich nur ändern, solange auf das Lager nichts gebucht ist; ein Lager
mit Bestand lässt sich nicht deaktivieren.

![Reiter Standort mit der Liste der Standorte und dem Formular „Standort anlegen“ (Demodaten)](bilder/lager-standort.jpg)

### Lager anlegen

Wählen Sie den Standort, vergeben Sie ein **Kürzel** (z. B. ROH, FW-1) und eine **Bezeichnung** und
wählen Sie die **Lagerart**. Bestände im Sperrlager und im Ausschuss zählen nicht als verfügbar.
Jedes neue Lager erhält den Lagerplatz **STANDARD**; weitere Plätze legen Sie im Reiter
**Lagerplätze** an.

![Reiter Lager anlegen mit Standort, Kürzel, Bezeichnung, Lagerart und Biolager (Demodaten)](bilder/lager-anlegen.jpg)

### Lagerplätze

Den Reiter öffnen Sie direkt oder mit **Lagerplätze** in der Zeile eines Lagers – dann ist das
Lager schon gewählt. Je Platz ändern Sie **Kürzel** und **Bezeichnung** und sichern mit
**Speichern**; das Kürzel bleibt, sobald der Platz auf Belegen steht. **Als Standard** macht einen
aktiven Platz zum Standardplatz des Lagers; die Buchungsmasken zeigen ihn mit dem Zusatz
„(Standard)“. Der Standardplatz lässt sich nicht deaktivieren, andere Plätze nur ohne Bestand. Unter **Lagerplatz anlegen** erfassen Sie einen neuen Platz (z. B. A-01) mit optionaler
Bezeichnung.

![Reiter Lagerplätze für das Rohwarenlager ROH mit Standardplatz, Regalplätzen und neuem Platz (Demodaten)](bilder/lager-plaetze.jpg)

### Freilager

Lager, für die das Hauptzollamt ein **Freilager** bestätigt hat, tragen die Kennzeichnung
„Freilager“. Kaffee darin ist unversteuert; die Kaffeesteuer entsteht erst beim Verkauf. Die
Kennzeichnung setzt die ERP-Administration im Reiter **Freilager**: Lager wählen, „Dieses Lager ist
ein Freilager“ ankreuzen und Aktenzeichen, Hauptzollamt und „gültig ab“ angeben – nie rückwirkend,
jede Änderung wird protokolliert.

### Biolager

Ein Lager mit dem Kennzeichen **Biolager** nimmt nur Bio-Artikel auf, und Bio-Artikel (Kapitel 7)
kommen nur in ein Biolager. Das Kennzeichen setzt die ERP-Administration im Reiter **Lager anlegen**
oder mit **Bearbeiten** in der Lagerübersicht; die Übersicht zeigt es als Abzeichen **Biolager**
neben der Lagerart.

Geprüft wird jedes **Einlagern**:

- Anfangsbestand, Einlagern und Wareneingang zu einer Bestellung,
- Korrektur nach oben,
- Umlagern – maßgeblich ist das Ziel; das gilt auch für die Freigabe von Retouren und Chargen aus
  dem Sperrlager.

**Ausgenommen** sind Lager der Art **Sperrlager**, **Ausschuss** und **Produktion**: Ein Bio-Artikel
darf also zur Prüfung ins Sperrlager und kommt von dort nur in ein Biolager zurück. Auslagern,
Fertigung, Lieferung, Retoure und Storno werden nicht geprüft – Produktion und Versand sind nicht
betroffen.

Wird das Kennzeichen geändert, obwohl im Lager Bestand liegt, der danach nicht mehr passt, bleibt
der Bestand; VAMIREO nennt nach dem Speichern die betroffenen Artikel. Neue Lager sind zunächst
kein Biolager.

![Reiter Lagerübersicht mit dem Biolager BIO neben Rohwaren-, Sperr- und Ausschusslager (Demodaten)](bilder/lager-biolager.jpg)

Gebuchte Lagerbelege sind auch in der Datenbank gegen Ändern und Löschen gesperrt; Korrekturen gehen
nur über einen Storno.

## 14. Kamera-Scan

Neben Artikelfeldern (Buchen, Artikelsuche, Bestände, Stücklisten, Artikelnummer und Barcode) finden
Sie **Scannen**:

1. **Scannen** antippen – beim ersten Mal fragt das Gerät, ob die Kamera erlaubt werden darf.
2. Den QR-Code eines VAMIREO-Etiketts in den Rahmen halten.
3. Der Artikel wird automatisch übernommen.

Gelesen werden QR-Codes auf iPhone und Android. Die Bilder bleiben auf dem Gerät. Die Kamera
funktioniert nur, wenn VAMIREO über eine sichere Verbindung (https) aufgerufen wird.

## 15. Etiketten drucken

Etiketten enthalten den QR-Code mit der Artikelnummer, die Artikelnummer sowie Bezeichnung 1 und 2.
Sie drucken sie aus der Artikelkarte (ein Artikel), aus der **Artikelliste** für alle angekreuzten
Artikel, aus **Bestände** für die angezeigten Artikel oder direkt nach dem Einlagern.

1. **Format** wählen: A4-Bogen 3 × 8 (70 × 37 mm), A4-Bogen 2 × 4 (105 × 74 mm),
   Etikettendrucker 100 × 50 mm oder ein **Kartonetikett mit Foto** (siehe unten).
2. Bei Bögen: **Beginnen bei Etikett** – für angebrochene Bögen.
3. **Anzahl** je Artikel eintragen (vorbelegt 1; 0 lässt einen Artikel weg).
4. **PDF öffnen und drucken**.

Bei mehreren Artikeln wählen Sie das Format nur einmal – alle Artikel werden auf dieselbe
Etikettenart gedruckt. Je Druck sind höchstens 100 Artikel und 1.000 Etiketten möglich; bei mehr
Artikeln drucken Sie in mehreren Durchgängen. Etiketten für Chargen beschreibt Kapitel 19.

![Etikett drucken aus der Artikelkarte (Demodaten)](bilder/etiketten.jpg)

![Mehrere Artikel in der Artikelliste angekreuzt, Etiketten in einem Durchgang (Demodaten)](bilder/artikel-etiketten.jpg)

**Kartonetikett mit Foto:** Für Kartons und Gebinde gibt es größere Etiketten mit **Artikelnummer**
(groß), **QR-Code**, dem **Hauptfoto** des Artikels und **Bezeichnung 1 und 2**. Formate:

- **A6 (105 × 148 mm)** für den Etikettendrucker,
- **100 × 150 mm** für den Etikettendrucker,
- **A4-Bogen 2 × 2** mit vier Etiketten in A6.

Artikel ohne Foto erhalten das Etikett ohne Bild; die Bezeichnungen rücken dann unter den
QR-Code. Kartonetiketten gibt es nur für Artikel, nicht für Chargen.

![Etikett drucken aus der Artikelkarte mit dem Format Kartonetikett mit Foto, A6 (Demodaten)](bilder/etikett-karton.jpg)

![Kartonetikett A6 eines Geschenksets mit Artikelnummer, QR-Code, Hauptfoto und Bezeichnungen (Demodaten)](bilder/kartonetikett-pdf.jpg)

> Drucken Sie mit **„Tatsächliche Größe“ bzw. 100 %**, nicht „An Seite anpassen“ – sonst sitzen die
> Etiketten versetzt.

## 16. Einkauf

Der Einkauf führt von den Lieferantenkonditionen über den Bestellvorschlag und die Bestellung bis zum
Wareneingang. Im Menü steht er unter **Einkauf** (aufklappbar) mit **Bestellungen**,
**Bestellvorschläge** und **Wareneingang**. Bestellungen entstehen aus einem Vorschlag oder **ohne
Vorschlag** (siehe unten).

### Lieferanten und Preisstaffeln pflegen

In der Artikelkarte eines Einkaufsteils, Reiter **Einkauf** (Bereich **Lieferanten (Einkauf)**):

- **Lieferant zuordnen** mit **Gültig ab** und optional **Gültig bis** – beide Tage zählen noch zur
  Gültigkeit. Ein Enddatum vor dem Startdatum ist nicht möglich.
- **Bevorzugter Lieferant** ankreuzen, wenn mehrere Lieferanten gleichzeitig gültig sind.
- **Wiederbeschaffungszeit** in Arbeitstagen (Montag bis Freitag). Daraus ergibt sich der erwartete
  Liefertermin: Bestelldatum plus diese Arbeitstage. Feiertage werden noch nicht berücksichtigt.

Den **Steuersatz** (Umsatzsteuer, z. B. Regelsatz 19 % oder ermäßigt 7 %) wählen Sie in den
Stammdaten des Artikels. Er wird auf der Bestellung angedruckt; ohne Steuersatz bleibt ein Vorschlag
zur Klärung offen.

Die **Preisstaffeln** pflegen Sie unter **Preise** → Einkauf je Lieferant: **Preis**, **Währung**,
**Preiseinheit** (Preis je … Stück), **Ab Menge** und Gültigkeit. Für eine Bestellung gilt die am
Bestelldatum gültige Staffel mit der höchsten Mindestmenge, die die Bestellmenge erreicht. Beispiel:
Staffeln ab 1 und ab 10 Stück, bestellt werden 17 Stück – es gilt die Staffel ab 10 Stück.

Recht: Lieferanten pflegen „Lieferanten der Einkaufsteile pflegen“ (standardmäßig Lagerleitung und
ERP-Administration), Preise „Preise pflegen“ (zusätzlich Auftragsbearbeitung, Kapitel 7).

### Bestellvorschläge

Nach jeder Lagerbuchung, Auftragsänderung und Rückmeldung rechnet VAMIREO den Bedarf aller
Einkaufsteile und des **Verbrauchsmaterials** neu – zusammen mit den Fertigungsvorschlägen über alle
Stufen der Stücklisten (Kapitel 20):

- **Ermittelter Bestand** = Lagerbestand (alle Lager ohne Sperrlager und Ausschuss; Ware in
  Quarantäne zählt mit, weil sie nach der Prüfung in der Regel frei wird) **plus** die noch nicht
  gelieferten Mengen bereits erstellter Bestellungen **minus** der **Bedarf**. Offene Vorschläge und
  stornierte Restmengen zählen nicht mit.
- **Bedarf** entsteht aus der **offenen Menge** bestätigter **Kundenaufträge** (bestellt minus
  gebuchte Lieferscheine minus gestrichene Reste; Kapitel 18), aus dem noch nicht verbrauchten Material offener
  **Fertigungsaufträge** und aus den Stücklisten der **Fertigungsvorschläge** (Sekundärbedarf).
- Liegt der ermittelte Bestand **unter dem Mindestbestand** oder **unter 0**, entsteht ein Vorschlag
  (oder der offene Vorschlag wird aktualisiert). **Vorgeschlagene Menge** = Zielbestand
  (Sollbestand) minus ermittelter Bestand, dann **Mindestlos und Rundung** (Kapitel 7). Ohne
  Zielbestand wird bei echtem Bedarf bis zum Mindestbestand bzw. bis 0 aufgefüllt. Beispiel: Bestand
  8, Mindestbestand 10, Zielbestand 25 → Vorschlag über 17 Stück.
- Auch ein Einkaufsteil **ohne eigenen Mindestbestand** bekommt einen Vorschlag, sobald die
  Stücklistenauflösung oder ein Kundenauftrag mehr braucht als vorhanden ist.
- Entfällt der Bedarf, wird der offene Vorschlag automatisch als **erledigt** geschlossen. Genau auf
  dem Mindestbestand entsteht kein Vorschlag.
- Je Artikel gibt es höchstens einen offenen Vorschlag.

Die Maske **Bestellvorschläge** zeigt Lagerbestand, offen bestellt, **Bedarf**, ermittelten Bestand,
Mindest- und Zielbestand, die vorgeschlagene Menge, Lieferant, Preis und Liefertermin. Unter jeder
Zeile steht **Bedarf aus:** – woher der Bedarf kommt (z. B. „Stückliste von 200010 Röstkaffee
(40,104 kg) · Mindestbestand 60 kg“) – sowie Mindestlos und Rundung. **Bedarf prüfen** rechnet alles
auf einmal neu (z. B. nach einem CSV-Import).

![Bestellvorschlag für Geschenkkartons aus einem Fertigungsauftrag und dem Mindestbestand (Demodaten)](bilder/bestellvorschlag-herkunft.jpg)

![Bestellvorschläge: oben bereit zur Freigabe, unten mit Klärungsbedarf – kein Lieferant zugeordnet (Demodaten)](bilder/einkauf-vorschlaege.jpg)

**Klärungsbedarf** steht rot unter dem Vorschlag; die Freigabe bleibt dann gesperrt. Gründe sind
z. B.: kein gültiger Lieferant (ein abgelaufener Lieferant wird nie gewählt), mehrere gültige
Lieferanten ohne eindeutig bevorzugten, kein oder kein eindeutiger Preis, kein Zielbestand, kein
Steuersatz am Artikel. Bei
mehreren gültigen Lieferanten wählen Sie den Lieferanten direkt in der Zeile aus.

**Menge ändern:** Mit dem Recht zur Freigabe steht in der Spalte **Vorschlag** ein Eingabefeld. Leer
bedeutet „berechnete Menge“ (steht grau im Feld). Tragen Sie eine andere Menge ein und verlassen das
Feld (oder drücken Enter), wird sie gespeichert; darunter steht „von Hand · berechnet …“ und
**zurücksetzen**. Der Preis folgt der Staffel für die eingetragene Menge. Die Handmenge bleibt bei
späteren Bedarfsprüfungen erhalten, bis der Vorschlag freigegeben oder erledigt ist. Ist am Artikel
kein Zielbestand gepflegt, macht eine Handmenge den Vorschlag freigabefähig.

**Freigeben** (standardmäßig Lagerleitung) prüft Bedarf und Konditionen noch einmal. Hat sich seit der
Anzeige etwas Entscheidendes geändert (z. B. Menge oder Preis), zeigt VAMIREO die Änderungen an; mit
**Mit neuen Werten freigeben** bestätigen Sie. Die Freigabe erzeugt die **Bestellung** (z. B.
BE-2026-00001) – sie versendet noch nichts. Mehrfaches Klicken erzeugt keine zweite Bestellung.

### Bestellung ohne Vorschlag

Unter **Bestellungen** → **+ Neue Bestellung** wählen Sie den Lieferanten und legen einen
**Entwurf** an (Nummer z. B. BE-2026-00012). Im Entwurf:

- **Artikel hinzufügen** (Suche oder Scannen), je Position **Menge**, optional **Einzelpreis** und
  **Liefertermin**, mit ✕ entfernen.
- Ein leeres Preisfeld bedeutet **Lieferantenpreis** aus der Staffel des Lieferanten (grau im Feld,
  darunter „Lieferantenpreis“). Ein eingetragener Preis gilt fest („von Hand“), z. B. für ein
  Sonderangebot.
- Auch Artikel, die diesem Lieferanten **nicht zugeordnet** sind, sind erlaubt (Hinweis unter dem
  Artikel); sie brauchen einen Preis von Hand und einen Liefertermin.
- Ohne eigenen Liefertermin gilt Bestelldatum plus Wiederbeschaffungszeit des Lieferanten.
- **Speichern** – Lieferantenpreise und Termine erscheinen nach dem Speichern. Fehlt etwas (Preis,
  Liefertermin, Steuersatz am Artikel), steht es rot an der Position; **Freigeben** ist dann gesperrt.
- **Freigeben** schreibt Bestelldatum, Preise, Steuersätze, Konditionen und Anschriften fest – danach
  geht es weiter wie bei jeder Bestellung (PDF, E-Mail, Wareneingang). **Entwurf löschen** ist nur vor
  der Freigabe möglich.

![Bestellentwurf: Lieferantenpreis und Liefertermin aus der Wiederbeschaffungszeit (Demodaten)](bilder/einkauf-bestellung-entwurf.jpg)

Ein Entwurf zählt noch **nicht** als offen bestellt; erst nach der Freigabe verringert er den Bedarf
und schließt passende Bestellvorschläge. Entwürfe stehen in der Liste unter „offene Bestellungen und
Entwürfe“ oder „nur Entwürfe“. Recht: wie die Freigabe von Vorschlägen (standardmäßig Lagerleitung).

### Bestellungen ausgeben

Unter **Bestellungen** sehen Sie offene oder alle Bestellungen mit Status (Entwurf, Bestellt,
Teilweise geliefert, Vollständig geliefert, Abgeschlossen) und Versandstand. In der Bestellung:

![Eine teilweise gelieferte Bestellung mit Konditionen, Steuersatz und Formularwahl (Demodaten)](bilder/einkauf-bestellung.jpg)

- Preis, Preiseinheit, Währung und Steuersatz sind bei der Freigabe **festgeschrieben** – spätere Preisänderungen
  ändern die Bestellung nicht.
- Den **erwarteten Liefertermin** einer offenen Position können Sie ändern und mit **Übernehmen**
  speichern.
- **PDF öffnen und drucken** – die Bestellung als **Geschäftsbrief** wie Angebot und Rechnung (DIN
  5008): Briefkopf, Absenderzeile und Fußzeile mit Bankverbindung aus den **Firmendaten für Belege**
  (Kapitel 21), der Lieferant im Anschriftfeld und rechts der Infoblock mit Bestell-Nr., Datum,
  Lieferanten-Nr., **Erstellt von** sowie Telefon und E-Mail der Firma. „Erstellt von“ ist immer die
  angemeldete Person, die das PDF erzeugt. Darunter die Bemerkung der Bestellung und je Position
  Artikel (mit der Artikelnummer des Lieferanten und dem Liefertermin), Menge, Einheit, Preis,
  **Steuersatz** und Gesamtpreis. Es folgen Summe netto, die Umsatzsteuer je Steuersatz und der
  Gesamtbetrag (kaufmännisch auf Cent gerundet; Bruttopreise werden herausgerechnet; bei mehreren
  Währungen je Währung), dann Lieferadresse, **Zahlungsbedingung**, **Lieferbedingung**, Zahlungsart
  und die Bitte, die Bestellnummer auf Lieferschein und Rechnung anzugeben. Das PDF entsteht bei jedem
  Öffnen neu – auch ältere Bestellungen erscheinen so im aktuellen Layout.
- **Formular** – Statt des Briefkopfs aus den Firmendaten kann die Bestellung auf eigenem Briefpapier
  stehen (Belegart „Bestellung“, siehe „Formulare für Belege“ in Kapitel 21). Die Auswahl steht im
  Entwurf und in der freigegebenen Bestellung unter den Konditionen und wird sofort gespeichert; ist
  Ihnen genau ein Formular zugeordnet, wird es bei der Anlage vorgeschlagen. Wählen darf, wer
  Bestellungen freigeben darf; alle anderen sehen nur, welches Formular gilt.

![Bestellung als Geschäftsbrief mit Briefkopf aus den Firmendaten, Seite 1 (Demodaten)](bilder/bestellung-pdf.jpg)
- Zahlungsbedingung, Lieferbedingung (die Versandbedingung des Lieferanten) und Zahlungsart werden
  bei der Freigabe aus dem Lieferanten übernommen, der Steuersatz aus dem Artikel. Spätere Änderungen
  an Lieferant, Artikel oder Katalog ändern die Bestellung nicht.
- **Per E-Mail senden** – an die E-Mail-Adresse des Lieferanten (eine abweichende Adresse ist möglich),
  mit der Bestellung als PDF im Anhang.
- Das **Protokoll der Ausgabe** führt PDF-Ausgaben und E-Mail-Versand getrennt. Eine PDF-Ausgabe gilt
  nicht als Versand. Schlägt der Versand fehl, steht dort **Fehler** mit dem Grund, und der Knopf heißt
  **Versand erneut versuchen**.
- **Restmenge stornieren** schließt eine Bestellung, deren Rest nicht mehr kommt. Die stornierte Menge
  zählt danach nicht mehr als bestellt.

Recht: „Bestellungen als PDF ausgeben und per E-Mail senden“ (standardmäßig Lagerleitung). Der
E-Mail-Versand braucht einen eingerichteten Mailserver.

### Wareneingang

1. Unter **Wareneingang** die **offene Bestellung** wählen (oder in der Bestellung **Wareneingang
   erfassen**).
2. Je Position sehen Sie **bestellt**, **bereits gebucht** und **offen**.
3. **Lieferdatum** und **Lieferscheinnummer** eintragen.
4. Je Position die **eingegangene Menge** und den **Lagerplatz** eintragen (vorgeschlagen wird der
   Platz, auf dem der Artikel schon liegt). Teillieferungen sind möglich; eine Menge über der offenen
   Menge wird mit einem Hinweis abgewiesen. **Bio-Artikel** nur auf einen Platz in einem Biolager
   (Kapitel 13). Bei **chargenpflichtigen** Artikeln erfassen Sie die
   Chargen direkt unter der Position (siehe unten).
5. Unter **Lieferpapiere** mit **Dateien hinzufügen** alle Papiere der Lieferung auswählen – mehrere auf
   einmal möglich (PDF, Word, Excel, JPG, PNG). Je Datei die **Belegart** wählen: Lieferschein,
   Zollpapier, Zeugnis/Zertifikat, Rechnung oder sonstiges Begleitpapier (VAMIREO schlägt sie anhand
   des Dateinamens vor). Mit **Entfernen** nehmen Sie eine Datei wieder heraus.
6. **Wareneingang buchen** – Bestand, offene Menge und Status der Bestellung werden gemeinsam gebucht
   (z. B. WE-2026-00001 mit Lagerbeleg LB-…), danach werden die Lieferpapiere genau diesem Wareneingang
   zugeordnet. Ein Doppelklick bucht nicht doppelt. Wird eine Datei abgelehnt (z. B. falscher Dateityp
   oder Virenprüfung nicht erreichbar), bleibt der Wareneingang gebucht und VAMIREO nennt die Datei.

**Chargen im Wareneingang:** Unter einer chargenpflichtigen Position steht je Charge ein Block
**Charge 1, Charge 2 …** – eine Lieferung kann mehrere Chargen enthalten (**+ weitere Charge**, ✕
entfernt einen Block). Je Charge:

- **Lieferantencharge** – die Nummer des Lieferanten (z. B. vom Sack). Sie darf beliebig aussehen;
  die interne **Chargennummer** vergibt VAMIREO (z. B. RM-20261127-0001). Ist am Artikel „von Hand“
  eingestellt, tragen Sie sie selbst ein.
- **Gebinde** und **je Gebinde** – z. B. 6 Säcke × 60 kg ergibt 360 kg. Alternativ tragen Sie die
  **Menge** direkt ein. Die eingegangene Menge der Position ist die Summe der Chargen.
- **Ursprungsland** und **MHD**. Ohne MHD rechnet VAMIREO mit der Standardhaltbarkeit des Artikels;
  ist das MHD am Artikel Pflicht und keine Haltbarkeit hinterlegt, müssen Sie es eintragen.

![Wareneingang mit zwei Chargen Rohkaffee: Gebinde × Menge je Gebinde (Demodaten)](bilder/wareneingang-chargen.jpg)

Nach dem Buchen zeigt **Vergebene Chargen** die neuen Chargennummern. Neue Rohmaterialchargen stehen
zunächst in **Quarantäne** – sie zählen für den Bestellbedarf mit, sind aber nicht verfügbar und
lassen sich nicht auslagern. Haben Sie die Ware geprüft, gibt **Geprüft – Chargen freigeben** alle
Chargen dieses Wareneingangs frei. Ist in den ERP-Einstellungen unter **Einkauf** ein Lagerplatz für
„Nach der Prüfung umbuchen nach“ eingestellt (z. B. das Rohmateriallager), bucht VAMIREO dabei den
Bestand der freigegebenen Chargen aus Lagern der Lagerart **Wareneingang** dorthin um (je Platz eine
Umlagerung); darunter steht „Ins Rohmateriallager umgebucht: LB-…“. Das gilt auch für die Freigabe
einer einzelnen Charge in der Chargenverwaltung. **Chargenetiketten (PDF)** druckt die Etiketten
(Kapitel 19). Ob eine Chargenart in Quarantäne beginnt, steht in den ERP-Einstellungen (Kapitel 21).

Weitere Papiere – oder abgelehnte erneut – fügen Sie später beim Wareneingang unter **Lieferpapiere**
hinzu. Alle Papiere sind dort und in der Bestellung mit Belegart abrufbar.

![Wareneingang mit Lieferpapieren und ihrer Belegart (Demodaten)](bilder/wareneingang.jpg)

Sind alle Positionen geliefert, steht die Bestellung auf **Vollständig geliefert**. Einen eigenen
Wareneingang können Sie am selben Tag **stornieren**, danach die Lagerleitung – die Menge ist dann
wieder offen. Unter **Wareneingang** stehen nur freigegebene Bestellungen, keine Entwürfe.

Recht: „Wareneingang zu Bestellungen buchen, Lieferscheine ablegen“ (standardmäßig Lager und
Lagerleitung); gebucht wird nur in Ihren Lagern.

## 17. Auftragsbearbeitung: Angebote

Im Menü erp → **Auftragsbearbeitung** (aufklappbar) entsteht Schritt für Schritt die Kette Angebot →
Auftrag → Lieferschein → Rechnung. In dieser Version gibt es **Angebote** und **Aufträge**
(Kapitel 18). Bearbeiten dürfen sie Konten mit der Rolle **Auftragsbearbeitung**; Lagerleitung,
ERP-Administration und ERP-Revision lesen.

### Angebot anlegen

1. **+ Neues Angebot**, Kunden wählen, **Angebot anlegen**. VAMIREO vergibt die Nummer
   (z. B. AN-2026-00001) und schlägt aus dem Kunden den Standard-Ansprechpartner, den Preisausweis
   (netto/brutto) und den Standardrabatt vor; „Gültig bis“ = heute plus Gültigkeitsdauer aus den
   Firmendaten (Standard 30 Tage).
2. Im Kopf ggf. **Ansprechpartner**, **Ihr Zeichen** (z. B. „Anfrage vom 20.11.“), Datum, Gültigkeit
   und Preisausweis anpassen. Die **interne Notiz** wird nicht gedruckt. Sind Ihnen eigene
   Formulare zugeordnet (Kapitel 21), wählen Sie unter **Formular** das Briefpapier; steht nur eines
   zur Wahl, ist es schon eingetragen. „Briefkopf aus den Firmendaten“ druckt ohne Formular.
3. **Kopftext** und **Schlusstext** frei schreiben oder aus einem **Textbaustein** übernehmen.
4. Positionen: Mit **Artikel hinzufügen** suchen (Nummer, Bezeichnung, Barcode oder **Scannen**),
   mit **+ Freitextzeile** einen Text zwischen die Positionen setzen. Mit ↑ ↓ ändern Sie die
   Reihenfolge, mit ✕ entfernen Sie eine Zeile.
5. Jede Artikelposition hat **zwei Zeilen**: oben Artikel (mit Foto), **Menge**, **Einzelpreis**,
   **Rabatt %**, **Rabatt €** und **USt.** (Steuersatz aus dem Artikel, änderbar), darunter über die
   ganze Breite die **Beschreibung** (leer = Bezeichnung aus dem Artikel). Das Feld wächst mit,
   wenn Sie es größer ziehen.
6. Unten **Gesamtrabatt** in % und/oder als Betrag.
7. **Speichern**. Summen und Steuer rechnet VAMIREO schon beim Eingeben mit.

**Hinweis Lohnanteil**

Wie auf der Rechnung (Kapitel 18, „Lohnanteil“) weist das Angebot die **Summe Lohnanteil netto**
unter den Summen aus („darin Arbeitsleistung (netto)“), darunter den Text der im Kopf gewählten
Vorlage **Hinweis Lohnanteil**. Vorgeschlagen ist die Vorlage, die als Vorschlag markiert ist;
**– ohne Hinweistext –** druckt nur die Summe. Im Entwurf rechnet VAMIREO laufend mit, **Ausgeben**
schreibt Summe und Text fest. Kommt kein Lohnanteil zusammen, entfällt die Zeile. Die mitgelieferte
Vorlage spricht vom „Rechnungsbetrag“ – für Angebote und Auftragsbestätigungen können Sie unter
Einstellungen → Textbausteine eine eigene Vorlage mit neutralem Wortlaut anlegen und hier wählen.

![Angebotsentwurf mit Summe Lohnanteil netto und Hinweistext unter den Summen (Demodaten)](bilder/angebot-lohnanteil.jpg)

![Zweizeilige Angebotspositionen mit Foto, ermittelten Preisen, Rabatten, Steuersätzen und der Beschreibung darunter (Demodaten)](bilder/angebot-bearbeiten.jpg)

### Preise und Rechenweg

- Ein leeres Preisfeld bedeutet: Preis aus der **Preistabelle**. Es gilt der **Kundenpreis**, sonst
  der Preis der **Preisgruppe** des Kunden – hat der Kunde keine Preisgruppe, der Preis der
  **Standard-Preisgruppe** („Preisgruppe … (Standard)“) –, sonst der Preis ohne Preisgruppe – jeweils
  die am Angebotsdatum gültige Staffel mit der höchsten erreichten Mindestmenge. Unter dem Feld
  steht, woher der Preis kommt. Ändern Sie die Menge, wechselt die Staffel automatisch.
- Gibt es für den Kunden keinen Preis, steht „Kein Verkaufspreis hinterlegt“ unter der Position.
  Liegt der Preis nur in einer Preisgruppe, die für diesen Kunden nicht gilt, nennt VAMIREO die
  Gruppe: „Kein Verkaufspreis für diesen Kunden – Preise gibt es nur in der Preisgruppe „…“.“ Dann
  den Kunden dieser Preisgruppe zuordnen, die Gruppe als Standard markieren oder den Preis eingeben.
- Ein **von Hand** eingetragener Preis bleibt fest (unter dem Feld steht „fest“).
- Bei Brutto-Angeboten werden Nettopreise mit dem Steuersatz des Artikels umgerechnet (und
  umgekehrt).
- Positionsbetrag = Menge × Einzelpreis, abzüglich Rabatt % und dann Rabatt €. Der Gesamtrabatt wird
  anteilig auf die Steuersätze verteilt. Die Umsatzsteuer wird je Steuersatz ausgewiesen,
  kaufmännisch gerundet.

### Ausgeben, Annahme, Kopie

- Fehlt etwas (z. B. Preis oder Steuersatz, Rabatt größer als der Betrag), steht der Hinweis unter
  den Summen; **Ausgeben** ist dann gesperrt.
- **Ausgeben** schreibt Anschrift, Ansprechpartner, Konditionen, Preise, Steuersätze und Summen
  fest. Spätere Änderungen an Kunde, Preisen oder Steuersätzen ändern das Angebot nicht.
- **PDF öffnen und drucken** – als Geschäftsbrief mit Briefkopf, Anschriftfeld, Positionen,
  Steuerausweis, Zahlungs- und Lieferbedingung und den Firmendaten in der Fußzeile. Vor dem Ausgeben
  zeigt die **PDF-Vorschau** das Wasserzeichen „ENTWURF“.
![Ein ausgegebenes Angebot als PDF mit Summe Lohnanteil und Hinweistext (Demodaten)](bilder/angebot-pdf.jpg)

- Ein ausgegebenes Angebot markieren Sie als **Angenommen** oder **Abgelehnt** (mit optionaler
  Notiz). Nach Ablauf steht es auf **Abgelaufen**; eine verspätete Annahme bleibt möglich.
- **Per E-Mail senden** (ausgegebene Angebote): Das PDF geht an die E-Mail-Adresse des
  Ansprechpartners, sonst an die des Kunden; eine abweichende Adresse kann eingetragen werden. Jeder
  Versand – auch ein fehlgeschlagener – steht im Versandprotokoll darunter. Voraussetzung ist, dass
  die Administration den E-Mail-Versand eingerichtet hat.
- Änderungen nach dem Ausgeben: **Als neues Angebot kopieren** (neue Nummer, gleiche Positionen).
- Entwürfe können gelöscht werden, ausgegebene Angebote nicht.
- **In Auftrag übernehmen** (ausgegebene oder angenommene Angebote) legt den Kundenauftrag an – siehe
  Kapitel 18. Im Angebot steht danach der Verweis auf den Auftrag. Wird dieser Auftrag storniert,
  kann das Angebot erneut übernommen werden.

## 18. Auftragsbearbeitung: Aufträge, Lieferscheine, Retouren und Rechnungen

Menü erp → Auftragsbearbeitung → **Aufträge**. Ein Kundenauftrag entsteht entweder **aus einem
Angebot** oder **ohne Angebot**.

### Auftrag anlegen

- **Aus einem Angebot:** im ausgegebenen oder angenommenen Angebot **In Auftrag übernehmen**. Das
  geht je Angebot **einmal** (erneut nur, wenn der Auftrag storniert wurde); das Angebot gilt danach
  als **angenommen** und verweist auf den Auftrag. Positionen, Preise, Rabatte, Kopf- und Schlusstext, Ansprechpartner und „Ihr Zeichen“
  werden übernommen. Die Preise des Angebots stehen fest; der Kunde bleibt fest.
- **Ohne Angebot:** unter Aufträge **+ Neuer Auftrag**, Kunden wählen, **Auftrag ohne Angebot
  anlegen**. Vorgeschlagen werden Standard-Ansprechpartner, Standard-Lieferanschrift, Preisausweis
  und Standardrabatt des Kunden.

VAMIREO vergibt die Auftragsnummer (z. B. AU-2026-00001).

### Bearbeiten

Der Auftrag wird bearbeitet wie ein Angebot (Kapitel 17: Positionen, Freitextzeilen, Textbausteine,
Preisfindung, Rabatte, Steuer). Zusätzlich gibt es:

- **Lieferanschrift** – eine der beim Kunden hinterlegten Lieferanschriften oder die Anschrift des
  Kunden.
- **Ihre Bestellung** – Bestellnummer oder -zeichen des Kunden.
- **Liefertermin** für den ganzen Auftrag und je Position (optional, nicht vor dem Auftragsdatum).
- **Hinweis Lohnanteil** wie beim Angebot. Aus einem Angebot übernimmt der Auftrag die dort gewählte
  Vorlage; **Bestätigen** schreibt Summe und Text in die Fassung.
- **Bestand** je Artikelposition: angezeigt wird der frei verfügbare Bestand (ohne Sperr- und
  Ausschusslager, ohne Ware in Quarantäne und ohne für Fertigungsaufträge reservierte Mengen). Ist
  die Auftragsmenge größer, steht dort „Fehlmenge“. Es wird **nichts reserviert** und nichts
  gebucht; bestätigen können Sie trotzdem.
- Ein **bestätigter** Auftrag – auch während einer Änderung – zählt als **Bedarf**: Fehlt Bestand,
  entstehen Fertigungs- und Bestellvorschläge (Kapitel 16 und 20).

![Auftragspositionen mit Liefertermin und Bestandsanzeige (Demodaten)](bilder/auftrag-bearbeiten.jpg)

### Bestätigen und Auftragsbestätigung

- **Bestätigen** schreibt Anschrift, Lieferanschrift, Ansprechpartner, Konditionen, Preise,
  Steuersätze und Summen als **1. Fassung der Auftragsbestätigung** fest. Fehlt etwas (z. B. Preis
  oder Steuersatz), ist Bestätigen gesperrt.
- **Auftragsbestätigung (PDF)** – Geschäftsbrief wie beim Angebot, zusätzlich mit Lieferanschrift,
  Liefertermin(en), „Ihre Bestellung“ und „Unser Angebot“. Vor dem Bestätigen zeigt die
  **PDF-Vorschau** das Wasserzeichen „ENTWURF“.

![Bestätigte Auftragsbestätigung als PDF mit Lieferanschrift und Lohnanteil (Demodaten)](bilder/auftragsbestaetigung-pdf.jpg)

### Ändern: neue Fassung

- Ein bestätigter Auftrag lässt sich mit **Ändern** wieder öffnen (Status **In Änderung**) und
  vollständig ändern. Bis zur erneuten Bestätigung bleibt die bisherige Fassung gültig. Die
  bestätigten Preise bleiben dabei fest; leeren Sie ein Preisfeld, wird der Preis neu ermittelt.
- **Als 2. Fassung bestätigen** (3., 4. …) erzeugt eine neue Auftragsbestätigung. Sie trägt den
  Hinweis „2. Fassung – ersetzt die Auftragsbestätigung vom …“.
- **Änderung verwerfen** stellt die zuletzt bestätigte Fassung wieder her.
- Unter **Fassungen der Auftragsbestätigung** bleiben alle bestätigten Fassungen unverändert als PDF
  abrufbar; ältere tragen den Hinweis, durch welche Fassung sie ersetzt sind.

### Per E-Mail senden

Ein bestätigter Auftrag lässt sich mit **Per E-Mail senden** an den Kunden schicken. Gesendet wird die
**gültige Fassung** als PDF (im Betreff ab der 2. Fassung mit Fassungsnummer). Empfänger ist der
Ansprechpartner, sonst der Kunde; eine abweichende Adresse ist möglich. Das Versandprotokoll zeigt
Zeitpunkt, Ergebnis, Empfänger, Fassung und wer gesendet hat. Während einer Änderung und nach einem
Storno wird nicht versendet.

### Lieferstand, Rest streichen und „Als geliefert“

Im bestätigten Auftrag zeigt der Abschnitt **Lieferstand** je Position: bestellt, geliefert (aus
gebuchten Lieferscheinen), gestrichen und **offen**. Darunter stehen die Lieferscheine zum Auftrag.
Der Status lautet **Teilweise geliefert**, sobald etwas geliefert ist, und **Geliefert**, wenn keine
Position mehr offen ist.

- **Rest streichen** (mit Grund): Die offene Restmenge einer Position wird nicht mehr geliefert und
  zählt nicht mehr als Bedarf. **Rest wieder öffnen** hebt das auf.
- Positionen, auf die schon geliefert wurde, lassen sich bei einer Änderung des Auftrags nicht
  entfernen; der Artikel bleibt fest, und die Menge darf nicht unter die gelieferte Menge sinken.
- **Als geliefert kennzeichnen (Sonderfall)** – nur, wenn ohne Lieferschein geliefert wurde, und
  nur mit **Begründung**. Der Auftrag zählt dann nicht mehr als Bedarf und lässt sich nicht weiter
  beliefern; Begründung, Datum und Name stehen im Auftrag. Mit **„Geliefert“ zurücknehmen** zählt
  er wieder als Bedarf.

![Lieferstand eines teilweise gelieferten Auftrags mit offener Position, Lieferschein und Retouren (Demodaten)](bilder/auftrag-lieferstand.jpg)

Recht: wie Aufträge bearbeiten (Auftragsbearbeitung).

### Stornieren und Löschen

- Ein nie bestätigter Entwurf kann gelöscht werden.
- Ein bestätigter Auftrag wird **storniert** (mit Grund); eine offene Änderung wird dabei verworfen.
  Die Fassungen bleiben erhalten, das PDF trägt den Hinweis „storniert“. Das Angebot bleibt
  angenommen und kann **erneut in einen Auftrag übernommen** werden.
- Gibt es zum Auftrag **gebuchte Lieferscheine**, ist Stornieren gesperrt; streichen Sie stattdessen
  die offenen Reste.

Wird ein Auftrag storniert oder verringert, passen sich offene Fertigungs- und Bestellvorschläge
automatisch an; bereits angelegte Fertigungsaufträge bleiben bestehen und zeigen einen Hinweis
(Kapitel 20).

### Lieferscheine

Menü erp → Auftragsbearbeitung → **Lieferscheine**. Die Liste lässt sich nach Status (Entwürfe,
Gebucht, Storniert) filtern und nach Lieferschein, Kunde, Auftrag oder „Ihre Bestellung“ durchsuchen.
VAMIREO vergibt die Nummer (z. B. LS-2026-00001). Lieferscheine enthalten **keine Preise**.

![Liste der Lieferscheine mit Entwurf und gebuchtem Lieferschein (Demodaten)](bilder/lieferscheine.jpg)

**Anlegen**

- **Aus einem Auftrag:** im bestätigten Auftrag **Lieferschein erstellen**. Übernommen werden alle
  Positionen mit ihrer **offenen Menge**, Lieferanschrift, Ansprechpartner und „Ihre Bestellung“.
  Bei lagergeführten Artikeln schlägt VAMIREO **höchstens den freien Bestand** vor – gezählt über
  alle lieferbaren Lager (ohne Sperr- und Ausschusslager, nur freigegebene Chargen, abzüglich
  Reservierungen der Fertigung). Positionen ohne Bestand entfallen, der Rest bleibt im Auftrag offen
  für den nächsten Lieferschein. Gibt es für keine Position Bestand, wird kein Lieferschein angelegt.
  Teillieferungen sind möglich: Verringern Sie die Menge oder entfernen Sie
  Positionen; mehr als die offene Menge lässt sich nicht liefern. Weitere offene Positionen fügen
  Sie über **Auftragsposition hinzufügen** wieder hinzu.
- **Sammellieferschein:** unter Lieferscheine **+ Sammellieferschein**, Kunden wählen. VAMIREO zeigt
  die bestätigten Aufträge des Kunden mit offenen Positionen, gruppiert nach Lieferanschrift; wählen
  Sie eine Gruppe und **Sammellieferschein anlegen**. Der Lieferschein enthält je Auftrag eine
  Textzeile („Auftrag … vom … · Ihre Bestellung …“) und darunter dessen offene Positionen – wieder
  höchstens mit dem freien Bestand, in der Reihenfolge der Aufträge. Aufträge ohne lieferbare
  Position fallen weg. Ansprechpartner und „Ihre Bestellung“ stehen im Kopf nur, wenn sie bei allen
  Aufträgen gleich sind. In der Liste steht „Sammellieferschein: AU-…, AU-…“; die Suche nach einer
  Auftragsnummer findet ihn ebenso. Buchen, Stornieren, PDF („Unsere Aufträge“) und Versand
  funktionieren wie beim Lieferschein aus einem Auftrag; die gelieferten Mengen zählen beim
  jeweiligen Auftrag. Freie Artikelpositionen sind im Sammellieferschein nicht möglich.
- **Ohne Auftrag:** unter Lieferscheine Kunden wählen und **Lieferschein ohne Auftrag anlegen**.
  Positionen sind Artikel (**Artikel hinzufügen**) und **Freitextzeilen**. Ein solcher Lieferschein
  erzeugt keinen Bedarf in der Planung.

Wie im Angebot hat jede Artikelposition zwei Zeilen: oben Artikel, Menge und Einheit, darunter über
die ganze Breite die Beschreibung bzw. die Entnahmen.

![Sammellieferschein anlegen: Kunde gewählt, zwei offene Aufträge mit derselben Lieferanschrift (Demodaten)](bilder/sammellieferschein.jpg)

Im Entwurf lassen sich Ansprechpartner, Lieferanschrift, Lieferdatum, „Ihre Bestellung“,
Packstücke, Gewicht (beides optional), Kopf- und Schlusstext sowie eine **interne Notiz** (wird nicht
gedruckt) ändern; mit **Speichern** übernehmen Sie die Änderungen. Die **Lieferbedingung** (Versandart)
kommt aus den Stammdaten des Kunden. Beim Buchen werden Anschrift, Lieferanschrift und Lieferbedingung
festgeschrieben.

**Entnahmen: Lagerplatz und Charge**

Für jede Artikelposition schlägt VAMIREO vor, von welchem Lagerplatz und aus welcher Charge die Ware
kommt – nach der Entnahmestrategie des Artikels (**FIFO** oder **FEFO**, Kapitel 19). Berücksichtigt
werden nur **freigegebene** Chargen in nutzbaren Lagern (ohne Sperrlager und Ausschuss) abzüglich der
für Fertigungsaufträge reservierten Mengen, und nur Lager, die Ihnen zugeordnet sind. Sie können den
Vorschlag ändern und eine Position auf **mehrere Lagerplätze oder Chargen** aufteilen; dann
**Entnahmen speichern**. **Neu vorschlagen (FIFO/FEFO)** ersetzt die Eingaben durch einen neuen
Vorschlag. Was vor dem Buchen noch fehlt (z. B. zu wenig Bestand oder Summe der Entnahmen ungleich
Menge), steht unter **Vor dem Buchen zu klären**.

![Lieferschein-Entwurf mit vorgeschlagener Entnahme aus Lagerplatz und Charge (Demodaten)](bilder/lieferschein-entnahmen.jpg)

**Packzettel, Buchen und PDF**

- Einen eigenen Kommissionierschritt gibt es nicht: Der Entwurf lässt sich als **Packzettel (PDF)**
  drucken – mit Lagerplätzen und Chargen zum Zusammenstellen der Ware.
- **Buchen (Warenausgang)** nimmt die Ware mit den angegebenen Lagerplätzen und Chargen vom Lager
  (Buchungsart „Warenausgang“) und erhöht die gelieferte Menge im Auftrag. Danach ist der
  Lieferschein **unveränderlich**.
- **Lieferschein (PDF)** – Geschäftsbrief mit Positionen, Mengen und **Chargennummern**, ohne
  Preise. Vor dem Buchen zeigt die **PDF-Vorschau** das Wasserzeichen „ENTWURF“.
- **Per E-Mail senden** – wie beim Auftrag, mit Versandprotokoll.

![Gebuchter Lieferschein als PDF mit Charge und MHD, ohne Preise (Demodaten)](bilder/lieferschein-pdf.jpg)

**Stornieren und Löschen**

- Ein Entwurf kann gelöscht werden.
- Ein gebuchter Lieferschein wird **storniert** (mit Grund): Die Ware wird auf **dieselben
  Lagerplätze und Chargen** zurückgebucht, die gelieferte Menge im Auftrag sinkt wieder. Die
  Warenausgangs-Buchung selbst lässt sich unter Buchungen nicht einzeln stornieren.
- Gibt es zum Lieferschein eine **Retoure** (siehe unten), lässt er sich nicht mehr stornieren.

Rechte: **Lieferscheine ansehen und drucken** (Auftragsbearbeitung, Lager, Lagerleitung,
ERP-Administration, ERP-Revision); **anlegen, ändern und versenden** (Auftragsbearbeitung);
**buchen** (Auftragsbearbeitung, Lager, Lagerleitung – nur aus den Ihnen zugeordneten Lagern);
**stornieren** (Auftragsbearbeitung, Lagerleitung – nur, wenn Sie alle betroffenen Lager sehen).

### Retouren

Schickt ein Kunde Ware zurück, erfassen Sie eine **Retoure** zum gebuchten Lieferschein. Die Ware
kommt zuerst ins **Sperrlager** und wird dort geprüft – sie zählt bis dahin nicht als verfügbar.

**Erfassen**

1. Im gebuchten Lieferschein **Retoure erfassen**.
2. Je Entnahme (Lagerplatz und Charge) die zurückgegebene **Menge** eintragen. Angeboten wird nur,
   was noch nicht zurückgegeben ist; Positionen ohne Menge bleiben unberührt.
3. **Rückgabedatum** (nicht in der Zukunft, nicht vor dem Lieferdatum), **Sperrlager**-Platz und
   **Grund** angeben, bei Bedarf eine interne **Notiz**.
4. **Ersatz liefern** ankreuzen, wenn der Kunde neue Ware bekommt: Die Menge ist im Auftrag dann
   **wieder offen**, zählt als Bedarf und lässt sich mit einem neuen Lieferschein liefern. Ohne
   Ersatz bleibt sie geliefert. Bei Lieferscheinen ohne Auftrag gibt es keinen Ersatz.
5. **Retoure buchen** – die Ware wird mit ihrer Charge ins Sperrlager gebucht (Buchungsart
   „Retoure“). VAMIREO vergibt die Nummer (z. B. RT-2026-00001).

![Retoure zu einem gebuchten Lieferschein erfassen (Demodaten)](bilder/retoure-erfassen.jpg)

Im Lieferschein und im Auftrag stehen die Retouren mit Status; der **Lieferstand** des Auftrags zeigt
die zurückgegebene Menge in der Spalte **Zurück** („davon Ersatz“ für die wieder offene Menge).

**Prüfen**

Menü erp → Auftragsbearbeitung → **Retouren**. Die Liste lässt sich nach Status (In Prüfung,
Geprüft, Storniert) filtern und nach Retoure, Kunde oder Lieferschein durchsuchen.

![Liste der Retouren mit offener und geprüfter Retoure (Demodaten)](bilder/retouren.jpg)

In der Retoure entscheiden Sie je Position:

- **Freigabe** – die Ware geht auf einen wählbaren Lagerplatz; vorgeschlagen wird der Platz, aus
  dem sie geliefert wurde.
- **Ausschuss** – die Ware geht ins Ausschusslager.

Menge und Lagerplatz wählen, **Buchen**. Teilmengen sind möglich (z. B. 3 freigeben, 1 Ausschuss);
jede Prüfung ist eine Umlagerung aus dem Sperrlager mit eigener Buchungsnummer. Sind alle Mengen
geprüft, steht die Retoure auf **Geprüft**.

![Retoure prüfen: Freigabe auf den Ursprungsplatz und Ausschuss (Demodaten)](bilder/retoure-pruefen.jpg)

**Stornieren**

Eine noch **ungeprüfte** Retoure lässt sich mit Grund stornieren; die Ware wird aus dem Sperrlager
zurückgebucht. Mit „Ersatz liefern“ geht das nur, solange der Ersatz noch nicht geliefert ist.

Rechte: **Retouren ansehen** (Auftragsbearbeitung, Lager, Lagerleitung, ERP-Administration,
ERP-Revision); **erfassen und ungeprüft stornieren** (Auftragsbearbeitung, Lager, Lagerleitung);
**prüfen** (Lagerleitung, ERP-Administration). Erfassen, Prüfen und Stornieren gehen nur in Lagern,
die Ihnen zugeordnet sind.

### Rechnungen, Gutschriften und Stornorechnungen

Menü erp → Auftragsbearbeitung → **Rechnungen**. Eine Rechnung entsteht

- **aus einem gebuchten Lieferschein:** im Lieferschein **Rechnung erstellen**, oder unter
  Rechnungen **+ Rechnung aus Lieferscheinen**, Kunden wählen und die Lieferscheine ankreuzen.
  Mehrere Lieferscheine eines Kunden ergeben eine **Sammelrechnung** – je Lieferschein steht eine
  Zeile „Lieferschein … vom …“ über seinen Positionen. Bei einem **Sammellieferschein** lautet die
  Zeile „… zu Aufträgen AU-…, AU-…“; die Preise kommen aus dem jeweiligen Auftrag.
- **ohne Lieferschein** (z. B. für eine Dienstleistung): **+ Rechnung ohne Lieferschein**, Kunden
  wählen, Positionen wie im Angebot erfassen. Dabei wird **nichts vom Lager gebucht**.

![Rechnung aus Lieferscheinen erstellen: Lieferscheine eines Kunden wählen (Demodaten)](bilder/rechnung-aus-lieferscheinen.jpg)

Berechnet wird je Lieferscheinposition die **gelieferte Menge abzüglich Retouren**, die es zu
diesem Zeitpunkt gibt. Die Preise kommen aus dem **Auftrag** (ein Positionsrabatt als Betrag
anteilig zur Menge); bei Lieferscheinen ohne Auftrag gilt der Preis aus der Preistabelle am
**Lieferdatum**. Ein Lieferschein lässt sich nur **einmal** berechnen; solange die Rechnung gilt
(Entwurf oder ausgegeben), lässt er sich nicht stornieren. Aufträge mit unterschiedlichem
Preisausweis (netto/brutto) oder unterschiedlichem Gesamtrabatt in % werden getrennt berechnet;
einen Gesamtrabatt als Betrag aus dem Auftrag tragen Sie bei Bedarf selbst ein (VAMIREO weist darauf
hin).

**Entwurf bearbeiten**

Rechnungsdatum, Liefer- bzw. Leistungsdatum, Ansprechpartner, **Formular**, „Ihre Bestellung“, Kopf-
und Schlusstext, Gesamtrabatt, Positionen und den **Hinweis Lohnanteil** ändern, dann **Speichern**.
Schon während der Eingabe rechnet VAMIREO Preis, Steuersatz, Lohnanteil, Gegenkonto, Kostenstelle und
Summen aus – sobald Sie einen Artikel wählen oder eine Menge ändern, stehen sie in der Zeile. Der Hinweis
„Vorschau – Preise und Summen sind berechnet, aber noch nicht gespeichert.“ erinnert daran, dass erst
**Speichern** den Entwurf festhält. Ein Preis aus dem Auftrag steht fest; leeren Sie
das Preisfeld, ermittelt VAMIREO den Preis aus der Preistabelle. Was unter „Vor dem Ausgeben
klären“ steht (z. B. fehlende Steuernummer in den Firmendaten, Menge über der gelieferten Menge,
fehlende Angaben für die E-Rechnung), muss vor dem Ausgeben behoben sein. Ein Entwurf hat noch keine Nummer und lässt sich löschen; die Lieferscheine sind dann wieder
frei.

**Gegenkonto und Kostenstelle**

Unter jeder Artikelposition stehen **Gegenkonto** und **Kostenstelle** für den späteren Export an
die Finanzbuchhaltung. VAMIREO übernimmt sie aus dem Verkaufspreis, der für den Kunden gilt
(Kapitel 7) – auch wenn der Preis selbst aus dem Auftrag kommt. Im Entwurf können Sie beide ändern,
wie am Preis nur durch Auswahl aus den Sachkonten und den Kostenstellen der Arbeitsgruppen. Der erste
Eintrag „aus dem Preis (…)“ nennt den Wert aus dem Verkaufspreis; er wird beim **Speichern**
übernommen. Mit dem
**Ausgeben** werden sie festgeschrieben; die ausgegebene Rechnung zeigt sie unter der Position
(„Gegenkonto … · Kostenstelle …“). Auf dem PDF und in der E-Rechnung stehen sie nicht. Gutschriften
und Stornorechnungen übernehmen die Angaben der Rechnung.

**Lohnanteil**

Ist im Verkaufspreis ein Lohnanteil hinterlegt (Kapitel 7, „Preise mit Material- und
Lohnanteil“), weist die Rechnung die **Summe Lohnanteil netto** unter den Summen aus („darin
Arbeitsleistung (netto)“) – nicht je Position. Ein Gesamtrabatt kürzt den Lohnanteil anteilig.
Darunter steht der Text aus der gewählten Textvorlage **Hinweis Lohnanteil**; der Platzhalter
`{lohnanteil}` wird durch die Summe ersetzt. Die Vorlagen pflegen Sie unter Einstellungen →
Textbausteine (Kapitel 21); eine davon ist der **Vorschlag** für neue Rechnungen. VAMIREO liefert ein
Muster mit („Arbeitsleistung (Muster, bitte prüfen)“) – bitte den Wortlaut rechtlich prüfen.

Fehlt der Hinweis, obwohl am Artikel ein Lohnanteil hinterlegt ist, hat die Position keinen Preis aus
der Preistabelle mit Lohnanteil – meist weil der Preis in einer Preisgruppe steht, die für den
Kunden nicht gilt (siehe „Preise und Rechenweg“ in Kapitel 17).

![Rechnungsentwurf mit Sammelrechnung, Gegenkonto und Kostenstelle, Summe Lohnanteil und Hinweistext (Demodaten)](bilder/rechnung-entwurf.jpg)

**Begleitpapiere**

An jede Rechnung, Gutschrift oder Stornorechnung im **Entwurf** lassen sich **Begleitpapiere**
hängen, zum Beispiel unterschriebene Lieferscheine oder ein Abnahmeprotokoll – auch bei Rechnungen
ohne Lieferschein. Unter dem Formular im Abschnitt **Begleitpapiere** wählen Sie bei
**Begleitpapiere hinzufügen** eine oder mehrere Dateien (PDF, JPG oder PNG). Jede Datei wird auf
Viren und ihren tatsächlichen Dateityp geprüft; bei Fotos entfernt VAMIREO dabei die Metadaten
(z. B. Aufnahmeort). Eine abgelehnte Datei wird mit Grund genannt, die übrigen werden trotzdem
übernommen.

Mit **↑** und **↓** legen Sie die Reihenfolge fest, **Entfernen** nimmt ein Begleitpapier wieder
heraus. Angezeigt werden Größe, Zeitpunkt und wer die Datei hinzugefügt hat; ein Klick auf den
Namen lädt sie herunter.

- **Grenzen:** höchstens 10 Dateien, je Datei 10 MB; zusammen mit dem Rechnungs-PDF höchstens 15 MB,
  damit die E-Mail beim Empfänger ankommt. Die Administration kann die Werte anpassen
  (Administrationshandbuch, Abschnitt „Grenzen für Begleitpapiere“). Wird es beim Ausgeben zu groß,
  bleibt die Rechnung Entwurf und VAMIREO sagt, um wie viel.
- **Nur im Entwurf:** Mit dem **Ausgeben** werden die Begleitpapiere zusammen mit der Rechnung
  festgeschrieben; danach lassen sie sich nur noch ansehen und herunterladen. Jedes bekommt eine
  Kennung aus Rechnungsnummer und laufender Nummer, z. B. **RE-2026-00001-A01**.
- **Versand:** Die E-Mail enthält zuerst die Rechnung (das PDF mit der eingebetteten E-Rechnung),
  danach jedes Begleitpapier als **eigene Datei** in der eingestellten Reihenfolge
  („Anlage-01_…“, „Anlage-02_…“). Der Text der E-Mail nennt die Anlagen.
- **E-Rechnung:** In den Rechnungsdaten (XML) stehen die Begleitpapiere als **zusätzliche Belege**
  mit Kennung und Dateiname. In die **XRechnung** für Kunden mit Leitweg-ID werden die Dateien
  zusätzlich eingebettet, wie es die Portale der öffentlichen Hand erwarten.
- Gutschriften und Stornorechnungen übernehmen die Begleitpapiere der Rechnung **nicht**; hängen Sie
  bei Bedarf eigene an.

![Begleitpapiere im Rechnungsentwurf: zwei Dateien mit Reihenfolge und Hinzufügen (Demodaten)](bilder/rechnung-begleitpapiere.jpg)

**Ausgeben**

**Ausgeben** vergibt die Nummer – lückenlos und fortlaufend je Jahr: **RE-JJJJ-NNNNN** für
Rechnungen, **GS-JJJJ-NNNNN** für Gutschriften und Stornorechnungen. Das Rechnungsdatum darf nicht
in der Zukunft und nicht vor dem letzten ausgegebenen Beleg desselben Kreises liegen. Anschrift,
Ansprechpartner, Zahlungsbedingung, Preise, Summen und Hinweistext werden festgeschrieben. Das PDF
wird **unveränderlich archiviert** (mit Prüfsumme, zu sehen unter „Archiv“); jeder spätere Abruf
und der E-Mail-Versand liefern genau dieses PDF. Voraussetzung: In den Firmendaten (Kapitel 21)
stehen Name, Anschrift und Steuernummer oder USt-IdNr.; für die E-Rechnung siehe unten.

![Rechnung als PDF mit Lieferscheinbezug und Lohnanteil (Demodaten)](bilder/rechnung-pdf.jpg)

**Gutschrift**

- **Zur Rechnung:** in der ausgegebenen Rechnung **Gutschrift erstellen**. Der Entwurf enthält alle
  Positionen; Mengen und Preise passen Sie an (Teilgutschrift, Preisnachlass), nicht betroffene
  Positionen entfernen Sie. Mehr als berechnet lässt sich nicht gutschreiben.
- **Aus einer Retoure:** in der Retoure **Gutschrift erstellen** – mit der zurückgegebenen Menge zum
  Preis der Rechnung. Das geht, wenn die Rechnung zum Lieferschein vor der Retoure ausgegeben wurde;
  sonst ist die Menge in der Rechnung bereits abgezogen. Je Retoure gibt es eine Gutschrift; danach
  lässt sich die Retoure nicht mehr stornieren.

**Stornieren**

Eine ausgegebene Rechnung oder Gutschrift wird nie geändert oder gelöscht. **Stornieren** (mit
Grund) gibt sofort eine **Stornorechnung** über den vollen Betrag aus, die auf das Original verweist.
Gibt es zur Rechnung Gutschriften, stornieren Sie zuerst diese (Entwürfe löschen). Nach dem Storno
sind die Lieferscheine wieder frei und lassen sich neu berechnen.

**Versand und Übersicht**

**Per E-Mail senden** verschickt das archivierte PDF – und danach die Begleitpapiere als eigene
Dateien – an den Ansprechpartner oder den Kunden (andere Adresse möglich); jeder Versand wird
protokolliert. Betreff und Text kommen aus der Vorlage der Belegart (Kapitel 21, E-Mail-Texte);
mit **Betreff und Text ansehen oder ändern** sehen Sie sie vorher und können sie für diesen einen
Versand anpassen. Das gilt genauso für Angebote, Auftragsbestätigungen, Lieferscheine und
Bestellungen. Die Liste lässt sich nach Belegart und Status
filtern und nach Nummer, Kunde oder Bestellung durchsuchen. Lieferschein, Auftrag und Retoure zeigen
ihre Rechnungen und Gutschriften.

![Liste der Rechnungen, Gutschriften und Stornorechnungen (Demodaten)](bilder/rechnungen.jpg)

**E-Rechnung (ZUGFeRD und XRechnung)**

Jede ausgegebene Rechnung, Gutschrift und Stornorechnung ist eine **E-Rechnung**: Das archivierte
PDF ist ein PDF/A-3, in dem die Rechnungsdaten als XML (ZUGFeRD/Factur-X, Profil **EN 16931**)
eingebettet sind. Der Kunde kann das PDF lesen und die Daten zugleich automatisch einlesen; Sie
versenden wie gewohnt das PDF. Unter **E-Rechnung** lässt sich die XML zusätzlich herunterladen.
Gutschriften und Stornorechnungen tragen den Typ „Gutschrift“ (381) mit Bezug auf die
Ursprungsrechnung.

Hat der Kunde eine **Leitweg-ID** (Kapitel 12), entsteht beim Ausgeben außerdem eine **XRechnung**
(XML). Laden Sie sie unter **E-Rechnung → XRechnung (XML)** herunter und reichen Sie sie über das
Portal des Auftraggebers ein. Die XRechnung braucht in den Firmendaten einen **Ansprechpartner für
Rechnungen**, Telefon, E-Mail und – bei Rechnungen – die IBAN.

Vor dem Ausgeben prüft VAMIREO, was die E-Rechnung verlangt, und nennt fehlende Angaben unter „Vor
dem Ausgeben klären“:

- in den Firmendaten Postleitzahl sowie **USt-IdNr. oder Registernummer** (die Steuernummer allein
  genügt nicht),
- beim Kunden bzw. in der Rechnungsanschrift Postleitzahl und Ort,
- bei Rechnungen eine **Zahlungsbedingung** des Kunden,
- Positionen mit **0 % Umsatzsteuer** lassen sich noch nicht als E-Rechnung ausgeben (die Angabe des
  Befreiungsgrunds ist noch offen).

Einheiten ohne UN/ECE-Code (Kapitel 21) erscheinen in der XML als „C62“ (Einheit) – VAMIREO weist
darauf hin, das Ausgeben ist trotzdem möglich. Die Rechnungsdaten werden beim Ausgeben gegen das
Schema geprüft; schlägt das fehl, wird nicht ausgegeben.

![Ausgegebene Rechnung mit Formular und E-Rechnung zum Herunterladen (Demodaten)](bilder/rechnung-e-rechnung.jpg)

Rechte: **Rechnungen ansehen** und Begleitpapiere herunterladen (Auftragsbearbeitung,
Lagerleitung, ERP-Administration, ERP-Revision); **anlegen, ändern, Begleitpapiere hinzufügen und
entfernen, ausgeben, Gutschriften erstellen und versenden** (Auftragsbearbeitung); **stornieren**
(Auftragsbearbeitung).

### Fibu-Export (DATEV)

Menü erp → Auftragsbearbeitung → **Fibu-Export**. Hier geben Sie die ausgegebenen Rechnungen,
Gutschriften und Stornorechnungen an die Finanzbuchhaltung weiter – als **DATEV-Buchungsstapel**
(CSV-Datei im DATEV-Format, das viele Fibu-Programme einlesen).

**Einmal einrichten** (unten auf der Seite, **DATEV-Einstellungen**): Beraternummer und
Mandantennummer, **Sachkontenlänge** (meist 4; Debitorenkonten haben eine Stelle mehr) und der
**Beginn des Wirtschaftsjahres**. Diese Angaben erhalten Sie von der Fibu bzw. der Steuerberatung.
Außerdem brauchen

- die Kunden ein **Debitorenkonto** (Kapitel 12),
- die Rechnungspositionen ein **Gegenkonto** (Erlöskonto) und bei Bedarf eine **Kostenstelle** – beides
  kommt aus dem Verkaufspreis (Kapitel 7) und lässt sich im Entwurf ändern,
- die Steuersätze einen **DATEV-BU-Schlüssel**, wenn die Erlöskonten in der Fibu keine
  Automatikkonten sind (Kapitel 21).

**Exportieren:**

1. Zeitraum wählen (**Von**, **Bis**) und **Prüfen**. Der Zeitraum muss in einem Wirtschaftsjahr
   liegen und darf nicht in der Zukunft enden.
2. Die Vorschau zeigt je Beleg die Buchungen – eine Zeile je Gegenkonto, Kostenstelle und
   Steuersatz mit dem Bruttobetrag (ein Gesamtrabatt ist anteilig enthalten) – oder die
   **Probleme**, z. B. „Beim Kunden fehlt das Debitorenkonto“ oder „Gegenkonto fehlt“. Belege mit
   Problemen werden nicht exportiert; beheben Sie die Ursache und exportieren Sie sie später.
3. **Exportlauf anlegen**: VAMIREO erzeugt die Datei (Nummer `FE-JJJJ-NNNNN`) und markiert die
   Belege als exportiert. Unter **Exportläufe** laden Sie die Datei mit **Datei herunterladen**
   herunter – auch später noch einmal, unverändert.

Rechnungen buchen im **Soll** des Debitors, Gutschriften und Stornorechnungen im **Haben**. Belegfeld 1
ist die Rechnungsnummer, im Buchungstext stehen Belegart, Nummer und Kunde. Eine Rechnung, die später
storniert wurde, wird trotzdem exportiert – zusammen mit ihrer Stornorechnung. Jeder Beleg kommt nur
einmal in einen Exportlauf; Entwürfe nie.

**Zurücknehmen:** Konnte die Fibu eine Datei nicht einlesen, nehmen Sie den Lauf mit
**Zurücknehmen** zurück. Die Belege werden wieder exportierbar, die Datei entfällt, die Nummer wird
nicht wieder vergeben. Nehmen Sie nur Läufe zurück, die in der Fibu nicht gebucht sind.

> **Vor dem ersten echten Export:** Lassen Sie eine erste Datei von der Fibu bzw. der Steuerberatung
> zur Probe einlesen. DATEV-Importe scheitern gern an Kleinigkeiten wie der Kontenlänge oder einem
> BU-Schlüssel.

![Fibu-Export: Vorschau mit Buchungen und Belegen eines Kunden ohne Debitorenkonto (Demodaten)](bilder/fibu-export.jpg)

Rechte: **Fibu-Exporte ansehen** und Dateien herunterladen (Lagerleitung, ERP-Administration,
ERP-Revision); **an die Fibu exportieren**, einrichten und zurücknehmen (Lagerleitung,
ERP-Administration).

## 19. Chargenverwaltung

Eine **Charge** ist eine Menge eines chargenpflichtigen Artikels mit gemeinsamer Herkunft – z. B.
die Säcke Rohkaffee aus einer Lieferung. Jede Charge hat eine eindeutige **Chargennummer** (z. B.
RM-20261127-0001: Präfix der Chargenart, Datum, laufende Nummer je Tag). Die **Lieferantencharge**
wird zusätzlich gespeichert und darf völlig anders aussehen. Chargen entstehen beim Zugang: im
Wareneingang (Kapitel 16), beim Einlagern bzw. Anfangsbestand (Kapitel 8) oder bei der
**Rückmeldung eines Fertigungsauftrags** (Kapitel 20). Eigene Abläufe für Röstung (Einbrand),
Mischung und Verpackung folgen in einer späteren Version.

**Liste:** Im Menü **Chargenverwaltung**. Suche nach Chargennummer, Lieferantencharge oder Artikel –
auch mit **Scannen** des Chargenetiketts. Filter: Status, **Mit Bestand** / **Aufgebraucht** /
**Alle Chargen**, Chargenart, Lager, **MHD bis**; Sortierung nach neuesten Eingängen, kürzestem MHD,
neuester Herstellung oder Chargennummer. Sie sehen die Chargen, die in Ihren Lagern liegen oder
lagen.

**Status (Qualität):**

| Status | Bedeutung |
| --- | --- |
| Freigegeben | verfügbar, kann ausgelagert werden |
| Quarantäne | gesperrt bis zur Prüfung (z. B. nach dem Wareneingang); zählt für den Bestellbedarf |
| Gesperrt | nicht verwendbar, mit Grund |
| Zurückgerufen | nicht verwendbar, mit Grund |

Nur freigegebene Chargen zählen unter **Bestände** und im Stücklistenbedarf als **verfügbar**, und
nur sie lassen sich in einem Fertigungsauftrag reservieren und verbrauchen. Für
den Bestellbedarf (Kapitel 16) und die Bestandsanzeige im Auftrag zählt Ware in Quarantäne mit – sie
ist im Haus und wird nach der Prüfung in der Regel freigegeben. Umlagern, Korrektur und Storno sind
in jedem Status möglich.

**Charge öffnen:** Ein Klick auf die Chargennummer zeigt die Charge mit den Reitern:

- **Übersicht** – Chargennummer, Lieferantencharge, Artikel, Chargenart, Lieferant, Ursprungsland,
  Wareneingang (mit Bestellung), Herstellungsdatum, Mindesthaltbarkeit, ursprüngliche Menge und
  aktueller Bestand (mit der für Fertigungsaufträge reservierten Menge). Bestände ergeben sich nur
  aus Buchungen und lassen sich hier nicht ändern.
- **Lagerbestände** – Bestand je Lager und Lagerplatz.
- **Warenbewegungen** – alle Buchungen der Charge mit Beleg.
- **Herkunft & Verwendung** – **Herkunft**: aus welchen Chargen diese Charge gefertigt wurde;
  **Verwendet in**: welche Chargen aus ihr entstanden sind – jeweils mit der tatsächlich
  verbrauchten Menge und dem Fertigungsauftrag (ein Klick öffnet ihn). Stornierte Rückmeldungen
  sind durchgestrichen und zählen nicht.
- **Dokumente** – die Lieferpapiere des Wareneingangs.
- **Änderungshistorie** – Anlage, Statuswechsel (mit Grund) und geänderte Stammdaten.

![Eine freigegebene Rohkaffeecharge aus einem Wareneingang (Demodaten)](bilder/charge-detail.jpg)

**Aktionen** (je nach Recht):

- **Geprüft – freigeben** bzw. **Freigeben** – die Charge wird verwendbar.
- **Sperren** und **Als zurückgerufen kennzeichnen** – nur mit **Grund**.
- **In Quarantäne setzen** – eine freigegebene Charge wieder zur Prüfung sperren.
- **Stammdaten ändern** – Lieferantencharge, Ursprungsland, Herstellungsdatum, MHD und Bemerkung.
  Chargennummer, Artikel und Mengen sind nicht änderbar. Bei Altbestand bleibt die
  Lieferantencharge leer.
- **Etiketten drucken** – Chargenetiketten.

**Chargenetiketten** zeigen groß die Chargennummer, dazu Artikelnummer und Bezeichnung,
Lieferantencharge, Herstellung, MHD, Ursprungsland und einen QR-Code. Ist für VAMIREO eine
öffentliche Adresse eingerichtet, öffnet der QR-Code mit dem Handy direkt die Charge; sonst enthält
er die Chargennummer, die Sie in der Chargenverwaltung mit **Scannen** lesen. Formate und Druck wie
in Kapitel 15.

Rechte: „Chargen ansehen“ (alle ERP-Rollen); „Chargen anlegen“, „Chargenstammdaten bearbeiten“,
„Chargen prüfen und freigeben“ sowie „Chargen sperren, in Quarantäne setzen oder als zurückgerufen
kennzeichnen“ (standardmäßig Lager und Lagerleitung).

## 20. Fertigungsaufträge

Ein Fertigungsauftrag fertigt einen **Fertigungs- oder Halbfertigteil** mit freigegebener Stückliste
(z. B. Röstkaffee aus Rohkaffee). Im Menü unter **Produktion** → **Fertigungsaufträge**. Die Liste
zeigt offene Aufträge (Filter: Entwürfe, geplant, freigegeben, in Produktion/teilfertig,
abgeschlossen, storniert, alle) mit gefertigter Menge, Status, Priorität und Termin.

**Anlegen** (Recht „Fertigungsaufträge verwalten“, standardmäßig Lagerleitung): **+ Neuer
Fertigungsauftrag**, Artikel suchen, gegebenenfalls **ohne Stückliste fertigen** (siehe unten), dann
**Sollmenge**, **Priorität** (hoch, normal, niedrig),
**Start-** und **Endtermin**, **Lagerplatz für die Fertigware** und optional ein **Materiallager**
(dann wird nur von dort reserviert) und eine Bemerkung. Die **Arbeitsgruppe** übernimmt VAMIREO als
Vorschlag aus dem Artikel (Kapitel 7); unter **Bearbeiten** wählen Sie bis zur Freigabe eine andere
aktive Gruppe oder „– keine –“. Danach steht sie fest – in der Auftragsansicht und auf dem
Ausdruck (Kapitel 20, Drucken). Die Materialliste wird aus der
freigegebenen Stückliste übernommen und **festgeschrieben** – je Material der Bedarf mit
Ausschusszuschlag. Spätere Stücklistenänderungen ändern den Auftrag nicht; im Entwurf übernimmt
**Bearbeiten** → **Stückliste neu übernehmen** die aktuelle Version.

**Ohne Stückliste:** Gibt es (noch) keine freigegebene Stückliste – etwa bei der Lohnfertigung mit
beigestelltem Material, Kapitel 7 –, kreuzen Sie beim Anlegen **ohne Stückliste fertigen** an. Der
Auftrag hat dann **keine Materialliste**, reserviert und verbraucht kein Material; die Rückmeldung
bucht nur die Fertigware auf den Lagerplatz. Die Auftragsansicht und der Ausdruck zeigen
„ohne Stückliste“. Das geht auch, wenn eine Stückliste vorhanden ist. Ein Fertigungsvorschlag für
einen Artikel ohne freigegebene Stückliste wird als Auftrag ohne Stückliste freigegeben.

![Fertigungsauftrag im Entwurf bearbeiten: Arbeitsgruppe als Vorschlag aus dem Artikel (Demodaten)](bilder/fertigungsauftrag-arbeitsgruppe.jpg)

**Status:** Entwurf → Geplant → Freigegeben → In Produktion → Teilfertig → Abgeschlossen; außerdem
Storniert. Menge, Termine, Plätze und Arbeitsgruppe lassen sich nur im Entwurf und geplant ändern.

**Freigeben und reservieren:** VAMIREO reserviert das Material für die offene Menge – bei
chargenpflichtigen Artikeln nach der Entnahmestrategie (FIFO/FEFO) aus **freigegebenen** Chargen,
nie aus Sperrlagern. Reicht das freie Material nicht, zeigt VAMIREO die **Fehlmengen**; der Auftrag
bleibt unverändert. Mit **Trotz Fehlmenge freigeben** reservieren Sie, was frei ist.

![Freigegebener Fertigungsauftrag mit Arbeitsgruppe und reservierten Rohkaffeechargen (Demodaten)](bilder/fertigungsauftrag.jpg)

Reservierte Mengen bleiben im Lager, sind aber **nicht mehr frei**: Sie lassen sich nicht auslagern
oder umlagern, zählen unter **Bestände** nicht als verfügbar und verringern den Bestellbedarf. In
der Tabelle **Material** stehen je Position Soll, Verbraucht, Offen und die Reservierungen (Platz,
Charge, MHD). Mit dem Recht „verwalten“:

- **Ändern** – die Reservierung einer Position auf andere Plätze oder Chargen verteilen (es werden
  nur Plätze mit freiem Bestand angeboten).
- **Neu reservieren** – alle Reservierungen neu vorschlagen, z. B. nach einem Wareneingang oder
  wenn eine Charge gesperrt wurde.

**Rückmelden** (Recht „Fertigungsaufträge zurückmelden“, standardmäßig Lager und Lagerleitung) –
auch in Teilmengen und mehrmals:

1. Gegebenenfalls **Produktion starten** (Status „In Produktion“).
2. **Rückmelden** – **Gutmenge** eintragen (vorbelegt mit der Restmenge), optional **Ausschuss**,
   den **Lagerplatz** der Fertigware, die **Arbeitsgruppe**, das Buchungsdatum und das **MHD** der
   neuen Charge (leer = aus der Standardhaltbarkeit des Artikels) sowie eine Arbeitsnotiz. Die
   Arbeitsgruppe ist mit der Gruppe des Auftrags vorbelegt; haben mehrere Gruppen an einem Auftrag
   gearbeitet, wählen Sie je Rückmeldung die Gruppe, die diese Menge gefertigt hat. Sobald
   Arbeitsgruppen gepflegt sind, ist sie Pflicht; angeboten werden nur aktive Gruppen. Die Liste der
   Rückmeldungen am Auftrag zeigt die Gruppe je Rückmeldung. Eine Auswertung des Erlöses je
   Arbeitsgruppe folgt in einer späteren Version.
3. Unter **Tatsächlicher Verbrauch** schlägt VAMIREO je Material Platz, Charge und Menge aus den
   Reservierungen vor. Tragen Sie die **tatsächlich verbrauchten** Mengen ein (z. B. nach dem
   Wiegen). Über **+ weitere Charge / weiterer Platz** nehmen Sie eine andere Charge dazu. Für
   jedes Material muss ein Verbrauch eingetragen sein.
4. **Auftrag mit dieser Rückmeldung abschließen** ist angekreuzt, wenn die Sollmenge erreicht ist.
5. **Rückmeldung buchen**.

![Rückmeldung einer Teilmenge mit Ausschuss (Demodaten)](bilder/fertigung-rueckmeldung.jpg)

Verbrauch und Zugang werden in **einem** Lagerbeleg der Art **Fertigung** gebucht. Bei
chargenpflichtiger Fertigware entsteht je Rückmeldung eine **neue Charge** (Chargenart nach dem
Artikel); VAMIREO verknüpft sie mit allen verbrauchten Chargen und Mengen (siehe Chargenverwaltung →
**Herkunft & Verwendung**). Verarbeitet werden nur **freigegebene** Chargen – eine gesperrte,
zurückgerufene oder in Quarantäne stehende Charge wird abgewiesen. Mehr als die Sollmenge
(**Überproduktion**) darf nur buchen, wer Fertigungsaufträge verwalten darf. Ein Doppelklick bucht
nicht doppelt.

![Neue Röstkaffeecharge mit ihrer Rohkaffeecharge als Herkunft (Demodaten)](bilder/charge-herkunft.jpg)

Die Tabelle **Material** zeigt danach den Verbrauch und – bei Abweichung – das Soll für die
gebuchte Gutmenge mit der Differenz (Mengenbilanz). Unter **Rückmeldungen** stehen Beleg, Datum,
Gutmenge und Ausschuss, neue Charge (ein Klick öffnet sie) und die verbrauchten Chargen.

**Abschließen** (verwalten): hebt offene Reservierungen auf und zeigt Materialien, bei denen der
Verbrauch vom Soll abweicht. Danach ist keine Rückmeldung mehr möglich.

**Rückmeldung stornieren:** in der Zeile der Rückmeldung **Stornieren** – Verbrauch und Fertigware
werden zurückgebucht, die Chargenbeziehung gilt als storniert. Bei einem offenen Auftrag wird das
Material wieder reserviert; ein abgeschlossener Auftrag wird wieder geöffnet (Teilfertig). Eigene Rückmeldungen können Sie am selben Tag stornieren, sonst die Lagerleitung. Ist die
Fertigware schon verbraucht oder umgelagert, ist kein Storno möglich. Rückmeldungen werden nur hier
storniert, nicht unter **Bewegungen**.

**Stornieren** (verwalten, mit Grund): nur solange keine Rückmeldung gebucht ist; Reservierungen
werden aufgehoben.

### Rösten: Röstmeldung und Einbrand

Ist der Artikel als Fertigungsstufe **Röstung** eingestellt (Kapitel 7), wird jeder Röstvorgang
einzeln gemeldet – z. B. ein 25-kg-Röster ergibt eine Röstmeldung je 25 kg Rohkaffee. Der
Fertigungsauftrag zeigt oben „Röstauftrag · Röstvorgänge gebucht … · noch offen ca. …“ (offener
Rohkaffee-Bedarf geteilt durch die größte Rösterkapazität) und den Einbrand der bisherigen
Röstvorgänge.

So erfassen Sie einen Röstvorgang: **Rückmelden** öffnet die **Röstmeldung**.

1. **Röster** wählen (die Kapazität steht dahinter) und die **Röstzeit** prüfen (vorbelegt mit jetzt).
2. **Rohkaffee-Einsatz (kg)** – vorbelegt mit der Kapazität bzw. dem offenen Bedarf. VAMIREO
   verteilt ihn unter **Tatsächlicher Verbrauch** auf die reservierten Rohkaffee-Chargen; ändern
   Sie die Mengen, falls andere Säcke verwendet wurden.
3. **Röstkaffee gewogen (kg)** – das Gewicht nach dem Abkühlen, z. B. 21 kg. Optional **Ausschuss**.
4. Unter den Feldern steht sofort das Ergebnis, z. B. „Einsatz 25 kg · Röstkaffee 21 kg · Einbrand
   4 kg = 16 % (Richtwert 16 % ± 3)“. Liegt der Einbrand außerhalb der Toleranz, ist die Zeile
   gelb hinterlegt mit „weicht vom Richtwert ab; Sie können trotzdem buchen“.
5. **Rückmeldung buchen** – Rohkaffee wird abgebucht, der Röstkaffee als **neue Röstcharge**
   zugebucht und mit den Rohkaffee-Chargen verknüpft.

![Röstmeldung: Röster 1, 25 kg Rohkaffee, 21 kg Röstkaffee (Demodaten)](bilder/roestmeldung.jpg)

**Einbrand** = Einsatz − Röstkaffee − Ausschuss, in % des Einsatzes. Der Ausschuss (z. B. eine
verbrannte Röstung) wird getrennt ausgewiesen und zählt nicht als Einbrand. Mitarbeiter ist das
angemeldete Konto. Abgewiesen wird eine Röstmeldung ohne Röster, mit mehr Einsatz als die
Kapazität des Rösters, mit mehr Röstkaffee und Ausschuss als Einsatz oder mit einer Röstzeit in der
Zukunft. Die Röstdaten stehen bei jeder Rückmeldung unter **Rückmeldungen** (Röster, Zeit,
Einsatz, Einbrand) und im Röstprotokoll; eine stornierte Röstmeldung zählt dort nicht mehr.

Tipp für die Stückliste: Bei rund 16 % Einbrand braucht 1 kg Röstkaffee etwa 1,19 kg Rohkaffee
(1 ÷ 0,84). Tragen Sie den Einbrand nicht als Ausschusszuschlag ein – der tatsächliche Einbrand
kommt aus jeder Röstmeldung.

### Röstprotokoll

Unter **Produktion** → **Röstprotokoll** stehen alle Röstvorgänge mit Röstzeit, Auftrag und Sorte,
Röster, Rohkaffee-Chargen, Röstcharge, Einsatz, Röstkaffee, Einbrand (kg und %, mit Richtwert)
und Mitarbeiter. Filter: **Von/Bis**, **Sorte**, **Röster**, **nur Abweichungen**. Darüber stehen
die Summen und der **gewichtete Einbrand** (Summe Einbrand ÷ Summe Einsatz) – Grundlage für
Produktions- und Zollauswertungen. **PDF** und **CSV** übernehmen die gewählten Filter. Lesen
darf, wer Fertigungsaufträge ansehen darf.

![Röstprotokoll mit Summen und einer Abweichung vom Richtwert (Demodaten)](bilder/roestprotokoll.jpg)

### Drucken

**Drucken (PDF)** öffnet den Fertigungsauftrag als Arbeitspapier für die Werkstatt: Auftragsnummer,
Artikel, Sollmenge, Termine, Lagerplatz der Fertigware, **Arbeitsgruppe** und ein **QR-Code**, der den Auftrag in
VAMIREO öffnet (z. B. mit dem Handy). Darunter die **Materialliste** mit Sollmenge und den
reservierten Plätzen und Chargen (mit MHD) sowie Felder für den **Ist-Verbrauch**, dann
**Gutmenge**, **Ausschuss**, **Datum**, **Name/Unterschrift** und **Notizen**. Material aus einer
Unterstufe ist mit „aus FA-…“ gekennzeichnet. Vor der Freigabe trägt das Papier den Vermerk
**„Nicht freigegeben“** und das Wasserzeichen „Entwurf“ – dann ist noch nichts reserviert. Gebucht
wird die Rückmeldung immer in VAMIREO; das Papier ersetzt die Buchung nicht. Drucken darf, wer
Fertigungsaufträge ansehen darf; stornierte Aufträge werden nicht gedruckt.

### Mehrere Stufen: Unterstufen anlegen

Ein Fertigungsauftrag fertigt nur **eine** Stufe – seine direkten Materialien. Beispiel Rösterei:
Stufe 1 **Röstkaffee** aus Rohkaffee, Stufe 2 **Kaffee 250 g** aus Röstkaffee, Tüte und Etikett.
Legen Sie den Auftrag für das Endprodukt (Stufe 2) an und klicken Sie **Unterstufen anlegen**
(Recht „Fertigungsaufträge verwalten“):

- Für jedes Fertigungs- oder Halbfertigteil der Materialliste prüft VAMIREO, was fehlt: offener
  Bedarf minus eigene Reservierung, minus freier Bestand, minus bereits verknüpfte Unterstufen.
- Für die Fehlmenge entsteht ein **verknüpfter Fertigungsauftrag** im Status **Geplant** – mit
  Mindestlos und Rundung, Endtermin einen Tag vor dem Starttermin der oberen Stufe (sonst deren
  Endtermin), gleichem Lagerplatz und Materiallager. Hat die Unterstufe selbst wieder
  Halbfertigteile, geht es **über alle Stufen** weiter.
- Mehrfaches Klicken legt nichts doppelt an; ist nichts zu fertigen, sagt VAMIREO das.

![Auftrag für das Endprodukt mit angelegter Unterstufe für den Röstkaffee (Demodaten)](bilder/fertigungsauftrag-unterstufen.jpg)

Die Aufträge sind verknüpft: Oben steht **Unterstufen** bzw. **Für Auftrag**, in der Materialliste
„aus FA-…“ – jeweils anklickbar. Unterstufen zählen in der Bedarfsauflösung als „in Fertigung“, es
entsteht also kein zusätzlicher Fertigungsvorschlag.

Wird die Unterstufe zurückgemeldet, **reserviert VAMIREO die neue Fertigware sofort für den
übergeordneten Auftrag** – soweit dieser freigegeben ist, dort noch Material fehlt und die neue
Charge verwendbar ist. Den übergeordneten Auftrag können Sie deshalb schon vorher „trotz
Fehlmenge“ freigeben; ein „Neu reservieren“ ist nicht nötig.

### Fertigungsvorschläge

Unter **Produktion** → **Fertigungsvorschläge** schlägt VAMIREO vor, was gefertigt werden muss – für
jeden Fertigungs- und Halbfertigteil mit freigegebener Stückliste. Gerechnet wird wie bei den
Bestellvorschlägen (Kapitel 16), nur mit **in Fertigung** (Restmengen offener Fertigungsaufträge)
statt „offen bestellt“:

- **Bedarf** aus bestätigten Kundenaufträgen, aus dem Material offener Fertigungsaufträge und aus
  den Stücklisten übergeordneter Fertigungsvorschläge – die Auflösung geht über **alle Stufen**
  (z. B. Geschenkset → Hausmischung → Röstkaffee → Rohkaffee).
- Liegt der ermittelte Bestand unter dem Mindestbestand oder unter 0, entsteht ein Vorschlag bis zum
  Sollbestand, mit Mindestlos und Rundung. Die Komponenten erhalten daraus **sofort** Bedarf – bei
  Einkaufsteilen und Verbrauchsmaterial einen Bestellvorschlag.
- **Bedarf aus:** nennt die Herkunft; Kundenaufträge und Fertigungsaufträge lassen sich anklicken.

![Fertigungsvorschlag für Röstkaffee mit Herkunft des Bedarfs aus zwei Fertigungsaufträgen (Demodaten)](bilder/fertigungsvorschlaege.jpg)

Mit dem Recht „Fertigungsaufträge verwalten“ (standardmäßig Lagerleitung):

- **Menge ändern** – wie beim Bestellvorschlag: leer = berechnet, sonst „von Hand“ mit
  **zurücksetzen**. Die Handmenge wird auch für die Auflösung der Stückliste verwendet.
- **Freigeben** – erzeugt einen **Fertigungsauftrag im Status Geplant** mit der Herkunft des
  Bedarfs und öffnet ihn. Ergänzen Sie Lagerplatz und Termine und geben Sie ihn frei. Der Auftrag
  zählt ab sofort als „in Fertigung“; der Vorschlag ist erledigt.
- **Bedarf prüfen** – rechnet alle Vorschläge neu.

Fehlt ein Sollbestand und gibt es nur eine Mindestbestands-Unterschreitung, steht **Klärungsbedarf**
unter dem Vorschlag; eine Handmenge macht ihn freigabefähig.

**Hinweise im Fertigungsauftrag:** Ein Auftrag aus einem Vorschlag zeigt unter **Herkunft**, woher
der Bedarf kam. Wird ein zugrunde liegender Kundenauftrag später **storniert** oder **verringert**,
bleibt der Fertigungsauftrag bestehen und zeigt oben einen Hinweis – die Mehrmenge geht ins Lager,
wenn Sie ihn nicht anpassen oder stornieren.

Noch nicht vorhanden: eigene Abläufe für Röstung (Einbrand), Mischung und Verpackung.

# Teil C – ERP-Einstellungen

Diese Seiten stehen im Bereich **erp** unter **Einstellungen** und gehören – je nach Recht – zur
ERP-Administration, Lagerleitung oder Auftragsbearbeitung.

## 21. ERP-Einstellungen

Im Bereich erp unter **Einstellungen**:

- **Fachbereiche** – die Fachbereiche der Einrichtung (z. B. Werkstatt, Wohnen), denen Sie die
  Standorte der Lager zuordnen (Kapitel 13). Die Tabelle zeigt, wie viele Standorte einen Fachbereich
  nutzen. Fachbereiche werden umbenannt oder deaktiviert, nicht gelöscht; ein deaktivierter
  Fachbereich steht für neue Standorte nicht mehr zur Wahl. Pflege: ERP-Administration (Recht
  „Fachbereiche pflegen“).

  ![Die Fachbereiche mit der Zahl der Standorte, Umbenennen und Deaktivieren (Demodaten)](bilder/fachbereiche.jpg)

- **CSV-Import** – Artikel, Preise sowie Kunden und Lieferanten mit Vorschau. Bei Kunden-/
  Lieferantendateien ohne Spalte „Kunde“ wählen Sie, ob die Datei Kunden oder Lieferanten enthält.
- **Einheiten & Gruppen** – in vier Reitern: **Artikel** (Einheiten, Artikelgruppen, Preisgruppen),
  **Lager** (Buchungsgründe, Chargenarten), **Auftragsbearbeitung** (Zahlungs- und Versandbedingungen)
  und **Fibu** (Zahlungsarten, Sachkonten, Steuersätze). Bezeichnungen korrigieren Sie mit **Ändern** neben dem
  Eintrag, dann **Übernehmen** (Escape bricht ab) – auch wenn der Eintrag schon verwendet wird.
  Ausgegebene Belege behalten den Text von damals; Kunden, Artikel und Preise zeigen sofort die neue
  Bezeichnung. Bei Konditionen und Steuersätzen lässt sich ebenso die **Kennung** ändern oder leeren.
  Den Code einer Einheit, an der schon Artikel hängen, ändern Sie nicht; legen Sie bei Bedarf eine neue
  an. Nicht mehr benötigte Einträge deaktivieren Sie.

  ![Einheiten & Gruppen, Reiter Auftragsbearbeitung mit den Zahlungsbedingungen und „Ändern“ (Demodaten)](bilder/einheiten-gruppen.jpg)

  Inhalt der Reiter: Einheiten (mit **UN/ECE-Code** für die E-Rechnung, z. B. H87 für Stück
  oder KGM für Kilogramm; für die mitgelieferten Einheiten vorbelegt), Artikel- und Preisgruppen
  (siehe unten), Buchungsgründe, die Konditionen
  für Kunden und Lieferanten (vor dem Import anlegen) sowie die **Steuersätze** (vorbelegt: 19 %, 7 %,
  0 %). Eine Änderung des Prozentsatzes gilt nur für neue Bestellungen. Im Artikel-CSV-Import ordnet
  die Spalte „Steuersatz“ über Kennung, Bezeichnung oder Prozentwert zu. Die Spalte **DATEV-BU**
  nimmt den BU-Schlüssel für den Fibu-Export auf (1 bis 4 Ziffern); leer lassen, wenn die
  Erlöskonten in der Fibu Automatikkonten sind (Kapitel 18).
- **Sachkonten** (unter Einheiten & Gruppen, Reiter Fibu) – die Gegenkonten (Erlöskonten) für den
  Fibu-Export: **Kontonummer** (nur Ziffern, führende Nullen bleiben, z. B. 08400) und
  **Bezeichnung**. Aus dieser Liste wählen Sie das Gegenkonto am Verkaufspreis (Kapitel 7) und in der
  Rechnungsposition (Kapitel 18). Die Spalte **Preise** zählt, wie viele Preise ein Sachkonto
  verwenden. Die Kontonummer lässt sich mit **Ändern** korrigieren, solange kein Preis und keine
  Rechnung sie verwendet; danach legen Sie ein neues Sachkonto an und deaktivieren das alte. Die
  Bezeichnung ist immer änderbar. Beim Update auf 0.8.0 übernimmt VAMIREO die Gegenkonten, die schon
  an Verkaufspreisen stehen, als Sachkonten mit der Bezeichnung „Sachkonto“ und der Nummer, z. B.
  „Sachkonto 8400“ – bitte danach sinnvoll benennen. Pflege: Recht „Kataloge pflegen“ (Lagerleitung, ERP-Administration).

  ![Einheiten & Gruppen, Reiter Fibu mit den Sachkonten (Demodaten)](bilder/sachkonten.jpg)

- **Preisgruppen** (unter Einheiten & Gruppen) – Gruppen für Verkaufs- oder Einkaufspreise, die Spalte
  **Preise** zählt die Preise darin. Mit **Als Standard** wird eine aktive Verkaufsgruppe zur
  **Standard-Preisgruppe**: Ihre Preise gelten dann auch für alle Kunden ohne eigene Preisgruppe. Es
  gibt höchstens eine; **Kein Standard** nimmt die Markierung zurück, eine deaktivierte Gruppe
  verliert sie. Nach dem Update auf 0.3.2 ist die mitgelieferte Gruppe **Kundenpreis** Standard.
  Kunden mit eigener Preisgruppe und Preise ohne Preisgruppe sind davon nicht betroffen.

  ![Preisgruppen mit der Standard-Preisgruppe „Kundenpreis“ und den Schaltflächen „Als Standard“ (Demodaten)](bilder/preisgruppen.jpg)

- **Chargenarten** (unter Einheiten & Gruppen) – Bezeichnung, **Präfix** der Chargennummer und ob
  neue Chargen **In Quarantäne bis zur Prüfung** beginnen oder **Sofort freigegeben** sind.
  Vorbelegt: Rohmaterialcharge RM (Quarantäne) sowie Röstcharge RO, Mischcharge MI,
  Verpackungscharge VP und Fertigwarencharge FE (sofort freigegeben). Nicht mehr benötigte
  Chargenarten deaktivieren Sie; bestehende Chargen behalten ihre Art.
- **Lagerzuordnung** – wer welche Lager sieht (direkt oder über Lagergruppen).
- **Inventurschwelle** – ab welcher Abweichung in Prozent eine gezählte Position als auffällig
  markiert wird (vorbelegt 5 %; bei Buchbestand 0 jede Abweichung). Die Schwelle wird beim Start der
  Zählung in die Inventur übernommen. Darunter **Kommentar bei auffälligen Abweichungen verlangen**:
  ausgeschaltet (vorbelegt) ist der Kommentar freiwillig, eingeschaltet braucht jede auffällige
  Position vor der Übergabe zur Prüfung einen Kommentar. Der Schalter gilt sofort, auch für laufende
  Inventuren. Pflege: ERP-Administration.
- **Einkauf** – die **Lieferadresse**, die auf jeder neuen Bestellung steht (bereits erstellte
  Bestellungen behalten ihre Adresse), und **Nach der Prüfung umbuchen nach**: der Lagerplatz, in
  den geprüfte Wareneingänge umgebucht werden (Kapitel 16; leer = keine Umbuchung; Wareneingangs-,
  Sperr- und Ausschusslager sind nicht wählbar).
- **Röster** – Name und **Kapazität** in kg je Röstvorgang; deaktivierte Röster stehen in der
  Röstmeldung nicht mehr zur Wahl. Pflege: ERP-Administration.
- **Arbeitsgruppen** – **Name** und **Kostenstelle** (optional, Text – führende Nullen bleiben, z. B.
  0815). Arbeitsgruppen ordnen Sie dem Artikel zu (Kapitel 7); der Fertigungsauftrag schlägt sie
  vor, und jede Rückmeldung nennt die Gruppe, die gefertigt hat (Kapitel 20). Die Kostenstellen der
  aktiven Gruppen stehen am Verkaufspreis und in der Rechnung zur Auswahl. Die Tabelle zeigt, wie viele Artikel und Fertigungsaufträge eine Gruppe
  verwenden. Eine verwendete Gruppe lässt sich nur **deaktivieren** (dann wird sie nicht mehr
  angeboten); unbenutzte Gruppen lassen sich **löschen**. Pflege: ERP-Administration (Recht
  „Arbeitsgruppen mit Kostenstelle pflegen“).
- **Firmendaten für Belege** – Name, Zusatz (z. B. Betrieb), Anschrift, Telefon, E-Mail, Internet,
  Bank mit IBAN und BIC, USt-IdNr., Steuernummer, Registergericht und -nummer, Geschäftsführung,
  **Ansprechpartner für Rechnungen** (für die E-Rechnung), ein Zusatztext und die Gültigkeitsdauer
  neuer Angebote. Diese Angaben erscheinen im Briefkopf und in der Fußzeile aller Belege ohne eigenes
  Formular und in den Daten der E-Rechnung; das Logo kommt aus sys → Organisation. Pflege:
  ERP-Administration.
- **Formulare für Belege** – eigenes Briefpapier als PDF (siehe unten). Pflege: ERP-Administration.
- **Textbausteine** – Vorlagen für Kopftext, Schlusstext und Freitextzeilen sowie den **Hinweis
  Lohnanteil** auf Angeboten, Auftragsbestätigungen und Rechnungen (mit Platzhalter `{lohnanteil}`;
  eine Vorlage lässt sich als **Vorschlag** für neue Belege markieren). Pflege: Auftragsbearbeitung und ERP-Administration.
- **E-Mail-Texte** – Betreff und Text der E-Mails, mit denen Belege versendet werden (siehe unten).
  Pflege: Recht „Kataloge pflegen“ (Lagerleitung, ERP-Administration).

![Arbeitsgruppen mit Kostenstelle und Verwendung in Artikeln und Fertigungsaufträgen (Demodaten)](bilder/arbeitsgruppen.jpg)

### E-Mail-Texte für Belege

Unter Einstellungen → **E-Mail-Texte** gibt es je Belegart eine Vorlage: Angebot,
Auftragsbestätigung, Lieferschein, Rechnung, Gutschrift, Stornorechnung und Bestellung. Wählen Sie
die **Vorlage**, ändern Sie **Betreff** und **Text** und **Speichern** Sie. Platzhalter in doppelten
geschweiften Klammern setzt VAMIREO beim Versand ein, z. B. `{{anrede}}`, `{{belegnummer}}`,
`{{belegdatum}}`, `{{firma}}`; bei Rechnungen auch `{{betrag}}`, `{{zahlungsbedingung}}` und
`{{anlagen}}` (Liste der Begleitpapiere). Die Liste unter dem Text nennt alle Platzhalter der
Vorlage; `{{belegnummer}}` ist Pflicht. **Vorschau** zeigt den Text mit Beispielwerten,
**Standardtext verwenden** stellt den mitgelieferten Text wieder her.

Beim Senden ist der Text aus der Vorlage vorbelegt. Mit **Betreff und Text ansehen oder ändern**
lässt er sich für diesen einen Versand anpassen; die Vorlage bleibt dabei unverändert. Im
Versandprotokoll und im Audit-Protokoll steht nicht, was geschrieben wurde.

![E-Mail-Texte für Belege: Vorlage „Rechnung“ mit Platzhaltern (Demodaten)](bilder/mail-texte.jpg)

### Formulare für Belege

Statt des Briefkopfs aus den Firmendaten können Belege auf **eigenem Briefpapier** gedruckt werden.
Kopf, Fuß, Logo, Rücksendezeile und Bankangaben stehen dann im Formular; VAMIREO druckt nur Anschrift,
Infoblock (rechts, auf Höhe der Anschrift), Text und Positionen in den freien Bereich (DIN 5008
Form B).

1. Einstellungen → **Formulare für Belege** → **Neues Formular**: Name, **Belegarten** (Angebot,
   Auftragsbestätigung, Lieferschein, Rechnung, Gutschrift, Stornorechnung, Bestellung) und die **Zuordnung** –
   Mitarbeitende direkt oder Gruppen aus der Lagerzuordnung. **Anlegen**.
2. Unter **Neue Fassung** das PDF wählen: **A4 hoch**, eine Seite (gilt für alle Seiten) oder zwei
   Seiten (**Seite 1** und **Folgeseite**), alle Schriften eingebettet, keine Formularfelder,
   höchstens 5 MB. Andere Dateien weist VAMIREO mit Begründung ab.
3. **Ränder** in mm einstellen (oben für Seite 1 und für Folgeseiten, unten, links, rechts) und mit
   **Probedruck** prüfen: Ein zweiseitiger Musterbeleg mit Demodaten zeigt, ob Anschriftfeld,
   Infoblock und Text in die freien Flächen passen. Gespeichert wird dabei nichts.
4. **Gültig ab** wählen und **Fassung hochladen**.

![Formulare für Belege: Liste mit einem noch unbenutzten Testformular (Löschen) und Formular mit Belegarten und Zuordnung (Demodaten)](bilder/formulare.jpg)

![Fassungen eines Formulars mit Rändern und Probedruck (Demodaten)](bilder/formular-fassungen.jpg)

![Probedruck: Musterbeleg auf dem Briefpapier, Seite 1 (Demodaten)](bilder/formular-probedruck.jpg)

Eine Fassung, die schon gilt, wird nie geändert – so sehen ältere Belege beim erneuten Drucken
gleich aus. Für ein neues Briefpapier laden Sie eine **neue Fassung** mit späterem „Gültig ab“ hoch;
gedruckt wird immer die Fassung, die am **Belegdatum** gilt (gibt es dann noch keine, der Briefkopf
aus den Firmendaten).

**Löschen:** Eine Fassung lässt sich mit **Löschen** entfernen, solange sie noch nicht gilt oder noch
kein Beleg mit diesem Formular ab ihrem „Gültig ab“ existiert – etwa ein Testupload von heute. Ein
ganzes Formular mit allen Fassungen und Zuordnungen löschen Sie mit **Löschen** in der Liste oder
**Formular löschen** in der Bearbeitung, solange es auf keinem Beleg steht (auch nicht auf Entwürfen
oder bestätigten Auftragsfassungen); VAMIREO fragt vorher nach. Steht ein Formular schon auf
Belegen, fehlt der Knopf: Setzen Sie es dann auf **inaktiv**; es steht nicht mehr zur Wahl, bereits
zugewiesene Belege behalten es.

Im Belegkopf wählen die zugeordneten Mitarbeitenden das **Formular** (Kapitel 17 und 18); ist genau
eines zugeordnet, wird es vorgeschlagen. Auftrag, Lieferschein, Rechnung und Gutschrift übernehmen
das Formular des Vorgängerbelegs, wenn es aktiv ist und für die Belegart gilt; eine Stornorechnung nutzt auch ein
Formular für Gutschriften. Bestellungen an Lieferanten wählen ihr Formular in der Bestellung
(Kapitel 16, auch nach der Freigabe). Packzettel, Fertigungsaufträge, Bestandslisten und
Röstprotokolle sind interne Ausdrucke und werden immer ohne Formular gedruckt. Für die Daten der
E-Rechnung zählen weiterhin die Firmendaten – sie sollten zum Briefpapier passen.

# Teil D – Hilfe

## 22. Handbuch, Info und Changelog

Unter **Info** im Menü (oder Mein Profil → **Info und Handbuch**) finden alle Angemeldeten:

- **Software-Info:** Version von Oberfläche und Server, Helpdesk, Lizenz.
- **Changelog:** was sich mit jeder Version geändert hat, neueste Version oben.
- **Benutzerhandbuch:** dieses Handbuch. Es passt immer zur installierten Version. Ohne Anmeldung
  erreichen Sie es über den Link **Handbuch** unter der Anmeldung oder die Adresse `/handbuch`.
- **Administrationshandbuch:** nur für Konten mit Sys-Rechten.

![Das Benutzerhandbuch mit Suche und Inhaltsverzeichnis (Demodaten)](bilder/handbuch.jpg)

So arbeiten Sie mit dem Handbuch:

- **Suchen:** Geben Sie oben ein oder mehrere Wörter ein. Die Trefferliste nennt den Abschnitt und
  einen Ausschnitt; die Fundstellen sind markiert. Ein Klick springt zum Abschnitt. Mehrere Wörter
  müssen alle vorkommen.
- **Inhalt:** Das Inhaltsverzeichnis springt zu jedem Kapitel. Jedes Kapitel hat eine feste
  Adresse; **Link kopieren** neben der Überschrift legt sie in die Zwischenablage.
- **Hilfe zu einer Seite:** Das **?** oben rechts auf vielen Seiten öffnet den passenden Abschnitt.
- **Drucken:** **Drucken / als PDF speichern** druckt das ganze Handbuch oder – unter **Umfang** – nur
  ein Kapitel. Im Druck stehen Inhaltsverzeichnis, Version, Datum und Seitenzahlen; Menü und Suche
  entfallen. Als PDF speichern Sie über den Druckdialog des Browsers.

# Anhang

## Rollen im Überblick

| Rolle | Bereich | Wofür |
| --- | --- | --- |
| Lager | erp | Ein-, Aus- und Umlagern sowie Wareneingang in den zugeordneten Lagern, Chargen prüfen und freigeben, Fertigungsaufträge zurückmelden, Lieferscheine buchen, Retouren erfassen, Inventur zählen |
| Lagerleitung | erp | zusätzlich Anfangsbestand, Korrektur, Storno, Preise, Stücklisten freigeben, Bestellvorschläge freigeben, Bestellungen versenden, Fertigungsaufträge anlegen, freigeben und abschließen, Retouren prüfen, Inventur prüfen, freigeben und buchen, Fibu-Export, E-Mail-Texte |
| ERP-Administration | erp | Stammdaten, Lager, Fachbereiche, Zuordnungen, Kataloge, Arbeitsgruppen, Preise, Retouren prüfen, Fibu-Export, E-Mail-Texte |
| ERP-Revision | erp | Lesen und Prüfen im ERP |
| Auftragsbearbeitung | erp | Angebote, Aufträge, Lieferscheine, Retouren, Rechnungen, Gutschriften und Stornorechnungen, Ansprechpartner, Lieferanschriften, Textbausteine, Verkaufspreise mit Material- und Lohnanteil |
| Systemadministration | sys | Benutzer, Rollen und Rechte, Organisation, Anbindungen, Einstellungen, Audit-Protokoll |
| Verzeichnis-Administration (AD) | sys | Einstellungen und Test der AD-Anbindung |

Systemadministration und Verzeichnis-Administration sind Administrationsrollen: nur für lokale
Konten, mit Zwei-Faktor-Anmeldung und nicht zusammen mit fachlichen Rollen. Die genauen Rechte der
ERP-Rollen legt die Systemadministration unter „Rollen und Rechte“ fest.

## Hilfe

Bei Fragen wenden Sie sich zuerst an Ihre Lagerleitung oder Administration. Technische Unterstützung:
VAMIREO@warnecke.cloud. Die installierte Version finden Sie unter Info → Software-Info.

## Änderungen an diesem Handbuch

- **Version 1.1.0** – Kapitel 7: neuer Abschnitt „Produktfotos“ (Reiter Fotos, Hauptfoto, kleine
  Bilder in Liste, Suche, Buchen und Belegpositionen), Bilder neu; Kapitel 8: Foto beim Buchen;
  Kapitel 15: Kartonetikett mit Foto, zwei Bilder neu; Kapitel 17: Positionen zweizeilig,
  Hinweis Lohnanteil auf dem Angebot; Kapitel 18: Hinweis Lohnanteil auf der Auftragsbestätigung,
  Lieferscheinpositionen zweizeilig; Kapitel 21: Textbausteine für alle drei Belegarten; Bilder der
  Belegmasken und -PDFs neu.
- **Version 1.0.0** – Nur Stand angepasst; keine Änderung an Funktionen gegenüber 0.8.1.
- **Version 0.8.1** – Kapitel 10 (Inventur): Kommentar bei Abweichungen freiwillig, auffällige
  Abweichungen markiert, Bild neu; Kapitel 21: Schalter „Kommentar bei auffälligen Abweichungen
  verlangen“.
- **Version 0.8.0** – Kapitel 7: Gegenkonto und Kostenstelle am Verkaufspreis als Auswahl aus
  Sachkonten und Arbeitsgruppen, Bild neu; Kapitel 18: dieselbe Auswahl in der Rechnungsposition,
  Bild neu; Kapitel 20: Arbeitsgruppe je Rückmeldung, Bild neu; Kapitel 21: neuer Abschnitt
  „Sachkonten“ im Reiter Fibu mit Bild.
- **Version 0.7.1** – Kapitel 7: Lagerführung bei allen Artikelarten außer Dienstleistung,
  unbenutzte Artikel löschen; Bilder der Artikelkarte neu aufgenommen.
- **Version 0.7.0** – Kapitel 7: Ablauf der Lohnfertigung ohne Stückliste, neuer Abschnitt
  „Kundenartikelnummern“ mit Bild; Kapitel 18: Lieferscheine aus Aufträgen schlagen höchstens den
  freien Bestand vor, neuer Sammellieferschein mit Bild, Rechnung aus einem Sammellieferschein;
  Kapitel 20: Fertigungsauftrag ohne Stückliste.
- **Version 0.6.0** – Kapitel 7: neue Artikelart „Beistellung“ mit Eigentümer (Kunde) und
  Lagerführung, neuer Abschnitt „Beistellung für die Lohnfertigung“ mit Bild.
- **Version 0.5.1** – Kapitel 18: Der Rechnungsentwurf rechnet während der Eingabe, Gegenkonto und
  Kostenstelle zeigen den Vorschlag; Kapitel 21: Einheiten & Gruppen in Reitern, Bezeichnungen mit
  „Ändern“ korrigieren, neues Bild.
- **Version 0.5.0** – Kapitel 12: Debitorenkonto beim Kunden; Kapitel 18: Betreff und Text beim
  Versand ansehen und ändern, neuer Abschnitt „Fibu-Export (DATEV)“ mit Bild; Kapitel 21:
  DATEV-BU-Schlüssel bei den Steuersätzen, neuer Abschnitt „E-Mail-Texte für Belege“ mit Bild;
  Rollen im Überblick ergänzt.
- **Version 0.4.0** – Kapitel 10 heißt jetzt „Bewegungen und Inventur“: neuer Abschnitt
  „Inventur“ (Voll-, Teil- und Erstinventur, Sperre der Lager, Inventurliste, Mengen erfassen am
  Gerät, Funde, Kommentarpflicht, Prüfung mit Nachzählung, Vier-Augen-Prinzip, Inventurbericht,
  Hinweiswerte, Abbrechen) mit sechs neuen Bildern; Kapitel 8: Sperre während einer Inventur;
  Kapitel 21: Inventurschwelle; Rollen im Überblick ergänzt.
- **Version 0.3.2** – Kapitel 7: welcher Verkaufspreis gilt, Gegenkonto und Kostenstelle am
  Verkaufspreis, Schaltfläche „Anteile / Fibu“; Kapitel 12: Kunden ohne Preisgruppe; Kapitel 17:
  Standard-Preisgruppe in der Preisfindung und Hinweis bei Preisen in einer anderen Gruppe;
  Kapitel 18: Gegenkonto und Kostenstelle in der Rechnung, fehlender Hinweis Lohnanteil;
  Kapitel 21: Preisgruppen mit Standard. Bilder „Preise“, „Rechnungsentwurf“ und „Rechnung aus
  Lieferscheinen“ neu aufgenommen, Bild „Preisgruppen“ neu.
- **Version 0.3.1** – Keine inhaltliche Änderung (neuer Befehl für den Betrieb, siehe
  Administrationshandbuch B13).
- **Version 0.3.0** – Kapitel 18: neuer Abschnitt „Begleitpapiere“ zur Rechnung (Hochladen,
  Reihenfolge, Grenzen, Festschreiben beim Ausgeben, Versand als eigene Dateien, zusätzliche Belege
  in der E-Rechnung), mit Bildschirmfoto; Versand und Rechte ergänzt. Bilder „Rechnung aus
  Lieferscheinen“ und „Rechnungsentwurf“ neu aufgenommen.
- **Version 0.2.2** – Kapitel 5: Hinweis „Keine Verbindung zum Server“ und Seite „Keine Verbindung“
  beim Start ohne Verbindung beschrieben, mit Bildschirmfoto.
- **Version 0.2.1** – Keine inhaltliche Änderung; Stand angepasst (Korrektur in der Anbindung an
  das Active Directory, siehe Administrationshandbuch A3).
- **Version 0.2.0** – Alle Bildschirmfotos und Belegbilder neu aus VAMIREO.erp aufgenommen; neue
  Bilder in Kapitel 2 (Anmeldung, Windows-Anmeldung, zweiter Schritt), Kapitel 4 (Zwei-Faktor
  einrichten, Wiederherstellungscodes), Kapitel 21 (Fachbereiche) und Kapitel 22 (Handbuch). Hinweis
  auf die Bilder aus VAMIREO 0.37.5 gestrichen; Bildunterschrift der Auftragsbestätigung angepasst.
- **Version 0.1.0** – Erste Fassung für VAMIREO.erp als eigenständige Anwendung, übernommen aus dem
  Handbuch von VAMIREO 0.37.5 (Teil C „VAMIREO.erp“ und Kapitel 34 „ERP-Einstellungen“) und den
  Grundlagen von VAMIREO.doku 0.5.5. Teile zu VAMIREO.doku und VAMIREO.project entfernt; Kapitel neu
  nummeriert (bisher 13 bis 27 jetzt 6 bis 20, ERP-Einstellungen jetzt 21 mit den Fachbereichen);
  Kapitel 1 bis 5 an die eigene Adresse angepasst. Bildschirmfotos der ERP-Kapitel aus VAMIREO
  0.37.5 übernommen.
