# ADR 0009 – VAMIREO.erp als Modul der bestehenden Anwendung

> In VAMIREO.erp übernommen aus VAMIREO 0.37.5 (Commit `25d33ec`); Nummer beibehalten. Geschrieben, als VAMIREO.erp ein Modul der Plattform VAMIREO war; seit ADR 0021 eine eigenständige Anwendung.

- **Status:** Angenommen (Projektleitung, 17.11.2026)
- **Datum:** 2026-11-17
- **Bezug:** ERP-Pflichtenheft v1.2 (`docs/erp/pflichtenheft.md`) PLAT-001…006, AUTH-ERP-001…005,
  DB-ERP-001…005, API-001/002; Ist-Analyse `docs/erp/ist-analyse.md`; offene Fragen Nr. 37, 40, 41

## Kontext
Die Lebenshilfe braucht eine Warenwirtschaft mit Lager, Stücklisten, Fertigung und Rösterei.
Das Pflichtenheft verlangt ausdrücklich keine zweite Plattform: gleiche Anmeldung, gleiche Rollen,
VAMIREO.doku darf nicht beeinträchtigt werden.

## Entscheidung
1. **Modul im bestehenden Monolithen:** Code unter `apps/backend/app/erp/` und
   `apps/backend/app/api/erp/`, Oberfläche unter `apps/frontend/src/erp/`, Schnittstelle unter
   `/api/erp/v1`. Dieselbe Datenbank, dieselbe Alembic-Kette. Kein neuer Dienst, kein neuer Stack.
2. **Eigene Tabellen** mit Präfix `erp_`. Fremdschlüssel in bestehende Tabellen nur auf `users`
   und `departments`. Bestehende Tabellen werden nicht verändert.
3. **Feste Rollen** Lager, Lagerleitung, ERP-Administration, ERP-Revision; Rechte je Rolle per
   Häkchen (Bereich „ERP“). Doku-Rechte können nur Doku-Rollen, ERP-Rechte nur ERP-Rollen erhalten.
4. **Modulzugang:** VAMIREO.doku nur mit Doku-Rolle, serverseitig für alle Doku-Endpunkte;
   VAMIREO.erp nur mit ERP-Rolle. Die Systemadministration hat keinen Fachzugriff.
5. **Lagerbezug** nach dem Vorbild der Doku (Nr. 42): Lagergruppen (`erp_warehouse_groups`),
   Mitarbeiter/Gruppe, Lager/Gruppe und Mitarbeiter/Lager direkt. Ohne Recht „Alle Lager sehen“
   nur diese Lager – auch in Listen, Summen und der Übersicht. Fremde Lager antworten mit 404.
6. **Mengen und Preise** als `NUMERIC` und `Decimal`; in JSON als Zeichenkette.
7. **Geschäftspartner** in eigenem Stamm, getrennt von den Kontaktpersonen der Klientenakte.
8. **Tests** zu Mengen und Gleichzeitigkeit laufen auf PostgreSQL (CI), weil SQLite weder echte
   Dezimalzahlen noch Zeilensperren kennt.

## Folgen
- Rollen und Rechtematrix wachsen um vier Spalten.
- Ein reines Systemadministrator-Konto sieht VAMIREO.doku nicht mehr.
- Buchungen (0.22.0) bauen auf einem eigenen Buchungskern mit Journal, Salden, Sperren und
  Idempotenz auf (`docs/erp/architektur.md` §5).

## Verworfen
- **Eigener Dienst oder eigene Datenbank:** doppelte Anmeldung und Rechte, Widerspruch zu PLAT-002.
- **Kontaktpersonen als Lieferantenstamm:** würde Betreuungsdaten für ERP-Rollen sichtbar machen.
- **Frei anlegbare Rollen jetzt:** eigenes Vorhaben; feste Rollen genügen für den Start.
