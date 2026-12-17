# Installation von VAMIREO.erp hinter nginx

Diese Anleitung richtet VAMIREO.erp als **eigenständige Anwendung** unter eigener Domain ein. TLS
beendet der vorhandene **nginx der Einrichtung**; dahinter läuft VAMIREO.erp mit Docker Compose
und genau einem Port (HL-501 bis HL-509). VAMIREO.doku und – bis zu seiner Löschung – das bisherige
VAMIREO können auf demselben Host weiterlaufen: eigener Projektname `vamireo-erp`, eigene Netze,
Volumes und ein anderer Port (Abschnitt 11).

VAMIREO.erp startet mit einer **leeren Datenbank**; aus VAMIREO werden keine Daten übernommen
(Abschnitt 16).

Platzhalter in dieser Anleitung – durch eure Werte ersetzen:

| Platzhalter | Bedeutung | Beispiel |
|---|---|---|
| `DOMAIN` | Adresse von VAMIREO.erp | `erp.vamireo.meine-lebenshilfe.cloud` |
| `HOST-IP` | feste IP-Adresse des Docker-Hosts | `192.0.2.3` |

## 1. Voraussetzungen

| Einstellung | Wert |
|---|---|
| Betriebssystem | Debian 12 oder Ubuntu Server 24.04 LTS, mit Docker Engine und Compose-Plugin |
| CPU | **2 vCPU** |
| RAM | **4 GB** nur für VAMIREO.erp (davon Virenscanner ca. 1,5 GB). Laufen VAMIREO.doku oder VAMIREO auf demselben Host, entsprechend mehr. |
| Festplatte | 40 GB frei |
| DNS | `DOMAIN` als **A-Record** auf die Adresse des nginx – **kein CNAME** (für die Windows-Anmeldung, Abschnitt 15) |
| Zertifikat | gültiges TLS-Zertifikat für `DOMAIN` im nginx |

Ausgehend braucht der Host: Paketquellen, GitHub (Code), PyPI und npm (beim Bauen) und
`database.clamav.net` (Virensignaturen). Zur Laufzeit gehen ausgehende Verbindungen nur von `api`
und `worker` über das eigene Netz `egress` (SMTP, AD) und vom Virenscanner über das Netz `updates`.

## 2. Code holen (fester Versionsstand)

Das Repository ist öffentlich; der Server holt den Code ohne Zugangsdaten über HTTPS:

```bash
mkdir -p /docker && git clone https://github.com/tomi-w80/VAMIREO.erp.git /docker/vamireo-erp
cd /docker/vamireo-erp && git tag -l 'v*'
git checkout vX.Y.Z
```

Installiert wird immer ein **Release-Tag** (`vX.Y.Z`), nie ein beliebiger Zwischenstand –
`git tag -l 'v*'` zeigt die vorhandenen, für `vX.Y.Z` den neuesten einsetzen. Tags heißen immer
mit vorangestelltem `v` (HL-007): `scripts/update` (Abschnitt 8) nimmt nur Tags in dieser Form an.

## 3. Konfiguration

```bash
cd /docker/vamireo-erp
scripts/install --url https://DOMAIN --nur-konfiguration
nano .env
```

`scripts/install` legt `.env` aus `.env.example` an (nur für root lesbar), trägt die Adresse ein
und erzeugt Sitzungsschlüssel und Datenbankpasswort. Außerdem erzeugt es die Passphrase für die
Sicherungen in `secrets/backup-passphrase` (Abschnitt 9). Vorhandene Dateien überschreibt es nie.
Mit `--nur-konfiguration` startet es noch nichts, damit `.env` vorher geprüft werden kann.
Benötigt werden auf dem Server `docker` mit Compose-Plugin, `openssl` und `gpg`.

In `.env` setzen bzw. prüfen:

| Variable | Wert | Hinweis |
|---|---|---|
| `LH_PUBLIC_URL` | `https://DOMAIN` | **die einzige Stelle mit der Domain** (HL-505): Links in E-Mails und erlaubte Herkunft für ändernde Anfragen |
| `LH_ENVIRONMENT` | `production` | aktiviert die Sicherheitsprüfungen beim Start |
| `LH_ENABLE_API_DOCS` | `false` | |
| `LH_COOKIE_SECURE` | `true` | Zugriff nur über HTTPS |
| `LH_MALWARE_SCAN` | `clamav` | Pflicht im Betrieb |
| `POSTGRES_DB`, `POSTGRES_USER` | `vamireo_erp` | Standard lassen; das Passwort erzeugt `scripts/install` |
| `ERP_BIND` | `127.0.0.1` | nginx auf demselben Host; läuft er auf einem anderen Rechner: `HOST-IP` und den Port per Firewall nur für den nginx freigeben (Abschnitt 6.1) |
| `ERP_PORT` | `8091` | der einzige veröffentlichte Port (HL-502); VAMIREO.doku nutzt 8090, VAMIREO 8080 |
| `UPSTREAM_PROXIES` | `172.30.74.1` | Adresse, unter der der nginx im Proxy-Container ankommt: bei nginx auf demselben Host das Gateway des Netzes `edge`, sonst die IP des nginx |
| `ERP_INTERN_SUBNET`, `ERP_PROXY_IP`, `ERP_EDGE_SUBNET` | Standard lassen (`172.30.73.0/24`, `172.30.73.10`, `172.30.74.0/24`) | nur ändern, wenn die Netze mit vorhandenen kollidieren |

**Netze prüfen, wenn VAMIREO.doku, VAMIREO oder andere Anwendungen schon auf dem Host laufen:**
VAMIREO.doku belegt standardmäßig 172.30.71.0/24 und 172.30.72.0/24, VAMIREO.erp 172.30.73.0/24
und 172.30.74.0/24 – beide passen nebeneinander. Docker vergibt Netzen ohne feste Adresse
automatisch ein freies Netz aus 172.17.0.0/16 bis 172.31.0.0/16. Belegt eine andere Anwendung
bereits 172.30.0.0/16, bricht der Start mit „Pool overlaps with other one on this address space“ ab.
Die belegten Netze zeigt:

```bash
docker network inspect $(docker network ls -q) --format '{{.Name}} {{range .IPAM.Config}}{{.Subnet}} {{end}}'
```

Dann in `.env` zwei freie /24-Netze eintragen und `ERP_PROXY_IP` (eine Adresse im internen Netz)
sowie `UPSTREAM_PROXIES` (das Gateway des Netzes `edge`, also die `.1`) passend ändern.

Die API startet im Betrieb **nicht**, wenn Geheimnisse Platzhalter sind, die Virenprüfung aus
oder `LH_COOKIE_SECURE=false` ist. `.env` enthält die Zugangsdaten der Datenbank – nie ins Git,
aber **getrennt aufbewahren** (Abschnitt 9).

## 4. Starten

```bash
cd /docker/vamireo-erp
scripts/install
```

Das Skript baut die Images (`vamireo-erp-api`, `vamireo-erp-proxy`), startet alle Dienste und
wartet, bis sie bereit sind. Der erste Start dauert einige Minuten: Images bauen, Datenbank anlegen
(Grundmigration mit Grunddaten wie Einheiten, Steuersätzen und Buchungsgründen), Virensignaturen
laden. Bis `clamav` „healthy“ ist, lehnt VAMIREO.erp Datei-Uploads (Lieferpapiere, Formulare,
Fotos) ab – das ist gewollt.

Vor dem Start prüft das Skript `.env` und die Anmeldung an der Datenbank (**Startprüfung**). Bei
einem Fehler startet es nichts und nennt die Ursache, z. B. `LH_MAIL: „enable“ ist nicht erlaubt.
Erlaubt: disabled, smtp oder memory.` Passwörter und Schlüssel erscheinen dabei nie. Die API
prüft `.env` bei jedem Start ebenso; die Meldung steht dann in
`docker compose --env-file .env logs api`.

**Änderungen an `.env` übernehmen:** `scripts/install` erneut aufrufen (ohne Angaben). `.env` bleibt
unverändert, nur Container mit geänderten Einstellungen werden neu erzeugt; Daten bleiben erhalten.

**„Die Datenbank lehnt das Passwort aus .env ab“:** Die Datenbank behält das Passwort vom ersten
Start (`POSTGRES_PASSWORD`). Wurde `.env` danach neu angelegt oder das Passwort geändert, passt es
nicht mehr. Das frühere Passwort wieder eintragen – oder, **nur bei einer Probeinstallation ohne
Daten**, mit `scripts/uninstall --alles --ja` und `scripts/install` neu beginnen.

Kurztest auf dem Host:

```bash
curl -s http://127.0.0.1:8091/api/health/ready
```

## 5. Ersten Administrator anlegen

Bei der Inbetriebnahme mit leerer Datenbank (Abschnitt 16) ist dies das erste Konto:

```bash
scripts/create-admin vorname.nachname --name "Vorname Nachname"
```

Das Konto erhält nur die Rolle **Systemadministration** (TA-A04). Das Skript zeigt ein
**Startpasswort** einmal an (`Startpasswort (wird nur jetzt angezeigt): …`); es steht nirgends sonst.
Bei der ersten Anmeldung vergibt die Person ein eigenes Passwort und richtet die
**Zwei-Faktor-Anmeldung** mit einer Authenticator-App ein (HL-401). Wer auch fachlich arbeitet,
bekommt dafür ein zweites Konto, das die Systemadministration unter sys → Benutzer und Rechte →
Benutzer anlegt (HL-402).

Notfallweg, wenn das Smartphone mit der Authenticator-App verloren ist und keine andere Person aus
der Systemadministration zurücksetzen kann: `scripts/reset-2fa benutzername`.

## 6. nginx der Einrichtung eintragen

Der nginx beendet TLS und leitet an den Proxy-Container weiter. Damit Anmeldesperre und Protokoll
die echte Client-Adresse sehen, setzt er `X-Forwarded-For`. Der Proxy-Container glaubt diesem
Header nur von `UPSTREAM_PROXIES`, die API nur vom Proxy-Container (HL-504).

**Sicherheits-Header nur an einer Stelle (HL-503):** `Content-Security-Policy`,
`Permissions-Policy`, `X-Frame-Options`, `X-Content-Type-Options` und `Referrer-Policy` setzt der
Proxy-Container – im nginx der Einrichtung **nicht** noch einmal setzen. **HSTS** setzt nur der
nginx der Einrichtung, weil nur er HTTPS spricht; der Proxy-Container sendet kein HSTS.

**Kamera:** VAMIREO.erp sendet `Permissions-Policy: geolocation=(), microphone=(), camera=(self)`,
damit der Kamera-Scan von Barcodes und QR-Codes funktioniert. Der nginx der Einrichtung darf diesen
Header **nicht** überschreiben, auch nicht mit einer allgemeinen Vorgabe wie `camera=()` aus einer
gemeinsamen Konfigurationsdatei – sonst bleibt der Kamera-Scan stumm.

Beispielkonfiguration (`/etc/nginx/sites-available/vamireo-erp`). Der Proxy-Container von
VAMIREO.erp ist derselbe wie bei VAMIREO.doku; dort wurde die Konfiguration mit nginx 1.27 geprüft:
HSTS und CSP kommen je genau einmal an, ein vom Browser gefälschter `X-Forwarded-For` umgeht die
Anmeldesperre nicht.

```nginx
server {
    listen 80;
    server_name DOMAIN;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl;
    http2 on;
    server_name DOMAIN;

    ssl_certificate     /etc/ssl/DOMAIN/fullchain.pem;
    ssl_certificate_key /etc/ssl/DOMAIN/privkey.pem;

    # HSTS nur hier (HL-503); alle übrigen Sicherheits-Header setzt VAMIREO.erp selbst
    add_header Strict-Transport-Security "max-age=31536000" always;

    # Lieferpapiere bis 25 MB, Fotos bis 10 MB, CSV-Dateien und Formulare bis 5 MB – 30 MB lassen Luft
    client_max_body_size 30m;

    location / {
        proxy_pass http://127.0.0.1:8091;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        # ERSETZT einen vom Browser mitgeschickten Header – die Anmeldesperre bleibt wirksam
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto https;
        # Der Proxy-Container wartet bis zu 120 s auf die API (z. B. PDF-Belege, große CSV-Importe)
        proxy_read_timeout 180s;
        proxy_send_timeout 180s;
        # nichts zwischenspeichern – sonst sehen Benutzer nach Updates die alte Oberfläche
        proxy_cache off;
    }
}
```

Läuft der nginx auf einem anderen Rechner (eigene VM oder eigener Server), siehe **6.1**. Steht vor
dem nginx noch ein weiterer Proxy, dort bzw. im nginx `real_ip` einrichten. Für VAMIREO.doku auf
demselben nginx gibt es einen eigenen `server`-Block mit eigener Domain und Port 8090
(Abschnitt 11).

Danach:

```bash
nginx -t && systemctl reload nginx
curl -sI https://DOMAIN/ | grep -i -E 'strict-transport|content-security|permissions-policy'
```

Jeder der drei Header muss **genau einmal** erscheinen, `Permissions-Policy` mit `camera=(self)`.
Dann im Browser `https://DOMAIN` aufrufen und mit dem Admin-Konto anmelden.

### 6.1 nginx auf einem eigenen Server

Beispiel: nginx auf `192.0.2.2`, VAMIREO.erp auf `192.0.2.3` (eigene Adressen einsetzen). Mit der
Standardeinstellung `ERP_BIND=127.0.0.1` ist VAMIREO.erp nur auf seinem eigenen Server erreichbar –
der nginx bekommt dann **502 Bad Gateway**.

1. In `.env` von VAMIREO.erp:

   ```
   ERP_BIND=192.0.2.3
   UPSTREAM_PROXIES=192.0.2.2
   ```

   `UPSTREAM_PROXIES` ist die Adresse des nginx: Nur von ihm übernimmt VAMIREO.erp die echte
   Client-Adresse (`X-Forwarded-For`) für Anmeldesperre und Protokoll. Danach `scripts/install`.
2. Vom nginx-Server aus prüfen: `curl -s http://192.0.2.3:8091/api/health/ready` ergibt
   `{"status":"ok"}`.
3. Im nginx `proxy_pass http://192.0.2.3:8091;` eintragen, sonst wie oben; `nginx -t` und neu laden.
4. **Port 8091 nur für den nginx freigeben** – sonst ist die Anwendung im Netz am nginx vorbei ohne
   TLS erreichbar. Docker umgeht dabei `ufw`; zwei Wege:
   - **Firewall der Virtualisierung** (z. B. Proxmox-Firewall der VM): eingehend TCP 8091 nur von
     `192.0.2.2`. Einfach und dauerhaft.
   - **Auf dem Server von VAMIREO.erp** in der Docker-Kette `DOCKER-USER`:

     ```bash
     iptables -I DOCKER-USER -p tcp -m conntrack --ctorigdstport 8091 ! --ctorigsrc 192.0.2.2 -j DROP
     ```

     Wichtig ist `--ctorigsrc` (Absender der **Verbindung**). Eine Regel mit `! -s 192.0.2.2`
     verwirft auch die Antworten der Anwendung – die Oberfläche ist dann nicht mehr erreichbar.
     Kontrolle mit `iptables -L DOCKER-USER -n -v --line-numbers`, eine falsche Regel löschen mit
     `iptables -D DOCKER-USER <Nummer>`. Die Regel gilt bis zum Neustart; dauerhaft z. B. mit
     `iptables-persistent`. Läuft VAMIREO.doku auf demselben Server, braucht Port 8090 eine
     eigene, gleich gebaute Regel; die Regel für 8091 betrifft VAMIREO.doku nicht.

   Prüfen: Von einem anderen Rechner im Netz läuft `curl -m 5 http://192.0.2.3:8091/` ins Leere,
   vom nginx-Server aus klappt Schritt 2 weiterhin.
5. Nach der ersten Anmeldung im Audit-Protokoll prüfen: Dort steht die Adresse des Arbeitsplatzes,
   nicht die des nginx. Sonst stimmt `UPSTREAM_PROXIES` nicht.

## 7. Erste Einrichtung in VAMIREO.erp

Mit dem Konto der Systemadministration (Abschnitt 5), im Bereich **sys**
(Administrationshandbuch, Kapitel A1–A6):

1. **sys → Organisation:** Name und Logo (erscheinen auf allen PDF-Belegen), Impressum und
   Datenschutzerklärung.
2. **sys → Anbindungen:** Verzeichnisdienst (Abschnitt 13), Windows-Anmeldung (Abschnitt 15) und
   E-Mail-Versand (Abschnitt 12), soweit genutzt; jeweils mit dem Verbindungstest bzw. einer Testmail.
3. **sys → System → Einstellungen:** Links zu anderen VAMIREO-Anwendungen (z. B. VAMIREO.doku) und
   Hinweis auf neue Versionen.
4. **sys → Benutzer und Rechte → Rollen und Rechte:** Startwerte prüfen
   ([`ROLLEN_RECHTE.md`](ROLLEN_RECHTE.md)).
5. **sys → Benutzer und Rechte → Benutzer:** Konten für die fachliche Arbeit anlegen oder AD-Konten
   übernehmen und ihnen Rollen geben. Mindestens ein Konto mit **ERP-Administration** – getrennt
   vom Konto der Systemadministration (HL-402).

Mit dem Konto der ERP-Administration im Bereich **erp** (die Systemadministration sieht diesen
Bereich nicht; Benutzerhandbuch, Kapitel 13 und 21):

6. **erp → Einstellungen → Fachbereiche**, danach **erp → Stammdaten → Lager:** Standorte (mit
   Fachbereich), Lager und Lagerplätze; Freilager und Biolager kennzeichnen, soweit nötig.
7. **erp → Einstellungen → Lagerzuordnung:** Lagergruppen anlegen und festlegen, wer welche Lager
   sieht. Ohne Zuordnung sieht die Rolle Lager kein Lager.
8. **erp → Einstellungen:** Einheiten & Gruppen (mit Konditionen und Steuersätzen), Einkauf
   (Lieferadresse), Arbeitsgruppen, Röster, **Firmendaten für Belege** (Briefkopf, Bank, Steuer- und
   Registerangaben, Ansprechpartner für Rechnungen), **Formulare für Belege** (mit Probedruck) und
   Textbausteine.
9. **Stammdaten:** Artikel, Preise sowie Kunden und Lieferanten per **CSV-Import** mit Vorschau
   (erp → Einstellungen → CSV-Import) oder einzeln anlegen; danach Stücklisten und die Lieferanten
   der Einkaufsteile. Die Lagerleitung bucht die **Anfangsbestände** (erp → Lager & Buchungen →
   Buchen, Art „Anfangsbestand“).

Konten, Firmendaten und Stammdaten werden neu angelegt; aus VAMIREO wird nichts übernommen
(Abschnitt 16).

## 8. Updates und Rollback

```bash
cd /docker/vamireo-erp
scripts/update vX.Y.Z
```

Das Skript erstellt zuerst eine Sicherung (Abschnitt 9), holt dann den Tag, baut die Images neu und
startet die Dienste. Es bricht ab, wenn die Arbeitskopie lokale Änderungen hat. Die Datenbank wird
beim Start automatisch migriert. Danach unter sys → Info → *Software-Info* prüfen, dass **Version
Oberfläche** und **Version Server** übereinstimmen. Den Tag immer mit vorangestelltem `v` angeben;
eine Angabe ohne `v` (z. B. `0.2.0`) lehnt das Skript ab.

Das Skript holt den neuen Stand mit `umask 022`, damit der Benutzer in den Containern die
Programmdateien lesen kann; die Images setzen die Rechte ihrer Programmdateien zusätzlich selbst.

**Rollback:** alten Tag auschecken **und** die Sicherung von vor dem Update wiederherstellen:

```bash
git checkout vALT
scripts/restore backups/vamireo-erp-…-vALT.tar.gpg
```

## 9. Datensicherung und Wiederherstellung

**Sichern:**

```bash
cd /docker/vamireo-erp
scripts/backup                 # Standardordner backups/, sonst: scripts/backup /pfad/zum/ordner
```

Eine Sicherung ist **eine** Datei `vamireo-erp-<Zeitpunkt>-v<Version>.tar.gpg` (Format
`vamireo-erp-sicherung/1`) mit einer Prüfsummendatei `.sha256` daneben. Sie enthält:

- die **Datenbank** (`pg_dump`) – mit allen Stammdaten, Buchungen und Belegen, auch dem Archiv der
  ausgegebenen Rechnungen, Gutschriften und Stornorechnungen (PDF und XML der E-Rechnung) und den
  hochgeladenen Formularen (Briefpapier-PDF);
- die gesamte **Dateiablage** (Volume `vamireo-erp_files`): Profilfotos, Lieferpapiere des
  Wareneingangs und Organisationslogo.

Sie ist mit GnuPG (AES-256) verschlüsselt (ADR 0016); der Schlüssel ist die Passphrase in
`secrets/backup-passphrase`. Am Ende zeigt das Skript Größe, Anzahl der Dateien, Migrationsstand
und Dauer – keine Inhalte.

**Nicht in der Sicherung** und deshalb getrennt aufzubewahren (z. B. im Passwort-Tresor der
Einrichtung):
- `secrets/backup-passphrase` – **ohne sie ist keine Wiederherstellung möglich**,
- `.env` – lässt sich notfalls mit `scripts/install --nur-konfiguration` neu erzeugen; dann
  `LH_PUBLIC_URL` und geänderte Werte wieder eintragen. **Achtung:** Mit `LH_SECRET_KEY` sind die
  Schlüssel der Zwei-Faktor-Anmeldung und das in der Anwendung gespeicherte Mailpasswort
  verschlüsselt. Ein neuer `LH_SECRET_KEY` macht sie unlesbar; dann muss jede betroffene Person die
  Zwei-Faktor-Anmeldung nach `scripts/reset-2fa benutzername` neu einrichten. `.env` deshalb mit
  aufbewahren,
- `secrets/kerberos.keytab`, falls die Windows-Anmeldung eingerichtet ist (Abschnitt 15).

Die Sicherungen gehören zusätzlich auf ein System außerhalb der VM (TA-B06). Eine tägliche
Sicherung per cron, Ausgabe nur Dateiname, Zahlen und Dauer:

```
15 2 * * * cd /docker/vamireo-erp && scripts/backup >> /var/log/vamireo-erp-backup.log 2>&1
```

Läuft VAMIREO.doku auf demselben Host, einen anderen Zeitpunkt wählen (z. B. `45 2 * * *`), damit
sich die beiden Sicherungen nicht überschneiden. Alte Sicherungen löscht das Skript nicht; die
Aufbewahrungsdauer legt der Betrieb fest.

**Wiederherstellen:**

```bash
scripts/restore backups/vamireo-erp-<Zeitpunkt>-v<Version>.tar.gpg
```

Das Skript prüft Prüfsummen, Passphrase und Format der Sicherung und fragt dann nach dem Wort
`WIEDERHERSTELLEN`. Danach ersetzt es Datenbank **und** Dateiablage vollständig, startet die
Dienste und zeigt Version, Migrationsstand, Anzahl der Dateien und Dauer. Eine Sicherung einer
älteren Version lässt sich in eine neuere einspielen (die Datenbank wird beim Start migriert);
eine Sicherung einer **neueren** Version lehnt das Skript ab, ebenso Sicherungen in einem anderen
Format, etwa von VAMIREO.doku.

Die Wiederherstellung wird in der CI bei jeder Änderung geprüft (Job `probelauf`,
`e2e/betrieb/probelauf.sh`). Zusätzlich mindestens einmal vor dem Echtbetrieb und danach
regelmäßig auf einer Test-VM wiederherstellen und die Dauer notieren.

**Deinstallieren:** `scripts/uninstall` hält alle Dienste an und entfernt die Container.
`scripts/uninstall --alles` löscht nach Eingabe von `LÖSCHEN` zusätzlich Datenbank und Dateiablage.
`.env`, `secrets/` und `backups/` bleiben in beiden Fällen erhalten.

Die Volumes heißen `vamireo-erp_db-data`, `vamireo-erp_files` und `vamireo-erp_clamav-db` und
sind damit von denen von VAMIREO.doku (`vamireo-doku_…`) und VAMIREO (`vamireo_…`) getrennt.

## 10. Netze und Dienste

| Dienst | Netze | Zweck |
|---|---|---|
| `proxy` | `edge`, `intern` | nginx mit der Oberfläche; einziger veröffentlichter Port |
| `api` | `intern`, `egress` | Anwendung; führt beim Start die Datenbankmigration aus |
| `worker` | `intern`, `egress` | E-Mail-Warteschlange (Hinweis auf neue Versionen) |
| `db` | `intern` | PostgreSQL 17, ohne Port nach außen |
| `clamav` | `intern`, `updates` | Virenprüfung, Signatur-Updates |

`intern` ist ein internes Netz ohne Internetzugang. Über `egress` erreichen `api` und `worker` den
Mailserver (Zugangsdaten, Versionshinweise, Bestellungen und Verkaufsbelege per E-Mail) und das
Active Directory. Einzelheiten: [`ARCHITEKTUR.md`](ARCHITEKTUR.md).

## 11. Parallelbetrieb neben VAMIREO.doku und VAMIREO

VAMIREO.erp ist für den Betrieb auf demselben Host wie VAMIREO.doku gebaut (HL-508). Beide
Anwendungen teilen sich nur Docker und den nginx der Einrichtung:

| | VAMIREO.erp | VAMIREO.doku |
|---|---|---|
| Installationsverzeichnis (Beispiel) | `/docker/vamireo-erp` | `/docker/vamireo-doku` |
| Compose-Projekt | `vamireo-erp` | `vamireo-doku` |
| Port (Standard) | `ERP_PORT=8091` | `DOKU_PORT=8090` |
| Netz `intern` / `edge` (Standard) | `172.30.73.0/24` / `172.30.74.0/24` | `172.30.71.0/24` / `172.30.72.0/24` |
| `UPSTREAM_PROXIES` bei nginx auf demselben Host | `172.30.74.1` | `172.30.72.1` |
| Volumes | `vamireo-erp_…` | `vamireo-doku_…` |
| Sicherungen | `vamireo-erp-…tar.gpg` | `vamireo-doku-…tar.gpg` |

- **Eigene `.env`, eigene Passphrase, eigene Sicherungen** – nie eine Datei der anderen Anwendung
  verwenden. Die Betriebsskripte arbeiten immer im eigenen Verzeichnis.
- **nginx:** je Anwendung ein eigener `server`-Block mit eigener Domain und eigenem Zertifikat.
- **Konten:** Jede Anwendung hat ihre eigene Benutzerverwaltung; ein Konto in VAMIREO.doku ist
  kein Konto in VAMIREO.erp. Bei der Anmeldung über das AD kann jede Anwendung ihre eigene
  Zugangsgruppe haben (z. B. `VAMIREO-ERP`, Abschnitt 13).
- **Windows-Anmeldung:** eigener SPN und **eigenes Dienstkonto** je Anwendung (Abschnitt 15.2).
- **Links:** Unter sys → System → Einstellungen verweisen die Anwendungen aufeinander.
- Das bisherige VAMIREO (Port 8080, Projekt `vamireo`) kann bis zu seiner Löschung ebenfalls
  daneben laufen (Abschnitt 16).

## 12. E-Mail-Versand einrichten (optional)

VAMIREO.erp verschickt Zugangsdaten, Begrüßungen und den Hinweis auf neue Versionen über den
**Mailserver der Einrichtung** (ADR 0008, ADR 0018). Über denselben Mailserver gehen auch
**Bestellungen an Lieferanten** und **Verkaufsbelege an Kunden**, wenn jemand sie in der Anwendung
per E-Mail sendet. Dafür braucht es ein Postfach oder ein Relay (nur Versand nötig). Ohne
Einrichtung wird nichts verschickt.

**Empfohlen: Einrichtung in der Anwendung.** Melden Sie sich als Systemadministration an und öffnen
Sie **sys → Anbindungen → E-Mail-Versand**:

1. **Mailserver:** Name, Verschlüsselung (STARTTLS, meist Port 587, oder SSL/TLS, meist Port 465),
   Benutzername und Passwort des Postfachs, Absenderadresse, optional Absendername und
   Antwortadresse. **E-Mail-Versand eingeschaltet** ankreuzen und **Speichern**. Das Passwort wird
   verschlüsselt gespeichert (mit `LH_SECRET_KEY`) und nie wieder angezeigt.
2. **Testmail:** eine Adresse eingeben (leer = eigene Adresse aus „Mein Profil“) und **Testmail
   senden**.
3. Adressen der Empfänger des Versionshinweises (Lagerleitung, ERP-Administration,
   Systemadministration): Jede Person trägt sie im eigenen Profil ein, oder die Systemadministration
   ergänzt sie im jeweiligen Konto. sys → System → Einstellungen zeigt unter „Hinweis auf neue
   Versionen“, wie viele Empfänger noch keine Adresse haben.

Unter **Weitere Einstellungen** stehen der Zertifikatsname, eine eigene Zertifizierungsstelle (PEM)
und das Zeitlimit.

**Größe der E-Mails (ab 0.3.0):** Rechnungen gehen mit ihren Begleitpapieren in einer E-Mail, bis
15 MB Dateien zusammen (`LH_INVOICE_MAIL_MAX_BYTES`); beim Versand wächst das um etwa ein Drittel.
Prüfen Sie, dass der Mailserver der Einrichtung Nachrichten dieser Größe annimmt (bei Postfix
`message_size_limit`, oft 10 MB voreingestellt), sonst den Wert in `.env` senken
(Administrationshandbuch B11).

- **Mailserver über IP-Adresse:** Das Zertifikat des Mailservers ist auf einen Namen ausgestellt,
  nicht auf eine IP-Adresse. Tragen Sie dann den Namen aus dem Zertifikat als **Zertifikatsname** ein.
  Den Namen zeigt:
  `openssl s_client -connect 192.0.2.15:587 -starttls smtp </dev/null 2>/dev/null | openssl x509 -noout -subject -ext subjectAltName`
- **Selbst signiertes Zertifikat** (Aussteller = Inhaber, oft `CN=localhost`): Das Zertifikat des
  Mailservers selbst als Zertifizierungsstelle eintragen und den Namen daraus (z. B. `localhost`)
  als Zertifikatsnamen. Abholen mit
  `openssl s_client -connect 192.0.2.15:25 -starttls smtp </dev/null 2>/dev/null | openssl x509 > mail.pem`
  und den Inhalt von `mail.pem` in das Feld kopieren. Die Zertifizierungsstelle lässt sich nur hier
  in der Anwendung eintragen, nicht in `.env`. Ablaufdatum des Zertifikats im Blick behalten
  (`openssl x509 -in mail.pem -noout -dates`); dauerhaft besser ist ein Zertifikat der eigenen
  Zertifizierungsstelle auf den Namen des Mailservers.
- **Eigene Zertifizierungsstelle:** deren Zertifikat im PEM-Format eintragen. Nur wenn das nicht
  geht und nur im eigenen Netz: **Zertifikat prüfen** ausschalten (weiterhin verschlüsselt, aber
  ohne Prüfung, wer am anderen Ende ist).
- Der Server von VAMIREO.erp muss den Mailserver auf dem gewählten Port erreichen (Firewall).

**Alternativ in `.env`:** Solange in sys → E-Mail-Versand nichts gespeichert ist, gelten die Werte
aus `.env`. Mit dem ersten Speichern in der Anwendung gelten nur noch die dort eingetragenen Werte;
ein Passwort aus `.env` wird dabei übernommen, wenn Sie das Feld leer lassen.

```
LH_MAIL=smtp
LH_SMTP_HOST=mail.example.org
LH_SMTP_PORT=587
LH_SMTP_SECURITY=starttls
LH_SMTP_USER=vamireo-erp@example.org
LH_SMTP_PASSWORD=…
LH_SMTP_TLS_NAME=            # nur bei Zugriff über IP-Adresse
LH_SMTP_TLS_VERIFY=true
LH_MAIL_FROM=VAMIREO.erp <vamireo-erp@example.org>
LH_PUBLIC_URL=https://erp.example.org
```

Danach übernehmen: `scripts/install` (mit Startprüfung, Abschnitt 4). Das Passwort gehört nur in diese Datei,
nicht in einen Chat oder ins Repository.

**Wichtig:** Wird `LH_SECRET_KEY` geändert, lässt sich das in der Anwendung gespeicherte
Mailpasswort nicht mehr lesen. sys → E-Mail-Versand weist darauf hin; geben Sie das Passwort dann
neu ein.

Schlägt die Testmail fehl, nennt die Meldung die Ursache: Zertifikat, Anmeldung, Absenderadresse
(viele Mailserver erlauben nur die Adresse des angemeldeten Postfachs), Port/Verschlüsselung,
Zeitüberschreitung oder Namensauflösung.

**Texte anpassen:** Unter sys → E-Mail-Versand → **Vorlagen** lassen sich Betreff und Text jeder
E-Mail ändern, mit Vorschau. **Standardtext verwenden** stellt den mitgelieferten Text wieder her.

Mit eingerichtetem Versand erhalten **neue Benutzer** ihre Zugangsdaten (Adresse, Benutzername,
Startpasswort, Rollen) automatisch per E-Mail. Damit die Adresse in der E-Mail stimmt, sollte
`LH_PUBLIC_URL` gesetzt sein. Ohne Versand wird das Konto trotzdem angelegt; die Zugangsdaten
übergeben Sie dann persönlich.

Der Hinweis auf neue Versionen geht beim **ersten Start einer neuen Version** einmalig hinaus. Wird
der Versand erst später eingeschaltet, kommt der nächste Hinweis mit dem nächsten Update. Abschalten
lässt er sich unter **sys → System → Einstellungen → Hinweis auf neue Versionen**.

**Warteschlange und Worker:** Den Hinweis auf eine neue Version stellt VAMIREO.erp in die
E-Mail-Warteschlange; der Dienst `worker` verschickt ihn und wiederholt bei vorübergehenden
Störungen. Prüfen, ob er läuft:

```bash
docker compose --env-file .env ps worker
```

Unter **sys → E-Mail-Versand → Versandprotokoll** steht, wann der Worker zuletzt gelaufen ist, an
wen welche Aufträge gingen und welche fehlgeschlagen sind oder zur Prüfung stehen
(Administrationshandbuch, Kapitel A4). Zugangsdaten neuer Konten gehen sofort hinaus, nicht über die
Warteschlange. Auch Bestellungen und Verkaufsbelege gehen sofort hinaus; jeder Versuch wird beim
jeweiligen Beleg protokolliert.

## 13. Anmeldung über das Active Directory einrichten (optional)

Mitglieder einer AD-Gruppe melden sich mit ihrem Windows-Konto an; Rollen und Rechte werden in
VAMIREO.erp vergeben (ADR 0011). VAMIREO.erp liest nur und ändert nichts im AD. Die Verbindung ist
immer verschlüsselt (LDAPS) mit geprüftem Zertifikat – unverschlüsselt ist nicht möglich.

Beispielwerte unten: Domäne `firma.local`, Domänencontroller `AD01`, Zugangsgruppe `VAMIREO-ERP`,
Dienstkonto `vamireo`.

### 13.1 Im Active Directory

1. Gruppe `VAMIREO-ERP` anlegen und die künftigen Benutzer von VAMIREO.erp aufnehmen (Untergruppen
   zählen mit). VAMIREO.doku kann eine eigene Gruppe verwenden.
2. Dienstkonto `vamireo` als **normales Domänenkonto ohne Administrationsrechte** anlegen (oder das
   Lese-Dienstkonto von VAMIREO.doku mitbenutzen). Leserechte im AD hat jedes Domänenkonto bereits.
   Passwortablauf mit der IT abstimmen – läuft es ab, kann sich niemand mehr per AD anmelden (lokale
   Konten gehen weiter).

### 13.2 LDAPS am Domänencontroller (Port 636)

LDAPS braucht ein Zertifikat am Domänencontroller. Prüfen vom Server von VAMIREO.erp aus:

```bash
openssl s_client -connect ad01.firma.local:636 -servername ad01.firma.local </dev/null 2>/dev/null | openssl x509 -noout -subject -enddate
```

Erscheint kein Zertifikat, ist LDAPS nicht eingeschaltet. **Ohne eigene Zertifizierungsstelle**
genügt ein selbst ausgestelltes Zertifikat – Abstimmung mit der IT, Ausführung als Administrator
in PowerShell **auf AD01**:

```powershell
$cert = New-SelfSignedCertificate -DnsName "ad01.firma.local","ad01" -CertStoreLocation Cert:\LocalMachine\My -NotAfter (Get-Date).AddYears(5)
```

```powershell
Export-Certificate -Cert $cert -FilePath C:\ad01.cer
```

```powershell
Import-Certificate -FilePath C:\ad01.cer -CertStoreLocation Cert:\LocalMachine\Root
```

Danach AD01 neu starten (oder den Dienst „Active Directory-Domänendienste“), damit LDAPS das
Zertifikat verwendet. Langfristig ist eine eigene Zertifizierungsstelle (AD CS) die sauberere Lösung;
VAMIREO.erp funktioniert mit beidem. Das Zertifikat läuft nach 5 Jahren ab – rechtzeitig erneuern.
Ist LDAPS für VAMIREO.doku schon eingerichtet, entfällt dieser Schritt.

### 13.3 Zertifikat auf dem Server von VAMIREO.erp ablegen

Die Datei `C:\ad01.cer` (nur der **öffentliche** Teil) auf den Server von VAMIREO.erp kopieren und
umwandeln:

```bash
cd /docker/vamireo-erp && openssl x509 -inform der -in ad01.cer -out certs/ad01.pem
```

`certs/` ist der Ordner **im Installationsverzeichnis** (hier `/docker/vamireo-erp/certs/`). Er wird
nur lesbar in den Container eingebunden (`/etc/vamireo/certs/`) und ist von Git ausgenommen. In
`LH_LDAP_CA_FILE` steht der Pfad **im Container**, nicht der auf dem Server. Bei einer eigenen
Zertifizierungsstelle stattdessen deren Stammzertifikat ablegen. Was der Container sieht:

```bash
docker compose --env-file .env exec api ls -l /etc/vamireo/certs/
```

Meldet der Verbindungstest „Die Zertifikatsdatei … wurde nicht gefunden oder ist nicht lesbar“,
liegt die Datei meist am falschen Ort oder der Name in `LH_LDAP_CA_FILE` weicht ab (Groß- und
Kleinschreibung, Endung). Rechte `644` genügen.

### 13.4 Netz

- Firewall: VM von VAMIREO.erp → AD01, **TCP 636**.
- Der Name `ad01.firma.local` muss im Container auflösbar sein:

```bash
docker compose --env-file .env exec api python -c "import socket; print(socket.gethostbyname('ad01.firma.local'))"
```

  Klappt das nicht, in `LH_LDAP_HOST` die IP-Adresse und in `LH_LDAP_TLS_NAME` den Namen aus dem
  Zertifikat eintragen.

### 13.5 Konfiguration in `.env`

```bash
LH_LDAP=ad
LH_LDAP_HOST=ad01.firma.local
LH_LDAP_PORT=636
LH_LDAP_SECURITY=ldaps
LH_LDAP_CA_FILE=/etc/vamireo/certs/ad01.pem
LH_LDAP_BIND_USER=vamireo@firma.local
LH_LDAP_BIND_PASSWORD=<Passwort des Dienstkontos – nur hier>
LH_LDAP_BASE_DN=DC=firma,DC=local
LH_LDAP_GROUP=VAMIREO-ERP
```

`LH_LDAP_BASE_DN` ist ein **DN** (`DC=firma,DC=local`), nicht der Domänenname (`firma.local`); ohne
Anführungszeichen und ohne Leerzeichen nach den Kommas. `LH_LDAP_GROUP` ist der Name der Gruppe
(`VAMIREO-ERP`) oder ihr vollständiger DN (`CN=VAMIREO-ERP,OU=Gruppen,DC=firma,DC=local`). Die
Startprüfung lehnt eine falsche Form mit einer Meldung ab.

Übernehmen (mit Startprüfung, Abschnitt 4):

```bash
scripts/install
```

### 13.6 In VAMIREO.erp

1. Einmalig die Rolle **Verzeichnisadministration** vergeben (nur auf dem Server möglich, AUTH-006;
   nur an ein lokales Konto ohne fachliche Rollen):

```bash
docker compose --env-file .env exec api python -m app.cli grant-directory-admin vorname.nachname
```

2. *sys → Anbindungen → Verzeichnisdienst (LDAP)* → **Verbindung testen**. Die Meldung
   nennt die Ursache, falls etwas fehlt (Zertifikat, Erreichbarkeit, Dienstkonto, Gruppe).
3. Dort Mitglieder auswählen und **übernehmen** – mit Rollen oder „wie Benutzer X“. Ist der
   E-Mail-Versand eingerichtet (Abschnitt 12), erhalten sie eine Begrüßung mit Adresse,
   Anmeldename, Rollen und Lagern (ohne Passwort).
4. Bestehende lokale Konten derselben Personen unter *Benutzer → Bearbeiten → Auf AD umstellen*;
   Rollen, Lagerzuordnung und Verlauf bleiben erhalten.
5. Das lokale Administrationskonto **behalten** – es ist der Notfallzugang, wenn das AD nicht
   erreichbar ist.

Wer sich zum ersten Mal per AD anmeldet und noch nicht übernommen wurde, bekommt ein Konto **ohne
Rollen** und sieht einen Hinweis, sich an die Administration zu wenden. Wird jemand aus der Gruppe
entfernt oder im AD deaktiviert, endet die Sitzung spätestens nach 15 Minuten; nach **30 Tagen**
außerhalb der Gruppe wird das Konto auch in VAMIREO.erp gesperrt (`LH_LDAP_INACTIVE_DAYS`). Der
Abgleich läuft alle 6 Stunden (`LH_LDAP_SYNC_HOURS`) und lässt sich auf der Seite
„Verzeichnisdienst (LDAP)“ von Hand starten. Ein gesperrtes Konto entsperrt die
Systemadministration unter „Benutzer“.

Das Dienstkonto ist ein normales Domänenkonto ohne weitere Rechte; sein Passwort läuft nicht ab.

## 14. Domain wechseln

Die Domain steht nur in `LH_PUBLIC_URL` (HL-505); Code und Images enthalten keine feste Adresse.
Bei einem Wechsel:

1. DNS: neuen **A-Record** anlegen (kein CNAME).
2. nginx: `server_name` und Zertifikat für die neue Domain.
3. `.env`: `LH_PUBLIC_URL=https://NEUE-DOMAIN`, dann `scripts/install` (startet mit der neuen Adresse neu).
4. Windows-Anmeldung (falls eingerichtet): neuer SPN `HTTP/NEUE-DOMAIN`, neue Keytab und
   `LH_KERBEROS_SERVICE_PRINCIPAL` anpassen, Browser-Freigabe ändern (Abschnitt 15).
5. In den anderen VAMIREO-Anwendungen den Link auf VAMIREO.erp unter sys → System → Einstellungen
   anpassen.
6. Benutzer: Die App ist an die Adresse gebunden; sie unter der neuen Adresse neu installieren
   (Benutzerhandbuch, Kapitel 5). Daten liegen nur auf dem Server, auf den Geräten geht nichts
   verloren.

## 15. Windows-Anmeldung über Kerberos einrichten (optional, Terminalserver)

Auf dem Terminalserver und auf Rechnern der Domäne meldet VAMIREO.erp die Person mit ihrer
Windows-Anmeldung an, ohne erneute Passworteingabe (HL-403, ADR 0020). Geprüft wird nur Kerberos
mit AES; NTLM wird abgewiesen. Auf Smartphones, Tablets und Geräten außerhalb der Domäne bleibt die
Anmeldung mit Benutzername und Passwort.

**Voraussetzungen:**

- Die Anmeldung über das Active Directory ist eingerichtet (Abschnitt 13). Die Windows-Anmeldung
  ersetzt nur die Passworteingabe; Konto, Zugangsgruppe und Rollen kommen weiter aus Abschnitt 13.
- Ein Konto mit der Rolle **Verzeichnisadministration** (Abschnitt 13.6). Nur dieses Konto sieht in
  Sys den Bereich **Windows-Anmeldung**; die Systemadministration allein reicht nicht.

**Werte in diesem Abschnitt.** Die Befehle unten enthalten Platzhalter in spitzen Klammern. Jeden
Platzhalter durch den eigenen Wert ersetzen, die Klammern entfallen. Nie wörtlich übernehmen: Eine
Keytab mit einem Platzhalter im Namen ist unbrauchbar und muss neu erzeugt werden.

| Platzhalter | Bedeutung | So findet man ihn | Beispiel |
|---|---|---|---|
| `<ADRESSE>` | Adresse von VAMIREO.erp, wie `DOMAIN` in Abschnitt 1 | `LH_PUBLIC_URL` in `.env`, ohne `https://` | `erp.vamireo.meine-lebenshilfe.cloud` |
| `<BEREICH>` | Kerberos-Bereich = DNS-Name der Domäne in **Großbuchstaben** | auf einem Domänen-PC `echo %USERDNSDOMAIN%` | `FIRMA.LOCAL` |
| `<DIENSTKONTO>` | eigenes Dienstkonto für VAMIREO.erp | wird in 15.2 angelegt | `vamireo-erp-http` |
| `<DC>` | ein Domänencontroller | `nltest /dsgetdc:<BEREICH>` | `ad01.firma.local` |

### 15.1 DNS

`<ADRESSE>` als **A-Record** eintragen, **kein CNAME**: Browser bilden den Dienstnamen aus dem
aufgelösten Namen. Bei einem CNAME fragt der Browser ein Ticket für den falschen Namen an.
Prüfen auf dem Terminalserver – es darf keine Zeile „Aliases“ erscheinen:

```powershell
nslookup <ADRESSE>
```

### 15.2 Im Active Directory (IT, als Domänen-Administration)

1. Das Dienstkonto `<DIENSTKONTO>` als **normales Domänenkonto ohne weitere Rechte** anlegen. In den
   Kontoeigenschaften „Kennwort läuft nie ab“ und „Dieses Konto unterstützt
   Kerberos-AES-256-Bit-Verschlüsselung“ ankreuzen. **Nicht das Dienstkonto von VAMIREO.doku
   verwenden:** `ktpass` (Schritt 3) setzt ein neues Passwort für das Konto und macht damit die
   Keytab von VAMIREO.doku ungültig.
2. Den Dienstprinzipal (SPN) eintragen, in PowerShell. Am Ende muss „Aktualisiertes Objekt“ stehen:

```powershell
setspn -S HTTP/<ADRESSE> <DIENSTKONTO>
```

3. Die Keytab **nur mit AES** erzeugen. `ktpass` setzt dabei ein neues Passwort für das
   Dienstkonto (Eingabe bei `/pass *`) und erhöht die Schlüsselversion:

```powershell
ktpass /out C:\vamireo-erp.keytab /princ HTTP/<ADRESSE>@<BEREICH> /mapuser <DIENSTKONTO> /crypto AES256-SHA1 /ptype KRB5_NT_PRINCIPAL /pass *
```

`ktpass` **nur einmal** ausführen. Jeder weitere Lauf macht die vorher erzeugte Keytab ungültig; dann
gilt nur die zuletzt erzeugte Datei. Die aktuelle Schlüsselversion zeigt:

```powershell
Get-ADUser <DIENSTKONTO> -Properties msDS-KeyVersionNumber,userPrincipalName | Format-List
```

Die Keytab ist ein **Geheimnis** wie ein Passwort: Wer sie hat, kann sich als VAMIREO.erp
ausgeben. Sie gehört nie ins Git, nicht in die Datenbank und nicht in E-Mails. Nach dem Kopieren auf
den Server die Datei auf dem Windows-Rechner löschen.

### 15.3 Keytab auf dem Server ablegen

Die Keytab wird **nicht in der Anwendung hochgeladen**; sie liegt nur auf dem Server. Die Datei nach
`secrets/kerberos.keytab` im Verzeichnis von VAMIREO.erp kopieren (ersetzt die leere Datei, die
`scripts/install` angelegt hat):

```bash
cd /docker/vamireo-erp && install -m 644 /root/vamireo-erp.keytab secrets/kerberos.keytab && rm /root/vamireo-erp.keytab
```

Das Verzeichnis `secrets/` ist nur für `root` zugänglich (0700); die Datei selbst ist lesbar, damit
der Benutzer im Container sie über das Docker-Secret lesen kann. Im Container liegt sie nur lesbar
unter `/run/secrets/kerberos.keytab`. Einen anderen Ort auf dem Server nennt bei Bedarf
`ERP_KERBEROS_KEYTAB`. Die Keytab von VAMIREO.doku liegt in deren eigenem Verzeichnis und wird hier
nicht verwendet.

In `.env` den Dienstprinzipal eintragen:

```bash
LH_KERBEROS_SERVICE_PRINCIPAL=HTTP/<ADRESSE>@<BEREICH>
```

Dann API und Worker **neu erzeugen**:

```bash
docker compose --env-file .env up -d --force-recreate api worker
```

> **Wichtig:** Das gilt nach **jedem** Tausch der Keytab und nach jeder Änderung an
> `LH_KERBEROS_SERVICE_PRINCIPAL`. Ein Neustart oder `scripts/install` allein genügt nicht: Der
> laufende Container behält sonst die alte Keytab und die alten Werte.

Kontrolle, welchen Prinzipal die API erwartet:

```bash
docker compose --env-file .env exec api printenv LH_KERBEROS_SERVICE_PRINCIPAL
```

### 15.4 nginx

Der nginx der Einrichtung reicht die Köpfe `Authorization` und `WWW-Authenticate` ohne weitere
Einstellung durch (Beispiel in Abschnitt 6). Sie dürfen nicht entfernt oder überschrieben werden,
z. B. durch eine vorgeschaltete Basic-Anmeldung.

### 15.5 In VAMIREO.erp

Mit dem Konto der **Verzeichnisadministration** (Abschnitt 13.6): *sys → Anbindungen →
Verzeichnisdienst (LDAP)* → Bereich **Windows-Anmeldung** (Administrationshandbuch, Kapitel A3).

1. **Kerberos-Bereich** `<BEREICH>` eintragen, **Windows-Anmeldung einschalten**, **Speichern**.
2. Unter der Schaltfläche „Speichern“ steht die Überschrift **Keytab** mit einer Tabelle: Prinzipal
   `HTTP/<ADRESSE>@<BEREICH>`, Schlüsselversion (muss `msDS-KeyVersionNumber` aus 15.2 entsprechen)
   und Verschlüsselung `aes256-cts-hmac-sha1-96`. Das ist **nur eine Anzeige**; Schlüssel werden nie
   angezeigt. Steht dort „Keine Keytab hinterlegt“, fehlt die Datei oder der Container wurde nicht
   neu erzeugt (15.3).
3. Der **Zustand** muss „eingeschaltet und nutzbar“ lauten. Sonst nennt der gelbe Kasten
   „Hinweise zur Einrichtung“, was fehlt.
4. **Automatisch anmelden** ist voreingestellt: Die Anmeldeseite versucht die Windows-Anmeldung
   beim Öffnen. Ausgeschaltet bleibt nur die Schaltfläche „Mit Windows-Anmeldung anmelden“. Für die
   erste Erprobung empfiehlt sich „aus“: Dann zählt nur der Klick als Versuch (15.8).

### 15.6 Browser auf Terminalserver und Domänen-PCs

Browser senden das Ticket nur an freigegebene Adressen. Die Freigabe verteilt die IT per
Gruppenrichtlinie für den Terminalserver und die Domänen-PCs (Administrationshandbuch, Kapitel B5).
Ist VAMIREO.doku schon freigegeben, `<ADRESSE>` in denselben Listen **ergänzen**, nicht ersetzen:

| Browser | Richtlinie (Computerkonfiguration → Administrative Vorlagen …) | Wert |
|---|---|---|
| Microsoft Edge | … → Microsoft Edge → HTTP-Authentifizierung → „Liste zulässiger Authentifizierungsserver“ (`AuthServerAllowlist`) | `<ADRESSE>` |
| Google Chrome | … → Google Chrome → HTTP-Authentifizierung → „Positivliste für Authentifizierungsserver“ (`AuthServerAllowlist`) | `<ADRESSE>` |
| alle | … → Windows-Komponenten → Internet Explorer → Internetsystemsteuerung → Sicherheitsseite → „Liste der Site zu Zonenzuweisungen“ | `https://<ADRESSE>` mit Wert `1` (Lokales Intranet) |
| Firefox | Richtlinie `Authentication` → `SPNEGO`, oder `network.negotiate-auth.trusted-uris` | `https://<ADRESSE>` |

Die administrativen Vorlagen für Edge und Chrome stellt Microsoft bzw. Google bereit. Danach auf
dem Terminalserver `gpupdate /force` ausführen und sich ab- und wieder anmelden.

### 15.7 Prüfen

**Auf dem Server (Selbsttest).** VAMIREO.erp holt sich mit der Keytab selbst ein Ticket vom
Domänencontroller und prüft es wie ein Ticket aus dem Browser:

```bash
docker compose --env-file .env exec api python -m app.cli kerberos-test
```

Als Domänencontroller nimmt der Test `LH_LDAP_HOST`, sonst die DNS-Einträge der Domäne; mit
`--kdc <DC>` lässt er sich angeben. Ausgegeben werden nur Prinzipal, Schlüsselversion,
Verschlüsselung und Fehlermeldungen, nie Schlüssel. „Ergebnis: in Ordnung“ heißt: Keytab, Dienstkonto
und Uhrzeit passen. Bei einem Fehler nennt der Test die Ursache (Tabelle in 15.8).

**Am Terminalserver** mit einem Konto aus der Zugangsgruppe (nicht als Administrator)
`https://<ADRESSE>` öffnen: Die Anmeldung geschieht ohne Eingabe. Danach zeigt

```powershell
klist
```

ein Ticket für `HTTP/<ADRESSE>` mit „AES-256-CTS-HMAC-SHA1-96“. Jede Anmeldung steht im
Audit-Protokoll (*sys → System → Audit-Protokoll*) als „auth.login“ mit der Anmeldeart `kerberos`.
Dasselbe auf einem Domänen-PC wiederholen.

### 15.8 Fehlersuche

| Meldung oder Zustand | Ursache und Abhilfe |
|---|---|
| Kein Bereich „Windows-Anmeldung“ in Sys | Dem Konto fehlt die Rolle Verzeichnisadministration (13.6); danach ab- und wieder anmelden. |
| „Keine Keytab hinterlegt“ | Datei fehlt in `secrets/` oder Container nicht neu erzeugt (15.3). |
| Anmeldeseite ohne Schaltfläche „Mit Windows-Anmeldung anmelden“ | Nicht eingeschaltet oder nicht nutzbar: Hinweise in Sys lesen (15.5). |
| „Dieser Rechner hat keine Windows-Anmeldung mitgeschickt“ | Browser-Freigabe fehlt (15.6), Rechner nicht in der Domäne oder Adresse ist ein CNAME (15.1). |
| „Zu viele Fehlversuche“ | Anmeldebremse, siehe unten. |
| Hinweis „nur RC4- oder DES-Schlüssel“ | Keytab mit `/crypto AES256-SHA1` neu erzeugen (15.2). |
| Windows-Anmeldung von VAMIREO.doku geht seit der Einrichtung nicht mehr | Für VAMIREO.erp wurde das Dienstkonto von VAMIREO.doku verwendet (15.2). Eigenes Dienstkonto anlegen und für VAMIREO.doku eine neue Keytab erzeugen. |

Bei „Die Windows-Anmeldung hat nicht geklappt“ steht im Audit-Protokoll unter `auth.login_failed`
der Grund (`reason`) und bei `invalid_ticket` zusätzlich die Ursache (`cause`):

| `reason` / `cause` | Bedeutung und Abhilfe |
|---|---|
| `invalid_ticket` / `no_matching_key` | Kein passender Schlüssel: Prinzipal oder Schlüsselversion der Keytab stimmen nicht. `LH_KERBEROS_SERVICE_PRINCIPAL`, SPN und Keytab vergleichen; ist `ktpass` danach noch einmal gelaufen, die zuletzt erzeugte Keytab ablegen (15.3). |
| `invalid_ticket` / `wrong_kvno` | Schlüsselversion passt nicht zum Dienstkonto im AD – wie oben. |
| `invalid_ticket` / `wrong_enctype` | Das Ticket ist nicht mit AES verschlüsselt: Haken „AES-256“ am Dienstkonto setzen (15.2), dann `klist purge` am Terminalserver. |
| `invalid_ticket` / `wrong_key` | Schlüssel der Keytab passt nicht zum Dienstkonto – Keytab neu erzeugen. |
| `invalid_ticket` / `clock_skew` | Uhrzeit des Servers weicht mehr als 5 Minuten ab (Zeitzonen spielen keine Rolle). |
| `invalid_ticket` / `other` | Selbsttest ausführen (15.7). |
| `foreign_realm` | Falscher Kerberos-Bereich in Sys (15.5). |
| `not_in_group` | Person ist nicht in der Zugangsgruppe von VAMIREO.erp (13.1). |
| `ntlm_not_allowed` | SPN fehlt oder ist doppelt (`setspn -X`); der Browser ist auf NTLM ausgewichen. |

Ein veraltetes Ticket am Terminalserver löscht `klist purge`; danach den Browser neu öffnen.

Wer weiter suchen muss, kann die Keytab auch ohne VAMIREO.erp gegen das AD prüfen (Paket
`krb5-user` auf dem Server, danach wieder entfernen). „Authenticated to Kerberos v5“ heißt, die
Keytab passt:

```bash
printf '[libdefaults]\n default_realm = <BEREICH>\n[realms]\n <BEREICH> = {\n  kdc = <DC>\n }\n' > /root/krb5-test.conf
```

```bash
KRB5_CONFIG=/root/krb5-test.conf kinit -V -k -t secrets/kerberos.keytab HTTP/<ADRESSE>@<BEREICH> && kdestroy
```

**Anmeldebremse.** Fehlgeschlagene Windows-Anmeldungen zählen **je Person**: Nach 5 Fehlversuchen
in 15 Minuten ist die Windows-Anmeldung für diese Person 15 Minuten gesperrt, die übrigen Personen am
selben Terminalserver können sich weiter anmelden. Fehlversuche, bei denen die Person nicht
feststeht (z. B. ein Ticket, das die Keytab nicht lesen kann), zählen je Adresse mit einer höheren
Grenze von 100. Ein Neustart der API (`docker compose --env-file .env restart api`) hebt alle
Sperren sofort auf. Die Anmeldung mit Benutzername und Passwort ist davon nicht betroffen.

Das lokale Administrationskonto mit Zwei-Faktor-Anmeldung bleibt immer nutzbar; über die
Windows-Anmeldung angemeldete Konten erhalten keine Sys-Rechte.

## 16. Inbetriebnahme mit leerer Datenbank

VAMIREO.erp löst den Bereich ERP im bisherigen VAMIREO-Gesamtsystem ab. Es startet **neu und leer**:
Aus VAMIREO werden keine Daten übernommen – weder Konten noch Stammdaten, Bestände oder Belege. Es
gibt dafür kein Skript.

Die Abnahme läuft vorher auf derselben Installation mit **Demodaten**. Weil Buchungen und
ausgegebene Belege in VAMIREO.erp nicht gelöscht werden können (nur storniert, Rechnungsnummern
sind lückenlos), dürfen keine Probedaten in den Echtbetrieb mitgehen. Dafür gibt es zwei Wege
(Schritt 2): **ERP-Daten entfernen** mit `scripts/fachdaten-entfernen` – die Einstellungen und
eigenen Konten bleiben (seit 0.3.1, Nr. 83) – oder eine **leere Neuinstallation**, bei der auch die
Einstellungen neu eingetragen werden. Ablauf als Checkliste:

- [ ] **1. Installieren und mit Demodaten abnehmen:** VAMIREO.erp nach den Abschnitten 1–4 und 6
      installieren (bei Parallelbetrieb Abschnitt 11 beachten), erstes Konto nach Abschnitt 5.
      Demodaten laden – nur synthetische Daten, im Betrieb sonst gesperrt:

  ```bash
  cd /docker/vamireo-erp
  docker compose --env-file .env exec -e LH_ENVIRONMENT=development api python -m app.cli seed-demo
  ```

  Das legt die Demokonten `demo.admin` (Systemadministration), `erik.erp` (ERP-Administration),
  `leo.leitung` (Lagerleitung), `lisa.lager` (Lager), `sven.verkauf` (Auftragsbearbeitung) und
  `rita.revision` (ERP-Revision) mit einem gemeinsamen, bekannten Passwort an, dazu drei
  Fachbereiche. Mit diesen Konten werden Einrichtung, Testbuchungen und Belege erprobt, auch die
  Anbindungen (Mailserver, AD, Windows-Anmeldung) und eine Wiederherstellung (Abschnitt 9).
- [ ] **2a. ERP-Daten entfernen (empfohlen):** Nach der Abnahme alle Probedaten löschen, die
      Einrichtung behalten:

  ```bash
  cd /docker/vamireo-erp
  scripts/fachdaten-entfernen
  ```

  Das Skript zeigt zuerst an, wie viele Datensätze entfernt würden, verlangt die Eingabe
  `LÖSCHEN`, legt eine Sicherung an und löscht dann in einem Schritt:
  - **Entfernt:** Artikel mit Preisen und Stücklisten, Kunden und Lieferanten, Standorte, Lager,
    Lagerplätze und Lagerzuordnungen, Bestände und Buchungen, Bestellungen und Wareneingänge mit
    Lieferpapieren, Angebote, Aufträge, Lieferscheine, Retouren, Rechnungen mit Begleitpapieren und
    E-Rechnungen, Chargen, Fertigungsaufträge, Inventuren, Formulare für Belege und die Firmendaten für Belege
    (Anschrift, Bank, Lieferadresse). Die Nummernkreise beginnen wieder bei 1. Dazu die
    Demokonten aus Schritt 1.
  - **Bleibt:** `.env`, `secrets/`, `certs/`, `backups/`; alle Einstellungen in sys (Mailserver,
    Windows-Anmeldung, Organisation und Logo, Links), die eigenen Konten mit Rollen und
    Zwei-Faktor, die Rechte, die Fachbereiche, die ERP-Kataloge (Einheiten, Steuersätze,
    Zahlungsbedingungen, Textbausteine, Buchungsgründe, Chargentypen, Preisgruppen,
    Arbeitsgruppen, Artikelgruppen, Maschinen) und das Audit-Protokoll mit dem Eintrag
    `fachdaten.removed` (nur Anzahlen, keine Namen).
  - Sind gerade Anfragen auf denselben Tabellen offen, bricht der Befehl nach höchstens 60 Sekunden
    ohne Änderung ab; dann später wiederholen.
  - Hat ein Demokonto noch Verweise außerhalb der ERP-Daten, wird es gesperrt statt gelöscht
    (ohne Passwort, Rollen und Zwei-Faktor); die Ausgabe nennt es.

  Danach die Fachbereiche aus den Demodaten (Werkstatt, Rösterei, Verpackung) unter
  Einstellungen → Fachbereiche umbenennen oder deaktivieren, falls sie so nicht gebraucht werden,
  und weiter mit Schritt 5 – die Schritte 2b bis 4 entfallen.
- [ ] **2b. Oder leer neu installieren:** Datenbank und Dateien der Probeinstallation löschen und
      neu starten:

  ```bash
  cd /docker/vamireo-erp
  scripts/uninstall --alles --ja
  scripts/install --url https://DOMAIN
  ```

  `--alles` löscht Datenbank und Dateiablage samt Demokonten, Testbuchungen und Probebelegen.
  `.env`, `secrets/` (Passphrase und `kerberos.keytab`), `certs/` und `backups/` bleiben erhalten;
  die Keytab und das AD-Zertifikat müssen also nicht neu erzeugt werden. Sicherungen aus der
  Probezeit enthalten Demodaten und werden **nicht** zurückgespielt.
- [ ] **3. Erstes Konto** (nur nach 2b) nach Abschnitt 5 (`scripts/create-admin vorname.nachname --name "…"`),
      anmelden, eigenes Passwort und Zwei-Faktor-Anmeldung einrichten.
- [ ] **4. Einstellungen neu eintragen** (nur nach 2b; sie lagen in der gelöschten Datenbank), Abschnitt 7:
      Organisation und Logo, Impressum und Datenschutz; Mailserver mit Zertifikatsname bzw.
      Zertifizierungsstelle (Abschnitt 12); AD-Konten übernehmen (Abschnitt 13); Rolle
      Verzeichnisadministration auf dem Server vergeben
      (`docker compose --env-file .env exec api python -m app.cli grant-directory-admin <konto>`,
      Abschnitt 13.6) und damit die Windows-Anmeldung wieder einschalten: Kerberos-Bereich
      eintragen, einschalten, Zustand „eingeschaltet und nutzbar“ prüfen (Abschnitt 15.5);
      Links zu anderen VAMIREO-Anwendungen; Rechte und Konten mit Lagerzuordnung.
- [ ] **5. ERP-Stammdaten anlegen** (Abschnitt 7, Schritte 6–9): Fachbereiche, Standorte und Lager,
      Lagerzuordnung, Kataloge prüfen, Firmendaten und Formulare für Belege (Probedruck), Artikel, Preise,
      Kunden und Lieferanten. Die **Anfangsbestände** am besten je Lager als **Erstinventur**
      zählen und buchen (Benutzerhandbuch Kapitel 10, ab 0.4.0): Sie geht nur bei leeren Lagern,
      bucht das Gezählte als Anfangsbestand und hinterlässt einen Inventurbericht. Belege zum
      Ausprobieren ab jetzt **nicht** mehr ausgeben – sie bekommen endgültige Nummern. Für den
      Fibu-Export (ab 0.5.0): Debitorenkonten der Kunden, Gegenkonten in den Verkaufspreisen und die
      DATEV-Einstellungen prüfen (Benutzerhandbuch Kapitel 18); E-Mail-Texte und
      DATEV-Einstellungen bleiben beim Entfernen der Probedaten erhalten.
- [ ] **6. Erste Sicherung:** `scripts/backup`; Ablage außerhalb der VM prüfen (Abschnitt 9).
- [ ] **7. Anwender:** App unter der neuen Adresse installieren und anmelden
      (Benutzerhandbuch, Kapitel 5).
- [ ] **8. Bisheriges VAMIREO löschen:** Zuletzt löscht der Betrieb die alte VAMIREO-Instanz. Das
      ist **ein Schritt des Betriebs**, kein Skript von VAMIREO.erp, und VAMIREO.erp hängt nicht
      davon ab. Was daraus noch aufzubewahren ist, entscheidet die Einrichtung. Vorher eine eigene
      Sicherung der alten Instanz anlegen und aufbewahren, dann im Verzeichnis der alten Instanz
      Container und Volumes entfernen (dort liegen Compose-Datei und `.env` unter `infra/`):

  ```bash
  cd /docker/vamireo
  docker compose -f infra/compose.yaml --env-file infra/.env down -v
  ```

  Vorher mit `docker compose ls` prüfen, welches Projekt in welchem Verzeichnis liegt: Entfernt wird
  nur das Projekt `vamireo` – nie `vamireo-doku` oder `vamireo-erp`.

## 17. Fehlersuche (Übersicht)

| Meldung oder Zustand | Ursache und Abhilfe |
|---|---|
| Start bricht ab mit „Pool overlaps with other one on this address space“ | Netze kollidieren mit einer anderen Anwendung: freie Netze in `.env` eintragen (Abschnitt 3). |
| `scripts/install` meldet einen Fehler der Startprüfung | Wert in `.env` falsch; die Meldung nennt Variable und erlaubte Werte (Abschnitt 4). |
| „Die Datenbank lehnt das Passwort aus .env ab“ | `.env` wurde neu erzeugt; früheres `POSTGRES_PASSWORD` eintragen (Abschnitt 4). |
| nginx meldet **502 Bad Gateway** | VAMIREO.erp läuft nicht oder ist nur an `127.0.0.1` gebunden, der nginx aber auf einem anderen Rechner (Abschnitt 6.1). |
| Im Audit-Protokoll steht die Adresse des nginx statt des Arbeitsplatzes | `UPSTREAM_PROXIES` stimmt nicht (Abschnitte 3 und 6.1). |
| Sicherheits-Header kommen doppelt | Der nginx der Einrichtung setzt sie zusätzlich; dort entfernen, nur HSTS bleibt (Abschnitt 6). |
| Kamera-Scan startet nicht | Aufruf nicht über `https://`, Kamera im Browser nicht erlaubt oder `Permissions-Policy` vom nginx mit `camera=()` überschrieben (Abschnitt 6). |
| Uploads werden mit „Virenprüfung nicht erreichbar“ abgelehnt | `clamav` lädt noch Signaturen oder ist nicht gesund: `docker compose --env-file .env ps clamav`. |
| Größere Uploads scheitern mit „413 Request Entity Too Large“ | `client_max_body_size` fehlt im nginx der Einrichtung (Standard dort 1 MB, Abschnitt 6). |
| Testmail schlägt fehl | Die Meldung nennt die Ursache (Abschnitt 12). |
| Rechnung mit Begleitpapieren kommt nicht an, kleine Mails schon | Der Mailserver lehnt die Größe ab: Grenze des Mailservers erhöhen oder `LH_INVOICE_MAIL_MAX_BYTES` senken (Abschnitt 12, Administrationshandbuch B11). |
| Hinweis auf neue Versionen kommt nicht an | Versand aus, Empfänger ohne Adresse oder Worker läuft nicht: sys → E-Mail-Versand → Versandprotokoll (Abschnitt 12). |
| Startprüfung: „LH_KERBEROS_SERVICE_PRINCIPAL hat nicht die Form HTTP/<Hostname>@<BEREICH>“ | In `.env` nur den Wert eintragen, z. B. `LH_KERBEROS_SERVICE_PRINCIPAL=HTTP/erp.example.org@FIRMA.LOCAL` – ohne doppelten Variablennamen und ohne Anführungszeichen; danach `--force-recreate api worker` (Abschnitt 15). |
| Unter sys → Verzeichnisdienst fehlt der Bereich „Windows-Anmeldung“ | Das angemeldete Konto hat die Rolle Verzeichnisadministration nicht: `docker compose --env-file .env exec api python -m app.cli grant-directory-admin <Konto>`, dann ab- und wieder anmelden. |
| Startprüfung: „LH_LDAP_BASE_DN ist kein gültiger LDAP-Name (DN)“ oder Verzeichnisdienst: „Die Suche im Verzeichnis ist fehlgeschlagen“ | Basis-DN als `DC=firma,DC=local` eintragen, nicht als Domänenname; Gruppe als Name oder vollständiger DN (Abschnitt 13.5). |
| AD-Verbindungstest: Zertifikatsdatei nicht gefunden | Datei liegt nicht in `certs/` des Installationsverzeichnisses oder Name weicht ab (Abschnitt 13.3). |
| Windows-Anmeldung klappt nicht | Tabellen in Abschnitt 15.8 und Selbsttest `kerberos-test` (15.7). |

Logs ohne Inhalte zeigen `docker compose --env-file .env logs api` bzw. `worker`, `proxy`, `db`
und `clamav`.

## Checkliste vor echten Daten

Echte Daten (Kunden, Lieferanten, Preise, Bestände, Belege) erst erfassen, wenn alle Punkte
erledigt sind:

- [ ] Abnahme mit Demodaten vollständig (Abschnitt 16, Schritt 1)
- [ ] **Leer neu installiert** nach der Abnahme (Abschnitt 16, Schritt 2) – keine Demokonten,
      Testbuchungen oder Probebelege mehr in der Datenbank
- [ ] Sicherung mit Verschlüsselung (`scripts/backup`) und **Ablage außerhalb der VM** eingerichtet;
      **Wiederherstellung auf dem Server real getestet** (TECH-004)
- [ ] Zwei-Faktor-Anmeldung für alle Konten der Systemadministration eingerichtet (Pflicht, HL-401)
- [ ] Rechte unter sys → Benutzer und Rechte → Rollen und Rechte und die Lagerzuordnung geprüft
      ([`ROLLEN_RECHTE.md`](ROLLEN_RECHTE.md))
- [ ] Firmendaten für Belege (Bank, USt-IdNr., Steuernummer, Register) und Formulare per Probedruck
      geprüft
