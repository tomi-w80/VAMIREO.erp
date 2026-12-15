# ADR 0020 – Windows-Anmeldung über Kerberos

> In VAMIREO.erp übernommen aus VAMIREO.doku 0.5.5 (Commit `b204eea`); Nummer beibehalten. Aussagen über VAMIREO.doku gelten sinngemäß für VAMIREO.erp, soweit ADR 0021 nichts anderes sagt.

- **Status:** Angenommen (mit VAMIREO.doku 0.5.0)
- **Datum:** 2026-12-13
- **Bezug:**
  - `docs/ANFORDERUNG_HERAUSLOESUNG.md`: HL-403, Nr. 71 (c)
  - `TECHNISCHE_ANFORDERUNGEN_VAMIREO.md` in `tomi-w80/VAMIREO.sys` (Fassung 1.3): Abschnitt 7.5.1,
    TA-SSO19 bis TA-SSO27, TA-P01, TA-L04, TA-L07
  - Pflichtenheft AUTH-001, AUTH-004, AUTH-008, SEC-003, TECH-003, TECH-006

## Kontext

VAMIREO.doku wird auf dem Terminalserver genutzt (Nr. 71 c). Dort ist die Person schon mit ihrem
AD-Konto angemeldet; Benutzername und Passwort noch einmal einzugeben, ist unnötig. VAMIREO.sys
verlangt deshalb als erste Stufe, dass jede Anwendung das Kerberos-Ticket selbst prüft (Weg A),
bis ein zentraler Anmeldedienst (Weg B, TA-SSO12) läuft. VAMIREO.recruiting 0.5.5 hat das als
erste Anwendung umgesetzt; die Bedienung soll in allen Anwendungen gleich sein.

Randbedingungen:
- kein zusätzlicher Dienst, keine Telemetrie (TECH-006),
- die Keytab ist ein Geheimnis: nie im Repository oder in der Datenbank (TECH-003, TA-SSO19),
- nur Kerberos mit AES, kein NTLM (TA-SSO20),
- dieselben Zugangsregeln wie bei der Anmeldung mit AD-Passwort (TA-SSO21).

## Entscheidung

1. **SPNEGO/Kerberos im Backend:** `POST /api/auth/kerberos` nimmt `Authorization: Negotiate`
   an; ohne Ticket antwortet er mit 401 und `WWW-Authenticate: Negotiate`. Der eigene Kopf
   `X-VAMIREO-Login: 1` ist Pflicht (sonst 400), damit fremde Seiten keine Anmeldung auslösen.
   Ohne Einrichtung antwortet der Endpunkt mit 404.
2. **Bibliothek `gssapi`** (python-gssapi, ISC-Lizenz) über die MIT-Kerberos-Bibliothek
   `libgssapi-krb5-2` des Betriebssystems. Sie läuft ohne Netzwerk zum Domänencontroller: Das
   Ticket wird nur mit der Keytab geprüft. Zum Bauen braucht das Image `gcc` und `libkrb5-dev`
   (nur in der Build-Stufe). Neue Abhängigkeit, deshalb dieses ADR.
3. **Keytab als Docker-Secret** `kerberos_keytab` (`secrets/kerberos.keytab`, gelesen unter
   `/run/secrets/kerberos.keytab`). `scripts/install` legt eine leere Datei an; leer heißt „nicht
   eingerichtet“. Der Dienstprinzipal steht in `LH_KERBEROS_SERVICE_PRINCIPAL`.
4. **Einstellungen in Sys** (TA-SSO24): ein/aus, Kerberos-Bereich, automatische Anmeldung, in
   `app_settings` unter `kerberos` mit Versionszähler gegen gleichzeitiges Ändern. Einrichten darf
   nur die Verzeichnisadministration, wie die übrige AD-Anbindung. Die Statusanzeige liest aus der
   Keytab nur Prinzipal, Schlüsselversion und Verschlüsselungsart, nie die Schlüssel.
5. **Nur AES:** NTLM-Token werden vor der Prüfung erkannt und abgewiesen; ein Kontext, der nicht
   mit dem Kerberos-Verfahren (OID 1.2.840.113554.1.2.2) endet, ebenfalls. RC4- oder DES-Einträge
   in der Keytab erscheinen in Sys als Problem; eine Keytab nur mit RC4/DES gilt als nicht nutzbar.
6. **Wiederholungssperre in der Datenbank** (TA-SSO22): Tabelle `kerberos_replay` mit dem
   SHA-256-Hash jedes angenommenen oder abgewiesenen Tickets, 15 Minuten aufbewahrt; zusätzlich
   die Sperre der Kerberos-Bibliothek (`KRB5RCACHEDIR=/tmp` im Container).
7. **Danach wie die AD-Anmeldung:** Die Person wird im AD über den Anmeldenamen aus dem Ticket
   gesucht (aktiv, in der Zugangsgruppe), das Konto beim ersten Mal ohne Rollen angelegt, laufende
   Sitzungen werden wie bei AD-Konten nachgeprüft. AD-Konten erhalten keine Sys-Rechte (HL-402).
8. **Audit:** `auth.login` mit `{"method": "kerberos"}` bzw. `{"method": "password"}`;
   Fehlversuche mit Grund (z. B. `ntlm_not_allowed`, `replayed_ticket`, `not_in_group`), ohne
   Ticket und ohne Namen. Die Anmeldebremse zählt Fehlversuche je IP-Adresse.
9. **Tests mit echtem KDC:** Die CI installiert MIT Kerberos (`krb5-kdc`) und stellt mit einem
   lokalen KDC echte Tickets aus (`backend/tests/kdc.py`, `LH_TEST_KDC=required`). Das AD wird wie
   bei den übrigen AD-Tests nachgebildet.

## Folgen

- Einrichtung beim Betrieb: SPN `HTTP/<Hostname>` am Dienstkonto, Keytab nur mit AES, A-Record
  statt CNAME, Browser-Richtlinien per Gruppenrichtlinie (INSTALLATION.md, ADMINISTRATION.md).
- Auf Smartphones, Tablets und Geräten außerhalb der Domäne bleibt die Anmeldung mit Benutzername
  und Passwort; die lokale Anmeldung mit Zwei-Faktor ist immer erreichbar (TA-SSO23).
- Kommt der zentrale Anmeldedienst (Weg B), wird die eigene Prüfung abgeschaltet.

## Verworfene Alternativen

- **Kerberos im Proxy (nginx mit SPNEGO-Modul):** braucht ein zusätzliches, nicht standardmäßig
  gebautes Modul und verlagert die Prüfung aus der Anwendung; Gruppen- und Kontoregeln blieben
  trotzdem im Backend.
- **NTLM zulassen:** kein gegenseitiger Nachweis, anfällig für Weiterleitungsangriffe; von
  VAMIREO.sys ausgeschlossen (TA-SSO20).
- **Keytab in der Datenbank hochladen:** widerspricht TA-SSO19 und TECH-003.
