# ADR 0010 – Kamera-Scan von QR-Codes und Barcodes im Browser

> In VAMIREO.erp übernommen aus VAMIREO 0.37.5 (Commit `25d33ec`); Nummer beibehalten. Geschrieben, als VAMIREO.erp ein Modul der Plattform VAMIREO war; seit ADR 0021 eine eigenständige Anwendung.

- **Status:** Angenommen (Projektleitung, 24.11.2026) – im Einsatz sind nur QR-Codes; iPhone und Android müssen diese lesen
- **Datum:** 2026-11-24
- **Bezug:** ERP-Pflichtenheft UI-ERP-007 (Scan-/Etikettenmodus, Kamera sofern freigegeben), ART-007;
  offene Frage Nr. 45

## Kontext
Auf mobilen Geräten sollen Artikel über den QR-Code der VAMIREO-Etiketten (Artikelnummer) erfasst
werden, statt die Nummer abzutippen. Browser bieten dafür unterschiedlich viel: Chrome/Edge auf
Android haben einen eingebauten Barcode-Leser (`BarcodeDetector`), Safari auf iPhone/iPad und
Firefox nicht.

## Entscheidung
1. **Kamera im Browser** über `getUserMedia` (Rückkamera). Bilder werden nur im Gerät ausgewertet,
   nichts wird gespeichert oder übertragen; übertragen wird nur der gelesene Text wie bei einer
   Eingabe von Hand.
2. **Erkennung:** zuerst der eingebaute `BarcodeDetector` (QR, EAN-13/-8, UPC, Code 128/39).
   Fehlt er, liest die Bibliothek **jsQR 1.4.0** (Apache-2.0, reines JavaScript, ohne WebAssembly,
   ohne Netzwerkzugriff) nur QR-Codes. jsQR wird erst beim Öffnen der Kamera nachgeladen.
3. **Sicherheits-Header:** `Permissions-Policy: camera=(self)` statt `camera=()` – Kamera nur für
   VAMIREO selbst, nicht für eingebettete Fremdinhalte. CSP bleibt unverändert.
4. Ohne Kamera, ohne HTTPS oder bei verweigerter Freigabe erscheint kein Scan-Knopf bzw. eine
   verständliche Meldung; die Eingabe von Hand bleibt immer möglich.

## Folgen
- Neue Laufzeitabhängigkeit im Frontend (jsQR, ca. 40 kB komprimiert, separat geladen).
- Auf iPhone/iPad werden nur QR-Codes gelesen, keine EAN-Strichcodes. Das genügt laut Projektleitung
  (Nr. 45), weil nur QR-Codes verwendet werden.
- Kamera funktioniert nur über HTTPS (Browser-Vorgabe); der Pilotbetrieb läuft bereits über HTTPS.

## Verworfen
- **ZXing (JavaScript):** liest mehr Formate, aber deutlich größer und nur noch eingeschränkt gepflegt.
- **ZXing-WebAssembly / Polyfill „barcode-detector“:** lädt WebAssembly standardmäßig von einem CDN
  (externe Abhängigkeit, TECH-006) und bräuchte eine CSP-Lockerung.
- **Foto hochladen statt Live-Kamera:** umständlicher im Lager, keine Verbesserung beim Datenschutz.
