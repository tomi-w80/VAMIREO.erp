# ADR 0004 – Konfigurierbare Rechte je Rolle („Rollen & Rechte“)

> In VAMIREO.erp übernommen aus VAMIREO.doku 0.5.5 (Commit `b204eea`); Nummer beibehalten. Aussagen über VAMIREO.doku gelten sinngemäß für VAMIREO.erp, soweit ADR 0021 nichts anderes sagt.

> Übernommen aus VAMIREO 0.37.5; Nummer beibehalten.

- **Status:** Angenommen
- **Datum:** 2026-11-10
- **Bezug:** AUTH-001, AUTH-002, AUTH-009, AUTH-010, SEC-001; offene Fragen Nr. 22–26

## Kontext
Rechte waren bisher fest im Code an Rollen gebunden. Im Alltag ändern sich Zuständigkeiten
(Nr. 24, 25), und künftig soll VAMIREO in weiteren Bereichen genutzt werden. Jede Änderung
hätte eine neue Programmversion erfordert.

## Entscheidung
1. **Rechte-Katalog im Code** (`app/permissions.py`): Schlüssel, Bereich, Bezeichnung,
   Standardrollen, vergebbare Rollen. Die Vergabe steht in der Tabelle `role_permissions`
   (Rolle, Recht). Fehlt eine Zeile, gilt **kein Recht** (default deny).
2. **Serverseitige Prüfung** jeder Aktion über `require_permission`/`check`. Die Oberfläche
   erhält die eigenen Rechte über `/auth/me` und blendet nur ein und aus.
3. **Feste Rollen** (Betreuungskraft, Leitung, Organisationsadministration) als Spalten;
   eigene Rollen sind eine spätere Erweiterung (Entscheidung Nr. 26).
4. **Nur die Organisationsadministration** vergibt Rechte. Jede Änderung wird im append-only
   Prüfprotokoll festgehalten (wer, wann, erteilt/entzogen; Rücksetzen gekennzeichnet).
5. **Bewusst nicht konfigurierbar:**
   - *welche* Klienten jemand sieht – allein Gruppen- und Direktzuordnungen (AUTH-002);
   - Rechte, die Zugriff auf **alle** Klienten geben (Klientenstammdaten, CSV, Gruppen &
     Zuordnungen), nur für die Organisationsadministration vergebbar (Nr. 11);
   - Benutzerverwaltung (fest Systemadministration) und Rechtevergabe (fest
     Organisationsadministration) – damit sich niemand aussperren kann;
   - Grundrechte der Dokumentation (Nr. 15–18), weil Signaturen und Versionen daran hängen.
6. **Startwerte** = die bisherigen Entscheidungen (Migration 0010). Ein Test stellt sicher, dass
   Migration und Code-Katalog übereinstimmen.

## Konsequenzen
- Neue Rechte brauchen einen Eintrag im Katalog **und** eine Migration mit Startwerten.
- Rechteänderungen wirken sofort; geöffnete Oberflächen anderer Benutzer zeigen sie nach dem
  nächsten Neuladen, der Server prüft aber immer den aktuellen Stand.
- Das Rollen- und Rechtemodell ist vor dem Go-live mit dem Datenschutzbeauftragten abzustimmen
  (SEC-001); die Übersicht und ihr Änderungsverlauf dienen dafür als Grundlage.
