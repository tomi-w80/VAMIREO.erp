# Abnahme von VAMIREO.erp 1.0.0

Stand: VAMIREO.erp 1.0.0 (22.12.2026), ergänzt um M17 und M18 für 1.1.0 (29.12.2026). Protokoll zur Abnahme nach Abschnitt 6 von
[`ANFORDERUNG_HERAUSLOESUNG.md`](ANFORDERUNG_HERAUSLOESUNG.md). Die automatischen Nachweise stehen im
[`TESTREPORT.md`](TESTREPORT.md); dieses Protokoll ergänzt, was nur auf dem Server der Einrichtung
geprüft werden kann. Die Abnahme führt die Projektleitung durch, mit der IT für Server, AD und Geräte.

Ablauf:
1. VAMIREO.erp nach [`INSTALLATION.md`](INSTALLATION.md) installieren (neben VAMIREO.doku auf
   demselben Docker-Host möglich) und mit Demokonten befüllen:

   ```bash
   docker compose --env-file .env exec -e LH_ENVIRONMENT=development api python -m app.cli seed-demo
   ```

   Im Betrieb (`LH_ENVIRONMENT=production`) lehnt `seed-demo` Demodaten ab. `-e` setzt den
   Entwicklungsmodus nur für diesen einen Befehl. Der Befehl gibt das gemeinsame Passwort der
   Demokonten aus: `demo.admin` (Systemadministration), `erik.erp` (ERP-Administration),
   `leo.leitung` (Lagerleitung), `lisa.lager` (Lager), `sven.verkauf` (Auftragsbearbeitung),
   `rita.revision` (ERP-Revision). Weil das Passwort bekannt ist, die Probeinstallation nur für
   die Dauer der Abnahme erreichbar lassen.
2. **Teil 1** und **Teil 2** prüfen und abhaken. Artikel, Lager, Kunden und Buchungen für die
   Prüfungen nur mit erfundenen Angaben anlegen.
3. Leer neu installieren und in Betrieb nehmen (**Teil 3**). Buchungen und Belege aus der Abnahme
   lassen sich nicht löschen; deshalb beginnt der Echtbetrieb mit einer leeren Datenbank.
4. Nach der Freigabe: Version 1.0.0 mit Tag `v1.0.0` (HL-007).

---

## Teil 1 – Grundausstattung nach TA §15

Spalte „Automatisch“: Nachweis in Tests und CI. Spalte „Auf dem Server“: Sichtprüfung oder Probe
bei der Abnahme.

| | Punkt der TA-Checkliste | Automatisch | Auf dem Server |
|---|---|---|---|
| ☑ | Kopfzeile: Organisationslogo links, Glocke, Zahnrad, Profilbild rechts (TA-K01–K05) | `Header.test.tsx`, E2E | ansehen, hell und dunkel |
| ☑ | Navigation: Reiter erp \| sys, Gruppen, Rechte, einklappbar, mobil als Schublade (TA-N01–N05) | `navigation.test.tsx`, `Sidebar.test.tsx`, `mobil.spec.ts` | ansehen, auch auf dem Telefon |
| ☑ | Navigationsfarbe ERP-Petrol festgelegt, Kontrast gemessen und dokumentiert (TA-F01–F04) | `navigation-colors.test.ts`, `ARCHITEKTUR.md` | – |
| ☑ | Links zu anderen VAMIREO-Anwendungen pflegbar (TA-Q01–Q04) | `test_system.py` | Link auf VAMIREO.doku eintragen und öffnen |
| ☑ | Sys-Pflichtgliederung vollständig (TA §5.1) | `navigation.test.tsx` | ansehen |
| ☑ | Organisation mit Logo-Upload (TA-O01–O05) | `test_auth.py` | Logo hochladen |
| ☑ | AD-Anbindung mit geprüftem Zertifikat, eine Zugangsgruppe, Verbindungstest (TA-L01–L09) | `test_ad_anmeldung.py` (AD nachgebildet) | Teil 2, M3 |
| – | Gemeinsame Anmeldung über den VAMIREO-Anmeldedienst (TA-SSO01–SSO11) | entfällt wie bei VAMIREO.doku: Einzelheiten in den TA noch offen (TA-OE-11) | – |
| ☑ | Windows-Anmeldung (Kerberos), nur AES, ohne Sys-Rechte (TA-SSO19–SSO27) | `test_kerberos.py` (lokaler Test-KDC) | Teil 2, M4 |
| ☑ | Lokale Administration mit nicht abschaltbarer Zwei-Faktor-Anmeldung (TA-P01–P06) | `test_zwei_faktor.py`, `Mfa.test.tsx` | Teil 2, M2 |
| ☑ | E-Mail-Versand mit Warteschlange, Vorlagen, Protokoll (TA-M01–M09) | `test_mail_sys.py`, `test_mailpit.py` (Simulation); Abweichungen Nr. 72, 73 | Teil 2, M5 |
| ☑ | Software-Info mit Release-Stand, Changelog, Handbuch durchsuchbar und druckbar (TA §9) | `test_handbuch.py`, `help.test.tsx` | Suche und Druckansicht ausprobieren |
| ☑ | Als App installierbar auf Android, iOS und PC (TA-W01–W05) | `pwa.test.tsx` | Teil 2, M6 |
| ☑ | Sicherheits-Header, Uploads, Audit-Protokoll (TA §12) | `test_proxy_header.py`, `test_erp_formulare.py`, `test_endpunkte.py`, CI-Job `compose` | Teil 2, M1 |
| ☑ | CI grün, Pflichttests vorhanden, Testreport ehrlich (TA §13) | CI-Lauf der Version, `TESTREPORT.md` | – |

## Teil 2 – Manuelle Prüfungen auf dem Server (mit Demokonten)

| | Nr. | Prüfung | Anleitung | Erledigt (Datum, Kürzel) |
|---|---|---|---|---|
| ☑ | M1 | Aufruf über `https://DOMAIN` hinter dem nginx der Einrichtung; Sicherheits-Header kommen **genau einmal** (`curl -sI https://DOMAIN/ \| grep -ci content-security-policy` ergibt 1); `Permissions-Policy` enthält `camera=(self)` | `INSTALLATION.md` (nginx) | erledigt laut Projektleitung, 15.12.2026 |
| ☑ | M2 | Lokale Systemadministration: erste Anmeldung mit Startpasswort, eigenes Passwort, Zwei-Faktor mit Authenticator-App, Wiederherstellungscode notiert | `INSTALLATION.md` (erstes Konto) | erledigt laut Projektleitung, 15.12.2026 |
| ☑ | M3 | AD: Verbindungstest grün, Anmeldung mit AD-Kennung eines Mitglieds der ERP-Zugangsgruppe; Konto außerhalb der Gruppe wird abgewiesen | `INSTALLATION.md` (Active Directory) | erledigt laut Projektleitung, 15.12.2026 |
| ☑ | M4 | Windows-Anmeldung auf dem **Terminalserver** und einem **Domänen-PC** ohne Passworteingabe; im Audit-Protokoll `auth.login` mit `method: kerberos`; `kerberos-test` meldet „in Ordnung“ | `INSTALLATION.md` (Windows-Anmeldung) | erledigt laut Projektleitung, 15.12.2026 (Terminalserver und Domänen-PC) |
| ☑ | M5 | Testmail über den Mailserver der Einrichtung an eine dienstliche Adresse kommt an; Lieferschein oder Rechnung per E-Mail an eine eigene Testadresse | `INSTALLATION.md` (E-Mail) | erledigt laut Projektleitung, 15.12.2026 |
| ☑ | M6 | App installieren auf **Android**, **iOS** und **PC**. Ohne Netz (z. B. Flugmodus): während der Arbeit erscheint oben „Keine Verbindung zum Server.“ und verschwindet nach dem Wiederverbinden von selbst; die App ohne Netz neu starten zeigt die Seite „Keine Verbindung“ (ab 0.2.2). VAMIREO.erp hat keine Offline-Funktion | Benutzerhandbuch Kap. 5 | erledigt laut Projektleitung, 15.12.2026 (mit 0.2.2) |
| ☑ | M7 | **Kamera-Scan:** QR-Code eines Etiketts mit Telefon oder Tablet beim Buchen einlesen (ADR 0010) | Benutzerhandbuch Kap. 8 | erledigt laut Projektleitung, 15.12.2026 |
| ☑ | M8 | Sicherung mit `scripts/backup`, Ablage außerhalb der VM; Wiederherstellung mit `scripts/restore` auf dem Server, danach Stichprobe (TECH-004) | `INSTALLATION.md` (Sicherung) | erledigt laut Projektleitung, 15.12.2026 |
| ☑ | M9 | Parallelbetrieb: VAMIREO.doku läuft auf demselben Host unverändert weiter (HL-508) | `INSTALLATION.md` (Parallelbetrieb) | erledigt laut Projektleitung, 15.12.2026: VAMIREO.doku läuft getrennt (eigenes Repository, eigene Container) auf demselben Host weiter |
| ☑ | M10 | Fachlicher Durchgang der Projektleitung mit erfundenen Daten: Artikel und Lager anlegen, Wareneingang und Buchung, Bestellung, Auftrag mit Lieferschein, Rechnung mit E-Rechnung (ZUGFeRD und XRechnung prüfen), Formular hochladen, Fertigungsauftrag | Benutzerhandbuch Teil B | erledigt laut Projektleitung, 15.12.2026; Fehler aus der Praxis werden mit späteren Versionen behoben |
| ☑ | M11 | **Begleitpapiere (ab 0.3.0):** Rechnung ohne Lieferschein anlegen, ein PDF (z. B. eingescannter, unterschriebener Lieferschein) und ein Foto als Begleitpapiere hochladen, Reihenfolge ändern, ausgeben und an eine eigene Testadresse senden: Die E-Mail enthält zuerst die Rechnung, dann „Anlage-01_…“ und „Anlage-02_…“; nach dem Ausgeben lassen sich die Begleitpapiere nicht mehr ändern. Eine größere Testmail (z. B. 10 MB) kommt über den Mailserver der Einrichtung an | Benutzerhandbuch Kap. 18 (Begleitpapiere) | erledigt laut Projektleitung, 17.12.2026 |
| ☑ | M12 | **Inventur (ab 0.4.0):** Mit den Demodaten eine Vollinventur für ein Lager anlegen (z. B. `lisa.lager`), Zählung starten, Inventurliste drucken; während der Zählung eine Buchung in diesem Lager versuchen – sie wird mit Hinweis auf die Inventur abgelehnt. Mengen am Telefon erfassen, eine Abweichung ≥ 5 % ist in der Prüfung als „auffällig“ markiert; mit eingeschaltetem Schalter „Kommentar bei auffälligen Abweichungen verlangen“ verhindert sie ohne Kommentar die Übergabe (ab 0.8.1). Freigabe durch die zählende Person ist gesperrt (Vier-Augen); `leo.leitung` fordert eine Nachzählung an, dann gibt er frei. Bericht als PDF und CSV öffnen; im Bewegungsjournal stehen die Inventurdifferenzen | Benutzerhandbuch Kap. 10 (Inventur) | erledigt laut Projektleitung, 22.12.2026 (mit 0.8.1) |
| ☐ | M13 | **E-Mail-Texte und Fibu-Export (ab 0.5.0):** Unter erp → Einstellungen → E-Mail-Texte die Vorlage „Rechnung“ anpassen und mit „Vorschau“ prüfen; eine Rechnung senden und dabei mit „Betreff und Text ansehen oder ändern“ den Text für diesen Versand ändern – die Mail an die eigene Testadresse zeigt den geänderten Text, die Vorlage bleibt. DATEV-Einstellungen (Berater-, Mandantennummer, Sachkontenlänge, Wirtschaftsjahr) eintragen, beim Testkunden ein Debitorenkonto und im Verkaufspreis ein Gegenkonto, Exportlauf für den Zeitraum anlegen und die Datei von der Fibu bzw. Steuerberatung **zur Probe einlesen** lassen; Beträge, Konten, Steuer und Kostenstelle stimmen. Danach den Probelauf zurücknehmen | Benutzerhandbuch Kap. 18 (Fibu-Export) und 21 (E-Mail-Texte) | **offen:** E-Mail-Texte und Exportlauf geprüft (22.12.2026); der Probeimport in die Fibu folgt im Januar 2027, sobald deren Support erreichbar ist. Bis dahin den Fibu-Export nicht produktiv nutzen. Die Freigabe von 1.0.0 erfolgt mit diesem offenen Punkt |
| ☑ | M14 | **Beistellung (ab 0.6.0):** Artikel mit der Artikelart „Beistellung“ für einen Kunden anlegen (mit Lagerführung); Teile mit „Einlagern“ und Grund „Zugang Beistellung“ einbuchen; einen Fertigungsteil mit eigener Artikelnummer und Stückliste aus der Beistellung anlegen, Preis mit Lohnanteil; Fertigungsauftrag fertigmelden (Beistellung wird abgebucht); Lieferschein für den gefertigten Artikel buchen und eine Sammelrechnung über die Lieferscheine ausgeben. Gegenprobe: Beistellung in einer Rechnung oder Bestellung wird mit Hinweis abgewiesen | Benutzerhandbuch Kap. 7 (Beistellung für die Lohnfertigung) | erledigt laut Projektleitung, 22.12.2026 |
| ☑ | M15 | **Lohnfertigung in der Praxis (ab 0.7.0):** Am gefertigten Artikel (Fertigungsteil mit Verkaufspreis) unter Preise eine Kundenartikelnummer für den Testkunden eintragen; im Auftrag des Kunden den Artikel über diese Nummer suchen, die Auftragsbestätigung zeigt „Ihre Art.-Nr.“. Fertigungsauftrag **ohne Stückliste** anlegen und fertigmelden – der Bestand steigt, Material wird nicht gebucht. Zwei Aufträge des Kunden bestätigen, zusammen mehr bestellt als auf Lager: „+ Sammellieferschein“ schlägt höchstens den Bestand vor, jede Position nennt ihren Auftrag; buchen, der Rest bleibt offen. Rechnung aus dem Sammellieferschein ausgeben (E-Rechnung enthält die Kundenartikelnummer). Gegenprobe: „+ Lieferschein ohne Auftrag“ funktioniert unverändert | Benutzerhandbuch Kap. 7 (Lohnfertigung, Kundenartikelnummern), Kap. 18 (Sammellieferschein), Kap. 20 (ohne Stückliste) | erledigt laut Projektleitung, 22.12.2026 |
| ☑ | M16 | **Sachkonten und Arbeitsgruppen (ab 0.8.0):** Unter erp → Einstellungen → Einheiten & Gruppen, Reiter Fibu, die nach dem Update übernommenen Sachkonten prüfen und benennen, ein Sachkonto anlegen. Am Verkaufspreis eines Artikels mit **Anteile / Fibu** Gegenkonto und Kostenstelle nur aus den Listen wählen; in einer Rechnungsposition „aus dem Preis“ und ein anderes Sachkonto wählen. Ein Sachkonto deaktivieren: Es wird nicht mehr angeboten, der gespeicherte Preis bleibt unverändert. Fertigungsauftrag zweimal rückmelden, je mit einer anderen Arbeitsgruppe; die Liste der Rückmeldungen zeigt beide Gruppen | Benutzerhandbuch Kap. 7, 18, 20, 21 (Sachkonten) | erledigt laut Projektleitung, 22.12.2026 |
| ☐ | M17 | **Produktfotos und Kartonetikett (ab 1.1.0):** Als Lagerleitung an einem Artikel im Reiter **Fotos** zwei Fotos (JPG oder PNG) hochladen, das zweite zum Hauptfoto machen und eines löschen; eine PDF-Datei wird abgelehnt. Das Hauptfoto steht oben in der Artikelkarte und klein in der Artikelliste, beim Buchen und in einer Auftragsposition. Ein **Kartonetikett mit Foto** (A6 oder 100 × 150 mm) auf dem Etikettendrucker drucken und Größe, QR-Code (Scannen öffnet den Artikel) und Foto prüfen; ein Artikel ohne Foto ergibt ein Etikett ohne Bild. Mit einem Konto ohne Recht „Artikel bearbeiten“ (z. B. Lager oder Auftragsbearbeitung): Fotos sichtbar, aber nicht änderbar. Im Echtbetrieb mit einem Testartikel prüfen und diesen danach löschen. | |
| ☐ | M18 | **Lohnanteil auf Angebot und Auftragsbestätigung, zweizeilige Positionen (ab 1.1.0):** Ein Angebot mit einem Artikel mit Lohnanteil im Preis anlegen: unter den Summen stehen „darin Arbeitsleistung (netto)“ und der Hinweistext der im Kopf gewählten Vorlage, ebenso in der PDF-Vorschau. Ausgeben, dann in Auftrag übernehmen: die Vorlage ist übernommen, die Auftragsbestätigung zeigt Summe und Text. Mit „– ohne Hinweistext –“ steht nur die Summe. In Angebot, Auftrag, Rechnung und Lieferschein steht die Beschreibung jeder Position in einer eigenen Zeile über die ganze Breite. Testbelege im Echtbetrieb danach löschen bzw. ablehnen. | |

## Teil 3 – Inbetriebnahme und Freigabe

| | Punkt | Erledigt (Datum, Kürzel) |
|---|---|---|
| ☑ | ERP-Daten und Demokonten entfernt mit `scripts/fachdaten-entfernen` nach [`INSTALLATION.md`](INSTALLATION.md), Abschnitt 16, Schritt 2a – oder leer neu installiert (Schritt 2b) und die Einstellungen neu eingetragen | erledigt laut Projektleitung, gemeldet am 26.12.2026 (Schritt 2a, mit 1.0.0) |
| ☑ | Geprüft: keine Artikel, Belege und Demokonten mehr; Einstellungen, eigene Konten und Kataloge vorhanden; Eintrag `fachdaten.removed` im Audit-Protokoll | erledigt laut Projektleitung, gemeldet am 26.12.2026 |
| ☑ | [Checkliste vor echten Daten](INSTALLATION.md#checkliste-vor-echten-daten) vollständig | erledigt laut Projektleitung, gemeldet am 26.12.2026 |
| ☑ | Erste Sicherung nach der Inbetriebnahme | erledigt laut Projektleitung, gemeldet am 26.12.2026 |
| ☑ | **Freigabe durch die Projektleitung** | 26.12.2026, mit M13 als offenem Punkt (Probeimport im Januar 2027) |
| ☑ | Bisherige VAMIREO-Instanz gelöscht (nach eigener Sicherung, Nr. 79 g) | erledigt laut Projektleitung, gemeldet am 26.12.2026 |

Nach der Freigabe trägt der Pull Request für 1.0.0 dieses Protokoll in den Testreport ein und setzt
die Version auf 1.0.0 – erledigt mit 1.0.0 (Testreport, Abschnitt „Version 1.0.0“); Teil 3 nachgetragen am 26.12.2026. M13 wird nach dem
Probeimport im Januar 2027 nachgetragen.
