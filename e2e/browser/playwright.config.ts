import { defineConfig } from "@playwright/test";

/*
 * Browser-Tests gegen einen laufenden Teststapel (compose.test.yaml oder lokal), nur mit den
 * synthetischen Demodaten aus `python -m app.cli seed-demo` in einer leeren Datenbank.
 *
 *   E2E_BASE_URL=http://127.0.0.1:8091 npx playwright test
 *
 * Projekte: Desktop hell und dunkel (axe, HL-603, TA-T01), Telefon 360 px und Tablet (HL-412).
 */
const baseURL = process.env.E2E_BASE_URL ?? "http://127.0.0.1:8091";

export default defineConfig({
  testDir: "./tests",
  globalSetup: "./global-setup.ts",
  // Ein Stapel mit einer Datenbank: nacheinander, damit sich Tests nicht gegenseitig stören
  workers: 1,
  fullyParallel: false,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never", outputFolder: "bericht" }]] : "list",
  outputDir: "ergebnisse",
  use: {
    baseURL,
    locale: "de-DE",
    timezoneId: "Europe/Berlin",
    trace: "off",
    actionTimeout: 10_000,
  },
  projects: [
    {
      name: "desktop-hell",
      testMatch: /(barrierefreiheit|ablaeufe)\.spec\.ts/,
      use: { viewport: { width: 1280, height: 800 }, colorScheme: "light" },
    },
    {
      name: "desktop-dunkel",
      testMatch: /barrierefreiheit\.spec\.ts/,
      use: { viewport: { width: 1280, height: 800 }, colorScheme: "dark" },
    },
    {
      name: "telefon",
      testMatch: /mobil\.spec\.ts/,
      use: { viewport: { width: 360, height: 780 }, isMobile: true, hasTouch: true, colorScheme: "light" },
    },
    {
      name: "tablet",
      testMatch: /mobil\.spec\.ts/,
      use: { viewport: { width: 768, height: 1024 }, isMobile: true, hasTouch: true, colorScheme: "light" },
    },
  ],
});
