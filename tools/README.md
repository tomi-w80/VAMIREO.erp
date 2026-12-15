# Werkzeuge

## Handbuchbilder

Neue oder geänderte Masken kommen im selben Pull Request als Bildschirmfoto ins Handbuch
(`docs/bilder/`, Bildunterschrift mit „(Demodaten)“). Nur synthetische Daten;
jedes Bild vor dem Einchecken ansehen.

### Ablauf

1. Lokale Instanz mit leerer Datenbank starten (API auf Port 8000, Oberfläche mit `npm run dev`
   auf Port 8091). Für die Aufnahmen gelten `LH_ENVIRONMENT=development`,
   `LH_MALWARE_SCAN=disabled` (Formular-Upload ohne ClamAV), `LH_COOKIE_SECURE=false`,
   `LH_PUBLIC_URL=http://127.0.0.1:8091` und für die sys-Bilder ein synthetisches AD
   (`LH_LDAP=ad` mit Werten unter `vamireo.example`) sowie `LH_KERBEROS_KEYTAB` auf eine
   beschreibbare Datei.
2. `cd backend && alembic upgrade head && python -m app.cli seed-demo`
3. `python ../tools/handbuch_demodaten.py` – Artikel, Lager, Chargen, Einkauf, Fertigung,
   Aufträge, Lieferscheine, Retouren, Rechnungen, Formulare, Versandprotokoll und eine
   synthetische Keytab. Bricht ab, wenn schon Artikel vorhanden sind.
4. `cd ../e2e/browser && node ../../tools/handbuch-bilder.cjs http://127.0.0.1:8091 ../../docs/bilder`
   – alle Bildschirmfotos mit Playwright. `DEMO_ONLY=name1,name2` nimmt nur einzelne Bilder neu
   auf; für sys-Bilder vorher `python -m app.cli reset-2fa demo.admin`.
5. `python tools/handbuch_pdfbilder.py http://127.0.0.1:8091 docs/bilder` – Seite 1 von Angebot,
   Auftragsbestätigung, Lieferschein, Rechnung, Bestellung und Formular-Probedruck
   (`pdftoppm` aus poppler-utils). Läuft zuletzt, weil es das Angebot ausgibt.

Das Bild `vamireo-bedeutung.jpg` ist eine Grafik und wird nicht aufgenommen.

`image-rechte.sh` prüft in der CI, ob der Benutzer in den Containern die Programmdateien lesen darf;
`handbuch-hinweis.sh` weist in Pull Requests auf Oberflächenänderungen ohne Handbuchänderung hin.

`test_handbuch.py` prüft, dass jedes eingebundene Bild vorhanden ist und kein Bild ungenutzt im
Ordner liegt.
