# ADR 0017 – Zwei-Faktor-Anmeldung mit TOTP

> In VAMIREO.erp übernommen aus VAMIREO.doku 0.5.5 (Commit `b204eea`); Nummer beibehalten. Aussagen über VAMIREO.doku gelten sinngemäß für VAMIREO.erp, soweit ADR 0021 nichts anderes sagt.

- **Status:** Angenommen (mit VAMIREO.doku 0.3.0)
- **Datum:** 2026-12-12
- **Bezug:**
  - `docs/ANFORDERUNG_HERAUSLOESUNG.md`: HL-401, HL-402
  - `TECHNISCHE_ANFORDERUNGEN_VAMIREO.md` in `tomi-w80/VAMIREO.sys` (Fassung 1.3): TA-P01–P07, TA-A04, TA-OE-01, TA-OE-02
  - Pflichtenheft AUTH-001, SEC-003, TECH-003, TECH-006

## Kontext

VAMIREO.sys verlangt für Konten mit Administrationsrechten eine Zwei-Faktor-Anmeldung, die nicht
abschaltbar ist (TA-P03), mit Wiederherstellungscodes zur einmaligen Verwendung (TA-P02), einem
Zurücksetzen nur durch eine andere Person und einem Notfallweg auf dem Server (TA-P05). Für andere
lokale Konten soll sie freiwillig möglich sein (TA-P07). Die Administration meldet sich immer lokal
an, damit sie auch ohne Active Directory funktioniert (TA-P01, TA-OE-01).

Randbedingungen:
- kein externer Dienst, kein SMS-Versand, keine Telemetrie (TECH-006),
- keine Geheimnisse im Klartext in der Datenbank (TECH-003),
- gleiches Verfahren wie in VAMIREO.recruiting, damit die Bedienung in allen Anwendungen gleich ist.

## Entscheidung

1. **TOTP nach RFC 6238** (SHA-1, 6 Stellen, 30 Sekunden) mit einer beliebigen Authenticator-App.
   Toleranz ±1 Zeitschritt; der zuletzt verwendete Zeitschritt wird gespeichert, damit ein Code nicht
   zweimal gilt. Fehlversuche sperren wie bei der Anmeldung (gleiche Grenzwerte, eigener Zähler je
   Konto).
2. **Zehn Wiederherstellungscodes** (`xxxxxxxx-xxxxxxxx`, 64 Bit Zufall), nur als Argon2-Hash
   gespeichert, jeder einmal verwendbar, nur bei der Erzeugung sichtbar.
3. **Schlüssel verschlüsselt gespeichert:** AES-256-GCM, Schlüssel per HKDF-SHA256 aus
   `LH_SECRET_KEY` abgeleitet (eigener Kontext „vamireo-doku/secret-encryption“). Ein Wechsel von
   `LH_SECRET_KEY` macht die Schlüssel unlesbar; die Anmeldung meldet das, die Abhilfe ist
   `scripts/reset-2fa`.
4. **Ablauf im Server:** Nach dem Passwort hat die Sitzung zunächst nur Zugriff auf die Bestätigung
   (`X-MFA-Required: verify`). Konten mit Administrationsrollen ohne eingerichteten zweiten Faktor
   dürfen nur die Einrichtung aufrufen (`setup`). Die Oberfläche folgt diesen Zuständen, die Sperre
   selbst liegt im Server (AUTH-001).
5. **Bibliotheken** (neue Abhängigkeiten, deshalb dieses ADR):
   - `pyotp` (MIT) – TOTP-Berechnung,
   - `segno` (BSD-3-Clause) – QR-Code als SVG, ohne Bildbibliothek,
   - `cryptography` (Apache-2.0/BSD) – AES-GCM und HKDF.
   Alle laufen ohne Netzwerk und sind GPL-kompatibel.
6. **Häufige Passwörter:** Die Passwortregeln (TA-P06) prüfen gegen eine mitgelieferte Liste von
   10.000 häufigen Passwörtern mit mindestens 12 Zeichen aus SecLists (MIT,
   `backend/app/core/haeufige_passwoerter.txt`), ohne Abfrage eines externen Dienstes.

## Folgen

- `.env` mit `LH_SECRET_KEY` gehört zu den getrennt aufzubewahrenden Dateien (INSTALLATION.md,
  Abschnitt 9).
- `create-admin` legt ein reines Administrationskonto mit Startpasswort an; Passwort und zweiter
  Faktor werden bei der ersten Anmeldung eingerichtet.
- Die gemeinsame Anmeldung über alle Anwendungen (TA-OE-04, OpenID Connect) ersetzt dieses Verfahren
  später nicht für die lokale Administration; sie bleibt in jeder Anwendung.

## Verworfene Alternativen

- **WebAuthn/Passkeys:** stärker, aber auf dem Terminalserver und mit geteilten Geräten schwer
  einzuführen; kann später zusätzlich kommen.
- **E-Mail- oder SMS-Codes:** abhängig von Mailserver bzw. externem Dienst; SMS widerspricht TECH-006.
