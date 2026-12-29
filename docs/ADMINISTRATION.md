# VAMIREO.erp – Administrationshandbuch

Stand: Version 1.1.0 · 29.12.2026

Dieses Handbuch richtet sich an die Systemadministration und den Betrieb. **Teil A** beschreibt die
Verwaltung in der Anwendung (Bereich sys), **Teil B** den Betrieb auf dem Server. Die Installation
hinter dem nginx der Einrichtung beschreibt `docs/INSTALLATION.md` im Repository. Die Arbeit mit
VAMIREO.erp beschreibt das **Benutzerhandbuch**. In der Anwendung ist dieses Handbuch nur für Konten
mit Sys-Rechten sichtbar.

# Teil A – Verwaltung in der Anwendung (sys)

Der Bereich **sys** ist in allen VAMIREO-Anwendungen gleich gegliedert: Benutzer und Rechte,
Organisation, Anbindungen, System und Info. Bis auf **Info** ist er der Systemadministration
vorbehalten. Konten mit Administrationsrechten sind immer **lokale Konten** (nicht über das Active
Directory) mit **Zwei-Faktor-Anmeldung**, und sie haben keine fachlichen Rollen: Wer administriert und
auch fachlich arbeitet, hat zwei Konten.

## A1. Benutzer und Rechte

### Benutzer

- **Lokales Konto anlegen** mit E-Mail-Adresse; die Zugangsdaten können per E-Mail verschickt werden.
- **Bearbeiten:** Stammdaten, Rollen, Passwort neu setzen (optional per E-Mail), **Begrüßung noch
  einmal senden** (Adresse, Anmeldename, Rollen, Lagergruppen – ohne Passwort), Konto sperren.
- **Rollen:** getrennt nach fachlichen Rollen und **Administration**. Administrationsrollen lassen sich
  nur lokalen Konten geben und nicht zusammen mit fachlichen Rollen; VAMIREO.erp lehnt das ab. Die
  eigenen Rollen können Sie nicht erweitern. Konten, die beides haben (z. B. aus der Zeit vor Version
  0.3.0), sind in der Liste mit einem Hinweis markiert – trennen Sie sie in zwei Konten. Eine
  Administrationsrolle an einem Windows-Konto ist unwirksam und sollte entzogen werden.
- **Zwei-Faktor-Anmeldung:** In der Liste steht unter „Anmeldung“, wer sie eingerichtet hat. Beim
  Bearbeiten setzt **Zwei-Faktor zurücksetzen** sie zurück, z. B. bei verlorenem Smartphone; laufende
  Anmeldungen werden beendet. Das eigene Konto setzt eine andere Person zurück.
- **Zuordnungen kopieren:** mehrere Konten markieren und wie ein bestehendes Konto einrichten – mit
  Vorschau. Übertragen werden die Rollen; Administrationsrollen und die ERP-Administration werden
  nicht kopiert. Lagergruppen und Lager überträgt die Funktion nur für Personen mit dem Recht
  „Zuordnungen verwalten“, das ein Administrationskonto nicht haben kann; sie trägt deshalb die
  ERP-Administration unter erp → Einstellungen ein (offene Entscheidung Nr. 80).
- **Konto löschen:** nur für Konten, die nie produktiv genutzt wurden; sonst nennt VAMIREO.erp die Gründe
  und das Konto wird gesperrt statt gelöscht.
- **Auf AD umstellen** bzw. **AD-Zuordnung lösen** bei Konten, die mit dem Active Directory verbunden
  werden. Konten mit Administrationsrollen bleiben lokal.
- Der **Hinweis auf neue Versionen per E-Mail** geht an Lagerleitung, ERP- und
  Systemadministration mit hinterlegter Adresse. Ein- und ausschalten lässt er sich unter
  sys → Einstellungen (Kapitel A5).

![Die Benutzerliste (Demodaten)](bilder/benutzer.jpg)

**Erstes Konto der Systemadministration:** legt der Betrieb auf dem Server an (Betriebshandbuch).
Bei der ersten Anmeldung vergeben Sie ein eigenes Passwort und richten die Zwei-Faktor-Anmeldung ein.

### Rollen und Rechte

Je Rolle legen Sie mit Häkchen fest, was erlaubt ist. Änderungen wirken sofort und werden im
Audit-Protokoll festgehalten. Diese Seite pflegt die Systemadministration.

## A2. Organisation

Name und Logo der Einrichtung (erscheinen auf allen PDF-Berichten) sowie **Impressum** und
**Datenschutzerklärung**. Beide Texte sind ohne Anmeldung unter `/impressum` und `/datenschutz`
erreichbar. Die Seite pflegt die Systemadministration; für den Inhalt von Impressum und
Datenschutzerklärung bleibt die Einrichtung verantwortlich.

## A3. Verzeichnisdienst (LDAP)

sys → Anbindungen → **Verzeichnisdienst (LDAP)**:

- **Mitglieder der VAMIREO-Gruppe übernehmen** – mit Rollen oder „wie Benutzer X“; standardmäßig
  erhalten sie eine Begrüßung per E-Mail. Administrationsrollen sind dabei nicht wählbar.
- **Nicht mehr in der VAMIREO-Gruppe** – wer aus der Gruppe entfernt wurde, kann sich sofort nicht
  mehr anmelden und wird nach 30 Tagen auch in VAMIREO.erp gesperrt. **Jetzt abgleichen** startet den
  Abgleich von Hand.
- Einstellungen und **Verbindung testen** sieht nur die Verzeichnisadministration.
- Meldet die Seite „Die Suche im Verzeichnis ist fehlgeschlagen“, stimmt meist der Basis-DN oder die
  Gruppe in `.env` nicht (Form `DC=firma,DC=local`, nicht `firma.local`); das richtet die
  Systemadministration auf dem Server ein (Installationsanleitung, Abschnitt 13.5).

### Windows-Anmeldung

Auf dem Terminalserver und auf Rechnern der Domäne meldet VAMIREO.erp die Person mit ihrer
Windows-Anmeldung an (Kerberos, ohne Passworteingabe). Den Bereich **Windows-Anmeldung** auf derselben
Seite sieht und ändert nur die **Verzeichnisadministration**. Diese Rolle wird nicht in sys vergeben,
sondern auf dem Server für ein lokales Konto (`python -m app.cli grant-directory-admin <Konto>`, Kapitel
B3); danach ab- und wieder anmelden. Konten ohne die Rolle sehen an dieser Stelle einen Hinweis darauf.

- **Zustand:** ausgeschaltet, eingeschaltet und nutzbar, oder eingeschaltet, aber nicht nutzbar.
  Darüber stehen **Hinweise zur Einrichtung**, wenn etwas fehlt: Active Directory nicht eingeschaltet,
  kein Kerberos-Bereich, keine Keytab, kein Dienstprinzipal `HTTP/…`, nur RC4- oder DES-Schlüssel,
  Bereich der Keytab passt nicht.
- **Windows-Anmeldung einschalten**, **Kerberos-Bereich (Realm)** (z. B. `FIRMA.LOCAL`, wird in
  Großbuchstaben gespeichert) und **Beim Öffnen der Anmeldeseite automatisch anmelden**. Speichern
  wird im Audit-Protokoll festgehalten. Hat inzwischen jemand anderes gespeichert, erscheint ein
  Hinweis; dann die Seite neu laden.
- **Keytab** (unter der Schaltfläche „Speichern“): Prinzipal, Schlüsselversion und
  Verschlüsselungsart jedes Eintrags. Das ist nur eine Anzeige – die Keytab legt der Betrieb auf dem
  Server ab, hochgeladen wird sie hier nicht. Die Schlüssel selbst zeigt VAMIREO.erp nie an.
  Einträge mit RC4 oder DES sind als „unsicher, wird nicht verwendet“ markiert.

Schlägt eine Windows-Anmeldung fehl, steht im Audit-Protokoll `auth.login_failed` mit dem Grund und
bei `invalid_ticket` mit einem Kürzel der Ursache, z. B. `no_matching_key` (Keytab passt nicht zum
Dienstkonto) oder `clock_skew` (Uhrzeit). Die Tabelle der Ursachen steht in Abschnitt 15.8 der
Installationsanleitung. Nach 5 Fehlversuchen in 15 Minuten ist die Windows-Anmeldung nur für die
betroffene Person gesperrt, nicht für alle am Terminalserver.

Erst wenn der Zustand „eingeschaltet und nutzbar“ lautet, erscheint auf der Anmeldeseite die
Schaltfläche **Mit Windows-Anmeldung anmelden**. Konten aus der Windows-Anmeldung sind AD-Konten:
gleiche Zugangsgruppe, beim ersten Mal ein Konto ohne Rollen, keine Sys-Rechte. Die Keytab legt der
Betrieb auf dem Server ab (Teil B, Kapitel B5).

![Sys → Verzeichnisdienst: Bereich Windows-Anmeldung mit Zustand, Kerberos-Bereich und Keytab ohne Schlüssel (Demodaten)](bilder/windows-anmeldung.jpg)

## A4. E-Mail-Versand

Nur für die Systemadministration (sys → Anbindungen → **E-Mail-Versand**).

VAMIREO.erp verschickt E-Mails über den Mailserver der Einrichtung: Zugangsdaten für neue Konten,
neue Passwörter, Begrüßungen und den Hinweis auf neue Versionen. Ist der Versand ausgeschaltet,
entstehen keine E-Mails.

**Mailserver:** Tragen Sie Name, Verschlüsselung, Port, Benutzername und Passwort des Postfachs sowie
die Absenderadresse ein, kreuzen Sie **E-Mail-Versand eingeschaltet** an und speichern Sie. Das
Passwort wird verschlüsselt gespeichert und nicht wieder angezeigt; lassen Sie das Feld leer, bleibt
das bisherige erhalten. Solange hier nichts gespeichert ist, gelten die Werte aus der Installation;
der Hinweis über dem Formular sagt, welche gerade gelten. Zertifikatsname, eigene
Zertifizierungsstelle und Zeitlimit stehen unter **Weitere Einstellungen** (Betriebshandbuch).

![Die Einstellungen des Mailservers; hier gelten noch die Werte aus der Installation (Demodaten)](bilder/mailserver.jpg)

**Testmail:** Geben Sie eine Adresse ein (leer = Ihre eigene) und wählen Sie **Testmail senden**.
Schlägt der Versand fehl, nennt VAMIREO.erp die Ursache, z. B. Anmeldung, Zertifikat oder
Absenderadresse.

**Vorlagen:** Wählen Sie eine Vorlage, ändern Sie Betreff und Text und speichern Sie. Platzhalter in
doppelten geschweiften Klammern, z. B. `{{name}}`, ersetzt VAMIREO.erp beim Versand; die Liste unter
dem Text nennt alle Platzhalter der Vorlage. Mit „Pflicht“ markierte Platzhalter müssen enthalten
sein – in den Zugangsdaten etwa Benutzername und Passwort. **Vorschau** zeigt die E-Mail mit
Beispielwerten, ohne etwas zu senden. **Standardtext verwenden** stellt den mitgelieferten Text
wieder her.

**Versandprotokoll:** Hinweise auf eine neue Version stellt VAMIREO.erp in eine **Warteschlange**;
der Dienst „worker“ verschickt sie und versucht es bei vorübergehenden Störungen (z. B. Mailserver
nicht erreichbar) bis zu fünfmal mit wachsendem Abstand erneut. Das Protokoll zeigt, wann der
Worker-Dienst zuletzt gelaufen ist, und listet die Aufträge mit Empfänger, Art, Zustand, Versuchen
und Zeitpunkten – ohne Inhalte. Filtern Sie nach **Zustand**, **Art** und Zeitraum (**Von**, **Bis**).

![Das Versandprotokoll mit Aufträgen in verschiedenen Zuständen (Demodaten)](bilder/mailversand.jpg)

- **wartet** und **wird gesendet:** Der Auftrag ist noch in Arbeit.
- **gesendet**, **unterdrückt** (z. B. Konto inzwischen gesperrt oder ohne passende Rolle) und
  **übersprungen** (keine E-Mail-Adresse hinterlegt) sind erledigt.
- **fehlgeschlagen:** Der Mailserver hat abgelehnt oder alle Versuche sind gescheitert. Der Grund steht
  in verständlicher Form dabei.
- **zur Prüfung:** Der Versand wurde begonnen, aber nicht abgeschlossen (z. B. Neustart während des
  Sendens). Ob die E-Mail angekommen ist, ist unklar.
- **verworfen:** Sie haben den Auftrag verworfen.

Bei „fehlgeschlagen“ und „zur Prüfung“ entscheiden Sie: **Erneut senden** oder **Verwerfen**. Vor dem
erneuten Senden prüft VAMIREO.erp noch einmal, ob die Nachricht noch passt.

Willkommens-E-Mails mit Startpasswort laufen nicht über die Warteschlange: Das Passwort wird nie
gespeichert, die E-Mail geht sofort hinaus. Sie stehen deshalb nicht im Versandprotokoll, sondern im
Protokoll.

## A5. Einstellungen

sys → System → **Einstellungen**, Abschnitt **VAMIREO-Anwendungen:** Links zu den anderen
VAMIREO-Anwendungen der Einrichtung; vorbelegt sind VAMIREO.doku, VAMIREO.project und
VAMIREO.recruiting. Jede Zeile hat einen Namen und eine Adresse;
mit den Pfeilen legen Sie die Reihenfolge fest, **Anwendung hinzufügen** ergänzt eine weitere.

- Ein Link erscheint unten im Menü erst, wenn eine Adresse eingetragen ist.
- Erlaubt sind nur Adressen mit `https://`. Anmeldedaten werden nicht übergeben – in der anderen
  Anwendung meldet man sich mit deren Konto an.
- Nach dem **Speichern** erscheinen die Links nach dem nächsten Neuladen der Seite. Jede Änderung
  steht mit dem vorherigen und dem neuen Stand im Audit-Protokoll.

![Die Einstellungen mit den Links zu anderen VAMIREO-Anwendungen (Demodaten)](bilder/einstellungen.jpg)

Abschnitt **Hinweis auf neue Versionen:** Ist das Häkchen gesetzt, erhalten nach einem Update alle
aktiven Konten mit der Rolle Lagerleitung, ERP- oder Systemadministration und hinterlegter
E-Mail-Adresse einmalig eine E-Mail mit Version und Neuerungen. Darunter steht, wie viele Empfänger
eine Adresse haben, wie viele nicht und welche Version zuletzt gemeldet wurde. Ohne eingeschalteten
E-Mail-Versand (Kapitel A4) geht nichts hinaus.

## A6. Audit-Protokoll

sys → System → **Audit-Protokoll:** Wer hat wann was getan – Anmeldungen (auch fehlgeschlagene),
Zwei-Faktor-Bestätigungen, Änderungen an Benutzern, Rollen, Rechten und Einstellungen sowie fachliche
Aktionen wie Buchungen, Freigaben und ausgegebene Belege. Neueste Einträge stehen oben.

- **Aktion** filtert nach einer Aktion oder einem ganzen Bereich (z. B. alle aus „Anmeldung“),
  **von** und **bis** nach dem Zeitraum.
- Ein Klick auf den **Namen** zeigt nur die Einträge dieser Person; **Filter aufheben** zeigt wieder alle.
- Das Protokoll enthält nur Kennungen und Metadaten – keine Belegtexte, Namen oder
  Passwörter. Lange Angaben wie „vorher/nachher“ klappen Sie mit einem Klick auf.
- Einträge lassen sich nicht ändern oder löschen.

![Das Audit-Protokoll mit Filtern (Demodaten)](bilder/audit-protokoll.jpg)

## A7. Info

sys → **Info** sehen alle Angemeldeten, auch ohne Administrationsrechte. Dasselbe erreichen Sie über
Mein Profil → **Info und Handbuch**.

- **Software-Info:** Version von Oberfläche und Server, Helpdesk, Lizenz.
- **Changelog:** was sich mit jeder Version geändert hat.
- **Benutzerhandbuch** und **Administrationshandbuch:** in der Anwendung, durchsuchbar und druckbar
  (Benutzerhandbuch, Kapitel 22). Das Administrationshandbuch sehen nur Konten mit Sys-Rechten.

# Teil B – Betrieb

Alle Befehle werden im Wurzelverzeichnis des Repositorys auf dem Server ausgeführt.

## B1. Konfiguration

1. `cp .env.example .env`
2. In `.env` **alle** Platzhalter ersetzen. Sicheren Schlüssel erzeugen:
   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
3. `.env` niemals committen (steht in `.gitignore`). Passwörter für Mailserver und AD-Dienstkonto
   stehen nur dort (TECH-003).

Die Umgebungsvariablen heißen wie in VAMIREO (`LH_*`, HL-107). Neu für den Betrieb hinter nginx
sind u. a. `ERP_BIND`, `ERP_PORT`, `UPSTREAM_PROXIES` und `ERP_PROXY_IP` (siehe
`.env.example` und `INSTALLATION.md`).

## B2. Starten, Status, Logs

```bash
# Betrieb
docker compose --env-file .env up -d --build
docker compose --env-file .env ps
docker compose --env-file .env logs api        # bzw. worker, proxy, db, clamav

# Entwicklung (Hot-Reload)
docker compose -f compose.yaml -f compose.dev.yaml --env-file .env up --build
```

Die API führt beim Start `alembic upgrade head` aus (Datenbankmigration). Der Worker startet erst,
wenn die API bereit ist.

Healthchecks:
- `GET /api/health` – Prozess läuft,
- `GET /api/health/ready` – Datenbank erreichbar.

## B3. Erstes Administratorkonto

```bash
scripts/create-admin vorname.nachname --name "Vorname Nachname"
```

Bei der Inbetriebnahme mit leerer Datenbank ist das das erste Konto (`docs/INSTALLATION.md`,
Abschnitte 5 und 16). Das Konto erhält nur die Rolle Systemadministration; das
Skript zeigt ein Startpasswort einmal an. Bei der ersten Anmeldung werden ein eigenes Passwort und die
Zwei-Faktor-Anmeldung eingerichtet. Die Rolle Verzeichnis-Administration (AD) vergibt die erste
Person über die Server-Konsole (nur an lokale Konten ohne fachliche Rollen):

```bash
docker compose --env-file .env exec api python -m app.cli grant-directory-admin vorname.nachname
```

Demodaten (`python -m app.cli seed-demo`) sind im Betrieb gesperrt.

### Zwei-Faktor-Anmeldung (HL-401)

- Für Konten mit Administrationsrollen (Systemadministration, Verzeichnis-Administration) ist sie
  **Pflicht** und nicht abschaltbar. Ohne eingerichteten zweiten Faktor lässt der Server nur die
  Einrichtung zu. Für andere lokale Konten ist sie freiwillig (Mein Profil). AD-Konten nutzen den
  Schutz des Windows-Kontos.
- Verfahren: TOTP (RFC 6238) mit Authenticator-App, ±30 Sekunden Toleranz, jeder Code gilt nur
  einmal; zehn Wiederherstellungscodes zur einmaligen Verwendung. Der Schlüssel liegt mit AES-GCM
  verschlüsselt in der Datenbank, abgeleitet aus `LH_SECRET_KEY` (ADR 0017); die
  Wiederherstellungscodes nur als Hash.
- **Zurücksetzen** (verlorenes Smartphone): eine andere Person aus der Systemadministration unter
  sys → Benutzer → Konto bearbeiten. **Notfallweg**, wenn das nicht geht (z. B. einzige
  Administration):

  ```bash
  scripts/reset-2fa benutzername
  ```

  Laufende Anmeldungen werden beendet; der Vorgang steht im Audit-Protokoll.
- Wird `LH_SECRET_KEY` geändert, sind alle Schlüssel unlesbar. Die Anmeldung meldet das; dann je
  Konto `scripts/reset-2fa` und neu einrichten.

### Getrennte Konten (HL-402, TA-P01)

- Administrationsrollen nur an **lokalen** Konten. An einem AD-Konto sind sie unwirksam; der Server
  lehnt die Vergabe ab, ebenso die Umstellung eines Administrationskontos auf das AD.
- Administrations- und fachliche Rollen nicht auf einem Konto. Neue Mischungen lehnt der Server ab;
  bestehende (z. B. aus der Übernahme) sind unter sys → Benutzer mit einem Hinweis markiert und
  werden von der Systemadministration in zwei Konten getrennt.
- Niemand kann die eigenen Rollen erweitern (TA-A04).

## B4. Benutzer und Rollen

- Konten legt die Systemadministration unter sys an (lokale Konten mit E-Mail-Adresse). Die
  Zugangsdaten können per E-Mail verschickt werden; das Startpasswort muss bei der ersten Anmeldung
  geändert werden (Nr. 39).
- Konten, die nie produktiv genutzt wurden, lassen sich löschen; sonst sperren (Nr. 47).
- Rechte je Rolle pflegt die Systemadministration unter **sys → Benutzer und Rechte → Rollen und
  Rechte** (Nr. 26, geändert mit 0.3.0). Stammdaten, Lager, Fachbereiche und
  Kataloge pflegt die ERP-Administration im Bereich erp.
- Links zu anderen VAMIREO-Anwendungen: **sys → System → Einstellungen** (nur `https://`).
- Alle Änderungen im Sys-Bereich stehen im **Audit-Protokoll** (sys → System), nur mit Metadaten.
- Rollen, feste und konfigurierbare Rechte: [`ROLLEN_RECHTE.md`](ROLLEN_RECHTE.md).

## B5. Active Directory (optional, ADR 0011)

- Schalter `LH_LDAP=ad|disabled` (Standard: aus, nur lokale Konten). Einstellungen `LH_LDAP_*` in
  `.env`; Zertifikat des Domänencontrollers im Ordner `certs/` (im Container nur lesbar unter
  `/etc/vamireo/certs`). Einrichtung: `INSTALLATION.md`.
- Verbindung nur verschlüsselt (LDAPS oder StartTLS) mit Zertifikatsprüfung.
- Der Abgleich mit der AD-Gruppe läuft im API-Prozess alle `LH_LDAP_SYNC_HOURS` Stunden (Standard 6)
  und auf Knopfdruck. Konten, die nicht mehr in der Gruppe sind, werden nach `LH_LDAP_INACTIVE_DAYS`
  Tagen (Standard 30) gesperrt (Nr. 46).
- Einstellungen ansehen und Verbindung testen nur mit der Rolle Verzeichnis-Administration.

### Windows-Anmeldung über Kerberos (HL-403, ADR 0020)

- Für Terminalserver und Domänen-PCs: Der Browser sendet ein Kerberos-Ticket (SPNEGO, Kopf
  `Authorization: Negotiate`), die API prüft es mit der **Keytab** des Dienstkontos. Nur Kerberos mit
  AES; NTLM wird abgewiesen. Voraussetzung ist die AD-Anbindung oben.
- **Keytab:** `secrets/kerberos.keytab` auf dem Server, im Container als Docker-Secret unter
  `/run/secrets/kerberos.keytab`. `scripts/install` und `scripts/update` legen eine leere Datei an;
  leer heißt „nicht eingerichtet“. Nie ins Git, nie in die Datenbank; in der Anwendung wird sie nur
  angezeigt (Prinzipal, Schlüsselversion, Verschlüsselung), nicht hochgeladen. Nach **jedem**
  Austausch und nach jeder Änderung an `LH_KERBEROS_SERVICE_PRINCIPAL`:
  `docker compose --env-file .env up -d --force-recreate api worker` – ein einfacher Neustart
  behält die alte Keytab.
- `LH_KERBEROS_SERVICE_PRINCIPAL` in `.env`, z. B. `HTTP/erp.example.org@FIRMA.LOCAL`; leer = jeder
  `HTTP/`-Eintrag der Keytab. Die Startprüfung lehnt andere Formen ab (z. B. doppelt eingetragener
  Variablenname, Anführungszeichen) und nennt die richtige Form.
- Ein/aus, Kerberos-Bereich und automatische Anmeldung stellt die Verzeichnisadministration in
  Sys ein (Kapitel A3). Ohne Einrichtung antwortet `/api/auth/kerberos` mit 404.
- Jedes Ticket gilt nur einmal (Wiederholungssperre in der Datenbank, zusätzlich in der
  Kerberos-Bibliothek). Im Audit-Protokoll stehen `auth.login` mit der Anmeldeart `kerberos` und
  Fehlversuche mit Grund (`reason`), bei `invalid_ticket` zusätzlich mit einem Kürzel der Ursache
  (`cause`, z. B. `no_matching_key`, `wrong_enctype`, `clock_skew`) – nie mit Ticket oder Fehlertext.
- **Anmeldebremse je Person (0.5.4):** Fehlversuche mit bekannter Person (z. B. nicht in der
  Gruppe) sperren nach `LH_LOGIN_MAX_FAILURES` (5) in `LH_LOGIN_WINDOW_MINUTES` (15) nur diese
  Person. Fehlversuche ohne bekannte Person zählen je Adresse bis `LH_KERBEROS_ADDRESS_MAX_FAILURES`
  (100) – am Terminalserver teilen sich alle Personen eine Adresse. Die Sperren liegen nur im
  Arbeitsspeicher; `docker compose --env-file .env restart api` hebt sie auf. Im Audit-Protokoll
  steht `auth.login_blocked` mit `scope: user` bzw. `scope: address`.
- **Selbsttest auf dem Server:**
  `docker compose --env-file .env exec api python -m app.cli kerberos-test [--kdc <Domänencontroller>]`
  holt mit der Keytab ein Ticket vom AD und prüft es wie ein Ticket aus dem Browser. Ausgabe nur
  Prinzipal, Schlüsselversion, Verschlüsselung und Fehlermeldungen; Rückgabe 0 = in Ordnung.
- Einrichtung im AD (SPN, Keytab mit `ktpass … /crypto AES256-SHA1`), DNS als A-Record,
  Gruppenrichtlinien für die Browser und Fehlersuche mit Tabelle der Ursachen: `INSTALLATION.md`,
  Abschnitte 15.1 bis 15.8.

**Browser-Einstellungen per Gruppenrichtlinie (TA-SSO27).** Browser senden das Ticket nur an
freigegebene Adressen. Die IT verteilt für Terminalserver und Domänen-PCs:

| Browser | Einstellung | Wert |
|---|---|---|
| Microsoft Edge | Richtlinie `AuthServerAllowlist` (Administrative Vorlagen → Microsoft Edge → HTTP-Authentifizierung) | Adresse ohne `https://`, z. B. `erp.example.org` |
| Google Chrome | Richtlinie `AuthServerAllowlist` (Administrative Vorlagen → Google Chrome → HTTP-Authentifizierung) | wie bei Edge |
| Edge, Chrome, Windows | Zonenzuweisung: Adresse in die Zone **Lokales Intranet** (Richtlinie „Liste der Site-zu-Zonen-Zuweisungen“, Wert `1`) | `https://erp.example.org` |
| Mozilla Firefox | Richtlinie `Authentication` → `SPNEGO` bzw. Einstellung `network.negotiate-auth.trusted-uris` | `https://erp.example.org` |

NTLM nicht freigeben (`AuthNegotiateDelegateAllowlist` ist nicht nötig, Weiterleitung von
Anmeldedaten wird nicht gebraucht).

## B6. Proxy und Client-Adresse

- Der vorgeschaltete nginx der Einrichtung beendet TLS und leitet an `ERP_BIND:ERP_PORT`
  (Standard `127.0.0.1:8091`) weiter. Beispielkonfiguration: `INSTALLATION.md`.
- Der Proxy-Container übernimmt die Client-Adresse nur von den Adressen in `UPSTREAM_PROXIES`;
  einen vom Browser gesendeten `X-Forwarded-For` verwirft er (sonst ließe sich die Anmeldesperre
  umgehen).
- Die API glaubt weitergeleiteten Headern nur vom Proxy-Container (`ERP_PROXY_IP`).
- Ändernde Anfragen mit fremdem `Origin` weist die API ab; maßgeblich ist `LH_PUBLIC_URL`.
- Der vorgeschaltete nginx darf `Permissions-Policy` nicht mit `camera=()` überschreiben, sonst
  funktioniert der Kamera-Scan nicht. Mikrofon und Standort sind gesperrt.

## B7. E-Mail (optional, ADR 0008, ADR 0018)

- **Mailserver in Sys** (TA-M01): sys → **E-Mail-Versand** → Mailserver. Gespeichert in
  `app_settings` (`mail_server`), das Passwort nur verschlüsselt mit `LH_SECRET_KEY`. Solange dort
  nichts gespeichert ist, gelten `LH_MAIL=smtp|disabled` (Standard: aus), `LH_SMTP_*` und
  `LH_MAIL_FROM` aus `.env`. Versand nur über den Mailserver der Einrichtung, STARTTLS oder SSL mit
  Zertifikatsprüfung, optional eigene Zertifizierungsstelle (PEM). Links in E-Mails nutzen
  `LH_PUBLIC_URL`.
- **Nach Wechsel von `LH_SECRET_KEY`** ist das gespeicherte Mailpasswort unlesbar; der Versand meldet
  `password_unreadable`, bis es in Sys neu eingegeben ist.
- **Vorlagen** (TA-M05): sys → E-Mail-Versand → Vorlagen. Angepasste Texte liegen in `app_settings`
  (`mail_template:<art>`); ohne Eintrag gilt der Standardtext aus dem Code.
- **Hinweis auf neue Versionen:** Beim Start einer neuen Version erhalten aktive Konten mit Rolle
  Lagerleitung, ERP- oder Systemadministration und hinterlegter Adresse einmalig eine E-Mail mit
  Version und Neuerungen aus `CHANGELOG.md`. Die API legt dafür Versandaufträge in der
  Warteschlange an; der Worker verschickt sie (Kapitel B8). Abschaltbar unter sys → Einstellungen
  (TA-M07, `version_notice_enabled`).
- **Zugangsdaten und Begrüßung** (neues Konto, neues Passwort, Begrüßung für AD-Konten) gehen
  sofort direkt hinaus, nicht über die Warteschlange – das Passwort wird nie gespeichert
  (ADR 0015 c). Schlägt der Versand fehl, bleibt das Konto angelegt; die Oberfläche meldet den
  Grund.
- **Prüfen:** sys → **E-Mail-Versand** (nur Systemadministration): Testmail an eine frei
  eingegebene Adresse (TA-M02), Versandprotokoll mit Empfänger, Art, Zustand und Zeitpunkten,
  filterbar nach Zustand, Art und Datum (TA-M06). Inhalte werden nicht gespeichert.
- Fehlerkategorien in Logs und Oberfläche, ohne Adressen: `auth`, `tls_cert`, `tls`,
  `sender_refused`, `recipient_refused`, `not_supported`, `disconnected`, `timeout`, `refused`,
  `dns`, `unreachable`, `smtp_temp`, `smtp`.
- **Entwicklung:** Wer E-Mails abfangen möchte, nutzt Mailpit aus `compose.dev.yaml`: in `.env`
  `LH_MAIL=smtp`, `LH_SMTP_HOST=mailpit`, `LH_SMTP_PORT=1025`, `LH_SMTP_SECURITY=none`,
  `LH_SMTP_USER=` setzen und mit `--profile mailpit` starten (Ansicht: http://localhost:8025).
  Mailpit gehört nie in den Betrieb.
- **Tests gegen Mailpit** (TA-M09): `backend/tests/test_mailpit.py` läuft mit
  `LH_TEST_SMTP_HOST=127.0.0.1` gegen einen laufenden Mailpit; in der CI als Dienst im Job
  `backend`. Ergebnis im Testreport als **Simulation** gekennzeichnet.

## B8. Worker-Dienst und E-Mail-Warteschlange (HL-103)

Der Dienst **`worker`** (`python -m app.worker`, gleiches Image wie die API) verschickt die
Aufträge aus der Tabelle `mail_jobs`. Ist der E-Mail-Versand aus (in Sys bzw. `LH_MAIL`), sendet er nichts. Ohne laufenden Worker
arbeitet VAMIREO.erp normal; die E-Mails warten dann.

- **Takt:** `LH_WORKER_INTERVAL_S` (Standard 60 s). Ohne `LH_PUBLIC_URL` warnt der Worker beim Start.
- **Zustand:** sys → E-Mail-Versand → Versandprotokoll zeigt den letzten Lauf des Workers sowie
  Empfänger, Art, Zustand, Versuche, Zeitpunkte und Fehlerkategorie jedes Auftrags – ohne Inhalte.
- **Wiederholung:** vorübergehende Fehler (`timeout`, `refused`, `unreachable`, `dns`,
  `disconnected`, `smtp_temp` = SMTP 4xx) bis zu 5 Versuche nach 1, 5, 15 und 60 Minuten;
  dauerhafte Fehler (z. B. `auth`, `tls`, `recipient_refused`, `smtp`) sofort „fehlgeschlagen“.
- **Zur Prüfung:** Bricht der Worker während des Sendens ab (Neustart, Absturz), ist unklar, ob die
  E-Mail ankam. Der Auftrag wird nicht von selbst wiederholt; die Systemadministration wählt
  **Erneut senden** oder **Verwerfen** (Audit-Eintrag).
- **Logs:** nur Auftrags-ID, Art, Status und Fehlerkategorie:
  `docker compose --env-file .env logs worker`
- **Healthcheck:** Der Container gilt als ungesund, wenn der letzte Lauf über 5 Minuten zurückliegt.
- Mehrere Worker sind unschädlich (Übernahme mit `FOR UPDATE SKIP LOCKED`).

## B9. Installierbare App (PWA)

- Die App lässt sich über den Browser installieren; Voraussetzung ist HTTPS.
- Name der App: „VAMIREO.erp“, Farbe der Titelleiste: die Navigationsfarbe (HL-408).
- Der Service Worker (`/sw.js`) speichert **nur** statische Programmdateien; Anfragen an `/api/`
  werden nie zwischengespeichert. Ohne Verbindung zeigt er die Seite „Keine Verbindung“
  (`/offline.html`). Arbeiten ohne Verbindung gibt es in VAMIREO.erp nicht.
- **Updates:** Der Service Worker wird mit der Versionsnummer angemeldet und hat je Version einen
  eigenen Zwischenspeicher. Nach einem Update sehen angemeldete Personen „Neue Version verfügbar“
  und laden selbst neu; die App prüft beim Zurückkehren in den Vordergrund und alle 30 Minuten.
  `sw.js`, `manifest.webmanifest` und die Startseite liefert der Proxy mit `Cache-Control: no-cache`
  aus – ein vorgeschalteter nginx darf sie nicht länger zwischenspeichern.
- Die App ist an die Adresse gebunden. Nach einem Wechsel der Domain müssen die Anwender sie neu
  installieren.

## B10. Virenscanner (ClamAV)

- Container `clamav`. Erster Start: Signaturdownload, mehrere Minuten; bis dahin lehnt die API
  Uploads mit „Virenprüfung nicht erreichbar“ ab.
- Signatur-Updates lädt der Container direkt aus dem Internet (`database.clamav.net`, HTTPS) über
  das Netz `updates` (Nr. 21). Die Firewall des Servers muss das für diesen Container erlauben.
- Speicherbedarf ca. 1–1,5 GB RAM.

## B11. Weitere Einstellungen (optional)

| Variable | Standard | Bedeutung |
|---|---|---|
| `LH_IMPORT_MAX_BYTES` | 5242880 | Maximale CSV-Dateigröße (Byte) |
| `LH_IMPORT_MAX_ROWS` | 20000 | Maximale Datenzeilen je Import |
| `LH_IMPORT_STAGING_HOURS` | 24 | Frist, nach der nicht ausgeführte Vorschauen geleert werden |
| `LH_PHOTO_MAX_BYTES` | 10485760 | Maximale Fotogröße beim Hochladen |
| `LH_PHOTO_SIZE_PX` | 512 | Kantenlänge des gespeicherten Fotos |
| `LH_ATTACHMENT_MAX_BYTES` | 26214400 | Maximale Größe eines Anhangs |

Diese Variablen stehen nicht in `compose.yaml`; wer sie ändern will, muss sie dort im Abschnitt
`environment` der API ergänzen.

### Grenzen für Begleitpapiere (0.3.0, Nr. 82)

Begleitpapiere zur Rechnung (Benutzerhandbuch Kapitel 18) gehen beim Versand als eigene Dateien
mit der Rechnung in **einer** E-Mail. Die Grenzen stehen in `.env` und in `compose.yaml`; nach einer
Änderung `scripts/install` ausführen.

| Variable | Standard | Bedeutung |
|---|---|---|
| `LH_INVOICE_ATTACHMENT_MAX_FILES` | 10 | Höchstzahl Begleitpapiere je Rechnung (1–50) |
| `LH_INVOICE_ATTACHMENT_MAX_BYTES` | 10485760 | Höchstgröße einer Datei (10 MB) |
| `LH_INVOICE_MAIL_MAX_BYTES` | 15728640 | Höchstgröße von Rechnungs-PDF und Begleitpapieren zusammen (15 MB) |

- Beim Versand werden Anhänge um etwa ein Drittel größer (Base64). Viele Mailserver lehnen
  Nachrichten ab etwa 20–25 MB ab; `LH_INVOICE_MAIL_MAX_BYTES` deshalb nur erhöhen, wenn der eigene
  Mailserver **und** die üblichen Empfänger größere Nachrichten annehmen.
- Hochgeladen wird jede Datei einzeln; `client_max_body_size 30m` im nginx der Einrichtung
  (INSTALLATION Abschnitt 6) reicht für die Standardwerte.
- Begleitpapiere liegen in der Datenbank (Tabelle `erp_invoice_attachments`) und sind damit Teil
  jeder Sicherung. Das Audit-Protokoll nennt Anzahl, Typ und Größe, aber keine Dateinamen.
- Jede Datei durchläuft die Virenprüfung (B10). Ist ClamAV nicht erreichbar, lehnt VAMIREO.erp das
  Hochladen ab („Virenprüfung nicht erreichbar“).

### Produktfotos der Artikel (1.1.0, Nr. 90)

Produktfotos (Benutzerhandbuch Kapitel 7) haben feste Grenzen ohne eigene Variable: höchstens
**5 Fotos je Artikel**, **JPG oder PNG**, je höchstens **10 MB** beim Hochladen. Die Variablen
`LH_PHOTO_*` oben gelten nur für Profilfotos.

- VAMIREO.erp speichert jedes Foto auf höchstens 2.000 Pixel Kantenlänge verkleinert, ohne
  Kamera-Metadaten (EXIF), dazu ein kleines Vorschaubild (320 Pixel). Für das Kartonetikett wird
  beim Druck eine Fassung mit höchstens 1.200 Pixeln erzeugt.
- Die Fotos liegen in der Datenbank (Tabelle `erp_item_photos`, Migration 0009) und sind damit Teil
  jeder Sicherung. Ein Foto belegt nach dem Verkleinern meist 0,2–1 MB; bei 1.000 Artikeln mit je
  einem Foto sind das grob 0,5 GB mehr Datenbank und Sicherung.
- Jede Datei durchläuft die Virenprüfung (B10). Ist ClamAV nicht erreichbar, lehnt VAMIREO.erp das
  Hochladen ab. Das Audit-Protokoll nennt Position, Typ und Größe, aber keine Dateinamen.
- `client_max_body_size 30m` im nginx der Einrichtung reicht; jedes Foto wird einzeln hochgeladen.

## B12. Datensicherung

Sicherung und Wiederherstellung laufen über die Skripte `scripts/backup` und `scripts/restore`
(HL-507). Die Schritte stehen in `docs/INSTALLATION.md`, Abschnitt 9; das Verfahren begründet ADR 0016.

- Eine Sicherung enthält **Datenbank und Dateiablage**. In der Datenbank liegen auch das Archiv der
  ausgegebenen Rechnungen mit E-Rechnung, ihre Begleitpapiere, die Formulare für Belege und die
  Produktfotos der Artikel; in der Dateiablage
  Profilfotos, Lieferpapiere des Wareneingangs und das Organisationslogo. Ein VM-Snapshot allein reicht nicht.
- Sie ist mit GnuPG (AES-256) verschlüsselt. Die Passphrase steht in `secrets/backup-passphrase`
  und gehört **getrennt** von den Sicherungen in den Passwort-Tresor; ohne sie ist keine
  Wiederherstellung möglich. Auch `.env` getrennt aufbewahren.
- Vor jedem Update sichert `scripts/update` automatisch. Ein Rollback braucht den alten
  Versionsstand **und** die Sicherung von vor dem Update, weil die Datenbank beim Start bereits
  migriert wird.
- Sicherungen auf ein System außerhalb der VM kopieren und die Wiederherstellung regelmäßig auf
  einer Test-VM üben; die CI prüft sie bei jeder Änderung mit Demodaten.

## B13. ERP-Daten entfernen (Inbetriebnahme)

Damit geht die Probeinstallation in den Echtbetrieb, ohne alles neu einzurichten (Nr. 83).
`scripts/fachdaten-entfernen` entfernt alle ERP-Daten und die Demokonten; die Schritte stehen in
`docs/INSTALLATION.md`, Abschnitt 16 (Schritt 2a).

- **Entfernt:** Artikel mit Fotos, Preisen und Stücklisten, Kunden und Lieferanten, Standorte, Lager,
  Lagerplätze und Lagerzuordnungen, Bestände und Buchungen, Bestellungen und Wareneingänge mit
  Lieferpapieren, Angebote, Aufträge, Lieferscheine, Retouren, Rechnungen mit Begleitpapieren,
  Chargen, Fertigungsaufträge, Inventuren mit Berichten, Fibu-Exportläufe, Formulare für Belege und
  die Firmendaten für Belege. Die
  Nummernkreise beginnen wieder bei 1. Dazu die Demokonten `demo.admin`, `erik.erp`,
  `leo.leitung`, `lisa.lager`, `sven.verkauf` und `rita.revision`.
- **Bleibt:** alle Einstellungen in sys (Organisation, Logo, Links, Anbindungen, E-Mail), die
  eigenen Konten mit Rollen und Zwei-Faktor, die Rechte, die Fachbereiche, die ERP-Kataloge
  (Einheiten, Steuersätze, Zahlungsbedingungen, Textbausteine, Buchungsgründe, Chargentypen,
  Preisgruppen, Arbeitsgruppen, Artikelgruppen, Maschinen), die E-Mail-Texte für Belege, die
  DATEV-Einstellungen und das Audit-Protokoll.
- Ohne Bestätigung zeigt der Befehl nur an, was entfernt würde. Das Skript verlangt die Eingabe
  „LÖSCHEN“ und sichert vorher. Ein Eintrag `fachdaten.removed` im Audit-Protokoll hält fest,
  wer es wann ausgeführt hat und wie viele Datensätze entfernt wurden – ohne Namen.
- Hat ein Demokonto noch Verweise außerhalb der ERP-Daten, wird es nicht gelöscht, sondern
  gesperrt: ohne Passwort, Rollen und Zwei-Faktor. Die Ausgabe nennt es.
- **Nur vor dem Echtbetrieb.** Danach gelten die Aufbewahrungspflichten für Belege; echte Daten
  werden nicht auf diese Weise gelöscht.

## B14. Inventur (0.4.0, Nr. 85)

- **Rechte:** „Inventur durchführen“ (`erp.inventory.count`; vorbelegt Lager, Lagerleitung,
  ERP-Administration) und „Inventur freigeben und buchen“ (`erp.inventory.release`; vorbelegt
  Lagerleitung, ERP-Administration). Beide wirken nur in Lagern, die die Person sieht. Für das
  Vier-Augen-Prinzip braucht es mindestens zwei Personen: Wer gezählt hat, darf nicht freigeben.
- **Schwelle und Kommentar:** erp → Einstellungen → **Inventurschwelle** (vorbelegt 5 %) legt
  fest, ab wann eine Abweichung als auffällig markiert wird; sie wird beim Start der Zählung in die
  Inventur übernommen. Der Kommentar ist freiwillig. Mit „Kommentar bei auffälligen Abweichungen
  verlangen“ wird er Pflicht; dieser Schalter wirkt sofort, auch auf laufende Inventuren. Die
  Änderung steht im Audit-Protokoll (`erp.inventory.settings_changed`).
- **Sperre:** Ab dem Start der Zählung lehnt VAMIREO jede Buchung in den Lagern der Inventur ab
  (auch Wareneingang, Lieferschein, Fertigung, Retoure), bis sie gebucht oder abgebrochen ist.
  Eine zweite Inventur für dasselbe Lager lässt sich so lange nicht starten.
- **Erstinventur zum Start:** Nach `scripts/fachdaten-entfernen` (B13) und dem Anlegen von Lagern
  und Artikeln erfassen Sie die Anfangsbestände am besten als **Erstinventur** je Lager: Sie geht
  nur bei Bestand 0, bucht das Gezählte als Anfangsbestand und hinterlässt einen Inventurbericht.
- **Bericht:** Der Inventurbericht (PDF) wird beim Buchen mit SHA-256-Prüfsumme in der Datenbank
  festgeschrieben und ist damit Teil der Datensicherung (B12). Werte darin sind Hinweiswerte, keine
  Bilanzbewertung.
- **Audit-Protokoll:** Anlegen, Start, Übergabe, Nachzählung, Buchung und Abbruch mit Nummer und
  Anzahlen – ohne Artikeltexte oder Kommentare.

## B15. Fibu-Export und E-Mail-Texte (0.5.0, Nr. 86)

- **Rechte:** „Fibu-Exporte ansehen“ (`erp.fibu.read`; vorbelegt Lagerleitung,
  ERP-Administration, ERP-Revision) und „An die Fibu exportieren“ (`erp.fibu.export`; vorbelegt
  Lagerleitung, ERP-Administration) – Einrichten, Exportlauf anlegen und zurücknehmen. Die
  E-Mail-Texte pflegt, wer „Kataloge pflegen“ hat.
- **Einrichtung:** erp → Auftragsbearbeitung → Fibu-Export → **DATEV-Einstellungen** (Berater- und
  Mandantennummer, Sachkontenlänge, Beginn des Wirtschaftsjahres); dazu das Debitorenkonto je Kunde,
  Gegenkonto (und Kostenstelle) am Verkaufspreis und gegebenenfalls BU-Schlüssel je Steuersatz
  (Benutzerhandbuch Kapitel 18 und 21). Die Angaben gehören nicht ins Repository und nicht in die
  `.env`; sie stehen nur in der Datenbank.
- **Format:** DATEV-Buchungsstapel EXTF, Version 700, Formatversion 13; Semikolon, Windows-1252,
  Zeilenende CRLF; Konto = Debitor, Gegenkonto = Erlöskonto, Umsatz brutto; ohne Festschreibung.
  Lassen Sie die erste Datei von der Fibu bzw. Steuerberatung zur Probe einlesen (Abnahme M13).
- **Speicherung:** Jede Exportdatei liegt mit SHA-256-Prüfsumme in der Datenbank und ist damit Teil
  der Datensicherung (B12). Ein zurückgenommener Lauf löscht seine Datei.
- **Audit-Protokoll:** `erp.fibu.settings_changed`, `erp.fibu.exported` (Nummer, Anzahl Belege und
  Buchungen, übersprungene Belege, Saldo), `erp.fibu.downloaded`, `erp.fibu.reverted`,
  `erp.mail_text.changed` und `erp.mail_text.reset` – ohne Kundennamen und ohne Mailtexte.

# Anhang

## Hilfe

Bei Fragen wenden Sie sich zuerst an Ihre Lagerleitung oder Administration. Technische Unterstützung:
VAMIREO@warnecke.cloud. Die installierte Version finden Sie unter sys → Info → Software-Info.

## Änderungen an diesem Handbuch

- **Version 1.1.0** – B11: neuer Abschnitt „Produktfotos der Artikel“ (Grenzen, Speicherbedarf,
  Virenprüfung); B12 und B13: Produktfotos genannt. Migration 0009 legt die Tabelle
  `erp_item_photos` an, Migration 0010 ergänzt Angebot und Auftrag um den Hinweis Lohnanteil
  (bestehende Entwürfe erhalten die Vorschlagsvorlage, Ausgegebenes bleibt unverändert).
- **Version 1.0.0** – Nur Stand angepasst; keine Änderung an Funktionen gegenüber 0.8.1.
- **Version 0.8.1** – B14 Inventur: Kommentar freiwillig, Kommentarpflicht als Schalter. Keine
  Migration.
- **Version 0.8.0** – Nur Stand angepasst; die Änderungen betreffen die Bedienung
  (Benutzerhandbuch Kapitel 7, 18, 20 und 21). Migration 0008 legt die Tabelle der Sachkonten an und
  übernimmt Gegenkonten, die schon an Verkaufspreisen stehen, als Sachkonten (Bezeichnung
  „Sachkonto“ mit der Nummer, z. B. „Sachkonto 8400“); vorhandene Rückmeldungen erhalten die Arbeitsgruppe ihres Auftrags. Nach dem Update die
  übernommenen Sachkonten benennen und prüfen, ob die Kostenstellen an den Preisen zu aktiven
  Arbeitsgruppen gehören – andere Werte bleiben gespeichert, lassen sich aber nur durch Auswahl
  ändern. `scripts/fachdaten-entfernen` lässt die Sachkonten als Katalog stehen.
- **Version 0.7.1** – Nur Stand angepasst; die Änderungen betreffen die Bedienung
  (Benutzerhandbuch Kapitel 7). Keine Migration.
- **Version 0.7.0** – Nur Stand angepasst; die Änderungen betreffen die Bedienung
  (Benutzerhandbuch Kapitel 7, 18 und 20). Migration 0007 übernimmt beim Update den Auftragsbezug
  vorhandener Lieferscheine in die Positionen. Eine Rücknahme der Migration ist nicht möglich,
  solange es Sammellieferscheine gibt. `scripts/fachdaten-entfernen` entfernt auch die
  Kundenartikelnummern.
- **Version 0.6.0** – Nur Stand angepasst; die Beistellung betrifft die Bedienung
  (Benutzerhandbuch Kapitel 7). Das Update legt mit Migration 0006 den Buchungsgrund „Zugang
  Beistellung“ an, falls es ihn noch nicht gibt; `scripts/fachdaten-entfernen` entfernt auch
  Beistellungen, der Buchungsgrund bleibt als Katalog.
- **Version 0.5.1** – Nur Stand angepasst; die Änderungen betreffen die Bedienung (Benutzerhandbuch
  Kapitel 18 und 21). Umbenennungen in Einheiten & Gruppen stehen im Audit-Protokoll wie bisher.
- **Version 0.5.0** – Neues Kapitel B15 „Fibu-Export und E-Mail-Texte“ (Rechte, Einrichtung,
  Format, Speicherung, Audit); B13: Fibu-Exportläufe werden mit entfernt, E-Mail-Texte und
  DATEV-Einstellungen bleiben.
- **Version 0.4.0** – Neues Kapitel B14 „Inventur“ (Rechte, Inventurschwelle, Sperre,
  Erstinventur zum Start, Bericht, Audit); B13: Inventuren werden mit entfernt.
- **Version 0.3.2** – Keine inhaltliche Änderung; das Update führt die Migration 0003 aus und
  macht dabei die Preisgruppe „Kundenpreis“ zur Standard-Preisgruppe (Benutzerhandbuch Kapitel 21).
- **Version 0.3.1** – Neues Kapitel B13 „ERP-Daten entfernen (Inbetriebnahme)“.
- **Version 0.3.0** – B11: neuer Abschnitt „Grenzen für Begleitpapiere“ mit den drei Variablen und
  Hinweisen zur Mailgröße; B12: Begleitpapiere als Teil der Sicherung genannt.
- **Version 0.2.2** – A3: Vergabe der Rolle Verzeichnisadministration und Hinweis für Konten ohne die
  Rolle; B: Startprüfung von `LH_KERBEROS_SERVICE_PRINCIPAL`.
- **Version 0.2.1** – A3: Hinweis auf die Meldung bei falschem Basis-DN oder falscher Gruppe.
- **Version 0.2.0** – Bildschirmfotos ergänzt: Benutzer (A1), Windows-Anmeldung (A3), Mailserver und
  Versandprotokoll (A4), Einstellungen (A5) und Audit-Protokoll (A6). Vorbelegte Links in A5 auf
  VAMIREO.doku, VAMIREO.project und VAMIREO.recruiting korrigiert.
- **Version 0.1.0** – Erste Fassung für VAMIREO.erp, übernommen aus dem Administrationshandbuch von
  VAMIREO.doku 0.5.5. Kapitel zu Spracherfassung, WhatsApp, Offline-Schnelldokumentation und
  Fachdaten entfernen gestrichen; Kapitel B10 bis B12 (bisher B12 bis B14) neu nummeriert.
  Kamera für den Scan erlaubt (B6), Rollen und Empfänger des Versionshinweises an VAMIREO.erp
  angepasst.
