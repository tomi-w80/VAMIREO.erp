# End-to-End-Tests

`betrieb/` enthält den Probelauf für den Betrieb (`probelauf.sh`, CI-Job `probelauf`, HL-507):
Installation mit Demokonten, Prüfdatei und Zählstand, Sicherung, Neuinstallation mit leerer
Datenbank und erstem Konto, Startprüfung mit falschem Datenbank-Passwort und falscher
Einstellung, Wiederherstellung und Prüfung über die API; in der CI zusätzlich ein Update auf einen
neuen Tag mit `umask 077`. Nur synthetische Daten.

`browser/` enthält die Browser-Tests mit Playwright und axe (CI-Job `e2e`, HL-412, HL-601,
HL-603). Sie laufen gegen einen laufenden Teststapel mit den Demokonten aus
`python -m app.cli seed-demo` in einer **frischen** Datenbank:

| Projekt | Inhalt |
|---|---|
| `desktop-hell`, `desktop-dunkel` | axe nach WCAG 2.2 AA auf den wichtigsten Seiten ohne Anmeldung, für das Lager (`lisa.lager`) und für die Systemadministration; Handbuchsuche |
| `telefon` (360 px, Touch) | kein waagerechtes Scrollen, Navigation als Schublade, Bedienelemente ≥ 44 px |
| `tablet` (768 px, Touch) | wie Telefon |

```bash
docker compose -f compose.yaml -f compose.test.yaml --env-file .env up -d --build --wait db api proxy
docker compose -f compose.yaml -f compose.test.yaml --env-file .env exec -e LH_ENVIRONMENT=development api python -m app.cli seed-demo
cd e2e/browser && npm ci && npx playwright install chromium
npx playwright test                       # alle Projekte
npx playwright test --project=telefon     # nur Telefon
```

`global-setup.ts` meldet `lisa.lager` und `demo.admin` an. `demo.admin` richtet dabei die
Zwei-Faktor-Anmeldung ein; der Demo-Schlüssel liegt danach in `browser/.auth/` (nicht im
Repository) und wird bei weiteren Läufen gegen dieselbe Datenbank verwendet. Schwere oder kritische
axe-Befunde lassen den Test scheitern.

Zusätzlich prüft der Job `compose` den laufenden Stapel: Healthcheck, Herkunftsprüfung,
Sicherheits-Header genau einmal (Kamera nur für die eigene Adresse), Manifest, Seite „Keine
Verbindung“, ein einziger Port.
