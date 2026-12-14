# ADR 0008 – E-Mail über den eigenen Mailserver; Hinweis auf neue Versionen

> In VAMIREO.erp übernommen aus VAMIREO.doku 0.5.5 (Commit `b204eea`); Nummer beibehalten. Aussagen über VAMIREO.doku gelten sinngemäß für VAMIREO.erp, soweit ADR 0021 nichts anderes sagt.

> Übernommen aus VAMIREO 0.37.5; Nummer beibehalten.

- **Status:** Angenommen (Anforderung der Projektleitung, 15.11.2026)
- **Datum:** 2026-11-15
- **Bezug:** TECH-003, TECH-005, TECH-006, SEC-003, AUTH-009; offene Fragen Nr. 28 und 36

## Kontext
Nach einem Update sollen Mitarbeitende mit der Rolle Leitung „oder höher“ per E-Mail erfahren,
dass eine neue Version läuft und was sich geändert hat. VAMIREO konnte bisher keine E-Mails
verschicken; ein Mailserver ist ein weiterer Dienst außerhalb von VAMIREO.

## Entscheidung
1. **Versand über SMTP an den Mailserver der Einrichtung** (`LH_MAIL=smtp`, `LH_SMTP_*`,
   `LH_MAIL_FROM`). Kein Maildienst eines Dritten, keine neue Bibliothek (Python-Standard
   `smtplib`), kein eigener Mailserver im Compose-Projekt.
2. **Standardmäßig aus** (`LH_MAIL=disabled`): ohne Einrichtung baut VAMIREO keine Verbindung
   auf; alle anderen Funktionen arbeiten unverändert (TECH-006).
3. **Verschlüsselt:** STARTTLS (Standard) oder SSL mit Zertifikatsprüfung. Unverschlüsselt
   (`none`) ist nur ohne Anmeldung erlaubt (internes Relay) – der Start wird sonst verweigert.
   Das Passwort steht nur in `.env` (TECH-003).
4. **Auslöser:** Beim Start vergleicht die API ihre Version mit der zuletzt gemeldeten
   (`app_settings.announced_version`). Bei einer Änderung wird die neue Version **zuerst
   vermerkt, dann verschickt** – im Hintergrund, der Start hängt nie vom Mailserver ab.
   Folge: höchstens ein Hinweis je Version, auch bei mehreren API-Prozessen, Neustarts oder
   einem Rollback mit erneutem Update; schlägt der Versand fehl, wird er nicht nachgeholt
   (sichtbar im Protokoll und im Audit-Eintrag).
5. **Empfänger:** aktive Konten mit Rolle Leitung, Organisations- oder Systemadministration sowie Lagerleitung und ERP-Administration (seit 0.26.0)
   **und** hinterlegter E-Mail-Adresse. Die Adresse ist freiwillig: Jeder pflegt sie im eigenen
   Profil; die Systemadministration kann sie in der Benutzerverwaltung eintragen (AUTH-009).
   Wer keine Hinweise möchte, entfernt die Adresse.
6. **Inhalt:** Anrede mit Anzeigename, Name der Organisation, Versionsnummer, Neuerungen seit
   der letzten Meldung (`app/changelog.py`, per Test mit der Versionshistorie der Oberfläche
   abgeglichen), optional die Adresse von VAMIREO (`LH_PUBLIC_URL`). **Keine Klientendaten.**
   Jede Person erhält eine eigene E-Mail – Adressen anderer sind nicht sichtbar.
7. **Protokollierung:** Audit-Eintrag `version.announced` mit Version und Anzahl
   (gesendet/fehlgeschlagen); Logs enthalten nur Fehlercodes – keine Adressen, Namen oder
   Zugangsdaten (SEC-003).
8. **Prüfen:** Die Systemadministration sieht in der Benutzerverwaltung, ob der Versand
   eingeschaltet ist und wie viele Empfänger eine Adresse haben, und kann eine Testnachricht
   an die **eigene** Adresse auslösen.

## Ergänzung 0.17.1
Mailserver im eigenen Netz werden oft über ihre IP-Adresse angesprochen; das Zertifikat
lautet aber auf einen Namen. Deshalb gibt es `LH_SMTP_TLS_NAME` (Name, gegen den geprüft
wird) und als ausdrückliche Ausnahme `LH_SMTP_TLS_VERIFY=false`. Fehler werden nach Ursache
unterschieden und der Systemadministration bei der Testnachricht im Klartext gezeigt.

## Ergänzung 0.19.0 – Zugangsdaten für neue Benutzer (Nr. 39)
Zweite Nutzung des Versands, ausdrücklich angefordert: Beim Anlegen eines Kontos (E-Mail-Adresse
ist dann Pflicht) und optional beim Zurücksetzen eines Passworts erhält die Person Adresse,
Benutzername, Passwort und Rollen. Schutzmaßnahmen, weil ein Passwort in einer E-Mail steht:
- Das Passwort muss bei der ersten Anmeldung geändert werden; der Server lässt bis dahin nur
  `/auth/me`, `/auth/logout` und `/me/password` zu (Kennzeichen `must_change_password`).
- Das Passwort wird nur in die Nachricht geschrieben – nicht gespeichert, nicht protokolliert,
  nicht in der API-Antwort wiederholt. Audit `user.credentials_mailed` nur mit Ergebnis.
- Die E-Mail bittet darum, sie nach der Änderung zu löschen.

## Folgen
- Der Mailserver erfährt Namen und dienstliche E-Mail-Adressen der Empfänger sowie den
  Versionsstand – deshalb ausschließlich der eigene Mailserver.
- Der Versand steht künftig auch für andere Hinweise bereit (Nr. 28); jede weitere Nutzung
  braucht eine eigene Entscheidung, insbesondere wenn Inhalte mit Klientenbezug betroffen wären.
- Versionshinweise müssen bei jeder Auslieferung an zwei Stellen stehen (Oberfläche und
  `app/changelog.py`); ein Test erzwingt die Übereinstimmung.

## Verworfen
- **Externer Versanddienst (API):** zusätzliche Auftragsverarbeitung, Abhängigkeit (TECH-006).
- **Versand aus dem Update-Skript/CI:** kennt die Empfänger nicht und bräuchte Zugangsdaten
  außerhalb des Servers.
- **Nur Hinweis in der Glocke:** erreicht nur, wer sich ohnehin anmeldet; kann ergänzend folgen.

## Hinweis für VAMIREO.doku (seit 0.1.0)
- Empfänger des Versionshinweises sind hier aktive Konten mit Rolle Leitung, Organisations- oder
  Systemadministration und hinterlegter Adresse; die ERP-Rollen gibt es in VAMIREO.doku nicht.
- Die Neuerungen kommen aus `CHANGELOG.md` im Wurzelverzeichnis (einzige Quelle neben `VERSION`,
  HL-003); `app/changelog.py` und die Oberfläche lesen dieselbe Datei.
- Der Versionshinweis läuft über die E-Mail-Warteschlange `mail_jobs` und den Worker-Dienst mit
  Wiederholung bei vorübergehenden Fehlern (HL-103). Willkommens- und Passwort-Mail werden weiter
  direkt verschickt (ADR 0015).
