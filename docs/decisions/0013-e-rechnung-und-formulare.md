# ADR 0013 – E-Rechnung (ZUGFeRD/XRechnung), PDF/A-3 und eigene Formulare

> In VAMIREO.erp übernommen aus VAMIREO 0.37.5 (Commit `25d33ec`); Nummer beibehalten. Geschrieben, als VAMIREO.erp ein Modul der Plattform VAMIREO war; seit ADR 0021 eine eigenständige Anwendung.

- **Status:** Angenommen (Projektleitung, 04.12.2026; Umfang Nr. 60 E1–E5, Nr. 66)
- **Datum:** 2026-12-04
- **Bezug:** Nr. 60 (E1–E5, R1, R4, R5), Nr. 66 (F1–F10, v1–v3); TECH-001, TECH-006, SEC-003;
  ADR 0003 (PDF mit ReportLab, Prüfung hochgeladener Dateien), ADR 0009 (ERP-Modul)

## Kontext
Ab 0.37.1 sollen Rechnungen, Gutschriften und Stornorechnungen als **E-Rechnung** ausgegeben
werden (E1: ZUGFeRD/Factur-X, Profil EN 16931; E2: XRechnung zum Herunterladen, wenn der Kunde
eine Leitweg-ID hat; E5: PDF und XML unveränderlich archiviert). ZUGFeRD verlangt ein
**PDF/A-3** mit eingebetteter XML-Datei. Die bisherigen Belege (ReportLab, ADR 0003) sind kein
PDF/A: Sie nutzen die nicht eingebettete Standardschrift Helvetica und haben kein Farbprofil.

Außerdem sollen die Verkaufsbelege auf **eigenen Formularen** (Briefpapier als PDF) gedruckt
werden können (Nr. 66). VAMIREO braucht dafür eine Bibliothek, die PDF-Seiten übereinanderlegen
kann.

## Entscheidung
1. **XML mit `drafthorse`** (Apache-2.0, pretix): bildet das ZUGFeRD-Datenmodell (UN/CEFACT CII
   D16B) 1:1 ab und prüft jede erzeugte XML gegen die offiziellen **XSD** (FeRD, Lizenz erlaubt
   die Weitergabe mit Software). Profil **EN 16931** (`urn:cen.eu:en16931:2017`); für Kunden mit
   Leitweg-ID zusätzlich die **XRechnung** in CII-Syntax
   (`urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0`). Eigene
   XML-Erzeugung von Hand ist fehleranfälliger.
2. **PDF-Verarbeitung mit `pypdf`** (BSD, reines Python): OutputIntent und Metadaten ergänzen,
   XML einbetten (über `drafthorse.pdf.attach_xml`), Formulare unterlegen. `lxml` kommt als
   Abhängigkeit von `drafthorse` hinzu (Binärpaket, BSD).
3. **PDF/A-3b** für alle ausgegebenen Rechnungen, Gutschriften und Stornorechnungen:
   - Schrift **Liberation Sans 2.1.5** (SIL Open Font License, liegt mit Lizenztext unter
     `app/reports/fonts/`), eingebettet in alle Verkaufsbelege. Sie ist metrisch gleich zu
     Helvetica/Arial, das Layout bleibt.
   - **sRGB-Farbprofil** als OutputIntent; Pillow (littleCMS) erzeugt das Profil, es liegt keine
     Profildatei im Repository.
   - XMP-Metadaten mit `pdfaid:part=3` und der Factur-X-Erweiterung, eingebettete Datei
     `factur-x.xml` mit `AFRelationship /Alternative`.
4. **Belegarten und Beträge:** Rechnung `380`; Gutschrift und Stornorechnung `381`
   (Rechnungskorrektur) mit Bezug auf die berichtigte Rechnung (BT-25). Bei Bruttopreisen werden
   die Nettobeträge je Position so verteilt, dass sie je Steuersatz genau die Nettosumme des
   Belegs ergeben (BR-S-08); der Gesamtrabatt wird je Steuersatz als Nachlass auf Belegebene
   ausgewiesen. PDF und XML zeigen dieselben Summen.
5. **Prüfung:** Jede XML wird beim Ausgeben gegen die XSD geprüft; schlägt das fehl, wird der
   Beleg **nicht** ausgegeben. Die Schematron-Regeln (EN 16931, XRechnung) und die
   PDF/A-Konformität lassen sich in Python nicht vollständig prüfen (XSLT 2.0, veraPDF). Die Tests
   prüfen deshalb den Aufbau (Schriften eingebettet, OutputIntent, XMP, Anhang, Summenregeln);
   Entwickler prüfen Musterbelege zusätzlich lokal mit dem Mustang-Validator (Apache-2.0, Java)
   – nur als Entwicklungswerkzeug, keine Laufzeitabhängigkeit und **kein externer Dienst**
   (TECH-006).
6. **Archiv (E5):** Beim Ausgeben werden das PDF (mit eingebetteter XML), die XML und – bei
   Leitweg-ID – die XRechnung in `erp_invoice_documents` mit SHA-256 gespeichert. Abruf und
   E-Mail-Versand liefern genau diese Dateien.
7. **Eigene Formulare (Nr. 66):** Die Formulare liegen als PDF in der Datenbank (versioniert mit
   „gültig ab“, unveränderlich). VAMIREO setzt den Belegtext ohne Briefkopf, Absenderzeile und
   Fußzeile und legt jede Seite mit `pypdf` auf Seite 1 bzw. die Folgeseite des Formulars. Beim
   Hochladen gelten die Prüfungen aus ADR 0003 (Virenprüfung, kein JavaScript) und zusätzlich: A4
   hoch, ein oder zwei Seiten, keine Formularfelder, keine Verschlüsselung, alle Schriften
   eingebettet. Ohne Formular bleibt der bisherige Briefkopf aus den Firmendaten (v1).

## Konsequenzen
- Neue Abhängigkeiten: `drafthorse`, `pypdf` (und `lxml`). Beide sind reines Python bzw.
  verbreitete Binärpakete ohne Systembibliotheken; das Docker-Image ändert sich nicht.
- Die Verkaufsbelege sehen gleich aus, nutzen aber Liberation Sans statt Helvetica.
- Ein hochgeladenes Formular, das selbst nicht PDF/A-tauglich ist (z. B. Transparenzen mit
  falschem Farbraum), kann die PDF/A-Konformität einer Rechnung verletzen. Die Prüfung beim
  Hochladen fängt die häufigsten Fehler ab; die Verantwortung trägt die ERP-Administration (F10).
- Die Pflichtangaben im XML kommen aus den Firmendaten (F10). Für die XRechnung braucht es
  zusätzlich einen Ansprechpartner für Rechnungen, Telefon und E-Mail in den Firmendaten.
