# ADR 0014 – Herauslösung von VAMIREO.doku als eigenständige Anwendung

> In VAMIREO.erp übernommen aus VAMIREO.doku 0.5.5 (Commit `b204eea`); Nummer beibehalten. Aussagen über VAMIREO.doku gelten sinngemäß für VAMIREO.erp, soweit ADR 0021 nichts anderes sagt.

> Übernommen aus VAMIREO (Stand nach 0.37.5, Commit `0291c64`); Nummer beibehalten. „Dieses Repository“ meint im folgenden Text das Quell-Repository `tomi-w80/VAMIREO`.

- **Status:** Angenommen (Projektleitung, 12.12.2026)
- **Datum:** 2026-12-12
- **Bezug:**
  - `TECHNISCHE_ANFORDERUNGEN_VAMIREO.md` in `tomi-w80/VAMIREO.sys` (Fassung 1.3): TA-G03, TA-G04, TA-OE-05, TA-OE-09, §16.1
  - ADR 0001, 0007, 0009, 0012
  - offene Frage Nr. 71
  - Anforderung `docs/ANFORDERUNG_HERAUSLOESUNG.md` in `tomi-w80/VAMIREO.doku`

## Kontext

Die technischen Anforderungen für VAMIREO-Projekte sehen eigenständige Anwendungen vor, jede mit eigenem Repository, eigenen Versionen und eigenem Betrieb. So sollen Konflikte zwischen den Anwendungen vermieden werden (TA-G03, TA-OE-05).

Bisher ist VAMIREO ein Gesamtsystem mit den Modulen doku, erp, project und sys. Sie teilen sich eine Datenbank, eine Benutzerverwaltung und eine Versionsnummer. Eine Änderung an doku erfordert deshalb ein Release des Gesamtsystems und umgekehrt. Das trifft gerade jetzt zu: Der ERP-Pilot geht in die heiße Phase.

Die Projektleitung hat das Repository `tomi-w80/VAMIREO.doku` eingerichtet. Der neue Server soll unter eigener Domain hinter dem nginx der Einrichtung laufen. Im doku-Bereich liegen derzeit nur Testdaten; sie sollen trotzdem übernommen werden.

## Entscheidung

1. **VAMIREO.doku wird herausgelöst**, nicht neu gebaut.
   - Der Code von doku und der Grundausstattung (Anmeldung, AD, Benutzer, Rollen und Rechte, Organisation, Audit, Mail, Info, PWA) wird aus 0.37.5 in `tomi-w80/VAMIREO.doku` übernommen.
   - Er wird dort auf die Grundausstattung der TA gebracht.
   - Ein Neubau auf der Technik von VAMIREO.recruiting wurde verworfen: Der Aufwand wäre etwa doppelt so hoch und das Risiko für die erprobte Fachlichkeit und die Offline-Schnelldokumentation (ADR 0007) zu groß.
2. **Abweichungen** von TA §2.1 werden im neuen Repository per ADR begründet und dort als spätere Angleichung eingeplant: React 18, keine TanStack Query, Worker mit eigener Jobtabelle statt Celery und Redis. TA §16.1 verlangt den Umstieg bestehender Anwendungen nicht. PostgreSQL 17 wird bei der Herauslösung eingeführt.
3. **Die Testdaten des doku-Bereichs werden übernommen.**
   - Das geschieht per Ausfuhr aus der Datenbank (`pg_dump --data-only`, feste Tabellenliste) und dem Archiv der doku-Dateiordner.
   - In VAMIREO ist dafür **keine Codeänderung** nötig.
   - Das Einspielen und das Übernahmeprotokoll (nur Zeilenzahlen und Prüfsummen) sind Teil von VAMIREO.doku.
4. **VAMIREO.erp und VAMIREO.project bleiben unangetastet.** Die Herauslösung ändert in diesem Repository weder Code noch Daten von erp, project oder der gemeinsamen Benutzer-, AD- und sys-Verwaltung.
5. **Die Umstellung erfolgt vor dem ERP-Pilot** (Nr. 71 b), der auf dieser Instanz weiterläuft.
   - Bei der Umstellung wird doku hier **ohne neue Version** gesperrt: Allen Benutzern werden die doku-Rollen entzogen.
   - Erst **nach dem ERP-Pilot** folgt eine eigene Version, die nur den doku-Bereich entfernt: Reiter, Endpunkte und doku-Rechte entfallen, die Testdaten werden mit Löschnachweis gelöscht.
   - Bis dahin wird doku hier weder fachlich weiterentwickelt noch entfernt; es gibt nur Fehlerbehebungen.
   - Das Recht „Fachbereiche pflegen“ hängt an der Organisationsadministration, einer doku-Rolle. Die Fachbereiche nutzt auch ERP (Standorte). Sie müssen deshalb vor der Sperre fertig gepflegt sein.
6. Die **Anforderungen im Einzelnen** (HL-001 ff.), Arbeitspakete, Abnahme und Umstellung stehen in `docs/ANFORDERUNG_HERAUSLOESUNG.md` im Repository `tomi-w80/VAMIREO.doku`.

## Folgen

- Für Anwender von doku ändern sich mit der Umstellung:
  - die Adresse;
  - die App-Installation (die PWA ist an die Domain gebunden);
  - die Anmeldung der Administration (Zwei-Faktor);
  - das Handbuch: in der Anwendung statt als PDF.

  Vor der Umstellung müssen alle Geräte ihre noch nicht gesendeten Offline-Einträge übertragen.
- Bis zu einem zentralen Anmeldedienst (TA-OE-11) gibt es zwei Benutzerverwaltungen. Über das AD bleibt der Pflegeaufwand gering.
- Das Handbuch dieses Repositories verliert mit der Abschaltung die Teile A und B. Die Grundlagen (Anmelden, Oberfläche, Profil) bleiben für erp und project erhalten.
- Für erp und project ändert sich bis zur Abschaltung nichts.
- VAMIREO.doku läuft unter `doku.vamireo.meine-lebenshilfe.cloud`; die Adresse bleibt anpassbar (Nr. 71 a).
- Kerberos für den Terminalserver, die Offline-Schnelldokumentation, die Bedienung auf mobilen Geräten und die WhatsApp-Anbindung kommen mit (Nr. 71 c, d).
