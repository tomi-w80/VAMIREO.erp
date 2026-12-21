import { expect, test } from "@playwright/test";
import { ERP_ADMIN, LAGER, LEITUNG, VERKAUF, inventurLager, navigiere, pruefeBarrierefreiheit } from "../hilfen";

/*
 * Kurze Abläufe in VAMIREO.erp mit positiven und negativen Fällen. Nur synthetische Namen;
 * jeder Lauf legt eigene Einträge an, damit wiederholte Läufe gegen dieselbe Datenbank gehen.
 */

test.describe("ERP-Administration", () => {
  test.use({ storageState: ERP_ADMIN });

  test("Fachbereich anlegen; doppelter Name wird abgelehnt", async ({ page }) => {
    const name = `Testbereich ${Date.now()}`;
    await page.goto("/");
    await navigiere(page, "Fachbereiche", "Einstellungen");
    const feld = page.getByLabel("Neuer Fachbereich");
    await feld.fill(name);
    await page.getByRole("button", { name: "Fachbereich anlegen" }).click();
    await expect(page.getByRole("cell", { name, exact: true })).toBeVisible();

    await feld.fill(name);
    await page.getByRole("button", { name: "Fachbereich anlegen" }).click();
    await expect(page.getByText("Diesen Fachbereich gibt es bereits.")).toBeVisible();
    await expect(page.getByRole("cell", { name, exact: true })).toHaveCount(1);
    await pruefeBarrierefreiheit(page, "Fachbereiche mit Fehlermeldung");
  });

  // Einheiten & Gruppen (0.5.1): Reiter, Bezeichnung einer Zahlungsbedingung korrigieren
  test("Zahlungsbedingung umbenennen; vorhandener Name wird abgelehnt", async ({ page }) => {
    const stamp = Date.now();
    const falsch = `14 Tage netot ${stamp}`;
    const richtig = `14 Tage netto ${stamp}`;
    await page.goto("/");
    await navigiere(page, "Einheiten & Gruppen", "Einstellungen");
    await expect(page.getByRole("heading", { name: "Einheiten", exact: true })).toBeVisible();
    await page.getByRole("tab", { name: "Auftragsbearbeitung" }).click();
    const bereich = page.locator("section", { has: page.locator("#erp-terms-payment_terms") });
    await bereich.locator("#term-payment_terms-name").fill(falsch);
    await bereich.getByRole("button", { name: "Anlegen" }).click();
    await expect(bereich.getByRole("button", { name: `Bezeichnung ${falsch} ändern` })).toBeVisible();
    await bereich.locator("#term-payment_terms-name").fill(`Zweite ${stamp}`);
    await bereich.getByRole("button", { name: "Anlegen" }).click();
    await expect(bereich.getByRole("button", { name: `Bezeichnung Zweite ${stamp} ändern` })).toBeVisible();

    await bereich.getByRole("button", { name: `Bezeichnung ${falsch} ändern` }).click();
    const feld = bereich.getByLabel(`Bezeichnung ${falsch}`, { exact: true });
    await feld.fill(`Zweite ${stamp}`);
    await bereich.getByRole("button", { name: "Übernehmen" }).click();
    await expect(bereich.getByText("Diesen Namen gibt es schon.")).toBeVisible();
    await pruefeBarrierefreiheit(page, "Einheiten & Gruppen beim Ändern");

    await feld.fill(richtig);
    await bereich.getByRole("button", { name: "Übernehmen" }).click();
    await expect(bereich.getByText("Bezeichnung geändert.")).toBeVisible();
    await expect(bereich.getByRole("button", { name: `Bezeichnung ${richtig} ändern` })).toBeVisible();
    await expect(bereich.getByRole("button", { name: `Bezeichnung ${falsch} ändern` })).toHaveCount(0);

    for (const reiter of ["Lager", "Fibu"]) {
      await page.getByRole("tab", { name: reiter }).click();
      await pruefeBarrierefreiheit(page, `Einheiten & Gruppen, Reiter ${reiter}`);
    }
  });
});

test.describe("Lager", () => {
  test.use({ storageState: LAGER });

  test("sieht Lieferscheine, aber keine ERP-Einstellungen, Angebote und Rechnungen", async ({ page }) => {
    await page.goto("/");
    await page.locator("#sidebar").waitFor();
    const nav = page.locator("#sidebar");
    await expect(nav.getByRole("button", { name: "Lager & Buchungen", exact: true })).toBeVisible();
    await expect(nav.getByRole("button", { name: "Einstellungen", exact: true })).toHaveCount(0);
    // Das Lager kommissioniert: In der Auftragsbearbeitung stehen nur Lieferscheine und Retouren.
    const gruppe = nav.getByRole("button", { name: "Auftragsbearbeitung", exact: true });
    if ((await gruppe.getAttribute("aria-expanded")) !== "true") await gruppe.click();
    await expect(nav.getByRole("button", { name: "Lieferscheine", exact: true })).toBeVisible();
    for (const eintrag of ["Angebote", "Aufträge", "Rechnungen"]) {
      await expect(nav.getByRole("button", { name: eintrag, exact: true }), eintrag).toHaveCount(0);
    }
  });

  test("der Server verweigert Belege ohne Recht (default deny)", async ({ page }) => {
    for (const pfad of ["/api/erp/v1/sales/quotes", "/api/erp/v1/sales/invoices", "/api/erp/v1/sales/forms", "/api/admin/departments"]) {
      const antwort = await page.request.get(pfad);
      expect(antwort.status(), pfad).toBe(403);
    }
  });

  test("der Server verlangt eine Anmeldung", async ({ browser }) => {
    const leer = await browser.newContext({ storageState: { cookies: [], origins: [] } });
    const antwort = await leer.request.get(`${test.info().project.use.baseURL}/api/erp/v1/items`);
    expect(antwort.status()).toBe(401);
    await leer.close();
  });
});

test.describe("Verkauf", () => {
  test.use({ storageState: VERKAUF });

  // Begleitpapiere zur Rechnung (0.3.0, Nr. 82): hochladen, entfernen, falsche Datei abgelehnt
  test("Begleitpapiere an einer Rechnung ohne Lieferschein", async ({ page, browser }) => {
    const pdf = Buffer.from("%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n");
    // erfundener Kunde, angelegt von der ERP-Administration (die Demodaten enthalten keine Kunden)
    const kunde = `E2E-${Date.now()}`;
    const admin = await browser.newContext({ storageState: ERP_ADMIN, baseURL: test.info().project.use.baseURL });
    const ich = await (await admin.request.get("/api/auth/me")).json();
    const angelegt = await admin.request.post("/api/erp/v1/partners", {
      headers: { "X-CSRF-Token": ich.csrf_token },
      data: { partner_number: kunde, name: "Weltladen Musterstadt", is_customer: true },
    });
    expect(angelegt.status()).toBe(201);
    await admin.close();

    await page.goto("/");
    await navigiere(page, "Rechnungen", "Auftragsbearbeitung");
    await page.getByRole("button", { name: "+ Rechnung ohne Lieferschein" }).click();
    const auswahl = page.locator("#ni-partner");
    const wert = await auswahl.locator("option", { hasText: kunde }).getAttribute("value");
    await auswahl.selectOption(wert!);
    await page.getByRole("button", { name: "Rechnung ohne Lieferschein anlegen" }).click();
    await expect(page.getByText("Keine Begleitpapiere.")).toBeVisible();

    await page.getByLabel(/Begleitpapiere hinzufügen/).setInputFiles([
      { name: "Lieferschein-unterschrieben.pdf", mimeType: "application/pdf", buffer: pdf },
      { name: "Notiz.txt", mimeType: "text/plain", buffer: Buffer.from("kein Beleg") },
    ]);
    await expect(page.getByText("Begleitpapier hinzugefügt.")).toBeVisible();
    await expect(page.getByRole("alert")).toContainText("„Notiz.txt“");
    const link = page.getByRole("link", { name: "Lieferschein-unterschrieben.pdf" });
    await expect(link).toBeVisible();
    const datei = await page.request.get((await link.getAttribute("href"))!);
    expect(datei.status()).toBe(200);
    expect(datei.headers()["content-type"]).toContain("application/pdf");
    await pruefeBarrierefreiheit(page, "Rechnung mit Begleitpapier");

    await page.getByRole("button", { name: "Lieferschein-unterschrieben.pdf entfernen" }).click();
    await expect(page.getByText("„Lieferschein-unterschrieben.pdf“ entfernt.")).toBeVisible();
    await expect(page.getByText("Keine Begleitpapiere.")).toBeVisible();
    // Entwurf wieder löschen, damit wiederholte Läufe sauber bleiben
    page.once("dialog", (d) => void d.accept());
    const loeschen = page.getByRole("button", { name: "Entwurf löschen" });
    if (await loeschen.count()) await loeschen.click();
  });
});

test.describe("Lagerleitung", () => {
  test.use({ storageState: LEITUNG });

  // Beistellung (0.6.0, Nr. 64): Artikelart mit Kunde als Eigentümer, Lagerführung wählbar
  test("Beistellung anlegen: Kunde ist Pflicht, Lieferanten stehen nicht zur Wahl", async ({ page }) => {
    const stamp = Date.now().toString().slice(-7);
    const ich = await (await page.request.get("/api/auth/me")).json();
    const kunde = await page.request.post("/api/erp/v1/partners", {
      headers: { "X-CSRF-Token": ich.csrf_token },
      data: { partner_number: `K${stamp}`, name: "Lohnkunde Muster", is_customer: true },
    });
    expect(kunde.status()).toBe(201);
    await page.goto("/");
    await navigiere(page, "Artikel", "Stammdaten");
    await page.getByRole("button", { name: "+ Neuer Artikel" }).click();
    await page.getByLabel("Artikelnummer").fill(`B-${stamp}`);
    await page.getByLabel("Bezeichnung 1").fill("Gehäuse des Kunden");
    await page.getByLabel("Artikelart").selectOption("supplied");
    const eigentuemer = page.getByLabel("Eigentümer (Kunde)");
    await expect(eigentuemer).toBeVisible();
    await expect(page.getByLabel("Lagerführung")).toBeChecked();
    // ohne Kunden kein Anlegen
    await page.getByRole("tab", { name: "Einheit und Verpackung" }).click();
    await page.getByLabel("Einheit", { exact: true }).selectOption({ label: "Stk – Stück" });
    await page.getByRole("button", { name: "Artikel anlegen" }).click();
    await expect(page.getByRole("alert")).toContainText("bei einer Beistellung der Kunde");
    await expect(eigentuemer).toBeVisible(); // zurück im Reiter Stammdaten
    await eigentuemer.selectOption({ label: `K${stamp} Lohnkunde Muster` });
    await page.getByLabel("Lagerführung").uncheck();
    await page.getByRole("button", { name: "Artikel anlegen" }).click();
    await expect(page.getByRole("heading", { name: `Artikel B-${stamp}` })).toBeVisible();
    await page.getByRole("tab", { name: "Preise" }).click();
    await expect(page.getByText(/Eine Beistellung gehört dem Kunden und hat keine Preise/)).toBeVisible();
    await pruefeBarrierefreiheit(page, "Artikel Beistellung, Reiter Preise");
  });

  // Fibu-Export (0.5.0, Nr. 86): einrichten und prüfen – ohne Lauf, damit keine Belege markiert werden
  test("Fibu-Export: DATEV-Einstellungen speichern und Zeitraum prüfen", async ({ page }) => {
    await page.goto("/");
    await navigiere(page, "Fibu-Export", "Auftragsbearbeitung");
    await expect(page.getByRole("heading", { name: "Fibu-Export (DATEV)" })).toBeVisible();
    await page.getByLabel("Beraternummer").fill("1001");
    await page.getByLabel("Mandantennummer").fill("4711");
    await page.getByRole("button", { name: "Speichern" }).click();
    await expect(page.getByText("Einstellungen gespeichert.")).toBeVisible();
    await page.getByRole("button", { name: "Prüfen" }).click();
    await expect(page.getByText(/Beleg\(e\) mit \d+ Buchung\(en\) bereit/)).toBeVisible();
    await pruefeBarrierefreiheit(page, "Fibu-Export mit Vorschau");
  });

  // Inventur (0.4.0, Nr. 85): Erstinventur anlegen, zählen, Vier-Augen-Prinzip, buchen
  test("Erstinventur: zählen, Vier-Augen-Prinzip, Freigabe durch eine zweite Person", async ({ page, browser }) => {
    const { code, admin } = await inventurLager(browser, test.info().project.use.baseURL);

    await page.goto("/");
    await navigiere(page, "Inventur", "Lager & Buchungen");
    await page.getByRole("button", { name: "Neue Inventur" }).click();
    const formular = page.getByRole("form", { name: "Neue Inventur" });
    await formular.getByLabel("Art").selectOption("initial");
    await formular.getByLabel(`${code} Inventurtest`).check();
    await formular.getByRole("button", { name: "Anlegen" }).click();
    const kopf = page.getByRole("heading", { name: /^Inventur IV-/ });
    await expect(kopf).toBeVisible();
    const nummer = ((await kopf.textContent()) ?? "").replace("Inventur ", "").trim();

    await page.getByRole("button", { name: "Zählung starten" }).click();
    await expect(page.getByText("Zählung gestartet – die Lager sind gesperrt.")).toBeVisible();
    await expect(page.getByRole("link", { name: code, exact: true })).toBeVisible(); // Inventurliste
    await pruefeBarrierefreiheit(page, "Inventur in der Zählung");

    // Erstinventur: jede bestandsgeführte Position bekommt eine Menge (Buchbestand wird nicht gezeigt)
    const liste = page.getByRole("list", { name: "Positionen" });
    const offen = liste.getByRole("button", { name: "Speichern" });
    await expect(offen.first()).toBeVisible();
    for (let n = await offen.count(); n > 0; n--) {
      const zeile = liste.locator("form", { has: page.getByRole("button", { name: "Speichern" }) }).first();
      await zeile.getByPlaceholder("gezählt").fill("12");
      await zeile.getByRole("button", { name: "Speichern" }).click();
      await expect(offen).toHaveCount(n - 1);
    }
    await expect(liste.getByRole("listitem").filter({ hasText: `INV-${code}` })).toContainText("Erfasst: 12");

    await page.getByRole("button", { name: "Zur Prüfung übergeben" }).click();
    await expect(page.getByText("Zur Prüfung übergeben.")).toBeVisible();
    // Vier-Augen-Prinzip: wer gezählt hat, darf nicht freigeben – in der Oberfläche und auf dem Server
    await expect(page.getByRole("button", { name: "Freigeben und buchen" })).toBeDisabled();
    await expect(page.getByText(/Vier-Augen-Prinzip/)).toBeVisible();
    await pruefeBarrierefreiheit(page, "Inventur in der Prüfung");
    const offene = await (await admin.request.get("/api/erp/v1/inventories?state=open")).json();
    const inventur = offene.find((i: { number: string }) => i.number === nummer);
    const meins = await (await page.request.get("/api/auth/me")).json();
    const selbst = await page.request.post(`/api/erp/v1/inventories/${inventur.id}/book`, {
      headers: { "X-CSRF-Token": meins.csrf_token },
    });
    expect(selbst.status()).toBe(403);

    // Freigabe durch die ERP-Administration
    const zweite = await admin.newPage();
    await zweite.goto("/");
    await navigiere(zweite, "Inventur", "Lager & Buchungen");
    await zweite.getByRole("button", { name: nummer, exact: true }).click();
    await expect(zweite.getByRole("heading", { name: "Differenzliste" })).toBeVisible();
    zweite.once("dialog", (d) => void d.accept());
    await zweite.getByRole("button", { name: "Freigeben und buchen" }).click();
    await expect(zweite.getByText("Inventur gebucht, Bericht festgeschrieben.")).toBeVisible();
    await expect(zweite.getByRole("heading", { name: "Ergebnis" })).toBeVisible();
    const bericht = await zweite.request.get((await zweite.getByRole("link", { name: "PDF", exact: true }).getAttribute("href"))!);
    expect(bericht.status()).toBe(200);
    expect(bericht.headers()["content-type"]).toContain("application/pdf");
    await pruefeBarrierefreiheit(zweite, "Gebuchte Inventur");
    await admin.close();
  });
});
