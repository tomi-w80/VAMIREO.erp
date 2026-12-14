# ADR 0002 – CSV-Import ohne Hintergrundprozess, Fotoverarbeitung mit Pillow

> In VAMIREO.erp übernommen aus VAMIREO.doku 0.5.5 (Commit `b204eea`); Nummer beibehalten. Aussagen über VAMIREO.doku gelten sinngemäß für VAMIREO.erp, soweit ADR 0021 nichts anderes sagt.

> Übernommen aus VAMIREO 0.37.5; Nummer beibehalten.

- **Status:** Angenommen (P2)
- **Datum:** 2026-11-09
- **Bezug:** TECH-001, CSV-005, CSV-008, KL-002, DAT-002

## Kontext
TECH-001 nennt einen asynchronen Hintergrundprozess für Import/Export/Scans. Für P2 sind CSV-Import
(Vorschau + Bestätigung) und Profilfotos umzusetzen.

## Entscheidung
1. **CSV-Import läuft vorerst synchron in der API-Anfrage.** Grenzen sind konfigurierbar
   (`LH_IMPORT_MAX_BYTES`, Standard 5 MiB; `LH_IMPORT_MAX_ROWS`, Standard 20 000). In diesem Rahmen
   dauern Vorschau und Ausführung wenige Sekunden. Ein Worker-Container wird eingeführt, sobald
   Malware-Scan oder PDF-Erzeugung (P4) ihn erfordern; der Import wird dann darauf umgestellt.
2. **Keine Speicherung der Rohdatei.** Gespeichert werden nur SHA-256-Prüfsumme, Metadaten und die
   geprüften Zeilen (`csv_import_rows`). Die personenbezogenen Zeilendaten werden nach Ausführung,
   Verwerfen oder spätestens nach `LH_IMPORT_STAGING_HOURS` (Standard 24 h) gelöscht. Dauerhaft
   bleiben Zähler, Zeilennummern, Kundennummern, geänderte Feldnamen und Meldungen ohne Werte (CSV-008).
3. **Ausführung vergleicht erneut** mit dem aktuellen Bestand in einer Transaktion (PostgreSQL:
   `SELECT … FOR UPDATE`), damit Änderungen zwischen Vorschau und Bestätigung nicht überschrieben werden.
4. **Teilimport** ist möglich, aber nur bei ausdrücklicher Wahl „nur fehlerfreie Zeilen“;
   Standard ist „alles oder nichts“ (CSV-006, offene Frage Nr. 9 bleibt für die Festlegung des Standards).
5. **Profilfotos** werden mit **Pillow** geöffnet, auf JPEG/PNG/WebP geprüft, gegen übergroße
   Pixelzahlen abgesichert, auf max. 512 px verkleinert und als JPEG **neu kodiert** – dadurch
   entfallen EXIF/GPS-Metadaten und angehängte Fremdinhalte. Ablage unter zufälligem Namen im
   Volume `files`, Auslieferung nur über die API mit derselben Rechteprüfung wie die Klientenansicht.
6. **`python-multipart`** für Datei-Uploads in FastAPI.

## Konsequenzen
- Sehr große Importdateien müssen ggf. geteilt werden.
- Ein Malware-Scan der Fotos entfällt vorerst, weil nur das neu kodierte Bild gespeichert wird;
  für allgemeine Dokument-Uploads (P4) ist ClamAV vorgesehen.
