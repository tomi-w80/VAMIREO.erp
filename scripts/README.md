# Betriebsskripte

Für den Server von VAMIREO.erp (HL-507, TA-B05). Alle Skripte laufen aus dem Wurzelverzeichnis der
Arbeitskopie heraus und zeigen mit `-h` ihre Hilfe. Schritte und Hintergründe:
`docs/INSTALLATION.md` (Abschnitte 3–5, 8 und 9), Verschlüsselung: ADR 0016.

| Skript | Zweck |
|---|---|
| `install --url https://DOMAIN [--nur-konfiguration]` | `.env` und Passphrase anlegen (Geheimnisse zufällig), bauen, starten |
| `create-admin vorname.nachname --name "…"` | erstes Administratorkonto bei der Inbetriebnahme mit leerer Datenbank zeigt ein Startpasswort einmal an |
| `reset-2fa benutzername` | Notfallweg: Zwei-Faktor-Anmeldung eines Kontos zurücksetzen |
| `update [vX.Y.Z] [--ohne-sicherung]` | sichern, Tag auschecken, neu bauen, starten |
| `backup [ordner]` | verschlüsselte Sicherung von Datenbank und Dateiablage nach `backups/` |
| `restore DATEI [--ja]` | Sicherung prüfen und Datenbank und Dateiablage ersetzen |
| `uninstall [--alles] [--ja]` | Dienste entfernen; mit `--alles` auch Datenbank und Dateien |
| `fachdaten-entfernen` | ERP-Daten der Probezeit und Demokonten entfernen, Einstellungen behalten (Rückfrage, Sicherung vorher) |

Gemeinsame Funktionen stehen in `lib.sh`.

Für Tests lassen sich über Umgebungsvariablen eine andere `.env` (`ERP_ENV_FILE`), zusätzliche
Compose-Dateien (`ERP_COMPOSE_FILES`), eine Auswahl der Dienste (`ERP_SERVICES`), eine andere
Passphrase-Datei (`ERP_BACKUP_PASSPHRASE_FILE`) und ein anderer Sicherungsordner
(`ERP_BACKUP_DIR`) setzen; `ERP_BUILD=0` startet ohne Bauen. Den Probelauf der CI beschreibt
`e2e/betrieb/probelauf.sh`.
