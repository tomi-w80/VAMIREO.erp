import { expect, test } from "@playwright/test";
import { ADMIN, ERP_ADMIN, LAGER, LEITUNG, VERKAUF, navigiere, pruefeBarrierefreiheit } from "../hilfen";

/*
 * axe nach WCAG 2.2 AA auf den wichtigsten Seiten, hell und dunkel (HL-603, TA-T01).
 * Nur Demodaten; die Tests ändern nichts.
 */

test.describe("ohne Anmeldung", () => {
  test("Anmeldung", async ({ page }) => {
    await page.goto("/");
    await page.getByLabel("Benutzername").waitFor();
    await pruefeBarrierefreiheit(page, "Anmeldung");
  });

  test("Benutzerhandbuch unter /handbuch", async ({ page }) => {
    await page.goto("/handbuch");
    await expect(page.getByRole("heading", { level: 1, name: /Benutzerhandbuch/ })).toBeVisible();
    await pruefeBarrierefreiheit(page, "Benutzerhandbuch");
  });

  test("Impressum", async ({ page }) => {
    await page.goto("/impressum");
    await page.waitForLoadState("networkidle");
    await pruefeBarrierefreiheit(page, "Impressum");
  });
});

test.describe("Lager (erp)", () => {
  test.use({ storageState: LAGER });

  test("Übersicht", async ({ page }) => {
    await page.goto("/");
    await page.locator("#sidebar").waitFor();
    await pruefeBarrierefreiheit(page, "Übersicht");
  });

  const seiten: [string, string][] = [
    ["Artikel", "Stammdaten"],
    ["Lager", "Stammdaten"],
    ["Buchen", "Lager & Buchungen"],
    ["Bestände", "Lager & Buchungen"],
    ["Bewegungen", "Lager & Buchungen"],
    ["Inventur", "Lager & Buchungen"],
  ];
  for (const [seite, gruppe] of seiten) {
    test(seite, async ({ page }) => {
      await page.goto("/");
      await navigiere(page, seite, gruppe);
      await pruefeBarrierefreiheit(page, seite);
    });
  }

  test("Software-Info, Changelog und Benutzerhandbuch", async ({ page }) => {
    await page.goto("/");
    for (const seite of ["Software-Info", "Changelog", "Benutzerhandbuch"]) {
      await navigiere(page, seite, "Info");
      await pruefeBarrierefreiheit(page, seite);
    }
  });

  test("Handbuchsuche hebt Treffer hervor (TA-H04)", async ({ page }) => {
    await page.goto("/");
    await navigiere(page, "Benutzerhandbuch", "Info");
    await page.getByRole("searchbox").fill("Wareneingang");
    await expect(page.locator("mark").first()).toBeVisible();
    await pruefeBarrierefreiheit(page, "Handbuchsuche");
  });
});

/** Weitere ERP-Masken je Rolle; leere Listen genügen, die Tests ändern nichts. */
const ERP_SEITEN: [string, string, [string, string][]][] = [
  [
    "Lagerleitung (erp)",
    LEITUNG,
    [
      ["Stücklisten", "Stammdaten"],
      ["Kunden & Lieferanten", "Stammdaten"],
      ["Chargenverwaltung", "Stammdaten"],
      ["Fertigungsaufträge", "Produktion"],
      ["Fertigungsvorschläge", "Produktion"],
      ["Röstprotokoll", "Produktion"],
      ["Bestellungen", "Einkauf"],
      ["Bestellvorschläge", "Einkauf"],
      ["Wareneingang", "Einkauf"],
      ["Fibu-Export", "Auftragsbearbeitung"],
    ],
  ],
  [
    "Auftragsbearbeitung (erp)",
    VERKAUF,
    [
      ["Angebote", "Auftragsbearbeitung"],
      ["Aufträge", "Auftragsbearbeitung"],
      ["Lieferscheine", "Auftragsbearbeitung"],
      ["Retouren", "Auftragsbearbeitung"],
      ["Rechnungen", "Auftragsbearbeitung"],
    ],
  ],
  [
    "ERP-Administration (erp)",
    ERP_ADMIN,
    [
      ["CSV-Import", "Einstellungen"],
      ["Einheiten & Gruppen", "Einstellungen"],
      ["Fachbereiche", "Einstellungen"],
      ["Einkauf", "Einstellungen"],
      ["Röster", "Einstellungen"],
      ["Arbeitsgruppen", "Einstellungen"],
      ["Firmendaten für Belege", "Einstellungen"],
      ["Formulare für Belege", "Einstellungen"],
      ["Textbausteine", "Einstellungen"],
      ["Lagerzuordnung", "Einstellungen"],
      ["Inventurschwelle", "Einstellungen"],
      ["E-Mail-Texte", "Einstellungen"],
    ],
  ],
];
for (const [titel, sitzung, seiten] of ERP_SEITEN) {
  test.describe(titel, () => {
    test.use({ storageState: sitzung });
    for (const [seite, gruppe] of seiten) {
      test(seite, async ({ page }) => {
        await page.goto("/");
        await navigiere(page, seite, gruppe);
        await pruefeBarrierefreiheit(page, seite);
      });
    }
  });
}

test.describe("Systemadministration (sys)", () => {
  test.use({ storageState: ADMIN });

  const seiten: [string, string][] = [
    ["Benutzer", "Benutzer und Rechte"],
    ["Rollen und Rechte", "Benutzer und Rechte"],
    ["Organisation", "Organisation"],
    ["E-Mail-Versand", "Anbindungen"],
    ["Einstellungen", "System"],
    ["Audit-Protokoll", "System"],
    ["Administrationshandbuch", "Info"],
  ];
  for (const [seite, gruppe] of seiten) {
    test(seite, async ({ page }) => {
      await page.goto("/");
      await navigiere(page, seite, gruppe);
      await pruefeBarrierefreiheit(page, seite);
    });
  }
});
