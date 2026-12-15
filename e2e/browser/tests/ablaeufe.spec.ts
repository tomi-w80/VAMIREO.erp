import { expect, test } from "@playwright/test";
import { ERP_ADMIN, LAGER, navigiere, pruefeBarrierefreiheit } from "../hilfen";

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
