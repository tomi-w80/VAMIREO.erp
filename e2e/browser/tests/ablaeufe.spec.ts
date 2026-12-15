import { expect, test } from "@playwright/test";
import { ERP_ADMIN, LAGER, VERKAUF, navigiere, pruefeBarrierefreiheit } from "../hilfen";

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
