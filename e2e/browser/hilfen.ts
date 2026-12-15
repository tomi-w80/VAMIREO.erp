import { createHmac } from "node:crypto";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";

/** Passwort der Demodaten (app/cli.py, nur Test). */
export const PASSWORT = process.env.DEMO_PASSWORD ?? "Demo-Passwort-2026";
export const AUTH = join(__dirname, ".auth");
export const LAGER = join(AUTH, "lager.json");
export const ADMIN = join(AUTH, "admin.json");
export const LEITUNG = join(AUTH, "leitung.json");
export const VERKAUF = join(AUTH, "verkauf.json");
export const ERP_ADMIN = join(AUTH, "erp-admin.json");

/** TOTP nach RFC 6238 (SHA-1, 6 Stellen, 30 s) – nur für den Demo-Schlüssel dieser Tests. */
export function totp(secret: string, offset = 0): string {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  let bits = "";
  for (const c of secret.replace(/[\s=]/g, "").toUpperCase()) bits += alphabet.indexOf(c).toString(2).padStart(5, "0");
  const key = Buffer.from(bits.match(/.{8}/g)!.map((b) => parseInt(b, 2)));
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000) + offset));
  const h = createHmac("sha1", key).update(counter).digest();
  const o = h[h.length - 1] & 15;
  return String((h.readUInt32BE(o) & 0x7fffffff) % 1000000).padStart(6, "0");
}

export function adminSecret(): string {
  return readFileSync(join(AUTH, "admin-totp.txt"), "utf-8").trim();
}

export async function anmelden(page: Page, user: string) {
  await page.goto("/");
  await page.getByLabel("Benutzername").fill(user);
  await page.getByLabel("Passwort").fill(PASSWORT);
  await page.getByRole("button", { name: "Anmelden" }).click();
}

/** Menüpunkt öffnen; auf schmalen Bildschirmen vorher die Schublade aufklappen. */
export async function navigiere(page: Page, name: string, gruppe?: string) {
  // Erst warten, bis die Anwendung steht – sonst ist der Menüknopf noch nicht da
  await page.locator("#sidebar").waitFor({ state: "attached" });
  const toggle = page.getByRole("button", { name: "Menü", exact: true });
  if (await toggle.isVisible()) await toggle.click();
  const nav = page.locator("#sidebar");
  // Info und Verwaltung liegen im Reiter „sys“, die Arbeit im Reiter „erp“
  const ziel = gruppe ? nav.getByRole("button", { name: gruppe, exact: true }) : nav.locator("button.side-link", { has: page.getByText(name, { exact: true }) });
  for (const reiter of await nav.getByRole("tab").all()) {
    if (await ziel.first().isVisible()) break;
    await reiter.click();
  }
  if (gruppe) {
    const g = nav.getByRole("button", { name: gruppe, exact: true });
    if ((await g.getAttribute("aria-expanded")) !== "true") await g.click();
  }
  // Gruppe und Eintrag können gleich heißen (z. B. „Organisation“): nur Einträge, keine Gruppen
  await nav.locator("button.side-link", { has: page.getByText(name, { exact: true }) }).click();
  await page.waitForLoadState("networkidle");
}

const WCAG = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

/** axe nach WCAG 2.2 AA; schwere und kritische Verstöße lassen den Test scheitern (HL-603). */
export async function pruefeBarrierefreiheit(page: Page, seite: string) {
  const ergebnis = await new AxeBuilder({ page }).withTags(WCAG).analyze();
  const schwer = ergebnis.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id} (${v.impact}): ${v.help} – ${v.nodes.map((n) => n.target.join(" ")).slice(0, 3).join(", ")}`);
  expect(schwer, `axe auf „${seite}“`).toEqual([]);
}
