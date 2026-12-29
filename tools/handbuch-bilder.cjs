/*
 * Bildschirmfotos für das Handbuch von VAMIREO.erp (docs/bilder/).
 *
 * Nur mit SYNTHETISCHEN Demodaten verwenden (CLAUDE.md). Die passenden Daten legen
 * `python -m app.cli seed-demo` und tools/handbuch_demodaten.py in einer leeren Datenbank an:
 *
 *   cd backend && alembic upgrade head && python -m app.cli seed-demo \
 *     && python ../tools/handbuch_demodaten.py
 *   node tools/handbuch-bilder.cjs [http://127.0.0.1:8091] [Zielordner]
 *
 * Die Bilder „angebot-pdf“, „auftragsbestaetigung-pdf“, „bestellung-pdf“, „lieferschein-pdf“,
 * „inventurliste-pdf“, „inventurbericht-pdf“, „rechnung-pdf“ und „formular-probedruck“ sind
 * gerenderte PDF-Seiten (pdftoppm -r 110 -jpeg -jpegopt quality=80 -singlefile -f 1 -l 1), keine
 * Bildschirmfotos; sie entstehen mit tools/handbuch_pdfbilder.py.
 *
 * Benötigt Playwright mit Chromium. Fotos im hellen Design, 1280 × 800.
 *
 * demo.admin richtet dabei die Zwei-Faktor-Anmeldung ein; den Code berechnet das Skript selbst aus
 * dem angezeigten Demo-Schlüssel. Deshalb nur gegen eine frisch angelegte Datenbank.
 *
 * Bilder der Windows-Anmeldung: API mit LH_LDAP=ad und LH_KERBEROS_KEYTAB starten
 * (tools/handbuch_demodaten.py legt dort eine synthetische Keytab an). Der Schritt
 * „windows-anmeldung“ schaltet sie in sys ein, danach zeigt „anmeldung-windows“ die Anmeldeseite.
 */
const { chromium } = require("playwright");
const crypto = require("crypto");
const path = require("path");

const BASE = process.argv[2] || "http://127.0.0.1:8091";
const OUT = process.argv[3] || path.join(__dirname, "..", "docs", "bilder");
const PW = process.env.DEMO_PASSWORD || "Demo-Passwort-2026";
/** Beispielpapiere für das Foto „wareneingang“ (durch Komma getrennt); ohne Angabe erzeugt */
let PAPERS = (process.env.DEMO_PAPERS || "").split(",").filter(Boolean);
/** Chargenpflichtiger Demoartikel für die Fotos „wareneingang-chargen“ und „charge-detail“ */
const BATCH_ITEM = process.env.DEMO_BATCH_ITEM || "100020";
/** Nur diese Bilder neu aufnehmen (durch Komma getrennt), z. B. DEMO_ONLY=lieferscheine,benutzer */
const ONLY = (process.env.DEMO_ONLY || "").split(",").filter(Boolean);

/** Drei synthetische Lieferpapiere (zwei PDF, ein Foto) im Temp-Ordner */
async function makePapers(browser) {
  const fs = require("fs");
  const dir = fs.mkdtempSync(path.join(require("os").tmpdir(), "vamireo-papiere-"));
  const doc = (title, line) =>
    `<html><body style="font-family:sans-serif;padding:40px"><h1>${title}</h1>` +
    `<p>Verpackung Muster KG · Industrieweg 4 · 06484 Musterstadt</p><p>${line}</p>` +
    `<p><i>Synthetisches Beispiel</i></p></body></html>`;
  const p = await browser.newPage({ viewport: { width: 800, height: 500 } });
  await p.setContent(doc("Lieferschein LS-2026-4712", "1.000 Stk Kaffeebeutel 250 g"));
  await p.pdf({ path: path.join(dir, "Lieferschein-LS-2026-4712.pdf") });
  await p.setContent(doc("Konformitätserklärung", "Material für Lebensmittelkontakt"));
  await p.pdf({ path: path.join(dir, "Konformitaetserklaerung.pdf") });
  await p.setContent(doc("Foto der Anlieferung", "2 Paletten, unbeschädigt"));
  await p.screenshot({ path: path.join(dir, "Foto-Anlieferung.jpg"), type: "jpeg" });
  await p.close();
  return ["Lieferschein-LS-2026-4712.pdf", "Konformitaetserklaerung.pdf", "Foto-Anlieferung.jpg"].map((f) =>
    path.join(dir, f),
  );
}
async function page(browser, opts = {}) {
  const ctx = await browser.newContext({
    viewport: { width: 1280, height: 800 },
    deviceScaleFactor: 1.25,
    locale: "de-DE",
    colorScheme: "light",
    ...opts,
  });
  const p = await ctx.newPage();
  p.setDefaultTimeout(10000);
  p.on("dialog", (d) => d.accept());
  return p;
}
async function login(p, user) {
  await p.goto(BASE);
  await p.getByLabel("Benutzername").fill(user);
  await p.getByLabel("Passwort").fill(PW);
  await p.getByRole("button", { name: "Anmelden", exact: true }).click();
  await p.locator("#sidebar").waitFor();
  await p.waitForTimeout(1200);
}
/** TOTP nach RFC 6238 (SHA-1, 6 Stellen, 30 s) – nur für den Demo-Schlüssel dieses Skripts. */
function totp(secret, offset = 0) {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  let bits = "";
  for (const c of secret.replace(/[\s=]/g, "").toUpperCase()) bits += alphabet.indexOf(c).toString(2).padStart(5, "0");
  const key = Buffer.from(bits.match(/.{8}/g).map((b) => parseInt(b, 2)));
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000) + offset));
  const h = crypto.createHmac("sha1", key).update(counter).digest();
  const o = h[h.length - 1] & 15;
  return String((h.readUInt32BE(o) & 0x7fffffff) % 1000000).padStart(6, "0");
}
async function nav(p, name, group) {
  const s = p.locator("#sidebar");
  if (group) {
    const g = s.getByRole("button", { name: group, exact: true });
    if ((await g.getAttribute("aria-expanded")) !== "true") await g.click();
  }
  await s.getByRole("button", { name, exact: true }).click();
  await p.waitForTimeout(900);
}
/** Freigegebenen Fertigungsauftrag zu einem Artikel öffnen */
async function openOrder(p, itemNumber) {
  await nav(p, "Fertigungsaufträge", "Produktion");
  await p.getByLabel("Status").selectOption("released");
  await p.waitForTimeout(700);
  await p.getByRole("row").filter({ hasText: itemNumber }).getByRole("button", { name: /^FA-/ }).first().click();
  await p.waitForTimeout(900);
}
async function shot(p, name) {
  await p.waitForTimeout(400);
  await p.screenshot({ path: path.join(OUT, `${name}.jpg`), type: "jpeg", quality: 80 });
  console.log("Bild", name);
}
async function step(label, fn) {
  if (ONLY.length && !ONLY.includes(label)) return;
  try {
    await fn();
  } catch (e) {
    console.log("FEHLER", label, String(e).split("\n")[0]);
  }
}

(async () => {
  // LANG: deutsche Datumsfelder (TT.MM.JJJJ) in Chromium
  const b = await chromium.launch({ args: ["--lang=de-DE"], env: { ...process.env, LANG: "de_DE.UTF-8" } });
  if (!PAPERS.length) PAPERS = await makePapers(b);
  let p = await page(b);
  await step("anmeldung", async () => {
    await p.goto(BASE);
    await p.getByLabel("Benutzername").waitFor();
    await shot(p, "anmeldung");
  });
  await p.context().close();

  p = await page(b);
  await login(p, "lisa.lager");
  await step("erp-uebersicht", () => shot(p, "erp-uebersicht"));
  await step("keine-verbindung", async () => {
    // Netz aus: Hinweisbalken „Keine Verbindung zum Server“ (0.2.2)
    await p.context().setOffline(true);
    await p.evaluate(() => fetch("/api/erp/items").catch(() => undefined));
    await p.getByRole("alert").filter({ hasText: "Keine Verbindung zum Server" }).waitFor();
    await shot(p, "keine-verbindung");
    await p.context().setOffline(false);
    await p.getByRole("alert").filter({ hasText: "Keine Verbindung zum Server" }).waitFor({ state: "detached" });
  });
  await step("buchen", async () => {
    await nav(p, "Buchen", "Lager & Buchungen");
    await p.locator("#bk-item").fill("Rohkaffee Arabica");
    await p.getByRole("button", { name: /100010/ }).click();
    const v = await p.locator("#bk-bin option", { hasText: "A-01" }).getAttribute("value");
    await p.getByLabel("In Lagerplatz").selectOption(v);
    await p.getByLabel("Einheit").selectOption("pack");
    await p.getByLabel("Menge").fill("2");
    await p.getByLabel("Grund").selectOption({ label: "Wareneingang" });
    await p.getByLabel(/Referenz/).fill("LS-2026-0815");
    await p.getByRole("button", { name: "Weiter" }).click();
    await p.locator(".booking-summary").evaluate((e) => e.scrollIntoView({ block: "center" }));
    await shot(p, "buchen-pruefen");
  });
  await step("wareneingang", async () => {
    await nav(p, "Wareneingang", "Einkauf");
    const order = p.getByLabel("Offene Bestellung");
    const labels = await order.locator("option").allTextContents();
    await order.selectOption({ index: labels.findIndex((t) => t.includes("Verpackung")) });
    await p.getByLabel("Lieferscheinnummer").fill("LS-2026-4712");
    await p.getByLabel("Eingegangene Menge Position 1").fill("1000");
    if (PAPERS.length) await p.locator("#we-papers").setInputFiles(PAPERS);
    await p.getByLabel("Lieferscheinnummer").scrollIntoViewIfNeeded();
    await shot(p, "wareneingang");
  });
  await step("wareneingang-chargen", async () => {
    await nav(p, "Wareneingang", "Einkauf");
    const order = p.getByLabel("Offene Bestellung");
    const labels = await order.locator("option").allTextContents();
    await order.selectOption({ index: labels.findIndex((t) => t.includes(BATCH_ITEM)) });
    const pos = "Pos. 1 Charge";
    await p.getByLabel(`Anzahl Gebinde ${pos} 1`).waitFor();
    await p.getByLabel(`Lieferantencharge ${pos} 1`).fill("ETH-SID-2211");
    await p.getByLabel(`Anzahl Gebinde ${pos} 1`).fill("6");
    await p.getByLabel(`Menge je Gebinde ${pos} 1`).fill("60");
    await p.getByLabel(`Ursprungsland ${pos} 1`).fill("Äthiopien");
    await p.getByRole("button", { name: "+ weitere Charge" }).click();
    await p.getByLabel(`Lieferantencharge ${pos} 2`).fill("ETH-SID-2212");
    await p.getByLabel(`Anzahl Gebinde ${pos} 2`).fill("5");
    await p.getByLabel(`Menge je Gebinde ${pos} 2`).fill("66");
    await p.getByLabel(`Ursprungsland ${pos} 2`).fill("Äthiopien");
    await p.getByLabel("Lieferscheinnummer").fill("LS-2241");
    await p.locator(".batch-entries").scrollIntoViewIfNeeded();
    await p.evaluate(() => window.scrollBy(0, -40));
    await shot(p, "wareneingang-chargen");
  });
  await step("charge-detail", async () => {
    await nav(p, "Chargenverwaltung", "Stammdaten");
    await p.getByRole("button", { name: /^RM-/ }).first().click();
    await p.getByRole("heading", { name: /Charge RM-/ }).waitFor();
    await shot(p, "charge-detail");
  });
  await step("bestaende", async () => {
    await nav(p, "Bestände", "Lager & Buchungen");
    await shot(p, "bestaende");
  });
  await step("etiketten", async () => {
    await nav(p, "Artikel", "Stammdaten");
    await p.getByRole("button", { name: "100010" }).click();
    await p.getByRole("button", { name: "Etikett drucken" }).click();
    await shot(p, "etiketten");
  });
  await p.context().close();

  p = await page(b);
  await login(p, "leo.leitung");
  await step("artikel-bio", async () => {
    await nav(p, "Artikel", "Stammdaten");
    await p.getByRole("button", { name: "100030" }).click();
    await p.getByLabel(/^Bio \(/).waitFor();
    // Reiter Stammdaten (0.37.3): Reiter, Kennzeichen „Bio“ und Status auf einem Bild – höheres Fenster
    const size = p.viewportSize();
    await p.setViewportSize({ width: size.width, height: 1440 });
    await p.getByRole("tablist", { name: "Bereiche des Artikels" }).evaluate((e) => e.scrollIntoView({ block: "start" }));
    await p.evaluate(() => window.scrollBy(0, -72));
    await shot(p, "artikel-bio");
    await p.setViewportSize(size);
  });
  await step("artikel-beistellung", async () => {
    await nav(p, "Artikel", "Stammdaten");
    await p.getByRole("button", { name: "900010" }).click();
    await p.getByLabel("Eigentümer (Kunde)").waitFor();
    await p.getByRole("option", { name: /10001 Weltladen/ }).waitFor({ state: "attached" });
    const size = p.viewportSize();
    await p.setViewportSize({ width: size.width, height: 1440 });
    await p.getByRole("tablist", { name: "Bereiche des Artikels" }).evaluate((e) => e.scrollIntoView({ block: "start" }));
    await p.evaluate(() => window.scrollBy(0, -72));
    await shot(p, "artikel-beistellung");
    await p.setViewportSize(size);
  });
  await step("artikel-kundennummern", async () => {
    await nav(p, "Artikel", "Stammdaten");
    await p.getByRole("button", { name: "500010" }).click();
    await p.getByRole("tab", { name: "Preise" }).click();
    const heading = p.getByRole("heading", { name: "Kundenartikelnummern" });
    await heading.waitFor();
    await p.getByLabel("Kundenartikelnummer Zeile 1").waitFor();
    await heading.evaluate((e) => e.scrollIntoView({ block: "start" }));
    await p.evaluate(() => window.scrollBy(0, -90));
    await shot(p, "artikel-kundennummern");
  });
  await step("artikel-einheit", async () => {
    await nav(p, "Artikel", "Stammdaten");
    await p.getByRole("button", { name: "100010" }).click();
    await p.getByRole("tab", { name: "Einheit und Verpackung" }).click();
    await p.getByLabel(/^Chargenpflichtig/).waitFor();
    await p.locator("#erp-item").evaluate((e) => e.scrollIntoView({ block: "start" }));
    await p.evaluate(() => window.scrollBy(0, -20));
    await shot(p, "artikel-einheit");
  });
  await step("artikel-bestand", async () => {
    await nav(p, "Artikel", "Stammdaten");
    await p.getByRole("button", { name: "100010" }).click();
    await p.getByRole("tab", { name: "Bestand", exact: true }).click();
    await p.getByRole("cell", { name: /ROH/ }).first().waitFor();
    await p.locator("#erp-item").evaluate((e) => e.scrollIntoView({ block: "start" }));
    await p.evaluate(() => window.scrollBy(0, -20));
    await shot(p, "artikel-bestand");
  });
  // Produktfotos (1.1.0, Nr. 90): Reiter Fotos mit Hauptfoto, Kartonetikett in der Auswahl
  await step("artikel-fotos", async () => {
    await nav(p, "Artikel", "Stammdaten");
    await p.getByRole("button", { name: "500010" }).click();
    await p.getByRole("tab", { name: "Fotos" }).click();
    await p.getByText("Hauptfoto", { exact: true }).waitFor();
    const size = p.viewportSize();
    await p.setViewportSize({ width: size.width, height: 1200 });
    await p.locator("#erp-item").evaluate((e) => e.scrollIntoView({ block: "start" }));
    await p.evaluate(() => window.scrollBy(0, -20));
    await p.waitForTimeout(600);
    await shot(p, "artikel-fotos");
    await p.setViewportSize(size);
  });
  await step("artikel-liste-fotos", async () => {
    await nav(p, "Artikel", "Stammdaten");
    await p.getByLabel("Artikelgruppe").selectOption({ label: "Kaffee" });
    await p.getByAltText("Foto 300010").waitFor();
    await p.waitForTimeout(600);
    await shot(p, "artikel-liste-fotos");
  });
  await step("etikett-karton", async () => {
    await nav(p, "Artikel", "Stammdaten");
    await p.getByRole("button", { name: "500010" }).click();
    await p.getByRole("button", { name: "Etikett drucken" }).click();
    await p.getByRole("option", { name: /^Kartonetikett mit Foto, A6/ }).waitFor({ state: "attached" });
    await p.getByLabel("Format").selectOption("carton-a6");
    await p.getByText(/Artikel ohne Foto erhalten das Etikett ohne Bild/).scrollIntoViewIfNeeded();
    await shot(p, "etikett-karton");
  });
  await p.context().close();

  p = await page(b);
  await login(p, "leo.leitung");
  await step("stueckliste-bedarf", async () => {
    await nav(p, "Stücklisten", "Stammdaten");
    await p.getByRole("button", { name: "500010" }).click();
    await p.getByLabel(/Menge 500010/).fill("50");
    await p.getByRole("button", { name: "Berechnen" }).click();
    await p.getByRole("heading", { name: "Materialbedarf" }).scrollIntoViewIfNeeded();
    await shot(p, "stueckliste-bedarf");
  });
  await step("artikel-etiketten", async () => {
    await nav(p, "Artikel", "Stammdaten");
    await p.getByLabel("Artikelgruppe").selectOption({ label: "Kaffee" });
    await p.waitForTimeout(700);
    for (const nr of ["100010", "100011", "300010"]) await p.getByLabel(`${nr} für Etiketten auswählen`).check();
    await p.getByRole("button", { name: "Etiketten drucken" }).click();
    await p.getByLabel("Anzahl Etiketten 300010").fill("3");
    await p.getByRole("heading", { name: "Artikel", exact: true }).scrollIntoViewIfNeeded();
    await shot(p, "artikel-etiketten");
  });
  await step("einkauf-vorschlaege", async () => {
    await nav(p, "Bestellvorschläge", "Einkauf");
    await p.getByRole("table").waitFor();
    await shot(p, "einkauf-vorschlaege");
  });
  await step("einkauf-bestellung", async () => {
    await nav(p, "Bestellungen", "Einkauf");
    await p.getByLabel("Anzeigen").selectOption("all");
    await p.getByRole("row").filter({ hasText: "Teilweise geliefert" }).getByRole("button").first().click();
    await p.getByRole("heading", { name: /Bestellung BE-/ }).waitFor();
    await shot(p, "einkauf-bestellung");
  });
  await step("einkauf-bestellung-entwurf", async () => {
    await nav(p, "Bestellungen", "Einkauf");
    await p.getByLabel("Anzeigen").selectOption("draft");
    await p.getByRole("button", { name: /BE-/ }).first().click();
    await p.locator(".quote-lines").scrollIntoViewIfNeeded();
    await p.evaluate(() => window.scrollBy(0, -160));
    await shot(p, "einkauf-bestellung-entwurf");
  });
  await step("fertigungsvorschlaege", async () => {
    await nav(p, "Fertigungsvorschläge", "Produktion");
    await p.getByRole("button", { name: "Bedarf prüfen" }).click();
    await p.waitForTimeout(1200);
    await p.locator("table").scrollIntoViewIfNeeded();
    await p.evaluate(() => window.scrollBy(0, -120));
    await shot(p, "fertigungsvorschlaege");
  });
  await step("bestellvorschlag-herkunft", async () => {
    await nav(p, "Bestellvorschläge", "Einkauf");
    const row = p.locator("tr.proposal-sub", { has: p.locator(".source-list", { hasText: "Bedarf aus" }) }).first();
    await row.scrollIntoViewIfNeeded();
    await p.evaluate(() => window.scrollBy(0, -200));
    await shot(p, "bestellvorschlag-herkunft");
  });
  await step("fertigungsauftrag-unterstufen", async () => {
    await nav(p, "Fertigungsaufträge", "Produktion");
    await p.getByLabel("Status").selectOption("draft");
    await p.waitForTimeout(700);
    await p.getByRole("row").filter({ hasText: "300010" }).getByRole("button", { name: /^FA-/ }).first().click();
    await p.waitForTimeout(700);
    if (await p.getByRole("button", { name: "Unterstufen anlegen" }).count())
      await p.getByRole("button", { name: "Unterstufen anlegen" }).click();
    await p.waitForTimeout(1200);
    await shot(p, "fertigungsauftrag-unterstufen");
  });
  await step("fertigungsauftrag", async () => {
    await openOrder(p, "200010");
    await p.getByRole("heading", { name: "Material" }).scrollIntoViewIfNeeded();
    await p.evaluate(() => window.scrollBy(0, -260));
    await shot(p, "fertigungsauftrag");
  });
  await step("fertigungsauftrag-arbeitsgruppe", async () => {
    await nav(p, "Fertigungsaufträge", "Produktion");
    await p.getByLabel("Status").selectOption("draft");
    await p.waitForTimeout(700);
    await p.getByRole("row").filter({ hasText: "500010" }).getByRole("button", { name: /^FA-/ }).first().click();
    await p.waitForTimeout(900);
    await p.getByRole("button", { name: "Bearbeiten" }).first().click();
    await p.locator("#pf-group").scrollIntoViewIfNeeded();
    await p.evaluate(() => window.scrollBy(0, -200));
    await shot(p, "fertigungsauftrag-arbeitsgruppe");
  });
  await p.context().close();

  p = await page(b);
  await login(p, "lisa.lager");
  await step("fertigung-rueckmeldung", async () => {
    await openOrder(p, "300010");
    if (await p.getByRole("button", { name: "Produktion starten" }).count())
      await p.getByRole("button", { name: "Produktion starten" }).click();
    await p.getByRole("button", { name: "Rückmelden" }).click();
    await p.locator("#rf-qty").fill("38");
    await p.locator("#rf-scrap").fill("2");
    // Arbeitsgruppe je Rückmeldung (0.8.0, Nr. 89), vorbelegt aus dem Auftrag
    await p.locator("#rf-group").waitFor();
    await p.getByRole("heading", { name: "Rückmelden" }).evaluate((e) => e.scrollIntoView({ block: "start" }));
    await p.evaluate(() => window.scrollBy(0, -90));
    await shot(p, "fertigung-rueckmeldung");
  });
  await step("roestmeldung", async () => {
    await openOrder(p, "200010");
    if (await p.getByRole("button", { name: "Produktion starten" }).count())
      await p.getByRole("button", { name: "Produktion starten" }).click();
    await p.getByRole("button", { name: "Rückmelden" }).click();
    await p.locator("#rf-machine").selectOption({ index: 1 });
    await p.locator("#rf-raw").fill("25");
    await p.locator("#rf-qty").fill("21");
    await p.getByRole("heading", { name: "Röstmeldung" }).evaluate((e) => e.scrollIntoView({ block: "start" }));
    await p.evaluate(() => window.scrollBy(0, -90));
    await shot(p, "roestmeldung");
  });
  await step("roestprotokoll", async () => {
    await nav(p, "Röstprotokoll", "Produktion");
    await p.waitForTimeout(800);
    await shot(p, "roestprotokoll");
  });
  await step("charge-herkunft", async () => {
    await nav(p, "Chargenverwaltung", "Stammdaten");
    await p.getByRole("button", { name: /^FE-/ }).first().click();
    await p.getByRole("tab", { name: /Herkunft/ }).click();
    await shot(p, "charge-herkunft");
  });
  await p.context().close();

  p = await page(b);
  await login(p, "sven.verkauf");
  await step("angebot-bearbeiten", async () => {
    await nav(p, "Angebote", "Auftragsbearbeitung");
    await p.getByLabel("Status").selectOption("draft");
    await p.getByRole("button", { name: /^AN-/ }).first().click();
    await p.locator(".quote-lines").scrollIntoViewIfNeeded();
    await p.evaluate(() => window.scrollBy(0, -90));
    await shot(p, "angebot-bearbeiten");
  });
  // 1.1.0: Hinweis Lohnanteil auf dem Angebot (Nr. 91) – Summen, Hinweistext und Auswahl im Kopf
  await step("angebot-lohnanteil", async () => {
    await nav(p, "Angebote", "Auftragsbearbeitung");
    await p.getByLabel("Status").selectOption("draft");
    await p.getByRole("button", { name: /^AN-/ }).first().click();
    await p.locator(".labor-text").evaluate((e) => e.scrollIntoView({ block: "end" }));
    await p.evaluate(() => window.scrollBy(0, 60));
    await shot(p, "angebot-lohnanteil");
  });
  await step("auftrag-bearbeiten", async () => {
    await nav(p, "Aufträge", "Auftragsbearbeitung");
    await p.getByLabel("Status").selectOption("draft");
    await p.getByRole("button", { name: /^AU-/ }).first().click();
    await p.locator(".quote-lines").scrollIntoViewIfNeeded();
    await p.evaluate(() => window.scrollBy(0, -140));
    await shot(p, "auftrag-bearbeiten");
  });
  await step("auftrag-lieferstand", async () => {
    await nav(p, "Aufträge", "Auftragsbearbeitung");
    await p.getByLabel("Status").selectOption("all");
    await p.waitForTimeout(700);
    await p.getByRole("row").filter({ hasText: "Teilweise geliefert" }).getByRole("button", { name: /^AU-/ }).click();
    await p.locator("#oe-delivery").evaluate((e) => e.scrollIntoView({ block: "start" }));
    await p.evaluate(() => window.scrollBy(0, -90));
    await shot(p, "auftrag-lieferstand");
  });
  await step("lieferscheine", async () => {
    await nav(p, "Lieferscheine", "Auftragsbearbeitung");
    await p.waitForTimeout(700);
    await shot(p, "lieferscheine");
  });
  await step("sammellieferschein", async () => {
    await nav(p, "Lieferscheine", "Auftragsbearbeitung");
    await p.getByRole("button", { name: "+ Sammellieferschein" }).click();
    const shop = await p.locator("#nc-partner option", { hasText: "10001" }).getAttribute("value");
    await p.locator("#nc-partner").selectOption(shop);
    await p.locator("#nc-group-0").check();
    await p.getByRole("button", { name: /Sammellieferschein anlegen \(/ }).waitFor();
    await shot(p, "sammellieferschein");
  });
  await step("lieferschein-entnahmen", async () => {
    await nav(p, "Lieferscheine", "Auftragsbearbeitung");
    await p.getByRole("row").filter({ hasText: "Entwurf" }).getByRole("button", { name: /^LS-/ }).first().click();
    await p.locator("#de-picks").evaluate((e) => e.scrollIntoView({ block: "start" }));
    await p.evaluate(() => window.scrollBy(0, -110));
    await shot(p, "lieferschein-entnahmen");
  });
  await step("preis-anteile", async () => {
    await nav(p, "Artikel", "Stammdaten");
    await p.getByRole("button", { name: "300010" }).click();
    await p.getByRole("tab", { name: "Preise" }).click();
    await p.waitForTimeout(700);
    const prices = p.locator('section[aria-labelledby="erp-prices"]');
    // Standardpreis 6,90 € mit 35 % Lohnanteil (Demodaten)
    const row = prices.getByRole("row").filter({ hasText: "6,90" });
    await row.getByRole("button", { name: "Anteile / Fibu" }).click();
    await row.evaluate((e) => e.scrollIntoView({ block: "start" }));
    await p.evaluate(() => window.scrollBy(0, -180));
    await shot(p, "preis-anteile");
  });
  await step("retoure-erfassen", async () => {
    await nav(p, "Lieferscheine", "Auftragsbearbeitung");
    await p.getByLabel("Status").selectOption("posted");
    await p.waitForTimeout(700);
    await p.getByRole("button", { name: /^LS-/ }).first().click();
    await p.getByRole("button", { name: "Retoure erfassen" }).click();
    await p.getByLabel(/^Retourenmenge Position/).first().fill("2");
    await p.getByLabel("Grund").fill("Mindesthaltbarkeit zu kurz");
    await p.locator("#rt-new-title").evaluate((e) => e.scrollIntoView({ block: "start" }));
    await p.evaluate(() => window.scrollBy(0, -90));
    await shot(p, "retoure-erfassen");
  });
  await step("retouren", async () => {
    await nav(p, "Retouren", "Auftragsbearbeitung");
    await p.waitForTimeout(700);
    await shot(p, "retouren");
  });
  await step("rechnungen", async () => {
    await nav(p, "Rechnungen", "Auftragsbearbeitung");
    await p.waitForTimeout(700);
    await shot(p, "rechnungen");
  });
  // legt per Oberfläche eine Sammelrechnung (Entwurf) über die beiden Café-Lieferscheine an
  await step("rechnung-aus-lieferscheinen", async () => {
    await nav(p, "Rechnungen", "Auftragsbearbeitung");
    await p.getByRole("button", { name: "+ Rechnung aus Lieferscheinen" }).click();
    await p.locator("#fd-partner").selectOption({ index: 1 });
    await p.waitForTimeout(500);
    await shot(p, "rechnung-aus-lieferscheinen");
    await p.getByRole("button", { name: "Sammelrechnung erstellen" }).click();
    await p.locator("#ie-date").waitFor();
    await p.waitForTimeout(900);
    // zweite Lieferscheinposition, Summen, Lohnanteil und Hinweistext
    await p.locator(".labor-text").evaluate((e) => e.scrollIntoView({ block: "end" }));
    await p.evaluate(() => window.scrollBy(0, 40));
    await shot(p, "rechnung-entwurf");
  });
  // 0.3.0: Begleitpapiere am Entwurf (Nr. 82) – erfundene Dateien
  await step("rechnung-begleitpapiere", async () => {
    const pdf = Buffer.from("%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n");
    const png = Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
      "base64",
    );
    await p.getByLabel(/Begleitpapiere hinzufügen/).setInputFiles([
      { name: "Lieferschein LS-2026-00001 unterschrieben.pdf", mimeType: "application/pdf", buffer: pdf },
      { name: "Abnahmeprotokoll Café.png", mimeType: "image/png", buffer: png },
    ]);
    await p.getByText("2 Begleitpapiere hinzugefügt.").waitFor();
    await p.locator("#ie-attachments").evaluate((e) => e.scrollIntoView({ block: "start" }));
    await p.evaluate(() => window.scrollBy(0, -90));
    await shot(p, "rechnung-begleitpapiere");
  });
  // 0.37.1: ausgegebene Rechnung an die Stadtverwaltung – Formular, XRechnung
  await step("rechnung-e-rechnung", async () => {
    await nav(p, "Rechnungen", "Auftragsbearbeitung");
    await p.getByRole("row").filter({ hasText: "Stadtverwaltung" }).getByRole("button").first().click();
    await p.getByRole("link", { name: "XRechnung (XML)" }).waitFor();
    await p.locator("dl.facts").evaluate((e) => e.scrollIntoView({ block: "start" }));
    await p.evaluate(() => window.scrollBy(0, -120));
    await shot(p, "rechnung-e-rechnung");
  });
  await p.context().close();

  p = await page(b);
  await login(p, "leo.leitung");
  await step("retoure-pruefen", async () => {
    await nav(p, "Retouren", "Auftragsbearbeitung");
    await p.getByLabel("Status").selectOption("open");
    await p.waitForTimeout(700);
    await p.getByRole("button", { name: /^RT-/ }).first().click();
    await p.waitForTimeout(700);
    await shot(p, "retoure-pruefen");
  });
  await p.context().close();

  p = await page(b);
  await login(p, "leo.leitung");
  // Stammkarte in Reitern (0.37.2): Warenwirtschaft, Rechnungsanschrift, Lieferanschriften
  const partnerTab = async (number, tab) => {
    const back = p.getByRole("button", { name: "← Zurück zur Liste" });
    if (await back.count()) await back.click();
    else await nav(p, "Kunden & Lieferanten", "Stammdaten");
    await p.getByRole("button", { name: number, exact: true }).click();
    await p.getByRole("tab", { name: new RegExp(`^${tab}`) }).click();
    await p.waitForTimeout(500);
  };
  await step("kunde-warenwirtschaft", async () => {
    // ganzer Reiter bis „Speichern“ auf einem Bild
    await p.setViewportSize({ width: 1280, height: 1580 });
    await partnerTab("10001", "Warenwirtschaft");
    await shot(p, "kunde-warenwirtschaft");
  });
  await step("kunde-rechnungsanschrift", async () => {
    await p.setViewportSize({ width: 1280, height: 800 });
    await partnerTab("10003", "Rechnungsanschrift");
    await shot(p, "kunde-rechnungsanschrift");
  });
  await step("kunde-lieferanschriften", async () => {
    await p.setViewportSize({ width: 1280, height: 640 });
    await partnerTab("10001", "Lieferanschriften");
    await shot(p, "kunde-lieferanschriften");
  });
  await p.context().close();

  p = await page(b);
  await login(p, "erik.erp");
  await step("formulare", async () => {
    await nav(p, "Formulare für Belege", "Einstellungen");
    // Briefpapier Rösterei steht auf Belegen (kein Löschen), das Testformular nicht (0.37.4)
    await p.getByRole("row").filter({ hasText: "Briefpapier Rösterei" }).getByRole("button", { name: "Bearbeiten" }).click();
    await p.waitForTimeout(500);
    await shot(p, "formulare");
  });
  await step("formular-fassungen", async () => {
    await p.getByRole("heading", { name: "Fassungen" }).evaluate((e) => e.scrollIntoView({ block: "start" }));
    await p.evaluate(() => window.scrollBy(0, -330));
    // bis vor „Neue Fassung“: das Dateifeld zeigt im Browser ohne deutsche Sprachdatei Englisch
    const cut = await p.getByRole("heading", { name: "Neue Fassung" }).boundingBox();
    await p.waitForTimeout(400);
    await p.screenshot({
      path: path.join(OUT, "formular-fassungen.jpg"),
      type: "jpeg",
      quality: 80,
      clip: { x: 0, y: 0, width: 1280, height: Math.min(800, Math.round(cut.y) - 16) },
    });
    console.log("Bild", "formular-fassungen");
  });
  await step("lager-biolager", async () => {
    await nav(p, "Lager", "Stammdaten");
    // Reiter Lagerübersicht mit Abzeichen „Biolager“ (im Bearbeiten-Modus wäre die Zeile durch die Maske ersetzt)
    await p.getByRole("row").filter({ hasText: "Biolager Rohkaffee" }).waitFor();
    await shot(p, "lager-biolager");
  });
  // Lagermaske in Reitern (0.37.4)
  await step("lager-standort", async () => {
    await p.getByRole("tab", { name: "Standort" }).click();
    await p.getByRole("button", { name: "Standort anlegen" }).waitFor();
    await shot(p, "lager-standort");
  });
  await step("lager-anlegen", async () => {
    await p.getByRole("tab", { name: "Lager anlegen" }).click();
    await p.locator("#wh-site").selectOption({ label: "Werkstatt Musterstadt" });
    await p.locator("#wh-code").fill("ROH-2");
    await p.locator("#wh-name").fill("Rohwarenlager Halle 2");
    // höher, damit „Lager anlegen“ mit aufs Bild kommt
    await p.setViewportSize({ width: 1280, height: 900 });
    await shot(p, "lager-anlegen");
    await p.setViewportSize({ width: 1280, height: 800 });
  });
  await step("lager-plaetze", async () => {
    await p.getByRole("tab", { name: "Lagerübersicht" }).click();
    await p.getByRole("button", { name: "Lagerplätze von ROH" }).click();
    await p.getByLabel("Kürzel A-01").waitFor();
    await p.locator("#bi-code").fill("B-02");
    await p.locator("#bi-name").fill("Regal B, Fach 2");
    await p.setViewportSize({ width: 1280, height: 1180 });
    await p.evaluate(() => window.scrollTo(0, 0));
    await shot(p, "lager-plaetze");
    await p.setViewportSize({ width: 1280, height: 800 });
  });
  // 0.3.2: Standard-Preisgruppe (Nr. 84)
  await step("preisgruppen", async () => {
    await nav(p, "Einheiten & Gruppen", "Einstellungen");
    await p.locator("#erp-price-groups").evaluate((e) => e.scrollIntoView({ block: "start" }));
    await p.evaluate(() => window.scrollBy(0, -90));
    await shot(p, "preisgruppen");
  });
  // 0.5.1: Einheiten & Gruppen in Reitern, Bezeichnung ändern
  await step("einheiten-gruppen", async () => {
    await nav(p, "Einheiten & Gruppen", "Einstellungen");
    await p.getByRole("tab", { name: "Auftragsbearbeitung" }).click();
    await p.getByRole("heading", { name: "Zahlungsbedingungen" }).waitFor();
    await p.getByRole("button", { name: /^Bezeichnung .* ändern$/ }).first().click();
    await p.waitForTimeout(300);
    await shot(p, "einheiten-gruppen");
    await p.keyboard.press("Escape");
  });
  // Sachkonten im Reiter Fibu (0.8.0, Nr. 89)
  await step("sachkonten", async () => {
    await nav(p, "Einheiten & Gruppen", "Einstellungen");
    await p.getByRole("tab", { name: "Fibu" }).click();
    const heading = p.getByRole("heading", { name: "Sachkonten" });
    await heading.waitFor();
    await p.waitForTimeout(500);
    await heading.evaluate((e) => e.scrollIntoView({ block: "start" }));
    await p.evaluate(() => window.scrollBy(0, -90));
    await shot(p, "sachkonten");
  });
  await step("arbeitsgruppen", async () => {
    await nav(p, "Arbeitsgruppen", "Einstellungen");
    await p.waitForTimeout(700);
    await shot(p, "arbeitsgruppen");
  });
  await p.context().close();

  // Fachbereiche (ERP-Einstellungen) und Handbuch in der Anwendung
  // Inventur (0.4.0, Nr. 85): Liste, Anlegen und Ergebnis als Lagerleitung, Zählung als Lager
  p = await page(b);
  await login(p, "leo.leitung");
  await step("inventur-liste", async () => {
    await nav(p, "Inventur", "Lager & Buchungen");
    await shot(p, "inventur-liste");
  });
  await step("inventur-anlegen", async () => {
    await nav(p, "Inventur", "Lager & Buchungen");
    await p.getByRole("button", { name: "Neue Inventur" }).click();
    const f = p.getByRole("form", { name: "Neue Inventur" });
    await f.getByLabel("Art").selectOption("partial");
    await f.getByLabel("FW Fertigwarenlager").check();
    await f.getByLabel("Kaffee", { exact: true }).check();
    await f.getByLabel(/Verantwortlich/).fill("Zählteam Versand");
    await shot(p, "inventur-anlegen");
  });
  await step("inventur-ergebnis", async () => {
    await nav(p, "Inventur", "Lager & Buchungen");
    await p.getByRole("row").filter({ hasText: "Gebucht" }).getByRole("button", { name: /^IV-/ }).click();
    await p.waitForTimeout(900);
    await shot(p, "inventur-ergebnis");
  });
  await p.context().close();

  p = await page(b);
  await login(p, "lisa.lager");
  await step("inventur-zaehlung", async () => {
    await nav(p, "Inventur", "Lager & Buchungen");
    await p.getByRole("row").filter({ hasText: "Zählung" }).getByRole("button", { name: /^IV-/ }).click();
    await p.waitForTimeout(900);
    await p.getByRole("heading", { name: "Mengen erfassen" }).scrollIntoViewIfNeeded();
    await shot(p, "inventur-zaehlung");
  });
  await p.context().close();

  // Fibu-Export und E-Mail-Texte (0.5.0, Nr. 86)
  p = await page(b);
  await login(p, "leo.leitung");
  await step("fibu-export", async () => {
    await nav(p, "Fibu-Export", "Auftragsbearbeitung");
    await p.getByRole("button", { name: "Prüfen", exact: true }).click();
    await p.waitForTimeout(1200);
    await shot(p, "fibu-export");
  });
  await p.context().close();

  p = await page(b);
  await login(p, "erik.erp");
  await step("mail-texte", async () => {
    await nav(p, "E-Mail-Texte", "Einstellungen");
    await p.locator("#tpl-key").selectOption("invoice");
    await p.waitForTimeout(900);
    await shot(p, "mail-texte");
  });
  await step("fachbereiche", async () => {
    await nav(p, "Fachbereiche", "Einstellungen");
    await p.getByRole("heading", { name: "Fachbereiche" }).first().waitFor();
    await shot(p, "fachbereiche");
  });
  await step("handbuch", async () => {
    await p.locator("#sidebar").getByRole("tab", { name: /sys/ }).click();
    await nav(p, "Benutzerhandbuch", "Info");
    await p.getByRole("heading", { level: 1, name: /Benutzerhandbuch/ }).waitFor();
    await shot(p, "handbuch");
  });
  await p.context().close();

  // Systemadministration: erste Anmeldung mit Pflicht-Einrichtung der Zwei-Faktor-Anmeldung
  p = await page(b);
  await p.goto(BASE);
  await p.getByLabel("Benutzername").fill("demo.admin");
  await p.getByLabel("Passwort").fill(PW);
  await p.getByRole("button", { name: "Anmelden", exact: true }).click();
  await p.getByRole("button", { name: "Einrichtung starten" }).click();
  await p.locator(".mfa-qr").waitFor();
  const secret = (await p.locator(".mfa-secret").textContent()).replace(/\s/g, "");
  await step("zwei-faktor-einrichten", () => shot(p, "zwei-faktor-einrichten"));
  await p.getByLabel("Sechsstelliger Code aus der App").fill(totp(secret));
  await p.getByRole("button", { name: "Code bestätigen" }).click();
  await p.locator(".mfa-code-list").waitFor();
  await step("wiederherstellungscodes", () => shot(p, "wiederherstellungscodes"));
  await p.getByLabel(/sicher aufbewahrt/).check();
  await p.getByRole("button", { name: "Weiter" }).click();
  await p.locator("#sidebar").waitFor();
  await p.waitForTimeout(1200);
  await step("einstellungen", async () => {
    await nav(p, "Einstellungen", "System");
    // Vorbelegt sind VAMIREO.doku, VAMIREO.project und VAMIREO.recruiting; nur Adressen eintragen.
    await p.getByLabel("Adresse von VAMIREO.doku").fill("https://doku.vamireo.example");
    await p.getByLabel("Adresse von VAMIREO.recruiting").fill("https://recruiting.vamireo.example");
    await p.getByRole("button", { name: "Speichern" }).click();
    await p.getByText(/Gespeichert/).waitFor();
    await p.reload();
    await p.locator("#sidebar").waitFor();
    await nav(p, "Einstellungen", "System");
    await shot(p, "einstellungen");
  });
  await step("benutzer", async () => {
    await nav(p, "Benutzer", "Benutzer und Rechte");
    await shot(p, "benutzer");
  });
  await step("mailserver", async () => {
    await nav(p, "E-Mail-Versand", "Anbindungen");
    await p.getByRole("heading", { name: "Mailserver" }).waitFor();
    await shot(p, "mailserver");
  });
  await step("mailversand", async () => {
    await nav(p, "E-Mail-Versand", "Anbindungen");
    const kopf = p.getByRole("heading", { name: "Versandprotokoll" });
    await kopf.scrollIntoViewIfNeeded();
    await kopf.evaluate((el) => el.scrollIntoView({ block: "start" }));
    await p.evaluate(() => window.scrollBy(0, -16));
    await shot(p, "mailversand");
  });
  await step("audit-protokoll", async () => {
    await nav(p, "Audit-Protokoll", "System");
    await p.getByRole("table").waitFor();
    await shot(p, "audit-protokoll");
  });
  await step("windows-anmeldung", async () => {
    await nav(p, "Verzeichnisdienst (LDAP)", "Anbindungen");
    const kopf = p.getByRole("heading", { name: "Windows-Anmeldung" });
    await kopf.waitFor();
    await p.getByLabel("Windows-Anmeldung einschalten").check();
    await p.getByLabel("Kerberos-Bereich (Realm)").fill("vamireo.example");
    await p.getByRole("region", { name: "Windows-Anmeldung" }).getByRole("button", { name: "Speichern" }).click();
    await p.getByText("Gespeichert.").waitFor();
    // Ende des Bereichs mit der Keytab-Tabelle und der Rückmeldung zeigen
    await p.getByRole("region", { name: "Windows-Anmeldung" }).evaluate((el) => el.scrollIntoView({ block: "end" }));
    await p.evaluate(() => window.scrollBy(0, 16));
    await shot(p, "windows-anmeldung");
  });
  await p.context().close();

  // Anmeldeseite mit eingeschalteter Windows-Anmeldung; der automatische Versuch scheitert hier
  // ohne Ticket, die normale Anmeldung bleibt stehen.
  p = await page(b);
  await step("anmeldung-windows", async () => {
    await p.goto(BASE);
    await p.getByRole("button", { name: "Mit Windows-Anmeldung anmelden" }).waitFor();
    await p.waitForTimeout(800);
    await shot(p, "anmeldung-windows");
  });
  await p.context().close();

  // Spätere Anmeldung: zweiter Schritt mit dem Code aus der App
  p = await page(b);
  await step("anmeldung-bestaetigen", async () => {
    await p.goto(BASE);
    await p.getByLabel("Benutzername").fill("demo.admin");
    await p.getByLabel("Passwort").fill(PW);
    await p.getByRole("button", { name: "Anmelden", exact: true }).click();
    await p.getByRole("heading", { name: "Anmeldung bestätigen" }).waitFor();
    await shot(p, "anmeldung-bestaetigen");
  });
  await p.context().close();

  await b.close();
})();
