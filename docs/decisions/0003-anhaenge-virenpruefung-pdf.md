# ADR 0003 – Datei-Anhänge, Virenprüfung mit ClamAV, PDF mit ReportLab

> In VAMIREO.erp übernommen aus VAMIREO.doku 0.5.5 (Commit `b204eea`); Nummer beibehalten. Aussagen über VAMIREO.doku gelten sinngemäß für VAMIREO.erp, soweit ADR 0021 nichts anderes sagt.

> Übernommen aus VAMIREO 0.37.5; Nummer beibehalten.

- **Status:** Angenommen (P4)
- **Datum:** 2026-11-09
- **Bezug:** DAT-001 … DAT-005, AT-13, AT-14, TECH-006

## Entscheidung
1. **Whitelist nach Inhalt**: PDF, DOCX, XLSX, JPG, PNG. Erkennung über Dateisignatur und (bei
   Office) die ZIP-Struktur; Endung muss passen. Abgelehnt werden Makro-Dokumente, ZIP mit
   Pfadangaben oder extremer Entpackgröße und PDFs mit `/JavaScript`/`/Launch`. Bilder werden
   ohne Metadaten neu kodiert. Grenze 25 MiB (`LH_ATTACHMENT_MAX_BYTES`).
2. **ClamAV (clamd, INSTREAM)** als eigener Container. Die API spricht das Protokoll direkt
   (keine Zusatzbibliothek). **Fail closed:** ist der Scanner nicht erreichbar, wird der Upload
   mit 503 abgelehnt. In Produktion ist `LH_MALWARE_SCAN=clamav` Pflicht (Startprüfung);
   in der Entwicklung standardmäßig aus.
3. **Infizierte Dateien werden nicht gespeichert** (keine Quarantäne-Ablage), der Vorgang wird
   mit Fundname im Prüfprotokoll vermerkt.
4. **Anhänge und Fassungen**: Anhänge eines Entwurfs gehören zur abgeschlossenen Fassung
   (Dateiname, Größe, SHA-256 im Versions-Snapshot/Hash). Nach Abschluss hinzugefügte Anhänge
   werden gekennzeichnet. Entfernen nur im Entwurf; die Metadaten bleiben erhalten.
5. **PDF mit ReportLab** (BSD-Lizenz, reines Python, keine Systembibliotheken). Inhalt aus der
   bereits berechtigungsgefilterten Detailansicht; Kopf mit Organisationslogo, Fuß mit
   Erzeugungszeit, Benutzer, Dokument-/Versionskennung und Seitenzahl; Entwürfe mit Wasserzeichen.

## Konsequenzen
- ClamAV benötigt ca. 1–1,5 GB RAM und für **Signatur-Updates Internetzugang**
  (`database.clamav.net`). **Entschieden (offene Frage Nr. 21):** Updates direkt aus dem
  Internet. Das ist die einzige ausgehende Verbindung; sie betrifft nur den Container `clamav`
  (eigenes Netz `updates`), nicht API oder Datenbank. Die Firewall muss diesen Zugriff erlauben.
- Der erste Start des Scanners dauert einige Minuten (Signaturdownload); Uploads sind bis dahin
  nicht möglich.
