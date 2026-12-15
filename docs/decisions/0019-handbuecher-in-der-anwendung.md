# ADR 0019 – Handbücher in der Anwendung statt PDF-Handbuch

> In VAMIREO.erp übernommen aus VAMIREO.doku 0.5.5 (Commit `b204eea`); Nummer beibehalten. Aussagen über VAMIREO.doku gelten sinngemäß für VAMIREO.erp, soweit ADR 0021 nichts anderes sagt.

- **Status:** Angenommen (mit VAMIREO.doku 0.4.0)
- **Datum:** 2026-12-12
- **Bezug:**
  - `docs/ANFORDERUNG_HERAUSLOESUNG.md`: HL-406
  - `TECHNISCHE_ANFORDERUNGEN_VAMIREO.md` in `tomi-w80/VAMIREO.sys` (Fassung 1.3): TA-H01–H09, TA-OE-06
  - `docs/OFFENE_ENTSCHEIDUNGEN.md` Nr. 49 (Handbuch, auch ohne Anmeldung)
  - Pflichtenheft TECH-006 (keine externen Dienste)

## Kontext

Bis 0.3.0 gab es ein Gesamthandbuch `backend/app/handbook/handbuch.md`, das der Server bei jedem
Abruf als PDF erzeugte (`/api/handbook.pdf`, ohne Anmeldung). TA §9 verlangt zwei Handbücher als
Markdown in `docs/` (TA-H01), die beim Bauen in die Anwendung übernommen werden (TA-H02), mit
Volltextsuche (TA-H04), Inhaltsverzeichnis und festen Adressen je Abschnitt (TA-H05), Druckansicht
(TA-H06), „?“-Verweisen aus den Seiten (TA-H07) und einem Administrationshandbuch nur für Sys-Rechte
(TA-H09). Nach TA-OE-06 reicht der Druck aus dem Browser; ein fertiges PDF ist nicht nötig.

## Entscheidung

1. **Zwei Quellen:** `docs/BENUTZERHANDBUCH.md` (Teil A–D: Grundlagen, Arbeit mit doku, fachliche
   Verwaltung, Hilfe) und `docs/ADMINISTRATION.md` (Teil A: Verwaltung in sys, Teil B: Betrieb).
   Die Bilder liegen gemeinsam in `docs/bilder/`. Kopf jedes Buchs: Titel und
   „Stand: Version X.Y.Z · TT.MM.JJJJ“.
2. **Einbindung beim Bauen:** Vite liest beide Dateien als Text (`?raw`) und die Bilder als Dateien
   mit Prüfsumme im Namen. Die Anwendung zeigt damit immer das Handbuch ihrer Version; der Server
   liefert nichts dafür aus.
3. **Darstellung mit `react-markdown` 10.1.0 und `remark-gfm` 4.0.1** (Tabellen). HTML in den
   Quellen wird nicht ausgeführt (`skipHtml`), ein Test verbietet HTML außerhalb von Code. Links
   nach außen nur mit `https:` oder `mailto:`, andere werden als Text gezeigt.
4. **Suche im Browser** über beide Bücher (für Sys-Rollen) bzw. das Benutzerhandbuch, ohne Index-
   Dienst. Treffer zeigen den Abschnitt und werden im Text hervorgehoben.
5. **Adressen:** `/handbuch` (Benutzerhandbuch, ohne Anmeldung, Nr. 49 c) und
   `/handbuch/administration` (nach Anmeldung, nur Sys-Rollen). Abschnitte haben stabile Anker aus
   der Überschrift (`#…`); „Link kopieren“ steht an jeder Kapitelüberschrift.
6. **Druck** über `window.print()` mit eigenem Druck-Stylesheet: ohne Kopfzeile und Navigation,
   mit Inhaltsverzeichnis, Version, Druckdatum und Seitenzahlen; wahlweise ein Kapitel.
7. **Hilfe im Kontext:** `frontend/src/help/context.ts` ordnet jeder Seite einen Abschnitt zu; ein
   Test prüft, dass alle Ziele existieren.
8. **Pflege:** `backend/tests/test_handbuch.py` prüft Stand gegen `VERSION`, Änderungsvermerk,
   eindeutige Überschriften, vorhandene und genutzte Bilder und „(Demodaten)“. Die CI meldet nach
   TA-H03 eine Warnung, wenn Seiten oder Menüpunkte ohne Handbuchänderung geändert wurden
   (`tools/handbuch-hinweis.sh`).
9. Das **PDF-Handbuch entfällt** samt `backend/app/handbook/` und `/api/handbook.pdf` (jetzt 404).

## Folgen

- Zwei neue Laufzeitabhängigkeiten im Frontend (beide MIT, ohne bekannte Schwachstellen bei
  `npm audit --omit=dev`). Sie werden wie alle Abhängigkeiten exakt gepinnt.
- Das Frontend-Image enthält die Handbücher; eine Handbuchänderung braucht einen neuen Build.
- Das Administrationshandbuch enthält auch den Betriebsteil (früher `ADMINISTRATION.md` allein).
  Es ist nicht öffentlich, liegt aber wie bisher im Repository.
- Wer bisher den Link auf `/api/handbook.pdf` gespeichert hat, landet auf 404; Software-Info und
  Impressum verweisen auf `/handbuch`.

## Verworfen

- **PDF weiter zusätzlich erzeugen:** doppelte Pflege des Layouts, TA-OE-06 verlangt es nicht.
- **Markdown selbst parsen:** fehleranfällig bei Tabellen und Listen; `react-markdown` ist klein und
  verbreitet, und recruiting nutzt denselben Weg.
- **Markdown im Server ausliefern:** dann könnte die Anzeige von der laufenden Oberfläche
  abweichen (TA-H02), und für `/handbuch` wäre ein weiterer öffentlicher Endpunkt nötig.
