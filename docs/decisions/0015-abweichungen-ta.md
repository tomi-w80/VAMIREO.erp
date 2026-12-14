# ADR 0015 – Abweichungen von den technischen Anforderungen bei der Herauslösung

> In VAMIREO.erp übernommen aus VAMIREO.doku 0.5.5 (Commit `b204eea`); Nummer beibehalten. Aussagen über VAMIREO.doku gelten sinngemäß für VAMIREO.erp, soweit ADR 0021 nichts anderes sagt.

- **Status:** Angenommen (mit VAMIREO.doku 0.1.0)
- **Datum:** 2026-12-12
- **Bezug:**
  - `docs/ANFORDERUNG_HERAUSLOESUNG.md`: HL-001, HL-002, HL-103, HL-202, HL-203, HL-801
  - `TECHNISCHE_ANFORDERUNGEN_VAMIREO.md` in `tomi-w80/VAMIREO.sys` (Fassung 1.3, im Folgenden **TA**): §2.1, §14, §16.1, TA-M01–M05
  - ADR 0001, 0008, 0014; Pflichtenheft SEC-003

## Kontext

VAMIREO.doku wird aus VAMIREO 0.37.5 (Commit `25d33ec`) herausgelöst, nicht neu gebaut (ADR 0014).
Die TA beschreiben den Stand, den neue VAMIREO-Anwendungen haben sollen. TA §16.1 verlangt den
Umstieg bestehender Anwendungen nicht. HL-801 verlangt, die verbleibenden Abweichungen per ADR zu
begründen und die Angleichung im `ENTWICKLUNGSPLAN.md` nach 1.0.0 einzuplanen.

Bereits in HL-801 genannt und hier nur festgehalten:
- React 18 statt 19,
- Datenabruf ohne TanStack Query,
- eigene Jobtabelle mit Worker-Dienst statt Celery und Redis (ADR 0001).

Mit PostgreSQL 17 (HL-201) ist die Datenbank dagegen bereits auf dem Stand der TA.

## Entscheidung

### a) Innere Paketstruktur des Backends bleibt wie in der Quelle

Die oberste Ordnerstruktur folgt TA §14 (HL-001). Innerhalb von `backend/app/` bleibt die
Aufteilung der Quelle erhalten (`api/`, `auth/`, `core/`, `db/`, `documentation/`, `files/`,
`mail/`, `messaging/`, `reports/`, `stammdaten/` sowie einzelne Module wie `access.py`,
`permissions.py`, `models.py`, `worker.py`). Es gibt **keine** Aufteilung in `authz/`,
`services/` und `workers/`. Die tatsächliche Struktur beschreibt `docs/ARCHITEKTUR.md`.

Begründung: Ein Umbau der Pakete hätte fast jede Datei und jeden Test berührt, ohne das Verhalten
zu ändern. Er erschwert den Nachweis, dass doku fachlich unverändert bleibt (HL-105).

### b) Grundmigration 0001 führt einen Schema-Abzug aus

Die Grundmigration `backend/migrations/versions/20261212_0001_grundschema.py` erzeugt das Schema
nicht mit von Hand geschriebenen `op.create_table`-Aufrufen. Sie führt die Datei
`backend/migrations/grundschema_0_37_5.sql` aus. Diese Datei ist ein `pg_dump --schema-only` einer
Datenbank mit allen Migrationen von VAMIREO 0.37.5, ohne die Tabellen und Funktionen von
VAMIREO.erp (`erp_*`) und VAMIREO.project (`prj_*`). Sie enthält auch die Trigger, die
`audit_events`, `client_history`, `documentation_versions`, `documentation_addenda` und
`signatures` nur anfügbar halten.

Nur die neue Warteschlange `mail_jobs` (HL-103) legt die Migration mit `op.create_table` an.
Danach trägt sie die Startwerte ein (Kataloge und Rechte je Rolle).

Nachweis (HL-203) in `backend/tests/test_grundschema.py`:
- Spalte für Spalte (Name, Typ, Länge, Nullbarkeit) gegen `backend/tests/fixtures/schema_0_37_5.json`,
  ausgelesen aus der Quelle 0.37.5; einzige zulässige Abweichung ist `mail_jobs`;
- die Trigger für die nur anfügbaren Tabellen sind vorhanden;
- die Kundennummer bleibt Text (HL-204).

Die Prüfungen gegen die migrierte Datenbank laufen nur gegen PostgreSQL (`LH_TEST_DATABASE_URL`).
Zusätzlich stellt `alembic check` in der CI fest, dass Modelle und migriertes Schema übereinstimmen.

Begründung: Ein Abzug ist genau das Schema, das in der Quelle läuft. Von Hand nachgeschriebene
Tabellen könnten in Einzelheiten (Längen, Standardwerte, Indizes, Trigger) unbemerkt abweichen. Das
gefährdet die Übernahme der Testdaten mit `pg_dump --data-only` (HL-302, HL-305).

Die SQL-Datei wird **nicht** von Hand geändert. Jede weitere Schemaänderung ist eine eigene
Alembic-Migration mit Up und Down (HL-202).

### c) Willkommens- und Passwort-Mail gehen direkt, nicht über die Warteschlange

HL-103 nennt Willkommens-Mail, Passwort-Mail und Versionshinweis als Inhalt der Warteschlange
`mail_jobs`. Umgesetzt ist das nur für den **Versionshinweis**.

Willkommens-Mail und Passwort-Mail enthalten das Startpasswort bzw. das neue Passwort. Ein
Versandauftrag wird erst später vom Worker ausgeführt; dafür müsste das Passwort im Klartext in der
Datenbank stehen, bis die Mail verschickt ist. Das widerspricht SEC-003 und Nr. 39 („das Passwort wird
nur in die Nachricht geschrieben – nicht gespeichert“). Diese Mails werden deshalb wie in der Quelle
sofort von der API verschickt (`backend/app/mail/welcome.py`). Schlägt der Versand fehl, wird das
Konto trotzdem angelegt und die Administration erhält einen Hinweis (Nr. 39).

Damit weicht die Umsetzung vom Wortlaut von HL-103 ab. Seit 0.4.0 kommen auch diese Mails aus den
pflegbaren Vorlagen und gehen über den in Sys eingestellten Mailserver (ADR 0018); im
Versandprotokoll erscheinen sie nicht, ihr Versand steht im Protokoll. Der Zweck von HL-103 – eine allgemeine
Warteschlange der Grundausstattung ohne project-Bezüge, mit Worker-Dienst und Wiederholung – ist
erfüllt. Ob Begrüßungen ohne Passwort (z. B. für AD-Konten, Nr. 48) später über die Warteschlange
laufen sollen, ist nicht entschieden.

### d) Die Git-Historie der Quelle wird nicht übernommen

Das Repository beginnt mit einem eigenen ersten Commit (HL-002). Die Historie der Quelle enthält
untrennbar Code von VAMIREO.erp und VAMIREO.project. Die Herkunft (Quelle `tomi-w80/VAMIREO`,
Version 0.37.5, Commit `25d33ec`) steht im ersten Commit, in `README.md` und in `CHANGELOG.md`.
Wer die frühere Entwicklung nachvollziehen will, sieht im Quell-Repository nach.

## Folgen

- Die Abweichungen a) sowie React 18, TanStack Query und Celery/Redis werden im
  `ENTWICKLUNGSPLAN.md` als Angleichung **nach 1.0.0** geführt.
- Die Datei `grundschema_0_37_5.sql` bleibt dauerhaft Teil des Repositorys; sie ist die Grundlage
  der Migration 0001 und darf nicht nachträglich verändert werden.
- Passwörter werden nie in `mail_jobs` gespeichert. Neue Mailarten mit Geheimnissen dürfen nicht
  über die Warteschlange laufen; `backend/app/mail/outbox.py` sagt das ausdrücklich.
- Fehlgeschlagene Willkommens- und Passwort-Mails werden nicht automatisch wiederholt. Die
  Systemadministration setzt in diesem Fall das Passwort neu und verschickt es erneut.
- Für Fragen zur früheren Entwicklung bleibt das Quell-Repository maßgeblich.

## Verworfen

- **Paketstruktur nach TA §14 schon in 0.1.0:** großer Umbau ohne fachlichen Nutzen, erschwert HL-105.
- **Grundschema als Folge von `op.create_table`:** höheres Risiko unbemerkter Abweichungen von der Quelle.
- **Passwort-Mails über die Warteschlange mit verschlüsseltem Passwort:** das Passwort läge trotzdem
  (verschlüsselt) in der Datenbank und in Sicherungen; der Schlüssel läge auf demselben Server.
- **Übernahme der Git-Historie mit nachträglich entferntem ERP- und project-Code:** aufwendig und
  fehleranfällig; die alte Historie bliebe trotzdem im Quell-Repository lesbar.
