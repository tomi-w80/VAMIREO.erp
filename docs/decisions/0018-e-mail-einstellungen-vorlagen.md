# ADR 0018 – E-Mail: Mailserver, Vorlagen und Protokoll in Sys

> In VAMIREO.erp übernommen aus VAMIREO.doku 0.5.5 (Commit `b204eea`); Nummer beibehalten. Aussagen über VAMIREO.doku gelten sinngemäß für VAMIREO.erp, soweit ADR 0021 nichts anderes sagt.

- **Status:** Angenommen (mit VAMIREO.doku 0.4.0)
- **Datum:** 2026-12-12
- **Bezug:**
  - `docs/ANFORDERUNG_HERAUSLOESUNG.md`: HL-407
  - `TECHNISCHE_ANFORDERUNGEN_VAMIREO.md` in `tomi-w80/VAMIREO.sys` (Fassung 1.3): TA-M01–M09
  - ADR 0008 (Versionshinweis per E-Mail), ADR 0015 c) (Passwort-Mails direkt)
  - Pflichtenheft SEC-003, TECH-003, TECH-006

## Kontext

Bis 0.3.0 wurde der Mailserver nur in `.env` eingestellt (`LH_MAIL`, `LH_SMTP_*`, `LH_MAIL_FROM`).
Texte standen fest im Code, das Protokoll zeigte keine Empfänger, und die Testmail ging nur an die
eigene Adresse. TA §8 verlangt die Einstellung in Sys (TA-M01), eine Testmail an eine frei
eingegebene Adresse (TA-M02), pflegbare Vorlagen mit Vorschau (TA-M05), ein Versandprotokoll mit
Empfängern und Filtern (TA-M06), eine abschaltbare Update-Mitteilung (TA-M07) und Tests gegen
Mailpit (TA-M09).

Randbedingungen: keine Geheimnisse im Klartext in der Datenbank (TECH-003), keine Inhalte in Logs
(SEC-003), kein externer Dienst (TECH-006), keine Schemaänderung nötig.

## Entscheidung

1. **Einstellungen in `app_settings`** unter dem Schlüssel `mail_server` (JSON). Gibt es den Eintrag
   nicht, gelten wie bisher die Werte aus `.env` (Quelle „env“). Mit dem ersten Speichern in Sys gelten
   nur noch die gespeicherten Werte (Quelle „sys“). Damit laufen bestehende Installationen ohne
   Änderung weiter.
2. **Passwort nur verschlüsselt** mit `encrypt_secret` (Schlüssel aus `LH_SECRET_KEY`, eigener
   Kontext `mail-smtp-password`), wie die Zwei-Faktor-Schlüssel (ADR 0017). Es wird nie ausgegeben;
   die Oberfläche zeigt nur „hinterlegt“. Leeres Feld beim Speichern behält das bisherige Passwort,
   auch eines aus `.env`. Lässt es sich nicht entschlüsseln (z. B. nach Wechsel von
   `LH_SECRET_KEY`), verweigert der Versand mit eigener Meldung.
3. **Prüfungen im Server:** Pflicht sind Mailserver und Absender, wenn der Versand an ist; keine
   Anmeldung ohne Verschlüsselung; eine eigene Zertifizierungsstelle muss gültiges PEM sein; keine
   Zeilenumbrüche in Kopfzeilen. Das Protokoll nennt nur die geänderten Feldnamen, keine Werte.
4. **Vorlagen** je Mailart (Versionshinweis, Zugangsdaten, neues Passwort, Begrüßungen, Testmail) mit
   Standardtext im Code und Anpassung in `app_settings` (`mail_template:<art>`). Platzhalter
   `{{name}}` werden in einem Durchgang ersetzt; Werte können keine weiteren Platzhalter auslösen,
   Steuerzeichen werden entfernt, der Betreff bleibt einzeilig. Pflichtplatzhalter (z. B.
   Benutzername und Passwort in der Zugangsdaten-Mail) müssen enthalten sein, unbekannte werden
   abgelehnt. Die Vorschau nutzt Beispielwerte und sendet nichts. „Standardtext verwenden“ löscht
   die Anpassung.
5. **Versandprotokoll** zeigt für Aufträge der Warteschlange Empfänger (Name und Adresse), Art,
   Zustand, Zeitpunkte und Fehlergrund, filterbar nach Zustand, Art und Datum. Inhalte werden nicht
   gespeichert und nicht angezeigt. Sichtbar nur für die Systemadministration.
6. **Update-Mitteilung abschaltbar** unter Sys → Einstellungen (`version_notice_enabled`). Ist sie
   aus, entstehen beim Start keine Aufträge; die Version gilt trotzdem als gemeldet.
7. **Mailpit** als Testmailserver in der CI (Dienst im Job `backend`) und im Entwicklungsbetrieb.
   Die Tests in `backend/tests/test_mailpit.py` laufen nur mit `LH_TEST_SMTP_HOST` und sind im
   Testreport als **Simulation** gekennzeichnet.

## Folgen

- `LH_SMTP_*` und `LH_MAIL_FROM` bleiben gültig, bis in Sys gespeichert wird. Die Installations-
  anleitung beschreibt beide Wege; empfohlen ist die Einrichtung in Sys.
- Ein Wechsel von `LH_SECRET_KEY` macht das gespeicherte Mailpasswort unlesbar; es muss in Sys neu
  eingegeben werden.
- Willkommens- und Passwort-Mails gehen weiterhin sofort und nicht über die Warteschlange
  (ADR 0015 c). Sie erscheinen deshalb nicht im Versandprotokoll, sondern im Protokoll
  (`user.welcome_mailed`, ohne Inhalt).
- Offen sind der Empfängerkreis der Update-Mitteilung (TA-M07 „alle aktiven Personen“ gegenüber
  Nr. 36) und E-Mail-Benachrichtigungen je Person (TA-M08): `docs/OFFENE_ENTSCHEIDUNGEN.md`
  Nr. 72 und 73.

## Verworfen

- **Nur `.env`:** widerspricht TA-M01; jede Änderung bräuchte Serverzugang und Neustart.
- **Eigene Tabelle für Einstellungen und Vorlagen:** Schemaänderung ohne Nutzen; `app_settings`
  reicht und wird schon für andere Einstellungen genutzt.
- **Vorlagen mit Jinja2:** mächtiger als nötig; Bedingungen und Schleifen in pflegbaren Texten
  erhöhen das Risiko für Fehler und Einschleusung.
- **Inhalte im Versandprotokoll speichern:** würde Namen und Texte dauerhaft ablegen (SEC-003).
