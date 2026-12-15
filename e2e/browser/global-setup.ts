import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { chromium, type FullConfig } from "@playwright/test";
import { ADMIN, AUTH, ERP_ADMIN, LAGER, LEITUNG, VERKAUF, anmelden, totp } from "./hilfen";

/*
 * Einmal anmelden und die Sitzungen für alle Tests speichern:
 * - lisa.lager (Lager), leo.leitung (Lagerleitung), sven.verkauf (Auftragsbearbeitung) und
 *   erik.erp (ERP-Administration) – lokale Konten ohne Zwei-Faktor,
 * - demo.admin (Systemadministration): richtet beim ersten Lauf die Zwei-Faktor-Anmeldung ein;
 *   den Demo-Schlüssel legen wir in .auth/ für spätere Läufe gegen dieselbe Datenbank ab.
 */
export default async function globalSetup(config: FullConfig) {
  const baseURL = config.projects[0].use.baseURL!;
  mkdirSync(AUTH, { recursive: true });
  const browser = await chromium.launch();

  for (const [benutzer, datei] of [
    ["lisa.lager", LAGER],
    ["leo.leitung", LEITUNG],
    ["sven.verkauf", VERKAUF],
    ["erik.erp", ERP_ADMIN],
  ]) {
    const seite = await browser.newPage({ baseURL, locale: "de-DE" });
    await anmelden(seite, benutzer);
    await seite.locator("#sidebar").waitFor();
    await seite.context().storageState({ path: datei });
  }

  const admin = await browser.newPage({ baseURL, locale: "de-DE" });
  await anmelden(admin, "demo.admin");
  const einrichten = admin.getByRole("button", { name: "Einrichtung starten" });
  const bestaetigen = admin.getByRole("heading", { name: "Anmeldung bestätigen" });
  await einrichten.or(bestaetigen).waitFor();
  const datei = `${AUTH}/admin-totp.txt`;
  if (await einrichten.isVisible()) {
    await einrichten.click();
    const secret = ((await admin.locator(".mfa-secret").textContent()) ?? "").replace(/\s/g, "");
    writeFileSync(datei, secret);
    await admin.getByLabel("Sechsstelliger Code aus der App").fill(totp(secret));
    await admin.getByRole("button", { name: "Code bestätigen" }).click();
    await admin.getByLabel(/sicher aufbewahrt/).check();
    await admin.getByRole("button", { name: "Weiter" }).click();
  } else {
    // Wiederholter Lauf gegen dieselbe Datenbank: Schlüssel aus dem ersten Lauf
    if (!existsSync(datei)) throw new Error("demo.admin hat schon Zwei-Faktor, aber kein Schlüssel liegt vor – Datenbank neu anlegen.");
    // Jeder Code gilt nur einmal (HL-401): Wurde er im vorigen Lauf schon benutzt, auf den
    // nächsten 30-Sekunden-Abschnitt warten.
    const secret = readFileSync(datei, "utf-8").trim();
    for (let versuch = 0; versuch < 2; versuch++) {
      await admin.getByLabel(/Code aus der App/).fill(totp(secret));
      await admin.getByRole("button", { name: "Bestätigen", exact: true }).click();
      const fehler = admin.getByRole("alert");
      await admin.locator("#sidebar").or(fehler).waitFor();
      if (await admin.locator("#sidebar").isVisible()) break;
      await admin.waitForTimeout(30_000 - (Date.now() % 30_000) + 500);
    }
  }
  await admin.locator("#sidebar").waitFor();
  await admin.context().storageState({ path: ADMIN });

  await browser.close();
}
