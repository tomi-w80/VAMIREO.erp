# ADR 0016 – Verschlüsselung von Sicherungen und Übergabedatei

> In VAMIREO.erp übernommen aus VAMIREO.doku 0.5.5 (Commit `b204eea`); Nummer beibehalten. Aussagen über VAMIREO.doku gelten sinngemäß für VAMIREO.erp, soweit ADR 0021 nichts anderes sagt.

- **Status:** Angenommen (mit VAMIREO.doku 0.2.0)
- **Datum:** 2026-12-12
- **Bezug:**
  - `docs/ANFORDERUNG_HERAUSLOESUNG.md`: HL-302, HL-305, HL-308, HL-507
  - `TECHNISCHE_ANFORDERUNGEN_VAMIREO.md` in `tomi-w80/VAMIREO.sys` (Fassung 1.3): TA-B03, TA-B05, TA-B06
  - Pflichtenheft TECH-004, TECH-006, SEC-003

## Kontext

TA-B06 verlangt verschlüsselte Sicherungen und eine getestete Wiederherstellung mit gemessener
Dauer. HL-302 verlangt, die Übergabedatei für die Übernahme aus VAMIREO „verschlüsselt wie die
Sicherungen“ zu erstellen. Beides enthält personenbezogene Daten der Klientenakte, auch wenn bis
zur Umstellung nur Testdaten vorhanden sind.

Anforderungen an das Verfahren:
- läuft auf dem Server ohne zusätzlichen Dienst und ohne Verbindung nach außen (TECH-006),
- ein verbreitetes, geprüftes Werkzeug, das auch ohne VAMIREO.doku entschlüsseln kann
  (Notfall, Prüfung durch Dritte),
- kein Schlüssel im Repository (TECH-003), kein Schlüssel in der Sicherung selbst,
- einfach genug, dass der Betrieb einer kleinen Einrichtung es beherrscht.

Geprüfte Möglichkeiten:
1. **GnuPG, symmetrisch** (`gpg --symmetric`, AES-256) mit einer Passphrase-Datei.
2. **age** mit Schlüsselpaar: schlank, aber auf Debian/Ubuntu-Servern nicht immer vorhanden und
   bei Betreibern weniger bekannt.
3. **restic/borg**: Deduplizierung und Aufbewahrungsregeln, aber ein eigenes Repository-Format und
   mehr Betriebswissen; für eine Datenbank von wenigen Gigabyte nicht nötig.
4. **openssl enc**: ohne Integritätsschutz und ohne sauberes Schlüsselableitungsverfahren im
   Standardaufruf.

## Entscheidung

**GnuPG mit symmetrischer Verschlüsselung (AES-256) und einer Passphrase-Datei.**

- Aufruf: `gpg --symmetric --cipher-algo AES256 --s2k-digest-algo SHA512 --s2k-mode 3
  --s2k-count 65011712 --compress-algo none` mit `--passphrase-file`. GnuPG schützt die Daten
  zusätzlich mit einer Integritätsprüfung (MDC/AEAD); eine veränderte Datei lässt sich nicht
  entschlüsseln.
- Jede Ausführung nutzt ein eigenes, temporäres GnuPG-Verzeichnis; auf dem Server bleibt kein
  Schlüsselbund zurück.
- **Passphrase:** `scripts/install` erzeugt sie zufällig (48 Byte aus `openssl rand`) in
  `secrets/backup-passphrase` (Ordner 700, Datei 600). Sie ist **nicht** Teil der Sicherung und
  muss getrennt aufbewahrt werden (z. B. Passwort-Tresor der Einrichtung).
- Neben jeder Datei liegt eine `.sha256`-Datei. Sie erkennt Übertragungsfehler, bevor entschlüsselt
  wird; die Echtheit sichert die Verschlüsselung.
- **Sicherung** (`scripts/backup`): eine Datei mit `manifest.json`, `datenbank.dump`
  (`pg_dump -Fc`) und `dateien.tar` (Volume `files`). Das Manifest enthält nur Version,
  Migrationsstand, Zeitpunkt, Prüfsummen und die Anzahl der Dateien.
- **Übergabedatei** (`scripts/export-from-vamireo`): dasselbe Verfahren und dieselbe
  Passphrase-Datei des Ziels; bei getrennten Servern wird die Passphrase getrennt von der Datei
  übertragen. Nach erfolgreicher Übernahme wird die Datei gelöscht (HL-308).
- Unverschlüsselte Zwischenstände entstehen nur in einem temporären Ordner (`umask 077`), der am
  Ende des Skripts gelöscht wird, auch bei einem Abbruch.

## Folgen

- Eine Wiederherstellung ist nur mit der Passphrase möglich. Geht sie verloren, sind alle
  Sicherungen wertlos; INSTALLATION.md und die Ausgabe von `scripts/install` weisen deutlich
  darauf hin.
- Ein Wechsel der Passphrase gilt nur für neue Sicherungen; ältere brauchen die alte Passphrase.
  Ein Verfahren zum Wechsel gibt es noch nicht.
- Sicherungen werden nicht dedupliziert; jede Sicherung ist vollständig. Aufbewahrung und
  Kopie außerhalb der VM regelt der Betrieb.
- Die CI prüft bei jeder Änderung Sicherung, Neuinstallation und Wiederherstellung mit
  Demodaten und misst die Dauer (Job `probelauf`, `e2e/uebernahme/probelauf.sh`).
