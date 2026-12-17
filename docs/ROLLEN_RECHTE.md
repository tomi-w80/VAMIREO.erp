# Rollen und Rechte

Stand: VAMIREO.erp 0.5.0 (17.12.2026). Quelle: `backend/app/models.py` (Rollen),
`backend/app/permissions.py` (Rechte-Katalog und Standardwerte), `backend/app/auth/deps.py`,
`backend/app/erp/access.py` (Lagerzuordnung) und die Router unter `backend/app/api/` und
`backend/app/api/erp/`. Grundlage: Pflichtenheft §4, ADR 0004, Entscheidungen Nr. 26, 41, 42 und 65
der Quelle VAMIREO 0.37.5.

## 1. Grundsätze

- **Default deny:** Jeder Endpunkt prüft serverseitig Anmeldung und, wo nötig, Rolle oder Recht.
  Die Oberfläche blendet nur ein und aus; sie ist keine Zugriffskontrolle (AUTH-001).
- **Reiter erp** nur mit einer ERP-Rolle (Lager, Lagerleitung, ERP-Administration, ERP-Revision,
  Auftragsbearbeitung); serverseitig verlangt jeder Endpunkt unter `/api/erp/v1` eine ERP-Rolle
  (`require_erp`, AUTH-ERP-001) **und** das jeweilige Recht. Die Systemadministration hat keinen
  fachlichen Zugriff.
- **Welche Lager** jemand sieht, regelt allein die Lagerzuordnung (Abschnitt 5) – außer bei Rollen
  mit dem Recht „Alle Lager sehen“. Rechte erweitern sonst nie den Kreis der sichtbaren Lager.
- Rechte und Rollen enthalten nur erp und sys; Rechte für Dokumentation oder Projekte gibt es nicht.

## 2. Rollen

| Schlüssel | Bezeichnung | Bereich | Aufgabe |
|---|---|---|---|
| `erp_storekeeper` | Lager | erp | Bestände ansehen, Ein-, Aus- und Umlagern, Wareneingang, Rückmeldungen und Chargen in den zugeordneten Lagern |
| `erp_lead` | Lagerleitung | erp | Artikel, Stücklisten, Preise, Korrekturen und Storno, Fertigungsaufträge, Bestellungen freigeben und versenden; sieht alle Lager |
| `erp_admin` | ERP-Administration | erp | Standorte, Lager, Lagerplätze, Kataloge, Fachbereiche, Arbeitsgruppen, Firmendaten und Formulare, Lagerzuordnung; sieht alle Lager |
| `erp_auditor` | ERP-Revision | erp | nur lesen; sieht alle Lager |
| `erp_sales` | Auftragsbearbeitung | erp | Kunden, Preise, Angebote, Aufträge, Lieferscheine, Retouren, Rechnungen |
| `system_admin` | Systemadministration | sys | Benutzerkonten, **Rollen und Rechte**, Organisation, Verzeichnisdienst, E-Mail-Versand, Einstellungen, Audit-Protokoll; **kein** ERP-Zugriff |
| `directory_admin` | Verzeichnis-Administration (AD) | sys | Verbindungstest der AD-Anbindung und Einrichtung der Windows-Anmeldung (AUTH-006) |

Ein Konto kann mehrere ERP-Rollen haben. **Administrationsrollen** (`system_admin`,
`directory_admin`) gibt es nur an **lokalen** Konten, immer mit Zwei-Faktor-Anmeldung und nie
zusammen mit ERP-Rollen (HL-401, HL-402, TA-P01, TA-A04): Wer fachlich arbeitet und administriert,
hat ein AD-Konto und ein lokales Administrationskonto (z. B. `admin.mmeyer`).
`python -m app.cli create-admin` legt ein lokales Konto nur mit Systemadministration an.

## 3. Rollengebundene Rechte (nicht konfigurierbar)

Diese Rechte hängen fest an einer Rolle. Sie erscheinen nicht in der Rechte-Matrix und lassen sich
nicht umverteilen – damit sich niemand aussperren kann und technische und fachliche Administration
getrennt bleiben (AUTH-006, AUTH-009, ADR 0004).

| Rolle | Feste Rechte | Prüfung im Code |
|---|---|---|
| Systemadministration | Benutzer anlegen, ändern, sperren, entsperren, löschen (nur Konten ohne fachliche Spuren, Nr. 47); Rollen setzen; Passwort zurücksetzen; Begrüßung erneut senden; Zwei-Faktor anderer Konten zurücksetzen; AD-Konten übernehmen, verknüpfen und lösen; AD-Abgleich; Zuordnungen kopieren | `SystemAdmin` (`require_roles(Role.SYSTEM_ADMIN)`) in `api/admin.py`, `api/directory.py` |
| Systemadministration | Rollen und Rechte ansehen, ändern, zurücksetzen, Änderungsverlauf; Organisation und Logo, Impressum, Datenschutz; E-Mail-Versand (Mailserver, Vorlagen, Testnachricht, Warteschlange, Versionshinweis); Einstellungen (VAMIREO-Anwendungen); Audit-Protokoll | `SystemAdmin` in `api/permissions.py`, `api/organization.py`, `api/mail.py`, `api/system.py` |
| Verzeichnis-Administration | AD-Verbindung testen; Windows-Anmeldung einrichten (Kerberos-Bereich, ein/aus); AD-Status ansehen (auch Systemadministration) | `DirectoryAdmin` bzw. `UserAdmin` in `api/directory.py` |

Weitere feste Regeln:
- Die Rolle Verzeichnis-Administration kann in der Oberfläche nur vergeben oder entziehen, wer sie
  selbst hat. Die erste Vergabe geht über die Server-Konsole:
  `python -m app.cli grant-directory-admin <benutzername>`.
- Die eigene Rolle Systemadministration kann man sich nicht selbst entziehen; das eigene Konto kann
  man nicht sperren.
- Niemand kann die eigenen Rollen erweitern (TA-A04).
- Administrationsrollen an AD-Konten sind unwirksam (`User.role_names`) und lassen sich nicht
  vergeben (`auth/role_rules.py`).
- Administrations- und ERP-Rollen auf einem Konto lehnt der Server ab. Bestehende Mischkonten
  wären unter *sys → Benutzer* markiert (`role_warning`).

## 4. Rechte-Katalog (konfigurierbar)

Die Systemadministration vergibt diese Rechte unter **sys → Benutzer und Rechte → Rollen und
Rechte** per Häkchen an die fünf ERP-Rollen (Nr. 26). Gespeichert wird in `role_permissions`; jede
Änderung steht im Prüfprotokoll. Prüfung am Endpunkt mit `Perm(…)`/`require_permission` bzw.
`check(…)`. Ein Recht, das nicht im Katalog steht, führt zu einem Fehler statt zu einer Freigabe.
Systemadministration und Verzeichnis-Administration sind keine Spalten der Matrix und erhalten
keine dieser Rechte. Alle Rechte dürfen jeder der fünf ERP-Rollen gegeben oder genommen werden.

Standardwerte (Startwerte der Grundmigration, gleich `app.permissions.default_grants()`).
Spalten: **L** = Lager, **LL** = Lagerleitung, **EA** = ERP-Administration, **ER** = ERP-Revision,
**AB** = Auftragsbearbeitung.

| Bereich | Recht (Schlüssel) | Bezeichnung | L | LL | EA | ER | AB |
|---|---|---|:-:|:-:|:-:|:-:|:-:|
| Stammdaten | `departments.manage` | Fachbereiche pflegen (Zuordnung der Standorte) | – | – | ✔ | – | – |
| Stammdaten | `erp.items.read` | Artikel ansehen | ✔ | ✔ | ✔ | ✔ | ✔ |
| Stammdaten | `erp.items.edit` | Artikel anlegen und ändern | – | ✔ | ✔ | – | – |
| Stammdaten | `erp.items.csv` | Artikel, Preise, Partner per CSV | – | ✔ | ✔ | – | – |
| Stammdaten | `erp.prices.read` | Einkaufs- und Verkaufspreise ansehen | – | ✔ | ✔ | – | ✔ |
| Stammdaten | `erp.prices.edit` | Preise pflegen, auch Material- und Lohnanteil | – | ✔ | ✔ | – | ✔ |
| Stammdaten | `erp.partners.read` | Kunden und Lieferanten ansehen | – | ✔ | ✔ | ✔ | ✔ |
| Stammdaten | `erp.partners.edit` | Kunden und Lieferanten pflegen, auch Ansprechpartner | – | ✔ | ✔ | – | ✔ |
| Stammdaten | `erp.catalogs.manage` | Einheiten, Artikel- und Preisgruppen, Steuersätze (mit DATEV-BU-Schlüssel) und E-Mail-Texte der Belege pflegen | – | ✔ | ✔ | – | – |
| Stammdaten | `erp.workgroups.manage` | Arbeitsgruppen mit Kostenstelle pflegen | – | – | ✔ | – | – |
| Lager | `erp.warehouses.manage` | Standorte, Lager und Lagerplätze pflegen | – | – | ✔ | – | – |
| Lager | `erp.warehouses.all` | Alle Lager sehen (ohne Lagerzuordnung) | – | ✔ | ✔ | ✔ | – |
| Lager | `erp.warehouses.tax` | Freilager kennzeichnen (Kaffeesteuer) | – | – | ✔ | – | – |
| Lager | `erp.assignments.manage` | Lagerzuordnung der Mitarbeitenden | – | – | ✔ | – | – |
| Chargen | `erp.batches.read` | Chargen ansehen (Chargenverwaltung) | ✔ | ✔ | ✔ | ✔ | ✔ |
| Chargen | `erp.batches.create` | Chargen anlegen (beim Einlagern und im Wareneingang) | ✔ | ✔ | – | – | – |
| Chargen | `erp.batches.edit` | Chargenstammdaten bearbeiten | ✔ | ✔ | – | – | – |
| Chargen | `erp.batches.release` | Chargen prüfen und freigeben | ✔ | ✔ | – | – | – |
| Chargen | `erp.batches.block` | Chargen sperren, in Quarantäne setzen oder als zurückgerufen kennzeichnen | ✔ | ✔ | – | – | – |
| Buchungen | `erp.stock.read` | Bestände und Buchungen ansehen ¹ | ✔ | ✔ | ✔ | ✔ | ✔ |
| Buchungen | `erp.stock.post` | Ein-, Aus- und Umlagern; eigene Buchungen am selben Tag stornieren ¹ | ✔ | ✔ | – | – | – |
| Buchungen | `erp.stock.correct` | Anfangsbestand und Korrekturen buchen ¹ | – | ✔ | – | – | – |
| Buchungen | `erp.stock.reverse` | Beliebige Buchungen stornieren ¹ | – | ✔ | – | – | – |
| Buchungen | `erp.stock.backdate` | Rückwirkend buchen (Buchungsdatum in der Vergangenheit) | ✔ | ✔ | – | – | – |
| Inventur | `erp.inventory.count` | Inventur durchführen: anlegen, Listen drucken, Mengen erfassen, vorbereitete abbrechen ² | ✔ | ✔ | ✔ | – | – |
| Inventur | `erp.inventory.release` | Inventur prüfen, Nachzählung anfordern, freigeben und buchen; laufende abbrechen ² ³ | – | ✔ | ✔ | – | – |
| Buchungen | `erp.stock.check` | Prüflauf Journal und Bestände | – | – | ✔ | – | – |
| Produktion | `erp.bom.read` | Stücklisten ansehen und Bedarf berechnen ¹ | ✔ | ✔ | ✔ | ✔ | ✔ |
| Produktion | `erp.bom.edit` | Stücklisten anlegen und Entwürfe ändern | – | ✔ | ✔ | – | – |
| Produktion | `erp.bom.approve` | Stücklisten freigeben und als veraltet kennzeichnen | – | ✔ | – | – | – |
| Produktion | `erp.production.read` | Fertigungsaufträge ansehen | ✔ | ✔ | ✔ | ✔ | ✔ |
| Produktion | `erp.production.manage` | Fertigungsaufträge anlegen, planen, freigeben, Reservierungen ändern, abschließen und stornieren (auch Überproduktion) | – | ✔ | – | – | – |
| Produktion | `erp.production.report` | Fertigungsaufträge zurückmelden (Verbrauch und Fertigware buchen) ¹ | ✔ | ✔ | – | – | – |
| Einkauf | `erp.purchase.read` | Einkauf ansehen: Vorschläge, Bestellungen, Wareneingänge (Preise nur mit „Preise ansehen“) | ✔ | ✔ | ✔ | ✔ | ✔ |
| Einkauf | `erp.purchase.conditions` | Lieferanten der Einkaufsteile pflegen | – | ✔ | ✔ | – | – |
| Einkauf | `erp.purchase.approve` | Bestellvorschläge klären und freigeben, Restmengen stornieren | – | ✔ | – | – | – |
| Einkauf | `erp.purchase.send` | Bestellungen als PDF ausgeben und per E-Mail an Lieferanten senden | – | ✔ | – | – | – |
| Einkauf | `erp.purchase.receive` | Wareneingang zu Bestellungen buchen, Lieferscheine ablegen ¹ | ✔ | ✔ | – | – | – |
| Verkauf | `erp.sales.read` | Auftragsbearbeitung ansehen: Angebote, Aufträge | – | ✔ | ✔ | ✔ | ✔ |
| Verkauf | `erp.sales.quotes` | Angebote anlegen, ändern, ausgeben und abschließen | – | – | – | – | ✔ |
| Verkauf | `erp.sales.orders` | Kundenaufträge anlegen, ändern, bestätigen und stornieren | – | – | – | – | ✔ |
| Verkauf | `erp.sales.texts` | Textbausteine für Belege pflegen | – | – | ✔ | – | ✔ |
| Verkauf | `erp.company.manage` | Firmendaten und eigene Formulare für Belege pflegen (Briefkopf, Bank, Steuer- und Registerangaben, Briefpapier) | – | – | ✔ | – | – |
| Lieferung | `erp.delivery.read` | Lieferscheine ansehen und drucken (auch als Packzettel) | ✔ | ✔ | ✔ | ✔ | ✔ |
| Lieferung | `erp.delivery.edit` | Lieferscheine anlegen, ändern und versenden | – | – | – | – | ✔ |
| Lieferung | `erp.delivery.post` | Lieferschein buchen (Warenausgang) ¹ | ✔ | ✔ | – | – | ✔ |
| Lieferung | `erp.delivery.cancel` | Gebuchten Lieferschein stornieren (Rückbuchung ins Lager) ² | – | ✔ | – | – | ✔ |
| Retouren | `erp.returns.read` | Retouren ansehen | ✔ | ✔ | ✔ | ✔ | ✔ |
| Retouren | `erp.returns.create` | Retouren zu gebuchten Lieferscheinen erfassen (ins Sperrlager) und ungeprüft stornieren ¹ | ✔ | ✔ | – | – | ✔ |
| Retouren | `erp.returns.check` | Retouren prüfen: Freigabe auf einen Lagerplatz oder Ausschuss ¹ | – | ✔ | ✔ | – | – |
| Rechnungen | `erp.invoices.read` | Rechnungen, Gutschriften und Stornorechnungen ansehen und drucken | – | ✔ | ✔ | ✔ | ✔ |
| Rechnungen | `erp.invoices.edit` | Rechnungen und Gutschriften anlegen, ändern, ausgeben und versenden | – | – | – | – | ✔ |
| Rechnungen | `erp.invoices.cancel` | Ausgegebene Rechnungen und Gutschriften stornieren (Stornorechnung) | – | – | – | – | ✔ |
| Rechnungen | `erp.fibu.read` | Fibu-Exporte ansehen und Dateien herunterladen (Nr. 86) | – | ✔ | ✔ | ✔ | – |
| Rechnungen | `erp.fibu.export` | Rechnungen an die Fibu exportieren (DATEV), Export einrichten und Läufe zurücknehmen (Nr. 86) | – | ✔ | ✔ | – | – |

¹ Wirkt nur in den sichtbaren Lagern (Abschnitt 5). ² Nur, wenn alle betroffenen Lager sichtbar sind. ³ Vier-Augen-Prinzip:
Wer in der Inventur gezählt hat, darf sie nicht freigeben (Nr. 85).

Zusammen 51 Rechte. Die Bereichsnamen dieser Tabelle dienen nur der Übersicht; in der Matrix der
Anwendung stehen alle Rechte im Bereich „ERP“.

Einige Endpunkte akzeptieren eines von mehreren Rechten, z. B. Firmendaten lesen mit
`erp.sales.read` oder `erp.company.manage`, Fachbereiche lesen mit `departments.manage` oder
`erp.warehouses.manage` (für die Auswahl am Standort).

Den aktuellen Katalog mit Standardwerten zeigt:

```bash
cd backend && python -c "from app.permissions import PERMISSIONS
for p in PERMISSIONS: print(p.area, p.key, sorted(p.defaults), sorted(p.assignable))"
```

## 5. Lagerzuordnung (objektbezogene Berechtigung)

Welche Lager eine Person sieht, ist nicht über Rechte einstellbar (AUTH-ERP-003, Nr. 42,
`backend/app/erp/access.py`):

- Mit dem Recht `erp.warehouses.all` (Standard: Lagerleitung, ERP-Administration, ERP-Revision)
  sieht man alle Lager.
- Sonst sieht man die Lager, die einem **direkt** zugeordnet sind (`erp_user_warehouses`), plus die
  Lager aller **aktiven Lagergruppen**, in denen man Mitglied ist (`erp_group_users`,
  `erp_group_warehouses`). Ohne Zuordnung sieht man kein Lager.
- Nicht sichtbare Lager behandelt die API wie nicht vorhanden (404). Bestände, Bewegungen,
  Buchungen, Rückmeldungen, Wareneingang, Warenausgang, Retouren, Bestandsliste, Export der
  Bewegungen und die Bestände in der Bedarfsrechnung sind daran gebunden.
- Gepflegt wird die Lagerzuordnung unter *erp → Einstellungen → Lagerzuordnung*: Lagergruppen mit
  ihren Mitgliedern und Lagern sowie direkte Zuordnungen einzelner Mitarbeitender. Recht
  `erp.assignments.manage` (Standard ERP-Administration). Zur Auswahl stehen nur Konten mit
  ERP-Rolle.
- Eigene Formulare für Belege lassen sich ebenfalls Mitarbeitenden oder Lagergruppen zuordnen
  (`erp_form_users`, `erp_form_groups`); das regelt, welches Formular verwendet wird, nicht den
  Zugriff.

**Zuordnungen kopieren** (*sys → Benutzer*, nur Systemadministration, `backend/app/accounts.py`):
überträgt ergänzend die Rollen einer Vorlage – nie Administrationsrollen und nie die Rolle
ERP-Administration (`NOT_COPIED`), an Administrationskonten keine fachlichen Rollen. Lagergruppen
und direkte Lager überträgt der Server nur, wenn die handelnde Person zusätzlich
`erp.assignments.manage` hat. Weil Systemadministration und ERP-Rollen getrennt sind, wird dieser
Teil derzeit übersprungen (`skipped_parts`); die Lagerzuordnung pflegt die ERP-Administration.

## 6. Neue Rechte

Ein neues Recht wird im Katalog `backend/app/permissions.py` eingetragen **und** per
Alembic-Migration mit seinen Standardrollen befüllt. `backend/tests/test_permissions.py` prüft,
dass Migration und Katalog übereinstimmen.

## 7. Hinweis zum E-Mail-Versionshinweis

Den Hinweis auf eine neue Version erhalten aktive Konten mit Rolle Lagerleitung,
ERP-Administration oder Systemadministration und hinterlegter E-Mail-Adresse
(`mail/version_notice.py`, `NOTIFIED_ROLES`).
