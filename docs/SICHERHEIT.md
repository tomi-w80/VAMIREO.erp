# Sicherheit (Arbeitsstand)

Stand: VAMIREO.erp 0.1.0 (15.12.2026). Die Grundausstattung (Anmeldung, Sitzungen, Header,
AD, Windows-Anmeldung, E-Mail) stammt aus VAMIREO.doku 0.5.5, der Fachteil aus dem ERP-Teil von
VAMIREO 0.37.5 (`docs/security.md` der Quelle). Versionsangaben bis 0.37.5 und „Nr. …“ beziehen sich
auf die Quelle bzw. ihre Entscheidungsliste.

## Neu in VAMIREO.erp 0.1.0
- **Eigenständige Anwendung:** eigenes Compose-Projekt `vamireo-erp`, eigene Datenbank, eigene
  Netze (`172.30.73.0/24`, `172.30.74.0/24`), eigener Port (Standard `127.0.0.1:8091`). Keine
  Verbindung zu VAMIREO.doku oder VAMIREO; keine Datenübernahme.
- **Kamera nur für die eigene Seite:** `Permissions-Policy: geolocation=(), microphone=(), camera=(self)`.
  Die Kamera dient nur dem Kamera-Scan von Barcodes und QR-Codes; die Bilder werden im Browser
  ausgewertet und nicht übertragen, an den Server geht nur der gelesene Text (ohne Steuerzeichen,
  höchstens 200 Zeichen). Mikrofon und Standort sind gesperrt. Der vorgeschaltete nginx darf den
  Header nicht mit `camera=()` überschreiben ([`INSTALLATION.md`](INSTALLATION.md), Abschnitt 6).
- **Kein Arbeiten ohne Verbindung:** Der Service Worker speichert nur statische Programmdateien,
  nie Antworten der API; auf dem Gerät liegen keine Fachdaten.

## Grundsätze
1. **Default deny** – jeder Endpunkt benötigt Authentifizierung und Autorisierung; fachliche
   Endpunkte zusätzlich eine ERP-Rolle (AUTH-001, AUTH-ERP-001).
2. **Objektbezogene Prüfung über die Lagerzuordnung** – eine zentrale Funktion
   (`backend/app/erp/access.py`, `visible_warehouses`) bestimmt, welche Lager jemand sieht; Listen,
   Bestände, Buchungen, Exporte und Druck nutzen sie (AUTH-ERP-003, AUTH-010).
3. **Datensparsames Logging** – Logs enthalten Request-ID, Pfad, Status, Dauer, Benutzer-UUID;
   keine Inhalte, Namen, Adressen oder Passwörter (SEC-003).
4. **Sichere Voreinstellungen** – Produktion startet nicht mit Platzhalter-Secrets; die API-Doku
   (`/api/docs`) ist im Betrieb abgeschaltet (`LH_ENABLE_API_DOCS=false`).
5. **Keine Outbound-Verbindungen** im Standardbetrieb; E-Mail und AD sind aus (TECH-006). Keine
   Telemetrie.

## Betrieb und Header
- Konfiguration nur über Umgebungsvariablen (`.env`); Start in `production` verweigert unsichere
  oder fehlende `SECRET_KEY` (Startprüfung, HL-507).
- **Ein Port (HL-502):** Nur der Proxy-Container ist erreichbar, standardmäßig an `127.0.0.1`.
  Datenbank, API, Worker und Virenscanner liegen im internen Docker-Netz ohne Internet.
- **Weitergeleitete Header (HL-504):** Die API glaubt `X-Forwarded-For`/`-Proto` nur vom
  Proxy-Container (feste Adresse `ERP_PROXY_IP`), der Proxy-Container nur dem nginx der Einrichtung
  (`UPSTREAM_PROXIES`).
- **Herkunftsprüfung (HL-505):** Ändernde Anfragen (POST, PUT, PATCH, DELETE) mit einem `Origin`,
  der nicht zu `LH_PUBLIC_URL` passt, weist die API mit 403 ab – zusätzlich zu SameSite-Cookies.
- **Sicherheits-Header (HL-410):** CSP, `X-Content-Type-Options`, `Referrer-Policy`, Frame-Schutz und
  `Permissions-Policy` setzt der Proxy-Container für alle Antworten, auch für `/api/`. Die API setzt
  dieselben Header zusätzlich für den direkten Aufruf im Test; der Proxy gibt sie nicht doppelt
  weiter. `backend/tests/test_proxy_header.py` prüft die Konfiguration. **HSTS (HL-503)** setzt nur
  der nginx der Einrichtung.
- Container laufen als Nicht-Root-Benutzer; `api` und `worker` mit schreibgeschütztem Dateisystem.
- Der Proxy-Container schreibt kein Zugriffslog.

## Konten, Sitzungen und Anmeldung
- **Lokale Konten** mit Argon2id (AUTH-005); gleiche Fehlermeldung und Laufzeit für unbekannte
  Benutzer.
- **Passwortregeln** (TA-P06): mindestens 12 Zeichen, nicht der Benutzername, nicht in der Liste
  häufiger Passwörter, nicht nur wenige wiederholte Zeichen; geprüft beim Anlegen, Zurücksetzen und
  Ändern.
- **Sitzungen** serverseitig, im Cookie nur ein Zufallstoken (in der DB nur dessen SHA-256-Hash).
  Cookie `HttpOnly`, `Secure`, `SameSite=Strict`, Pfad `/api`. Leerlauf 30 min, maximal 10 h
  (konfigurierbar).
- **CSRF**: Double-Submit-Token im Header `X-CSRF-Token` für alle ändernden Anfragen.
- **Login-Begrenzung**: 5 Fehlversuche je Benutzername+IP in 15 min → HTTP 429. *Hinweis:* im
  Speicher des API-Prozesses; bei mehreren API-Instanzen in die DB verlagern.
- **Sperren wirkt sofort**: Benutzer und Rollen werden bei jeder Anfrage frisch geladen;
  Sperren/Passwort-Reset beendet alle Sitzungen (AUTH-007).
- **Administration nur lokal, mit Zwei-Faktor** (HL-401, HL-402, ADR 0017): Die Rollen
  Systemadministration und Verzeichnis-Administration gibt es nur an lokalen Konten und nie zusammen
  mit ERP-Rollen; an AD- und Windows-Konten werden sie nicht wirksam. Ohne bestätigten zweiten
  Faktor lässt der Server nur Bestätigung bzw. Einrichtung zu. TOTP-Schlüssel AES-GCM-verschlüsselt,
  Codes nur einmal gültig, Wiederherstellungscodes als Argon2-Hash; Fehlversuche werden begrenzt.
  Für ERP-Rollen ist der zweite Faktor freiwillig.
- **Rollentrennung** (AUTH-009): Benutzer, Rollen und Rechte nur Systemadministration; die
  Systemadministration hat **keinen** Zugang zu den ERP-Daten und kann sich selbst keine fachlichen
  Rechte geben (TA-A04). Die Verzeichnis-Administration (AUTH-006) darf nur von Inhabern dieser
  Rolle vergeben werden; die erste Vergabe nur über die Server-Konsole
  (`python -m app.cli grant-directory-admin`).
- **Eigenes Profil** (`/api/me/…`): wirkt ausschließlich auf das Konto der Sitzung – keine
  Benutzer-ID in der Adresse. Passwortwechsel nur mit aktuellem Passwort, mit Fehlversuchs-Sperre;
  danach werden alle anderen Sitzungen beendet. Profilbild wird neu kodiert (ohne Metadaten) und
  nur dem Benutzer selbst ausgeliefert (`no-store`). Prüfprotokoll nennt nur das geänderte Feld.
- **Links zu anderen Anwendungen** (TA-Q03/Q04): nur `https://` (im Testbetrieb
  `http://localhost`), keine Anmeldedaten in der Adresse, Öffnen mit `rel="noopener noreferrer"`.
- **Prüfprotokoll** `audit_events`: nur Metadaten; per PostgreSQL-Trigger nur anfügbar (DB-001);
  einsehbar nur für die Systemadministration.

## Rechte und Lagerzuordnung (ADR 0004)
- Jede fachliche Aktion prüft der Server gegen die Tabelle `role_permissions` (default deny,
  403). Die Systemadministration vergibt die Rechte unter *sys → Benutzer und Rechte → Rollen und
  Rechte*; Änderungen stehen im Prüfprotokoll. Ein unbekannter Rechtename im Code gewährt nie
  Zugriff (Fehler statt Freigabe). Rechte und Standardwerte: [`ROLLEN_RECHTE.md`](ROLLEN_RECHTE.md).
- **Lagerzuordnung** (AUTH-ERP-003, Nr. 42): Ohne das Recht „Alle Lager sehen“
  (`erp.warehouses.all`) sieht eine Person nur die Lager, die ihr direkt oder über aktive
  Lagergruppen zugeordnet sind – keine, wenn nichts zugeordnet ist. Nicht sichtbare und nicht
  vorhandene Lager liefern gleichermaßen 404. Daran gebunden sind Bestände, Bewegungen, Buchen,
  Rückmeldungen der Fertigung, Wareneingang, Warenausgang, Storno eines Lieferscheins (nur wenn alle
  betroffenen Lager sichtbar sind), Retouren und die Bestände in der Bedarfsrechnung. *Welche* Lager
  jemand sieht, ist nicht über Rechte einstellbar, sondern nur über die Lagerzuordnung
  (*erp → Einstellungen → Lagerzuordnung*, Recht `erp.assignments.manage`).
- **Preise** sieht nur, wer „Einkaufs- und Verkaufspreise ansehen“ (`erp.prices.read`) hat; im
  Einkauf auch, wer Bestellvorschläge freigibt (`erp.purchase.approve`). Ohne das Recht liefert die
  API die Preisfelder nicht aus.
- **Firmendaten für Belege** (Briefkopf, Bankverbindung mit IBAN/BIC, Steuer- und
  Registerangaben) liegen in `app_settings` (Schlüssel `erp_company`). Lesen mit „Auftragsbearbeitung
  ansehen“ oder „Firmendaten pflegen“, ändern nur mit `erp.company.manage` (Standard
  ERP-Administration); Audit `erp.company.updated` ohne Werte.
- **Kunden und Lieferanten** (Anschriften, Ansprechpartner, E-Mail-Adressen, Leitweg-ID) nur mit
  `erp.partners.read` bzw. `erp.partners.edit`.

## Buchungen und Belege
- **Journal nur anfügbar:** `erp_stock_movements`, `erp_stock_movement_lines` und die Fassungen der
  Kundenaufträge (`erp_sales_order_revisions`) sind per PostgreSQL-Trigger gegen Ändern und Löschen
  geschützt. Korrekturen sind neue Buchungen (Storno, Korrektur); der Prüflauf
  (`erp.stock.check`) vergleicht Journal und Bestände.
- **Ausgegebene Rechnungen** (Rechnung, Gutschrift, Stornorechnung) sind unveränderlich: PDF/A-3
  und XML liegen mit Prüfsumme im Archiv `erp_invoice_documents`; Fehler werden mit
  Stornorechnung berichtigt. Schlägt die Schemaprüfung der E-Rechnung fehl, wird der Beleg nicht
  ausgegeben.
- **Formular-Fassungen** sind nach dem Hochladen unveränderlich; ein Beleg nutzt die Fassung, die
  an seinem Belegdatum gilt.
- **Optimistisches Locking** bei Artikeln, Chargen, Fertigungsaufträgen und Bestellungen
  (Versionsnummer, 409 bei Konflikt).

## Uploads und Downloads
- **Lieferpapiere im Wareneingang** (DAT-001…003): Whitelist nach Inhalt (PDF, DOCX, XLSX, JPG,
  PNG), Endung muss passen; Makro-Dokumente, auffällige ZIP-Strukturen und PDFs mit Skripten werden
  abgelehnt; Bilder ohne Metadaten neu kodiert; **ClamAV-Prüfung, fail closed** (ohne Scanner kein
  Upload); höchstens 25 MB; zufällige Dateinamen im Volume `files` außerhalb des Webverzeichnisses.
  Abruf nur über die API mit „Einkauf ansehen“ und nur als Beleg genau dieses Wareneingangs;
  Antwort mit `Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff` und
  `Content-Security-Policy: sandbox; default-src 'none'`. Hochladen und Abrufen stehen im
  Prüfprotokoll.
- **Formulare (Briefpapier-PDF):** dieselbe Inhalts- und Virenprüfung, zusätzlich nur PDF, A4 hoch,
  eine oder zwei Seiten, keine Formularfelder, keine Verschlüsselung, alle Schriften eingebettet,
  höchstens 5 MB. Ablage in der Datenbank (`erp_form_versions`).
- **Organisationslogo und Profilfotos:** Inhaltsprüfung mit Pillow, Pixelgrenze gegen
  Decompression-Bombs, Neukodierung ohne EXIF/GPS, zufälliger Dateiname.
- **Erzeugte PDFs** (Belege, Etiketten, Bestandsliste, Fertigungsauftrag, Probedruck) werden mit
  `Cache-Control: private, no-store` ausgeliefert; das Rechnungsarchiv als Download
  (`Content-Disposition: attachment`).

## CSV-Import und -Export
- **Import** (Artikel, Preise, Geschäftspartner) nur mit `erp.items.csv`; zweistufig mit Vorschau,
  die Rohdatei wird nicht gespeichert. Größe (5 MB) und Zeilenzahl (20 000) begrenzt (CSV-009).
  Felder dürfen nicht mit `=`, `+`, `@` beginnen. Nummern bleiben Text, führende Nullen bleiben
  erhalten (CSV-002). Meldungen im Protokoll ohne Feldinhalte (SEC-003).
- **Export** (Artikel, Geschäftspartner, Lagerbewegungen, Röstprotokoll) neutralisiert Formelzeichen
  (`= + - @` sowie Tabulator und Wagenrücklauf am Anfang) und wird auditiert (DAT-005). Bewegungen
  nur aus sichtbaren Lagern.

## E-Mail-Versand (ADR 0008)
- Standardmäßig aus; Versand nur an den Mailserver der Einrichtung, STARTTLS/SSL mit
  Zertifikatsprüfung; unverschlüsselt nur ohne Anmeldung (sonst startet die API nicht).
  Bei Anbindung über IP-Adresse wird gegen `LH_SMTP_TLS_NAME` geprüft. Die Prüfung lässt sich
  nur ausdrücklich abschalten (`LH_SMTP_TLS_VERIFY=false`, für selbst ausgestellte Zertifikate
  im eigenen Netz) – dann ist der Mailserver nicht mehr gegen Verwechslung geschützt.
- **E-Mail-Warteschlange (HL-103):** Aufträge enthalten nur Verweise und Metadaten, keine Adressen
  oder Inhalte; vor dem Versand prüft der Worker Konto und Rolle erneut. Einzige Auftragsart ist
  der Versionshinweis; Empfänger sind aktive Konten mit Rolle Lagerleitung, ERP-Administration oder
  Systemadministration und hinterlegter Adresse, je Empfänger eine eigene E-Mail.
- **Bestellungen und Verkaufsbelege** (Angebot, Auftragsbestätigung, Lieferschein, Rechnung)
  versendet die API nur mit dem jeweiligen Recht (`erp.purchase.send`, `erp.sales.quotes`,
  `erp.sales.orders`, `erp.delivery.edit`, `erp.invoices.edit`). Jeder Versuch steht mit
  Empfängeradresse im Versandverlauf des Belegs (`erp_purchase_order_events`,
  `erp_sales_document_mails`); das Prüfprotokoll enthält nur Ergebnis und Fehlercode.
- Adressen fremder Konten sieht und pflegt nur die Systemadministration (AUTH-009); Status und
  Testnachricht (nur an die eigene Adresse) ebenso. Audit `version.announced`, `mail.test`: nur
  Zahlen/Fehlercodes; Logs ohne Adressen (SEC-003).

## Zugangsdaten per E-Mail (Nr. 39)
- Neue Konten brauchen eine E-Mail-Adresse; die Zugangsdaten gehen nur an diese Adresse.
- Von der Administration vergebene Passwörter (Anlegen, Zurücksetzen) müssen bei der ersten
  Anmeldung geändert werden. Die Sperre prüft der Server bei jeder Anfrage; erlaubt sind nur
  `/api/auth/me`, `/api/auth/logout` und `/api/me/password` (Antwort sonst 403 mit Kopfzeile
  `X-Password-Change-Required`).
- Passwörter erscheinen weder in Protokollen, Audit-Einträgen noch API-Antworten.

## Konten, Active Directory und öffentliche Seiten
- **Active Directory** (ADR 0011): LDAPS/StartTLS mit geprüftem Zertifikat und Namensprüfung (keine
  Abschaltung vorgesehen); Dienstkonto nur lesend, Zugangsdaten nur in `.env`; keine AD-Passwörter in
  VAMIREO.erp; Zuordnung über `objectGUID`; nur aktive Mitglieder der Zugangsgruppe (z. B.
  `VAMIREO-ERP`, auch verschachtelt). Laufende Sitzungen werden regelmäßig nachgeprüft
  (Austritt/Sperre → Abmeldung); nach 30 Tagen außerhalb der Gruppe wird das Konto gesperrt
  (`LH_LDAP_INACTIVE_DAYS`, Audit `user.directory_missing`, `user.deactivated` mit
  `via=directory_sync`; leere Gruppe oder AD-Ausfall ändern nichts); bei AD-Ausfall keine neuen
  AD-Anmeldungen, lokale Konten bleiben. Gleichnamige lokale Konten werden nie still übernommen.
  Einstellungen und Verbindungstest nur Verzeichnisadministration (AT-03). Logs enthalten nur
  Fehlerart, keine Namen oder Passwörter. AD-Gruppen werden bewusst nicht auf Rollen abgebildet
  (Nr. 46): Rollen und Lagerzuordnung vergibt VAMIREO.erp selbst.
- **Konten löschen** (Nr. 47): nur ohne fachliche Spuren; geprüft werden automatisch alle
  Fremdschlüssel auf `users` (auch künftige Tabellen) – wer gebucht oder Belege erstellt hat, kann
  nur gesperrt werden. Das Prüfprotokoll hat keinen Fremdschlüssel auf `users`, bleibt
  unveränderlich und verweist weiter auf die Kennung; Audit `user.deleted` ohne Namen. AD-Zuordnung
  lösen sperrt das Konto (`user.unlinked_from_directory`).
- **Zuordnungen kopieren:** nur Systemadministration, ergänzend, mit Vorschau. Administrationsrollen
  und die Rolle ERP-Administration werden nie kopiert, an Administrationskonten keine fachlichen
  Rollen. Lagergruppen und direkte Lager überträgt der Server nur, wenn die handelnde Person
  zusätzlich `erp.assignments.manage` hat – da Systemadministration und ERP-Rollen getrennt sind,
  wird dieser Teil derzeit übersprungen (Antwort `skipped_parts`); die Lagerzuordnung pflegt die
  ERP-Administration. Audit `user.assignments_copied`.
- **Impressum und Datenschutzerklärung:** einzige Endpunkte ohne Anmeldung neben dem Health-Check:
  `GET /api/public/imprint` und `/api/public/privacy` liefern nur Organisationsname und Text; Pflege
  nur durch die Systemadministration; Darstellung als Text (kein HTML).

## Windows-Anmeldung über Kerberos (ADR 0020)
- Nur Tickets mit AES (aes256/aes128-cts-hmac-sha1-96) für den eigenen Dienstnamen
  (`HTTP/<erp-Adresse>`) und aus dem eingestellten Kerberos-Bereich; NTLM wird abgelehnt, RC4- und
  DES-Einträge der Keytab werden nicht verwendet. VAMIREO.erp braucht ein **eigenes** Dienstkonto
  (z. B. `vamireo-erp-http`), nicht das einer anderen VAMIREO-Anwendung.
- Schutz gegen Wiederholung: Der Hash jedes Tickets wird 15 Minuten gespeichert
  (`kerberos_replay`), ein zweites Vorzeigen wird abgewiesen.
- Anfragen brauchen den Kopf `X-VAMIREO-Login: 1` (kein Auslösen über fremde Seiten); Fehlversuche
  zählen zur Begrenzung der Anmeldeversuche **je Person**, sobald der Absender des Tickets feststeht
  (5 in 15 Minuten), sonst je Adresse mit höherer Grenze (100), damit am Terminalserver nicht ein
  Benutzer alle anderen aussperrt.
- Angemeldet wird nur, wer im AD in der Zugangsgruppe ist; Anlage und Zuordnung wie bei der
  AD-Anmeldung, nie stille Übernahme eines lokalen Kontos. Windows-Konten erhalten keine Sys-Rechte
  (HL-402).
- Die Keytab liegt nur lesbar als Docker-Secret im Container; angezeigt werden nur Prinzipal,
  Schlüsselversion und Verschlüsselungsart. Einstellungen nur für die Verzeichnisadministration,
  Audit `config.kerberos.updated`, `auth.login` mit `method=kerberos`, `auth.login_failed` nur mit
  Grund und bei `invalid_ticket` einem Kürzel der Ursache (z. B. `wrong_kvno`), ohne Namen, ohne
  Ticket und ohne Fehlertext der Bibliothek. Der Selbsttest `python -m app.cli kerberos-test` zeigt
  Fehlermeldungen nur auf der Konsole des Servers; Konfiguration und Ticket-Zwischenspeicher liegen
  nur während des Tests in einem temporären Verzeichnis.

## Datensicherung
- `scripts/backup` verschlüsselt die Sicherung mit GnuPG (Format `vamireo-erp-sicherung/1`, Datei
  `vamireo-erp-<Zeitpunkt>-v<Version>.tar.gpg` mit Prüfsummendatei); `scripts/restore` lehnt andere
  Formate ab. Die Sicherung enthält Datenbank (mit Rechnungsarchiv und Formularen) und Dateiablage,
  nicht die Keytab ([`INSTALLATION.md`](INSTALLATION.md), Abschnitt 9).
- Demodaten (`python -m app.cli seed-demo`) lassen sich in `production` nicht einspielen.

## Offen (geplant)
| Thema | Paket |
|---|---|
| E-Rechnung nur Inland und Regelsatz/ermäßigter Satz; kein 0 %, keine Umkehr der Steuerschuldnerschaft | offene Fragen |
| Login-Begrenzung in die Datenbank verlagern (nur bei mehreren API-Instanzen nötig) | bei Bedarf |
| Swagger-UI (`/api/docs`) lädt Skripte von einem CDN – nur Entwicklung, im Betrieb abgeschaltet | – |
| Unabhängiger Sicherheitstest, DSFA, TOM | vor Go-live (SEC-006) |
