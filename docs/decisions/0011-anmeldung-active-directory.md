# ADR 0011 – Anmeldung über das Active Directory

> In VAMIREO.erp übernommen aus VAMIREO.doku 0.5.5 (Commit `b204eea`); Nummer beibehalten. Aussagen über VAMIREO.doku gelten sinngemäß für VAMIREO.erp, soweit ADR 0021 nichts anderes sagt.

> Übernommen aus VAMIREO 0.37.5; Nummer beibehalten.

- **Status:** Angenommen (Projektleitung, 25.11.2026)
- **Datum:** 2026-11-25
- **Bezug:** Pflichtenheft AUTH-004, AUTH-006, AUTH-007, MA-001, AT-03; offene Fragen Nr. 5, 39, 46

## Kontext
Die Mitarbeitenden haben Windows-Konten im Active Directory. Sie sollen sich mit diesen Konten
anmelden. Wer VAMIREO nutzen darf, steuert die Administration über eine AD-Gruppe; Rollen und
Rechte werden in VAMIREO vergeben.

## Entscheidung
1. **LDAP über `ldap3` 2.9** (reines Python, LGPL-3.0, mit GPL-3.0 vereinbar). Kein OIDC-Vermittler,
   keine weitere Software auf dem Server.
2. **Verbindung nur verschlüsselt** (LDAPS Port 636 oder StartTLS) mit **geprüftem Zertifikat** und
   Namensprüfung. Ohne eigene Zertifizierungsstelle wird das (selbst ausgestellte) Zertifikat des
   Domänencontrollers als Vertrauensanker hinterlegt (`LH_LDAP_CA_FILE`). Eine Abschaltung der
   Prüfung ist bewusst nicht vorgesehen.
3. **Dienstkonto nur mit Leserechten**; Zugangsdaten nur in `.env`. VAMIREO ändert nichts im AD.
4. **Ablauf:** Suche mit dem Dienstkonto (aktives Konto, Mitglied der Gruppe – auch über
   Untergruppen), danach Passwortprüfung durch Anmeldung als die Person. VAMIREO speichert keine
   AD-Passwörter. Zuordnung über `objectGUID`.
5. **Konten:** Übernahme aus der Gruppenliste durch die Systemadministration (mit Rollen oder „wie
   Benutzer X“); zusätzlich legt die erste Anmeldung ein Konto **ohne Rollen** an (Nr. 46, Variante A).
   Gleichnamige lokale Konten werden nie still übernommen, sondern ausdrücklich „auf AD umgestellt“.
6. **Laufende Sitzungen** von AD-Konten werden regelmäßig nachgeprüft (Standard 15 Minuten). Ist die
   Person nicht mehr aktiv oder nicht mehr in der Gruppe, endet die Sitzung. Bei einem Ausfall des
   AD bleibt die Sitzung bestehen, neue AD-Anmeldungen sind nicht möglich; lokale Konten bleiben nutzbar.
7. **Rollentrennung:** Einstellungen ansehen und Verbindung testen nur mit der Rolle
   Verzeichnisadministration (AUTH-006, AT-03); Konten übernehmen und Zuordnungen kopieren nur die
   Systemadministration.

## Folgen
- Neue Abhängigkeit `ldap3`; die Tests bilden das AD nach. Die echte Verbindung wird auf dem Server
  mit „Verbindung testen“ geprüft.
- Der Domänencontroller braucht ein Zertifikat für LDAPS (siehe `docs/INSTALLATION.md`).
- Ein lokales Administrationskonto bleibt als Notfallzugang erhalten.

## Verworfen
- **Unverschlüsseltes LDAP (Port 389 ohne StartTLS):** Passwörter im Klartext im Netz.
- **Zertifikatsprüfung abschaltbar:** widerspricht AUTH-004; ein selbst ausgestelltes Zertifikat
  lässt sich ebenso sicher hinterlegen.
- **AD-Gruppen auf Rollen abbilden:** von der Projektleitung nicht gewünscht; Rollen werden in
  VAMIREO vergeben. Kann später ergänzt werden.
