import { expect, test, type Page } from "@playwright/test";
import { ADMIN, LAGER, LEITUNG, inventurLager, navigiere, pruefeBarrierefreiheit } from "../hilfen";

/*
 * Mobile Endgeräte (HL-412, Nr. 71 c): Telefon 360 px und Tablet 768 px mit Touch.
 * - kein waagerechtes Scrollen der Seite,
 * - Navigation als Schublade (Telefon),
 * - Bedienelemente mindestens 44 × 44 px (WCAG 2.5.8 verlangt 24 px; VAMIREO hält 44 px ein).
 * Ausgenommen sind Links im Fließtext (WCAG-Ausnahme „inline“).
 */

async function keinWaagerechtesScrollen(page: Page, seite: string) {
  const { breite, sichtbar, zuBreit } = await page.evaluate(() => {
    const sichtbar = document.documentElement.clientWidth;
    // Die innersten Elemente, die über den Rand ragen – zeigt bei einem Fehler, wer schuld ist
    const zuBreit = [...document.querySelectorAll<HTMLElement>("body *")]
      .filter((el) => el.getBoundingClientRect().right > sichtbar + 0.5)
      .filter((el) => ![...el.children].some((k) => k.getBoundingClientRect().right > sichtbar + 0.5))
      .slice(0, 5)
      .map((el) => `${el.tagName.toLowerCase()}.${[...el.classList].join(".")}`);
    return { breite: document.documentElement.scrollWidth, sichtbar, zuBreit };
  });
  expect(breite, `waagerechtes Scrollen auf „${seite}“: ${zuBreit.join(", ")}`).toBeLessThanOrEqual(sichtbar);
}

async function zuKleineZiele(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const auswahl = "button, a[href], [role='button'], [role='tab'], select, input[type='text'], input[type='search'], input[type='password'], input[type='date']";
    const zuKlein: string[] = [];
    for (const el of Array.from(document.querySelectorAll<HTMLElement>(auswahl))) {
      const box = el.getBoundingClientRect();
      if (box.width === 0 || box.height === 0) continue; // nicht sichtbar
      if (box.right <= 0 || box.bottom <= 0) continue; // außerhalb, z. B. Sprunglink bis zum Fokus
      const style = getComputedStyle(el);
      if (style.visibility === "hidden") continue;
      // Links im Fließtext sind ausgenommen (WCAG 2.5.8 „inline“)
      if (el.tagName === "A" && el.closest("p, li, td, dd, figcaption") && !el.className) continue;
      if (box.height < 43.5 || box.width < 43.5) {
        const name = (el.getAttribute("aria-label") ?? el.textContent ?? "").trim().slice(0, 40);
        zuKlein.push(`${el.tagName.toLowerCase()}.${el.className || "-"} „${name}“ ${Math.round(box.width)}×${Math.round(box.height)}`);
      }
    }
    return zuKlein;
  });
}

async function pruefeSeite(page: Page, seite: string) {
  await keinWaagerechtesScrollen(page, seite);
  expect(await zuKleineZiele(page), `zu kleine Bedienelemente auf „${seite}“`).toEqual([]);
}

test.describe("ohne Anmeldung", () => {
  test("Anmeldung und Benutzerhandbuch", async ({ page }) => {
    await page.goto("/");
    await page.getByLabel("Benutzername").waitFor();
    await pruefeSeite(page, "Anmeldung");
    await page.goto("/handbuch");
    await page.getByRole("heading", { level: 1, name: /Benutzerhandbuch/ }).waitFor();
    await keinWaagerechtesScrollen(page, "Benutzerhandbuch");
  });
});

test.describe("Lager (erp)", () => {
  test.use({ storageState: LAGER });

  test("Navigation als Schublade", async ({ page }, info) => {
    await page.goto("/");
    const toggle = page.getByRole("button", { name: "Menü", exact: true });
    if (info.project.name === "telefon") {
      await expect(page.locator("#sidebar")).not.toBeInViewport();
      await toggle.click();
      await expect(page.locator("#sidebar")).toBeInViewport();
      await expect(page.getByRole("button", { name: "Menü schließen" })).toHaveAttribute("aria-expanded", "true");
    }
    await navigiere(page, "Bestände", "Lager & Buchungen");
    await expect(page.getByRole("heading", { name: "Bestände" }).first()).toBeVisible();
  });

  test("Übersicht", async ({ page }) => {
    await page.goto("/");
    await page.locator("#sidebar").waitFor({ state: "attached" });
    await pruefeSeite(page, "Übersicht");
    await pruefeBarrierefreiheit(page, "Übersicht mobil");
  });

  const seiten: [string, string][] = [
    ["Artikel", "Stammdaten"],
    ["Buchen", "Lager & Buchungen"],
    ["Bestände", "Lager & Buchungen"],
    ["Inventur", "Lager & Buchungen"],
  ];
  for (const [seite, gruppe] of seiten) {
    test(seite, async ({ page }) => {
      await page.goto("/");
      await navigiere(page, seite, gruppe);
      await pruefeSeite(page, seite);
    });
  }
});

test.describe("Inventur mobil (Nr. 85)", () => {
  test.use({ storageState: LEITUNG });

  test("Mengen erfassen auf dem Gerät", async ({ page, browser }) => {
    const { code, admin, lagerId } = await inventurLager(browser, test.info().project.use.baseURL);
    await admin.close();
    // Erstinventur über die Schnittstelle anlegen und starten, dann in der Oberfläche zählen
    await page.goto("/");
    const ich = await (await page.request.get("/api/auth/me")).json();
    const csrf = { "X-CSRF-Token": ich.csrf_token };
    const heute = new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Berlin" });
    const angelegt = await page.request.post("/api/erp/v1/inventories", {
      headers: csrf,
      data: { kind: "initial", count_date: heute, warehouse_ids: [lagerId] },
    });
    expect(angelegt.status()).toBe(201);
    const inventur = await angelegt.json();
    expect((await page.request.post(`/api/erp/v1/inventories/${inventur.id}/start`, { headers: csrf })).status()).toBe(200);

    await navigiere(page, "Inventur", "Lager & Buchungen");
    await page.getByRole("button", { name: inventur.number, exact: true }).click();
    const liste = page.getByRole("list", { name: "Positionen" });
    await page.getByLabel("Suche").fill(`INV-${code}`);
    const zeile = liste.getByRole("form", { name: `Menge für INV-${code} Kaffeebecher` });
    await zeile.getByPlaceholder("gezählt").fill("3");
    await zeile.getByRole("button", { name: "Speichern" }).click();
    await expect(liste.getByRole("listitem").filter({ hasText: `INV-${code}` })).toContainText("Erfasst: 3");
    await pruefeSeite(page, "Inventur – Mengen erfassen");
    await pruefeBarrierefreiheit(page, "Inventur – Mengen erfassen mobil");
  });
});

test.describe("ohne Verbindung (TA-W02, Abnahme M6)", () => {
  test.use({ storageState: LAGER });

  test("Hinweis erscheint bei Netzausfall und verschwindet danach", async ({ page, context }) => {
    await page.goto("/");
    await page.locator("#sidebar").waitFor({ state: "attached" });
    await expect(page.getByRole("alert").filter({ hasText: "Keine Verbindung" })).toHaveCount(0);

    await context.setOffline(true);
    // Eine Anfrage, die den Server nicht erreicht, oder die Meldung des Browsers löst den Hinweis aus
    await page.evaluate(() => fetch("/api/erp/items").catch(() => undefined));
    const hinweis = page.getByRole("alert").filter({ hasText: "Keine Verbindung zum Server." });
    await expect(hinweis).toBeVisible();
    await expect(hinweis).toContainText("arbeitet nur mit Verbindung");
    await keinWaagerechtesScrollen(page, "Hinweis ohne Verbindung");
    await pruefeBarrierefreiheit(page, "Hinweis ohne Verbindung");

    await context.setOffline(false);
    await expect(hinweis).toHaveCount(0);
  });

  test("Start ohne Verbindung zeigt „Keine Verbindung“ statt der Anmeldung", async ({ page, context }) => {
    await page.goto("/");
    // Nur im fertigen Build gibt es den Service Worker, der die App ohne Netz startet
    const mitServiceWorker = await page.evaluate(async () => {
      if (!("serviceWorker" in navigator)) return false;
      const bereit = await Promise.race([
        navigator.serviceWorker.ready.then(() => true),
        new Promise<boolean>((r) => setTimeout(() => r(false), 5000)),
      ]);
      return bereit;
    });
    test.skip(!mitServiceWorker, "kein Service Worker (Entwicklungsserver)");
    // Beim ersten Besuch übernimmt der Service Worker die Seite erst nach dem Neuladen
    await page.reload();
    await page.locator("#sidebar").waitFor({ state: "attached" });

    await context.setOffline(true);
    await page.reload();
    await expect(page.getByRole("heading", { name: "Keine Verbindung" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Anmelden" })).toHaveCount(0);
    await context.setOffline(false);
  });
});

test.describe("Systemadministration (sys)", () => {
  test.use({ storageState: ADMIN });

  test("Benutzer und E-Mail-Versand", async ({ page }) => {
    await page.goto("/");
    await navigiere(page, "Benutzer", "Benutzer und Rechte");
    await keinWaagerechtesScrollen(page, "Benutzer");
    await navigiere(page, "E-Mail-Versand", "Anbindungen");
    await keinWaagerechtesScrollen(page, "E-Mail-Versand");
  });
});
