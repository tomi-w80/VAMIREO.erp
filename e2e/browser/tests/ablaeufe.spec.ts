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

test.describe("Verkauf: Lohnfertigung", () => {
  test.use({ storageState: VERKAUF });

  // Sammellieferschein (0.7.0, Nr. 88): offene Aufträge eines Kunden, höchstens der freie Bestand
  test("Sammellieferschein über zwei Aufträge, Menge höchstens Bestand", async ({ page, browser }) => {
    const stamp = `${Date.now().toString().slice(-6)}${Math.floor(Math.random() * 10)}`;
    // Stammdaten und Bestand legt die ERP-Administration an (eigenes Lager, damit Inventurtests
    // nicht stören): Kunde, Lohnfertigungsartikel mit Kundenpreis, 5 Stück auf Lager
    const admin = await browser.newContext({ storageState: ERP_ADMIN, baseURL: test.info().project.use.baseURL });
    const adminCsrf = { "X-CSRF-Token": (await (await admin.request.get("/api/auth/me")).json()).csrf_token };
    const post = async (path: string, data: unknown) => {
      const r = await admin.request.post(`/api/erp/v1${path}`, { headers: adminCsrf, data });
      expect(r.status(), path).toBe(201);
      return r.json();
    };
    const standort = await post("/sites", { name: `Standort L${stamp}` });
    const lager = await post("/warehouses", { site_id: standort.id, code: `L${stamp}`, name: "Lohnfertigung", kind: "normal" });
    const einheiten: { id: string; code: string }[] = await (await admin.request.get("/api/erp/v1/units")).json();
    const steuer: { id: string }[] = await (await admin.request.get("/api/erp/v1/tax-rates")).json();
    const kunde = await post("/partners", { partner_number: `K${stamp}`, name: "Lohnkunde Muster", is_customer: true });
    const artikel = await post("/items", {
      item_number: `LF-${stamp}`,
      name1: "Montage Gehäuse",
      item_type: "manufactured",
      unit_id: (einheiten.find((u) => u.code === "Stk") ?? einheiten[0]).id,
      tax_rate_id: steuer[0].id,
    });
    await post(`/items/${artikel.id}/prices`, {
      kind: "sale",
      price: "2.50",
      partner_id: kunde.id,
      valid_from: "2026-01-01",
    });
    await admin.close();
    // Anfangsbestand bucht die Lagerleitung
    const leitung = await browser.newContext({ storageState: LEITUNG, baseURL: test.info().project.use.baseURL });
    const gebucht = await leitung.request.post("/api/erp/v1/stock/movements", {
      headers: { "X-CSRF-Token": (await (await leitung.request.get("/api/auth/me")).json()).csrf_token },
      data: { kind: "initial", item_id: artikel.id, bin_id: lager.bins[0].id, quantity: "5" },
    });
    expect(gebucht.status(), await gebucht.text()).toBe(201);
    await leitung.close();

    // Verkauf: zwei bestätigte Aufträge über 3 und 4 Stück
    const csrf = { "X-CSRF-Token": (await (await page.request.get("/api/auth/me")).json()).csrf_token };
    const auftraege: string[] = [];
    for (const [menge, bestellung] of [
      ["3", `B-${stamp}-1`],
      ["4", `B-${stamp}-2`],
    ]) {
      const neu = await page.request.post("/api/erp/v1/sales/orders", { headers: csrf, data: { partner_id: kunde.id } });
      expect(neu.status()).toBe(201);
      const a = await neu.json();
      const gespeichert = await page.request.put(`/api/erp/v1/sales/orders/${a.id}`, {
        headers: csrf,
        data: {
          version: a.version,
          partner_id: a.partner_id,
          contact_id: a.contact_id,
          order_date: a.order_date,
          requested_date: a.requested_date,
          customer_order_ref: bestellung,
          delivery_address_id: a.delivery_address_id,
          price_mode: a.price_mode,
          header_text: a.header_text,
          footer_text: a.footer_text,
          discount_percent: a.discount_percent,
          discount_amount: a.discount_amount,
          note: a.note,
          lines: [{ kind: "item", item_id: artikel.id, quantity: menge }],
        },
      });
      expect(gespeichert.status()).toBe(200);
      const bestaetigt = await page.request.post(`/api/erp/v1/sales/orders/${a.id}/confirm`, { headers: csrf });
      expect(bestaetigt.status()).toBe(200);
      auftraege.push((await bestaetigt.json()).order_number);
    }

    await page.goto("/");
    await navigiere(page, "Lieferscheine", "Auftragsbearbeitung");
    await page.getByRole("button", { name: "+ Sammellieferschein" }).click();
    const auswahl = page.locator("#nc-partner");
    const wert = await auswahl.locator("option", { hasText: `K${stamp}` }).getAttribute("value");
    await auswahl.selectOption(wert!);
    await expect(page.getByText(`${auftraege[0]} (Ihre Bestellung B-${stamp}-1)`, { exact: false })).toBeVisible();
    await pruefeBarrierefreiheit(page, "Sammellieferschein anlegen");
    await page.getByRole("button", { name: "Sammellieferschein anlegen (2 Aufträge)" }).click();
    await expect(page.getByText(`Sammellieferschein zu Aufträgen ${auftraege.join(", ")}`)).toBeVisible();
    // Bestand 5: Auftrag 1 bekommt 3, Auftrag 2 noch 2 von 4
    const mengen = page.getByRole("textbox", { name: /^Menge/ });
    await expect(mengen).toHaveCount(2);
    await expect(mengen.nth(0)).toHaveValue("3");
    await expect(mengen.nth(1)).toHaveValue("2");
    await pruefeBarrierefreiheit(page, "Sammellieferschein im Entwurf");
    page.once("dialog", (d) => void d.accept());
    await page.getByRole("button", { name: "Entwurf löschen" }).click();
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

  // Artikel löschen (0.7.1, ART-005): unbenutzter Artikel mit Rückfrage, Lagerführung beim Fertigungsteil
  test("Unbenutzten Artikel anlegen und wieder löschen", async ({ page }) => {
    const nummer = `DEL-${Date.now().toString().slice(-7)}`;
    await page.goto("/");
    await navigiere(page, "Artikel", "Stammdaten");
    await page.getByRole("button", { name: "+ Neuer Artikel" }).click();
    await page.getByLabel("Artikelnummer").fill(nummer);
    await page.getByLabel("Bezeichnung 1").fill("Tippfehler-Artikel");
    await page.getByLabel("Artikelart").selectOption("manufactured");
    await expect(page.getByLabel("Lagerführung")).toBeChecked();
    await page.getByRole("tab", { name: "Einheit und Verpackung" }).click();
    await page.getByLabel("Einheit", { exact: true }).selectOption({ label: "Stk – Stück" });
    await page.getByRole("button", { name: "Artikel anlegen" }).click();
    await expect(page.getByRole("heading", { name: `Artikel ${nummer}` })).toBeVisible();
    page.once("dialog", (dialog) => dialog.accept());
    await page.getByRole("button", { name: "Artikel löschen" }).click();
    await expect(page.getByRole("button", { name: "+ Neuer Artikel" })).toBeVisible();
    const liste = await (await page.request.get(`/api/erp/v1/items?q=${nummer}`)).json();
    expect(liste.total).toBe(0);
  });

  // Produktfotos (1.1.0, Nr. 90): hochladen, Hauptfoto groß und klein in der Liste, Kartonetikett, löschen
  test("Produktfoto hochladen, Kartonetikett drucken, Artikel mit Foto löschen", async ({ page }) => {
    const nummer = `FOTO-${Date.now().toString().slice(-7)}`;
    // kleines synthetisches PNG (8 × 8 Pixel, blau)
    const png = Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAAAgAAAAICAIAAABLbSncAAAAFElEQVR4nGNkyNzCgA0wYRUdtBIA4sIBLTMbfj0AAAAASUVORK5CYII=",
      "base64",
    );
    await page.goto("/");
    await navigiere(page, "Artikel", "Stammdaten");
    await page.getByRole("button", { name: "+ Neuer Artikel" }).click();
    await page.getByLabel("Artikelnummer").fill(nummer);
    await page.getByLabel("Bezeichnung 1").fill("Röstkaffee Hausmischung");
    await page.getByLabel("Artikelart").selectOption("manufactured");
    await page.getByRole("tab", { name: "Einheit und Verpackung" }).click();
    await page.getByLabel("Einheit", { exact: true }).selectOption({ label: "Stk – Stück" });
    await page.getByRole("button", { name: "Artikel anlegen" }).click();
    await expect(page.getByRole("heading", { name: `Artikel ${nummer}` })).toBeVisible();

    await page.getByRole("tab", { name: "Fotos" }).click();
    await expect(page.getByText("Noch keine Fotos.")).toBeVisible();
    await page.getByLabel(/Fotos hinzufügen/).setInputFiles([
      { name: "kaffee.png", mimeType: "image/png", buffer: png },
      { name: "datenblatt.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4\n%%EOF\n") },
    ]);
    await expect(page.getByText("Foto hinzugefügt.")).toBeVisible();
    await expect(page.getByRole("alert")).toContainText("„datenblatt.pdf“");
    await expect(page.getByText("Hauptfoto", { exact: true })).toBeVisible();
    const gross = page.getByAltText(`Produktfoto ${nummer} Röstkaffee Hausmischung`);
    await expect(gross).toBeVisible();
    const bild = await page.request.get((await gross.getAttribute("src"))!);
    expect(bild.status()).toBe(200);
    expect(bild.headers()["content-type"]).toBe("image/png");
    await pruefeBarrierefreiheit(page, "Artikel, Reiter Fotos");

    // Kartonetikett mit Foto
    const ich = await (await page.request.get("/api/auth/me")).json();
    const artikel = (await (await page.request.get(`/api/erp/v1/items?q=${nummer}`)).json()).items[0];
    expect(artikel.photo_id).toBeTruthy();
    const etikett = await page.request.get(`/api/erp/v1/labels/items.pdf?items=${artikel.id}&format=carton-a6`);
    expect(etikett.status()).toBe(200);
    expect(etikett.headers()["content-type"]).toContain("application/pdf");

    // Vorschaubild in der Liste
    await page.getByRole("button", { name: "← Zurück zur Liste" }).first().click();
    await page.locator("#erp-q").fill(nummer);
    await expect(page.getByAltText(`Foto ${nummer}`)).toBeVisible();

    // Artikel mit Foto lässt sich löschen (Foto geht mit)
    const weg = await page.request.delete(`/api/erp/v1/items/${artikel.id}`, { headers: { "X-CSRF-Token": ich.csrf_token } });
    expect(weg.status()).toBe(204);
  });

  // Sachkonten (0.8.0, Nr. 89): im Reiter Fibu anlegen, am Verkaufspreis als Auswahl
  test("Sachkonto anlegen und am Verkaufspreis auswählen", async ({ page }) => {
    const konto = `9${Date.now().toString().slice(-6)}`;
    await page.goto("/");
    await navigiere(page, "Einheiten & Gruppen", "Einstellungen");
    await page.getByRole("tab", { name: "Fibu" }).click();
    await expect(page.getByRole("heading", { name: "Sachkonten" })).toBeVisible();
    const sachkonten = page.locator('section[aria-labelledby="erp-gl-accounts"]');
    await sachkonten.getByLabel("Kontonummer", { exact: true }).fill(konto);
    await sachkonten.getByLabel("Bezeichnung des Sachkontos", { exact: true }).fill("Erlöse Testbereich");
    await sachkonten.getByRole("button", { name: "Anlegen" }).click();
    await expect(sachkonten.getByText("Sachkonto angelegt.")).toBeVisible();
    await expect(sachkonten.getByRole("cell", { name: new RegExp(`^${konto}`) })).toBeVisible();
    await pruefeBarrierefreiheit(page, "Sachkonten");

    const nummer = `SK-${Date.now().toString().slice(-7)}`;
    await navigiere(page, "Artikel", "Stammdaten");
    await page.getByRole("button", { name: "+ Neuer Artikel" }).click();
    await page.getByLabel("Artikelnummer").fill(nummer);
    await page.getByLabel("Bezeichnung 1").fill("Wäsche waschen");
    await page.getByLabel("Artikelart").selectOption("service");
    await page.getByRole("tab", { name: "Einheit und Verpackung" }).click();
    await page.getByLabel("Einheit", { exact: true }).selectOption({ label: "Stk – Stück" });
    await page.getByRole("button", { name: "Artikel anlegen" }).click();
    await expect(page.getByRole("heading", { name: `Artikel ${nummer}` })).toBeVisible();
    await page.getByRole("tab", { name: "Preise" }).click();
    await page.getByLabel("Preis", { exact: true }).fill("2,50");
    await page.getByLabel(/^Gegenkonto/).selectOption({ label: `${konto} – Erlöse Testbereich` });
    await page.getByRole("button", { name: "Preis speichern" }).click();
    await expect(page.getByText(`Konto ${konto}`)).toBeVisible();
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
